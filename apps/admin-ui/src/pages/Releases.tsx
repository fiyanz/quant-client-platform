import { useState, useEffect } from 'react';
import { api } from '../api/client';

export function Releases() {
  const [releases, setReleases] = useState<any[]>([]);
  const [showModal, setShowModal] = useState(false);
  const [formData, setFormData] = useState({
    version: '',
    min_supported: '',
    sha256_hash: '',
  });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    fetchReleases();
  }, []);

  const fetchReleases = async () => {
    try {
      setLoading(true);
      const data = await api.get<any[]>('/admin/releases');
      setReleases(data || []);
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await api.post('/admin/releases', {
        version: formData.version,
        min_supported: formData.min_supported,
        sha256_hash: formData.sha256_hash,
      });
      setShowModal(false);
      setFormData({ version: '', min_supported: '', sha256_hash: '' });
      fetchReleases();
    } catch (err: any) {
      setError(err.message || 'Gagal mempublikasikan rilis versi baru.');
    } finally {
      setSubmitting(false);
    }
  };

  const handleToggleRevoke = async (id: number, currentRevoked: boolean) => {
    const actionName = currentRevoked ? 'reinstate' : 'revoke';
    if (confirm(`Are you sure you want to ${actionName} this release version?`)) {
      try {
        await api.patch(`/admin/releases/${id}`, { revoked: !currentRevoked });
        fetchReleases();
      } catch (err) {
        console.error(err);
      }
    }
  };

  const handleDelete = async (id: number) => {
    if (confirm('Permanently delete this release record?')) {
      try {
        await api.delete(`/admin/releases/${id}`);
        fetchReleases();
      } catch (err) {
        console.error(err);
      }
    }
  };

  const eaPortfolio = [
    {
      title: 'LT v3 H1 (Daily SMC)',
      version: 'v3.10',
      description: 'Smart Money Concepts liquidity tracker with ATR SL/TP, 50% partial close at BE trigger.',
      tags: ['XAUUSD', 'H1', 'ATR SL/TP', 'Auto-Flip'],
      magic: '20260920',
      binaryName: 'LiquidityTracker_v3.10.ex4',
    },
    {
      title: 'LT v3 Valbury DynamicTP',
      version: 'v3.50',
      description: 'Targets real structural liquidity pools (PDH/PDL, Swings) with min 1.5x R:R and auto DST.',
      tags: ['XAUUSD', 'H1', 'Dynamic TP', 'Valbury DST'],
      magic: '20260929',
      binaryName: 'LiquidityTracker_v3.50_DynamicTP.ex4',
    },
    {
      title: 'LT v3 FixedLot Edition',
      version: 'v3.30',
      description: 'Fixed volume risk model (0.05) with stepped trailing stop for disciplined equity curve.',
      tags: ['XAUUSD', 'H1', 'Fixed Lot', 'Stepped Trail'],
      magic: '20260926',
      binaryName: 'LiquidityTracker_v3.30_FixedLot.ex4',
    },
  ];

  return (
    <div className="space-y-6 max-w-7xl mx-auto">
      {/* Page Header */}
      <div className="flex flex-wrap items-center justify-between gap-4 pb-4 border-b border-neutral-200">
        <div>
          <h1 className="text-xl font-bold tracking-tight text-neutral-900">EA Releases & Versioning</h1>
          <p className="text-xs text-neutral-500 mt-0.5">
            Published MT4 Expert Advisor builds with integrity SHA256 hashes and minimum version enforcement
          </p>
        </div>
        <button
          onClick={() => setShowModal(true)}
          className="px-4 py-2 bg-neutral-900 hover:bg-neutral-800 text-white text-xs font-medium rounded-lg transition-colors inline-flex items-center gap-2"
        >
          <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" strokeWidth="2" viewBox="0 0 24 24">
            <path d="M12 5v14M5 12h14" />
          </svg>
          Publish Release
        </button>
      </div>

      {/* MT4 Algorithm Portfolio Overview (Relocated from Home) */}
      <div>
        <div className="flex items-center justify-between mb-3 px-1">
          <div>
            <h3 className="text-sm font-bold text-neutral-900 uppercase">Algorithm Architecture & Variants</h3>
            <p className="text-xs text-neutral-500">
              Active compiled build specifications (.ex4 binary distribution only — source protected)
            </p>
          </div>
          <span className="text-xs font-mono text-neutral-400">XAUUSD H1 Core</span>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          {eaPortfolio.map((ea, idx) => (
            <div
              key={idx}
              className="bg-white border border-neutral-200 rounded-xl p-5 flex flex-col justify-between"
            >
              <div>
                <div className="flex items-center justify-between mb-2">
                  <h4 className="text-sm font-bold text-neutral-900">{ea.title}</h4>
                  <span className="text-[10px] font-mono border border-neutral-200 px-1.5 py-0.5 rounded bg-neutral-50 text-neutral-600">
                    {ea.version}
                  </span>
                </div>
                <p className="text-xs text-neutral-600 mb-4 leading-relaxed line-clamp-2">
                  {ea.description}
                </p>

                <div className="flex flex-wrap gap-1.5 mb-4">
                  {ea.tags.map((tag, tIdx) => (
                    <span
                      key={tIdx}
                      className="px-2 py-0.5 rounded-full text-[10px] font-medium border border-neutral-200 bg-neutral-50 text-neutral-700"
                    >
                      {tag}
                    </span>
                  ))}
                </div>
              </div>

              <div className="pt-3 border-t border-neutral-100 flex items-center justify-between text-xs">
                <span className="font-mono text-[11px] text-neutral-500">Magic: {ea.magic}</span>
                <span className="font-mono text-[10px] text-neutral-500 bg-neutral-100 border border-neutral-200 px-2 py-0.5 rounded">
                  {ea.binaryName}
                </span>
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* Main Table Card */}
      <div className="bg-white border border-neutral-200 rounded-xl overflow-hidden shadow-none">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-neutral-50 text-neutral-500 font-semibold uppercase tracking-wider border-b border-neutral-200">
              <tr>
                <th className="px-5 py-3.5">Version</th>
                <th className="px-5 py-3.5">Min Supported</th>
                <th className="px-5 py-3.5">SHA256 Integrity Hash</th>
                <th className="px-5 py-3.5">Status</th>
                <th className="px-5 py-3.5">Published</th>
                <th className="px-5 py-3.5 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-neutral-100 text-neutral-800">
              {loading ? (
                <tr>
                  <td colSpan={6} className="px-5 py-8 text-center text-neutral-400 font-mono">
                    Loading releases...
                  </td>
                </tr>
              ) : releases.length ? (
                releases.map((rel) => (
                  <tr key={rel.id} className="hover:bg-neutral-50/70 transition-colors">
                    <td className="px-5 py-3.5 font-mono font-bold text-neutral-900">
                      v{rel.version}
                    </td>
                    <td className="px-5 py-3.5 font-mono text-neutral-600">v{rel.min_supported}</td>
                    <td className="px-5 py-3.5">
                      <span className="font-mono text-[11px] text-neutral-600 bg-neutral-100 px-2 py-0.5 rounded border border-neutral-200">
                        {rel.sha256_hash?.length > 20
                          ? `${rel.sha256_hash.slice(0, 10)}...${rel.sha256_hash.slice(-8)}`
                          : rel.sha256_hash || 'None'}
                      </span>
                    </td>
                    <td className="px-5 py-3.5">
                      {rel.revoked ? (
                        <span className="inline-flex items-center px-2 py-0.5 rounded-full text-[10px] font-medium border border-neutral-400 bg-neutral-100 text-neutral-600">
                          REVOKED
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-medium border border-neutral-900 bg-neutral-900 text-white">
                          <span className="w-1.5 h-1.5 rounded-full bg-white inline-block" />
                          ACTIVE
                        </span>
                      )}
                    </td>
                    <td className="px-5 py-3.5 text-neutral-500 font-mono">
                      {new Date(rel.created_at).toLocaleDateString()}
                    </td>
                    <td className="px-5 py-3.5 text-right">
                      <div className="inline-flex items-center gap-2">
                        <button
                          onClick={() => handleToggleRevoke(rel.id, rel.revoked)}
                          className="px-2.5 py-1 border border-neutral-200 hover:border-neutral-900 text-neutral-700 hover:text-neutral-900 rounded-md text-[11px] font-medium transition-colors bg-white"
                        >
                          {rel.revoked ? 'Reinstate' : 'Revoke'}
                        </button>
                        <button
                          onClick={() => handleDelete(rel.id)}
                          className="px-1.5 py-1 text-neutral-400 hover:text-neutral-900 text-[11px]"
                        >
                          ✕
                        </button>
                      </div>
                    </td>
                  </tr>
                ))
              ) : (
                <tr>
                  <td colSpan={6} className="px-5 py-10 text-center text-neutral-400 font-mono">
                    No EA releases published yet. Click &quot;Publish Release&quot; to define a version.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Publish Release Modal */}
      {showModal && (
        <div className="fixed inset-0 bg-neutral-900/40 backdrop-blur-xs flex items-center justify-center p-4 z-50">
          <div className="bg-white border border-neutral-900 rounded-xl p-6 max-w-md w-full shadow-none">
            <div className="flex items-center justify-between pb-3 mb-4 border-b border-neutral-100">
              <h3 className="text-sm font-bold text-neutral-900">Publish EA Release</h3>
              <button
                onClick={() => setShowModal(false)}
                className="text-neutral-400 hover:text-neutral-900 text-sm font-mono"
              >
                ✕
              </button>
            </div>

            {/* Inline Error Banner */}
            {error && (
              <div className="mb-4 p-3 border border-neutral-900 bg-neutral-50 rounded-lg text-xs text-neutral-900 flex items-start justify-between gap-2">
                <div className="flex items-start gap-2">
                  <span className="font-bold shrink-0">!</span>
                  <span>{error}</span>
                </div>
                <button
                  type="button"
                  onClick={() => setError(null)}
                  className="text-neutral-400 hover:text-neutral-900 text-xs px-1"
                >
                  ✕
                </button>
              </div>
            )}

            <form onSubmit={handleSubmit} className="space-y-4">
              <div>
                <label className="block text-xs font-medium text-neutral-700 uppercase tracking-wider mb-1.5">
                  Release Version (e.g. 3.50)
                </label>
                <input
                  type="text"
                  required
                  placeholder="3.50"
                  className="w-full px-3 py-2 text-xs bg-white border border-neutral-300 rounded-lg text-neutral-900 focus:outline-none focus:border-neutral-900 font-mono"
                  value={formData.version}
                  onChange={(e) => {
                    setError(null);
                    setFormData({ ...formData, version: e.target.value });
                  }}
                />
              </div>

              <div>
                <label className="block text-xs font-medium text-neutral-700 uppercase tracking-wider mb-1.5">
                  Minimum Supported Version
                </label>
                <input
                  type="text"
                  required
                  placeholder="3.40"
                  className="w-full px-3 py-2 text-xs bg-white border border-neutral-300 rounded-lg text-neutral-900 focus:outline-none focus:border-neutral-900 font-mono"
                  value={formData.min_supported}
                  onChange={(e) => {
                    setError(null);
                    setFormData({ ...formData, min_supported: e.target.value });
                  }}
                />
              </div>

              <div>
                <label className="block text-xs font-medium text-neutral-700 uppercase tracking-wider mb-1.5">
                  SHA-256 Binary Hash
                </label>
                <input
                  type="text"
                  required
                  placeholder="e.g. e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
                  className="w-full px-3 py-2 text-xs bg-white border border-neutral-300 rounded-lg text-neutral-900 focus:outline-none focus:border-neutral-900 font-mono"
                  value={formData.sha256_hash}
                  onChange={(e) => {
                    setError(null);
                    setFormData({ ...formData, sha256_hash: e.target.value });
                  }}
                />
              </div>

              {/* Button Pair Pattern */}
              <div className="flex items-center justify-end gap-3 pt-4 border-t border-neutral-100 mt-5">
                <button
                  type="button"
                  onClick={() => setShowModal(false)}
                  className="px-4 py-2 border border-neutral-300 hover:border-neutral-900 text-neutral-700 text-xs font-medium rounded-lg transition-colors"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={submitting}
                  className={`px-4 py-2 bg-neutral-900 hover:bg-neutral-800 text-white text-xs font-medium rounded-lg transition-colors flex items-center gap-2 ${
                    submitting ? 'opacity-60 cursor-not-allowed' : ''
                  }`}
                >
                  {submitting ? 'Publishing...' : 'Publish Version'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
