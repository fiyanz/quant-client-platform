import { useEffect, useRef, useState } from 'react';
import { api } from '../api/client';
import { formatWIB } from '../utils/date';
import { maskLicenseKey } from '../utils/mask';
import { Select } from '../components/Select';
import { useConfirm } from '../components/ConfirmDialog';
import { useApiResource } from '../hooks/useApiResource';

interface LicenseRow {
  id: number;
  account_id: number;
  account_number: string | null;
  broker_server: string | null;
  client_name: string | null;
  key: string;
  status: string;
  duration_type: string;
  duration_value: number;
  starts_at: string;
  expires_at: string;
  max_activations: number;
  created_at: string;
  updated_at: string;
}

interface AccountRow {
  id: number;
  account_number: string;
  broker_server: string;
  account_type: string;
  client_id: number;
}

interface TerminalRow {
  id: number;
  license_id: number;
  terminal_id: string;
  platform: string;
  first_seen_at: string;
  last_seen_at: string;
}

interface ActivationsResponse {
  license_id: number;
  max_activations: number;
  used: number;
  activations: TerminalRow[];
}

/** Tab badges. Decided server-side, from the same expression as the list filter. */
interface LicenseCounts {
  all: number;
  active: number;
  expiring: number;
  suspended: number;
  revoked: number;
  expired: number;
}

export function Licenses() {
  const [showModal, setShowModal] = useState(false);
  const confirm = useConfirm();
  const [showRenewModal, setShowRenewModal] = useState<number | null>(null);
  const [copiedId, setCopiedId] = useState<number | null>(null);

  const [formData, setFormData] = useState({
    account_id: '',
    duration_type: 'monthly',
    duration_value: 1,
  });
  const [renewData, setRenewData] = useState({
    duration_type: 'monthly',
    duration_value: 1,
  });
  const [filterStatus, setFilterStatus] = useState('all');
  const [issueError, setIssueError] = useState<string | null>(null);
  const [issueSubmitting, setIssueSubmitting] = useState(false);
  const [renewError, setRenewError] = useState<string | null>(null);
  const [renewSubmitting, setRenewSubmitting] = useState(false);

  // Terminal activations. The count is fetched per license on expand rather than
  // eagerly for every row: it is an extra request per license and most operators
  // never look at more than one.
  const [openTerminals, setOpenTerminals] = useState<number | null>(null);
  const [terminals, setTerminals] = useState<ActivationsResponse | null>(null);
  const [terminalBusy, setTerminalBusy] = useState<number | null>(null);
  const [terminalError, setTerminalError] = useState<string | null>(null);

  // License keys are masked until asked for. The timer is a ref rather than
  // state because it is a handle, not something to render.
  const [revealedKeys, setRevealedKeys] = useState<number[]>([]);
  const revealTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const REVEAL_TIMEOUT_MS = 20000;

  useEffect(
    () => () => {
      if (revealTimer.current) clearTimeout(revealTimer.current);
    },
    [],
  );

  // Refetching on filterStatus is exactly where the old bare useEffect raced:
  // two overlapping requests could resolve out of order and leave the table
  // showing results for the previously selected filter.
  const licensesResource = useApiResource<LicenseRow[]>(
    (signal) =>
      api.get<LicenseRow[]>('/admin/licenses', {
        signal,
        query: filterStatus === 'all' ? undefined : { status: filterStatus },
      }),
    [filterStatus],
  );
  const accountsResource = useApiResource<AccountRow[]>((signal) =>
    api.get<AccountRow[]>('/admin/accounts', { signal }),
  );

  // Counts move with the filter, because a bucket can be re-read while the badge
  // for it is still in flight.
  const countsResource = useApiResource<LicenseCounts>((signal) =>
    api.get<LicenseCounts>('/admin/licenses/counts', { signal }),
    [licensesResource.reload],
  );
  const accounts = accountsResource.data ?? [];
  const loading = licensesResource.loading;
  const fetchLicenses = licensesResource.reload;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setIssueError(null);
    setIssueSubmitting(true);
    try {
      await api.post('/admin/licenses', {
        account_id: parseInt(formData.account_id, 10),
        duration_type: formData.duration_type,
        duration_value: parseInt(formData.duration_value.toString(), 10),
      });
      setShowModal(false);
      setFormData({ account_id: '', duration_type: 'monthly', duration_value: 1 });
      fetchLicenses();
    } catch (err: any) {
      setIssueError(err.message || 'Gagal menerbitkan lisensi.');
    } finally {
      setIssueSubmitting(false);
    }
  };

  const handleRenew = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!showRenewModal) return;
    setRenewError(null);
    setRenewSubmitting(true);
    try {
      await api.post(`/admin/licenses/${showRenewModal}/renew`, {
        duration_type: renewData.duration_type,
        duration_value: parseInt(renewData.duration_value.toString(), 10),
      });
      setShowRenewModal(null);
      fetchLicenses();
    } catch (err: any) {
      setRenewError(err.message || 'Gagal memperpanjang lisensi.');
    } finally {
      setRenewSubmitting(false);
    }
  };

  const updateStatus = async (id: number, status: string) => {
    try {
      await api.patch(`/admin/licenses/${id}`, { status });
      fetchLicenses();
    } catch (err) {
      console.error(err);
    }
  };

  const loadTerminals = async (licenseId: number) => {
    setTerminalError(null);
    try {
      setTerminals(await api.get<ActivationsResponse>(`/admin/licenses/${licenseId}/activations`));
    } catch (err: any) {
      setTerminalError(err.message || 'Gagal memuat daftar terminal.');
    }
  };

  const toggleTerminals = (licenseId: number) => {
    if (openTerminals === licenseId) {
      setOpenTerminals(null);
      setTerminals(null);
      return;
    }
    setOpenTerminals(licenseId);
    setTerminals(null);
    loadTerminals(licenseId);
  };

  const releaseTerminal = async (licenseId: number, activationId: number) => {
    setTerminalBusy(activationId);
    setTerminalError(null);
    try {
      // The endpoint returns the remaining slots, so the panel updates without
      // a second round trip.
      setTerminals(
        await api.delete<ActivationsResponse>(`/admin/licenses/${licenseId}/activations/${activationId}`),
      );
      fetchLicenses();
    } catch (err: any) {
      setTerminalError(err.message || 'Gagal melepas terminal.');
    } finally {
      setTerminalBusy(null);
    }
  };

  const releaseAllTerminals = async (licenseId: number) => {
    const ok = await confirm({
      title: 'Lepas semua terminal?',
      body: 'Semua slot lisensi ini dibebaskan. Terminal yang sedang aktif akan ditolak sampai ia memasang ulang EA-nya.',
      confirmLabel: 'Lepas semua',
      variant: 'destructive',
    });
    if (!ok) return;
    setTerminalBusy(licenseId);
    setTerminalError(null);
    try {
      setTerminals(await api.delete<ActivationsResponse>(`/admin/licenses/${licenseId}/activations`));
      fetchLicenses();
    } catch (err: any) {
      setTerminalError(err.message || 'Gagal membersihkan terminal.');
    } finally {
      setTerminalBusy(null);
    }
  };

  const setActivationLimit = async (licenseId: number, max: number) => {
    setTerminalBusy(licenseId);
    setTerminalError(null);
    try {
      await api.patch(`/admin/licenses/${licenseId}`, { max_activations: max });
      await loadTerminals(licenseId);
      fetchLicenses();
    } catch (err: any) {
      setTerminalError(err.message || 'Gagal mengubah batas terminal.');
    } finally {
      setTerminalBusy(null);
    }
  };

  const handleDelete = async (id: number) => {
    const ok = await confirm({
      title: 'Hapus lisensi ini?',
      body: 'License key dan catatan terminalnya dihapus permanen. EA klien yang memakai key ini akan langsung ditolak.',
      confirmLabel: 'Hapus',
      variant: 'destructive',
    });
    if (!ok) return;
    try {
      await api.delete(`/admin/licenses/${id}`);
      fetchLicenses();
    } catch (err) {
      console.error(err);
    }
  };

  const copyToClipboard = (text: string, id: number) => {
    navigator.clipboard.writeText(text);
    setCopiedId(id);
    setTimeout(() => setCopiedId(null), 2000);
  };

  const getStatusBadge = (status: string) => {
    switch (status) {
      case 'active':
        return (
          <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[10px] font-medium border border-neutral-900 bg-neutral-900 text-white">
            <span className="w-1.5 h-1.5 rounded-full bg-white inline-block" />
            ACTIVE
          </span>
        );
      case 'suspended':
        return (
          <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[10px] font-medium border border-neutral-400 bg-neutral-100 text-neutral-800">
            <span className="w-1.5 h-1.5 rounded-full bg-neutral-500 inline-block" />
            SUSPENDED
          </span>
        );
      case 'revoked':
        return (
          <span className="inline-flex items-center px-2.5 py-0.5 rounded-full text-[10px] font-medium border border-neutral-300 bg-neutral-50 text-neutral-500 line-through">
            REVOKED
          </span>
        );
      case 'expired':
      default:
        return (
          <span className="inline-flex items-center px-2.5 py-0.5 rounded-full text-[10px] font-medium border border-neutral-200 bg-neutral-50 text-neutral-400">
            EXPIRED
          </span>
        );
    }
  };

  // What the table renders. No filtering happens here any more: `?status=` is
  // honoured server-side, and the browser previously re-applied its own rules on
  // top, which is how a badge and its rows could disagree.
  const visibleLicenses = licensesResource.data ?? [];
  const counts = countsResource.data;

  const scheduleRehide = () => {
    if (revealTimer.current) clearTimeout(revealTimer.current);
    revealTimer.current = setTimeout(() => setRevealedKeys([]), REVEAL_TIMEOUT_MS);
  };

  const isRevealed = (id: number) => revealedKeys.includes(id);

  const toggleKey = (id: number) => {
    if (isRevealed(id)) {
      setRevealedKeys((prev) => prev.filter((x) => x !== id));
      return;
    }
    setRevealedKeys((prev) => [...prev, id]);
    scheduleRehide();
  };

  const allRevealed = visibleLicenses.length > 0 && revealedKeys.length === visibleLicenses.length;

  const toggleAllKeys = () => {
    if (allRevealed) {
      setRevealedKeys([]);
      return;
    }
    setRevealedKeys(visibleLicenses.map((l) => l.id));
    scheduleRehide();
  };

  return (
    <div className="space-y-6 max-w-7xl mx-auto">
      {/* Page Header */}
      <div className="flex flex-wrap items-center justify-between gap-4 pb-4 border-b border-neutral-200">
        <div>
          <h1 className="text-xl font-bold tracking-tight text-neutral-900">EA Licenses</h1>
          <p className="text-xs text-neutral-500 mt-0.5">
            Cryptographically signed HMAC-SHA256 licenses with flexible daily/monthly/yearly terms
          </p>
        </div>
        <div className="flex items-center gap-2">
          {visibleLicenses.length > 0 && (
            <button
              onClick={toggleAllKeys}
              aria-pressed={allRevealed}
              className="px-3 py-2 border border-neutral-300 hover:border-neutral-900 text-neutral-800 text-xs font-medium rounded-lg transition-colors bg-white"
            >
              {allRevealed ? 'Sembunyikan semua key' : 'Tampilkan semua key'}
            </button>
          )}
          <button
            onClick={() => setShowModal(true)}
            className="px-4 py-2 bg-neutral-900 hover:bg-neutral-800 text-white text-xs font-medium rounded-lg transition-colors inline-flex items-center gap-2"
          >
            <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" strokeWidth="2" viewBox="0 0 24 24">
              <path d="M12 5v14M5 12h14" />
            </svg>
            Issue New License
          </button>
        </div>
      </div>

      {/* License Distribution Status Tabs (Relocated from Home) */}
      <div className="flex flex-wrap items-center justify-between gap-3 bg-white border border-neutral-200 rounded-xl p-3">
        <div className="flex flex-wrap items-center gap-2">
          {[
            { id: 'all', label: 'All Licenses', count: counts?.all },
            { id: 'active', label: 'Active', count: counts?.active },
            { id: 'expiring', label: 'Expiring Soon (≤7d)', count: counts?.expiring },
            { id: 'suspended', label: 'Suspended', count: counts?.suspended },
            { id: 'revoked', label: 'Revoked', count: counts?.revoked },
            { id: 'expired', label: 'Expired', count: counts?.expired },
          ].map((tab) => (
            <button
              key={tab.id}
              onClick={() => setFilterStatus(tab.id)}
              className={`px-3 py-1.5 rounded-lg text-xs font-medium inline-flex items-center gap-2 transition-colors ${
                filterStatus === tab.id
                  ? 'bg-neutral-900 text-white'
                  : 'bg-neutral-50 border border-neutral-200 text-neutral-700 hover:bg-neutral-100 hover:text-neutral-900'
              }`}
            >
              <span>{tab.label}</span>
              <span
                className={`px-1.5 py-0.5 rounded text-[10px] font-mono ${
                  filterStatus === tab.id
                    ? 'bg-neutral-800 text-neutral-200'
                    : 'bg-white border border-neutral-200 text-neutral-600'
                }`}
              >
                {tab.count ?? '—'}
              </span>
            </button>
          ))}
        </div>

        <span className="text-[11px] font-mono text-neutral-400 px-2">
          {visibleLicenses.length} dari {counts?.all ?? '—'} ditampilkan
        </span>
      </div>

      {/* Main Table Card */}
      <div className="bg-white border border-neutral-200 rounded-xl overflow-hidden shadow-none">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-neutral-50 text-neutral-500 font-semibold uppercase tracking-wider border-b border-neutral-200">
              <tr>
                <th className="px-5 py-3.5">ID</th>
                <th className="px-5 py-3.5">Account / Client</th>
                <th className="px-5 py-3.5">License Key</th>
                <th className="px-5 py-3.5">Duration</th>
                <th className="px-5 py-3.5">Status</th>
                <th className="px-5 py-3.5">Expires At</th>
                <th className="px-5 py-3.5 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-neutral-100 text-neutral-800">
              {loading ? (
                <tr>
                  <td colSpan={7} className="px-5 py-8 text-center text-neutral-400 font-mono">
                    Loading licenses...
                  </td>
                </tr>
              ) : visibleLicenses.length ? (
                visibleLicenses.map((lic) => {
                  const rawKey = lic.key ?? '';
                  return (
                    <tr key={lic.id} className="hover:bg-neutral-50/70 transition-colors">
                      <td className="px-5 py-3.5 font-mono text-neutral-500">#{lic.id}</td>
                      <td className="px-5 py-3.5">
                        {/* Resolved by the server: the account number and the client
                            name, instead of an internal id that identified nobody. */}
                        <div className="font-mono font-bold text-neutral-900">
                          Acc {lic.account_number ?? `#${lic.account_id}`}
                        </div>
                        <div className="text-[10px] text-neutral-400">
                          {lic.client_name ?? 'Tanpa klien'}
                          {lic.broker_server ? ` · ${lic.broker_server}` : ''}
                        </div>
                        <button
                          onClick={() => toggleTerminals(lic.id)}
                          title="Lihat terminal yang memakai lisensi ini"
                          className="text-[10px] text-neutral-400 hover:text-neutral-900 transition-colors text-left"
                        >
                          {openTerminals === lic.id && terminals
                            ? `Terminal: ${terminals.used} / ${terminals.max_activations} terpakai`
                            : `Batas ${lic.max_activations} terminal · lihat`}
                        </button>
                      </td>
                      <td className="px-5 py-3.5">
                        <div className="flex items-center gap-2">
                          <span className="font-mono text-[11px] text-neutral-800 bg-neutral-100 px-2 py-0.5 rounded border border-neutral-200">
                            {isRevealed(lic.id) ? rawKey : maskLicenseKey(rawKey)}
                          </span>
                          <button
                            onClick={() => toggleKey(lic.id)}
                            aria-pressed={isRevealed(lic.id)}
                            aria-label={
                              isRevealed(lic.id)
                                ? `Sembunyikan license key lisensi ${lic.id}`
                                : `Tampilkan license key lisensi ${lic.id}`
                            }
                            title="Tampilkan / sembunyikan (otomatis tersembunyi 20 detik)"
                            className="p-1 rounded text-neutral-400 hover:text-neutral-900 transition-colors"
                          >
                            {isRevealed(lic.id) ? (
                              <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" strokeWidth="2" viewBox="0 0 24 24">
                                <path d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94" />
                                <path d="M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19" />
                                <path d="M14.12 14.12a3 3 0 1 1-4.24-4.24" />
                                <line x1="1" y1="1" x2="23" y2="23" />
                              </svg>
                            ) : (
                              <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" strokeWidth="2" viewBox="0 0 24 24">
                                <path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z" />
                                <circle cx="12" cy="12" r="3" />
                              </svg>
                            )}
                          </button>
                          <button
                            onClick={() => copyToClipboard(rawKey, lic.id)}
                            title="Copy License Key (lengkap, tanpa perlu ditampilkan)"
                          >
                            {copiedId === lic.id ? (
                              <svg className="w-3.5 h-3.5 text-neutral-900" fill="none" stroke="currentColor" strokeWidth="2" viewBox="0 0 24 24">
                                <polyline points="20 6 9 17 4 12" />
                              </svg>
                            ) : (
                              <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" strokeWidth="2" viewBox="0 0 24 24">
                                <rect width="14" height="14" x="8" y="8" rx="2" ry="2" />
                                <path d="M4 16c-1.1 0-2-.9-2-2V4c0-1.1.9-2 2-2h10c1.1 0 2 .9 2 2" />
                              </svg>
                            )}
                          </button>
                        </div>
                      </td>
                      <td className="px-5 py-3.5 font-mono text-neutral-600 capitalize">
                        {lic.duration_value} {lic.duration_type}
                      </td>
                      <td className="px-5 py-3.5">{getStatusBadge(lic.status)}</td>
                      <td className="px-5 py-3.5 font-mono text-neutral-600">
                        {formatWIB(lic.expires_at, false)}
                      </td>
                      <td className="px-5 py-3.5 text-right">
                        <div className="inline-flex items-center gap-1.5">
                          {lic.status !== 'active' && (
                            <button
                              onClick={() => updateStatus(lic.id, 'active')}
                              className="px-2 py-0.5 border border-neutral-300 hover:border-neutral-900 rounded text-[11px] font-medium text-neutral-800 bg-white"
                            >
                              Activate
                            </button>
                          )}
                          {lic.status === 'active' && (
                            <button
                              onClick={() => updateStatus(lic.id, 'suspended')}
                              className="px-2 py-0.5 border border-neutral-300 hover:border-neutral-900 rounded text-[11px] font-medium text-neutral-700 bg-white"
                            >
                              Suspend
                            </button>
                          )}
                          {lic.status !== 'revoked' && (
                            <button
                              onClick={() => updateStatus(lic.id, 'revoked')}
                              className="px-2 py-0.5 border border-neutral-300 hover:border-neutral-900 rounded text-[11px] font-medium text-neutral-500 bg-white"
                            >
                              Revoke
                            </button>
                          )}
                          <button
                            onClick={() => setShowRenewModal(lic.id)}
                            className="px-2 py-0.5 bg-neutral-900 hover:bg-neutral-800 text-white rounded text-[11px] font-medium transition-colors"
                          >
                            Renew
                          </button>
                          <button
                            onClick={() => handleDelete(lic.id)}
                            className="px-2 py-0.5 text-neutral-400 hover:text-neutral-900 text-[11px]"
                          >
                            ✕
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })
              ) : (
                <tr>
                  <td colSpan={7} className="px-5 py-10 text-center text-neutral-400 font-mono">
                    No license keys found. Click &quot;Issue New License&quot; to provision one.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Terminal panel, shown for whichever row was expanded.
          It sits below the table rather than inside a colspan row so the table
          markup stays a plain 1:1 map -- a second <tr> per licence would mean
          wrapping every row in a fragment just for this. */}
      {openTerminals !== null && terminals && (
        <div className="bg-white border border-neutral-200 rounded-xl p-5">
          <div className="flex flex-wrap items-center justify-between gap-3 pb-3 mb-4 border-b border-neutral-100">
            <div>
              <h3 className="text-sm font-bold text-neutral-900">Terminal Terdaftar</h3>
              <p className="text-xs text-neutral-500 mt-0.5">
                <span className="font-mono">{terminals.used} / {terminals.max_activations}</span>{' '}
                slot terpakai untuk lisensi #{terminals.license_id}
              </p>
            </div>
            <div className="flex items-center gap-2">
              <label className="text-[11px] font-mono text-neutral-500" htmlFor={`limit-${terminals.license_id}`}>
                Batas
              </label>
              <input
                id={`limit-${terminals.license_id}`}
                type="number"
                min={1}
                max={100}
                defaultValue={terminals.max_activations}
                disabled={terminalBusy === terminals.license_id}
                onBlur={(e) => {
                  const next = Number(e.target.value);
                  if (next >= 1 && next <= 100 && next !== terminals.max_activations) {
                    setActivationLimit(terminals.license_id, next);
                  }
                }}
                className="w-16 px-2 py-1 text-xs font-mono border border-neutral-300 rounded-lg bg-white"
              />
              {terminals.used > 0 && (
                <button
                  onClick={() => releaseAllTerminals(terminals.license_id)}
                  disabled={terminalBusy === terminals.license_id}
                  className="px-2.5 py-1 border border-neutral-300 hover:border-neutral-900 text-neutral-700 text-[11px] font-medium rounded-lg transition-colors disabled:opacity-50"
                >
                  Lepas semua
                </button>
              )}
              <button
                onClick={() => toggleTerminals(terminals.license_id)}
                className="px-2.5 py-1 text-[11px] font-mono text-neutral-400 hover:text-neutral-900 transition-colors"
              >
                Tutup
              </button>
            </div>
          </div>

          {terminalError && (
            <p className="mb-3 p-2.5 border border-red-300 bg-red-50 rounded-lg text-xs text-red-800">
              {terminalError}
            </p>
          )}

          {terminals.activations.length === 0 ? (
            <p className="p-4 border border-neutral-100 rounded-lg bg-neutral-50/50 text-center text-xs text-neutral-500 font-mono">
              Belum ada terminal yang pernah memakai lisensi ini.
            </p>
          ) : (
            <div className="space-y-2">
              {terminals.activations.map((t) => (
                <div
                  key={t.id}
                  className="flex flex-wrap items-center justify-between gap-3 text-xs rounded-lg border border-neutral-200 bg-neutral-50 px-3.5 py-2.5"
                >
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <span className="px-1.5 py-0.5 font-mono text-[10px] rounded bg-neutral-200 text-neutral-700">
                        {t.platform.toUpperCase()}
                      </span>
                      <span className="font-mono text-neutral-800" title={t.terminal_id}>
                        {t.terminal_id.slice(0, 16)}…
                      </span>
                    </div>
                    <p className="text-[11px] text-neutral-500 font-mono mt-0.5">
                      pertama {formatWIB(t.first_seen_at, false)} · terakhir{' '}
                      {formatWIB(t.last_seen_at, false)}
                    </p>
                  </div>
                  <button
                    onClick={() => releaseTerminal(terminals.license_id, t.id)}
                    disabled={terminalBusy === t.id}
                    title="Bebaskan slot terminal ini, misalnya klien reinstall Windows atau pindah VPS"
                    className="px-2.5 py-1 bg-white border border-neutral-300 hover:border-neutral-900 text-neutral-800 text-[11px] font-medium rounded-lg transition-colors disabled:opacity-50"
                  >
                    {terminalBusy === t.id ? 'Membebaskan…' : 'Lepas'}
                  </button>
                </div>
              ))}
            </div>
          )}

          <p className="mt-4 pt-3 border-t border-neutral-100 text-[11px] text-neutral-500 font-mono">
            ID terminal dihitung EA dari data folder + server broker, jadi reinstall Windows,
            ganti username Windows, atau pindah VPS akan menghasilkan ID baru. Lepas slot lama
            agar klien bisa masuk lagi. Batas yang diturunkan tidak mencabut terminal yang sudah
            terdaftar.
          </p>
        </div>
      )}

      {/* Issue License Modal */}
      {showModal && (
        <div className="fixed inset-0 bg-neutral-900/40 backdrop-blur-xs flex items-center justify-center p-4 z-50">
          <div className="bg-white border border-neutral-900 rounded-xl p-6 max-w-md w-full shadow-none">
            <div className="flex items-center justify-between pb-3 mb-4 border-b border-neutral-100">
              <h3 className="text-sm font-bold text-neutral-900">Issue License Key</h3>
              <button
                onClick={() => setShowModal(false)}
                className="text-neutral-400 hover:text-neutral-900 text-sm font-mono"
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

            <form onSubmit={handleSubmit} className="space-y-4">
              <div>
                <label className="block text-xs font-medium text-neutral-700 uppercase tracking-wider mb-1.5">
                  Target Trading Account
                </label>
                <Select
                  required
                  searchable
                  searchPlaceholder="Cari nomor akun atau broker..."
                  placeholder="Select an account..."
                  value={formData.account_id}
                  onChange={(val) => {
                    setIssueError(null);
                    setFormData({ ...formData, account_id: val });
                  }}
                  options={accounts.map((acc) => ({
                    value: String(acc.id),
                    label: `Acc #${acc.account_number}`,
                    sublabel: acc.broker_server,
                    badge: acc.account_type?.toUpperCase() || 'MT4',
                  }))}
                />
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-medium text-neutral-700 uppercase tracking-wider mb-1.5">
                    Duration Unit
                  </label>
                  <Select
                    value={formData.duration_type}
                    onChange={(val) => setFormData({ ...formData, duration_type: val })}
                    options={[
                      { value: 'daily', label: 'Daily (Days)' },
                      { value: 'monthly', label: 'Monthly (Months)' },
                      { value: 'yearly', label: 'Yearly (Years)' },
                    ]}
                  />
                </div>

                <div>
                  <label className="block text-xs font-medium text-neutral-700 uppercase tracking-wider mb-1.5">
                    Duration Value
                  </label>
                  <input
                    type="number"
                    min="1"
                    required
                    className="w-full px-3 py-2 text-xs bg-white border border-neutral-300 rounded-lg text-neutral-900 focus:outline-none focus:border-neutral-900"
                    value={formData.duration_value}
                    onChange={(e) =>
                      setFormData({ ...formData, duration_value: parseInt(e.target.value, 10) || 1 })
                    }
                  />
                </div>
              </div>

              <div className="p-3 border border-neutral-200 rounded-lg bg-neutral-50 text-[11px] text-neutral-600 font-mono">
                Key will be cryptographically generated (`sk_live_...`) with automated 24-hour grace tolerance.
              </div>

              {/* Button Pair Pattern */}
              <div className="flex items-center justify-end gap-3 pt-4 border-t border-neutral-100 mt-5">
                <button
                  type="button"
                  onClick={() => setShowModal(false)}
                  className="px-4 py-2 border border-neutral-300 hover:border-neutral-900 text-neutral-700 text-xs font-medium rounded-lg transition-colors"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={issueSubmitting}
                  className={`px-4 py-2 bg-neutral-900 hover:bg-neutral-800 text-white text-xs font-medium rounded-lg transition-colors flex items-center gap-2 ${
                    issueSubmitting ? 'opacity-60 cursor-not-allowed' : ''
                  }`}
                >
                  {issueSubmitting ? 'Generating...' : 'Generate & Activate'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Renew License Modal */}
      {showRenewModal && (
        <div className="fixed inset-0 bg-neutral-900/40 backdrop-blur-xs flex items-center justify-center p-4 z-50">
          <div className="bg-white border border-neutral-900 rounded-xl p-6 max-w-md w-full shadow-none">
            <div className="flex items-center justify-between pb-3 mb-4 border-b border-neutral-100">
              <h3 className="text-sm font-bold text-neutral-900">
                Renew License #{showRenewModal}
              </h3>
              <button
                onClick={() => setShowRenewModal(null)}
                className="text-neutral-400 hover:text-neutral-900 text-sm font-mono"
              >
                ✕
              </button>
            </div>

            {/* Inline Error Banner */}
            {renewError && (
              <div className="mb-4 p-3 border border-neutral-900 bg-neutral-50 rounded-lg text-xs text-neutral-900 flex items-start justify-between gap-2">
                <div className="flex items-start gap-2">
                  <span className="font-bold shrink-0">!</span>
                  <span>{renewError}</span>
                </div>
                <button
                  type="button"
                  onClick={() => setRenewError(null)}
                  className="text-neutral-400 hover:text-neutral-900 text-xs px-1"
                >
                  ✕
                </button>
              </div>
            )}

            <form onSubmit={handleRenew} className="space-y-4">
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-medium text-neutral-700 uppercase tracking-wider mb-1.5">
                    Extension Unit
                  </label>
                  <Select
                    value={renewData.duration_type}
                    onChange={(val) => {
                      setRenewError(null);
                      setRenewData({ ...renewData, duration_type: val });
                    }}
                    options={[
                      { value: 'daily', label: 'Daily (Days)' },
                      { value: 'monthly', label: 'Monthly (Months)' },
                      { value: 'yearly', label: 'Yearly (Years)' },
                    ]}
                  />
                </div>

                <div>
                  <label className="block text-xs font-medium text-neutral-700 uppercase tracking-wider mb-1.5">
                    Extension Value
                  </label>
                  <input
                    type="number"
                    min="1"
                    required
                    className="w-full px-3 py-2 text-xs bg-white border border-neutral-300 rounded-lg text-neutral-900 focus:outline-none focus:border-neutral-900"
                    value={renewData.duration_value}
                    onChange={(e) => {
                      setRenewError(null);
                      setRenewData({ ...renewData, duration_value: parseInt(e.target.value, 10) || 1 });
                    }}
                  />
                </div>
              </div>

              {/* Button Pair Pattern */}
              <div className="flex items-center justify-end gap-3 pt-4 border-t border-neutral-100 mt-5">
                <button
                  type="button"
                  onClick={() => setShowRenewModal(null)}
                  className="px-4 py-2 border border-neutral-300 hover:border-neutral-900 text-neutral-700 text-xs font-medium rounded-lg transition-colors"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={renewSubmitting}
                  className={`px-4 py-2 bg-neutral-900 hover:bg-neutral-800 text-white text-xs font-medium rounded-lg transition-colors flex items-center gap-2 ${
                    renewSubmitting ? 'opacity-60 cursor-not-allowed' : ''
                  }`}
                >
                  {renewSubmitting ? 'Extending...' : 'Extend Term'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
