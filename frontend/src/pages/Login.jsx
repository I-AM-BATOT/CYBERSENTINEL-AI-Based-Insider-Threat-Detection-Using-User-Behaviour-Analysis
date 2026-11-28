import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { Navigate, useNavigate } from 'react-router-dom'
import { motion } from 'framer-motion'
import { Lock, ShieldAlert } from 'lucide-react'
import { useAuth } from '@/auth'

export default function Login() {
  const { user, login } = useAuth()
  const navigate = useNavigate()
  const [error, setError] = useState('')
  const { register, handleSubmit, formState: { isSubmitting } } = useForm()

  if (user) return <Navigate to="/" replace />

  async function onSubmit({ username, password }) {
    setError('')
    try {
      await login(username, password)
      navigate('/', { replace: true })
    } catch (e) {
      setError(e.message === 'Failed to fetch' ? 'Cannot reach the API. Is the backend running?' : e.message)
    }
  }

  const field = 'w-full rounded-lg border border-white/10 bg-white/5 px-3 py-2.5 text-sm outline-none transition focus:border-cyan-400/60'
  return (
    <div className="grid min-h-screen bg-slate-950 text-slate-100 lg:grid-cols-2">
      <div className="relative hidden flex-col justify-between overflow-hidden bg-gradient-to-br from-slate-900 to-cyan-950 p-12 lg:flex">
        <div className="flex items-center gap-2 text-xl font-semibold"><ShieldAlert className="text-cyan-400" /> CyberSentinel</div>
        <div>
          <h1 className="text-4xl font-bold leading-tight">Spot insider threats<br />before they become incidents.</h1>
          <p className="mt-4 max-w-md text-slate-300">AI-based User Behavior Analytics that scores every employee's activity and raises alerts in real time.</p>
        </div>
        <div className="text-xs text-slate-400">Final Year Project, Department of Software Engineering, The University of Lahore</div>
      </div>
      <div className="flex items-center justify-center p-6">
        <motion.form onSubmit={handleSubmit(onSubmit)} initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }}
          className="w-full max-w-sm space-y-5">
          <div>
            <h2 className="text-2xl font-semibold">Sign in</h2>
            <p className="mt-1 text-sm text-slate-400">Security analyst console</p>
          </div>
          <div className="space-y-1.5">
            <label className="text-sm text-slate-300">Username</label>
            <input className={field} autoComplete="username" {...register('username', { required: true })} />
          </div>
          <div className="space-y-1.5">
            <label className="text-sm text-slate-300">Password</label>
            <input type="password" className={field} autoComplete="current-password" {...register('password', { required: true })} />
          </div>
          {error && <div className="rounded-lg bg-rose-500/10 px-3 py-2 text-sm text-rose-300 ring-1 ring-rose-500/30">{error}</div>}
          <button disabled={isSubmitting}
            className="flex w-full items-center justify-center gap-2 rounded-lg bg-cyan-500 py-2.5 text-sm font-semibold text-slate-950 transition hover:bg-cyan-400 disabled:opacity-60">
            <Lock size={16} /> {isSubmitting ? 'Signing in...' : 'Sign in'}
          </button>
          <p className="text-center text-xs text-slate-500">Demo accounts: admin / admin123, analyst / analyst123</p>
        </motion.form>
      </div>
    </div>
  )
}
