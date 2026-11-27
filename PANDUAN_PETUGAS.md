# Panduan Penggunaan Aplikasi Perpustakaan Kelurahan Gunungpati

Aplikasi ini dibangun untuk program **Kuliah Kerja Nyata (KKN)** sebagai solusi pendataan buku perpustakaan lokal di Kelurahan Gunungpati yang:
- **100% Offline**: Berjalan langsung di komputer tanpa perlu koneksi internet atau kuota.
- **Tanpa Biaya Server / Hosting**: Database SQLite lokal tersimpan rapi dalam folder `data/`.
- **Ramah Pengguna**: Desain sederhana, tombol besar, dan istilah yang mudah dipahami oleh petugas.

---

## 1. Cara Menjalankan Aplikasi

### Di Komputer Windows:
1. Buka folder aplikasi.
2. Klik dua kali file **`run.bat`** (atau file **`Perpustakaan-Gunungpati.exe`** jika sudah dibungkus).
3. Browser akan otomatis terbuka dan langsung menampilkan halaman aplikasi di `http://127.0.0.1:5050`.

### Di Komputer Mac / Linux:
1. Buka terminal di folder aplikasi.
2. Jalankan perintah:
   ```bash
   ./run.sh
   ```

---

## 2. Masuk ke Aplikasi (Login)

Saat aplikasi pertama kali dibuka, petugas akan diminta masuk:
- **Nama Pengguna (Username):** `admin`
- **Kata Sandi (Password):** `admin123`

> [!TIP]
> Setelah berhasil masuk, sangat disarankan untuk mengganti kata sandi melalui menu di pojok kanan atas: klik nama petugas &rarr; **🔑 Ganti Kata Sandi**.

---

## 3. Fitur Utama Aplikasi

### A. Dashboard Ringkasan
- Menampilkan total judul buku, total buku fisik (eksemplar), jumlah anggota, dan buku yang sedang dipinjam.
- Menampilkan daftar peminjaman aktif dan pengingat tanggal jatuh tempo.
- Menampilkan grafik pembagian kategori buku terbanyak.

### B. Pendataan Buku (CRUD)
- **Melihat Koleksi:** Menu **Data Buku** menampilkan seluruh koleksi lengkap dengan kode, judul, pengarang, penerbit, kategori, stok, dan lokasi rak.
- **Pencarian Cepat:** Petugas dapat mengetik judul buku, nama pengarang, nama penerbit, atau kode buku di kotak pencarian.
- **Filter:** Memfilter buku berdasarkan Kategori atau Lokasi Rak (misalnya mencari semua buku di *Rak A-1*).
- **Tambah Buku Baru:** Klik tombol **➕ Tambah Buku Baru**, isi informasi buku. Sistem memberikan saran nomor kode buku otomatis berikutnya (misal `BK-006`).
- **Cetak Label Rak / Punggung Buku:** Klik ikon 🏷️ pada baris buku untuk melihat dan mencetak label buku sesuai format standar perpustakaan.

### C. Import & Export Excel
- **Unduh Template:** Masuk ke menu **Import / Export Excel**, lalu klik **📄 Download Template Excel (.xlsx)**.
- **Isi Data Buku:** Buka file template di Microsoft Excel, isi kode buku, judul, pengarang, penerbit, tahun, kategori, jumlah, dan rak.
- **Unggah / Import:** Unggah file template yang sudah diisi ke aplikasi. Semua buku akan otomatis masuk ke database. Kategori baru akan otomatis didaftarkan.
- **Export Data:** Klik tombol **📊 Export Semua Buku ke Excel** kapan saja untuk mengunduh seluruh database buku ke format spreadsheet `.xlsx`.

### D. Cadangan & Pemulihan Data (Backup & Restore)
- **1-Klik Backup:** Buka menu **💾 Backup Data**, klik tombol kuning **✨ Buat Cadangan Baru (1-Klik)**. Salinan database langsung dibuat dengan penamaan tanggal dan waktu otomatis.
- **Simpan ke Flashdisk:** Klik tombol **⬇️ Unduh** pada riwayat cadangan, lalu simpan filenya ke Flashdisk sebagai arsip mingguan/bulanan.
- **Pemulihan (Restore):** Jika komputer bermasalah atau data ingin dikembalikan ke titik tertentu, cukup klik tombol **🔄 Pulihkan** pada file cadangan yang diinginkan.

### E. Anggota & Peminjaman Buku
- **Data Anggota:** Mencatat nama warga/anak, alamat domisili RT/RW, dan nomor WhatsApp.
- **Catat Peminjaman:** Pilih buku dan anggota peminjam. Tanggal kembali otomatis diset 7 hari berikutnya (dapat disesuaikan).
- **Pengembalian:** Klik tombol **✔ Kembalikan** saat buku telah dikembalikan oleh peminjam.

---

## 4. Cara Membuat File `.exe` (PyInstaller)

Jika ingin membungkus aplikasi ini menjadi satu file executable `.exe` mandiri untuk diserahkan ke komputer kelurahan:

1. Pastikan PyInstaller terpasang:
   ```bash
   pip install pyinstaller
   ```
2. Jalankan perintah pembuatan bundle:
   ```bash
   pyinstaller --onefile --noconsole --name "Perpustakaan-Gunungpati" --add-data "templates;templates" --add-data "static;static" app.py
   ```
   *(Atau di Windows cukup klik dua kali file `build_exe.bat`)*
3. File `.exe` akan berada di dalam folder `dist/`.
4. Letakkan file `Perpustakaan-Gunungpati.exe` berdampingan dengan folder `data/` dan `backup/`.

---

## 5. Kontak Dukungan & Bantuan KKN
Apabila petugas memerlukan bantuan atau terjadi kendala teknis setelah masa KKN berakhir, dapat menghubungi tim pengembang KKN Kelurahan Gunungpati.
