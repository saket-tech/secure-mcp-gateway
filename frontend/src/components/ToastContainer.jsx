import React from 'react';

export default function ToastContainer({ toasts }) {
  return (
    <div className="fixed top-4 right-4 z-50 space-y-2 max-w-sm">
      {toasts.map((t) => (
        <div
          key={t.id}
          className={`px-4 py-2.5 rounded-lg text-xs font-medium shadow-lg border ${
            t.kind === 'error'
              ? 'bg-rose-950/90 border-rose-500/50 text-rose-200'
              : t.kind === 'success'
              ? 'bg-emerald-950/90 border-emerald-500/50 text-emerald-200'
              : 'bg-slate-900/95 border-slate-700 text-slate-200'
          }`}
        >
          {t.message}
        </div>
      ))}
    </div>
  );
}
