import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';
import { api, getApiUrl, getSessionToken, setSessionToken } from '../api/client';
import { DocRecord, HealthInfo, PageKey, ViewerTarget, Workspace } from '../types';

interface AppContextValue {
  page: PageKey;
  setPage: (p: PageKey) => void;
  theme: 'dark' | 'light';
  toggleTheme: () => void;
  workspaces: Workspace[];
  activeWorkspace: Workspace | null;
  setActiveWorkspace: (w: Workspace) => void;
  refreshWorkspaces: () => Promise<void>;
  documents: DocRecord[];
  refreshDocuments: () => Promise<void>;
  health: HealthInfo | null;
  refreshHealth: () => Promise<void>;
  viewerTarget: ViewerTarget | null;
  openViewer: (target: ViewerTarget) => void;
  closeViewer: () => void;
  toast: { message: string; type: 'info' | 'success' | 'error' } | null;
  showToast: (message: string, type?: 'info' | 'success' | 'error') => void;
}

const AppContext = createContext<AppContextValue | null>(null);

export const AppProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [page, setPage] = useState<PageKey>('overview');
  const [theme, setTheme] = useState<'dark' | 'light'>(() => {
    const saved = localStorage.getItem('documind-theme');
    return saved === 'light' ? 'light' : 'dark';
  });
  const [workspaces, setWorkspaces] = useState<Workspace[]>([]);
  const [activeWorkspace, setActiveWorkspace] = useState<Workspace | null>(null);
  const [documents, setDocuments] = useState<DocRecord[]>([]);
  const [health, setHealth] = useState<HealthInfo | null>(null);
  const [viewerTarget, setViewerTarget] = useState<ViewerTarget | null>(null);
  const [toast, setToast] = useState<{ message: string; type: 'info' | 'success' | 'error' } | null>(null);

  useEffect(() => {
    const root = document.documentElement;
    if (theme === 'dark') root.classList.add('dark');
    else root.classList.remove('dark');
    localStorage.setItem('documind-theme', theme);
  }, [theme]);

  const showToast = useCallback((message: string, type: 'info' | 'success' | 'error' = 'info') => {
    setToast({ message, type });
    setTimeout(() => setToast(null), 3600);
  }, []);

  const refreshHealth = useCallback(async () => {
    try {
      const h = await api.get<HealthInfo>('/health');
      setHealth(h);
      return h;
    } catch {
      setHealth(null);
      return null;
    }
  }, []);

  const refreshWorkspaces = useCallback(async () => {
    try {
      const list = await api.get<Workspace[]>('/workspaces');
      setWorkspaces(list);
      setActiveWorkspace((prev) => {
        if (prev && list.some((w) => w.id === prev.id)) return list.find((w) => w.id === prev.id) || list[0];
        return list[0] || null;
      });
    } catch (e: any) {
      showToast(e.message || 'Failed to load workspaces', 'error');
    }
  }, [showToast]);

  const ensureSessionAndLoad = useCallback(async () => {
    try {
      const h = await api.get<any>('/health');
      setHealth(h);
      if (h?.public_session_mode) {
        const existing = getSessionToken();
        if (existing) {
          try {
            const me = await api.get<any>('/sessions/me');
            setWorkspaces([me.workspace]);
            setActiveWorkspace(me.workspace);
            return;
          } catch {
            setSessionToken(null);
          }
        }
        const created = await api.post<any>('/sessions');
        setSessionToken(created.session_token);
        setWorkspaces([created.workspace]);
        setActiveWorkspace(created.workspace);
        return;
      }
      await refreshWorkspaces();
    } catch (e: any) {
      showToast(e.message || 'Cannot connect to DocuMind backend.', 'error');
    }
  }, [refreshWorkspaces, showToast]);

  const refreshDocuments = useCallback(async () => {
    if (!activeWorkspace) return;
    try {
      const list = await api.get<DocRecord[]>(`/documents?workspace_id=${activeWorkspace.id}`);
      setDocuments(list);
    } catch (e: any) {
      showToast(e.message || 'Failed to load documents', 'error');
    }
  }, [activeWorkspace, showToast]);

  useEffect(() => {
    ensureSessionAndLoad();
  }, [ensureSessionAndLoad]);

  // Best-effort browser-close notification using pagehide + navigator.sendBeacon.
  // Backend applies a short grace window so page refreshes immediately cancel via heartbeat.
  useEffect(() => {
    const onPageHide = () => {
      const token = getSessionToken();
      if (!token) return;
      try {
        const blob = new Blob([JSON.stringify({ session_token: token })], { type: 'application/json' });
        navigator.sendBeacon(getApiUrl('/sessions/close'), blob);
      } catch {
        /* ignore */
      }
    };
    window.addEventListener('pagehide', onPageHide);
    return () => window.removeEventListener('pagehide', onPageHide);
  }, []);

  useEffect(() => {
    if (activeWorkspace) refreshDocuments();
  }, [activeWorkspace, refreshDocuments]);

  const toggleTheme = () => setTheme((t) => (t === 'dark' ? 'light' : 'dark'));

  return (
    <AppContext.Provider
      value={{
        page,
        setPage,
        theme,
        toggleTheme,
        workspaces,
        activeWorkspace,
        setActiveWorkspace,
        refreshWorkspaces,
        documents,
        refreshDocuments,
        health,
        refreshHealth: async () => {
          await refreshHealth();
        },
        viewerTarget,
        openViewer: setViewerTarget,
        closeViewer: () => setViewerTarget(null),
        toast,
        showToast,
      }}
    >
      {children}
    </AppContext.Provider>
  );
};

export function useApp() {
  const ctx = useContext(AppContext);
  if (!ctx) throw new Error('useApp must be used within AppProvider');
  return ctx;
}
