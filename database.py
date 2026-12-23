import os
import sys
import sqlite3
import shutil
from datetime import datetime, date, timedelta
from werkzeug.security import generate_password_hash

if getattr(sys, "frozen", False):
    # Saat dijalankan sebagai .exe (PyInstaller), simpan data & backup di sebelah file .exe
    BASE_DIR = os.path.dirname(os.path.abspath(sys.executable))
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))

DATA_DIR = os.path.join(BASE_DIR, "data")
BACKUP_DIR = os.path.join(BASE_DIR, "backup")
DB_PATH = os.path.join(DATA_DIR, "perpustakaan.db")

os.makedirs(DATA_DIR, exist_ok=True)
os.makedirs(BACKUP_DIR, exist_ok=True)


def get_standalone_db():
    """Mengembalikan koneksi SQLite langsung (untuk background/scripts)."""
    conn = sqlite3.connect(DB_PATH, timeout=10.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    """Menginisialisasi tabel database dan data awal jika belum ada."""
    conn = get_standalone_db()
    try:
        cursor = conn.cursor()

        # 1. Tabel Kategori
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS kategori (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nama TEXT NOT NULL UNIQUE
            );
        """)

        # 2. Tabel Buku
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS buku (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                kode TEXT NOT NULL UNIQUE,
                judul TEXT NOT NULL,
                pengarang TEXT,
                penerbit TEXT,
                tahun INTEGER,
                kategori_id INTEGER,
                jumlah INTEGER DEFAULT 1,
                rak TEXT,
                isbn TEXT,
                deskripsi TEXT,
                FOREIGN KEY (kategori_id) REFERENCES kategori(id) ON DELETE SET NULL
            );
        """)

        # Migrasi ringan untuk database lama yang belum memiliki kolom isbn/deskripsi
        existing_cols = {row["name"] for row in cursor.execute("PRAGMA table_info(buku)").fetchall()}
        if "isbn" not in existing_cols:
            cursor.execute("ALTER TABLE buku ADD COLUMN isbn TEXT")
        if "deskripsi" not in existing_cols:
            cursor.execute("ALTER TABLE buku ADD COLUMN deskripsi TEXT")

        # 3. Tabel Users
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL
            );
        """)

        # 4. Tabel Anggota
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS anggota (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nama TEXT NOT NULL,
                alamat TEXT,
                no_hp TEXT
            );
        """)

        # 5. Tabel Peminjaman
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS peminjaman (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                buku_id INTEGER,
                anggota_id INTEGER,
                tgl_pinjam DATE NOT NULL,
                tgl_kembali DATE,
                status TEXT DEFAULT 'dipinjam',
                catatan TEXT,
                FOREIGN KEY (buku_id) REFERENCES buku(id) ON DELETE CASCADE,
                FOREIGN KEY (anggota_id) REFERENCES anggota(id) ON DELETE CASCADE
            );
        """)

        # Seed akun default admin jika belum ada
        cursor.execute("SELECT COUNT(*) FROM users")
        if cursor.fetchone()[0] == 0:
            default_password = generate_password_hash("admin123")
            cursor.execute(
                "INSERT INTO users (username, password_hash) VALUES (?, ?)",
                ("admin", default_password)
            )

        # Seed kategori awal sesuai kebutuhan perpustakaan kelurahan jika kosong
        cursor.execute("SELECT COUNT(*) FROM kategori")
        if cursor.fetchone()[0] == 0:
            kategori_awal = [
                ("Fiksi & Sastra",),
                ("Agama & Budi Pekerti",),
                ("Pertanian & Peternakan",),
                ("UMKM & Keterampilan",),
                ("Kesehatan & Keluarga",),
                ("Buku Anak & Dongeng",),
                ("Pendidikan & Pengetahuan Umum",),
                ("Sejarah & Budaya Jawa",),
            ]
            cursor.executemany("INSERT INTO kategori (nama) VALUES (?)", kategori_awal)

        # Seed koleksi buku lapangan (termasuk variasi stok aman, stok terbatas=2, sisa 1, dan habis=0)
        cursor.execute("SELECT COUNT(*) FROM buku")
        if cursor.fetchone()[0] == 0:
            cursor.execute("SELECT id, nama FROM kategori")
            kat_map = {row["nama"]: row["id"] for row in cursor.fetchall()}

            buku_awal = [
                ("BK-001", "Laskar Pelangi", "Andrea Hirata", "Bentang Pustaka", 2005, kat_map.get("Fiksi & Sastra"), 4, "Rak A-1"),
                ("BK-002", "Bumi Manusia", "Pramoedya Ananta Toer", "Lentera Dipantara", 2005, kat_map.get("Fiksi & Sastra"), 2, "Rak A-1"),
                ("BK-003", "Ensiklopedia Sains Anak Nusantara", "Dr. H. Siswanto", "Erlangga", 2021, kat_map.get("Buku Anak & Dongeng"), 4, "Rak C-1"),
                ("BK-004", "Budidaya Tanaman Sayur Pekarangan", "Ir. Hendra Wijaya", "AgroMedia Pustaka", 2020, kat_map.get("Pertanian & Peternakan"), 3, "Rak B-1"),
                ("BK-005", "Panduan Praktis Manajemen UMKM Desa", "Ratna Puspitasari", "Andi Publisher", 2022, kat_map.get("UMKM & Keterampilan"), 3, "Rak B-2"),
                ("BK-006", "Budi Pekerti dan Akhlak Mulia", "Ahmad Syarif", "Kalam Mulia", 2019, kat_map.get("Agama & Budi Pekerti"), 5, "Rak D-1"),
                ("BK-007", "Gizi Seimbang untuk Balita dan Ibu", "dr. Sari Wahyuni", "Pustaka Sehat", 2021, kat_map.get("Kesehatan & Keluarga"), 2, "Rak E-1"),
                ("BK-008", "Sejarah Kota Semarang dan Gunungpati", "Tim Sejarah Jateng", "Pustaka Jawa Tengah", 2019, kat_map.get("Sejarah & Budaya Jawa"), 2, "Rak D-2"),
                ("BK-009", "Kumpulan Dongeng Anak Pulau Jawa", "Kak Seto", "Gramedia Pustaka", 2018, kat_map.get("Buku Anak & Dongeng"), 1, "Rak C-2"),
                ("BK-010", "Cara Mudah Mengolah Kompos Organik", "Budi Prasetyo", "Penebar Swadaya", 2020, kat_map.get("Pertanian & Peternakan"), 1, "Rak B-1"),
                ("BK-011", "Resep Olahan Singkong dan Kue Tradisional", "Ibu Kartini", "Kreasi Dapur", 2021, kat_map.get("UMKM & Keterampilan"), 0, "Rak B-2"),
                ("BK-012", "Matematika Dasar untuk SD dan SMP", "Drs. Bambang Sutrisno", "Yudhistira", 2020, kat_map.get("Pendidikan & Pengetahuan Umum"), 3, "Rak C-1"),
            ]
            cursor.executemany(
                """INSERT INTO buku (kode, judul, pengarang, penerbit, tahun, kategori_id, jumlah, rak)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                buku_awal
            )

        # Seed warga/anggota Kelurahan Gunungpati jika kosong
        cursor.execute("SELECT COUNT(*) FROM anggota")
        if cursor.fetchone()[0] == 0:
            anggota_awal = [
                ("Ahmad Fauzi", "Jl. Raya Gunungpati RT 02 RW 01, Kel. Gunungpati", "081325410821"),
                ("Siti Nurhaliza", "Kampung Sekaran RT 04 RW 02, Kel. Gunungpati", "085741229034"),
                ("Budi Santoso", "Perum Gunungpati Asri Blok B-4 RT 01 RW 03", "081228945112"),
                ("Dewi Lestari", "Dusun Ngijo RT 03 RW 02, Kel. Gunungpati", "085290118745"),
                ("Hendra Kurniawan", "Jl. Kalialang Lama RT 05 RW 01, Kel. Gunungpati", "082136554098"),
                ("Ratna Sari", "Kampung Mranggen RT 02 RW 04, Kel. Gunungpati", "085866772310"),
                ("Sugeng Prayitno", "Jl. Sumurrejo RT 01 RW 02, Kel. Gunungpati", "081904512388"),
            ]
            cursor.executemany("INSERT INTO anggota (nama, alamat, no_hp) VALUES (?, ?, ?)", anggota_awal)

        # Seed data sirkulasi peminjaman (aktif normal, aktif terlambat, dan sudah dikembalikan) jika kosong
        cursor.execute("SELECT COUNT(*) FROM peminjaman")
        if cursor.fetchone()[0] == 0:
            cursor.execute("SELECT id, kode FROM buku")
            buku_map = {row["kode"]: row["id"] for row in cursor.fetchall()}
            cursor.execute("SELECT id, nama FROM anggota")
            anggota_map = {row["nama"]: row["id"] for row in cursor.fetchall()}

            hari_ini = date.today()
            tgl = lambda delta: (hari_ini + timedelta(days=delta)).strftime("%Y-%m-%d")

            sirkulasi_awal = [
                (buku_map.get("BK-006"), anggota_map.get("Ahmad Fauzi"), tgl(-11), tgl(-4), "dipinjam", "Untuk referensi bacaan warga"),
                (buku_map.get("BK-007"), anggota_map.get("Dewi Lestari"), tgl(-9), tgl(-2), "dipinjam", "Kegiatan Posyandu RW 02"),
                (buku_map.get("BK-004"), anggota_map.get("Budi Santoso"), tgl(-2), tgl(5), "dipinjam", "Program KWT RW 03"),
                (buku_map.get("BK-012"), anggota_map.get("Ratna Sari"), tgl(-1), tgl(6), "dipinjam", "Pendampingan belajar anak"),
                (buku_map.get("BK-001"), anggota_map.get("Siti Nurhaliza"), tgl(-18), tgl(-11), "kembali", "Dikembalikan dalam kondisi baik"),
                (buku_map.get("BK-005"), anggota_map.get("Hendra Kurniawan"), tgl(-14), tgl(-7), "kembali", "Sudah dikembalikan lengkap"),
            ]
            sirkulasi_valid = [item for item in sirkulasi_awal if item[0] and item[1]]
            if sirkulasi_valid:
                cursor.executemany(
                    """INSERT INTO peminjaman (buku_id, anggota_id, tgl_pinjam, tgl_kembali, status, catatan)
                       VALUES (?, ?, ?, ?, ?, ?)""",
                    sirkulasi_valid
                )

        conn.commit()
    finally:
        conn.close()


def create_backup():
    """Membuat salinan database ke folder backup dan mengembalikan nama filenya."""
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_filename = f"perpustakaan_backup_{timestamp}.db"
    destination = os.path.join(BACKUP_DIR, backup_filename)
    shutil.copy2(DB_PATH, destination)
    return backup_filename


def list_backups():
    """Mengembalikan daftar file backup yang ada di folder backup."""
    files = []
    if os.path.exists(BACKUP_DIR):
        for f in os.listdir(BACKUP_DIR):
            if f.endswith(".db"):
                full_path = os.path.join(BACKUP_DIR, f)
                stat = os.stat(full_path)
                files.append({
                    "filename": f,
                    "size_kb": round(stat.st_size / 1024, 2),
                    "created_at": datetime.fromtimestamp(stat.st_mtime).strftime("%d-%m-%Y %H:%M:%S"),
                    "_mtime": stat.st_mtime
                })
    files.sort(key=lambda x: x["_mtime"], reverse=True)
    for item in files:
        item.pop("_mtime", None)
    return files


def is_valid_siperpus_db(db_file_path):
    """Memastikan file .db benar-benar SQLite3 valid dengan tabel inti SIPERPUS."""
    try:
        with open(db_file_path, "rb") as f:
            if f.read(16) != b"SQLite format 3\x00":
                return False
        conn = sqlite3.connect(db_file_path)
        try:
            tables = {
                row[0]
                for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
            }
            return {"users", "kategori", "buku", "anggota", "peminjaman"}.issubset(tables)
        finally:
            conn.close()
    except Exception:
        return False


def resolve_safe_backup_path(filename, backup_dir=None):
    """Memvalidasi nama berkas backup agar aman dari path traversal."""
    safe_name = os.path.basename(filename or "")
    if not safe_name or safe_name != filename or not safe_name.endswith(".db"):
        return None
    target_dir = backup_dir if backup_dir is not None else BACKUP_DIR
    return os.path.join(target_dir, safe_name)


def restore_backup(filename):
    """Mengembalikan database dari salah satu file valid di folder backup."""
    src = resolve_safe_backup_path(filename)
    if src and os.path.exists(src):
        # Buat cadangan database terkini dulu sebelum ditimpa
        create_backup()
        shutil.copy2(src, DB_PATH)
        return True
    return False
