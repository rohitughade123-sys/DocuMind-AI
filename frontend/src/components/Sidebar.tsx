import React from 'react';
import {
  BarChart3,
  BookOpen,
  BrainCircuit,
  FileSearch,
  FolderOpen,
  GitCompare,
  GraduationCap,
  LayoutDashboard,
  MessageSquareText,
  Network,
  Settings,
  Table2,
} from 'lucide-react';
import { useApp } from '../context/AppContext';
import { PageKey } from '../types';

const PRIMARY_NAV: { key: PageKey; label: string; icon: React.ComponentType<{ className?: string }> }[] = [
  { key: 'overview', label: 'Overview', icon: LayoutDashboard },
  { key: 'library', label: 'My Documents', icon: FolderOpen },
  { key: 'chat', label: 'AI Chat', icon: MessageSquareText },
  { key: 'search', label: 'Smart Search', icon: FileSearch },
  { key: 'study', label: 'Study Assistant', icon: GraduationCap },
  { key: 'research', label: 'Research Workspace', icon: BookOpen },
  { key: 'compare', label: 'Compare Documents', icon: GitCompare },
];

const SECONDARY_NAV: { key: PageKey; label: string; icon: React.ComponentType<{ className?: string }> }[] = [
  { key: 'graph', label: 'Knowledge Graph', icon: Network },
  { key: 'insights', label: 'Document Insights', icon: Table2 },
  { key: 'analytics', label: 'Analytics & RAG Eval', icon: BarChart3 },
];

export const Sidebar: React.FC = () => {
  const { page, setPage, health } = useApp();

  const renderItem = ({ key, label, icon: Icon }: { key: PageKey; label: string; icon: React.ComponentType<{ className?: string }> }) => {
    const active = page === key;
    return (
      <button
        key={key}
        onClick={() => setPage(key)}
        className={`w-full flex items-center gap-3 px-3 py-2 rounded-lg text-sm font-medium transition-colors ${
          active
            ? 'bg-brand-600/10 text-brand-600 dark:text-brand-400 dark:bg-brand-500/15'
            : 'text-slate-600 dark:text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800/80 hover:text-slate-900 dark:hover:text-slate-100'
        }`}
      >
        <Icon className="w-4 h-4 shrink-0" />
        <span className="truncate">{label}</span>
      </button>
    );
  };

  return (
    <aside className="w-60 shrink-0 border-r border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/95 flex flex-col h-screen sticky top-0">
      <div className="h-16 px-4 flex items-center gap-2.5 border-b border-slate-200 dark:border-slate-800">
        <div className="w-9 h-9 rounded-xl bg-gradient-to-br from-brand-500 to-violet-600 flex items-center justify-center text-white shadow-sm">
          <BrainCircuit className="w-5 h-5" />
        </div>
        <div className="leading-tight">
          <div className="font-bold text-sm tracking-tight">DocuMind AI</div>
          <div className="text-[11px] text-slate-500 dark:text-slate-400">Document Intelligence</div>
        </div>
      </div>

      <nav className="flex-1 overflow-y-auto p-3 space-y-5">
        <div className="space-y-1">{PRIMARY_NAV.map(renderItem)}</div>

        <div className="space-y-1">
          <div className="px-3 pb-1 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
            Advanced Tools
          </div>
          {SECONDARY_NAV.map(renderItem)}
        </div>
      </nav>

      {/* Secondary settings/status menu */}
      <div className="p-3 border-t border-slate-200 dark:border-slate-800 space-y-2">
        <button
          onClick={() => setPage('settings')}
          className={`w-full flex items-center gap-3 px-3 py-2 rounded-lg text-sm font-medium transition-colors ${
            page === 'settings'
              ? 'bg-brand-600/10 text-brand-600 dark:text-brand-400 dark:bg-brand-500/15'
              : 'text-slate-600 dark:text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800/80 hover:text-slate-900 dark:hover:text-slate-100'
          }`}
        >
          <Settings className="w-4 h-4 shrink-0" />
          <span>Settings</span>
        </button>

        <div className="px-3 pt-1 flex items-center justify-between text-[11px] text-slate-500 dark:text-slate-400">
          <span>AI Engine</span>
          <span
            className={`inline-flex items-center gap-1 font-medium ${
              health?.llm.configured ? 'text-emerald-600 dark:text-emerald-400' : 'text-amber-600 dark:text-amber-400'
            }`}
          >
            <span className={`w-1.5 h-1.5 rounded-full ${health?.llm.configured ? 'bg-emerald-500' : 'bg-amber-500'}`} />
            {health?.llm.configured ? 'Connected' : 'Key Missing'}
          </span>
        </div>
      </div>
    </aside>
  );
};
