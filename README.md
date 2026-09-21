# EA Platform — Algorithmic Trading & Enterprise MT4 License Management

Platform monorepo institusional untuk perdagangan otomatis berbasis algoritma kuantitatif pada terminal **MetaTrader 4 (MT4)** dengan instrumen **Emas (XAUUSD)**, dilengkapi dengan sistem manajemen dan validasi lisensi terdistribusi (**FastAPI + PostgreSQL + React Admin Dashboard**).

---

## 🌟 Fitur Utama

- **5 Varian EA MT4 XAUUSD (H1)**: Berbasis Smart Money Concepts (SMC), WaveTrend Oscillator, Money Flow, Liquidity Pools, Asymmetric Risk:Reward, dan Stepped Trailing Stop.
- **Arsitektur Modular MQL4**: Berbasis Object-Oriented Programming (OOP) dengan modul terbagi (`Signals.mqh`, `Levels.mqh`, `RiskManager.mqh`, `LicenseClient.mqh`, `Hmac.mqh`, `Http.mqh`, `Logger.mqh`).
- **Autentikasi Lisensi Kriptografis (HMAC-SHA256)**: Komunikasi terproteksi antara MT4 dan server backend tanpa dependensi berkas DLL eksternal.
- **Mekanisme Anti-Replay & Clock Skew Tolerance**: Dilengkapi nonce acak satu kali pakai dan toleransi waktu hingga ±300 detik.
- **Toleransi Jaringan (Grace Period 24 Jam)**: Jika koneksi API terputus sementara, EA tetap mengelola posisi terbuka dengan proteksi ketat (*fail-closed* untuk entri baru).
- **Admin Web Dashboard (Sharp Corners, Dark Mode)**: Antarmuka React 19 + Tailwind CSS v4 dengan desain fintech modern tanpa sudut membulat (*0px border-radius*).
- **Manajemen Durasi Lisensi Fleksibel**: Mendukung penerbitan lisensi berbasis Harian (*Daily*), Bulanan (*Monthly*), maupun Tahunan (*Yearly*), lengkap dengan fitur perpanjangan (*renewal*).
- **Deployment Terpadu via Docker Compose**: Seluruh infrastruktur (PostgreSQL 17, FastAPI backend, React frontend, Nginx reverse proxy dengan rate limiting) dapat dijalankan dalam 1 perintah.

---

## 🏛️ Arsitektur Singkat

```
Klien MT4 (Windows/VPS)             Cloud VPS / Docker Host                 Server Broker
┌────────────────────────┐  HTTPS   ┌───────────────────────────────┐       ┌─────────────────┐
│ Expert Advisor (.ex4)  │─────────►│ Nginx Reverse Proxy (Gateway) │       │ Terminal MT4    │
│ - Liquidity Tracker    │◄─────────│   (Rate limit 30r/m, SSL)     │       │ + Portal Mitra  │
│ - Risk Manager         │ Signed   ├───────────────────────────────┤       │   IB Broker     │
│ - Native HMAC Client   │ Request/ │ FastAPI License API Service   │       └────────┬────────┘
└───────────┬────────────┘ Response ├───────────────────────────────┤                │
            │                       │ PostgreSQL 17 Relational DB   │                │
            │                       ├───────────────────────────────┤                │
            │ Order Execution       │ React 19 Admin Dashboard      │                │
            └───────────────────────┼───────────────────────────────┼────────────────┘
                                    └───────────────────────────────┘
```

---

## 📂 Struktur Direktori Monorepo

```
ea-platform/
├── apps/
│   ├── ea-mt4/                 # Sumber kode MQL4 Expert Advisor & modul terbagi
│   │   └── src/
│   │       ├── Experts/        # 5 varian file EA siap compile (.mq4)
│   │       └── Include/        # Modul OOP: Crypto, License, Net, Risk, Strategy, Util
│   ├── license-api/            # Layanan backend FastAPI berbasis Python & uv
│   │   ├── app/                # Layered architecture: API routers, core, models, schemas, services
│   │   ├── alembic/            # Database migrations
│   │   ├── docker/             # Dockerfile & auto-migration entrypoint
│   │   ├── scripts/            # CLI utilities (seeder admin user)
│   │   └── tests/              # Pytest async test suite
│   └── admin-ui/               # Web admin dashboard (React 19, TypeScript, Tailwind v4)
├── docker/
│   └── nginx/                  # Konfigurasi reverse proxy Gateway Nginx terpadu
├── docs/                       # Dokumentasi teknis & operasional
│   ├── architecture.md         # Topologi arsitektur sistem, ERD database, & sequence diagrams
│   ├── api.md                  # Dokumentasi endpoint API lengkap & format payload
│   ├── dev.md                  # Panduan pengembang, local dev, kompilasi MT4, & testing
│   ├── install-guide.md        # Panduan instalasi dan penggunaan untuk klien/trader MT4
│   ├── runbook.md              # Standar Operasional Prosedur (SOP) operasional server & darurat
│   └── protocol.md             # Kontrak protokol HMAC-SHA256 & verifikasi signature
├── docker-compose.yml          # Orkestrasi container produksi (Full Stack)
├── docker-compose.dev.yml      # Orkestrasi container minimal untuk dev lokal (DB only)
└── .pre-commit-config.yaml     # Deteksi kebocoran secret (gitleaks) & linter (ruff)
```

---

## ⚡ Quick Start (Jalankan via Docker)

Hanya butuh 3 langkah untuk menjalankan seluruh platform secara lokal:

```bash
# 1. Salin konfigurasi environment
cp .env.example .env

# 2. Bangun dan jalankan seluruh container
docker compose up -d --build

# 3. Buat akun admin pertama
docker compose exec api python scripts/seed_admin.py --username admin --password admin123456
```

Akses layanan melalui browser Anda:
- **Admin Web Dashboard**: [`http://localhost/`](http://localhost/)
- **Dokumentasi Interaktif API (Swagger UI)**: [`http://localhost/docs`](http://localhost/docs)
- **Status Kesehatan Sistem**: [`http://localhost/health`](http://localhost/health)

---

## 📊 Matriks Varian EA MT4 (XAUUSD H1)

| Varian EA | File Sumber | Karakteristik Utama | Target Penggunaan |
|---|---|---|---|
| **LT v3 H1** | [`LT_v3_H1.mq4`](apps/ea-mt4/src/Experts/LT_v3_H1.mq4) | SL/TP berbasis ATR, 50% partial close pada BE, auto-flip opposite signal | Swing harian standar |
| **LT v3.2 H1** | [`LT_v3_2_H1.mq4`](apps/ea-mt4/src/Experts/LT_v3_2_H1.mq4) | Rasio asimetris (SL $25-$30 : Full TP ~$200 target), wide stepped trailing | Asymmetric Risk:Reward |
| **LT v3 FixedLot** | [`LT_v3_FixedLot.mq4`](apps/ea-mt4/src/Experts/LT_v3_FixedLot.mq4) | Lot size tetap (misal: 0.05), Stepped trailing, Auto DST Valbury | Akun dengan modal terukur |
| **LT v3 Valbury H1** | [`LT_v3_Valbury_H1.mq4`](apps/ea-mt4/src/Experts/LT_v3_Valbury_H1.mq4) | SL 20 poin : TP 50 poin, Stepped trailing (+30→+10, +40→+20) | Broker Valbury Asia Futures |
| **LT v3 Valbury DynamicTP** | [`LT_v3_Valbury_DynamicTP.mq4`](apps/ea-mt4/src/Experts/LT_v3_Valbury_DynamicTP.mq4) | Mengincar opposing liquidity pools (PDH/PDL, Swings), min RR 1.5x | Target SMC Likuiditas Nyata |

---

## 📖 Indeks Dokumentasi Lengkap

1. **[Dokumentasi Diagram Arsitektur (`docs/architecture.md`)](docs/architecture.md)**
   - Diagram topologi sistem & jaringan end-to-end.
   - Entity-Relationship Diagram (ERD 7 tabel relasional).
   - Sequence Diagram siklus hidup runtime EA & onboarding kemitraan IB.
   - Matriks perlindungan keamanan & kriptografi.
2. **[Dokumentasi Lengkap API (`docs/api.md`)](docs/api.md)**
   - Spesifikasi seluruh endpoint Public (`/v1/license/validate`, `/health`).
   - Spesifikasi seluruh endpoint Admin (`/admin/auth/*`, `/admin/clients`, `/admin/accounts`, `/admin/licenses`, `/admin/releases`, `/admin/logs`, `/admin/dashboard/stats`).
   - Skema payload request & response, kode status HTTP, dan contoh cURL.
3. **[Panduan Pengembang & Cara Run (`docs/dev.md`)](docs/dev.md)**
   - Setup lokal dengan hot-reloading (`uv run uvicorn` + `npm run dev`).
   - Panduan kompilasi MetaEditor MT4 dan konfigurasi whitelist URL.
   - Panduan pengujian otomatis (*unit tests*, *protocol vectors*, *linter*).
4. **[Spesifikasi Protokol Validasi (`docs/protocol.md`)](docs/protocol.md)**
   - Kontrak kriptografi HMAC-SHA256, format pesan kanonikal, dan vektor uji.
5. **[Panduan Instalasi Klien MT4 (`docs/install-guide.md`)](docs/install-guide.md)**
   - Petunjuk langkah-demi-langkah bagi pengguna/trader untuk memasang EA di MT4.
6. **[Runbook & SOP Operasional (`docs/runbook.md`)](docs/runbook.md)**
   - Prosedur rotasi license key, pencabutan lisensi (*revocation*), backup/restore PostgreSQL, dan penanganan insiden darurat (*kill switch*).

---

## 🔒 Kebijakan Keamanan & Kepatuhan

- **Secret Isolation**: File `.env` dikecualikan dari repositori (`.gitignore`).
- **Deteksi Otomatis Kebocoran Kunci**: Dilengkapi `gitleaks` pada `.pre-commit-config.yaml` dan CI pipeline.
- **Fail-Closed Principle**: Jika status lisensi dicabut atau tidak valid, EA MT4 menolak seluruh pembukaan posisi baru, namun tetap secara disiplin mengelola posisi terbuka dengan Stop Loss, Take Profit, dan Trailing Stop.
- **Kepatuhan Regulasi**: Pastikan broker mitra terdaftar resmi pada regulator yang berwenang (misal: Bappebti) dan pengungkapan risiko perdagangan telah disampaikan secara transparan kepada klien.

---

## 👨‍💻 Kontributor & Hak Cipta

- **Author**: Bagus Alfiyan Yusuf
- **Repository**: `ea-platform`
