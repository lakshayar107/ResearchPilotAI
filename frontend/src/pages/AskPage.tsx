import { AlertTriangle, ArrowUp, BookmarkPlus, Check, ChevronRight, Clock, Cpu, Eye, FileSearch, FileText, Info, Library, Loader2, ScanSearch, Search, Sparkles, Upload } from 'lucide-react'
import { Fragment, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { EvidenceCard } from '../components/EvidenceCard'
import { Button, Card, EmptyState, EvidenceBadge, Eyebrow, Skeleton } from '../components/ui'
import { useApp, type AskEntry } from '../hooks/useApp'
import type { BibliographicItem, QueryResponse } from '../types/api'
import { cx, formatMs, formatScore } from '../utils/format'

const SUGGESTIONS = [
  'What problem does this paper solve?',
  'What methodology did the authors use?',
  'What dataset was used?',
  'What evaluation metrics were reported?',
  'What limitations did the authors mention?',
  'What are the key findings?',
]

export function AskPage() {
  const { readyDocuments, documents, ask, askHistory, askScope, setAskScope, navigate } = useApp()
  const [question, setQuestion] = useState('')
  const [selectedId, setSelectedId] = useState<number | null>(null)
  const inputRef = useRef<HTMLTextAreaElement>(null)

  const scope = useMemo(() => {
    const ready = readyDocuments.map((d) => d.id)
    const chosen = (askScope ?? ready).filter((id) => ready.includes(id))
    return chosen.length ? chosen : ready
  }, [askScope, readyDocuments])

  const current = askHistory.find((e) => e.id === selectedId) ?? askHistory[0]

  const submit = (q: string) => {
    const text = q.trim()
    if (text.length < 3 || !scope.length) return
    setSelectedId(null)
    setQuestion('')
    ask(text, scope)
  }

  useEffect(() => inputRef.current?.focus(), [])

  if (readyDocuments.length === 0) {
    const processing = documents.some((d) => d.status === 'processing')
    return (
      <EmptyState
        icon={processing ? <Loader2 className="size-5 animate-spin" /> : <Library className="size-5" />}
        title={processing ? 'Your paper is still being indexed' : 'No indexed papers yet'}
        action={
          !processing && (
            <Button variant="primary" icon={<Upload className="size-4" />} onClick={() => navigate({ page: 'library' })}>
              Go to library
            </Button>
          )
        }
      >
        {processing ? 'Questions can be asked as soon as indexing finishes.' : 'Upload a research paper first. ResearchPilot answers only from papers in your library.'}
      </EmptyState>
    )
  }

  const toggle = (id: string) => {
    const next = scope.includes(id) ? scope.filter((x) => x !== id) : [...scope, id]
    setAskScope(next.length ? next : null)
  }

  return (
    <div className="mx-auto max-w-[1280px]">
      {/* Composer */}
      <Card className="p-4">
        <form
          onSubmit={(e) => {
            e.preventDefault()
            submit(question)
          }}
          className="flex items-end gap-3"
        >
          <Search className="mb-2.5 size-5 shrink-0 text-ink-500" />
          <textarea
            ref={inputRef}
            rows={1}
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && !e.shiftKey) {
                e.preventDefault()
                submit(question)
              }
            }}
            placeholder="What would you like to discover?"
            className="min-h-[44px] flex-1 resize-none bg-transparent py-2 font-serif text-[19px] text-ink-950 outline-none placeholder:text-slate-400"
          />
          <Button type="submit" variant="primary" size="lg" disabled={question.trim().length < 3} icon={<ArrowUp className="size-4" />}>
            Ask
          </Button>
        </form>

        <div className="mt-3 flex flex-wrap items-center gap-1.5 border-t border-slate-100 pt-3">
          <span className="mr-1 text-[11.5px] font-medium text-slate-500">Searching in</span>
          {readyDocuments.map((d) => {
            const on = scope.includes(d.id)
            return (
              <button
                key={d.id}
                onClick={() => toggle(d.id)}
                title={d.title}
                className={cx(
                  'inline-flex max-w-[260px] items-center gap-1.5 rounded-full border px-2.5 py-1 text-[12px] transition-colors',
                  on ? 'border-ink-200 bg-ink-50 font-medium text-ink-800' : 'border-slate-200 bg-white text-slate-500 hover:text-slate-700',
                )}
              >
                {on ? <Check className="size-3" /> : <FileText className="size-3" />}
                <span className="truncate">{d.title}</span>
              </button>
            )
          })}
        </div>

        <div className="mt-2.5 flex flex-wrap gap-1.5">
          {SUGGESTIONS.map((s) => (
            <button key={s} onClick={() => submit(s)} className="rounded-lg bg-slate-50 px-2.5 py-1.5 text-[12.5px] text-slate-600 ring-1 ring-inset ring-slate-200/70 transition-colors hover:bg-ink-50 hover:text-ink-800 hover:ring-ink-100">
              {s}
            </button>
          ))}
        </div>
      </Card>

      {/* Result */}
      <div className="mt-5">
        {!current ? (
          <IdleExplainer />
        ) : current.loading ? (
          <LoadingResult question={current.question} />
        ) : current.error ? (
          <Card className="flex items-start gap-3 border-weak-100 p-5">
            <AlertTriangle className="mt-0.5 size-5 text-weak-600" />
            <div>
              <div className="font-medium text-slate-900">The question could not be answered</div>
              <div className="mt-1 text-sm text-slate-600">{current.error}</div>
            </div>
          </Card>
        ) : (
          current.response && <AnswerView key={current.id} entry={current} response={current.response} />
        )}
      </div>

      {askHistory.length > 1 && (
        <div className="mt-8">
          <Eyebrow className="mb-2 flex items-center gap-1.5">
            <Clock className="size-3.5" /> Earlier in this session
          </Eyebrow>
          <div className="divide-y divide-slate-100 rounded-xl border border-slate-200 bg-white">
            {askHistory
              .filter((e) => e.id !== current?.id)
              .map((e) => (
                <button key={e.id} onClick={() => setSelectedId(e.id)} className="flex w-full items-center gap-3 px-4 py-2.5 text-left text-sm hover:bg-slate-50">
                  {e.response ? <EvidenceBadge status={e.response.evidence_status} compact /> : <Loader2 className="size-3.5 animate-spin text-slate-400" />}
                  <span className="flex-1 truncate text-slate-700">{e.question}</span>
                  <ChevronRight className="size-4 text-slate-300" />
                </button>
              ))}
          </div>
        </div>
      )}
    </div>
  )
}

function IdleExplainer() {
  const steps = [
    { icon: Cpu, title: 'Embed the question', text: 'all-MiniLM-L6-v2 turns your question into a 384-dimensional vector.' },
    { icon: ScanSearch, title: 'Retrieve passages', text: 'Cosine similarity over every indexed passage, plus rhetorical-role and section signals.' },
    { icon: FileSearch, title: 'Assess evidence', text: 'Strong, possible or insufficient — and why — before any answer is written.' },
    { icon: Sparkles, title: 'Grounded answer', text: 'An LLM answers only from the retrieved passages; without one, exact sentences are quoted.' },
  ]
  return (
    <div className="grid gap-3 md:grid-cols-4">
      {steps.map(({ icon: Icon, title, text }, i) => (
        <div key={title} className="rounded-xl border border-dashed border-slate-300 bg-white/50 p-4">
          <div className="flex items-center gap-2 text-[12px] font-semibold text-slate-500">
            <span className="font-mono text-slate-400">0{i + 1}</span>
            <Icon className="size-4 text-ink-600" />
          </div>
          <div className="mt-2 text-sm font-semibold text-slate-800">{title}</div>
          <p className="mt-1 text-[12.5px] leading-snug text-slate-500">{text}</p>
        </div>
      ))}
    </div>
  )
}

function LoadingResult({ question }: { question: string }) {
  return (
    <div className="grid gap-5 xl:grid-cols-[minmax(0,1.05fr)_minmax(0,1fr)]">
      <Card className="p-6">
        <Eyebrow>Question</Eyebrow>
        <div className="mt-1 font-serif text-xl text-ink-950">{question}</div>
        <div className="mt-6 flex items-center gap-2 text-sm text-slate-500">
          <Loader2 className="size-4 animate-spin text-ink-600" /> Embedding question and retrieving evidence…
        </div>
        <div className="mt-5 space-y-2.5">
          <Skeleton className="h-4 w-full" />
          <Skeleton className="h-4 w-11/12" />
          <Skeleton className="h-4 w-4/6" />
        </div>
      </Card>
      <div className="space-y-3">
        <Skeleton className="h-44 rounded-xl" />
        <Skeleton className="h-44 rounded-xl" />
      </div>
    </div>
  )
}

/** Renders answer text, turning [n] markers into clickable citation chips. */
function AnswerText({ text, onCite }: { text: string; onCite: (n: number) => void }) {
  const parts = text.split(/(\[\d{1,2}\])/g)
  return (
    <>
      {parts.map((part, i) => {
        const m = part.match(/^\[(\d{1,2})\]$/)
        if (m) {
          const n = Number(m[1])
          return (
            <button key={i} onClick={() => onCite(n)} onMouseEnter={() => onCite(n)} className="mx-0.5 inline-flex -translate-y-px items-center rounded bg-ink-800 px-1.5 align-middle font-mono text-[10.5px] font-bold leading-[18px] text-white hover:bg-ink-600">
              {n}
            </button>
          )
        }
        return <Fragment key={i}>{part}</Fragment>
      })}
    </>
  )
}

function AnswerView({ entry, response }: { entry: AskEntry; response: QueryResponse }) {
  const { saveEvidence } = useApp()
  const [focused, setFocused] = useState<number | null>(null)
  const insufficient = response.evidence_status === 'insufficient'
  const thresholds = response.evidence.thresholds
  const cite = (n: number) => {
    setFocused(n)
    document.getElementById(`evidence-${n}`)?.scrollIntoView({ behavior: 'smooth', block: 'nearest' })
  }
  const evidenceSources = insufficient ? [] : response.sources.filter((s) => s.supporting || s.cited)
  const otherSources = response.sources.filter((s) => !evidenceSources.includes(s))
  const saveSources = (evidenceSources.length ? evidenceSources.filter((s) => s.cited || evidenceSources.length <= 2) : []).slice(0, 3)
  const metadata = response.answer_mode === 'metadata'
  const bib = response.bibliography ?? []
  const noteSources = metadata
    ? bib.filter((b) => b.page).map((b) => ({ document: b.document, document_id: b.document_id, page: b.page!, section: b.source_label, quote: b.evidence_text ?? b.value, chunk_id: b.chunk_id }))
    : (saveSources.length ? saveSources : evidenceSources.slice(0, 1)).map((s) => ({ document: s.document, document_id: s.document_id, page: s.page, section: s.section, quote: s.quote, relevance_score: s.relevance_score, chunk_id: s.chunk_id }))

  return (
    <div className="grid animate-fade-in items-start gap-5 xl:grid-cols-[minmax(0,1.05fr)_minmax(0,1fr)]">
      {/* Left: question, evidence status, answer */}
      <div className="space-y-4 xl:sticky xl:top-0">
        <Card className="overflow-hidden">
          <div className="px-6 pb-4 pt-5">
            <Eyebrow>Question</Eyebrow>
            <div className="mt-1 font-serif text-[21px] leading-snug text-ink-950">{entry.question}</div>
          </div>

          <StatusBanner response={response} />

          <div className="px-6 py-5">
            <div className="mb-2 flex items-center justify-between">
              <Eyebrow>Answer</Eyebrow>
              <AnswerModeTag response={response} />
            </div>
            {metadata ? (
              <ul className="space-y-2">
                {bib.map((b) => (
                  <li key={b.document_id} className="font-serif text-[16.5px] leading-relaxed text-slate-800">
                    {bib.length > 1 && <span className="mr-1.5 font-sans text-[12px] font-semibold text-slate-500">{b.document}:</span>}
                    {b.answer}
                  </li>
                ))}
              </ul>
            ) : insufficient ? (
              <InsufficientAnswer response={response} />
            ) : response.answer_mode === 'extractive' && response.extractive_sentences?.length ? (
              <ul className="space-y-2.5">
                {response.extractive_sentences.map((s, i) => (
                  <li key={i} className="flex gap-2.5 font-serif text-[16px] leading-relaxed text-slate-800">
                    <span className="mt-2.5 size-1.5 shrink-0 rounded-full bg-amber-400" />
                    <span>
                      <span className="quote-mark">“{s.sentence}”</span> <AnswerText text={`[${s.passage_index}]`} onCite={cite} />
                      <span className="ml-1 text-[12px] font-sans text-slate-400">p.{response.sources[s.passage_index - 1]?.page}</span>
                    </span>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="font-serif text-[16.5px] leading-relaxed text-slate-800">
                <AnswerText text={response.answer} onCite={cite} />
              </p>
            )}

            {response.notice && (
              <div className="mt-4 flex items-start gap-2 rounded-lg bg-slate-50 px-3 py-2.5 text-[12.5px] text-slate-600 ring-1 ring-inset ring-slate-200">
                <Info className="mt-0.5 size-3.5 shrink-0 text-slate-400" />
                <span>{response.notice}</span>
              </div>
            )}

            {!insufficient && (
              <div className="mt-4 flex items-center gap-2">
                <Button
                  size="sm"
                  icon={<BookmarkPlus className="size-3.5" />}
                  onClick={() =>
                    saveEvidence({
                      question: entry.question,
                      answer: response.answer,
                      evidence_status: response.evidence_status,
                      sources: noteSources,
                    })
                  }
                >
                  Save answer + evidence to notebook
                </Button>
              </div>
            )}
          </div>
          <PipelineTrace response={response} />
        </Card>
      </div>

      {/* Right: evidence */}
      {metadata ? (
        <MetadataSources items={bib} />
      ) : (
      <div>
        <div className="mb-2.5 flex items-end justify-between">
          <div>
            <h3 className="font-serif text-lg font-semibold text-ink-950">{insufficient ? 'Closest passages retrieved' : 'Supporting evidence'}</h3>
            <p className="text-[12px] text-slate-500">
              {insufficient
                ? 'Shown for transparency — these passages do not answer the question.'
                : `${evidenceSources.length} passage${evidenceSources.length === 1 ? '' : 's'} above the evidence threshold · ranked by retrieval relevance`}
            </p>
          </div>
        </div>
        <div className="space-y-3">
          {(insufficient ? response.sources.slice(0, 3) : evidenceSources).map((s) => (
            <EvidenceCard key={s.chunk_id} source={s} question={entry.question} thresholds={thresholds} highlighted={focused === s.index} muted={insufficient} />
          ))}
          {!insufficient && otherSources.length > 0 && (
            <details className="group rounded-xl border border-slate-200 bg-white/60">
              <summary className="cursor-pointer list-none px-4 py-2.5 text-[12.5px] font-medium text-slate-600 hover:text-slate-900">
                <ChevronRight className="mr-1 inline size-3.5 transition-transform group-open:rotate-90" />
                {otherSources.length} lower-relevance passage{otherSources.length === 1 ? '' : 's'} (below threshold)
              </summary>
              <div className="space-y-3 p-3 pt-0">
                {otherSources.map((s) => (
                  <EvidenceCard key={s.chunk_id} source={s} question={entry.question} thresholds={thresholds} muted />
                ))}
              </div>
            </details>
          )}
        </div>
      </div>
      )}
    </div>
  )
}

/** Evidence for answers taken from bibliographic metadata: where each value came from. */
function MetadataSources({ items }: { items: BibliographicItem[] }) {
  const { openSource } = useApp()
  return (
    <div>
      <div className="mb-2.5">
        <h3 className="font-serif text-lg font-semibold text-ink-950">Source</h3>
        <p className="text-[12px] text-slate-500">Bibliographic metadata extracted from the paper when it was indexed</p>
      </div>
      <div className="space-y-3">
        {items.map((b) => (
          <article key={b.document_id} className="rounded-xl border border-slate-200 bg-white shadow-card">
            <div className="flex items-center gap-2 border-b border-slate-100 px-4 py-2.5">
              <FileText className="size-3.5 shrink-0 text-slate-400" />
              <span className="min-w-0 truncate text-[13px] font-medium text-slate-800" title={b.document}>
                {b.document}
              </span>
              {b.page != null && <span className="ml-auto shrink-0 rounded-md bg-ink-800 px-2 py-0.5 text-[12px] font-semibold text-white">Page {b.page}</span>}
            </div>
            <dl className="grid grid-cols-[90px_1fr] gap-x-3 gap-y-1.5 px-4 py-3 text-[13px]">
              <dt className="text-slate-500">Source</dt>
              <dd className="font-medium text-slate-800">{b.source === 'front_matter' ? 'Front matter' : b.source === 'pdf_metadata' ? 'Paper metadata (PDF)' : b.source_label}</dd>
              <dt className="text-slate-500">Page</dt>
              <dd className="font-medium text-slate-800">{b.page != null ? `p.${b.page}` : 'Not tied to a page (PDF document metadata)'}</dd>
            </dl>
            {b.evidence_text && (
              <blockquote className="mx-4 mb-3 border-l-2 border-amber-300 pl-3 font-serif text-[14px] leading-relaxed text-slate-800">“{b.evidence_text}”</blockquote>
            )}
            {b.page != null && (
              <div className="border-t border-slate-100 px-3 py-2">
                <Button
                  size="sm"
                  variant="ghost"
                  icon={<Eye className="size-3.5" />}
                  onClick={() => openSource({ documentId: b.document_id, documentName: b.document, page: b.page!, chunkId: b.chunk_id ?? undefined, text: b.evidence_text ?? undefined, section: 'Front matter' })}
                >
                  View Source
                </Button>
              </div>
            )}
          </article>
        ))}
      </div>
      <p className="mt-2 text-[11.5px] text-slate-400">Bibliographic questions are answered from structured metadata, not from semantic retrieval scores.</p>
    </div>
  )
}

function StatusBanner({ response }: { response: QueryResponse }) {
  const e = response.evidence
  const styles = {
    strong: 'bg-strong-50 border-strong-100',
    possible: 'bg-possible-50 border-possible-100',
    insufficient: 'bg-weak-50 border-weak-100',
  }[response.evidence_status]
  return (
    <div className={cx('border-y px-6 py-3.5', styles)}>
      <div className="flex flex-wrap items-center gap-3">
        <EvidenceBadge status={response.evidence_status} label={e.label} />
        {response.answer_mode === 'metadata' || e.top_relevance == null || response.pipeline.route === 'bibliographic_metadata' ? null : e.missing_terms.length > 0 && response.evidence_status === 'insufficient' ? (
          <span className="text-[12px] text-slate-600">
            Lexical grounding check failed — {e.missing_terms.map((t) => `“${t}”`).join(', ')} not found in the paper
          </span>
        ) : (
          <span className="text-[12px] text-slate-600">
            Top retrieval relevance <b className="font-mono text-slate-900">{formatScore(e.top_relevance)}</b>
            <span className="text-slate-400"> · thresholds {thresholds(e.thresholds)}</span>
          </span>
        )}
      </div>
      <p className="mt-1.5 text-[13px] leading-snug text-slate-700">{e.explanation}</p>
    </div>
  )
}

const thresholds = (t: { strong: number; possible: number }) => `strong ≥ ${t.strong.toFixed(2)}, possible ≥ ${t.possible.toFixed(2)}`

function InsufficientAnswer({ response }: { response: QueryResponse }) {
  return (
    <div className="rounded-xl border border-weak-100 bg-white p-4">
      <div className="flex items-center gap-2 font-serif text-[18px] font-semibold text-weak-700">
        <AlertTriangle className="size-5" /> Insufficient Evidence
      </div>
      <p className="mt-1.5 text-[15px] text-slate-800">{response.answer}</p>
      <div className="mt-3 rounded-lg bg-slate-50 px-3 py-2.5">
        <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">Why?</div>
        <p className="mt-0.5 text-[13px] text-slate-700">
          {response.pipeline.route === 'bibliographic_metadata'
            ? response.evidence.explanation
            : response.evidence.missing_terms.length
            ?`The key term${response.evidence.missing_terms.length > 1 ? 's' : ''} ${response.evidence.missing_terms.map((t) => `“${t}”`).join(', ')} never appear${response.evidence.missing_terms.length > 1 ? '' : 's'} in the selected paper(s).`
            : 'No sufficiently relevant passage was retrieved.'}{' '}
          ResearchPilot does not generate an answer without supporting evidence.
        </p>
      </div>
    </div>
  )
}

function AnswerModeTag({ response }: { response: QueryResponse }) {
  const map: Record<string, { label: string; icon: ReactNode; cls: string }> = {
    llm: { label: `Generated from evidence · ${response.pipeline.llm.model ?? 'LLM'}`, icon: <Sparkles className="size-3" />, cls: 'bg-ink-50 text-ink-700' },
    extractive: { label: 'Extractive · quoted verbatim', icon: <FileText className="size-3" />, cls: 'bg-amber-50 text-amber-800' },
    insufficient: { label: 'No answer generated', icon: <AlertTriangle className="size-3" />, cls: 'bg-weak-50 text-weak-700' },
    metadata: { label: 'From bibliographic metadata', icon: <Library className="size-3" />, cls: 'bg-strong-50 text-strong-700' },
  }
  const m = map[response.answer_mode]
  if (!m) return null
  return <span className={cx('inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-medium', m.cls)}>{m.icon}{m.label}</span>
}

function PipelineTrace({ response }: { response: QueryResponse }) {
  const t = response.pipeline.timings_ms
  if (response.pipeline.route === 'bibliographic_metadata') {
    const found = response.answer_mode === 'metadata'
    const bibSteps = [
      { label: 'Intent', value: `bibliographic (${response.pipeline.intent})` },
      { label: 'Metadata lookup', value: found ? 'found' : 'not available' },
      { label: found ? 'Answer from metadata' : 'Withhold answer', value: formatMs(t.total) },
    ]
    return (
      <div className="border-t border-slate-100 bg-slate-50/70 px-6 py-3">
        <div className="mb-1.5 flex items-center justify-between text-[10.5px] font-semibold uppercase tracking-[0.1em] text-slate-400">
          <span>Bibliographic route trace</span>
          <span className="font-mono normal-case tracking-normal">{formatMs(t.total)} total</span>
        </div>
        <div className="flex flex-wrap items-center gap-y-1">
          {bibSteps.map((s, i) => (
            <Fragment key={s.label}>
              <span className="text-[11.5px] text-slate-500">
                {s.label} <span className="font-mono font-medium text-slate-700">{s.value}</span>
              </span>
              {i < bibSteps.length - 1 && <ChevronRight className="mx-1.5 size-3 text-slate-300" />}
            </Fragment>
          ))}
        </div>
        <div className="mt-1 text-[11px] text-slate-500">Question recognised as bibliographic — answered from metadata extracted at ingestion instead of semantic retrieval.</div>
      </div>
    )
  }
  const steps = [
    { label: 'Embed query', value: formatMs(t.embed_query) },
    { label: 'Vector search', value: `${response.pipeline.passages_searched} passages` },
    { label: 'Rank + MMR', value: `top ${response.pipeline.top_k}` },
    { label: 'Evidence', value: response.evidence_status },
    { label: response.answer_mode === 'llm' ? 'LLM answer' : response.answer_mode === 'extractive' ? 'Extract sentences' : 'Withhold answer', value: formatMs(t.generate ?? t.extract) },
  ]
  return (
    <div className="border-t border-slate-100 bg-slate-50/70 px-6 py-3">
      <div className="mb-1.5 flex items-center justify-between text-[10.5px] font-semibold uppercase tracking-[0.1em] text-slate-400">
        <span>Retrieval pipeline trace</span>
        <span className="font-mono normal-case tracking-normal">{formatMs(t.total)} total</span>
      </div>
      <div className="flex flex-wrap items-center gap-y-1">
        {steps.map((s, i) => (
          <Fragment key={s.label}>
            <span className="text-[11.5px] text-slate-500">
              {s.label} <span className="font-mono font-medium text-slate-700">{s.value}</span>
            </span>
            {i < steps.length - 1 && <ChevronRight className="mx-1.5 size-3 text-slate-300" />}
          </Fragment>
        ))}
      </div>
      {response.pipeline.facets.length > 0 && (
        <div className="mt-1 text-[11px] text-slate-500">
          Detected research facet: <span className="font-medium text-slate-700">{response.pipeline.facets.join(', ')}</span> — query expanded and rhetorical-role scores used.
        </div>
      )}
    </div>
  )
}
