import React from 'react';
import { AlertTriangle } from 'lucide-react';
import { useApp } from '../context/AppContext';

export const StatusBanner: React.FC = () => {
  const { health, setPage } = useApp();
  if (!health || health.llm.configured) return null;

  return (
    <div className="mb-5 rounded-xl border border-amber-300/70 dark:border-amber-500/30 bg-amber-50 dark:bg-amber-500/10 px-4 py-3 flex items-center justify-between gap-4">
      <div className="flex items-start gap-3">
        <AlertTriangle className="w-4 h-4 text-amber-600 dark:text-amber-400 mt-0.5 shrink-0" />
        <div className="text-xs text-amber-900 dark:text-amber-200">
          <span className="font-semibold">LLM API key not configured ({health.llm.provider}).</span>{' '}
          Local features (parsing, indexing, semantic/BM25/hybrid search, entity extraction, knowledge graph, evaluation)
          work fully offline. Add <code className="font-mono bg-amber-200/50 dark:bg-amber-900/50 px-1 rounded">GEMINI_API_KEY</code>{' '}
          to <code className="font-mono bg-amber-200/50 dark:bg-amber-900/50 px-1 rounded">.env</code> to enable AI generation.
        </div>
      </div>
      <button onClick={() => setPage('settings')} className="btn-secondary text-xs py-1.5 px-3 shrink-0">
        Configure
      </button>
    </div>
  );
};
