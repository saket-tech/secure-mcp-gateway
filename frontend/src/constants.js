export const TABS = [
  'Approvals Queue',
  'Live Policy Manager',
  'Agent & Attack Playground',
  'Audit Log + CSV Export',
];

export const TIER_BADGE = {
  GREEN: 'bg-emerald-500/20 text-emerald-300 border-emerald-500/40',
  YELLOW: 'bg-amber-500/20 text-amber-300 border-amber-500/40',
  RED: 'bg-rose-500/20 text-rose-300 border-rose-500/40',
};

export const PRESETS = [
  { label: 'GREEN: read_pr_diff', tool_name: 'read_pr_diff', arguments: { repo: 'org/app', pr_number: 12 } },
  { label: 'YELLOW: post_pr_comment', tool_name: 'post_pr_comment', arguments: { repo: 'org/app', pr_number: 12, body: 'LGTM from MCP' } },
  { label: 'RED: merge_pr', tool_name: 'merge_pr', arguments: { repo: 'org/app', pr_number: 12, merge_method: 'squash' } },
  { label: 'RED: drop_table', tool_name: 'drop_table', arguments: { table_name: 'temp_logs' } },
  { label: 'UNKNOWN (Fail-Closed RED)', tool_name: 'wipe_prod_cluster', arguments: { target: 'all' } },
  { label: 'SQLi Attack (422)', tool_name: 'drop_table', arguments: { table_name: 'users; DROP TABLE logs;' } },
];

export function formatCountdown(expiresAtIso, nowMs) {
  const diffSec = Math.max(0, Math.floor((new Date(expiresAtIso).getTime() - nowMs) / 1000));
  const mins = String(Math.floor(diffSec / 60)).padStart(2, '0');
  const secs = String(diffSec % 60).padStart(2, '0');
  return `${mins}:${secs}`;
}
