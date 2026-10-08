import { AlertTriangle, CheckCircle2, CircleHelp, Loader2 } from 'lucide-react'
import type { ButtonHTMLAttributes, ReactNode } from 'react'
import type { EvidenceStatus } from '../types/api'
import { cx, formatScore, STATUS_LABEL } from '../utils/format'

type Variant = 'primary' | 'secondary' | 'ghost' | 'danger'

export function Button({
  variant = 'secondary',
  size = 'md',
  icon,
  loading,
  className,
  children,
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant; size?: 'sm' | 'md' | 'lg'; icon?: ReactNode; loading?: boolean }) {
  const styles: Record<Variant, string> = {
    primary: 'bg-ink-800 text-white hover:bg-ink-700 shadow-sm disabled:bg-ink-800/50',
    secondary: 'bg-white text-slate-700 border border-slate-200 hover:border-slate-300 hover:bg-slate-50 shadow-card disabled:text-slate-400',
    ghost: 'text-slate-600 hover:bg-slate-100 hover:text-slate-900 disabled:text-slate-300',
    danger: 'text-weak-700 hover:bg-weak-50 disabled:text-slate-300',
  }
  const sizes = { sm: 'h-7 px-2.5 text-xs gap-1.5', md: 'h-9 px-3.5 text-sm gap-2', lg: 'h-11 px-5 text-[15px] gap-2' }
  return (
    <button
      className={cx(
        'inline-flex shrink-0 items-center justify-center rounded-lg font-medium transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ink-500 disabled:cursor-not-allowed',
        styles[variant],
        sizes[size],
        className,
      )}
      disabled={loading || props.disabled}
      {...props}
    >
      {loading ? <Loader2 className="size-4 animate-spin" /> : icon}
      {children}
    </button>
  )
}

const STATUS_STYLE: Record<EvidenceStatus, { chip: string; dot: string; icon: typeof CheckCircle2 }> = {
  strong: { chip: 'bg-strong-50 text-strong-700 ring-strong-600/20', dot: 'bg-strong-600', icon: CheckCircle2 },
  possible: { chip: 'bg-possible-50 text-possible-700 ring-possible-600/25', dot: 'bg-possible-600', icon: CircleHelp },
  insufficient: { chip: 'bg-weak-50 text-weak-700 ring-weak-600/20', dot: 'bg-weak-600', icon: AlertTriangle },
}

export function EvidenceBadge({ status, compact, label }: { status: EvidenceStatus; compact?: boolean; label?: string }) {
  const s = STATUS_STYLE[status]
  const Icon = s.icon
  return (
    <span className={cx('inline-flex items-center gap-1.5 rounded-full font-medium ring-1 ring-inset', s.chip, compact ? 'px-2 py-0.5 text-[11px]' : 'px-2.5 py-1 text-xs')}>
      <Icon className={compact ? 'size-3' : 'size-3.5'} />
      {label ?? (compact ? STATUS_LABEL[status].split(' —')[0] : STATUS_LABEL[status])}
    </span>
  )
}

export function StatusDot({ tone, pulse }: { tone: 'green' | 'amber' | 'red' | 'slate' | 'blue'; pulse?: boolean }) {
  const colors = { green: 'bg-emerald-500', amber: 'bg-amber-500', red: 'bg-red-500', slate: 'bg-slate-400', blue: 'bg-sky-500' }
  return (
    <span className="relative inline-flex size-2">
      {pulse && <span className={cx('absolute inset-0 animate-ping rounded-full opacity-60', colors[tone])} />}
      <span className={cx('relative inline-flex size-2 rounded-full', colors[tone])} />
    </span>
  )
}

/** Horizontal bar for a retrieval relevance score, with threshold ticks. */
export function RelevanceBar({ score, thresholds, neutral }: { score: number; thresholds?: { strong: number; possible: number }; neutral?: boolean }) {
  const t = thresholds ?? { strong: 0.6, possible: 0.42 }
  const tone = neutral ? 'bg-slate-400' : score >= t.strong ? 'bg-strong-600' : score >= t.possible ? 'bg-possible-600' : 'bg-weak-600'
  return (
    <div className="relative h-1.5 w-full overflow-hidden rounded-full bg-slate-100">
      <div className={cx('h-full rounded-full transition-all', tone)} style={{ width: `${Math.max(3, Math.min(100, score * 100))}%` }} />
      <span className="absolute top-0 h-full w-px bg-slate-400/60" style={{ left: `${t.possible * 100}%` }} />
      <span className="absolute top-0 h-full w-px bg-slate-400/60" style={{ left: `${t.strong * 100}%` }} />
    </div>
  )
}

export function Score({ value, label = 'Retrieval relevance' }: { value: number; label?: string }) {
  return (
    <span className="inline-flex items-baseline gap-1.5 text-xs text-slate-500" title="Heuristic retrieval score, not a probability of truth">
      {label}
      <span className="font-mono text-[13px] font-semibold text-slate-800">{formatScore(value)}</span>
    </span>
  )
}

export function Card({ className, children }: { className?: string; children: ReactNode }) {
  return <div className={cx('rounded-xl border border-slate-200/80 bg-white shadow-card', className)}>{children}</div>
}

export function Eyebrow({ children, className }: { children: ReactNode; className?: string }) {
  return <div className={cx('text-[11px] font-semibold uppercase tracking-[0.08em] text-slate-500', className)}>{children}</div>
}

export function PageHeader({ eyebrow, title, description, actions }: { eyebrow?: string; title: string; description?: ReactNode; actions?: ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div className="min-w-0">
        {eyebrow && <Eyebrow className="mb-1.5">{eyebrow}</Eyebrow>}
        <h1 className="font-serif text-[28px] font-semibold leading-tight tracking-tight text-ink-950">{title}</h1>
        {description && <p className="mt-1.5 max-w-2xl text-sm text-slate-600">{description}</p>}
      </div>
      {actions && <div className="flex items-center gap-2">{actions}</div>}
    </div>
  )
}

export function EmptyState({ icon, title, children, action }: { icon: ReactNode; title: string; children?: ReactNode; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-slate-300 bg-white/60 px-6 py-12 text-center">
      <div className="mb-3 flex size-11 items-center justify-center rounded-full bg-ink-50 text-ink-600">{icon}</div>
      <div className="font-medium text-slate-900">{title}</div>
      {children && <div className="mt-1 max-w-md text-sm text-slate-500">{children}</div>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  )
}

export function Skeleton({ className }: { className?: string }) {
  return <div className={cx('skeleton', className)} />
}

export function PageChip({ page, onClick }: { page: number; onClick?: () => void }) {
  const cls = 'inline-flex items-center rounded-md bg-ink-50 px-1.5 py-0.5 font-mono text-[11px] font-semibold text-ink-700 ring-1 ring-inset ring-ink-100'
  return onClick ? (
    <button onClick={onClick} className={cx(cls, 'hover:bg-ink-100')} title="View source page">
      p.{page}
    </button>
  ) : (
    <span className={cls}>p.{page}</span>
  )
}
