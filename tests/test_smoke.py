"""Pengujian sederhana SmartPOS dengan Flask test client.

Setiap test memakai database SQLite baru di folder sementara,
sehingga database/smartpos.db milik aplikasi tidak tersentuh.
Jalankan dari folder proyek: python -m pytest
"""
import pytest

import database
import init_db
import app as smartpos


@pytest.fixture
def client(tmp_path, monkeypatch):
    db_path = tmp_path / "smartpos.db"
    monkeypatch.setattr(database, "DATABASE_DIR", tmp_path)
    monkeypatch.setattr(database, "DATABASE_PATH", db_path)
    monkeypatch.setattr(init_db, "DATABASE_DIR", tmp_path)
    monkeypatch.setattr(init_db, "DATABASE_PATH", db_path)
    monkeypatch.setattr(smartpos, "BACKUP_DIR", tmp_path)
    init_db.initialize_database()
    smartpos.app.config["TESTING"] = True
    return smartpos.app.test_client()


def query_one(sql, params=()):
    db = database.get_db_connection()
    try:
        return db.execute(sql, params).fetchone()
    finally:
        db.close()


def product(code):
    return query_one("SELECT id, harga, stok FROM produk WHERE kode_produk = ?", (code,))


def count_transactions():
    return query_one("SELECT COUNT(*) AS n FROM transaksi")["n"]


def make_transaction(client):
    kopi = product("PRD001")
    client.post("/kasir/checkout", data={"items": f"{kopi['id']}:1", "jumlah_bayar": "20000"})


@pytest.mark.parametrize("path", [
    "/",
    "/kasir",
    "/produk",
    "/produk/tambah",
    "/produk/edit/1",
    "/kategori",
    "/transaksi",
    "/transaksi/1",
    "/backup",
])
def test_semua_halaman_get_200(client, path):
    make_transaction(client)  # agar /transaksi/1 ada
    response = client.get(path)
    assert response.status_code == 200


def test_checkout_berhasil_mengurangi_stok(client):
    kopi, pulpen = product("PRD001"), product("PRD005")
    response = client.post("/kasir/checkout", data={
        "items": f"{kopi['id']}:2,{pulpen['id']}:3",
        "jumlah_bayar": "50000",
    })
    assert response.status_code == 302
    assert "/transaksi/" in response.headers["Location"]
    assert product("PRD001")["stok"] == kopi["stok"] - 2
    assert product("PRD005")["stok"] == pulpen["stok"] - 3
    assert count_transactions() == 1
    detail = query_one("SELECT COUNT(*) AS n FROM detail_transaksi")
    assert detail["n"] == 2


def test_checkout_uang_kurang_tidak_menyimpan_apa_pun(client):
    kopi = product("PRD001")
    response = client.post("/kasir/checkout", data={
        "items": f"{kopi['id']}:1",
        "jumlah_bayar": "100",
    }, follow_redirects=True)
    assert "Uang pembayaran kurang" in response.get_data(as_text=True)
    assert count_transactions() == 0
    assert query_one("SELECT COUNT(*) AS n FROM detail_transaksi")["n"] == 0
    assert product("PRD001")["stok"] == kopi["stok"]


def test_checkout_stok_kurang_dibatalkan_seluruhnya(client):
    kopi, mouse = product("PRD001"), product("PRD010")
    client.post("/kasir/checkout", data={
        "items": f"{kopi['id']}:1,{mouse['id']}:{mouse['stok'] + 1}",
        "jumlah_bayar": "99999999",
    })
    assert count_transactions() == 0
    assert product("PRD001")["stok"] == kopi["stok"]


def test_checkout_input_tidak_valid_berpesan_indonesia(client):
    response = client.post("/kasir/checkout", data={"items": "abc", "jumlah_bayar": "x"}, follow_redirects=True)
    text = response.get_data(as_text=True)
    assert "Data keranjang tidak valid" in text
    assert "invalid literal" not in text and "unpack" not in text


def test_edit_kategori_nama_kosong_ditolak(client):
    before = query_one("SELECT nama_kategori FROM kategori WHERE id = 1")["nama_kategori"]
    response = client.post("/kategori/edit/1", data={"nama_kategori": "   "}, follow_redirects=True)
    assert "Nama kategori wajib diisi" in response.get_data(as_text=True)
    assert query_one("SELECT nama_kategori FROM kategori WHERE id = 1")["nama_kategori"] == before


def test_kode_duplikat_tidak_mengunci_database(client):
    data = {"kode_produk": "PRD001", "nama_produk": "Duplikat", "kategori_id": "1", "harga": "1000", "stok": "1"}
    response = client.post("/produk/tambah", data=data)
    assert "Kode duplikat" in response.get_data(as_text=True)
    # Sebelum perbaikan, koneksi bocor membuat perubahan berikutnya gagal "database is locked".
    response = client.post("/produk/edit/1", data={"nama_produk": "Kopi Susu", "kategori_id": "2", "harga": "15000", "stok": "30"})
    assert response.status_code == 302


def test_hapus_produk_dengan_riwayat_ditolak(client):
    make_transaction(client)
    kopi = product("PRD001")
    response = client.post(f"/produk/hapus/{kopi['id']}", follow_redirects=True)
    assert "memiliki riwayat transaksi" in response.get_data(as_text=True)
    assert product("PRD001") is not None


def test_seed_bisa_diulang_tanpa_duplikasi(client):
    init_db.initialize_database()
    assert query_one("SELECT COUNT(*) AS n FROM produk")["n"] == 15
    assert query_one("SELECT COUNT(*) AS n FROM kategori")["n"] == 5
