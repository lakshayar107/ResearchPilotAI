import type {
  CompareResponse,
  DirectionsResponse,
  EvalMetrics,
  EvalRecord,
  Health,
  Note,
  NoteSource,
  Overview,
  PaperDocument,
  Passage,
  QueryResponse,
} from '../types/api'

/** Error carrying the backend's stable error code and a user-friendly message. */
export class ApiError extends Error {
  code: string
  status: number
  details: Record<string, unknown>

  constructor(message: string, code: string, status: number, details: Record<string, unknown> = {}) {
    super(message)
    this.code = code
    this.status = status
    this.details = details
  }
}

const BACKEND_DOWN = new ApiError(
  'The ResearchPilot backend is not reachable. Start it with: uvicorn app.main:app --port 8000 (in the backend folder).',
  'backend_unavailable',
  0,
)

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await fetch(path, {
      ...init,
      headers: init?.body && !(init.body instanceof FormData) ? { 'Content-Type': 'application/json', ...init?.headers } : init?.headers,
    })
  } catch {
    throw BACKEND_DOWN
  }
  if (response.status === 502 || response.status === 504) throw BACKEND_DOWN
  const data = await response.json().catch(() => null)
  if (!response.ok) {
    const err = data?.error
    throw new ApiError(err?.message ?? `Request failed (HTTP ${response.status})`, err?.code ?? 'http_error', response.status, err?.details ?? {})
  }
  return data as T
}

const json = (body: unknown): RequestInit => ({ method: 'POST', body: JSON.stringify(body) })

export const api = {
  health: () => request<Health>('/api/health'),

  listDocuments: () => request<{ documents: PaperDocument[] }>('/api/documents').then((r) => r.documents),
  getDocument: (id: string) => request<PaperDocument>(`/api/documents/${id}`),
  deleteDocument: (id: string) => request<{ deleted: string }>(`/api/documents/${id}`, { method: 'DELETE' }),
  overview: (id: string, refresh = false) => request<Overview>(`/api/documents/${id}/overview${refresh ? '?refresh=true' : ''}`),
  directions: (id: string) => request<DirectionsResponse>(`/api/documents/${id}/directions`),
  loadDemo: () => request<{ loaded: PaperDocument[]; already_present: string[] }>('/api/demo/load', { method: 'POST' }),

  /** Upload with real byte-level progress (fetch cannot report upload progress). */
  upload: (file: File, onProgress: (fraction: number) => void) =>
    new Promise<PaperDocument>((resolve, reject) => {
      const xhr = new XMLHttpRequest()
      xhr.open('POST', '/api/documents/upload')
      xhr.upload.onprogress = (e) => e.lengthComputable && onProgress(e.loaded / e.total)
      xhr.onerror = () => reject(BACKEND_DOWN)
      xhr.onload = () => {
        let data: any = null
        try {
          data = JSON.parse(xhr.responseText)
        } catch {
          /* non-JSON response */
        }
        if (xhr.status >= 200 && xhr.status < 300) resolve(data)
        else if (xhr.status === 502 || xhr.status === 504 || xhr.status === 0) reject(BACKEND_DOWN)
        else reject(new ApiError(data?.error?.message ?? `Upload failed (HTTP ${xhr.status})`, data?.error?.code ?? 'upload_failed', xhr.status, data?.error?.details ?? {}))
      }
      const form = new FormData()
      form.append('file', file)
      xhr.send(form)
    }),

  query: (question: string, documentIds: string[]) => request<QueryResponse>('/api/chat/query', json({ question, document_ids: documentIds })),
  passage: (chunkId: string) => request<Passage>(`/api/passages/${encodeURIComponent(chunkId)}`),
  pageImageUrl: (docId: string, page: number, chunkId?: string) =>
    `/api/documents/${docId}/pages/${page}/image${chunkId ? `?chunk_id=${encodeURIComponent(chunkId)}` : ''}`,
  pdfUrl: (docId: string, page?: number) => `/api/documents/${docId}/file${page ? `#page=${page}` : ''}`,

  compare: (documentIds: string[], question: string) => request<CompareResponse>('/api/compare', json({ document_ids: documentIds, question })),

  listNotes: () => request<{ notes: Note[] }>('/api/notebook').then((r) => r.notes),
  createNote: (note: { question?: string | null; answer?: string | null; evidence_status?: string | null; sources: NoteSource[]; note?: string | null }) =>
    request<Note>('/api/notebook', json(note)),
  deleteNote: (id: string) => request<{ deleted: string }>(`/api/notebook/${id}`, { method: 'DELETE' }),

  listEvaluation: () => request<{ records: EvalRecord[]; metrics: EvalMetrics }>('/api/evaluation'),
  createEvaluation: (rec: { question: string; expected_answer?: string | null; expected_page?: number | null; document_id?: string | null; expects_answer: boolean }) =>
    request<EvalRecord>('/api/evaluation', json(rec)),
  runEvaluation: (id: string) => request<EvalRecord>(`/api/evaluation/${id}/run`, { method: 'POST' }),
  updateEvaluation: (id: string, patch: Partial<Pick<EvalRecord, 'answer_correct' | 'evidence_correct' | 'expected_answer' | 'expected_page' | 'expects_answer'>>) =>
    request<EvalRecord>(`/api/evaluation/${id}`, { method: 'PATCH', body: JSON.stringify(patch) }),
  deleteEvaluation: (id: string) => request<{ deleted: string }>(`/api/evaluation/${id}`, { method: 'DELETE' }),
}
