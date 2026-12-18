import React from 'react';
import { PRESETS } from '../constants';

export default function PlaygroundTab({ agentId, setAgentId, playgroundResult, onRunPreset }) {
  return (
    <section className="space-y-4">
      <div className="flex items-center gap-3">
        <label className="text-sm text-slate-300">Agent ID:</label>
        <input
          value={agentId}
          onChange={(e) => setAgentId(e.target.value)}
          className="bg-slate-900 border border-slate-700 rounded px-3 py-1.5 text-sm"
        />
      </div>
      <div className="flex flex-wrap gap-2">
        {PRESETS.map((p) => (
          <button
            key={p.label}
            onClick={() => onRunPreset(p)}
            className="px-3 py-2 bg-slate-900 hover:bg-slate-800 border border-slate-700 rounded-lg text-xs font-medium"
          >
            {p.label}
          </button>
        ))}
      </div>
      {playgroundResult && (
        <pre className="bg-slate-900 border border-slate-800 rounded-xl p-4 text-xs overflow-auto">
          HTTP {playgroundResult.status}{'\n'}{JSON.stringify(playgroundResult.data, null, 2)}
        </pre>
      )}
    </section>
  );
}
