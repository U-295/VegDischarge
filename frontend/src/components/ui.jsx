import { Loader2 } from 'lucide-react'

const TONES = {
  slate: 'bg-slate-700/50 text-slate-200 ring-slate-500/30',
  sky: 'bg-sky-500/15 text-sky-300 ring-sky-400/30',
  violet: 'bg-violet-500/15 text-violet-300 ring-violet-400/30',
  fuchsia: 'bg-fuchsia-500/15 text-fuchsia-300 ring-fuchsia-400/30',
  rose: 'bg-rose-500/15 text-rose-300 ring-rose-400/30',
  emerald: 'bg-emerald-500/15 text-emerald-300 ring-emerald-400/30',
  amber: 'bg-amber-500/15 text-amber-300 ring-amber-400/30',
  teal: 'bg-teal-500/15 text-teal-300 ring-teal-400/30',
}

export function Chip({ tone = 'slate', children, className = '' }) {
  return (
    <span className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-medium ring-1 ring-inset ${TONES[tone]} ${className}`}>
      {children}
    </span>
  )
}

const ICON_TINT = {
  emerald: 'from-emerald-400/25 to-emerald-500/5 text-emerald-300',
  sky: 'from-sky-400/25 to-sky-500/5 text-sky-300',
  violet: 'from-violet-400/25 to-fuchsia-500/10 text-violet-200',
  amber: 'from-amber-400/25 to-amber-500/5 text-amber-300',
  rose: 'from-rose-400/25 to-rose-500/5 text-rose-300',
  teal: 'from-teal-400/25 to-teal-500/5 text-teal-300',
  slate: 'from-slate-400/20 to-slate-500/5 text-slate-300',
}
const TOP_GLOW = {
  emerald: 'via-emerald-400/60', sky: 'via-sky-400/60', violet: 'via-fuchsia-400/60', amber: 'via-amber-400/60',
  rose: 'via-rose-400/70', teal: 'via-teal-400/60', slate: 'via-slate-400/30',
}

/** Glass card. `accent` = optional border class; `tone` tints the icon and the top glow line. */
export function Card({ title, subtitle, icon: Icon, right, children, className = '', accent, tone = 'slate', ai = false, bodyClass = 'p-4' }) {
  return (
    <section className={`relative overflow-hidden rounded-2xl border bg-gradient-to-b from-slate-900/85 to-slate-950/85 shadow-2xl shadow-black/40 backdrop-blur-xl ${accent || 'border-white/[0.07]'} ${ai ? 'ai-border' : ''} ${className}`}>
      <div className={`pointer-events-none absolute inset-x-6 top-0 h-px bg-gradient-to-r from-transparent ${TOP_GLOW[tone]} to-transparent`} />
      {title && (
        <header className="flex items-center justify-between gap-3 border-b border-white/[0.06] px-4 py-3">
          <div className="flex min-w-0 items-center gap-3">
            {Icon && (
              <span className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-gradient-to-br ring-1 ring-white/10 ${ICON_TINT[tone]}`}>
                <Icon size={16} />
              </span>
            )}
            <div className="min-w-0">
              <h3 className="font-display truncate text-[15px] font-semibold tracking-tight text-white">{title}</h3>
              {subtitle && <p className="truncate text-[11px] text-slate-400">{subtitle}</p>}
            </div>
          </div>
          {right}
        </header>
      )}
      <div className={bodyClass}>{children}</div>
    </section>
  )
}

const BTN = {
  primary: 'bg-gradient-to-r from-emerald-400 to-cyan-400 text-slate-950 shadow-lg shadow-emerald-500/20 hover:brightness-110',
  ai: 'bg-gradient-to-r from-violet-500 to-fuchsia-500 text-white shadow-lg shadow-fuchsia-500/25 hover:brightness-110',
  danger: 'bg-rose-500 text-white hover:bg-rose-400',
  ghost: 'bg-white/[0.04] text-slate-200 ring-1 ring-white/10 hover:bg-white/[0.08]',
  amber: 'bg-gradient-to-r from-amber-300 to-orange-400 text-slate-950 shadow-lg shadow-amber-500/20 hover:brightness-110',
}

export function Button({ variant = 'primary', busy, icon: Icon, children, className = '', ...props }) {
  return (
    <button
      {...props}
      disabled={busy || props.disabled}
      className={`inline-flex items-center justify-center gap-2 rounded-xl px-3.5 py-2 text-sm font-semibold transition active:scale-[.98] disabled:cursor-not-allowed disabled:opacity-45 disabled:shadow-none ${BTN[variant]} ${className}`}
    >
      {busy ? <Loader2 size={15} className="animate-spin" /> : Icon && <Icon size={15} />}
      {children}
    </button>
  )
}

export function Stat({ label, value, sub, tone = 'text-slate-100', icon: Icon }) {
  return (
    <div className="relative overflow-hidden rounded-xl bg-white/[0.03] px-3.5 py-3 ring-1 ring-white/[0.06]">
      <div className="flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
        {Icon && <Icon size={12} />}{label}
      </div>
      <div className={`font-display mt-0.5 text-xl font-bold tabular-nums ${tone}`}>{value}</div>
      {sub && <div className="mt-0.5 text-[11px] text-slate-500">{sub}</div>}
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
      <svg width={size} height={size} className="-rotate-90" style={{ filter: `drop-shadow(0 0 10px ${color}55)` }}>
        <circle cx={size / 2} cy={size / 2} r={r} stroke="#1e293b" strokeWidth={stroke} fill="none" />
        <circle cx={size / 2} cy={size / 2} r={r} stroke={color} strokeWidth={stroke} fill="none"
          strokeDasharray={c} strokeDashoffset={c * (1 - f)} strokeLinecap="round"
          style={{ transition: 'stroke-dashoffset 1s linear' }} />
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center">{children}</div>
    </div>
  )
}
