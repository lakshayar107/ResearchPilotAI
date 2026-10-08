export type EvidenceStatus = 'strong' | 'possible' | 'insufficient'

export type DocumentStage =
  | 'uploaded'
  | 'extracting'
  | 'preprocessing'
  | 'chunking'
  | 'embedding'
  | 'analyzing'
  | 'indexing'
  | 'ready'
  | 'error'

export interface Mention {
  name: string
  count: number
  pages: number[]
}

export interface SectionInfo {
  title: string
  category: string
  page_number: number
}

export interface DocumentMetadata {
  sections?: SectionInfo[]
  paragraph_count?: number
  sentence_count?: number
  keyphrases?: { phrase: string; score: number }[]
  metrics?: Mention[]
  datasets?: Mention[]
  embedding_model?: string
  embedding_dimension?: number
  index_backend?: string
  processing_ms?: Record<string, number>
  removed_header_blocks?: number
  pdf_metadata?: Record<string, string>
  bibliography?: Bibliography
}

export type BibliographicSource = 'pdf_metadata' | 'front_matter'

/** Bibliographic record extracted at ingestion. Unknown fields are null / empty. */
export interface Bibliography {
  title: string | null
  title_source: BibliographicSource | null
  authors: string[]
  authors_source: BibliographicSource | null
  authors_evidence: { page: number; text: string } | null
  publication_date: string | null
  publication_year: number | null
  publication_source: BibliographicSource | null
  publication_evidence: { page: number; text: string } | null
  venue: string | null
  venue_evidence: { page: number; text: string } | null
}

/** One paper's answer to a bibliographic question (authors / publication / venue / title). */
export interface BibliographicItem {
  document_id: string
  document: string
  field: 'authors' | 'publication' | 'venue' | 'title'
  value: string
  values: string[]
  answer: string
  source: BibliographicSource | null
  source_label: string | null
  page: number | null
  evidence_text: string | null
  chunk_id: string | null
}

export interface PaperDocument {
  id: string
  filename: string
  title: string
  authors: string | null
  status: 'processing' | 'ready' | 'error'
  stage: DocumentStage
  progress: { done: number | null; total: number | null } | null
  error: string | null
  page_count: number
  chunk_count: number
  word_count: number
  file_size: number
  is_demo: boolean
  created_at: string
  metadata: DocumentMetadata
}

export interface Source {
  index: number
  document: string
  document_id: string
  document_name: string
  page: number
  page_number: number
  section: string
  section_category: string
  quote: string
  text: string
  chunk_id: string
  relevance_score: number
  semantic_score: number
  role_score: number | null
  structure_adjustment: number
  matched_query: string
  cited: boolean
  supporting: boolean
}

export interface EvidenceAssessment {
  status: EvidenceStatus
  label: string
  explanation: string
  top_relevance: number | null
  supporting_count: number
  missing_terms: string[]
  thresholds: { strong: number; possible: number }
}

export interface LLMStatus {
  state: 'fallback' | 'configured' | 'connected' | 'error'
  provider: string
  model: string | null
  last_error: string | null
}

export interface QueryResponse {
  question: string
  answer: string
  answer_mode: 'llm' | 'extractive' | 'insufficient' | 'metadata' | 'none'
  notice: string | null
  evidence_status: EvidenceStatus
  evidence: EvidenceAssessment
  sources: Source[]
  bibliography?: BibliographicItem[]
  extractive_sentences?: { sentence: string; passage_index: number; score: number }[]
  pipeline: {
    route?: 'semantic_retrieval' | 'bibliographic_metadata' | 'bibliographic_fallback'
    intent?: string
    facets: string[]
    passages_searched: number
    documents_searched: number
    top_k: number
    timings_ms: Record<string, number>
    llm: LLMStatus
  }
}

export interface FacetSource {
  chunk_id: string
  document_id: string
  page_number: number
  section: string
  text: string
  relevance_score: number
}

export interface FacetSentence {
  sentence: string
  passage_index: number
  score: number
  page_number: number
  section: string
  chunk_id: string
}

export interface OverviewFacet {
  key: string
  label: string
  status: EvidenceStatus
  found: boolean
  mode: 'llm' | 'extractive' | 'not_found'
  summary: string | null
  sentences: FacetSentence[]
  sources: FacetSource[]
}

export interface Overview {
  document_id: string
  mode: 'llm' | 'extractive'
  notice: string | null
  generated_at: string
  facets: OverviewFacet[]
}

export interface DirectionsResponse {
  document_id: string
  label: string
  status: 'ok' | 'no_limitations' | 'llm_unavailable' | 'error'
  message: string | null
  stated_limitations: { index: number; text: string; page_number: number }[]
  directions: { type: string; suggestion: string; based_on_page: number | null }[]
}

export interface CompareCell {
  document_id: string
  status: EvidenceStatus
  found: boolean
  summary: string | null
  sentences: FacetSentence[]
  sources: FacetSource[]
}

export interface CompareResponse {
  question: string | null
  papers: { document_id: string; title: string; datasets: string[]; metrics: string[]; mode: string }[]
  rows: { key: string; label: string; focus: boolean; cells: CompareCell[] }[]
  focus: string[]
  caveats: string[]
  synthesis: string | null
  synthesis_mode: 'llm' | 'none'
  notice: string | null
}

export interface NoteSource {
  document: string
  document_id?: string | null
  page: number
  section?: string | null
  quote: string
  relevance_score?: number | null
  chunk_id?: string | null
}

export interface Note {
  id: string
  question: string | null
  answer: string | null
  evidence_status: string | null
  sources: NoteSource[]
  note: string | null
  created_at: string
}

export interface EvalRecord {
  id: string
  question: string
  expected_answer: string | null
  expected_page: number | null
  document_id: string | null
  expects_answer: boolean
  system_answer: string | null
  evidence_status: EvidenceStatus | null
  retrieved: { page: number | null; document: string; quote: string; relevance_score: number | null; cited: boolean; source?: string }[]
  retrieved_page: number | null
  answer_correct: boolean | null
  evidence_correct: boolean | null
  page_correct: boolean | null
  page_in_top_k?: boolean
  missing_handled: boolean | null
  created_at: string
  run_at: string | null
}

export interface Ratio {
  correct: number
  total: number
  value: number | null
}

export interface EvalMetrics {
  records: number
  run: number
  answer_correctness: Ratio
  evidence_correctness: Ratio
  page_accuracy_top1: Ratio
  page_hit_top_k: Ratio
  missing_evidence_handling: Ratio
}

export interface Health {
  backend: 'ok'
  embedding_model: { name: string; status: 'not_loaded' | 'loading' | 'loaded' | 'error'; error: string | null; load_seconds: number | null; dimension: number | null }
  vector_index: { backend: string; passages: number }
  documents: { total: number; indexed: number; processing: number; failed: number }
  llm: LLMStatus
  thresholds: { strong: number; possible: number }
}

export interface Passage {
  chunk_id: string
  document_id: string
  document_name: string
  page_number: number
  page_count: number
  section: string
  text: string
  previous: { chunk_id: string; page_number: number; section: string; text: string } | null
  next: { chunk_id: string; page_number: number; section: string; text: string } | null
  has_highlight: boolean
}

/** What the source viewer needs to open a passage. */
export interface SourceRef {
  documentId: string
  documentName: string
  page: number
  chunkId?: string
  section?: string
  text?: string
  relevance?: number
}
