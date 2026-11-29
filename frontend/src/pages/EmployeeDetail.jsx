import { useCallback, useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ArrowLeft, Play } from 'lucide-react'
import { CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api } from '@/lib/api'
import { Badge, Card, Skeleton } from '@/components/ui'

const fmt = (d) => new Date(d).toLocaleDateString(undefined, { month: 'short', day: 'numeric' })
const sel = 'rounded-lg border border-white/10 bg-slate-900 px-3 py-2 text-sm outline-none focus:border-cyan-400/60'

export default function EmployeeDetail() {
  const { id } = useParams()
  const [e, setE] = useState(null)
  const [cases, setCases] = useState([])
  const [pick, setPick] = useState('')
  const [busy, setBusy] = useState('')
  const [msg, setMsg] = useState('')
  const load = useCallback(() => api(`/api/employees/${encodeURIComponent(id)}`).then(setE).catch((x) => setMsg(x.message)), [id])
  useEffect(() => { load() }, [load])
  useEffect(() => {
    api('/api/employees/cases').then((d) => { setCases(d.items); setPick(d.items[0]?.case || '') }).catch(() => {})
  }, [])

  async function run(action, label) {
    setBusy(label)
    setMsg('')
    try {
      const body = action === 'baseline' ? { action, case: pick } : { action, days: 3 }
      const r = await api(`/api/employees/${encodeURIComponent(id)}/case`, { method: 'POST', body })
      setMsg(action === 'baseline' ? `Baseline built from ${r.replayed_days} normal days.`
        : r.alerts.length ? `${r.alerts.length} alert(s) raised. See the Live feed page too.` : 'No alert yet. Replay more attack days.')
      await load()
    } catch (x) { setMsg(x.message) }
    setBusy('')
  }

  if (!e) return msg ? <Card className="max-w-md text-rose-300">{msg}</Card> : <Skeleton className="mx-auto h-96 max-w-6xl" />
  const maxImpact = Math.max(0.01, ...e.explanation.map((x) => Math.abs(x.impact)))
  const btn = 'rounded-lg border px-3 py-2 text-left text-sm transition disabled:opacity-50'

  return (
    <div className="mx-auto max-w-6xl space-y-5">
      <Link to="/employees" className="flex items-center gap-1 text-sm text-slate-400 hover:text-white"><ArrowLeft size={16} /> Employees</Link>
      <div>
        <h1 className="text-2xl font-semibold">{e.full_name} <span className="text-base font-normal text-slate-500">{e.employee_id} · {e.department}</span></h1>
        <p className="text-sm text-slate-400">Demo: real recorded behavior from the CERT insider dataset is replayed for this employee through the same real-time engine.</p>
      </div>
      <div className="grid gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <div className="mb-3 font-medium">Replay a recorded insider case</div>
          {!cases.length ? <p className="text-sm text-slate-500">No cases available. Check that features_v4.csv is loaded.</p> : (
            <div className="space-y-3">
              <select className={`${sel} w-full`} value={pick} onChange={(x) => setPick(x.target.value)}>
                {cases.map((c) => <option key={c.case} value={c.case}>Case from CERT user {c.case} (peak risk {c.peak_risk.toFixed(0)})</option>)}
              </select>
              <div className="grid gap-2 sm:grid-cols-2">
                <button disabled={!!busy} onClick={() => run('baseline', 'b')} className={`${btn} border-cyan-400/30 hover:bg-cyan-400/10`}>
                  <div className="flex items-center gap-2 font-medium"><Play size={14} /> {busy === 'b' ? 'Running...' : '1. Build baseline'}</div>
                  <div className="mt-0.5 text-xs text-slate-400">Learn this person's normal weeks. Score stays low.</div>
                </button>
                <button disabled={!!busy} onClick={() => run('attack', 'a')} className={`${btn} border-rose-500/30 hover:bg-rose-500/10`}>
                  <div className="flex items-center gap-2 font-medium"><Play size={14} /> {busy === 'a' ? 'Running...' : '2. Replay next 3 attack days'}</div>
                  <div className="mt-0.5 text-xs text-slate-400">Press repeatedly and watch the risk climb.</div>
                </button>
              </div>
            </div>
          )}
          {msg && <p className="mt-3 text-sm text-cyan-300">{msg}</p>}
        </Card>
        <Card className="text-center">
          <div className="text-xs uppercase text-slate-500">Current risk score</div>
          {e.latest ? (
            <>
              <div className="mt-2 text-5xl font-semibold tabular-nums">{e.latest.score.toFixed(1)}</div>
              <div className="mt-2"><Badge level={e.latest.level} /></div>
              <div className="mt-2 text-xs text-slate-500">Replayed day {e.latest.day}</div>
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
                <XAxis dataKey="day" tickFormatter={fmt} stroke="#64748b" fontSize={12} minTickGap={30} />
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
