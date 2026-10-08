import { Download, Eye, NotebookPen, Quote, Trash2 } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Button, Card, EmptyState, EvidenceBadge, Eyebrow, PageHeader, Skeleton } from '../components/ui'
import { useApp } from '../hooks/useApp'
import { api } from '../services/api'
import type { EvidenceStatus, Note } from '../types/api'
import { downloadText, formatDateTime } from '../utils/format'

export function NotebookPage() {
  const { openSource, toast, navigate } = useApp()
  const [notes, setNotes] = useState<Note[] | null>(null)
  const [error, setError] = useState<string | null>(null)

  const load = () =>
    api
      .listNotes()
      .then(setNotes)
      .catch((e) => setError(e.message))
  useEffect(() => {
    load()
  }, [])

  const remove = async (note: Note) => {
    try {
      await api.deleteNote(note.id)
      setNotes((n) => n?.filter((x) => x.id !== note.id) ?? null)
      toast({ kind: 'success', title: 'Note deleted' })
    } catch (e) {
      toast({ kind: 'error', title: 'Delete failed', message: (e as Error).message })
    }
  }

  const exportMarkdown = () => {
    const md = (notes ?? [])
      .map((n) => {
        const lines = [`## ${n.question ?? 'Saved evidence'}`, `_Saved ${formatDateTime(n.created_at)}${n.evidence_status ? ` · evidence: ${n.evidence_status}` : ''}_`, '']
        if (n.answer) lines.push(`**Answer:** ${n.answer}`, '')
        n.sources.forEach((s) => lines.push(`> "${s.quote}"`, `> — ${s.document}, page ${s.page}`, ''))
        return lines.join('\n')
      })
      .join('\n---\n\n')
    downloadText('researchpilot-notebook.md', `# ResearchPilot Research Notebook\n\n${md}`, 'text/markdown')
  }

  return (
    <div className="mx-auto max-w-[980px]">
      <PageHeader
        eyebrow="Research notebook"
        title="Saved evidence"
        description="Questions, answers and the exact passages that support them — each with its paper and page."
        actions={notes && notes.length > 0 && <Button icon={<Download className="size-4" />} onClick={exportMarkdown}>Export Markdown</Button>}
      />
      {error ? (
        <Card className="p-4 text-sm text-weak-700">{error}</Card>
      ) : !notes ? (
        <div className="space-y-3">
          <Skeleton className="h-40 rounded-xl" />
          <Skeleton className="h-40 rounded-xl" />
        </div>
      ) : notes.length === 0 ? (
        <EmptyState icon={<NotebookPen className="size-5" />} title="Your notebook is empty" action={<Button variant="primary" onClick={() => navigate({ page: 'ask' })}>Ask a question</Button>}>
          Use “Save Evidence” on any answer or passage to keep it here with its source and page.
        </EmptyState>
      ) : (
        <div className="space-y-4">
          {notes.map((n) => (
            <Card key={n.id} className="overflow-hidden">
              <div className="flex items-start justify-between gap-4 px-5 pt-4">
                <div className="min-w-0">
                  <Eyebrow className="mb-1">Research note · {formatDateTime(n.created_at)}</Eyebrow>
                  <h3 className="font-serif text-[18px] font-semibold leading-snug text-ink-950">{n.question ?? 'Saved evidence'}</h3>
                </div>
                <div className="flex shrink-0 items-center gap-2">
                  {n.evidence_status && ['strong', 'possible', 'insufficient'].includes(n.evidence_status) && <EvidenceBadge status={n.evidence_status as EvidenceStatus} compact />}
                  <Button size="sm" variant="ghost" icon={<Trash2 className="size-3.5" />} onClick={() => remove(n)} aria-label="Delete note" />
                </div>
              </div>
              {n.answer && (
                <div className="px-5 pt-2">
                  <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">Answer</div>
                  <p className="mt-0.5 text-[14px] leading-relaxed text-slate-700">{n.answer.replace(/\s*\[\d+\]/g, '')}</p>
                </div>
              )}
              <div className="mt-3 space-y-2 border-t border-slate-100 bg-slate-50/60 px-5 py-3">
                <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">Evidence</div>
                {n.sources.map((s, i) => (
                  <div key={i} className="flex gap-3 rounded-lg border border-slate-200 bg-white p-3">
                    <Quote className="mt-0.5 size-4 shrink-0 text-amber-400" />
                    <div className="min-w-0 flex-1">
                      <p className="line-clamp-4 font-serif text-[14px] leading-relaxed text-slate-800">{s.quote}</p>
                      <div className="mt-1.5 flex items-center gap-2 text-[12px] text-slate-500">
                        <span className="truncate font-medium text-slate-700">{s.document}</span>
                        <span className="shrink-0 rounded bg-ink-800 px-1.5 py-0.5 text-[11px] font-semibold text-white">Page {s.page}</span>
                        {s.document_id && (
                          <button
                            className="ml-auto inline-flex shrink-0 items-center gap-1 font-medium text-ink-700 hover:underline"
                            onClick={() => openSource({ documentId: s.document_id!, documentName: s.document, page: s.page, chunkId: s.chunk_id ?? undefined, text: s.quote, section: s.section ?? undefined, relevance: s.relevance_score ?? undefined })}
                          >
                            <Eye className="size-3.5" /> View source
                          </button>
                        )}
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            </Card>
          ))}
        </div>
      )}
    </div>
  )
}
