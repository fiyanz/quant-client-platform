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
  const [savedMsg, setSavedMsg] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [resetting, setResetting] = useState(false);

  useEffect(() => {
    fetchSettings();
  }, []);

  const fetchSettings = async () => {
    try {
      const data = await api.get<any>('/admin/settings');
      if (data) setSettings(data);
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    setSaving(true);
    try {
      // Render what the server actually persisted, not what was typed.
      const saved = await api.put<any>('/admin/settings', settings);
      if (saved) setSettings(saved);
      setSavedMsg(true);
      setTimeout(() => setSavedMsg(false), 3000);
    } catch (err: any) {
      setErrorMsg(err.message || 'Gagal menyimpan konfigurasi.');
    } finally {
      setSaving(false);
    }
  };

  // Calls the server so the database overrides are dropped too. Resetting local
  // state alone would leave the kill switch enabled on the backend while the UI
  // claimed it was off.
  const handleReset = async () => {
    setErrorMsg(null);
    setResetting(true);
    try {
      const restored = await api.post<any>('/admin/settings/reset');
      if (restored) setSettings(restored);
      setSavedMsg(true);
      setTimeout(() => setSavedMsg(false), 3000);
    } catch (err: any) {
      setErrorMsg(err.message || 'Gagal mereset konfigurasi.');
    } finally {
      setResetting(false);
    }
  };

  if (loading) {
    return (
      <div className="flex items-center justify-center py-20 text-neutral-400 font-mono text-sm">
        Loading system configuration...
      </div>
    );
  }

  return (
    <div className="max-w-4xl space-y-6">
      {/* Header */}
      <div className="border-b border-neutral-200 pb-5">
        <div className="flex items-center gap-3">
          <h1 className="text-xl font-bold tracking-tight text-neutral-900 font-sans">Platform Settings</h1>
          <span className="px-2 py-0.5 text-xs font-mono font-medium rounded-full bg-neutral-100 text-neutral-600 border border-neutral-200">
            v1.0.0-core
          </span>
        </div>
        <p className="text-sm text-neutral-500 mt-1">
          Configure security tolerances, rate limits, and platform-wide kill switch.
        </p>
      </div>

      {savedMsg && (
        <div className="p-4 bg-neutral-900 text-white text-xs font-mono rounded-xl flex items-center justify-between transition-all">
          <span>✓ System settings saved successfully.</span>
          <button onClick={() => setSavedMsg(false)} className="text-neutral-400 hover:text-white">✕</button>
        </div>
      )}

      {errorMsg && (
        <div className="p-4 border border-neutral-900 bg-neutral-50 text-neutral-900 text-xs rounded-xl flex items-center justify-between transition-all">
          <div className="flex items-center gap-2">
            <span className="font-bold">!</span>
            <span>{errorMsg}</span>
          </div>
          <button onClick={() => setErrorMsg(null)} className="text-neutral-400 hover:text-neutral-900 text-xs">✕</button>
        </div>
      )}

      <form onSubmit={handleSubmit} className="space-y-6">
        {/* Core Parameters Card */}
        <div className="bg-white border border-neutral-200 rounded-xl p-6">
          <div className="pb-4 mb-5 border-b border-neutral-100 flex items-center justify-between">
            <div>
              <h2 className="text-sm font-bold tracking-tight text-neutral-900 uppercase">Operational Security</h2>
              <p className="text-xs text-neutral-500 mt-0.5">Parameters controlling telemetry validation constraints</p>
            </div>
            <span className="text-[10px] font-mono text-neutral-400 uppercase">Realtime Sync</span>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            <div>
              <label className="block text-xs font-semibold text-neutral-800 uppercase tracking-wider mb-1">
                Grace Period (Hours)
              </label>
              <p className="text-xs text-neutral-500 mb-2">Duration a suspended license can operate offline before hard block.</p>
              <input
                type="number"
                min="0"
                required
                className="w-full px-3.5 py-2.5 bg-neutral-50 border border-neutral-300 rounded-lg text-sm font-mono text-neutral-900 focus:bg-white focus:outline-none focus:border-neutral-900 transition-colors"
                value={settings.grace_period_hours}
                onChange={e => setSettings({ ...settings, grace_period_hours: parseInt(e.target.value) || 0 })}
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-neutral-800 uppercase tracking-wider mb-1">
                Timestamp Tolerance (Seconds)
              </label>
              <p className="text-xs text-neutral-500 mb-2">Maximum allowed drift between MT4 client clock and backend server.</p>
              <input
                type="number"
                min="0"
                required
                className="w-full px-3.5 py-2.5 bg-neutral-50 border border-neutral-300 rounded-lg text-sm font-mono text-neutral-900 focus:bg-white focus:outline-none focus:border-neutral-900 transition-colors"
                value={settings.timestamp_tolerance_seconds}
                onChange={e => setSettings({ ...settings, timestamp_tolerance_seconds: parseInt(e.target.value) || 0 })}
              />
            </div>

            <div className="md:col-span-2">
              <label className="block text-xs font-semibold text-neutral-800 uppercase tracking-wider mb-1">
                Rate Limit (Req/Min per Account)
              </label>
              <p className="text-xs text-neutral-500 mb-2">Anti-spam throttling threshold to prevent excessive validation pings.</p>
              <div className="max-w-md">
                <input
                  type="number"
                  min="1"
                  required
                  className="w-full px-3.5 py-2.5 bg-neutral-50 border border-neutral-300 rounded-lg text-sm font-mono text-neutral-900 focus:bg-white focus:outline-none focus:border-neutral-900 transition-colors"
                  value={settings.rate_limit_per_minute}
                  onChange={e => setSettings({ ...settings, rate_limit_per_minute: parseInt(e.target.value) || 1 })}
                />
              </div>
            </div>
          </div>
        </div>

        {/* Danger Zone / Kill Switch Card */}
        <div className="bg-white border border-neutral-200 rounded-xl p-6">
          <div className="pb-4 mb-5 border-b border-neutral-100 flex items-center justify-between">
            <div>
              <h2 className="text-sm font-bold tracking-tight text-neutral-900 uppercase">Emergency Protocol</h2>
              <p className="text-xs text-neutral-500 mt-0.5">Global fail-safe override</p>
            </div>
            <span className="px-2 py-0.5 text-[10px] font-mono font-semibold rounded bg-neutral-100 text-neutral-700 border border-neutral-300">
              HIGH RISK
            </span>
          </div>

          <div className="flex items-start justify-between gap-4 p-4 border border-neutral-200 rounded-lg bg-neutral-50">
            <div className="space-y-1">
              <span className="text-sm font-bold text-neutral-900">Global Kill Switch</span>
              <p className="text-xs text-neutral-500 leading-relaxed max-w-xl">
                When activated, ALL incoming EA validation requests will instantly return an INVALID response.
                Every running terminal will cease trading regardless of license validity.
              </p>
            </div>
            <label className="relative inline-flex items-center cursor-pointer mt-1">
              <input
                type="checkbox"
                id="kill_switch"
                className="sr-only peer"
                checked={settings.global_kill_switch}
                onChange={e => setSettings({ ...settings, global_kill_switch: e.target.checked })}
              />
              <div className="w-11 h-6 bg-neutral-300 peer-focus:outline-none rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border-neutral-300 after:border after:rounded-full after:h-5 after:w-5 after:transition-all peer-checked:bg-neutral-900"></div>
            </label>
          </div>
        </div>

        {/* System Infrastructure Card (Relocated from Home) */}
        <div className="bg-white border border-neutral-200 rounded-xl p-6">
          <div className="pb-4 mb-5 border-b border-neutral-100 flex items-center justify-between">
            <div>
              <h2 className="text-sm font-bold tracking-tight text-neutral-900 uppercase">System Infrastructure</h2>
              <p className="text-xs text-neutral-500 mt-0.5">Underlying daemon topology and network routing parameters</p>
            </div>
            <span className="text-[10px] font-mono text-neutral-400 uppercase">Gateway :80</span>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 text-xs">
            <div className="p-3 border border-neutral-200 rounded-lg bg-neutral-50">
              <div className="flex items-center gap-2 font-medium text-neutral-900 mb-1">
                <span className="w-2 h-2 rounded-full bg-neutral-900 inline-block" />
                PostgreSQL DB
              </div>
              <p className="text-neutral-500 font-mono text-[11px]">Host Port 5433 (Internal 5432)</p>
            </div>

            <div className="p-3 border border-neutral-200 rounded-lg bg-neutral-50">
              <div className="flex items-center gap-2 font-medium text-neutral-900 mb-1">
                <span className="w-2 h-2 rounded-full bg-neutral-900 inline-block" />
                License Engine
              </div>
              <p className="text-neutral-500 font-mono text-[11px]">FastAPI v1.0.0 / Port 8000</p>
            </div>

            <div className="p-3 border border-neutral-200 rounded-lg bg-neutral-50">
              <div className="flex items-center gap-2 font-medium text-neutral-900 mb-1">
                <span className="w-2 h-2 rounded-full bg-neutral-900 inline-block" />
                Nginx Rate Limiter
              </div>
              <p className="text-neutral-500 font-mono text-[11px]">30 req/min per Client IP</p>
            </div>

            <div className="p-3 border border-neutral-200 rounded-lg bg-neutral-50">
              <div className="flex items-center gap-2 font-medium text-neutral-900 mb-1">
                <span className="w-2 h-2 rounded-full bg-neutral-900 inline-block" />
                Network Buffer
              </div>
              <p className="text-neutral-500 font-mono text-[11px]">{settings.grace_period_hours} Hours Offline Grace</p>
            </div>
          </div>
        </div>

        {/* Actions Button Pair */}
        <div className="flex items-center justify-end gap-3 pt-2">
          <button
            type="button"
            onClick={handleReset}
            disabled={resetting}
            className="px-4 py-2 text-xs font-semibold rounded-lg border border-neutral-300 text-neutral-700 hover:bg-neutral-100 transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
          >
            {resetting ? 'Resetting...' : 'Reset to Server Defaults'}
          </button>
          <button
            type="submit"
            disabled={saving}
            className={`px-5 py-2 text-xs font-semibold rounded-lg bg-neutral-900 text-white hover:bg-neutral-800 transition-colors flex items-center gap-2 ${
              saving ? 'opacity-60 cursor-not-allowed' : ''
            }`}
          >
            {saving ? 'Saving...' : 'Save Configuration'}
          </button>
        </div>
      </form>
    </div>
  );
}
