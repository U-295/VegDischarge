import { useEffect, useRef, useState } from 'react'
import { ChevronLeft, ChevronRight, ExternalLink, FileText, Loader2, ScrollText, ShieldCheck, ShieldQuestion, X } from 'lucide-react'
import { api } from '../api'
import { Chip } from './ui'

/** Open the source drawer from anywhere: openSource({ doc_id, page, quote }). */
export function openSource(cit) {
  if (!cit?.doc_id || !cit?.page) return
  window.dispatchEvent(new CustomEvent('veg:source', { detail: cit }))
}

/** Small "view in source" button that sits next to a citation. */
export function SourceButton({ cit, label = 'view source page' }) {
  if (!cit?.doc_id || !cit?.page) return null
  return (
    <button onClick={() => openSource(cit)}
      className="inline-flex items-center gap-1 rounded-md bg-violet-500/10 px-1.5 py-0.5 text-[11px] font-medium text-violet-200 ring-1 ring-violet-400/30 hover:bg-violet-500/20">
      <ScrollText size={11} />{label}
    </button>
  )
}

function Highlighted({ text, spans }) {
  const out = []
  let pos = 0
  spans.forEach(([a, b], i) => {
    if (a > pos) out.push(text.slice(pos, a))
    out.push(<mark key={i} data-hit className="rounded bg-amber-300/30 px-0.5 text-amber-50 ring-1 ring-amber-300/50">{text.slice(a, b)}</mark>)
    pos = b
  })
  out.push(text.slice(pos))
  return out
}

/** Right-hand drawer: the indexed IRDAI page text with the cited quote highlighted, plus the original PDF. */
export default function SourceViewer() {
  const [req, setReq] = useState(null)       // { doc_id, page, quote }
  const [view, setView] = useState(null)
  const [err, setErr] = useState(null)
  const [loading, setLoading] = useState(false)
  const body = useRef(null)

  useEffect(() => {
    const onOpen = (e) => setReq({ doc_id: e.detail.doc_id, page: e.detail.page, quote: e.detail.quote })
    const onKey = (e) => e.key === 'Escape' && setReq(null)
    window.addEventListener('veg:source', onOpen)
    window.addEventListener('keydown', onKey)
    return () => { window.removeEventListener('veg:source', onOpen); window.removeEventListener('keydown', onKey) }
  }, [])

  useEffect(() => {
    if (!req) return
    let live = true
    setLoading(true); setErr(null)
    api.ragPage(req.doc_id, req.page, req.quote)
      .then((v) => { if (live) setView(v) })
      .catch((e) => { if (live) { setErr(e.message); setView(null) } })
      .finally(() => live && setLoading(false))
    return () => { live = false }
  }, [req])

  useEffect(() => {
    if (!view) return
    const hit = body.current?.querySelector('[data-hit]')
    if (hit) hit.scrollIntoView({ block: 'center' })
    else body.current?.scrollTo({ top: 0 })
  }, [view])

  if (!req) return null
  const go = (page) => setReq((r) => ({ ...r, page }))
  const v = view
  const elsewhere = v && !v.found && v.verified ? v.found_on.filter((p) => p !== v.page) : []

  return (
    <div className="fixed inset-0 z-50 flex justify-end">
      <button aria-label="Close source" onClick={() => setReq(null)} className="absolute inset-0 bg-slate-950/60 backdrop-blur-sm" />
      <aside className="rise relative flex h-full w-full max-w-[640px] flex-col border-l border-white/10 bg-slate-950/95 shadow-2xl shadow-black">
        <header className="border-b border-white/[0.07] px-5 py-4">
          <div className="flex items-start justify-between gap-3">
            <div className="min-w-0">
              <p className="text-[10px] font-semibold uppercase tracking-wider text-violet-300">IRDAI source · indexed page text</p>
              <h3 className="font-display mt-0.5 text-lg font-semibold leading-snug text-white">{v?.title || req.doc_id}</h3>
              <p className="mt-0.5 font-mono text-[11px] text-slate-500">{req.doc_id}{v?.ref ? ` · ${v.ref}` : ''}{v?.date ? ` · ${v.date}` : ''}</p>
            </div>
            <button onClick={() => setReq(null)} className="rounded-lg p-1.5 text-slate-400 hover:bg-white/5 hover:text-white"><X size={18} /></button>
          </div>
          <div className="mt-3 flex flex-wrap items-center gap-2">
            <div className="flex items-center rounded-lg bg-white/[0.04] ring-1 ring-white/10">
              <button disabled={!v || req.page <= v.first_page} onClick={() => go(req.page - 1)} className="p-1.5 text-slate-300 disabled:opacity-30"><ChevronLeft size={15} /></button>
              <span className="px-2 font-mono text-xs text-slate-200">p.{req.page}{v ? ` / ${v.last_page}` : ''}</span>
              <button disabled={!v || req.page >= v.last_page} onClick={() => go(req.page + 1)} className="p-1.5 text-slate-300 disabled:opacity-30"><ChevronRight size={15} /></button>
            </div>
            {v?.pdf_url && (
              <a href={`${v.pdf_url}#page=${req.page}`} target="_blank" rel="noreferrer"
                className="inline-flex items-center gap-1.5 rounded-lg bg-gradient-to-r from-emerald-400 to-cyan-400 px-3 py-1.5 text-xs font-semibold text-slate-950 shadow-lg shadow-cyan-500/20">
                <FileText size={13} />Open original PDF at p.{req.page}
              </a>
            )}
            {v?.url && (
              <a href={v.url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-xs text-sky-300 hover:text-sky-200">
                irdai.gov.in <ExternalLink size={11} />
              </a>
            )}
          </div>
          {req.quote && (
            <div className="mt-3 rounded-lg bg-white/[0.03] p-2.5 text-xs ring-1 ring-white/[0.06]">
              <span className="text-slate-500">Cited quote: </span><span className="italic text-slate-200">“{req.quote}”</span>
              <div className="mt-1.5">
                {loading ? <span className="text-slate-500">checking…</span>
                  : v?.found ? <Chip tone="emerald"><ShieldCheck size={11} />found on this page, highlighted below</Chip>
                  : elsewhere.length ? (
                    <span className="flex flex-wrap items-center gap-2">
                      <Chip tone="amber"><ShieldQuestion size={11} />not on p.{req.page}</Chip>
                      {elsewhere.map((p) => (
                        <button key={p} onClick={() => go(p)} className="text-sky-300 underline-offset-2 hover:underline">jump to p.{p}, where it appears</button>
                      ))}
                    </span>
                  ) : v && <Chip tone="rose"><ShieldQuestion size={11} />quote not found in this document</Chip>}
              </div>
            </div>
          )}
        </header>
        <div ref={body} className="min-h-0 flex-1 overflow-y-auto px-5 py-4 scroll-thin">
          {err && <p className="text-sm text-rose-300">{err}</p>}
          {loading && !v && <p className="flex items-center gap-2 text-sm text-slate-500"><Loader2 size={14} className="animate-spin" />Loading page…</p>}
          {v && (
            <pre className={`whitespace-pre-wrap break-words font-mono text-[12px] leading-relaxed text-slate-300 transition-opacity ${loading ? 'opacity-40' : ''}`}>
              <Highlighted text={v.text} spans={v.highlights} />
            </pre>
          )}
        </div>
        <footer className="border-t border-white/[0.07] px-5 py-2.5 text-[11px] text-slate-500">
          Text extracted from the official PDF. The highlight is found with the same check the audit uses (letters and digits only, so PDF line breaks don’t matter).
        </footer>
      </aside>
    </div>
  )
}
