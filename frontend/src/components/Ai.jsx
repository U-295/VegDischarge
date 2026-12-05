import { useEffect, useState } from 'react'
import { BadgeCheck, Bot, Check, Cpu, FilePlus2, Languages, MessageSquareWarning, ShieldCheck, ShieldX, Sparkles, X } from 'lucide-react'
import { api } from '../api'
import { Button, Card, Chip } from './ui'
import { SourceButton } from './SourceViewer'
import { inr } from '../format'

/** Where an AI output came from: the LLM, or the deterministic fallback. */
export function SourceChip({ source, model, latency }) {
  return source === 'llm'
    ? <Chip tone="fuchsia"><Sparkles size={11} />{model?.split('/').pop() || 'LLM'}{latency != null && ` · ${latency} ms`}</Chip>
    : <Chip tone="slate"><Cpu size={11} />rules fallback</Chip>
}

/** Header pill: is the LLM layer live? */
export function AiStatusPill({ status }) {
  if (!status) return null
  const on = status.enabled
  return (
    <span title={on ? `Groq · ${status.model}` : `AI agents running on deterministic fallback: ${status.reason}`}
      className={`hidden items-center gap-2 rounded-full px-3 py-1 text-xs font-medium ring-1 md:inline-flex ${on
        ? 'bg-fuchsia-500/10 text-fuchsia-200 ring-fuchsia-400/30' : 'bg-white/[0.04] text-slate-400 ring-white/10'}`}>
      <span className={`h-2 w-2 rounded-full ${on ? 'bg-fuchsia-400 shadow-[0_0_8px] shadow-fuchsia-400' : 'bg-slate-500'}`} />
      {on ? <>AI agents · Groq <span className="font-mono text-fuchsia-300/80">{status.model.split('/').pop()}</span></> : 'AI agents · rules fallback'}
    </span>
  )
}

const DECISION = {
  patient_payable: { label: 'Patient pays', tone: 'amber' },
  subsumed: { label: 'Remove from claim', tone: 'rose' },
  keep_in_claim: { label: 'Keep in claim', tone: 'emerald' },
}

/** Agent 2's AI proposal for a look-alike bill line. Applying it is a human action. */
export function AiProposal({ p, lineCode, canApply, busy, onApply }) {
  const [dismissed, setDismissed] = useState(false)
  if (!p || dismissed) return null
  const d = DECISION[p.decision] || DECISION.keep_in_claim
  return (
    <div className="ai-border rise mt-2 rounded-xl bg-gradient-to-br from-violet-500/10 via-fuchsia-500/5 to-transparent p-3">
      <div className="flex flex-wrap items-center gap-2">
        <span className="flex items-center gap-1.5 text-xs font-semibold text-gradient-ai"><Bot size={14} className="text-violet-300" />AI suggestion</span>
        <Chip tone={d.tone}>{d.label}</Chip>
        {p.item && <Chip tone="violet">List {p.list} · {p.item}</Chip>}
        <Chip tone="slate">confidence: {p.confidence}</Chip>
        <span className="ml-auto"><SourceChip source={p.source} model={p.model} latency={p.latency_ms} /></span>
      </div>
      <p className="mt-2 text-xs leading-relaxed text-slate-300">{p.reasoning}</p>
      {p.quote && (
        <div className="mt-2 flex flex-wrap items-center gap-2 text-[11px]">
          <span className="italic text-slate-400">“{p.quote}”</span>
          {p.verified
            ? <span className="inline-flex items-center gap-1 text-emerald-400"><ShieldCheck size={12} />quote verified in IRDAI PDF p.{p.verified_pages?.join(', ')}</span>
            : <span className="inline-flex items-center gap-1 text-rose-400"><ShieldX size={12} />quote not found in source, cannot be applied</span>}
          {p.doc_id && <SourceButton cit={{ doc_id: p.doc_id, page: p.verified_pages?.[0], quote: p.quote }} />}
        </div>
      )}
      {canApply && (
        <div className="mt-3 flex flex-wrap gap-2">
          <Button variant="ai" icon={Check} busy={busy} disabled={!p.applicable}
            onClick={() => onApply({ reclassify: [{ line_code: lineCode, list: p.list, n: p.n }] })}>
            Accept suggestion
          </Button>
          <Button variant="ghost" icon={X} onClick={() => setDismissed(true)}>Keep as is</Button>
        </div>
      )}
      {!canApply && p.applicable && (
        <p className="mt-2 text-[11px] text-slate-500">Billing can accept this during the next fix step. It never changes the claim on its own.</p>
      )}
    </div>
  )
}

const DEPT_TONE = { billing: 'amber', nursing: 'sky', pharmacy: 'fuchsia', doctor: 'emerald' }

/** Insurer query turned into tasks by the AI agent, each with a one-click fix where possible. */
export function QueryTasks({ query, busy, onFix }) {
  if (!query) return null
  return (
    <div className="ai-border rise rounded-xl bg-gradient-to-br from-rose-500/10 via-fuchsia-500/5 to-transparent p-3.5">
      <div className="flex flex-wrap items-center gap-2">
        <MessageSquareWarning size={16} className="text-rose-300" />
        <span className="text-sm font-semibold text-rose-100">Insurer query</span>
        <Chip tone={query.urgency === 'high' ? 'rose' : 'amber'}>{query.urgency} urgency</Chip>
        <span className="ml-auto"><SourceChip source={query.source} model={query.model} latency={query.latency_ms} /></span>
      </div>
      <p className="mt-1.5 text-xs italic text-slate-400">“{query.note}”</p>
      <p className="mt-2 flex items-center gap-1.5 text-xs text-slate-300"><Bot size={13} className="text-violet-300" />{query.summary}</p>
      <ul className="mt-2.5 space-y-1.5">
        {query.tasks.map((t, i) => (
          <li key={i} className="flex flex-wrap items-center gap-2 rounded-lg bg-white/[0.03] px-2.5 py-2 text-xs ring-1 ring-white/5">
            <Chip tone={DEPT_TONE[t.dept]}>{t.dept}</Chip>
            <span className="flex-1 text-slate-200">{t.action}</span>
            {t.doc_type && (
              <Button variant="ghost" icon={FilePlus2} busy={busy} className="!px-2.5 !py-1 text-xs"
                onClick={() => onFix({ attachments: [{ type: t.doc_type, name: t.doc_name, ...(t.test_code ? { test_code: t.test_code } : {}) }] })}>
                Attach {t.doc_name}
              </Button>
            )}
          </li>
        ))}
      </ul>
    </div>
  )
}

/** Plain-language bill note for the patient. Amounts come from the audit; the LLM writes words only. */
export function PatientNote({ c }) {
  const [lang, setLang] = useState('en')
  const [note, setNote] = useState(null)
  const [err, setErr] = useState(null)
  const runs = c.audits?.length || 0
  useEffect(() => {
    if (!runs) return
    let live = true
    setNote(null); setErr(null)
    api.explain(c.id, lang).then((n) => live && setNote(n)).catch((e) => live && setErr(e.message))
    return () => { live = false }
  }, [c.id, lang, runs])
  if (!runs) return null
  return (
    <Card title="Patient bill note" subtitle="Agent 2 · written for the patient, numbers checked against the bill" icon={Languages} tone="violet" ai
      right={
        <div className="flex rounded-lg bg-white/[0.04] p-0.5 ring-1 ring-white/10">
          {[['en', 'English'], ['hi', 'हिन्दी']].map(([k, label]) => (
            <button key={k} onClick={() => setLang(k)}
              className={`rounded-md px-2.5 py-1 text-xs font-medium transition ${lang === k ? 'bg-gradient-to-r from-violet-500 to-fuchsia-500 text-white' : 'text-slate-400 hover:text-slate-200'}`}>{label}</button>
          ))}
        </div>
      }>
      {err && <p className="text-xs text-rose-300">{err}</p>}
      {!note && !err && <div className="space-y-2"><div className="shimmer h-5 w-2/3 rounded" /><div className="shimmer h-14 rounded" /></div>}
      {note && (
        <div className="rise grid gap-4 md:grid-cols-[1fr_auto]">
          <div>
            <p className="font-display text-base font-semibold text-white">{note.headline}</p>
            <p className="mt-1.5 text-sm leading-relaxed text-slate-300">{note.explanation}</p>
            {note.items.length > 0 && (
              <ul className="mt-3 space-y-1.5">
                {note.items.map((i) => (
                  <li key={i.line_code} className="flex items-start justify-between gap-3 rounded-lg bg-amber-500/[0.06] px-3 py-2 text-xs ring-1 ring-amber-400/15">
                    <span><span className="font-medium text-amber-200">{i.description}</span>
                      <span className="block text-slate-400">{note.item_reasons[i.line_code]}</span></span>
                    <span className="font-mono text-amber-200">{inr(i.amount)}</span>
                  </li>
                ))}
              </ul>
            )}
            <p className="mt-3 text-xs text-slate-400">{note.next_step}</p>
          </div>
          <div className="flex min-w-[170px] flex-col gap-2">
            <div className="rounded-xl bg-emerald-500/10 px-3 py-2 ring-1 ring-emerald-400/20">
              <div className="text-[10px] uppercase tracking-wider text-emerald-300/80">Insurer pays</div>
              <div className="font-display text-lg font-bold text-emerald-300">{inr(note.totals.claim_amount)}</div>
            </div>
            <div className="rounded-xl bg-amber-500/10 px-3 py-2 ring-1 ring-amber-400/20">
              <div className="text-[10px] uppercase tracking-wider text-amber-300/80">You pay</div>
              <div className="font-display text-lg font-bold text-amber-300">{inr(note.totals.patient_payable)}</div>
            </div>
            <div className="flex flex-wrap gap-1.5">
              <SourceChip source={note.source} model={note.model} latency={note.latency_ms} />
              <Chip tone="emerald"><BadgeCheck size={11} />amounts verified</Chip>
            </div>
          </div>
        </div>
      )}
    </Card>
  )
}
