import { BookmarkPlus, ChevronLeft, ChevronRight, ExternalLink, FileText, Highlighter, ImageOff, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { useApp } from '../hooks/useApp'
import { api } from '../services/api'
import type { Passage } from '../types/api'
import { cx, formatScore } from '../utils/format'
import { Button, Eyebrow, PageChip, Skeleton } from './ui'

/**
 * Source viewer: shows the real PDF page (rendered by the backend) with the
 * passage's source region highlighted, the extracted passage text, and the
 * passages immediately before and after it.
 */
export function SourceViewer() {
  const { source, closeSource, documents, saveEvidence } = useApp()
  const [page, setPage] = useState(1)
  const [passage, setPassage] = useState<Passage | null>(null)
  const [passageError, setPassageError] = useState<string | null>(null)
  const [imageState, setImageState] = useState<'loading' | 'ok' | 'error'>('loading')

  useEffect(() => {
    if (!source) return
    setPage(source.page)
    setPassage(null)
    setPassageError(null)
    if (source.chunkId) {
      api.passage(source.chunkId).then(setPassage).catch((e) => setPassageError(e.message))
    }
  }, [source])

  useEffect(() => setImageState('loading'), [page, source])

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && closeSource()
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [closeSource])

  if (!source) return null
  const doc = documents.find((d) => d.id === source.documentId)
  const pageCount = passage?.page_count ?? doc?.page_count ?? source.page
  const onSourcePage = page === source.page
  const text = passage?.text ?? source.text

  return (
    <div className="fixed inset-0 z-50 flex justify-end">
      <div className="absolute inset-0 animate-fade-in bg-ink-950/30 backdrop-blur-[1px]" onClick={closeSource} />
      <div className="relative flex h-full w-[min(1040px,94vw)] animate-slide-in flex-col bg-paper shadow-2xl">
        <header className="flex items-start justify-between gap-4 border-b border-slate-200 bg-white px-6 py-4">
          <div className="min-w-0">
            <Eyebrow className="mb-1 flex items-center gap-1.5">
              <FileText className="size-3.5" /> Source evidence
            </Eyebrow>
            <h2 className="truncate font-serif text-lg font-semibold text-ink-950">{source.documentName}</h2>
            <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-slate-500">
              <span>
                Page <span className="font-semibold text-slate-800">{source.page}</span>
                {pageCount ? ` of ${pageCount}` : ''}
              </span>
              {(passage?.section ?? source.section) && <span>Section: {passage?.section ?? source.section}</span>}
              {source.relevance != null && (
                <span>
                  Retrieval relevance <span className="font-mono font-semibold text-slate-800">{formatScore(source.relevance)}</span>
                </span>
              )}
            </div>
          </div>
          <div className="flex shrink-0 items-center gap-2">
            {text && (
              <Button
                size="sm"
                icon={<BookmarkPlus className="size-3.5" />}
                onClick={() =>
                  saveEvidence({
                    sources: [{ document: source.documentName, document_id: source.documentId, page: source.page, section: passage?.section ?? source.section, quote: text, relevance_score: source.relevance, chunk_id: source.chunkId }],
                  })
                }
              >
                Save evidence
              </Button>
            )}
            <a href={api.pdfUrl(source.documentId, page)} target="_blank" rel="noreferrer">
              <Button size="sm" icon={<ExternalLink className="size-3.5" />}>
                Open PDF at p.{page}
              </Button>
            </a>
            <button onClick={closeSource} className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100 hover:text-slate-700" aria-label="Close">
              <X className="size-5" />
            </button>
          </div>
        </header>

        <div className="grid min-h-0 flex-1 grid-cols-[minmax(0,1.15fr)_minmax(0,1fr)]">
          {/* Rendered PDF page */}
          <div className="flex min-h-0 flex-col border-r border-slate-200">
            <div className="flex items-center justify-between border-b border-slate-200 bg-white/70 px-4 py-2">
              <div className="flex items-center gap-1">
                <Button size="sm" variant="ghost" disabled={page <= 1} onClick={() => setPage((p) => p - 1)} icon={<ChevronLeft className="size-4" />} aria-label="Previous page" />
                <span className="min-w-[90px] text-center text-xs text-slate-600">
                  Page <b className="font-mono">{page}</b> / {pageCount}
                </span>
                <Button size="sm" variant="ghost" disabled={page >= pageCount} onClick={() => setPage((p) => p + 1)} icon={<ChevronRight className="size-4" />} aria-label="Next page" />
              </div>
              {onSourcePage && source.chunkId ? (
                <span className="inline-flex items-center gap-1 text-[11px] font-medium text-possible-700">
                  <Highlighter className="size-3.5" /> Source paragraph(s) highlighted
                </span>
              ) : (
                <button className="text-[11px] font-medium text-ink-700 hover:underline" onClick={() => setPage(source.page)}>
                  Back to cited page {source.page}
                </button>
              )}
            </div>
            <div className="min-h-0 flex-1 overflow-auto bg-slate-200/50 p-4">
              {imageState === 'loading' && <Skeleton className="mx-auto aspect-[1/1.3] w-full max-w-[560px]" />}
              {imageState === 'error' && (
                <div className="flex h-60 flex-col items-center justify-center gap-2 text-sm text-slate-500">
                  <ImageOff className="size-6" /> Page preview unavailable.
                </div>
              )}
              <img
                key={`${page}-${onSourcePage}`}
                src={api.pageImageUrl(source.documentId, page, onSourcePage ? source.chunkId : undefined)}
                alt={`Page ${page} of ${source.documentName}`}
                className={cx('mx-auto w-full max-w-[560px] rounded-sm bg-white shadow-raised', imageState !== 'ok' && 'hidden')}
                onLoad={() => setImageState('ok')}
                onError={() => setImageState('error')}
              />
            </div>
          </div>

          {/* Extracted passage and context */}
          <div className="min-h-0 overflow-y-auto px-6 py-5">
            <Eyebrow className="mb-2">Extracted passage</Eyebrow>
            {text ? (
              <blockquote className="rounded-xl border border-amber-200 bg-amber-50/60 p-4 font-serif text-[15px] leading-relaxed text-slate-800">“{text}”</blockquote>
            ) : passageError ? (
              <div className="text-sm text-weak-700">{passageError}</div>
            ) : (
              <div className="space-y-2">
                <Skeleton className="h-4 w-full" />
                <Skeleton className="h-4 w-11/12" />
                <Skeleton className="h-4 w-4/5" />
              </div>
            )}
            <div className="mt-2 flex items-center gap-2 text-xs text-slate-500">
              <PageChip page={source.page} /> Text extracted from the PDF with PyMuPDF; page number comes from the PDF itself.
            </div>

            {(passage?.previous || passage?.next) && (
              <div className="mt-7">
                <Eyebrow className="mb-2">Surrounding context</Eyebrow>
                <div className="space-y-3">
                  {passage.previous && <ContextBlock label="Preceding passage" ctx={passage.previous} />}
                  {passage.next && <ContextBlock label="Following passage" ctx={passage.next} />}
                </div>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}

function ContextBlock({ label, ctx }: { label: string; ctx: NonNullable<Passage['previous']> }) {
  return (
    <div className="rounded-lg border border-slate-200 bg-white p-3">
      <div className="mb-1 flex items-center justify-between text-[11px] text-slate-500">
        <span className="font-medium">{label}</span>
        <span>
          p.{ctx.page_number} · {ctx.section}
        </span>
      </div>
      <p className="line-clamp-5 text-[13px] leading-relaxed text-slate-600">{ctx.text}</p>
    </div>
  )
}
