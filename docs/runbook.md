# Runbook Operasional — EA License Platform

## Daftar Isi
1. [Deploy & Start Services](#1-deploy--start-services)
2. [Onboarding Klien Baru](#2-onboarding-klien-baru)
3. [Rotate License Key](#3-rotate-license-key)
4. [Suspend / Revoke Lisensi](#4-suspend--revoke-lisensi)
5. [Perpanjang Lisensi](#5-perpanjang-lisensi)
6. [Batas Terminal per Lisensi](#6-batas-terminal-per-lisensi)
7. [Backup Database](#7-backup-database)
8. [Restore Database](#8-restore-database)
9. [Monitoring & Alerting](#9-monitoring--alerting)
10. [Incident Response](#10-incident-response)
11. [Rotate Admin Credentials](#11-rotate-admin-credentials)
12. [Migrasi Database (Alembic)](#12-migrasi-database-alembic)
13. [Menerbitkan Release per Platform](#13-menerbitkan-release-per-platform)
14. [Mengaktifkan TLS / HTTPS](#14-mengaktifkan-tls--https)
15. [Action Items ("Perlu Tindakan")](#15-action-items-perlu-tindakan)

---

## 1. Deploy & Start Services

Compose file ada di **root repo** (bukan lagi di `apps/license-api/docker`, yang
sudah dihapus).

```bash
cd /path/ke/ea-platform

# Pertama kali: siapkan environment
cp .env.example .env
# Edit .env dengan nilai produksi.
# ADMIN_SECRET_KEY wajib acak dan minimal 32 byte:
#   openssl rand -hex 32        -> menghasilkan 64 karakter

# Build dulu supaya error build ketahuan sebelum stack yang berjalan disentuh
docker compose build
docker compose up -d

# Verifikasi lewat gateway (default HTTP polos di ${HTTP_PORT:-80})
curl -s http://localhost/health
# Harus return: {"status":"ok","version":"0.1.0"}
```

Untuk deployment TLS, aktifkan port `443` di `docker-compose.yml`, ganti mount
`nginx.conf` menjadi `nginx.https.conf`, dan sediakan sertifikat di
`docker/nginx/certs/` (lihat komentar di dalam kedua berkas itu).

> **Jebakan yang mudah terlewat:** Docker Compose memberi prioritas pada
> **environment shell di atas `.env`**. Kalau `ADMIN_SECRET_KEY` (atau variabel
> lain) sudah ter-export di shell Anda — misalnya karena pernah menjalankan
> `set -a && . ./.env` — maka mengedit `.env` **tidak berpengaruh**, dan container
> akan tetap memakai nilai lama tanpa peringatan. Periksa dengan
> `printenv ADMIN_SECRET_KEY`, lalu `unset` sebelum `docker compose up -d`.

### Membuat admin pertama

`ALLOW_ADMIN_REGISTER` di-hardcode `"false"` di `docker-compose.yml`, sehingga
`POST /admin/auth/register` **mengembalikan 404** — sengaja, supaya rute
registrasi tidak pernah terbuka di produksi. Bootstrap dilakukan lewat skrip CLI
(lihat §10):

```bash
docker compose exec api python scripts/seed_admin.py --username admin
```

Perintah itu menanyakan password tanpa menampilkannya di layar, dan juga bisa
dipakai untuk mereset password admin yang sudah ada.


## 2. Onboarding Klien Baru

Klien boleh memakai **broker apa pun** — tidak ada kewajiban link IB.

1. **Konfirmasi data akun**: Minta nomor akun + nama server broker **persis** seperti
   tampil di terminal klien (tab Navigator → kolom *Login* dan *Server*).
   Ini satu-satunya hal yang divalidasi; broker tidak perlu Anda afiliasi.
2. **Buat client** via admin dashboard: Clients → Add Client
3. **Daftarkan akun**: Accounts → Add Account → isi nomor akun, server broker, tipe (real/demo)
4. **Terbitkan lisensi**: Licenses → Issue License → pilih akun, durasi
   (atau sekali jalan lewat Dashboard → Onboard Client, yang membuat ketiganya sekaligus)
5. **Kirim ke klien**: License key + file .ex4/.ex5 + panduan instalasi

> Bila klien pindah broker, nomor akun MT4/MT5-nya ikut berubah dan lisensi lama
> **tidak lagi berlaku** — terbitkan yang baru.

## 3. Rotate License Key

Jika license key bocor atau dikompromikan:

1. Login ke admin dashboard
2. Licenses → cari lisensi yang bermasalah
3. **Revoke** lisensi lama
4. **Issue License** baru untuk akun yang sama
5. Kirim key baru ke klien
6. Klien harus update key di parameter EA dan restart

## 4. Suspend / Revoke Lisensi

- **Suspend**: Lisensi ditangguhkan sementara. Bisa diaktifkan kembali.
  - Use case: klien belum bayar, investigasi
- **Revoke**: Lisensi dicabut permanen. Tidak bisa diaktifkan kembali.
  - Use case: pelanggaran ToS, penipuan

Via dashboard: Licenses → Actions → Suspend/Revoke

## 5. Perpanjang Lisensi

Via dashboard: Licenses → Actions → Renew → pilih durasi baru.

Tanggal expired dihitung dari tanggal expired saat ini (bukan dari hari ini), jadi klien tidak kehilangan sisa waktu.

## 6. Batas Terminal per Lisensi

Setiap lisensi punya batas terminal (`max_activations`, default 1). EA mengirim
`terminal_id` yang stabil lintas restart, dan server menghitung terminal yang
terpakai per lisensi. Kalau terminal kedua datang sementara batasnya 1, EA
menolak dengan `activation_limit_reached`.

### Melihat terminal yang terpakai

Dashboard → Licenses → buka lisensi → bagian **Terminal**. Kolomnya menampilkan
`terpakai / batas`, jadi angka "Max Terminals" yang dulu hanya teks statis kini
benar-benar terukur.

### Klien ganti mesin

`terminal_id` diturunkan dari `TERMINAL_DATA_PATH` + `ACCOUNT_SERVER`, jadi ia
berubah kalau klien reinstall Windows, mengganti username Windows, atau pindah
VPS. Itu bukan bug, tapi berarti terminal lama harus dilepas lebih dulu:

Dashboard → Licenses → baris terminal yang lama → **Lepas**

Batas juga bisa dinaikkan di tempat yang sama bila klien memang membeli hak untuk
lebih dari satu terminal. Menurunkan batas **tidak** mencabut terminal yang sudah
terdaftar — hanya menolak terminal baru berikutnya.

### Kalau semua terminal harus dibersihkan

Misalnya lisensi berpindah pemilik: **Lepas semua** di bagian Terminal.

### Batasan yang perlu diketahui

`terminal_id` hanya sekuat signature di atasnya. Klien yang memegang license key
tetap bisa menghitung nilai lain dengan sengaja, jadi ini pengaman lisensi, bukan
kunci kriptografi. Yang dicegah adalah pemakaian tidak sengaja (EA dicopy ke
beberapa mesin), dan penyebarannya tetap terlihat di dashboard.

EA harus protocol v2. Build lama tidak mengirim `terminal_id` dan akan mendapat
`401 Invalid signature`.

## 7. Backup Database

```bash
# Manual backup
docker compose exec db pg_dump -U license_user license_db | gzip > backup_$(date +%Y%m%d_%H%M%S).sql.gz

# Automated daily backup (tambahkan ke crontab)
0 3 * * * cd /path/to/ea-platform/apps/license-api/docker && docker compose exec -T db pg_dump -U license_user license_db | gzip > /path/to/backups/license_db_$(date +\%Y\%m\%d).sql.gz
```

## 8. Restore Database

```bash
# Stop API dulu
docker compose stop api

# Restore
gunzip < backup_20260921.sql.gz | docker compose exec -T db psql -U license_user license_db

# Start API
docker compose start api
```

## 9. Monitoring & Alerting

### Health Check
```bash
# Cek health endpoint setiap 5 menit
curl -sf https://license.yourdomain.com/health || echo "API DOWN" | mail -s "Alert: License API Down" admin@email.com
```

### Log Monitoring
```bash
# Lihat log API
docker compose logs -f api

# Cek validation failures
docker compose logs api | grep -i "rejected\|failed\|error"
```

### Metrik yang perlu dipantau
- Response time /v1/license/validate (harus < 500ms)
- Jumlah 401/403/429 per jam (lonjakan = potensi serangan)
- Disk usage database
- Sertifikat SSL expiry

## 10. Incident Response

### API Down
1. Cek `docker compose ps` — semua service harus "Up"
2. Cek logs: `docker compose logs --tail=50 api`
3. Restart: `docker compose restart api`
4. Jika masih down: cek DB connection, disk space, memory

### Dicurigai Akses Tidak Sah
1. Cek Validation Logs di dashboard untuk pola mencurigakan
2. Jika ada brute force: block IP di nginx
3. Jika key bocor: revoke lisensi, issue key baru
4. Review audit log: `GET /admin/logs`

### Secret Ter-commit ke Git
1. **Anggap sudah bocor** — jangan hanya hapus dari history
2. Rotate secret yang terkena (DB password, admin key, dll)
3. Revoke semua license key yang terdampak, issue yang baru
4. Rewrite git history jika perlu: `git filter-branch` atau BFG

## 11. Rotate Admin Credentials

`POST /admin/auth/register` hanya untuk bootstrap admin pertama, sudah nonaktif
secara default, dan hanya menerima satu akun. Untuk rotasi kredensial, pakai
skrip CLI yang bisa membuat maupun mengganti password:

```bash
# Buat admin baru
docker compose exec api python scripts/seed_admin.py --username admin_new

# atau reset password admin yang sudah ada (prompt tanpa echo)
docker compose exec api python scripts/seed_admin.py --username admin
```

Setelah mengganti password, **cabut semua token lama secara manual**. Denylist
token (`app/core/token_revocation.py`) hanya berisi token yang di-*logout* lewat
`POST /admin/auth/logout`; mengganti password tidak otomatis mencabut token yang
sudah terbit. Selama masa berlaku token (`ADMIN_TOKEN_EXPIRE_MINUTES`, default 60
menit) token lama tetap sah.

## 12. Migrasi Database (Alembic)

Container yang berjalan menjalankan migrasi otomatis setiap start
(`scripts/migrate.py`). Skrip ini idempoten, jadi restart berulang aman.

### Kenapa ada baselines + stamping

Sebelumnya `alembic upgrade head` adalah **no-op** (migration awal kosong) dan
container bergantung pada `Base.metadata.create_all()`. `create_all` bisa membuat
tabel yang hilang, tetapi **tidak pernah bisa mengubah tabel yang sudah ada** —
itulah alasan semua perubahan schema harus di kelilingkan di kode aplikasi.

Sekarang:

| Kondisi database saat start | Aksi |
|---|---|
| `alembic_version` tidak ada, tabel app tidak ada (instalasi baru) | `alembic upgrade head` |
| `alembic_version` tidak ada, tabel app **ada** (database lama) | `stamp 0001_baseline` lalu `upgrade head` |
| `alembic_version` ada | `alembic upgrade head` |

Database lama **tidak** memutar ulang baseline-nya, karena DDL-nya sudah ada dan
`CREATE TABLE` akan gagal dengan *"relation already exists"*. Baseline hanya
dicatat sebagai sudah diterapkan; revisi setelahnya (mis. index
`validation_logs`) tetap dieksekusi sungguhan.

### Melihat rencana tanpa mengubah apa pun

Selalu periksa dulu, terutama sebelum upgrade produksi:

```bash
docker compose exec api python scripts/migrate.py --dry-run
```

Contoh keluaran:

```
--- migration plan ---
  alembic_version table : absent
  application tables    : present
  recorded revision     : (none)
  action                : stamp_then_upgrade
```

### Backup WAJIB sebelum upgrade

Mekanisme stamping di atas tidak menghapus data, dan migrasi yang hanya
menambah index tidak merusak tabel. Tetap ambil backup. Ambil backup dulu:

```bash
mkdir -p backup
docker compose exec -T db pg_dump -U "$DB_USER" -d "$DB_NAME" \
  | gzip > backup/license_db_$(date +%Y%m%d_%H%M%S).sql.gz
```

Lihat [§7 Restore Database](#7-restore-database) untuk cara memulihkannya.

### Menambah revisi baru

```bash
cd apps/license-api
uv run alembic revision --autogenerate -m "deskripsi perubahan"

# WAJIB periksa hasil generate: autogen tidak melihat rename kolom,
# dan tidak selalu menghasilkan DDL yang benar untuk Postgres.
$EDITOR alembic/versions/<file>.py

# Uji pada database kosong
TEST_DATABASE_URL='postgresql+asyncpg://user:pass@127.0.0.1:5432/db_test' \
  uv run pytest tests/test_migrations.py -v
```

Jangan pernah mengubah file migration yang sudah pernah di-*apply* di produksi —
tambahkan revisi baru.

## 13. Menerbitkan Release per Platform

Setiap **versi EA per platform** butuh satu baris di tab **Releases** pada dashboard:

| Baris Release | Untuk |
|---|---|
| `3.20` | EA MetaTrader 4 |
| `3.20-mt5` | EA MetaTrader 5 |

Tanpa baris `3.20-mt5`, EA MT5 **tetap jalan** (minimum default `1.0.0`) tetapi
pemakaiannya tidak dipisahkan dari MT4 pada statistik "lisensi aktif per versi".

### Format versi — baca yang ini dulu

Field `Version` dan `Minimum Supported Version` **tidak boleh** diawali huruf
`v`. Nilai yang disimpan dibandingkan langsung dengan versi yang dilaporkan EA,
sehingga `v3.20` membuat **seluruh EA di semua platform** ditolak dengan pesan
yang menyesatkan ("your EA is outdated") padahal build-nya benar.

Diterima: `3.20`, `3.20.1`, `3.20-mt5`, `3.20.1-mt5`
Ditolak (422): `v3.20`, `3`, `3.20.`, `abc`

### Dua hal yang perlu diketahui

1. **Satu lisensi berlaku untuk MT4 dan MT5.** Validasi memakai nomor akun +
   server broker, bukan terminal, jadi klien tidak memerlukan lisensi terpisah.

2. **`Minimum Supported Version` bersifat global**, bukan per-platform.
   `get_min_version()` mengambil baris release terbaru, sehingga minimum dari
   `3.20-mt5` juga berlaku untuk EA MT4. Minimum berbeda per platform
   membutuhkan kolom baru (mis. `min_supported_mt5`) yang belum ada di skema.

### Kalau ada baris versi rusak

`min_version` yang tidak bisa diurai **diabaikan** (fail-open) dan dicatat sebagai
peringatan di log API — data rusak tidak boleh menghentikan semua klien. Nilai
yang salah tetap **terlihat** di dashboard agar bisa dikoreksi, dan API tetap
mengembalikannya (bukan 500) supaya masalahnya bisa ditemukan:

```
grep "unparseable Release.min_supported" <log api>
```

## 14. Mengaktifkan TLS / HTTPS

Stack bawaan berjalan HTTP di port 80 — cukup untuk lokal, **tidak boleh dipakai
di produksi** karena kredensial admin akan lewat tanpa terenkripsi.

```bash
# 1. Siapkan sertifikat. Contoh dengan Let's Encrypt:
certbot certonly --standalone -d license.yourdomain.com
mkdir -p docker/nginx/certs
cp /etc/letsencrypt/live/license.yourdomain.com/fullchain.pem docker/nginx/certs/
cp /etc/letsencrypt/live/license.yourdomain.com/privkey.pem   docker/nginx/certs/

# 2. Ganti `server_name` di docker/nginx/nginx.https.conf (2 kemunculan)
#    dari license.yourdomain.com ke domain Anda.

# 3. Validasi konfigurasi sebelum restart:
docker run --rm -v "$PWD/docker/nginx/nginx.https.conf:/etc/nginx/nginx.conf:ro" \
  -v "$PWD/docker/nginx/certs:/etc/nginx/certs:ro" \
  nginx:alpine nginx -t

# 4. Aktifkan di docker-compose.yml: hapus tanda # pada baris
#    - "${HTTPS_PORT:-443}:443"
#    - ./docker/nginx/nginx.https.conf:/etc/nginx/nginx.conf:ro
#    - ./docker/nginx/certs:/etc/nginx/certs:ro
#    lalu `docker compose up -d gateway`

# 5. Verifikasi
curl -I https://license.yourdomain.com/health
curl -sI https://license.yourdomain.com/health | grep -i strict-transport-security
```

Setelah HSTS aktif, browser akan memaksa HTTPS selama `max-age`. Pastikan
sertifikat bisa diperbarui otomatis (`certbot renew --quiet` via cron) sebelum
menjalankan `preload`, karena preload sulit dibatalkan.

> Peringatan: `admin-ui` memakai HTTP dari dalam jaringan Docker. Jangan
> mengekspos container `api` atau `admin-ui` ke host — hanya `gateway` yang
> boleh punya `ports:`.

---

## 15. Action Items ("Perlu Tindakan")

Panel di Dashboard menampilkan masalah yang **perlu ditangani operator**: lisensi
habis masa, kedaluwarsa, EA versi usang, akun tak terdaftar, dan multi-IP.

### Kenapa item ini persisten, bukan dihitung ulang

Dulu panel ini dihitung ulang dari *rolling window* setiap kali halaman
dimuat. Dua akibat yang menyebalkan:

1. Tiga dari empat kategori **hilang sendiri setelah 24 jam**, kapanpun
   operator menutup dashboard.
2. "Lisensi habis masa" **lenyap begitu lisensi diperpanjang** — tidak ada
   jejak bahwa item itu pernah muncul, atau siapa yang menanganinya.

Sekarang setiap kondisi yang terdeteksi disimpan di tabel `action_items` dengan
siklus hidup eksplisit:

```
open ──Sudah Dicek──▶ acknowledged ──Tandai Selesai──▶ resolved
  ▲                        │                                │
  └────────────────────────┴──────── muncul lagi ───────────┘
                           (otomatis, bukan baris baru)
```

| Status | Arti | Tampil di |
|---|---|---|
| `open` | Belum dilihat operator | "Perlu Tindakan" |
| `acknowledged` | Sudah dicek, masih berulang | "Sedang Ditangani" |
| `resolved` | Sudah beres | "Selesai Terbaru" (7 hari) |

Aturan yang perlu diketahui:

- **Deteksi ulang tidak membuat duplikat.** Baris yang sama dinaikkan
  `occurrence_count` dan `last_seen_at`. Angka `×3` di panel berarti kondisi
  itu terdeteksi tiga kali, bukan ada tiga masalah.
- **Kondisi yang hilang di-*resolve* otomatis, tidak dihapus.**Riwayat tetap
  ada untuk audit.
- **Kondisi yang berulang membuka kembali baris yang sama**, bukan membuat
  baris baru — supaya riwayatnya tidak terpecah.
- **`acknowledged` tidak diturunkan ke `open`** oleh deteksi ulang. Kalau
  operator sudah bilang "sudah dicek", jangan dikembalikan ke antrean tanpa
  sepengetahuan mereka.
- Item `resolved` disembunyikan dari daftar setelah **7 hari**, tapi barisnya
  tetap tersimpan.

### Kondisi kelima: lisensi kedaluwarsa

Ditambahkan bersama tabel ini. Sebelumnya hanya menampilkan lisensi yang
*akan* habis dalam 7 hari; lisensi yang *sudah* lewat tidak terlihat sama
sekali, padahal kliennya sudah berhenti bisa trading. Sekarang lisensi yang
kedaluwarsa ≤7 hari ikut dilaporkan dengan severity `critical`, dengan
`days_expired` di payload.

### API

```bash
# Daftar per status (open | acknowledged | resolved | all)
curl -s "$API/admin/action-items?status=open" -H "Authorization: Bearer $TOKEN"

# Paksa deteksi ulang tanpa membuka dashboard
curl -sX POST "$API/admin/action-items/sync" -H "Authorization: Bearer $TOKEN"

# Transisi status (tiga aksi ini menulis audit log)
curl -sX POST "$API/admin/action-items/42/acknowledge" -H "Authorization: Bearer $TOKEN"
curl -sX POST "$API/admin/action-items/42/resolve"     -H "Authorization: Bearer $TOKEN"
curl -sX POST "$API/admin/action-items/42/reopen"      -H "Authorization: Bearer $TOKEN"
```

**Auto-resolve tidak menulis ke `audit_logs`.** Yang terjadi otomatis (karena
kondisinya hilang) dicatat pada baris `action_items` itu sendiri lewat
`status` + `resolved_at`, ditambah satu baris di log aplikasi
(`license-api.action-items`). `audit_logs` dipakai khusus untuk tindakan yang
memang dilakukan seseorang, supaya isinya tidak dibanjiri setiap siklus sync.

Deteksi juga berjalan otomatis setiap kali `GET /admin/dashboard/action-needed`
dipanggil, jadi dashboard tidak perlu memanggil endpoint sync terpisah.

### Tidak ada scheduler otomatis

Tidak ada scheduler: item hanya diperbarui saat ada yang membuka dashboard.
Untuk platform produksi dengan banyak klien, jalankan sync berkala lewat cron
agar `last_seen_at` tetap akurat:

```bash
# setiap 15 menit, tanpa cache
*/15 * * * * curl -sX POST "$API/admin/action-items/sync" -H "Authorization: Bearer $TOKEN" >/dev/null
```

### Membersihkan riwayat lama

Baris `resolved` tidak pernah dihapus otomatis — itu memang tujuannya. Kalau
tabel membengkak, bersihkan yang sudah lewat 7 hari:

```sql
DELETE FROM action_items
 WHERE status = 'resolved'
   AND resolved_at < NOW() - INTERVAL '30 days';
```

> **Selalu backup dulu** sebelum `DELETE` manual. Lihat
> [§6 Backup Database](#6-backup-database).
