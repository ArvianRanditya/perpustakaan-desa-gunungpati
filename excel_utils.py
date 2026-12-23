import io
import csv
import re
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
        "Tahun Terbit", "Kategori", "Jumlah Eksemplar", "Lokasi Rak",
        "ISBN", "Deskripsi"
    ]
    ws.append(headers)

    for col_num in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_num)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")

    # Contoh baris
    sample_rows = [
        ["BK-101", "Kisah Petualangan Si Kancil", "Kak Seto", "Erlangga", 2021, "Buku Anak & Cerita Bergambar", 3, "Rak C-1", "978-602-0000-01-1", "Kumpulan dongeng fabel anak"],
        ["BK-102", "Dasar-Dasar Pertanian Desa", "Ir. Soekarno", "Agro Media", 2019, "Sains & Teknologi", 2, "Rak B-1", "", "Panduan budidaya lahan pekarangan"],
        ["BK-103", "Kumpulan Cerita Rakyat Jawa", "Suwito", "Balai Pustaka", 2017, "Fiksi & Sastra", 1, "Rak A-2", "", ""]
    ]

    for row_data in sample_rows:
        ws.append(row_data)

    for row in ws.iter_rows(min_row=2, max_row=4, min_col=1, max_col=len(headers)):
        for cell in row:
            cell.border = thin_border
            cell.alignment = Alignment(vertical="center")

    # Atur lebar kolom otomatis
    col_widths = {1: 15, 2: 35, 3: 25, 4: 25, 5: 14, 6: 28, 7: 18, 8: 15, 9: 20, 10: 36}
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
        "Tahun", "Kategori", "Jumlah", "Lokasi Rak", "ISBN", "Deskripsi"
    ]
    ws.append(headers)

    for col_num in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_num)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")

    for i, b in enumerate(buku_list, start=1):
        keys = b.keys() if hasattr(b, "keys") else ()
        isbn_val = b["isbn"] if "isbn" in keys else ""
        deskripsi_val = b["deskripsi"] if "deskripsi" in keys else ""
        ws.append([
            i,
            b["kode"] or "",
            b["judul"] or "",
            b["pengarang"] or "-",
            b["penerbit"] or "-",
            b["tahun"] or "-",
            b["kategori_nama"] or "Tanpa Kategori",
            b["jumlah"] if b["jumlah"] is not None else 1,
            b["rak"] or "-",
            isbn_val or "-",
            deskripsi_val or "-"
        ])

    max_row = len(buku_list) + 1
    for row in ws.iter_rows(min_row=2, max_row=max_row, min_col=1, max_col=len(headers)):
        for cell in row:
            cell.border = thin_border
            cell.alignment = Alignment(vertical="center")

    col_widths = {1: 6, 2: 15, 3: 35, 4: 25, 5: 25, 6: 10, 7: 25, 8: 10, 9: 15, 10: 20, 11: 36}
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


CATEGORY_NORMALIZATION_MAP = {
    "adminitrasi": "Administrasi",
    "admdinistrasi": "Administrasi",
    "administrasi": "Administrasi",
    "pandun": "Panduan",
    "pandua": "Panduan",
    "panduan": "Panduan",
    "pedoman": "Pedoman",
    "kebijakan pupblik": "Kebijakan Publik",
    "kebijakan publik": "Kebijakan Publik",
}


def _clean_text(value):
    """Merapikan spasi dan menghapus tanda kutip ganda berlebih di awal/akhir teks."""
    if value is None:
        return ""
    text = str(value).replace("\r", " ").replace("\n", " ").strip()
    text = re.sub(r"\s+", " ", text)
    while text.startswith('"'):
        text = text[1:].strip()
    while text.endswith('"'):
        text = text[:-1].strip()
    return text


def _normalize_kategori(value):
    """Menormalisasi typo dan kapitalisasi umum pada nama kategori."""
    cleaned = _clean_text(value)
    if not cleaned:
        return ""
    key = cleaned.lower()
    if key in CATEGORY_NORMALIZATION_MAP:
        return CATEGORY_NORMALIZATION_MAP[key]
    if cleaned.isupper() or cleaned.islower():
        return cleaned.title()
    return cleaned


def _detect_header_mapping(row):
    """
    Memetakan nama kolom header ke field internal.
    Mengembalikan (mapping_dict, is_header_row, is_client_format).
    """
    mapping = {}
    normalized = [str(c).strip().lower().rstrip("*").strip() for c in row]

    for idx, h in enumerate(normalized):
        if not h:
            continue
        if h in ("no", "no.", "nomor") and "no" not in mapping:
            mapping["no"] = idx
        elif "kode" in h and "kode" not in mapping:
            mapping["kode"] = idx
        elif "judul" in h and "judul" not in mapping:
            mapping["judul"] = idx
        elif ("pengarang" in h or "penulis" in h) and "pengarang" not in mapping:
            mapping["pengarang"] = idx
        elif "penerbit" in h and "penerbit" not in mapping:
            mapping["penerbit"] = idx
        elif "tahun" in h and "tahun" not in mapping:
            mapping["tahun"] = idx
        elif "isbn" in h and "isbn" not in mapping:
            mapping["isbn"] = idx
        elif "kategori" in h and "kategori" not in mapping:
            mapping["kategori"] = idx
        elif ("total eksemplar" in h or "jumlah" in h or "stok" in h) and "jumlah" not in mapping:
            mapping["jumlah"] = idx
        elif "rak" in h and "rak" not in mapping:
            mapping["rak"] = idx
        elif ("deskripsi" in h or "keterangan" in h) and "deskripsi" not in mapping:
            mapping["deskripsi"] = idx
        elif "tersedia" in h and "tersedia" not in mapping:
            mapping["tersedia"] = idx

    is_header = "judul" in mapping or ("kode" in mapping and len(mapping) >= 2)
    is_client_format = is_header and any(
        k in mapping for k in ("no", "tersedia", "deskripsi", "isbn")
    )
    return mapping, is_header, is_client_format


def _next_bk_number(existing_kodes):
    """Mencari angka terbesar dari kode berpola BK-NNN agar generator selalu unik."""
    max_num = 0
    for kode in existing_kodes:
        m = re.match(r"^BK-(\d+)$", kode.strip().upper())
        if m:
            max_num = max(max_num, int(m.group(1)))
    return max_num + 1


def _get_cell(row, mapping, field):
    idx = mapping.get(field)
    if idx is None or idx >= len(row):
        return ""
    return row[idx]


def import_buku_from_file(file_storage, conn, standardize_codes=None):
    """
    Membaca file Excel (.xlsx) atau CSV dan mengimpor ke tabel buku.
    Mendukung format template standar aplikasi maupun format daftar buku client
    (dengan kolom No, Penulis, ISBN, Total Eksemplar, Tersedia, Deskripsi, serta header ganda).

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
    next_code_num = _next_bk_number(existing_kodes)

    rows_to_process = []

    if filename.endswith(".xlsx"):
        wb = openpyxl.load_workbook(file_storage, data_only=True)
        ws = wb.active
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

    # Deteksi baris header (bisa 1 baris atau 2 baris header ganda)
    mapping, is_header, is_client_format = _detect_header_mapping(rows_to_process[0])
    start_idx = 0
    if is_header:
        start_idx = 1
        # Cek apakah baris ke-2 juga merupakan header ganda (mis. baris 1 '3 | Kode | Judul' dan baris 2 'No | Kode | Judul')
        if len(rows_to_process) > 1:
            mapping2, is_header2, is_client2 = _detect_header_mapping(rows_to_process[1])
            if is_header2:
                mapping = mapping2
                is_client_format = is_client_format or is_client2
                start_idx = 2
    else:
        # Fallback posisi kolom default template lama
        mapping = {
            "kode": 0,
            "judul": 1,
            "pengarang": 2,
            "penerbit": 3,
            "tahun": 4,
            "kategori": 5,
            "jumlah": 6,
            "rak": 7,
            "isbn": 8,
            "deskripsi": 9,
        }

    if standardize_codes is None:
        standardize_codes = is_client_format

    success_count = 0
    skipped_count = 0
    errors = []

    for idx, row in enumerate(rows_to_process[start_idx:], start=start_idx + 1):
        if not row or all(c == "" for c in row):
            continue

        kode = _get_cell(row, mapping, "kode").strip()
        judul = _clean_text(_get_cell(row, mapping, "judul"))
        pengarang = _clean_text(_get_cell(row, mapping, "pengarang"))
        penerbit = _clean_text(_get_cell(row, mapping, "penerbit"))
        tahun_str = _get_cell(row, mapping, "tahun").strip()
        kategori_str = _normalize_kategori(_get_cell(row, mapping, "kategori"))
        jumlah_str = _get_cell(row, mapping, "jumlah").strip()
        rak = _clean_text(_get_cell(row, mapping, "rak"))
        isbn = _clean_text(_get_cell(row, mapping, "isbn"))
        deskripsi = _clean_text(_get_cell(row, mapping, "deskripsi"))

        # Lewati baris yang benar-benar kosong isinya (mis. hanya nomor urut 'No' terisi)
        if not any([kode, judul, pengarang, penerbit, kategori_str, isbn, deskripsi]):
            continue

        if not judul:
            skipped_count += 1
            errors.append(f"Baris {idx}: Judul buku tidak boleh kosong (Dilewati).")
            continue

        if standardize_codes:
            # Seragamkan kode buku menjadi BK-001, BK-002, ...
            while f"BK-{next_code_num:03d}" in existing_kodes:
                next_code_num += 1
            kode_clean = f"BK-{next_code_num:03d}"
            next_code_num += 1
        else:
            if not kode:
                skipped_count += 1
                errors.append(f"Baris {idx}: Kode atau Judul buku tidak boleh kosong (Dilewati).")
                continue
            kode_clean = kode.upper()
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
            kat_key = kategori_str.lower()
            if kat_key in kategori_map:
                kategori_id = kategori_map[kat_key]
            else:
                # Tambah kategori baru otomatis
                cursor.execute("INSERT INTO kategori (nama) VALUES (?)", (kategori_str,))
                kategori_id = cursor.lastrowid
                kategori_map[kat_key] = kategori_id

        try:
            cursor.execute(
                """INSERT INTO buku (kode, judul, pengarang, penerbit, tahun, kategori_id, jumlah, rak, isbn, deskripsi)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    kode_clean,
                    judul,
                    pengarang or None,
                    penerbit or None,
                    tahun,
                    kategori_id,
                    jumlah,
                    rak or None,
                    isbn or None,
                    deskripsi or None,
                )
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
