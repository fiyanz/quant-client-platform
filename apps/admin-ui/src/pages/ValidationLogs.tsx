import { useState, useEffect } from 'react';
import { api } from '../api/client';

export function ValidationLogs() {
  const [logs, setLogs] = useState<any[]>([]);
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  
  const [filterAccount, setFilterAccount] = useState('');
  const [filterStatus, setFilterStatus] = useState('all');

  useEffect(() => {
    fetchLogs();
  }, [page, filterAccount, filterStatus]);

  const fetchLogs = async () => {
    try {
      const params = new URLSearchParams({ page: page.toString() });
      if (filterAccount) params.append('account_number', filterAccount);
      if (filterStatus !== 'all') params.append('status', filterStatus);
      
      const data = await api.get<any>(`/admin/logs?${params.toString()}`);
      setLogs(data.logs || []);
      setTotalPages(data.total_pages || 1);
    } catch (err) { console.error(err); }
  };

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-bold">Validation Logs</h1>

      <div className="flex space-x-4 bg-slate-700 p-4 border border-slate-600 rounded-none">
        <div>
          <label className="block text-xs font-medium text-slate-400 mb-1">Account Number</label>
          <input 
            type="text" placeholder="Search account..."
            className="px-3 py-1.5 bg-slate-800 border border-slate-600 rounded-none text-sm focus:outline-none focus:border-blue-500"
            value={filterAccount} onChange={e => { setFilterAccount(e.target.value); setPage(1); }}
          />
        </div>
        <div>
          <label className="block text-xs font-medium text-slate-400 mb-1">Status</label>
          <select 
            className="px-3 py-1.5 bg-slate-800 border border-slate-600 rounded-none text-sm focus:outline-none focus:border-blue-500"
            value={filterStatus} onChange={e => { setFilterStatus(e.target.value); setPage(1); }}
          >
            <option value="all">All</option>
            <option value="valid">Valid</option>
            <option value="invalid">Invalid</option>
          </select>
        </div>
      </div>

      <div className="bg-slate-700 border border-slate-600 rounded-none overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="bg-slate-800 text-slate-400">
            <tr>
              <th className="px-4 py-3 border-b border-slate-600">Timestamp</th>
              <th className="px-4 py-3 border-b border-slate-600">Account</th>
              <th className="px-4 py-3 border-b border-slate-600">Broker</th>
              <th className="px-4 py-3 border-b border-slate-600">IP</th>
              <th className="px-4 py-3 border-b border-slate-600">EA Version</th>
              <th className="px-4 py-3 border-b border-slate-600">Result</th>
              <th className="px-4 py-3 border-b border-slate-600">Reason</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-600">
            {logs.map(log => (
              <tr key={log.id} className="hover:bg-slate-600">
                <td className="px-4 py-3 whitespace-nowrap">{new Date(log.timestamp).toLocaleString()}</td>
                <td className="px-4 py-3">{log.account_number}</td>
                <td className="px-4 py-3">{log.broker_server}</td>
                <td className="px-4 py-3">{log.ip_address}</td>
                <td className="px-4 py-3">{log.ea_version}</td>
                <td className="px-4 py-3">
                  <span className={`inline-block px-2 py-1 text-xs font-semibold rounded-none ${log.result === 'valid' ? 'bg-emerald-500' : 'bg-red-500'}`}>
                    {log.result}
                  </span>
                </td>
                <td className="px-4 py-3 text-xs text-slate-300 max-w-xs truncate" title={log.reason}>{log.reason || '-'}</td>
              </tr>
            ))}
            {logs.length === 0 && <tr><td colSpan={7} className="px-4 py-8 text-center text-slate-400">No logs found.</td></tr>}
          </tbody>
        </table>
        
        {totalPages > 1 && (
          <div className="flex justify-between items-center p-4 border-t border-slate-600 bg-slate-800">
            <button 
              onClick={() => setPage(p => Math.max(1, p - 1))}
              disabled={page === 1}
              className="px-3 py-1 bg-slate-700 hover:bg-slate-600 border border-slate-600 rounded-none disabled:opacity-50"
            >
              Previous
            </button>
            <span className="text-sm text-slate-400">Page {page} of {totalPages}</span>
            <button 
              onClick={() => setPage(p => Math.min(totalPages, p + 1))}
              disabled={page === totalPages}
              className="px-3 py-1 bg-slate-700 hover:bg-slate-600 border border-slate-600 rounded-none disabled:opacity-50"
            >
              Next
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
