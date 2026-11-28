import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api } from '@/lib/api'
import { Badge, Card, Pager, Skeleton } from '@/components/ui'

const sel = 'rounded-lg border border-white/10 bg-slate-900 px-3 py-2 text-sm outline-none focus:border-cyan-400/60'

export default function Users() {
  const navigate = useNavigate()
  const [q, setQ] = useState('')
  const [level, setLevel] = useState('')
  const [sort, setSort] = useState('max_risk')
  const [page, setPage] = useState(1)
  const [data, setData] = useState(null)

  useEffect(() => {
    let live = true
    const t = setTimeout(() => {
      setData(null)
      const p = new URLSearchParams({ sort, page, page_size: 15 })
      if (q) p.set('search', q)
      if (level) p.set('level', level)
      api(`/api/users?${p}`).then((d) => live && setData(d)).catch(() => live && setData({ items: [], total: 0 }))
    }, 300)
    return () => { live = false; clearTimeout(t) }
  }, [q, level, sort, page])

  return (
    <div className="mx-auto max-w-7xl space-y-5">
      <div>
        <h1 className="text-2xl font-semibold">Users</h1>
        <p className="text-sm text-slate-400">Every monitored employee, ranked by risk. Click a row for the full profile.</p>
      </div>
      <div className="flex flex-wrap gap-3">
        <input className={sel} placeholder="Search user..." value={q} onChange={(e) => { setQ(e.target.value); setPage(1) }} />
        <select className={sel} value={level} onChange={(e) => { setLevel(e.target.value); setPage(1) }}>
          <option value="">All levels</option><option value="high">High</option><option value="medium">Medium</option><option value="low">Low</option>
        </select>
        <select className={sel} value={sort} onChange={(e) => { setSort(e.target.value); setPage(1) }}>
          <option value="max_risk">Sort: peak risk</option><option value="high_days">Sort: high-risk days</option>
          <option value="mean_risk">Sort: average risk</option><option value="last_day">Sort: last active</option>
        </select>
      </div>
      <Card className="overflow-x-auto">
        {!data ? <Skeleton className="h-72" /> : (
          <table className="w-full text-left text-sm">
            <thead className="text-xs uppercase text-slate-500">
              <tr><th className="pb-2">User</th><th className="pb-2">Level</th><th className="pb-2">Peak risk</th><th className="pb-2">Avg risk</th><th className="pb-2">High days</th><th className="pb-2">Medium days</th><th className="pb-2">Last active</th></tr>
            </thead>
            <tbody>
              {data.items.map((u) => (
                <tr key={u.user} onClick={() => navigate(`/users/${u.user}`)} className="cursor-pointer border-t border-white/5 transition hover:bg-white/[0.05]">
                  <td className="py-2.5 font-medium">{u.user}{u.ground_truth_insider && <span className="ml-2 rounded bg-cyan-400/10 px-1.5 text-[10px] uppercase text-cyan-300">known insider</span>}</td>
                  <td className="py-2.5"><Badge level={u.risk_level} /></td>
                  <td className="py-2.5 tabular-nums">{u.max_risk.toFixed(1)}</td>
                  <td className="py-2.5 tabular-nums text-slate-400">{u.mean_risk.toFixed(1)}</td>
                  <td className="py-2.5">{u.high_days}</td><td className="py-2.5">{u.medium_days}</td>
                  <td className="py-2.5 text-slate-400">{u.last_day}</td>
                </tr>
              ))}
              {!data.items.length && <tr><td colSpan={7} className="py-6 text-center text-slate-500">No users match.</td></tr>}
            </tbody>
          </table>
        )}
        {data && <Pager page={page} total={data.total} size={15} onPage={setPage} />}
      </Card>
    </div>
  )
}
