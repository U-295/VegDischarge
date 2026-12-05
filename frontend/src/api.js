// Thin client for the FastAPI backend (proxied at /api by Vite).
async function req(method, path, body) {
  const res = await fetch(`/api${path}`, {
    method,
    headers: body ? { 'Content-Type': 'application/json' } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  })
  const data = await res.json().catch(() => ({}))
  if (!res.ok) throw new Error(data.detail ? (typeof data.detail === 'string' ? data.detail : JSON.stringify(data.detail)) : res.statusText)
  return data
}

export const api = {
  cases: () => req('GET', '/cases'),
  caseDetail: (id) => req('GET', `/cases/${id}`),
  beds: () => req('GET', '/beds'),
  erQueue: () => req('GET', '/er-queue'),
  events: () => req('GET', '/events?limit=300'),
  reset: () => req('POST', '/demo/reset'),
  signOff: (id) => req('POST', `/cases/${id}/sign-off`),
  confirm: (id, dept, by) => req('POST', `/cases/${id}/departments/${dept}/confirm`, { by }),
  auditFix: (id, body) => req('POST', `/cases/${id}/audit/fix`, body),
  insurer: (id, decision, note) => req('POST', `/cases/${id}/insurer/decision`, { decision, note }),
  ragSearch: (q, k = 6) => req('GET', `/rag/search?q=${encodeURIComponent(q)}&k=${k}`),
  explain: (id, lang = 'en') => req('GET', `/cases/${id}/explain?lang=${lang}`),
  aiStatus: () => req('GET', '/ai/status'),
  ragPage: (doc, page, quote) => req('GET', `/rag/page?doc=${encodeURIComponent(doc)}&page=${page}${quote ? `&quote=${encodeURIComponent(quote)}` : ''}`),
  caseFile: (id) => req('GET', `/cases/${id}/file`),
  createCase: (body) => req('POST', '/cases', body),
  addLine: (id, body) => req('POST', `/cases/${id}/bill/lines`, body),
  removeLine: (id, code) => req('DELETE', `/cases/${id}/bill/lines/${encodeURIComponent(code)}`),
  addDoc: (id, body) => req('POST', `/cases/${id}/documents`, body),
  removeDoc: (id, index) => req('DELETE', `/cases/${id}/documents/${index}`),
  housekeepingDone: (id) => req('POST', `/cases/${id}/housekeeping/done`, { by: 'Housekeeping team' }),
}
