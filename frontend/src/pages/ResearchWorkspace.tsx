import React, { useCallback, useEffect, useState } from 'react';
import { MathMarkdown } from '../components/MathMarkdown';
import { BookOpen, Download, FileSpreadsheet, Loader2, Sparkles, Trash2 } from 'lucide-react';
import { api } from '../api/client';
import { useApp } from '../context/AppContext';
import { StatusBanner } from '../components/StatusBanner';

export const ResearchWorkspace: React.FC = () => {
  const { activeWorkspace, documents, showToast } = useApp();
  const [selectedIds, setSelectedIds] = useState<number[]>([]);
  const [reports, setReports] = useState<any[]>([]);
  const [loading, setLoading] = useState(false);

  const readyDocs = documents.filter((d) => d.status === 'ready');

  const loadReports = useCallback(() => {
    if (!activeWorkspace) return;
    api.get<any[]>(`/research/reports?workspace_id=${activeWorkspace.id}`).then(setReports).catch(() => {});
  }, [activeWorkspace]);

  useEffect(() => {
    loadReports();
  }, [loadReports]);

  const toggle = (id: number) => setSelectedIds((p) => (p.includes(id) ? p.filter((x) => x !== id) : [...p, id]));

  const runAction = async (type: 'analyze' | 'compare' | 'review') => {
    if (!activeWorkspace) return;
    const ids = selectedIds.length ? selectedIds : readyDocs.map((d) => d.id);
    if (type === 'analyze' && !ids.length) return showToast('Select a document', 'error');
    if (type !== 'analyze' && ids.length < 2) return showToast('Select at least 2 documents', 'error');
    setLoading(true);
    try {
      if (type === 'analyze') {
        await api.post('/research/analyze-paper', { workspace_id: activeWorkspace.id, document_id: ids[0] });
      } else if (type === 'compare') {
        await api.post('/research/compare-papers', { workspace_id: activeWorkspace.id, document_ids: ids });
      } else {
        await api.post('/research/literature-review', { workspace_id: activeWorkspace.id, document_ids: ids });
      }
      loadReports();
      showToast('Research report generated', 'success');
    } catch (e: any) {
      showToast(e.message, 'error');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Research Workspace</h1>
        <p className="text-sm text-slate-500 dark:text-slate-400 mt-1">
          Structured paper extraction, multi-paper comparison matrix (CSV/Excel export), and literature review synthesis.
        </p>
      </div>
      <StatusBanner />

      <div className="card p-4 space-y-3">
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <span className="font-semibold text-slate-500">Select Papers:</span>
          {readyDocs.map((d) => (
            <button
              key={d.id}
              onClick={() => toggle(d.id)}
              className={`badge py-1 px-2.5 cursor-pointer ${
                selectedIds.includes(d.id) ? 'bg-brand-600 text-white' : 'bg-slate-200 dark:bg-slate-800'
              }`}
            >
              {d.original_filename}
            </button>
          ))}
          {readyDocs.length === 0 && <span className="text-slate-400">Upload research papers in Document Library first.</span>}
        </div>
        <div className="flex flex-wrap gap-2">
          <button onClick={() => runAction('analyze')} disabled={loading} className="btn-primary text-xs">
            {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : <BookOpen className="w-4 h-4" />} Analyze Selected Paper
          </button>
          <button onClick={() => runAction('compare')} disabled={loading} className="btn-secondary text-xs">
            <FileSpreadsheet className="w-4 h-4" /> Compare Papers Matrix
          </button>
          <button onClick={() => runAction('review')} disabled={loading} className="btn-secondary text-xs">
            <Sparkles className="w-4 h-4" /> Draft Literature Review
          </button>
        </div>
      </div>

      <div className="space-y-4">
        {reports.map((r) => (
          <div key={r.id} className="card p-5 space-y-3">
            <div className="flex items-center justify-between gap-2 flex-wrap">
              <div>
                <span className="badge bg-brand-600/10 text-brand-600 dark:text-brand-400 uppercase text-[10px] mr-2">
                  {r.report_type.replace('_', ' ')}
                </span>
                <span className="font-semibold text-sm">{r.title}</span>
              </div>
              <div className="flex items-center gap-2">
                {r.report_type === 'comparison_matrix' && (
                  <>
                    <a href={`/api/research/reports/${r.id}/export?fmt=csv`} className="btn-secondary py-1 px-2.5 text-xs">
                      <Download className="w-3.5 h-3.5" /> CSV
                    </a>
                    <a href={`/api/research/reports/${r.id}/export?fmt=xlsx`} className="btn-secondary py-1 px-2.5 text-xs">
                      <Download className="w-3.5 h-3.5" /> Excel
                    </a>
                  </>
                )}
                <button onClick={async () => { await api.del(`/research/reports/${r.id}`); loadReports(); }} className="text-rose-500">
                  <Trash2 className="w-4 h-4" />
                </button>
              </div>
            </div>

            {r.report_type === 'paper_analysis' && r.content?.analysis && (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
                {Object.entries(r.content.analysis).map(([k, v]: [string, any]) => (
                  <div key={k} className="p-3 rounded-lg bg-slate-50 dark:bg-slate-800/50">
                    <div className="font-semibold uppercase text-[10px] text-slate-400 mb-1">{k.replace(/_/g, ' ')}</div>
                    {Array.isArray(v) ? (
                      <ul className="list-disc pl-4 space-y-0.5">{v.map((item, i) => <li key={i}>{String(item)}</li>)}</ul>
                    ) : (
                      <div className="leading-relaxed">{String(v)}</div>
                    )}
                  </div>
                ))}
              </div>
            )}

            {r.report_type === 'comparison_matrix' && r.content?.rows && (
              <div className="overflow-x-auto">
                <table className="w-full text-xs border border-slate-200 dark:border-slate-700">
                  <thead className="bg-slate-100 dark:bg-slate-800">
                    <tr>
                      {(r.content.columns || []).map((col: string) => (
                        <th key={col} className="p-2 text-left border-b border-slate-200 dark:border-slate-700">{col}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {r.content.rows.map((row: any, ri: number) => (
                      <tr key={ri} className="border-t border-slate-200 dark:border-slate-800">
                        <td className="p-2 font-semibold align-top">{row.dimension}</td>
                        {(r.content.columns || []).slice(1).map((col: string) => (
                          <td key={col} className="p-2 align-top">{row.values?.[col] || '—'}</td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}

            {r.report_type === 'literature_review' && r.content?.markdown && (
              <MathMarkdown className="text-sm">{r.content.markdown}</MathMarkdown>
            )}
          </div>
        ))}
        {reports.length === 0 && (
          <div className="card p-10 text-center text-sm text-slate-400">
            No research reports yet. Select papers above to analyze or compare.
          </div>
        )}
      </div>
    </div>
  );
};
