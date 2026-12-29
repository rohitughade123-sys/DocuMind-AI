import React, { useState } from 'react';
import { Github, Moon, Plus, Sun } from 'lucide-react';
import { useApp } from '../context/AppContext';
import { api } from '../api/client';
import { Workspace } from '../types';

export const TopBar: React.FC = () => {
  const { workspaces, activeWorkspace, setActiveWorkspace, refreshWorkspaces, theme, toggleTheme, showToast } = useApp();
  const [creating, setCreating] = useState(false);
  const [newName, setNewName] = useState('');

  const handleCreate = async () => {
    if (!newName.trim()) return;
    try {
      const ws = await api.post<Workspace>('/workspaces', { name: newName.trim() });
      await refreshWorkspaces();
      setActiveWorkspace(ws);
      setNewName('');
      setCreating(false);
      showToast(`Created workspace "${ws.name}"`, 'success');
    } catch (e: any) {
      showToast(e.message, 'error');
    }
  };

  return (
    <header className="h-16 shrink-0 border-b border-slate-200 dark:border-slate-800 bg-white/80 dark:bg-slate-900/80 backdrop-blur px-6 flex items-center justify-between gap-4 sticky top-0 z-20">
      <div className="flex items-center gap-3">
        <span className="text-xs font-medium text-slate-500 dark:text-slate-400 uppercase tracking-wider">Workspace</span>
        <select
          value={activeWorkspace?.id ?? ''}
          onChange={(e) => {
            const ws = workspaces.find((w) => w.id === Number(e.target.value));
            if (ws) setActiveWorkspace(ws);
          }}
          className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-1.5 text-sm font-medium focus:outline-none focus:ring-2 focus:ring-brand-500/40"
        >
          {workspaces.map((w) => (
            <option key={w.id} value={w.id}>
              {w.name} ({w.document_count} docs)
            </option>
          ))}
        </select>

        {creating ? (
          <div className="flex items-center gap-2">
            <input
              value={newName}
              onChange={(e) => setNewName(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && handleCreate()}
              placeholder="Workspace name"
              className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-2.5 py-1 text-sm w-44"
              autoFocus
            />
            <button onClick={handleCreate} className="btn-primary py-1 px-2.5 text-xs">Add</button>
            <button onClick={() => setCreating(false)} className="btn-secondary py-1 px-2.5 text-xs">Cancel</button>
          </div>
        ) : (
          <button
            onClick={() => setCreating(true)}
            className="btn-secondary py-1.5 px-2.5 text-xs"
            title="Create new isolated workspace"
          >
            <Plus className="w-3.5 h-3.5" /> New
          </button>
        )}
      </div>

      <div className="flex items-center gap-3">
        {(activeWorkspace as any)?.is_anonymous && (
          <span
            className="hidden md:inline-flex items-center text-[11px] text-amber-700 dark:text-amber-300 bg-amber-50 dark:bg-amber-500/10 border border-amber-200 dark:border-amber-500/30 rounded-full px-2.5 py-1"
            title="Public portfolio instance. No login required. Your workspace and uploaded documents are temporary and are automatically deleted when your session ends or expires."
          >
            Temporary anonymous session • auto-deletes on close/expiry
          </span>
        )}
        <a
          href="https://github.com/rohitughade123-sys/DocuMind-AI"
          target="_blank"
          rel="noopener noreferrer"
          className="inline-flex items-center gap-1.5 px-2.5 py-2 rounded-lg border border-slate-200 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800 text-slate-700 dark:text-slate-200 text-xs font-medium transition-colors"
          title="View source code on GitHub"
          aria-label="View DocuMind AI on GitHub"
        >
          <Github className="w-4 h-4" />
          <span className="hidden sm:inline">GitHub</span>
        </a>
        <button
          onClick={toggleTheme}
          className="p-2 rounded-lg border border-slate-200 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
          title={`Switch to ${theme === 'dark' ? 'light' : 'dark'} theme`}
        >
          {theme === 'dark' ? <Sun className="w-4 h-4 text-amber-400" /> : <Moon className="w-4 h-4 text-slate-600" />}
        </button>
      </div>
    </header>
  );
};
