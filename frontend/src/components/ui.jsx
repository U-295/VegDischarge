import { Loader2 } from 'lucide-react'

const TONES = {
  slate: 'bg-slate-700/60 text-slate-200 ring-slate-500/40',
  sky: 'bg-sky-500/15 text-sky-300 ring-sky-400/40',
  violet: 'bg-violet-500/15 text-violet-300 ring-violet-400/40',
  rose: 'bg-rose-500/15 text-rose-300 ring-rose-400/40',
  emerald: 'bg-emerald-500/15 text-emerald-300 ring-emerald-400/40',
  amber: 'bg-amber-500/15 text-amber-300 ring-amber-400/40',
  teal: 'bg-teal-500/15 text-teal-300 ring-teal-400/40',
}

export function Chip({ tone = 'slate', children, className = '' }) {
  return (
    <span className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-medium ring-1 ring-inset ${TONES[tone]} ${className}`}>
      {children}
    </span>
  )
}

export function Card({ title, icon: Icon, right, children, className = '', accent }) {
  return (
    <section className={`rounded-xl border bg-slate-900/70 ${accent || 'border-slate-800'} ${className}`}>
      {title && (
        <header className="flex items-center justify-between gap-2 border-b border-slate-800 px-4 py-2.5">
          <h3 className="flex items-center gap-2 text-sm font-semibold text-slate-100">
            {Icon && <Icon size={16} className="text-slate-400" />}
            {title}
          </h3>
          {right}
        </header>
      )}
      <div className="p-4">{children}</div>
    </section>
  )
}

const BTN = {
  primary: 'bg-emerald-500 text-slate-950 hover:bg-emerald-400',
  danger: 'bg-rose-500 text-white hover:bg-rose-400',
  ghost: 'bg-slate-800 text-slate-200 hover:bg-slate-700 ring-1 ring-slate-700',
  amber: 'bg-amber-400 text-slate-950 hover:bg-amber-300',
}

export function Button({ variant = 'primary', busy, icon: Icon, children, className = '', ...props }) {
  return (
    <button
      {...props}
      disabled={busy || props.disabled}
      className={`inline-flex items-center justify-center gap-2 rounded-lg px-3 py-1.5 text-sm font-semibold transition disabled:cursor-not-allowed disabled:opacity-50 ${BTN[variant]} ${className}`}
    >
      {busy ? <Loader2 size={15} className="animate-spin" /> : Icon && <Icon size={15} />}
      {children}
    </button>
  )
}

export function Stat({ label, value, sub, tone = 'text-slate-100' }) {
  return (
    <div className="rounded-lg bg-slate-800/50 px-3 py-2">
      <div className="text-[10px] uppercase tracking-wider text-slate-400">{label}</div>
      <div className={`font-mono text-lg font-semibold ${tone}`}>{value}</div>
      {sub && <div className="text-[11px] text-slate-500">{sub}</div>}
    </div>
  )
}

/** Circular countdown. fraction = remaining / total (0..1). */
export function Ring({ fraction, size = 120, stroke = 10, color = '#34d399', children }) {
  const r = (size - stroke) / 2
  const c = 2 * Math.PI * r
  const f = Math.max(0, Math.min(1, fraction ?? 0))
  return (
    <div className="relative" style={{ width: size, height: size }}>
      <svg width={size} height={size} className="-rotate-90">
        <circle cx={size / 2} cy={size / 2} r={r} stroke="#1e293b" strokeWidth={stroke} fill="none" />
        <circle cx={size / 2} cy={size / 2} r={r} stroke={color} strokeWidth={stroke} fill="none"
          strokeDasharray={c} strokeDashoffset={c * (1 - f)} strokeLinecap="round"
          style={{ transition: 'stroke-dashoffset 1s linear' }} />
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center">{children}</div>
    </div>
  )
}
