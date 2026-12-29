import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  AlertCircle,
  CheckCircle2,
  Eye,
  FileText,
  FolderPlus,
  Loader2,
  RefreshCw,
  Trash2,
  UploadCloud,
} from 'lucide-react';
import { api } from '../api/client';
import { useApp } from '../context/AppContext';
import { Collection, DocRecord } from '../types';

export const DocumentLibrary: React.FC = () => {
  const { activeWorkspace, documents, refreshDocuments, refreshWorkspaces, openViewer, showToast } = useApp();
  const [collections, setCollections] = useState<Collection[]>([]);
  const [selectedCollection, setSelectedCollection] = useState<number | null>(null);
  const [newColName, setNewColName] = useState('');
  const [filterType, setFilterType] = useState('');
  const [searchTerm, setSearchTerm] = useState('');
  const [uploading, setUploading] = useState(false);
  const [dragOver, setDragOver] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const loadCollections = useCallback(async () => {
    if (!activeWorkspace) return;
    try {
      const list = await api.get<Collection[]>(`/collections?workspace_id=${activeWorkspace.id}`);
      setCollections(list);
    } catch {
      /* ignore */
    }
  }, [activeWorkspace]);

  useEffect(() => {
    loadCollections();
  }, [loadCollections]);

  const handleUploadFiles = async (fileList: FileList | File[]) => {
    if (!activeWorkspace || !fileList.length) return;
    setUploading(true);
    try {
      const fd = new FormData();
      fd.append('workspace_id', String(activeWorkspace.id));
      if (selectedCollection) fd.append('collection_id', String(selectedCollection));
      fd.append('process_sync', 'true');
      Array.from(fileList).forEach((f) => fd.append('files', f));

      const res = await api.upload<{ uploaded: number; results: Array<{ duplicate: boolean; message: string; document: DocRecord }> }>(
        '/documents/upload',
        fd
      );
      const dups = res.results.filter((r) => r.duplicate).length;
      const ok = res.results.length - dups;
      if (ok > 0) showToast(`Indexed ${ok} document(s).${dups ? ` (${dups} duplicate skipped)` : ''}`, 'success');
      else if (dups > 0) showToast(`Skipped ${dups} duplicate document(s).`, 'info');
      await refreshDocuments();
      await refreshWorkspaces();
      await loadCollections();
    } catch (e: any) {
      showToast(e.message || 'Upload failed', 'error');
    } finally {
      setUploading(false);
    }
  };

  const handleCreateCollection = async () => {
    if (!activeWorkspace || !newColName.trim()) return;
    try {
      await api.post('/collections', { workspace_id: activeWorkspace.id, name: newColName.trim() });
      setNewColName('');
      loadCollections();
      showToast('Collection created', 'success');
    } catch (e: any) {
      showToast(e.message, 'error');
    }
  };

  const handleDelete = async (doc: DocRecord) => {
    if (!confirm(`Delete "${doc.original_filename}" and its vector index?`)) return;
    try {
      await api.del(`/documents/${doc.id}`);
      await refreshDocuments();
      await refreshWorkspaces();
      showToast('Document deleted', 'success');
    } catch (e: any) {
      showToast(e.message, 'error');
    }
  };

  const handleReprocess = async (doc: DocRecord) => {
    try {
      showToast(`Reprocessing ${doc.original_filename}...`, 'info');
      await api.post(`/documents/${doc.id}/reprocess`);
      await refreshDocuments();
      showToast('Reprocessing complete', 'success');
    } catch (e: any) {
      showToast(e.message, 'error');
    }
  };

  const filtered = documents.filter((d) => {
    if (selectedCollection !== null && d.collection_id !== selectedCollection) return false;
    if (filterType && d.file_type !== filterType) return false;
    if (searchTerm && !`${d.original_filename} ${d.title}`.toLowerCase().includes(searchTerm.toLowerCase())) return false;
    return true;
  });

  const formatBytes = (b: number) => (b < 1024 * 1024 ? `${(b / 1024).toFixed(1)} KB` : `${(b / 1024 / 1024).toFixed(2)} MB`);

  return (
    <div className="space-y-6">
      <div className="flex items-end justify-between flex-wrap gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Document Library</h1>
          <p className="text-sm text-slate-500 dark:text-slate-400 mt-1">
            Upload PDF, DOCX, PPTX, XLSX, and TXT files. Incremental indexing avoids re-embedding unchanged documents.
          </p>
        </div>
      </div>

      {/* Drag & drop upload zone */}
      <div
        onDragOver={(e) => {
          e.preventDefault();
          setDragOver(true);
        }}
        onDragLeave={() => setDragOver(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragOver(false);
          if (e.dataTransfer.files?.length) handleUploadFiles(e.dataTransfer.files);
        }}
        onClick={() => fileInputRef.current?.click()}
        className={`card border-2 border-dashed p-8 text-center cursor-pointer transition-colors ${
          dragOver
            ? 'border-brand-500 bg-brand-500/10'
            : 'border-slate-300 dark:border-slate-700 hover:border-brand-500/60'
        }`}
      >
        <input
          ref={fileInputRef}
          type="file"
          multiple
          accept=".pdf,.docx,.pptx,.xlsx,.txt"
          className="hidden"
          onChange={(e) => e.target.files && handleUploadFiles(e.target.files)}
        />
        <div className="flex flex-col items-center gap-2">
          {uploading ? (
            <Loader2 className="w-9 h-9 text-brand-500 animate-spin" />
          ) : (
            <UploadCloud className="w-9 h-9 text-brand-500" />
          )}
          <div className="text-sm font-semibold">
            {uploading ? 'Parsing, chunking, and indexing documents...' : 'Drag & drop files here, or click to browse'}
          </div>
          <div className="text-xs text-slate-500">Supported: PDF, DOCX, PPTX, XLSX, TXT • Max 50 MB per file</div>
        </div>
      </div>

      {/* Collections & filters */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <button
            onClick={() => setSelectedCollection(null)}
            className={`badge py-1.5 px-3 cursor-pointer ${
              selectedCollection === null ? 'bg-brand-600 text-white' : 'bg-slate-200 dark:bg-slate-800 text-slate-700 dark:text-slate-300'
            }`}
          >
            All ({documents.length})
          </button>
          {collections.map((c) => (
            <button
              key={c.id}
              onClick={() => setSelectedCollection(c.id)}
              className={`badge py-1.5 px-3 cursor-pointer ${
                selectedCollection === c.id ? 'bg-brand-600 text-white' : 'bg-slate-200 dark:bg-slate-800 text-slate-700 dark:text-slate-300'
              }`}
            >
              {c.name} ({c.document_count})
            </button>
          ))}
          <div className="flex items-center gap-1 ml-1">
            <input
              value={newColName}
              onChange={(e) => setNewColName(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && handleCreateCollection()}
              placeholder="New folder..."
              className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-2.5 py-1 text-xs w-28"
            />
            <button onClick={handleCreateCollection} className="btn-secondary py-1 px-2 text-xs" title="Create collection">
              <FolderPlus className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <select value={filterType} onChange={(e) => setFilterType(e.target.value)} className="input-field py-1.5 w-28 text-xs">
            <option value="">All types</option>
            <option value="pdf">PDF</option>
            <option value="docx">DOCX</option>
            <option value="pptx">PPTX</option>
            <option value="xlsx">XLSX</option>
            <option value="txt">TXT</option>
          </select>
          <input
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
            placeholder="Filter documents..."
            className="input-field py-1.5 w-44 text-xs"
          />
        </div>
      </div>

      {/* Document table */}
      <div className="card overflow-hidden">
        {filtered.length === 0 ? (
          <div className="p-10 text-center text-sm text-slate-400">
            No documents found. Upload your first PDF, DOCX, PPTX, XLSX, or TXT file above.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="bg-slate-50 dark:bg-slate-800/60 text-xs uppercase text-slate-500">
                <tr>
                  <th className="text-left px-4 py-3">Document</th>
                  <th className="text-left px-4 py-3">Type / Category</th>
                  <th className="text-left px-4 py-3">Stats</th>
                  <th className="text-left px-4 py-3">Status</th>
                  <th className="text-right px-4 py-3">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
                {filtered.map((doc) => (
                  <tr key={doc.id} className="hover:bg-slate-50/70 dark:hover:bg-slate-800/40">
                    <td className="px-4 py-3">
                      <div className="flex items-center gap-2.5">
                        <FileText className="w-4 h-4 text-brand-500 shrink-0" />
                        <div className="min-w-0">
                          <div className="font-medium truncate max-w-xs" title={doc.original_filename}>{doc.title}</div>
                          <div className="text-[11px] text-slate-400 truncate max-w-xs">
                            {doc.original_filename} • {formatBytes(doc.file_size)}
                          </div>
                        </div>
                      </div>
                    </td>
                    <td className="px-4 py-3 text-xs">
                      <span className="badge bg-slate-200 dark:bg-slate-800 text-slate-700 dark:text-slate-200 uppercase mr-1.5">
                        {doc.file_type}
                      </span>
                      <span className="text-slate-500 dark:text-slate-400">{doc.category}</span>
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-500 dark:text-slate-400">
                      {doc.page_count}p • {doc.chunk_count} chunks • {doc.word_count.toLocaleString()} words
                      {doc.table_count > 0 && ` • ${doc.table_count} tbl`}
                    </td>
                    <td className="px-4 py-3 text-xs">
                      {doc.status === 'ready' ? (
                        <span className="inline-flex items-center gap-1 text-emerald-600 dark:text-emerald-400 font-medium">
                          <CheckCircle2 className="w-3.5 h-3.5" /> Ready
                          {doc.failed_pages?.length > 0 && (
                            <span className="text-amber-500 ml-1" title={`${doc.failed_pages.length} page warning(s)`}>
                              ({doc.failed_pages.length} warn)
                            </span>
                          )}
                        </span>
                      ) : doc.status === 'error' ? (
                        <span className="inline-flex items-center gap-1 text-rose-500 font-medium" title={doc.error_message}>
                          <AlertCircle className="w-3.5 h-3.5" /> Error
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-1 text-amber-500">
                          <Loader2 className="w-3.5 h-3.5 animate-spin" /> {doc.status} ({doc.progress}%)
                        </span>
                      )}
                    </td>
                    <td className="px-4 py-3 text-right">
                      <div className="inline-flex items-center gap-1">
                        <button
                          onClick={() => openViewer({ documentId: doc.id, pageNumber: 1 })}
                          className="p-1.5 rounded-lg hover:bg-slate-200 dark:hover:bg-slate-700"
                          title="View document"
                        >
                          <Eye className="w-4 h-4" />
                        </button>
                        <button
                          onClick={() => handleReprocess(doc)}
                          className="p-1.5 rounded-lg hover:bg-slate-200 dark:hover:bg-slate-700"
                          title="Reprocess document"
                        >
                          <RefreshCw className="w-4 h-4" />
                        </button>
                        <button
                          onClick={() => handleDelete(doc)}
                          className="p-1.5 rounded-lg hover:bg-rose-500/15 text-rose-500"
                          title="Delete document"
                        >
                          <Trash2 className="w-4 h-4" />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
};
