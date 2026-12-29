import React from 'react';
import { AppProvider, useApp } from './context/AppContext';
import { Sidebar } from './components/Sidebar';
import { TopBar } from './components/TopBar';
import { DocumentViewer } from './components/DocumentViewer';
import { Overview } from './pages/Overview';
import { DocumentLibrary } from './pages/DocumentLibrary';
import { AIChat } from './pages/AIChat';
import { SmartSearch } from './pages/SmartSearch';
import { StudyAssistant } from './pages/StudyAssistant';
import { ResearchWorkspace } from './pages/ResearchWorkspace';
import { DocumentAnalysis } from './pages/DocumentAnalysis';
import { KnowledgeGraph } from './pages/KnowledgeGraph';
import { Analytics } from './pages/Analytics';
import { Settings } from './pages/Settings';

const MainShell: React.FC = () => {
  const { page, toast } = useApp();

  const renderPage = () => {
    switch (page) {
      case 'overview':
        return <Overview />;
      case 'library':
        return <DocumentLibrary />;
      case 'chat':
        return <AIChat />;
      case 'search':
        return <SmartSearch />;
      case 'study':
        return <StudyAssistant />;
      case 'research':
        return <ResearchWorkspace />;
      case 'compare':
        return <DocumentAnalysis initialTab="compare" />;
      case 'insights':
        return <DocumentAnalysis initialTab="extract" />;
      case 'graph':
        return <KnowledgeGraph />;
      case 'analytics':
        return <Analytics />;
      case 'settings':
        return <Settings />;
      default:
        return <Overview />;
    }
  };

  return (
    <div className="min-h-screen flex bg-slate-50 dark:bg-slate-950 text-slate-900 dark:text-slate-100">
      <Sidebar />
      <div className="flex-1 flex flex-col min-w-0">
        <TopBar />
        <main className="flex-1 p-6 max-w-[1440px] w-full mx-auto">{renderPage()}</main>
      </div>
      <DocumentViewer />
      {toast && (
        <div
          className={`fixed bottom-5 right-5 z-50 px-4 py-2.5 rounded-lg shadow-lg text-sm font-medium text-white ${
            toast.type === 'error'
              ? 'bg-rose-600'
              : toast.type === 'success'
              ? 'bg-emerald-600'
              : 'bg-slate-800'
          }`}
        >
          {toast.message}
        </div>
      )}
    </div>
  );
};

export default function App() {
  return (
    <AppProvider>
      <MainShell />
    </AppProvider>
  );
}
