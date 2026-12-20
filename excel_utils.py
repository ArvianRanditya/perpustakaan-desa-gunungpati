import io
import csv
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side


def generate_template():
    """Menghasilkan file template Excel untuk import data buku."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Template Buku"

    # Styling
    header_fill = PatternFill(start_color="1F4E79", end_color="1F4E79", fill_type="solid")
    header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    thin_border = Border(
        left=Side(style='thin', color='D9D9D9'),
        right=Side(style='thin', color='D9D9D9'),
        top=Side(style='thin', color='D9D9D9'),
        bottom=Side(style='thin', color='D9D9D9')
    )

    headers = [
        "Kode Buku*", "Judul Buku*", "Pengarang", "Penerbit", 
        "Tahun Terbit", "Kategori", "Jumlah Eksemplar", "Lokasi Rak"
    ]
    ws.append(headers)

    for col_num in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_num)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")

    # Contoh baris
    sample_rows = [
        ["BK-101", "Kisah Petualangan Si Kancil", "Kak Seto", "Erlangga", 2021, "Buku Anak & Cerita Bergambar", 3, "Rak C-1"],
        ["BK-102", "Dasar-Dasar Pertanian Desa", "Ir. Soekarno", "Agro Media", 2019, "Sains & Teknologi", 2, "Rak B-1"],
        ["BK-103", "Kumpulan Cerita Rakyat Jawa", "Suwito", "Balai Pustaka", 2017, "Fiksi & Sastra", 1, "Rak A-2"]
    ]

    for row_data in sample_rows:
        ws.append(row_data)

    for row in ws.iter_rows(min_row=2, max_row=4, min_col=1, max_col=len(headers)):
        for cell in row:
            cell.border = thin_border
            cell.alignment = Alignment(vertical="center")

    # Atur lebar kolom otomatis
    col_widths = {1: 15, 2: 35, 3: 25, 4: 25, 5: 14, 6: 28, 7: 18, 8: 15}
    for col_idx, width in col_widths.items():
        ws.column_dimensions[openpyxl.utils.get_column_letter(col_idx)].width = width

    # Beri petunjuk di bawah
    ws.cell(row=6, column=1, value="* Catatan:").font = Font(bold=True, color="C00000")
    ws.cell(row=7, column=1, value="1. Kolom bertanda * (Kode Buku dan Judul Buku) wajib diisi.").font = Font(italic=True)
    ws.cell(row=8, column=1, value="2. Kode buku harus unik dan tidak boleh ada yang sama dengan buku yang sudah tersimpan.").font = Font(italic=True)
    ws.cell(row=9, column=1, value="3. Kategori yang belum ada di sistem akan otomatis ditambahkan.").font = Font(italic=True)

    output = io.BytesIO()
    wb.save(output)
    output.seek(0)
    return output


def export_buku_to_excel(buku_list):
    """Mengekspor daftar buku ke file Excel."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Daftar Buku"

    header_fill = PatternFill(start_color="203764", end_color="203764", fill_type="solid")
    header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    thin_border = Border(
        left=Side(style='thin', color='E0E0E0'),
        right=Side(style='thin', color='E0E0E0'),
        top=Side(style='thin', color='E0E0E0'),
        bottom=Side(style='thin', color='E0E0E0')
    )

    headers = [
        "No", "Kode Buku", "Judul Buku", "Pengarang", "Penerbit",
        "Tahun", "Kategori", "Jumlah", "Lokasi Rak"
    ]
    ws.append(headers)

    for col_num in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_num)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")

    for i, b in enumerate(buku_list, start=1):
        ws.append([
            i,
            b["kode"] or "",
            b["judul"] or "",
            b["pengarang"] or "-",
            b["penerbit"] or "-",
            b["tahun"] or "-",
            b["kategori_nama"] or "Tanpa Kategori",
            b["jumlah"] if b["jumlah"] is not None else 1,
            b["rak"] or "-"
        ])

    max_row = len(buku_list) + 1
    for row in ws.iter_rows(min_row=2, max_row=max_row, min_col=1, max_col=len(headers)):
        for cell in row:
            cell.border = thin_border
            cell.alignment = Alignment(vertical="center")

    col_widths = {1: 6, 2: 15, 3: 35, 4: 25, 5: 25, 6: 10, 7: 25, 8: 10, 9: 15}
    for col_idx, width in col_widths.items():
        ws.column_dimensions[openpyxl.utils.get_column_letter(col_idx)].width = width

    output = io.BytesIO()
    wb.save(output)
    output.seek(0)
    return output


def export_peminjaman_to_excel(peminjaman_list, sheet_title="Laporan Sirkulasi"):
    """Mengekspor data peminjaman/pengembalian buku ke file Excel formal."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = sheet_title[:31]

    header_fill = PatternFill(start_color="203764", end_color="203764", fill_type="solid")
    header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    thin_border = Border(
        left=Side(style='thin', color='E0E0E0'),
        right=Side(style='thin', color='E0E0E0'),
        top=Side(style='thin', color='E0E0E0'),
        bottom=Side(style='thin', color='E0E0E0')
    )

    headers = [
        "No", "Kode Buku", "Judul Buku", "Nama Peminjam", "No. HP",
        "Tgl Pinjam", "Batas Kembali", "Status", "Keterangan / Warning"
    ]
    ws.append(headers)

    for col_num in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_num)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")

    for i, p in enumerate(peminjaman_list, start=1):
        status_label = "Sudah Dikembalikan" if p.get("status") == "kembali" else "Belum Dikembalikan"
        if p.get("hari_terlambat", 0) > 0:
            ket = f"Terlambat {p['hari_terlambat']} hari (Warning denda: {p['estimasi_denda_fmt']})"
        elif p.get("catatan"):
            ket = p["catatan"]
        else:
            ket = "-"

        ws.append([
            i,
            p.get("buku_kode") or "",
            p.get("buku_judul") or "",
            p.get("anggota_nama") or "",
            p.get("anggota_hp") or "-",
            p.get("tgl_pinjam") or "-",
            p.get("tgl_kembali") or "-",
            status_label,
            ket,
        ])

    max_row = len(peminjaman_list) + 1
    for row in ws.iter_rows(min_row=2, max_row=max_row, min_col=1, max_col=len(headers)):
        for cell in row:
            cell.border = thin_border
            cell.alignment = Alignment(vertical="center")

    col_widths = {1: 6, 2: 14, 3: 32, 4: 24, 5: 16, 6: 14, 7: 14, 8: 20, 9: 36}
    for col_idx, width in col_widths.items():
        ws.column_dimensions[openpyxl.utils.get_column_letter(col_idx)].width = width

    output = io.BytesIO()
    wb.save(output)
    output.seek(0)
    return output


def import_buku_from_file(file_storage, conn):
    """
    Membaca file Excel (.xlsx) atau CSV dan mengimpor ke tabel buku.
    Mengembalikan dictionary hasil import: {success_count, skipped_count, errors}.
    """
    filename = file_storage.filename.lower()
    cursor = conn.cursor()

    # Dapatkan mapping kategori yang sudah ada
    cursor.execute("SELECT id, LOWER(nama) as nama_lower FROM kategori")
    kategori_map = {row["nama_lower"]: row["id"] for row in cursor.fetchall()}

    # Dapatkan kode buku yang sudah ada
    cursor.execute("SELECT kode FROM buku")
    existing_kodes = {row["kode"].strip().upper() for row in cursor.fetchall()}

    rows_to_process = []

    if filename.endswith(".xlsx"):
        wb = openpyxl.load_workbook(file_storage, data_only=True)
        ws = wb.active
        # Ambil baris-baris
        for r in ws.iter_rows(values_only=True):
            if any(cell is not None and str(cell).strip() != "" for cell in r):
                rows_to_process.append([str(c).strip() if c is not None else "" for c in r])
    elif filename.endswith(".csv"):
        file_bytes = file_storage.read()
        try:
            content = file_bytes.decode("utf-8")
        except UnicodeDecodeError:
            content = file_bytes.decode("latin-1")
        reader = csv.reader(io.StringIO(content))
        for r in reader:
            if any(cell.strip() != "" for cell in r):
                rows_to_process.append([c.strip() for c in r])
    else:
        return {"success_count": 0, "skipped_count": 0, "errors": ["Format file tidak didukung. Harap gunakan file .xlsx atau .csv."]}

    if not rows_to_process:
        return {"success_count": 0, "skipped_count": 0, "errors": ["File kosong atau tidak memiliki data yang valid."]}

    # Periksa apakah baris pertama header
    header_candidate = [c.lower() for c in rows_to_process[0]]
    start_idx = 0
    if any("kode" in h or "judul" in h for h in header_candidate):
        start_idx = 1

    success_count = 0
    skipped_count = 0
    errors = []

    for idx, row in enumerate(rows_to_process[start_idx:], start=start_idx + 1):
        if not row or all(c == "" for c in row):
            continue

        # Format minimal: kode, judul, pengarang, penerbit, tahun, kategori, jumlah, rak
        kode = row[0] if len(row) > 0 else ""
        judul = row[1] if len(row) > 1 else ""
        pengarang = row[2] if len(row) > 2 else ""
        penerbit = row[3] if len(row) > 3 else ""
        tahun_str = row[4] if len(row) > 4 else ""
        kategori_str = row[5] if len(row) > 5 else ""
        jumlah_str = row[6] if len(row) > 6 else ""
        rak = row[7] if len(row) > 7 else ""

        if not kode or not judul:
            skipped_count += 1
            errors.append(f"Baris {idx}: Kode atau Judul buku tidak boleh kosong (Dilewati).")
            continue

        kode_clean = kode.strip().upper()
        if kode_clean in existing_kodes:
            skipped_count += 1
            errors.append(f"Baris {idx}: Kode '{kode_clean}' sudah ada di database (Dilewati).")
            continue

        # Validasi tahun
        tahun = None
        if tahun_str:
            try:
                tahun = int(float(tahun_str))
            except ValueError:
                tahun = None

        # Validasi jumlah
        jumlah = 1
        if jumlah_str:
            try:
                jumlah = max(0, int(float(jumlah_str)))
            except ValueError:
                jumlah = 1

        # Kategori
        kategori_id = None
        if kategori_str:
            kat_key = kategori_str.strip().lower()
            if kat_key in kategori_map:
                kategori_id = kategori_map[kat_key]
            else:
                # Tambah kategori baru otomatis
                cursor.execute("INSERT INTO kategori (nama) VALUES (?)", (kategori_str.strip(),))
                kategori_id = cursor.lastrowid
                kategori_map[kat_key] = kategori_id

        try:
            cursor.execute(
                """INSERT INTO buku (kode, judul, pengarang, penerbit, tahun, kategori_id, jumlah, rak)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (kode_clean, judul, pengarang, penerbit, tahun, kategori_id, jumlah, rak)
            )
            existing_kodes.add(kode_clean)
            success_count += 1
        except Exception as e:
            skipped_count += 1
            errors.append(f"Baris {idx} ({kode_clean}): Terjadi kesalahan - {str(e)}")

    conn.commit()
    return {
        "success_count": success_count,
        "skipped_count": skipped_count,
        "errors": errors
    }
