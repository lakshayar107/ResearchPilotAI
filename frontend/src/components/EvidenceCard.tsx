import { BookmarkPlus, ChevronDown, Eye, FileText } from 'lucide-react'
import { useState } from 'react'
import { useApp } from '../hooks/useApp'
import type { Source } from '../types/api'
import { cx, formatScore, SECTION_CATEGORY_LABEL } from '../utils/format'
import { Button, PageChip, RelevanceBar } from './ui'

export function EvidenceCard({
  source,
  question,
  thresholds,
  highlighted,
  muted,
}: {
  source: Source
  question?: string
  thresholds?: { strong: number; possible: number }
  highlighted?: boolean
  muted?: boolean
}) {
  const { openSource, saveEvidence } = useApp()
  const [expanded, setExpanded] = useState(false)
  const [showBreakdown, setShowBreakdown] = useState(false)
  const long = source.quote.length > 420
  const roleWon = source.matched_query.startsWith('role:')

  return (
    <article
      id={`evidence-${source.index}`}
      className={cx(
        'rounded-xl border bg-white transition-all',
        highlighted ? 'border-ink-500 shadow-raised ring-2 ring-ink-500/15' : 'border-slate-200 shadow-card',
        muted && 'opacity-80',
      )}
    >
      <div className="flex items-center gap-2 border-b border-slate-100 px-4 py-2.5">
        <span className={cx('flex size-6 items-center justify-center rounded-md font-mono text-xs font-bold', source.cited ? 'bg-ink-800 text-white' : 'bg-slate-100 text-slate-600')}>{source.index}</span>
        <FileText className="size-3.5 shrink-0 text-slate-400" />
        <span className="min-w-0 truncate text-[13px] font-medium text-slate-800" title={source.document}>
          {source.document}
        </span>
        <span className="ml-auto flex shrink-0 items-center gap-1.5">
          {source.cited && <span className="rounded bg-ink-50 px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-ink-700">Cited</span>}
          <span className="rounded-md bg-ink-800 px-2 py-0.5 text-[12px] font-semibold text-white">Page {source.page}</span>
        </span>
      </div>

      <div className="px-4 pt-3">
        <div className="mb-1.5 truncate text-[11px] text-slate-500" title={source.section}>
          {SECTION_CATEGORY_LABEL[source.section_category] ?? 'Section'} · {source.section}
        </div>
        <blockquote className={cx('border-l-2 border-amber-300 pl-3 font-serif text-[14.5px] leading-relaxed text-slate-800', !expanded && long && 'line-clamp-6')}>
          “{source.quote}”
        </blockquote>
        {long && (
          <button onClick={() => setExpanded((v) => !v)} className="mt-1 text-xs font-medium text-ink-700 hover:underline">
            {expanded ? 'Show less' : 'Show full passage'}
          </button>
        )}
      </div>

      <div className="px-4 pb-3 pt-3">
        <button className="group w-full text-left" onClick={() => setShowBreakdown((v) => !v)} title="Retrieval relevance is a heuristic retrieval score, not a measure of truth">
          <div className="mb-1 flex items-center justify-between text-[11.5px] text-slate-500">
            <span className="flex items-center gap-1">
              Retrieval relevance
              <ChevronDown className={cx('size-3 transition-transform', showBreakdown && 'rotate-180')} />
            </span>
            <span className="font-mono text-[13px] font-semibold text-slate-900">{formatScore(source.relevance_score)}</span>
          </div>
          <RelevanceBar score={source.relevance_score} thresholds={thresholds} neutral={muted} />
        </button>
        {showBreakdown && (
          <dl className="mt-2 grid grid-cols-[1fr_auto] gap-x-3 gap-y-0.5 rounded-lg bg-slate-50 px-3 py-2 text-[11.5px] text-slate-600">
            <dt>Semantic similarity (cosine, MiniLM)</dt>
            <dd className="text-right font-mono">{formatScore(source.semantic_score)}</dd>
            {source.role_score != null && (
              <>
                <dt>Rhetorical-role score{roleWon ? ' (used)' : ''}</dt>
                <dd className="text-right font-mono">{formatScore(source.role_score)}</dd>
              </>
            )}
            <dt>Section-structure adjustment</dt>
            <dd className="text-right font-mono">
              {source.structure_adjustment >= 0 ? '+' : ''}
              {source.structure_adjustment.toFixed(2)}
            </dd>
            <dd className="col-span-2 mt-1 text-[10.5px] leading-snug text-slate-500">
              Heuristic retrieval score — how well this passage matches the question. It is not a probability that the passage is true.
            </dd>
          </dl>
        )}
      </div>

      <div className="flex items-center gap-1.5 border-t border-slate-100 px-3 py-2">
        <Button
          size="sm"
          variant="ghost"
          icon={<Eye className="size-3.5" />}
          onClick={() =>
            openSource({ documentId: source.document_id, documentName: source.document, page: source.page, chunkId: source.chunk_id, section: source.section, text: source.quote, relevance: source.relevance_score })
          }
        >
          View Source
        </Button>
        <Button
          size="sm"
          variant="ghost"
          icon={<BookmarkPlus className="size-3.5" />}
          onClick={() =>
            saveEvidence({
              question,
              sources: [{ document: source.document, document_id: source.document_id, page: source.page, section: source.section, quote: source.quote, relevance_score: source.relevance_score, chunk_id: source.chunk_id }],
            })
          }
        >
          Save Evidence
        </Button>
        <span className="ml-auto">
          <PageChip page={source.page} />
        </span>
      </div>
    </article>
  )
}
