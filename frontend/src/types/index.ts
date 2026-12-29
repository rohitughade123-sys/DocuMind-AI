export type PageKey =
  | 'overview'
  | 'library'
  | 'chat'
  | 'search'
  | 'study'
  | 'research'
  | 'compare'
  | 'graph'
  | 'insights'
  | 'analytics'
  | 'settings';

export interface Workspace {
  id: number;
  name: string;
  description: string;
  document_count: number;
  created_at: string;
}

export interface Collection {
  id: number;
  workspace_id: number;
  name: string;
  description: string;
  color: string;
  document_count: number;
}

export interface DocRecord {
  id: number;
  workspace_id: number;
  collection_id: number | null;
  filename: string;
  original_filename: string;
  file_type: string;
  file_size: number;
  file_hash: string;
  title: string;
  author: string;
  category: string;
  status: string;
  progress: number;
  status_message: string;
  error_message: string;
  page_count: number;
  chunk_count: number;
  word_count: number;
  table_count: number;
  is_scanned: boolean;
  ocr_used: boolean;
  ocr_confidence: number | null;
  failed_pages: Array<{ page: number; reason: string }>;
  embedding_model: string;
  created_at: string;
}

export interface Citation {
  source_number: number;
  document_id: number;
  document_name: string;
  page_number: number;
  section_heading?: string;
  snippet: string;
  content?: string;
  score: number;
  verified?: boolean;
}

export interface Conversation {
  id: number;
  workspace_id: number;
  title: string;
  document_ids: number[];
  message_count: number;
  created_at: string;
  updated_at: string;
}

export interface ChatMessage {
  id: number;
  conversation_id: number;
  role: 'user' | 'assistant' | 'system';
  content: string;
  citations: Citation[];
  follow_ups: string[];
  retrieval_debug: any;
  grounded: boolean;
  model_used: string;
  latency_ms: number | null;
  created_at: string;
}

export interface SearchResultItem {
  chunk_id: number;
  document_id: number;
  document_name: string;
  document_title: string;
  file_type: string;
  category: string;
  page_number: number;
  section_heading: string;
  content_type: string;
  content: string;
  snippet: string;
  score: number;
  relevance_label?: 'High' | 'Good' | 'Moderate';
  semantic_score: number | null;
  keyword_score: number | null;
  bm25_raw_score?: number | null;
  rrf_score?: number | null;
}

export interface EmbeddingStatus {
  model_name: string;
  version: string;
  dimension: number;
  is_semantic: boolean;
  fallback_active: boolean;
  reason: string;
  device: string;
}

export interface LLMStatus {
  provider: string;
  model: string;
  configured: boolean;
  message: string;
}

export interface HealthInfo {
  status: string;
  app: string;
  version: string;
  llm: LLMStatus;
  embedding_model: string;
  embedding?: EmbeddingStatus;
  ocr_available: boolean;
  ocr_message: string;
}

export interface ViewerTarget {
  documentId: number;
  pageNumber?: number;
  highlightQuery?: string;
}
