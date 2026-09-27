# License Validation Protocol v2

## Overview

Komunikasi antara EA (MT4) dan License API menggunakan HTTPS POST dengan HMAC-SHA256 signed request dan response. Protokol ini memastikan:
- **Autentikasi**: Hanya EA dengan license key yang sah bisa validasi
- **Anti-replay**: Timestamp + nonce mencegah pengulangan request/response
- **Integritas**: Signature memverifikasi data tidak dimanipulasi

## Terminology

| Istilah | Definisi |
|---------|----------|
| `license_key` | Secret key unik per lisensi, diketahui EA dan server |
| `nonce` | String acak 12+ karakter hex, dipakai sekali |
| `signature` | HMAC-SHA256 hex digest dari message tertentu |
| `grace period` | Waktu toleransi saat API tidak terjangkau |

---

## Request: POST /v1/license/validate

### Headers

| Header | Tipe | Wajib | Deskripsi |
|--------|------|-------|-----------|
| `Content-Type` | string | Ya | `application/json` |
| `X-Signature` | string | Ya | HMAC-SHA256 hex digest dari request message |

### Request Body (JSON)

```json
{
  "account": 12345678,
  "server": "ValburyAsia-Live",
  "company": "Valbury Asia Futures",
  "ea_version": "3.50",
  "build_id": "",
  "timestamp": 1695000000,
  "nonce": "a1b2c3d4e5f6"
}
```

| Field | Tipe | Wajib | Deskripsi |
|-------|------|-------|-----------|
| `account` | integer | Ya | Nomor akun MT4 (`AccountInfoInteger(ACCOUNT_LOGIN)`) |
| `server` | string | Ya | Nama server broker (`AccountInfoString(ACCOUNT_SERVER)`) |
| `company` | string | Ya | Nama perusahaan broker (`AccountCompany()`) |
| `ea_version` | string | Ya | Versi EA saat ini (e.g. "3.50") |
| `terminal_id` | string | Ya | ID hex stabil untuk instalasi ini, diturunkan EA dari data folder + broker server. Wajib sejak v2 |
| `build_id` | string | Tidak | ID build unik (opsional, untuk tracking kebocoran) |
| `timestamp` | integer | Ya | Unix timestamp saat request dibuat (`TimeCurrent()`) |
| `nonce` | string | Ya | Random hex string, minimal 12 karakter |

### Request Signature Computation

```
message = "{account}|{timestamp}|{nonce}|{server}|{company}|{ea_version}|{terminal_id}"
signature = HMAC-SHA256(license_key, message)
```

**Contoh:**
```
message = "12345678|1695000000|a1b2c3d4e5f6|ValburyAsia-Live|Valbury Asia Futures|3.50|9f2b1c8a7d6e5f4a3b2c1d0e9f8a7b6c"
signature = HMAC-SHA256("sk_test_abc123...", message)
```

> **Kenapa `terminal_id` wajib dan harus masuk signature.** Kolom
> `licenses.max_activations` sudah ada sejak lama dan ditampilkan di admin UI
> sebagai "Max Terminals: 1", tapi tidak ada kode yang pernah membacanya — satu
> lisensi bisa dipakai dari terminal tanpa batas. Tanpa `terminal_id` tidak ada
> yang bisa dihitung; kalau field itu **tidak** ditandatangani, siapa pun yang
> memegang license key bisa mengarang nilai baru setiap permintaan dan batasnya
> jadi tidak berdaya. Karena itu EA harus menghash
> `TERMINAL_DATA_PATH + "|" + ACCOUNT_SERVER` dan mengambil 32 karakter hex
> pertama. Nilainya harus **stabil lintas restart**: id yang diacak tiap start
> akan memakai satu slot baru setiap reboot VPS dan mengunci klien dari EA-nya
> sendiri.

> **Catatan migrasi dari v1.** v1 tidak membawa identitas terminal dan tidak
> didukung lagi. Tidak ada EA yang pernah berhasil validasi pada v1, jadi tidak
> ada build yang perlu tetap jalan: request tanpa `terminal_id` dijawab `422`,
> dan signature 6-field dijawab `401 Invalid signature`.

### Validation Rules (Server-Side)

1. **Timestamp**: `abs(server_time - request_timestamp) <= 300` detik. Jika di luar toleransi → `401`.
2. **Nonce**: Minimal 12 karakter. Tidak boleh dipakai ulang dalam 600 detik terakhir. Duplikat → `401`.
3. **Signature**: Hitung ulang HMAC dari message yang sama, bandingkan dengan `X-Signature` header. Tidak cocok → `401`.
4. **Account**: Cari di database berdasarkan `account` + `server`. Tidak ditemukan → `403`.
5. **License**: Cek status lisensi terkait. Expired/revoked → tetap return `200` dengan status yang sesuai.

---

## Response: 200 OK

### Response Body (JSON)

```json
{
  "status": "valid",
  "expires_at": 1798761600,
  "grace_hours": 24,
  "min_version": "3.40",
  "kill_switch": false,
  "nonce": "a1b2c3d4e5f6",
  "server_time": 1695000005,
  "signature": "abcdef1234567890..."
}
```

| Field | Tipe | Deskripsi |
|-------|------|-----------|
| `status` | string | Status lisensi (lihat tabel di bawah) |
| `expires_at` | integer | Unix timestamp (detik) saat lisensi expired |
| `grace_hours` | integer | Jam toleransi jika API unreachable |
| `min_version` | string | Versi minimum EA yang didukung |
| `kill_switch` | boolean | Jika `true`, EA harus berhenti sepenuhnya |
| `nonce` | string | Echo dari nonce di request (untuk verifikasi) |
| `server_time` | integer | Unix timestamp server saat response dibuat |
| `signature` | string | HMAC-SHA256 hex digest dari response message |

### Status Values

| Status | Arti | EA Behavior |
|--------|------|-------------|
| `valid` | Lisensi aktif | Trading normal |
| `expired` | Lisensi sudah habis masa berlaku | Stop new trades |
| `suspended` | Lisensi di-suspend admin | Stop new trades |
| `revoked` | Lisensi dicabut permanen | Stop new trades |
| `version_too_old` | EA harus update | Stop new trades, tampilkan pesan update |
| `not_started` | Lisensi belum mulai berlaku | Stop new trades |
| `activation_limit_reached` | Batas terminal tercapai | Stop new trades, minta operator lepas slot / naikkan batas |

### Response Signature Computation

```
message = "{status}|{expires_at}|{grace_hours}|{nonce}|{server_time}"
signature = HMAC-SHA256(license_key, message)
```

EA **harus** memverifikasi response signature sebelum mempercayai data. Jika signature tidak cocok atau nonce tidak sama dengan yang dikirim, EA harus menganggap response tidak valid.

---

## Error Responses

| HTTP Code | Kondisi | Body |
|-----------|---------|------|
| `401` | Signature invalid / timestamp expired / nonce reuse | `{"detail": "Unauthorized"}` |
| `403` | Account tidak terdaftar | `{"detail": "Account not registered"}` |
| `429` | Rate limit terlampaui | `{"detail": "Too many requests"}` |
| `500` | Server error | `{"detail": "Internal server error"}` |

---

## EA Behavior Matrix

| Kondisi | Buka Posisi Baru | Kelola Posisi Terbuka | Catatan |
|---------|:---:|:---:|---------|
| License `valid` | ✅ | ✅ | Normal |
| License `expired` / `suspended` / `revoked` | ❌ | ✅ | SL/TP/trailing tetap jalan |
| API unreachable, dalam grace period | ✅ | ✅ | Hitung jam sejak validasi sukses terakhir |
| API unreachable, grace period habis | ❌ | ✅ | Stop new trades |
| Kill switch `true` | ❌ | ✅ | Emergency stop global |
| EA version < min_version | ❌ | ✅ | Tampilkan pesan update |
| License key kosong / OnInit gagal | ❌ | ❌ | EA tidak aktif (`INIT_FAILED`) |

---

## Security Notes

1. **Transport**: HTTPS wajib. URL harus di-whitelist di MT4 Options → Expert Advisors → Allow WebRequest.
2. **Key storage**: License key ada di EA sebagai input parameter. Tidak di-hardcode di source.
3. **Nonce cache**: Server menyimpan nonce 10 menit terakhir untuk deteksi replay. Implementasi saat ini memakai store in-process (`app/services/nonce_store.py`) yang dikunci dengan TTL — **hanya sekuat satu worker API**. Sebelum menjalankan multi-worker atau multi-replika, ganti dengan Redis atau tabel khusus agar jendela replay tetap global.
4. **Rate limit**: Max 30 request/menit per IP, max 10/menit per account.
5. **Clock skew**: Toleransi 300 detik karena clock MT4 bisa tidak sinkron.
