import React from 'react';
import { TIER_BADGE } from '../constants';

export default function PoliciesTab({ policies, role, onUpdatePolicy }) {
  return (
    <section className="grid gap-3">
      {policies.map((p) => (
        <div key={p.tool_name} className="bg-slate-900 border border-slate-800 rounded-xl p-4 flex items-center justify-between">
          <div>
            <p className="font-semibold">{p.tool_name}</p>
            <p className="text-xs text-slate-400">{p.description}</p>
          </div>
          <div className="flex items-center gap-2">
            {['GREEN', 'YELLOW', 'RED'].map((tier) => (
              <button
                key={tier}
                disabled={role !== 'admin'}
                onClick={() => onUpdatePolicy(p.tool_name, tier)}
                className={`px-3 py-1 rounded text-xs font-medium border ${p.risk_tier === tier ? TIER_BADGE[tier] : 'border-slate-700 text-slate-400'} disabled:opacity-40`}
              >
                {tier}
              </button>
            ))}
          </div>
        </div>
      ))}
    </section>
  );
}
