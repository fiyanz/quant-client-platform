import { useState, useEffect } from 'react';
import { api } from '../api/client';
import { formatWIB } from '../utils/date';
import { Select } from '../components/Select';

export function ValidationLogs() {
  const [logs, setLogs] = useState<any[]>([]);
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const [totalCount, setTotalCount] = useState(0);

  const [filterAccount, setFilterAccount] = useState('');
  const [filterStatus, setFilterStatus] = useState('all');
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    fetchLogs();
  }, [page, filterAccount, filterStatus]);

  const fetchLogs = async () => {
    try {
      setLoading(true);
      const params = new URLSearchParams({ page: page.toString(), size: '20' });
      if (filterAccount) {
        params.append('account', filterAccount);
        params.append('account_number', filterAccount);
      }
      if (filterStatus !== 'all') {
        params.append('result', filterStatus);
        params.append('status', filterStatus);
      }

      const data = await api.get<any>(`/admin/logs?${params.toString()}`);
      const items = data.items || data.logs || [];
      const total = data.total ?? items.length;
      const size = data.size ?? 20;

      setLogs(items);
      setTotalCount(total);
      setTotalPages(Math.max(1, Math.ceil(total / size)));
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-6 max-w-7xl mx-auto">
      {/* Page Header */}
      <div className="flex flex-wrap items-center justify-between gap-4 pb-4 border-b border-neutral-200">
        <div>
          <h1 className="text-xl font-bold tracking-tight text-neutral-900">Validation Logs</h1>
          <p className="text-xs text-neutral-500 mt-0.5">
            Real-time telemetry and audit records for incoming MT4 EA license verifications
          </p>
        </div>
        <button
          onClick={() => fetchLogs()}
          className="px-3 py-1.5 border border-neutral-300 hover:border-neutral-900 text-neutral-800 text-xs font-medium rounded-lg transition-colors inline-flex items-center gap-1.5 bg-white"
        >
          <svg className="w-3 h-3" fill="none" stroke="currentColor" strokeWidth="2" viewBox="0 0 24 24">
            <polyline points="23 4 23 10 17 10" />
            <path d="M20.49 15a9 9 0 1 1-2.12-9.36L23 10" />
          </svg>
          Refresh Logs
        </button>
      </div>

      {/* Filter Toolbar */}
      <div className="bg-white border border-neutral-200 rounded-xl p-4 flex flex-wrap items-center justify-between gap-4 text-xs">
        <div className="flex flex-wrap items-center gap-4">
          <div className="flex items-center gap-2">
            <span className="font-semibold text-neutral-700">Account #:</span>
            <input
              type="text"
              placeholder="Search account..."
              className="px-3 py-1.5 bg-white border border-neutral-300 rounded-lg text-neutral-900 placeholder:text-neutral-400 focus:outline-none focus:border-neutral-900 font-mono"
              value={filterAccount}
              onChange={(e) => {
                setFilterAccount(e.target.value);
                setPage(1);
              }}
            />
          </div>

          <div className="flex items-center gap-2">
            <span className="font-semibold text-neutral-700 shrink-0">Result:</span>
            <div className="w-48">
              <Select
                size="sm"
                value={filterStatus}
                onChange={(val) => {
                  setFilterStatus(val);
                  setPage(1);
                }}
                options={[
                  { value: 'all', label: 'All Results' },
                  { value: 'valid', label: 'Valid (Accepted)', badge: 'PASS' },
                  { value: 'rejected', label: 'Rejected (Failed)', badge: 'REJECT' },
                  { value: 'expired', label: 'Expired Term', badge: 'EXPIRED' },
                ]}
              />
            </div>
          </div>
        </div>

        <span className="text-[11px] font-mono text-neutral-400">
          Total: {totalCount} log entries
        </span>
      </div>

      {/* Main Table Card */}
      <div className="bg-white border border-neutral-200 rounded-xl overflow-hidden shadow-none">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-neutral-50 text-neutral-500 font-semibold uppercase tracking-wider border-b border-neutral-200">
              <tr>
                <th className="px-5 py-3.5">Timestamp (WIB)</th>
                <th className="px-5 py-3.5">Account #</th>
                <th className="px-5 py-3.5">Client Name</th>
                <th className="px-5 py-3.5">Broker Server</th>
                <th className="px-5 py-3.5">Result</th>
                <th className="px-5 py-3.5">EA Version</th>
                <th className="px-5 py-3.5">Client IP</th>
                <th className="px-5 py-3.5 text-right">Reason</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-neutral-100 text-neutral-800">
              {loading ? (
                <tr>
                  <td colSpan={8} className="px-5 py-8 text-center text-neutral-400 font-mono">
                    Loading telemetry logs...
                  </td>
                </tr>
              ) : logs.length ? (
                logs.map((log) => (
                  <tr key={log.id} className="hover:bg-neutral-50/70 transition-colors">
                    <td className="px-5 py-3.5 text-neutral-500 font-mono whitespace-nowrap">
                      {formatWIB(log.timestamp)}
                    </td>
                    <td className="px-5 py-3.5 font-mono font-bold text-neutral-900">
                      {log.account_number}
                    </td>
                    <td className="px-5 py-3.5 text-neutral-700">
                      {log.client_name ? (
                        <span className="font-medium">{log.client_name}</span>
                      ) : (
                        <span className="text-neutral-400 font-mono text-[11px]">—</span>
                      )}
                    </td>
                    <td className="px-5 py-3.5 font-mono text-neutral-600">{log.broker_server}</td>
                    <td className="px-5 py-3.5">
                      <span
                        className={`inline-flex items-center px-2 py-0.5 rounded-full text-[10px] font-medium border ${
                          log.result === 'active' || log.result === 'valid'
                            ? 'border-neutral-900 bg-neutral-900 text-white'
                            : 'border-neutral-300 bg-neutral-100 text-neutral-800'
                        }`}
                      >
                        {log.result?.toUpperCase() || 'UNKNOWN'}
                      </span>
                    </td>
                    <td className="px-5 py-3.5 font-mono text-neutral-600">
                      {log.ea_version ? `v${log.ea_version}` : '—'}
                    </td>
                    <td className="px-5 py-3.5 font-mono text-neutral-600">{log.client_ip}</td>
                    <td className="px-5 py-3.5 text-right font-mono text-[11px] text-neutral-700">
                      {log.rejection_reason ? (
                        <span className="bg-neutral-100 px-2 py-0.5 rounded border border-neutral-200">
                          {log.rejection_reason}
                        </span>
                      ) : (
                        '—'
                      )}
                    </td>
                  </tr>
                ))
              ) : (
                <tr>
                  <td colSpan={7} className="px-5 py-10 text-center text-neutral-400 font-mono">
                    No validation telemetry logs found matching the filter.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>

        {/* Pagination Toolbar */}
        <div className="p-4 border-t border-neutral-100 flex items-center justify-between text-xs bg-white">
          <span className="text-neutral-500 font-mono">
            Page {page} of {totalPages}
          </span>
          <div className="flex items-center gap-2">
            <button
              disabled={page <= 1}
              onClick={() => setPage(page - 1)}
              className="px-3 py-1.5 border border-neutral-300 hover:border-neutral-900 disabled:opacity-40 disabled:hover:border-neutral-300 text-neutral-700 rounded-lg text-xs font-medium transition-colors bg-white"
            >
              ← Previous
            </button>
            <button
              disabled={page >= totalPages}
              onClick={() => setPage(page + 1)}
              className="px-3 py-1.5 border border-neutral-300 hover:border-neutral-900 disabled:opacity-40 disabled:hover:border-neutral-300 text-neutral-700 rounded-lg text-xs font-medium transition-colors bg-white"
            >
              Next →
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
