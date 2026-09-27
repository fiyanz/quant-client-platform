# Dokumentasi API Lengkap — `ea-platform` License API

Dokumentasi ini mencakup seluruh endpoint, skema data, aturan autentikasi, dan kode respons pada License API `ea-platform`.

---

## 1. Ikhtisar & Base URL

| Lingkungan | Base URL | Akses Gateway / Reverse Proxy |
|---|---|---|
| **Lokal (Docker Stack)** | `http://localhost/` | Port 80 via Nginx Gateway |
| **Lokal (Direct Dev)** | `http://localhost:8000/` | Port 8000 Uvicorn |
| **Produksi / VPS** | `https://license.domain-kamu.com/` | Port 443 HTTPS via Nginx Gateway |

Dokumentasi interaktif OpenAPI (Swagger UI) tersedia langsung di browser:
- Swagger UI: `http://localhost/docs`
- OpenAPI JSON: `http://localhost/openapi.json`

---

## 2. Skema Autentikasi (Authentication)

### 2.1. Client / EA MT4 Authentication (HMAC-SHA256)
- Klien EA MT4 tidak menggunakan token login, melainkan menyertakan tanda tangan kriptografi **HMAC-SHA256**.
- Pesan request disusun dengan format kanonikal:
  ```
  message = "{account}|{timestamp}|{nonce}|{server}|{company}|{ea_version}"
  signature = HMAC-SHA256(license_key, message)
  ```
- Signature dikirim pada **header `X-Signature`** (transport utama sesuai `docs/protocol.md`).
- Body request juga menerima field `signature` sebagai **fallback** untuk klien yang tidak dapat mengatur custom header. Jika keduanya tidak ada → `401`.

### 2.2. Admin Authentication (Bearer JWT)
- Semua route di bawah `/admin/` (kecuali `/admin/auth/login`) wajib menyertakan header otorisasi HTTP:
  ```http
  Authorization: Bearer <access_token>
  ```
- Token berformat JSON Web Token (JWT) dengan algoritma `HS256`, masa kedaluwarsa default 60 menit.
- Token memuat claim `sub`, `iat`, `nbf`, `exp`, `jti`, `iss`, dan `aud`. `jti` memungkinkan pencabutan token, sedangkan `iss`/`aud` mencegah token yang ditandatangani untuk layanan lain dipakai di sini.
- Verifikasi mem-*require* claim `exp`, `sub`, `jti`, dan `iat`, serta mem-*pin* algoritma ke `HS256` sehingga header `alg` tidak dapat dipakai untuk menurunkan kekuatan tanda tangan.

#### Endpoint autentikasi

| Endpoint | Auth | Keterangan |
|---|---|---|
| `POST /admin/auth/login` | Tidak | Diteruskan secara progresif setelah beberapa kali gagal, baik per pasangan `(IP, username)` maupun per IP. |
| `POST /admin/auth/logout` | Ya | Menambahkan `jti` token ke denylist sampai `exp` tercapai. Menghapus token di `localStorage` saja **bukan** berarti sign-out. |
| `POST /admin/auth/register` | Tidak | **Nonaktif secara default** (`ALLOW_ADMIN_REGISTER=false`, mengembalikan `404`). Gunakan `scripts/seed_admin.py` untuk membuat admin pertama. |

- Kegagalan login tidak membedakan "user tidak ada" dan "password salah" (respons identik, dan waktu proses bcrypt disamakan) sehingga endpoint ini tidak dapat dipakai untuk enumerasi akun.
- Balasan `429` menyertakan header `Retry-After` berisi detik hingga akun/IP terkunci.
- Denylist token dan penghitung throttling bersifat *process-local*: restarting API atau menjalankan lebih dari satu worker akan menghilangkan keduanya. Lihat catatan pada bagian anti-replay di §3.1.

---

## 3. License Validation & Public Endpoints

### 3.1. Validasi Lisensi EA MT4
Memvalidasi keaktifan lisensi untuk terminal MetaTrader 4 sebelum membuka perdagangan baru.

- **Method**: `POST`
- **Path**: `/v1/license/validate`
- **Rate Limit**: 30 request / menit per IP (burst 10).

#### Headers
| Header | Tipe | Wajib | Keterangan |
|---|---|---|---|
| `Content-Type` | string | Ya | `application/json` |
| `X-Signature` | string | Ya* | Nilai heksadesimal HMAC-SHA256 dari canonical request message |

\* Wajib kecuali field `signature` diisi di body sebagai gantinya.

#### Request Body
```json
{
  "account": "12345678",
  "timestamp": 1726915200,
  "nonce": "a1b2c3d4e5f67890",
  "server": "ValburyAsia-Live",
  "company": "Valbury Asia Futures",
  "ea_version": "3.10",
  "signature": "8f9a2c3b4d5e6f...hex..."
}
```

| Parameter | Tipe | Wajib | Keterangan |
|---|---|---|---|
| `account` | string \| integer | Ya | Nomor akun trading MT4 (`ACCOUNT_LOGIN`). JSON number diterima dan dinormalisasi menjadi string. |
| `timestamp` | integer | Ya | Unix timestamp detik saat request dibuat |
| `nonce` | string | Ya | String acak unik, minimal 12 karakter hex. Hanya boleh dipakai **satu kali** dalam jendela 600 detik; pemakaian ulang ditolak `401`. |
| `server` | string | Ya | Nama server broker (`ACCOUNT_SERVER`) |
| `company` | string | Ya | Nama perusahaan broker (`AccountCompany()`) |
| `ea_version` | string | Ya | Versi EA yang terpasang. **Wajib mencocokkan `#property version`** pada build yang dipakai, karena nilai ini menentukan penerapan `min_version` serta statistik per rilis. |
| `signature` | string | Tidak* | Hasil HMAC-SHA256 dari pesan kanonikal request. Fallback bila header `X-Signature` tidak dikirim. |

#### Response: 200 OK
```json
{
  "status": "valid",
  "expires_at": 1758451200,
  "grace_hours": 24,
  "nonce": "a1b2c3d4e5f67890",
  "server_time": 1726915205,
  "signature": "3e4f5a6b7c8d9e...hex...",
  "min_version": "3.40",
  "kill_switch": false
}
```

| Field Response | Tipe | Keterangan |
|---|---|---|
| `status` | string | Status lisensi: `"valid"`, `"expired"`, `"suspended"`, `"revoked"`, `"version_too_old"` |
| `expires_at` | integer | Unix timestamp kedaluwarsa lisensi |
| `grace_hours` | integer | Toleransi waktu (jam) bila server offline sebelum EA berhenti |
| `nonce` | string | Echo nonce dari request untuk verifikasi anti-replay |
| `server_time` | integer | Unix timestamp saat server merespons |
| `signature` | string | HMAC-SHA256 dari `"{status}|{expires_at}|{grace_hours}|{nonce}|{server_time}"` |
| `min_version` | string \| null | Versi EA minimum yang didukung |
| `kill_switch` | boolean \| null | Jika `true`, EA wajib menghentikan seluruh perdagangan baru seketika |

#### Status Codes & Error Responses
- `401 Unauthorized`:
  - `{"detail": "Invalid timestamp"}`: Waktu request berselisih > 300 detik dari server clock.
  - `{"detail": "Invalid nonce"}`: Nonce lebih pendek dari 12 karakter, atau nonce yang sama pernah dipakai dalam 600 detik terakhir (replay).
  - `{"detail": "Invalid signature"}`: Signature HMAC tidak cocok dengan license key akun, atau tidak ada signature sama sekali (header maupun body).
- `403 Forbidden`:
  - `{"detail": "License not found"}`: Nomor akun atau server tidak terdaftar di database.
- `429 Too Many Requests`:
  - `Rate limit exceeded`: Terlalu banyak request dalam 1 menit.

> **Catatan implementasi (anti-replay).** Store nonce saat ini bersifat *process-local*
> (`app/services/nonce_store.py`) dan sudah aktif secara default melalui
> `NONCE_EXPIRY_SECONDS=600`. Karena itu proteksi replay hanya sekuat satu worker API.
> Sebelum menjalankan Uvicorn multi-worker atau lebih dari satu replika, ganti store ini
> dengan Redis atau tabel khusus agar jendela replay tetap global.

---

### 3.2. Health Check
Endpoint ringan untuk load balancer atau monitoring liveness check.

- **Method**: `GET`
- **Path**: `/health`
- **Auth**: Tidak perlu.

#### Response: 200 OK
```json
{
  "status": "ok",
  "version": "0.1.0"
}
```

---

## 4. Admin Auth Endpoints

### 4.1. Registrasi Admin Awal
- **Method**: `POST`
- **Path**: `/admin/auth/register`
- **Auth**: Bebas (hanya untuk bootstrap admin awal).

#### Request Body
```json
{
  "username": "admin",
  "password": "PasswordKuat123"
}
```

#### Response: 200 OK
```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIsIn...",
  "token_type": "bearer"
}
```

---

### 4.2. Login Admin
- **Method**: `POST`
- **Path**: `/admin/auth/login`

#### Request Body
```json
{
  "username": "admin",
  "password": "PasswordKuat123"
}
```

#### Response: 200 OK
```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIsIn...",
  "token_type": "bearer"
}
```

---

## 5. Admin Management Endpoints

*(Semua endpoint berikut mewajibkan header `Authorization: Bearer <access_token>`)*

### 5.1. Dashboard Overview Stats
- **Method**: `GET`
- **Path**: `/admin/dashboard/stats`

#### Response: 200 OK
```json
{
  "activeLicenses": 12,
  "totalClients": 8,
  "validationsToday": 247,
  "pendingVerifications": 1,
  "recentValidations": [
    {
      "id": 105,
      "account": "12345678",
      "status": "valid",
      "ip": "103.14.22.5",
      "time": "2026-09-21T18:00:00Z",
      "reason": null
    }
  ]
}
```

---

### 5.2. Clients API (`/admin/clients`)

#### `GET /admin/clients`
Mendapatkan daftar seluruh klien terdaftar.
- **Response**: Array of ClientResponse:
  ```json
  [
    {
      "id": 1,
      "name": "Budi Santoso",
      "contact": "+628123456789 (Telegram: @budi)",
      "created_at": "2026-09-20T10:00:00Z",
      "updated_at": "2026-09-20T10:00:00Z"
    }
  ]
  ```

#### `POST /admin/clients`
Mendaftarkan klien baru.
- **Request Body**:
  ```json
  {
    "name": "Budi Santoso",
    "contact": "budi@example.com"
  }
  ```

#### `GET /admin/clients/{id}`
Mendapatkan detail klien tertentu.

#### `PUT /admin/clients/{id}`
Memperbarui informasi nama atau kontak klien.
- **Request Body**:
  ```json
  {
    "name": "Budi S. Updated",
    "contact": "budi_new@example.com"
  }
  ```

#### `DELETE /admin/clients/{id}`
Menghapus data klien.

---

### 5.3. Accounts API (`/admin/accounts`)

#### `GET /admin/accounts`
Mendapatkan daftar akun trading MT4.
- **Response**: Array of AccountResponse:
  ```json
  [
    {
      "id": 1,
      "account_number": "12345678",
      "broker_server": "ValburyAsia-Live",
      "account_type": "real",
      "client_id": 1,
      "created_at": "2026-09-20T10:30:00Z"
    }
  ]
  ```

#### `POST /admin/accounts`
Mendaftarkan akun trading baru (MT4 atau MT5) untuk klien tertentu. Broker bebas;
tidak ada kewajiban akun berasal dari link IB.
- **Request Body**:
  ```json
  {
    "account_number": "12345678",
    "broker_server": "ValburyAsia-Live",
    "account_type": "real",
    "client_id": 1
  }
  ```

#### `PUT /admin/accounts/{id}`
Memperbarui tipe akun (real/demo).
- **Request Body**:
  ```json
  {
    "account_type": "real"
  }
  ```

#### `DELETE /admin/accounts/{id}`
Menghapus akun trading.

---

### 5.4. Licenses API (`/admin/licenses`)

#### `GET /admin/licenses`
Mendapatkan daftar seluruh lisensi yang telah diterbitkan.
- **Response**: Array of LicenseResponse:
  ```json
  [
    {
      "id": 1,
      "account_id": 1,
      "key": "sk_live_xYz987AbC123...",
      "status": "active",
      "duration_type": "monthly",
      "duration_value": 3,
      "starts_at": "2026-09-20T10:35:00Z",
      "expires_at": "2026-12-20T10:35:00Z",
      "max_activations": 1,
      "created_at": "2026-09-20T10:35:00Z",
      "updated_at": "2026-09-20T10:35:00Z"
    }
  ]
  ```

#### `POST /admin/licenses`
Menerbitkan lisensi baru dengan opsi durasi fleksibel (`daily`, `monthly`, `yearly`).
- **Request Body**:
  ```json
  {
    "account_id": 1,
    "duration_type": "monthly",
    "duration_value": 6
  }
  ```

#### `PATCH /admin/licenses/{id}`
Mengubah status lisensi (`active`, `suspended`, `revoked`).
- **Request Body**:
  ```json
  {
    "status": "suspended"
  }
  ```

#### `POST /admin/licenses/{id}/renew`
Memperpanjang masa berlaku lisensi yang sudah ada. Jika lisensi belum kedaluwarsa, durasi ditambahkan dari tanggal kedaluwarsa saat ini.
- **Request Body**:
  ```json
  {
    "duration_type": "yearly",
    "duration_value": 1
  }
  ```

#### `DELETE /admin/licenses/{id}`
Menghapus data lisensi.

---

### 5.5. Releases API (`/admin/releases`)

#### `GET /admin/releases`
Mendapatkan daftar rilis versi EA MT4.

#### `POST /admin/releases`
Memublikasikan rilis versi EA baru.
- **Request Body**:
  ```json
  {
    "version": "3.50",
    "min_supported": "3.40",
    "sha256_hash": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  }
  ```

#### `PATCH /admin/releases/{id}`
Mencabut / membatalkan status rilis (kill switch per versi).
- **Request Body**:
  ```json
  {
    "revoked": true
  }
  ```

---

### 5.6. Validation Logs API (`/admin/logs`)

#### `GET /admin/logs`
Mengambil catatan riwayat seluruh percobaan validasi yang masuk dari terminal MT4 klien.

- **Query Parameters**:
  - `account` (string, opsional): Filter nomor akun tertentu.
  - `result` (string, opsional): Filter hasil (`valid`, `rejected`, `expired`).
  - `page` (integer, default: 1): Halaman data.
  - `size` (integer, default: 20): Jumlah baris per halaman.

#### Response: 200 OK
```json
{
  "items": [
    {
      "id": 42,
      "timestamp": "2026-09-21T18:15:30Z",
      "account_number": "12345678",
      "broker_server": "ValburyAsia-Live",
      "client_ip": "103.14.22.5",
      "ea_version": "3.50",
      "result": "valid",
      "rejection_reason": null
    }
  ],
  "total": 42,
  "page": 1,
  "size": 20
}
```

---

## 6. Contoh Pemanggilan Validasi via cURL (Manual Testing)

Untuk menguji validasi lisensi secara manual dari terminal Linux / Bash:

```bash
ACCOUNT="12345678"
TIMESTAMP=$(date +%s)
NONCE=$(openssl rand -hex 8)
SERVER="ValburyAsia-Live"
COMPANY="Valbury Asia Futures"
VERSION="3.50"
KEY="sk_live_ContohKunciRahasiaKlien123"

# 1. Susun string pesan kanonikal
MESSAGE="${ACCOUNT}|${TIMESTAMP}|${NONCE}|${SERVER}|${COMPANY}|${VERSION}"

# 2. Hitung HMAC-SHA256
SIGNATURE=$(echo -n "$MESSAGE" | openssl dgst -sha256 -hmac "$KEY" | sed 's/^.* //')

# 3. Eksekusi Request POST
curl -s -X POST http://localhost/v1/license/validate \
  -H "Content-Type: application/json" \
  -d "{
    \"account\": \"$ACCOUNT\",
    \"timestamp\": $TIMESTAMP,
    \"nonce\": \"$NONCE\",
    \"server\": \"$SERVER\",
    \"company\": \"$COMPANY\",
    \"ea_version\": \"$VERSION\",
    \"signature\": \"$SIGNATURE\"
  }" | jq .
```
