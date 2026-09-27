import { useState } from 'react';
import { Link } from 'react-router-dom';
import { api, ApiError } from '../api/client';
import { formatWIB } from '../utils/date';
import { Select } from '../components/Select';
import { useApiResource } from '../hooks/useApiResource';

/** Turn any thrown value into a message safe to show an operator. */
function errorText(err: unknown, fallback: string): string {
  return err instanceof ApiError ? err.message : fallback;
}

interface ReleaseSummary {
  id: number;
  version: string;
  min_supported: string;
  sha256_hash: string;
  revoked: boolean;
  created_at: string | null;
  active_licenses_count: number;
}

interface ReleasesSummary {
  total_releases: number;
  releases: ReleaseSummary[];
}

interface TrendResponse {
  range: string;
  points: TrendPoint[];
}

interface AccountSummary {
  id: number;
  account_number: string;
  broker_server: string;
  account_type: string;
  client_id: number;
}

interface DashboardBundle {
  systemStatus: SystemStatus;
  actionNeeded: ActionNeeded;
  stats: StatsData;
  trendPoints: TrendPoint[];
  releasesSummary: ReleaseSummary[];
  totalReleases: number;
}

interface SystemStatus {
  api: { status: string; version: string; framework: string };
  database: { status: string; engine: string; latency_ms: number };
  last_backup: string;
  kill_switch: boolean;
  server_time_utc: string;
}

/** A tracked action item. All five detection conditions share this shape, which
 *  is why the panel can render them uniformly instead of one block per type. */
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

interface ActionNeeded {
  total_actions: number;
  open_count: number;
  acknowledged_count: number;
  resolved_count: number;
  open: ActionItem[];
  acknowledged: ActionItem[];
  resolved_recently: ActionItem[];
}

interface StatsData {
  active_licenses: number;
  validations_today: number;
  rejected_today: number;
  expiring_7d: number;
  recent_validations: Array<{
    id: number;
    account: string;
    client_name: string | null;
    broker_server: string;
    status: string;
    reason: string | null;
    ea_version: string;
    ip: string;
    time: string;
  }>;
}

interface TrendPoint {
  label: string;
  timestamp: string;
  accepted: number;
  rejected: number;
  total: number;
}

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

/** One human sentence describing the condition, built from the item's detail. */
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

/** Where the operator should go to actually fix this. */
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

interface RowProps {
  item: ActionItem;
  busy: boolean;
  onAction: (itemId: number, action: 'acknowledge' | 'resolve' | 'reopen') => void;
  onOnboard: (account: string, server: string) => void;
  compact?: boolean;
}

function ActionItemRow({ item, busy, onAction, onOnboard, compact }: RowProps) {
  const link = itemLink(item);
  const account = typeof item.detail.account_number === 'string' ? item.detail.account_number : '';
  const server = typeof item.detail.broker_server === 'string' ? item.detail.broker_server : '';

  return (
    <div
      className={`flex flex-wrap items-center justify-between gap-3 text-xs rounded-lg border ${
        compact ? 'p-2.5 border-neutral-100 bg-neutral-50/50' : 'p-3.5 border-neutral-200 bg-neutral-50'
      } ${item.status === 'resolved' ? 'opacity-70' : ''}`}
    >
      <div className="space-y-0.5 min-w-0">
        <div className="flex items-center gap-2 flex-wrap">
          <span
            className={`px-1.5 py-0.5 font-mono text-[10px] rounded ${SEVERITY_STYLE[item.severity]}`}
          >
            {SEVERITY_LABEL[item.severity]}
          </span>
          <strong className="text-neutral-900">{item.title}</strong>
          {item.occurrence_count > 1 && (
            <span
              className="px-1.5 py-0.5 font-mono text-[10px] rounded bg-neutral-200 text-neutral-700"
              title="Berapa kali kondisi ini terdeteksi"
            >
              &times;{item.occurrence_count}
            </span>
          )}
        </div>
        <p className="text-neutral-600">{describeItem(item)}</p>
        <p className="text-[11px] text-neutral-500 font-mono">
          {item.status === 'resolved'
            ? `Selesai ${item.resolved_at ? formatWIB(item.resolved_at, false) : '-'}`
            : `Terakhir dilihat ${item.last_seen_at ? formatWIB(item.last_seen_at, false) : '-'}${
                item.status === 'acknowledged' && item.acknowledged_at
                  ? ` · diakui ${formatWIB(item.acknowledged_at, false)}`
                  : ''
              }`}
        </p>
      </div>

      <div className="flex items-center gap-1.5 flex-wrap">
        {item.status === 'open' && (
          <button
            disabled={busy}
            onClick={() => onAction(item.id, 'acknowledge')}
            className="px-2.5 py-1.5 bg-white border border-neutral-300 hover:border-neutral-900 text-neutral-800 font-medium rounded-lg transition-colors disabled:opacity-50"
          >
            Sudah Dicek
          </button>
        )}
        {item.status !== 'resolved' && (
          <button
            disabled={busy}
            onClick={() => onAction(item.id, 'resolve')}
            className="px-2.5 py-1.5 bg-neutral-900 hover:bg-neutral-800 text-white font-medium rounded-lg transition-colors disabled:opacity-50"
          >
            Tandai Selesai
          </button>
        )}
        {item.status === 'resolved' && (
          <button
            disabled={busy}
            onClick={() => onAction(item.id, 'reopen')}
            className="px-2.5 py-1.5 bg-white border border-neutral-300 hover:border-neutral-900 text-neutral-800 font-medium rounded-lg transition-colors disabled:opacity-50"
          >
            Buka Lagi
          </button>
        )}
        {item.item_type === 'unregistered_account' && item.status !== 'resolved' && (
          <button
            disabled={busy}
            onClick={() => onOnboard(account, server)}
            className="px-2.5 py-1.5 bg-white border border-neutral-300 hover:border-neutral-900 text-neutral-800 font-medium rounded-lg transition-colors disabled:opacity-50"
          >
            + Onboard Klien
          </button>
        )}
        {link && item.status !== 'resolved' && (
          <Link
            to={link.to}
            className="px-2.5 py-1.5 bg-white border border-neutral-300 hover:border-neutral-900 text-neutral-800 font-medium rounded-lg transition-colors"
          >
            {link.label}
          </Link>
        )}
      </div>
    </div>
  );
}

function ActionItemGroup({
  title,
  count,
  children,
}: {
  title: string;
  count: number;
  children: React.ReactNode;
}) {
  return (
    <div>
      <div className="flex items-center gap-2 mb-2.5">
        <h3 className="text-xs font-bold uppercase tracking-wider text-neutral-500">{title}</h3>
        <span className="px-1.5 py-0.5 rounded-full text-[10px] font-mono font-bold bg-neutral-200 text-neutral-700">
          {count}
        </span>
      </div>
      <div className="space-y-2">{children}</div>
    </div>
  );
}

export function Dashboard() {
  const [trendRange, setTrendRange] = useState<'24h' | '7d'>('24h');
  const [onlyRejected, setOnlyRejected] = useState(false);

  // Quick Action Modals
  const [showOnboardModal, setShowOnboardModal] = useState(false);
  const [showIssueModal, setShowIssueModal] = useState(false);

  // Onboard form state
  // Broker is chosen by the client, so this stays empty: pre-filling a name
  // silently nudged operators toward a broker that is no longer privileged.
  const [onboardData, setOnboardData] = useState({
    name: '',
    contact: '',
    account_number: '',
    broker_server: '',
    account_type: 'real',
    issue_license: true,
    duration_type: 'monthly',
    duration_value: 1,
  });

  // Issue License state
  const [issueData, setIssueData] = useState({
    account_id: '',
    duration_type: 'monthly',
    duration_value: 1,
  });

  const [actionSuccessMsg, setActionSuccessMsg] = useState<string | null>(null);
  const [onboardError, setOnboardError] = useState<string | null>(null);
  const [onboardSubmitting, setOnboardSubmitting] = useState(false);
  const [issueError, setIssueError] = useState<string | null>(null);
  const [issueSubmitting, setIssueSubmitting] = useState(false);

  /**
   * The dashboard is five endpoints that always change together, so they are
   * fetched as one unit. The signal is forwarded to every request, which fixes
   * the previous race: changing the range quickly could let an older response
   * land last and overwrite the newer one.
   */
  const dashboard = useApiResource<DashboardBundle>(
    async (signal) => {
      const [statusRes, actionRes, statsRes, trendRes, relRes] = await Promise.all([
        api.get<SystemStatus>('/admin/dashboard/system-status', { signal }),
        api.get<ActionNeeded>('/admin/dashboard/action-needed', { signal }),
        api.get<StatsData>('/admin/dashboard/stats', { signal }),
        api.get<TrendResponse>('/admin/dashboard/trend', { signal, query: { range: trendRange } }),
        api.get<ReleasesSummary>('/admin/dashboard/releases-summary', { signal }),
      ]);
      return {
        systemStatus: statusRes,
        actionNeeded: actionRes,
        stats: statsRes,
        trendPoints: trendRes.points ?? [],
        releasesSummary: relRes.releases ?? [],
        totalReleases: relRes.total_releases ?? 0,
      };
    },
    [trendRange],
  );

  const systemStatus = dashboard.data?.systemStatus ?? null;
  const actionNeeded = dashboard.data?.actionNeeded ?? null;
  const openItems = actionNeeded?.open ?? [];
  const acknowledgedItems = actionNeeded?.acknowledged ?? [];
  const resolvedItems = actionNeeded?.resolved_recently ?? [];
  const stats = dashboard.data?.stats ?? null;
  const trendPoints = dashboard.data?.trendPoints ?? [];
  const releasesSummary = dashboard.data?.releasesSummary ?? [];
  const totalReleases = dashboard.data?.totalReleases ?? 0;
  const loading = dashboard.loading;

  const loadAllData = dashboard.reload;

  const accounts = useApiResource<AccountSummary[]>((signal) =>
    api.get<AccountSummary[]>('/admin/accounts', { signal }),
  );
  const accountsList = accounts.data ?? [];

  /**
   * Move an action item through its lifecycle. The row is only removed from the
   * open list once the server confirms -- previously the panel recomputed from
   * rolling windows, so a handled item silently vanished with no record.
   */
  const [busyItem, setBusyItem] = useState<number | null>(null);
  const [actionItemError, setActionItemError] = useState<string | null>(null);

  const handleItemAction = async (itemId: number, action: 'acknowledge' | 'resolve' | 'reopen') => {
    setBusyItem(itemId);
    setActionItemError(null);
    try {
      await api.post(`/admin/action-items/${itemId}/${action}`);
      loadAllData();
    } catch (err) {
      setActionItemError(errorText(err, 'Gagal menyimpan status action item.'));
    } finally {
      setBusyItem(null);
    }
  };

  const handleOpenOnboard = (prefillAcc = '', prefillServer = '') => {
    setOnboardError(null);
    setOnboardData({
      name: '',
      contact: '',
      account_number: prefillAcc,
      broker_server: prefillServer,
      account_type: 'real',
      issue_license: true,
      duration_type: 'monthly',
      duration_value: 1,
    });
    setShowOnboardModal(true);
  };

  const handleOpenIssue = () => {
    setIssueError(null);
    accounts.reload();
    setShowIssueModal(true);
  };

  const handleOnboardSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setOnboardError(null);
    setOnboardSubmitting(true);
    try {
      await api.post('/admin/clients/onboard', onboardData);
      setShowOnboardModal(false);
      setActionSuccessMsg(`Klien '${onboardData.name}' dan Akun ${onboardData.account_number} berhasil didaftarkan!`);
      setTimeout(() => setActionSuccessMsg(null), 4000);
      loadAllData();
    } catch (err) {
      setOnboardError(errorText(err, 'Gagal mendaftarkan klien. Silakan periksa kembali data yang dimasukkan.'));
    } finally {
      setOnboardSubmitting(false);
    }
  };

  const handleIssueSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!issueData.account_id) return;
    setIssueError(null);
    setIssueSubmitting(true);
    try {
      await api.post('/admin/licenses', {
        account_id: parseInt(issueData.account_id, 10),
        duration_type: issueData.duration_type,
        duration_value: parseInt(issueData.duration_value.toString(), 10),
      });
      setShowIssueModal(false);
      setActionSuccessMsg('License key baru berhasil diterbitkan!');
      setTimeout(() => setActionSuccessMsg(null), 4000);
      loadAllData();
    } catch (err) {
      setIssueError(errorText(err, 'Gagal menerbitkan lisensi.'));
    } finally {
      setIssueSubmitting(false);
    }
  };

  // Filter recent validations
  const filteredValidations = (stats?.recent_validations || []).filter((item) => {
    if (onlyRejected) return item.status !== 'active' && item.status !== 'valid';
    return true;
  });

  // Calculate maximum total in trend points for chart scaling
  const maxTrendTotal = Math.max(...trendPoints.map((p) => p.total), 1);

  return (
    <div className="space-y-6">
      {actionSuccessMsg && (
        <div className="p-4 bg-neutral-900 text-white text-xs font-mono rounded-xl flex items-center justify-between">
          <span>✓ {actionSuccessMsg}</span>
          <button onClick={() => setActionSuccessMsg(null)} className="text-neutral-400 hover:text-white">✕</button>
        </div>
      )}

      {/* ========================================================================= */}
      {/* 1. STATUS BAR (Real Health Check) */}
      {/* ========================================================================= */}
      <div className="bg-white border border-neutral-200 rounded-xl p-4 flex flex-wrap items-center justify-between gap-4">
        <div className="flex flex-wrap items-center gap-4 text-xs font-mono">
          {/* API Indicator */}
          <div className="flex items-center gap-2">
            <span className="w-2 h-2 rounded-full bg-neutral-900 animate-pulse inline-block" />
            <span className="text-neutral-500 uppercase">API:</span>
            <span className="font-semibold text-neutral-900">
              {systemStatus?.api.status?.toUpperCase() || 'ONLINE'} ({systemStatus?.api.version || 'v1.0'})
            </span>
          </div>

          <span className="text-neutral-300">|</span>

          {/* Database Indicator */}
          <div className="flex items-center gap-2">
            <span className="w-2 h-2 rounded-full bg-neutral-900 inline-block" />
            <span className="text-neutral-500 uppercase">DATABASE:</span>
            <span className="font-semibold text-neutral-900">
              {systemStatus?.database.status === 'healthy' ? 'CONNECTED' : 'ERROR'}
            </span>
            {systemStatus?.database.latency_ms !== undefined && (
              <span className="text-[10px] text-neutral-400">({systemStatus.database.latency_ms}ms)</span>
            )}
          </div>

          <span className="text-neutral-300">|</span>

          {/* Backup Indicator */}
          <div className="flex items-center gap-2">
            <span className="text-neutral-500 uppercase">BACKUP TERAKHIR:</span>
            <span className="font-medium text-neutral-800">
              {systemStatus?.last_backup ? systemStatus.last_backup : 'Automated (03:00 UTC)'}
            </span>
          </div>

          <span className="text-neutral-300">|</span>

          {/* Kill Switch Indicator */}
          <div className="flex items-center gap-2">
            <span className="text-neutral-500 uppercase">KILL SWITCH:</span>
            {systemStatus?.kill_switch ? (
              <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-neutral-900 text-white">
                ACTIVATED (BLOCKING ALL)
              </span>
            ) : (
              <span className="px-2 py-0.5 rounded text-[10px] font-medium bg-neutral-100 text-neutral-700 border border-neutral-200">
                INACTIVE (NORMAL)
              </span>
            )}
          </div>
        </div>

        {/* Quick Action Button Pair */}
        <div className="flex items-center gap-2">
          <button
            onClick={() => handleOpenOnboard()}
            className="px-3.5 py-1.5 bg-neutral-900 hover:bg-neutral-800 text-white text-xs font-semibold rounded-lg transition-colors inline-flex items-center gap-1.5"
          >
            <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" strokeWidth="2" viewBox="0 0 24 24">
              <path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2" />
              <circle cx="9" cy="7" r="4" />
              <line x1="19" x2="19" y1="8" y2="14" />
              <line x1="22" x2="16" y1="11" y2="11" />
            </svg>
            Onboard Client
          </button>
          <button
            onClick={handleOpenIssue}
            className="px-3.5 py-1.5 border border-neutral-300 hover:border-neutral-900 text-neutral-800 text-xs font-semibold rounded-lg transition-colors bg-white inline-flex items-center gap-1.5"
          >
            <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" strokeWidth="2" viewBox="0 0 24 24">
              <path d="M12 5v14M5 12h14" />
            </svg>
            Issue License
          </button>
        </div>
      </div>

      {/* ========================================================================= */}
      {/* 2. PANEL "PERLU TINDAKAN" (Action Needed) */}
      {/* ========================================================================= */}
      <div className="bg-white border border-neutral-200 rounded-xl p-5">
        <div className="flex items-center justify-between pb-3 mb-4 border-b border-neutral-100">
          <div className="flex items-center gap-2.5">
            <h2 className="text-sm font-bold uppercase tracking-wider text-neutral-900">
              Perlu Tindakan
            </h2>
            <span
              className={`px-2 py-0.5 rounded-full text-xs font-mono font-bold ${
                (actionNeeded?.open_count || 0) > 0
                  ? 'bg-neutral-900 text-white'
                  : 'bg-neutral-100 text-neutral-600 border border-neutral-200'
              }`}
            >
              {actionNeeded?.open_count || 0}
            </span>
            {(actionNeeded?.acknowledged_count || 0) > 0 && (
              <span className="px-2 py-0.5 rounded-full text-xs font-mono font-bold bg-neutral-200 text-neutral-700">
                {actionNeeded?.acknowledged_count} ditangani
              </span>
            )}
          </div>
          <span className="text-[11px] font-mono text-neutral-400">
            Realtime Threat &amp; Expiry Monitor
          </span>
        </div>

        {actionItemError && (
          <div className="mb-3 p-2.5 border border-red-300 bg-red-50 rounded-lg text-xs text-red-800">
            {actionItemError}
          </div>
        )}

        {actionNeeded && actionNeeded.total_actions > 0 ? (
          <div className="space-y-5">
            {openItems.map((item) => (
              <ActionItemRow
                key={item.id}
                item={item}
                busy={busyItem === item.id}
                onAction={handleItemAction}
                onOnboard={handleOpenOnboard}
              />
            ))}
            {acknowledgedItems.length > 0 && (
              <ActionItemGroup title="Sedang Ditangani" count={acknowledgedItems.length}>
                {acknowledgedItems.map((item) => (
                  <ActionItemRow
                    key={item.id}
                    item={item}
                    busy={busyItem === item.id}
                    onAction={handleItemAction}
                    onOnboard={handleOpenOnboard}
                  />
                ))}
              </ActionItemGroup>
            )}
          </div>
        ) : (
          <div className="p-6 border border-neutral-100 rounded-lg bg-neutral-50/50 text-center text-xs text-neutral-500 font-mono">
            &check; Seluruh parameter operasional normal. Tidak ada lisensi kritis atau anomali keamanan saat ini.
          </div>
        )}

        {resolvedItems.length > 0 && (
          <div className="mt-5 pt-4 border-t border-neutral-100">
            <div className="flex items-center gap-2 mb-2.5">
              <h3 className="text-xs font-bold uppercase tracking-wider text-neutral-500">
                Selesai Terbaru
              </h3>
              <span className="px-1.5 py-0.5 rounded-full text-[10px] font-mono font-bold bg-neutral-100 text-neutral-600 border border-neutral-200">
                {resolvedItems.length}
              </span>
            </div>
            <div className="space-y-2">
              {resolvedItems.map((item) => (
                <ActionItemRow
                  key={item.id}
                  item={item}
                  busy={busyItem === item.id}
                  onAction={handleItemAction}
                  onOnboard={handleOpenOnboard}
                  compact
                />
              ))}
            </div>
          </div>
        )}
      </div>
      {/* ========================================================================= */}
      {/* 3. EMPAT STAT INTI */}
      {/* ========================================================================= */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        {[
          { label: 'Lisensi Aktif', value: stats?.active_licenses ?? 0 },
          { label: 'Validasi Hari Ini', value: stats?.validations_today ?? 0 },
          { label: 'Ditolak Hari Ini', value: stats?.rejected_today ?? 0 },
          { label: 'Habis ≤7 Hari', value: stats?.expiring_7d ?? 0 },
        ].map((stat, i) => (
          <div
            key={i}
            className="p-5 border border-neutral-200 rounded-xl bg-white flex flex-col justify-between"
          >
            <span className="text-3xl font-bold tracking-tight text-neutral-900">
              {loading ? '—' : stat.value}
            </span>
            <span className="text-xs font-semibold uppercase tracking-wider text-neutral-500 mt-2">
              {stat.label}
            </span>
          </div>
        ))}
      </div>

      {/* ========================================================================= */}
      {/* 4. TREN VALIDASI (Validation Trend Chart) */}
      {/* ========================================================================= */}
      <div className="bg-white border border-neutral-200 rounded-xl p-6">
        <div className="flex flex-wrap items-center justify-between gap-4 pb-4 mb-6 border-b border-neutral-100">
          <div>
            <h3 className="text-sm font-bold uppercase tracking-wider text-neutral-900">
              Tren Validasi Telemetri
            </h3>
            <p className="text-xs text-neutral-500 mt-0.5">
              Distribusi perbandingan validasi diterima (*accepted*) vs ditolak (*rejected*)
            </p>
          </div>

          <div className="flex items-center gap-2">
            <div className="flex items-center gap-1 bg-neutral-100 p-0.5 rounded-lg text-xs font-medium">
              <button
                onClick={() => setTrendRange('24h')}
                className={`px-3 py-1 rounded-md transition-colors ${
                  trendRange === '24h'
                    ? 'bg-white text-neutral-900 shadow-none font-bold'
                    : 'text-neutral-600 hover:text-neutral-900'
                }`}
              >
                24 Jam
              </button>
              <button
                onClick={() => setTrendRange('7d')}
                className={`px-3 py-1 rounded-md transition-colors ${
                  trendRange === '7d'
                    ? 'bg-white text-neutral-900 shadow-none font-bold'
                    : 'text-neutral-600 hover:text-neutral-900'
                }`}
              >
                7 Hari
              </button>
            </div>
          </div>
        </div>

        {/* Legend */}
        <div className="flex items-center gap-5 text-xs mb-4">
          <div className="flex items-center gap-1.5">
            <span className="w-3 h-3 bg-neutral-900 rounded-sm inline-block" />
            <span className="text-neutral-700 font-medium">Diterima (Accepted)</span>
          </div>
          <div className="flex items-center gap-1.5">
            <span className="w-3 h-3 bg-neutral-300 border border-neutral-400 rounded-sm inline-block" />
            <span className="text-neutral-700 font-medium">Ditolak (Rejected)</span>
          </div>
        </div>

        {/* Bar Chart Visualization */}
        <div className="h-48 flex items-end gap-1.5 sm:gap-2 pt-6 pb-2 px-2 border-b border-neutral-200">
          {trendPoints.map((pt, i) => {
            const heightAcceptedPercent = maxTrendTotal > 0 ? (pt.accepted / maxTrendTotal) * 100 : 0;
            const heightRejectedPercent = maxTrendTotal > 0 ? (pt.rejected / maxTrendTotal) * 100 : 0;

            return (
              <div
                key={i}
                className="flex-1 flex flex-col justify-end items-center h-full group relative cursor-pointer"
              >
                {/* Tooltip */}
                <div className="absolute -top-12 bg-neutral-900 text-white text-[10px] font-mono py-1 px-2 rounded opacity-0 group-hover:opacity-100 transition-opacity pointer-events-none whitespace-nowrap z-20">
                  {pt.label}: {pt.accepted} valid, {pt.rejected} rejected
                </div>

                {/* Bars Stacked */}
                <div className="w-full max-w-[28px] flex flex-col justify-end gap-0.5 h-full">
                  {pt.rejected > 0 && (
                    <div
                      style={{ height: `${Math.max(4, heightRejectedPercent)}%` }}
                      className="w-full bg-neutral-300 border border-neutral-400 rounded-t-sm"
                    />
                  )}
                  {pt.accepted > 0 && (
                    <div
                      style={{ height: `${Math.max(4, heightAcceptedPercent)}%` }}
                      className="w-full bg-neutral-900 rounded-sm"
                    />
                  )}
                  {pt.accepted === 0 && pt.rejected === 0 && (
                    <div className="w-full h-1 bg-neutral-100 rounded-sm" />
                  )}
                </div>

                <span className="text-[9px] sm:text-[10px] font-mono text-neutral-400 mt-2 truncate max-w-full">
                  {pt.label}
                </span>
              </div>
            );
          })}
        </div>
      </div>

      {/* ========================================================================= */}
      {/* 5. RINGKASAN RILIS (Dynamic from DB) */}
      {/* ========================================================================= */}
      <div className="bg-white border border-neutral-200 rounded-xl p-5">
        <div className="flex items-center justify-between pb-3 mb-4 border-b border-neutral-100">
          <div>
            <h3 className="text-sm font-bold uppercase tracking-wider text-neutral-900">
              Ringkasan Rilis EA
            </h3>
            <p className="text-xs text-neutral-500 mt-0.5">
              {totalReleases} Versi EA terdaftar dalam database
            </p>
          </div>
          <Link
            to="/releases"
            className="text-xs font-semibold text-neutral-700 hover:text-neutral-900 flex items-center gap-1"
          >
            Kelola Semua Rilis <span>→</span>
          </Link>
        </div>

        {releasesSummary.length === 0 ? (
          <div className="p-6 text-center text-xs text-neutral-400 font-mono">
            Belum ada rilis EA yang diterbitkan. Silakan buat rilis baru di menu Releases.
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            {releasesSummary.slice(0, 3).map((rel) => (
              <div
                key={rel.id}
                className="p-4 border border-neutral-200 rounded-lg bg-neutral-50/60 flex flex-col justify-between"
              >
                <div>
                  <div className="flex items-center justify-between mb-2">
                    <span className="font-mono text-sm font-bold text-neutral-900">
                      v{rel.version}
                    </span>
                    <span
                      className={`px-2 py-0.5 rounded text-[10px] font-mono font-medium ${
                        rel.revoked
                          ? 'bg-neutral-200 text-neutral-600 line-through'
                          : 'bg-neutral-900 text-white'
                      }`}
                    >
                      {rel.revoked ? 'REVOKED' : 'SUPPORTED'}
                    </span>
                  </div>

                  <div className="space-y-1.5 text-xs text-neutral-600">
                    <div className="flex items-center justify-between">
                      <span className="text-neutral-500">Min Compatible:</span>
                      <strong className="font-mono text-neutral-800">v{rel.min_supported}</strong>
                    </div>
                    <div className="flex items-center justify-between">
                      <span className="text-neutral-500">Lisensi Menggunakan:</span>
                      <strong className="font-mono text-neutral-900">
                        {rel.active_licenses_count} Akun Aktif
                      </strong>
                    </div>
                  </div>
                </div>

                <div className="pt-3 mt-3 border-t border-neutral-200 flex items-center justify-between text-[11px] font-mono text-neutral-400">
                  <span>SHA256: {rel.sha256_hash ? `${rel.sha256_hash.slice(0, 8)}...` : 'N/A'}</span>
                  <span>{rel.created_at ? formatWIB(rel.created_at, false) : '-'}</span>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* ========================================================================= */}
      {/* 6. VALIDASI TERBARU (Recent Validations with Reason & Client Name) */}
      {/* ========================================================================= */}
      <div className="bg-white border border-neutral-200 rounded-xl p-5">
        <div className="flex flex-wrap items-center justify-between pb-3 mb-4 border-b border-neutral-100 gap-3">
          <div>
            <h3 className="text-sm font-bold uppercase tracking-wider text-neutral-900">
              Validasi Terbaru
            </h3>
            <p className="text-xs text-neutral-500 mt-0.5">
              10 Log telemetri lisensi terakhir yang masuk ke gateway
            </p>
          </div>

          <div className="flex items-center gap-4">
            <label className="flex items-center gap-2 cursor-pointer text-xs text-neutral-700 select-none">
              <input
                type="checkbox"
                checked={onlyRejected}
                onChange={(e) => setOnlyRejected(e.target.checked)}
                className="w-3.5 h-3.5 rounded accent-neutral-900"
              />
              <span className="font-medium">Hanya Ditolak</span>
            </label>

            <Link
              to="/logs"
              className="text-xs font-semibold text-neutral-700 hover:text-neutral-900 flex items-center gap-1"
            >
              Lihat Semua Log <span>→</span>
            </Link>
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-neutral-200 bg-neutral-50/70 text-neutral-500 font-semibold uppercase tracking-wider">
                <th className="py-2.5 px-3">Akun</th>
                <th className="py-2.5 px-3">Nama Klien</th>
                <th className="py-2.5 px-3">Hasil</th>
                <th className="py-2.5 px-3">Alasan Penolakan</th>
                <th className="py-2.5 px-3">Versi EA</th>
                <th className="py-2.5 px-3">IP Klien</th>
                <th className="py-2.5 px-3">Waktu (WIB)</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-neutral-100">
              {filteredValidations.length === 0 ? (
                <tr>
                  <td colSpan={7} className="py-8 text-center text-neutral-400 font-mono">
                    Tidak ada log validasi ditemukan.
                  </td>
                </tr>
              ) : (
                filteredValidations.map((item) => (
                  <tr key={item.id} className="hover:bg-neutral-50/60 transition-colors">
                    <td className="py-3 px-3 font-mono font-bold text-neutral-900">
                      {item.account}
                    </td>
                    <td className="py-3 px-3 text-neutral-700">
                      {item.client_name ? (
                        <span className="font-medium">{item.client_name}</span>
                      ) : (
                        <span className="text-neutral-400 font-mono text-[11px]">—</span>
                      )}
                    </td>
                    <td className="py-3 px-3">
                      <span
                        className={`inline-flex items-center px-2 py-0.5 rounded-full text-[10px] font-mono font-medium border ${
                          item.status === 'active' || item.status === 'valid'
                            ? 'border-neutral-900 bg-neutral-900 text-white'
                            : 'border-neutral-300 bg-neutral-100 text-neutral-800'
                        }`}
                      >
                        {item.status.toUpperCase()}
                      </span>
                    </td>
                    <td className="py-3 px-3 text-neutral-700 font-mono text-[11px]">
                      {item.reason ? (
                        <span className="bg-neutral-100 border border-neutral-200 px-2 py-0.5 rounded text-neutral-800">
                          {item.reason}
                        </span>
                      ) : (
                        <span className="text-neutral-400">—</span>
                      )}
                    </td>
                    <td className="py-3 px-3 font-mono text-neutral-600">
                      {item.ea_version ? `v${item.ea_version}` : '—'}
                    </td>
                    <td className="py-3 px-3 font-mono text-neutral-600">
                      {item.ip}
                    </td>
                    <td className="py-3 px-3 font-mono text-neutral-600 whitespace-nowrap">
                      {formatWIB(item.time)}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* ========================================================================= */}
      {/* 7. MODAL ONBOARD CLIENT (Single-Step Form) */}
      {/* ========================================================================= */}
      {showOnboardModal && (
        <div className="fixed inset-0 bg-black/40 backdrop-blur-xs flex items-center justify-center p-4 z-50">
          <div className="bg-white border border-neutral-900 rounded-xl p-6 w-full max-w-lg shadow-none">
            <div className="flex items-center justify-between pb-3 mb-4 border-b border-neutral-100">
              <div>
                <h3 className="text-base font-bold text-neutral-900">Onboard Klien Baru</h3>
                <p className="text-xs text-neutral-500">Daftarkan klien, nomor akun MT4, dan langsung terbitkan lisensi</p>
              </div>
              <button
                onClick={() => setShowOnboardModal(false)}
                className="text-neutral-400 hover:text-neutral-900 text-sm font-bold"
              >
                ✕
              </button>
            </div>

            {/* Inline Error Banner */}
            {onboardError && (
              <div className="mb-4 p-3 border border-neutral-900 bg-neutral-50 rounded-lg text-xs text-neutral-900 flex items-start justify-between gap-2">
                <div className="flex items-start gap-2">
                  <span className="font-bold shrink-0">!</span>
                  <span>{onboardError}</span>
                </div>
                <button
                  type="button"
                  onClick={() => setOnboardError(null)}
                  className="text-neutral-400 hover:text-neutral-900 text-xs px-1"
                >
                  ✕
                </button>
              </div>
            )}

            <form onSubmit={handleOnboardSubmit} className="space-y-4 text-xs">
              <div>
                <label className="block font-semibold text-neutral-800 mb-1">Nama Klien *</label>
                <input
                  type="text"
                  required
                  placeholder="e.g. Budi Santoso"
                  className="w-full px-3 py-2 border border-neutral-300 rounded-lg text-neutral-900 focus:outline-none focus:border-neutral-900"
                  value={onboardData.name}
                  onChange={(e) => {
                    setOnboardError(null);
                    setOnboardData({ ...onboardData, name: e.target.value });
                  }}
                />
              </div>

              <div>
                <label className="block font-semibold text-neutral-800 mb-1">Kontak (Email / WhatsApp)</label>
                <input
                  type="text"
                  placeholder="e.g. budi@example.com / 08123456789"
                  className="w-full px-3 py-2 border border-neutral-300 rounded-lg text-neutral-900 focus:outline-none focus:border-neutral-900"
                  value={onboardData.contact}
                  onChange={(e) => setOnboardData({ ...onboardData, contact: e.target.value })}
                />
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block font-semibold text-neutral-800 mb-1">Nomor Akun MT4 *</label>
                  <input
                    type="text"
                    required
                    placeholder="e.g. 1002341"
                    className="w-full px-3 py-2 border border-neutral-300 rounded-lg font-mono text-neutral-900 focus:outline-none focus:border-neutral-900"
                    value={onboardData.account_number}
                    onChange={(e) => {
                      setOnboardError(null);
                      setOnboardData({ ...onboardData, account_number: e.target.value });
                    }}
                  />
                </div>

                <div>
                  <label className="block font-semibold text-neutral-800 mb-1">Broker Server *</label>
                  <input
                    type="text"
                    required
                    placeholder="e.g. BrokerServer-Live01 (copy from MT4/MT5)"
                    className="w-full px-3 py-2 border border-neutral-300 rounded-lg font-mono text-neutral-900 focus:outline-none focus:border-neutral-900"
                    value={onboardData.broker_server}
                    onChange={(e) => {
                      setOnboardError(null);
                      setOnboardData({ ...onboardData, broker_server: e.target.value });
                    }}
                  />
                </div>
              </div>

              <div>
                <label className="block font-semibold text-neutral-800 mb-1">Tipe Akun</label>
                <Select
                  value={onboardData.account_type}
                  onChange={(val) => setOnboardData({ ...onboardData, account_type: val })}
                  options={[
                    { value: 'real', label: 'Real Trading Account', badge: 'REAL' },
                    { value: 'demo', label: 'Demo Testing Account', badge: 'DEMO' },
                  ]}
                />
              </div>

              {/* Instant License Checkbox */}
              <div className="p-3 border border-neutral-200 rounded-lg bg-neutral-50 space-y-3">
                <label className="flex items-center gap-2 cursor-pointer font-semibold text-neutral-900">
                  <input
                    type="checkbox"
                    checked={onboardData.issue_license}
                    onChange={(e) => setOnboardData({ ...onboardData, issue_license: e.target.checked })}
                    className="w-3.5 h-3.5 rounded accent-neutral-900"
                  />
                  <span>Langsung terbitkan License Key untuk akun ini</span>
                </label>

                {onboardData.issue_license && (
                  <div className="grid grid-cols-2 gap-3 pt-2 border-t border-neutral-200">
                    <div>
                      <label className="block text-[11px] font-medium text-neutral-600 mb-1">Durasi</label>
                      <Select
                        size="sm"
                        value={onboardData.duration_type}
                        onChange={(val) => setOnboardData({ ...onboardData, duration_type: val })}
                        options={[
                          { value: 'daily', label: 'Harian (Daily)' },
                          { value: 'monthly', label: 'Bulanan (Monthly)' },
                          { value: 'yearly', label: 'Tahunan (Yearly)' },
                        ]}
                      />
                    </div>
                    <div>
                      <label className="block text-[11px] font-medium text-neutral-600 mb-1">Jumlah</label>
                      <input
                        type="number"
                        min="1"
                        value={onboardData.duration_value}
                        onChange={(e) => setOnboardData({ ...onboardData, duration_value: parseInt(e.target.value) || 1 })}
                        className="w-full px-2.5 py-1.5 border border-neutral-300 rounded-md bg-white text-neutral-900 font-mono"
                      />
                    </div>
                  </div>
                )}
              </div>

              <div className="flex items-center justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setShowOnboardModal(false)}
                  className="px-4 py-2 border border-neutral-300 hover:bg-neutral-100 text-neutral-700 rounded-lg text-xs font-medium"
                >
                  Batal
                </button>
                <button
                  type="submit"
                  disabled={onboardSubmitting}
                  className={`px-5 py-2 bg-neutral-900 hover:bg-neutral-800 text-white rounded-lg text-xs font-semibold flex items-center gap-2 ${
                    onboardSubmitting ? 'opacity-60 cursor-not-allowed' : ''
                  }`}
                >
                  {onboardSubmitting ? 'Mendaftarkan...' : 'Selesaikan Onboard →'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* ========================================================================= */}
      {/* 8. MODAL ISSUE LICENSE */}
      {/* ========================================================================= */}
      {showIssueModal && (
        <div className="fixed inset-0 bg-black/40 backdrop-blur-xs flex items-center justify-center p-4 z-50">
          <div className="bg-white border border-neutral-900 rounded-xl p-6 w-full max-w-md shadow-none">
            <div className="flex items-center justify-between pb-3 mb-4 border-b border-neutral-100">
              <h3 className="text-base font-bold text-neutral-900">Issue License Key</h3>
              <button
                onClick={() => setShowIssueModal(false)}
                className="text-neutral-400 hover:text-neutral-900 text-sm font-bold"
              >
                ✕
              </button>
            </div>

            {/* Inline Error Banner */}
            {issueError && (
              <div className="mb-4 p-3 border border-neutral-900 bg-neutral-50 rounded-lg text-xs text-neutral-900 flex items-start justify-between gap-2">
                <div className="flex items-start gap-2">
                  <span className="font-bold shrink-0">!</span>
                  <span>{issueError}</span>
                </div>
                <button
                  type="button"
                  onClick={() => setIssueError(null)}
                  className="text-neutral-400 hover:text-neutral-900 text-xs px-1"
                >
                  ✕
                </button>
              </div>
            )}

            <form onSubmit={handleIssueSubmit} className="space-y-4 text-xs">
              <div>
                <label className="block font-semibold text-neutral-800 mb-1">Pilih Akun MT4</label>
                <Select
                  required
                  searchable
                  searchPlaceholder="Cari nomor akun atau server broker..."
                  placeholder="Pilih Akun MT4..."
                  value={issueData.account_id}
                  onChange={(val) => {
                    setIssueError(null);
                    setIssueData({ ...issueData, account_id: val });
                  }}
                  options={accountsList.map((acc) => ({
                    value: String(acc.id),
                    label: `Acc #${acc.account_number}`,
                    sublabel: acc.broker_server,
                    badge: acc.account_type?.toUpperCase() || 'MT4',
                  }))}
                />
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block font-semibold text-neutral-800 mb-1">Tipe Durasi</label>
                  <Select
                    value={issueData.duration_type}
                    onChange={(val) => setIssueData({ ...issueData, duration_type: val })}
                    options={[
                      { value: 'daily', label: 'Harian (Daily)' },
                      { value: 'monthly', label: 'Bulanan (Monthly)' },
                      { value: 'yearly', label: 'Tahunan (Yearly)' },
                    ]}
                  />
                </div>
                <div>
                  <label className="block font-semibold text-neutral-800 mb-1">Nilai Durasi</label>
                  <input
                    type="number"
                    min="1"
                    required
                    value={issueData.duration_value}
                    onChange={(e) => setIssueData({ ...issueData, duration_value: parseInt(e.target.value) || 1 })}
                    className="w-full px-3 py-2 border border-neutral-300 rounded-lg text-neutral-900 font-mono"
                  />
                </div>
              </div>

              <div className="flex items-center justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setShowIssueModal(false)}
                  className="px-4 py-2 border border-neutral-300 hover:bg-neutral-100 text-neutral-700 rounded-lg text-xs font-medium"
                >
                  Batal
                </button>
                <button
                  type="submit"
                  disabled={issueSubmitting}
                  className={`px-5 py-2 bg-neutral-900 hover:bg-neutral-800 text-white rounded-lg text-xs font-semibold flex items-center gap-2 ${
                    issueSubmitting ? 'opacity-60 cursor-not-allowed' : ''
                  }`}
                >
                  {issueSubmitting ? 'Menerbitkan...' : 'Terbitkan Lisensi'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
