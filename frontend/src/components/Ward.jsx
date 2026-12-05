import { BedDouble, ShieldCheck, Landmark } from 'lucide-react'
import { Card, Chip } from './ui'
import { STATUS, clock, secondsSince } from '../format'

export default function WardList({ cases, selected, onSelect, now }) {
  return (
    <Card title="Ward discharges" icon={BedDouble} tone="emerald" right={<span className="text-xs text-slate-500">{cases.length} today</span>}>
      <ul className="-mx-2 space-y-1.5">
        {cases.map((c) => {
          const st = STATUS[c.status] || { label: c.status, tone: 'slate' }
          const elapsed = c.timeline.signoff_at && c.status !== 'completed' ? secondsSince(c.timeline.signoff_at, now) : null
          const active = c.id === selected
          return (
            <li key={c.id}>
              <button
                onClick={() => onSelect(c.id)}
                className={`w-full rounded-lg px-3 py-2.5 text-left transition ${active ? 'bg-gradient-to-r from-emerald-500/15 to-cyan-500/5 ring-1 ring-emerald-400/40 shadow-lg shadow-emerald-500/5' : 'hover:bg-white/[0.04]'}`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="truncate font-medium text-slate-100">{c.patient_name}</span>
                  <span className="font-mono text-xs text-slate-500">{c.bed_id}</span>
                </div>
                <div className="mt-0.5 truncate text-xs text-slate-400">{c.procedure || c.diagnosis}</div>
                <div className="mt-2 flex items-center justify-between gap-2">
                  <Chip tone={st.tone}>{st.label}</Chip>
                  <span className="flex items-center gap-2 text-[11px] text-slate-500">
                    {c.payer_type === 'pmjay' ? <Landmark size={12} /> : <ShieldCheck size={12} />}
                    {c.payer_type === 'pmjay' ? 'PM-JAY' : 'Insurer'}
                    {elapsed != null && <span className="font-mono text-sky-300">T+{clock(elapsed)}</span>}
                  </span>
                </div>
              </button>
            </li>
          )
        })}
      </ul>
    </Card>
  )
}
