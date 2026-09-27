import { useState } from 'react';
import { api } from '../api/client';
import { formatWIB } from '../utils/date';
import { Select } from '../components/Select';
import { useApiResource } from '../hooks/useApiResource';

interface LicenseRow {
  id: number;
  account_id: number;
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

export function Licenses() {
  const [showModal, setShowModal] = useState(false);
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

  const licenses = licensesResource.data ?? [];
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

  const handleDelete = async (id: number) => {
    if (confirm('Permanently delete this license record?')) {
      try {
        await api.delete(`/admin/licenses/${id}`);
        fetchLicenses();
      } catch (err) {
        console.error(err);
      }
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

  const isExpiringSoon = (expiresAt: string) => {
    const now = new Date();
    const exp = new Date(expiresAt);
    const diffDays = (exp.getTime() - now.getTime()) / (1000 * 3600 * 24);
    return diffDays >= 0 && diffDays <= 7;
  };

  const allCount = licenses.length;
  const activeCount = licenses.filter((l) => l.status === 'active' && new Date(l.expires_at) > new Date()).length;
  const expiringCount = licenses.filter((l) => l.status === 'active' && isExpiringSoon(l.expires_at)).length;
  const suspendedCount = licenses.filter((l) => l.status === 'suspended').length;
  const revokedCount = licenses.filter((l) => l.status === 'revoked').length;
  const expiredCount = licenses.filter((l) => l.status === 'expired' || new Date(l.expires_at) <= new Date()).length;

  const filteredLicenses = licenses.filter((l) => {
    if (filterStatus === 'all') return true;
    if (filterStatus === 'active') return l.status === 'active' && new Date(l.expires_at) > new Date();
    if (filterStatus === 'expiring') return l.status === 'active' && isExpiringSoon(l.expires_at);
    if (filterStatus === 'suspended') return l.status === 'suspended';
    if (filterStatus === 'revoked') return l.status === 'revoked';
    if (filterStatus === 'expired') return l.status === 'expired' || new Date(l.expires_at) <= new Date();
    return true;
  });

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

      {/* License Distribution Status Tabs (Relocated from Home) */}
      <div className="flex flex-wrap items-center justify-between gap-3 bg-white border border-neutral-200 rounded-xl p-3">
        <div className="flex flex-wrap items-center gap-2">
          {[
            { id: 'all', label: 'All Licenses', count: allCount },
            { id: 'active', label: 'Active', count: activeCount },
            { id: 'expiring', label: 'Expiring Soon (≤7d)', count: expiringCount },
            { id: 'suspended', label: 'Suspended', count: suspendedCount },
            { id: 'revoked', label: 'Revoked', count: revokedCount },
            { id: 'expired', label: 'Expired', count: expiredCount },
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
                {tab.count}
              </span>
            </button>
          ))}
        </div>

        <span className="text-[11px] font-mono text-neutral-400 px-2">
          {filteredLicenses.length} of {allCount} displayed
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
              ) : filteredLicenses.length ? (
                filteredLicenses.map((lic) => {
                  const rawKey = lic.key ?? '';
                  return (
                    <tr key={lic.id} className="hover:bg-neutral-50/70 transition-colors">
                      <td className="px-5 py-3.5 font-mono text-neutral-500">#{lic.id}</td>
                      <td className="px-5 py-3.5">
                        <div className="font-mono font-bold text-neutral-900">
                          Acc #{lic.account_id}
                        </div>
                        <div className="text-[10px] text-neutral-400">Max Terminals: {lic.max_activations}</div>
                      </td>
                      <td className="px-5 py-3.5">
                        <div className="flex items-center gap-2">
                          <span className="font-mono text-[11px] text-neutral-800 bg-neutral-100 px-2 py-0.5 rounded border border-neutral-200">
                            {rawKey}
                          </span>
                          <button
                            onClick={() => copyToClipboard(rawKey, lic.id)}
                            className="p-1 rounded text-neutral-400 hover:text-neutral-900 transition-colors"
                            title="Copy License Key"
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
