import { AlertCircle, CheckCircle2, Info, X } from 'lucide-react'
import { useApp } from '../hooks/useApp'
import { cx } from '../utils/format'

export function Toasts() {
  const { toasts, dismissToast } = useApp()
  return (
    <div className="pointer-events-none fixed bottom-4 right-4 z-[60] flex w-[360px] flex-col gap-2">
      {toasts.map((t) => {
        const Icon = t.kind === 'success' ? CheckCircle2 : t.kind === 'error' ? AlertCircle : Info
        return (
          <div key={t.id} className="pointer-events-auto flex animate-fade-in gap-3 rounded-xl border border-slate-200 bg-white p-3.5 shadow-raised">
            <Icon className={cx('mt-0.5 size-4 shrink-0', t.kind === 'success' ? 'text-strong-600' : t.kind === 'error' ? 'text-weak-600' : 'text-ink-600')} />
            <div className="min-w-0 flex-1">
              <div className="text-sm font-medium text-slate-900">{t.title}</div>
              {t.message && <div className="mt-0.5 text-[13px] leading-snug text-slate-600">{t.message}</div>}
              {t.action && (
                <button
                  className="mt-1.5 text-[13px] font-medium text-ink-700 hover:underline"
                  onClick={() => {
                    t.action!.onClick()
                    dismissToast(t.id)
                  }}
                >
                  {t.action.label} →
                </button>
              )}
            </div>
            <button onClick={() => dismissToast(t.id)} className="text-slate-400 hover:text-slate-600" aria-label="Dismiss">
              <X className="size-4" />
            </button>
          </div>
        )
      })}
    </div>
  )
}
