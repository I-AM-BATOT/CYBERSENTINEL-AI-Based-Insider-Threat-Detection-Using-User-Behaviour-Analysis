import { useEffect, useState } from 'react'
import { AnimatePresence, motion } from 'framer-motion'
import { Download, X } from 'lucide-react'
import { api, API_BASE, getToken } from '@/lib/api'
import { Badge, Card, Pager, Skeleton } from '@/components/ui'

const STATUSES = ['open', 'investigating', 'resolved', 'false_positive']
const sel = 'rounded-lg border border-white/10 bg-slate-900 px-3 py-2 text-sm outline-none focus:border-cyan-400/60'
const nice = (s) => s.replace('_', ' ')
const day = (d) => new Date(d).toLocaleDateString(undefined, { year: 'numeric', month: 'short', day: 'numeric' })

function Detail({ id, onClose, onChanged }) {
  const [d, setD] = useState(null)
  const [err, setErr] = useState('')
  const url = `/api/alerts/${encodeURIComponent(id)}`
  useEffect(() => {
    setD(null)
    api(url).then(setD).catch((e) => setErr(e.message))
  }, [url])
  async function setStatus(status) {
    await api(`${url}/status`, { method: 'PATCH', body: { status } })
    setD({ ...d, status })
    onChanged()
  }
  const max = d ? Math.max(0.01, ...d.explanation.map((e) => Math.abs(e.impact))) : 1
  return (
    <motion.aside initial={{ x: '100%' }} animate={{ x: 0 }} exit={{ x: '100%' }} transition={{ type: 'tween', duration: 0.25 }}
      className="fixed inset-y-0 right-0 z-30 w-full max-w-md overflow-y-auto border-l border-white/10 bg-slate-900 p-6 shadow-2xl">
      <button onClick={onClose} className="mb-4 text-slate-400 hover:text-white"><X size={20} /></button>
      {err && <div className="text-rose-300">{err}</div>}
      {!d && !err && <Skeleton className="h-40" />}
      {d && (
        <div className="space-y-5">
          <div>
            <div className="text-xl font-semibold">{d.user}</div>
            <div className="text-sm text-slate-400">{day(d.day)}{d.partial_day ? ' · running total (day not finished)' : ''}</div>
          </div>
          <div className="flex items-center gap-3">
            <span className="text-3xl font-semibold tabular-nums">{d.risk_score.toFixed(1)}</span><Badge level={d.severity} />
          </div>
          <div>
            <label className="text-xs uppercase text-slate-500">Status</label>
            <select className={`${sel} mt-1 w-full`} value={d.status} onChange={(e) => setStatus(e.target.value)}>
              {STATUSES.map((s) => <option key={s} value={s}>{nice(s)}</option>)}
            </select>
            {d.updated_by && <div className="mt-1 text-xs text-slate-500">Updated by {d.updated_by}</div>}
          </div>
          {d.trigger && <div className="text-sm text-slate-400">Latest event: {d.trigger}</div>}
          <div>
            <div className="mb-2 font-medium">Why was this flagged?</div>
            {!d.explanation.length && <p className="text-sm text-slate-500">No explanation available.</p>}
            <ul className="space-y-3">
              {d.explanation.map((e) => (
                <li key={e.feature} className="text-sm">
                  <div className="flex justify-between"><span>{e.label}</span>
                    <span className="text-slate-400">now {e.value}{e.user_average !== undefined && <> · usual {e.user_average}</>}</span></div>
                  <div className="mt-1 flex items-center gap-2">
                    <div className="h-1.5 flex-1 rounded bg-white/10">
                      <div className={`h-full rounded ${e.impact > 0 ? 'bg-rose-400' : 'bg-emerald-400'}`} style={{ width: `${(Math.abs(e.impact) / max) * 100}%` }} />
                    </div>
                    <span className="w-12 text-right text-xs tabular-nums text-slate-400">{e.impact > 0 ? '+' : ''}{e.impact}</span>
                  </div>
                </li>
              ))}
            </ul>
            {d.explanation_note && <p className="mt-3 text-xs text-slate-500">{d.explanation_note}</p>}
          </div>
        </div>
      )}
    </motion.aside>
  )
}

export default function Alerts() {
  const [f, setF] = useState({ severity: '', status: '', user: '' })
  const [q, setQ] = useState('')
  const [page, setPage] = useState(1)
  const [data, setData] = useState(null)
  const [open, setOpen] = useState(null)
  const [tick, setTick] = useState(0)

  useEffect(() => {
    const t = setTimeout(() => { setF((x) => ({ ...x, user: q })); setPage(1) }, 350)
    return () => clearTimeout(t)
  }, [q])

  const filters = () => {
    const p = new URLSearchParams()
    Object.entries(f).forEach(([k, v]) => v && p.set(k, v))
    return p
  }
  useEffect(() => {
    let live = true
    setData(null)
    const p = filters()
    p.set('page', page)
    p.set('page_size', 15)
    api(`/api/alerts?${p}`).then((d) => live && setData(d)).catch(() => live && setData({ items: [], total: 0, counts: {} }))
    return () => { live = false }
  }, [f, page, tick]) // eslint-disable-line react-hooks/exhaustive-deps

  async function exportCsv() {
    const r = await fetch(`${API_BASE}/api/alerts/export.csv?${filters()}`, { headers: { Authorization: `Bearer ${getToken()}` } })
    const a = document.createElement('a')
    a.href = URL.createObjectURL(await r.blob())
    a.download = 'cybersentinel_alerts.csv'
    a.click()
  }
  const change = (k) => (e) => { setF({ ...f, [k]: e.target.value }); setPage(1) }

  return (
    <div className="mx-auto max-w-7xl space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold">Alerts</h1>
          <p className="text-sm text-slate-400">{data ? `${data.counts.high ?? 0} high · ${data.counts.medium ?? 0} medium (matching filters)` : 'Loading...'}</p>
        </div>
        <button onClick={exportCsv} className="flex items-center gap-2 rounded-lg border border-white/10 px-3 py-2 text-sm hover:bg-white/5"><Download size={16} /> Export CSV</button>
      </div>
      <div className="flex flex-wrap gap-3">
        <input className={sel} placeholder="Search user..." value={q} onChange={(e) => setQ(e.target.value)} />
        <select className={sel} value={f.severity} onChange={change('severity')}>
          <option value="">All severities</option><option value="high">High</option><option value="medium">Medium</option>
        </select>
        <select className={sel} value={f.status} onChange={change('status')}>
          <option value="">All statuses</option>{STATUSES.map((s) => <option key={s} value={s}>{nice(s)}</option>)}
        </select>
      </div>
      <Card className="overflow-x-auto">
        {!data ? <Skeleton className="h-72" /> : (
          <table className="w-full text-left text-sm">
            <thead className="text-xs uppercase text-slate-500"><tr><th className="pb-2">Severity</th><th className="pb-2">User</th><th className="pb-2">Date</th><th className="pb-2">Risk</th><th className="pb-2">Status</th></tr></thead>
            <tbody>
              {data.items.map((a) => (
                <tr key={a.alert_id} onClick={() => setOpen(a.alert_id)} className="cursor-pointer border-t border-white/5 transition hover:bg-white/[0.05]">
                  <td className="py-2.5"><Badge level={a.severity} /></td>
                  <td className="py-2.5 font-medium">{a.user}</td>
                  <td className="py-2.5 text-slate-400">{day(a.day)}</td>
                  <td className="py-2.5 tabular-nums">{a.risk_score.toFixed(1)}</td>
                  <td className="py-2.5 capitalize text-slate-300">{nice(a.status)}</td>
                </tr>
              ))}
              {!data.items.length && <tr><td colSpan={5} className="py-6 text-center text-slate-500">No alerts match these filters.</td></tr>}
            </tbody>
          </table>
        )}
        {data && <Pager page={page} total={data.total} size={15} onPage={setPage} />}
      </Card>
      <AnimatePresence>{open && <Detail key={open} id={open} onClose={() => setOpen(null)} onChanged={() => setTick((t) => t + 1)} />}</AnimatePresence>
    </div>
  )
}
