import { useEffect, useState } from 'react'
import { AnimatePresence, motion } from 'framer-motion'
import { Radio } from 'lucide-react'
import { api, wsUrl } from '@/lib/api'
import { Badge, Card } from '@/components/ui'

export default function Live() {
  const [alerts, setAlerts] = useState([])
  const [online, setOnline] = useState(false)
  const [status, setStatus] = useState(null)

  useEffect(() => {
    let ws, timer
    let closed = false
    api('/api/live/alerts?limit=30').then((r) => !closed && setAlerts(r.items)).catch(() => {})
    const connect = () => {
      ws = new WebSocket(wsUrl('/ws/live'))
      ws.onopen = () => setOnline(true)
      ws.onmessage = (e) => {
        const m = JSON.parse(e.data)
        if (m.type === 'alert') setAlerts((a) => [m, ...a.filter((x) => x.id !== m.id)].slice(0, 100))
        if (m.type === 'hello') setStatus(m.status)
      }
      ws.onclose = () => { setOnline(false); if (!closed) timer = setTimeout(connect, 3000) }
    }
    connect()
    const poll = setInterval(() => api('/api/live/status').then(setStatus).catch(() => {}), 3000)
    return () => { closed = true; clearTimeout(timer); clearInterval(poll); ws?.close() }
  }, [])

  const stat = (label, v) => (
    <Card className="py-3"><div className="text-xs uppercase text-slate-500">{label}</div><div className="text-2xl font-semibold tabular-nums">{(v ?? 0).toLocaleString()}</div></Card>
  )
  const bar = { high: 'border-l-rose-500', medium: 'border-l-amber-400' }

  return (
    <div className="mx-auto max-w-4xl space-y-5">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold">Live alert feed</h1>
          <p className="text-sm text-slate-400">Each event is scored the moment it arrives and alerts appear instantly.</p>
        </div>
        <span className={`flex items-center gap-2 rounded-full px-3 py-1 text-sm ring-1 ring-inset ${online ? 'bg-emerald-400/10 text-emerald-300 ring-emerald-400/30' : 'bg-rose-500/10 text-rose-300 ring-rose-500/30'}`}>
          <Radio size={14} className={online ? 'animate-pulse' : ''} /> {online ? 'Connected' : 'Reconnecting...'}
        </span>
      </div>
      <div className="grid grid-cols-3 gap-3">
        {stat('Events processed', status?.events_counted)}{stat('Alerts raised', status?.alerts_raised)}{stat('Users tracked', status?.users_tracked)}
      </div>
      {!alerts.length && (
        <Card className="text-sm text-slate-400">
          No live alerts yet. Start the log sender in a second terminal (backend folder, venv active):
          <code className="mt-2 block rounded bg-black/40 px-3 py-2 text-cyan-300">python scripts\simulate_stream.py</code>
        </Card>
      )}
      <ul className="space-y-3">
        <AnimatePresence initial={false}>
          {alerts.map((a) => (
            <motion.li key={a.id ?? a.alert_id + a.detected_at} layout initial={{ opacity: 0, x: -30 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0 }}
              className={`rounded-xl border border-l-4 border-white/10 bg-white/[0.04] p-4 ${bar[a.severity]}`}>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-3">
                  <Badge level={a.severity} /><span className="font-semibold">{a.user}</span>
                  <span className="text-sm text-slate-400">{a.day}</span>
                </div>
                <div className="flex items-center gap-3 text-sm">
                  <span className="text-lg font-semibold tabular-nums">{a.risk_score.toFixed(1)}</span>
                  <span className="text-xs text-slate-500">{new Date(a.detected_at).toLocaleTimeString()}</span>
                </div>
              </div>
              <div className="mt-2 text-sm text-slate-400">
                Latest event: {a.trigger} · {a.partial_day ? 'running total' : 'end of day'}
                {a.escalated_from && <> · escalated from {a.escalated_from}</>}
              </div>
              <div className="mt-2 flex flex-wrap gap-2">
                {(a.explanation || []).filter((e) => e.impact > 0).slice(0, 3).map((e) => (
                  <span key={e.feature} className="rounded-full bg-white/5 px-2.5 py-0.5 text-xs text-slate-300">{e.label}</span>
                ))}
              </div>
            </motion.li>
          ))}
        </AnimatePresence>
      </ul>
    </div>
  )
}
