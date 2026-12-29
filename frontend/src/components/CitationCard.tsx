import React, { useState } from 'react';
import { ChevronDown, ChevronUp, ExternalLink, FileText, ShieldCheck } from 'lucide-react';
import { Citation } from '../types';
import { useApp } from '../context/AppContext';

export const CitationCard: React.FC<{ citation: Citation }> = ({ citation }) => {
  const { openViewer } = useApp();
  const [expanded, setExpanded] = useState(false);

  return (
    <div className="rounded-lg border border-slate-200 dark:border-slate-700/80 bg-slate-50 dark:bg-slate-800/50 p-2.5 text-xs">
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2 min-w-0">
          <span className="inline-flex items-center justify-center w-5 h-5 rounded bg-brand-600 text-white font-semibold text-[10px] shrink-0">
            {citation.source_number}
          </span>
          <FileText className="w-3.5 h-3.5 text-slate-400 shrink-0" />
          <span className="font-medium truncate">{citation.document_name}</span>
          <span className="badge bg-slate-200 dark:bg-slate-700 text-slate-700 dark:text-slate-200 shrink-0">
            p. {citation.page_number}
          </span>
          {citation.verified && (
            <span title="Verified retrieved source" className="shrink-0">
              <ShieldCheck className="w-3.5 h-3.5 text-emerald-500" />
            </span>
          )}
        </div>
        <div className="flex items-center gap-1 shrink-0">
          <button
            onClick={() => openViewer({ documentId: citation.document_id, pageNumber: citation.page_number })}
            className="inline-flex items-center gap-1 px-2 py-1 rounded hover:bg-brand-600/10 text-brand-600 dark:text-brand-400 font-medium"
            title="Open document at this page"
          >
            <ExternalLink className="w-3 h-3" /> Open
          </button>
          <button
            onClick={() => setExpanded((e) => !e)}
            className="p-1 rounded hover:bg-slate-200 dark:hover:bg-slate-700 text-slate-500"
            title="Toggle evidence passage"
          >
            {expanded ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
          </button>
        </div>
      </div>
      {expanded && (
        <div className="mt-2 pt-2 border-t border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 leading-relaxed whitespace-pre-wrap">
          {citation.content || citation.snippet}
          <div className="mt-1 text-[10px] text-slate-400">Relevance score: {citation.score}</div>
        </div>
      )}
    </div>
  );
};
