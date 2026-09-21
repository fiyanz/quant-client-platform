import { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../api/client';
import { formatWIB } from '../utils/date';
import { Select } from '../components/Select';

interface SystemStatus {
  api: { status: string; version: string; framework: string };
  database: { status: string; engine: string; latency_ms: number };
  last_backup: string;
  kill_switch: boolean;
  server_time_utc: string;
}

interface ActionNeeded {
  total_actions: number;
  expiring_licenses: Array<{
    id: number;
    key: string;
    account_number: string;
    broker_server: string;
    client_name: string;
    expires_at: string;
    days_left: number;
  }>;
  anomalies: Array<{
    type: string;
    account_number?: string;
    client_name?: string;
    ip_count?: number;
    unique_ips?: string[];
    count?: number;
    message: string;
  }>;
  outdated_ea: Array<{
    account_number: string;
    broker_server: string;
    ea_version: string;
    attempts: number;
    last_attempt: string;
  }>;
  unregistered_accounts: Array<{
    account_number: string;
    broker_server: string;
    attempts: number;
    last_ip: string;
    last_attempt: string;
  }>;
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

export function Dashboard() {
  const [systemStatus, setSystemStatus] = useState<SystemStatus | null>(null);
  const [actionNeeded, setActionNeeded] = useState<ActionNeeded | null>(null);
  const [stats, setStats] = useState<StatsData | null>(null);
  const [trendRange, setTrendRange] = useState<'24h' | '7d'>('24h');
  const [trendPoints, setTrendPoints] = useState<TrendPoint[]>([]);
  const [releasesSummary, setReleasesSummary] = useState<any[]>([]);
  const [totalReleases, setTotalReleases] = useState(0);

  const [onlyRejected, setOnlyRejected] = useState(false);
  const [loading, setLoading] = useState(true);

  // Quick Action Modals
  const [showOnboardModal, setShowOnboardModal] = useState(false);
  const [showIssueModal, setShowIssueModal] = useState(false);
  const [accountsList, setAccountsList] = useState<any[]>([]);

  // Onboard form state
  const [onboardData, setOnboardData] = useState({
    name: '',
    contact: '',
    account_number: '',
    broker_server: 'ValburyAsia-Live',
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

  const loadAllData = async () => {
    try {
      setLoading(true);
      const [statusRes, actionRes, statsRes, trendRes, relRes] = await Promise.all([
        api.get<SystemStatus>('/admin/dashboard/system-status'),
        api.get<ActionNeeded>('/admin/dashboard/action-needed'),
        api.get<StatsData>('/admin/dashboard/stats'),
        api.get<any>(`/admin/dashboard/trend?range=${trendRange}`),
        api.get<any>('/admin/dashboard/releases-summary'),
      ]);

      setSystemStatus(statusRes);
      setActionNeeded(actionRes);
      setStats(statsRes);
      setTrendPoints(trendRes?.points || []);
      setReleasesSummary(relRes?.releases || []);
      setTotalReleases(relRes?.total_releases || 0);
    } catch (err) {
      console.error('Failed to load dashboard data', err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAllData();
  }, [trendRange]);

  const fetchAccounts = async () => {
    try {
      const data = await api.get<any[]>('/admin/accounts');
      setAccountsList(data || []);
    } catch (err) {
      console.error(err);
    }
  };

  const handleOpenOnboard = (prefillAcc = '', prefillServer = '') => {
    setOnboardError(null);
    setOnboardData({
      name: '',
      contact: '',
      account_number: prefillAcc,
      broker_server: prefillServer || 'ValburyAsia-Live',
      account_type: 'real',
      issue_license: true,
      duration_type: 'monthly',
      duration_value: 1,
    });
    setShowOnboardModal(true);
  };

  const handleOpenIssue = () => {
    setIssueError(null);
    fetchAccounts();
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
    } catch (err: any) {
      setOnboardError(err.message || 'Gagal mendaftarkan klien. Silakan periksa kembali data yang dimasukkan.');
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
    } catch (err: any) {
      setIssueError(err.message || 'Gagal menerbitkan lisensi.');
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
                (actionNeeded?.total_actions || 0) > 0
                  ? 'bg-neutral-900 text-white'
                  : 'bg-neutral-100 text-neutral-600 border border-neutral-200'
              }`}
            >
              {actionNeeded?.total_actions || 0}
            </span>
          </div>
          <span className="text-[11px] font-mono text-neutral-400">
            Realtime Threat & Expiry Monitor
          </span>
        </div>

        {actionNeeded && actionNeeded.total_actions > 0 ? (
          <div className="space-y-3">
            {/* A. Expiring Licenses */}
            {actionNeeded.expiring_licenses.map((lic) => (
              <div
                key={`exp-${lic.id}`}
                className="p-3.5 border border-neutral-200 rounded-lg bg-neutral-50 flex flex-wrap items-center justify-between gap-3 text-xs"
              >
                <div className="space-y-0.5">
                  <div className="flex items-center gap-2">
                    <span className="px-1.5 py-0.5 bg-neutral-200 text-neutral-800 font-mono text-[10px] rounded">
                      SEGERA HABIS
                    </span>
                    <strong className="text-neutral-900">{lic.client_name}</strong>
                    <span className="font-mono text-neutral-500">(Akun: {lic.account_number})</span>
                  </div>
                  <p className="text-neutral-600">
                    Lisensi <code className="font-mono text-neutral-800">{lic.key}</code> akan berakhir dalam{' '}
                    <strong>{lic.days_left === 0 ? 'hari ini' : `${lic.days_left} hari lagi`}</strong> ({formatWIB(lic.expires_at, false)}).
                  </p>
                </div>
                <Link
                  to="/licenses"
                  className="px-3 py-1.5 bg-white border border-neutral-300 hover:border-neutral-900 text-neutral-800 font-medium rounded-lg transition-colors text-xs inline-flex items-center gap-1"
                >
                  Perpanjang Lisensi →
                </Link>
              </div>
            ))}

            {/* B. Anomalies */}
            {actionNeeded.anomalies.map((ano, idx) => (
              <div
                key={`ano-${idx}`}
                className="p-3.5 border border-neutral-900 rounded-lg bg-white flex flex-wrap items-center justify-between gap-3 text-xs"
              >
                <div className="space-y-0.5">
                  <div className="flex items-center gap-2">
                    <span className="px-1.5 py-0.5 bg-neutral-900 text-white font-mono text-[10px] rounded">
                      ANOMALI DETEKSI
                    </span>
                    <strong className="text-neutral-900">
                      {ano.type === 'multi_ip' ? 'Banyak IP dalam 24 Jam' : 'Lonjakan Penolakan'}
                    </strong>
                  </div>
                  <p className="text-neutral-700">{ano.message}</p>
                  {ano.unique_ips && (
                    <p className="font-mono text-[11px] text-neutral-500">
                      IP Terlibat: {ano.unique_ips.join(', ')}
                    </p>
                  )}
                </div>
                <Link
                  to={ano.account_number ? `/logs?account=${ano.account_number}` : '/logs?result=rejected'}
                  className="px-3 py-1.5 bg-neutral-900 text-white hover:bg-neutral-800 font-medium rounded-lg transition-colors text-xs inline-flex items-center gap-1"
                >
                  Investigasi Log →
                </Link>
              </div>
            ))}

            {/* C. Outdated EA Version attempting validation */}
            {actionNeeded.outdated_ea.map((out, idx) => (
              <div
                key={`out-${idx}`}
                className="p-3.5 border border-neutral-200 rounded-lg bg-neutral-50 flex flex-wrap items-center justify-between gap-3 text-xs"
              >
                <div className="space-y-0.5">
                  <div className="flex items-center gap-2">
                    <span className="px-1.5 py-0.5 bg-neutral-200 text-neutral-800 font-mono text-[10px] rounded">
                      VERSI USANG
                    </span>
                    <strong className="text-neutral-900">Akun {out.account_number}</strong>
                    <span className="text-neutral-500">({out.broker_server})</span>
                  </div>
                  <p className="text-neutral-600">
                    Masih menggunakan EA versi <strong className="font-mono text-neutral-900">v{out.ea_version}</strong> yang berada di bawah syarat minimum ({out.attempts}x percobaan).
                  </p>
                </div>
                <Link
                  to="/releases"
                  className="px-3 py-1.5 bg-white border border-neutral-300 hover:border-neutral-900 text-neutral-800 font-medium rounded-lg transition-colors text-xs inline-flex items-center gap-1"
                >
                  Cek Rilis Minimum →
                </Link>
              </div>
            ))}

            {/* D. Unregistered Accounts Repeatedly Validating */}
            {actionNeeded.unregistered_accounts.map((unreg, idx) => (
              <div
                key={`unreg-${idx}`}
                className="p-3.5 border border-neutral-200 rounded-lg bg-neutral-50 flex flex-wrap items-center justify-between gap-3 text-xs"
              >
                <div className="space-y-0.5">
                  <div className="flex items-center gap-2">
                    <span className="px-1.5 py-0.5 bg-neutral-200 text-neutral-800 font-mono text-[10px] rounded">
                      AKUN TAK TERDAFTAR
                    </span>
                    <strong className="text-neutral-900">Nomor Akun: {unreg.account_number}</strong>
                    <span className="text-neutral-500">Server: {unreg.broker_server}</span>
                  </div>
                  <p className="text-neutral-600">
                    Mencoba validasi berulang kali (<strong>{unreg.attempts}x</strong>) dari IP{' '}
                    <code className="font-mono text-neutral-800">{unreg.last_ip}</code>. Calon klien baru atau pemakaian tanpa izin.
                  </p>
                </div>
                <button
                  onClick={() => handleOpenOnboard(unreg.account_number, unreg.broker_server)}
                  className="px-3 py-1.5 bg-neutral-900 text-white hover:bg-neutral-800 font-semibold rounded-lg transition-colors text-xs inline-flex items-center gap-1"
                >
                  + Onboard Klien Ini
                </button>
              </div>
            ))}
          </div>
        ) : (
          <div className="p-6 border border-neutral-100 rounded-lg bg-neutral-50/50 text-center text-xs text-neutral-500 font-mono">
            ✓ Seluruh parameter operasional normal. Tidak ada lisensi kritis atau anomali keamanan saat ini.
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
                    placeholder="e.g. ValburyAsia-Live"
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
