import { useState, useEffect } from 'react';
import { api } from '../api/client';

export function Clients() {
  const [clients, setClients] = useState<any[]>([]);
  const [showModal, setShowModal] = useState(false);
  const [formData, setFormData] = useState({ name: '', contact: '' });

  useEffect(() => {
    fetchClients();
  }, []);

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
      await api.post('/admin/clients', formData);
      setShowModal(false);
      setFormData({ name: '', contact: '' });
      fetchClients();
    } catch (err) {
      console.error(err);
    }
  };

  const handleDelete = async (id: number) => {
    if (confirm('Are you sure you want to delete this client?')) {
      try {
        await api.delete(`/admin/clients/${id}`);
        fetchClients();
      } catch (err) {
        console.error(err);
      }
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex justify-between items-center">
        <h1 className="text-2xl font-bold">Clients</h1>
        <button 
          onClick={() => setShowModal(true)}
          className="bg-blue-500 hover:bg-blue-600 px-4 py-2 text-white font-medium rounded-none"
        >
          Add Client
        </button>
      </div>

      <div className="bg-slate-700 border border-slate-600 rounded-none overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="bg-slate-800 text-slate-400">
            <tr>
              <th className="px-4 py-3 border-b border-slate-600 font-medium">ID</th>
              <th className="px-4 py-3 border-b border-slate-600 font-medium">Name</th>
              <th className="px-4 py-3 border-b border-slate-600 font-medium">Contact</th>
              <th className="px-4 py-3 border-b border-slate-600 font-medium">Accounts</th>
              <th className="px-4 py-3 border-b border-slate-600 font-medium">Created</th>
              <th className="px-4 py-3 border-b border-slate-600 font-medium text-right">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-600">
            {clients.map(client => (
              <tr key={client.id} className="hover:bg-slate-600">
                <td className="px-4 py-3">{client.id}</td>
                <td className="px-4 py-3 font-medium">{client.name}</td>
                <td className="px-4 py-3">{client.contact}</td>
                <td className="px-4 py-3">{client.accounts_count || 0}</td>
                <td className="px-4 py-3">{new Date(client.created_at).toLocaleDateString()}</td>
                <td className="px-4 py-3 text-right">
                  <button onClick={() => handleDelete(client.id)} className="text-red-500 hover:text-red-400 rounded-none">Delete</button>
                </td>
              </tr>
            ))}
            {clients.length === 0 && (
              <tr><td colSpan={6} className="px-4 py-8 text-center text-slate-400">No clients found.</td></tr>
            )}
          </tbody>
        </table>
      </div>

      {showModal && (
        <div className="fixed inset-0 bg-black/50 flex items-center justify-center p-4 z-50">
          <div className="bg-slate-700 border border-slate-600 w-full max-w-md p-6 rounded-none shadow-2xl">
            <h2 className="text-xl font-bold mb-4">Add Client</h2>
            <form onSubmit={handleSubmit} className="space-y-4">
              <div>
                <label className="block text-sm font-medium mb-1">Name</label>
                <input
                  type="text" required
                  className="w-full px-3 py-2 bg-slate-800 border border-slate-600 rounded-none focus:outline-none focus:border-blue-500"
                  value={formData.name} onChange={e => setFormData({...formData, name: e.target.value})}
                />
              </div>
              <div>
                <label className="block text-sm font-medium mb-1">Contact</label>
                <input
                  type="text" required
                  className="w-full px-3 py-2 bg-slate-800 border border-slate-600 rounded-none focus:outline-none focus:border-blue-500"
                  value={formData.contact} onChange={e => setFormData({...formData, contact: e.target.value})}
                />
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
