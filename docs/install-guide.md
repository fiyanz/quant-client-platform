# Panduan Instalasi EA — Klien

## Prasyarat
- MetaTrader 4 sudah terinstal
- Akun trading aktif di broker yang didukung
- License key dari admin

## Langkah Instalasi

### 1. Buka Akun via Link IB
Buka akun trading melalui link IB (Introducing Broker) yang diberikan oleh admin. Pastikan akun terdaftar di bawah kode IB yang benar.

### 2. Kirim Nomor Akun
Setelah akun aktif, kirim **nomor akun MT4** dan **nama server broker** ke admin untuk verifikasi IB dan penerbitan lisensi.

### 3. Terima License Key
Admin akan mengirimkan license key berformat `sk_live_...`. Simpan key ini dengan aman.

### 4. Copy File EA
1. Buka MetaTrader 4
2. Klik **File → Open Data Folder**
3. Buka folder `MQL4/Experts/`
4. Copy file `.ex4` yang diberikan admin ke folder ini
5. Restart MetaTrader 4

### 5. Whitelist URL API
1. Di MT4, buka **Tools → Options**
2. Tab **Expert Advisors**
3. Centang **Allow WebRequest for listed URL**
4. Klik **Add** dan masukkan URL API yang diberikan admin (misal: `https://license.yourdomain.com`)
5. Klik **OK**

### 6. Pasang EA ke Chart
1. Buka chart **XAUUSD** timeframe **H1**
2. Di panel **Navigator** (Ctrl+N), expand **Expert Advisors**
3. Drag EA ke chart
4. Di tab **Inputs**, isi:
   - **License Key**: paste license key dari admin
   - **API URL**: URL API yang diberikan admin
   - Sesuaikan parameter trading sesuai kebutuhan
5. Tab **Common**: centang **Allow live trading** dan **Allow DLL imports** (jika diminta)
6. Klik **OK**

### 7. Verifikasi
- Lihat tab **Experts** di bagian bawah MT4
- Pesan `License: VALID` berarti EA siap trading
- Pesan error berarti ada masalah — hubungi admin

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
