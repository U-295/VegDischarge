import { useEffect, useState } from 'react'
import {
  ChevronDown, CircleCheck, CircleX, Eye, FileStack, FolderOpen, Lock, Paperclip, Plus, ReceiptText, Trash2,
} from 'lucide-react'
import { api } from '../api'
import { Button, Card, Chip } from './ui'
import { openSource } from './SourceViewer'
import DocPreview from './DocPreview'
import { inr } from '../format'

const FLAG = {
  missing_report: { label: 'report missing', tone: 'rose', row: 'bg-rose-500/[0.08] shadow-[inset_3px_0_0] shadow-rose-400' },
  patient: { label: 'patient pays', tone: 'amber', row: 'bg-amber-500/[0.07] shadow-[inset_3px_0_0] shadow-amber-400' },
  absorbed: { label: 'subsumed', tone: 'rose', row: 'bg-rose-500/[0.05] shadow-[inset_3px_0_0] shadow-rose-300/70' },
  review: { label: 'look-alike · review', tone: 'violet', row: 'bg-violet-500/[0.07] shadow-[inset_3px_0_0] shadow-violet-400' },
}
const ORDER = ['missing_report', 'absorbed', 'patient', 'review']
const CATEGORIES = ['room', 'professional', 'procedure', 'pharmacy', 'investigation', 'consumable', 'implant', 'misc']
const DOC_TYPES = {
  claim_form: 'Claim form', photo_id: 'Photo ID', admission_rx: 'Admission advice', discharge_summary: 'Discharge summary',
  ot_notes: 'OT notes', implant_invoice: 'Implant invoice', mlr_fir: 'MLC / FIR', kyc: 'KYC', clinical_note: 'Clinical note',
  investigation_report: 'Investigation report',
}
const input = 'rounded-lg bg-slate-950 px-2 py-1.5 text-xs text-slate-200 ring-1 ring-slate-700 placeholder:text-slate-600 focus:outline-none focus:ring-sky-500'

function FlagChip({ f }) {
  const cfg = FLAG[f.kind]
  return (
    <button title={`${f.message}\nClick to open the IRDAI source`} onClick={() => openSource(f.citation)}
      className="transition hover:brightness-125"><Chip tone={cfg.tone}>{cfg.label}</Chip></button>
  )
}

function AddLine({ onAdd, busy }) {
  const blank = { description: '', category: 'consumable', qty: 1, unit_price: '', test_code: '' }
  const [f, setF] = useState(blank)
  const set = (k) => (e) => setF((v) => ({ ...v, [k]: e.target.value }))
  const inv = f.category === 'investigation'
  const submit = async (e) => {
    e.preventDefault()
    const body = { description: f.description, category: f.category, qty: Number(f.qty), unit_price: Number(f.unit_price) }
    if (inv) body.test_code = f.test_code.trim().toUpperCase().replace(/[^A-Z0-9_]/g, '_')
    if (await onAdd(body)) setF(blank)
  }
  return (
    <form onSubmit={submit} className="mt-3 flex flex-wrap items-center gap-2 rounded-xl bg-white/[0.02] p-2.5 ring-1 ring-dashed ring-white/10">
      <input required minLength={2} value={f.description} onChange={set('description')} placeholder="Item, e.g. Abdominal belt (post-op)" className={`${input} min-w-[200px] flex-1`} />
      <select value={f.category} onChange={set('category')} className={input}>
        {CATEGORIES.map((c) => <option key={c}>{c}</option>)}
      </select>
      {inv && <input required value={f.test_code} onChange={set('test_code')} placeholder="Test code, e.g. LFT" className={`${input} w-32 font-mono uppercase`} />}
      <input required type="number" min="0.01" step="any" value={f.qty} onChange={set('qty')} title="Quantity" className={`${input} w-16`} />
      <input required type="number" min="0" step="any" value={f.unit_price} onChange={set('unit_price')} placeholder="Rate ₹" className={`${input} w-24`} />
      <Button type="submit" variant="ghost" icon={Plus} busy={busy}>Add line</Button>
    </form>
  )
}

function Bill({ file, editable, busyKey, run }) {
  return (
    <div>
      <div className="overflow-x-auto">
        <table className="w-full text-xs">
          <thead className="text-left text-[10px] uppercase tracking-wider text-slate-500">
            <tr><th className="py-1.5 pl-2">Code</th><th>Item</th><th>Category</th><th className="text-right">Qty</th><th className="text-right">Rate</th><th className="text-right">Amount</th><th className="pl-3">Checks</th>{editable && <th />}</tr>
          </thead>
          <tbody>
            {file.lines.map((l) => {
              const kinds = l.flags.map((f) => f.kind)
              const top = ORDER.find((k) => kinds.includes(k))
              return (
                <tr key={l.code} className={`border-t border-white/[0.05] ${top ? FLAG[top].row : ''}`}>
                  <td className="py-1.5 pl-2 font-mono text-[10px] text-slate-500">{l.code}</td>
                  <td className="pr-2 text-slate-200">{l.description}{l.added_by === 'user' && <span className="ml-1.5 text-[10px] text-sky-400">added live</span>}{l.reclass && <span className="ml-1.5 text-[10px] text-fuchsia-300">reclassified</span>}</td>
                  <td className="text-slate-400">{l.category}{l.test_code && <span className="ml-1 font-mono text-[10px] text-slate-500">{l.test_code}</span>}</td>
                  <td className="text-right tabular-nums text-slate-400">{l.qty}</td>
                  <td className="text-right tabular-nums text-slate-400">{inr(l.unit_price)}</td>
                  <td className={`text-right font-medium tabular-nums ${l.amount < 0 ? 'text-emerald-300' : 'text-slate-100'}`}>{inr(l.amount)}</td>
                  <td className="pl-3"><div className="flex flex-wrap gap-1 py-1">{l.flags.length ? l.flags.map((f, i) => <FlagChip key={i} f={f} />) : <span className="text-slate-600">ok</span>}</div></td>
                  {editable && (
                    <td className="pr-1 text-right">
                      <button title="Remove line" disabled={busyKey === `rm-${l.code}`} onClick={() => run(`rm-${l.code}`, () => api.removeLine(file.case_id, l.code))}
                        className="rounded p-1 text-slate-500 hover:bg-rose-500/10 hover:text-rose-300"><Trash2 size={13} /></button>
                    </td>
                  )}
                </tr>
              )
            })}
          </tbody>
          <tfoot>
            <tr className="border-t border-white/10 text-slate-300">
              <td colSpan={5} className="py-2 pl-2 text-[11px] text-slate-500">{file.lines.length} lines · {file.bill_source}</td>
              <td className="text-right font-display text-sm font-bold tabular-nums text-white">{inr(file.gross)}</td>
              <td className="pl-3 text-[11px] text-rose-300">{file.flagged_amount ? `${inr(file.flagged_amount)} flagged` : ''}</td>
              {editable && <td />}
            </tr>
          </tfoot>
        </table>
      </div>
      {editable
        ? <AddLine busy={busyKey === 'add-line'} onAdd={(body) => run('add-line', () => api.addLine(file.case_id, body))} />
        : <p className="mt-2 flex items-center gap-1.5 text-[11px] text-slate-500"><Lock size={11} />Bill locked at sign-off. Fixes now go through the audit step.</p>}
    </div>
  )
}

function Documents({ file, editable, busyKey, run, onPreview }) {
  const [type, setType] = useState('kyc')
  const [code, setCode] = useState('')
  const attachFor = (d) => run(`att-${d.type}-${d.test_code || ''}`, () => api.addDoc(file.case_id,
    { type: d.type, name: d.kind === 'report' ? d.name : undefined, test_code: d.test_code || undefined }))
  const findAtt = (d) => file.attachments.find((a) => a.type === d.type && (!d.test_code || a.test_code === d.test_code))
  const required = file.checklist.filter((d) => d.required)
  const optional = file.checklist.filter((d) => !d.required)
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <div>
        <h4 className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-slate-400">IRDAI checklist for this claim</h4>
        <ul className="space-y-1.5">
          {required.map((d, i) => {
            const att = findAtt(d)
            return (
              <li key={i} className={`flex items-start gap-2 rounded-lg px-2.5 py-2 text-xs ring-1 ${d.present ? 'bg-white/[0.02] ring-white/[0.05]' : 'bg-rose-500/[0.08] ring-rose-400/30'}`}>
                {d.present ? <CircleCheck size={15} className="mt-px shrink-0 text-emerald-400" /> : <CircleX size={15} className="mt-px shrink-0 text-rose-400" />}
                <div className="min-w-0 flex-1">
                  <div className={d.present ? 'text-slate-200' : 'font-medium text-rose-100'}>{d.name}</div>
                  <div className="mt-0.5 flex flex-wrap items-center gap-1.5 text-[10px] text-slate-500">
                    {d.generated ? <span>generated by billing</span> : d.when && d.when !== 'always' && <span>needed because: {d.when}</span>}
                    <button onClick={() => openSource(d.citation)} className="text-violet-300 hover:text-violet-200">IRDAI p.{d.citation.page}</button>
                  </div>
                </div>
                {att && <button title="Preview" onClick={() => onPreview(att)} className="rounded p-1 text-slate-400 hover:bg-white/5 hover:text-white"><Eye size={13} /></button>}
                {!d.present && editable && <Button variant="ghost" icon={Paperclip} className="!px-2 !py-1 !text-[11px]" busy={busyKey === `att-${d.type}-${d.test_code || ''}`} onClick={() => attachFor(d)}>Attach</Button>}
              </li>
            )
          })}
        </ul>
        {optional.length > 0 && (
          <p className="mt-2 text-[10px] text-slate-500">Not needed for this case: {optional.map((d) => d.name).join(' · ')}</p>
        )}
      </div>
      <div>
        <h4 className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-slate-400">Attached ({file.attachments.length})</h4>
        <ul className="space-y-1">
          {file.attachments.map((a) => (
            <li key={a.index} className="group flex items-center gap-2 rounded-lg px-2 py-1.5 text-xs hover:bg-white/[0.03]">
              <FileStack size={13} className="shrink-0 text-sky-300/80" />
              <button onClick={() => onPreview(a)} className="min-w-0 flex-1 truncate text-left text-slate-200 hover:text-white">{a.name}</button>
              {a.test_code && <span className="font-mono text-[10px] text-slate-500">{a.test_code}</span>}
              {a.added_by === 'user' && <span className="text-[10px] text-sky-400">added live</span>}
              <button title="Preview" onClick={() => onPreview(a)} className="rounded p-1 text-slate-500 hover:text-white"><Eye size={13} /></button>
              {editable && (
                <button title="Detach" onClick={() => run(`det-${a.index}`, () => api.removeDoc(file.case_id, a.index))}
                  className="rounded p-1 text-slate-500 hover:bg-rose-500/10 hover:text-rose-300"><Trash2 size={13} /></button>
              )}
            </li>
          ))}
        </ul>
        {editable && (
          <form onSubmit={(e) => { e.preventDefault(); run('att-any', () => api.addDoc(file.case_id, { type, test_code: type === 'investigation_report' ? code.trim().toUpperCase() : undefined, name: type === 'investigation_report' ? `${code.trim().toUpperCase()} report` : undefined })) }}
            className="mt-2 flex flex-wrap items-center gap-2">
            <select value={type} onChange={(e) => setType(e.target.value)} className={input}>
              {Object.entries(DOC_TYPES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
            {type === 'investigation_report' && <input required value={code} onChange={(e) => setCode(e.target.value)} placeholder="Test code" className={`${input} w-28 font-mono uppercase`} />}
            <Button type="submit" variant="ghost" icon={Paperclip} busy={busyKey === 'att-any'}>Attach</Button>
          </form>
        )}
      </div>
    </div>
  )
}

/** The case file a judge can inspect: itemised bill with live IRDAI checks, document checklist and previews. */
export default function CaseFile({ c, busyKey, onAct }) {
  const [file, setFile] = useState(null)
  const [tab, setTab] = useState('bill')
  const [open, setOpen] = useState(c.status === 'admitted')
  const [preview, setPreview] = useState(null)
  const sig = JSON.stringify([c.id, c.status, c.invoice_lines, c.attachments, c.final_invoice?.lines])

  useEffect(() => { setOpen(c.status === 'admitted'); setTab('bill') }, [c.id]) // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    let live = true
    api.caseFile(c.id).then((f) => live && setFile(f)).catch(() => {})
    return () => { live = false }
  }, [sig]) // eslint-disable-line react-hooks/exhaustive-deps

  const run = (key, fn) => onAct(key, fn)
  const f = file?.case_id === c.id ? file : null
  const missing = f?.missing.length || 0
  const flagged = f ? f.lines.filter((l) => l.flags.length).length : 0

  return (
    <Card title="Case file" icon={FolderOpen} tone="sky"
      subtitle={f ? `${f.lines.length} bill lines · ${f.attachments.length} documents · checked live against IRDAI rules` : 'Loading…'}
      right={
        <div className="flex items-center gap-2">
          <Chip tone="amber">synthetic demo data</Chip>
          {f && (missing ? <Chip tone="rose">{missing} missing</Chip> : <Chip tone="emerald">documents complete</Chip>)}
          {f && flagged > 0 && <Chip tone="violet">{flagged} lines flagged</Chip>}
          <button onClick={() => setOpen((v) => !v)} className="rounded-lg p-1 text-slate-400 hover:bg-white/5 hover:text-white">
            <ChevronDown size={16} className={`transition ${open ? 'rotate-180' : ''}`} />
          </button>
        </div>
      }
      bodyClass={open ? 'p-4' : 'hidden'}>
      {f && (
        <>
          <div className="mb-3 flex items-center gap-1 rounded-xl bg-white/[0.03] p-1 ring-1 ring-white/[0.06] w-fit">
            {[['bill', ReceiptText, 'Itemised bill'], ['docs', FileStack, 'Documents']].map(([k, Icon, label]) => (
              <button key={k} onClick={() => setTab(k)}
                className={`flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition ${tab === k ? 'bg-white/10 text-white' : 'text-slate-400 hover:text-slate-200'}`}>
                <Icon size={13} />{label}
              </button>
            ))}
          </div>
          {f.editable && (
            <p className="mb-3 text-[11px] text-slate-400">Before sign-off you can change anything here: add or remove bill lines and documents. The checks update at once, and the audit after sign-off runs on exactly this file.</p>
          )}
          {tab === 'bill'
            ? <Bill file={f} editable={f.editable} busyKey={busyKey} run={run} />
            : <Documents file={f} editable={f.editable} busyKey={busyKey} run={run} onPreview={setPreview} />}
        </>
      )}
      <DocPreview doc={preview} file={f} onClose={() => setPreview(null)} />
    </Card>
  )
}
