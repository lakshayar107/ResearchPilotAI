import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { api, ApiError } from '../services/api'
import type { Health, NoteSource, PaperDocument, QueryResponse, SourceRef } from '../types/api'

export type Route =
  | { page: 'library' }
  | { page: 'overview'; docId?: string }
  | { page: 'ask' }
  | { page: 'compare' }
  | { page: 'notebook' }
  | { page: 'evaluation' }

export interface Toast {
  id: number
  kind: 'success' | 'error' | 'info'
  title: string
  message?: string
  action?: { label: string; onClick: () => void }
}

export interface ClientUpload {
  key: string
  filename: string
  fraction: number
  error?: string
}

export interface AskEntry {
  id: number
  question: string
  documentIds: string[]
  response?: QueryResponse
  error?: string
  loading: boolean
}

interface AppState {
  route: Route
  navigate: (route: Route) => void
  documents: PaperDocument[]
  documentsLoaded: boolean
  readyDocuments: PaperDocument[]
  health: Health | null
  backendDown: boolean
  refreshDocuments: () => Promise<void>
  uploads: ClientUpload[]
  uploadFiles: (files: File[]) => void
  deleteDocument: (doc: PaperDocument) => Promise<void>
  loadDemo: () => Promise<void>
  toasts: Toast[]
  toast: (t: Omit<Toast, 'id'>) => void
  dismissToast: (id: number) => void
  source: SourceRef | null
  openSource: (ref: SourceRef) => void
  closeSource: () => void
  saveEvidence: (args: { question?: string | null; answer?: string | null; evidence_status?: string | null; sources: NoteSource[] }) => Promise<void>
  ask: (question: string, documentIds: string[]) => Promise<void>
  askHistory: AskEntry[]
  askScope: string[] | null
  setAskScope: (ids: string[] | null) => void
}

const AppContext = createContext<AppState | null>(null)

function parseHash(): Route {
  const [, page, id] = window.location.hash.replace(/^#/, '').split('/')
  switch (page) {
    case 'overview':
      return { page: 'overview', docId: id }
    case 'ask':
    case 'compare':
    case 'notebook':
    case 'evaluation':
      return { page }
    default:
      return { page: 'library' }
  }
}

function routeToHash(route: Route) {
  return route.page === 'overview' && route.docId ? `#/overview/${route.docId}` : `#/${route.page}`
}

export function AppProvider({ children }: { children: ReactNode }) {
  const [route, setRoute] = useState<Route>(parseHash)
  const [documents, setDocuments] = useState<PaperDocument[]>([])
  const [documentsLoaded, setDocumentsLoaded] = useState(false)
  const [health, setHealth] = useState<Health | null>(null)
  const [backendDown, setBackendDown] = useState(false)
  const [uploads, setUploads] = useState<ClientUpload[]>([])
  const [toasts, setToasts] = useState<Toast[]>([])
  const [source, setSource] = useState<SourceRef | null>(null)
  const [askHistory, setAskHistory] = useState<AskEntry[]>([])
  const [askScope, setAskScope] = useState<string[] | null>(null)
  const toastId = useRef(0)
  const askId = useRef(0)
  const previousStatus = useRef<Record<string, string>>({})

  useEffect(() => {
    const onHash = () => setRoute(parseHash())
    window.addEventListener('hashchange', onHash)
    return () => window.removeEventListener('hashchange', onHash)
  }, [])

  const navigate = useCallback((r: Route) => {
    window.location.hash = routeToHash(r)
    setRoute(r)
    document.getElementById('main-scroll')?.scrollTo({ top: 0 })
  }, [])

  const toast = useCallback((t: Omit<Toast, 'id'>) => {
    const id = ++toastId.current
    setToasts((all) => [...all.slice(-3), { ...t, id }])
    window.setTimeout(() => setToasts((all) => all.filter((x) => x.id !== id)), t.kind === 'error' ? 9000 : 5000)
  }, [])
  const dismissToast = useCallback((id: number) => setToasts((all) => all.filter((x) => x.id !== id)), [])

  const refreshDocuments = useCallback(async () => {
    try {
      const docs = await api.listDocuments()
      // Announce documents that just finished processing.
      for (const d of docs) {
        const before = previousStatus.current[d.id]
        if (before === 'processing' && d.status === 'ready') toast({ kind: 'success', title: 'Paper indexed', message: `${d.title} — ${d.chunk_count} passages ready to search.` })
        if (before === 'processing' && d.status === 'error') toast({ kind: 'error', title: 'Processing failed', message: d.error ?? undefined })
        previousStatus.current[d.id] = d.status
      }
      setDocuments(docs)
      setDocumentsLoaded(true)
      setBackendDown(false)
    } catch (e) {
      if (e instanceof ApiError && e.code === 'backend_unavailable') setBackendDown(true)
    }
  }, [toast])

  const refreshHealth = useCallback(async () => {
    try {
      setHealth(await api.health())
      setBackendDown(false)
    } catch {
      setBackendDown(true)
      setHealth(null)
    }
  }, [])

  // Poll quickly while something is processing, slowly otherwise.
  const processing = documents.some((d) => d.status === 'processing') || uploads.length > 0
  useEffect(() => {
    refreshDocuments()
    const id = window.setInterval(refreshDocuments, processing ? 700 : 5000)
    return () => window.clearInterval(id)
  }, [refreshDocuments, processing])

  const modelLoading = health?.embedding_model.status !== 'loaded'
  useEffect(() => {
    refreshHealth()
    const id = window.setInterval(refreshHealth, processing || modelLoading ? 2000 : 8000)
    return () => window.clearInterval(id)
  }, [refreshHealth, processing, modelLoading])

  const uploadFiles = useCallback(
    (files: File[]) => {
      for (const file of files) {
        const key = `${file.name}-${Date.now()}-${Math.random()}`
        if (!file.name.toLowerCase().endsWith('.pdf')) {
          toast({ kind: 'error', title: 'Unsupported file', message: `“${file.name}” is not a PDF. Only PDF research papers are supported.` })
          continue
        }
        setUploads((u) => [...u, { key, filename: file.name, fraction: 0 }])
        api
          .upload(file, (fraction) => setUploads((u) => u.map((x) => (x.key === key ? { ...x, fraction } : x))))
          .then(async (doc) => {
            previousStatus.current[doc.id] = 'processing'
            setUploads((u) => u.filter((x) => x.key !== key))
            await refreshDocuments()
          })
          .catch((e: ApiError) => {
            setUploads((u) => u.filter((x) => x.key !== key))
            if (e.code === 'duplicate') {
              const existing = e.details.document_id as string
              toast({ kind: 'info', title: 'Already in your library', message: e.message, action: existing ? { label: 'Open', onClick: () => navigate({ page: 'overview', docId: existing }) } : undefined })
            } else {
              toast({ kind: 'error', title: `Could not add “${file.name}”`, message: e.message })
            }
          })
      }
    },
    [refreshDocuments, toast, navigate],
  )

  const deleteDocument = useCallback(
    async (doc: PaperDocument) => {
      try {
        await api.deleteDocument(doc.id)
        toast({ kind: 'success', title: 'Paper removed', message: doc.title })
        setAskScope((s) => (s ? s.filter((id) => id !== doc.id) : s))
        await refreshDocuments()
      } catch (e) {
        toast({ kind: 'error', title: 'Delete failed', message: (e as Error).message })
      }
    },
    [refreshDocuments, toast],
  )

  const loadDemo = useCallback(async () => {
    try {
      const r = await api.loadDemo()
      r.loaded.forEach((d) => (previousStatus.current[d.id] = 'processing'))
      toast({
        kind: 'info',
        title: r.loaded.length ? 'Loading synthetic demo dataset' : 'Demo dataset already loaded',
        message: 'These two papers are SYNTHETIC and clearly labelled as such. They are not real research.',
      })
      await refreshDocuments()
    } catch (e) {
      toast({ kind: 'error', title: 'Could not load demo dataset', message: (e as Error).message })
    }
  }, [refreshDocuments, toast])

  const saveEvidence = useCallback<AppState['saveEvidence']>(
    async (args) => {
      try {
        await api.createNote(args)
        toast({ kind: 'success', title: 'Saved to Research Notebook', message: args.sources.length ? `${args.sources[0].document} — page ${args.sources[0].page}` : undefined, action: { label: 'Open notebook', onClick: () => navigate({ page: 'notebook' }) } })
      } catch (e) {
        toast({ kind: 'error', title: 'Could not save', message: (e as Error).message })
      }
    },
    [toast, navigate],
  )

  const ask = useCallback(async (question: string, documentIds: string[]) => {
    const id = ++askId.current
    setAskHistory((h) => [{ id, question, documentIds, loading: true }, ...h].slice(0, 20))
    try {
      const response = await api.query(question, documentIds)
      setAskHistory((h) => h.map((e) => (e.id === id ? { ...e, loading: false, response } : e)))
    } catch (e) {
      setAskHistory((h) => h.map((x) => (x.id === id ? { ...x, loading: false, error: (e as Error).message } : x)))
    }
  }, [])

  const readyDocuments = useMemo(() => documents.filter((d) => d.status === 'ready'), [documents])

  const value: AppState = {
    route, navigate, documents, documentsLoaded, readyDocuments, health, backendDown, refreshDocuments,
    uploads, uploadFiles, deleteDocument, loadDemo, toasts, toast, dismissToast,
    source, openSource: setSource, closeSource: () => setSource(null), saveEvidence,
    ask, askHistory, askScope, setAskScope,
  }
  return <AppContext.Provider value={value}>{children}</AppContext.Provider>
}

export function useApp() {
  const ctx = useContext(AppContext)
  if (!ctx) throw new Error('useApp must be used inside AppProvider')
  return ctx
}
