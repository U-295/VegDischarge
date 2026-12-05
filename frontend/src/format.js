export const ts = (iso) => (iso ? new Date(iso).getTime() : null)

export const inr = (v) =>
  `₹${Number(v ?? 0).toLocaleString('en-IN', { minimumFractionDigits: 0, maximumFractionDigits: 2 })}`

export function clock(seconds) {
  if (seconds == null) return '--:--'
  const neg = seconds < 0
  const s = Math.abs(Math.round(seconds))
  const h = Math.floor(s / 3600)
  const m = Math.floor((s % 3600) / 60)
  const sec = s % 60
  const body = h ? `${h}:${String(m).padStart(2, '0')}:${String(sec).padStart(2, '0')}` : `${m}:${String(sec).padStart(2, '0')}`
  return (neg ? '+' : '') + body
}

export const secondsUntil = (iso, now) => (iso ? (ts(iso) - now) / 1000 : null)
export const secondsSince = (iso, now) => (iso ? (now - ts(iso)) / 1000 : null)
export const minutes = (sec) => (sec == null ? '—' : `${(sec / 60).toFixed(1)} min`)
export const timeOfDay = (iso) => (iso ? new Date(iso).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' }) : '')

export const STATUS = {
  admitted: { label: 'Awaiting sign-off', tone: 'slate' },
  clearing: { label: 'Dept. clearance', tone: 'sky' },
  auditing: { label: 'Auditing', tone: 'violet' },
  audit_blocked: { label: 'Audit blocked', tone: 'rose' },
  audit_passed: { label: 'Audit passed', tone: 'emerald' },
  awaiting_insurer: { label: 'With insurer', tone: 'amber' },
  insurer_query: { label: 'Insurer query', tone: 'rose' },
  approved: { label: 'Approved', tone: 'emerald' },
  discharged: { label: 'Bed cleaning', tone: 'teal' },
  completed: { label: 'Bed handed to ER', tone: 'emerald' },
}

export const TRIAGE = {
  RED: 'bg-rose-500 text-white',
  ORANGE: 'bg-orange-500 text-white',
  YELLOW: 'bg-yellow-400 text-slate-900',
  GREEN: 'bg-emerald-500 text-white',
}
