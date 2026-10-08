import { AlertCircle, BookOpenText, Compass, Database, ExternalLink, FileText, FlaskConical, Gauge, Info, Lightbulb, ListTree, Loader2, MessagesSquare, RefreshCw, Target, TriangleAlert, Upload, Workflow } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Button, Card, EmptyState, EvidenceBadge, Eyebrow, PageChip, Skeleton } from '../components/ui'
import { useApp } from '../hooks/useApp'
import { api } from '../services/api'
import type { Bibliography, DirectionsResponse, Overview, OverviewFacet, PaperDocument } from '../types/api'
import { cx, formatDate, formatMs, SECTION_CATEGORY_LABEL } from '../utils/format'

const FACET_ICON: Record<string, typeof Target> = {
  problem: Target,
  methodology: Workflow,
  dataset: Database,
  evaluation: Gauge,
  findings: Lightbulb,
  limitations: TriangleAlert,
}

export function OverviewPage({ docId }: { docId?: string }) {
  const { documents, readyDocuments, navigate } = useApp()
  const doc = documents.find((d) => d.id === docId)

  if (!docId || !doc) {
    return (
      <div>
        <div className="mb-5">
          <Eyebrow className="mb-1.5">Paper overview</Eyebrow>
          <h1 className="font-serif text-[28px] font-semibold text-ink-950">Choose a paper</h1>
        </div>
        {readyDocuments.length === 0 ? (
          <EmptyState icon={<Upload className="size-5" />} title="No indexed papers" action={<Button variant="primary" onClick={() => navigate({ page: 'library' })}>Go to library</Button>}>
            Upload a paper to see its structured overview.
          </EmptyState>
        ) : (
          <div className="grid gap-3 md:grid-cols-2">
            {readyDocuments.map((d) => (
              <button key={d.id} onClick={() => navigate({ page: 'overview', docId: d.id })} className="flex items-center gap-3 rounded-xl border border-slate-200 bg-white p-4 text-left shadow-card hover:border-ink-200">
                <FileText className="size-5 text-ink-600" />
                <span className="font-serif font-semibold text-ink-950">{d.title}</span>
              </button>
            ))}
          </div>
        )}
      </div>
    )
  }

  if (doc.status !== 'ready') {
    return (
      <EmptyState icon={doc.status === 'error' ? <AlertCircle className="size-5" /> : <Loader2 className="size-5 animate-spin" />} title={doc.status === 'error' ? 'This paper could not be processed' : 'This paper is still being indexed'}>
        {doc.error ?? 'The overview will be available as soon as indexing finishes.'}
      </EmptyState>
    )
  }
  return <PaperOverview key={doc.id} doc={doc} />
}

function PaperOverview({ doc }: { doc: PaperDocument }) {
  const { navigate, setAskScope, health } = useApp()
  const [overview, setOverview] = useState<Overview | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [refreshing, setRefreshing] = useState(false)

  const load = (refresh = false) => {
    setError(null)
    if (refresh) setRefreshing(true)
    api
      .overview(doc.id, refresh)
      .then(setOverview)
      .catch((e) => setError(e.message))
      .finally(() => setRefreshing(false))
  }
  useEffect(() => load(), [doc.id]) // eslint-disable-line react-hooks/exhaustive-deps

  const meta = doc.metadata
  const bib = meta.bibliography
  const llmAvailable = health?.llm.state !== 'fallback'

  return (
    <div>
      {/* Header */}
      <div className="mb-5 flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0 max-w-3xl">
          <Eyebrow className="mb-1.5 flex items-center gap-1.5">
            <BookOpenText className="size-3.5" /> Paper overview
          </Eyebrow>
          <h1 className="font-serif text-[27px] font-semibold leading-tight tracking-tight text-ink-950">{doc.title}</h1>
          <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-[12.5px] text-slate-500">
            {bib?.authors.length ? <span>{bib.authors.length > 3 ? `${bib.authors.slice(0, 3).join(', ')}, et al.` : bib.authors.join(', ')}</span> : null}
            <span>{doc.page_count} pages</span>
            <span>{doc.chunk_count} indexed passages</span>
            <span>{doc.word_count.toLocaleString()} words</span>
            <span>Added {formatDate(doc.created_at)}</span>
          </div>
          {doc.is_demo && <div className="mt-2 inline-block rounded-md bg-amber-50 px-2 py-1 text-[11px] font-semibold uppercase tracking-wide text-amber-800 ring-1 ring-inset ring-amber-200">Demo dataset — synthetic</div>}
        </div>
        <div className="flex items-center gap-2">
          <a href={api.pdfUrl(doc.id)} target="_blank" rel="noreferrer">
            <Button icon={<ExternalLink className="size-4" />}>Open PDF</Button>
          </a>
          <Button
            variant="primary"
            icon={<MessagesSquare className="size-4" />}
            onClick={() => {
              setAskScope([doc.id])
              navigate({ page: 'ask' })
            }}
          >
            Ask this paper
          </Button>
        </div>
      </div>

      <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1fr)_320px]">
        <div>
          {overview?.notice && (
            <div className="mb-3 flex items-start gap-2 rounded-lg bg-white px-3 py-2.5 text-[12.5px] text-slate-600 ring-1 ring-inset ring-slate-200">
              <Info className="mt-0.5 size-3.5 shrink-0 text-slate-400" />
              <span className="flex-1">{overview.notice}</span>
              {llmAvailable && (
                <button className="flex items-center gap-1 font-medium text-ink-700 hover:underline" onClick={() => load(true)} disabled={refreshing}>
                  <RefreshCw className={cx('size-3', refreshing && 'animate-spin')} /> Regenerate
                </button>
              )}
            </div>
          )}
          {error ? (
            <Card className="p-5 text-sm text-weak-700">{error}</Card>
          ) : !overview ? (
            <div>
              <div className="mb-3 flex items-center gap-2 text-sm text-slate-500">
                <Loader2 className="size-4 animate-spin" /> Retrieving evidence for each research facet…
              </div>
              <div className="grid gap-3 md:grid-cols-2">
                {[0, 1, 2, 3, 4, 5].map((i) => (
                  <Skeleton key={i} className="h-48 rounded-xl" />
                ))}
              </div>
            </div>
          ) : (
            <div className="grid gap-3 md:grid-cols-2">
              {overview.facets.map((f) => (
                <FacetCard key={f.key} facet={f} doc={doc} />
              ))}
            </div>
          )}
          <Directions doc={doc} />
        </div>

        {/* Metadata column */}
        <div className="space-y-3">
          {bib && <BibliographyCard bib={bib} doc={doc} />}
          <Card className="p-4">
            <Eyebrow className="mb-3">Paper metadata</Eyebrow>
            <dl className="grid grid-cols-2 gap-x-3 gap-y-2.5 text-[12.5px]">
              <Meta label="Pages" value={doc.page_count} />
              <Meta label="Passages" value={doc.chunk_count} />
              <Meta label="Sentences" value={meta.sentence_count ?? '—'} />
              <Meta label="Paragraphs" value={meta.paragraph_count ?? '—'} />
              <Meta label="Embedding" value={meta.embedding_model?.split('/').pop() ?? '—'} wide />
              <Meta label="Vector index" value={meta.index_backend ?? '—'} wide />
              <Meta label="Indexing time" value={formatMs(meta.processing_ms?.total)} />
              <Meta label="Header/footer blocks removed" value={meta.removed_header_blocks ?? 0} />
            </dl>
          </Card>

          <Card className="p-4">
            <Eyebrow className="mb-1">Detected mentions</Eyebrow>
            <p className="mb-2.5 text-[11px] text-slate-400">Pattern-based detection (lexicon + regular expressions)</p>
            <MentionList title="Datasets / corpora" items={meta.datasets ?? []} doc={doc} />
            <MentionList title="Evaluation metrics" items={meta.metrics ?? []} doc={doc} />
          </Card>

          {meta.keyphrases && meta.keyphrases.length > 0 && (
            <Card className="p-4">
              <Eyebrow className="mb-1">Key terms</Eyebrow>
              <p className="mb-2.5 text-[11px] text-slate-400">TF-IDF over the paper's passages (1–3-grams)</p>
              <div className="flex flex-wrap gap-1.5">
                {meta.keyphrases.map((k) => (
                  <span key={k.phrase} className="rounded-md bg-slate-100 px-2 py-0.5 text-[12px] text-slate-700">
                    {k.phrase}
                  </span>
                ))}
              </div>
            </Card>
          )}

          {meta.sections && meta.sections.length > 0 && (
            <Card className="p-4">
              <Eyebrow className="mb-2.5 flex items-center gap-1.5">
                <ListTree className="size-3.5" /> Detected structure
              </Eyebrow>
              <ol className="max-h-72 space-y-1 overflow-y-auto pr-1">
                {meta.sections.map((s, i) => (
                  <li key={i} className="flex items-baseline gap-2 text-[12.5px]">
                    <span className="flex-1 truncate text-slate-700" title={s.title}>
                      {s.title}
                    </span>
                    <span className="shrink-0 text-[10.5px] text-slate-400">{SECTION_CATEGORY_LABEL[s.category] ?? s.category}</span>
                    <span className="shrink-0 font-mono text-[11px] text-slate-500">p.{s.page_number}</span>
                  </li>
                ))}
              </ol>
            </Card>
          )}
        </div>
      </div>
    </div>
  )
}

const SOURCE_NOTE: Record<string, string> = { front_matter: 'front matter', pdf_metadata: 'PDF metadata' }

/** Title / authors / publication / venue extracted at ingestion. Only known fields are shown. */
function BibliographyCard({ bib, doc }: { bib: Bibliography; doc: PaperDocument }) {
  const { openSource } = useApp()
  const page = (ev: { page: number } | null) =>
    ev ? <PageChip page={ev.page} onClick={() => openSource({ documentId: doc.id, documentName: doc.title, page: ev.page })} /> : null
  const note = (source: string | null, ev: { page: number } | null) =>
    source ? (
      <span className="ml-1 inline-flex items-center gap-1 text-[10.5px] text-slate-400">
        {SOURCE_NOTE[source] ?? source} {page(ev)}
      </span>
    ) : null
  const published = bib.publication_date ?? (bib.publication_year ? String(bib.publication_year) : null)
  return (
    <Card className="p-4">
      <Eyebrow className="mb-1">Bibliographic information</Eyebrow>
      <p className="mb-3 text-[11px] text-slate-400">Extracted from the PDF metadata and front matter — not generated</p>
      <dl className="space-y-2.5 text-[12.5px]">
        {bib.title && (
          <div>
            <dt className="text-[10.5px] uppercase tracking-wide text-slate-400">Title</dt>
            <dd className="font-medium text-slate-800">{bib.title}</dd>
          </div>
        )}
        {bib.authors.length > 0 && (
          <div>
            <dt className="text-[10.5px] uppercase tracking-wide text-slate-400">Author{bib.authors.length > 1 ? 's' : ''}</dt>
            <dd className="font-medium text-slate-800">
              {bib.authors.join(', ')}
              {note(bib.authors_source, bib.authors_evidence)}
            </dd>
          </div>
        )}
        <div>
          <dt className="text-[10.5px] uppercase tracking-wide text-slate-400">Published</dt>
          <dd className={published ? 'font-medium text-slate-800' : 'text-slate-500'}>
            {published ?? 'Not available'}
            {published && note(bib.publication_source, bib.publication_evidence)}
          </dd>
        </div>
        {bib.venue && (
          <div>
            <dt className="text-[10.5px] uppercase tracking-wide text-slate-400">Venue</dt>
            <dd className="font-medium text-slate-800">
              {bib.venue}
              {note('front_matter', bib.venue_evidence)}
            </dd>
          </div>
        )}
      </dl>
    </Card>
  )
}

function Meta({ label, value, wide }: { label: string; value: string | number; wide?: boolean }) {
  return (
    <div className={wide ? 'col-span-2' : ''}>
      <dt className="text-[10.5px] uppercase tracking-wide text-slate-400">{label}</dt>
      <dd className="truncate font-medium text-slate-800" title={String(value)}>
        {value}
      </dd>
    </div>
  )
}

function MentionList({ title, items, doc }: { title: string; items: { name: string; count: number; pages: number[] }[]; doc: PaperDocument }) {
  const { openSource } = useApp()
  return (
    <div className="mb-3 last:mb-0">
      <div className="mb-1 text-[11.5px] font-medium text-slate-600">{title}</div>
      {items.length === 0 ? (
        <div className="text-[12px] text-slate-400">None detected</div>
      ) : (
        <ul className="space-y-1">
          {items.slice(0, 6).map((m) => (
            <li key={m.name} className="flex items-center gap-2 text-[12.5px]">
              <span className="flex-1 truncate text-slate-800" title={m.name}>
                {m.name}
              </span>
              <span className="flex shrink-0 gap-1">
                {m.pages.slice(0, 3).map((p) => (
                  <PageChip key={p} page={p} onClick={() => openSource({ documentId: doc.id, documentName: doc.title, page: p })} />
                ))}
                {m.pages.length > 3 && <span className="text-[11px] text-slate-400">+{m.pages.length - 3}</span>}
              </span>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

function FacetCard({ facet, doc }: { facet: OverviewFacet; doc: PaperDocument }) {
  const { openSource } = useApp()
  const Icon = FACET_ICON[facet.key] ?? Target
  const open = (page: number, chunkId?: string, text?: string, relevance?: number) =>
    openSource({ documentId: doc.id, documentName: doc.title, page, chunkId, text, relevance })

  return (
    <Card className={cx('flex flex-col p-4', !facet.found && 'bg-slate-50/60')}>
      <div className="mb-2.5 flex items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <span className={cx('flex size-7 items-center justify-center rounded-lg', facet.found ? 'bg-ink-800 text-white' : 'bg-slate-200 text-slate-500')}>
            <Icon className="size-4" />
          </span>
          <h3 className="font-serif text-[16px] font-semibold text-ink-950">{facet.label}</h3>
        </div>
        {facet.found ? <EvidenceBadge status={facet.status} compact /> : <span className="text-[11px] font-medium text-slate-400">Not identified</span>}
      </div>

      {!facet.found ? (
        <p className="text-[13px] italic text-slate-500">Not identified from the uploaded paper.</p>
      ) : facet.mode === 'llm' && facet.summary ? (
        <p className="text-[13.5px] leading-relaxed text-slate-700">
          {facet.summary.split(/(\[\d+\])/g).map((part, i) => {
            const m = part.match(/^\[(\d+)\]$/)
            const src = m ? facet.sources[Number(m[1]) - 1] : undefined
            return src ? <PageChip key={i} page={src.page_number} onClick={() => open(src.page_number, src.chunk_id, src.text, src.relevance_score)} /> : <span key={i}>{part}</span>
          })}
        </p>
      ) : (
        <ul className="space-y-2">
          {facet.sentences.map((s, i) => (
            <li key={i} className="text-[13.5px] leading-relaxed text-slate-700">
              <span className="font-serif">“{s.sentence}”</span>{' '}
              <PageChip page={s.page_number} onClick={() => open(s.page_number, s.chunk_id, facet.sources.find((x) => x.chunk_id === s.chunk_id)?.text, facet.sources.find((x) => x.chunk_id === s.chunk_id)?.relevance_score)} />
            </li>
          ))}
        </ul>
      )}

      {facet.found && (
        <div className="mt-auto pt-3 text-[11px] text-slate-400">
          {facet.mode === 'llm' ? 'AI summary of retrieved passages' : 'Quoted verbatim from the paper'} · evidence from p.{[...new Set(facet.sources.map((s) => s.page_number))].join(', p.')}
        </div>
      )}
    </Card>
  )
}

function Directions({ doc }: { doc: PaperDocument }) {
  const { openSource } = useApp()
  const [data, setData] = useState<DirectionsResponse | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  return (
    <Card className="mt-4 p-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <span className="flex size-7 items-center justify-center rounded-lg bg-amber-100 text-amber-800">
            <Compass className="size-4" />
          </span>
          <div>
            <h3 className="font-serif text-[16px] font-semibold text-ink-950">Research directions</h3>
            <p className="text-[11.5px] text-slate-500">Built only from limitations the paper explicitly states</p>
          </div>
        </div>
        {!data && (
          <Button
            size="sm"
            loading={loading}
            icon={<FlaskConical className="size-3.5" />}
            onClick={() => {
              setLoading(true)
              api.directions(doc.id).then(setData).catch((e) => setError(e.message)).finally(() => setLoading(false))
            }}
          >
            Suggest directions
          </Button>
        )}
      </div>
      {error && <p className="mt-3 text-sm text-weak-700">{error}</p>}
      {data && (
        <div className="mt-3 space-y-3">
          {data.message && <p className="rounded-lg bg-slate-50 px-3 py-2 text-[12.5px] text-slate-600">{data.message}</p>}
          {data.directions.length > 0 && (
            <div className="rounded-lg border border-amber-200 bg-amber-50/50 p-3">
              <div className="mb-2 text-[11px] font-semibold uppercase tracking-wide text-amber-800">{data.label}</div>
              <ul className="space-y-2">
                {data.directions.map((d, i) => (
                  <li key={i} className="text-[13px] text-slate-700">
                    <span className="mr-1.5 rounded bg-white px-1.5 py-0.5 text-[10.5px] font-semibold uppercase text-amber-800 ring-1 ring-amber-200">{d.type.replace('_', ' ')}</span>
                    {d.suggestion}
                    {d.based_on_page && <span className="ml-1 text-[11px] text-slate-400">(builds on limitation, p.{d.based_on_page})</span>}
                  </li>
                ))}
              </ul>
            </div>
          )}
          {data.stated_limitations.length > 0 && (
            <div>
              <div className="mb-1.5 text-[11.5px] font-medium text-slate-600">Stated limitations used</div>
              <ul className="space-y-1.5">
                {data.stated_limitations.map((l) => (
                  <li key={l.index} className="text-[12.5px] leading-snug text-slate-600">
                    <span className="line-clamp-3 font-serif">“{l.text}”</span>{' '}
                    <PageChip page={l.page_number} onClick={() => openSource({ documentId: doc.id, documentName: doc.title, page: l.page_number })} />
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}
    </Card>
  )
}
