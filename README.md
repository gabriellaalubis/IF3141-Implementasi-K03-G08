# MUTU — Ruang Desain | IF3141 K03 G08

**Digital Design Workflow and Revision Management System — Mutu Art and Craft**  
Kelas K03 · Kelompok G08 · IF3141 Sistem Informasi 2026/2027

## Anggota

| NIM | Nama |
|---|---|
| 13524006 | Gabriella Botimada Lubis |
| 13524027 | Aufa Rienaldifaza Ahmad |
| 13524042 | Suryani Mulia Utami |
| 13524066 | Nathanael Gunawan |
| 13524087 | Muhammad Fakhry Zaki |
| 13524135 | Varistha Devi |

## Deskripsi sistem

MUTU Ruang Desain merupakan portal kolaborasi desain yang memusatkan brief, referensi, penugasan, versi desain, komentar, revisi, dan persetujuan pelanggan. Sistem membantu mengurangi ketergantungan komunikasi pada Admin sebagai penghubung tunggal serta meningkatkan keterlacakan perubahan desain menurut identitas pesanan dan versi.

Portal menyediakan pengelolaan akun dan hak akses berdasarkan peran, papan antrean bagi tim desain, notifikasi aktivitas, pencatatan masukan eksternal secara manual, serta laporan kemajuan desain dan efisiensi kerja bagi CEO dan CFO. Implementasi menggunakan custom addon Odoo 17 dan PostgreSQL 16 dengan antarmuka berdasarkan mockup MS4; data bisnis disimpan melalui ORM Odoo, bukan di dalam memori browser.

**Status:** kandidat integrasi, belum dinyatakan lulus runtime/UAT. Baca [pemetaan, asumsi, batasan, dan pengujian](docs/IMPLEMENTATION_STATUS.md).

## Prasyarat

Docker Desktop/Colima, Git, dan browser. Odoo/PostgreSQL berjalan di Docker sesuai Tutorial IF3141. Python lokal opsional untuk tes atau lint. Jalankan semua perintah dari root repository. Untuk pengumpulan, gunakan nama repository `IF3141-Implementasi-K03-G08`, public, dan undang asisten/partner asisten sesuai panduan. Jangan unggah `.env`, dump database, data pelanggan nyata, atau kredensial produksi.

## Menjalankan / upgrade dari foundation

**1 — Integrasikan kode.** Salin file dari paket pembaruan ke repository lokal; pertahankan `.git`, `.env` dan database yang ada. Buat branch baru sebelum merge. Untuk instalasi baru saja, salin `.env.example` ke `.env` dan ganti password PostgreSQL (`cp .env.example .env` atau `Copy-Item .env.example .env`). Jangan menimpa `.env` yang sudah berfungsi.

**2 — Backup (direkomendasikan sebelum perubahan skema).**

```bash
docker compose stop web
docker compose up -d db
# Linux/macOS/WSL
bash scripts/export_db.sh
# Windows gunakan scripts\export_db.cmd
```

Expected: backup `.dump` dan filestore di folder `dump/` (jangan commit). Dokumentasikan screenshot hasil terminal lokal.

**3 — Upgrade addon yang sudah terpasang.**

```bash
docker compose run --rm web odoo -d odoo_app -u mutu_design --stop-after-init --without-demo=all
```

Untuk DB baru/modul belum pernah terpasang, gunakan `-i mutu_design` alih-alih `-u`. Jika nama DB berbeda, ganti `odoo_app` sesuai `.env`. Jangan gunakan `docker compose down -v`. Expected: tidak ada traceback, registry selesai dimuat. Jika gagal, simpan log lengkap; jangan menghapus volume untuk mengatasi error.

**4 — Buat data demo sintetis (sekali, opsional; wajib untuk mencoba semua role tanpa setup manual).**

Linux/macOS/Git Bash:

```bash
docker compose run --rm -T web odoo shell -d odoo_app --no-http < scripts/seed_mutu_demo.py
```

Windows PowerShell:

```powershell
Get-Content -Raw -Encoding UTF8 scripts/seed_mutu_demo.py | docker compose run --rm -T web odoo shell -d odoo_app --no-http
```

Expected: terminal mencetak `MUTU: akun dan data demo sintetis tersedia`. Seed idempoten untuk akun/kode pesanan yang sudah ada dan tidak mengubah password akun existing. Gunakan **database lokal/demo terisolasi**, bukan produksi. Password di bawah sengaja publik untuk kebutuhan evaluasi tugas besar.

**5 — Nyalakan Odoo.**

```bash
docker compose up -d web
docker compose ps
docker compose logs --tail=100 web
```

Expected: service `db` dan `web` berjalan, log tanpa traceback startup. Odoo teknis tetap di http://localhost:8069 (administrator template; ganti password default). Portal bisnis di **http://localhost:8069/mutu/login**. Login menggunakan salah satu akun demo, bukan memilih role dari dropdown. `/mutu` adalah live; `/mutu/preview` adalah prototipe lama khusus pengembang. Jika admin teknis melihat akses ditolak di `/mutu`, masuk dengan akun demo bisnis. Administrator teknis dapat membuka aplikasi **Inspeksi MUTU (teknis)** untuk membaca data ORM dan audit.

**6 — Uji antarmuka.** Expected setelah login Admin: daftar pesanan, termasuk Vas Arunika (041). Pelanggan hanya melihat pesanan miliknya. CFO/CEO masuk ke laporan; Penanggung Jawab Portal masuk ke akun. Berikut tampilan referensi hasil render frontend versi live dengan **transport mock, bukan screenshot runtime Odoo**. Ganti dengan screenshot aktual setiap langkah sebelum pengumpulan:

![Referensi daftar pesanan — mock contract](docs/preview_live_contract/orders_fixture.png)

![Referensi versi desain — mock contract](docs/preview_live_contract/version_fixture.png)

![Referensi laporan — mock contract](docs/preview_live_contract/report_fixture.png)

## Kredensial demo

Seluruh akun yang **baru** dibuat oleh seed menggunakan kata sandi `MutuDemo2026!`. Buka profil browser terpisah atau jendela incognito berbeda untuk setiap role agar cookie sesi tidak tercampur.

| Role bisnis | Login |
|---|---|
| Admin | `admin@mutu.example.test` |
| Pelanggan | `customer@mutu.example.test` |
| Pelanggan kedua (uji isolasi) | `customer2@mutu.example.test` |
| 3D Designer | `designer@mutu.example.test` |
| 3D Manager | `manager@mutu.example.test` |
| CEO | `ceo@mutu.example.test` |
| CFO | `cfo@mutu.example.test` |
| Penanggung Jawab Portal | `portal_owner@mutu.example.test` |

Alamat `.example.test` fiktif. Untuk menguji undangan tanpa SMTP, Admin memperoleh tautan aktivasi satu kali, salin secara privat ke browser pelanggan. Untuk pengiriman email sungguhan, atur outgoing mail server Odoo, `web.base.url`, dan parameter `mutu_design.email_notifications=1`; uji antrean email. Jangan pernah menyebarluaskan token undangan aktif.

## Demo end-to-end (alur yang perlu diverifikasi)

1. Admin membuat pesanan baru, bukti persetujuan data, dan undangan pelanggan. Aktivasi di sesi pelanggan baru. Uji akun pending tidak dapat login.
2. Pelanggan membuka pesanan, ajukan brief beserta gambar/PDF referensi dan sepakati ketentuan. Admin dapat mencatat bukti kesepakatan eksternal.
3. Admin periksa brief; jika belum lengkap, pelanggan memperbarui. Setelah lengkap, 3D Manager menetapkan desainer/prioritas/target.
4. Desainer buka kanban, ubah status menjadi Desain Dikerjakan, unggah versi V1 dengan pratinjau. Untuk STL/OBJ/3MF sediakan JPG/PNG/PDF preview.
5. Pelanggan kirim dua permintaan revisi pada V1, hasil yang diharapkan 1 putaran, bukan 2. Desainer mulai revisi dan unggah V2, putaran V1 selesai. Ulangi sampai batas. Admin catat keputusan CEO dari luar portal dan jumlah tambahan; uji jalur disetujui dan ditolak di pesanan terpisah.
6. Pelanggan setujui versi terbaru saat tidak ada revisi aktif/tertunda. Periksa persetujuan, notifikasi, riwayat, dan data setelah refresh/logout-login.
7. Admin catat masukan eksternal dengan/ tanpa versi. CEO/CFO buka laporan pada periode yang memuat data demo, cek agregat dan hak akses. Penanggung Jawab Portal kelola akun internal dan perubahan akses. Uji pelanggan lain tidak dapat membaca pesanan maupun berkas yang tidak dimiliki.
8. Rekam kolase layar aktor yang saling berinteraksi secara bersamaan (panduan hlm. 8). UI melakukan refresh pasif 15 detik ketika tidak sedang mengisi form; tombol Segarkan juga tersedia. Rekam hasil dari runtime Odoo, bukan `/mutu/preview` atau screenshot mock.

## Pengujian

Tes cepat (Python lokal, tanpa Odoo):

```bash
python -m unittest discover -s tests -p 'test_mutu_rules.py' -v
```

Tes Odoo pada DB pengujian terpisah, bukan DB kerja:

```bash
docker compose stop web
docker compose run --rm web odoo -d odoo_test -i mutu_design --test-enable --test-tags /mutu_design --stop-after-init --without-demo=all
docker compose up -d web
```

Jika `odoo_test` sudah memiliki addon, gunakan `-u mutu_design`. Tes integrasi Odoo disertakan tetapi belum dijalankan pada lingkungan pembuatan kode. Tes browser contract menggunakan mock transport dan bukan pengganti tes runtime:

```bash
pip install playwright
playwright install chromium
# Sesuaikan CHROMIUM_PATH bila memakai Chromium sistem
python tests/browser_live_contract.py
```

Set `CHROMIUM_PATH` ke executable Chromium; jika tidak tersedia, gunakan konfigurasi Playwright di mesin lokal. Tes `tests/browser_smoke.py` memeriksa prototipe lama. Catat output aktual tes ORM, login, ACL, keputusan tambahan, upload, session timeout, dan skenario MS4 hlm. 98–114 sebelum menyatakan lulus.

Untuk uji QR-06: pada akun uji terisolasi, lakukan empat gagal login (belum terkunci), kelima gagal (terkunci 15 menit), login benar selama terkunci harus gagal, setelah 15 menit harus berhasil. Uji 29 menit tidak aktif lalu 30 menit tidak aktif pada sesi yang berbeda. Polling `/mutu/poll` tidak memperpanjang idle. Tes ini belum dijalankan di lingkungan pembuatan kode.

## Perintah rutin dan keamanan

| Keperluan | Perintah |
|---|---|
| Mulai | `docker compose up -d` |
| Stop, data tetap | `docker compose down` |
| Lihat log | `docker compose logs -f web` |
| Upgrade | stop web, lalu `docker compose run --rm web odoo -d odoo_app -u mutu_design --stop-after-init` dan `docker compose up -d web` |
| Backup | `bash scripts/export_db.sh` / `scripts\export_db.cmd` |
| Restore | `scripts/import_db.sh` / `.cmd` (menimpa DB yang dipilih; cek panduan template) |

**Jangan** menjalankan `docker compose down -v` jika data ingin dipertahankan. Docker port dibatasi localhost sesuai foundation. Untuk penggunaan perusahaan diperlukan pengaturan HTTPS, encryption at rest, backup harian, monitoring, jaringan internal, kebijakan privasi resmi, SMTP, dan UAT. Jangan memakai akun demo di deployment nyata.

## Struktur dan kesimpulan

`custom_addons/mutu_design/` adalah custom addon; `models/` ORM dan aturan; `controllers/` endpoint; `security/` role/ACL; `views/` menu dan inspeksi; `static/src/live.*` UI bisnis; `tests/` tes ORM; `scripts/seed_mutu_demo.py` seed demo; `docs/IMPLEMENTATION_STATUS.md` pemetaan dan batasan. `starter_cats` dan konfigurasi Docker bawaan dipertahankan.

Sistem ini menyediakan dasar implementasi alur desain terpusat dan kontrol hak akses yang dapat diuji dengan beberapa akun. Sebelum penyerahan, kelompok perlu menjalankan upgrade dan seluruh skenario MS4 pada runtime Odoo, menyelaraskan definisi status/KPI, menyelesaikan kebutuhan nonfungsional yang masih tertunda, serta mendokumentasikan hasil implementasi nyata pada MS5.
