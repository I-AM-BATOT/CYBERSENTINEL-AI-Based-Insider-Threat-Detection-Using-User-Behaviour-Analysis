import { useEffect } from 'react'
import { animate, motion, useMotionValue, useTransform } from 'framer-motion'
import { cn } from '@/lib/utils'

export function Card({ className, children }) {
  return <div className={cn('rounded-xl border border-white/10 bg-white/[0.04] p-5', className)}>{children}</div>
}

const SEV = {
  high: 'bg-rose-500/15 text-rose-300 ring-rose-500/30',
  medium: 'bg-amber-400/15 text-amber-300 ring-amber-400/30',
  low: 'bg-emerald-400/15 text-emerald-300 ring-emerald-400/30',
}
export function Badge({ level }) {
  return (
    <span className={cn('rounded-full px-2.5 py-0.5 text-xs font-medium capitalize ring-1 ring-inset', SEV[level])}>
      {level}
    </span>
  )
}

export function Skeleton({ className }) {
  return <div className={cn('animate-pulse rounded-md bg-white/10', className)} />
}

export function CountUp({ value, decimals = 0 }) {
  const mv = useMotionValue(0)
  const text = useTransform(mv, (v) =>
    v.toLocaleString(undefined, { minimumFractionDigits: decimals, maximumFractionDigits: decimals }),
  )
  useEffect(() => {
    const controls = animate(mv, value, { duration: 1.1, ease: 'easeOut' })
    return () => controls.stop()
  }, [value, mv])
  return <motion.span>{text}</motion.span>
}

export function Pager({ page, total, size, onPage }) {
  const pages = Math.max(1, Math.ceil(total / size))
  const b = 'rounded-md border border-white/10 px-3 py-1 hover:bg-white/5 disabled:opacity-40'
  return (
    <div className="mt-4 flex items-center justify-between text-sm text-slate-400">
      <span>{total.toLocaleString()} results</span>
      <div className="flex items-center gap-2">
        <button className={b} disabled={page <= 1} onClick={() => onPage(page - 1)}>Prev</button>
        <span>{page} / {pages}</span>
        <button className={b} disabled={page >= pages} onClick={() => onPage(page + 1)}>Next</button>
      </div>
    </div>
  )
}
