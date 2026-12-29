import React, { useCallback, useEffect, useState } from 'react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { FlaskConical, Loader2 } from 'lucide-react';
import { api } from '../api/client';
import { useApp } from '../context/AppContext';

const COLORS = ['#6366f1', '#06b6d4', '#10b981', '#f59e0b', '#ec4899', '#8b5cf6'];

export const Analytics: React.FC = () => {
  const { activeWorkspace, showToast } = useApp();
  const [data, setData] = useState<any>(null);
  const [evalRuns, setEvalRuns] = useState<any[]>([]);
  const [evalMode, setEvalMode] = useState('hybrid');
  const [runningEval, setRunningEval] = useState(false);

  const load = useCallback(() => {
    if (!activeWorkspace) return;
    api.get<any>(`/analytics?workspace_id=${activeWorkspace.id}`).then(setData).catch(() => {});
    api.get<any[]>(`/evaluation/runs?workspace_id=${activeWorkspace.id}`).then(setEvalRuns).catch(() => {});
  }, [activeWorkspace]);

  useEffect(() => {
    load();
  }, [load]);

  const runEval = async () => {
    if (!activeWorkspace) return;
    setRunningEval(true);
    try {
      await api.post('/evaluation/run', { workspace_id: activeWorkspace.id, mode: evalMode, top_k: 5 });
      load();
      showToast('RAG retrieval evaluation completed', 'success');
    } catch (e: any) {
      showToast(e.message, 'error');
    } finally {
      setRunningEval(false);
    }
  };

  const latestEval = evalRuns[0];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Analytics & RAG Evaluation</h1>
        <p className="text-sm text-slate-500 dark:text-slate-400 mt-1">
          Real workspace metrics and retrieval quality benchmarks (Precision@K, Recall@K, MRR, latency).
        </p>
      </div>

      {/* KPI Row */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="card p-4">
          <div className="text-xs text-slate-500">Total Words Indexed</div>
          <div className="text-2xl font-bold mt-1">{(data?.total_words ?? 0).toLocaleString()}</div>
        </div>
        <div className="card p-4">
          <div className="text-xs text-slate-500">Avg Response Latency</div>
          <div className="text-2xl font-bold mt-1">{data?.avg_response_latency_ms ?? 0} ms</div>
        </div>
        <div className="card p-4">
          <div className="text-xs text-slate-500">LLM API Calls</div>
          <div className="text-2xl font-bold mt-1">{data?.api_usage?.total_calls ?? 0}</div>
        </div>
        <div className="card p-4">
          <div className="text-xs text-slate-500">Est. API Cost (USD)</div>
          <div className="text-2xl font-bold mt-1">${(data?.api_usage?.estimated_cost_usd ?? 0).toFixed(4)}</div>
        </div>
      </div>

      {/* Charts */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <div className="card p-5">
          <div className="font-semibold text-sm mb-4">File Types</div>
          {data?.file_type_distribution?.length ? (
            <ResponsiveContainer width="100%" height={220}>
              <PieChart>
                <Pie data={data.file_type_distribution} dataKey="value" nameKey="name" cx="50%" cy="50%" outerRadius={78} label>
                  {data.file_type_distribution.map((_: any, i: number) => (
                    <Cell key={i} fill={COLORS[i % COLORS.length]} />
                  ))}
                </Pie>
                <Tooltip />
              </PieChart>
            </ResponsiveContainer>
          ) : (
            <div className="h-[220px] flex items-center justify-center text-xs text-slate-400">No documents uploaded yet.</div>
          )}
        </div>

        <div className="card p-5">
          <div className="font-semibold text-sm mb-4">Document Categories</div>
          {data?.category_distribution?.length ? (
            <ResponsiveContainer width="100%" height={220}>
              <BarChart data={data.category_distribution}>
                <CartesianGrid strokeDasharray="3 3" stroke="#334155" opacity={0.25} />
                <XAxis dataKey="name" tick={{ fontSize: 11 }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="value" fill="#6366f1" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          ) : (
            <div className="h-[220px] flex items-center justify-center text-xs text-slate-400">No data yet.</div>
          )}
        </div>
      </div>

      {/* RAG Evaluation Module */}
      <div className="card p-5 space-y-4">
        <div className="flex items-center justify-between flex-wrap gap-3">
          <div>
            <div className="font-semibold text-sm flex items-center gap-2">
              <FlaskConical className="w-4 h-4 text-brand-500" /> RAG Retrieval Evaluation Suite
            </div>
            <div className="text-xs text-slate-500 mt-0.5">
              Measures real Precision@5, Recall@5, Mean Reciprocal Rank (MRR), and latency on your indexed documents.
            </div>
          </div>
          <div className="flex items-center gap-2">
            <select value={evalMode} onChange={(e) => setEvalMode(e.target.value)} className="input-field py-1.5 text-xs w-36">
              <option value="hybrid">Hybrid RRF</option>
              <option value="semantic">Semantic</option>
              <option value="keyword">BM25 Keyword</option>
            </select>
            <button onClick={runEval} disabled={runningEval} className="btn-primary text-xs">
              {runningEval ? <Loader2 className="w-4 h-4 animate-spin" /> : <FlaskConical className="w-4 h-4" />} Run Benchmark
            </button>
          </div>
        </div>

        {latestEval ? (
          <>
            <div className="grid grid-cols-2 sm:grid-cols-5 gap-3 text-xs">
              <div className="p-3 rounded-lg bg-slate-50 dark:bg-slate-800/60">
                <div className="text-slate-400">Precision@5</div>
                <div className="text-lg font-bold">{latestEval.metrics.precision_at_k}</div>
              </div>
              <div className="p-3 rounded-lg bg-slate-50 dark:bg-slate-800/60">
                <div className="text-slate-400">Recall@5</div>
                <div className="text-lg font-bold">{latestEval.metrics.recall_at_k}</div>
              </div>
              <div className="p-3 rounded-lg bg-slate-50 dark:bg-slate-800/60">
                <div className="text-slate-400">MRR</div>
                <div className="text-lg font-bold">{latestEval.metrics.mrr}</div>
              </div>
              <div className="p-3 rounded-lg bg-slate-50 dark:bg-slate-800/60">
                <div className="text-slate-400">Avg Latency</div>
                <div className="text-lg font-bold">{latestEval.metrics.avg_latency_ms} ms</div>
              </div>
              <div className="p-3 rounded-lg bg-slate-50 dark:bg-slate-800/60">
                <div className="text-slate-400">Context Relevance</div>
                <div className="text-lg font-bold">{latestEval.metrics.avg_context_relevance}</div>
              </div>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-xs">
                <thead className="bg-slate-50 dark:bg-slate-800/60 text-slate-500">
                  <tr>
                    <th className="text-left p-2">Question</th>
                    <th className="text-left p-2">Top Hit</th>
                    <th className="text-right p-2">P@5</th>
                    <th className="text-right p-2">R@5</th>
                    <th className="text-right p-2">RR</th>
                    <th className="text-right p-2">Latency</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
                  {(latestEval.details || []).map((d: any, i: number) => (
                    <tr key={i}>
                      <td className="p-2">{d.question}</td>
                      <td className="p-2 text-slate-500">{d.top_hit}</td>
                      <td className="p-2 text-right">{d.precision_at_k}</td>
                      <td className="p-2 text-right">{d.recall_at_k}</td>
                      <td className="p-2 text-right">{d.reciprocal_rank}</td>
                      <td className="p-2 text-right">{d.latency_ms} ms</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        ) : (
          <div className="text-xs text-slate-400 py-6 text-center">
            No evaluation runs yet. Upload the sample documents and click "Run Benchmark" to compute real metrics.
          </div>
        )}
      </div>
    </div>
  );
};
