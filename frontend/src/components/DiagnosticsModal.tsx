import React from 'react';
import { X, Cpu, Database, Key, Server, HardDrive, ShieldCheck } from 'lucide-react';
import type { HealthStatus } from '../types/chat';

interface DiagnosticsModalProps {
  isOpen: boolean;
  onClose: () => void;
  health: HealthStatus | null;
  totalDocuments: number;
  totalChunks: number;
}

export const DiagnosticsModal: React.FC<DiagnosticsModalProps> = ({
  isOpen,
  onClose,
  health,
  totalDocuments,
  totalChunks,
}) => {
  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/40 backdrop-blur-xs">
      <div className="w-full max-w-md rounded-3xl bg-white dark:bg-[#212121] border border-black/10 dark:border-white/10 shadow-2xl overflow-hidden flex flex-col animate-in fade-in zoom-in-95 duration-150">
        {/* Header */}
        <div className="px-6 py-5 border-b border-black/[0.08] dark:border-white/[0.08] flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-full bg-black/5 dark:bg-white/10 flex items-center justify-center text-black/70 dark:text-white/80">
              <Server className="w-4 h-4" />
            </div>
            <div>
              <h3 className="font-semibold text-sm text-[#0d0d0d] dark:text-white">
                Settings & RAG Pipeline
              </h3>
              <p className="text-xs text-black/40 dark:text-white/40">CogniRAG v1.0</p>
            </div>
          </div>
          <button
            onClick={onClose}
            className="p-1.5 rounded-full text-black/40 hover:text-black dark:text-white/40 dark:hover:text-white hover:bg-black/5 dark:hover:bg-white/10 transition-colors"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Content */}
        <div className="p-6 space-y-4 text-xs">
          {/* Health Status Pill */}
          <div className="p-3.5 rounded-2xl border border-black/10 dark:border-white/10 bg-[#f9f9f9] dark:bg-[#2a2a2a] flex items-center justify-between">
            <div className="flex items-center gap-2.5">
              <div className="w-2.5 h-2.5 rounded-full bg-emerald-500 ring-4 ring-emerald-500/20" />
              <div>
                <span className="font-medium text-[#0d0d0d] dark:text-white block">
                  Backend Engine
                </span>
                <span className="text-[11px] text-black/45 dark:text-white/45">
                  {health?.status === 'healthy' ? 'FastAPI daemon running' : 'Connecting to localhost:8000...'}
                </span>
              </div>
            </div>
            <span className="px-2.5 py-1 rounded-full text-xs font-medium bg-emerald-500/10 text-emerald-600 dark:text-emerald-400">
              {health?.status || 'Active'}
            </span>
          </div>

          {/* Diagnostics Grid */}
          <div className="grid grid-cols-2 gap-2.5">
            <div className="p-3.5 rounded-2xl border border-black/10 dark:border-white/10 bg-white dark:bg-[#252525] space-y-1">
              <div className="flex items-center gap-1.5 text-black/45 dark:text-white/45 text-[11px]">
                <Database className="w-3.5 h-3.5" />
                <span>Vector Index</span>
              </div>
              <p className="font-semibold text-sm text-[#0d0d0d] dark:text-white">
                {health?.indexed_vectors_count ?? totalChunks} vectors
              </p>
              <p className="text-[11px] text-black/40 dark:text-white/40">FAISS IndexFlatIP</p>
            </div>

            <div className="p-3.5 rounded-2xl border border-black/10 dark:border-white/10 bg-white dark:bg-[#252525] space-y-1">
              <div className="flex items-center gap-1.5 text-black/45 dark:text-white/45 text-[11px]">
                <Cpu className="w-3.5 h-3.5" />
                <span>Embedding Model</span>
              </div>
              <p className="font-medium text-xs text-[#0d0d0d] dark:text-white truncate" title={health?.embedding_model || 'all-MiniLM-L6-v2'}>
                {health?.embedding_model || 'all-MiniLM-L6-v2'}
              </p>
              <p className="text-[11px] text-black/40 dark:text-white/40">384-dim vectors</p>
            </div>

            <div className="p-3.5 rounded-2xl border border-black/10 dark:border-white/10 bg-white dark:bg-[#252525] space-y-1">
              <div className="flex items-center gap-1.5 text-black/45 dark:text-white/45 text-[11px]">
                <Key className="w-3.5 h-3.5" />
                <span>Generative AI</span>
              </div>
              <p className="font-medium text-xs text-[#0d0d0d] dark:text-white truncate">
                {health?.gemini_model || 'gemini-1.5-flash'}
              </p>
              <div className="flex items-center gap-1 text-[11px] text-emerald-600 dark:text-emerald-400">
                <ShieldCheck className="w-3 h-3" />
                <span>Grounded pipeline</span>
              </div>
            </div>

            <div className="p-3.5 rounded-2xl border border-black/10 dark:border-white/10 bg-white dark:bg-[#252525] space-y-1">
              <div className="flex items-center gap-1.5 text-black/45 dark:text-white/45 text-[11px]">
                <HardDrive className="w-3.5 h-3.5" />
                <span>Documents</span>
              </div>
              <p className="font-semibold text-sm text-[#0d0d0d] dark:text-white">
                {totalDocuments} file{totalDocuments === 1 ? '' : 's'}
              </p>
              <p className="text-[11px] text-black/40 dark:text-white/40">{totalChunks} chunks</p>
            </div>
          </div>
        </div>

        {/* Footer */}
        <div className="px-6 py-4 border-t border-black/[0.08] dark:border-white/[0.08] flex justify-end">
          <button
            onClick={onClose}
            className="px-4 py-2 rounded-full bg-black dark:bg-white text-white dark:text-black text-xs font-medium hover:opacity-85 transition-opacity"
          >
            Done
          </button>
        </div>
      </div>
    </div>
  );
};
