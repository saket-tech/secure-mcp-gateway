import React, { useState } from 'react';

export default function LoginPage({ onAuthSuccess }) {
  const [mode, setMode] = useState('login');
  const [username, setUsername] = useState('admin-user');
  const [password, setPassword] = useState('admin123');
  const [role, setRole] = useState('reviewer');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  const submit = async (e) => {
    e.preventDefault();
    setError('');
    setLoading(true);
    try {
      const endpoint = mode === 'login' ? '/auth/token' : '/auth/register';
      const body = mode === 'login' ? { username, password } : { username, password, role };
      const res = await fetch(endpoint, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      });
      const data = await res.json();
      if (!res.ok) {
        setError(data.detail || 'Authentication failed');
      } else {
        onAuthSuccess(data.access_token, data.role, data.username || username);
      }
    } catch {
      setError('Cannot reach backend server');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex items-center justify-center p-6">
      <div className="w-full max-w-md bg-slate-900 border border-slate-800 rounded-2xl p-6 space-y-5 shadow-xl">
        <div>
          <h1 className="text-xl font-bold tracking-tight">Secure MCP Governance Gateway</h1>
          <p className="text-xs text-slate-400 mt-1">
            {mode === 'login' ? 'Sign in to access the Governance Console' : 'Create a new RBAC account'}
          </p>
        </div>

        <div className="flex gap-2 bg-slate-950 p-1 rounded-lg border border-slate-800">
          <button
            type="button"
            onClick={() => { setMode('login'); setError(''); }}
            className={`flex-1 py-1.5 rounded-md text-xs font-medium ${mode === 'login' ? 'bg-indigo-600 text-white' : 'text-slate-400'}`}
          >
            Login
          </button>
          <button
            type="button"
            onClick={() => { setMode('register'); setError(''); }}
            className={`flex-1 py-1.5 rounded-md text-xs font-medium ${mode === 'register' ? 'bg-indigo-600 text-white' : 'text-slate-400'}`}
          >
            Register
          </button>
        </div>

        <form onSubmit={submit} className="space-y-3">
          <div>
            <label className="block text-xs text-slate-400 mb-1">Username</label>
            <input
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              required
              className="w-full bg-slate-950 border border-slate-700 rounded-lg px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="block text-xs text-slate-400 mb-1">Password</label>
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
              className="w-full bg-slate-950 border border-slate-700 rounded-lg px-3 py-2 text-sm"
            />
          </div>
          {mode === 'register' && (
            <div>
              <label className="block text-xs text-slate-400 mb-1">Role</label>
              <select
                value={role}
                onChange={(e) => setRole(e.target.value)}
                className="w-full bg-slate-950 border border-slate-700 rounded-lg px-3 py-2 text-sm"
              >
                <option value="admin">admin</option>
                <option value="reviewer">reviewer</option>
                <option value="viewer">viewer</option>
              </select>
            </div>
          )}
          {error && <p className="text-xs text-rose-400">{error}</p>}
          <button
            type="submit"
            disabled={loading}
            className="w-full py-2.5 bg-indigo-600 hover:bg-indigo-500 rounded-lg text-sm font-medium disabled:opacity-50"
          >
            {loading ? 'Please wait...' : mode === 'login' ? 'Sign In' : 'Create Account'}
          </button>
        </form>

        {mode === 'login' && (
          <div className="pt-3 border-t border-slate-800 flex flex-wrap gap-2">
            <span className="text-xs text-slate-500 w-full">Quick-fill demo accounts:</span>
            {[
              ['admin-user', 'admin123'],
              ['reviewer-user', 'reviewer123'],
              ['viewer-user', 'viewer123'],
            ].map(([u, p]) => (
              <button
                key={u}
                type="button"
                onClick={() => { setUsername(u); setPassword(p); }}
                className="text-xs px-2.5 py-1 bg-slate-800 hover:bg-slate-700 rounded text-slate-300"
              >
                {u}
              </button>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
