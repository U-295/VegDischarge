import { useEffect, useRef, useState } from 'react'

/** Re-renders every `ms` so countdowns tick. */
export function useNow(ms = 1000) {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), ms)
    return () => clearInterval(t)
  }, [ms])
  return now
}

/** Subscribes to the backend SSE feed. Calls onEvent for every workflow event. */
export function useEventStream(onEvent) {
  const [connected, setConnected] = useState(false)
  const handler = useRef(onEvent)
  handler.current = onEvent

  useEffect(() => {
    const es = new EventSource('/api/events/stream')
    es.onopen = () => setConnected(true)
    es.onerror = () => setConnected(false)
    es.onmessage = (m) => handler.current(JSON.parse(m.data))
    // named events (event: <type>) do not hit onmessage, so listen generically
    const listen = (type) => es.addEventListener(type, (m) => handler.current(JSON.parse(m.data)))
    ;['discharge.signed_off', 'task.created', 'task.confirmed', 'task.escalated', 'clearance.fanout_complete',
      'clearance.complete', 'audit.completed', 'audit.fix_applied', 'claim.submitted', 'claim.approved',
      'claim.query', 'bed.release_countdown', 'housekeeping.dispatched', 'bed.sanitized', 'bed.locked',
      'bed.ready', 'irdai.tat_breached', 'demo.reset', 'watchdog.error', 'ai.query_tasks',
      'case.created', 'bill.line_added', 'bill.line_removed', 'document.added', 'document.removed'].forEach(listen)
    return () => es.close()
  }, [])
  return connected
}
