import { Activity } from 'lucide-react'
import { Card } from './ui'
import { timeOfDay } from '../format'

const DOT = {
  'discharge.signed_off': 'bg-sky-400', 'task.created': 'bg-sky-400', 'task.confirmed': 'bg-emerald-400',
  'task.escalated': 'bg-rose-500', 'clearance.fanout_complete': 'bg-sky-400', 'clearance.complete': 'bg-emerald-400',
  'audit.completed': 'bg-violet-400', 'audit.fix_applied': 'bg-violet-400', 'claim.submitted': 'bg-amber-400',
  'claim.approved': 'bg-emerald-400', 'claim.query': 'bg-rose-500', 'bed.release_countdown': 'bg-teal-400',
  'housekeeping.dispatched': 'bg-teal-400', 'bed.sanitized': 'bg-teal-400', 'bed.locked': 'bg-emerald-400',
  'irdai.tat_breached': 'bg-rose-500', 'case.created': 'bg-sky-300', 'bill.line_added': 'bg-sky-300',
  'bill.line_removed': 'bg-slate-400', 'document.added': 'bg-sky-300', 'document.removed': 'bg-slate-400', 'ai.query_tasks': 'bg-fuchsia-400 shadow-[0_0_6px] shadow-fuchsia-400',
}

export default function EventFeed({ events, filter, connected }) {
  const list = events.filter((e) => !filter || !e.case_id || e.case_id === filter).slice(-60).reverse()
  return (
    <Card title="Live agent feed" icon={Activity} tone="sky" className="flex min-h-0 flex-col"
      right={<span className={`flex items-center gap-1.5 text-[11px] ${connected ? 'text-emerald-400' : 'text-rose-400'}`}>
        <span className={`h-2 w-2 rounded-full ${connected ? 'bg-emerald-400 animate-pulse' : 'bg-rose-500'}`} />{connected ? 'SSE live' : 'reconnecting'}
      </span>}>
      <ol className="max-h-[26rem] space-y-1 overflow-y-auto pr-1 scroll-thin">
        {list.length === 0 && <li className="text-xs text-slate-500">No events yet. Approve a discharge to start.</li>}
        {list.map((e) => (
          <li key={e.id} className="flash-in flex gap-2 rounded px-1.5 py-1 text-xs">
            <span className={`mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full ${DOT[e.type] || 'bg-slate-500'}`} />
            <div className="min-w-0">
              <div className="flex gap-2 font-mono text-[10px] text-slate-500"><span>{timeOfDay(e.at)}</span>{e.case_id && <span>{e.case_id}</span>}<span className="truncate">{e.type}</span></div>
              <div className="text-slate-300">{e.message}</div>
            </div>
          </li>
        ))}
      </ol>
    </Card>
  )
}
