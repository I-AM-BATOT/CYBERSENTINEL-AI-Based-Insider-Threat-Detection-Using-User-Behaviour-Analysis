import { useEffect, useState } from 'react'
import { AnimatePresence, motion } from 'framer-motion'
import { Play, Radio, Square } from 'lucide-react'
import { api, wsUrl } from '@/lib/api'
import { Badge, Card } from '@/components/ui'

const when = (ts) => new Date(ts).toLocaleString(undefined, { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' })
const tile = { high: 'border-rose-500/50 bg-rose-500/10', medium: 'border-amber-400/40 bg-amber-400/10', low: 'border-white/10 bg-white/[0.03]' }
const barc = { high: 'bg-rose-500', medium: 'bg-amber-400', low: 'bg-emerald-400' }

export default function Monitor() {
  const [events, setEvents] = useState([])
  const [board, setBoard] = useState({})
  const [alerts, setAlerts] = useState([])
  const [status, setStatus] = useState({ state: 'stopped', users: [], sent: 0, total: 0 })
  const [online, setOnline] = useState(false)
  const [speed, setSpeed] = useState(2)
  const [err, setErr] = useState('')
  const [triage, setTriage] = useState({})

  useEffect(() => {
    let ws, timer
    let closed = false
    api('/api/monitor/status').then(setStatus).catch(() => {})
    api('/api/monitor/board').then((r) => setBoard(Object.fromEntries(r.items.map((x) => [x.user, x])))).catch(() => {})
    api('/api/live/alerts?limit=20').then((r) => !closed && setAlerts(r.items)).catch(() => {})
    const connect = () => {
      ws = new WebSocket(wsUrl('/ws/live'))
      ws.onopen = () => setOnline(true)
      ws.onmessage = (e) => {
        const m = JSON.parse(e.data)
        if (m.type === 'event') setEvents((x) => [m, ...x].slice(0, 60))
        else if (m.type === 'risk') setBoard((b) => ({ ...b, [m.user]: m }))
        else if (m.type === 'alert') setAlerts((a) => [m, ...a.filter((x) => x.id !== m.id)].slice(0, 30))
        else if (m.type === 'monitor') setStatus(m)
      }
      ws.onclose = () => { setOnline(false); if (!closed) timer = setTimeout(connect, 3000) }
    }
    connect()
    return () => { closed = true; clearTimeout(timer); ws?.close() }
  }, [])

  async function start() {
    setErr('')
    try {
      setEvents([]); setBoard({}); setAlerts([]); setTriage({})
      setStatus(await api('/api/monitor/start', { method: 'POST', body: { users: 20, days: 7, rate: speed } }))
    } catch (e) { setErr(e.message) }
  }
  async function stop() { setStatus(await api('/api/monitor/stop', { method: 'POST' })) }
  async function mark(a, s) {
    await api(`/api/alerts/${encodeURIComponent(a.alert_id)}/status`, { method: 'PATCH', body: { status: s } })
    setTriage((t) => ({ ...t, [a.alert_id]: s }))
  }

  const running = status.state === 'running'
  const tiles = Object.values(board).sort((a, b) => b.score - a.score)
  const high = tiles.filter((t) => t.level === 'high').length
  const kpi = [['Events processed', status.sent], ['Employees monitored', status.users.length], ['High-risk right now', high], ['Alerts raised', alerts.length]]

  return (
    <div className="mx-auto max-w-7xl space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold">Live Monitor</h1>
          <p className="text-sm text-slate-400">Every action is analysed the moment it happens. A simulated company replays recorded employee behavior in real time.</p>
        </div>
        <div className="flex items-center gap-3">
          <span className={`flex items-center gap-2 rounded-full px-3 py-1 text-sm ring-1 ring-inset ${running ? 'bg-emerald-400/10 text-emerald-300 ring-emerald-400/30' : 'bg-white/5 text-slate-400 ring-white/10'}`}>
            <Radio size={14} className={running ? 'animate-pulse' : ''} /> {running ? 'Monitoring' : status.state === 'finished' ? 'Finished' : 'Stopped'}{!online && ' · reconnecting'}
          </span>
          <select disabled={running} value={speed} onChange={(e) => setSpeed(Number(e.target.value))} className="rounded-lg border border-white/10 bg-slate-900 px-3 py-2 text-sm">
            <option value={1}>Slow (1 event/s)</option><option value={2}>Normal (2 events/s)</option><option value={6}>Fast (6 events/s)</option>
          </select>
          {running
            ? <button onClick={stop} className="flex items-center gap-2 rounded-lg bg-rose-500 px-4 py-2 text-sm font-semibold hover:bg-rose-400"><Square size={14} /> Stop</button>
            : <button onClick={start} className="flex items-center gap-2 rounded-lg bg-cyan-500 px-4 py-2 text-sm font-semibold text-slate-950 hover:bg-cyan-400"><Play size={14} /> Start monitoring</button>}
        </div>
      </div>
      {(err || status.error) && <Card className="border-rose-500/30 text-sm text-rose-300">{err || status.error}</Card>}
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        {kpi.map(([l, v]) => <Card key={l} className="py-3"><div className="text-xs uppercase text-slate-500">{l}</div><div className="text-2xl font-semibold tabular-nums">{v.toLocaleString()}</div></Card>)}
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <Card className="h-[34rem] overflow-hidden">
          <div className="mb-3 font-medium">1. Activity stream</div>
          {!events.length && <p className="text-sm text-slate-500">Press Start monitoring. Employee activity will appear here as it happens.</p>}
          <ul className="space-y-1.5 overflow-hidden text-sm">
            <AnimatePresence initial={false}>
              {events.slice(0, 18).map((e) => (
                <motion.li key={e.user + e.ts + e.text} initial={{ opacity: 0, y: -8 }} animate={{ opacity: 1, y: 0 }} className="flex items-start gap-2 rounded-md bg-white/[0.03] px-2.5 py-1.5">
                  <span className={`mt-1.5 h-2 w-2 shrink-0 rounded-full ${e.off ? 'bg-amber-400' : 'bg-slate-500'}`} />
                  <div className="min-w-0"><span className="font-medium">{e.user}</span> <span className="text-slate-300">{e.text}</span>
                    <div className="text-xs text-slate-500">{when(e.ts)}{e.off && ' · outside working hours'}</div></div>
                </motion.li>
              ))}
            </AnimatePresence>
          </ul>
        </Card>

        <Card className="h-[34rem] overflow-y-auto">
          <div className="mb-3 font-medium">2. Risk board <span className="text-xs font-normal text-slate-500">(updates with every action)</span></div>
          {!tiles.length && <p className="text-sm text-slate-500">Each employee gets a live risk score based on how their behavior compares with their own normal.</p>}
          <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-1 xl:grid-cols-2">
            {tiles.map((t) => (
              <motion.div key={t.user} className={`rounded-lg border p-3 transition-colors duration-500 ${tile[t.level]}`}>
                <div className="flex items-center justify-between text-sm"><span className="font-medium">{t.user}</span><span className="tabular-nums">{t.score.toFixed(0)}</span></div>
                <div className="mt-2 h-1.5 rounded bg-white/10"><div className={`h-full rounded transition-all duration-500 ${barc[t.level]}`} style={{ width: `${Math.max(t.score, 2)}%` }} /></div>
              </motion.div>
            ))}
          </div>
        </Card>

        <Card className="h-[34rem] overflow-y-auto">
          <div className="mb-3 font-medium">3. Threat alerts</div>
          {!alerts.length && <p className="text-sm text-slate-500">When someone's behavior turns suspicious, an alert appears here with the reasons.</p>}
          <ul className="space-y-3">
            <AnimatePresence initial={false}>
              {alerts.map((a) => (
                <motion.li key={a.id ?? a.alert_id + a.detected_at} initial={{ opacity: 0, y: -12 }} animate={{ opacity: 1, y: 0 }}
                  className={`shrink-0 rounded-xl border border-l-4 border-white/10 bg-white/[0.04] p-3 ${a.severity === 'high' ? 'border-l-rose-500' : 'border-l-amber-400'}`}>
                  <div className="flex items-center justify-between"><div className="flex items-center gap-2"><Badge level={a.severity} /><span className="font-semibold">{a.user}</span></div>
                    <span className="text-lg font-semibold tabular-nums">{a.risk_score.toFixed(0)}</span></div>
                  <div className="mt-1 text-xs text-slate-500">{when(a.detected_at)} · latest action: {a.trigger}</div>
                  <div className="mt-2 text-xs text-slate-400">Why flagged:</div>
                  <ul className="mt-1 space-y-0.5 text-sm text-slate-200">
                    {(a.explanation || []).filter((x) => x.impact > 0).slice(0, 3).map((x) => <li key={x.feature}>• {x.label}</li>)}
                  </ul>
                  <div className="mt-3 flex flex-wrap gap-2 text-xs">
                    {triage[a.alert_id]
                      ? <span className="rounded bg-white/10 px-2 py-1 capitalize text-cyan-300">{triage[a.alert_id].replace('_', ' ')}</span>
                      : [['investigating', 'Investigate'], ['resolved', 'Resolve'], ['false_positive', 'False positive']].map(([s, l]) => (
                          <button key={s} onClick={() => mark(a, s)} className="rounded border border-white/10 px-2 py-1 hover:bg-white/10">{l}</button>
                        ))}
                  </div>
                </motion.li>
              ))}
            </AnimatePresence>
          </ul>
        </Card>
      </div>
    </div>
  )
}
