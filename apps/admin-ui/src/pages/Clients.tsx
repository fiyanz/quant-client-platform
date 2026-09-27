import { useState, useEffect } from 'react';
import { api } from '../api/client';
import { useConfirm } from '../components/ConfirmDialog';

export function Clients() {
  const [clients, setClients] = useState<any[]>([]);
  const confirm = useConfirm();
  const [showModal, setShowModal] = useState(false);
  const [formData, setFormData] = useState({ name: '', contact: '' });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    fetchClients();
  }, []);

  const fetchClients = async () => {
    try {
      setLoading(true);
      const data = await api.get<any[]>('/admin/clients');
      setClients(data || []);
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await api.post('/admin/clients', formData);
      setShowModal(false);
      setFormData({ name: '', contact: '' });
      fetchClients();
    } catch (err: any) {
      setError(err.message || 'Gagal menambahkan klien.');
    } finally {
      setSubmitting(false);
    }
  };

  const handleDelete = async (id: number) => {
    const ok = await confirm({
      title: 'Hapus klien ini?',
      body: 'Akun dan lisensi yang tertaut ke klien ini ikut terhapus. Tindakan ini tidak bisa dibatalkan.',
      confirmLabel: 'Hapus',
      variant: 'destructive',
    });
    if (!ok) return;
    try {
      await api.delete(`/admin/clients/${id}`);
      fetchClients();
    } catch (err) {
      console.error(err);
    }
  };

  return (
    <div className="space-y-6 max-w-7xl mx-auto">
      {/* Page Header */}
      <div className="flex flex-wrap items-center justify-between gap-4 pb-4 border-b border-neutral-200">
        <div>
          <h1 className="text-xl font-bold tracking-tight text-neutral-900">Clients</h1>
          <p className="text-xs text-neutral-500 mt-0.5">
            Registered traders and account owners utilizing the EA cluster
          </p>
        </div>
        <button
          onClick={() => setShowModal(true)}
          className="px-4 py-2 bg-neutral-900 hover:bg-neutral-800 text-white text-xs font-medium rounded-lg transition-colors inline-flex items-center gap-2"
        >
          <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" strokeWidth="2" viewBox="0 0 24 24">
            <path d="M12 5v14M5 12h14" />
          </svg>
          Add New Client
        </button>
      </div>

      {/* Main Table Card */}
      <div className="bg-white border border-neutral-200 rounded-xl overflow-hidden shadow-none">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-neutral-50 text-neutral-500 font-semibold uppercase tracking-wider border-b border-neutral-200">
              <tr>
                <th className="px-5 py-3.5">ID</th>
                <th className="px-5 py-3.5">Full Name</th>
                <th className="px-5 py-3.5">Contact Details</th>
                <th className="px-5 py-3.5">Registered</th>
                <th className="px-5 py-3.5 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-neutral-100 text-neutral-800">
              {loading ? (
                <tr>
                  <td colSpan={5} className="px-5 py-8 text-center text-neutral-400 font-mono">
                    Loading clients...
                  </td>
                </tr>
              ) : clients.length ? (
                clients.map((client) => (
                  <tr key={client.id} className="hover:bg-neutral-50/70 transition-colors">
                    <td className="px-5 py-3.5 font-mono text-neutral-500">#{client.id}</td>
                    <td className="px-5 py-3.5 font-semibold text-neutral-900">{client.name}</td>
                    <td className="px-5 py-3.5 text-neutral-600">{client.contact}</td>
                    <td className="px-5 py-3.5 text-neutral-500 font-mono">
                      {new Date(client.created_at).toLocaleDateString()}
                    </td>
                    <td className="px-5 py-3.5 text-right">
                      <button
                        onClick={() => handleDelete(client.id)}
                        className="px-2.5 py-1 border border-neutral-200 hover:border-neutral-900 text-neutral-700 hover:text-neutral-900 rounded-md text-[11px] font-medium transition-colors bg-white"
                      >
                        Delete
                      </button>
                    </td>
                  </tr>
                ))
              ) : (
                <tr>
                  <td colSpan={5} className="px-5 py-10 text-center text-neutral-400 font-mono">
                    No clients registered yet. Click &quot;Add New Client&quot; to onboard.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Add Client Modal */}
      {showModal && (
        <div className="fixed inset-0 bg-neutral-900/40 backdrop-blur-xs flex items-center justify-center p-4 z-50">
          <div className="bg-white border border-neutral-900 rounded-xl p-6 max-w-md w-full shadow-none">
            <div className="flex items-center justify-between pb-3 mb-4 border-b border-neutral-100">
              <h3 className="text-sm font-bold text-neutral-900">Add New Client</h3>
              <button
                onClick={() => setShowModal(false)}
                className="text-neutral-400 hover:text-neutral-900 text-sm font-mono"
              >
                ✕
              </button>
            </div>

            {/* Inline Error Banner */}
            {error && (
              <div className="mb-4 p-3 border border-neutral-900 bg-neutral-50 rounded-lg text-xs text-neutral-900 flex items-start justify-between gap-2">
                <div className="flex items-start gap-2">
                  <span className="font-bold shrink-0">!</span>
                  <span>{error}</span>
                </div>
                <button
                  type="button"
                  onClick={() => setError(null)}
                  className="text-neutral-400 hover:text-neutral-900 text-xs px-1"
                >
                  ✕
                </button>
              </div>
            )}

            <form onSubmit={handleSubmit} className="space-y-4">
              <div>
                <label className="block text-xs font-medium text-neutral-700 uppercase tracking-wider mb-1.5">
                  Client Name
                </label>
                <input
                  type="text"
                  required
                  placeholder="e.g. Budi Santoso"
                  className="w-full px-3 py-2 text-xs bg-white border border-neutral-300 rounded-lg text-neutral-900 focus:outline-none focus:border-neutral-900"
                  value={formData.name}
                  onChange={(e) => {
                    setError(null);
                    setFormData({ ...formData, name: e.target.value });
                  }}
                />
              </div>

              <div>
                <label className="block text-xs font-medium text-neutral-700 uppercase tracking-wider mb-1.5">
                  Contact Info (Email / Telegram / WhatsApp)
                </label>
                <input
                  type="text"
                  required
                  placeholder="e.g. budi@gmail.com / @budi_trader"
                  className="w-full px-3 py-2 text-xs bg-white border border-neutral-300 rounded-lg text-neutral-900 focus:outline-none focus:border-neutral-900"
                  value={formData.contact}
                  onChange={(e) => {
                    setError(null);
                    setFormData({ ...formData, contact: e.target.value });
                  }}
                />
              </div>

              {/* Button Pair Pattern in Modal */}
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
                  {submitting ? 'Saving...' : 'Save Client'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
