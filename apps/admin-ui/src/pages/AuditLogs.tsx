import { useState, useEffect } from 'react';
import { api } from '../api/client';
import { formatWIB } from '../utils/date';
import { maskKeysInText } from '../utils/mask';
import { Select } from '../components/Select';

interface AuditLogItem {
  id: number;
  timestamp: string;
  admin_id: number;
  admin_username: string;
  action: string;
  target: string;
  details: string;
}

export function AuditLogs() {
  const [logs, setLogs] = useState<AuditLogItem[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [size] = useState(15);
  const [actionFilter, setActionFilter] = useState('');
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    fetchLogs();
  }, [page, actionFilter]);

  const fetchLogs = async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams({
        page: page.toString(),
        size: size.toString(),
      });
      if (actionFilter) params.append('action', actionFilter);

      const res = await api.get<any>(`/admin/audit-logs?${params.toString()}`);
      if (res && res.items) {
        setLogs(res.items);
        setTotal(res.total);
      }
    } catch (err) {
      console.error('Failed to fetch audit logs', err);
    } finally {
      setLoading(false);
    }
  };

  const totalPages = Math.ceil(total / size) || 1;

  const actionTypes = [
    { value: '', label: 'All Actions' },
    { value: 'ADMIN_LOGIN', label: 'Admin Login' },
    { value: 'ONBOARD_CLIENT', label: 'Onboard Client' },
    { value: 'CREATE_CLIENT', label: 'Create Client' },
    { value: 'UPDATE_CLIENT', label: 'Update Client' },
    { value: 'DELETE_CLIENT', label: 'Delete Client' },
    { value: 'CREATE_ACCOUNT', label: 'Create Account' },
    { value: 'UPDATE_ACCOUNT', label: 'Update Account' },
    { value: 'CREATE_LICENSE', label: 'Create License' },
    { value: 'RENEW_LICENSE', label: 'Renew License' },
    { value: 'UPDATE_LICENSE_STATUS', label: 'License Status' },
    { value: 'PUBLISH_RELEASE', label: 'Publish Release' },
    { value: 'REVOKE_RELEASE', label: 'Revoke Release' },
    { value: 'UPDATE_SETTINGS', label: 'Update Settings' },
  ];

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 pb-5 border-b border-neutral-200">
        <div>
          <div className="flex items-center gap-3">
            <h1 className="text-xl font-bold tracking-tight text-neutral-900 font-sans">
              Admin Audit Log
            </h1>
            <span className="px-2 py-0.5 text-xs font-mono font-medium rounded-full bg-neutral-100 text-neutral-600 border border-neutral-200">
              {total} Entries
            </span>
          </div>
          <p className="text-sm text-neutral-500 mt-1">
            Complete security trail of all operational modifications and access events.
          </p>
        </div>

        {/* Filter Controls */}
        <div className="flex items-center gap-3">
          <div className="w-56">
            <Select
              size="sm"
              searchable
              searchPlaceholder="Cari tipe aksi..."
              value={actionFilter}
              onChange={(val) => {
                setActionFilter(val);
                setPage(1);
              }}
              options={actionTypes}
            />
          </div>

          <button
            onClick={() => fetchLogs()}
            className="px-3 py-1.5 border border-neutral-300 hover:border-neutral-900 rounded-lg text-xs font-medium text-neutral-700 hover:text-neutral-900 transition-colors bg-white shrink-0"
          >
            Refresh
          </button>
        </div>
      </div>

      {/* Audit Log Table */}
      <div className="bg-white border border-neutral-200 rounded-xl overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-neutral-200 bg-neutral-50/70 text-neutral-500 font-semibold uppercase tracking-wider">
                <th className="py-3 px-4">Timestamp (WIB)</th>
                <th className="py-3 px-4">Admin</th>
                <th className="py-3 px-4">Action</th>
                <th className="py-3 px-4">Target</th>
                <th className="py-3 px-4">Details</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-neutral-100">
              {loading ? (
                <tr>
                  <td colSpan={5} className="py-12 text-center text-neutral-400 font-mono">
                    Loading audit trail...
                  </td>
                </tr>
              ) : logs.length === 0 ? (
                <tr>
                  <td colSpan={5} className="py-12 text-center text-neutral-400 font-mono">
                    No audit records found.
                  </td>
                </tr>
              ) : (
                logs.map((log) => (
                  <tr key={log.id} className="hover:bg-neutral-50/60 transition-colors">
                    <td className="py-3 px-4 font-mono text-neutral-600 whitespace-nowrap">
                      {formatWIB(log.timestamp)}
                    </td>
                    <td className="py-3 px-4">
                      <div className="flex items-center gap-2">
                        <span className="w-5 h-5 rounded-full border border-neutral-300 bg-neutral-100 flex items-center justify-center text-[9px] font-mono font-bold text-neutral-700">
                          {log.admin_username.slice(0, 2).toUpperCase()}
                        </span>
                        <span className="font-medium text-neutral-800">
                          {log.admin_username}
                        </span>
                      </div>
                    </td>
                    <td className="py-3 px-4">
                      <span className="inline-block px-2 py-0.5 rounded text-[10px] font-mono font-medium border border-neutral-300 bg-neutral-100 text-neutral-800">
                        {log.action}
                      </span>
                    </td>
                    <td className="py-3 px-4 font-mono text-neutral-700">
                      {log.target}
                    </td>
                    {/* The details sentence carries the full key ("Renewed key
                        sk_live_… for +1 monthly"). Masking just the key keeps the
                        record readable while the tooltip stops leaking it. */}
                    <td
                      className="py-3 px-4 text-neutral-600 max-w-md truncate"
                      title={maskKeysInText(log.details)}
                    >
                      {maskKeysInText(log.details)}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        {/* Pagination */}
        <div className="p-4 border-t border-neutral-100 flex items-center justify-between text-xs text-neutral-500">
          <span>
            Showing Page <strong className="text-neutral-900">{page}</strong> of{' '}
            <strong className="text-neutral-900">{totalPages}</strong> ({total} entries)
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
