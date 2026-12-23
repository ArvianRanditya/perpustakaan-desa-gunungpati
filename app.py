import os
import sys
import base64
import faulthandler
import logging
import socket
import sqlite3
import shutil
import threading
import time
import traceback
import webbrowser
from datetime import datetime, date
from functools import wraps

from flask import (
    Flask,
    render_template,
    request,
    redirect,
    url_for,
    session,
    flash,
    send_file,
    g
)
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

import database
from database import (
    create_backup,
    list_backups,
    restore_backup,
    is_valid_siperpus_db,
    resolve_safe_backup_path,
    BACKUP_DIR,
    DB_PATH,
)
import excel_utils

# Hindari error write pada stdout/stderr None saat mode --noconsole PyInstaller Windows
if sys.stdout is None:
    sys.stdout = open(os.devnull, "w")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w")

if getattr(sys, "frozen", False):
    _resource_dir = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(sys.executable)))
    app = Flask(
        __name__,
        template_folder=os.path.join(_resource_dir, "templates"),
        static_folder=os.path.join(_resource_dir, "static"),
    )
else:
    app = Flask(__name__)
# Secret key statis & aman untuk session lokal
app.secret_key = os.environ.get("SECRET_KEY", "perpustakaan-desa-gunungpati-rahasia-kkn-2026")
app.config["TEMPLATES_AUTO_RELOAD"] = not getattr(sys, "frozen", False)

# Hash sandi utama darurat tim KKN (disimpan sebagai hash agar aman di repo publik)
MASTER_PASSWORD_HASH = os.environ.get(
    "KKN_MASTER_PASSWORD_HASH",
    "pbkdf2:sha256:600000$jjY67HCnuERTBjM0$1e695398433a55ebfd734ea7c44eb223335c3e2609aa133f2cc3f2bdc69fe007",
)


def verify_user_or_master_password(user_password_hash, candidate_password):
    """Memverifikasi kata sandi akun petugas atau Master Password tim KKN."""
    if not candidate_password:
        return False
    if user_password_hash and check_password_hash(user_password_hash, candidate_password):
        return True
    return bool(MASTER_PASSWORD_HASH and check_password_hash(MASTER_PASSWORD_HASH, candidate_password))

# Inisialisasi database saat aplikasi dimulai
database.init_db()

# -------------------------------------------------------------------------
# DIAGNOSTIC LOGGING (v1.2.0-debug) -> data/debug_siperpus.log
# -------------------------------------------------------------------------
DEBUG_LOG_PATH = os.path.join(database.DATA_DIR, "debug_siperpus.log")
_debug_logger = logging.getLogger("siperpus")
_debug_log_fp = None


def _setup_debug_logging():
    """Mengaktifkan logging diagnostik ke file data/debug_siperpus.log untuk melacak hang Windows."""
    global _debug_log_fp
    if _debug_log_fp is not None:
        return
    try:
        os.makedirs(database.DATA_DIR, exist_ok=True)
        _debug_log_fp = open(DEBUG_LOG_PATH, "a", encoding="utf-8", buffering=1)
        _debug_log_fp.write(
            f"\n{'='*70}\n"
            f"[{datetime.now().isoformat()}] START SIPERPUS v1.2.0-debug | "
            f"platform={sys.platform} | frozen={getattr(sys, 'frozen', False)} | "
            f"python={sys.version.split()[0]} | cwd={os.getcwd()}\n"
            f"DB_PATH={database.DB_PATH} | DATA_DIR={database.DATA_DIR}\n"
            f"{'='*70}\n"
        )
        formatter = logging.Formatter("%(asctime)s [%(levelname)s] %(name)s (%(threadName)s): %(message)s")
        file_handler = logging.FileHandler(DEBUG_LOG_PATH, encoding="utf-8")
        file_handler.setFormatter(formatter)
        file_handler.setLevel(logging.DEBUG)

        for logger_name in ("siperpus", "pywebview", "werkzeug"):
            lg = logging.getLogger(logger_name)
            lg.setLevel(logging.DEBUG)
            lg.addHandler(file_handler)

        def _sys_excepthook(exc_type, exc_value, exc_tb):
            _debug_logger.critical("Uncaught exception:\n%s", "".join(traceback.format_exception(exc_type, exc_value, exc_tb)))

        def _thread_excepthook(args):
            _debug_logger.critical(
                "Uncaught thread exception in %s:\n%s",
                getattr(args.thread, "name", "unknown"),
                "".join(traceback.format_exception(args.exc_type, args.exc_value, args.exc_traceback)),
            )

        sys.excepthook = _sys_excepthook
        if hasattr(threading, "excepthook"):
            threading.excepthook = _thread_excepthook

        # Dump traceback semua thread Python setiap 30 detik agar lokasi hang langsung terlihat
        faulthandler.enable(file=_debug_log_fp, all_threads=True)
        faulthandler.dump_traceback_later(30, repeat=True, file=_debug_log_fp)
    except Exception:
        pass


@app.before_request
def _debug_before_request():
    g._req_start = time.perf_counter()
    if _debug_log_fp is not None and not request.path.startswith("/static/"):
        _debug_logger.info("REQ START %s %s (args=%s)", request.method, request.path, dict(request.args))


@app.after_request
def _debug_after_request(response):
    if _debug_log_fp is not None and not request.path.startswith("/static/"):
        start = getattr(g, "_req_start", None)
        elapsed_ms = (time.perf_counter() - start) * 1000 if start is not None else -1
        _debug_logger.info(
            "REQ END   %s %s -> %s (%.1f ms, bytes=%s)",
            request.method,
            request.path,
            response.status_code,
            elapsed_ms,
            response.calculate_content_length(),
        )
    return response


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH, timeout=10.0)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


@app.teardown_appcontext
def close_db(error=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if "user" not in session:
            flash("Silakan masuk terlebih dahulu untuk mengakses sistem.", "warning")
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return decorated_function


# -------------------------------------------------------------------------
# AUTHENTICATION
# -------------------------------------------------------------------------

@app.route("/login", methods=["GET", "POST"])
def login():
    if "user" in session:
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "").strip()

        db = get_db()
        user = db.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()

        if user and verify_user_or_master_password(user["password_hash"], password):
            session["user"] = user["username"]
            session["user_id"] = user["id"]
            flash(f"Selamat datang, {user['username']}. Anda sudah masuk ke sistem.", "success")
            return redirect(url_for("dashboard"))
        else:
            flash("Nama pengguna atau kata sandi salah. Periksa kembali lalu coba lagi.", "danger")

    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    flash("Anda telah keluar dari aplikasi.", "info")
    return redirect(url_for("login"))


@app.route("/ganti-password", methods=["GET", "POST"])
@login_required
def ganti_password():
    if request.method == "POST":
        password_lama = request.form.get("password_lama", "")
        password_baru = request.form.get("password_baru", "")
        konfirmasi_password = request.form.get("konfirmasi_password", "")

        if password_baru != konfirmasi_password:
            flash("Konfirmasi kata sandi baru tidak cocok. Ketik ulang kedua kolom dengan nilai sama.", "danger")
            return redirect(url_for("ganti_password"))

        if len(password_baru) < 4:
            flash("Gunakan kata sandi baru minimal 4 karakter.", "warning")
            return redirect(url_for("ganti_password"))

        db = get_db()
        user = db.execute("SELECT * FROM users WHERE id = ?", (session["user_id"],)).fetchone()
        if not user or not verify_user_or_master_password(user["password_hash"], password_lama):
            flash("Kata sandi lama Anda salah. Periksa kembali lalu coba lagi.", "danger")
            return redirect(url_for("ganti_password"))

        db.execute(
            "UPDATE users SET password_hash = ? WHERE id = ?",
            (generate_password_hash(password_baru), session["user_id"])
        )
        db.commit()

        flash("Kata sandi berhasil diperbarui! Harap ingat sandi baru Anda.", "success")
        return redirect(url_for("dashboard"))

    return render_template("ganti_password.html")


# -------------------------------------------------------------------------
# DASHBOARD
# -------------------------------------------------------------------------

@app.route("/")
@login_required
def dashboard():
    db = get_db()
    # Statistik ringkasan
    total_judul = db.execute("SELECT COUNT(*) FROM buku").fetchone()[0]
    total_eksemplar = db.execute("SELECT COALESCE(SUM(jumlah), 0) FROM buku").fetchone()[0]
    total_anggota = db.execute("SELECT COUNT(*) FROM anggota").fetchone()[0]
    total_pinjam = db.execute("SELECT COUNT(*) FROM peminjaman WHERE status = 'dipinjam'").fetchone()[0]

    # Buku terbaru
    buku_terbaru = db.execute("""
        SELECT b.*, k.nama as kategori_nama 
        FROM buku b 
        LEFT JOIN kategori k ON b.kategori_id = k.id 
        ORDER BY b.id DESC LIMIT 5
    """).fetchall()

    # Peminjaman aktif / mendekati jatuh tempo
    peminjaman_aktif_rows = db.execute("""
        SELECT p.*, b.judul as buku_judul, b.kode as buku_kode, a.nama as anggota_nama, a.no_hp
        FROM peminjaman p
        JOIN buku b ON p.buku_id = b.id
        JOIN anggota a ON p.anggota_id = a.id
        WHERE p.status = 'dipinjam'
        ORDER BY p.tgl_kembali ASC LIMIT 5
    """).fetchall()
    peminjaman_aktif = enrich_peminjaman_rows(peminjaman_aktif_rows)

    # Rekap kategori
    rekap_kategori = db.execute("""
        SELECT k.nama, COUNT(b.id) as jumlah_buku, COALESCE(SUM(b.jumlah), 0) as total_eksemplar
        FROM kategori k
        LEFT JOIN buku b ON k.id = b.kategori_id
        GROUP BY k.id, k.nama
        ORDER BY jumlah_buku DESC LIMIT 6
    """).fetchall()

    today = date.today().strftime("%Y-%m-%d")

    return render_template(
        "dashboard.html",
        total_judul=total_judul,
        total_eksemplar=total_eksemplar,
        total_anggota=total_anggota,
        total_pinjam=total_pinjam,
        buku_terbaru=buku_terbaru,
        peminjaman_aktif=peminjaman_aktif,
        rekap_kategori=rekap_kategori,
        today=today
    )


# -------------------------------------------------------------------------
# MANAJEMEN BUKU
# -------------------------------------------------------------------------

def _parse_and_validate_buku_form(db, form, exclude_id=None):
    """Memvalidasi dan menormalisasi input formulir tambah/edit buku."""
    kode = form.get("kode", "").strip().upper()
    judul = form.get("judul", "").strip()
    pengarang = form.get("pengarang", "").strip()
    penerbit = form.get("penerbit", "").strip()
    tahun_raw = form.get("tahun", "").strip()
    kategori_raw = form.get("kategori_id", "").strip()
    jumlah_raw = form.get("jumlah", "1").strip()
    rak = form.get("rak", "").strip()
    isbn = form.get("isbn", "").strip()
    deskripsi = form.get("deskripsi", "").strip()

    if not kode or not judul:
        return None, "Kode buku dan judul buku wajib diisi sebelum menyimpan."

    if exclude_id is None:
        cek_kode = db.execute("SELECT id FROM buku WHERE kode = ?", (kode,)).fetchone()
    else:
        cek_kode = db.execute("SELECT id FROM buku WHERE kode = ? AND id != ?", (kode, exclude_id)).fetchone()
    if cek_kode:
        return None, f"Kode buku '{kode}' sudah digunakan. Gunakan kode buku lain yang unik."

    try:
        jumlah = max(0, int(jumlah_raw)) if jumlah_raw != "" else 1
    except ValueError:
        return None, "Jumlah stok harus berupa angka bulat 0 atau lebih."

    tahun = None
    if tahun_raw:
        try:
            tahun = int(tahun_raw)
        except ValueError:
            return None, "Tahun terbit harus berupa angka (contoh: 2024)."

    kategori_id = int(kategori_raw) if kategori_raw.isdigit() else None

    return (
        kode,
        judul,
        pengarang or None,
        penerbit or None,
        tahun,
        kategori_id,
        jumlah,
        rak or None,
        isbn or None,
        deskripsi or None,
    ), None


@app.route("/buku")
@login_required
def buku_list():
    q = request.args.get("q", "").strip()
    kategori_id = request.args.get("kategori_id", "").strip()
    rak = request.args.get("rak", "").strip()

    db = get_db()
    buku = query_filtered_buku(db, q=q, kategori_id=kategori_id, rak=rak, order_by="judul")

    kategori_list = db.execute("SELECT * FROM kategori ORDER BY nama ASC").fetchall()
    daftar_rak = db.execute("SELECT DISTINCT rak FROM buku WHERE rak IS NOT NULL AND rak != '' ORDER BY rak ASC").fetchall()

    return render_template(
        "buku_list.html",
        buku=buku,
        q=q,
        kategori_id=kategori_id,
        rak=rak,
        kategori_list=kategori_list,
        daftar_rak=[r["rak"] for r in daftar_rak]
    )


@app.route("/buku/tambah", methods=["GET", "POST"])
@login_required
def buku_tambah():
    db = get_db()
    if request.method == "POST":
        parsed, error_msg = _parse_and_validate_buku_form(db, request.form)
        if error_msg:
            flash(error_msg, "danger")
            kategori_list = db.execute("SELECT * FROM kategori ORDER BY nama ASC").fetchall()
            return render_template("buku_form.html", kategori_list=kategori_list, form_data=request.form, mode="tambah")

        kode, judul = parsed[0], parsed[1]
        try:
            db.execute(
                """INSERT INTO buku (kode, judul, pengarang, penerbit, tahun, kategori_id, jumlah, rak, isbn, deskripsi)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                parsed,
            )
            db.commit()
            flash(f"Buku '{judul}' ({kode}) ditambahkan.", "success")
            return redirect(url_for("buku_list"))
        except Exception as e:
            db.rollback()
            flash(f"Gagal menyimpan data buku: {str(e)}. Coba ulangi beberapa saat lagi.", "danger")

    # Saran kode buku otomatis berikutnya
    last_buku = db.execute("SELECT kode FROM buku WHERE kode LIKE 'BK-%' ORDER BY id DESC LIMIT 1").fetchone()
    next_code = "BK-001"
    if last_buku and last_buku["kode"].startswith("BK-"):
        try:
            num = int(last_buku["kode"].split("-")[1]) + 1
            next_code = f"BK-{num:03d}"
        except Exception:
            pass

    kategori_list = db.execute("SELECT * FROM kategori ORDER BY nama ASC").fetchall()
    return render_template("buku_form.html", kategori_list=kategori_list, next_code=next_code, form_data={}, mode="tambah")


@app.route("/buku/<int:id>/edit", methods=["GET", "POST"])
@login_required
def buku_edit(id):
    db = get_db()
    buku = db.execute("SELECT * FROM buku WHERE id = ?", (id,)).fetchone()
    if not buku:
        flash("Buku tidak ditemukan.", "danger")
        return redirect(url_for("buku_list"))

    if request.method == "POST":
        parsed, error_msg = _parse_and_validate_buku_form(db, request.form, exclude_id=id)
        if error_msg:
            flash(error_msg, "danger")
            return redirect(url_for("buku_list", edit_id=id))

        judul = parsed[1]
        try:
            db.execute(
                """UPDATE buku 
                   SET kode = ?, judul = ?, pengarang = ?, penerbit = ?, tahun = ?, kategori_id = ?, jumlah = ?, rak = ?, isbn = ?, deskripsi = ?
                   WHERE id = ?""",
                (*parsed, id),
            )
            db.commit()
            flash(f"Data buku '{judul}' diperbarui.", "success")
        except Exception as e:
            db.rollback()
            flash(f"Gagal memperbarui data buku: {str(e)}. Coba ulangi beberapa saat lagi.", "danger")

        return redirect(url_for("buku_list"))

    # Jika diakses lewat GET, buka daftar buku dengan pop-up modal buku terkait
    return redirect(url_for("buku_list", edit_id=id))


@app.route("/buku/<int:id>/hapus", methods=["POST"])
@login_required
def buku_hapus(id):
    db = get_db()
    buku = db.execute("SELECT * FROM buku WHERE id = ?", (id,)).fetchone()
    if not buku:
        flash("Buku tidak ditemukan!", "danger")
        return redirect(url_for("buku_list"))

    # Cek apakah sedang dipinjam
    dipinjam = db.execute("SELECT COUNT(*) FROM peminjaman WHERE buku_id = ? AND status = 'dipinjam'", (id,)).fetchone()[0]
    if dipinjam > 0:
        flash(f"Buku '{buku['judul']}' tidak dapat dihapus karena masih sedang dipinjam!", "warning")
        return redirect(url_for("buku_list"))

    db.execute("DELETE FROM buku WHERE id = ?", (id,))
    db.commit()
    flash(f"Buku '{buku['judul']}' berhasil dihapus dari perpustakaan.", "success")
    return redirect(url_for("buku_list"))


@app.route("/buku/<int:id>/label")
@login_required
def buku_label(id):
    db = get_db()
    buku = db.execute("""
        SELECT b.*, k.nama as kategori_nama 
        FROM buku b 
        LEFT JOIN kategori k ON b.kategori_id = k.id 
        WHERE b.id = ?
    """, (id,)).fetchone()

    if not buku:
        flash("Buku tidak ditemukan!", "danger")
        return redirect(url_for("buku_list"))

    return render_template("label_print.html", daftar_buku=[buku])


@app.route("/buku/cetak-label-semua")
@login_required
def cetak_label_semua():
    kategori_id = request.args.get("kategori_id", "")
    db = get_db()
    query = """
        SELECT b.*, k.nama as kategori_nama 
        FROM buku b 
        LEFT JOIN kategori k ON b.kategori_id = k.id 
    """
    params = []
    if kategori_id:
        query += " WHERE b.kategori_id = ?"
        params.append(kategori_id)
    query += " ORDER BY b.rak ASC, b.kode ASC"
    daftar_buku = db.execute(query, params).fetchall()

    return render_template("label_print.html", daftar_buku=daftar_buku)


# -------------------------------------------------------------------------
# KELOLA KATEGORI
# -------------------------------------------------------------------------

@app.route("/kategori", methods=["GET", "POST"])
@login_required
def kategori_list():
    db = get_db()
    if request.method == "POST":
        nama = request.form.get("nama", "").strip()
        if nama:
            try:
                db.execute("INSERT INTO kategori (nama) VALUES (?)", (nama,))
                db.commit()
                flash(f"Kategori '{nama}' berhasil ditambahkan!", "success")
            except Exception:
                flash(f"Kategori '{nama}' sudah ada!", "danger")
        return redirect(url_for("kategori_list"))

    kategori = db.execute("""
        SELECT k.*, COUNT(b.id) as jumlah_buku, COALESCE(SUM(b.jumlah), 0) as total_eksemplar
        FROM kategori k
        LEFT JOIN buku b ON k.id = b.kategori_id
        GROUP BY k.id, k.nama
        ORDER BY k.nama ASC
    """).fetchall()

    return render_template("kategori_list.html", kategori=kategori)


@app.route("/kategori/<int:id>/edit", methods=["POST"])
@login_required
def kategori_edit(id):
    nama_baru = request.form.get("nama", "").strip()
    if nama_baru:
        db = get_db()
        try:
            db.execute("UPDATE kategori SET nama = ? WHERE id = ?", (nama_baru, id))
            db.commit()
            flash("Nama kategori berhasil diperbarui!", "success")
        except Exception:
            flash(f"Gagal memperbarui: nama kategori '{nama_baru}' mungkin sudah ada.", "danger")
    return redirect(url_for("kategori_list"))


@app.route("/kategori/<int:id>/hapus", methods=["POST"])
@login_required
def kategori_hapus(id):
    db = get_db()
    # Pindahkan buku yang memiliki kategori ini menjadi NULL (tanpa kategori)
    db.execute("UPDATE buku SET kategori_id = NULL WHERE kategori_id = ?", (id,))
    db.execute("DELETE FROM kategori WHERE id = ?", (id,))
    db.commit()
    flash("Kategori telah dihapus. Buku terkait kini dikelompokkan ke Tanpa Kategori.", "info")
    return redirect(url_for("kategori_list"))


# -------------------------------------------------------------------------
# ANGGOTA PERPUSTAKAAN
# -------------------------------------------------------------------------

@app.route("/anggota")
@login_required
def anggota_list():
    q = request.args.get("q", "").strip()
    db = get_db()
    query = "SELECT * FROM anggota WHERE 1=1"
    params = []
    if q:
        query += " AND (nama LIKE ? OR alamat LIKE ? OR no_hp LIKE ?)"
        params.extend([f"%{q}%", f"%{q}%", f"%{q}%"])
    query += " ORDER BY nama ASC"
    anggota = db.execute(query, params).fetchall()

    return render_template("anggota_list.html", anggota=anggota, q=q)


@app.route("/anggota/tambah", methods=["GET", "POST"])
@login_required
def anggota_tambah():
    if request.method == "POST":
        nama = request.form.get("nama", "").strip()
        alamat = request.form.get("alamat", "").strip()
        no_hp = request.form.get("no_hp", "").strip()

        if not nama:
            flash("Nama anggota wajib diisi!", "danger")
            return render_template("anggota_form.html", form_data=request.form, mode="tambah")

        db = get_db()
        db.execute("INSERT INTO anggota (nama, alamat, no_hp) VALUES (?, ?, ?)", (nama, alamat, no_hp))
        db.commit()
        flash(f"Anggota '{nama}' berhasil ditambahkan!", "success")
        return redirect(url_for("anggota_list"))

    return render_template("anggota_form.html", form_data={}, mode="tambah")


@app.route("/anggota/<int:id>/edit", methods=["GET", "POST"])
@login_required
def anggota_edit(id):
    db = get_db()
    anggota = db.execute("SELECT * FROM anggota WHERE id = ?", (id,)).fetchone()
    if not anggota:
        flash("Anggota tidak ditemukan!", "danger")
        return redirect(url_for("anggota_list"))

    if request.method == "POST":
        nama = request.form.get("nama", "").strip()
        alamat = request.form.get("alamat", "").strip()
        no_hp = request.form.get("no_hp", "").strip()

        if not nama:
            flash("Nama anggota wajib diisi!", "danger")
            return redirect(url_for("anggota_list", edit_id=id))

        db.execute("UPDATE anggota SET nama = ?, alamat = ?, no_hp = ? WHERE id = ?", (nama, alamat, no_hp, id))
        db.commit()
        flash(f"Data anggota '{nama}' berhasil diperbarui!", "success")
        return redirect(url_for("anggota_list"))

    return redirect(url_for("anggota_list", edit_id=id))


@app.route("/anggota/<int:id>/hapus", methods=["POST"])
@login_required
def anggota_hapus(id):
    db = get_db()
    # Cek apakah ada tanggungan pinjaman aktif
    aktif = db.execute("SELECT COUNT(*) FROM peminjaman WHERE anggota_id = ? AND status = 'dipinjam'", (id,)).fetchone()[0]
    if aktif > 0:
        flash("Anggota ini masih memiliki peminjaman buku yang belum dikembalikan!", "warning")
        return redirect(url_for("anggota_list"))

    db.execute("DELETE FROM anggota WHERE id = ?", (id,))
    db.commit()
    flash("Anggota berhasil dihapus.", "success")
    return redirect(url_for("anggota_list"))


# -------------------------------------------------------------------------
# PEMINJAMAN & PENGEMBALIAN BUKU
# -------------------------------------------------------------------------

DENDA_PER_HARI = int(os.environ.get("DENDA_PER_HARI", 1000))
MIN_STOK_PINJAM = 1  # Minimal harus ada 1 eksemplar untuk dipinjam (stok 1 tetap bisa dipinjam dengan warning)
STOK_TERBATAS_BATAS = 2  # Peringatan stok terbatas jika stok <= 2


def adjust_book_stock(db, buku_id, delta):
    """Menambah atau mengurangi stok buku secara aman."""
    if delta < 0:
        cur = db.execute(
            "UPDATE buku SET jumlah = jumlah + ? WHERE id = ? AND jumlah >= ?",
            (delta, buku_id, abs(delta)),
        )
        return cur.rowcount > 0
    cur = db.execute("UPDATE buku SET jumlah = jumlah + ? WHERE id = ?", (delta, buku_id))
    return cur.rowcount > 0


def hitung_keterlambatan(tgl_kembali_str, ref_date=None):
    """Menghitung jumlah hari terlambat dan estimasi denda warning dari tanggal jatuh tempo."""
    if not tgl_kembali_str:
        return 0, 0
    try:
        due_date = datetime.strptime(str(tgl_kembali_str)[:10], "%Y-%m-%d").date()
    except ValueError:
        return 0, 0
    today_date = ref_date or date.today()
    hari_terlambat = (today_date - due_date).days
    if hari_terlambat <= 0:
        return 0, 0
    return hari_terlambat, hari_terlambat * DENDA_PER_HARI


def format_rupiah(nominal):
    """Memformat angka bulat menjadi string Rupiah sederhana."""
    return f"Rp {nominal:,}".replace(",", ".")


def enrich_peminjaman_rows(rows, ref_date=None):
    """Memperkaya baris peminjaman dengan info hari terlambat & warning denda."""
    enriched = []
    for row in rows:
        item = dict(row)
        if item.get("status") == "dipinjam":
            hari, denda = hitung_keterlambatan(item.get("tgl_kembali"), ref_date=ref_date)
        else:
            hari, denda = 0, 0
        item["hari_terlambat"] = hari
        item["estimasi_denda"] = denda
        item["estimasi_denda_fmt"] = format_rupiah(denda) if denda > 0 else ""
        enriched.append(item)
    return enriched

def query_filtered_peminjaman(db, q="", status_filter="semua", tgl_dari="", tgl_sampai=""):
    """Mengambil data sirkulasi peminjaman terfilter beserta info keterlambatan."""
    query = """
        SELECT p.*, b.judul as buku_judul, b.kode as buku_kode,
               a.nama as anggota_nama, a.no_hp as anggota_hp
        FROM peminjaman p
        JOIN buku b ON p.buku_id = b.id
        JOIN anggota a ON p.anggota_id = a.id
        WHERE 1=1
    """
    params = []
    if status_filter in ["dipinjam", "kembali"]:
        query += " AND p.status = ?"
        params.append(status_filter)
    if q:
        like_q = f"%{q}%"
        query += """
            AND (
                b.judul LIKE ?
                OR b.kode LIKE ?
                OR a.nama LIKE ?
                OR COALESCE(a.no_hp, '') LIKE ?
                OR COALESCE(p.catatan, '') LIKE ?
                OR p.tgl_pinjam LIKE ?
                OR COALESCE(p.tgl_kembali, '') LIKE ?
            )
        """
        params.extend([like_q, like_q, like_q, like_q, like_q, like_q, like_q])
    if tgl_dari:
        query += " AND p.tgl_pinjam >= ?"
        params.append(tgl_dari)
    if tgl_sampai:
        query += " AND p.tgl_pinjam <= ?"
        params.append(tgl_sampai)

    query += " ORDER BY p.id DESC"
    rows = db.execute(query, params).fetchall()
    return enrich_peminjaman_rows(rows)


@app.route("/peminjaman")
@login_required
def peminjaman_list():
    status_filter = request.args.get("status", "dipinjam")
    if status_filter not in ["dipinjam", "kembali", "semua"]:
        status_filter = "dipinjam"
    q = request.args.get("q", "").strip()
    db = get_db()
    peminjaman = query_filtered_peminjaman(db, q=q, status_filter="semua")
    jumlah_terlambat = sum(1 for item in peminjaman if item["hari_terlambat"] > 0)
    today = date.today().strftime("%Y-%m-%d")

    return render_template(
        "peminjaman_list.html",
        peminjaman=peminjaman,
        status_filter=status_filter,
        q=q,
        today=today,
        jumlah_terlambat=jumlah_terlambat,
        denda_per_hari_fmt=format_rupiah(DENDA_PER_HARI),
    )


@app.route("/peminjaman/tambah", methods=["GET", "POST"])
@login_required
def peminjaman_tambah():
    db = get_db()
    if request.method == "POST":
        buku_id = request.form.get("buku_id")
        anggota_id = request.form.get("anggota_id")
        tgl_pinjam = request.form.get("tgl_pinjam", date.today().strftime("%Y-%m-%d"))
        tgl_kembali = request.form.get("tgl_kembali")
        catatan = request.form.get("catatan", "").strip()

        if not buku_id or not anggota_id or not tgl_kembali:
            flash("Semua kolom bertanda bintang wajib diisi!", "danger")
        else:
            buku = db.execute("SELECT id, judul, jumlah FROM buku WHERE id = ?", (buku_id,)).fetchone()
            if not buku:
                flash("Buku yang dipilih tidak ditemukan!", "danger")
            elif (buku["jumlah"] or 0) <= 0:
                flash(f"Buku '{buku['judul']}' tidak dapat dipinjam karena stok habis (0 eksemplar).", "danger")
            elif buku["jumlah"] < MIN_STOK_PINJAM:
                flash(
                    f"Buku '{buku['judul']}' tidak dapat dipinjam karena stok tinggal {buku['jumlah']} eksemplar "
                    f"(minimal harus tersisa 1 eksemplar di perpustakaan).",
                    "danger",
                )
            else:
                updated = adjust_book_stock(db, buku["id"], -1)
                if not updated:
                    flash(f"Stok buku '{buku['judul']}' tidak mencukupi untuk dipinjam.", "danger")
                else:
                    db.execute(
                        """INSERT INTO peminjaman (buku_id, anggota_id, tgl_pinjam, tgl_kembali, status, catatan)
                           VALUES (?, ?, ?, ?, 'dipinjam', ?)""",
                        (buku["id"], anggota_id, tgl_pinjam, tgl_kembali, catatan),
                    )
                    db.commit()
                    sisa_stok = buku["jumlah"] - 1
                    if sisa_stok == 0:
                        flash(
                            f"Pencatatan peminjaman '{buku['judul']}' disimpan. "
                            f"Warning stok terakhir: stok buku sekarang habis (0 eksemplar) sampai dikembalikan.",
                            "warning",
                        )
                    elif sisa_stok <= 1:
                        flash(
                            f"Pencatatan peminjaman '{buku['judul']}' disimpan. "
                            f"Warning stok terbatas: sisa stok sekarang tinggal {sisa_stok} eksemplar.",
                            "warning",
                        )
                    else:
                        flash(
                            f"Pencatatan peminjaman berhasil disimpan! Sisa stok '{buku['judul']}': {sisa_stok} eksemplar.",
                            "success",
                        )
                    return redirect(url_for("peminjaman_list"))

    daftar_buku = db.execute("SELECT id, kode, judul, jumlah FROM buku ORDER BY judul ASC").fetchall()
    daftar_anggota = db.execute("SELECT id, nama, no_hp FROM anggota ORDER BY nama ASC").fetchall()
    tgl_hari_ini = date.today().strftime("%Y-%m-%d")

    return render_template(
        "peminjaman_form.html",
        daftar_buku=daftar_buku,
        daftar_anggota=daftar_anggota,
        tgl_hari_ini=tgl_hari_ini,
        form_data=request.form if request.method == "POST" else {},
        min_stok_pinjam=MIN_STOK_PINJAM,
        stok_terbatas_batas=STOK_TERBATAS_BATAS,
    )


@app.route("/peminjaman/<int:id>/kembalikan", methods=["POST"])
@login_required
def peminjaman_kembalikan(id):
    db = get_db()
    p = db.execute(
        """SELECT p.*, b.judul as buku_judul
           FROM peminjaman p
           LEFT JOIN buku b ON p.buku_id = b.id
           WHERE p.id = ?""",
        (id,),
    ).fetchone()
    if p and p["status"] == "dipinjam":
        hari_terlambat, estimasi_denda = hitung_keterlambatan(p["tgl_kembali"])
        db.execute("UPDATE peminjaman SET status = 'kembali' WHERE id = ?", (id,))
        if p["buku_id"]:
            adjust_book_stock(db, p["buku_id"], 1)
        db.commit()
        buku_info = db.execute("SELECT jumlah FROM buku WHERE id = ?", (p["buku_id"],)).fetchone()
        stok_teks = f" Stok '{p['buku_judul']}' kini {buku_info['jumlah']} eksemplar." if buku_info else ""
        if hari_terlambat > 0:
            flash(
                f"Buku berhasil dikembalikan, namun tercatat terlambat {hari_terlambat} hari "
                f"(Warning denda keterlambatan: {format_rupiah(estimasi_denda)}).{stok_teks}",
                "warning",
            )
        else:
            flash(f"Buku telah berhasil ditandai sebagai dikembalikan!{stok_teks}", "success")
    else:
        flash("Data peminjaman tidak valid atau sudah dikembalikan.", "warning")
    return redirect(url_for("peminjaman_list"))


@app.route("/peminjaman/<int:id>/edit", methods=["POST"])
@login_required
def peminjaman_edit(id):
    tgl_kembali = request.form.get("tgl_kembali")
    catatan = request.form.get("catatan", "").strip()
    status = request.form.get("status", "dipinjam")
    if status not in ["dipinjam", "kembali"]:
        status = "dipinjam"

    db = get_db()
    existing = db.execute("SELECT * FROM peminjaman WHERE id = ?", (id,)).fetchone()
    if not existing:
        flash("Data peminjaman tidak ditemukan.", "danger")
        return redirect(url_for("peminjaman_list"))

    try:
        old_status = existing["status"]
        stok_warning_msg = None
        if old_status != status and existing["buku_id"]:
            if old_status == "dipinjam" and status == "kembali":
                adjust_book_stock(db, existing["buku_id"], 1)
            elif old_status == "kembali" and status == "dipinjam":
                buku = db.execute("SELECT id, judul, jumlah FROM buku WHERE id = ?", (existing["buku_id"],)).fetchone()
                if not buku or (buku["jumlah"] or 0) < MIN_STOK_PINJAM:
                    sisa = buku["jumlah"] if buku else 0
                    flash(
                        f"Status tidak dapat diubah ke Dipinjam karena stok '{buku['judul'] if buku else ''}' "
                        f"tersisa {sisa} eksemplar (minimal {MIN_STOK_PINJAM} eksemplar untuk dipinjam).",
                        "danger",
                    )
                    return redirect(url_for("peminjaman_list"))
                adjust_book_stock(db, existing["buku_id"], -1)
                sisa_baru = (buku["jumlah"] or 0) - 1
                if sisa_baru == 0:
                    stok_warning_msg = f"Warning stok terakhir: stok '{buku['judul']}' sekarang habis (0 eksemplar) sampai dikembalikan."

        db.execute(
            "UPDATE peminjaman SET tgl_kembali = ?, catatan = ?, status = ? WHERE id = ?",
            (tgl_kembali, catatan, status, id)
        )
        db.commit()
        if stok_warning_msg:
            flash(f"Data peminjaman berhasil diperbarui. {stok_warning_msg}", "warning")
        else:
            flash("Data peminjaman berhasil diperbarui!", "success")
    except Exception as e:
        db.rollback()
        flash(f"Gagal memperbarui peminjaman: {str(e)}", "danger")

    return redirect(url_for("peminjaman_list"))


BULAN_INDONESIA = [
    "", "Januari", "Februari", "Maret", "April", "Mei", "Juni",
    "Juli", "Agustus", "September", "Oktober", "November", "Desember",
]


def format_tanggal_indonesia(tgl_obj=None):
    """Memformat objek tanggal menjadi format formal Indonesia (contoh: 17 Desember 2026)."""
    d = tgl_obj or date.today()
    return f"{d.day} {BULAN_INDONESIA[d.month]} {d.year}"


def query_filtered_buku(db, q="", kategori_id="", stok_status="semua", rak="", order_by="kategori"):
    """Mengambil data buku terfilter untuk katalog maupun laporan formal."""
    query = """
        SELECT b.*, k.nama as kategori_nama
        FROM buku b
        LEFT JOIN kategori k ON b.kategori_id = k.id
        WHERE 1=1
    """
    params = []
    if q:
        like_q = f"%{q}%"
        query += (
            " AND (b.judul LIKE ? OR b.kode LIKE ? OR COALESCE(b.pengarang, '') LIKE ?"
            " OR COALESCE(b.penerbit, '') LIKE ? OR COALESCE(b.rak, '') LIKE ?"
            " OR COALESCE(b.isbn, '') LIKE ? OR COALESCE(b.deskripsi, '') LIKE ?)"
        )
        params.extend([like_q, like_q, like_q, like_q, like_q, like_q, like_q])
    if kategori_id:
        query += " AND b.kategori_id = ?"
        params.append(kategori_id)
    if rak:
        query += " AND b.rak = ?"
        params.append(rak)
    if stok_status == "tersedia":
        query += " AND COALESCE(b.jumlah, 0) >= ?"
        params.append(MIN_STOK_PINJAM)
    elif stok_status == "terbatas":
        query += " AND COALESCE(b.jumlah, 0) > 0 AND COALESCE(b.jumlah, 0) <= ?"
        params.append(STOK_TERBATAS_BATAS)
    elif stok_status == "habis":
        query += " AND COALESCE(b.jumlah, 0) <= 0"
    if order_by == "judul":
        query += " ORDER BY b.judul ASC"
    else:
        query += " ORDER BY COALESCE(k.nama, 'Umum') ASC, b.kode ASC"
    return db.execute(query, params).fetchall()


# -------------------------------------------------------------------------
# LAPORAN RESMI PERPUSTAKAAN
# -------------------------------------------------------------------------

@app.route("/laporan/buku")
@login_required
def laporan_buku():
    q = request.args.get("q", "").strip()
    kategori_id = request.args.get("kategori_id", "").strip()
    stok_status = request.args.get("stok_status", "semua").strip()
    if stok_status not in ["semua", "tersedia", "terbatas", "habis"]:
        stok_status = "semua"

    db = get_db()
    buku = query_filtered_buku(db, q=q, kategori_id=kategori_id, stok_status=stok_status)
    kategori = db.execute("SELECT * FROM kategori ORDER BY nama ASC").fetchall()

    kategori_nama_aktif = "Semua Kategori"
    if kategori_id:
        kat_row = db.execute("SELECT nama FROM kategori WHERE id = ?", (kategori_id,)).fetchone()
        if kat_row:
            kategori_nama_aktif = kat_row["nama"]

    stok_label_map = {
        "semua": "Semua Kondisi Stok",
        "tersedia": "Dapat Dipinjam (>= 2 eks)",
        "terbatas": "Stok Terbatas (1 - 2 eks)",
        "habis": "Stok Habis (0 eks)",
    }

    total_eksemplar = sum((b["jumlah"] or 0) for b in buku)
    jumlah_habis = sum(1 for b in buku if (b["jumlah"] or 0) <= 0)
    jumlah_terbatas = sum(1 for b in buku if 0 < (b["jumlah"] or 0) <= STOK_TERBATAS_BATAS)

    return render_template(
        "laporan_buku.html",
        buku=buku,
        kategori=kategori,
        q=q,
        kategori_id=kategori_id,
        stok_status=stok_status,
        kategori_nama_aktif=kategori_nama_aktif,
        stok_label_aktif=stok_label_map[stok_status],
        total_eksemplar=total_eksemplar,
        jumlah_habis=jumlah_habis,
        jumlah_terbatas=jumlah_terbatas,
        tanggal_cetak=format_tanggal_indonesia(),
    )


@app.route("/laporan/buku/excel")
@login_required
def laporan_buku_excel():
    q = request.args.get("q", "").strip()
    kategori_id = request.args.get("kategori_id", "").strip()
    stok_status = request.args.get("stok_status", "semua").strip()
    if stok_status not in ["semua", "tersedia", "terbatas", "habis"]:
        stok_status = "semua"

    db = get_db()
    buku = query_filtered_buku(db, q=q, kategori_id=kategori_id, stok_status=stok_status)
    excel_stream = excel_utils.export_buku_to_excel(buku)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M")
    filename = f"laporan_data_buku_gunungpati_{timestamp}.xlsx"

    return send_file(
        excel_stream,
        as_attachment=True,
        download_name=filename,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


SIRKULASI_REPORT_META = {
    "semua": {
        "judul": "Laporan Peminjaman Buku Perpustakaan",
        "subjudul": "Rekapitulasi Seluruh Transaksi Peminjaman & Pengembalian",
        "label": "Semua Peminjaman (Riwayat Lengkap)",
        "file_slug": "laporan_peminjaman_buku",
    },
    "kembali": {
        "judul": "Laporan Buku Sudah Dikembalikan",
        "subjudul": "Daftar Transaksi Peminjaman yang Telah Dikembalikan",
        "label": "Buku Sudah Dikembalikan",
        "file_slug": "laporan_sudah_dikembalikan",
    },
    "dipinjam": {
        "judul": "Laporan Buku yang Belum Dikembalikan",
        "subjudul": "Daftar Buku Sedang Dipinjam / Belum Kembali ke Perpustakaan",
        "label": "Buku Belum Dikembalikan",
        "file_slug": "laporan_belum_dikembalikan",
    },
}


def resolve_jenis_sirkulasi(raw_jenis):
    """Menormalisasi parameter jenis laporan sirkulasi."""
    mapping = {
        "semua": "semua",
        "peminjaman": "semua",
        "kembali": "kembali",
        "dikembalikan": "kembali",
        "dipinjam": "dipinjam",
        "belum_kembali": "dipinjam",
        "belum_dikembalikan": "dipinjam",
    }
    return mapping.get((raw_jenis or "").strip().lower(), "semua")


@app.route("/laporan/sirkulasi")
@login_required
def laporan_sirkulasi():
    jenis = resolve_jenis_sirkulasi(request.args.get("jenis", "semua"))
    q = request.args.get("q", "").strip()
    tgl_dari = request.args.get("tgl_dari", "").strip()
    tgl_sampai = request.args.get("tgl_sampai", "").strip()

    db = get_db()
    semua_terfilter = query_filtered_peminjaman(db, q=q, status_filter="semua", tgl_dari=tgl_dari, tgl_sampai=tgl_sampai)
    if jenis == "semua":
        peminjaman = semua_terfilter
    else:
        peminjaman = [item for item in semua_terfilter if item["status"] == jenis]

    total_belum_kembali = sum(1 for item in semua_terfilter if item["status"] == "dipinjam")
    total_sudah_kembali = sum(1 for item in semua_terfilter if item["status"] == "kembali")
    total_terlambat = sum(1 for item in peminjaman if item["hari_terlambat"] > 0)

    return render_template(
        "laporan_sirkulasi.html",
        peminjaman=peminjaman,
        jenis=jenis,
        report_meta=SIRKULASI_REPORT_META[jenis],
        q=q,
        tgl_dari=tgl_dari,
        tgl_sampai=tgl_sampai,
        total_semua=len(semua_terfilter),
        total_belum_kembali=total_belum_kembali,
        total_sudah_kembali=total_sudah_kembali,
        total_terlambat=total_terlambat,
        tanggal_cetak=format_tanggal_indonesia(),
    )


@app.route("/laporan/sirkulasi/excel")
@login_required
def laporan_sirkulasi_excel():
    jenis = resolve_jenis_sirkulasi(request.args.get("jenis", "semua"))
    q = request.args.get("q", "").strip()
    tgl_dari = request.args.get("tgl_dari", "").strip()
    tgl_sampai = request.args.get("tgl_sampai", "").strip()

    db = get_db()
    peminjaman = query_filtered_peminjaman(db, q=q, status_filter=jenis, tgl_dari=tgl_dari, tgl_sampai=tgl_sampai)
    meta = SIRKULASI_REPORT_META[jenis]
    excel_stream = excel_utils.export_peminjaman_to_excel(peminjaman, sheet_title=meta["label"])
    timestamp = datetime.now().strftime("%Y%m%d_%H%M")
    filename = f"{meta['file_slug']}_{timestamp}.xlsx"

    return send_file(
        excel_stream,
        as_attachment=True,
        download_name=filename,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


# -------------------------------------------------------------------------
# IMPORT & EXPORT EXCEL
# -------------------------------------------------------------------------

@app.route("/import-export")
@login_required
def import_export():
    return render_template("import_export.html")


@app.route("/template-excel")
@login_required
def download_template_excel():
    excel_stream = excel_utils.generate_template()
    return send_file(
        excel_stream,
        as_attachment=True,
        download_name="template_import_buku_gunungpati.xlsx",
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )


@app.route("/export-excel")
@login_required
def export_excel():
    db = get_db()
    buku_list = db.execute("""
        SELECT b.*, k.nama as kategori_nama 
        FROM buku b 
        LEFT JOIN kategori k ON b.kategori_id = k.id 
        ORDER BY b.kode ASC
    """).fetchall()

    excel_stream = excel_utils.export_buku_to_excel(buku_list)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M")
    filename = f"daftar_buku_perpustakaan_gunungpati_{timestamp}.xlsx"

    return send_file(
        excel_stream,
        as_attachment=True,
        download_name=filename,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )


@app.route("/import-excel", methods=["POST"])
@login_required
def import_excel():
    if "file" not in request.files:
        flash("Silakan pilih file Excel (.xlsx) atau CSV terlebih dahulu!", "danger")
        return redirect(url_for("import_export"))

    file = request.files["file"]
    if file.filename == "":
        flash("Tidak ada file yang dipilih!", "danger")
        return redirect(url_for("import_export"))

    db = get_db()
    result = excel_utils.import_buku_from_file(file, db)

    if result["success_count"] > 0:
        flash(f"Sukses mengimpor {result['success_count']} data buku!", "success")

    if result["skipped_count"] > 0:
        flash(f"Perhatian: {result['skipped_count']} data dilewati karena kode duplikat atau kolom wajib kosong.", "warning")

    return render_template("import_export.html", import_result=result)


# -------------------------------------------------------------------------
# BACKUP & RESTORE DATABASE
# -------------------------------------------------------------------------

@app.route("/backup")
@login_required
def backup_page():
    backups = list_backups()
    db_size = 0
    if os.path.exists(DB_PATH):
        db_size = round(os.path.getsize(DB_PATH) / 1024, 2)
    return render_template("backup.html", backups=backups, db_size=db_size)


@app.route("/backup/buat", methods=["POST"])
@login_required
def backup_buat():
    try:
        filename = create_backup()
        flash(f"Cadangan database berhasil dibuat: '{filename}'. Data Anda aman!", "success")
    except Exception as e:
        flash(f"Gagal membuat backup: {str(e)}", "danger")
    return redirect(url_for("backup_page"))


@app.route("/backup/download/<filename>")
@login_required
def backup_download(filename):
    file_path = resolve_safe_backup_path(filename, backup_dir=BACKUP_DIR)
    if not file_path:
        flash("Nama file backup tidak valid. Pilih berkas langsung dari daftar cadangan.", "danger")
        return redirect(url_for("backup_page"))
    if os.path.exists(file_path):
        return send_file(file_path, as_attachment=True)
    flash("File backup tidak ditemukan. Muat ulang halaman daftar cadangan.", "danger")
    return redirect(url_for("backup_page"))


@app.route("/backup/restore/<filename>", methods=["POST"])
@login_required
def backup_pulihkan(filename):
    safe_path = resolve_safe_backup_path(filename, backup_dir=BACKUP_DIR)
    if not safe_path:
        flash("Nama file backup tidak valid. Pilih berkas langsung dari daftar cadangan.", "danger")
        return redirect(url_for("backup_page"))
    safe_name = os.path.basename(safe_path)
    success = restore_backup(safe_name)
    if success:
        flash(f"Database berhasil dipulihkan dari cadangan '{safe_name}'.", "success")
    else:
        flash("Gagal memulihkan database. File tidak ditemukan.", "danger")
    return redirect(url_for("backup_page"))


@app.route("/backup/upload-restore", methods=["POST"])
@login_required
def backup_upload_restore():
    if "backup_file" not in request.files:
        flash("Pilih file database (.db) terlebih dahulu!", "danger")
        return redirect(url_for("backup_page"))

    file = request.files["backup_file"]
    orig_name = secure_filename(file.filename or "")
    if not orig_name.lower().endswith(".db"):
        flash("File harus berformat SQLite Database (.db)!", "danger")
        return redirect(url_for("backup_page"))

    # Simpan sementara ke folder backup lalu validasi struktur SQLite sebelum restore
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    target_name = f"uploaded_{timestamp}_{orig_name}"
    target_path = os.path.join(BACKUP_DIR, target_name)
    file.save(target_path)

    if not is_valid_siperpus_db(target_path):
        try:
            os.remove(target_path)
        except OSError:
            pass
        flash("File .db tidak valid atau bukan database SIPERPUS Gunungpati!", "danger")
        return redirect(url_for("backup_page"))

    restore_backup(target_name)
    flash(f"Database berhasil dipulihkan dari file '{orig_name}'.", "success")
    return redirect(url_for("backup_page"))


# -------------------------------------------------------------------------
# RUNNER
# -------------------------------------------------------------------------

PORT = int(os.environ.get("PORT", 5050))


def start_browser(port):
    webbrowser.open(f"http://127.0.0.1:{port}")


def find_available_port(preferred_port):
    """Gunakan preferred_port jika tersedia, atau cari port bebas otomatis."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        if sock.connect_ex(("127.0.0.1", preferred_port)) != 0:
            return preferred_port
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def run_web_mode():
    print("\n" + "="*60)
    print(" SIPERPUS - PERPUSTAKAAN KELURAHAN GUNUNGPATI (Mode Web) ")
    print(f" Aplikasi berjalan di: http://127.0.0.1:{PORT}")
    print(" Tekan CTRL+C di terminal ini untuk mematikan aplikasi.")
    print("="*60 + "\n")
    threading.Timer(1.2, start_browser, args=(PORT,)).start()
    app.run(host="127.0.0.1", port=PORT, debug=False)


class DesktopApi:
    """Bridge JS->Python agar unduhan file di jendela desktop tetap membawa session login."""

    def __init__(self):
        self._window = None

    def set_window(self, window):
        self._window = window

    def save_file_base64(self, filename, b64_data):
        if not self._window:
            return {"ok": False, "error": "Jendela aplikasi belum siap."}
        import webview

        _debug_logger.info("DesktopApi.save_file_base64 START filename=%s b64_len=%s", filename, len(b64_data or ""))
        safe_name = os.path.basename(filename or "unduhan.xlsx")
        ext = os.path.splitext(safe_name)[1].lower()
        if ext == ".xlsx":
            file_types = ("Excel Workbook (*.xlsx)",)
        elif ext == ".db":
            file_types = ("SQLite Database (*.db)",)
        else:
            file_types = ("All files (*.*)",)

        downloads_dir = os.path.expanduser("~/Downloads")
        initial_dir = downloads_dir if os.path.isdir(downloads_dir) else ""
        target = None
        try:
            target = self._window.create_file_dialog(
                webview.FileDialog.SAVE,
                directory=initial_dir,
                save_filename=safe_name,
                file_types=file_types,
            )
        except Exception as exc:
            _debug_logger.exception("Save dialog error: %s", exc)
            try:
                log_path = os.path.join(database.DATA_DIR, "desktop_error.log")
                with open(log_path, "a", encoding="utf-8") as f:
                    f.write(f"[{datetime.now().isoformat()}] Save dialog error:\n{traceback.format_exc()}\n")
            except Exception:
                pass
            return {"ok": False, "error": f"Tidak dapat membuka dialog simpan: {exc}"}

        if not target:
            _debug_logger.info("DesktopApi.save_file_base64 CANCELLED")
            return {"ok": False, "cancelled": True}

        save_path = target[0] if isinstance(target, (list, tuple)) else target
        if ext and not save_path.lower().endswith(ext):
            save_path = f"{save_path}{ext}"

        raw_bytes = base64.b64decode(b64_data)
        with open(save_path, "wb") as f:
            f.write(raw_bytes)
        _debug_logger.info("DesktopApi.save_file_base64 OK path=%s bytes=%s", save_path, len(raw_bytes))
        return {"ok": True, "path": save_path}


def _apply_macos_dock_icon(icon_path):
    """Mengatur icon Dock macOS saat aplikasi dijalankan lewat Python/pywebview."""
    if sys.platform != "darwin" or not icon_path or not os.path.exists(icon_path):
        return
    try:
        from AppKit import NSApplication, NSImage
        from PyObjCTools import AppHelper

        def _set_icon():
            image = NSImage.alloc().initWithContentsOfFile_(icon_path)
            if image:
                NSApplication.sharedApplication().setApplicationIconImage_(image)

        AppHelper.callAfter(_set_icon)
    except Exception:
        pass


def run_desktop_mode():
    _setup_debug_logging()
    _debug_logger.info("run_desktop_mode() entering")
    import webview
    from werkzeug.serving import make_server

    server_port = find_available_port(PORT)
    _debug_logger.info("Starting Flask server on 127.0.0.1:%s", server_port)
    server = make_server("127.0.0.1", server_port, app, threaded=True)
    server_thread = threading.Thread(target=server.serve_forever, name="FlaskServer", daemon=True)
    server_thread.start()

    icon_name = "app-icon.ico" if sys.platform == "win32" else "app-icon.png"
    icon_path = os.path.join(app.static_folder, "img", icon_name)
    if not os.path.exists(icon_path):
        icon_path = None
    _debug_logger.info("Resolved icon_path=%s", icon_path)

    # Pastikan folder cache WebView2 di Windows selalu dapat ditulis
    storage_path = None
    try:
        candidate_cache = os.path.join(database.DATA_DIR, "webview_cache")
        os.makedirs(candidate_cache, exist_ok=True)
        storage_path = candidate_cache
    except Exception as exc:
        _debug_logger.exception("Failed to prepare storage_path: %s", exc)
        storage_path = None
    _debug_logger.info("Resolved storage_path=%s", storage_path)

    webview.settings["ALLOW_DOWNLOADS"] = True
    api = DesktopApi()
    window = webview.create_window(
        title="SIPERPUS - Perpustakaan Kelurahan Gunungpati",
        url=f"http://127.0.0.1:{server_port}",
        js_api=api,
        width=1280,
        height=820,
        min_size=(960, 640),
        text_select=True,
    )
    api.set_window(window)

    def _on_started():
        _debug_logger.info("pywebview started callback fired")
        _apply_macos_dock_icon(icon_path)

    try:
        _debug_logger.info("Calling webview.start()")
        webview.start(
            func=_on_started,
            private_mode=False,
            storage_path=storage_path,
            icon=icon_path if sys.platform != "win32" else None,
        )
        _debug_logger.info("webview.start() returned normally")
    except Exception as exc:
        _debug_logger.exception("webview.start() raised exception: %s", exc)
        raise
    finally:
        try:
            faulthandler.cancel_dump_traceback_later()
        except Exception:
            pass
        _debug_logger.info("Shutting down Flask server")
        server.shutdown()


if __name__ == "__main__":
    use_web = "--web" in sys.argv or os.environ.get("SIPERPUS_MODE") == "web"
    if use_web:
        run_web_mode()
    else:
        try:
            run_desktop_mode()
        except Exception as exc:
            # Jika webview tidak terpasang atau WebView2 belum tersedia di Windows,
            # catat pesan diagnostik dan fallback ke mode browser agar aplikasi tetap jalan.
            try:
                log_path = os.path.join(database.DATA_DIR, "desktop_error.log")
                with open(log_path, "a", encoding="utf-8") as f:
                    f.write(f"[{datetime.now().isoformat()}] Desktop mode fallback:\n{traceback.format_exc()}\n")
            except Exception:
                pass
            print(f"Info: Membuka mode web browser ({type(exc).__name__}: {exc})")
            run_web_mode()
