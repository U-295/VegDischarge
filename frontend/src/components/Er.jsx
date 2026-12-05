import { BedDouble, Lock, Siren, Sparkles, Trophy } from 'lucide-react'
import { Card, Chip } from './ui'
import { TRIAGE, clock, secondsUntil } from '../format'

const BED_STYLE = {
  occupied: { box: 'border-slate-700 bg-slate-800/40', chip: 'slate', label: 'Occupied' },
  cleaning: { box: 'border-teal-500/60 bg-teal-500/10', chip: 'teal', label: 'Cleaning' },
  ready: { box: 'border-emerald-500/60 bg-emerald-500/10', chip: 'emerald', label: 'Ready' },
  locked: { box: 'border-emerald-400 bg-emerald-500/15 shadow-[0_0_24px_-8px] shadow-emerald-400', chip: 'emerald', label: 'Locked for ER' },
}

export function BedBoard({ beds, cases, er, now }) {
  return (
    <Card title="Bed board" subtitle="Live ward bed status" icon={BedDouble} tone="teal">
      <div className="grid grid-cols-2 gap-2">
        {beds.map((b) => {
          const st = BED_STYLE[b.status] || BED_STYLE.occupied
          const occupant = cases.find((c) => c.id === b.case_id)
          const lockedFor = er.find((p) => p.id === b.locked_for)
          const eta = b.release_eta ? secondsUntil(b.release_eta, now) : null
          return (
            <div key={b.id} className={`rounded-lg border p-2.5 transition ${st.box}`}>
              <div className="flex items-center justify-between">
                <span className="font-mono text-sm font-semibold text-slate-100">{b.id}</span>
                <span className="text-[10px] uppercase text-slate-500">{b.bed_type}</span>
              </div>
              <Chip tone={st.chip} className="mt-1">{b.status === 'locked' && <Lock size={10} />}{st.label}</Chip>
              <div className="mt-1 truncate text-[11px] text-slate-400">
                {lockedFor ? `→ ${lockedFor.name}` : occupant ? occupant.patient_name : b.ward}
              </div>
              {eta != null && b.status !== 'locked' && (
                <div className="mt-1 font-mono text-[11px] text-teal-300">free in {clock(eta)}</div>
              )}
            </div>
          )
        })}
      </div>
    </Card>
  )
}

export function ErQueue({ er }) {
  const waiting = er.filter((p) => p.status === 'waiting')
  const assigned = er.filter((p) => p.status === 'assigned')
  return (
    <Card title="ER casualty queue" icon={Siren} tone="rose" right={<span className="text-xs text-rose-300">{waiting.length} waiting for a bed</span>}>
      <ul className="space-y-1.5">
        {[...assigned, ...waiting].map((p) => (
          <li key={p.id} className={`flex items-center gap-2 rounded-lg px-2 py-1.5 ${p.status === 'assigned' ? 'bg-emerald-500/10 ring-1 ring-emerald-500/40' : 'bg-slate-800/40'}`}>
            <span className={`w-16 shrink-0 rounded px-1.5 py-0.5 text-center text-[10px] font-bold ${TRIAGE[p.triage]}`}>{p.triage}</span>
            <div className="min-w-0 flex-1">
              <div className="truncate text-sm text-slate-100">{p.name} <span className="font-mono text-[10px] text-slate-500">{p.id}</span></div>
              <div className="truncate text-[11px] text-slate-400">{p.complaint}</div>
            </div>
            <div className="text-right text-[11px]">
              {p.status === 'assigned'
                ? <span className="font-semibold text-emerald-300">Bed {p.assigned_bed_id}</span>
                : <span className="font-mono text-slate-300">{Math.round(p.waited_min)} min</span>}
              <div className="text-slate-500">{p.needs_bed_type}</div>
            </div>
          </li>
        ))}
      </ul>
    </Card>
  )
}

export function AllocationExplainer({ er }) {
  const last = er.filter((p) => p.assignment_reason).at(-1)
  if (!last) return null
  const r = last.assignment_reason
  return (
    <Card title={`Why ${last.name}?`} subtitle="Agent 3 · deterministic score, shown in full" icon={Trophy} tone="emerald" accent="border-emerald-500/30">
      <table className="w-full text-xs">
        <thead className="text-slate-500">
          <tr><th className="text-left font-normal">Patient</th><th className="font-normal">Triage</th><th className="font-normal">Wait</th><th className="text-right font-normal">Score</th></tr>
        </thead>
        <tbody>
          {r.ranking.map((s, i) => (
            <tr key={s.er_id} className={i === 0 ? 'text-emerald-300' : 'text-slate-300'}>
              <td className="py-0.5">{i === 0 && <Sparkles size={11} className="mr-1 inline" />}{s.name}</td>
              <td className="text-center font-mono">{s.triage_points}</td>
              <td className="text-center font-mono">+{s.wait_points}</td>
              <td className="text-right font-mono font-semibold">{s.score}</td>
            </tr>
          ))}
          {r.skipped.map((s) => (
            <tr key={s.er_id} className="text-slate-500"><td className="py-0.5" colSpan={4}>{s.er_id}: skipped, {s.reason}</td></tr>
          ))}
        </tbody>
      </table>
      <p className="mt-2 text-[10px] text-slate-500">Fixed formula, same input → same answer: {r.formula}</p>
    </Card>
  )
}
