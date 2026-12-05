import { useCallback, useEffect, useRef, useState } from 'react'
import { Activity, BedDouble, Clock3, RotateCcw, ShieldCheck, Siren, X, Zap } from 'lucide-react'
import { api } from './api'
import { useEventStream, useNow } from './hooks'
import { Button, Chip } from './components/ui'
import WardList from './components/Ward'
import EventFeed from './components/EventFeed'
import Rulebook from './components/Rulebook'
import { AiStatusPill, PatientNote } from './components/Ai'
import { AllocationExplainer, BedBoard, ErQueue } from './components/Er'
import {
  AuditPanel, CaseKpis, ClaimPanel, DepartmentCards, HousekeepingPanel, SignOffPanel, Stepper,
} from './components/CasePanels'
import { STATUS } from './format'
import SourceViewer from './components/SourceViewer'
import CaseFile from './components/CaseFile'
import NewCase from './components/NewCase'

function HeaderKpi({ icon: Icon, label, value, tone }) {
  return (
    <div className="flex items-center gap-2.5 rounded-xl bg-white/[0.03] px-3 py-2 ring-1 ring-white/[0.06]">
      <span className={`flex h-7 w-7 items-center justify-center rounded-lg bg-white/[0.05] ${tone}`}><Icon size={15} /></span>
      <div className="leading-tight">
        <div className="text-[10px] font-semibold uppercase tracking-wider text-slate-500">{label}</div>
        <div className={`font-display text-sm font-bold tabular-nums ${tone}`}>{value}</div>
      </div>
    </div>
  )
}

export default function App() {
  const now = useNow(1000)
  const [cases, setCases] = useState([])
  const [beds, setBeds] = useState([])
  const [er, setEr] = useState([])
  const [events, setEvents] = useState([])
  const [aiStatus, setAiStatus] = useState(null)
  const [selected, setSelected] = useState('C-1001')
  const [detail, setDetail] = useState(null)
  const [busyKey, setBusyKey] = useState(null)
  const [error, setError] = useState(null)
  const selectedRef = useRef(selected)
  selectedRef.current = selected

  const refresh = useCallback(async () => {
    try {
      const [cs, bs, q, d] = await Promise.all([api.cases(), api.beds(), api.erQueue(), api.caseDetail(selectedRef.current)])
      setCases(cs); setBeds(bs); setEr(q)
      if (d.id === selectedRef.current) setDetail(d)
    } catch (e) {
      setError(`Backend unreachable: ${e.message}`)
    }
  }, [])

  // debounce bursts of SSE events into one refresh
  const timer = useRef(null)
  const scheduleRefresh = useCallback(() => {
    clearTimeout(timer.current)
    timer.current = setTimeout(refresh, 120)
  }, [refresh])

  const connected = useEventStream((ev) => {
    setEvents((prev) => (ev.type === 'demo.reset' ? [ev] : prev.some((p) => p.id === ev.id) ? prev : [...prev, ev]))
    scheduleRefresh()
  })

  useEffect(() => {
    api.events().then(setEvents).catch(() => {})
    api.aiStatus().then(setAiStatus).catch(() => {})
    refresh()
    const t = setInterval(refresh, 5000)
    return () => clearInterval(t)
  }, [refresh])

  useEffect(() => { setDetail(null); refresh() }, [selected, refresh])

  // keep the active step in view as the case moves through the pipeline
  const anchor = detail && ({ clearing: 'step-2', auditing: 'step-3', audit_blocked: 'step-3', insurer_query: 'step-3',
    awaiting_insurer: 'step-4', approved: 'step-5', discharged: 'step-5', completed: 'step-5' })[detail.status]
  useEffect(() => {
    if (anchor) document.getElementById(anchor)?.scrollIntoView({ behavior: 'smooth', block: 'nearest' })
  }, [anchor, detail?.id])

  const act = async (key, fn) => {
    setBusyKey(key); setError(null)
    try {
      const d = await fn()
      if (d?.id === selectedRef.current) setDetail(d)
      await refresh()
      return true
    } catch (e) {
      setError(e.message)
      return false
    } finally {
      setBusyKey(null)
    }
  }

  const active = cases.filter((x) => x.timeline.signoff_at && x.status !== 'completed').length
  const turning = beds.filter((b) => ['cleaning', 'ready', 'locked'].includes(b.status)).length
  const waiting = er.filter((p) => p.status !== 'assigned').length
  const c = detail
  const st = c && (STATUS[c.status] || { label: c.status, tone: 'slate' })

  return (
    <div className="flex h-full flex-col">
      {/* Header */}
      <header className="relative border-b border-white/[0.06] bg-slate-950/70 px-5 py-3 backdrop-blur-xl">
        <div className="pointer-events-none absolute inset-x-0 bottom-0 h-px bg-gradient-to-r from-transparent via-emerald-400/40 to-transparent" />
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="relative flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-emerald-300 via-cyan-400 to-sky-500 text-slate-950 shadow-lg shadow-cyan-500/30">
              <Zap size={21} strokeWidth={2.6} />
            </div>
            <div>
              <h1 className="font-display text-xl font-bold leading-tight tracking-tight text-white">
                <span className="text-gradient">VegDischarge</span>-AI
                <span className="ml-2 align-middle text-xs font-medium text-slate-400">Discharge Command Center</span>
              </h1>
              <p className="text-[11px] text-slate-500">Parallel clearance · verified IRDAI audit · NHCX claim · ER bed unblock</p>
            </div>
          </div>

          <div className="hidden items-center gap-2 lg:flex">
            <HeaderKpi icon={Activity} label="Active discharges" value={active} tone="text-sky-300" />
            <HeaderKpi icon={BedDouble} label="Beds turning over" value={turning} tone="text-teal-300" />
            <HeaderKpi icon={Siren} label="ER waiting" value={waiting} tone="text-rose-300" />
            <HeaderKpi icon={ShieldCheck} label="IRDAI discharge TAT" value="3 h" tone="text-amber-300" />
          </div>

          <div className="flex items-center gap-3">
            <AiStatusPill status={aiStatus} />
            <span className="hidden items-center gap-1.5 font-mono text-sm text-slate-300 sm:flex"><Clock3 size={14} className="text-slate-500" />{new Date(now).toLocaleTimeString()}</span>
            <Button variant="ghost" icon={RotateCcw} busy={busyKey === 'reset'}
              onClick={() => act('reset', async () => { await api.reset(); setDetail(null) })}>Reset demo</Button>
          </div>
        </div>
      </header>

      {error && (
        <div className="flex items-center justify-between border-b border-rose-500/30 bg-rose-500/10 px-5 py-2 text-sm text-rose-200">
          {error}<button onClick={() => setError(null)}><X size={16} /></button>
        </div>
      )}

      {/* Body */}
      <main className="grid min-h-0 flex-1 content-start grid-cols-1 gap-4 overflow-y-auto p-4 lg:grid-cols-[260px_minmax(0,1fr)] xl:grid-cols-[280px_minmax(0,1fr)_350px] xl:content-stretch xl:overflow-hidden">
        <aside className="flex flex-col gap-4 scroll-thin xl:min-h-0 xl:overflow-y-auto">
          <WardList cases={cases} selected={selected} onSelect={setSelected} now={now} />
          <NewCase busy={busyKey === 'new-case'} onCreate={(body) => act('new-case', async () => {
            const d = await api.createCase(body)
            selectedRef.current = d.id
            setSelected(d.id)
            return d
          })} />
          <EventFeed events={events} filter={null} connected={connected} />
        </aside>

        <section className="space-y-4 pr-1 scroll-thin xl:min-h-0 xl:overflow-y-auto">
          {!c ? <div className="shimmer h-40 rounded-2xl" /> : (
            <>
              <div className="rise flex flex-wrap items-end justify-between gap-3">
                <div>
                  <div className="flex items-center gap-2">
                    <h2 className="font-display text-2xl font-bold tracking-tight text-white">{c.patient_name}</h2>
                    <Chip tone={st.tone}>{st.label}</Chip>
                  </div>
                  <p className="mt-0.5 text-sm text-slate-400">
                    <span className="font-mono text-slate-500">{c.id} · {c.bed_id}</span> · {c.diagnosis}{c.procedure ? ` · ${c.procedure}` : ''} · {c.payer_name}
                  </p>
                </div>
                <span className="text-xs text-slate-500">Attending: <span className="text-slate-300">{c.attending_doctor}</span></span>
              </div>
              <Stepper c={c} />
              <CaseKpis c={c} now={now} />
              <CaseFile c={c} busyKey={busyKey} onAct={act} />
              {c.status === 'admitted' && (
                <SignOffPanel c={c} busy={busyKey === 'signoff'} onSignOff={() => act('signoff', () => api.signOff(c.id))} />
              )}
              <div id="step-2" className="scroll-mt-4 empty:hidden">
                {c.tasks?.some((t) => t.dept !== 'housekeeping') && (
                  <DepartmentCards c={c} now={now} busyKey={busyKey}
                    onConfirm={(dept) => act(`confirm-${dept}`, () => api.confirm(c.id, dept))} />
                )}
              </div>
              <div id="step-3" className="scroll-mt-4 space-y-4 empty:hidden">
                <AuditPanel c={c} busyKey={busyKey} onFix={(body) => act('fix', () => api.auditFix(c.id, body))} />
                <PatientNote c={c} />
              </div>
              <div id="step-4" className="scroll-mt-4 empty:hidden">
                <ClaimPanel c={c} now={now} busyKey={busyKey}
                  onInsurer={(decision, note) => act(`insurer-${decision}`, () => api.insurer(c.id, decision, note))} />
              </div>
              <div id="step-5" className="scroll-mt-4 empty:hidden">
                <HousekeepingPanel c={c} beds={beds} now={now} busyKey={busyKey}
                  onDone={() => act('housekeeping', () => api.housekeepingDone(c.id))} />
              </div>
            </>
          )}
        </section>

        <aside className="flex flex-col gap-4 scroll-thin lg:col-span-2 lg:grid lg:grid-cols-2 xl:col-span-1 xl:flex xl:min-h-0 xl:overflow-y-auto">
          <BedBoard beds={beds} cases={cases} er={er} now={now} />
          <AllocationExplainer er={er} />
          <ErQueue er={er} />
          <Rulebook />
        </aside>
      </main>
      <SourceViewer />
    </div>
  )
}
