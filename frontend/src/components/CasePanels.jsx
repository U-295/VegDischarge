import { useState } from 'react'
import {
  AlertTriangle, BadgeCheck, Eye, ShieldCheck, ShieldQuestion, Ban, BedDouble, CheckCircle2, ClipboardCheck, Download, FileJson, FilePlus2,
  FileSearch, Info, Pill, Bot, Zap, MessageSquareWarning, Receipt, Send, ShieldAlert, Sparkles, Stethoscope, Timer, Undo2, UserRoundCheck, Wand2,
} from 'lucide-react'
import { Button, Card, Chip, Ring, Stat } from './ui'
import { SourceButton } from './SourceViewer'
import { AiProposal, QueryTasks } from './Ai'
import { clock, inr, minutes, secondsSince, secondsUntil, ts } from '../format'

/* ─────────────────────────── Stepper ─────────────────────────── */
const STEPS = [
  { key: 'signoff', label: 'Doctor sign-off', icon: Stethoscope },
  { key: 'clearance', label: 'Parallel clearance', icon: ClipboardCheck, agent: 'Agent 1' },
  { key: 'audit', label: 'Maker-checker audit', icon: FileSearch, agent: 'Agent 2' },
  { key: 'claim', label: 'NHCX claim · 3 h clock', icon: Send },
  { key: 'bed', label: 'ER bed lock', icon: BedDouble, agent: 'Agent 3' },
]

function stepState(c) {
  const s = c.status
  const t = c.timeline
  const idx = { admitted: 0, clearing: 1, auditing: 2, audit_blocked: 2, insurer_query: 2, audit_passed: 3,
    awaiting_insurer: 3, approved: 4, discharged: 4, completed: 5 }[s] ?? 0
  return STEPS.map((step, i) => ({
    ...step,
    state: i < idx || (i === 0 && t.signoff_at) ? 'done' : i === idx ? (s === 'audit_blocked' || s === 'insurer_query' ? 'blocked' : 'active') : 'todo',
  }))
}

export function Stepper({ c }) {
  const steps = stepState(c)
  const TONE = {
    done: 'bg-gradient-to-br from-emerald-300 to-cyan-400 text-slate-950 ring-emerald-300/50',
    active: 'bg-sky-500/15 text-sky-200 ring-sky-400 glow-ring',
    blocked: 'bg-rose-500/20 text-rose-200 ring-rose-400 pulse-ring',
    todo: 'bg-slate-900 text-slate-500 ring-slate-700',
  }
  const LABEL = { done: 'text-emerald-200', active: 'text-sky-100', blocked: 'text-rose-200', todo: 'text-slate-500' }
  return (
    <ol className="grid grid-cols-5 rounded-2xl border border-white/[0.07] bg-gradient-to-b from-slate-900/80 to-slate-950/80 px-2 py-4 shadow-2xl shadow-black/30 backdrop-blur-xl">
      {steps.map((s, i) => {
        const Icon = s.state === 'done' ? CheckCircle2 : s.state === 'blocked' ? AlertTriangle : s.icon
        const prevDone = i > 0 && steps[i - 1].state === 'done'
        return (
          <li key={s.key} className="relative flex flex-col items-center px-1 text-center">
            {i > 0 && (
              <span className={`absolute right-1/2 top-5 h-0.5 w-full -translate-y-1/2 rounded ${prevDone
                ? 'bg-gradient-to-r from-emerald-400 to-cyan-400' : 'bg-slate-700/70'}`} />
            )}
            <span className={`relative z-10 flex h-10 w-10 items-center justify-center rounded-full ring-2 transition ${TONE[s.state]}`}>
              <Icon size={18} strokeWidth={2.2} />
            </span>
            <span className={`mt-2 text-[13px] font-semibold leading-tight ${LABEL[s.state]}`}>{s.label}</span>
            <span className="mt-0.5 h-4 text-[10px] font-semibold uppercase tracking-wider text-slate-500">
              {s.agent ? <span className={s.state === 'todo' ? '' : 'text-gradient'}>{s.agent}</span> : `Step ${i + 1}`}
            </span>
          </li>
        )
      })}
    </ol>
  )
}

/* ─────────────────────────── KPIs ─────────────────────────── */
export function CaseKpis({ c, now }) {
  const t = c.timeline
  const prep = t.submitted_at ? (ts(t.submitted_at) - ts(t.signoff_at)) / 1000 : t.signoff_at ? secondsSince(t.signoff_at, now) : null
  const handover = t.bed_handed_over_at ? (ts(t.bed_handed_over_at) - ts(t.signoff_at)) / 1000 : null
  const lastAudit = c.audits?.at(-1)
  return (
    <div className="grid grid-cols-4 gap-2">
      <Stat icon={Timer} label="Internal file prep" value={prep == null ? '—' : clock(prep)} sub="was 3–4 h · target 15–25 min"
        tone={t.submitted_at ? 'text-emerald-300' : 'text-sky-300'} />
      <Stat icon={Zap} label="Rules + RAG audit" value={lastAudit ? `${lastAudit.duration_ms} ms` : '—'}
        sub={lastAudit?.summary?.ai_proposals ? `+ AI agent ${lastAudit.summary.ai_ms} ms` : 'target < 10 s'} tone="text-violet-300" />
      <Stat icon={FileSearch} label="Audit runs" value={c.audits?.length ?? 0} sub={lastAudit ? (lastAudit.passed ? 'last: passed' : 'last: blocked') : 'not run'}
        tone={lastAudit && !lastAudit.passed ? 'text-rose-300' : 'text-slate-100'} />
      <Stat icon={BedDouble} label="Sign-off → ER handover" value={handover == null ? '—' : clock(handover)} sub="was 3–5 h ER wait"
        tone="text-emerald-300" />
    </div>
  )
}

/* ─────────────────────────── Step 1 ─────────────────────────── */
export function SignOffPanel({ c, onSignOff, busy }) {
  return (
    <Card title="Step 1 · Doctor discharge sign-off" subtitle="One click starts every department at once" icon={Stethoscope} tone="sky" accent="border-sky-500/30">
      <div className="grid grid-cols-[1fr_auto] items-center gap-6">
        <dl className="grid grid-cols-2 gap-x-6 gap-y-2 text-sm">
          {[['Patient', `${c.patient_name} · ${c.age}${c.sex}`], ['UHID', c.uhid], ['Diagnosis', `${c.diagnosis} (${c.icd10})`],
            ['Procedure', c.procedure || '—'], ['Payer', c.payer_name], ['Attending', c.attending_doctor]].map(([k, v]) => (
            <div key={k}><dt className="text-[11px] uppercase tracking-wider text-slate-500">{k}</dt><dd className="text-slate-200">{v}</dd></div>
          ))}
        </dl>
        <div className="text-center">
          <Button icon={UserRoundCheck} busy={busy} onClick={onSignOff} className="px-6 py-3 text-base">Approve discharge</Button>
          <p className="mt-2 max-w-[220px] text-xs text-slate-500">Starts the clock and alerts Nursing, Pharmacy and Billing at the same moment.</p>
        </div>
      </div>
    </Card>
  )
}

/* ─────────────────────────── Step 2 ─────────────────────────── */
const DEPT_META = {
  nursing: { label: 'Ward Nursing', icon: Stethoscope, color: 'text-sky-300' },
  pharmacy: { label: 'Pharmacy', icon: Pill, color: 'text-fuchsia-300' },
  billing: { label: 'Billing', icon: Receipt, color: 'text-amber-300' },
}

function DeptBody({ t }) {
  const p = t.payload
  if (t.dept === 'nursing')
    return (
      <ul className="space-y-1 text-sm">
        {p.checklist.map((i) => (
          <li key={i.item} className="flex items-center gap-2 text-slate-300">
            <CheckCircle2 size={14} className={t.status === 'confirmed' ? 'text-emerald-400' : 'text-slate-600'} />{i.item}
          </li>
        ))}
      </ul>
    )
  if (t.dept === 'pharmacy')
    return (
      <div className="text-xs">
        <table className="w-full">
          <thead className="text-slate-500"><tr><th className="text-left font-normal">Drug</th><th className="font-normal">Unused</th><th className="text-right font-normal">Credit</th></tr></thead>
          <tbody>
            {p.lines.map((l) => (
              <tr key={l.drug} className="text-slate-300">
                <td className="py-0.5 pr-2">{l.drug}{l.note && <span className="block text-[10px] text-amber-400/80">{l.note}</span>}</td>
                <td className="text-center font-mono">{l.unused}</td>
                <td className="text-right font-mono">{inr(l.credit)}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <div className="mt-2 flex justify-between border-t border-slate-800 pt-1.5 text-sm"><span className="text-slate-400">Refund</span><span className="font-mono font-semibold text-fuchsia-300">{inr(p.total_credit)}</span></div>
      </div>
    )
  return (
    <div className="text-xs">
      <ul className="max-h-36 space-y-0.5 overflow-y-auto pr-1 scroll-thin">
        {p.lines.map((l) => (
          <li key={l.code} className="flex justify-between gap-2 text-slate-300"><span className="truncate">{l.description}</span><span className="font-mono">{inr(l.amount)}</span></li>
        ))}
      </ul>
      <div className="mt-2 flex justify-between border-t border-slate-800 pt-1.5 text-sm"><span className="text-slate-400">Gross ({p.line_count} lines)</span><span className="font-mono font-semibold text-amber-300">{inr(p.gross)}</span></div>
    </div>
  )
}

export function DepartmentCards({ c, now, onConfirm, busyKey }) {
  const tasks = c.tasks.filter((t) => DEPT_META[t.dept])
  const waiting = c.pending?.step === 'department_confirmation'
  const [expanded, setExpanded] = useState(false)
  if (c.timeline.clearance_done_at && !expanded) {
    const total = (ts(c.timeline.clearance_done_at) - ts(c.timeline.signoff_at)) / 1000
    return (
      <Card title="Step 2 · Parallel department clearance" subtitle="Agent 1 · LangGraph fan-out, barrier join, auto-escalation" icon={ClipboardCheck} tone="sky"
        right={<button onClick={() => setExpanded(true)} className="text-xs text-slate-400 hover:text-slate-200">show details</button>}>
        <div className="flex flex-wrap items-center gap-2 text-sm">
          <Chip tone="emerald"><BadgeCheck size={12} />Barrier passed in {clock(total)}</Chip>
          {tasks.map((t) => {
            const m = DEPT_META[t.dept]
            return (
              <span key={t.dept} className="flex items-center gap-1.5 rounded-lg bg-slate-800/50 px-2 py-1 text-xs text-slate-300">
                <m.icon size={13} className={m.color} />{m.label} · {minutes((ts(t.confirmed_at) - ts(t.created_at)) / 1000)}
                {t.escalation_level > 0 && <Chip tone="rose">escalated</Chip>}
              </span>
            )
          })}
          {c.final_invoice && <span className="ml-auto font-mono text-xs text-slate-400">net bill {inr(c.final_invoice.net)} (−{inr(c.final_invoice.pharmacy_credit)} pharmacy)</span>}
        </div>
      </Card>
    )
  }
  return (
    <Card title="Step 2 · Parallel department clearance" subtitle="Agent 1 · LangGraph fan-out, barrier join, auto-escalation" icon={ClipboardCheck} tone="sky"
      right={c.timeline.clearance_done_at
        ? <button onClick={() => setExpanded(false)} className="text-xs text-slate-400 hover:text-slate-200">collapse</button>
        : <span className="text-xs text-slate-400">LangGraph fan-out → barrier join</span>}>
      <div className="grid grid-cols-3 gap-3">
        {['nursing', 'pharmacy', 'billing'].map((dept) => {
          const t = tasks.find((x) => x.dept === dept)
          if (!t) return <div key={dept} className="h-40 animate-pulse rounded-lg bg-slate-800/40" />
          const m = DEPT_META[dept]
          const left = t.status === 'pending' ? secondsUntil(t.due_at, now) : null
          const sla = (ts(t.due_at) - ts(t.created_at)) / 1000
          const escalated = t.escalation_level > 0
          const done = t.status === 'confirmed'
          return (
            <div key={dept} className={`flex flex-col rounded-lg border p-3 transition ${done ? 'border-emerald-500/50 bg-emerald-500/5' : escalated ? 'border-rose-500/60 bg-rose-500/5' : 'border-white/[0.07] bg-white/[0.02]'}`}>
              <div className="mb-2 flex items-center justify-between">
                <span className={`flex items-center gap-2 text-sm font-semibold ${m.color}`}><m.icon size={16} />{m.label}</span>
                {done ? <Chip tone="emerald"><BadgeCheck size={12} />Cleared</Chip>
                  : escalated ? <Chip tone="rose"><ShieldAlert size={12} />Escalated L{t.escalation_level}</Chip>
                  : <Chip tone="sky"><Timer size={12} />{clock(left)}</Chip>}
              </div>
              {!done && (
                <div className="mb-2 h-1 overflow-hidden rounded bg-slate-800">
                  <div className={`h-full ${escalated ? 'bg-rose-500' : 'bg-sky-400'}`} style={{ width: `${Math.max(0, Math.min(100, (left / sla) * 100))}%`, transition: 'width 1s linear' }} />
                </div>
              )}
              <div className="flex-1"><DeptBody t={t} /></div>
              <div className="mt-3">
                {done ? (
                  <p className="text-[11px] text-emerald-400/80">by {t.confirmed_by} · {minutes((ts(t.confirmed_at) - ts(t.created_at)) / 1000)}</p>
                ) : (
                  <Button className="w-full" icon={CheckCircle2} disabled={!waiting} busy={busyKey === `confirm-${dept}`}
                    onClick={() => onConfirm(dept)}>Confirm (1-tap)</Button>
                )}
              </div>
            </div>
          )
        })}
      </div>
    </Card>
  )
}

/* ─────────────────────────── Step 3 ─────────────────────────── */
const SEV = {
  block: { tone: 'rose', icon: Ban, label: 'BLOCK', color: 'text-rose-400' },
  warn: { tone: 'amber', icon: Wand2, label: 'AUTO-FIXED', color: 'text-amber-400' },
  review: { tone: 'violet', icon: Eye, label: 'HUMAN REVIEW', color: 'text-violet-400' },
  info: { tone: 'sky', icon: Info, label: 'INFO', color: 'text-sky-400' },
}

function Citation({ cit }) {
  const [open, setOpen] = useState(false)
  if (!cit) return null
  const ev = cit.evidence || []
  return (
    <blockquote className="mt-1.5 border-l-2 border-violet-500/60 pl-2 text-[11px] text-slate-400">
      <span className="italic">“{cit.quote}”</span>
      <div className="mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-1 text-violet-300/90">
        <span>{cit.doc}{cit.ref ? ` (${cit.ref})` : ''} · {cit.clause} · p.{cit.page}</span>
        <SourceButton cit={cit} />
        {cit.verified === true && (
          <span className="inline-flex items-center gap-1 text-emerald-400"><ShieldCheck size={11} />verbatim in source PDF p.{cit.verified_pages?.join(', ')}</span>
        )}
        {cit.verified === false && <span className="inline-flex items-center gap-1 text-rose-400"><ShieldQuestion size={11} />quote not found in source</span>}
        {ev.length > 0 && (
          <button onClick={() => setOpen((v) => !v)} className="text-sky-400 hover:text-sky-300">{open ? 'hide' : 'show'} retrieved context ({ev.length})</button>
        )}
      </div>
      {open && (
        <ul className="mt-1.5 space-y-1.5">
          {ev.map((e) => (
            <li key={e.chunk_id} className="rounded bg-slate-950/70 p-2 not-italic">
              <div className="mb-0.5 font-mono text-[10px] text-slate-500">{e.doc_id} · p.{e.page_start}{e.page_end !== e.page_start ? `–${e.page_end}` : ''} · BM25 {e.score}</div>
              <div className="text-slate-300">{e.snippet}</div>
            </li>
          ))}
        </ul>
      )}
    </blockquote>
  )
}

function InvoiceDiff({ clean }) {
  if (!clean) return null
  const rows = [
    ...clean.insurer_lines.map((l) => ({ ...l, kind: 'claim' })),
    ...clean.patient_lines.map((l) => ({ ...l, kind: 'patient' })),
    ...clean.removed_lines.map((l) => ({ ...l, kind: 'removed' })),
  ]
  const tag = { claim: <Chip tone="emerald">claim</Chip>, patient: <Chip tone="amber">patient pays</Chip>, removed: <Chip tone="rose">stripped</Chip> }
  return (
    <div>
      <div className="max-h-60 overflow-y-auto pr-1 scroll-thin">
        <table className="w-full text-xs">
          <tbody>
            {rows.map((l, i) => (
              <tr key={`${l.code}-${i}`} className={`border-b border-slate-800/70 ${l.kind === 'removed' ? 'text-slate-500 line-through' : l.kind === 'patient' ? 'text-amber-200/90' : 'text-slate-300'}`}>
                <td className="py-1 pr-2">{l.description}</td>
                <td className="py-1 text-right font-mono">{inr(l.amount)}</td>
                <td className="py-1 pl-2 text-right no-underline">{tag[l.kind]}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="mt-2 grid grid-cols-3 gap-2">
        <Stat label="Claim to insurer" value={inr(clean.claim_amount)} tone="text-emerald-300" />
        <Stat label="Patient-payable" value={inr(clean.patient_payable)} tone="text-amber-300" />
        <Stat label="Stripped (subsumed)" value={inr(clean.removed_amount)} tone="text-rose-300" />
      </div>
    </div>
  )
}

function AttachForm({ onSubmit, busy }) {
  const [type, setType] = useState('investigation_report')
  const [name, setName] = useState('')
  const [code, setCode] = useState('')
  return (
    <div className="flex flex-wrap items-end gap-2 rounded-xl bg-white/[0.03] p-3 ring-1 ring-white/5">
      <label className="text-xs text-slate-400">Document
        <select value={type} onChange={(e) => setType(e.target.value)} className="mt-1 block rounded bg-slate-900 px-2 py-1 text-sm text-slate-200 ring-1 ring-slate-700">
          {['investigation_report', 'discharge_summary', 'ot_notes', 'implant_invoice', 'kyc', 'claim_form', 'photo_id', 'admission_rx', 'mlr_fir'].map((t) => <option key={t}>{t}</option>)}
        </select>
      </label>
      <label className="text-xs text-slate-400">Name
        <input value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. Chest X-ray images" className="mt-1 block rounded bg-slate-900 px-2 py-1 text-sm text-slate-200 ring-1 ring-slate-700" />
      </label>
      {type === 'investigation_report' && (
        <label className="text-xs text-slate-400">Test code
          <input value={code} onChange={(e) => setCode(e.target.value.toUpperCase())} placeholder="CXR" className="mt-1 block w-24 rounded bg-slate-900 px-2 py-1 text-sm text-slate-200 ring-1 ring-slate-700" />
        </label>
      )}
      <Button icon={FilePlus2} busy={busy} disabled={!name}
        onClick={() => onSubmit({ attachments: [{ type, name, ...(code && type === 'investigation_report' ? { test_code: code } : {}) }] })}>
        Attach & re-audit
      </Button>
    </div>
  )
}

export function AuditPanel({ c, onFix, busyKey }) {
  const [runIdx, setRunIdx] = useState(null)
  const audits = c.audits || []
  if (!audits.length) return null
  const run = audits[runIdx ?? audits.length - 1]
  const fixing = c.pending?.step === 'audit_fix'
  const ORDER = ['block', 'review', 'warn', 'info']
  const findings = [...run.findings].sort((a, b) => ORDER.indexOf(a.severity) - ORDER.indexOf(b.severity))
  const sm = run.summary
  const isLatest = run === audits.at(-1)

  return (
    <Card title="Step 3 · Maker-checker audit" subtitle="Agent 2 · rules decide, retrieval proves, AI suggests, people approve" icon={FileSearch} tone="violet"
      accent={run.passed ? 'border-emerald-500/40' : 'border-rose-500/50'}
      right={
        <div className="flex items-center gap-2">
          {audits.length > 1 && audits.map((a, i) => (
            <button key={a.run_no} onClick={() => setRunIdx(i)}
              className={`rounded px-1.5 py-0.5 font-mono text-[11px] ${a === run ? 'bg-slate-700 text-white' : 'text-slate-500 hover:text-slate-300'}`}>
              #{a.run_no}{a.passed ? '✓' : '✗'}
            </button>
          ))}
          {sm.citations > 0 && (
            <Chip tone={sm.citations_verified === sm.citations ? 'emerald' : 'amber'}><ShieldCheck size={12} />{sm.citations_verified}/{sm.citations} citations verified</Chip>
          )}
          {sm.ai_proposals > 0 && <Chip tone="fuchsia"><Bot size={12} />{sm.ai_verified}/{sm.ai_proposals} AI suggestion verified</Chip>}
          <Chip tone={run.passed ? 'emerald' : 'rose'}>{run.passed ? 'PASSED' : 'BLOCKED'} · {run.duration_ms} ms</Chip>
        </div>
      }>
      {fixing && c.pending.reason === 'insurer_query' && (
        <div className="mb-4 space-y-2">
          <QueryTasks query={c.pending.query} busy={busyKey === 'fix'} onFix={onFix} />
          <details className="text-xs text-slate-400">
            <summary className="cursor-pointer select-none hover:text-slate-200">Attach something else</summary>
            <div className="mt-2"><AttachForm busy={busyKey === 'fix'} onSubmit={onFix} /></div>
          </details>
        </div>
      )}
      <div className="grid grid-cols-[1.15fr_1fr] gap-4">
        <ul className="max-h-[30rem] space-y-2 overflow-y-auto pr-1 scroll-thin">
          {findings.map((f, i) => {
            const s = SEV[f.severity]
            const md = f.missing_doc
            return (
              <li key={i} className={`rise rounded-xl border p-3 text-sm ${f.severity === 'block' ? 'border-rose-500/40 bg-rose-500/[0.08]' : f.severity === 'review' ? 'border-violet-500/25 bg-violet-500/[0.04]' : 'border-white/[0.06] bg-white/[0.02]'}`}>
                <div className="flex items-start justify-between gap-2">
                  <span className="flex items-start gap-2 text-slate-200"><s.icon size={15} className={`mt-0.5 shrink-0 ${s.color}`} />{f.message}</span>
                  <Chip tone={s.tone} className="shrink-0">{s.label}</Chip>
                </div>
                {f.action && <p className="mt-1 pl-6 text-xs text-slate-400">→ {f.action}</p>}
                {f.suggestions?.length > 0 && (
                  <div className="mt-1 flex flex-wrap gap-1 pl-6">
                    {f.suggestions.map((sg) => <Chip key={sg.item} tone="violet">List {sg.list}: {sg.item} · {sg.score}</Chip>)}
                  </div>
                )}
                <div className="pl-6"><Citation cit={f.citation} /></div>
                {f.ai && (
                  <div className="pl-6">
                    <AiProposal p={f.ai} lineCode={f.line_code} canApply={fixing && isLatest} busy={busyKey === 'fix'} onApply={onFix} />
                  </div>
                )}
                {f.reclassified && <div className="mt-1 pl-6"><Chip tone="fuchsia"><Bot size={11} />applied from AI suggestion</Chip></div>}
                {f.severity === 'block' && fixing && isLatest && md && (
                  <div className="mt-2 flex gap-2 pl-6">
                    <Button icon={FilePlus2} busy={busyKey === 'fix'}
                      onClick={() => onFix({ attachments: [{ type: md.type, name: md.test_code ? `${md.test_code} report` : md.type.replace(/_/g, ' '), ...(md.test_code ? { test_code: md.test_code } : {}) }] })}>
                      Attach {md.test_code ? `${md.test_code} report` : md.type.replace(/_/g, ' ')}
                    </Button>
                    {f.line_code && (
                      <Button variant="ghost" icon={Undo2} busy={busyKey === 'fix'} onClick={() => onFix({ remove_line_codes: [f.line_code] })}>
                        Remove line
                      </Button>
                    )}
                  </div>
                )}
              </li>
            )
          })}
        </ul>
        <div>
          <h4 className="mb-2 flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-slate-400"><Sparkles size={13} />Audit diff · clean invoice</h4>
          <InvoiceDiff clean={run.summary.clean_invoice} />
        </div>
      </div>
    </Card>
  )
}

/* ─────────────────────────── Step 4 ─────────────────────────── */
const SAMPLE_QUERY = {
  'C-1001': 'Kindly share the USG abdomen report and a clinical justification for the 3-day stay after lap cholecystectomy.',
  'C-1003': 'Please send the chest X-ray films and sputum culture report, and justify the 7-day HDU stay.',
  default: 'Please share the discharge summary and the investigation reports billed.',
}

export function ClaimPanel({ c, now, onInsurer, busyKey }) {
  const [showFhir, setShowFhir] = useState(false)
  const [note, setNote] = useState('')
  const clk = c.irdai_clock
  if (!clk) return null
  const total = (ts(clk.deadline) - ts(c.timeline.submitted_at)) / 1000
  const approvedIn = c.timeline.approved_at ? (ts(c.timeline.approved_at) - ts(c.timeline.submitted_at)) / 1000 : null
  const left = approvedIn != null ? null : secondsUntil(clk.deadline, now)
  const waiting = c.pending?.step === 'insurer_decision'
  const color = approvedIn != null ? '#34d399' : left < 0 ? '#f43f5e' : left < total * 0.25 ? '#fbbf24' : '#38bdf8'
  const resources = c.fhir_bundle?.entry?.map((e) => e.resource.resourceType) || []

  return (
    <Card title="Step 4 · NHCX claim & IRDAI 3-hour clock" subtitle="FHIR R4 bundle · insurer decision tracked live" icon={Send} tone="amber"
      right={<Chip tone="violet">IRDAI Master Circular 2024 · para 16(a)</Chip>}>
      <div className="grid grid-cols-[auto_1fr] items-center gap-6">
        <Ring fraction={approvedIn != null ? 1 : left / total} color={color} size={136}>
          <div className="text-[10px] uppercase tracking-wider text-slate-400">{approvedIn != null ? 'approved in' : left < 0 ? 'breached by' : 'insurer has'}</div>
          <div className="font-mono text-xl font-bold" style={{ color }}>{clock(approvedIn ?? left)}</div>
          <div className="text-[10px] text-slate-500">of 3:00:00</div>
        </Ring>
        <div className="space-y-3">
          <div className="flex flex-wrap items-center gap-2 text-sm">
            <FileJson size={16} className="text-violet-300" />
            <span className="text-slate-300">FHIR R4 Bundle · {resources.length} resources</span>
            {Object.entries(resources.reduce((a, r) => ({ ...a, [r]: (a[r] || 0) + 1 }), {})).map(([r, n]) => (
              <Chip key={r} tone="slate">{r}{n > 1 ? ` ×${n}` : ''}</Chip>
            ))}
          </div>
          <div className="flex flex-wrap gap-2">
            <Button variant="ghost" icon={FileJson} onClick={() => setShowFhir((v) => !v)}>{showFhir ? 'Hide' : 'View'} bundle</Button>
            <a href={`/api/cases/${c.id}/fhir`} download={`${c.id}-claim-bundle.json`}><Button variant="ghost" icon={Download}>Download</Button></a>
          </div>
          {clk.breached && <p className="text-xs text-rose-300">3-hour limit breached: extra hospital charges are borne by the insurer (para 16b).</p>}
          {waiting && (
            <div className="rounded-xl border border-amber-500/25 bg-amber-500/[0.05] p-3.5">
              <div className="mb-2 text-[11px] uppercase tracking-wider text-amber-300/80">Simulated insurer / TPA response</div>
              <div className="flex flex-wrap gap-2">
                <Button icon={BadgeCheck} busy={busyKey === 'insurer-approved'} onClick={() => onInsurer('approved')}>Approve final authorization</Button>
                <input value={note} onChange={(e) => setNote(e.target.value)} placeholder="Type an insurer query…" className="min-w-0 flex-1 rounded-xl bg-slate-950/70 px-3 py-1.5 text-sm ring-1 ring-white/10 focus:outline-none focus:ring-fuchsia-400/50" />
                <Button variant="ghost" icon={AlertTriangle} busy={busyKey === 'insurer-query'} onClick={() => onInsurer('query', note || 'Additional document required')}>Raise query</Button>
              </div>
              <button onClick={() => setNote(SAMPLE_QUERY[c.id] || SAMPLE_QUERY.default)}
                className="mt-2 inline-flex items-center gap-1.5 text-[11px] text-fuchsia-300/90 hover:text-fuchsia-200">
                <MessageSquareWarning size={12} />Use a sample query (the AI agent turns it into tasks)
              </button>
            </div>
          )}
        </div>
      </div>
      {showFhir && (
        <pre className="mt-4 max-h-80 overflow-auto rounded-lg bg-slate-950 p-3 font-mono text-[11px] text-slate-300 scroll-thin">
          {JSON.stringify(c.fhir_bundle, null, 2)}
        </pre>
      )}
    </Card>
  )
}

/* ─────────────────────────── Step 5 (case side) ─────────────────────────── */
export function HousekeepingPanel({ c, beds, now, onDone, busyKey }) {
  const task = c.tasks.find((t) => t.dept === 'housekeeping')
  if (!task) return null
  const bed = beds.find((b) => b.id === c.bed_id)
  const done = task.status === 'confirmed'
  const left = done ? null : secondsUntil(task.due_at, now)
  return (
    <Card title="Step 5 · Housekeeping & bed release" subtitle="Agent 3 · bed locks for the right ER patient" icon={BedDouble} tone="teal" accent={done ? 'border-emerald-500/40' : 'border-teal-500/40'}>
      <div className="flex items-center justify-between gap-4">
        <div className="text-sm">
          <div className="text-slate-200">Bed <span className="font-mono">{c.bed_id}</span> · {done ? 'sanitized' : 'terminal cleaning in progress'}</div>
          <ul className="mt-1 flex flex-wrap gap-1.5">
            {task.payload.checklist.map((i) => <Chip key={i} tone={done ? 'emerald' : 'slate'}>{i}</Chip>)}
          </ul>
          {bed?.locked_for && <p className="mt-2 text-emerald-300">Locked for ER patient {bed.locked_for}.</p>}
        </div>
        {done ? <Chip tone="emerald"><BadgeCheck size={12} />Done by {task.confirmed_by}</Chip> : (
          <div className="text-right">
            <div className="font-mono text-2xl text-teal-300">{clock(left)}</div>
            <Button className="mt-1" icon={Sparkles} busy={busyKey === 'housekeeping'} onClick={onDone}>Mark sanitized</Button>
          </div>
        )}
      </div>
    </Card>
  )
}
