import { ServerCrash } from 'lucide-react'
import { Sidebar } from './components/Sidebar'
import { SourceViewer } from './components/SourceViewer'
import { Toasts } from './components/Toasts'
import { AppProvider, useApp } from './hooks/useApp'
import { AskPage } from './pages/AskPage'
import { ComparePage } from './pages/ComparePage'
import { EvaluationPage } from './pages/EvaluationPage'
import { LibraryPage } from './pages/LibraryPage'
import { NotebookPage } from './pages/NotebookPage'
import { OverviewPage } from './pages/OverviewPage'

function Shell() {
  const { route, backendDown } = useApp()
  return (
    <div className="flex h-full">
      <Sidebar />
      <main id="main-scroll" className="min-w-0 flex-1 overflow-y-auto">
        {backendDown && (
          <div className="sticky top-0 z-30 flex items-center gap-2.5 border-b border-weak-100 bg-weak-50 px-8 py-2.5 text-[13px] text-weak-700">
            <ServerCrash className="size-4 shrink-0" />
            <span>
              <b>Backend unavailable.</b> Start the API server: <code className="rounded bg-white px-1.5 py-0.5 font-mono text-[12px]">cd backend &amp;&amp; .venv\Scripts\python -m uvicorn app.main:app --port 8000</code>
            </span>
          </div>
        )}
        <div className="mx-auto max-w-[1360px] px-8 py-7">
          {route.page === 'library' && <LibraryPage />}
          {route.page === 'overview' && <OverviewPage docId={route.docId} />}
          {route.page === 'ask' && <AskPage />}
          {route.page === 'compare' && <ComparePage />}
          {route.page === 'notebook' && <NotebookPage />}
          {route.page === 'evaluation' && <EvaluationPage />}
        </div>
      </main>
      <SourceViewer />
      <Toasts />
    </div>
  )
}

export default function App() {
  return (
    <AppProvider>
      <Shell />
    </AppProvider>
  )
}
