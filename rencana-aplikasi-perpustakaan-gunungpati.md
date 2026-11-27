# Rencana Aplikasi Pendataan Buku Perpustakaan Kelurahan Gunungpati

Program: KKN
Jenis aplikasi: Web app lokal (offline), dipakai pribadi oleh petugas perpustakaan di satu komputer.

---

## 1. Tujuan

Membangun aplikasi pendataan buku yang:

- Berjalan **tanpa internet** dan tanpa hosting.
- Mudah dipakai petugas yang bukan orang IT.
- Datanya aman dan mudah di-backup.
- Bisa dipakai terus setelah KKN selesai.

---

## 2. Pilihan Teknologi

| Kondisi | Stack |
|---|---|
| Sudah bisa PHP | Laravel + SQLite, dijalankan lewat Laragon |
| Belum punya preferensi (**direkomendasikan**) | Python Flask + SQLite, dibungkus jadi `.exe` dengan PyInstaller |

**Alasan memilih Flask + SQLite:**

- Ringan dan kodenya sedikit.
- Database hanya satu file `.db`, mudah di-backup.
- Bisa dibungkus jadi satu file `.exe`: petugas klik dua kali, browser terbuka otomatis, tanpa install XAMPP.

**Catatan tampilan:** pakai Bootstrap atau Tailwind yang **disimpan lokal** (jangan CDN, karena offline).

**Library yang dipakai:**

- `Flask` (web framework)
- `sqlite3` (bawaan Python)
- `openpyxl` atau `pandas` (import/export Excel)
- `werkzeug.security` (hash password)
- `PyInstaller` (bungkus jadi `.exe`)

---

## 3. Fitur

### Fitur inti (wajib)

1. **Data buku**: judul, pengarang, penerbit, tahun, kategori, kode buku, jumlah eksemplar, lokasi rak.
2. **Cari dan filter** buku.
3. **Import dari Excel** dan **export ke Excel/CSV**.
4. **Backup satu klik** (salin file database ke flashdisk/folder lain).
5. **Login petugas** sederhana.

### Fitur tambahan (jika waktu cukup)

- Data anggota.
- Peminjaman dan pengembalian.
- Laporan (buku terbanyak dipinjam, keterlambatan, dll).
- Cetak label barcode / kode buku.

---

## 4. Struktur Database (SQLite)

```sql
CREATE TABLE kategori (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nama TEXT NOT NULL UNIQUE
);

CREATE TABLE buku (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kode TEXT NOT NULL UNIQUE,
    judul TEXT NOT NULL,
    pengarang TEXT,
    penerbit TEXT,
    tahun INTEGER,
    kategori_id INTEGER REFERENCES kategori(id),
    jumlah INTEGER DEFAULT 1,
    rak TEXT
);

CREATE TABLE users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL
);

-- Opsional
CREATE TABLE anggota (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nama TEXT NOT NULL,
    alamat TEXT,
    no_hp TEXT
);

CREATE TABLE peminjaman (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    buku_id INTEGER REFERENCES buku(id),
    anggota_id INTEGER REFERENCES anggota(id),
    tgl_pinjam DATE NOT NULL,
    tgl_kembali DATE,
    status TEXT DEFAULT 'dipinjam'
);
```

---

## 5. Struktur Folder Proyek

```
perpustakaan-gunungpati/
├── app.py
├── database.py
├── requirements.txt
├── data/
│   └── perpustakaan.db
├── backup/
├── templates/
│   ├── base.html
│   ├── login.html
│   ├── buku_list.html
│   ├── buku_form.html
│   └── import.html
└── static/
    ├── css/        (Bootstrap lokal)
    └── js/
```

---

## 6. Kerangka Awal Kode (app.py)

```python
import sqlite3, shutil, webbrowser, threading
from datetime import datetime
from flask import Flask, render_template, request, redirect, url_for, session, flash

app = Flask(__name__)
app.secret_key = "ganti-dengan-kunci-rahasia"
DB = "data/perpustakaan.db"

def get_db():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    return conn

@app.route("/")
def index():
    if "user" not in session:
        return redirect(url_for("login"))
    q = request.args.get("q", "")
    db = get_db()
    buku = db.execute(
        "SELECT * FROM buku WHERE judul LIKE ? OR pengarang LIKE ? ORDER BY judul",
        (f"%{q}%", f"%{q}%"),
    ).fetchall()
    return render_template("buku_list.html", buku=buku, q=q)

@app.route("/backup")
def backup():
    nama = f"backup/perpustakaan_{datetime.now():%Y%m%d_%H%M}.db"
    shutil.copy(DB, nama)
    flash(f"Backup berhasil: {nama}")
    return redirect(url_for("index"))

if __name__ == "__main__":
    threading.Timer(1, lambda: webbrowser.open("http://127.0.0.1:5000")).start()
    app.run(port=5000)
```

> Ini hanya kerangka. Login, tambah/edit/hapus buku, dan import Excel perlu dilengkapi.

---

## 7. Urutan Pengerjaan

| Tahap | Kegiatan |
|---|---|
| 1 | **Wawancara petugas**: data apa yang dicatat, sekarang dicatat di mana (buku tulis/Excel) |
| 2 | Rancang database dan sketsa tampilan |
| 3 | Bangun CRUD buku + pencarian |
| 4 | Tambah import/export Excel dan backup |
| 5 | Uji coba di komputer perpustakaan yang sebenarnya |
| 6 | Bungkus jadi `.exe`, buat buku panduan, latih petugas |

---

## 8. Membungkus Jadi .exe

```bash
pip install pyinstaller
pyinstaller --onefile --add-data "templates;templates" --add-data "static;static" app.py
```

Hasilnya ada di folder `dist/`. Pastikan folder `data/` dan `backup/` berada di sebelah file `.exe`.

---

## 9. Checklist Sebelum Diserahkan

- [ ] Aplikasi jalan tanpa internet (tidak ada CDN)
- [ ] Data buku lama sudah berhasil di-import
- [ ] Backup dan restore sudah diuji
- [ ] Password petugas sudah diganti dari default
- [ ] Buku panduan singkat (bergambar) sudah dibuat
- [ ] Petugas sudah dilatih dan mencoba sendiri
- [ ] Salinan source code dan database awal diserahkan ke pihak kelurahan
- [ ] Kontak untuk bantuan setelah KKN dicantumkan

---

## 10. Tips Agar Benar-Benar Dipakai

- Buat tampilan **sederhana**, tombol besar, istilah yang akrab bagi petugas.
- Ingatkan **backup rutin** (misalnya tiap minggu) ke flashdisk.
- Siapkan **template Excel** untuk import supaya format datanya seragam.
- Dokumentasikan semuanya untuk laporan KKN: kebutuhan, rancangan, hasil, dan foto pelatihan.
