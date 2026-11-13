import React, { useRef, useState } from 'react';
import {
  X,
  UploadCloud,
  Trash2,
  FileText,
  CheckCircle2,
  RefreshCw,
  AlertCircle,
  Search,
  HardDrive,
  Files,
} from 'lucide-react';
import type { DocumentItem } from '../types/document';

interface DocumentsDrawerProps {
  isOpen: boolean;
  onClose: () => void;
  documents: DocumentItem[];
  isLoading?: boolean;
  selectedDocumentId: string | null;
  onSelectDocumentFilter: (docId: string | null) => void;
  onUploadFiles: (files: File[]) => void;
  onDeleteDocument: (docId: string) => void;
}

export const DocumentsDrawer: React.FC<DocumentsDrawerProps> = ({
  isOpen,
  onClose,
  documents,
  isLoading: _isLoading,
  selectedDocumentId,
  onSelectDocumentFilter,
  onUploadFiles,
  onDeleteDocument,
}) => {
  const [searchQuery, setSearchQuery] = useState('');
  const [deleteConfirmId, setDeleteConfirmId] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  if (!isOpen) return null;

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files && e.target.files.length > 0) {
      onUploadFiles(Array.from(e.target.files));
      if (fileInputRef.current) fileInputRef.current.value = '';
    }
  };

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
      onUploadFiles(Array.from(e.dataTransfer.files));
    }
  };

  const formatBytes = (bytes: number) => {
    if (!bytes || bytes === 0) return '0 B';
    const k = 1024;
    const sizes = ['B', 'KB', 'MB', 'GB'];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return `${parseFloat((bytes / Math.pow(k, i)).toFixed(1))} ${sizes[i]}`;
  };

  const filteredDocs = documents.filter((doc) =>
    doc.filename.toLowerCase().includes(searchQuery.toLowerCase())
  );

  const totalChunks = documents.reduce((acc, d) => acc + (d.total_chunks || 0), 0);
  const totalPages = documents.reduce((acc, d) => acc + (d.total_pages || 0), 0);

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-black/40 backdrop-blur-xs transition-opacity">
      <div className="w-full max-w-md bg-white dark:bg-[#1e1e1e] border-l border-black/10 dark:border-white/10 shadow-2xl flex flex-col h-full animate-in slide-in-from-right duration-200">
        {/* Header */}
        <div className="p-4 border-b border-black/[0.08] dark:border-white/[0.08] flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Files className="w-4 h-4 text-black/50 dark:text-white/50" />
            <h3 className="font-semibold text-sm text-[#0d0d0d] dark:text-white">
              Documents & Knowledge Base
            </h3>
          </div>
          <button
            onClick={onClose}
            className="p-1.5 rounded-full text-black/40 hover:text-black dark:text-white/40 dark:hover:text-white hover:bg-black/5 dark:hover:bg-white/10 transition-colors"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Upload Zone */}
        <div className="p-4 border-b border-black/[0.08] dark:border-white/[0.08]">
          <div
            onDragOver={(e) => e.preventDefault()}
            onDrop={handleDrop}
            onClick={() => fileInputRef.current?.click()}
            className="cursor-pointer p-4 rounded-2xl border border-dashed border-black/15 dark:border-white/20 hover:border-black/30 dark:hover:border-white/40 bg-[#f9f9f9] dark:bg-[#282828] hover:bg-[#f4f4f4] dark:hover:bg-[#303030] transition-colors text-center"
          >
            <input
              ref={fileInputRef}
              type="file"
              multiple
              accept=".pdf,.txt"
              className="hidden"
              onChange={handleFileChange}
            />
            <div className="w-8 h-8 mx-auto mb-2 rounded-full bg-white dark:bg-[#1e1e1e] text-black/70 dark:text-white/80 flex items-center justify-center border border-black/10 dark:border-white/10 shadow-2xs">
              <UploadCloud className="w-4 h-4" />
            </div>
            <p className="text-xs font-semibold text-[#0d0d0d] dark:text-white">
              Upload PDF or TXT Documents
            </p>
            <p className="text-[11px] text-black/40 dark:text-white/40 mt-0.5">
              Click to browse or drag files here
            </p>
          </div>
        </div>

        {/* Search */}
        {documents.length > 2 && (
          <div className="px-4 pt-3">
            <div className="relative">
              <Search className="w-3.5 h-3.5 absolute left-3 top-1/2 -translate-y-1/2 text-black/40 dark:text-white/40" />
              <input
                type="text"
                placeholder="Search documents..."
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                className="w-full text-xs pl-8 pr-3 py-2 rounded-xl border border-black/10 dark:border-white/10 bg-[#f9f9f9] dark:bg-[#282828] text-[#0d0d0d] dark:text-white placeholder-black/40 dark:placeholder-white/40 focus:outline-none"
              />
            </div>
          </div>
        )}

        {/* Document List */}
        <div className="flex-1 overflow-y-auto p-4 space-y-2">
          {filteredDocs.length > 0 ? (
            filteredDocs.map((doc) => {
              const isFiltered = selectedDocumentId === doc.id;
              const isConfirmingDelete = deleteConfirmId === doc.id;

              return (
                <div
                  key={doc.id}
                  className={`p-3 rounded-2xl border transition-all text-xs ${
                    isFiltered
                      ? 'border-black/30 dark:border-white/30 bg-black/[0.03] dark:bg-white/[0.06]'
                      : 'border-black/10 dark:border-white/10 bg-white dark:bg-[#252525] hover:border-black/20 dark:hover:border-white/20'
                  }`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="flex items-start gap-2.5 min-w-0">
                      <div className="w-8 h-8 rounded-xl bg-black/5 dark:bg-white/10 flex items-center justify-center text-black/60 dark:text-white/70 shrink-0 mt-0.5">
                        <FileText className="w-4 h-4" />
                      </div>
                      <div className="min-w-0">
                        <p className="font-medium text-[#0d0d0d] dark:text-white truncate">
                          {doc.filename}
                        </p>
                        <div className="flex items-center gap-1.5 text-[11px] text-black/45 dark:text-white/45 mt-0.5">
                          <span>{formatBytes(doc.file_size_bytes)}</span>
                          <span>•</span>
                          <span>{doc.total_pages} {doc.total_pages === 1 ? 'page' : 'pages'}</span>
                          <span>•</span>
                          <span>{doc.total_chunks} chunks</span>
                        </div>
                      </div>
                    </div>

                    <div className="shrink-0 flex items-center gap-1">
                      {doc.status === 'Indexed' && (
                        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-medium bg-emerald-500/10 text-emerald-600 dark:text-emerald-400">
                          <CheckCircle2 className="w-3 h-3" />
                          Indexed
                        </span>
                      )}
                      {doc.status === 'Processing' && (
                        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-medium bg-amber-500/10 text-amber-600 dark:text-amber-400">
                          <RefreshCw className="w-3 h-3 animate-spin" />
                          Processing
                        </span>
                      )}
                      {doc.status === 'Failed' && (
                        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-medium bg-red-500/10 text-red-600 dark:text-red-400">
                          <AlertCircle className="w-3 h-3" />
                          Failed
                        </span>
                      )}
                    </div>
                  </div>

                  <div className="mt-2 pt-2 border-t border-black/[0.06] dark:border-white/[0.06] flex items-center justify-between">
                    <button
                      onClick={() => onSelectDocumentFilter(isFiltered ? null : doc.id)}
                      className={`text-xs px-2.5 py-1 rounded-full transition-colors ${
                        isFiltered
                          ? 'bg-black text-white dark:bg-white dark:text-black font-medium'
                          : 'text-black/60 dark:text-white/60 hover:text-black dark:hover:text-white hover:bg-black/5 dark:hover:bg-white/10'
                      }`}
                    >
                      {isFiltered ? 'Active Scope (Reset)' : 'Chat with this file'}
                    </button>

                    {isConfirmingDelete ? (
                      <div className="flex items-center gap-1.5">
                        <span className="text-[10px] text-red-500">Delete?</span>
                        <button
                          onClick={() => {
                            onDeleteDocument(doc.id);
                            setDeleteConfirmId(null);
                          }}
                          className="text-[11px] font-semibold text-red-600 hover:underline px-1"
                        >
                          Yes
                        </button>
                        <button
                          onClick={() => setDeleteConfirmId(null)}
                          className="text-[11px] text-black/40 hover:text-black dark:text-white/40 dark:hover:text-white px-1"
                        >
                          Cancel
                        </button>
                      </div>
                    ) : (
                      <button
                        onClick={() => setDeleteConfirmId(doc.id)}
                        className="p-1 text-black/40 dark:text-white/40 hover:text-red-500 rounded-lg transition-colors"
                        title="Delete document"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    )}
                  </div>
                </div>
              );
            })
          ) : (
            <div className="py-12 text-center space-y-2">
              <div className="w-10 h-10 mx-auto rounded-full bg-black/5 dark:bg-white/10 flex items-center justify-center text-black/40 dark:text-white/40">
                <HardDrive className="w-5 h-5" />
              </div>
              <p className="text-xs font-medium text-[#0d0d0d] dark:text-white">
                No documents uploaded
              </p>
              <p className="text-[11px] text-black/40 dark:text-white/40">
                Upload PDFs or TXT files to enable grounded AI retrieval
              </p>
            </div>
          )}
        </div>

        {/* Footer */}
        <div className="p-3 border-t border-black/[0.08] dark:border-white/[0.08] text-center text-[11px] text-black/40 dark:text-white/40">
          {documents.length} document{documents.length === 1 ? '' : 's'} • {totalChunks} chunks • {totalPages} pages
        </div>
      </div>
    </div>
  );
};
