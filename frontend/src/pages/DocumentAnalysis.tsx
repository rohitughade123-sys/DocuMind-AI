import React, { useCallback, useEffect, useState } from 'react';
import { Download, GitCompare, Loader2, Sparkles, Table2, Trash2 } from 'lucide-react';
import { api } from '../api/client';
import { useApp } from '../context/AppContext';
import { StatusBanner } from '../components/StatusBanner';

export const DocumentAnalysis: React.FC<{ initialTab?: 'extract' | 'compare' }> = ({ initialTab = 'extract' }) => {
  const { activeWorkspace, documents, showToast } = useApp();
  const [tab, setTab] = useState<'extract' | 'compare'>(initialTab);

  useEffect(() => {
    setTab(initialTab);
  }, [initialTab]);
  const [selectedDocId, setSelectedDocId] = useState<string>('');
  const [compareIds, setCompareIds] = useState<number[]>([]);
  const [extType, setExtType] = useState('entities');
  const [useLlm, setUseLlm] = useState(false);
  const [customInstr, setCustomInstr] = useState('');
  const [loading, setLoading] = useState(false);
  const [extractions, setExtractions] = useState<any[]>([]);
  const [comparisons, setComparisons] = useState<any[]>([]);

  const readyDocs = documents.filter((d) => d.status === 'ready');

  const refresh = useCallback(() => {
    if (!activeWorkspace) return;
    api.get<any[]>(`/analysis/extractions?workspace_id=${activeWorkspace.id}`).then(setExtractions).catch(() => {});
    api.get<any[]>(`/analysis/comparisons?workspace_id=${activeWorkspace.id}`).then(setComparisons).catch(() => {});
  }, [activeWorkspace]);

  useEffect(() => {
    refresh();
  }, [refresh]);

  const runExtraction = async () => {
    const docId = Number(selectedDocId) || readyDocs[0]?.id;
    if (!activeWorkspace || !docId) return showToast('Select a document first', 'error');
    setLoading(true);
    try {
      await api.post(`/analysis/extract?use_llm=${useLlm}`, {
        workspace_id: activeWorkspace.id,
        document_id: docId,
        extraction_type: extType,
        instructions: customInstr,
      });
      refresh();
      showToast('Extraction complete (JSON validated)', 'success');
    } catch (e: any) {
      showToast(e.message, 'error');
    } finally {
      setLoading(false);
    }
  };

  const runCompare = async () => {
    if (!activeWorkspace || compareIds.length < 2) return showToast('Select at least 2 documents', 'error');
    setLoading(true);
    try {
      await api.post('/analysis/compare', { workspace_id: activeWorkspace.id, document_ids: compareIds });
      refresh();
      showToast('Comparison report generated', 'success');
    } catch (e: any) {
      showToast(e.message, 'error');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Document Analysis & Extraction</h1>
        <p className="text-sm text-slate-500 dark:text-slate-400 mt-1">
          Extract entities, dates, figures, tables & structured JSON offline or with LLM, and compare documents side by side.
        </p>
      </div>
      <StatusBanner />

      <div className="flex gap-2 border-b border-slate-200 dark:border-slate-800 pb-2">
        <button onClick={() => setTab('extract')} className={`inline-flex items-center gap-2 px-3.5 py-2 rounded-lg text-sm font-medium ${tab === 'extract' ? 'bg-brand-600 text-white' : 'hover:bg-slate-100 dark:hover:bg-slate-800'}`}>
          <Table2 className="w-4 h-4" /> Structured Extraction
        </button>
        <button onClick={() => setTab('compare')} className={`inline-flex items-center gap-2 px-3.5 py-2 rounded-lg text-sm font-medium ${tab === 'compare' ? 'bg-brand-600 text-white' : 'hover:bg-slate-100 dark:hover:bg-slate-800'}`}>
          <GitCompare className="w-4 h-4" /> Compare Documents
        </button>
      </div>

      {tab === 'extract' && (
        <div className="space-y-4">
          <div className="card p-4 space-y-3">
            <div className="grid grid-cols-1 md:grid-cols-3 gap-2">
              <select value={selectedDocId} onChange={(e) => setSelectedDocId(e.target.value)} className="input-field text-xs">
                <option value="">Select document...</option>
                {readyDocs.map((d) => <option key={d.id} value={d.id}>{d.original_filename}</option>)}
              </select>
              <select value={extType} onChange={(e) => setExtType(e.target.value)} className="input-field text-xs">
                <option value="entities">Named Entities & Figures</option>
                <option value="key_values">Key-Value Pairs (LLM)</option>
                <option value="tables">Tables & Metrics (LLM)</option>
                <option value="custom_json">Custom JSON Schema (LLM)</option>
              </select>
              <label className="flex items-center gap-2 text-xs px-3">
                <input type="checkbox" checked={useLlm || extType !== 'entities'} disabled={extType !== 'entities'} onChange={(e) => setUseLlm(e.target.checked)} />
                <span>Use LLM API (unchecked = fast offline NER)</span>
              </label>
            </div>
            {extType === 'custom_json' && (
              <input value={customInstr} onChange={(e) => setCustomInstr(e.target.value)} placeholder="Describe the exact JSON fields to extract..." className="input-field text-xs" />
            )}
            <button onClick={runExtraction} disabled={loading} className="btn-primary text-xs">
              {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : <Sparkles className="w-4 h-4" />} Run Extraction
            </button>
          </div>

          {extractions.map((ex) => (
            <div key={ex.id} className="card p-4 space-y-3">
              <div className="flex items-center justify-between flex-wrap gap-2">
                <div className="text-sm font-semibold">
                  {ex.result?.document_name || `Doc #${ex.document_id}`}
                  <span className="badge bg-emerald-500/10 text-emerald-500 ml-2 text-[10px]">Valid JSON</span>
                  <span className="text-[11px] font-normal text-slate-400 ml-2">{ex.result?.method}</span>
                </div>
                <div className="flex gap-1.5">
                  <a href={`/api/analysis/extractions/${ex.id}/export?fmt=json`} className="btn-secondary py-1 px-2 text-xs"><Download className="w-3 h-3" /> JSON</a>
                  <a href={`/api/analysis/extractions/${ex.id}/export?fmt=csv`} className="btn-secondary py-1 px-2 text-xs"><Download className="w-3 h-3" /> CSV</a>
                  <a href={`/api/analysis/extractions/${ex.id}/export?fmt=xlsx`} className="btn-secondary py-1 px-2 text-xs"><Download className="w-3 h-3" /> XLSX</a>
                </div>
              </div>
              <pre className="p-3 rounded-lg bg-slate-950 text-cyan-200 text-xs overflow-x-auto max-h-72">
                {JSON.stringify(ex.result, null, 2)}
              </pre>
            </div>
          ))}
        </div>
      )}

      {tab === 'compare' && (
        <div className="space-y-4">
          <div className="card p-4 space-y-3">
            <div className="flex flex-wrap gap-2 text-xs">
              {readyDocs.map((d) => (
                <button
                  key={d.id}
                  onClick={() => setCompareIds((p) => (p.includes(d.id) ? p.filter((x) => x !== d.id) : [...p, d.id]))}
                  className={`badge py-1 px-2.5 cursor-pointer ${compareIds.includes(d.id) ? 'bg-brand-600 text-white' : 'bg-slate-200 dark:bg-slate-800'}`}
                >
                  {d.original_filename}
                </button>
              ))}
            </div>
            <button onClick={runCompare} disabled={loading} className="btn-primary text-xs">
              {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : <GitCompare className="w-4 h-4" />} Compare Selected Documents
            </button>
          </div>
          {comparisons.map((c) => (
            <div key={c.id} className="card p-5 space-y-3">
              <div className="flex items-center justify-between">
                <div className="font-semibold text-sm">{c.title}</div>
                <button onClick={async () => { await api.del(`/analysis/comparisons/${c.id}`); refresh(); }} className="text-rose-500">
                  <Trash2 className="w-4 h-4" />
                </button>
              </div>
              <p className="text-xs text-slate-600 dark:text-slate-300">{c.content?.summary}</p>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
                <div className="p-3 rounded-lg bg-emerald-500/10">
                  <div className="font-semibold text-emerald-600 dark:text-emerald-400 mb-1">Common Information</div>
                  <ul className="list-disc pl-4 space-y-1">{(c.content?.common_information || []).map((x: string, i: number) => <li key={i}>{x}</li>)}</ul>
                </div>
                <div className="p-3 rounded-lg bg-amber-500/10">
                  <div className="font-semibold text-amber-600 dark:text-amber-400 mb-1">Differences</div>
                  <ul className="list-disc pl-4 space-y-1">{(c.content?.differences || []).map((x: string, i: number) => <li key={i}>{x}</li>)}</ul>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
