# SIPERPUS - Sistem Informasi Perpustakaan Kelurahan Gunungpati

Aplikasi web pencatatan koleksi buku, sirkulasi peminjaman, dan keanggotaan perpustakaan berbasis lokal (**100% offline tanpa ketergantungan internet**). Dikembangkan khusus untuk Perpustakaan Kelurahan Gunungpati dalam program KKN.

---

## 🌟 Fitur Utama

1. **Dashboard Modern & Metrik Koleksi**:
   - Ringkasan KPI: Total Judul, Total Eksemplar Fisik, Jumlah Anggota, Buku Sedang Dipinjam, dan Kategori.
   - Akses cepat (*Quick Actions*) untuk petugas.
   - Papan notifikasi sirkulasi & tenggat pengembalian buku.
   - Distribusi kategori buku visual.

2. **Manajemen Koleksi Buku**:
   - CRUD data buku dengan modal pop-up edit instan tanpa pindah halaman.
   - Pencarian judul, pengarang, dan penerbit.
   - Filter koleksi berdasarkan kategori.
   - Cetak label rak buku siap tempel.

3. **Peminjaman & Sirkulasi**:
   - Catat peminjaman buku ke warga/anggota.
   - Notifikasi status keterlambatan otomatis.
   - Pergantian tab status (*Sedang Dipinjam*, *Sudah Dikembalikan*, *Semua Riwayat*) instan tanpa me-refresh halaman (*zero-jumping*).
   - Tombol satu-klik untuk konfirmasi pengembalian buku.

4. **Keanggotaan Perpustakaan**:
   - Pencatatan identitas anggota/warga kelurahan (NIK/No. Identitas, Nama, No. HP, Alamat).
   - Validasi proteksi penghapusan anggota yang masih memiliki pinjaman aktif.

5. **Import & Export Excel**:
   - Unduh template format Excel (.xlsx).
   - Import massal data buku dengan deteksi otomatis kategori baru.
   - Export seluruh data buku ke file Excel untuk pelaporan instansi.

6. **Pencadangan & Pemulihan (Backup & Restore)**:
   - Cadangkan database SQLite dengan satu klik.
   - Pulihkan data dari berkas cadangan (*restore*).
   - Database tersimpan lokal secara mandiri.

7. **Desain Antarmuka Modern**:
   - Sidebar fleksibel dengan tombol buka/tutup (*collapsible sidebar*).
   - Desain responsif desktop dan mobile.
   - Bersih dari CDN luar (semua CSS, JS, dan ikon SVG dimuat secara lokal).

---

## 🚀 Panduan Menjalankan Aplikasi

### Persyaratan Sistem
- Python 3.9 atau versi lebih baru.
- Sistem Operasi: Windows, macOS, atau Linux.

### Langkah Instalasi

1. **Clone repositori**:
   ```bash
   git clone https://github.com/ArvianRanditya/perpustakaan-desa-gunungpati.git
   cd perpustakaan-desa-gunungpati
   ```

2. **Buat & aktifkan Virtual Environment**:
   - **macOS / Linux**:
     ```bash
     python3 -m venv venv
     source venv/bin/activate
     ```
   - **Windows**:
     ```cmd
     python -m venv venv
     venv\Scripts\activate
     ```

3. **Install dependensi**:
   ```bash
   pip install -r requirements.txt
   ```

4. **Jalankan aplikasi**:
   - **macOS / Linux**:
     ```bash
     ./run.sh
     ```
     atau:
     ```bash
     python app.py
     ```
   - **Windows**:
     Cukup klik dua kali `run.bat`

5. Buka browser dan akses:
   👉 **http://127.0.0.1:5050**

---

## 🔒 Keamanan & Data Sensitif

- Repositori ini tidak memuat database fisik (`data/*.db`) maupun berkas cadangan lokal (`backup/*.db`).
- Saat aplikasi pertama kali dijalankan, sistem secara otomatis menginisialisasi skema database SQLite baru yang bersih.
- Kata sandi petugas terenkripsi menggunakan hashing bawaan Werkzeug (`generate_password_hash`).

---

## 📄 Lisensi & Hak Cipta
Dikembangkan untuk kepentingan sosial & operasional Perpustakaan Kelurahan Gunungpati.
