import os
import sys
import sqlite3
import shutil
from datetime import datetime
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
    conn = sqlite3.connect(DB_PATH)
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
                FOREIGN KEY (kategori_id) REFERENCES kategori(id) ON DELETE SET NULL
            );
        """)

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

        # Seed kategori awal jika kosong
        cursor.execute("SELECT COUNT(*) FROM kategori")
        if cursor.fetchone()[0] == 0:
            kategori_awal = [
                ("Umum",),
                ("Fiksi & Sastra",),
                ("Sains & Teknologi",),
                ("Agama & Budi Pekerti",),
                ("Sosial & Sejarah",),
                ("Buku Anak & Cerita Bergambar",),
                ("Pelajaran & Pendidikan",),
                ("Referensi & Ensiklopedia",)
            ]
            cursor.executemany("INSERT INTO kategori (nama) VALUES (?)", kategori_awal)

        # Seed beberapa buku contoh jika tabel buku kosong
        cursor.execute("SELECT COUNT(*) FROM buku")
        if cursor.fetchone()[0] == 0:
            cursor.execute("SELECT id, nama FROM kategori")
            kat_map = {row["nama"]: row["id"] for row in cursor.fetchall()}

            buku_awal = [
                ("BK-001", "Laskar Pelangi", "Andrea Hirata", "Bentang Pustaka", 2005, kat_map.get("Fiksi & Sastra"), 3, "Rak A-1"),
                ("BK-002", "Bumi Manusia", "Pramoedya Ananta Toer", "Hasta Mitra", 1980, kat_map.get("Fiksi & Sastra"), 2, "Rak A-1"),
                ("BK-003", "Sejarah Lengkap Semarang", "Tim Sejarah", "Pustaka Jateng", 2018, kat_map.get("Sosial & Sejarah"), 2, "Rak B-2"),
                ("BK-004", "Ensiklopedi Sains Anak", "Dr. H. Siswanto", "Erlangga", 2020, kat_map.get("Buku Anak & Cerita Bergambar"), 4, "Rak C-1"),
                ("BK-005", "Budi Pekerti dan Akhlak Mulia", "Ahmad Syarif", "Kalam Mulia", 2019, kat_map.get("Agama & Budi Pekerti"), 5, "Rak D-1")
            ]
            cursor.executemany(
                """INSERT INTO buku (kode, judul, pengarang, penerbit, tahun, kategori_id, jumlah, rak)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                buku_awal
            )

        # Seed contoh anggota jika kosong
        cursor.execute("SELECT COUNT(*) FROM anggota")
        if cursor.fetchone()[0] == 0:
            anggota_awal = [
                ("Budi Santoso", "RT 02 RW 01 Gunungpati", "081234567890"),
                ("Siti Aminah", "RT 04 RW 02 Gunungpati", "085678901234")
            ]
            cursor.executemany("INSERT INTO anggota (nama, alamat, no_hp) VALUES (?, ?, ?)", anggota_awal)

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


def restore_backup(filename):
    """Mengembalikan database dari salah satu file di folder backup."""
    src = os.path.join(BACKUP_DIR, filename)
    if os.path.exists(src):
        # Buat cadangan database terkini dulu sebelum ditimpa
        create_backup()
        shutil.copy2(src, DB_PATH)
        return True
    return False
