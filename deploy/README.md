# Deployment ke VPS

Stack produksi berjalan di satu VPS Docker Compose, dengan image yang di-build
CI dan ditarik dari Docker Hub. Cloudflare Tunnel milik Gateway Pusat membuka
HTTP/HTTPS ke stack ini, jadi **tidak ada port yang dipublish ke publik**.

## Arsitektur

```mermaid
flowchart LR
  subgraph klien["Klien — Windows atau VPS"]
    EA["Expert Advisor<br/>LT_v3_2_H1.mq5"]
  end

  subgraph internet["Internet"]
    CF["Cloudflare Tunnel<br/>TLS dihentikan di sini"]
  end

  subgraph vps["VPS — Docker Compose"]
    subgraph cfnet["cloudflare_net (external, bersama Gateway Pusat)"]
      GW["Nginx Gateway<br/>rate limit 30r/m"]
    end

    subgraph internal["ea_internal (tidak terjangkau dari luar)"]
      subgraph api["Container api — dua proses"]
        API["FastAPI License API :8000<br/>/v1/license/validate · /admin/*"]
        COP["Copier Service :8001<br/>/v1/copier/*"]
      end
      UI["React Admin Dashboard"]
      DB[("PostgreSQL 17")]
    end
  end

  EA -->|"POST bertanda tangan<br/>header X-Signature"| CF
  CF -->|"HTTP via tunnel"| GW
  GW -->|"/v1/"| API
  GW -->|"/v1/copier/*"| COP
  GW --> UI
  API --> DB
  COP --> DB
```

> **Tidak ada `ports:` di stack produksi.** `db` dan `api` hanya ada di
> `ea_internal`; satu-satunya jalan masuk dari luar adalah `gateway`, dan itu
> lewat tunnel. Tunnel dimiliki Gateway Pusat, jadi tidak ada
> `CLOUDFLARE_TUNNEL_TOKEN` di `.env.production` — kedua stack hanya berbagi
> network `cloudflare_net`.

## Preflight di VPS (sekali saja)

```bash
# Network bersama untuk Cloudflare Tunnel. Kalau stack lain di VPS ini sudah
# memakainya, SKIP langkah ini — hanya perlu sekali untuk seluruh host:
#   docker network create cloudflare_net
docker network inspect cloudflare_net >/dev/null && echo "sudah ada, ok"

# Login Docker Hub bila image-nya private.
docker login -u <DOCKERHUB_USERNAME> -p
```

## Menghubungkan Cloudflare Tunnel

`cloudflare_tunnel` adalah milik Gateway Pusat, bukan stack ini, jadi **tidak
perlu token di `.env.production`**. Yang perlu dilakukan hanya memastikan
`cloudflared` bisa menjangkau nginx kita lewat `cloudflare_net`.

```bash
# 1. Cek cloudflared ada di network itu. Output harus memuat cloudflare_net.
docker inspect cloudflare_tunnel \
  --format '{{range $k,$v := .NetworkSettings.Networks}}{{$k}} {{end}}'

# 2. Pastikan gateway kita terdaftar di network yang sama
docker network inspect cloudflare_net \
  --format '{{range .Containers}}{{.Name}} {{end}}'
```

Hostname yang ditunjuk di dashboard Cloudflare (Zero Trust → Networks →
Tunnels → tunnel Anda → Public Hostname):

| Field | Isi |
|---|---|
| Subdomain / Domain | domain lisensi Anda, mis. `license.domain-kamu.com` |
| Type | `HTTP` |
| URL | `ea-license-gateway:80` |

`ea-license-gateway` adalah `container_name`, dan `cloudflared` me-*resolve*
hostname lewat DNS internal Docker, bukan lewat `/etc/hosts`. Karena itu nama
container harus persis — bukan `gateway` saja, dan bukan `localhost`.

Kalau tunnel dijalankan dengan `--network host`, `ea-license-gateway:80` tidak
akan resolve. Dalam kasus itu pakai `http://127.0.0.1:<port>` dan publish
`gateway` ke `127.0.0.1` saja:

```yaml
    ports:
      - "127.0.0.1:8081:80"
```

Verifikasi dari dalam VPS sebelum menyentuh dashboard:

```bash
docker compose -f docker-compose.prod.yml --env-file .env.production \
  exec gateway wget -qO- http://127.0.0.1/health
```

Kalau itu menjawab `{"status":"ok"}`, nginx sudah melayani dan yang tersisa
hanya registrasi hostname di Cloudflare.

## Alias (sangat disarankan)

`docker compose` hanya membaca `.env` sebagai default, tidak pernah
`.env.production`. Karena itu setiap perintah butuh `--env-file`, dan tanpa itu
guard `:?` berhenti dengan pesan password kosong yang terlihat seperti stack
rusak — bukan seperti flag yang lupa.

Jalankan sekali, dari dalam folder `deploy/`:

```bash
cat > ~/.local/bin/dcprod <<'EOF'
#!/usr/bin/env bash
exec docker compose \
  -f docker-compose.prod.yml \
  --env-file .env.production \
  "$@"
EOF
chmod +x ~/.local/bin/dcprod
```

Dipakai sebagai `dcprod up -d` atau `dcprod logs db`.

Dipakai **skrip di `~/.local/bin`, bukan alias di `~/.bashrc`**, karena alias
ikut hilang bersama sesi: shell baru mulai dari nol, dan `~/.bashrc` tidak
dibaca sama sekali oleh zsh, yang merupakan default macOS dan banyak VPS. Skrip
di `PATH` bertahan di keduanya, dan juga jalan dari non-interaktif seperti
cron. Pastikan `~/.local/bin` ada di `PATH`:

```bash
grep -q 'local/bin' ~/.zshrc || echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.zshrc
```

Kalau `docker compose` menolak, periksa lagi nama file env-nya: `ls -la
.env.production` harus menunjuk file yang benar, bukan symlink ke `.env`.

## Deploy pertama

Image ditarik dari Docker Hub, bukan dibangun di server. Yang disalin ke VPS
hanya file konfigurasi yang tidak pernah masuk image: compose, template env, dan
nginx. Kalau Anda membuat repository `deploy/` di GitHub, `git clone` jauh lebih
ringkas daripada menyalin file per file.

```bash
# 1. Ambil konfigurasi deploy ke VPS (bukan image-nya)
scp -r deploy/ user@vps:~/ea-platform/

# 2. Siapkan env produksi di VPS
cd ~/ea-platform/deploy
cp .env.production.example .env.production

# -hex, not -base64: the password goes into a postgresql:// URL, and base64
# emits / and + often enough to break it.
openssl rand -hex 24      # -> DB_PASSWORD
openssl rand -hex 32      # -> ADMIN_SECRET_KEY
openssl rand -hex 32      # -> COPIER_MASTER_KEY (hanya wajib bila memakai copy trade)

# 3. Naikkan stack
docker compose -f docker-compose.prod.yml --env-file .env.production up -d

# 4. Buat admin pertama (sekali saja, tidak ada signup publik)
docker compose -f docker-compose.prod.yml exec api python scripts/seed_admin.py
```

Migrasi database berjalan otomatis dari `docker/entrypoint.sh`; tidak ada
langkah manual.

**`COPIER_MASTER_KEY` wajib diisi.** Compose menolak start tanpa itu (`:?`), jadi
stack tidak akan naik kalau Anda membiarkannya kosong. Nilai ini harus sama
persis dengan input `InpMasterKey` pada EA master -- kalau berbeda, master
mendapat 401 dan tidak ada sinyal yang pernah terkirim.

## Image

Dua image ditarik dari Docker Hub, keduanya dibangun CI dari branch `main`:

| Image | Isi |
|---|---|
| `fiyanz/ea-license-api` | FastAPI + migrasi Alembic + `scripts/seed_admin.py` |
| `fiyanz/ea-admin-ui` | React dashboard, sudah di-build jadi aset statis |

Namespace diambil dari `DOCKERHUB_USERNAME` di CI, jadi tidak perlu ditulis mati
di workflow. Di `docker-compose.prod.yml` penamaannya hardcoded — kalau Anda
pindah akun Docker Hub, dua tempat itu harus diubah bersamaan.

Tag tersedia bisa dilihat di
[fiyanz/ea-license-api](https://hub.docker.com/r/fiyanz/ea-license-api/tags) dan
[fiyanz/ea-admin-ui](https://hub.docker.com/r/fiyanz/ea-admin-ui/tags).

## Copy trade

Kanal sinyal lewat endpoint sendiri, bukan ntfy.sh publik. Dua proses berjalan
dalam satu container: API di port 8000, copier di port 8001. Nginx memisahkan
mereka berdasarkan path, jadi **tidak ada hostname baru di Cloudflare** dan
whitelist di MT4 tetap satu URL.

### Verifikasi setelah deploy

```bash
# Dua proses harus muncul di log
docker logs ea-license-api 2>&1 | grep -c uvicorn     # harus 2

# Masing-masing port menjawab health check sendiri
docker exec ea-license-api python -c "import urllib.request;print(urllib.request.urlopen('http://127.0.0.1:8001/health').read().decode())"
#   -> {"status":"ok","service":"copier"}

# Routing: /v1/copier/ harus ke copier, /v1/ ke API
curl -s -o /dev/null -w '%{http_code}\n' https://domain-anda/v1/copier/signals?master_account=1&master_server=S
#   -> 401 (dari copier, bukan 404 dari API)
```

Kalau yang muncul **404**, rutenya salah: request-nya jatuh ke `location /v1/`
dan tidak pernah sampai ke copier.

### Setting EA

| EA | Input | Isi |
|---|---|---|
| `LT_Copier_Master.mq5` | `InpApiUrl` | `https://domain-anda` |
| | `InpMasterKey` | sama persis dengan `COPIER_MASTER_KEY` di server |
| | `InpCopyManualTrades` | `true` agar posisi yang Anda buka manual ikut disiarkan |
| `LT_Copier_Slave.mq4` | `InpApiUrl` | `https://domain-anda` |
| | `InpLicenseKey` | lisensi klien (`sk_live_...`) |
| | `InpMasterAccount` | nomor akun master; kosong = akun ini sendiri |
| | `InpMasterServer` | server broker master; kosong = server ini |

Slave **wajib** punya lisensi valid: `OnInit` gagal bila tidak, sama seperti EA
utama. Presi ini karena menutup celah lisensi.

### Rate limit

Zona terpisah, dan itu disengaja. Slave polling 1 request/detik; 20 slave =
1200 request/menit, terhadap anggaran 30r/m untuk validasi lisensi. Kalau
sharing zona, lalu lintas copying biasa bisa memblokir validasi lisensi.

| Zona | Batas | Untuk |
|---|---|---|
| `license_limit` | 30r/m | `POST /v1/license/validate` |
| `copier_limit` | 120r/m | `/v1/copier/*` |

20 slave pada 1 request/detik = 1200r/m, jadi zona ini masih di bawah
batasnya. Kalau menambah slave atau memperpendek interval, naikkan dulu zona
`copier_limit` di `docker/nginx/nginx.conf` **dan** salin ke `deploy/nginx/`.

### Sinyal yang basi dilewati

`InpMaxSignalAgeSec` (default 90) membuat slave mengabaikan sinyal yang sudah
terlalu tua. Mengeksekusi entry yang pasarnya sudah berganti lebih berbahaya
daripada tidak mengeksekusinya. Kalau slave sering offline, naikkan nilainya --
konsekuensinya stop bisa tertinggal dari master.

## Update untuk release berikutnya

CI mem-push image baru setiap kali ada commit ke `main`. Tidak ada build di
server, jadi yang berubah di VPS hanya tag-nya. Lihat tag yang tersedia di
[fiyanz/ea-license-api](https://hub.docker.com/r/fiyanz/ea-license-api/tags),
lalu di VPS:

```bash
cd ~/ea-platform/deploy
docker compose -f docker-compose.prod.yml --env-file .env.production pull
docker compose -f docker-compose.prod.yml --env-file .env.production up -d
```

`pull` sebelum `up` itu wajib. Compose hanya menarik ulang bila tag yang
dirujuk berubah, jadi-tag `latest` yang sudah ada di cache tidak akan diganti
tanpa `pull`.

## Rollback

Setiap build punya tag commit SHA. Untuk kembali ke versi yang diketahui benar,
set `TAG` di `.env.production`:

```bash
TAG=83be4aa    # ganti ke SHA yang dikehendaki
docker compose -f docker-compose.prod.yml --env-file .env.production pull
docker compose -f docker-compose.prod.yml --env-file .env.production up -d
```

`TAG=latest` mengikuti push terbaru. Menostonya ke SHA membuat Anda tidak
terpengaruh release berikutnya.

## Verifikasi

```bash
# Health API lewat gateway (port 80 tidak dipublish, jadi dari dalam VPS)
docker compose -f docker-compose.prod.yml exec gateway \
  wget -qO- http://127.0.0.1/health

# Log
docker compose -f docker-compose.prod.yml logs -f api
```

## Menghubungkan EA

Di inputs EA (`MQL5/Experts` → `LT_v3_2_H1.mq5`):

- `InpApiUrl` → `https://domain-anda` (URL yang servicing Cloudflare)
- `InpLicenseKey` → key dari dashboard admin, format `sk_live_...`

URL tersebut **harus di-whitelist** di MT5: Tools → Options → Expert Advisors →
*Allow WebRequest for listed URL*.

## Catatan penting

**`deploy/nginx/nginx.conf` adalah salinan** dari `docker/nginx/nginx.conf`,
supaya folder `deploy/` bisa di-copy ke VPS tanpa sisa repo. Symlink terlihat
lebih bersih tapi menggantung di server, karena `docker/nginx/` tidak ada di
sana dan mount-nya gagal. Job `test` di `api-ci.yml` memeriksa kedua file tetap
identik, jadi drift akan menggagalkan build.

**`nginx.https.conf` tidak dipakai.** TLS sudah dihentikan Cloudflare, jadi
gateway hanya HTTP. File itu tetap ada untuk skenario tanpa tunnel.
