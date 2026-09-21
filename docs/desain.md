# Sistem Desain — Minimalist Neo-Brutalist / Monochrome Wireframe-to-Production

Dokumen ini mendefinisikan spesifikasi sistem desain (*design system*) resmi untuk antarmuka web `ea-platform`. Dokumen ini dibuat agar mudah dipahami, konsisten, dan dapat langsung direplikasi oleh pengembang maupun *coding agent* pada antarmuka lainnya.

---

## 1. Filosofi & Karakter Desain

- **Gaya**: *Minimalist Neo-Brutalist / Wireframe-to-Production*.
- **Prinsip Utama**:
  1. **Disiplin Grid & Spacing**: Setiap elemen berbaris rapi mengikuti kelipatan 4px/8px dan grid 12-kolom.
  2. **Monokrom Ketat**: Tanpa aksen warna-warni primer; kontras dan kedalaman murni diciptakan melalui hierarki hitam pekat, putih bersih, dan gradasi abu-abu netral.
  3. **Border Tegas, Tanpa Shadow**: Desain bersifat *flat* tanpa drop shadow (`shadow-none`). Pemisahan visual mengandalkan border solid 1px hingga 1.5px.
  4. **Radius Terukur**: Sudut membulat medium (~8-12px) memberikan kesan modern, rapi, dan tidak tajam kaku, namun tetap presisi teknikal.
  5. **Full-Screen Edge-to-Edge Viewport**: Seluruh aplikasi memanfaatkan 100% viewport layar (`100vw x 100vh`) dengan fixed full-height sidebar di kiri dan area kerja utama di kanan tanpa bingkai mockup atau margin luar yang memotong lebar layar.

---

## 2. Design Token Specification

### 2.1. Palet Warna (Strict Monochrome)

| Nama Token | Nilai Hex | Tailwind Class | Penggunaan |
|---|---|---|---|
| `bg-canvas` | `#f8f8f8` | `bg-[#f8f8f8]` | Latar belakang canvas area kerja utama (workspace) |
| `bg-surface` | `#ffffff` | `bg-white` | Latar belakang kartu (*card*), sidebar, topbar, dan modal |
| `bg-subtle` | `#fafafa` | `bg-neutral-50` | Latar belakang stat box, header tabel, dan dropdown |
| `bg-hover` | `#f0f0f0` | `hover:bg-neutral-100` | State hover untuk baris tabel dan tombol sekunder |
| `text-primary` | `#171717` | `text-neutral-900` | Teks utama, judul, angka statistik tebal, ikon |
| `text-secondary` | `#737373` | `text-neutral-500` | Teks keterangan, subjudul, label statistik kecil |
| `text-muted` | `#a3a3a3` | `text-neutral-400` | Placeholder input, ikon non-aktif, border halus |
| `border-heavy` | `#171717` | `border-neutral-900` | Border primer 1.5px: tombol primer, input fokus, hero |
| `border-default` | `#e5e5e5` | `border-neutral-200` | Border standar 1px: card, tabel divider, stat box |
| `border-subtle` | `#f0f0f0` | `border-neutral-100` | Garis pemisah internal baris tabel |

### 2.2. Ukuran Sudut Membulat (Border Radius)

| Token | Ukuran | Tailwind Class | Penggunaan |
|---|---|---|---|
| `radius-sm` | `6px` | `rounded-md` | Stat box internal, tombol kecil, input field |
| `radius-md` | `8px` | `rounded-lg` | Tombol standar, dropdown menu, icon container |
| `radius-lg` | `12px` | `rounded-xl` | Kartu konten standar (*standard cards*), modal |
| `radius-xl` | `16px` | `rounded-2xl` | Kontainer dialog besar & panel kartu khusus |
| `radius-full` | `9999px` | `rounded-full` | Status pill badges, avatar, indikator dot |

### 2.3. Tipografi (Single Sans-serif: Inter)

- **Font Family**: `"Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif`
- **Hierarki Teks**:
  - `Display / Page Title`: `text-2xl font-bold tracking-tight text-neutral-900`
  - `Card Title`: `text-base font-bold text-neutral-900`
  - `Stat Number`: `text-3xl font-bold tracking-tight text-neutral-900`
  - `Stat Label`: `text-xs font-medium uppercase tracking-wider text-neutral-500`
  - `Body / Cell Text`: `text-sm text-neutral-800`
  - `Caption / Muted`: `text-xs text-neutral-500`

---

## 3. Aturan Layout & Grid 12-Kolom (Full Screen)

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│ BROWSER VIEWPORT (100vw x 100vh)                                                       │
├─────────────┬──────────────────────────────────────────────────────────────────────────┤
│             │ TOPBAR (h-14, border-b): Breadcrumbs                  [● LIVE GATEWAY :80│
│             ├──────────────────────────────────────────────────────────────────────────┤
│             │ WORKSPACE SCROLLABLE (flex-1, p-6..8, max-w-[1720px] mx-auto):           │
│             │                                                                          │
│             │ Row 1: Hero Section (12-Col Grid)                                        │
│             │ ┌───────────────────────────────┐ ┌────────────────────────────────────┐ │
│             │ │ Hero Card (8 Cols / ~67%)     │ │ Side Card (4 Cols)                 │ │
│  SIDEBAR    │ │ ┌─────┐ ┌─────┐ ┌─────┐ ┌───┐ │ │ - Server: 5433                     │ │
│  Fixed (L)  │ │ │ 12  │ │  8  │ │ 247 │ │ 0 │ │ │ - API: v0.1.0                      │ │
│  h-screen   │ │ └─────┘ └─────┘ └─────┘ └───┘ │ │ - Rate: 30r/m                      │ │
│  w-64       │ │ [Button Filled] [Button Outln]│ │ [Status Badges]                    │ │
│  border-r   │ └───────────────────────────────┘ └────────────────────────────────────┘ │
│             ├──────────────────────────────────────────────────────────────────────────┤
│             │ Project / EA Cards (3-Col Grid):                         │
│             │ ┌───────────────┐ ┌───────────────┐ ┌──────────────────┐ │
│             │ │ EA Card 1     │ │ EA Card 2     │ │ EA Card 3        │ │
│             │ └───────────────┘ └───────────────┘ └──────────────────┘ │
│             ├──────────────────────────────────────────────────────────┤
│             │ Bottom Section (2-Col Grid):                             │
│             │ ┌───────────────────────────────┐ ┌────────────────────┐ │
│             │ │ Recent Validations Table (6)  │ │ License Status (6) │ │
│             │ └───────────────────────────────┘ └────────────────────┘ │
└─────────────┴──────────────────────────────────────────────────────────┘
```

---

## 4. Komponen Spesifik (Mini Design System)

### 4.1. Stat Box
Format selalu berupa **angka besar tebal di atas, label kecil di bawah**:
```html
<div class="p-4 border border-neutral-200 rounded-lg bg-neutral-50/70 flex flex-col justify-between">
  <span class="text-3xl font-bold tracking-tight text-neutral-900">12</span>
  <span class="text-xs font-medium uppercase tracking-wider text-neutral-500 mt-1">Active Licenses</span>
</div>
```

### 4.2. Badge / Pill Tag
Badge bergaris tepi tipis dengan sudut `rounded-full`:
```html
<!-- Default Neutral Badge -->
<span class="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium border border-neutral-300 text-neutral-700 bg-white">
  XAUUSD
</span>

<!-- Active / Highlight Badge -->
<span class="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium border border-neutral-900 text-white bg-neutral-900">
  Valid
</span>

<!-- Outline Alert Badge -->
<span class="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium border border-neutral-400 text-neutral-600 bg-neutral-50">
  Suspended
</span>
```

### 4.3. Button Pair Pattern
Pola tombol berpasangan (1 filled hitam + 1 outline) yang konsisten di tiap aksi utama:
```html
<div class="flex items-center gap-3">
  <!-- Primary: Filled Hitam -->
  <button class="px-4 py-2 bg-neutral-900 hover:bg-neutral-800 text-white text-sm font-medium rounded-lg transition-colors">
    + Issue License
  </button>

  <!-- Secondary: Outline -->
  <button class="px-4 py-2 border border-neutral-900 hover:bg-neutral-100 text-neutral-900 text-sm font-medium rounded-lg transition-colors">
    View Documentation →
  </button>
</div>
```

### 4.4. List Row dengan Icon
Pola daftar baris dengan kotak ikon kecil outline di sebelah kiri:
```html
<div class="flex items-center justify-between p-3 border border-neutral-200 rounded-lg bg-white hover:bg-neutral-50 transition-colors">
  <div class="flex items-center gap-3">
    <div class="w-8 h-8 rounded-md border border-neutral-200 bg-neutral-50 flex items-center justify-center text-neutral-700">
      <!-- Minimal Line Icon SVG (16x16) -->
      <svg class="w-4 h-4" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
        <path d="M12 2v20M17 5H9.5a3.5 3.5 0 000 7h5a3.5 3.5 0 010 7H6" />
      </svg>
    </div>
    <div>
      <p class="text-sm font-semibold text-neutral-900">Valbury Asia Futures</p>
      <p class="text-xs text-neutral-500">Account #12345678</p>
    </div>
  </div>
  <span class="text-xs font-mono font-medium text-neutral-600">Active</span>
</div>
```

### 4.5. Card Header Pattern
Header kartu yang selalu konsisten dengan judul tebal di kiri dan link aksi di kanan:
```html
<div class="flex items-center justify-between pb-4 mb-4 border-b border-neutral-100">
  <h3 class="text-base font-bold text-neutral-900">Recent Validations</h3>
  <a href="/logs" class="text-xs font-semibold text-neutral-600 hover:text-neutral-900 flex items-center gap-1 transition-colors">
    View all <span>→</span>
  </a>
</div>
```

### 4.6. Custom Dropdown & Select Component
Pola dropdown kustom monokromatis menggantikan anak panah dan popover bawaan browser:
- **Trigger Button**:
  - Border: `border border-neutral-300 rounded-lg bg-white` dengan hover `border-neutral-400` dan state aktif/open `border-neutral-900 ring-1 ring-neutral-900`.
  - Minimalist Chevron SVG: Garis geometris 2px yang berputar 180° secara halus saat dibuka (`rotate-180 transition-transform duration-200`).
  - Mendukung prefix icon dan badge tag di sebelah teks label.
- **Floating Menu (Popover)**:
  - Kotak flat murni: `bg-white border border-neutral-900 rounded-lg shadow-none overflow-hidden z-50`.
  - Max-height `max-h-56` dengan smooth scroll.
  - Search Header: Input pencarian cepat di bagian atas menu dropdown beropsi banyak (`searchable={true}`) dengan ikon pencarian minimalis.
  - Item opsi: `px-3 py-2 text-xs flex items-center justify-between cursor-pointer hover:bg-neutral-50`.
  - Item aktif/terpilih: `bg-neutral-100 text-neutral-900 font-semibold` dengan ikon centang presisi `✓`.
  - Dua varian ukuran: `size="sm"` (toolbar filter) dan `size="md"` (form modal input).
  - Aksesibilitas: Click-outside auto-close, tombol `Escape`, dan navigasi keyboard `ArrowUp`/`ArrowDown`/`Enter`.

---

## 5. Ringkasan Implementasi untuk Komponen Lain

| Elemen UI | Spesifikasi Styling |
|---|---|
| **App Shell Frame** | `m-3 md:m-5 border border-neutral-300 rounded-2xl bg-white overflow-hidden shadow-none flex flex-col` |
| **Topbar Mock Window** | `h-9 bg-neutral-100/80 border-b border-neutral-200 flex items-center px-4 gap-2 text-xs font-mono text-neutral-500` |
| **Card Standard** | `bg-white border border-neutral-200 rounded-xl p-5 md:p-6 shadow-none` |
| **Table Head** | `bg-neutral-50 text-neutral-500 text-xs font-semibold uppercase tracking-wider border-b border-neutral-200 px-4 py-3` |
| **Table Row** | `border-b border-neutral-100 hover:bg-neutral-50/70 transition-colors px-4 py-3 text-sm text-neutral-800` |
| **Modal Container** | `bg-white border border-neutral-900 rounded-xl p-6 max-w-lg w-full shadow-none` |
| **Input Field** | `border border-neutral-300 rounded-lg px-3.5 py-2 text-sm text-neutral-900 bg-white focus:border-neutral-900 focus:outline-none` |
| **Custom Select / Dropdown** | Trigger: `border border-neutral-300 rounded-lg px-3 py-1.5..2 text-xs..sm bg-white focus:border-neutral-900`. Menu: `border border-neutral-900 rounded-lg bg-white shadow-none z-50`. Chevron rotasi 180°. |

