import React from 'react';

export default function AuditTab({ auditLogs }) {
  return (
    <section className="space-y-4">
      <div className="flex justify-end">
        <a href="/audit/export" className="px-4 py-2 bg-indigo-600 hover:bg-indigo-500 rounded-lg text-xs font-medium">
          Export CSV
        </a>
      </div>
      <div className="overflow-x-auto bg-slate-900 border border-slate-800 rounded-xl">
        <table className="w-full text-left text-xs">
          <thead className="border-b border-slate-800 text-slate-400">
            <tr>
              <th className="p-3">Time</th>
              <th className="p-3">Actor</th>
              <th className="p-3">Event</th>
              <th className="p-3">Tool</th>
              <th className="p-3">Tier</th>
              <th className="p-3">Status</th>
            </tr>
          </thead>
          <tbody>
            {auditLogs.map((l) => (
              <tr key={l.id} className="border-b border-slate-800/50">
                <td className="p-3 text-slate-400">{l.timestamp?.slice(11, 19)}</td>
                <td className="p-3">{l.actor}</td>
                <td className="p-3">{l.event_type}</td>
                <td className="p-3 font-mono">{l.tool_name || '-'}</td>
                <td className="p-3">{l.risk_tier || '-'}</td>
                <td className="p-3">{l.status}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
