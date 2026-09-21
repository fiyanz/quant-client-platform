import { useState, useEffect } from 'react';
import { api } from '../api/client';
import { Select } from '../components/Select';

export function Accounts() {
  const [accounts, setAccounts] = useState<any[]>([]);
  const [clients, setClients] = useState<any[]>([]);
  const [showModal, setShowModal] = useState(false);
  const [formData, setFormData] = useState({
    account_number: '',
    broker_server: '',
    account_type: 'real',
    client_id: '',
  });
  const [filterClient, setFilterClient] = useState('');
  const [filterVerified, setFilterVerified] = useState('all');
  const [loading, setLoading] = useState(true);
  const [modalError, setModalError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    fetchAccounts();
    fetchClients();
  }, [filterClient, filterVerified]);

  const fetchAccounts = async () => {
    try {
      setLoading(true);
      let url = '/admin/accounts';
      const params = new URLSearchParams();
      if (filterClient) params.append('client_id', filterClient);
      if (filterVerified !== 'all') {
        params.append('ib_verified', filterVerified === 'true' ? 'true' : 'false');
      }
      if (params.toString()) url += `?${params.toString()}`;
      const data = await api.get<any[]>(url);
      setAccounts(data || []);
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  const fetchClients = async () => {
    try {
      const data = await api.get<any[]>('/admin/clients');
      setClients(data || []);
    } catch (err) {
      console.error(err);
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setModalError(null);
    setSubmitting(true);
    try {
      await api.post('/admin/accounts', {
        account_number: formData.account_number.toString(),
        broker_server: formData.broker_server,
        account_type: formData.account_type,
        client_id: parseInt(formData.client_id, 10),
        ib_verified: false,
      });
      setShowModal(false);
      setFormData({ account_number: '', broker_server: '', account_type: 'real', client_id: '' });
      fetchAccounts();
    } catch (err: any) {
      setModalError(err.message || 'Gagal menambahkan akun.');
    } finally {
      setSubmitting(false);
    }
  };

  const toggleVerified = async (id: number, currentStatus: boolean) => {
    try {
      await api.put(`/admin/accounts/${id}`, { ib_verified: !currentStatus });
      fetchAccounts();
    } catch (err) {
      console.error(err);
    }
  };

  const handleDelete = async (id: number) => {
    if (confirm('Are you sure you want to delete this account?')) {
      try {
        await api.delete(`/admin/accounts/${id}`);
        fetchAccounts();
      } catch (err) {
        console.error(err);
      }
    }
  };

  return (
    <div className="space-y-6 max-w-7xl mx-auto">
      {/* Page Header */}
      <div className="flex flex-wrap items-center justify-between gap-4 pb-4 border-b border-neutral-200">
        <div>
          <h1 className="text-xl font-bold tracking-tight text-neutral-900">Trading Accounts</h1>
          <p className="text-xs text-neutral-500 mt-0.5">
            MetaTrader 4 accounts bounded to clients and Introducing Broker network
          </p>
        </div>
        <button
          onClick={() => setShowModal(true)}
          className="px-4 py-2 bg-neutral-900 hover:bg-neutral-800 text-white text-xs font-medium rounded-lg transition-colors inline-flex items-center gap-2"
        >
          <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" strokeWidth="2" viewBox="0 0 24 24">
            <path d="M12 5v14M5 12h14" />
          </svg>
          Register Account
        </button>
      </div>

      {/* Filter Toolbar */}
      <div className="bg-white border border-neutral-200 rounded-xl p-4 flex flex-wrap items-center gap-4 text-xs">
        <div className="flex items-center gap-2">
          <span className="font-semibold text-neutral-700 shrink-0">Filter Client:</span>
          <div className="w-48">
            <Select
              size="sm"
              searchable
              searchPlaceholder="Cari klien..."
              value={filterClient}
              onChange={(val) => setFilterClient(val)}
              options={[
                { value: '', label: 'All Clients' },
                ...clients.map((c) => ({
                  value: String(c.id),
                  label: c.name,
                  sublabel: `Client #${c.id}`,
                })),
              ]}
            />
          </div>
        </div>

        <div className="flex items-center gap-2">
          <span className="font-semibold text-neutral-700 shrink-0">IB Verification:</span>
          <div className="w-52">
            <Select
              size="sm"
              value={filterVerified}
              onChange={(val) => setFilterVerified(val)}
              options={[
                { value: 'all', label: 'All Status' },
                { value: 'true', label: 'Verified (Under IB)', badge: 'IB' },
                { value: 'false', label: 'Pending Verification', badge: 'PENDING' },
              ]}
            />
          </div>
        </div>
      </div>

      {/* Main Table Card */}
      <div className="bg-white border border-neutral-200 rounded-xl overflow-hidden shadow-none">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-neutral-50 text-neutral-500 font-semibold uppercase tracking-wider border-b border-neutral-200">
              <tr>
                <th className="px-5 py-3.5">Account #</th>
                <th className="px-5 py-3.5">Broker Server</th>
                <th className="px-5 py-3.5">Type</th>
                <th className="px-5 py-3.5">IB Status</th>
                <th className="px-5 py-3.5">Client ID</th>
                <th className="px-5 py-3.5">Created</th>
                <th className="px-5 py-3.5 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-neutral-100 text-neutral-800">
              {loading ? (
                <tr>
                  <td colSpan={7} className="px-5 py-8 text-center text-neutral-400 font-mono">
                    Loading accounts...
                  </td>
                </tr>
              ) : accounts.length ? (
                accounts.map((acc) => (
                  <tr key={acc.id} className="hover:bg-neutral-50/70 transition-colors">
                    <td className="px-5 py-3.5 font-mono font-bold text-neutral-900">
                      {acc.account_number}
                    </td>
                    <td className="px-5 py-3.5 font-mono text-neutral-600">{acc.broker_server}</td>
                    <td className="px-5 py-3.5">
                      <span className="inline-flex items-center px-2 py-0.5 rounded-full text-[10px] font-medium border border-neutral-300 bg-neutral-50 text-neutral-700 uppercase">
                        {acc.account_type}
                      </span>
                    </td>
                    <td className="px-5 py-3.5">
                      <button
                        onClick={() => toggleVerified(acc.id, acc.ib_verified)}
                        className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11px] font-medium border transition-colors ${
                          acc.ib_verified
                            ? 'border-neutral-900 bg-neutral-900 text-white'
                            : 'border-neutral-300 bg-white hover:border-neutral-900 text-neutral-700'
                        }`}
                      >
                        <span
                          className={`w-1.5 h-1.5 rounded-full ${
                            acc.ib_verified ? 'bg-white' : 'bg-neutral-400'
                          }`}
                        />
                        {acc.ib_verified ? 'Verified IB' : 'Pending (Click to Verify)'}
                      </button>
                    </td>
                    <td className="px-5 py-3.5 font-mono text-neutral-500">#{acc.client_id}</td>
                    <td className="px-5 py-3.5 text-neutral-500 font-mono">
                      {new Date(acc.created_at).toLocaleDateString()}
                    </td>
                    <td className="px-5 py-3.5 text-right">
                      <button
                        onClick={() => handleDelete(acc.id)}
                        className="px-2.5 py-1 border border-neutral-200 hover:border-neutral-900 text-neutral-700 hover:text-neutral-900 rounded-md text-[11px] font-medium transition-colors bg-white"
                      >
                        Delete
                      </button>
                    </td>
                  </tr>
                ))
              ) : (
                <tr>
                  <td colSpan={7} className="px-5 py-10 text-center text-neutral-400 font-mono">
                    No trading accounts found. Register a new account to begin.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Register Account Modal */}
      {showModal && (
        <div className="fixed inset-0 bg-neutral-900/40 backdrop-blur-xs flex items-center justify-center p-4 z-50">
          <div className="bg-white border border-neutral-900 rounded-xl p-6 max-w-md w-full shadow-none">
            <div className="flex items-center justify-between pb-3 mb-4 border-b border-neutral-100">
              <h3 className="text-sm font-bold text-neutral-900">Register Trading Account</h3>
              <button
                onClick={() => setShowModal(false)}
                className="text-neutral-400 hover:text-neutral-900 text-sm font-mono"
              >
                ✕
              </button>
            </div>

            {/* Inline Error Banner */}
            {modalError && (
              <div className="mb-4 p-3 border border-neutral-900 bg-neutral-50 rounded-lg text-xs text-neutral-900 flex items-start justify-between gap-2">
                <div className="flex items-start gap-2">
                  <span className="font-bold shrink-0">!</span>
                  <span>{modalError}</span>
                </div>
                <button
                  type="button"
                  onClick={() => setModalError(null)}
                  className="text-neutral-400 hover:text-neutral-900 text-xs px-1"
                >
                  ✕
                </button>
              </div>
            )}

            <form onSubmit={handleSubmit} className="space-y-4">
              <div>
                <label className="block text-xs font-medium text-neutral-700 uppercase tracking-wider mb-1.5">
                  Client Owner
                </label>
                <Select
                  required
                  searchable
                  searchPlaceholder="Cari nama atau ID klien..."
                  placeholder="Select a registered client..."
                  value={formData.client_id}
                  onChange={(val) => {
                    setModalError(null);
                    setFormData({ ...formData, client_id: val });
                  }}
                  options={clients.map((c) => ({
                    value: String(c.id),
                    label: c.name,
                    sublabel: `Client #${c.id}${c.contact ? ` • ${c.contact}` : ''}`,
                  }))}
                />
              </div>

              <div>
                <label className="block text-xs font-medium text-neutral-700 uppercase tracking-wider mb-1.5">
                  MT4 Account Number
                </label>
                <input
                  type="text"
                  required
                  placeholder="e.g. 12345678"
                  className="w-full px-3 py-2 text-xs bg-white border border-neutral-300 rounded-lg text-neutral-900 focus:outline-none focus:border-neutral-900 font-mono"
                  value={formData.account_number}
                  onChange={(e) => {
                    setModalError(null);
                    setFormData({ ...formData, account_number: e.target.value });
                  }}
                />
              </div>

              <div>
                <label className="block text-xs font-medium text-neutral-700 uppercase tracking-wider mb-1.5">
                  Broker Server Name
                </label>
                <input
                  type="text"
                  required
                  placeholder="e.g. ValburyAsia-Live / ICMarkets-Live01"
                  className="w-full px-3 py-2 text-xs bg-white border border-neutral-300 rounded-lg text-neutral-900 focus:outline-none focus:border-neutral-900 font-mono"
                  value={formData.broker_server}
                  onChange={(e) => {
                    setModalError(null);
                    setFormData({ ...formData, broker_server: e.target.value });
                  }}
                />
              </div>

              <div>
                <label className="block text-xs font-medium text-neutral-700 uppercase tracking-wider mb-1.5">
                  Account Type
                </label>
                <Select
                  value={formData.account_type}
                  onChange={(val) => setFormData({ ...formData, account_type: val })}
                  options={[
                    { value: 'real', label: 'Real Account', badge: 'REAL' },
                    { value: 'demo', label: 'Demo Account', badge: 'DEMO' },
                  ]}
                />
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
                  disabled={submitting}
                  className={`px-4 py-2 bg-neutral-900 hover:bg-neutral-800 text-white text-xs font-medium rounded-lg transition-colors flex items-center gap-2 ${
                    submitting ? 'opacity-60 cursor-not-allowed' : ''
                  }`}
                >
                  {submitting ? 'Saving...' : 'Save Account'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
