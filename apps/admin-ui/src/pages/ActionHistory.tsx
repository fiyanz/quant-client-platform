import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../api/client';
import { formatWIB } from '../utils/date';

interface ActionItem {
  id: number;
  item_type: string;
  item_key: string;
  severity: 'critical' | 'warning' | 'info';
  title: string;
  detail: Record<string, unknown>;
  status: 'open' | 'acknowledged' | 'resolved';
  occurrence_count: number;
  first_seen_at: string | null;
  last_seen_at: string | null;
  acknowledged_at: string | null;
  acknowledged_by: number | null;
  resolved_at: string | null;
  resolved_by: number | null;
}

interface ListResponse {
  counts: { open: number; acknowledged: number; resolved: number };
  items: ActionItem[];
}

type Filter = 'open' | 'acknowledged' | 'resolved' | 'all';

const SEVERITY_STYLE: Record<ActionItem['severity'], string> = {
  critical: 'bg-red-600 text-white',
  warning: 'bg-neutral-200 text-neutral-800',
  info: 'bg-neutral-100 text-neutral-600 border border-neutral-200',
};

const SEVERITY_LABEL: Record<ActionItem['severity'], string> = {
  critical: 'KRITIS',
  warning: 'PERINGATAN',
  info: 'INFO',
};

const STATUS_LABEL: Record<ActionItem['status'], string> = {
  open: 'Perlu Tindakan',
  acknowledged: 'Sedang Ditangani',
  resolved: 'Selesai',
};

const TYPE_LABEL: Record<string, string> = {
  license_expiring: 'Lisensi hampir habis',
  license_expired: 'Lisensi kedaluwarsa',
  multi_ip: 'Multi-IP',
  ea_outdated: 'EA versi lama',
  unregistered_account: 'Akun tak terdaftar',
};

const FILTERS: { value: Filter; label: string; hint?: string }[] = [
  { value: 'open', label: 'Perlu Tindakan' },
  { value: 'acknowledged', label: 'Sedang Ditangani' },
  { value: 'resolved', label: 'Selesai', hint: 'Hanya 7 hari terakhir' },
  { value: 'all', label: 'Semua' },
];

function describeItem(item: ActionItem): string {
  const d = item.detail;
  const str = (k: string) => (typeof d[k] === 'string' ? (d[k] as string) : '');
  const num = (k: string) => (typeof d[k] === 'number' ? (d[k] as number) : 0);

  switch (item.item_type) {
    case 'license_expiring':
      return `Berakhir ${num('days_left') === 0 ? 'hari ini' : `dalam ${num('days_left')} hari`} (${formatWIB(str('expires_at'), false)}).`;
    case 'license_expired':
      return `Kedaluwarsa ${num('days_expired')} hari lalu. Klien berhenti bisa trading.`;
    case 'multi_ip':
      return `Terdaftar dari ${num('ip_count')} IP: ${(d.unique_ips as string[])?.join(', ') ?? '-'}.`;
    case 'ea_outdated':
      return `EA v${str('ea_version')} di ${str('broker_server')} ditolak ${num('attempts')}x karena di bawah versi minimum.`;
    case 'unregistered_account':
      return `Mencoba validasi ${num('attempts')}x dari IP ${str('last_ip')}. Calon klien baru atau pemakaian tanpa izin.`;
    default:
      return item.item_key;
  }
}

function itemLink(item: ActionItem): { to: string; label: string } | null {
  const number = typeof item.detail.account_number === 'string' ? item.detail.account_number : '';
  switch (item.item_type) {
    case 'license_expiring':
      return { to: '/licenses', label: 'Perpanjang Lisensi →' };
    case 'license_expired':
      return { to: '/licenses', label: 'Buka Lisensi →' };
    case 'multi_ip':
      return { to: `/logs?account=${number}`, label: 'Investigasi Log →' };
    case 'ea_outdated':
      return { to: '/releases', label: 'Cek Rilis Minimum →' };
    case 'unregistered_account':
      return { to: '/accounts', label: 'Kelola Akun →' };
    default:
      return null;
  }
}

/**
 * Read-only archive of action items.
 *
 * The dashboard deliberately shows only what still needs a decision, so finished
 * items would otherwise pile up there. They live here instead. Rows are never
 * deleted server-side, so "Selesai" is a rolling 7-day window while "Semua" is
 * the full history.
 *
 * There are no action buttons on purpose. A resolved item re-opens by itself as
 * soon as its condition returns (see action_items.sync), so a manual "reopen"
 * would only be undone by the very next poll.
 */
export function ActionHistory() {
  const [items, setItems] = useState<ActionItem[]>([]);
  const [counts, setCounts] = useState({ open: 0, acknowledged: 0, resolved: 0 });
  const [filter, setFilter] = useState<Filter>('all');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetchItems = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.get<ListResponse>(`/admin/action-items?status=${filter}`);
      setItems(res?.items ?? []);
      if (res?.counts) setCounts(res.counts);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Gagal memuat riwayat tindakan.');
    } finally {
      setLoading(false);
    }
  }, [filter]);

  useEffect(() => {
    fetchItems();
  }, [fetchItems]);

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 pb-5 border-b border-neutral-200">
        <div>
          <div className="flex items-center gap-3">
            <h1 className="text-xl font-bold tracking-tight text-neutral-900 font-sans">
              Riwayat Tindakan
            </h1>
            <span className="px-2 py-0.5 text-xs font-mono font-medium rounded-full bg-neutral-100 text-neutral-600 border border-neutral-200">
              {items.length} item
            </span>
          </div>
          <p className="text-sm text-neutral-500 mt-1">
            Arsip item yang pernah muncul di panel "Perlu Tindakan", beserta siapa yang
            menanganinya. Baris tidak pernah dihapus, jadi ini jejak audit yang lengkap.
          </p>
        </div>
        <button
          onClick={fetchItems}
          className="px-3 py-1.5 border border-neutral-300 hover:border-neutral-900 rounded-lg text-xs font-medium text-neutral-700 hover:text-neutral-900 transition-colors bg-white shrink-0"
        >
          Refresh
        </button>
      </div>

      <div className="flex flex-wrap items-center gap-2">
        {FILTERS.map((f) => {
          const badge =
            f.value === 'open'
              ? counts.open
              : f.value === 'acknowledged'
                ? counts.acknowledged
                : f.value === 'resolved'
                  ? counts.resolved
                  : null;
          const active = filter === f.value;
          return (
            <button
              key={f.value}
              onClick={() => setFilter(f.value)}
              title={f.hint}
              className={`px-3 py-1.5 rounded-lg text-xs font-medium transition-colors ${
                active
                  ? 'bg-neutral-900 text-white'
                  : 'bg-white border border-neutral-300 text-neutral-700 hover:border-neutral-900'
              }`}
            >
              {f.label}
              {badge !== null && badge > 0 && <span className="ml-1.5 font-mono">{badge}</span>}
            </button>
          );
        })}
        {filter === 'resolved' && (
          <span className="text-[11px] font-mono text-neutral-400">
            hanya 7 hari terakhir · pilih "Semua" untuk riwayat penuh
          </span>
        )}
      </div>

      {error && (
        <div className="p-3 border border-red-300 bg-red-50 rounded-lg text-xs text-red-800">
          {error}
        </div>
      )}

      <div className="bg-white border border-neutral-200 rounded-xl p-5">
        {loading ? (
          <p className="text-xs font-mono text-neutral-400">Memuat…</p>
        ) : items.length === 0 ? (
          <p className="p-6 border border-neutral-100 rounded-lg bg-neutral-50/50 text-center text-xs text-neutral-500 font-mono">
            Tidak ada item pada filter ini.
          </p>
        ) : (
          <div className="space-y-2">
            {items.map((item) => {
              const link = itemLink(item);
              return (
                <div
                  key={item.id}
                  className="flex flex-wrap items-center justify-between gap-3 text-xs rounded-lg border p-3.5 border-neutral-200 bg-neutral-50"
                >
                  <div className="space-y-0.5 min-w-0">
                    <div className="flex items-center gap-2 flex-wrap">
                      <span
                        className={`px-1.5 py-0.5 font-mono text-[10px] rounded ${SEVERITY_STYLE[item.severity]}`}
                      >
                        {SEVERITY_LABEL[item.severity]}
                      </span>
                      <strong className="text-neutral-900">{item.title}</strong>
                      <span className="px-1.5 py-0.5 font-mono text-[10px] rounded bg-neutral-100 text-neutral-600 border border-neutral-200">
                        {TYPE_LABEL[item.item_type] ?? item.item_type}
                      </span>
                      <span className="px-1.5 py-0.5 font-mono text-[10px] rounded bg-neutral-200 text-neutral-700">
                        {STATUS_LABEL[item.status]}
                      </span>
                    </div>
                    <p className="text-neutral-600">{describeItem(item)}</p>
                    <p className="text-[11px] text-neutral-500 font-mono">
                      Pertama {item.first_seen_at ? formatWIB(item.first_seen_at, false) : '-'}
                      {item.last_seen_at
                        ? ` · terakhir ${formatWIB(item.last_seen_at, false)}`
                        : ''}
                      {item.resolved_at
                        ? ` · selesai ${formatWIB(item.resolved_at, false)}${
                            item.resolved_by ? ` oleh #${item.resolved_by}` : ' (otomatis)'
                          }`
                        : ''}
                      {item.acknowledged_at && !item.resolved_at
                        ? ` · diakui ${formatWIB(item.acknowledged_at, false)}`
                        : ''}
                    </p>
                  </div>
                  {link && (
                    <Link
                      to={link.to}
                      className="px-2.5 py-1.5 bg-white border border-neutral-300 hover:border-neutral-900 text-neutral-800 font-medium rounded-lg transition-colors"
                    >
                      {link.label}
                    </Link>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}

