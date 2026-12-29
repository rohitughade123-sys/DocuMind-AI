import React, { useEffect, useState } from 'react';
import {
  AlertTriangle,
  Bookmark,
  ChevronDown,
  ChevronUp,
  ExternalLink,
  FileSearch,
  FileText,
  Loader2,
  Search,
  Trash2,
} from 'lucide-react';
import { api } from '../api/client';
import { useApp } from '../context/AppContext';
import { Collection, SearchResultItem } from '../types';

interface SearchMeta {
  latency_ms: number;
  candidates_evaluated: number;
  vector_backend: string;
  embedding_model: string;
  is_true_semantic: boolean;
  fallback_active: boolean;
  fallback_reason: string;
  mode: string;
  reranked?: boolean;
  reindexed_docs?: number;
}

const RELEVANCE_STYLES: Record<string, string> = {
  High: 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 border border-emerald-500/20',
  Good: 'bg-brand-500/15 text-brand-700 dark:text-brand-300 border border-brand-500/20',
  Moderate: 'bg-slate-200 dark:bg-slate-800 text-slate-600 dark:text-slate-300',
};

export const SmartSearch: React.FC = () => {
  const { activeWorkspace, documents, openViewer, showToast } = useApp();
  const [query, setQuery] = useState('');
  const [mode, setMode] = useState<'hybrid' | 'semantic' | 'keyword'>('hybrid');
  const [fileType, setFileType] = useState('');
  const [category, setCategory] = useState('');
  const [collectionId, setCollectionId] = useState('');
  const [docFilter, setDocFilter] = useState('');
  const [pageNum, setPageNum] = useState('');
  const [collections, setCollections] = useState<Collection[]>([]);
  const [loading, setLoading] = useState(false);
  const [results, setResults] = useState<SearchResultItem[]>([]);
  const [meta, setMeta] = useState<SearchMeta | null>(null);
  const [showDiagnostics, setShowDiagnostics] = useState(false);
  const [savedSearches, setSavedSearches] = useState<Array<{ id: number; query: string; mode: string; result_count: number }>>([]);

  const loadMeta = () => {
    if (!activeWorkspace) return;
    api.get<any[]>(`/search/saved?workspace_id=${activeWorkspace.id}`).then(setSavedSearches).catch(() => {});
    api.get<Collection[]>(`/collections?workspace_id=${activeWorkspace.id}`).then(setCollections).catch(() => {});
  };

  useEffect(() => {
    loadMeta();
  }, [activeWorkspace]);

  const runSearch = async (save = false, overrideQ?: string, overrideMode?: 'hybrid' | 'semantic' | 'keyword') => {
    const q = (overrideQ ?? query).trim();
    const activeMode = overrideMode ?? mode;
    if (!q || !activeWorkspace) return;
    setLoading(true);
    try {
      const res = await api.post<any>('/search', {
        workspace_id: activeWorkspace.id,
        query: q,
        mode: activeMode,
        top_k: 10,
        document_ids: docFilter ? [Number(docFilter)] : null,
        collection_id: collectionId ? Number(collectionId) : null,
        file_types: fileType ? [fileType] : null,
        category: category || null,
        page_number: pageNum ? Number(pageNum) : null,
        save_search: save,
      });
      setResults(res.results || []);
      setMeta({
        latency_ms: res.latency_ms,
        candidates_evaluated: res.candidates_evaluated,
        vector_backend: res.vector_backend,
        embedding_model: res.embedding_model,
        is_true_semantic: !!res.is_true_semantic,
        fallback_active: !!res.fallback_active,
        fallback_reason: res.fallback_reason || '',
        mode: res.mode,
        reranked: !!res.reranked,
        reindexed_docs: res.reindexed_docs || 0,
      });
      if (res.reindexed_docs > 0) {
        showToast(`Upgraded index for ${res.reindexed_docs} document(s) with semantic embeddings.`, 'info');
      }
      if (save) {
        loadMeta();
        showToast('Search saved', 'success');
      }
    } catch (e: any) {
      showToast(e.message, 'error');
    } finally {
      setLoading(false);
    }
  };

  const highlight = (text: string) => {
    const stop = new Set(['the', 'and', 'for', 'with', 'that', 'this', 'from', 'what', 'how', 'are', 'where']);
    const terms = query
      .trim()
      .split(/[^a-zA-Z0-9]+/)
      .filter((t) => t.length > 2 && !stop.has(t.toLowerCase()));
    if (!terms.length) return text;
    const escaped = terms.map((t) => t.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'));
    const parts = text.split(new RegExp(`(${escaped.join('|')})`, 'gi'));
    return parts.map((p, i) =>
      terms.some((t) => t.toLowerCase() === p.toLowerCase()) ? (
        <mark key={i} className="bg-amber-200/80 dark:bg-amber-500/35 text-slate-900 dark:text-amber-100 rounded px-0.5">
          {p}
        </mark>
      ) : (
        <React.Fragment key={i}>{p}</React.Fragment>
      )
    );
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Smart Search</h1>
        <p className="text-sm text-slate-500 dark:text-slate-400 mt-1">
          Find exact definitions, concepts, and relevant passages across your documents — even when phrased differently.
        </p>
      </div>

      {/* Search bar + filters */}
      <div className="card p-4 space-y-3">
        <div className="flex flex-wrap gap-2">
          <div className="relative flex-1 min-w-[260px]">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
            <input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && runSearch(false)}
              placeholder="Ask a concept or search keywords (e.g. 'How is gradient descent explained?')"
              className="input-field pl-9"
            />
          </div>
          <select value={mode} onChange={(e) => setMode(e.target.value as any)} className="input-field w-40">
            <option value="hybrid">Hybrid (Best)</option>
            <option value="semantic">Semantic Meaning</option>
            <option value="keyword">Exact Keywords</option>
          </select>
          <button onClick={() => runSearch(false)} disabled={loading || !query.trim()} className="btn-primary">
            {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : <FileSearch className="w-4 h-4" />} Search
          </button>
          <button onClick={() => runSearch(true)} disabled={loading || !query.trim()} className="btn-secondary" title="Save this search">
            <Bookmark className="w-4 h-4" />
          </button>
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-5 gap-2">
          <select value={docFilter} onChange={(e) => setDocFilter(e.target.value)} className="input-field text-xs py-1.5">
            <option value="">All Documents</option>
            {documents.map((d) => (
              <option key={d.id} value={d.id}>{d.original_filename}</option>
            ))}
          </select>
          <select value={collectionId} onChange={(e) => setCollectionId(e.target.value)} className="input-field text-xs py-1.5">
            <option value="">All Collections</option>
            {collections.map((c) => (
              <option key={c.id} value={c.id}>{c.name}</option>
            ))}
          </select>
          <select value={fileType} onChange={(e) => setFileType(e.target.value)} className="input-field text-xs py-1.5">
            <option value="">All File Types</option>
            <option value="pdf">PDF</option>
            <option value="docx">DOCX</option>
            <option value="pptx">PPTX</option>
            <option value="xlsx">XLSX</option>
            <option value="txt">TXT</option>
          </select>
          <select value={category} onChange={(e) => setCategory(e.target.value)} className="input-field text-xs py-1.5">
            <option value="">All Categories</option>
            <option value="Research Paper">Research Paper</option>
            <option value="Textbook / Study">Textbook / Study</option>
            <option value="Report">Report</option>
            <option value="Presentation">Presentation</option>
            <option value="Spreadsheet">Spreadsheet</option>
            <option value="Notes">Notes</option>
            <option value="General">General</option>
          </select>
          <input
            type="number"
            min={1}
            value={pageNum}
            onChange={(e) => setPageNum(e.target.value)}
            placeholder="Page # (optional)"
            className="input-field text-xs py-1.5"
          />
        </div>
      </div>

      {/* Honest fallback banner if sentence-transformers is unavailable */}
      {meta?.fallback_active && (
        <div className="rounded-xl border border-amber-300/70 dark:border-amber-500/30 bg-amber-50 dark:bg-amber-500/10 px-4 py-2.5 flex items-center gap-2.5 text-xs text-amber-900 dark:text-amber-200">
          <AlertTriangle className="w-4 h-4 shrink-0 text-amber-500" />
          <span>
            <strong>Lexical fallback active:</strong> Genuine transformer semantic search is unavailable ({meta.fallback_reason}).
            Results are currently ranked primarily using BM25 keyword matching.
          </span>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-4 gap-5">
        <div className="lg:col-span-3 space-y-3">
          {meta && (
            <div className="flex items-center justify-between flex-wrap gap-2 text-xs text-slate-500 px-1">
              <span>
                {results.length === 0
                  ? 'No sufficiently relevant passages found'
                  : `Showing ${results.length} relevant ${results.length === 1 ? 'passage' : 'passages'}`}
              </span>
              <button
                onClick={() => setShowDiagnostics((v) => !v)}
                className="inline-flex items-center gap-1 text-xs font-medium text-slate-500 hover:text-brand-500"
              >
                {showDiagnostics ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
                Search Diagnostics
              </button>
            </div>
          )}

          {/* Optional expandable Search Diagnostics */}
          {meta && showDiagnostics && (
            <div className="card p-4 bg-slate-50/70 dark:bg-slate-900/60 text-xs grid grid-cols-2 sm:grid-cols-4 gap-3">
              <div>
                <div className="text-slate-400">Retrieval Method</div>
                <div className="font-semibold capitalize mt-0.5">{meta.mode}{meta.reranked ? ' + Rerank' : ''}</div>
              </div>
              <div>
                <div className="text-slate-400">Embedding Model</div>
                <div className="font-mono text-[11px] mt-0.5 truncate" title={meta.embedding_model}>
                  {meta.embedding_model}
                </div>
              </div>
              <div>
                <div className="text-slate-400">Passages Scanned</div>
                <div className="font-semibold mt-0.5">{meta.candidates_evaluated} chunks</div>
              </div>
              <div>
                <div className="text-slate-400">Latency</div>
                <div className="font-semibold mt-0.5">{meta.latency_ms} ms</div>
              </div>
            </div>
          )}

          {results.map((r) => (
            <div key={r.chunk_id} className="card p-4 space-y-2.5 hover:border-brand-500/40 transition-colors">
              <div className="flex items-start justify-between gap-3 flex-wrap">
                <div className="flex items-center gap-2 min-w-0">
                  <FileText className="w-4 h-4 text-brand-500 shrink-0" />
                  <span className="font-semibold text-sm truncate">{r.document_title || r.document_name}</span>
                  <span className="badge bg-slate-200 dark:bg-slate-800 text-slate-700 dark:text-slate-200 shrink-0">
                    Page {r.page_number}
                  </span>
                  {r.relevance_label && (
                    <span className={`badge shrink-0 ${RELEVANCE_STYLES[r.relevance_label] || RELEVANCE_STYLES.Moderate}`}>
                      {r.relevance_label} match
                    </span>
                  )}
                </div>
                <button
                  onClick={() => openViewer({ documentId: r.document_id, pageNumber: r.page_number, highlightQuery: query })}
                  className="btn-secondary py-1.5 px-3 text-xs shrink-0"
                >
                  <ExternalLink className="w-3.5 h-3.5" /> Open Document
                </button>
              </div>

              {r.section_heading && (
                <div className="text-xs font-medium text-brand-600 dark:text-brand-400">
                  {r.section_heading}
                </div>
              )}

              <p className="text-sm text-slate-700 dark:text-slate-300 leading-relaxed">{highlight(r.snippet)}</p>

              {/* Technical scores only visible inside expanded Search Diagnostics */}
              {showDiagnostics && (
                <div className="pt-2 border-t border-slate-200 dark:border-slate-800 text-[11px] text-slate-400 flex flex-wrap gap-4 font-mono">
                  {meta?.is_true_semantic && r.semantic_score !== null && (
                    <span>Semantic Cosine: {r.semantic_score.toFixed(3)}</span>
                  )}
                  {r.keyword_score !== null && <span>BM25 (cal): {r.keyword_score.toFixed(3)}</span>}
                  {r.bm25_raw_score !== undefined && r.bm25_raw_score !== null && (
                    <span>BM25 raw: {r.bm25_raw_score.toFixed(2)}</span>
                  )}
                  {r.rrf_score !== undefined && r.rrf_score !== null && (
                    <span>RRF: {r.rrf_score.toFixed(5)}</span>
                  )}
                </div>
              )}
            </div>
          ))}

          {!loading && meta && results.length === 0 && (
            <div className="card p-10 text-center space-y-2">
              <div className="text-sm font-medium text-slate-700 dark:text-slate-300">No strong matches found</div>
              <p className="text-xs text-slate-400">
                Try rephrasing your question, switching to <strong>Hybrid (Best)</strong>, or clearing active filters.
              </p>
            </div>
          )}

          {!meta && !loading && (
            <div className="card p-10 text-center space-y-3">
              <FileSearch className="w-8 h-8 mx-auto text-slate-400 opacity-60" />
              <div className="text-sm text-slate-500">Search across your uploaded documents by meaning or exact phrase.</div>
              <div className="flex flex-wrap justify-center gap-2">
                {['neural network architecture', 'gradient descent', 'bias parameter', 'linear regression loss function'].map((q) => (
                  <button
                    key={q}
                    onClick={() => {
                      setQuery(q);
                      runSearch(false, q);
                    }}
                    className="btn-secondary text-xs py-1.5 px-3"
                  >
                    {q}
                  </button>
                ))}
              </div>
            </div>
          )}
        </div>

        {/* Saved Searches */}
        <div className="card p-4 h-fit space-y-2">
          <div className="text-xs font-semibold uppercase tracking-wider text-slate-500">Saved Searches</div>
          {savedSearches.length === 0 ? (
            <div className="text-xs text-slate-400 py-3">Click the bookmark icon to save frequent searches.</div>
          ) : (
            savedSearches.map((s) => (
              <div key={s.id} className="flex items-center justify-between gap-2 text-xs p-2 rounded-lg bg-slate-50 dark:bg-slate-800/50">
                <button
                  onClick={() => {
                    setQuery(s.query);
                    const m = s.mode as 'hybrid' | 'semantic' | 'keyword';
                    setMode(m);
                    runSearch(false, s.query, m);
                  }}
                  className="text-left truncate flex-1 hover:text-brand-500"
                >
                  {s.query}
                </button>
                <button
                  onClick={async () => {
                    await api.del(`/search/saved/${s.id}`);
                    loadMeta();
                  }}
                  className="text-rose-500"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                </button>
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
};
