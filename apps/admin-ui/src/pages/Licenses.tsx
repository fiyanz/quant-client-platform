import { useState, useEffect } from 'react';
import { api } from '../api/client';

export function Licenses() {
  const [licenses, setLicenses] = useState<any[]>([]);
  const [accounts, setAccounts] = useState<any[]>([]);
  const [showModal, setShowModal] = useState(false);
  const [showRenewModal, setShowRenewModal] = useState<number | null>(null);
  
  const [formData, setFormData] = useState({ account_id: '', duration_type: 'monthly', duration_value: 1 });
  const [renewData, setRenewData] = useState({ duration_type: 'monthly', duration_value: 1 });
  const [filterStatus, setFilterStatus] = useState('all');

  useEffect(() => {
    fetchLicenses();
    fetchAccounts();
  }, [filterStatus]);

  const fetchLicenses = async () => {
    try {
      let url = '/admin/licenses';
      if (filterStatus !== 'all') url += `?status=${filterStatus}`;
      const data = await api.get<any[]>(url);
      setLicenses(data || []);
    } catch (err) { console.error(err); }
  };

  const fetchAccounts = async () => {
    try {
      const data = await api.get<any[]>('/admin/accounts');
      setAccounts(data || []);
    } catch (err) { console.error(err); }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await api.post('/admin/licenses', {
        account_id: parseInt(formData.account_id, 10),
        duration_type: formData.duration_type,
        duration_value: parseInt(formData.duration_value.toString(), 10)
      });
      setShowModal(false);
      fetchLicenses();
    } catch (err) { console.error(err); }
  };

  const handleRenew = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!showRenewModal) return;
    try {
      await api.post(`/admin/licenses/${showRenewModal}/renew`, {
        duration_type: renewData.duration_type,
        duration_value: parseInt(renewData.duration_value.toString(), 10)
      });
      setShowRenewModal(null);
      fetchLicenses();
    } catch (err) { console.error(err); }
  };

  const updateStatus = async (id: number, status: string) => {
    try {
      await api.patch(`/admin/licenses/${id}`, { status });
      fetchLicenses();
    } catch (err) { console.error(err); }
  };

  const getStatusBadge = (status: string) => {
    const colors: Record<string, string> = {
      active: 'bg-emerald-500',
      suspended: 'bg-amber-500',
      revoked: 'bg-red-500',
      expired: 'bg-slate-500'
    };
    return <span className={`inline-block px-2 py-1 text-xs font-semibold rounded-none ${colors[status] || 'bg-slate-500'}`}>{status}</span>;
  };

  return (
    <div className="space-y-6">
      <div className="flex justify-between items-center">
        <h1 className="text-2xl font-bold">Licenses</h1>
        <button onClick={() => setShowModal(true)} className="bg-blue-500 hover:bg-blue-600 px-4 py-2 text-white font-medium rounded-none">Issue License</button>
      </div>

      <div className="bg-slate-700 p-4 border border-slate-600 rounded-none">
        <label className="block text-xs font-medium text-slate-400 mb-1">Filter by Status</label>
        <select 
          className="px-3 py-1.5 bg-slate-800 border border-slate-600 rounded-none text-sm focus:outline-none focus:border-blue-500"
          value={filterStatus} onChange={e => setFilterStatus(e.target.value)}
        >
          <option value="all">All</option>
          <option value="active">Active</option>
          <option value="suspended">Suspended</option>
          <option value="revoked">Revoked</option>
          <option value="expired">Expired</option>
        </select>
      </div>

      <div className="bg-slate-700 border border-slate-600 rounded-none overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="bg-slate-800 text-slate-400">
            <tr>
              <th className="px-4 py-3 border-b border-slate-600">ID</th>
              <th className="px-4 py-3 border-b border-slate-600">Account</th>
              <th className="px-4 py-3 border-b border-slate-600">Key</th>
              <th className="px-4 py-3 border-b border-slate-600">Status</th>
              <th className="px-4 py-3 border-b border-slate-600">Expires</th>
              <th className="px-4 py-3 border-b border-slate-600 text-right">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-600">
            {licenses.map(lic => (
              <tr key={lic.id} className="hover:bg-slate-600">
                <td className="px-4 py-3">{lic.id}</td>
                <td className="px-4 py-3">{lic.account?.account_number || 'Unknown'}</td>
                <td className="px-4 py-3 font-mono text-xs">{lic.license_key ? `sk_...${lic.license_key.slice(-4)}` : 'N/A'}</td>
                <td className="px-4 py-3">{getStatusBadge(lic.status)}</td>
                <td className="px-4 py-3">{new Date(lic.expires_at).toLocaleDateString()}</td>
                <td className="px-4 py-3 text-right space-x-2">
                  {lic.status !== 'active' && <button onClick={() => updateStatus(lic.id, 'active')} className="text-emerald-500 hover:text-emerald-400 rounded-none">Activate</button>}
                  {lic.status === 'active' && <button onClick={() => updateStatus(lic.id, 'suspended')} className="text-amber-500 hover:text-amber-400 rounded-none">Suspend</button>}
                  {lic.status !== 'revoked' && <button onClick={() => updateStatus(lic.id, 'revoked')} className="text-red-500 hover:text-red-400 rounded-none">Revoke</button>}
                  <button onClick={() => setShowRenewModal(lic.id)} className="text-blue-500 hover:text-blue-400 rounded-none">Renew</button>
                </td>
              </tr>
            ))}
            {licenses.length === 0 && <tr><td colSpan={6} className="px-4 py-8 text-center text-slate-400">No licenses found.</td></tr>}
          </tbody>
        </table>
      </div>

      {showModal && (
        <div className="fixed inset-0 bg-black/50 flex items-center justify-center p-4 z-50">
          <div className="bg-slate-700 border border-slate-600 w-full max-w-md p-6 rounded-none shadow-2xl">
            <h2 className="text-xl font-bold mb-4">Issue License</h2>
            <form onSubmit={handleSubmit} className="space-y-4">
              <div>
                <label className="block text-sm font-medium mb-1">Account</label>
                <select required className="w-full px-3 py-2 bg-slate-800 border border-slate-600 rounded-none" value={formData.account_id} onChange={e => setFormData({...formData, account_id: e.target.value})}>
                  <option value="">Select an account</option>
                  {accounts.map(a => <option key={a.id} value={a.id}>{a.account_number} ({a.client?.name})</option>)}
                </select>
              </div>
              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="block text-sm font-medium mb-1">Duration Type</label>
                  <select className="w-full px-3 py-2 bg-slate-800 border border-slate-600 rounded-none" value={formData.duration_type} onChange={e => setFormData({...formData, duration_type: e.target.value})}>
                    <option value="daily">Daily</option>
                    <option value="monthly">Monthly</option>
                    <option value="yearly">Yearly</option>
                  </select>
                </div>
                <div>
                  <label className="block text-sm font-medium mb-1">Duration Value</label>
                  <input type="number" min="1" required className="w-full px-3 py-2 bg-slate-800 border border-slate-600 rounded-none" value={formData.duration_value} onChange={e => setFormData({...formData, duration_value: parseInt(e.target.value) || 1})} />
                </div>
              </div>
              <div className="flex justify-end space-x-3 pt-4">
                <button type="button" onClick={() => setShowModal(false)} className="px-4 py-2 bg-slate-600 hover:bg-slate-500 rounded-none">Cancel</button>
                <button type="submit" className="px-4 py-2 bg-blue-500 hover:bg-blue-600 text-white rounded-none">Issue</button>
              </div>
            </form>
          </div>
        </div>
      )}

      {showRenewModal && (
        <div className="fixed inset-0 bg-black/50 flex items-center justify-center p-4 z-50">
          <div className="bg-slate-700 border border-slate-600 w-full max-w-md p-6 rounded-none shadow-2xl">
            <h2 className="text-xl font-bold mb-4">Renew License</h2>
            <form onSubmit={handleRenew} className="space-y-4">
              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="block text-sm font-medium mb-1">Duration Type</label>
                  <select className="w-full px-3 py-2 bg-slate-800 border border-slate-600 rounded-none" value={renewData.duration_type} onChange={e => setRenewData({...renewData, duration_type: e.target.value})}>
                    <option value="daily">Daily</option>
                    <option value="monthly">Monthly</option>
                    <option value="yearly">Yearly</option>
                  </select>
                </div>
                <div>
                  <label className="block text-sm font-medium mb-1">Duration Value</label>
                  <input type="number" min="1" required className="w-full px-3 py-2 bg-slate-800 border border-slate-600 rounded-none" value={renewData.duration_value} onChange={e => setRenewData({...renewData, duration_value: parseInt(e.target.value) || 1})} />
                </div>
              </div>
              <div className="flex justify-end space-x-3 pt-4">
                <button type="button" onClick={() => setShowRenewModal(null)} className="px-4 py-2 bg-slate-600 hover:bg-slate-500 rounded-none">Cancel</button>
                <button type="submit" className="px-4 py-2 bg-blue-500 hover:bg-blue-600 text-white rounded-none">Renew</button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
