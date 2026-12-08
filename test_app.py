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


if __name__ == "__main__":
    unittest.main()
