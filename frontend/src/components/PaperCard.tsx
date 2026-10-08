import { AlertTriangle, BookOpenText, Check, FileText, Loader2, MessagesSquare, Trash2 } from 'lucide-react'
import { useState } from 'react'
import { useApp, type ClientUpload } from '../hooks/useApp'
import type { PaperDocument } from '../types/api'
import { cx, formatBytes, formatDate, PIPELINE_STAGES } from '../utils/format'
import { Button, Card } from './ui'

export function PaperCard({ doc }: { doc: PaperDocument }) {
  const { navigate, deleteDocument, setAskScope } = useApp()
  const [confirming, setConfirming] = useState(false)

  if (doc.status === 'processing') return <ProcessingCard doc={doc} />

  const failed = doc.status === 'error'
  return (
    <Card className={cx('group flex flex-col p-4 transition-shadow hover:shadow-raised', failed && 'border-weak-100')}>
      <div className="flex items-start gap-3">
        <div className={cx('flex size-10 shrink-0 items-center justify-center rounded-lg', failed ? 'bg-weak-50 text-weak-600' : 'bg-ink-50 text-ink-700')}>
          {failed ? <AlertTriangle className="size-5" /> : <FileText className="size-5" />}
        </div>
        <div className="min-w-0 flex-1">
          <h3 className="line-clamp-2 font-serif text-[15.5px] font-semibold leading-snug text-ink-950" title={doc.title}>
            {doc.title}
          </h3>
          <div className="mt-0.5 truncate text-xs text-slate-500" title={doc.filename}>
            {doc.filename}
          </div>
        </div>
      </div>

      {doc.is_demo && (
        <div className="mt-3 rounded-md bg-amber-50 px-2 py-1 text-[11px] font-semibold uppercase tracking-wide text-amber-800 ring-1 ring-inset ring-amber-200">
          Demo dataset — synthetic, not real research
        </div>
      )}

      {failed ? (
        <p className="mt-3 rounded-lg bg-weak-50 p-2.5 text-[12.5px] leading-snug text-weak-700">{doc.error}</p>
      ) : (
        <div className="mt-3 grid grid-cols-3 gap-2 text-center">
          <Stat value={doc.page_count} label="pages" />
          <Stat value={doc.chunk_count} label="passages" />
          <Stat value={`${Math.round(doc.word_count / 100) / 10}k`} label="words" />
        </div>
      )}

      <div className="mt-3 flex items-center justify-between text-[11.5px] text-slate-500">
        <span className="flex items-center gap-1.5">
          <span className={cx('size-1.5 rounded-full', failed ? 'bg-weak-600' : 'bg-strong-600')} />
          {failed ? 'Failed' : 'Indexed'}
        </span>
        <span>
          Added {formatDate(doc.created_at)} · {formatBytes(doc.file_size)}
        </span>
      </div>

      <div className="mt-3 flex items-center gap-1.5 border-t border-slate-100 pt-3">
        {!failed && (
          <>
            <Button size="sm" icon={<BookOpenText className="size-3.5" />} onClick={() => navigate({ page: 'overview', docId: doc.id })}>
              Open
            </Button>
            <Button
              size="sm"
              variant="primary"
              icon={<MessagesSquare className="size-3.5" />}
              onClick={() => {
                setAskScope([doc.id])
                navigate({ page: 'ask' })
              }}
            >
              Ask
            </Button>
          </>
        )}
        <div className="ml-auto">
          {confirming ? (
            <span className="flex items-center gap-1">
              <Button size="sm" variant="danger" onClick={() => deleteDocument(doc)}>
                Confirm delete
              </Button>
              <Button size="sm" variant="ghost" onClick={() => setConfirming(false)}>
                Cancel
              </Button>
            </span>
          ) : (
            <Button size="sm" variant="ghost" icon={<Trash2 className="size-3.5" />} onClick={() => setConfirming(true)} aria-label="Delete paper" />
          )}
        </div>
      </div>
    </Card>
  )
}

function Stat({ value, label }: { value: number | string; label: string }) {
  return (
    <div className="rounded-lg bg-slate-50 py-1.5">
      <div className="font-mono text-[15px] font-semibold text-slate-900">{value}</div>
      <div className="text-[10.5px] uppercase tracking-wide text-slate-500">{label}</div>
    </div>
  )
}

/** Real processing state, driven by the stage the backend reports. */
export function ProcessingCard({ doc, upload }: { doc?: PaperDocument; upload?: ClientUpload }) {
  const stageIndex = upload ? 0 : PIPELINE_STAGES.findIndex((s) => s.key === doc!.stage)
  const name = doc?.filename ?? upload!.filename
  return (
    <Card className="flex flex-col border-ink-100 p-4 ring-1 ring-ink-100">
      <div className="flex items-start gap-3">
        <div className="flex size-10 shrink-0 items-center justify-center rounded-lg bg-ink-800 text-white">
          <Loader2 className="size-5 animate-spin" />
        </div>
        <div className="min-w-0">
          <div className="text-[13px] font-semibold text-ink-950">Indexing paper…</div>
          <div className="truncate text-xs text-slate-500" title={name}>
            {name}
          </div>
        </div>
      </div>
      <ol className="mt-3.5 space-y-1.5">
        {PIPELINE_STAGES.map((s, i) => {
          const done = i < stageIndex
          const active = i === stageIndex
          let detail = ''
          if (active && upload) detail = `${Math.round(upload.fraction * 100)}%`
          else if (active && doc?.progress?.total) detail = `${doc.progress.done ?? 0}/${doc.progress.total}`
          return (
            <li key={s.key} className={cx('flex items-center gap-2 text-[12.5px]', done ? 'text-slate-600' : active ? 'font-medium text-ink-800' : 'text-slate-400')}>
              <span className="flex size-4 items-center justify-center">
                {done ? <Check className="size-3.5 text-strong-600" /> : active ? <span className="size-2 animate-pulse rounded-full bg-ink-600" /> : <span className="size-1.5 rounded-full border border-slate-300" />}
              </span>
              {s.label}
              {detail && <span className="ml-auto font-mono text-[11px] text-slate-500">{detail}</span>}
            </li>
          )
        })}
      </ol>
    </Card>
  )
}
