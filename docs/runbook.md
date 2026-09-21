# Runbook Operasional — EA License Platform

## Daftar Isi
1. [Deploy & Start Services](#1-deploy--start-services)
2. [Onboarding Klien Baru](#2-onboarding-klien-baru)
3. [Rotate License Key](#3-rotate-license-key)
4. [Suspend / Revoke Lisensi](#4-suspend--revoke-lisensi)
5. [Perpanjang Lisensi](#5-perpanjang-lisensi)
6. [Backup Database](#6-backup-database)
7. [Restore Database](#7-restore-database)
8. [Monitoring & Alerting](#8-monitoring--alerting)
9. [Incident Response](#9-incident-response)
10. [Rotate Admin Credentials](#10-rotate-admin-credentials)

---

## 1. Deploy & Start Services

```bash
cd apps/license-api/docker

# Pertama kali: copy dan edit environment
cp ../.env.example ../.env
# Edit ../.env dengan nilai produksi

# Start semua services
docker compose up -d

# Verifikasi
curl -k https://license.yourdomain.com/health
# Harus return: {"status": "ok", "version": "0.1.0"}

# Buat admin user pertama
curl -X POST https://license.yourdomain.com/admin/auth/register \
  -H "Content-Type: application/json" \
  -d '{"username": "admin", "password": "your-strong-password"}'
```

## 2. Onboarding Klien Baru

1. **Verifikasi akun IB**: Cek di portal broker bahwa akun klien muncul di bawah kode IB
2. **Buat client** via admin dashboard: Clients → Add Client
3. **Daftarkan akun**: Accounts → Add Account → isi nomor akun, server broker, set IB Verified
4. **Terbitkan lisensi**: Licenses → Issue License → pilih akun, durasi
5. **Kirim ke klien**: License key + file .ex4 + panduan instalasi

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

## 6. Backup Database

```bash
# Manual backup
docker compose exec db pg_dump -U license_user license_db | gzip > backup_$(date +%Y%m%d_%H%M%S).sql.gz

# Automated daily backup (tambahkan ke crontab)
0 3 * * * cd /path/to/ea-platform/apps/license-api/docker && docker compose exec -T db pg_dump -U license_user license_db | gzip > /path/to/backups/license_db_$(date +\%Y\%m\%d).sql.gz
```

## 7. Restore Database

```bash
# Stop API dulu
docker compose stop api

# Restore
gunzip < backup_20260921.sql.gz | docker compose exec -T db psql -U license_user license_db

# Start API
docker compose start api
```

## 8. Monitoring & Alerting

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

## 9. Incident Response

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

## 10. Rotate Admin Credentials

```bash
# Login dengan kredensial lama
# Buat admin user baru via API
curl -X POST https://license.yourdomain.com/admin/auth/register \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"username": "admin_new", "password": "new-strong-password"}'

# Hapus admin lama (jika ada endpoint) atau langsung di database
```
