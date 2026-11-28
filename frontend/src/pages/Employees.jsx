import { useEffect, useState } from 'react'
import { useForm } from 'react-hook-form'
import { useNavigate } from 'react-router-dom'
import { UserPlus } from 'lucide-react'
import { api } from '@/lib/api'
import { Badge, Card, Skeleton } from '@/components/ui'

const inp = 'w-full rounded-lg border border-white/10 bg-white/5 px-3 py-2 text-sm outline-none focus:border-cyan-400/60'

export default function Employees() {
  const navigate = useNavigate()
  const [items, setItems] = useState(null)
  const [error, setError] = useState('')
  const { register, handleSubmit, formState: { isSubmitting } } = useForm({ defaultValues: { department: 'Engineering' } })

  useEffect(() => { api('/api/employees').then((d) => setItems(d.items)).catch((e) => setError(e.message)) }, [])

  async function onSubmit(v) {
    setError('')
    try {
      await api('/api/employees', { method: 'POST', body: v })
      navigate(`/employees/${v.employee_id}`)
    } catch (e) {
      setError(e.message === 'Unprocessable Entity' ? 'ID must be 3-20 letters or numbers; name needs at least 2 characters.' : e.message)
    }
  }

  return (
    <div className="mx-auto max-w-5xl space-y-5">
      <div>
        <h1 className="text-2xl font-semibold">Employees</h1>
        <p className="text-sm text-slate-400">Register a new employee, then watch the system learn their normal behavior and react to suspicious activity.</p>
      </div>
      <Card>
        <form onSubmit={handleSubmit(onSubmit)} className="grid gap-3 sm:grid-cols-4">
          <input className={inp} placeholder="Employee ID (e.g. EMP001)" {...register('employee_id', { required: true })} />
          <input className={inp} placeholder="Full name" {...register('full_name', { required: true })} />
          <input className={inp} placeholder="Department" {...register('department')} />
          <button disabled={isSubmitting} className="flex items-center justify-center gap-2 rounded-lg bg-cyan-500 px-4 py-2 text-sm font-semibold text-slate-950 hover:bg-cyan-400 disabled:opacity-60">
            <UserPlus size={16} /> Add employee
          </button>
        </form>
        {error && <p className="mt-3 text-sm text-rose-300">{error}</p>}
      </Card>
      <Card className="overflow-x-auto">
        {!items ? <Skeleton className="h-32" /> : (
          <table className="w-full text-left text-sm">
            <thead className="text-xs uppercase text-slate-500"><tr><th className="pb-2">ID</th><th className="pb-2">Name</th><th className="pb-2">Department</th><th className="pb-2">Current risk</th></tr></thead>
            <tbody>
              {items.map((e) => (
                <tr key={e.employee_id} onClick={() => navigate(`/employees/${e.employee_id}`)} className="cursor-pointer border-t border-white/5 hover:bg-white/[0.05]">
                  <td className="py-2.5 font-medium">{e.employee_id}</td><td>{e.full_name}</td><td className="text-slate-400">{e.department}</td>
                  <td>{e.latest ? <span className="flex items-center gap-2"><span className="tabular-nums">{e.latest.score.toFixed(1)}</span><Badge level={e.latest.level} /></span> : <span className="text-slate-500">no activity yet</span>}</td>
                </tr>
              ))}
              {!items.length && <tr><td colSpan={4} className="py-6 text-center text-slate-500">No employees yet. Add one above.</td></tr>}
            </tbody>
          </table>
        )}
      </Card>
    </div>
  )
}
