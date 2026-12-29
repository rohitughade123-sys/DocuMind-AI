import React, { useEffect, useState } from 'react';
import { CheckCircle2, Save, ShieldAlert } from 'lucide-react';
import { api } from '../api/client';
import { useApp } from '../context/AppContext';

export const Settings: React.FC = () => {
  const { refreshHealth, showToast } = useApp();
  const [cfg, setCfg] = useState<any>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    api.get<any>('/settings').then(setCfg).catch(() => {});
  }, []);

  const handleSave = async () => {
    if (!cfg) return;
    setSaving(true);
    try {
      const updated = await api.patch<any>('/settings', {
        llm_provider: cfg.llm_provider,
        gemini_model: cfg.gemini_model,
        openai_model: cfg.openai_model,
        openai_base_url: cfg.openai_base_url,
        chunk_size: Number(cfg.chunk_size),
        chunk_overlap: Number(cfg.chunk_overlap),
        top_k: Number(cfg.top_k),
        use_sentence_transformers: !!cfg.use_sentence_transformers,
        use_cross_encoder: !!cfg.use_cross_encoder,
      });
      setCfg((p: any) => ({ ...p, ...updated }));
      await refreshHealth();
      showToast('Settings saved', 'success');
    } catch (e: any) {
      showToast(e.message, 'error');
    } finally {
      setSaving(false);
    }
  };

  if (!cfg) return <div className="text-sm text-slate-400">Loading settings...</div>;

  return (
    <div className="space-y-6 max-w-3xl">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Settings & System Status</h1>
        <p className="text-sm text-slate-500 dark:text-slate-400 mt-1">
          Configure LLM provider, RAG chunking parameters, and inspect local NLP & OCR readiness.
        </p>
      </div>

      {/* Provider status card */}
      <div className="card p-5 space-y-4">
        <div className="font-semibold text-sm">LLM Provider Status</div>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
          <div className="p-3 rounded-lg bg-slate-50 dark:bg-slate-800/60 flex items-center justify-between">
            <span>GEMINI_API_KEY</span>
            {cfg.has_gemini_key ? (
              <span className="inline-flex items-center gap-1 text-emerald-500 font-medium"><CheckCircle2 className="w-3.5 h-3.5" /> Configured</span>
            ) : (
              <span className="inline-flex items-center gap-1 text-amber-500 font-medium"><ShieldAlert className="w-3.5 h-3.5" /> Missing in .env</span>
            )}
          </div>
          <div className="p-3 rounded-lg bg-slate-50 dark:bg-slate-800/60 flex items-center justify-between">
            <span>OPENAI_API_KEY</span>
            {cfg.has_openai_key ? (
              <span className="inline-flex items-center gap-1 text-emerald-500 font-medium"><CheckCircle2 className="w-3.5 h-3.5" /> Configured</span>
            ) : (
              <span className="text-slate-400">Not set</span>
            )}
          </div>
          <div className="p-3 rounded-lg bg-slate-50 dark:bg-slate-800/60 flex items-center justify-between">
            <span>Active Embeddings</span>
            <span className="font-mono text-[11px] truncate max-w-[160px]">{cfg.active_embedding_model}</span>
          </div>
          <div className="p-3 rounded-lg bg-slate-50 dark:bg-slate-800/60 flex items-center justify-between">
            <span>Tesseract OCR</span>
            <span className={cfg.ocr_available ? 'text-emerald-500 font-medium' : 'text-amber-500'}>
              {cfg.ocr_available ? 'Ready' : 'Not installed'}
            </span>
          </div>
        </div>
        <p className="text-xs text-slate-500">
          API keys are never stored in browser code or committed to Git. Set them in your project-root{' '}
          <code className="font-mono bg-slate-200 dark:bg-slate-800 px-1 rounded">.env</code> file (see <code className="font-mono">.env.example</code>).
        </p>
      </div>

      {/* Editable config */}
      <div className="card p-5 space-y-4">
        <div className="font-semibold text-sm">Provider & RAG Configuration</div>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-sm">
          <div>
            <label className="text-xs text-slate-500">Active LLM Provider</label>
            <select value={cfg.llm_provider} onChange={(e) => setCfg({ ...cfg, llm_provider: e.target.value })} className="input-field mt-1">
              <option value="gemini">Google Gemini API</option>
              <option value="openai_compatible">OpenAI-Compatible API</option>
              <option value="none">None (Local Retrieval Only)</option>
            </select>
          </div>
          <div>
            <label className="text-xs text-slate-500">Gemini Model</label>
            <input value={cfg.gemini_model} onChange={(e) => setCfg({ ...cfg, gemini_model: e.target.value })} className="input-field mt-1" />
          </div>
          <div>
            <label className="text-xs text-slate-500">OpenAI-Compatible Base URL</label>
            <input value={cfg.openai_base_url} onChange={(e) => setCfg({ ...cfg, openai_base_url: e.target.value })} className="input-field mt-1" />
          </div>
          <div>
            <label className="text-xs text-slate-500">OpenAI-Compatible Model</label>
            <input value={cfg.openai_model} onChange={(e) => setCfg({ ...cfg, openai_model: e.target.value })} className="input-field mt-1" />
          </div>
          <div>
            <label className="text-xs text-slate-500">Chunk Size (chars)</label>
            <input type="number" min={200} max={2400} value={cfg.chunk_size} onChange={(e) => setCfg({ ...cfg, chunk_size: e.target.value })} className="input-field mt-1" />
          </div>
          <div>
            <label className="text-xs text-slate-500">Chunk Overlap (chars)</label>
            <input type="number" min={0} max={600} value={cfg.chunk_overlap} onChange={(e) => setCfg({ ...cfg, chunk_overlap: e.target.value })} className="input-field mt-1" />
          </div>
          <div>
            <label className="text-xs text-slate-500">Default Top-K</label>
            <input type="number" min={1} max={20} value={cfg.top_k} onChange={(e) => setCfg({ ...cfg, top_k: e.target.value })} className="input-field mt-1" />
          </div>
        </div>
        <button onClick={handleSave} disabled={saving} className="btn-primary">
          <Save className="w-4 h-4" /> {saving ? 'Saving...' : 'Save Configuration'}
        </button>
      </div>
    </div>
  );
};
