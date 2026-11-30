import os
import re
import sqlite3
from datetime import datetime
from pathlib import Path
from flask import Flask, flash, redirect, render_template, request, send_from_directory, url_for
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill, Border, Side
from openpyxl.utils import get_column_letter
from database import get_db_connection, DATABASE_PATH, BASE_DIR

app = Flask(__name__)
app.secret_key = os.environ.get("SMARTPOS_SECRET_KEY", "smartpos-development-key")
EXPORT_DIR = BASE_DIR / "exports"
BACKUP_DIR = BASE_DIR / "backups"
EXPORT_DIR.mkdir(exist_ok=True)
BACKUP_DIR.mkdir(exist_ok=True)


def rupiah(value):
    return f"Rp{int(value or 0):,}".replace(",", ".")


def waktu(timestamp):
    """Mengubah timestamp file (detik) menjadi teks tanggal yang mudah dibaca."""
    return datetime.fromtimestamp(timestamp).strftime("%Y-%m-%d %H:%M:%S")


app.jinja_env.filters["rupiah"] = rupiah
app.jinja_env.filters["waktu"] = waktu


def read_int(form, field, label, minimum=0):
    try:
        value = int(form.get(field, ""))
        if value < minimum:
            raise ValueError
        return value
    except (TypeError, ValueError):
        raise ValueError(f"{label} harus berupa angka minimal {minimum}.")


def read_category(form):
    """Kategori wajib dipilih dari daftar; pesan dibuat jelas untuk pengguna."""
    value = form.get("kategori_id", "")
    if not value.isdigit() or int(value) < 1:
        raise ValueError("Kategori wajib dipilih.")
    return int(value)


@app.route("/")
def dashboard():
    db = get_db_connection()
    try:
        # MATERI 4: SELECT data; MATERI 8: ORDER BY dan LIMIT
        # Agregasi jumlah jenis produk dan total stok seluruh produk.
        stats = db.execute("SELECT COUNT(*) AS total_produk, COALESCE(SUM(stok), 0) AS total_stok FROM produk").fetchone()
        today = datetime.now().strftime("%Y-%m-%d")
        # Jumlah transaksi dan pendapatan hari ini; tanggal dikirim lewat placeholder ?.
        today_stats = db.execute("SELECT COUNT(*) AS jumlah, COALESCE(SUM(total_harga), 0) AS pendapatan FROM transaksi WHERE date(tanggal_transaksi) = ?", (today,)).fetchone()
        # INNER JOIN untuk menampilkan nama kategori dari produk yang stoknya rendah.
        low_stock = db.execute("SELECT p.*, k.nama_kategori FROM produk p INNER JOIN kategori k ON k.id = p.kategori_id WHERE p.stok <= 5 ORDER BY p.stok, p.nama_produk").fetchall()
        latest = db.execute("SELECT * FROM transaksi ORDER BY tanggal_transaksi DESC, id DESC LIMIT 5").fetchall()
        # Lima produk terlaris: SUM jumlah terjual per produk (GROUP BY),
        # diurutkan dari yang terbanyak (ORDER BY ... DESC) lalu diambil 5 (LIMIT).
        best_sellers = db.execute(
            """SELECT p.kode_produk, p.nama_produk,
                      SUM(d.jumlah) AS total_terjual,
                      SUM(d.subtotal) AS total_pendapatan
               FROM detail_transaksi d
               INNER JOIN produk p ON p.id = d.produk_id
               GROUP BY d.produk_id
               ORDER BY total_terjual DESC, total_pendapatan DESC
               LIMIT ?""",
            (5,),
        ).fetchall()
    finally:
        db.close()
    return render_template("dashboard.html", stats=stats, today_stats=today_stats, low_stock=low_stock, latest=latest, best_sellers=best_sellers)


@app.route("/kategori")
def kategori():
    db = get_db_connection()
    try:
        # LEFT JOIN + GROUP BY: kategori tanpa produk tetap tampil dengan jumlah 0.
        rows = db.execute("SELECT k.*, COUNT(p.id) AS jumlah_produk FROM kategori k LEFT JOIN produk p ON p.kategori_id = k.id GROUP BY k.id ORDER BY k.nama_kategori").fetchall()
    finally:
        db.close()
    return render_template("kategori.html", categories=rows)


@app.post("/kategori/tambah")
def kategori_tambah():
    name = request.form.get("nama_kategori", "").strip()
    if not name:
        flash("Nama kategori wajib diisi.", "danger")
    else:
        db = get_db_connection()
        try:
            db.execute("INSERT INTO kategori (nama_kategori) VALUES (?)", (name,))
            db.commit()
            flash("Kategori berhasil ditambahkan.", "success")
        except sqlite3.IntegrityError:
            flash("Nama kategori sudah digunakan.", "danger")
        finally:
            db.close()
    return redirect(url_for("kategori"))


@app.post("/kategori/edit/<int:category_id>")
def kategori_edit(category_id):
    name = request.form.get("nama_kategori", "").strip()
    # NOT NULL tidak menolak string kosong, jadi nama kosong harus dicek di sini.
    if not name:
        flash("Nama kategori wajib diisi.", "danger")
        return redirect(url_for("kategori"))
    db = get_db_connection()
    try:
        updated = db.execute("UPDATE kategori SET nama_kategori = ? WHERE id = ?", (name, category_id))
        db.commit()
        if updated.rowcount:
            flash("Kategori berhasil diubah.", "success")
        else:
            flash("Kategori tidak ditemukan.", "danger")
    except sqlite3.IntegrityError:
        flash("Nama kategori sudah digunakan.", "danger")
    finally:
        db.close()
    return redirect(url_for("kategori"))


@app.post("/kategori/hapus/<int:category_id>")
def kategori_hapus(category_id):
    db = get_db_connection()
    try:
        # Kategori yang masih dipakai produk tidak boleh dihapus.
        used = db.execute("SELECT COUNT(*) AS jumlah FROM produk WHERE kategori_id = ?", (category_id,)).fetchone()["jumlah"]
        if used:
            flash("Kategori tidak dapat dihapus karena masih digunakan produk.", "danger")
        else:
            deleted = db.execute("DELETE FROM kategori WHERE id = ?", (category_id,))
            db.commit()
            if deleted.rowcount:
                flash("Kategori berhasil dihapus.", "success")
            else:
                flash("Kategori tidak ditemukan.", "danger")
    finally:
        db.close()
    return redirect(url_for("kategori"))


def product_form(product=None, values=None):
    """Menampilkan form produk; values berisi isian terakhir saat simpan gagal."""
    db = get_db_connection()
    try:
        categories = db.execute("SELECT * FROM kategori ORDER BY nama_kategori").fetchall()
    finally:
        db.close()
    return render_template("produk_form.html", product=product, values=values, categories=categories)


@app.route("/produk")
def produk():
    keyword = request.args.get("q", "").strip()
    category = request.args.get("kategori", "")
    low = request.args.get("stok_rendah", "")
    sort = request.args.get("sort", "nama")
    # Urutan hanya boleh dari daftar ini, sehingga input pengguna tidak masuk ke SQL.
    allowed = {"nama": "p.nama_produk ASC", "harga_asc": "p.harga ASC", "harga_desc": "p.harga DESC", "stok": "p.stok ASC"}
    clauses, params = [], []
    # Pencarian LIKE dengan placeholder ?; nilai % ditambahkan di parameter, bukan di SQL.
    if keyword:
        clauses.append("(p.kode_produk LIKE ? OR p.nama_produk LIKE ?)")
        params += [f"%{keyword}%", f"%{keyword}%"]
    if category.isdigit():
        clauses.append("p.kategori_id = ?")
        params.append(int(category))
    if low:
        clauses.append("p.stok <= 5")
    sql = "SELECT p.*, k.nama_kategori FROM produk p INNER JOIN kategori k ON p.kategori_id = k.id"
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    sql += " ORDER BY " + allowed.get(sort, allowed["nama"])
    db = get_db_connection()
    try:
        products = db.execute(sql, params).fetchall()
        categories = db.execute("SELECT * FROM kategori ORDER BY nama_kategori").fetchall()
    finally:
        db.close()
    return render_template("produk.html", products=products, categories=categories, q=keyword, selected_category=category, low=low, sort=sort)


@app.route("/produk/tambah", methods=["GET", "POST"])
def produk_tambah():
    if request.method == "GET":
        return product_form()
    try:
        code, name = request.form.get("kode_produk", "").strip(), request.form.get("nama_produk", "").strip()
        if not code or not name:
            raise ValueError("Kode dan nama produk wajib diisi.")
        category = read_category(request.form)
        price = read_int(request.form, "harga", "Harga")
        stock = read_int(request.form, "stok", "Stok")
        db = get_db_connection()
        try:
            # INSERT dengan parameterized query; kode duplikat ditolak oleh UNIQUE.
            db.execute("INSERT INTO produk (kode_produk, nama_produk, kategori_id, harga, stok) VALUES (?, ?, ?, ?, ?)", (code, name, category, price, stock))
            db.commit()
        finally:
            db.close()
        flash("Produk berhasil ditambahkan.", "success")
        return redirect(url_for("produk"))
    except (ValueError, sqlite3.IntegrityError) as error:
        flash("Gagal menambah produk: " + ("Kode duplikat atau kategori tidak valid." if isinstance(error, sqlite3.IntegrityError) else str(error)), "danger")
        return product_form(values=request.form)


@app.route("/produk/edit/<int:product_id>", methods=["GET", "POST"])
def produk_edit(product_id):
    db = get_db_connection()
    try:
        product = db.execute("SELECT * FROM produk WHERE id = ?", (product_id,)).fetchone()
    finally:
        db.close()
    if not product:
        flash("Produk tidak ditemukan.", "danger")
        return redirect(url_for("produk"))
    if request.method == "GET":
        return product_form(product)
    try:
        name = request.form.get("nama_produk", "").strip()
        if not name:
            raise ValueError("Nama produk wajib diisi.")
        category = read_category(request.form)
        price = read_int(request.form, "harga", "Harga")
        stock = read_int(request.form, "stok", "Stok")
        db = get_db_connection()
        try:
            # UPDATE data produk berdasarkan id.
            db.execute("UPDATE produk SET nama_produk = ?, kategori_id = ?, harga = ?, stok = ? WHERE id = ?", (name, category, price, stock, product_id))
            db.commit()
        finally:
            db.close()
        flash("Produk berhasil diubah.", "success")
        return redirect(url_for("produk"))
    except (ValueError, sqlite3.IntegrityError) as error:
        flash("Gagal mengubah produk: " + ("Kategori tidak valid." if isinstance(error, sqlite3.IntegrityError) else str(error)), "danger")
        return product_form(product, values=request.form)


@app.post("/produk/hapus/<int:product_id>")
def produk_hapus(product_id):
    db = get_db_connection()
    try:
        # DELETE data; FOREIGN KEY menolak hapus produk yang punya transaksi.
        deleted = db.execute("DELETE FROM produk WHERE id = ?", (product_id,))
        db.commit()
        if deleted.rowcount:
            flash("Produk berhasil dihapus.", "success")
        else:
            flash("Produk tidak ditemukan.", "danger")
    except sqlite3.IntegrityError:
        flash("Produk tidak dapat dihapus karena memiliki riwayat transaksi.", "danger")
    finally:
        db.close()
    return redirect(url_for("produk"))


@app.route("/kasir")
def kasir():
    db = get_db_connection()
    try:
        # Hanya produk yang masih punya stok yang bisa dijual.
        products = db.execute("SELECT * FROM produk WHERE stok > 0 ORDER BY nama_produk").fetchall()
    finally:
        db.close()
    return render_template("kasir.html", products=products)


def parse_cart(items):
    """Mengubah teks keranjang "id:jumlah,id:jumlah" menjadi dict {id: jumlah}."""
    requested = {}
    for part in items.split(","):
        if not part:
            continue
        try:
            pid, qty = part.split(":")
            pid, qty = int(pid), int(qty)
        except ValueError:
            raise ValueError("Data keranjang tidak valid. Muat ulang halaman Kasir lalu coba lagi.")
        if qty <= 0:
            raise ValueError("Jumlah pembelian tidak valid.")
        requested[pid] = requested.get(pid, 0) + qty
    return requested


def parse_payment(value):
    value = (value or "").strip()
    if not value:
        raise ValueError("Jumlah bayar wajib diisi.")
    try:
        payment = int(value)
    except ValueError:
        raise ValueError("Jumlah bayar harus berupa angka bulat tanpa titik atau koma.")
    if payment < 0:
        raise ValueError("Jumlah bayar tidak boleh negatif.")
    return payment


@app.post("/kasir/checkout")
def checkout():
    db = None
    try:
        requested = parse_cart(request.form.get("items", ""))
        if not requested:
            raise ValueError("Keranjang masih kosong.")
        payment = parse_payment(request.form.get("jumlah_bayar"))
        db = get_db_connection()
        # BEGIN IMMEDIATE mengunci database untuk penulisan sampai commit/rollback.
        db.execute("BEGIN IMMEDIATE")
        verified = []
        for pid, qty in requested.items():
            # Harga dan stok selalu dibaca ulang dari database, bukan dari browser.
            product = db.execute("SELECT * FROM produk WHERE id = ?", (pid,)).fetchone()
            if not product:
                raise ValueError("Produk tidak tersedia.")
            if product["stok"] < qty:
                raise ValueError(f"Stok {product['nama_produk']} tidak mencukupi.")
            verified.append((product, qty))
        total = sum(product["harga"] * qty for product, qty in verified)
        if payment < total:
            raise ValueError("Uang pembayaran kurang dari total transaksi.")
        code = "TRX-" + datetime.now().strftime("%Y%m%d%H%M%S%f")
        cursor = db.execute("INSERT INTO transaksi (kode_transaksi, tanggal_transaksi, total_harga, jumlah_bayar, kembalian) VALUES (?, ?, ?, ?, ?)", (code, datetime.now().strftime("%Y-%m-%d %H:%M:%S"), total, payment, payment - total))
        transaction_id = cursor.lastrowid
        for product, qty in verified:
            # Nama dan harga disimpan ulang (snapshot) agar riwayat tidak berubah saat produk diedit.
            db.execute("INSERT INTO detail_transaksi (transaksi_id, produk_id, nama_produk, harga_satuan, jumlah, subtotal) VALUES (?, ?, ?, ?, ?, ?)", (transaction_id, product["id"], product["nama_produk"], product["harga"], qty, product["harga"] * qty))
            # Syarat stok >= ? mencegah stok menjadi negatif.
            updated = db.execute("UPDATE produk SET stok = stok - ? WHERE id = ? AND stok >= ?", (qty, product["id"], qty))
            if updated.rowcount != 1:
                raise ValueError("Stok berubah dan tidak mencukupi.")
        # MATERI 11: COMMIT dan ROLLBACK — atomicity: semua berhasil atau semua dibatalkan.
        db.commit()
        flash("Transaksi berhasil disimpan.", "success")
        return redirect(url_for("transaksi_detail", transaction_id=transaction_id))
    except Exception as error:
        if db is not None:
            db.rollback()
        message = str(error) if isinstance(error, ValueError) else "Terjadi kesalahan saat menyimpan transaksi. Silakan coba lagi."
        flash("Transaksi gagal: " + message, "danger")
        return redirect(url_for("kasir"))
    finally:
        if db is not None:
            db.close()


def transaction_filters():
    code = request.args.get("kode", "").strip()
    start = request.args.get("mulai", "")
    end = request.args.get("sampai", "")
    clauses, params = [], []
    if code:
        clauses.append("kode_transaksi LIKE ?")
        params.append(f"%{code}%")
    if start:
        clauses.append("date(tanggal_transaksi) >= ?")
        params.append(start)
    if end:
        clauses.append("date(tanggal_transaksi) <= ?")
        params.append(end)
    return code, start, end, clauses, params


@app.route("/transaksi")
def transaksi():
    code, start, end, clauses, params = transaction_filters()
    sql = "SELECT * FROM transaksi" + ((" WHERE " + " AND ".join(clauses)) if clauses else "") + " ORDER BY tanggal_transaksi DESC, id DESC"
    db = get_db_connection()
    try:
        rows = db.execute(sql, params).fetchall()
    finally:
        db.close()
    return render_template("transaksi.html", transactions=rows, code=code, start=start, end=end)


@app.route("/transaksi/<int:transaction_id>")
def transaksi_detail(transaction_id):
    db = get_db_connection()
    try:
        transaction = db.execute("SELECT * FROM transaksi WHERE id = ?", (transaction_id,)).fetchone()
        # INNER JOIN detail transaksi dengan produk untuk mengambil kode produk.
        details = db.execute("SELECT d.*, p.kode_produk FROM detail_transaksi d INNER JOIN produk p ON p.id = d.produk_id WHERE d.transaksi_id = ?", (transaction_id,)).fetchall()
    finally:
        db.close()
    if not transaction:
        flash("Transaksi tidak ditemukan.", "danger")
        return redirect(url_for("transaksi"))
    return render_template("transaksi_detail.html", transaction=transaction, details=details)


def make_excel(rows, details):
    workbook = Workbook()
    summary = workbook.active
    summary.title = "Ringkasan Transaksi"
    detail_sheet = workbook.create_sheet("Detail Penjualan")
    headers = ["Nomor", "Kode transaksi", "Tanggal", "Total harga", "Jumlah bayar", "Kembalian"]
    summary.append(headers)
    for number, row in enumerate(rows, 1):
        summary.append([number, row["kode_transaksi"], row["tanggal_transaksi"], row["total_harga"], row["jumlah_bayar"], row["kembalian"]])
    detail_sheet.append(["Kode transaksi", "Tanggal", "Nama produk", "Harga satuan", "Jumlah", "Subtotal"])
    for row in details:
        detail_sheet.append(list(row))
    # Teks dari database yang diawali "=" tidak boleh dibaca Excel sebagai rumus.
    for sheet in workbook.worksheets:
        for sheet_row in sheet.iter_rows(min_row=2):
            for cell in sheet_row:
                if cell.data_type == "f":
                    cell.data_type = "s"
    header_fill = PatternFill("solid", fgColor="173B63")
    thin = Side(style="thin", color="B7C4D3")
    for sheet in workbook.worksheets:
        sheet.freeze_panes = "A2"
        sheet.auto_filter.ref = sheet.dimensions
        for cell in sheet[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = header_fill
            cell.border = Border(bottom=thin)
        for column in sheet.columns:
            sheet.column_dimensions[get_column_letter(column[0].column)].width = min(max(max(len(str(c.value or "")) for c in column) + 2, 12), 28)
        for row in sheet.iter_rows(min_row=2):
            for cell in row:
                cell.border = Border(bottom=thin)
    for row in summary.iter_rows(min_row=2, min_col=4, max_col=6):
        for cell in row:
            cell.number_format = '"Rp"#,##0'
    for row in detail_sheet.iter_rows(min_row=2, min_col=4, max_col=4):
        row[0].number_format = '"Rp"#,##0'
    for row in detail_sheet.iter_rows(min_row=2, min_col=6, max_col=6):
        row[0].number_format = '"Rp"#,##0'
    total_row = summary.max_row + 2
    summary.cell(total_row, 3, "Total pendapatan")
    summary.cell(total_row, 4, f"=SUM(D2:D{summary.max_row})")
    summary.cell(total_row, 4).number_format = '"Rp"#,##0'
    filename = "laporan_penjualan_" + datetime.now().strftime("%Y%m%d_%H%M%S") + ".xlsx"
    path = EXPORT_DIR / filename
    workbook.save(path)
    return filename


@app.route("/transaksi/export")
def export_excel():
    code, start, end, clauses, params = transaction_filters()
    sql = "SELECT * FROM transaksi" + ((" WHERE " + " AND ".join(clauses)) if clauses else "") + " ORDER BY tanggal_transaksi DESC"
    db = get_db_connection()
    try:
        rows = db.execute(sql, params).fetchall()
        ids = [row["id"] for row in rows]
        details = []
        if ids:
            # Placeholder dibuat sebanyak jumlah id, nilainya tetap dikirim terpisah.
            placeholders = ",".join("?" * len(ids))
            details = db.execute(f"SELECT t.kode_transaksi, t.tanggal_transaksi, d.nama_produk, d.harga_satuan, d.jumlah, d.subtotal FROM detail_transaksi d INNER JOIN transaksi t ON t.id = d.transaksi_id WHERE t.id IN ({placeholders}) ORDER BY t.tanggal_transaksi DESC", ids).fetchall()
    finally:
        db.close()
    filename = make_excel(rows, details)
    return send_from_directory(EXPORT_DIR, filename, as_attachment=True)


@app.route("/backup")
def backup():
    files = sorted([p for p in BACKUP_DIR.iterdir() if p.is_file() and p.suffix == ".db"], key=lambda p: p.stat().st_mtime, reverse=True)
    return render_template("backup.html", files=files)


@app.post("/backup/create")
def backup_create():
    filename = "smartpos_backup_" + datetime.now().strftime("%Y%m%d_%H%M%S_%f") + ".db"
    target = BACKUP_DIR / filename
    source = get_db_connection()
    destination = sqlite3.connect(target)
    try:
        # Backup aman dengan sqlite3.Connection.backup()
        source.backup(destination)
        flash("Backup berhasil dibuat.", "success")
    finally:
        destination.close()
        source.close()
    return redirect(url_for("backup"))


@app.get("/backup/download/<path:filename>")
def backup_download(filename):
    if Path(filename).name != filename or not filename.endswith(".db"):
        return "Nama file tidak valid", 400
    return send_from_directory(BACKUP_DIR, filename, as_attachment=True)


if __name__ == "__main__":
    app.run(debug=True, host="127.0.0.1", port=5000)
