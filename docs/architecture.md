# Dokumentasi Arsitektur Sistem — `ea-platform`

Dokumen ini menjelaskan arsitektur menyeluruh dari platform otomatisasi perdagangan dan validasi lisensi MetaTrader 4 (MT4) `ea-platform`.

---

## 1. Topologi Sistem & Jaringan (System & Network Topology)

Platform dirancang dengan arsitektur monorepo modular yang memisahkan sisi **Client Trading (MT4 EA)**, **API Gateway & Reverse Proxy (Nginx)**, **License Core Server (FastAPI)**, **Basis Data Relasional (PostgreSQL)**, dan **Antarmuka Manajemen (React Admin Dashboard)**.

```mermaid
flowchart TD
    subgraph ClientTier["Klien / Trader (Windows / VPS)"]
        MT4["MetaTrader 4 Client Terminal"]
        subgraph EAVariants["Expert Advisors (.ex4)"]
            EA1["LT_v3_H1 (Daily SMC)"]
            EA2["LT_v3_2_H1 (Asymmetric Risk)"]
            EA3["LT_v3_FixedLot (Fixed Volume)"]
            EA4["LT_v3_Valbury_H1 (Points SL/TP)"]
            EA5["LT_v3_Valbury_DynamicTP (Liquidity Pool TP)"]
        end
        Modules["Shared MQL4 Modules\n(Hmac.mqh, LicenseClient.mqh, Http.mqh,\nSignals.mqh, Levels.mqh, RiskManager.mqh)"]
        MT4 --> EAVariants
        EAVariants --> Modules
    end

    subgraph BrokerInfrastructure["Infrastruktur Broker (Valbury / IC Markets / dll)"]
        BrokerServer["Server Trading MT4\n(Order Execution, SL/TP)"]
        IBPortal["Portal Kemitraan IB\n(Verifikasi Afiliasi Akun Klien)"]
    end

    subgraph HostServer["Cloud Server / VPS (Docker Orchestration)"]
        Gateway["Nginx Reverse Proxy & Gateway\n(Port 80 / 443)\n- Rate Limiting (30 req/min)\n- SSL Termination & HSTS\n- Static SPA Routing"]
        
        API["FastAPI License API Service\n(Port 8000)\n- Request HMAC Verifier\n- Response HMAC Signer\n- Anti-Replay Nonce Cache\n- JWT Admin Auth Handler"]
        
        Dashboard["Admin UI (React 19 + Tailwind)\n- Sharp Corners Theme\n- CRUD Klien & Akun\n- Manajemen Durasi Lisensi\n- Audit & Monitoring Log"]
        
        Database[("PostgreSQL 17 Database\n- clients, accounts, licenses\n- validation_logs, audit_logs\n- releases, admin_users")]
        
        Gateway -->|"/v1/license/validate & /health"| API
        Gateway -->|"/admin/* API calls"| API
        Gateway -->|"/* Static Assets"| Dashboard
        API -->|"Asyncpg / SQLAlchemy"| Database
    end

    subgraph AdminUser["Administrator / Pengelola"]
        AdminBrowser["Web Browser (Admin)"]
        AdminBrowser -->|"HTTPS"| Gateway
        AdminBrowser -.->|"Verifikasi Manual"| IBPortal
    end

    Modules -->|"HTTPS WebRequest (Signed Payload)"| Gateway
    MT4 -->|"Koneksi Akun & Order"| BrokerServer

    classDef client fill:#1e293b,stroke:#3b82f6,stroke-width:2px,color:#fff;
    classDef server fill:#0f172a,stroke:#10b981,stroke-width:2px,color:#fff;
    classDef broker fill:#334155,stroke:#f59e0b,stroke-width:2px,color:#fff;
    class ClientTier,EAVariants,Modules client;
    class HostServer,Gateway,API,Dashboard,Database server;
    class BrokerInfrastructure,BrokerServer,IBPortal broker;
```

---

## 2. Struktur Monorepo (Monorepo Component Structure)

```
ea-platform/
├── apps/
│   ├── ea-mt4/                 # Sumber kode MQL4 Expert Advisor & modul terbagi
│   │   └── src/
│   │       ├── Experts/        # 5 varian EA MT4 siap compile (.mq4)
│   │       └── Include/        # Modul OOP (#include): Crypto, Net, License, Strategy, Risk, Util
│   ├── license-api/            # Layanan backend FastAPI berbasis Python & uv
│   │   ├── app/                # Routers (v1, admin), core, models, schemas, services, db
│   │   ├── alembic/            # Database migration versioning
│   │   ├── docker/             # Dockerfile & entrypoint auto-migration
│   │   ├── scripts/            # CLI utilities (seeder admin)
│   │   └── tests/              # Pytest async test suite (unit, integration, security)
│   └── admin-ui/               # Antarmuka web pengelola (React 19, TypeScript, Tailwind CSS v4)
│       ├── src/                # Pages (Dashboard, Clients, Accounts, Licenses, Releases, Logs)
│       ├── Dockerfile          # Multi-stage container build (Node build -> Nginx static)
│       └── nginx.conf          # Internal Nginx server konfigurasi SPA
├── docker/
│   └── nginx/                  # Gateway konfigurasi Nginx terpadu
├── docs/                       # Dokumentasi resmi
│   ├── architecture.md         # Diagram arsitektur & ERD (dokumen ini)
│   ├── api.md                  # Dokumentasi endpoint API lengkap
│   ├── dev.md                  # Panduan pengembang & instruksi cara run
│   ├── install-guide.md        # Panduan instalasi untuk klien MT4
│   ├── runbook.md              # Standar Operasional Prosedur (SOP) operasional
│   └── protocol.md             # Spesifikasi kontrak HMAC-SHA256 & anti-replay
├── docker-compose.yml          # Orkestrasikan seluruh stack container (Full Stack)
├── docker-compose.dev.yml      # Container minimal untuk database lokal dev
└── .pre-commit-config.yaml     # Deteksi kebocoran secret (gitleaks) & linter (ruff)
```

---

## 3. Entity Relationship Diagram (ERD Database)

Basis data relasional PostgreSQL dirancang menggunakan **SQLAlchemy 2.0 Async** dengan integritas data dan relasi foreign key yang ketat:

```mermaid
erDiagram
    clients ||--o{ accounts : "memiliki"
    accounts ||--o{ licenses : "diberikan"
    admin_users ||--o{ audit_logs : "mencatat aksi"

    clients {
        int id PK "Primary Key"
        string name "Nama Lengkap Klien"
        string contact "Kontak (Email / Telegram / WhatsApp)"
        datetime created_at "Waktu Pendaftaran"
        datetime updated_at "Waktu Pembaharuan"
    }

    accounts {
        int id PK "Primary Key"
        string account_number "Nomor Akun Trading MT4"
        string broker_server "Nama Server Broker"
        string account_type "Jenis Akun (real / demo)"
        boolean ib_verified "Status Verifikasi Kemitraan IB"
        int client_id FK "Relasi ke clients.id"
        datetime created_at "Waktu Didaftarkan"
    }

    licenses {
        int id PK "Primary Key"
        int account_id FK "Relasi ke accounts.id"
        string key "Kunci Lisensi Unik (sk_live_...)"
        string status "Status (active / suspended / revoked / expired)"
        string duration_type "Jenis Durasi (daily / monthly / yearly)"
        int duration_value "Nilai Durasi (misal: 30, 3, 1)"
        datetime starts_at "Tanggal Mulai Aktif"
        datetime expires_at "Tanggal Kedaluwarsa"
        int max_activations "Maksimal Terminal Aktif"
        datetime created_at "Waktu Diterbitkan"
        datetime updated_at "Waktu Terakhir Diperbarui"
    }

    releases {
        int id PK "Primary Key"
        string version "Nomor Versi Rilis (misal: 3.50)"
        string min_supported "Versi Minimal yang Diizinkan"
        string sha256_hash "Hash Integritas File .ex4"
        boolean revoked "Status Penarikan Rilis"
        datetime created_at "Waktu Publikasi Rilis"
    }

    validation_logs {
        int id PK "Primary Key"
        datetime timestamp "Waktu Pengecekan"
        string account_number "Nomor Akun"
        string broker_server "Server Broker"
        string client_ip "Alamat IP Klien"
        string ea_version "Versi EA Terpasang"
        string result "Hasil (valid / rejected / expired)"
        text rejection_reason "Alasan Kegagalan Validasi"
    }

    admin_users {
        int id PK "Primary Key"
        string username "Username Unik Admin"
        string password_hash "Bcrypt Password Hash"
        datetime created_at "Waktu Akun Dibuat"
    }

    audit_logs {
        int id PK "Primary Key"
        int admin_id FK "Relasi ke admin_users.id"
        string action "Aksi (CREATE_LICENSE, REVOKE, dll)"
        string target "Entitas Target yang Dimodifikasi"
        text details "Detail Perubahan JSON / Text"
        datetime timestamp "Waktu Eksekusi Aksi"
    }
```

---

## 4. Alur Kerja Sistem (Sequence Diagrams)

### 4.1. Alur Onboarding Klien & Penerbitan Lisensi

Proses pendaftaran klien baru melalui skema Introducing Broker (IB):

```mermaid
sequenceDiagram
    autonumber
    actor Klien as Klien / Trader
    participant Broker as Portal Broker / IB
    actor Admin as Admin Platform
    participant UI as Admin Dashboard (React)
    participant API as License API (FastAPI)
    participant DB as PostgreSQL

    Klien->>Broker: Buka akun trading melalui link referral IB
    Klien->>Admin: Kirim nomor akun MT4 & nama server
    Admin->>Broker: Login portal IB & verifikasi akun berada di bawah jaringan
    Broker-->>Admin: Akun terkonfirmasi valid

    Admin->>UI: Input data Klien & Akun (Set IB Verified = True)
    UI->>API: POST /admin/clients & POST /admin/accounts
    API->>DB: Simpan data klien & akun

    Admin->>UI: Klik "Issue License" (Pilih Durasi: Daily/Monthly/Yearly)
    UI->>API: POST /admin/licenses (account_id, duration_type, duration_value)
    API->>API: Generate key acak sk_live_... & kalkulasi expires_at
    API->>DB: Simpan lisensi baru dengan status 'active'
    API-->>UI: Kembalikan detail lisensi + key
    UI-->>Admin: Tampilkan License Key lengkap

    Admin->>Klien: Serahkan file EA (.ex4), License Key, dan URL Server
    Klien->>Klien: Pasang EA di MT4 & input License Key
```

---

### 4.2. Siklus Hidup Runtime EA (Runtime License Lifecycle)

Eksekusi validasi pada terminal MT4 saat inisialisasi (`OnInit`), loop trading (`OnTick`), dan timer berkala (`OnTimer`):

```mermaid
sequenceDiagram
    autonumber
    participant EA as EA MT4 (MQL4)
    participant Gateway as Nginx Gateway
    participant API as License API
    participant DB as PostgreSQL

    Note over EA: 1. FASE INITIALIZATION (OnInit)
    EA->>EA: Periksa instrumen (Hanya XAUUSD yang diizinkan)
    alt Simbol Bukan XAUUSD
        EA-->>EA: Return INIT_FAILED ("Only XAUUSD is supported")
    end

    EA->>EA: Ambil AccountLogin(), AccountServer(), AccountCompany()
    EA->>EA: Buat nonce acak (16 char hex) & ambil TimeCurrent()
    EA->>EA: Hitung Request HMAC-SHA256 menggunakan InpLicenseKey

    EA->>Gateway: HTTPS POST /v1/license/validate (JSON Payload + Signature)
    Gateway->>Gateway: Periksa Rate Limit IP (Maks 30 req/min)
    Gateway->>API: Proxy request ke backend

    API->>API: Validasi skew timestamp (maks selisih ±300 detik)
    API->>DB: Cari lisensi berdasarkan account_number & broker_server
    DB-->>API: Data lisensi ditemukan

    API->>API: Verifikasi HMAC-SHA256 request cocok dengan key tersimpan
    API->>API: Evaluasi status lisensi & masa berlaku (expires_at)
    API->>API: Tandatangani respons JSON dengan HMAC-SHA256
    API->>DB: Catat riwayat ke validation_logs
    API-->>Gateway: HTTP 200 OK + Signed Response Payload
    Gateway-->>EA: HTTP 200 OK Response

    EA->>EA: Verifikasi HMAC respons server & verifikasi nonce echo
    alt Signature Valid & Status == "valid"
        EA->>EA: Simpan m_status = LIC_VALID, catat waktu sukses
        EA->>EA: EventSetTimer(3 * 3600) (Jadwalkan cek tiap 3 jam)
        EA-->>EA: Return INIT_SUCCEEDED (Trading Aktif)
    else Signature Salah / Status != "valid"
        EA->>EA: m_status = LIC_INVALID
        EA-->>EA: Return INIT_FAILED (EA Berhenti)
    end

    Note over EA: 2. FASE TICK TRADING (OnTick)
    EA->>EA: Kelola posisi terbuka (Trailing Stop & Break-Even selalu aktif)
    alt g_license.CanTrade() == true
        EA->>EA: Hitung sinyal WaveTrend & Money Flow
        EA->>EA: Buka posisi baru jika confluence score terpenuhi
    else g_license.CanTrade() == false
        EA->>EA: ABORT entri posisi baru! (Hanya proteksi posisi berjalan)
    end

    Note over EA: 3. FASE TIMER PERIODIK (OnTimer - Tiap 3 Jam)
    EA->>Gateway: HTTPS POST /v1/license/validate
    alt API / Server Normal
        Gateway-->>EA: Status diperbarui ("valid")
        EA->>EA: Perbarui last_validation_time
    else Server Offline / Masalah Koneksi
        Gateway--xEA: Timeout / Connection Error
        EA->>EA: Hitung selisih waktu sejak validasi sukses terakhir
        alt Selisih <= Grace Hours (24 Jam)
            EA->>EA: Set m_status = LIC_GRACE (Tetap diizinkan trading)
            EA->>EA: Cetak peringatan ke tab Experts MT4
        else Selisih > Grace Hours (Kedaluwarsa)
            EA->>EA: Set m_status = LIC_INVALID (Hentikan trading baru)
        end
    end
```

---

## 5. Arsitektur Keamanan & Kriptografi (Security Architecture)

Platform menerapkan prinsip pertahanan berlapis (*Defense in Depth*):

| Lapisan Risiko | Vektor Serangan | Mekanisme Pertahanan |
|---|---|---|
| **Eavesdropping / MITM** | Penyadapan lalu lintas data antara MT4 dan Server | Transport Layer Security (TLS/HTTPS), header HTTP Strict Transport Security (HSTS) |
| **Request Spoofing** | Pemalsuan request aktivasi lisensi dari pihak luar | HMAC-SHA256 ditandatangani dengan kunci rahasia per-klien (`sk_live_...`) |
| **Replay Attack** | Pengiriman ulang paket request valid yang telah lewat | Nonce acak 16-karakter (satu kali pakai) + validasi toleransi clock skew maksimal ±300 detik |
| **Response Tampering** | Manipulasi respons server untuk membuka kunci EA | Respons server wajib ditandatangani ulang dengan HMAC dan memverifikasi echo `nonce` yang sama |
| **Brute Force Key** | Penyerangan tebakan kunci secara massal | Rate limiting pada Nginx (30 req/menit per IP) + lockout database log |
| **Multi-Terminal Abuse** | Satu lisensi disebarkan ke banyak akun broker berbeda | Lisensi terikat ketat (*binding*) pada `account_number` + `broker_server` unik |
| **Decompilation / Patching** | Upaya patching byte-code file `.ex4` | Logika fail-closed; distribusi hanya versi kompilasi `.ex4`; verifikasi build ID dan hash rilis |
| **Penyalahgunaan Akses Admin** | Serangan pada dashboard pengelola | Hash password Bcrypt, otentikasi JWT Bearer token dengan masa kedaluwarsa ketat, pencatatan audit log |
