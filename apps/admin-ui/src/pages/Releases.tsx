import { useState, useEffect } from 'react';
import { api } from '../api/client';

export function Releases() {
  const [releases, setReleases] = useState<any[]>([]);
  const [showModal, setShowModal] = useState(false);
  const [formData, setFormData] = useState({ version: '', min_supported_version: '', sha256_hash: '' });

  useEffect(() => {
    fetchReleases();
  }, []);

  const fetchReleases = async () => {
    try {
      const data = await api.get<any[]>('/admin/releases');
      setReleases(data || []);
    } catch (err) { console.error(err); }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await api.post('/admin/releases', formData);
      setShowModal(false);
      setFormData({ version: '', min_supported_version: '', sha256_hash: '' });
      fetchReleases();
    } catch (err) { console.error(err); }
  };

  const handleRevoke = async (id: number) => {
    if (confirm('Are you sure you want to revoke this release?')) {
      try {
        await api.patch(`/admin/releases/${id}`, { is_revoked: true });
        fetchReleases();
      } catch (err) { console.error(err); }
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex justify-between items-center">
        <h1 className="text-2xl font-bold">Releases</h1>
        <button onClick={() => setShowModal(true)} className="bg-blue-500 hover:bg-blue-600 px-4 py-2 text-white font-medium rounded-none">Add Release</button>
      </div>

      <div className="bg-slate-700 border border-slate-600 rounded-none overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="bg-slate-800 text-slate-400">
            <tr>
              <th className="px-4 py-3 border-b border-slate-600">Version</th>
              <th className="px-4 py-3 border-b border-slate-600">Min Supported</th>
              <th className="px-4 py-3 border-b border-slate-600">SHA256 Hash</th>
              <th className="px-4 py-3 border-b border-slate-600">Status</th>
              <th className="px-4 py-3 border-b border-slate-600">Created</th>
              <th className="px-4 py-3 border-b border-slate-600 text-right">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-600">
            {releases.map(rel => (
              <tr key={rel.id} className="hover:bg-slate-600">
                <td className="px-4 py-3 font-medium">{rel.version}</td>
                <td className="px-4 py-3">{rel.min_supported_version}</td>
                <td className="px-4 py-3 font-mono text-xs truncate max-w-[200px]" title={rel.sha256_hash}>
                  {rel.sha256_hash}
                </td>
                <td className="px-4 py-3">
                  {rel.is_revoked ? 
                    <span className="inline-block px-2 py-1 text-xs font-semibold bg-red-500 rounded-none text-white">Revoked</span> : 
                    <span className="inline-block px-2 py-1 text-xs font-semibold bg-emerald-500 rounded-none text-white">Active</span>
                  }
                </td>
                <td className="px-4 py-3">{new Date(rel.created_at).toLocaleDateString()}</td>
                <td className="px-4 py-3 text-right">
                  {!rel.is_revoked && (
                    <button onClick={() => handleRevoke(rel.id)} className="text-red-500 hover:text-red-400 rounded-none">Revoke</button>
                  )}
                </td>
              </tr>
            ))}
            {releases.length === 0 && <tr><td colSpan={6} className="px-4 py-8 text-center text-slate-400">No releases found.</td></tr>}
          </tbody>
        </table>
      </div>

      {showModal && (
        <div className="fixed inset-0 bg-black/50 flex items-center justify-center p-4 z-50">
          <div className="bg-slate-700 border border-slate-600 w-full max-w-md p-6 rounded-none shadow-2xl">
            <h2 className="text-xl font-bold mb-4">Add Release</h2>
            <form onSubmit={handleSubmit} className="space-y-4">
              <div>
                <label className="block text-sm font-medium mb-1">Version (e.g. 1.0.0)</label>
                <input type="text" required className="w-full px-3 py-2 bg-slate-800 border border-slate-600 rounded-none" value={formData.version} onChange={e => setFormData({...formData, version: e.target.value})} />
              </div>
              <div>
                <label className="block text-sm font-medium mb-1">Min Supported Version</label>
                <input type="text" required className="w-full px-3 py-2 bg-slate-800 border border-slate-600 rounded-none" value={formData.min_supported_version} onChange={e => setFormData({...formData, min_supported_version: e.target.value})} />
              </div>
              <div>
                <label className="block text-sm font-medium mb-1">SHA256 Hash</label>
                <input type="text" required className="w-full px-3 py-2 bg-slate-800 border border-slate-600 rounded-none" value={formData.sha256_hash} onChange={e => setFormData({...formData, sha256_hash: e.target.value})} />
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
