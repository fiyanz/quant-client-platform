import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { api } from '../api/client';

interface LoginResponse {
  access_token?: string;
  token?: string;
  token_type?: string;
}

export function Login() {
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const navigate = useNavigate();

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    try {
      const response = await api.post<LoginResponse>('/admin/auth/login', { username, password });
      const token = response.access_token || response.token;
      if (token) {
        localStorage.setItem('token', token);
        navigate('/');
      } else {
        setError('Token autentikasi tidak ditemukan dari server');
      }
    } catch (err: any) {
      setError(err.message || 'Login failed');
    }
  };


  return (
    <div className="flex h-screen items-center justify-center bg-slate-800 text-white font-inter">
      <div className="w-full max-w-md p-8 bg-slate-700 border border-slate-600 shadow-xl rounded-none">
        <h1 className="text-2xl font-bold mb-6 text-center">EA Platform Admin</h1>
        {error && <div className="mb-4 p-3 bg-red-500 text-white rounded-none">{error}</div>}
        <form onSubmit={handleLogin} className="space-y-4">
          <div>
            <label className="block text-sm font-medium mb-1">Username</label>
            <input
              type="text"
              required
              className="w-full px-3 py-2 bg-slate-800 border border-slate-600 rounded-none focus:outline-none focus:border-blue-500"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
            />
          </div>
          <div>
            <label className="block text-sm font-medium mb-1">Password</label>
            <input
              type="password"
              required
              className="w-full px-3 py-2 bg-slate-800 border border-slate-600 rounded-none focus:outline-none focus:border-blue-500"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </div>
          <button
            type="submit"
            className="w-full py-2 bg-blue-500 hover:bg-blue-600 text-white font-medium rounded-none transition-colors"
          >
            Sign In
          </button>
        </form>
      </div>
    </div>
  );
}
