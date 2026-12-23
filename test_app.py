import io
import os
import tempfile
import unittest
import uuid
import openpyxl

os.environ["SECRET_KEY"] = "test-secret-key"

import app
import database


class PerpustakaanAppTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmpdir = tempfile.TemporaryDirectory()
        cls._orig_paths = (
            database.DATA_DIR,
            database.BACKUP_DIR,
            database.DB_PATH,
            app.BACKUP_DIR,
            app.DB_PATH,
        )
        data_dir = os.path.join(cls._tmpdir.name, "data")
        backup_dir = os.path.join(cls._tmpdir.name, "backup")
        db_path = os.path.join(data_dir, "perpustakaan.db")
        os.makedirs(data_dir, exist_ok=True)
        os.makedirs(backup_dir, exist_ok=True)

        database.DATA_DIR = data_dir
        database.BACKUP_DIR = backup_dir
        database.DB_PATH = db_path
        app.BACKUP_DIR = backup_dir
        app.DB_PATH = db_path

    @classmethod
    def tearDownClass(cls):
        (
            database.DATA_DIR,
            database.BACKUP_DIR,
            database.DB_PATH,
            app.BACKUP_DIR,
            app.DB_PATH,
        ) = cls._orig_paths
        cls._tmpdir.cleanup()

    def setUp(self):
        app.app.config["TESTING"] = True
        app.app.config["WTF_CSRF_ENABLED"] = False
        self.client = app.app.test_client()
        database.init_db()

    def test_01_login_logout(self):
        """Uji login dengan default admin/admin123 dan logout."""
        res = self.client.get("/")
        self.assertEqual(res.status_code, 302)
        self.assertIn("/login", res.headers["Location"])

        # Login gagal
        res = self.client.post("/login", data={"username": "admin", "password": "wrongpassword"}, follow_redirects=True)
        self.assertIn(b"salah", res.data.lower())

        # Login sukses
        res = self.client.post("/login", data={"username": "admin", "password": "admin123"}, follow_redirects=True)
        self.assertEqual(res.status_code, 200)
        self.assertIn(b"Selamat datang", res.data)
        self.assertIn(b"Total Judul Buku", res.data)

        # Logout
        res = self.client.get("/logout", follow_redirects=True)
        self.assertIn(b"Masuk Petugas", res.data)

    def test_02_crud_buku(self):
        """Uji Tambah, Edit, Cari, dan Hapus Buku."""
        with self.client.session_transaction() as sess:
            sess["user"] = "admin"
            sess["user_id"] = 1

        test_code = f"TEST-{uuid.uuid4().hex[:4].upper()}"

        # Tambah buku baru
        res = self.client.post("/buku/tambah", data={
            "kode": test_code,
            "judul": "Buku Pengujian KKN",
            "pengarang": "Tim Penguji",
            "penerbit": "Penerbit Uji",
            "tahun": "2026",
            "jumlah": "5",
            "rak": "Rak Uji-1"
        }, follow_redirects=True)
        self.assertEqual(res.status_code, 200)
        self.assertIn(test_code.encode(), res.data)
        self.assertIn(b"Buku Pengujian KKN", res.data)

        # Cari buku
        res = self.client.get("/buku?q=Pengujian")
        self.assertIn(test_code.encode(), res.data)

        # Edit buku
        conn = database.get_standalone_db()
        try:
            buku = conn.execute("SELECT id FROM buku WHERE kode = ?", (test_code,)).fetchone()
            buku_id = buku["id"]
        finally:
            conn.close()

        res = self.client.post(f"/buku/{buku_id}/edit", data={
            "kode": test_code,
            "judul": "Buku Pengujian KKN Terupdate",
            "pengarang": "Tim Penguji Edit",
            "penerbit": "Penerbit Uji",
            "tahun": "2026",
            "jumlah": "10",
            "rak": "Rak Uji-2"
        }, follow_redirects=True)
        self.assertEqual(res.status_code, 200)
        self.assertIn(b"Buku Pengujian KKN Terupdate", res.data)
        self.assertIn(b"10 eks", res.data)

        # Label cetak
        res = self.client.get(f"/buku/{buku_id}/label")
        self.assertEqual(res.status_code, 200)
        self.assertIn(test_code.encode(), res.data)

        # Hapus buku
        res = self.client.post(f"/buku/{buku_id}/hapus", follow_redirects=True)
        self.assertEqual(res.status_code, 200)
        self.assertIn(b"berhasil dihapus", res.data)

        # Pastikan sudah tidak ada di database
        conn = database.get_standalone_db()
        try:
            cek = conn.execute("SELECT id FROM buku WHERE id = ?", (buku_id,)).fetchone()
            self.assertIsNone(cek)
        finally:
            conn.close()

    def test_03_kategori_dan_anggota(self):
        """Uji Kelola Kategori dan Anggota."""
        with self.client.session_transaction() as sess:
            sess["user"] = "admin"
            sess["user_id"] = 1

        kat_name = f"Kategori Uji {uuid.uuid4().hex[:4]}"
        # Tambah Kategori
        res = self.client.post("/kategori", data={"nama": kat_name}, follow_redirects=True)
        self.assertIn(kat_name.encode(), res.data)

        # Tambah Anggota
        res = self.client.post("/anggota/tambah", data={
            "nama": "Warga Gunungpati Uji",
            "alamat": "RT 01 RW 01",
            "no_hp": "08999999999"
        }, follow_redirects=True)
        self.assertIn(b"Warga Gunungpati Uji", res.data)

    def test_04_excel_template_and_export(self):
        """Uji Unduh Template Excel dan Export Buku."""
        with self.client.session_transaction() as sess:
            sess["user"] = "admin"
            sess["user_id"] = 1

        # Template
        res = self.client.get("/template-excel")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.mimetype, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

        # Export
        res = self.client.get("/export-excel")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.mimetype, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

        wb = openpyxl.load_workbook(io.BytesIO(res.data))
        self.assertIn("Daftar Buku", wb.sheetnames)

    def test_05_import_excel(self):
        """Uji Import Buku dari File Excel."""
        with self.client.session_transaction() as sess:
            sess["user"] = "admin"
            sess["user_id"] = 1

        code1 = f"IMP-{uuid.uuid4().hex[:4].upper()}"
        code2 = f"IMP-{uuid.uuid4().hex[:4].upper()}"

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.append(["Kode Buku", "Judul Buku", "Pengarang", "Penerbit", "Tahun Terbit", "Kategori", "Jumlah Eksemplar", "Lokasi Rak"])
        ws.append([code1, "Buku Import 1", "Penulis A", "Penerbit A", 2021, "Sains & Teknologi", 3, "Rak B-1"])
        ws.append([code2, "Buku Import 2", "Penulis B", "Penerbit B", 2022, "Kategori Baru Auto", 2, "Rak B-2"])

        buf = io.BytesIO()
        wb.save(buf)
        buf.seek(0)

        data = {
            "file": (buf, "test_import.xlsx")
        }
        res = self.client.post("/import-excel", data=data, content_type="multipart/form-data", follow_redirects=True)
        self.assertEqual(res.status_code, 200)
        self.assertIn(b"Sukses mengimpor", res.data)

        # Cek apakah masuk ke database
        conn = database.get_standalone_db()
        try:
            buku = conn.execute("SELECT * FROM buku WHERE kode = ?", (code1,)).fetchone()
            self.assertIsNotNone(buku)
            self.assertEqual(buku["judul"], "Buku Import 1")
        finally:
            conn.close()

    def test_06_backup_and_restore(self):
        """Uji 1-Klik Backup dan Restore."""
        with self.client.session_transaction() as sess:
            sess["user"] = "admin"
            sess["user_id"] = 1

        # Buat backup
        res = self.client.post("/backup/buat", follow_redirects=True)
        self.assertEqual(res.status_code, 200)
        self.assertIn(b"Cadangan database berhasil dibuat", res.data)

        # Periksa daftar backup
        backups = database.list_backups()
        self.assertTrue(len(backups) > 0)
        latest_file = backups[0]["filename"]

        # Unduh backup
        res = self.client.get(f"/backup/download/{latest_file}")
        self.assertEqual(res.status_code, 200)
        res.close()

        # Restore backup
        res = self.client.post(f"/backup/restore/{latest_file}", follow_redirects=True)
        self.assertEqual(res.status_code, 200)
        self.assertIn(b"Database berhasil dipulihkan", res.data)

    def test_07_master_password_login_and_reset(self):
        """Uji login darurat & reset password memakai Master Password tim KKN."""
        from werkzeug.security import generate_password_hash

        orig_hash = app.MASTER_PASSWORD_HASH
        test_master = "KKN-TEST-MASTER-2026"
        app.MASTER_PASSWORD_HASH = generate_password_hash(test_master, method="pbkdf2:sha256:600000")
        try:
            # Ubah password admin biasa agar tidak sama dengan default
            conn = database.get_standalone_db()
            try:
                conn.execute(
                    "UPDATE users SET password_hash = ? WHERE username = 'admin'",
                    (generate_password_hash("sandipetugas999"),),
                )
                conn.commit()
            finally:
                conn.close()

            # Pastikan sandi lama salah ditolak
            res = self.client.post("/login", data={"username": "admin", "password": "salah"}, follow_redirects=True)
            self.assertIn(b"salah", res.data.lower())

            # Login darurat dengan Master Password
            res = self.client.post("/login", data={"username": "admin", "password": test_master}, follow_redirects=True)
            self.assertEqual(res.status_code, 200)
            self.assertIn(b"Selamat datang, admin", res.data)

            # Reset password memakai Master Password sebagai kata sandi lama
            res = self.client.post("/ganti-password", data={
                "password_lama": test_master,
                "password_baru": "sandibaru2026",
                "konfirmasi_password": "sandibaru2026",
            }, follow_redirects=True)
            self.assertEqual(res.status_code, 200)
            self.assertIn(b"Kata sandi berhasil diperbarui", res.data)

            # Logout dan uji login memakai sandi baru
            self.client.get("/logout")
            res = self.client.post("/login", data={"username": "admin", "password": "sandibaru2026"}, follow_redirects=True)
            self.assertIn(b"Selamat datang, admin", res.data)
        finally:
            app.MASTER_PASSWORD_HASH = orig_hash

    def test_08_peminjaman_search(self):
        """Uji pencarian pada fitur peminjaman & pengembalian."""
        with self.client.session_transaction() as sess:
            sess["user"] = "admin"
            sess["user_id"] = 1

        conn = database.get_standalone_db()
        try:
            b1 = conn.execute("SELECT id FROM buku WHERE kode = 'BK-001'").fetchone()["id"]
            b2 = conn.execute("SELECT id FROM buku WHERE kode = 'BK-002'").fetchone()["id"]
            conn.execute("INSERT INTO anggota (nama, alamat, no_hp) VALUES (?, ?, ?)", ("Andi Pencarian", "RT 01", "08111222333"))
            a1 = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
            conn.execute("INSERT INTO anggota (nama, alamat, no_hp) VALUES (?, ?, ?)", ("Rina Pengembalian", "RT 02", "08999888777"))
            a2 = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
            conn.execute(
                "INSERT INTO peminjaman (buku_id, anggota_id, tgl_pinjam, tgl_kembali, status, catatan) VALUES (?, ?, '2026-12-01', '2026-12-08', 'dipinjam', 'Catatan khusus alfa')",
                (b1, a1),
            )
            conn.execute(
                "INSERT INTO peminjaman (buku_id, anggota_id, tgl_pinjam, tgl_kembali, status, catatan) VALUES (?, ?, '2026-12-01', '2026-12-08', 'kembali', 'Sudah beres beta')",
                (b2, a2),
            )
            conn.commit()
        finally:
            conn.close()

        # Cari berdasarkan nama peminjam
        res = self.client.get("/peminjaman?q=Andi+Pencarian")
        self.assertEqual(res.status_code, 200)
        self.assertIn(b"Andi Pencarian", res.data)
        self.assertNotIn(b"Rina Pengembalian", res.data)

        # Cari berdasarkan nomor HP di tab pengembalian
        res = self.client.get("/peminjaman?status=kembali&q=08999888777")
        self.assertEqual(res.status_code, 200)
        self.assertIn(b"Rina Pengembalian", res.data)
        self.assertNotIn(b"Andi Pencarian", res.data)

        # Cari berdasarkan kode buku
        res = self.client.get("/peminjaman?q=BK-001")
        self.assertEqual(res.status_code, 200)
        self.assertIn(b"Laskar Pelangi", res.data)
        self.assertNotIn(b"Bumi Manusia", res.data)

        # Cari berdasarkan catatan
        res = self.client.get("/peminjaman?status=semua&q=beres+beta")
        self.assertEqual(res.status_code, 200)
        self.assertIn(b"Rina Pengembalian", res.data)
        self.assertNotIn(b"Andi Pencarian", res.data)

        # Cek input saring cepat di form tambah peminjaman
        res = self.client.get("/peminjaman/tambah")
        self.assertEqual(res.status_code, 200)
        self.assertIn(b"filterBukuSelect", res.data)
        self.assertIn(b"filterAnggotaSelect", res.data)

    def test_09_denda_keterlambatan_warning(self):
        """Uji peringatan keterlambatan & warning denda (non-blocking)."""
        from datetime import date, timedelta

        with self.client.session_transaction() as sess:
            sess["user"] = "admin"
            sess["user_id"] = 1

        kemarin_3_hari = (date.today() - timedelta(days=3)).strftime("%Y-%m-%d")
        pinjam_tgl = (date.today() - timedelta(days=10)).strftime("%Y-%m-%d")

        conn = database.get_standalone_db()
        try:
            b1 = conn.execute("SELECT id FROM buku WHERE kode = 'BK-001'").fetchone()["id"]
            conn.execute("INSERT INTO anggota (nama, alamat, no_hp) VALUES (?, ?, ?)", ("Dedi Terlambat", "RT 03", "08555111222"))
            a1 = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
            conn.execute(
                "INSERT INTO peminjaman (buku_id, anggota_id, tgl_pinjam, tgl_kembali, status) VALUES (?, ?, ?, ?, 'dipinjam')",
                (b1, a1, pinjam_tgl, kemarin_3_hari),
            )
            pinjam_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
            conn.commit()
        finally:
            conn.close()

        # Pastikan warning keterlambatan & estimasi denda tampil di /peminjaman dan dashboard /
        res = self.client.get("/peminjaman")
        self.assertEqual(res.status_code, 200)
        self.assertIn(b"Terlambat 3 hari", res.data)
        self.assertIn(b"Warning denda: Rp 3.000", res.data)
        self.assertIn(b"Peringatan Keterlambatan:", res.data)

        res_dash = self.client.get("/")
        self.assertEqual(res_dash.status_code, 200)
        self.assertIn(b"Terlambat 3 hari", res_dash.data)
        self.assertIn(b"Warning Denda Rp 3.000", res_dash.data)

        # Kembalikan tetap bisa dilakukan (warning aja, tidak memblokir), dan muncul flash warning
        res_ret = self.client.post(f"/peminjaman/{pinjam_id}/kembalikan", follow_redirects=True)
        self.assertEqual(res_ret.status_code, 200)
        self.assertIn(b"terlambat 3 hari", res_ret.data)
        self.assertIn(b"Warning denda keterlambatan: Rp 3.000", res_ret.data)

    def test_10_stok_buku_peminjaman(self):
        """Uji aturan stok: stok 0 tidak bisa dipinjam, stok 1 bisa dipinjam dengan warning, stok otomatis berubah."""
        with self.client.session_transaction() as sess:
            sess["user"] = "admin"
            sess["user_id"] = 1

        conn = database.get_standalone_db()
        try:
            conn.execute(
                "INSERT INTO buku (kode, judul, jumlah) VALUES ('STK-0', 'Buku Stok Habis', 0)"
            )
            b0 = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
            conn.execute(
                "INSERT INTO buku (kode, judul, jumlah) VALUES ('STK-1', 'Buku Stok Satu', 1)"
            )
            b1 = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
            conn.execute(
                "INSERT INTO buku (kode, judul, jumlah) VALUES ('STK-2', 'Buku Stok Dua', 2)"
            )
            b2 = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
            conn.execute("INSERT INTO anggota (nama, alamat, no_hp) VALUES ('Uji Stok', 'RT 05', '081234')")
            a1 = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
            conn.commit()
        finally:
            conn.close()

        # Cek tampilan form tambah peminjaman dan daftar buku
        res_form = self.client.get("/peminjaman/tambah")
        self.assertEqual(res_form.status_code, 200)
        self.assertIn(b"Eksemplar Terakhir, Warning", res_form.data)
        self.assertIn(b"Stok Terbatas", res_form.data)

        res_buku = self.client.get("/buku")
        self.assertIn(b"Stok 1 (Terakhir)", res_buku.data)
        self.assertIn(b"Terbatas", res_buku.data)
        self.assertIn(b"Habis", res_buku.data)

        # 1. Stok 0 ditolak
        res_0 = self.client.post("/peminjaman/tambah", data={
            "buku_id": str(b0),
            "anggota_id": str(a1),
            "tgl_pinjam": "2026-12-17",
            "tgl_kembali": "2026-12-24",
        }, follow_redirects=True)
        self.assertIn(b"stok habis (0 eksemplar)", res_0.data)

        # 2. Stok 1 BISA dipinjam dengan warning stok terakhir, dan stok turun jadi 0
        res_1 = self.client.post("/peminjaman/tambah", data={
            "buku_id": str(b1),
            "anggota_id": str(a1),
            "tgl_pinjam": "2026-12-17",
            "tgl_kembali": "2026-12-24",
        }, follow_redirects=True)
        self.assertEqual(res_1.status_code, 200)
        self.assertIn(b"Warning stok terakhir", res_1.data)

        conn = database.get_standalone_db()
        try:
            stok_b1_now = conn.execute("SELECT jumlah FROM buku WHERE id = ?", (b1,)).fetchone()["jumlah"]
            self.assertEqual(stok_b1_now, 0)
        finally:
            conn.close()

        # 3. Percobaan pinjam ulang buku stok 0 ditolak
        res_1_again = self.client.post("/peminjaman/tambah", data={
            "buku_id": str(b1),
            "anggota_id": str(a1),
            "tgl_pinjam": "2026-12-17",
            "tgl_kembali": "2026-12-24",
        }, follow_redirects=True)
        self.assertIn(b"stok habis (0 eksemplar)", res_1_again.data)

        # 4. Stok 2 bisa dipinjam, muncul warning stok terbatas, dan stok turun jadi 1
        res_2 = self.client.post("/peminjaman/tambah", data={
            "buku_id": str(b2),
            "anggota_id": str(a1),
            "tgl_pinjam": "2026-12-17",
            "tgl_kembali": "2026-12-24",
        }, follow_redirects=True)
        self.assertEqual(res_2.status_code, 200)
        self.assertIn(b"Warning stok terbatas", res_2.data)

        conn = database.get_standalone_db()
        try:
            stok_now = conn.execute("SELECT jumlah FROM buku WHERE id = ?", (b2,)).fetchone()["jumlah"]
            self.assertEqual(stok_now, 1)
            pinjam_id = conn.execute("SELECT id FROM peminjaman WHERE buku_id = ?", (b2,)).fetchone()["id"]
        finally:
            conn.close()

        # 5. Kembalikan buku -> stok naik lagi jadi 2
        res_kembali = self.client.post(f"/peminjaman/{pinjam_id}/kembalikan", follow_redirects=True)
        self.assertEqual(res_kembali.status_code, 200)
        conn = database.get_standalone_db()
        try:
            stok_after = conn.execute("SELECT jumlah FROM buku WHERE id = ?", (b2,)).fetchone()["jumlah"]
            self.assertEqual(stok_after, 2)
        finally:
            conn.close()

        # 6. Uji edit status kembali -> dipinjam saat stok 0 ditolak
        conn = database.get_standalone_db()
        try:
            conn.execute("UPDATE buku SET jumlah = 0 WHERE id = ?", (b2,))
            conn.commit()
        finally:
            conn.close()
        res_edit_fail = self.client.post(f"/peminjaman/{pinjam_id}/edit", data={
            "tgl_kembali": "2026-12-24",
            "catatan": "",
            "status": "dipinjam",
        }, follow_redirects=True)
        self.assertIn(b"Status tidak dapat diubah ke Dipinjam", res_edit_fail.data)

        # 7. Uji edit status kembali -> dipinjam saat stok 1 berhasil dengan warning
        conn = database.get_standalone_db()
        try:
            conn.execute("UPDATE buku SET jumlah = 1 WHERE id = ?", (b2,))
            conn.commit()
        finally:
            conn.close()
        res_edit_ok = self.client.post(f"/peminjaman/{pinjam_id}/edit", data={
            "tgl_kembali": "2026-12-24",
            "catatan": "",
            "status": "dipinjam",
        }, follow_redirects=True)
        self.assertIn(b"Warning stok terakhir", res_edit_ok.data)

    def test_11_laporan_data_buku(self):
        """Uji halaman formal Laporan Data Buku dan Export Excel-nya."""
        with self.client.session_transaction() as sess:
            sess["user"] = "admin"
            sess["user_id"] = 1

        # Tambahkan buku stok 0 untuk uji filter stok habis
        conn = database.get_standalone_db()
        try:
            conn.execute(
                "INSERT INTO buku (kode, judul, jumlah) VALUES ('LAP-0', 'Buku Habis Laporan', 0)"
            )
            conn.commit()
        finally:
            conn.close()

        # Halaman laporan utama
        res = self.client.get("/laporan/buku")
        self.assertEqual(res.status_code, 200)
        self.assertIn(b"Perpustakaan Kelurahan Gunungpati", res.data)
        self.assertIn(b"Laporan Inventaris Data Buku Perpustakaan", res.data)
        self.assertIn(b"Laskar Pelangi", res.data)
        self.assertIn(b"logo-semarang.png", res.data)
        kop_part = res.data.split(b"kop-surat")[1].split(b"report-doc-title")[0]
        self.assertNotIn(b"logo-kkn.png", kop_part)
        self.assertIn(b"Petugas Perpustakaan Kelurahan Gunungpati", res.data)

        # Filter stok habis
        res_habis = self.client.get("/laporan/buku?stok_status=habis")
        self.assertEqual(res_habis.status_code, 200)
        self.assertIn(b"Buku Habis Laporan", res_habis.data)
        self.assertNotIn(b"Laskar Pelangi", res_habis.data)

        # Export Excel laporan terfilter
        res_xlsx = self.client.get("/laporan/buku/excel?stok_status=habis")
        self.assertEqual(res_xlsx.status_code, 200)
        wb = openpyxl.load_workbook(io.BytesIO(res_xlsx.data))
        ws = wb["Daftar Buku"]
        rows = list(ws.iter_rows(values_only=True))
        self.assertGreaterEqual(len(rows), 2)
        exported_codes = [r[1] for r in rows[1:]]
        self.assertIn("LAP-0", exported_codes)
        self.assertNotIn("BK-001", exported_codes)
        self.assertTrue(all(r[7] == 0 for r in rows[1:]))
        res_xlsx.close()

        # Export Excel saat hasil filter kosong
        res_empty_xlsx = self.client.get("/laporan/buku/excel?q=TIDAK_ADA_BUKU_XYZ")
        self.assertEqual(res_empty_xlsx.status_code, 200)
        wb_empty = openpyxl.load_workbook(io.BytesIO(res_empty_xlsx.data))
        self.assertEqual(len(list(wb_empty["Daftar Buku"].iter_rows(values_only=True))), 1)
        res_empty_xlsx.close()

    def test_12_laporan_sirkulasi_gabungan(self):
        """Uji Laporan Sirkulasi Formal (8: Peminjaman, 9: Sudah Dikembalikan, 10: Belum Dikembalikan)."""
        from datetime import date, timedelta

        with self.client.session_transaction() as sess:
            sess["user"] = "admin"
            sess["user_id"] = 1

        kemarin_2_hari = (date.today() - timedelta(days=2)).strftime("%Y-%m-%d")
        pinjam_lama = "2026-11-01"
        pinjam_baru = date.today().strftime("%Y-%m-%d")

        conn = database.get_standalone_db()
        try:
            b1 = conn.execute("SELECT id FROM buku WHERE kode = 'BK-001'").fetchone()["id"]
            b2 = conn.execute("SELECT id FROM buku WHERE kode = 'BK-005'").fetchone()["id"]
            conn.execute("INSERT INTO anggota (nama, alamat, no_hp) VALUES ('Sari Belum Kembali', 'RT 01', '081111111')")
            a1 = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
            conn.execute("INSERT INTO anggota (nama, alamat, no_hp) VALUES ('Toni Sudah Kembali', 'RT 02', '082222222')")
            a2 = conn.execute("SELECT last_insert_rowid()").fetchone()[0]

            conn.execute(
                "INSERT INTO peminjaman (buku_id, anggota_id, tgl_pinjam, tgl_kembali, status) VALUES (?, ?, ?, ?, 'dipinjam')",
                (b1, a1, pinjam_baru, kemarin_2_hari),
            )
            conn.execute(
                "INSERT INTO peminjaman (buku_id, anggota_id, tgl_pinjam, tgl_kembali, status, catatan) VALUES (?, ?, ?, '2026-11-08', 'kembali', 'Lengkap')",
                (b2, a2, pinjam_lama),
            )
            conn.commit()
        finally:
            conn.close()

        # 8. Laporan Semua Peminjaman
        res_all = self.client.get("/laporan/sirkulasi?jenis=semua")
        self.assertEqual(res_all.status_code, 200)
        self.assertIn(b"Laporan Peminjaman Buku Perpustakaan", res_all.data)
        self.assertIn(b"Sari Belum Kembali", res_all.data)
        self.assertIn(b"Toni Sudah Kembali", res_all.data)
        self.assertIn(b"logo-semarang.png", res_all.data)
        kop_part = res_all.data.split(b"kop-surat")[1].split(b"report-doc-title")[0]
        self.assertNotIn(b"logo-kkn.png", kop_part)

        # 9. Laporan Sudah Dikembalikan
        res_ret = self.client.get("/laporan/sirkulasi?jenis=kembali")
        self.assertEqual(res_ret.status_code, 200)
        self.assertIn(b"Laporan Buku Sudah Dikembalikan", res_ret.data)
        self.assertIn(b"Toni Sudah Kembali", res_ret.data)
        self.assertNotIn(b"Sari Belum Kembali", res_ret.data)

        # 10. Laporan Belum Dikembalikan (termasuk warning keterlambatan)
        res_active = self.client.get("/laporan/sirkulasi?jenis=dipinjam")
        self.assertEqual(res_active.status_code, 200)
        self.assertIn(b"Laporan Buku yang Belum Dikembalikan", res_active.data)
        self.assertIn(b"Sari Belum Kembali", res_active.data)
        self.assertNotIn(b"Toni Sudah Kembali", res_active.data)
        self.assertIn(b"Terlambat 2 hari", res_active.data)

        # Filter rentang tanggal
        res_date = self.client.get(f"/laporan/sirkulasi?jenis=semua&tgl_dari={pinjam_baru}")
        self.assertEqual(res_date.status_code, 200)
        self.assertIn(b"Sari Belum Kembali", res_date.data)
        self.assertNotIn(b"Toni Sudah Kembali", res_date.data)

        # Export Excel Belum Dikembalikan
        res_xlsx = self.client.get("/laporan/sirkulasi/excel?jenis=dipinjam&q=Sari+Belum+Kembali")
        self.assertEqual(res_xlsx.status_code, 200)
        wb = openpyxl.load_workbook(io.BytesIO(res_xlsx.data))
        ws = wb.active
        rows = list(ws.iter_rows(values_only=True))
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[1][3], "Sari Belum Kembali")
        self.assertEqual(rows[1][7], "Belum Dikembalikan")
        self.assertIn("Terlambat 2 hari", rows[1][8])
        res_xlsx.close()

    def test_13_desktop_download_xlsx_validity(self):
        """Uji validitas file .xlsx (ZIP PK header & openpyxl) dan bridge DesktopApi."""
        import base64
        import tempfile
        from unittest.mock import MagicMock

        with self.client.session_transaction() as sess:
            sess["user"] = "admin"
            sess["user_id"] = 1

        # Pastikan seluruh endpoint .xlsx menghasilkan biner ZIP/XLSX valid (bukan HTML login)
        for path in ("/template-excel", "/export-excel", "/laporan/buku/excel", "/laporan/sirkulasi/excel"):
            res = self.client.get(path)
            self.assertEqual(res.status_code, 200, path)
            self.assertTrue(res.data.startswith(b"PK\x03\x04"), f"{path} bukan file XLSX valid!")
            wb = openpyxl.load_workbook(io.BytesIO(res.data))
            self.assertTrue(len(wb.sheetnames) >= 1)
            res.close()

        # Uji bridge DesktopApi.save_file_base64 menulis biner valid ke disk
        res_tpl = self.client.get("/template-excel")
        b64_payload = base64.b64encode(res_tpl.data).decode("ascii")
        res_tpl.close()

        with tempfile.TemporaryDirectory() as tmpdir:
            out_path = os.path.join(tmpdir, "uji_simpan")
            api = app.DesktopApi()
            mock_window = MagicMock()
            mock_window.create_file_dialog.return_value = out_path
            api.set_window(mock_window)

            result = api.save_file_base64("template_import_buku_gunungpati.xlsx", b64_payload)
            self.assertTrue(result["ok"])
            self.assertTrue(result["path"].endswith(".xlsx"))
            with open(result["path"], "rb") as f:
                saved = f.read()
            self.assertTrue(saved.startswith(b"PK\x03\x04"))
            wb_saved = openpyxl.load_workbook(io.BytesIO(saved))
            self.assertIn("Template Buku", wb_saved.sheetnames)

    def test_14_backup_security_validation(self):
        """Uji validasi file restore .db agar file palsu tidak merusak database."""
        with self.client.session_transaction() as sess:
            sess["user"] = "admin"
            sess["user_id"] = 1

        fake_db = io.BytesIO(b"NOT A SQLITE FILE")
        res = self.client.post(
            "/backup/upload-restore",
            data={"backup_file": (fake_db, "../../palsu.db")},
            content_type="multipart/form-data",
            follow_redirects=True,
        )
        self.assertEqual(res.status_code, 200)
        self.assertIn(b"tidak valid atau bukan database SIPERPUS", res.data)

        # Pastikan database tetap utuh dan tidak rusak
        conn = database.get_standalone_db()
        try:
            cnt = conn.execute("SELECT COUNT(*) FROM buku").fetchone()[0]
            self.assertGreater(cnt, 0)
        finally:
            conn.close()

    def test_15_isbn_deskripsi_and_client_format_import(self):
        """Uji import format client (header ganda, kode diseragamkan, ISBN & Deskripsi terpisah, typo kategori)."""
        with self.client.session_transaction() as sess:
            sess["user"] = "admin"
            sess["user_id"] = 1

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Daftar Buku"
        ws.append([3, "Kode", "Judul", "Penulis", "ISBN", "Kategori", "Total Eksemplar", "Tersedia", "Deskripsi"])
        ws.append(["No", "Kode", "Judul", "Penulis", "ISBN", "Kategori", "Total Eksemplar", "Tersedia", "Deskripsi"])
        ws.append([1, "", '"PERATURAN WALIKOTA TEST NOMER 34 TAHUN 2013', "Pemkot", "978-602-1234-56-7", "Adminitrasi", 1, 1, "Jadwal Retensi Arsip Test"])
        ws.append([2, "146", '"PERATURAN DAERAH TEST NOMOR 3 TAHUN 2012"', "", "", "pandun", 2, 2, "Retribusi Jasa Test"])
        ws.append([3, "146", "KEPUTUSAN BERSAMA TEST", "", "", "KEBIJAKAN PUPBLIK", "", "", "Keterangan Default Stok"])
        ws.append([4, "", "", "", "", "", "", "", ""])  # baris kosong hanya No

        buf = io.BytesIO()
        wb.save(buf)
        buf.seek(0)

        res = self.client.post(
            "/import-excel",
            data={"file": (buf, "daftar_buku_client.xlsx")},
            content_type="multipart/form-data",
            follow_redirects=True,
        )
        self.assertEqual(res.status_code, 200)
        self.assertIn(b"Sukses mengimpor 3 data buku", res.data)

        conn = database.get_standalone_db()
        try:
            row1 = conn.execute(
                "SELECT b.*, k.nama AS kategori_nama FROM buku b LEFT JOIN kategori k ON b.kategori_id = k.id WHERE b.judul = ?",
                ("PERATURAN WALIKOTA TEST NOMER 34 TAHUN 2013",),
            ).fetchone()
            self.assertIsNotNone(row1)
            self.assertRegex(row1["kode"], r"^BK-\d{3,}$")
            self.assertEqual(row1["isbn"], "978-602-1234-56-7")
            self.assertEqual(row1["deskripsi"], "Jadwal Retensi Arsip Test")
            self.assertNotIn("Jadwal Retensi Arsip Test", row1["judul"])
            self.assertEqual(row1["kategori_nama"], "Administrasi")
            self.assertEqual(row1["jumlah"], 1)

            row2 = conn.execute(
                "SELECT b.*, k.nama AS kategori_nama FROM buku b LEFT JOIN kategori k ON b.kategori_id = k.id WHERE b.judul = ?",
                ("PERATURAN DAERAH TEST NOMOR 3 TAHUN 2012",),
            ).fetchone()
            self.assertIsNotNone(row2)
            self.assertRegex(row2["kode"], r"^BK-\d{3,}$")
            self.assertNotEqual(row1["kode"], row2["kode"])
            self.assertEqual(row2["kategori_nama"], "Panduan")
            self.assertEqual(row2["jumlah"], 2)

            row3 = conn.execute(
                "SELECT b.*, k.nama AS kategori_nama FROM buku b LEFT JOIN kategori k ON b.kategori_id = k.id WHERE b.judul = ?",
                ("KEPUTUSAN BERSAMA TEST",),
            ).fetchone()
            self.assertIsNotNone(row3)
            self.assertRegex(row3["kode"], r"^BK-\d{3,}$")
            self.assertEqual(row3["kategori_nama"], "Kebijakan Publik")
            self.assertEqual(row3["jumlah"], 1)
        finally:
            conn.close()

        # Pastikan pencarian bekerja untuk ISBN dan Deskripsi
        res_search_desc = self.client.get("/buku?q=Jadwal Retensi Arsip Test")
        self.assertEqual(res_search_desc.status_code, 200)
        self.assertIn(b"PERATURAN WALIKOTA TEST NOMER 34 TAHUN 2013", res_search_desc.data)

        res_search_isbn = self.client.get("/buku?q=978-602-1234-56-7")
        self.assertEqual(res_search_isbn.status_code, 200)
        self.assertIn(b"PERATURAN WALIKOTA TEST NOMER 34 TAHUN 2013", res_search_isbn.data)


if __name__ == "__main__":
    unittest.main()
