import { useEffect, useState } from 'react'
import { motion } from 'framer-motion'
import { Area, AreaChart, CartesianGrid, Cell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Activity, Bell, ShieldAlert, Users } from 'lucide-react'
import { api, API_BASE } from '@/lib/api'
import { Badge, Card, CountUp, Skeleton } from '@/components/ui'

const fmt = (d) => new Date(d).toLocaleDateString(undefined, { month: 'short', day: 'numeric' })
const tip = { background: '#0f172a', border: '1px solid rgba(255,255,255,.1)', borderRadius: 8 }
const RANGES = [30, 90, 365]

const Section = ({ i = 0, children, className }) => (
  <motion.div className={className} initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: i * 0.08 }}>
    {children}
  </motion.div>
)

export default function Overview() {
  const [days, setDays] = useState(90)
  const [data, setData] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    let live = true
    setData(null)
    setError('')
    api(`/api/overview?days=${days}`).then((d) => live && setData(d)).catch((e) => live && setError(e.message))
    return () => { live = false }
  }, [days])

  if (error) {
    return (
      <Card className="max-w-xl border-rose-500/30">
        <div className="font-medium text-rose-300">Could not load the dashboard</div>
        <p className="mt-1 text-sm text-slate-400">{error === 'Failed to fetch' ? `Cannot reach the API at ${API_BASE}. Is the backend running?` : error}</p>
      </Card>
    )
  }

  const k = data?.kpis
  const kpis = k && [
    { label: 'High-risk alerts', value: k.high_alerts, icon: ShieldAlert, tone: 'text-rose-300' },
    { label: 'Medium-risk alerts', value: k.medium_alerts, icon: Bell, tone: 'text-amber-300' },
    { label: 'Users with a high alert', value: k.users_with_high_alert, icon: Users, tone: 'text-cyan-300' },
    { label: 'Average risk score', value: k.average_risk_score, icon: Activity, tone: 'text-emerald-300', decimals: 2 },
  ]
  const mix = data && [
    { name: 'High', value: data.distribution.high, color: '#f43f5e' },
    { name: 'Medium', value: data.distribution.medium, color: '#fbbf24' },
  ]

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold">Overview</h1>
          <p className="text-sm text-slate-400">
            {data ? `${fmt(data.range.start)} to ${fmt(data.range.end)} · ${k.users_monitored.toLocaleString()} users · ${k.user_days_analyzed.toLocaleString()} user-days analysed` : 'Loading...'}
          </p>
        </div>
        <div className="flex gap-1 rounded-lg border border-white/10 p-1 text-sm">
          {RANGES.map((r) => (
            <button key={r} onClick={() => setDays(r)}
              className={`rounded-md px-3 py-1 transition ${days === r ? 'bg-cyan-400/15 text-cyan-300' : 'text-slate-400 hover:text-slate-200'}`}>
              {r} days
            </button>
          ))}
        </div>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {!data
          ? [0, 1, 2, 3].map((n) => <Skeleton key={n} className="h-28" />)
          : kpis.map(({ label, value, icon: Icon, tone, decimals }, n) => (
              <Section key={label} i={n}>
                <Card className="transition hover:border-cyan-400/40 hover:shadow-[0_0_24px_-6px_rgba(34,211,238,.35)]">
                  <div className="flex items-center justify-between text-sm text-slate-400">{label}<Icon size={18} className={tone} /></div>
                  <div className="mt-3 text-3xl font-semibold"><CountUp value={value} decimals={decimals} /></div>
                </Card>
              </Section>
            ))}
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <Section i={4} className="lg:col-span-2">
          <Card>
            <div className="mb-3 font-medium">Weekly alerts</div>
            {!data ? <Skeleton className="h-64" /> : (
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={data.trend}>
                    <CartesianGrid stroke="rgba(255,255,255,.06)" vertical={false} />
                    <XAxis dataKey="week" tickFormatter={fmt} stroke="#64748b" fontSize={12} />
                    <YAxis stroke="#64748b" fontSize={12} allowDecimals={false} />
                    <Tooltip contentStyle={tip} labelFormatter={fmt} />
                    <Area dataKey="high" name="High" stroke="#f43f5e" fill="#f43f5e" fillOpacity={0.25} />
                    <Area dataKey="medium" name="Medium" stroke="#fbbf24" fill="#fbbf24" fillOpacity={0.2} />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            )}
          </Card>
        </Section>
        <Section i={5}>
          <Card>
            <div className="mb-3 font-medium">Alert mix</div>
            {!data ? <Skeleton className="h-64" /> : (
              <>
                <div className="h-44">
                  <ResponsiveContainer width="100%" height="100%">
                    <PieChart>
                      <Pie data={mix} dataKey="value" innerRadius={50} outerRadius={75} paddingAngle={3} stroke="none">
                        {mix.map((m) => <Cell key={m.name} fill={m.color} />)}
                      </Pie>
                      <Tooltip contentStyle={tip} />
                    </PieChart>
                  </ResponsiveContainer>
                </div>
                <p className="mt-2 text-center text-xs text-slate-400">
                  {data.distribution.low.toLocaleString()} user-days were low risk (below the alert level)
                </p>
              </>
            )}
          </Card>
        </Section>
      </div>

      <div className="grid gap-4 lg:grid-cols-5">
        <Section i={6} className="lg:col-span-3">
          <Card>
            <div className="mb-3 font-medium">Highest-risk users</div>
            {!data ? <Skeleton className="h-64" /> : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead className="text-xs uppercase text-slate-500">
                    <tr><th className="pb-2">User</th><th className="pb-2">Peak risk</th><th className="pb-2">Alert days</th><th className="pb-2">Last alert</th><th className="pb-2">Level</th></tr>
                  </thead>
                  <tbody>
                    {data.top_users.map((u) => (
                      <tr key={u.user} className="border-t border-white/5">
                        <td className="py-2 font-medium">{u.user}</td>
                        <td className="py-2">
                          <div className="flex items-center gap-2">
                            <div className="h-1.5 w-20 rounded bg-white/10"><div className="h-full rounded bg-cyan-400" style={{ width: `${u.max_risk}%` }} /></div>
                            {u.max_risk.toFixed(1)}
                          </div>
                        </td>
                        <td className="py-2">{u.alert_days}</td>
                        <td className="py-2 text-slate-400">{fmt(u.last_alert)}</td>
                        <td className="py-2"><Badge level={u.risk_level} /></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>
        </Section>
        <Section i={7} className="lg:col-span-2">
          <Card>
            <div className="mb-3 font-medium">Recent high-risk alerts</div>
            {!data ? <Skeleton className="h-64" /> : (
              <ul className="space-y-2">
                {data.recent_alerts.map((a) => (
                  <li key={a.alert_id} className="flex items-center justify-between rounded-lg bg-white/[0.03] px-3 py-2 text-sm transition hover:bg-white/[0.07]">
                    <div><div className="font-medium">{a.user}</div><div className="text-xs text-slate-500">{fmt(a.day)}</div></div>
                    <div className="flex items-center gap-3"><span className="tabular-nums text-slate-300">{a.risk_score.toFixed(1)}</span><Badge level={a.severity} /></div>
                  </li>
                ))}
                {!data.recent_alerts.length && <li className="text-sm text-slate-500">No high-risk alerts in this period.</li>}
              </ul>
            )}
          </Card>
        </Section>
      </div>
    </div>
  )
}
