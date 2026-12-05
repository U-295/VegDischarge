import { createPortal } from 'react-dom'
import { X } from 'lucide-react'

const day = (iso) => (iso ? new Date(iso).toLocaleDateString('en-IN', { day: '2-digit', month: 'short', year: 'numeric' }) : '—')

function Row({ k, v }) {
  return (
    <div className="grid grid-cols-[150px_1fr] gap-2 border-b border-slate-200 py-1 text-[12px]">
      <span className="text-slate-500">{k}</span><span className="font-medium text-slate-900">{v || '—'}</span>
    </div>
  )
}

function Sign({ who }) {
  return (
    <div className="mt-6 flex justify-end">
      <div className="w-48 border-t border-slate-400 pt-1 text-center text-[11px] text-slate-500">{who}</div>
    </div>
  )
}

/** What a demo document would contain. Generated from the synthetic case record; never a real document. */
function body(doc, p, meds, nursing) {
  const name = `${p.name} · ${p.age}${p.sex} · ${p.uhid}`
  switch (doc.type) {
    case 'claim_form':
      return (<>
        <h4>Claim form · Part B (to be filled by hospital)</h4>
        <Row k="Patient" v={name} /><Row k="Insurer / TPA" v={p.payer_name} /><Row k="Policy no." v={p.policy_no} />
        <Row k="Pre-auth ID" v={p.preauth_id} /><Row k="Admitted" v={day(p.admitted_at)} /><Row k="Ward / bed" v={`${p.ward} · ${p.bed_id}`} />
        <Row k="Diagnosis (ICD-10)" v={`${p.diagnosis} (${p.icd10})`} /><Row k="Procedure" v={p.procedure || 'Medical management'} />
        <Row k="Treating doctor" v={p.attending_doctor} />
        <Sign who="Hospital authorised signatory" />
      </>)
    case 'photo_id':
      return (<>
        <h4>Patient photo identity proof</h4>
        <div className="flex gap-4">
          <div className="flex h-24 w-20 items-center justify-center rounded bg-slate-200 text-2xl font-bold text-slate-400">{p.name.split(' ').map((w) => w[0]).join('')}</div>
          <div className="flex-1"><Row k="Name" v={p.name} /><Row k="Age / sex" v={`${p.age} / ${p.sex}`} /><Row k="ID no." v="XXXX-XXXX-0000 (masked)" /></div>
        </div>
      </>)
    case 'admission_rx':
      return (<>
        <h4>Advice for admission</h4>
        <p className="text-[12px] text-slate-800">Rx — Admit {p.name} ({p.age}{p.sex}) under {p.attending_doctor} for {p.procedure ? p.procedure.toLowerCase() : `management of ${p.diagnosis.toLowerCase()}`}.</p>
        <Row k="Provisional diagnosis" v={p.diagnosis} /><Row k="Date" v={day(p.admitted_at)} />
        <Sign who={p.attending_doctor} />
      </>)
    case 'discharge_summary':
      return (<>
        <h4>Discharge summary</h4>
        <Row k="Patient" v={name} /><Row k="Admitted" v={day(p.admitted_at)} /><Row k="Final diagnosis" v={`${p.diagnosis} (${p.icd10})`} />
        <Row k="Procedure" v={p.procedure || 'Medical management'} />
        <Row k="Medicines on discharge" v={meds.map((m) => m.drug).join(', ')} />
        <Row k="Advice" v={nursing.join('; ')} />
        <Sign who={p.attending_doctor} />
      </>)
    case 'ot_notes':
      return (<>
        <h4>Operation notes</h4>
        <Row k="Procedure" v={p.procedure} /><Row k="Surgeon" v={p.attending_doctor} /><Row k="Anaesthesia" v="General anaesthesia" />
        <Row k="Findings" v={`Consistent with ${p.diagnosis.toLowerCase()}.`} /><Row k="Complications" v="None" />
        <Sign who="Operating surgeon" />
      </>)
    case 'investigation_report':
      return (<>
        <h4>{doc.name}</h4>
        <Row k="Patient" v={name} /><Row k="Test code" v={doc.test_code} /><Row k="Collected" v={day(p.admitted_at)} />
        <Row k="Result" v="Reported. Values are placeholders in this demo." />
        <Sign who="Pathologist / radiologist" />
      </>)
    default:
      return (<>
        <h4>{doc.name}</h4>
        <Row k="Patient" v={name} /><Row k="Document type" v={doc.type} />
        <p className="mt-3 text-[12px] text-slate-600">Placeholder page for the demo.</p>
      </>)
  }
}

export default function DocPreview({ doc, file, onClose }) {
  if (!doc) return null
  const p = file.patient
  return createPortal(
    <div className="fixed inset-0 z-50 flex items-center justify-center p-6">
      <button aria-label="Close preview" onClick={onClose} className="absolute inset-0 bg-slate-950/70 backdrop-blur-sm" />
      <div className="rise relative w-full max-w-xl">
        <div className="mb-2 flex items-center justify-between text-xs text-slate-300">
          <span>Preview · <span className="text-amber-300">synthetic demo document generated from the case record</span></span>
          <button onClick={onClose} className="rounded p-1 hover:bg-white/10"><X size={16} /></button>
        </div>
        <article className="relative overflow-hidden rounded-lg bg-white p-6 text-slate-900 shadow-2xl [&_h4]:mb-3 [&_h4]:font-display [&_h4]:text-base [&_h4]:font-bold">
          <div className="mb-4 flex items-center justify-between border-b-2 border-slate-800 pb-2">
            <div>
              <div className="font-display text-sm font-bold">Demo Multispeciality Hospital</div>
              <div className="text-[10px] text-slate-500">Fictional hospital · {p.ward}</div>
            </div>
            <div className="text-right font-mono text-[10px] text-slate-500">{file.case_id}<br />{p.uhid}</div>
          </div>
          {body(doc, p, file.medications || [], file.nursing_items || [])}
          <div className="pointer-events-none absolute inset-0 flex items-center justify-center">
            <span className="-rotate-[24deg] select-none whitespace-nowrap text-5xl font-black tracking-widest text-rose-500/15">SYNTHETIC · DEMO</span>
          </div>
        </article>
      </div>
    </div>,
    document.body,
  )
}
