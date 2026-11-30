# SmartPOS

SmartPOS adalah aplikasi Point of Sale sederhana berbahasa Indonesia untuk praktikum Flask dan SQLite. Fokusnya adalah CRUD, parameterized query, JOIN, transaksi database, ekspor Excel, dan backup database.

## Pembelajaran dan teknologi

Mahasiswa mempraktikkan SQLite langsung melalui `sqlite3`, Flask, Jinja2, Bootstrap 5, JavaScript Vanilla, dan OpenPyXL. Tidak ada ORM, SQLAlchemy, autentikasi, Node.js, atau database server.

## Instalasi dan menjalankan

Windows:

```bash
python -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
python init_db.py
python app.py
```

macOS/Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python init_db.py
python app.py
```
atau 

```
cd smartpos
source .venv/bin/activate
python init_db.py
python app.py
```

Buka `http://127.0.0.1:5000`. Secret key development dapat diganti dengan environment variable `SMARTPOS_SECRET_KEY`.

## Struktur dan relasi

`app.py` berisi route dan query SQL, `database.py` koneksi, `schema.sql` struktur tabel, `init_db.py` seed, `templates/` tampilan, `static/` CSS/JavaScript, `exports/` laporan, dan `backups/` salinan database.

Relasi: `kategori 1—N produk`, `transaksi 1—N detail_transaksi`, dan `produk 1—N detail_transaksi`. Detail menyimpan snapshot nama serta harga agar riwayat tidak berubah saat produk diedit.

## Penggunaan

Tambahkan kategori/produk melalui menu, lakukan checkout dari Kasir, lihat detail pada Riwayat Transaksi, ekspor memakai filter tanggal, dan buat backup dari menu Backup Database. Kategori/produk yang memiliki penggunaan historis tidak dapat dihapus.

## Pengembangan yang dilakukan

1. **Lima produk terlaris** di Dashboard (fitur/database). Query memakai `SUM()`, `INNER JOIN`, `GROUP BY`, `ORDER BY ... DESC`, dan `LIMIT`.
2. **Validasi form lebih lengkap.** Nama kategori kosong ditolak saat edit, kategori produk wajib dipilih, isian form produk tidak hilang saat gagal disimpan, dan input checkout yang tidak valid diberi pesan bahasa Indonesia.
3. **Desain antarmuka dengan identitas visual sendiri.** Satu warna aksen navy `#173b63`, font Inter, angka rata kanan, menu aktif, sidebar offcanvas di HP, konfirmasi hapus memakai modal, dan empty state di setiap tabel.
4. **Kasir lebih cepat dipakai.** Cari produk, tombol tambah/kurang jumlah, kembalian tampil langsung, tombol uang cepat, dan tombol simpan nonaktif jika uang kurang. Server tetap memeriksa ulang stok dan pembayaran.
5. **Halaman cetak struk lebih rapi.** Detail transaksi tampil seperti struk dan dicetak tanpa sidebar atau tombol.

Tidak ada perubahan pada `schema.sql`, nama tabel, nama kolom, maupun nama route.

## Perbaikan bug

- Edit kategori dengan nama berisi spasi menyimpan string kosong. Sekarang ditolak.
- Koneksi database tidak ditutup saat terjadi error. Setelah kode produk duplikat, perubahan berikutnya gagal `database is locked`. Sekarang semua koneksi ditutup dengan `try/finally`.
- Checkout menampilkan pesan Python mentah (`invalid literal for int()`). Sekarang memakai pesan bahasa Indonesia.
- Kolom "Dibuat" pada halaman backup menampilkan angka timestamp. Sekarang menampilkan tanggal.
- Nama produk di keranjang ditulis memakai `innerHTML` sehingga HTML di nama produk ikut dijalankan. Sekarang memakai `textContent`.
- Nama produk berawalan `=` terbaca sebagai rumus di file Excel. Sekarang disimpan sebagai teks.
- Hapus produk/kategori yang tidak ada menampilkan "berhasil dihapus". Sekarang "tidak ditemukan".

## Pengujian

Pengujian otomatis memakai Flask test client dan database sementara, sehingga database aplikasi tidak berubah.

```bash
python -m pip install -r requirements-dev.txt
python -m pytest
```

Yang diuji: semua halaman GET mengembalikan 200, checkout berhasil mengurangi stok, checkout dengan uang kurang atau stok kurang tidak menyimpan apa pun (rollback), input checkout tidak valid, edit kategori dengan nama kosong ditolak, kode duplikat tidak mengunci database, produk dengan riwayat transaksi tidak bisa dihapus, dan seed dapat dijalankan ulang tanpa duplikasi.

## Screenshot

Perbandingan sebelum dan sesudah, lebar desktop (1366px) dan HP (390px), ada di `docs/screenshots/sebelum/` dan `docs/screenshots/sesudah/`.

| Halaman | Sebelum | Sesudah |
|---|---|---|
| Dashboard | ![](docs/screenshots/sebelum/1-dashboard-desktop.png) | ![](docs/screenshots/sesudah/1-dashboard-desktop.png) |
| Kasir | ![](docs/screenshots/sebelum/2-kasir-desktop.png) | ![](docs/screenshots/sesudah/2-kasir-desktop.png) |
| Produk (HP) | ![](docs/screenshots/sebelum/3-produk-mobile.png) | ![](docs/screenshots/sesudah/3-produk-mobile.png) |
| Detail transaksi | ![](docs/screenshots/sebelum/8-transaksi-detail-desktop.png) | ![](docs/screenshots/sesudah/8-transaksi-detail-desktop.png) |

## Query utama

Daftar produk menggunakan `INNER JOIN`, pencarian menggunakan `LIKE` dengan placeholder `?`, dashboard memakai `COUNT`, `SUM`, `ORDER BY`, dan `LIMIT`. Checkout memakai `BEGIN IMMEDIATE`, pengecekan stok, `commit()` atau `rollback()` sehingga perubahan atomik.

## Troubleshooting dan batasan

Jika database belum ada, jalankan `python init_db.py`. Jika dependency belum ada, aktifkan virtual environment dan jalankan instalasi requirements. Aplikasi ditujukan untuk lokal pembelajaran; belum memiliki login, restore backup otomatis, pembayaran online, printer fisik, atau multi-user production hardening.

Referensi: *Automate the Boring Stuff with Python, 3rd Edition*, Chapter 16 — SQLite Databases: https://automatetheboringstuff.com/3e/chapter16.html

