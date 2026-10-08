import { ArrowRight, BookmarkCheck, FileSearch, FileText, FlaskConical, Layers, MessagesSquare, Microscope, ScanSearch, ShieldCheck, Sparkles, Upload } from 'lucide-react'
import { useRef, useState, type DragEvent } from 'react'
import { ProcessingCard, PaperCard } from '../components/PaperCard'
import { Button, Card, EmptyState, Eyebrow, Skeleton } from '../components/ui'
import { useApp } from '../hooks/useApp'
import { cx } from '../utils/format'

const FLOW = [
  { label: 'Paper', icon: FileText },
  { label: 'Understand', icon: Layers },
  { label: 'Ask', icon: MessagesSquare },
  { label: 'Retrieve', icon: ScanSearch },
  { label: 'Evidence', icon: FileSearch },
  { label: 'Answer', icon: Sparkles },
  { label: 'Save', icon: BookmarkCheck },
]

const FEATURES = [
  { title: 'Understand', icon: Microscope, text: 'Extract methodology, datasets, findings and limitations — each linked to the page it came from.' },
  { title: 'Ask', icon: MessagesSquare, text: 'Ask natural-language questions across your papers using semantic retrieval, not keyword search.' },
  { title: 'Verify', icon: ShieldCheck, text: 'Trace every answer back to supporting passages and page numbers, with explicit evidence status.' },
]

export function LibraryPage() {
  const { documents, documentsLoaded, uploads, uploadFiles, loadDemo, readyDocuments, navigate } = useApp()
  const input = useRef<HTMLInputElement>(null)
  const [dragging, setDragging] = useState(false)
  const [demoLoading, setDemoLoading] = useState(false)

  const onDrop = (e: DragEvent) => {
    e.preventDefault()
    setDragging(false)
    uploadFiles(Array.from(e.dataTransfer.files))
  }

  return (
    <div
      className="relative"
      onDragOver={(e) => {
        e.preventDefault()
        setDragging(true)
      }}
      onDragLeave={(e) => e.currentTarget === e.target && setDragging(false)}
      onDrop={onDrop}
    >
      <input ref={input} type="file" accept="application/pdf,.pdf" multiple hidden onChange={(e) => { uploadFiles(Array.from(e.target.files ?? [])); e.target.value = '' }} />

      {/* Hero */}
      <section className="relative overflow-hidden rounded-2xl border border-slate-200/80 bg-white px-8 py-7 shadow-card">
        <div className="pointer-events-none absolute -right-24 -top-24 size-72 rounded-full bg-ink-50" />
        <div className="pointer-events-none absolute right-28 top-10 size-24 rounded-full bg-amber-50" />
        <div className="relative grid gap-8 xl:grid-cols-[1.25fr_1fr]">
          <div>
            <Eyebrow className="mb-3 text-ink-600">ResearchPilot AI · Research intelligence workspace</Eyebrow>
            <h1 className="font-serif text-[34px] font-semibold leading-[1.12] tracking-tight text-ink-950">From papers to evidence-backed insights.</h1>
            <p className="mt-3 max-w-xl text-[15px] leading-relaxed text-slate-600">
              Understand research papers faster with semantic retrieval, grounded answers, and page-level evidence.
            </p>
            <div className="mt-5 flex flex-wrap items-center gap-2.5">
              <Button variant="primary" size="lg" icon={<Upload className="size-4" />} onClick={() => input.current?.click()}>
                Upload Research Paper
              </Button>
              {readyDocuments.length > 0 ? (
                <Button size="lg" icon={<MessagesSquare className="size-4" />} onClick={() => navigate({ page: 'ask' })}>
                  Ask your papers
                </Button>
              ) : (
                <Button
                  size="lg"
                  loading={demoLoading}
                  icon={<FlaskConical className="size-4" />}
                  onClick={async () => {
                    setDemoLoading(true)
                    await loadDemo()
                    setDemoLoading(false)
                  }}
                >
                  Load synthetic demo dataset
                </Button>
              )}
            </div>
            <p className="mt-2.5 text-xs text-slate-400">PDF only · up to 40 MB · drag & drop anywhere on this page</p>
          </div>

          <div className="flex flex-col justify-center">
            <Eyebrow className="mb-3">How it works</Eyebrow>
            <ol className="grid grid-cols-7 items-start gap-1">
              {FLOW.map(({ label, icon: Icon }, i) => (
                <li key={label} className="relative flex flex-col items-center text-center">
                  {i < FLOW.length - 1 && <span className="absolute left-[calc(50%+18px)] top-[17px] h-px w-[calc(100%-36px)] bg-gradient-to-r from-ink-100 to-ink-100" />}
                  <span className={cx('relative z-10 flex size-[34px] items-center justify-center rounded-full ring-1', i === 4 ? 'bg-amber-100 text-amber-800 ring-amber-200' : 'bg-ink-50 text-ink-700 ring-ink-100')}>
                    <Icon className="size-4" />
                  </span>
                  <span className={cx('mt-1.5 text-[10.5px] font-semibold uppercase tracking-wide', i === 4 ? 'text-amber-800' : 'text-slate-500')}>{label}</span>
                </li>
              ))}
            </ol>
            <p className="mt-4 rounded-lg bg-slate-50 px-3 py-2.5 text-[12.5px] leading-relaxed text-slate-600">
              Every answer is shown with an <b className="font-semibold text-slate-800">evidence status</b>, the <b className="font-semibold text-slate-800">supporting passages</b>, and the <b className="font-semibold text-slate-800">page</b> they came from. If the papers do not contain the answer, ResearchPilot says so.
            </p>
          </div>
        </div>
      </section>

      {/* Feature blocks */}
      <section className="mt-4 grid gap-3 md:grid-cols-3">
        {FEATURES.map(({ title, icon: Icon, text }) => (
          <Card key={title} className="flex gap-3.5 p-4">
            <div className="flex size-9 shrink-0 items-center justify-center rounded-lg bg-ink-800 text-white">
              <Icon className="size-[18px]" />
            </div>
            <div>
              <div className="text-[11.5px] font-bold uppercase tracking-[0.12em] text-ink-800">{title}</div>
              <p className="mt-1 text-[13px] leading-snug text-slate-600">{text}</p>
            </div>
          </Card>
        ))}
      </section>

      {/* Library */}
      <section className="mt-8">
        <div className="mb-3 flex items-end justify-between">
          <div>
            <h2 className="font-serif text-xl font-semibold text-ink-950">Research library</h2>
            <p className="text-[13px] text-slate-500">
              {documents.length ? `${readyDocuments.length} of ${documents.length} paper${documents.length === 1 ? '' : 's'} indexed for semantic search` : 'Papers you upload appear here.'}
            </p>
          </div>
          {documents.length > 0 && (
            <Button icon={<Upload className="size-4" />} onClick={() => input.current?.click()}>
              Add paper
            </Button>
          )}
        </div>

        {!documentsLoaded ? (
          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
            {[0, 1, 2].map((i) => (
              <Skeleton key={i} className="h-[210px] rounded-xl" />
            ))}
          </div>
        ) : documents.length === 0 && uploads.length === 0 ? (
          <EmptyState
            icon={<Upload className="size-5" />}
            title="Your library is empty"
            action={
              <div className="flex gap-2">
                <Button variant="primary" icon={<Upload className="size-4" />} onClick={() => input.current?.click()}>
                  Upload Research Paper
                </Button>
                <Button icon={<FlaskConical className="size-4" />} onClick={loadDemo}>
                  Load demo dataset
                </Button>
              </div>
            }
          >
            Upload a text-based PDF of a research paper. It will be extracted page by page, split into passages, embedded and indexed for retrieval.
          </EmptyState>
        ) : (
          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
            {uploads.map((u) => (
              <ProcessingCard key={u.key} upload={u} />
            ))}
            {documents.map((d) => (
              <PaperCard key={d.id} doc={d} />
            ))}
          </div>
        )}
        {readyDocuments.length > 0 && (
          <button onClick={() => navigate({ page: 'ask' })} className="mt-4 inline-flex items-center gap-1.5 text-sm font-medium text-ink-700 hover:underline">
            Ask a question across {readyDocuments.length === 1 ? 'this paper' : `all ${readyDocuments.length} papers`} <ArrowRight className="size-4" />
          </button>
        )}
      </section>

      {dragging && (
        <div className="pointer-events-none fixed inset-0 z-40 flex items-center justify-center bg-ink-900/40 backdrop-blur-sm">
          <div className="rounded-2xl border-2 border-dashed border-white/70 bg-ink-900/70 px-14 py-10 text-center text-white">
            <Upload className="mx-auto size-8" />
            <div className="mt-3 font-serif text-xl">Drop PDF to add it to your library</div>
          </div>
        </div>
      )}
    </div>
  )
}
