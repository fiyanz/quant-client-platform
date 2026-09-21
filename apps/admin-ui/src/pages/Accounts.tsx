import { useState, useEffect } from 'react';
import { api } from '../api/client';

export function Accounts() {
  const [accounts, setAccounts] = useState<any[]>([]);
  const [clients, setClients] = useState<any[]>([]);
  const [showModal, setShowModal] = useState(false);
  const [formData, setFormData] = useState({ account_number: '', broker_server: '', account_type: 'real', client_id: '' });
  const [filterClient, setFilterClient] = useState('');
  const [filterVerified, setFilterVerified] = useState('all');

  useEffect(() => {
    fetchAccounts();
    fetchClients();
  }, [filterClient, filterVerified]);

  const fetchAccounts = async () => {
    try {
      let url = '/admin/accounts';
      const params = new URLSearchParams();
      if (filterClient) params.append('client_id', filterClient);
      if (filterVerified !== 'all') params.append('ib_verified', filterVerified === 'true' ? 'true' : 'false');
      if (params.toString()) url += `?${params.toString()}`;
      
      const data = await api.get<any[]>(url);
      setAccounts(data || []);
    } catch (err) {
      console.error(err);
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
    try {
      await api.post('/admin/accounts', {
        ...formData,
        account_number: parseInt(formData.account_number, 10),
        client_id: parseInt(formData.client_id, 10)
      });
      setShowModal(false);
      setFormData({ account_number: '', broker_server: '', account_type: 'real', client_id: '' });
      fetchAccounts();
    } catch (err) {
      console.error(err);
    }
  };

  const toggleVerified = async (id: number, currentStatus: boolean) => {
    try {
      await api.put(`/admin/accounts/${id}/verify`, { ib_verified: !currentStatus });
      fetchAccounts();
    } catch (err) {
      console.error(err);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex justify-between items-center">
        <h1 className="text-2xl font-bold">Accounts</h1>
        <button onClick={() => setShowModal(true)} className="bg-blue-500 hover:bg-blue-600 px-4 py-2 text-white font-medium rounded-none">Add Account</button>
      </div>

      <div className="flex space-x-4 bg-slate-700 p-4 border border-slate-600 rounded-none">
        <div>
          <label className="block text-xs font-medium text-slate-400 mb-1">Filter by Client</label>
          <select 
            className="px-3 py-1.5 bg-slate-800 border border-slate-600 rounded-none text-sm focus:outline-none focus:border-blue-500"
            value={filterClient} onChange={e => setFilterClient(e.target.value)}
          >
            <option value="">All Clients</option>
            {clients.map(c => <option key={c.id} value={c.id}>{c.name}</option>)}
          </select>
        </div>
        <div>
          <label className="block text-xs font-medium text-slate-400 mb-1">IB Verified</label>
          <select 
            className="px-3 py-1.5 bg-slate-800 border border-slate-600 rounded-none text-sm focus:outline-none focus:border-blue-500"
            value={filterVerified} onChange={e => setFilterVerified(e.target.value)}
          >
            <option value="all">All</option>
            <option value="true">Verified</option>
            <option value="false">Unverified</option>
          </select>
        </div>
      </div>

      <div className="bg-slate-700 border border-slate-600 rounded-none overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="bg-slate-800 text-slate-400">
            <tr>
              <th className="px-4 py-3 border-b border-slate-600">Account #</th>
              <th className="px-4 py-3 border-b border-slate-600">Broker Server</th>
              <th className="px-4 py-3 border-b border-slate-600">Type</th>
              <th className="px-4 py-3 border-b border-slate-600">IB Verified</th>
              <th className="px-4 py-3 border-b border-slate-600">Client</th>
              <th className="px-4 py-3 border-b border-slate-600">Created</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-600">
            {accounts.map(acc => (
              <tr key={acc.id} className="hover:bg-slate-600">
                <td className="px-4 py-3 font-medium">{acc.account_number}</td>
                <td className="px-4 py-3">{acc.broker_server}</td>
                <td className="px-4 py-3">
                  <span className={`inline-block px-2 py-1 text-xs font-semibold rounded-none ${acc.account_type === 'real' ? 'bg-blue-500' : 'bg-slate-500'}`}>
                    {acc.account_type}
                  </span>
                </td>
                <td className="px-4 py-3">
                  <button onClick={() => toggleVerified(acc.id, acc.ib_verified)} className={`px-2 py-1 text-xs font-semibold rounded-none ${acc.ib_verified ? 'bg-emerald-500 text-white' : 'bg-slate-800 text-slate-400 border border-slate-600'}`}>
                    {acc.ib_verified ? 'Yes' : 'No'}
                  </button>
                </td>
                <td className="px-4 py-3">{acc.client?.name || 'Unknown'}</td>
                <td className="px-4 py-3">{new Date(acc.created_at).toLocaleDateString()}</td>
              </tr>
            ))}
            {accounts.length === 0 && <tr><td colSpan={6} className="px-4 py-8 text-center text-slate-400">No accounts found.</td></tr>}
          </tbody>
        </table>
      </div>

      {showModal && (
        <div className="fixed inset-0 bg-black/50 flex items-center justify-center p-4 z-50">
          <div className="bg-slate-700 border border-slate-600 w-full max-w-md p-6 rounded-none shadow-2xl">
            <h2 className="text-xl font-bold mb-4">Add Account</h2>
            <form onSubmit={handleSubmit} className="space-y-4">
              <div>
                <label className="block text-sm font-medium mb-1">Account Number</label>
                <input type="number" required className="w-full px-3 py-2 bg-slate-800 border border-slate-600 rounded-none" value={formData.account_number} onChange={e => setFormData({...formData, account_number: e.target.value})} />
              </div>
              <div>
                <label className="block text-sm font-medium mb-1">Broker Server</label>
                <input type="text" required className="w-full px-3 py-2 bg-slate-800 border border-slate-600 rounded-none" value={formData.broker_server} onChange={e => setFormData({...formData, broker_server: e.target.value})} />
              </div>
              <div>
                <label className="block text-sm font-medium mb-1">Type</label>
                <select className="w-full px-3 py-2 bg-slate-800 border border-slate-600 rounded-none" value={formData.account_type} onChange={e => setFormData({...formData, account_type: e.target.value})}>
                  <option value="real">Real</option>
                  <option value="demo">Demo</option>
                </select>
              </div>
              <div>
                <label className="block text-sm font-medium mb-1">Client</label>
                <select required className="w-full px-3 py-2 bg-slate-800 border border-slate-600 rounded-none" value={formData.client_id} onChange={e => setFormData({...formData, client_id: e.target.value})}>
                  <option value="">Select a client</option>
                  {clients.map(c => <option key={c.id} value={c.id}>{c.name}</option>)}
                </select>
              </div>
              <div className="flex justify-end space-x-3 pt-4">
                <button type="button" onClick={() => setShowModal(false)} className="px-4 py-2 bg-slate-600 hover:bg-slate-500 rounded-none">Cancel</button>
                <button type="submit" className="px-4 py-2 bg-blue-500 hover:bg-blue-600 text-white rounded-none">Save</button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
