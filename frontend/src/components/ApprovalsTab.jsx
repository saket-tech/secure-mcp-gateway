import React from 'react';
import { TIER_BADGE, formatCountdown } from '../constants';

export default function ApprovalsTab({ approvals, role, nowMs, onDecide }) {
  const pending = approvals.filter((a) => a.status === 'PENDING');

  return (
    <section className="space-y-3">
      {pending.length === 0 && (
        <div className="bg-slate-900/60 border border-slate-800 rounded-xl p-8 text-center">
          <p className="text-slate-300 font-medium text-sm">Zero Pending Threats — Queue Clear</p>
          <p className="text-slate-500 text-xs mt-1">
            Approved, rejected, and expired items are automatically cleared from this queue and preserved in the Audit Log.
          </p>
        </div>
      )}
      {pending.map((a) => (
        <div key={a.id} className="bg-slate-900 border border-slate-800 rounded-xl p-4 flex flex-wrap items-center justify-between gap-4">
          <div>
            <div className="flex items-center gap-2">
              <span className={`px-2 py-0.5 text-xs rounded border ${TIER_BADGE[a.risk_tier] || TIER_BADGE.RED}`}>
                {a.risk_tier}
              </span>
              <span className="font-semibold">{a.tool_name}</span>
              <span className="text-xs text-slate-400">({a.source}) • {a.agent_id}</span>
              {a.expires_at && (
                <span className="text-xs font-mono text-amber-300 bg-amber-500/10 px-2 py-0.5 rounded">
                  Expires in {formatCountdown(a.expires_at, nowMs)}
                </span>
              )}
            </div>
            {a.arguments_json && (
              <pre className="text-xs text-slate-300 mt-2 bg-slate-950 p-2 rounded">{a.arguments_json}</pre>
            )}
          </div>
          <div className="flex items-center gap-2">
            {role !== 'viewer' ? (
              <>
                <button onClick={() => onDecide(a.id, 'APPROVED')} className="px-3 py-1.5 bg-emerald-600 hover:bg-emerald-500 rounded text-xs font-medium">
                  Approve
                </button>
                <button onClick={() => onDecide(a.id, 'REJECTED')} className="px-3 py-1.5 bg-rose-600 hover:bg-rose-500 rounded text-xs font-medium">
                  Reject
                </button>
              </>
            ) : (
              <span className="text-xs text-slate-500">Read-only (viewer)</span>
            )}
          </div>
        </div>
      ))}
    </section>
  );
}
