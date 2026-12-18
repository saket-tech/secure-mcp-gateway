import React, { useCallback, useEffect, useState } from 'react';
import { TABS } from './constants';
import { useEventStream } from './hooks/useEventStream';
import ApprovalsTab from './components/ApprovalsTab';
import AuditTab from './components/AuditTab';
import LoginPage from './components/LoginPage';
import PlaygroundTab from './components/PlaygroundTab';
import PoliciesTab from './components/PoliciesTab';
import ToastContainer from './components/ToastContainer';

export default function App() {
  const [tab, setTab] = useState(0);
  const [token, setToken] = useState(() => localStorage.getItem('mcp_token') || '');
  const [role, setRole] = useState(() => localStorage.getItem('mcp_role') || 'admin');
  const [username, setUsername] = useState(() => localStorage.getItem('mcp_user') || '');
  const [approvals, setApprovals] = useState([]);
  const [policies, setPolicies] = useState([]);
  const [auditLogs, setAuditLogs] = useState([]);
  const [liveEvents, setLiveEvents] = useState([]);
  const [playgroundResult, setPlaygroundResult] = useState(null);
  const [agentId, setAgentId] = useState('agent-alpha');
  const [toasts, setToasts] = useState([]);
  const [nowMs, setNowMs] = useState(() => Date.now());

  const addToast = useCallback((message, kind = 'info') => {
    const id = `${Date.now()}-${Math.random()}`;
    setToasts((prev) => [...prev, { id, message, kind }]);
    setTimeout(() => setToasts((prev) => prev.filter((t) => t.id !== id)), 4000);
  }, []);

  useEffect(() => {
    const timer = setInterval(() => setNowMs(Date.now()), 1000);
    return () => clearInterval(timer);
  }, []);

  const authHeaders = useCallback(
    () => ({ 'Content-Type': 'application/json', Authorization: `Bearer ${token}` }),
    [token]
  );

  const fetchAll = useCallback(async (tok) => {
    if (!tok) return;
    const h = { Authorization: `Bearer ${tok}` };
    const [a, p, l] = await Promise.all([
      fetch('/approvals', { headers: h }).then((r) => r.json()),
      fetch('/policies', { headers: h }).then((r) => r.json()),
      fetch('/audit', { headers: h }).then((r) => r.json()),
    ]);
    if (Array.isArray(a)) setApprovals(a);
    if (Array.isArray(p)) setPolicies(p);
    if (Array.isArray(l)) setAuditLogs(l);
  }, []);

  useEffect(() => {
    if (token) fetchAll(token);
  }, [token, fetchAll]);

  const handleAuthSuccess = (newToken, newRole, newUser) => {
    localStorage.setItem('mcp_token', newToken);
    localStorage.setItem('mcp_role', newRole);
    localStorage.setItem('mcp_user', newUser);
    setToken(newToken);
    setRole(newRole);
    setUsername(newUser);
  };

  const handleSignOut = () => {
    localStorage.removeItem('mcp_token');
    localStorage.removeItem('mcp_role');
    localStorage.removeItem('mcp_user');
    setToken('');
    setApprovals([]);
    setPolicies([]);
    setAuditLogs([]);
  };

  const handleSseEvent = useCallback(
    (type, payload) => {
      const d = payload?.data || {};
      setLiveEvents((prev) => [{ type, ...payload }, ...prev].slice(0, 8));

      if (type === 'approval_created' && d.id) {
        setApprovals((prev) => (prev.some((a) => a.id === d.id) ? prev : [d, ...prev]));
        addToast(`New ${d.risk_tier} approval required: ${d.tool_name}`, 'warn');
      } else if (type === 'approval_updated' && d.id) {
        setApprovals((prev) => prev.map((a) => (a.id === d.id ? { ...a, status: d.status, decided_by: d.decided_by } : a)));
        addToast(`Approval ${d.id.slice(0, 8)} -> ${d.status}`, d.status === 'EXECUTED' ? 'success' : 'info');
      } else if (type === 'policy_updated' && d.tool_name) {
        setPolicies((prev) => prev.map((p) => (p.tool_name === d.tool_name ? { ...p, risk_tier: d.risk_tier } : p)));
        addToast(`Policy ${d.tool_name} updated to ${d.risk_tier}`, 'info');
      }
      if (token) {
        fetch('/audit', { headers: { Authorization: `Bearer ${token}` } })
          .then((r) => r.json())
          .then((l) => { if (Array.isArray(l)) setAuditLogs(l); })
          .catch(() => {});
      }
    },
    [addToast, token]
  );

  const sseConnected = useEventStream(handleSseEvent);

  const decideApproval = async (id, decision) => {
    const res = await fetch(`/approvals/${id}/decide`, {
      method: 'POST',
      headers: authHeaders(),
      body: JSON.stringify({ decision }),
    });
    if (!res.ok) {
      const err = await res.json();
      addToast(err.detail || 'Action failed', 'error');
    }
  };

  const updatePolicy = async (toolName, riskTier) => {
    const res = await fetch(`/policies/${toolName}`, {
      method: 'PUT',
      headers: authHeaders(),
      body: JSON.stringify({ risk_tier: riskTier }),
    });
    if (!res.ok) {
      const err = await res.json();
      addToast(err.detail || 'Policy update failed', 'error');
    }
  };

  const runPreset = async (preset) => {
    const res = await fetch('/mcp/invoke', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ agent_id: agentId, tool_name: preset.tool_name, arguments: preset.arguments }),
    });
    const data = await res.json();
    setPlaygroundResult({ status: res.status, data });
    if (res.status >= 400) addToast(`HTTP ${res.status}: ${preset.label}`, 'error');
    fetchAll(token);
  };

  if (!token) {
    return <LoginPage onAuthSuccess={handleAuthSuccess} />;
  }

  const pendingCount = approvals.filter((a) => a.status === 'PENDING').length;
  const executedCount = auditLogs.filter((l) => l.status === 'EXECUTED').length;
  const blockedCount = auditLogs.filter((l) => l.status === 'BLOCKED' || l.status === 'REJECTED').length;

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 p-6 max-w-7xl mx-auto">
      <ToastContainer toasts={toasts} />

      <header className="flex flex-wrap items-center justify-between gap-4 pb-6 border-b border-slate-800">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Secure MCP Governance Gateway</h1>
          <p className="text-sm text-slate-400">Fail-Closed Risk Classifier • Bidirectional GitHub/Slack • Zero-Polling SSE</p>
        </div>
        <div className="flex items-center gap-3">
          <span className={`px-2.5 py-1 rounded-full text-xs font-medium border ${sseConnected ? 'bg-emerald-500/15 text-emerald-300 border-emerald-500/40' : 'bg-rose-500/15 text-rose-300 border-rose-500/40'}`}>
            SSE: {sseConnected ? 'LIVE (<100ms)' : 'RECONNECTING'}
          </span>
          <span className="text-xs px-2.5 py-1 rounded bg-slate-900 border border-slate-800 text-slate-300">
            {username} ({role})
          </span>
          <button onClick={() => fetchAll(token)} className="px-3 py-1.5 bg-slate-900 hover:bg-slate-800 border border-slate-700 rounded text-xs">
            Sync
          </button>
          <button onClick={handleSignOut} className="px-3 py-1.5 bg-rose-600/20 hover:bg-rose-600/30 border border-rose-500/40 text-rose-200 rounded text-xs">
            Sign Out
          </button>
        </div>
      </header>

      <section className="grid grid-cols-2 md:grid-cols-4 gap-4 my-6">
        <div className="bg-slate-900 border border-slate-800 rounded-xl p-4">
          <p className="text-xs text-slate-400">Pending RED Approvals</p>
          <p className="text-2xl font-bold text-rose-400 mt-1">{pendingCount}</p>
        </div>
        <div className="bg-slate-900 border border-slate-800 rounded-xl p-4">
          <p className="text-xs text-slate-400">Executed Actions</p>
          <p className="text-2xl font-bold text-emerald-400 mt-1">{executedCount}</p>
        </div>
        <div className="bg-slate-900 border border-slate-800 rounded-xl p-4">
          <p className="text-xs text-slate-400">Blocked / Rejected</p>
          <p className="text-2xl font-bold text-amber-400 mt-1">{blockedCount}</p>
        </div>
        <div className="bg-slate-900 border border-slate-800 rounded-xl p-4">
          <p className="text-xs text-slate-400">Total Audit Events</p>
          <p className="text-2xl font-bold text-indigo-400 mt-1">{auditLogs.length}</p>
        </div>
      </section>

      <nav className="flex gap-2 mb-6 border-b border-slate-800 pb-3">
        {TABS.map((name, idx) => (
          <button
            key={name}
            onClick={() => setTab(idx)}
            className={`px-4 py-2 rounded-lg text-sm font-medium transition flex items-center gap-2 ${tab === idx ? 'bg-indigo-600 text-white' : 'bg-slate-900 text-slate-300 hover:bg-slate-800'}`}
          >
            <span>{name}</span>
            {idx === 0 && pendingCount > 0 && (
              <span className="px-1.5 py-0.5 text-xs rounded-full bg-rose-500 text-white">{pendingCount}</span>
            )}
          </button>
        ))}
      </nav>

      {tab === 0 && <ApprovalsTab approvals={approvals} role={role} nowMs={nowMs} onDecide={decideApproval} />}
      {tab === 1 && <PoliciesTab policies={policies} role={role} onUpdatePolicy={updatePolicy} />}
      {tab === 2 && <PlaygroundTab agentId={agentId} setAgentId={setAgentId} playgroundResult={playgroundResult} onRunPreset={runPreset} />}
      {tab === 3 && <AuditTab auditLogs={auditLogs} />}

      {liveEvents.length > 0 && (
        <aside className="mt-8 pt-4 border-t border-slate-800">
          <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-400 mb-2">Live SSE Stream</h2>
          <div className="grid gap-1 text-xs font-mono text-slate-300">
            {liveEvents.map((e, i) => (
              <div key={i} className="bg-slate-900/70 px-3 py-1.5 rounded">{e.type} — {JSON.stringify(e.data)}</div>
            ))}
          </div>
        </aside>
      )}
    </div>
  );
}
