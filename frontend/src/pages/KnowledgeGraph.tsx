import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { ExternalLink, Loader2, Network, RefreshCw } from 'lucide-react';
import { api } from '../api/client';
import { useApp } from '../context/AppContext';

interface GraphNode {
  id: number;
  label: string;
  node_type: string;
  mention_count: number;
  document_ids: number[];
  evidence: Array<{ document_id: number; document_name: string; page_number: number; snippet: string }>;
}

interface GraphEdge {
  id: number;
  source: number;
  target: number;
  weight: number;
}

const TYPE_COLORS: Record<string, string> = {
  method: '#6366f1',
  metric: '#10b981',
  dataset: '#f59e0b',
  organization: '#ec4899',
  concept: '#06b6d4',
};

export const KnowledgeGraph: React.FC = () => {
  const { activeWorkspace, documents, openViewer, showToast } = useApp();
  const [nodes, setNodes] = useState<GraphNode[]>([]);
  const [edges, setEdges] = useState<GraphEdge[]>([]);
  const [selectedNode, setSelectedNode] = useState<GraphNode | null>(null);
  const [docFilter, setDocFilter] = useState('');
  const [loading, setLoading] = useState(false);

  const loadGraph = useCallback(async () => {
    if (!activeWorkspace) return;
    const url = `/knowledge-graph?workspace_id=${activeWorkspace.id}${docFilter ? `&document_id=${docFilter}` : ''}`;
    const data = await api.get<{ nodes: GraphNode[]; edges: GraphEdge[] }>(url);
    setNodes(data.nodes || []);
    setEdges(data.edges || []);
  }, [activeWorkspace, docFilter]);

  useEffect(() => {
    loadGraph();
  }, [loadGraph]);

  const rebuild = async () => {
    if (!activeWorkspace) return;
    setLoading(true);
    try {
      const url = `/knowledge-graph/rebuild?workspace_id=${activeWorkspace.id}${docFilter ? `&document_id=${docFilter}` : ''}`;
      const data = await api.post<{ nodes: GraphNode[]; edges: GraphEdge[] }>(url);
      setNodes(data.nodes || []);
      setEdges(data.edges || []);
      setSelectedNode(data.nodes?.[0] || null);
      showToast(`Built graph: ${data.nodes.length} entities, ${data.edges.length} links`, 'success');
    } catch (e: any) {
      showToast(e.message, 'error');
    } finally {
      setLoading(false);
    }
  };

  // Deterministic circular-spiral layout for clean crisp rendering without jitter
  const positions = useMemo(() => {
    const cx = 390;
    const cy = 240;
    const map: Record<number, { x: number; y: number }> = {};
    nodes.forEach((n, i) => {
      const ring = i < 10 ? 0 : i < 26 ? 1 : 2;
      const countInRing = ring === 0 ? Math.min(10, nodes.length) : ring === 1 ? Math.min(16, nodes.length - 10) : Math.max(1, nodes.length - 26);
      const idxInRing = ring === 0 ? i : ring === 1 ? i - 10 : i - 26;
      const radius = ring === 0 ? 90 : ring === 1 ? 165 : 225;
      const angle = (idxInRing / countInRing) * Math.PI * 2 - Math.PI / 2;
      map[n.id] = { x: cx + Math.cos(angle) * radius * 1.25, y: cy + Math.sin(angle) * radius * 0.92 };
    });
    return map;
  }, [nodes]);

  return (
    <div className="space-y-5">
      <div className="flex items-end justify-between flex-wrap gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Evidence-Grounded Knowledge Graph</h1>
          <p className="text-sm text-slate-500 dark:text-slate-400 mt-1">
            Explore extracted concepts and co-occurrence links across your documents. Click any node to inspect source passages.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <select value={docFilter} onChange={(e) => setDocFilter(e.target.value)} className="input-field py-1.5 text-xs w-48">
            <option value="">All Documents</option>
            {documents.map((d) => <option key={d.id} value={d.id}>{d.original_filename}</option>)}
          </select>
          <button onClick={rebuild} disabled={loading} className="btn-primary text-xs">
            {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : <RefreshCw className="w-4 h-4" />} Build / Rebuild Graph
          </button>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <div className="lg:col-span-2 card p-3 min-h-[500px] flex flex-col">
          <div className="flex items-center justify-between text-[11px] text-slate-500 px-2 pb-2">
            <span>{nodes.length} nodes • {edges.length} evidence-backed edges</span>
            <div className="flex gap-3">
              {Object.entries(TYPE_COLORS).map(([t, c]) => (
                <span key={t} className="inline-flex items-center gap-1 capitalize">
                  <span className="w-2.5 h-2.5 rounded-full" style={{ backgroundColor: c }} /> {t}
                </span>
              ))}
            </div>
          </div>

          {nodes.length === 0 ? (
            <div className="flex-1 flex flex-col items-center justify-center text-slate-400 text-sm">
              <Network className="w-10 h-10 mb-2 opacity-50" />
              Click "Build / Rebuild Graph" after uploading documents.
            </div>
          ) : (
            <svg viewBox="0 0 780 480" className="w-full h-[460px] rounded-lg bg-slate-950/90 border border-slate-800">
              {edges.map((e) => {
                const a = positions[e.source];
                const b = positions[e.target];
                if (!a || !b) return null;
                const active = selectedNode && (selectedNode.id === e.source || selectedNode.id === e.target);
                return (
                  <line
                    key={e.id}
                    x1={a.x}
                    y1={a.y}
                    x2={b.x}
                    y2={b.y}
                    stroke={active ? '#818cf8' : '#334155'}
                    strokeWidth={active ? Math.min(3, 1 + e.weight * 0.4) : 0.9}
                    strokeOpacity={active ? 0.9 : 0.45}
                  />
                );
              })}
              {nodes.map((n) => {
                const p = positions[n.id];
                if (!p) return null;
                const r = Math.min(18, 7 + Math.sqrt(n.mention_count) * 2.5);
                const selected = selectedNode?.id === n.id;
                return (
                  <g key={n.id} onClick={() => setSelectedNode(n)} className="cursor-pointer">
                    <circle
                      cx={p.x}
                      cy={p.y}
                      r={r}
                      fill={TYPE_COLORS[n.node_type] || '#06b6d4'}
                      stroke={selected ? '#fff' : '#0f172a'}
                      strokeWidth={selected ? 2.5 : 1.2}
                    />
                    <text
                      x={p.x}
                      y={p.y + r + 11}
                      textAnchor="middle"
                      fill="#e2e8f0"
                      fontSize="9"
                      className="select-none pointer-events-none"
                    >
                      {n.label.length > 18 ? n.label.slice(0, 17) + '…' : n.label}
                    </text>
                  </g>
                );
              })}
            </svg>
          )}
        </div>

        <div className="card p-4 space-y-3 h-fit">
          <div className="text-xs font-semibold uppercase tracking-wider text-slate-500">Node Evidence</div>
          {selectedNode ? (
            <div className="space-y-3">
              <div>
                <div className="text-lg font-bold">{selectedNode.label}</div>
                <div className="flex items-center gap-2 mt-1 text-xs">
                  <span className="badge bg-brand-600/10 text-brand-400 capitalize">{selectedNode.node_type}</span>
                  <span className="text-slate-400">{selectedNode.mention_count} mention(s)</span>
                </div>
              </div>
              <div className="space-y-2">
                {selectedNode.evidence.map((ev, idx) => (
                  <div key={idx} className="p-2.5 rounded-lg bg-slate-50 dark:bg-slate-800/60 text-xs space-y-1">
                    <div className="flex items-center justify-between font-medium">
                      <span className="truncate">{ev.document_name} (p. {ev.page_number})</span>
                      <button
                        onClick={() => openViewer({ documentId: ev.document_id, pageNumber: ev.page_number, highlightQuery: selectedNode.label })}
                        className="text-brand-500 shrink-0 ml-1"
                      >
                        <ExternalLink className="w-3.5 h-3.5" />
                      </button>
                    </div>
                    <p className="text-slate-500 dark:text-slate-400 leading-relaxed">{ev.snippet}</p>
                  </div>
                ))}
              </div>
            </div>
          ) : (
            <div className="text-xs text-slate-400 py-8 text-center">Click a node in the graph to inspect its source passages.</div>
          )}
        </div>
      </div>
    </div>
  );
};
