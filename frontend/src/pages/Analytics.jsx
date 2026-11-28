import { useEffect, useState } from 'react'
import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api } from '@/lib/api'
import { Card, Skeleton } from '@/components/ui'

const tip = { background: '#0f172a', border: '1px solid rgba(255,255,255,.1)', borderRadius: 8 }

export default function Analytics() {
  const [m, setM] = useState(null)
  const [err, setErr] = useState('')
  useEffect(() => { api('/api/model/performance').then(setM).catch((e) => setErr(e.message)) }, [])
  if (err) return <Card className="max-w-md text-rose-300">{err}</Card>
  if (!m) return <Skeleton className="mx-auto h-96 max-w-6xl" />
  const d = m.dataset
  const facts = [['User-days', d.user_days.toLocaleString()], ['Malicious days', `${d.malicious_user_days.toLocaleString()} (${d.malicious_rate_percent}%)`], ['Users / insiders', `${d.users.toLocaleString()} / ${d.insiders}`], ['Model features', d.features]]
  const th = 'pb-2 pr-4'

  return (
    <div className="mx-auto max-w-6xl space-y-5">
      <div>
        <h1 className="text-2xl font-semibold">Model performance</h1>
        <p className="text-sm text-slate-400">{d.name} · {m.validation}</p>
      </div>
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        {facts.map(([l, v]) => <Card key={l}><div className="text-xs uppercase text-slate-500">{l}</div><div className="mt-1 text-xl font-semibold">{v}</div></Card>)}
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <div className="mb-3 font-medium">Model comparison (PR-AUC, higher is better)</div>
          <div className="h-60">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={m.models}>
                <CartesianGrid stroke="rgba(255,255,255,.06)" vertical={false} />
                <XAxis dataKey="name" stroke="#64748b" fontSize={12} /><YAxis stroke="#64748b" fontSize={12} domain={[0, 1]} />
                <Tooltip contentStyle={tip} />
                <Bar dataKey="pr_auc" name="PR-AUC" radius={[6, 6, 0, 0]}>{m.models.map((x) => <Cell key={x.name} fill={x.primary ? '#22d3ee' : '#475569'} />)}</Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
          <table className="mt-3 w-full text-left text-sm">
            <thead className="text-xs uppercase text-slate-500"><tr><th className={th}>Model</th><th className={th}>ROC-AUC</th><th className={th}>PR-AUC</th></tr></thead>
            <tbody>{m.models.map((x) => (
              <tr key={x.name} className="border-t border-white/5"><td className="py-2">{x.name}{x.primary && ' ★'}</td>
                <td>{x.roc_auc} ± {x.roc_auc_std}</td><td>{x.pr_auc} ± {x.pr_auc_std}</td></tr>
            ))}</tbody>
          </table>
        </Card>
        <Card>
          <div className="mb-3 font-medium">What drives the model (mean |SHAP|)</div>
          <div className="h-80">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={m.shap_top_features} layout="vertical" margin={{ left: 30 }}>
                <XAxis type="number" stroke="#64748b" fontSize={12} /><YAxis type="category" dataKey="feature" stroke="#64748b" fontSize={11} width={100} />
                <Tooltip contentStyle={tip} /><Bar dataKey="mean_abs_shap" fill="#22d3ee" radius={[0, 6, 6, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>
      </div>
      <Card className="overflow-x-auto">
        <div className="mb-3 font-medium">Alert cut-offs: catching insiders vs false alarms</div>
        <table className="w-full text-left text-sm">
          <thead className="text-xs uppercase text-slate-500"><tr><th className={th}>Cut-off</th><th className={th}>Insiders caught</th><th className={th}>Normal users flagged</th><th className={th}>False alerts / 1,000 days</th></tr></thead>
          <tbody>{m.thresholds.map((t) => (
            <tr key={t.threshold} className="border-t border-white/5">
              <td className="py-2">{t.threshold}</td><td>{t.insiders_caught}/{t.insiders_total}</td>
              <td>{t.normal_users_flagged}/{t.normal_users_total}</td><td>{t.false_alerts_per_1000_normal_days}</td>
            </tr>
          ))}</tbody>
        </table>
        <p className="mt-3 text-xs text-slate-500">{m.threshold_note}</p>
      </Card>
      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <div className="mb-3 font-medium">Why per-user baselines matter (XGBoost PR-AUC)</div>
          <ul className="space-y-3">{m.feature_ablation_xgboost_pr_auc.map((a) => (
            <li key={a.feature_set} className="text-sm"><div className="flex justify-between gap-3"><span>{a.feature_set}</span><span className="tabular-nums text-slate-400">{a.pr_auc}</span></div>
              <div className="mt-1 h-1.5 rounded bg-white/10"><div className="h-full rounded bg-cyan-400" style={{ width: `${a.pr_auc * 100}%` }} /></div></li>
          ))}</ul>
          <p className="mt-3 text-xs text-slate-500">{m.excluded_feature}</p>
        </Card>
        <Card>
          <div className="mb-3 font-medium">Limitations</div>
          <ul className="list-disc space-y-2 pl-5 text-sm text-slate-300">{m.limitations.map((l) => <li key={l}>{l}</li>)}</ul>
        </Card>
      </div>
    </div>
  )
}
