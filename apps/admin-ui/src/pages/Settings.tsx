import { useState, useEffect } from 'react';
import { api } from '../api/client';

export function Settings() {
  const [settings, setSettings] = useState({
    grace_period_hours: 24,
    global_kill_switch: false,
    timestamp_tolerance_seconds: 300,
    rate_limit_per_minute: 60
  });
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    fetchSettings();
  }, []);

  const fetchSettings = async () => {
    try {
      const data = await api.get<any>('/admin/settings');
      if (data) setSettings(data);
    } catch (err) { console.error(err); } finally { setLoading(false); }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await api.put('/admin/settings', settings);
      alert('Settings saved successfully (Mock for phase 1)');
    } catch (err) { console.error(err); }
  };

  if (loading) return <div>Loading...</div>;

  return (
    <div className="max-w-2xl space-y-6">
      <h1 className="text-2xl font-bold">Platform Settings</h1>

      <form onSubmit={handleSubmit} className="bg-slate-700 p-6 border border-slate-600 rounded-none space-y-6">
        <div>
          <label className="block text-sm font-medium mb-1">Grace Period Hours</label>
          <p className="text-xs text-slate-400 mb-2">How long a suspended license can continue to operate</p>
          <input 
            type="number" min="0" required
            className="w-full px-3 py-2 bg-slate-800 border border-slate-600 rounded-none focus:outline-none focus:border-blue-500"
            value={settings.grace_period_hours} onChange={e => setSettings({...settings, grace_period_hours: parseInt(e.target.value) || 0})}
          />
        </div>

        <div>
          <label className="block text-sm font-medium mb-1">Timestamp Tolerance Seconds</label>
          <p className="text-xs text-slate-400 mb-2">Max allowed difference between client and server time</p>
          <input 
            type="number" min="0" required
            className="w-full px-3 py-2 bg-slate-800 border border-slate-600 rounded-none focus:outline-none focus:border-blue-500"
            value={settings.timestamp_tolerance_seconds} onChange={e => setSettings({...settings, timestamp_tolerance_seconds: parseInt(e.target.value) || 0})}
          />
        </div>

        <div>
          <label className="block text-sm font-medium mb-1">Rate Limit Per Minute</label>
          <p className="text-xs text-slate-400 mb-2">Max validations allowed per account per minute</p>
          <input 
            type="number" min="1" required
            className="w-full px-3 py-2 bg-slate-800 border border-slate-600 rounded-none focus:outline-none focus:border-blue-500"
            value={settings.rate_limit_per_minute} onChange={e => setSettings({...settings, rate_limit_per_minute: parseInt(e.target.value) || 1})}
          />
        </div>

        <div className="flex items-center space-x-3 pt-2">
          <input 
            type="checkbox" id="kill_switch"
            className="w-4 h-4 bg-slate-800 border-slate-600 rounded-none accent-red-500"
            checked={settings.global_kill_switch} onChange={e => setSettings({...settings, global_kill_switch: e.target.checked})}
          />
          <label htmlFor="kill_switch" className="text-sm font-medium text-red-400">Global Kill Switch (Revokes access for ALL users)</label>
        </div>

        <div className="pt-6 border-t border-slate-600">
          <button type="submit" className="px-6 py-2 bg-blue-500 hover:bg-blue-600 text-white font-medium rounded-none">
            Save Settings
          </button>
        </div>
      </form>
    </div>
  );
}
