import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { api, ApiError, setToken } from '../api/client';

interface LoginResponse {
  access_token?: string;
  token?: string;
  token_type?: string;
}

export function Login() {
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const navigate = useNavigate();

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setLoading(true);
    try {
      const response = await api.post<LoginResponse>('/admin/auth/login', { username, password });
      const token = response.access_token || response.token;
      if (token) {
        setToken(token);
        navigate('/');
      } else {
        setError('Token autentikasi tidak ditemukan dari server');
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Login failed. Please check your credentials.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-neutral-100 flex items-center justify-center p-4 font-sans antialiased text-neutral-900">
      <div className="w-full max-w-sm bg-white border border-neutral-900 rounded-2xl p-7 flex flex-col">
        {/* Mockup Window Indicator */}
        <div className="flex items-center justify-between pb-4 border-b border-neutral-100 mb-6">
          <div className="flex items-center gap-1.5">
            <span className="w-2.5 h-2.5 rounded-full bg-neutral-300 border border-neutral-400 inline-block" />
            <span className="w-2.5 h-2.5 rounded-full bg-neutral-300 border border-neutral-400 inline-block" />
            <span className="w-2.5 h-2.5 rounded-full bg-neutral-300 border border-neutral-400 inline-block" />
          </div>
          <span className="text-[11px] font-mono text-neutral-400 uppercase tracking-wider">
            auth.console
          </span>
        </div>

        {/* Title */}
        <div className="mb-6">
          <h1 className="text-xl font-bold tracking-tight text-neutral-900">Sign In</h1>
          <p className="text-xs text-neutral-500 mt-1">
            Access EA Platform operational controls
          </p>
        </div>

        {/* Error Alert */}
        {error && (
          <div className="mb-5 p-3 rounded-lg border border-neutral-900 bg-neutral-50 text-neutral-900 text-xs font-medium flex items-start gap-2">
            <span className="font-bold">!</span>
            <span>{error}</span>
          </div>
        )}

        {/* Form */}
        <form onSubmit={handleLogin} className="space-y-4">
          <div>
            <label className="block text-xs font-medium text-neutral-700 uppercase tracking-wider mb-1.5">
              Username
            </label>
            <input
              type="text"
              required
              placeholder="e.g. admin"
              className="w-full px-3.5 py-2 text-sm bg-white border border-neutral-300 rounded-lg text-neutral-900 placeholder:text-neutral-400 focus:outline-none focus:border-neutral-900 transition-colors"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
            />
          </div>

          <div>
            <label className="block text-xs font-medium text-neutral-700 uppercase tracking-wider mb-1.5">
              Password
            </label>
            <input
              type="password"
              required
              placeholder="••••••••"
              className="w-full px-3.5 py-2 text-sm bg-white border border-neutral-300 rounded-lg text-neutral-900 placeholder:text-neutral-400 focus:outline-none focus:border-neutral-900 transition-colors"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </div>

          <button
            type="submit"
            disabled={loading}
            className="w-full py-2.5 mt-2 bg-neutral-900 hover:bg-neutral-800 disabled:bg-neutral-400 text-white font-medium text-xs rounded-lg transition-colors flex items-center justify-center gap-2"
          >
            {loading ? 'Authenticating...' : 'Sign In to Console →'}
          </button>
        </form>

        <div className="pt-6 mt-6 border-t border-neutral-100 text-center">
          <span className="text-[11px] font-mono text-neutral-400">
            SECURED WITH JWT // PORT 80
          </span>
        </div>
      </div>
    </div>
  );
}
