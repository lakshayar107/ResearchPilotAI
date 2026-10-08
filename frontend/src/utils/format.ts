import type { DocumentStage, EvidenceStatus } from '../types/api'

export const formatDate = (iso: string) =>
  new Date(iso).toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' })

export const formatDateTime = (iso: string) =>
  new Date(iso).toLocaleString(undefined, { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })

export const formatBytes = (bytes: number) =>
  bytes < 1024 * 1024 ? `${Math.max(1, Math.round(bytes / 1024))} KB` : `${(bytes / 1024 / 1024).toFixed(1)} MB`

export const formatScore = (score: number | null | undefined) => (score == null ? '—' : score.toFixed(2))

export const formatPercent = (value: number | null) => (value == null ? '—' : `${Math.round(value * 100)}%`)

export const formatMs = (ms: number | undefined) => (ms == null ? '—' : ms < 1000 ? `${Math.round(ms)} ms` : `${(ms / 1000).toFixed(1)} s`)

export const STATUS_LABEL: Record<EvidenceStatus, string> = {
  strong: 'Strong Evidence',
  possible: 'Possible Evidence — Verify',
  insufficient: 'Insufficient Evidence',
}

/** Real ingestion stages reported by the backend, in order. */
export const PIPELINE_STAGES: { key: DocumentStage; label: string }[] = [
  { key: 'uploaded', label: 'Uploading' },
  { key: 'extracting', label: 'Extracting pages' },
  { key: 'preprocessing', label: 'Cleaning text' },
  { key: 'chunking', label: 'Creating passages' },
  { key: 'embedding', label: 'Generating semantic embeddings' },
  { key: 'analyzing', label: 'Classifying rhetorical roles' },
  { key: 'indexing', label: 'Building retrieval index' },
]

export const SECTION_CATEGORY_LABEL: Record<string, string> = {
  front_matter: 'Front matter',
  abstract: 'Abstract',
  introduction: 'Introduction',
  related_work: 'Related work',
  methodology: 'Method',
  data: 'Data',
  experiments: 'Experiments',
  evaluation: 'Evaluation',
  results: 'Results',
  discussion: 'Discussion',
  limitations: 'Limitations',
  conclusion: 'Conclusion',
  references: 'References',
  appendix: 'Appendix',
  acknowledgements: 'Acknowledgements',
  other: 'Other',
}

export function downloadText(filename: string, text: string, type = 'text/plain') {
  const url = URL.createObjectURL(new Blob([text], { type }))
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  a.click()
  URL.revokeObjectURL(url)
}

export const cx = (...classes: (string | false | null | undefined)[]) => classes.filter(Boolean).join(' ')
