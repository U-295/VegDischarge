import { useState } from 'react'
import { createPortal } from 'react-dom'
import { HeartPulse, Landmark, Scissors, UserPlus, X } from 'lucide-react'
import { Button } from './ui'

const TEMPLATES = [
  { id: 'surgical', icon: Scissors, title: 'Surgical · insurer', hint: 'Lap cholecystectomy bill, OT notes, LFT report missing',
    ph: { diagnosis: 'Calculus of gallbladder with cholecystitis', icd10: 'K80.10', procedure: 'Laparoscopic cholecystectomy' } },
  { id: 'medical', icon: HeartPulse, title: 'Medical · insurer', hint: '7-day HDU pneumonia stay, claim above ₹1 lakh (KYC rule)',
    ph: { diagnosis: 'Community-acquired pneumonia', icd10: 'J18.9', procedure: '' } },
  { id: 'pmjay', icon: Landmark, title: 'Medical · PM-JAY', hint: 'Dengue admission under AB PM-JAY, clean packet',
    ph: { diagnosis: 'Dengue fever with thrombocytopenia', icd10: 'A90', procedure: '' } },
]
const input = 'w-full rounded-lg bg-slate-950 px-2.5 py-2 text-sm text-slate-200 ring-1 ring-slate-700 placeholder:text-slate-600 focus:outline-none focus:ring-sky-500'

function Field({ label, children }) {
  return <label className="block text-[11px] font-medium text-slate-400">{label}<div className="mt-1">{children}</div></label>
}

/** Admit a synthetic patient from a template, so the judges can type in their own case. */
export default function NewCase({ onCreate, busy }) {
  const [open, setOpen] = useState(false)
  const [tpl, setTpl] = useState('surgical')
  const [f, setF] = useState({ patient_name: '', age: '', sex: 'F', diagnosis: '', icd10: '', procedure: '' })
  const set = (k) => (e) => setF((v) => ({ ...v, [k]: e.target.value }))
  const t = TEMPLATES.find((x) => x.id === tpl)

  const submit = async (e) => {
    e.preventDefault()
    const body = { template: tpl, ...f, age: Number(f.age) }
    for (const k of ['diagnosis', 'icd10', 'procedure']) if (!body[k]) delete body[k]
    if (await onCreate(body)) { setOpen(false); setF({ patient_name: '', age: '', sex: 'F', diagnosis: '', icd10: '', procedure: '' }) }
  }

  return (
    <>
      <Button variant="ghost" icon={UserPlus} onClick={() => setOpen(true)} className="w-full">Admit a test patient</Button>
      {open && createPortal(
        <div className="fixed inset-0 z-50 flex items-center justify-center p-6">
          <button aria-label="Close" onClick={() => setOpen(false)} className="absolute inset-0 bg-slate-950/70 backdrop-blur-sm" />
          <form onSubmit={submit} className="rise relative w-full max-w-lg rounded-2xl border border-white/10 bg-slate-900 p-5 shadow-2xl">
            <div className="flex items-start justify-between">
              <div>
                <h3 className="font-display text-lg font-semibold text-white">Admit a test patient</h3>
                <p className="text-xs text-slate-400">Synthetic data only. Pick a template, then change the bill and documents in the case file before sign-off.</p>
              </div>
              <button type="button" onClick={() => setOpen(false)} className="rounded p-1 text-slate-400 hover:bg-white/5"><X size={16} /></button>
            </div>
            <div className="mt-4 grid grid-cols-3 gap-2">
              {TEMPLATES.map(({ id, icon: Icon, title, hint }) => (
                <button type="button" key={id} onClick={() => setTpl(id)}
                  className={`rounded-xl p-2.5 text-left ring-1 transition ${tpl === id ? 'bg-sky-500/10 ring-sky-400/50' : 'bg-white/[0.02] ring-white/10 hover:bg-white/[0.04]'}`}>
                  <Icon size={16} className={tpl === id ? 'text-sky-300' : 'text-slate-400'} />
                  <div className="mt-1.5 text-xs font-semibold text-slate-100">{title}</div>
                  <div className="mt-0.5 text-[10px] leading-snug text-slate-500">{hint}</div>
                </button>
              ))}
            </div>
            <div className="mt-4 grid grid-cols-[1fr_80px_80px] gap-2">
              <Field label="Patient name *"><input required minLength={2} maxLength={60} value={f.patient_name} onChange={set('patient_name')} placeholder="e.g. Priya Sharma" className={input} /></Field>
              <Field label="Age *"><input required type="number" min="0" max="120" value={f.age} onChange={set('age')} className={input} /></Field>
              <Field label="Sex"><select value={f.sex} onChange={set('sex')} className={input}><option>F</option><option>M</option><option>O</option></select></Field>
            </div>
            <div className="mt-2 grid grid-cols-[1fr_110px] gap-2">
              <Field label="Diagnosis"><input value={f.diagnosis} onChange={set('diagnosis')} placeholder={t.ph.diagnosis} className={input} /></Field>
              <Field label={f.diagnosis ? 'ICD-10 *' : 'ICD-10'}><input required={!!f.diagnosis} maxLength={10} value={f.icd10} onChange={set('icd10')} placeholder={t.ph.icd10} className={input} /></Field>
            </div>
            {tpl === 'surgical' && (
              <div className="mt-2"><Field label="Procedure"><input value={f.procedure} onChange={set('procedure')} placeholder={t.ph.procedure} className={input} /></Field></div>
            )}
            <p className="mt-2 text-[10px] text-slate-500">Blank fields keep the template value. The bill, medicines and documents start as the template’s.</p>
            <div className="mt-4 flex justify-end gap-2">
              <Button type="button" variant="ghost" onClick={() => setOpen(false)}>Cancel</Button>
              <Button type="submit" icon={UserPlus} busy={busy}>Admit to Ward 4</Button>
            </div>
          </form>
        </div>,
        document.body,
      )}
    </>
  )
}
