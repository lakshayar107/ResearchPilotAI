import { Check, Download, FlaskConical, Minus, Play, PlayCircle, Plus, Trash2, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Button, Card, EmptyState, EvidenceBadge, Eyebrow, PageHeader, Skeleton } from '../components/ui'
import { useApp } from '../hooks/useApp'
import { api } from '../services/api'
import type { EvalMetrics, EvalRecord, Ratio } from '../types/api'
import { cx, downloadText, formatPercent } from '../utils/format'

export function EvaluationPage() {
  const { readyDocuments, toast } = useApp()
  const [records, setRecords] = useState<EvalRecord[] | null>(null)
  const [metrics, setMetrics] = useState<EvalMetrics | null>(null)
  const [running, setRunning] = useState<Set<string>>(new Set())
  const [showForm, setShowForm] = useState(false)

  const load = () =>
    api
      .listEvaluation()
      .then((r) => {
        setRecords(r.records)
        setMetrics(r.metrics)
      })
      .catch((e) => toast({ kind: 'error', title: 'Could not load evaluation', message: e.message }))
  useEffect(() => {
    load()
  }, []) // eslint-disable-line react-hooks/exhaustive-deps

  const run = async (id: string) => {
    setRunning((s) => new Set(s).add(id))
    try {
      await api.runEvaluation(id)
    } catch (e) {
      toast({ kind: 'error', title: 'Run failed', message: (e as Error).message })
    } finally {
      setRunning((s) => {
        const n = new Set(s)
        n.delete(id)
        return n
      })
      await load()
    }
  }
  const runAll = async () => {
    for (const r of records ?? []) await run(r.id)
  }
  const judge = async (id: string, field: 'answer_correct' | 'evidence_correct', value: boolean | null) => {
    await api.updateEvaluation(id, { [field]: value })
    await load()
  }
  const remove = async (id: string) => {
    await api.deleteEvaluation(id)
    await load()
  }

  const exportCsv = () => {
    const esc = (v: unknown) => `"${String(v ?? '').replace(/"/g, '""')}"`
    const header = ['question', 'expected_answer', 'expected_page', 'expects_answer', 'evidence_status', 'retrieved_page', 'retrieved_evidence', 'system_answer', 'answer_correct', 'evidence_correct', 'page_correct', 'missing_evidence_handled']
    const rows = (records ?? []).map((r) => [r.question, r.expected_answer, r.expected_page, r.expects_answer, r.evidence_status, r.retrieved_page, r.retrieved[0]?.quote, r.system_answer, r.answer_correct, r.evidence_correct, r.page_correct, r.missing_handled].map(esc).join(','))
    downloadText('researchpilot-evaluation.csv', [header.join(','), ...rows].join('\n'), 'text/csv')
  }

  return (
    <div>
      <PageHeader
        eyebrow="Evaluation"
        title="System evaluation"
        description="Write test questions with the expected answer and page, run them through the real pipeline, and judge the results. Metrics below are computed only from records you have run and judged."
        actions={
          <>
            {records && records.length > 0 && (
              <>
                <Button icon={<Download className="size-4" />} onClick={exportCsv}>
                  Export CSV
                </Button>
                <Button icon={<PlayCircle className="size-4" />} onClick={runAll} loading={running.size > 0}>
                  Run all
                </Button>
              </>
            )}
            <Button variant="primary" icon={<Plus className="size-4" />} onClick={() => setShowForm((v) => !v)}>
              Add test question
            </Button>
          </>
        }
      />

      {metrics && <MetricsRow metrics={metrics} />}

      {showForm && (
        <NewRecordForm
          documents={readyDocuments}
          onCancel={() => setShowForm(false)}
          onCreate={async (rec) => {
            try {
              await api.createEvaluation(rec)
              await load()
              toast({ kind: 'success', title: 'Test question added' })
            } catch (e) {
              toast({ kind: 'error', title: 'Could not add', message: (e as Error).message })
            }
          }}
        />
      )}

      <div className="mt-4">
        {!records ? (
          <Skeleton className="h-56 rounded-xl" />
        ) : records.length === 0 ? (
          <EmptyState icon={<FlaskConical className="size-5" />} title="No test questions yet" action={<Button variant="primary" icon={<Plus className="size-4" />} onClick={() => setShowForm(true)}>Add test question</Button>}>
            Add around 10 questions about your papers — include some whose answer is <b>not</b> in the paper to measure missing-evidence handling. No results are pre-filled.
          </EmptyState>
        ) : (
          <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-card">
            <table className="w-full min-w-[1180px] border-collapse text-left text-[12.5px]">
              <thead className="border-b border-slate-200 bg-slate-50/80 text-[10.5px] font-semibold uppercase tracking-wide text-slate-500">
                <tr>
                  <th className="px-3 py-2.5">Question</th>
                  <th className="px-3 py-2.5">Expected answer</th>
                  <th className="px-3 py-2.5">Retrieved evidence</th>
                  <th className="px-3 py-2.5 text-center">Exp. page</th>
                  <th className="px-3 py-2.5 text-center">Ret. page</th>
                  <th className="px-3 py-2.5 text-center">Answer correct?</th>
                  <th className="px-3 py-2.5 text-center">Evidence correct?</th>
                  <th className="px-3 py-2.5 text-center">Page correct?</th>
                  <th className="px-3 py-2.5 text-center">Missing evidence handled?</th>
                  <th className="px-3 py-2.5" />
                </tr>
              </thead>
              <tbody>
                {records.map((r) => (
                  <tr key={r.id} className="border-b border-slate-100 align-top last:border-0">
                    <td className="w-[200px] px-3 py-3">
                      <div className="font-medium text-slate-800">{r.question}</div>
                      <div className="mt-1 text-[11px] text-slate-400">{r.expects_answer ? 'Answerable' : 'Not in paper (missing-evidence test)'}</div>
                      {r.evidence_status && <div className="mt-1.5"><EvidenceBadge status={r.evidence_status} compact /></div>}
                    </td>
                    <td className="w-[180px] px-3 py-3 text-slate-600">{r.expected_answer || <span className="text-slate-300">—</span>}</td>
                    <td className="w-[300px] px-3 py-3">
                      {r.run_at ? (
                        r.retrieved[0] ? (
                          <div>
                            <p className="line-clamp-3 font-serif text-[13px] text-slate-700">“{r.retrieved[0].quote}”</p>
                            <div className="mt-1 text-[11px] text-slate-400">
                              {r.retrieved[0].document} · {r.retrieved[0].relevance_score == null ? (r.retrieved[0].source ?? "document metadata") : `relevance ${r.retrieved[0].relevance_score.toFixed(2)}`}
                            </div>
                          </div>
                        ) : (
                          <span className="text-slate-400">No passages</span>
                        )
                      ) : (
                        <span className="text-slate-400">Not run yet</span>
                      )}
                    </td>
                    <td className="px-3 py-3 text-center font-mono">{r.expected_page ?? '—'}</td>
                    <td className="px-3 py-3 text-center font-mono">{r.run_at ? (r.retrieved_page ?? '—') : '—'}</td>
                    <td className="px-3 py-3 text-center">
                      {r.expects_answer ? <Judge value={r.answer_correct} disabled={!r.run_at} onChange={(v) => judge(r.id, 'answer_correct', v)} /> : <NA />}
                    </td>
                    <td className="px-3 py-3 text-center">
                      {r.expects_answer ? <Judge value={r.evidence_correct} disabled={!r.run_at} onChange={(v) => judge(r.id, 'evidence_correct', v)} /> : <NA />}
                    </td>
                    <td className="px-3 py-3 text-center">
                      <Auto value={r.page_correct} hint={r.page_in_top_k != null ? `In top-k: ${r.page_in_top_k ? 'yes' : 'no'}` : undefined} />
                    </td>
                    <td className="px-3 py-3 text-center">{r.expects_answer ? <NA /> : <Auto value={r.missing_handled} />}</td>
                    <td className="px-3 py-3">
                      <div className="flex justify-end gap-1">
                        <Button size="sm" icon={<Play className="size-3.5" />} loading={running.has(r.id)} onClick={() => run(r.id)}>
                          {r.run_at ? 'Re-run' : 'Run'}
                        </Button>
                        <Button size="sm" variant="ghost" icon={<Trash2 className="size-3.5" />} onClick={() => remove(r.id)} aria-label="Delete" />
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <p className="mt-2 text-[11.5px] text-slate-400">
          Page correct is computed automatically (expected page = top retrieved page). Answer and evidence correctness are judged by a human. Missing-evidence handling is correct when an unanswerable question receives “Insufficient Evidence”.
        </p>
      </div>
    </div>
  )
}

function MetricsRow({ metrics }: { metrics: EvalMetrics }) {
  const items: { label: string; ratio: Ratio; note: string }[] = [
    { label: 'Answer correctness', ratio: metrics.answer_correctness, note: 'human-judged' },
    { label: 'Evidence correctness', ratio: metrics.evidence_correctness, note: 'human-judged' },
    { label: 'Page accuracy (top-1)', ratio: metrics.page_accuracy_top1, note: 'automatic' },
    { label: 'Page hit (top-k)', ratio: metrics.page_hit_top_k, note: 'automatic' },
    { label: 'Missing-evidence handling', ratio: metrics.missing_evidence_handling, note: 'automatic' },
  ]
  return (
    <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
      {items.map((m) => (
        <Card key={m.label} className="p-4">
          <Eyebrow className="normal-case tracking-normal">{m.label}</Eyebrow>
          <div className="mt-1 font-mono text-[26px] font-semibold text-ink-950">{formatPercent(m.ratio.value)}</div>
          <div className="text-[11.5px] text-slate-500">
            {m.ratio.total ? `${m.ratio.correct} / ${m.ratio.total} judged` : 'no judged records'} · {m.note}
          </div>
        </Card>
      ))}
      <div className="col-span-full -mt-1 text-[11.5px] text-slate-400">
        {metrics.records} test question{metrics.records === 1 ? '' : 's'} · {metrics.run} run. Values are shown only when there is at least one judged record — nothing is estimated.
      </div>
    </div>
  )
}

function Judge({ value, onChange, disabled }: { value: boolean | null; onChange: (v: boolean | null) => void; disabled?: boolean }) {
  return (
    <div className={cx('inline-flex rounded-lg border border-slate-200 p-0.5', disabled && 'opacity-40')}>
      <button disabled={disabled} onClick={() => onChange(value === true ? null : true)} className={cx('rounded-md p-1', value === true ? 'bg-strong-600 text-white' : 'text-slate-400 hover:text-strong-600')} aria-label="Correct">
        <Check className="size-3.5" />
      </button>
      <button disabled={disabled} onClick={() => onChange(value === false ? null : false)} className={cx('rounded-md p-1', value === false ? 'bg-weak-600 text-white' : 'text-slate-400 hover:text-weak-600')} aria-label="Incorrect">
        <X className="size-3.5" />
      </button>
    </div>
  )
}

function Auto({ value, hint }: { value: boolean | null; hint?: string }) {
  if (value == null) return <span className="text-slate-300">—</span>
  return (
    <span title={hint} className={cx('inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-semibold', value ? 'bg-strong-50 text-strong-700' : 'bg-weak-50 text-weak-700')}>
      {value ? <Check className="size-3" /> : <X className="size-3" />}
      {value ? 'Yes' : 'No'}
    </span>
  )
}

const NA = () => <Minus className="mx-auto size-3.5 text-slate-300" aria-label="Not applicable" />

function NewRecordForm({
  documents,
  onCreate,
  onCancel,
}: {
  documents: { id: string; title: string }[]
  onCreate: (r: { question: string; expected_answer: string | null; expected_page: number | null; document_id: string | null; expects_answer: boolean }) => Promise<void>
  onCancel: () => void
}) {
  const [question, setQuestion] = useState('')
  const [answer, setAnswer] = useState('')
  const [page, setPage] = useState('')
  const [docId, setDocId] = useState(documents[0]?.id ?? '')
  const [answerable, setAnswerable] = useState(true)
  const [busy, setBusy] = useState(false)
  const input = 'h-9 w-full rounded-lg border border-slate-200 bg-white px-3 text-sm outline-none focus:border-ink-500'
  return (
    <Card className="mt-4 p-4">
      <form
        className="grid gap-3 md:grid-cols-[2fr_1.5fr_1.5fr_90px]"
        onSubmit={async (e) => {
          e.preventDefault()
          if (question.trim().length < 3) return
          setBusy(true)
          await onCreate({ question: question.trim(), expected_answer: answer.trim() || null, expected_page: answerable && page ? Number(page) : null, document_id: docId || null, expects_answer: answerable })
          setBusy(false)
          setQuestion('')
          setAnswer('')
          setPage('')
        }}
      >
        <label className="text-xs font-medium text-slate-600">
          Question
          <input className={cx(input, 'mt-1')} value={question} onChange={(e) => setQuestion(e.target.value)} placeholder="e.g. What dataset was used?" />
        </label>
        <label className="text-xs font-medium text-slate-600">
          Paper
          <select className={cx(input, 'mt-1')} value={docId} onChange={(e) => setDocId(e.target.value)}>
            <option value="">All indexed papers</option>
            {documents.map((d) => (
              <option key={d.id} value={d.id}>
                {d.title}
              </option>
            ))}
          </select>
        </label>
        <label className="text-xs font-medium text-slate-600">
          Expected answer
          <input className={cx(input, 'mt-1')} value={answer} onChange={(e) => setAnswer(e.target.value)} placeholder={answerable ? 'Short reference answer' : 'Not in the paper'} />
        </label>
        <label className="text-xs font-medium text-slate-600">
          Exp. page
          <input className={cx(input, 'mt-1')} type="number" min={1} value={page} disabled={!answerable} onChange={(e) => setPage(e.target.value)} />
        </label>
        <div className="col-span-full flex items-center justify-between">
          <label className="flex items-center gap-2 text-[13px] text-slate-600">
            <input type="checkbox" checked={!answerable} onChange={(e) => setAnswerable(!e.target.checked)} className="size-4 accent-ink-800" />
            The answer is <b>not</b> in the paper (missing-evidence test)
          </label>
          <div className="flex gap-2">
            <Button type="button" variant="ghost" onClick={onCancel}>
              Close
            </Button>
            <Button type="submit" variant="primary" loading={busy} disabled={question.trim().length < 3}>
              Add
            </Button>
          </div>
        </div>
      </form>
    </Card>
  )
}
