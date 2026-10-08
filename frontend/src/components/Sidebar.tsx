import { BookOpenText, FileText, FlaskConical, GitCompareArrows, LibraryBig, Loader2, MessagesSquare, NotebookPen } from 'lucide-react'
import { useApp, type Route } from '../hooks/useApp'
import { cx } from '../utils/format'
import { StatusDot } from './ui'

const NAV: { page: Route['page']; label: string; icon: typeof LibraryBig }[] = [
  { page: 'library', label: 'Library', icon: LibraryBig },
  { page: 'overview', label: 'Overview', icon: BookOpenText },
  { page: 'ask', label: 'Ask Papers', icon: MessagesSquare },
  { page: 'compare', label: 'Compare', icon: GitCompareArrows },
  { page: 'notebook', label: 'Research Notebook', icon: NotebookPen },
  { page: 'evaluation', label: 'Evaluation', icon: FlaskConical },
]

export function Logo({ light }: { light?: boolean }) {
  return (
    <div className="flex items-center gap-2.5">
      <svg viewBox="0 0 32 32" className="size-8 shrink-0" aria-hidden>
        <rect width="32" height="32" rx="8" fill={light ? '#ffffff' : '#16205b'} fillOpacity={light ? 0.1 : 1} />
        <path d="M9 8h9.5a5.5 5.5 0 0 1 0 11H13v5H9z" fill="none" stroke="#fff" strokeWidth="2.4" strokeLinejoin="round" />
        <circle cx="22.5" cy="23.5" r="2.5" fill="#f2b84b" />
      </svg>
      <div className="leading-tight">
        <div className="font-serif text-[17px] font-semibold tracking-tight text-white">ResearchPilot</div>
        <div className="text-[10px] font-medium uppercase tracking-[0.16em] text-ink-100/60">Evidence-first AI</div>
      </div>
    </div>
  )
}

export function Sidebar() {
  const { route, navigate, documents } = useApp()
  const activeDoc = route.page === 'overview' ? route.docId : undefined

  return (
    <aside className="flex h-full w-[248px] shrink-0 flex-col bg-ink-900 text-ink-100">
      <div className="px-5 pb-5 pt-5">
        <button onClick={() => navigate({ page: 'library' })} className="text-left">
          <Logo light />
        </button>
      </div>

      <nav className="space-y-0.5 px-3">
        {NAV.map(({ page, label, icon: Icon }) => {
          const active = route.page === page
          return (
            <button
              key={page}
              onClick={() => navigate(page === 'overview' ? { page, docId: activeDoc ?? documents.find((d) => d.status === 'ready')?.id } : ({ page } as Route))}
              className={cx(
                'flex w-full items-center gap-3 rounded-lg px-3 py-2 text-[13.5px] font-medium transition-colors',
                active ? 'bg-white/10 text-white' : 'text-ink-100/70 hover:bg-white/5 hover:text-white',
              )}
            >
              <Icon className={cx('size-[17px]', active ? 'text-amber-300' : 'text-ink-100/50')} />
              {label}
            </button>
          )
        })}
      </nav>

      <div className="mt-6 flex min-h-0 flex-1 flex-col px-3">
        <div className="mb-2 flex items-center justify-between px-3">
          <span className="text-[10.5px] font-semibold uppercase tracking-[0.14em] text-ink-100/45">Paper library</span>
          <span className="font-mono text-[10.5px] text-ink-100/45">{documents.length}</span>
        </div>
        <div className="min-h-0 flex-1 space-y-0.5 overflow-y-auto pb-2">
          {documents.length === 0 && <div className="px-3 py-2 text-xs text-ink-100/40">No papers yet</div>}
          {documents.map((d) => (
            <button
              key={d.id}
              onClick={() => d.status === 'ready' && navigate({ page: 'overview', docId: d.id })}
              className={cx(
                'group flex w-full items-start gap-2.5 rounded-lg px-3 py-2 text-left transition-colors',
                activeDoc === d.id ? 'bg-white/10' : 'hover:bg-white/5',
              )}
              title={d.title}
            >
              {d.status === 'processing' ? (
                <Loader2 className="mt-0.5 size-3.5 shrink-0 animate-spin text-amber-300" />
              ) : (
                <FileText className={cx('mt-0.5 size-3.5 shrink-0', d.status === 'error' ? 'text-red-300' : 'text-ink-100/50')} />
              )}
              <span className={cx('line-clamp-2 text-[12.5px] leading-snug', activeDoc === d.id ? 'text-white' : 'text-ink-100/75 group-hover:text-white')}>{d.title}</span>
            </button>
          ))}
        </div>
      </div>

      <SystemStatus />
    </aside>
  )
}

function SystemStatus() {
  const { health, backendDown, documents } = useApp()
  const model = health?.embedding_model
  const llm = health?.llm
  const rows: { label: string; value: string; tone: 'green' | 'amber' | 'red' | 'slate' | 'blue'; pulse?: boolean; title?: string }[] = backendDown
    ? [{ label: 'Backend', value: 'Unavailable', tone: 'red', pulse: true }]
    : [
        { label: 'Backend', value: health ? 'Connected' : 'Connecting…', tone: health ? 'green' : 'slate' },
        {
          label: 'NLP model',
          value: model?.status === 'loaded' ? 'Loaded' : model?.status === 'error' ? 'Error' : 'Loading…',
          tone: model?.status === 'loaded' ? 'green' : model?.status === 'error' ? 'red' : 'amber',
          pulse: model?.status === 'loading' || model?.status === 'not_loaded',
          title: model ? `${model.name}${model.dimension ? ` · ${model.dimension}-d` : ''}` : undefined,
        },
        {
          label: 'Documents',
          value: `${health?.documents.indexed ?? documents.filter((d) => d.status === 'ready').length} indexed`,
          tone: (health?.documents.indexed ?? 0) > 0 ? 'green' : 'slate',
          title: health ? `${health.vector_index.passages} passages · ${health.vector_index.backend}` : undefined,
        },
        {
          label: 'LLM',
          value: !llm ? '—' : llm.state === 'fallback' ? 'Fallback' : llm.state === 'error' ? 'Error' : llm.state === 'connected' ? 'Connected' : 'Configured',
          tone: !llm ? 'slate' : llm.state === 'fallback' ? 'amber' : llm.state === 'error' ? 'red' : 'green',
          title: llm?.state === 'fallback' ? 'No API key configured — retrieval & extractive answers only' : (llm?.last_error ?? llm?.model ?? undefined),
        },
      ]
  return (
    <div className="m-3 rounded-xl border border-white/10 bg-white/[0.04] p-3">
      <div className="mb-2 text-[10.5px] font-semibold uppercase tracking-[0.14em] text-ink-100/45">System status</div>
      <div className="space-y-1.5">
        {rows.map((r) => (
          <div key={r.label} className="flex items-center justify-between text-[12px]" title={r.title}>
            <span className="text-ink-100/60">{r.label}</span>
            <span className="flex items-center gap-1.5 font-medium text-ink-100/90">
              <StatusDot tone={r.tone} pulse={r.pulse} />
              {r.value}
            </span>
          </div>
        ))}
      </div>
    </div>
  )
}
