import React, { useCallback, useEffect, useState } from 'react';
import { MathMarkdown } from '../components/MathMarkdown';
import {
  BookOpen,
  CalendarCheck,
  CheckCircle2,
  Download,
  HelpCircle,
  Layers,
  Loader2,
  Sparkles,
  Trash2,
} from 'lucide-react';
import { api } from '../api/client';
import { useApp } from '../context/AppContext';
import { StatusBanner } from '../components/StatusBanner';

export const StudyAssistant: React.FC = () => {
  const { activeWorkspace, documents, showToast } = useApp();
  const [tab, setTab] = useState<'notes' | 'quiz' | 'flashcards' | 'plan' | 'explain'>('quiz');
  const [selectedDocs, setSelectedDocs] = useState<number[]>([]);
  const [loading, setLoading] = useState(false);

  // Notes state
  const [notes, setNotes] = useState<any[]>([]);
  const [noteType, setNoteType] = useState('chapter');
  const [notePageRange, setNotePageRange] = useState('');

  // Quiz state
  const [quizzes, setQuizzes] = useState<any[]>([]);
  const [quizDifficulty, setQuizDifficulty] = useState('medium');
  const [quizCount, setQuizCount] = useState(5);
  const [quizTypes, setQuizTypes] = useState<string[]>(['mcq', 'true_false', 'short_answer']);
  const [activeQuiz, setActiveQuiz] = useState<any | null>(null);
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [quizResult, setQuizResult] = useState<any | null>(null);
  const [attempts, setAttempts] = useState<any[]>([]);

  // Flashcards state
  const [decks, setDecks] = useState<any[]>([]);
  const [flippedIds, setFlippedIds] = useState<Record<number, boolean>>({});

  // Study plans
  const [plans, setPlans] = useState<any[]>([]);
  const [planDays, setPlanDays] = useState(7);

  // Explain
  const [explainText, setExplainText] = useState('');
  const [explainMode, setExplainMode] = useState('simple');
  const [explainOutput, setExplainOutput] = useState('');

  const readyDocs = documents.filter((d) => d.status === 'ready');

  const refreshAll = useCallback(async () => {
    if (!activeWorkspace) return;
    const wid = activeWorkspace.id;
    api.get<any[]>(`/study/notes?workspace_id=${wid}`).then(setNotes).catch(() => {});
    api.get<any[]>(`/study/quizzes?workspace_id=${wid}`).then(setQuizzes).catch(() => {});
    api.get<any[]>(`/study/quiz-attempts?workspace_id=${wid}`).then(setAttempts).catch(() => {});
    api.get<any[]>(`/study/flashcards?workspace_id=${wid}`).then(setDecks).catch(() => {});
    api.get<any[]>(`/study/plans?workspace_id=${wid}`).then(setPlans).catch(() => {});
  }, [activeWorkspace]);

  useEffect(() => {
    refreshAll();
  }, [refreshAll]);

  const toggleDoc = (id: number) => setSelectedDocs((p) => (p.includes(id) ? p.filter((x) => x !== id) : [...p, id]));
  const docIdsOrDefault = () => (selectedDocs.length ? selectedDocs : readyDocs.slice(0, 1).map((d) => d.id));

  const generateNotes = async () => {
    const ids = docIdsOrDefault();
    if (!activeWorkspace || !ids.length) return showToast('Upload/select a document first', 'error');
    setLoading(true);
    try {
      await api.post('/study/notes/generate', {
        workspace_id: activeWorkspace.id,
        document_ids: ids,
        note_type: noteType,
        page_range: notePageRange,
      });
      await refreshAll();
      showToast('Study notes generated', 'success');
    } catch (e: any) {
      showToast(e.message, 'error');
    } finally {
      setLoading(false);
    }
  };

  const generateQuiz = async () => {
    const ids = docIdsOrDefault();
    if (!activeWorkspace || !ids.length) return showToast('Upload/select a document first', 'error');
    setLoading(true);
    try {
      const qz = await api.post<any>('/study/quizzes/generate', {
        workspace_id: activeWorkspace.id,
        document_ids: ids,
        num_questions: quizCount,
        difficulty: quizDifficulty,
        question_types: quizTypes,
      });
      setActiveQuiz(qz);
      setQuizResult(null);
      setAnswers({});
      await refreshAll();
      showToast(`Generated ${qz.question_count} grounded questions`, 'success');
    } catch (e: any) {
      showToast(e.message, 'error');
    } finally {
      setLoading(false);
    }
  };

  const submitQuiz = async () => {
    if (!activeQuiz) return;
    setLoading(true);
    try {
      const res = await api.post<any>(`/study/quizzes/${activeQuiz.id}/submit`, { answers });
      setQuizResult(res);
      await refreshAll();
      showToast(`Scored ${res.percentage}%!`, 'success');
    } catch (e: any) {
      showToast(e.message, 'error');
    } finally {
      setLoading(false);
    }
  };

  const generateDeck = async () => {
    const ids = docIdsOrDefault();
    if (!activeWorkspace || !ids.length) return showToast('Upload/select a document first', 'error');
    setLoading(true);
    try {
      await api.post('/study/flashcards/generate', { workspace_id: activeWorkspace.id, document_ids: ids, count: 8 });
      await refreshAll();
      showToast('Flashcards generated', 'success');
    } catch (e: any) {
      showToast(e.message, 'error');
    } finally {
      setLoading(false);
    }
  };

  const generatePlan = async () => {
    const ids = docIdsOrDefault();
    if (!activeWorkspace || !ids.length) return showToast('Upload/select a document first', 'error');
    setLoading(true);
    try {
      await api.post('/study/plans/generate', { workspace_id: activeWorkspace.id, document_ids: ids, days: planDays });
      await refreshAll();
      showToast('Revision plan created', 'success');
    } catch (e: any) {
      showToast(e.message, 'error');
    } finally {
      setLoading(false);
    }
  };

  const runExplain = async () => {
    if (!activeWorkspace || !explainText.trim()) return;
    setLoading(true);
    try {
      const res = await api.post<{ explanation: string }>('/study/explain', {
        workspace_id: activeWorkspace.id,
        selected_text: explainText,
        mode: explainMode,
      });
      setExplainOutput(res.explanation);
    } catch (e: any) {
      showToast(e.message, 'error');
    } finally {
      setLoading(false);
    }
  };

  const tabs = [
    { key: 'quiz' as const, label: 'AI Quiz Generator', icon: HelpCircle },
    { key: 'notes' as const, label: 'Intelligent Notes', icon: BookOpen },
    { key: 'flashcards' as const, label: 'Flashcards', icon: Layers },
    { key: 'plan' as const, label: 'Study Plan', icon: CalendarCheck },
    { key: 'explain' as const, label: 'Explain Concept', icon: Sparkles },
  ];

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">AI Study Assistant</h1>
        <p className="text-sm text-slate-500 dark:text-slate-400 mt-1">
          Generate source-grounded notes, interactive quizzes, flip flashcards, and revision plans.
        </p>
      </div>
      <StatusBanner />

      {/* Document selector bar */}
      <div className="card p-3 flex flex-wrap items-center gap-2 text-xs">
        <span className="font-semibold text-slate-500 mr-1">Source Docs:</span>
        {readyDocs.map((d) => (
          <button
            key={d.id}
            onClick={() => toggleDoc(d.id)}
            className={`badge py-1 px-2.5 cursor-pointer ${
              selectedDocs.includes(d.id) ? 'bg-brand-600 text-white' : 'bg-slate-200 dark:bg-slate-800 text-slate-700 dark:text-slate-300'
            }`}
          >
            {d.original_filename}
          </button>
        ))}
        {readyDocs.length === 0 && <span className="text-slate-400">Upload documents in Library first.</span>}
      </div>

      {/* Tabs */}
      <div className="flex flex-wrap gap-2 border-b border-slate-200 dark:border-slate-800 pb-2">
        {tabs.map(({ key, label, icon: Icon }) => (
          <button
            key={key}
            onClick={() => setTab(key)}
            className={`inline-flex items-center gap-2 px-3.5 py-2 rounded-lg text-sm font-medium transition-colors ${
              tab === key ? 'bg-brand-600 text-white' : 'hover:bg-slate-100 dark:hover:bg-slate-800 text-slate-600 dark:text-slate-300'
            }`}
          >
            <Icon className="w-4 h-4" /> {label}
          </button>
        ))}
      </div>

      {/* TAB: QUIZ */}
      {tab === 'quiz' && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
          <div className="card p-4 space-y-3 h-fit">
            <div className="font-semibold text-sm">Generate New Quiz</div>
            <div className="grid grid-cols-2 gap-2">
              <div>
                <label className="text-[11px] text-slate-500">Questions</label>
                <input type="number" min={1} max={20} value={quizCount} onChange={(e) => setQuizCount(Number(e.target.value))} className="input-field py-1.5 text-xs" />
              </div>
              <div>
                <label className="text-[11px] text-slate-500">Difficulty</label>
                <select value={quizDifficulty} onChange={(e) => setQuizDifficulty(e.target.value)} className="input-field py-1.5 text-xs">
                  <option value="easy">Easy</option>
                  <option value="medium">Medium</option>
                  <option value="hard">Hard</option>
                  <option value="mixed">Mixed</option>
                </select>
              </div>
            </div>
            <div className="space-y-1">
              <label className="text-[11px] text-slate-500">Question Types</label>
              <div className="flex flex-wrap gap-1.5">
                {['mcq', 'true_false', 'fill_blank', 'short_answer', 'conceptual', 'application'].map((t) => (
                  <button
                    key={t}
                    onClick={() =>
                      setQuizTypes((p) => (p.includes(t) ? p.filter((x) => x !== t) : [...p, t]))
                    }
                    className={`badge py-1 px-2 cursor-pointer ${
                      quizTypes.includes(t) ? 'bg-brand-600 text-white' : 'bg-slate-200 dark:bg-slate-800'
                    }`}
                  >
                    {t.replace('_', ' ')}
                  </button>
                ))}
              </div>
            </div>
            <button onClick={generateQuiz} disabled={loading} className="btn-primary w-full text-xs">
              {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : <Sparkles className="w-4 h-4" />} Generate Grounded Quiz
            </button>

            <div className="pt-3 border-t border-slate-200 dark:border-slate-800 space-y-2">
              <div className="text-xs font-semibold text-slate-500">Saved Quizzes ({quizzes.length})</div>
              {quizzes.map((qz) => (
                <div key={qz.id} className="flex items-center justify-between gap-2 text-xs p-2 rounded-lg bg-slate-50 dark:bg-slate-800/50">
                  <button onClick={() => { setActiveQuiz(qz); setQuizResult(null); setAnswers({}); }} className="text-left truncate flex-1 hover:text-brand-500">
                    <div className="font-medium truncate">{qz.title}</div>
                    <div className="text-[10px] text-slate-400">{qz.question_count} Q • Best: {qz.best_percentage ?? '—'}%</div>
                  </button>
                  <button onClick={async () => { await api.del(`/study/quizzes/${qz.id}`); refreshAll(); }} className="text-rose-500">
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>
              ))}
            </div>
          </div>

          <div className="lg:col-span-2 card p-5 space-y-4">
            {!activeQuiz ? (
              <div className="text-center text-sm text-slate-400 py-14">
                Generate or select a quiz to start practicing.
              </div>
            ) : (
              <>
                <div className="flex items-center justify-between">
                  <h2 className="font-semibold">{activeQuiz.title}</h2>
                  {quizResult && (
                    <span className="badge bg-emerald-500/15 text-emerald-600 dark:text-emerald-400 text-sm py-1 px-3">
                      Score: {quizResult.score}/{quizResult.max_score} ({quizResult.percentage}%)
                    </span>
                  )}
                </div>

                {activeQuiz.questions.map((q: any, idx: number) => {
                  const res = quizResult?.results?.find((r: any) => r.question_id === q.id);
                  return (
                    <div key={q.id} className="p-4 rounded-xl border border-slate-200 dark:border-slate-800 space-y-2.5">
                      <div className="flex items-center justify-between text-[11px] text-slate-400">
                        <span>Q{idx + 1} • {q.question_type.replace('_', ' ').toUpperCase()} • {q.topic}</span>
                        <span>{q.document_name} (p. {q.page_number})</span>
                      </div>
                      <div className="text-sm font-medium">{q.question_text}</div>

                      {q.options && q.options.length > 0 ? (
                        <div className="space-y-1.5">
                          {q.options.map((opt: string) => (
                            <label key={opt} className="flex items-center gap-2 text-xs p-2 rounded-lg bg-slate-50 dark:bg-slate-800/60 cursor-pointer">
                              <input
                                type="radio"
                                name={`q-${q.id}`}
                                checked={answers[q.id] === opt}
                                onChange={() => setAnswers((p) => ({ ...p, [q.id]: opt }))}
                              />
                              <span>{opt}</span>
                            </label>
                          ))}
                        </div>
                      ) : (
                        <input
                          value={answers[q.id] || ''}
                          onChange={(e) => setAnswers((p) => ({ ...p, [q.id]: e.target.value }))}
                          placeholder="Type your answer..."
                          className="input-field text-xs"
                        />
                      )}

                      {res && (
                        <div className={`p-3 rounded-lg text-xs ${res.is_correct ? 'bg-emerald-500/10 text-emerald-700 dark:text-emerald-300' : 'bg-rose-500/10 text-rose-700 dark:text-rose-300'}`}>
                          <div><strong>{res.is_correct ? 'Correct!' : 'Review:'}</strong> Expected: {res.correct_answer}</div>
                          <div className="mt-1 opacity-90">{res.explanation}</div>
                        </div>
                      )}
                    </div>
                  );
                })}

                {!quizResult ? (
                  <button onClick={submitQuiz} disabled={loading} className="btn-primary">
                    Submit & Grade Quiz
                  </button>
                ) : (
                  <button onClick={() => { setQuizResult(null); setAnswers({}); }} className="btn-secondary">
                    Retake Quiz
                  </button>
                )}
              </>
            )}
          </div>
        </div>
      )}

      {/* TAB: NOTES */}
      {tab === 'notes' && (
        <div className="space-y-4">
          <div className="card p-4 flex flex-wrap items-center gap-2">
            <select value={noteType} onChange={(e) => setNoteType(e.target.value)} className="input-field w-48 text-xs">
              <option value="chapter">Chapter-wise Notes</option>
              <option value="topic">Topic-wise Notes</option>
              <option value="revision">Short Revision Notes</option>
              <option value="detailed">Detailed Explanations</option>
              <option value="definitions">Important Definitions</option>
              <option value="formulas">Key Formulas</option>
              <option value="concepts">Core Concepts</option>
              <option value="cheatsheet">Last-Minute Sheet</option>
            </select>
            <input value={notePageRange} onChange={(e) => setNotePageRange(e.target.value)} placeholder="Page range e.g. 1-3" className="input-field w-40 text-xs" />
            <button onClick={generateNotes} disabled={loading} className="btn-primary text-xs">
              {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : <Sparkles className="w-4 h-4" />} Generate Notes
            </button>
          </div>
          <div className="grid grid-cols-1 gap-4">
            {notes.map((n) => (
              <div key={n.id} className="card p-5 space-y-2">
                <div className="flex items-center justify-between">
                  <div className="font-semibold text-sm">{n.title}</div>
                  <button onClick={async () => { await api.del(`/study/notes/${n.id}`); refreshAll(); }} className="text-rose-500">
                    <Trash2 className="w-4 h-4" />
                  </button>
                </div>
                <MathMarkdown className="text-sm">{n.content}</MathMarkdown>
              </div>
            ))}
            {notes.length === 0 && <div className="card p-10 text-center text-sm text-slate-400">No study notes generated yet.</div>}
          </div>
        </div>
      )}

      {/* TAB: FLASHCARDS */}
      {tab === 'flashcards' && (
        <div className="space-y-4">
          <div className="card p-4 flex items-center justify-between">
            <span className="text-xs text-slate-500">Click any flashcard to flip between question and answer.</span>
            <button onClick={generateDeck} disabled={loading} className="btn-primary text-xs">
              {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : <Sparkles className="w-4 h-4" />} Generate Flashcard Deck
            </button>
          </div>
          {decks.map((deck) => (
            <div key={deck.id} className="card p-4 space-y-3">
              <div className="flex items-center justify-between">
                <div className="font-semibold text-sm">{deck.title} ({deck.cards.length} cards)</div>
                <div className="flex items-center gap-2">
                  <a href={`/api/study/flashcards/${deck.id}/export`} className="btn-secondary py-1 px-2.5 text-xs">
                    <Download className="w-3.5 h-3.5" /> CSV
                  </a>
                  <button onClick={async () => { await api.del(`/study/flashcards/${deck.id}`); refreshAll(); }} className="text-rose-500">
                    <Trash2 className="w-4 h-4" />
                  </button>
                </div>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
                {deck.cards.map((c: any) => {
                  const flipped = !!flippedIds[c.id];
                  return (
                    <div
                      key={c.id}
                      onClick={() => setFlippedIds((p) => ({ ...p, [c.id]: !p[c.id] }))}
                      className={`p-4 rounded-xl border cursor-pointer min-h-[130px] flex flex-col justify-between transition-all ${
                        flipped ? 'bg-brand-600/10 border-brand-500/50' : 'bg-slate-50 dark:bg-slate-800/60 border-slate-200 dark:border-slate-700'
                      }`}
                    >
                      <div className="text-[10px] uppercase font-semibold text-slate-400">
                        {flipped ? 'Answer' : 'Question'} • p. {c.page_number || 1}
                      </div>
                      <div className="text-xs leading-relaxed my-2">{flipped ? c.back : c.front}</div>
                      <div className="text-[10px] text-slate-400 capitalize">{c.difficulty}</div>
                    </div>
                  );
                })}
              </div>
            </div>
          ))}
          {decks.length === 0 && <div className="card p-10 text-center text-sm text-slate-400">No flashcard decks yet.</div>}
        </div>
      )}

      {/* TAB: PLAN */}
      {tab === 'plan' && (
        <div className="space-y-4">
          <div className="card p-4 flex items-center gap-3">
            <label className="text-xs text-slate-500">Days:</label>
            <input type="number" min={1} max={30} value={planDays} onChange={(e) => setPlanDays(Number(e.target.value))} className="input-field w-20 py-1.5 text-xs" />
            <button onClick={generatePlan} disabled={loading} className="btn-primary text-xs">
              {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : <CalendarCheck className="w-4 h-4" />} Generate Revision Plan
            </button>
          </div>
          {plans.map((pl) => (
            <div key={pl.id} className="card p-4 space-y-3">
              <div className="font-semibold text-sm">{pl.title}</div>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                {(pl.items || []).map((item: any, idx: number) => (
                  <div key={idx} className="p-3 rounded-lg border border-slate-200 dark:border-slate-800 space-y-1.5">
                    <div className="flex items-center justify-between text-xs font-semibold">
                      <span>Day {item.day || idx + 1}: {item.topic}</span>
                      <span className="badge bg-brand-600/10 text-brand-500 capitalize">{item.priority}</span>
                    </div>
                    <p className="text-xs text-slate-500">{item.summary}</p>
                    <ul className="text-xs space-y-1">
                      {(item.checklist || []).map((t: string, ti: number) => (
                        <li key={ti} className="flex items-center gap-1.5">
                          <CheckCircle2 className="w-3 h-3 text-emerald-500 shrink-0" /> {t}
                        </li>
                      ))}
                    </ul>
                  </div>
                ))}
              </div>
            </div>
          ))}
        </div>
      )}

      {/* TAB: EXPLAIN */}
      {tab === 'explain' && (
        <div className="card p-5 space-y-3">
          <textarea
            value={explainText}
            onChange={(e) => setExplainText(e.target.value)}
            rows={4}
            placeholder="Paste a difficult paragraph, formula, or concept from any document..."
            className="input-field"
          />
          <div className="flex flex-wrap gap-2">
            <select value={explainMode} onChange={(e) => setExplainMode(e.target.value)} className="input-field w-48 text-xs">
              <option value="simple">Explain Simply</option>
              <option value="technical">Explain Technically</option>
              <option value="example">Real-world Example</option>
              <option value="step_by_step">Step by Step</option>
              <option value="compare">Compare</option>
              <option value="practice">Practice Questions</option>
            </select>
            <button onClick={runExplain} disabled={loading || !explainText.trim()} className="btn-primary text-xs">
              {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : <Sparkles className="w-4 h-4" />} Explain
            </button>
          </div>
          {explainOutput && (
            <div className="p-4 rounded-xl bg-slate-50 dark:bg-slate-800/60 text-sm">
              <MathMarkdown>{explainOutput}</MathMarkdown>
            </div>
          )}
        </div>
      )}
    </div>
  );
};
