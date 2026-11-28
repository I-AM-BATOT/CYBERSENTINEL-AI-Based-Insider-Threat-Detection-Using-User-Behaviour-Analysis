import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ArrowLeft } from 'lucide-react'
import { CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api } from '@/lib/api'
import { Badge, Card, Skeleton } from '@/components/ui'

const fmt = (d) => new Date(d).toLocaleDateString(undefined, { month: 'short', day: 'numeric' })

export default function UserDetail() {
  const { id } = useParams()
  const [u, setU] = useState(null)
  const [err, setErr] = useState('')
  useEffect(() => {
    setU(null)
    setErr('')
    api(`/api/users/${encodeURIComponent(id)}`).then(setU).catch((e) => setErr(e.message))
  }, [id])

  if (err) return <Card className="max-w-md text-rose-300">{err}</Card>
  if (!u) return <Skeleton className="mx-auto h-96 max-w-6xl" />
  const maxImpact = Math.max(0.01, ...u.risk_drivers.map((d) => Math.abs(d.impact)))
  const kpis = [['Peak risk', u.max_risk.toFixed(1)], ['High-risk days', u.high_days], ['Medium-risk days', u.medium_days], ['Days monitored', u.days]]

  return (
    <div className="mx-auto max-w-6xl space-y-5">
      <Link to="/users" className="flex items-center gap-1 text-sm text-slate-400 hover:text-white"><ArrowLeft size={16} /> Users</Link>
      <div className="flex flex-wrap items-center gap-3">
        <h1 className="text-2xl font-semibold">{u.user}</h1><Badge level={u.risk_level} />
        {u.ground_truth_insider && <span className="rounded-full bg-cyan-400/10 px-3 py-0.5 text-xs text-cyan-300">Known insider (CERT answer key)</span>}
        <span className="text-sm text-slate-500">{u.first_day} to {u.last_day}</span>
      </div>
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        {kpis.map(([l, v]) => <Card key={l}><div className="text-xs uppercase text-slate-500">{l}</div><div className="mt-1 text-2xl font-semibold">{v}</div></Card>)}
      </div>
      <Card>
        <div className="mb-3 font-medium">Risk score over time</div>
        <div className="h-72">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={u.timeline}>
              <CartesianGrid stroke="rgba(255,255,255,.06)" vertical={false} />
              <XAxis dataKey="day" tickFormatter={fmt} stroke="#64748b" fontSize={12} minTickGap={40} />
              <YAxis domain={[0, 100]} stroke="#64748b" fontSize={12} />
              <Tooltip contentStyle={{ background: '#0f172a', border: '1px solid rgba(255,255,255,.1)', borderRadius: 8 }} labelFormatter={fmt} />
              <ReferenceLine y={70} stroke="#f43f5e" strokeDasharray="4 4" />
              <ReferenceLine y={30} stroke="#fbbf24" strokeDasharray="4 4" />
              <Line dataKey="risk_score" name="Risk" stroke="#22d3ee" dot={false} strokeWidth={2} />
            </LineChart>
          </ResponsiveContainer>
        </div>
        <p className="mt-2 text-xs text-slate-500">Dashed lines: High (70) and Medium (30) thresholds.</p>
      </Card>
      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <div className="mb-3 font-medium">Main risk drivers</div>
          {!u.risk_drivers.length && <p className="text-sm text-slate-500">Not available.</p>}
          <ul className="space-y-3">
            {u.risk_drivers.map((d) => (
              <li key={d.feature} className="text-sm">
                <div className="flex justify-between"><span>{d.label}</span><span className="tabular-nums text-slate-400">{d.impact > 0 ? '+' : ''}{d.impact}</span></div>
                <div className="mt-1 h-1.5 rounded bg-white/10"><div className={`h-full rounded ${d.impact > 0 ? 'bg-rose-400' : 'bg-emerald-400'}`} style={{ width: `${(Math.abs(d.impact) / maxImpact) * 100}%` }} /></div>
              </li>
            ))}
          </ul>
          <p className="mt-3 text-xs text-slate-500">Average impact over this user's highest-risk days.</p>
        </Card>
        <Card>
          <div className="mb-3 font-medium">Top alerts</div>
          <ul className="space-y-2">
            {u.top_alerts.map((a) => (
              <li key={a.alert_id} className="flex items-center justify-between rounded-lg bg-white/[0.03] px-3 py-2 text-sm">
                <span>{fmt(a.day)}</span><span className="flex items-center gap-3"><span className="tabular-nums">{a.risk_score.toFixed(1)}</span><Badge level={a.severity} /></span>
              </li>
            ))}
            {!u.top_alerts.length && <li className="text-sm text-slate-500">No alerts for this user.</li>}
          </ul>
        </Card>
      </div>
    </div>
  )
}
