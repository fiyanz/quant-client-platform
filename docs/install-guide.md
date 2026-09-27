# Panduan Instalasi EA — Klien

## Prasyarat
- MetaTrader 4 **atau** MetaTrader 5 sudah terinstal
- Akun trading aktif di broker yang didukung
- License key dari admin

> **Penting — EA tidak bisa jalan di Strategy Tester.** `WebRequest` dinonaktifkan
> di mode tester pada MT4 maupun MT5, sehingga validasi lisensi selalu gagal.
> Backtest harus dilakukan lewat data historis tanpa EA, atau dengan lisensi
> sementara yang dinonaktifkan khusus untuk pengujian.

## Langkah Instalasi

Pilih platform Anda:

- **MetaTrader 4** → [Bagian A](#bagian-a--metatrader-4)
- **MetaTrader 5** → [Bagian B](#bagian-b--metatrader-5)

### Bagian A — MetaTrader 4

#### A1. Buka Akun di Broker Pilihan Anda
Buka akun trading di **broker mana pun** — tidak ada kewajiban menggunakan link IB. Pastikan akun tersebut aktif dan bisa melakukan trading XAUUSD (atau varian XAUUSDm / XAUUSD.).

#### A2. Kirim Nomor Akun
Setelah akun aktif, kirim **nomor akun** dan **nama server broker persis** ke admin untuk penerbitan lisensi. Keduanya harus sama persis dengan yang ditampilkan MT4/MT5 di tab **Navigator → Account** (bukan kode broker), karena itulah yang divalidasi.

#### A3. Terima License Key
Admin akan mengirimkan license key berformat `sk_live_...`. Simpan key ini dengan aman.

#### A4. Copy File EA
1. Buka MetaTrader 4
2. Klik **File → Open Data Folder**
3. Buka folder `MQL4/Experts/`
4. Copy file `.ex4` yang diberikan admin ke folder ini
5. Restart MetaTrader 4

#### A5. Whitelist URL API
1. Di MT4, buka **Tools → Options**
2. Tab **Expert Advisors**
3. Centang **Allow WebRequest for listed URL**
4. Klik **Add** dan masukkan URL API yang diberikan admin (misal: `https://license.yourdomain.com`)
5. Klik **OK**

#### A6. Pasang EA ke Chart
1. Buka chart **XAUUSD** timeframe **H1**
2. Di panel **Navigator** (Ctrl+N), expand **Expert Advisors**
3. Drag EA ke chart
4. Di tab **Inputs**, isi:
   - **License Key**: paste license key dari admin
   - **API URL**: URL API yang diberikan admin
   - Sesuaikan parameter trading sesuai kebutuhan
5. Tab **Common**: centang **Allow live trading**
6. Klik **OK**

> **Jangan** centang *Allow DLL imports*. EA ini sengaja tidak memakai DLL
> eksternal — seluruh kriptografi memakai `WebRequest` + `CryptEncode` bawaan
> terminal. Mengaktifkannya hanya melemahkan keamanan tanpa manfaat apa pun.

#### A7. Verifikasi
- Tab **Experts** di bagian bawah MT4
- Cari baris `[INFO] License License validation successful.`
- Pesan error berarti ada masalah — lihat tabel [Troubleshooting](#troubleshooting)

### Bagian B — MetaTrader 5

Langkah A1–A3 identik: kirim nomor akun + server, terima `sk_live_...`.
Bedanya hanya pada folder, nama input, dan format build.

#### B0. Buka Akun
Sama seperti MT4: akun di broker pilihan Anda sendiri, tanpa kewajiban link IB.

#### B1. Copy File EA
1. Buka MetaTrader 5
2. Klik **File → Open Data Folder**
3. Buka folder `MQL5/Experts/`
4. Copy file `.ex5` ke folder ini
5. Restart MetaTrader 5

> Di Windows folder data MT5 berada di
> `%APPDATA%\MetaQuotes\Terminal\<hash>\MQL5\Experts\`.
> Nilai `<hash>` berbeda per instalasi — selalu gunakan tombol *Open Data Folder*,
> jangan menebak path-nya.

#### B2. Whitelist URL API
1. Di MT5, buka **Tools → Options**
2. Tab **Expert Advisors**
3. Centang **Allow WebRequest for listed URL**
4. Klik **Add**, masukkan URL API (tanpa trailing slash)
5. Klik **OK**

#### B3. Pasang EA ke Chart
1. Buka chart **XAUUSD** timeframe **H1**
2. **Navigator** (Ctrl+N) → **Expert Advisors** → drag EA ke chart
3. Tab **Inputs** — grup pertama adalah **License**:
   - **InpLicenseKey**: `sk_live_...` dari admin
   - **InpApiUrl**: URL API dari admin
4. Tab **Common**: centang **Allow live trading**
5. Klik **OK**

#### B4. Verifikasi
Tab **Experts**, cari:
- `Liquidity Tracker v3.2 H1 (MT5) Initialized. License OK.`
- `[INFO] License License validation successful.`

Bila muncul `HMAC-SHA256 self-test FAILED`, build tersebut **tidak boleh dipakai**:
 CryptEncode terminal itu tidak cocok dengan implementasi HMAC di server, dan
setiap validasi akan ditolak.

#### B5. Perbedaan Penting MT4 vs MT5

| | MT4 | MT5 |
|---|---|---|
| Versi dilaporkan ke API | `3.20` | `3.20-mt5` |
| Nama file | `LT_v3_2_H1.ex4` | `LT_v3_2_H1.ex5` |
| Input lisensi | `License Key`, `API URL` | `InpLicenseKey`, `InpApiUrl` |
| Model order | order-based | position-based (`CTrade`) |

Satu license key **tetap berlaku** untuk kedua platform, karena yang divalidasi
adalah nomor akun + server broker, bukan terminalnya. Suffix `-mt5` hanya
memisahkan catatan pemakaian di dashboard.

## Troubleshooting

| Masalah | Solusi |
|---------|--------|
| `License validation failed` | Periksa license key dan pastikan URL API sudah di-whitelist |
| `Symbol not supported` | EA hanya untuk XAUUSD. Pasang di chart XAUUSD |
| `No account connected` | Pastikan sudah login ke akun trading |
| `API unreachable` | Periksa koneksi internet dan whitelist URL |

## Catatan Penting

- EA **hanya** bekerja pada simbol **XAUUSD** (atau varian: XAUUSDm, XAUUSD., dll)
- EA memerlukan koneksi internet untuk validasi lisensi
- Jika API tidak terjangkau, EA tetap berjalan selama masa toleransi (grace period)
- **Jangan** bagikan license key ke orang lain
- Lisensi terikat pada nomor akun dan server broker tertentu
