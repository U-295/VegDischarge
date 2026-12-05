import { useCallback, useEffect, useRef, useState } from 'react'
import { Gauge, RotateCcw, X, Zap } from 'lucide-react'
import { api } from './api'
import { useEventStream, useNow } from './hooks'
import { Button } from './components/ui'
import WardList from './components/Ward'
import EventFeed from './components/EventFeed'
import Rulebook from './components/Rulebook'
import { AllocationExplainer, BedBoard, ErQueue } from './components/Er'
import {
  AuditPanel, CaseKpis, ClaimPanel, DepartmentCards, HousekeepingPanel, SignOffPanel, Stepper,
} from './components/CasePanels'

export default function App() {
  const now = useNow(1000)
  const [cases, setCases] = useState([])
  const [beds, setBeds] = useState([])
  const [er, setEr] = useState([])
  const [events, setEvents] = useState([])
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
    } catch (e) {
      setError(e.message)
    } finally {
      setBusyKey(null)
    }
  }

  const c = detail
  return (
    <div className="flex h-full flex-col">
      {/* Header */}
      <header className="flex items-center justify-between border-b border-slate-800 bg-slate-950/90 px-5 py-3 backdrop-blur">
        <div className="flex items-center gap-3">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-gradient-to-br from-emerald-400 to-sky-500 text-slate-950"><Zap size={20} strokeWidth={2.5} /></div>
          <div>
            <h1 className="text-lg font-bold leading-tight text-white">VegDischarge-AI <span className="font-normal text-slate-400">· Discharge Command Center</span></h1>
            <p className="text-xs text-slate-500">Parallel clearance · RAG maker-checker audit · NHCX claim · ER bed unblock</p>
          </div>
        </div>
        <div className="flex items-center gap-4">
          <span className="flex items-center gap-1.5 text-xs text-slate-400"><Gauge size={14} />IRDAI final-discharge TAT: 3 h</span>
          <span className="font-mono text-sm text-slate-300">{new Date(now).toLocaleTimeString()}</span>
          <Button variant="ghost" icon={RotateCcw} busy={busyKey === 'reset'}
            onClick={() => act('reset', async () => { await api.reset(); setDetail(null) })}>Reset demo</Button>
        </div>
      </header>

      {error && (
        <div className="flex items-center justify-between bg-rose-500/15 px-5 py-2 text-sm text-rose-200">
          {error}<button onClick={() => setError(null)}><X size={16} /></button>
        </div>
      )}

      {/* Body */}
      <main className="grid min-h-0 flex-1 content-start grid-cols-1 gap-4 overflow-y-auto p-4 lg:grid-cols-[250px_minmax(0,1fr)] xl:grid-cols-[270px_minmax(0,1fr)_340px] xl:content-stretch xl:overflow-hidden">
        <aside className="flex flex-col xl:min-h-0 gap-4 scroll-thin xl:overflow-y-auto">
          <WardList cases={cases} selected={selected} onSelect={setSelected} now={now} />
          <EventFeed events={events} filter={null} connected={connected} />
        </aside>

        <section className="space-y-4 xl:min-h-0 pr-1 scroll-thin xl:overflow-y-auto">
          {!c ? <div className="h-40 animate-pulse rounded-xl bg-slate-900" /> : (
            <>
              <div className="flex items-end justify-between">
                <div>
                  <h2 className="text-xl font-semibold text-white">{c.patient_name} <span className="font-mono text-sm text-slate-500">{c.id} · {c.bed_id}</span></h2>
                  <p className="text-sm text-slate-400">{c.diagnosis}{c.procedure ? ` · ${c.procedure}` : ''} · {c.payer_name}</p>
                </div>
              </div>
              <Stepper c={c} />
              <CaseKpis c={c} now={now} />
              {c.status === 'admitted' && (
                <SignOffPanel c={c} busy={busyKey === 'signoff'} onSignOff={() => act('signoff', () => api.signOff(c.id))} />
              )}
              <div id="step-2" className="scroll-mt-4 empty:hidden">
              {c.tasks?.some((t) => t.dept !== 'housekeeping') && (
              <DepartmentCards c={c} now={now} busyKey={busyKey}
                  onConfirm={(dept) => act(`confirm-${dept}`, () => api.confirm(c.id, dept))} />
              )}
              </div>
              <div id="step-3" className="scroll-mt-4 empty:hidden">
              <AuditPanel c={c} busyKey={busyKey} onFix={(body) => act('fix', () => api.auditFix(c.id, body))} />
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

        <aside className="flex flex-col xl:min-h-0 gap-4 scroll-thin lg:col-span-2 lg:grid lg:grid-cols-2 xl:col-span-1 xl:flex xl:overflow-y-auto">
          <BedBoard beds={beds} cases={cases} er={er} now={now} />
          <AllocationExplainer er={er} />
          <ErQueue er={er} />
          <Rulebook />
        </aside>
      </main>
    </div>
  )
}
