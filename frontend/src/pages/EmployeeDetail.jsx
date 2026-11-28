import { useCallback, useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ArrowLeft, Play } from 'lucide-react'
import { CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api } from '@/lib/api'
import { Badge, Card, Skeleton } from '@/components/ui'

const STEPS = [
  { label: '1. Build 14-day normal baseline', scenario: 'normal', days: 14, note: 'The system learns this person\'s usual behavior' },
  { label: '2. One more normal day', scenario: 'normal', days: 1, note: 'Risk should stay low' },
  { label: 'Attack: USB data theft (3 days)', scenario: 'usb_exfiltration', days: 3, note: 'Night logons, USB drive, mass file copy, cloud upload', danger: true },
  { label: 'Attack: night email leak (2 days)', scenario: 'email_leak', days: 2, note: 'Large night emails to outside addresses', danger: true },
  { label: 'Attack: job hunting (3 days)', scenario: 'job_hunting', days: 3, note: 'Lots of job-site visits and resume emails', danger: true },
]
const fmt = (d) => new Date(d).toLocaleDateString(undefined, { month: 'short', day: 'numeric' })

export default function EmployeeDetail() {
  const { id } = useParams()
  const [e, setE] = useState(null)
  const [busy, setBusy] = useState('')
  const [msg, setMsg] = useState('')
  const load = useCallback(() => api(`/api/employees/${encodeURIComponent(id)}`).then(setE).catch((x) => setMsg(x.message)), [id])
  useEffect(() => { load() }, [load])

  async function run(s) {
    setBusy(s.label)
    setMsg('')
    try {
      const r = await api(`/api/employees/${encodeURIComponent(id)}/simulate`, { method: 'POST', body: { scenario: s.scenario, days: s.days } })
      setMsg(r.alerts.length ? `${r.alerts.length} alert(s) raised. See the Live feed page too.` : 'No alert raised.')
      await load()
    } catch (x) { setMsg(x.message) }
    setBusy('')
  }

  if (!e) return msg ? <Card className="max-w-md text-rose-300">{msg}</Card> : <Skeleton className="mx-auto h-96 max-w-6xl" />
  const maxImpact = Math.max(0.01, ...e.explanation.map((x) => Math.abs(x.impact)))

  return (
    <div className="mx-auto max-w-6xl space-y-5">
      <Link to="/employees" className="flex items-center gap-1 text-sm text-slate-400 hover:text-white"><ArrowLeft size={16} /> Employees</Link>
      <div>
        <h1 className="text-2xl font-semibold">{e.full_name} <span className="text-base font-normal text-slate-500">{e.employee_id} · {e.department}</span></h1>
        <p className="text-sm text-slate-400">Activity on this page is simulated for demonstration. It goes through the same real-time engine as real log events.</p>
      </div>
      <div className="grid gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <div className="mb-3 font-medium">Simulate activity</div>
          <div className="grid gap-2 sm:grid-cols-2">
            {STEPS.map((s) => (
              <button key={s.label} disabled={!!busy} onClick={() => run(s)}
                className={`rounded-lg border px-3 py-2 text-left text-sm transition disabled:opacity-50 ${s.danger ? 'border-rose-500/30 hover:bg-rose-500/10' : 'border-cyan-400/30 hover:bg-cyan-400/10'}`}>
                <div className="flex items-center gap-2 font-medium"><Play size={14} /> {busy === s.label ? 'Running...' : s.label}</div>
                <div className="mt-0.5 text-xs text-slate-400">{s.note}</div>
              </button>
            ))}
          </div>
          {msg && <p className="mt-3 text-sm text-cyan-300">{msg}</p>}
        </Card>
        <Card className="text-center">
          <div className="text-xs uppercase text-slate-500">Current risk score</div>
          {e.latest ? (
            <>
              <div className="mt-2 text-5xl font-semibold tabular-nums">{e.latest.score.toFixed(1)}</div>
              <div className="mt-2"><Badge level={e.latest.level} /></div>
              <div className="mt-2 text-xs text-slate-500">Simulated day {e.latest.day}</div>
            </>
          ) : <p className="mt-4 text-sm text-slate-500">No activity yet. Start with step 1.</p>}
        </Card>
      </div>
      <Card>
        <div className="mb-3 font-medium">Risk score by day</div>
        {!e.timeline.length ? <p className="text-sm text-slate-500">Nothing to show yet.</p> : (
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={e.timeline}>
                <CartesianGrid stroke="rgba(255,255,255,.06)" vertical={false} />
                <XAxis dataKey="day" tickFormatter={fmt} stroke="#64748b" fontSize={12} />
                <YAxis domain={[0, 100]} stroke="#64748b" fontSize={12} />
                <Tooltip contentStyle={{ background: '#0f172a', border: '1px solid rgba(255,255,255,.1)', borderRadius: 8 }} labelFormatter={fmt} />
                <ReferenceLine y={70} stroke="#f43f5e" strokeDasharray="4 4" /><ReferenceLine y={30} stroke="#fbbf24" strokeDasharray="4 4" />
                <Line dataKey="score" name="Risk" stroke="#22d3ee" strokeWidth={2} dot />
              </LineChart>
            </ResponsiveContainer>
          </div>
        )}
      </Card>
      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <div className="mb-3 font-medium">Why this score?</div>
          {!e.explanation.length && <p className="text-sm text-slate-500">Available after the first activity.</p>}
          <ul className="space-y-3">
            {e.explanation.map((x) => (
              <li key={x.feature} className="text-sm">
                <div className="flex justify-between"><span>{x.label}</span><span className="text-slate-400">value {x.value}</span></div>
                <div className="mt-1 h-1.5 rounded bg-white/10"><div className={`h-full rounded ${x.impact > 0 ? 'bg-rose-400' : 'bg-emerald-400'}`} style={{ width: `${(Math.abs(x.impact) / maxImpact) * 100}%` }} /></div>
              </li>
            ))}
          </ul>
          <p className="mt-3 text-xs text-slate-500">Red bars push the risk up, green bars push it down.</p>
        </Card>
        <Card>
          <div className="mb-3 font-medium">Alerts for this employee</div>
          <ul className="space-y-2">
            {e.alerts.map((a) => (
              <li key={a.alert_id + a.detected_at} className="flex items-center justify-between rounded-lg bg-white/[0.03] px-3 py-2 text-sm">
                <span>{fmt(a.day)} <span className="text-slate-500">· {a.trigger}</span></span>
                <span className="flex items-center gap-3"><span className="tabular-nums">{a.risk_score.toFixed(1)}</span><Badge level={a.severity} /></span>
              </li>
            ))}
            {!e.alerts.length && <li className="text-sm text-slate-500">No alerts yet.</li>}
          </ul>
        </Card>
      </div>
    </div>
  )
}
