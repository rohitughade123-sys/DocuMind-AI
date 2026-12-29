import React, { useEffect, useState } from 'react';
import {
  Activity,
  BookOpen,
  FileText,
  GraduationCap,
  Layers,
  MessageSquareText,
  Search,
  Upload,
} from 'lucide-react';
import { api } from '../api/client';
import { useApp } from '../context/AppContext';
import { StatusBanner } from '../components/StatusBanner';

interface AnalyticsSummary {
  total_documents: number;
  ready_documents: number;
  total_pages: number;
  total_chunks: number;
  total_conversations: number;
  total_questions_answered: number;
  total_quizzes_completed: number;
  avg_quiz_performance: number;
  avg_response_latency_ms: number;
  recent_activity: Array<{ id: number; action: string; description: string; created_at: string }>;
}

export const Overview: React.FC = () => {
  const { activeWorkspace, setPage } = useApp();
  const [stats, setStats] = useState<AnalyticsSummary | null>(null);

  useEffect(() => {
    if (!activeWorkspace) return;
    api.get<AnalyticsSummary>(`/analytics?workspace_id=${activeWorkspace.id}`).then(setStats).catch(() => {});
  }, [activeWorkspace]);

  const cards = [
    { label: 'Documents Indexed', value: stats?.ready_documents ?? 0, sub: `${stats?.total_documents ?? 0} total`, icon: FileText, color: 'text-indigo-500 bg-indigo-500/10' },
    { label: 'Pages Processed', value: stats?.total_pages ?? 0, sub: `${stats?.total_chunks ?? 0} chunks`, icon: Layers, color: 'text-cyan-500 bg-cyan-500/10' },
    { label: 'Conversations', value: stats?.total_conversations ?? 0, sub: `${stats?.total_questions_answered ?? 0} questions`, icon: MessageSquareText, color: 'text-emerald-500 bg-emerald-500/10' },
    { label: 'Quiz Performance', value: stats?.total_quizzes_completed ? `${stats.avg_quiz_performance}%` : '—', sub: `${stats?.total_quizzes_completed ?? 0} completed`, icon: GraduationCap, color: 'text-violet-500 bg-violet-500/10' },
  ];

  const quickActions = [
    { title: 'Upload Documents', desc: 'PDF, DOCX, PPTX, XLSX, TXT with incremental indexing', icon: Upload, target: 'library' as const },
    { title: 'Ask AI Assistant', desc: 'Multi-document RAG chat with verified page citations', icon: MessageSquareText, target: 'chat' as const },
    { title: 'Hybrid Smart Search', desc: 'Combine dense semantic vectors with BM25 lexical search', icon: Search, target: 'search' as const },
    { title: 'Generate Study Material', desc: 'Grounded notes, quizzes, flashcards & revision plans', icon: BookOpen, target: 'study' as const },
  ];

  return (
    <div className="space-y-6">
      <div className="flex items-end justify-between flex-wrap gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Welcome to DocuMind AI</h1>
          <p className="text-sm text-slate-500 dark:text-slate-400 mt-1">
            Advanced document intelligence, hybrid RAG search, research analysis & AI learning workspace.
          </p>
        </div>
        <button onClick={() => setPage('library')} className="btn-primary">
          <Upload className="w-4 h-4" /> Upload Documents
        </button>
      </div>

      <StatusBanner />

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {cards.map(({ label, value, sub, icon: Icon, color }) => (
          <div key={label} className="card p-5 flex items-start justify-between">
            <div>
              <div className="text-xs font-medium text-slate-500 dark:text-slate-400">{label}</div>
              <div className="text-2xl font-bold mt-1">{value}</div>
              <div className="text-xs text-slate-400 mt-1">{sub}</div>
            </div>
            <div className={`p-2.5 rounded-xl ${color}`}>
              <Icon className="w-5 h-5" />
            </div>
          </div>
        ))}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 grid grid-cols-1 sm:grid-cols-2 gap-4">
          {quickActions.map(({ title, desc, icon: Icon, target }) => (
            <button
              key={title}
              onClick={() => setPage(target)}
              className="card p-5 text-left hover:border-brand-500/60 hover:shadow-md transition-all group"
            >
              <div className="w-10 h-10 rounded-lg bg-brand-600/10 text-brand-600 dark:text-brand-400 flex items-center justify-center mb-3 group-hover:bg-brand-600 group-hover:text-white transition-colors">
                <Icon className="w-5 h-5" />
              </div>
              <div className="font-semibold text-sm">{title}</div>
              <div className="text-xs text-slate-500 dark:text-slate-400 mt-1">{desc}</div>
            </button>
          ))}
        </div>

        <div className="card p-5">
          <div className="flex items-center gap-2 font-semibold text-sm mb-3">
            <Activity className="w-4 h-4 text-brand-500" /> Recent Activity
          </div>
          {stats?.recent_activity && stats.recent_activity.length > 0 ? (
            <div className="space-y-3">
              {stats.recent_activity.slice(0, 7).map((act) => (
                <div key={act.id} className="text-xs border-l-2 border-brand-500/40 pl-3 py-0.5">
                  <div className="text-slate-800 dark:text-slate-200">{act.description}</div>
                  <div className="text-[11px] text-slate-400 mt-0.5">
                    {new Date(act.created_at).toLocaleString()}
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <div className="text-xs text-slate-400 py-6 text-center">
              No activity yet. Upload documents in the Library to start indexing.
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
