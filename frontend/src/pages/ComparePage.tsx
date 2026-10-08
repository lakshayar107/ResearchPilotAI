import { AlertTriangle, Check, FileText, GitCompareArrows, Info, Loader2, Scale, Sparkles, Upload } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Button, Card, EmptyState, EvidenceBadge, PageChip, PageHeader } from '../components/ui'
import { useApp } from '../hooks/useApp'
import { api } from '../services/api'
import type { CompareCell, CompareResponse } from '../types/api'
import { cx } from '../utils/format'

const DEFAULT_QUESTION = 'Compare the methodologies used in these two papers.'

export function ComparePage() {
  const { readyDocuments, navigate, openSource } = useApp()
  const [selected, setSelected] = useState<string[]>([])
  const [question, setQuestion] = useState(DEFAULT_QUESTION)
  const [result, setResult] = useState<CompareResponse | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  // Paper A = the first paper uploaded.
  const ordered = [...readyDocuments].sort((a, b) => a.created_at.localeCompare(b.created_at))

  useEffect(() => {
    setSelected((s) => {
      const ready = [...readyDocuments].sort((a, b) => a.created_at.localeCompare(b.created_at)).map((d) => d.id)
      const kept = s.filter((id) => ready.includes(id))
      return kept.length >= 2 ? kept : ready.slice(0, Math.min(2, ready.length))
    })
  }, [readyDocuments])

  if (readyDocuments.length < 2) {
    return (
      <>
        <PageHeader eyebrow="Compare" title="Compare papers" />
        <EmptyState icon={<GitCompareArrows className="size-5" />} title="Comparison needs at least two indexed papers" action={<Button variant="primary" icon={<Upload className="size-4" />} onClick={() => navigate({ page: 'library' })}>Upload another paper</Button>}>
          {readyDocuments.length === 1 ? 'You have one indexed paper. Add a second paper to compare problem, method, data, evaluation, findings and limitations side by side.' : 'Upload two papers to compare them side by side.'}
        </EmptyState>
      </>
    )
  }

  const run = async () => {
    setLoading(true)
    setError(null)
    try {
      setResult(await api.compare(ordered.filter((d) => selected.includes(d.id)).map((d) => d.id), question))
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setLoading(false)
    }
  }

  const docTitle = (id: string) => readyDocuments.find((d) => d.id === id)?.title ?? id

  return (
    <div>
      <PageHeader eyebrow="Compare" title="Compare papers" description="Each cell is evidence retrieved from that paper, with its page. ResearchPilot never ranks papers." />

      <Card className="p-4">
        <div className="mb-3 flex flex-wrap gap-1.5">
          {ordered.map((d) => {
            const on = selected.includes(d.id)
            return (
              <button
                key={d.id}
                onClick={() => setSelected((s) => (on ? s.filter((x) => x !== d.id) : s.length >= 4 ? s : [...s, d.id]))}
                className={cx('inline-flex max-w-[320px] items-center gap-1.5 rounded-full border px-3 py-1 text-[12.5px]', on ? 'border-ink-200 bg-ink-50 font-medium text-ink-800' : 'border-slate-200 text-slate-500 hover:text-slate-700')}
                title={d.title}
              >
                {on ? <Check className="size-3" /> : <FileText className="size-3" />}
                <span className="truncate">{d.title}</span>
              </button>
            )
          })}
        </div>
        <form
          className="flex gap-2"
          onSubmit={(e) => {
            e.preventDefault()
            run()
          }}
        >
          <input value={question} onChange={(e) => setQuestion(e.target.value)} className="h-11 flex-1 rounded-lg border border-slate-200 bg-white px-3.5 font-serif text-[16px] text-ink-950 outline-none focus:border-ink-500" placeholder="What should be compared?" />
          <Button type="submit" variant="primary" size="lg" loading={loading} disabled={selected.length < 2} icon={<Scale className="size-4" />}>
            Compare {selected.length} papers
          </Button>
        </form>
      </Card>

      {error && <Card className="mt-4 p-4 text-sm text-weak-700">{error}</Card>}

      {loading && !result && (
        <div className="mt-6 flex items-center gap-2 text-sm text-slate-500">
          <Loader2 className="size-4 animate-spin" /> Retrieving facet evidence from each paper…
        </div>
      )}

      {result && (
        <div className={cx('mt-5 animate-fade-in', loading && 'opacity-60')}>
          {result.caveats.length > 0 && (
            <div className="mb-3 rounded-xl border border-amber-200 bg-amber-50/70 px-4 py-3">
              {result.caveats.map((c, i) => (
                <div key={i} className={cx('flex items-start gap-2 text-[13px]', i === 0 ? 'font-medium text-amber-900' : 'mt-1 text-amber-800/90')}>
                  {i === 0 ? <AlertTriangle className="mt-0.5 size-4 shrink-0" /> : <Info className="mt-0.5 size-3.5 shrink-0" />}
                  {c}
                </div>
              ))}
            </div>
          )}

          {result.synthesis ? (
            <Card className="mb-3 p-4">
              <div className="mb-1.5 flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wide text-ink-700">
                <Sparkles className="size-3.5" /> Comparative synthesis — AI-generated from the evidence table below
              </div>
              <p className="font-serif text-[15px] leading-relaxed text-slate-800">{result.synthesis}</p>
            </Card>
          ) : (
            result.notice && (
              <div className="mb-3 flex items-center gap-2 text-[12.5px] text-slate-500">
                <Info className="size-3.5" /> {result.notice}
              </div>
            )
          )}

          <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-card">
            <table className="w-full min-w-[760px] table-fixed border-collapse text-left">
              <thead>
                <tr className="border-b border-slate-200 bg-slate-50/80">
                  <th className="w-[150px] px-4 py-3 text-[11px] font-semibold uppercase tracking-wide text-slate-500">Category</th>
                  {result.papers.map((p, i) => (
                    <th key={p.document_id} className="px-4 py-3 align-top">
                      <div className="text-[10.5px] font-semibold uppercase tracking-wide text-slate-400">Paper {String.fromCharCode(65 + i)}</div>
                      <div className="mt-0.5 line-clamp-2 font-serif text-[14px] font-semibold leading-snug text-ink-950" title={p.title}>
                        {p.title}
                      </div>
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {[...result.rows].sort((a, b) => Number(b.focus) - Number(a.focus)).map((row) => (
                  <tr key={row.key} className={cx('border-b border-slate-100 last:border-0', row.focus && 'bg-ink-50/50')}>
                    <td className="px-4 py-3.5 align-top">
                      <div className={cx('text-[13px] font-semibold', row.focus ? 'text-ink-800' : 'text-slate-700')}>{row.label}</div>
                      {row.focus && <div className="mt-1 inline-block rounded bg-ink-800 px-1.5 py-0.5 text-[10px] font-semibold uppercase text-white">Asked</div>}
                    </td>
                    {row.cells.map((cell) => (
                      <td key={cell.document_id} className="px-4 py-3.5 align-top">
                        <Cell cell={cell} onOpen={(page, chunkId, text, relevance) => openSource({ documentId: cell.document_id, documentName: docTitle(cell.document_id), page, chunkId, text, relevance })} />
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="mt-2 text-[11.5px] text-slate-400">Cells quote the most relevant sentences retrieved for each research facet{result.papers.some((p) => p.mode === 'llm') ? ' or an AI summary of them' : ''}. Click a page to open the source.</p>
        </div>
      )}
    </div>
  )
}

function Cell({ cell, onOpen }: { cell: CompareCell; onOpen: (page: number, chunkId?: string, text?: string, relevance?: number) => void }) {
  if (!cell.found) return <span className="text-[13px] italic text-slate-400">Not identified from the uploaded paper.</span>
  const src = (chunkId: string) => cell.sources.find((s) => s.chunk_id === chunkId)
  return (
    <div>
      <div className="mb-1.5">
        <EvidenceBadge status={cell.status} compact />
      </div>
      {cell.summary ? (
        <p className="text-[13px] leading-relaxed text-slate-700">
          {cell.summary.replace(/\s*\[\d+\]/g, '')}{' '}
          {cell.sources.map((s) => (
            <PageChip key={s.chunk_id} page={s.page_number} onClick={() => onOpen(s.page_number, s.chunk_id, s.text, s.relevance_score)} />
          ))}
        </p>
      ) : (
        <ul className="space-y-1.5">
          {cell.sentences.slice(0, 2).map((s, i) => (
            <li key={i} className="text-[13px] leading-relaxed text-slate-700">
              <span className="font-serif">“{s.sentence}”</span> <PageChip page={s.page_number} onClick={() => onOpen(s.page_number, s.chunk_id, src(s.chunk_id)?.text, src(s.chunk_id)?.relevance_score)} />
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
