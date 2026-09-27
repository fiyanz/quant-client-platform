# Panduan Pengembang & Cara Menjalankan Sistem — `ea-platform`

Panduan komprehensif ini menjelaskan cara mengonfigurasi lingkungan lokal, menjalankan seluruh sistem menggunakan Docker atau mode pengembangan (*hot-reload*), melakukan kompilasi EA di MetaTrader 4, serta menjalankan pengujian otomatis.

---

## 1. Prasyarat Sistem (System Prerequisites)

Sebelum memulai, pastikan perangkat Anda telah terinstal alat-alat berikut:

| Alat | Versi Minimum | Keterangan |
|---|---|---|
| **OS** | Linux (Ubuntu/Debian), macOS, atau Windows WSL2 | Disarankan lingkungan berbasis POSIX |
| **Docker & Docker Compose** | Docker 24+, Compose v2.20+ | Untuk menjalankan kontainer layanan |
| **Python** | 3.12+ | Runtime backend |
| **uv** | 0.4+ | Package manager Python modern dari Astral |
| **Node.js & npm** | Node.js 20+ & npm 10+ | Runtime frontend React |
| **MetaTrader 4 & MetaEditor** | Build 1350+ | Terminal perdagangan klien MT4 |

Instalasi cepat `uv` (jika belum ada):
```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

---

## 2. Cara Menjalankan Sistem Menggunakan Docker (Full Stack)

Opsi ini merupakan cara termudah dan paling menyerupai lingkungan produksi. Satu perintah akan menjalankan:
1. Basis Data **PostgreSQL 17** (port internal 5432).
2. Backend **FastAPI License API** (port internal 8000).
3. Frontend **React Admin Dashboard** (port internal 80).
4. Gateway **Nginx Reverse Proxy** (port eksternal 80).

### Langkah 1: Persiapkan File Konfigurasi Lingkungan (.env)
Salin contoh file `.env` di root direktori proyek:
```bash
cp .env.example .env
```
*(Untuk pengujian lokal, nilai default pada `.env.example` sudah siap digunakan)*.

### Langkah 2: Bangun & Jalankan Kontainer
```bash
docker compose up -d --build
```

### Langkah 3: Periksa Status Kontainer
```bash
docker compose ps
```
Pastikan seluruh layanan (`ea-platform-db`, `ea-platform-api`, `ea-platform-admin-ui`, dan `ea-platform-gateway`) berstatus **Up (healthy)**.

### Langkah 4: Buat Akun Admin Pertama
Gunakan skrip seeder CLI otomatis di dalam kontainer:
```bash
docker compose exec api python scripts/seed_admin.py --username admin --password admin123456
```

### Langkah 5: Akses Antarmuka Web & API
Buka peramban (browser) Anda:
- **Admin Web Dashboard**: [`http://localhost/`](http://localhost/)
  - Login memakai kredensial admin yang Anda buat sendiri pada langkah seeding (lihat Langkah 2 di bawah). Tidak ada lagi password default.
- **Dokumentasi Interaktif API (Swagger UI)**: [`http://localhost/docs`](http://localhost/docs)
- **Status Kesehatan Sistem (Healthcheck)**: [`http://localhost/health`](http://localhost/health)

### Langkah 6: Menghentikan Layanan Docker
```bash
# Menghentikan kontainer
docker compose down

# Menghentikan dan menghapus data database (reset penuh)
docker compose down -v
```

---

## 3. Cara Menjalankan untuk Pengembangan Lokal (Local Dev Mode)

Jika Anda sedang mengembangkan fitur baru dan memerlukan fitur *hot-reload* otomatis pada backend dan frontend:

### Langkah 1: Jalankan Database PostgreSQL Saja
Gunakan file `docker-compose.dev.yml` agar tidak perlu menginstal PostgreSQL di host:
```bash
docker compose -f docker-compose.dev.yml up -d
```
Database akan aktif di `localhost:5433` (nilai `DB_PORT` pada `.env` di root). Port ini hanya dipakai pada mode dev; `docker-compose.yml` tidak lagi mempublikasikan port database ke host.

### Langkah 2: Jalankan License API Backend (FastAPI + uv)
Buka terminal pertama:
```bash
cd apps/license-api

# Install dependency ke virtualenv menggunakan uv
# (dev dependencies ada di [dependency-groups], jadi flag-nya --group, bukan --extra)
uv sync --group dev

# Buat akun admin di database lokal (akan meminta password tanpa echo)
uv run python scripts/seed_admin.py --username admin

# Jalankan server uvicorn dengan hot-reload
uv run uvicorn app.main:app --reload --port 8000
```
Backend akan aktif di `http://localhost:8000`.

### Langkah 3: Jalankan Admin Dashboard Frontend (React + Vite)
Buka terminal kedua:
```bash
cd apps/admin-ui

# Install node modules
npm install

# Jalankan server pengembangan Vite
npm run dev
```
Dashboard akan aktif di `http://localhost:5173` dan otomatis terhubung ke `http://localhost:8000`.

---

## 4. Cara Kompilasi & Menjalankan EA di MetaTrader 4

Platform ini menyediakan **5 varian EA MT4** yang didedikasikan secara penuh untuk instrumen **Emas (XAUUSD)** pada timeframe **H1**:

| Varian EA | File Sumber | Karakteristik Utama |
|---|---|---|
| **Daily SMC Standard** | `LT_v3_H1.mq4` | ATR SL/TP, 50% partial close pada BE trigger, auto-flip opposite signal. |
| **Asymmetric Risk Edition** | `LT_v3_2_H1.mq4` | Rasio asimetris ketat (SL 1.5 ATR ~$25 vs TP 4.5 ATR ~$200 target). |
| **Fixed Lot Edition** | `LT_v3_FixedLot.mq4` | Volume lot tetap (misal 0.05), Stepped Trailing, Auto DST Valbury. |
| **Valbury Points Edition** | `LT_v3_Valbury_H1.mq4` | SL 20 poin : TP 50 poin, Stepped Trailing (+30→+10, +40→+20). |
| **Valbury Dynamic TP** | `LT_v3_Valbury_DynamicTP.mq4` | Mengincar likuiditas struktural berlawanan (PDH/PDL, Swings) min RR 1.5x. |

### Langkah 1: Buka Folder Data Terminal MT4
1. Buka aplikasi MetaTrader 4.
2. Klik menu navigasi atas: **File → Open Data Folder**.
3. Buka folder `MQL4`.

### Langkah 2: Salin File Modul & Expert Advisor
Salin folder dari monorepo ke direktori MT4 Anda:
- Salin seluruh isi folder `apps/ea-mt4/src/Include/` ke dalam `<MT4_DATA_DIR>/MQL4/Include/`.
- Salin seluruh isi folder `apps/ea-mt4/src/Experts/` ke dalam `<MT4_DATA_DIR>/MQL4/Experts/`.

Struktur folder di terminal MT4 Anda harus terlihat seperti ini:
```
MQL4/
├── Experts/
│   ├── LT_v3_H1.mq4
│   ├── LT_v3_2_H1.mq4
│   ├── LT_v3_FixedLot.mq4
│   ├── LT_v3_Valbury_H1.mq4
│   └── LT_v3_Valbury_DynamicTP.mq4
└── Include/
    ├── Crypto/Hmac.mqh
    ├── License/LicenseClient.mqh
    ├── Net/Http.mqh
    ├── Risk/RiskManager.mqh
    ├── Strategy/Levels.mqh
    ├── Strategy/Signals.mqh
    └── Util/Logger.mqh
```

### Langkah 3: Kompilasi File EA di MetaEditor 4
1. Buka **MetaEditor** (tekan tombol shortcut `F4` di MT4).
2. Di panel Navigator kiri MetaEditor, buka folder `Experts`.
3. Buka salah satu file EA (misal: `LT_v3_Valbury_DynamicTP.mq4`).
4. Tekan tombol **Compile** atau tekan `F7`.
5. Pastikan panel *Errors* di bagian bawah menampilkan:
   ```
   0 errors, 0 warnings
   ```
   File biner kompilasi `.ex4` telah berhasil dibuat!

### Langkah 4: Konfigurasikan Whitelist URL WebRequest di MT4
Karena MT4 memiliki sistem isolasi jaringan (*sandbox*), Anda **wajib** mendaftarkan domain API:
1. Di terminal MT4, buka menu: **Tools → Options** (atau tekan `Ctrl + O`).
2. Pilih tab **Expert Advisors**.
3. Centang opsi **Allow WebRequest for listed URL**.
4. Klik tombol **Add (tanda plus hijau)**, lalu masukkan:
   - Jika menjalankan Docker lokal: `http://localhost` (atau IP lokal Anda `http://127.0.0.1`).
   - Jika menggunakan server VPS: `https://license.domain-kamu.com`.
5. Centang juga opsi **Allow automated trading** dan **Allow DLL imports**.
6. Klik **OK**.

### Langkah 5: Pasang EA ke Chart XAUUSD
1. Buka chart instrumen **XAUUSD** (atau variasi simbol broker Anda seperti `XAUUSDm`, `GOLD`) pada timeframe **H1**.
2. Pada panel Navigator MT4 (`Ctrl + N`), tarik (*drag-and-drop*) EA ke atas chart.
3. Pada tab **Inputs**, masukkan parameter lisensi:
   - `InpLicenseKey`: Masukkan license key dari admin (misal: `sk_live_...`).
   - `InpApiUrl`: `http://localhost` (atau URL VPS Anda).
4. Klik **OK**.
5. Buka tab **Experts** pada terminal bawah MT4. Jika berhasil, Anda akan melihat log:
   ```
   === Liquidity Tracker Initialized on XAUUSD ===
   AlgoEA Initialized successfully. License: VALID
   ```

---

## 5. Pengujian & Verifikasi Kualitas (Testing & QA)

### 5.1. Menjalankan Unit Test Backend
```bash
cd apps/license-api
PYTHONPATH=. uv run pytest -v
```

### 5.2. Memverifikasi Kesesuaian Kriptografi (Protocol Test Vectors)
Untuk memastikan perhitungan HMAC-SHA256 pada Python identik dengan implementasi MQL4:
```bash
cd apps/license-api
PYTHONPATH=. uv run pytest tests/test_security.py -v
```

### 5.3. Menguji Kompilasi Frontend React
```bash
cd apps/admin-ui
npm run build
```

### 5.4. Pengujian Linter Kode Python
```bash
cd apps/license-api
uv run ruff check .
```

---

## 6. Alur Pengujian Validasi Lisensi End-to-End

Untuk memastikan alur kerja sistem berfungsi secara utuh:

1. **Jalankan Docker**: `docker compose up -d --build`.
2. **Buka Dashboard**: Akses `http://localhost/` dan login sebagai admin.
3. **Daftarkan Klien**: Buka menu **Clients** → Klik **Add Client** → Masukkan nama & kontak.
4. **Daftarkan Akun**: Buka menu **Accounts** → Klik **Add Account** → Masukkan nomor akun dan nama server broker. Broker bebas dipakai; tidak ada lagi kolom IB Verified.
5. **Terbitkan Lisensi**: Buka menu **Licenses** → Klik **Issue License** → Pilih akun yang baru dibuat, pilih tipe durasi (misal: Monthly 1 bulan). Salin `License Key` yang muncul.
6. **Pasang EA**: Tempelkan license key ke dalam parameter EA di MT4.
7. **Periksa Validation Logs**: Buka menu **Validation Logs** di admin dashboard; Anda akan melihat catatan validasi sukses lengkap dengan alamat IP dan versi EA klien.
8. **Uji Penolakan (Revocation Test)**:
   - Di menu Licenses, klik tombol **Suspend** atau **Revoke** pada lisensi tersebut.
   - Pada terminal MT4, saat timer 3 jam berjalan atau saat EA di-refresh, status lisensi akan berubah menjadi invalid dan EA berhenti membuka transaksi baru.
