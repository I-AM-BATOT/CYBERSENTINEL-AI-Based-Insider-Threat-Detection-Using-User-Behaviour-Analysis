import { NavLink, Outlet } from 'react-router-dom'
import { Activity, Bell, LayoutDashboard, LogOut, ShieldAlert, TrendingUp, UserPlus, Users } from 'lucide-react'
import { useAuth } from '@/auth'
import { cn } from '@/lib/utils'

const NAV = [
  { to: '/', label: 'Live Monitor', icon: Activity },
  { to: '/overview', label: 'Overview', icon: LayoutDashboard },
  { to: '/alerts', label: 'Alerts', icon: Bell },
  { to: '/users', label: 'Users', icon: Users },
  { to: '/employees', label: 'Employees', icon: UserPlus },
  { to: '/analytics', label: 'Analytics', icon: TrendingUp },
]

export default function Layout() {
  const { user, logout } = useAuth()
  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 md:flex">
      <aside className="hidden w-60 shrink-0 flex-col border-r border-white/10 bg-slate-900/60 p-4 md:flex">
        <div className="mb-8 flex items-center gap-2 px-2 text-lg font-semibold">
          <ShieldAlert className="text-cyan-400" /> CyberSentinel
        </div>
        <nav className="space-y-1">
          {NAV.map(({ to, label, icon: Icon, soon }) =>
            soon ? (
              <div key={label} className="flex items-center gap-3 rounded-lg px-3 py-2 text-sm text-slate-500">
                <Icon size={18} /> {label}
                <span className="ml-auto rounded bg-white/5 px-1.5 text-[10px] uppercase">soon</span>
              </div>
            ) : (
              <NavLink key={label} to={to} end={to === '/'}
                className={({ isActive }) => cn('flex items-center gap-3 rounded-lg px-3 py-2 text-sm transition',
                  isActive ? 'bg-cyan-400/10 text-cyan-300' : 'text-slate-300 hover:bg-white/5')}>
                <Icon size={18} /> {label}
              </NavLink>
            ),
          )}
        </nav>
      </aside>
      <div className="min-w-0 flex-1">
        <header className="flex items-center justify-between border-b border-white/10 px-4 py-3 md:px-8">
          <div className="flex items-center gap-2 font-semibold md:hidden">
            <ShieldAlert className="text-cyan-400" size={20} /> CyberSentinel
          </div>
          <div className="hidden text-sm text-slate-400 md:block">Insider Threat Detection</div>
          <div className="flex items-center gap-4 text-sm">
            <span className="text-slate-300">{user?.full_name} <span className="text-slate-500">({user?.role})</span></span>
            <button onClick={logout} className="flex items-center gap-1 text-slate-400 transition hover:text-rose-300">
              <LogOut size={16} /> Sign out
            </button>
          </div>
        </header>
        <nav className="flex gap-1 overflow-x-auto border-b border-white/10 px-3 py-2 md:hidden">
          {NAV.map(({ to, label }) => (
            <NavLink key={label} to={to} end={to === '/'}
              className={({ isActive }) => cn('whitespace-nowrap rounded-md px-3 py-1.5 text-sm', isActive ? 'bg-cyan-400/10 text-cyan-300' : 'text-slate-400')}>
              {label}
            </NavLink>
          ))}
        </nav>
        <main className="p-4 md:p-8"><Outlet /></main>
      </div>
    </div>
  )
}
