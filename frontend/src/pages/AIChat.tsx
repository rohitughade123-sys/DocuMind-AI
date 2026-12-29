import React, { useCallback, useEffect, useRef, useState } from 'react';
import { MathMarkdown } from '../components/MathMarkdown';
import {
  BookmarkPlus,
  Bug,
  Copy,
  Eraser,
  Loader2,
  MessageSquarePlus,
  Send,
  Sparkles,
  Trash2,
} from 'lucide-react';
import { api } from '../api/client';
import { useApp } from '../context/AppContext';
import { ChatMessage, Conversation } from '../types';
import { CitationCard } from '../components/CitationCard';
import { StatusBanner } from '../components/StatusBanner';

export const AIChat: React.FC = () => {
  const { activeWorkspace, documents, showToast } = useApp();
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [activeConv, setActiveConv] = useState<Conversation | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [question, setQuestion] = useState('');
  const [selectedDocIds, setSelectedDocIds] = useState<number[]>([]);
  const [style, setStyle] = useState('balanced');
  const [mode, setMode] = useState('hybrid');
  const [topK, setTopK] = useState(6);
  const [sending, setSending] = useState(false);
  const [showDebugId, setShowDebugId] = useState<number | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);

  const readyDocs = documents.filter((d) => d.status === 'ready');

  const loadConversations = useCallback(async () => {
    if (!activeWorkspace) return;
    const list = await api.get<Conversation[]>(`/chat/conversations?workspace_id=${activeWorkspace.id}`);
    setConversations(list);
    setActiveConv((prev) => {
      if (prev && list.some((c) => c.id === prev.id)) return prev;
      return list[0] || null;
    });
  }, [activeWorkspace]);

  useEffect(() => {
    loadConversations();
  }, [loadConversations]);

  useEffect(() => {
    if (!activeConv) {
      setMessages([]);
      return;
    }
    api.get<ChatMessage[]>(`/chat/conversations/${activeConv.id}/messages`).then(setMessages).catch(() => {});
  }, [activeConv]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, sending]);

  const createConversation = async () => {
    if (!activeWorkspace) return;
    const c = await api.post<Conversation>('/chat/conversations', {
      workspace_id: activeWorkspace.id,
      title: 'New Conversation',
      document_ids: selectedDocIds,
    });
    setConversations((prev) => [c, ...prev]);
    setActiveConv(c);
    return c;
  };

  const handleSend = async (overrideQ?: string) => {
    const q = (overrideQ ?? question).trim();
    if (!q || !activeWorkspace || sending) return;
    setSending(true);
    setQuestion('');
    try {
      let conv = activeConv;
      if (!conv) conv = (await createConversation()) || null;
      if (!conv) return;
      const res = await api.post<{ user_message: ChatMessage; assistant_message: ChatMessage; error: string | null }>(
        `/chat/conversations/${conv.id}/ask`,
        {
          question: q,
          document_ids: selectedDocIds.length ? selectedDocIds : null,
          top_k: topK,
          retrieval_mode: mode,
          style,
          include_debug: true,
        }
      );
      setMessages((prev) => [...prev, res.user_message, res.assistant_message]);
      loadConversations();
      if (res.error) showToast(res.error, 'error');
    } catch (e: any) {
      showToast(e.message || 'Chat request failed', 'error');
    } finally {
      setSending(false);
    }
  };

  const handleDeleteConv = async (id: number) => {
    await api.del(`/chat/conversations/${id}`);
    setConversations((prev) => prev.filter((c) => c.id !== id));
    if (activeConv?.id === id) setActiveConv(null);
  };

  const handleClearConv = async () => {
    if (!activeConv) return;
    await api.post(`/chat/conversations/${activeConv.id}/clear`);
    setMessages([]);
    showToast('Conversation cleared', 'info');
  };

  const handleSaveAnswer = async (m: ChatMessage) => {
    if (!activeWorkspace) return;
    await api.post('/chat/saved-answers', {
      workspace_id: activeWorkspace.id,
      message_id: m.id,
      title: m.content.slice(0, 60),
      answer: m.content,
      citations: m.citations,
    });
    showToast('Answer saved to workspace', 'success');
  };

  const toggleDoc = (id: number) => {
    setSelectedDocIds((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  };

  return (
    <div className="space-y-3 h-[calc(100vh-112px)] flex flex-col">
      <StatusBanner />
      <div className="flex-1 grid grid-cols-1 lg:grid-cols-4 gap-4 min-h-0">
        {/* Conversations & Context Sidebar */}
        <div className="card p-3 flex flex-col gap-3 min-h-0">
          <button onClick={createConversation} className="btn-primary w-full text-xs">
            <MessageSquarePlus className="w-4 h-4" /> New Conversation
          </button>

          <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">History</div>
          <div className="flex-1 overflow-y-auto space-y-1 min-h-0">
            {conversations.length === 0 ? (
              <div className="text-xs text-slate-400 py-3 text-center">No conversations yet.</div>
            ) : (
              conversations.map((c) => (
                <div
                  key={c.id}
                  onClick={() => setActiveConv(c)}
                  className={`group flex items-center justify-between gap-1 px-2.5 py-2 rounded-lg text-xs cursor-pointer ${
                    activeConv?.id === c.id
                      ? 'bg-brand-600/15 text-brand-600 dark:text-brand-400 font-medium'
                      : 'hover:bg-slate-100 dark:hover:bg-slate-800'
                  }`}
                >
                  <span className="truncate">{c.title}</span>
                  <button
                    onClick={(e) => {
                      e.stopPropagation();
                      handleDeleteConv(c.id);
                    }}
                    className="opacity-0 group-hover:opacity-100 p-0.5 text-rose-500"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>
              ))
            )}
          </div>

          <div className="border-t border-slate-200 dark:border-slate-800 pt-3 space-y-2">
            <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
              Document Scope ({selectedDocIds.length || 'All'})
            </div>
            <div className="max-h-36 overflow-y-auto space-y-1">
              {readyDocs.map((d) => (
                <label key={d.id} className="flex items-center gap-2 text-xs cursor-pointer px-1 py-0.5 rounded hover:bg-slate-100 dark:hover:bg-slate-800">
                  <input
                    type="checkbox"
                    checked={selectedDocIds.includes(d.id)}
                    onChange={() => toggleDoc(d.id)}
                    className="rounded border-slate-400"
                  />
                  <span className="truncate">{d.original_filename}</span>
                </label>
              ))}
              {readyDocs.length === 0 && <div className="text-[11px] text-slate-400">Upload docs to ground chat.</div>}
            </div>
          </div>
        </div>

        {/* Main Chat Panel */}
        <div className="lg:col-span-3 card flex flex-col min-h-0">
          {/* Controls Header */}
          <div className="px-4 py-2.5 border-b border-slate-200 dark:border-slate-800 flex items-center justify-between flex-wrap gap-2">
            <div className="flex items-center gap-2 text-xs">
              <select value={style} onChange={(e) => setStyle(e.target.value)} className="input-field py-1 px-2 text-xs w-auto">
                <option value="balanced">Balanced</option>
                <option value="simple">Simple</option>
                <option value="technical">Technical</option>
                <option value="step_by_step">Step-by-step</option>
                <option value="concise">Concise</option>
                <option value="bullets">Bullet points</option>
                <option value="table">Table format</option>
              </select>
              <select value={mode} onChange={(e) => setMode(e.target.value)} className="input-field py-1 px-2 text-xs w-auto">
                <option value="hybrid">Hybrid RRF</option>
                <option value="semantic">Semantic</option>
                <option value="keyword">BM25 Keyword</option>
              </select>
              <select value={topK} onChange={(e) => setTopK(Number(e.target.value))} className="input-field py-1 px-2 text-xs w-auto">
                <option value={4}>Top 4</option>
                <option value={6}>Top 6</option>
                <option value={10}>Top 10</option>
              </select>
            </div>
            {activeConv && messages.length > 0 && (
              <button onClick={handleClearConv} className="btn-secondary py-1 px-2.5 text-xs">
                <Eraser className="w-3.5 h-3.5" /> Clear
              </button>
            )}
          </div>

          {/* Messages */}
          <div className="flex-1 overflow-y-auto p-4 space-y-4">
            {messages.length === 0 && (
              <div className="h-full flex flex-col items-center justify-center text-center max-w-md mx-auto py-12">
                <Sparkles className="w-10 h-10 text-brand-500 mb-3" />
                <h2 className="text-lg font-semibold">Ask anything about your documents</h2>
                <p className="text-xs text-slate-500 dark:text-slate-400 mt-1">
                  Every answer uses hybrid RAG retrieval with verified document & page citations.
                </p>
                <div className="mt-4 flex flex-wrap justify-center gap-2">
                  {[
                    'Summarize the main methodology and findings',
                    'Compare the key concepts across uploaded documents',
                    'What metrics or tables are reported?',
                  ].map((s) => (
                    <button key={s} onClick={() => setQuestion(s)} className="btn-secondary text-xs py-1.5 px-3">
                      {s}
                    </button>
                  ))}
                </div>
              </div>
            )}

            {messages.map((m) => (
              <div key={m.id} className={`flex ${m.role === 'user' ? 'justify-end' : 'justify-start'}`}>
                <div
                  className={`max-w-[85%] rounded-2xl px-4 py-3 text-sm ${
                    m.role === 'user'
                      ? 'bg-brand-600 text-white'
                      : 'bg-slate-100 dark:bg-slate-800/80 text-slate-900 dark:text-slate-100 space-y-3'
                  }`}
                >
                  <div className={m.role === 'assistant' ? 'prose-chat' : 'whitespace-pre-wrap'}>
                    {m.role === 'assistant' ? (
                      <MathMarkdown>{m.content}</MathMarkdown>
                    ) : (
                      m.content
                    )}
                  </div>

                  {m.role === 'assistant' && m.citations && m.citations.length > 0 && (
                    <div className="space-y-1.5 pt-2 border-t border-slate-200 dark:border-slate-700/80">
                      <div className="text-[11px] font-semibold text-slate-500 uppercase">Sources ({m.citations.length})</div>
                      {m.citations.map((c, idx) => (
                        <CitationCard key={idx} citation={c} />
                      ))}
                    </div>
                  )}

                  {m.role === 'assistant' && m.follow_ups && m.follow_ups.length > 0 && (
                    <div className="flex flex-wrap gap-1.5 pt-1">
                      {m.follow_ups.map((f, i) => (
                        <button
                          key={i}
                          onClick={() => handleSend(f)}
                          className="text-[11px] px-2.5 py-1 rounded-full border border-brand-500/30 text-brand-600 dark:text-brand-400 hover:bg-brand-500/10"
                        >
                          {f}
                        </button>
                      ))}
                    </div>
                  )}

                  {m.role === 'assistant' && (
                    <div className="flex items-center justify-between pt-1 text-[11px] text-slate-400 gap-3">
                      <span>
                        {m.model_used !== 'none' ? m.model_used : 'local retrieval'} • {m.latency_ms ?? 0} ms
                      </span>
                      <div className="flex items-center gap-2">
                        <button
                          onClick={() => {
                            navigator.clipboard.writeText(m.content);
                            showToast('Copied answer', 'info');
                          }}
                          className="hover:text-slate-200"
                          title="Copy answer"
                        >
                          <Copy className="w-3.5 h-3.5" />
                        </button>
                        <button onClick={() => handleSaveAnswer(m)} className="hover:text-slate-200" title="Save answer">
                          <BookmarkPlus className="w-3.5 h-3.5" />
                        </button>
                        <button
                          onClick={() => setShowDebugId(showDebugId === m.id ? null : m.id)}
                          className="hover:text-slate-200"
                          title="Inspect retrieval debug"
                        >
                          <Bug className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    </div>
                  )}

                  {showDebugId === m.id && m.retrieval_debug && (
                    <pre className="mt-2 p-2.5 rounded-lg bg-slate-950 text-emerald-300 text-[10px] overflow-x-auto max-h-48">
                      {JSON.stringify(m.retrieval_debug, null, 2)}
                    </pre>
                  )}
                </div>
              </div>
            ))}

            {sending && (
              <div className="flex items-center gap-2 text-xs text-slate-400 px-2">
                <Loader2 className="w-4 h-4 animate-spin text-brand-500" /> Retrieving evidence & generating grounded answer...
              </div>
            )}
            <div ref={bottomRef} />
          </div>

          {/* Input */}
          <div className="p-3 border-t border-slate-200 dark:border-slate-800 flex items-center gap-2">
            <input
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && !e.shiftKey && handleSend()}
              placeholder="Ask a question grounded in your documents..."
              className="input-field flex-1"
            />
            <button onClick={() => handleSend()} disabled={sending || !question.trim()} className="btn-primary px-4">
              <Send className="w-4 h-4" />
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};
