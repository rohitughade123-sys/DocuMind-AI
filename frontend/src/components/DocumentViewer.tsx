import React, { useEffect, useState } from 'react';
import { ChevronLeft, ChevronRight, Download, Search, Sparkles, X, ZoomIn, ZoomOut } from 'lucide-react';
import { api, getApiUrl } from '../api/client';
import { useApp } from '../context/AppContext';
import { DocRecord } from '../types';
import { MathMarkdown } from './MathMarkdown';

interface PageData {
  page_number: number;
  text: string;
  tables: string[][][];
  word_count: number;
  used_ocr: boolean;
  ocr_error: string;
  extraction_status: string;
  heading: string;
}

export const DocumentViewer: React.FC = () => {
  const { viewerTarget, closeViewer, activeWorkspace, showToast } = useApp();
  const [doc, setDoc] = useState<DocRecord | null>(null);
  const [pages, setPages] = useState<PageData[]>([]);
  const [currentPage, setCurrentPage] = useState(1);
  const [zoom, setZoom] = useState(100);
  const [viewMode, setViewMode] = useState<'text' | 'original'>('text');
  const [searchQuery, setSearchQuery] = useState('');
  const [explainText, setExplainText] = useState('');
  const [explanation, setExplanation] = useState('');
  const [explaining, setExplaining] = useState(false);

  useEffect(() => {
    if (!viewerTarget) return;
    api
      .get<{ document: DocRecord; pages: PageData[] }>(`/documents/${viewerTarget.documentId}/pages`)
      .then((res) => {
        setDoc(res.document);
        setPages(res.pages);
        setCurrentPage(viewerTarget.pageNumber || 1);
        setSearchQuery(viewerTarget.highlightQuery || '');
        setViewMode('text');
      })
      .catch((e) => showToast(e.message, 'error'));
  }, [viewerTarget, showToast]);

  if (!viewerTarget) return null;

  const pageObj = pages.find((p) => p.page_number === currentPage) || pages[0];
  const fileUrl = getApiUrl(`/documents/${viewerTarget.documentId}/file`);

  const handleExplain = async (mode: string) => {
    if (!activeWorkspace) return;
    const text = explainText.trim() || window.getSelection()?.toString().trim() || pageObj?.text.slice(0, 600) || '';
    if (!text) return;
    setExplainText(text);
    setExplaining(true);
    try {
      const res = await api.post<{ explanation: string }>('/study/explain', {
        workspace_id: activeWorkspace.id,
        document_id: doc?.id,
        selected_text: text,
        mode,
      });
      setExplanation(res.explanation);
    } catch (e: any) {
      setExplanation(`Error: ${e.message}`);
    } finally {
      setExplaining(false);
    }
  };

  const renderHighlighted = (text: string) => {
    const q = searchQuery.trim();
    if (!q || q.length < 2) return text;
    const parts = text.split(new RegExp(`(${q.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')})`, 'gi'));
    return parts.map((part, i) =>
      part.toLowerCase() === q.toLowerCase() ? (
        <mark key={i} className="bg-amber-300/60 dark:bg-amber-500/40 rounded px-0.5">
          {part}
        </mark>
      ) : (
        <React.Fragment key={i}>{part}</React.Fragment>
      )
    );
  };

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-black/40 backdrop-blur-xs">
      <div className="w-full max-w-4xl bg-white dark:bg-slate-900 border-l border-slate-200 dark:border-slate-800 h-full flex flex-col shadow-2xl">
        {/* Header */}
        <div className="h-14 px-4 border-b border-slate-200 dark:border-slate-800 flex items-center justify-between gap-3">
          <div className="min-w-0">
            <div className="font-semibold text-sm truncate">{doc?.original_filename || 'Loading document...'}</div>
            <div className="text-[11px] text-slate-500">
              {doc?.file_type.toUpperCase()} • {doc?.page_count} page(s) • {doc?.category}
            </div>
          </div>
          <div className="flex items-center gap-2">
            {doc?.file_type === 'pdf' && (
              <div className="flex rounded-lg border border-slate-300 dark:border-slate-700 overflow-hidden text-xs">
                <button
                  onClick={() => setViewMode('text')}
                  className={`px-2.5 py-1 ${viewMode === 'text' ? 'bg-brand-600 text-white' : 'hover:bg-slate-100 dark:hover:bg-slate-800'}`}
                >
                  Extracted
                </button>
                <button
                  onClick={() => setViewMode('original')}
                  className={`px-2.5 py-1 ${viewMode === 'original' ? 'bg-brand-600 text-white' : 'hover:bg-slate-100 dark:hover:bg-slate-800'}`}
                >
                  PDF View
                </button>
              </div>
            )}
            <a href={fileUrl} target="_blank" rel="noreferrer" className="btn-secondary py-1.5 px-2.5 text-xs">
              <Download className="w-3.5 h-3.5" /> Original
            </a>
            <button onClick={closeViewer} className="p-1.5 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800">
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>

        {/* Toolbar */}
        {viewMode === 'text' && (
          <div className="px-4 py-2 border-b border-slate-200 dark:border-slate-800 flex items-center justify-between gap-3 flex-wrap bg-slate-50/70 dark:bg-slate-950/50">
            <div className="flex items-center gap-1.5">
              <button
                onClick={() => setCurrentPage((p) => Math.max(1, p - 1))}
                disabled={currentPage <= 1}
                className="p-1 rounded hover:bg-slate-200 dark:hover:bg-slate-800 disabled:opacity-40"
              >
                <ChevronLeft className="w-4 h-4" />
              </button>
              <span className="text-xs font-medium px-1">
                Page {currentPage} / {Math.max(pages.length, 1)}
              </span>
              <button
                onClick={() => setCurrentPage((p) => Math.min(pages.length, p + 1))}
                disabled={currentPage >= pages.length}
                className="p-1 rounded hover:bg-slate-200 dark:hover:bg-slate-800 disabled:opacity-40"
              >
                <ChevronRight className="w-4 h-4" />
              </button>
            </div>
            <div className="flex items-center gap-2 flex-1 max-w-xs">
              <Search className="w-3.5 h-3.5 text-slate-400" />
              <input
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Highlight in page..."
                className="bg-transparent border-b border-slate-300 dark:border-slate-700 text-xs py-1 flex-1 focus:outline-none focus:border-brand-500"
              />
            </div>
            <div className="flex items-center gap-1 text-xs">
              <button onClick={() => setZoom((z) => Math.max(75, z - 10))} className="p-1 rounded hover:bg-slate-200 dark:hover:bg-slate-800">
                <ZoomOut className="w-3.5 h-3.5" />
              </button>
              <span>{zoom}%</span>
              <button onClick={() => setZoom((z) => Math.min(150, z + 10))} className="p-1 rounded hover:bg-slate-200 dark:hover:bg-slate-800">
                <ZoomIn className="w-3.5 h-3.5" />
              </button>
            </div>
          </div>
        )}

        {/* Body */}
        <div className="flex-1 flex overflow-hidden">
          {/* Page thumbnails sidebar */}
          {viewMode === 'text' && pages.length > 1 && (
            <div className="w-28 border-r border-slate-200 dark:border-slate-800 overflow-y-auto p-2 space-y-1.5 bg-slate-50/40 dark:bg-slate-950/30">
              {pages.map((p) => (
                <button
                  key={p.page_number}
                  onClick={() => setCurrentPage(p.page_number)}
                  className={`w-full text-left p-2 rounded-lg border text-[11px] transition-colors ${
                    p.page_number === currentPage
                      ? 'border-brand-500 bg-brand-600/10 text-brand-600 dark:text-brand-400'
                      : 'border-slate-200 dark:border-slate-800 hover:bg-slate-100 dark:hover:bg-slate-800'
                  }`}
                >
                  <div className="font-semibold">Page {p.page_number}</div>
                  <div className="text-[10px] text-slate-400">{p.word_count} words</div>
                </button>
              ))}
            </div>
          )}

          {/* Content area */}
          <div className="flex-1 overflow-y-auto p-6">
            {viewMode === 'original' && doc?.file_type === 'pdf' ? (
              <iframe src={`${fileUrl}#page=${currentPage}`} title="PDF Viewer" className="w-full h-full min-h-[600px] rounded-lg border border-slate-200 dark:border-slate-800" />
            ) : pageObj ? (
              <div style={{ fontSize: `${zoom}%` }} className="space-y-4">
                {pageObj.heading && <h3 className="text-base font-semibold text-brand-600 dark:text-brand-400">{pageObj.heading}</h3>}
                {pageObj.ocr_error && (
                  <div className="p-2.5 rounded-lg bg-amber-50 dark:bg-amber-500/10 border border-amber-300/60 text-xs text-amber-800 dark:text-amber-300">
                    OCR Warning: {pageObj.ocr_error}
                  </div>
                )}
                <div className="whitespace-pre-wrap leading-relaxed text-sm text-slate-800 dark:text-slate-200">
                  {pageObj.text ? renderHighlighted(pageObj.text) : <span className="text-slate-400 italic">No extractable text on this page.</span>}
                </div>
                {pageObj.tables && pageObj.tables.length > 0 && (
                  <div className="space-y-3 pt-4 border-t border-slate-200 dark:border-slate-800">
                    <div className="text-xs font-semibold uppercase text-slate-500">Extracted Tables ({pageObj.tables.length})</div>
                    {pageObj.tables.map((t, ti) => (
                      <div key={ti} className="overflow-x-auto rounded-lg border border-slate-200 dark:border-slate-700">
                        <table className="w-full text-xs">
                          <tbody>
                            {t.slice(0, 25).map((row, ri) => (
                              <tr key={ri} className={ri === 0 ? 'bg-slate-100 dark:bg-slate-800 font-semibold' : 'border-t border-slate-200 dark:border-slate-800'}>
                                {row.map((cell, ci) => (
                                  <td key={ci} className="px-2.5 py-1.5">{cell}</td>
                                ))}
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    ))}
                  </div>
                )}

                {/* Quick Explain Selected Text */}
                <div className="mt-6 pt-4 border-t border-slate-200 dark:border-slate-800">
                  <div className="flex items-center gap-2 text-xs font-semibold mb-2">
                    <Sparkles className="w-3.5 h-3.5 text-brand-500" /> Explain Selection (uses LLM API)
                  </div>
                  <div className="flex flex-wrap gap-2">
                    {['simple', 'technical', 'example', 'step_by_step'].map((m) => (
                      <button key={m} onClick={() => handleExplain(m)} disabled={explaining} className="btn-secondary text-xs py-1 px-2.5 capitalize">
                        {m.replace('_', ' ')}
                      </button>
                    ))}
                  </div>
                  {explaining && <div className="text-xs text-slate-400 mt-2">Generating explanation...</div>}
                  {explanation && (
                    <div className="mt-3 p-3 rounded-lg bg-brand-50/70 dark:bg-brand-500/10 border border-brand-200 dark:border-brand-500/30 text-xs">
                      <MathMarkdown>{explanation}</MathMarkdown>
                    </div>
                  )}
                </div>
              </div>
            ) : (
              <div className="text-sm text-slate-400">Loading page content...</div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
