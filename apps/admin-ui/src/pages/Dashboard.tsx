import { useState, useEffect } from 'react';
import { api } from '../api/client';

export function Dashboard() {
  const [stats, setStats] = useState<any>(null);

  useEffect(() => {
    const fetchStats = async () => {
      try {
        const data = await api.get<any>('/admin/dashboard/stats');
        setStats(data);
      } catch (err) {
        console.error('Failed to fetch stats', err);
      }
    };
    fetchStats();
  }, []);

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-bold">Dashboard</h1>
      
      <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
        {[
          { label: 'Active Licenses', value: stats?.activeLicenses || 0 },
          { label: 'Total Clients', value: stats?.totalClients || 0 },
          { label: 'Validations Today', value: stats?.validationsToday || 0 },
          { label: 'Pending Verifications', value: stats?.pendingVerifications || 0 },
        ].map((stat, i) => (
          <div key={i} className="bg-slate-700 border border-slate-600 p-4 rounded-none">
            <h3 className="text-slate-400 text-sm font-medium">{stat.label}</h3>
            <p className="text-2xl font-bold mt-2">{stat.value}</p>
          </div>
        ))}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-slate-700 border border-slate-600 p-4 rounded-none">
          <h2 className="text-lg font-semibold mb-4">Recent Validations</h2>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-800 text-slate-400">
                <tr>
                  <th className="px-4 py-2 font-medium">Account</th>
                  <th className="px-4 py-2 font-medium">Status</th>
                  <th className="px-4 py-2 font-medium">Time</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-600">
                {stats?.recentValidations?.length ? (
                  stats.recentValidations.map((val: any) => (
                    <tr key={val.id} className="hover:bg-slate-600">
                      <td className="px-4 py-3">{val.account_number}</td>
                      <td className="px-4 py-3">
                        <span className={`inline-block px-2 py-1 text-xs font-semibold rounded-none ${val.result === 'valid' ? 'bg-emerald-500' : 'bg-red-500'}`}>
                          {val.result}
                        </span>
                      </td>
                      <td className="px-4 py-3">{new Date(val.timestamp).toLocaleTimeString()}</td>
                    </tr>
                  ))
                ) : (
                  <tr>
                    <td colSpan={3} className="px-4 py-4 text-center text-slate-400">No recent validations</td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>

        <div className="bg-slate-700 border border-slate-600 p-4 rounded-none">
          <h2 className="text-lg font-semibold mb-4">License Status Summary</h2>
          <div className="space-y-4">
            {['active', 'suspended', 'revoked', 'expired'].map(status => (
              <div key={status} className="flex justify-between items-center border-b border-slate-600 pb-2">
                <span className="capitalize">{status}</span>
                <span className="font-bold">{stats?.licenseStatusCounts?.[status] || 0}</span>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
