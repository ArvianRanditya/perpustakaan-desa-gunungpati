import os
import sys
import socket
import sqlite3
import shutil
import threading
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

import database
from database import create_backup, list_backups, restore_backup, BACKUP_DIR, DB_PATH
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
app.config["TEMPLATES_AUTO_RELOAD"] = True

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


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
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
            flash(f"Selamat datang, {user['username']}! Anda berhasil masuk.", "success")
            return redirect(url_for("dashboard"))
        else:
            flash("Nama Pengguna atau Kata Sandi salah!", "danger")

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
            flash("Konfirmasi kata sandi baru tidak cocok!", "danger")
            return redirect(url_for("ganti_password"))

        if len(password_baru) < 4:
            flash("Kata sandi baru minimal 4 karakter!", "warning")
            return redirect(url_for("ganti_password"))

        db = get_db()
        user = db.execute("SELECT * FROM users WHERE id = ?", (session["user_id"],)).fetchone()
        if not user or not verify_user_or_master_password(user["password_hash"], password_lama):
            flash("Kata sandi lama Anda salah!", "danger")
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
    peminjaman_aktif = db.execute("""
        SELECT p.*, b.judul as buku_judul, b.kode as buku_kode, a.nama as anggota_nama, a.no_hp
        FROM peminjaman p
        JOIN buku b ON p.buku_id = b.id
        JOIN anggota a ON p.anggota_id = a.id
        WHERE p.status = 'dipinjam'
        ORDER BY p.tgl_kembali ASC LIMIT 5
    """).fetchall()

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

@app.route("/buku")
@login_required
def buku_list():
    q = request.args.get("q", "").strip()
    kategori_id = request.args.get("kategori_id", "").strip()
    rak = request.args.get("rak", "").strip()

    db = get_db()
    query = """
        SELECT b.*, k.nama as kategori_nama 
        FROM buku b 
        LEFT JOIN kategori k ON b.kategori_id = k.id 
        WHERE 1=1
    """
    params = []

    if q:
        query += " AND (b.judul LIKE ? OR b.pengarang LIKE ? OR b.penerbit LIKE ? OR b.kode LIKE ?)"
        wildcard = f"%{q}%"
        params.extend([wildcard, wildcard, wildcard, wildcard])

    if kategori_id:
        query += " AND b.kategori_id = ?"
        params.append(kategori_id)

    if rak:
        query += " AND b.rak = ?"
        params.append(rak)

    query += " ORDER BY b.judul ASC"
    buku = db.execute(query, params).fetchall()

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
        kode = request.form.get("kode", "").strip().upper()
        judul = request.form.get("judul", "").strip()
        pengarang = request.form.get("pengarang", "").strip()
        penerbit = request.form.get("penerbit", "").strip()
        tahun = request.form.get("tahun", "").strip()
        kategori_id = request.form.get("kategori_id", "").strip()
        jumlah = request.form.get("jumlah", "1").strip()
        rak = request.form.get("rak", "").strip()

        if not kode or not judul:
            flash("Kode Buku dan Judul Buku wajib diisi!", "danger")
            kategori_list = db.execute("SELECT * FROM kategori ORDER BY nama ASC").fetchall()
            return render_template("buku_form.html", kategori_list=kategori_list, form_data=request.form, mode="tambah")

        # Cek keunikan kode
        cek_kode = db.execute("SELECT id FROM buku WHERE kode = ?", (kode,)).fetchone()
        if cek_kode:
            flash(f"Kode Buku '{kode}' sudah digunakan oleh buku lain! Harap gunakan kode unik.", "danger")
            kategori_list = db.execute("SELECT * FROM kategori ORDER BY nama ASC").fetchall()
            return render_template("buku_form.html", kategori_list=kategori_list, form_data=request.form, mode="tambah")

        try:
            db.execute(
                """INSERT INTO buku (kode, judul, pengarang, penerbit, tahun, kategori_id, jumlah, rak)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    kode,
                    judul,
                    pengarang if pengarang else None,
                    penerbit if penerbit else None,
                    int(tahun) if tahun.isdigit() else None,
                    int(kategori_id) if kategori_id.isdigit() else None,
                    int(jumlah) if jumlah.isdigit() else 1,
                    rak if rak else None
                )
            )
            db.commit()
            flash(f"Buku '{judul}' ({kode}) berhasil ditambahkan!", "success")
            return redirect(url_for("buku_list"))
        except Exception as e:
            flash(f"Gagal menyimpan data: {str(e)}", "danger")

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
        flash("Buku tidak ditemukan!", "danger")
        return redirect(url_for("buku_list"))

    if request.method == "POST":
        kode = request.form.get("kode", "").strip().upper()
        judul = request.form.get("judul", "").strip()
        pengarang = request.form.get("pengarang", "").strip()
        penerbit = request.form.get("penerbit", "").strip()
        tahun = request.form.get("tahun", "").strip()
        kategori_id = request.form.get("kategori_id", "").strip()
        jumlah = request.form.get("jumlah", "1").strip()
        rak = request.form.get("rak", "").strip()

        if not kode or not judul:
            flash("Kode Buku dan Judul Buku wajib diisi!", "danger")
            return redirect(url_for("buku_list", edit_id=id))

        # Cek keunikan kode jika diganti
        cek_kode = db.execute("SELECT id FROM buku WHERE kode = ? AND id != ?", (kode, id)).fetchone()
        if cek_kode:
            flash(f"Kode Buku '{kode}' sudah dipakai oleh buku lain!", "danger")
            return redirect(url_for("buku_list", edit_id=id))

        try:
            db.execute(
                """UPDATE buku 
                   SET kode = ?, judul = ?, pengarang = ?, penerbit = ?, tahun = ?, kategori_id = ?, jumlah = ?, rak = ?
                   WHERE id = ?""",
                (
                    kode,
                    judul,
                    pengarang if pengarang else None,
                    penerbit if penerbit else None,
                    int(tahun) if tahun.isdigit() else None,
                    int(kategori_id) if kategori_id.isdigit() else None,
                    int(jumlah) if jumlah.isdigit() else 1,
                    rak if rak else None,
                    id
                )
            )
            db.commit()
            flash(f"Data buku '{judul}' berhasil diperbarui!", "success")
        except Exception as e:
            flash(f"Gagal memperbarui data: {str(e)}", "danger")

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

@app.route("/peminjaman")
@login_required
def peminjaman_list():
    status_filter = request.args.get("status", "dipinjam")
    db = get_db()
    query = """
        SELECT p.*, b.judul as buku_judul, b.kode as buku_kode, 
               a.nama as anggota_nama, a.no_hp as anggota_hp
        FROM peminjaman p
        JOIN buku b ON p.buku_id = b.id
        JOIN anggota a ON p.anggota_id = a.id
        ORDER BY p.id DESC
    """
    peminjaman = db.execute(query).fetchall()
    today = date.today().strftime("%Y-%m-%d")

    return render_template("peminjaman_list.html", peminjaman=peminjaman, status_filter=status_filter, today=today)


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
            db.execute(
                """INSERT INTO peminjaman (buku_id, anggota_id, tgl_pinjam, tgl_kembali, status, catatan)
                   VALUES (?, ?, ?, ?, 'dipinjam', ?)""",
                (buku_id, anggota_id, tgl_pinjam, tgl_kembali, catatan)
            )
            db.commit()
            flash("Pencatatan peminjaman berhasil disimpan!", "success")
            return redirect(url_for("peminjaman_list"))

    daftar_buku = db.execute("SELECT id, kode, judul, jumlah FROM buku ORDER BY judul ASC").fetchall()
    daftar_anggota = db.execute("SELECT id, nama, no_hp FROM anggota ORDER BY nama ASC").fetchall()
    tgl_hari_ini = date.today().strftime("%Y-%m-%d")

    return render_template(
        "peminjaman_form.html",
        daftar_buku=daftar_buku,
        daftar_anggota=daftar_anggota,
        tgl_hari_ini=tgl_hari_ini
    )


@app.route("/peminjaman/<int:id>/kembalikan", methods=["POST"])
@login_required
def peminjaman_kembalikan(id):
    db = get_db()
    p = db.execute("SELECT * FROM peminjaman WHERE id = ?", (id,)).fetchone()
    if p and p["status"] == "dipinjam":
        db.execute("UPDATE peminjaman SET status = 'kembali' WHERE id = ?", (id,))
        db.commit()
        flash("Buku telah berhasil ditandai sebagai dikembalikan!", "success")
    else:
        flash("Data peminjaman tidak valid atau sudah dikembalikan.", "warning")
    return redirect(url_for("peminjaman_list"))


@app.route("/peminjaman/<int:id>/edit", methods=["POST"])
@login_required
def peminjaman_edit(id):
    tgl_kembali = request.form.get("tgl_kembali")
    catatan = request.form.get("catatan", "").strip()
    status = request.form.get("status", "dipinjam")

    db = get_db()
    try:
        db.execute(
            "UPDATE peminjaman SET tgl_kembali = ?, catatan = ?, status = ? WHERE id = ?",
            (tgl_kembali, catatan, status, id)
        )
        db.commit()
        flash("Data peminjaman berhasil diperbarui!", "success")
    except Exception as e:
        flash(f"Gagal memperbarui peminjaman: {str(e)}", "danger")

    return redirect(url_for("peminjaman_list"))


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
    file_path = os.path.join(BACKUP_DIR, filename)
    if os.path.exists(file_path):
        return send_file(file_path, as_attachment=True)
    flash("File backup tidak ditemukan!", "danger")
    return redirect(url_for("backup_page"))


@app.route("/backup/restore/<filename>", methods=["POST"])
@login_required
def backup_pulihkan(filename):
    success = restore_backup(filename)
    if success:
        flash(f"Database berhasil dipulihkan dari cadangan '{filename}'.", "success")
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
    if not file.filename.endswith(".db"):
        flash("File harus berformat SQLite Database (.db)!", "danger")
        return redirect(url_for("backup_page"))

    # Simpan ke folder backup
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    target_name = f"uploaded_{timestamp}_{file.filename}"
    target_path = os.path.join(BACKUP_DIR, target_name)
    file.save(target_path)

    # Pulihkan dari file ini
    restore_backup(target_name)
    flash(f"Database berhasil dipulihkan dari file '{file.filename}'.", "success")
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


def run_desktop_mode():
    import webview
    from werkzeug.serving import make_server

    server_port = find_available_port(PORT)
    server = make_server("127.0.0.1", server_port, app, threaded=True)
    server_thread = threading.Thread(target=server.serve_forever, daemon=True)
    server_thread.start()

    webview.settings["ALLOW_DOWNLOADS"] = True
    webview.create_window(
        title="SIPERPUS - Perpustakaan Kelurahan Gunungpati",
        url=f"http://127.0.0.1:{server_port}",
        width=1280,
        height=820,
        min_size=(960, 640),
        text_select=True,
    )
    try:
        webview.start(private_mode=False)
    finally:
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
