import { useState } from 'react'
import { BookOpenText, Search } from 'lucide-react'
import { api } from '../api'
import { Card, Chip } from './ui'
import { SourceButton } from './SourceViewer'

const EXAMPLES = ['final authorization three hours', 'gloves mask optional items', 'documents to be submitted', 'NHCX onboarding']

function highlight(text, q) {
  const terms = q.toLowerCase().split(/\W+/).filter((t) => t.length > 3)
  if (!terms.length) return text
  const re = new RegExp(`(${terms.map((t) => t.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|')})`, 'gi')
  return text.split(re).map((part, i) => (re.test(part) && i % 2 === 1 ? <mark key={i} className="rounded bg-amber-400/25 px-0.5 text-amber-100">{part}</mark> : part))
}

export default function Rulebook() {
  const [q, setQ] = useState('')
  const [res, setRes] = useState(null)
  const [busy, setBusy] = useState(false)

  const run = async (query) => {
    if (!query || query.length < 2) return
    setQ(query); setBusy(true)
    try { setRes(await api.ragSearch(query)) } finally { setBusy(false) }
  }

  return (
    <Card title="Ask the IRDAI rulebook" icon={BookOpenText} tone="violet" right={<span className="text-[10px] text-slate-500">BM25 · 552 chunks · 4 PDFs</span>}>
      <form onSubmit={(e) => { e.preventDefault(); run(q) }} className="flex gap-2">
        <div className="relative flex-1">
          <Search size={14} className="absolute left-2 top-2 text-slate-500" />
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="e.g. cashless authorization time"
            className="w-full rounded-lg bg-slate-950 py-1.5 pl-7 pr-2 text-sm text-slate-200 ring-1 ring-slate-700 focus:ring-sky-500 focus:outline-none" />
        </div>
      </form>
      <div className="mt-2 flex flex-wrap gap-1">
        {EXAMPLES.map((e) => (
          <button key={e} onClick={() => run(e)} className="rounded-full bg-slate-800 px-2 py-0.5 text-[11px] text-slate-300 hover:bg-slate-700">{e}</button>
        ))}
      </div>
      {busy && <p className="mt-3 text-xs text-slate-500">Searching…</p>}
      {res && !busy && (
        <ol className="mt-3 max-h-80 space-y-2 overflow-y-auto pr-1 scroll-thin">
          {res.results.length === 0 && <li className="text-xs text-slate-500">No matching clause.</li>}
          {res.results.map((r) => (
            <li key={r.chunk_id} className="rounded-lg bg-slate-800/40 p-2 text-xs">
              <div className="mb-1 flex flex-wrap items-center gap-1.5">
                <Chip tone={r.kind === 'rule' ? 'emerald' : 'slate'}>{r.kind === 'rule' ? `rule ${r.rule_ids[0]}` : 'clause'}</Chip>
                <span className="text-violet-300">{r.doc_id} · p.{r.page_start}{r.page_end !== r.page_start ? `–${r.page_end}` : ''}</span>
                <span className="ml-auto font-mono text-[10px] text-slate-500">{r.score}</span>
                <SourceButton cit={{ doc_id: r.doc_id, page: r.page_start }} label="open" />
              </div>
              <p className="text-slate-300">{highlight(r.snippet, res.query)}</p>
            </li>
          ))}
        </ol>
      )}
    </Card>
  )
}
