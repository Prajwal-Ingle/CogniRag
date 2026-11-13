import React, { useState, useRef, useEffect } from 'react';
import ReactMarkdown from 'react-markdown';
import {
  ArrowUp,
  Plus,
  Trash2,
  Copy,
  Check,
  FileText,
  ChevronDown,
  ChevronUp,
  Paperclip,
  PanelLeftClose,
  PanelLeftOpen,
  Sun,
  Moon,
  Files,
  Sliders,
  X,
  Sparkles,
} from 'lucide-react';
import type { Conversation, Message, Citation, HealthStatus } from '../types/chat';
import type { DocumentItem } from '../types/document';
import { useTheme } from '../contexts/ThemeContext';

interface ChatViewProps {
  conversations: Conversation[];
  activeConversationId: string | null;
  messages: Message[];
  documents: DocumentItem[];
  selectedDocumentId: string | null;
  topK: number;
  health: HealthStatus | null;
  isLoading: boolean;
  onSelectConversation: (id: string) => void;
  onNewConversation: () => void;
  onDeleteConversation: (id: string) => void;
  onSendMessage: (text: string) => void;
  onSelectDocumentFilter: (docId: string | null) => void;
  onSelectTopK: (k: number) => void;
  onOpenDocumentsDrawer: () => void;
  onOpenDiagnostics: () => void;
  onUploadFiles: (files: File[]) => void;
}

export const ChatView: React.FC<ChatViewProps> = ({
  conversations,
  activeConversationId,
  messages,
  documents,
  selectedDocumentId,
  topK,
  health,
  isLoading,
  onSelectConversation,
  onNewConversation,
  onDeleteConversation,
  onSendMessage,
  onSelectDocumentFilter,
  onSelectTopK,
  onOpenDocumentsDrawer,
  onOpenDiagnostics,
  onUploadFiles,
}) => {
  const { theme, toggleTheme } = useTheme();
  const [inputText, setInputText] = useState('');
  const [copiedMessageId, setCopiedMessageId] = useState<string | null>(null);
  const [copiedSnippetId, setCopiedSnippetId] = useState<string | null>(null);
  const [expandedCitationId, setExpandedCitationId] = useState<string | null>(null);
  const [isSidebarOpen, setIsSidebarOpen] = useState(true);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, isLoading]);

  // Auto-resize textarea
  useEffect(() => {
    if (textareaRef.current) {
      textareaRef.current.style.height = 'auto';
      textareaRef.current.style.height = `${Math.min(textareaRef.current.scrollHeight, 200)}px`;
    }
  }, [inputText]);

  const handleSubmit = (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    if (!inputText.trim() || isLoading) return;
    onSendMessage(inputText.trim());
    setInputText('');
    if (textareaRef.current) {
      textareaRef.current.style.height = 'auto';
    }
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSubmit();
    }
  };

  const handleCopy = (messageId: string, content: string) => {
    navigator.clipboard.writeText(content);
    setCopiedMessageId(messageId);
    setTimeout(() => setCopiedMessageId(null), 2000);
  };

  const handleCopySnippet = (key: string, snippet: string) => {
    navigator.clipboard.writeText(snippet);
    setCopiedSnippetId(key);
    setTimeout(() => setCopiedSnippetId(null), 2000);
  };

  const toggleCitation = (key: string) => {
    setExpandedCitationId((prev) => (prev === key ? null : key));
  };

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files && e.target.files.length > 0) {
      onUploadFiles(Array.from(e.target.files));
      if (fileInputRef.current) fileInputRef.current.value = '';
    }
  };

  const indexedDocs = documents.filter((d) => d.status === 'Indexed');
  const selectedDoc = documents.find((d) => d.id === selectedDocumentId);
  const hasMessages = messages.length > 0;

  // ChatGPT-style clean starter suggestion prompts
  const suggestions = [
    {
      label: 'Summarize main points',
      prompt: 'Summarize the core points, key takeaways, and conclusions from the uploaded documents.',
    },
    {
      label: 'Extract key data & statistics',
      prompt: 'Extract all quantitative data, numbers, dates, and measurable findings mentioned in the documents.',
    },
    {
      label: 'Analyze methodologies',
      prompt: 'Detail the methods, protocols, and technical approaches described in the sources.',
    },
    {
      label: 'Compare conclusions',
      prompt: 'Compare the different perspectives, arguments, or conclusions presented across the documents.',
    },
  ];

  return (
    <div className="flex h-screen w-screen overflow-hidden bg-white dark:bg-[#212121] font-sans text-[#0d0d0d] dark:text-[#ececec] antialiased">
      <input
        ref={fileInputRef}
        type="file"
        multiple
        accept=".pdf,.txt"
        className="hidden"
        onChange={handleFileChange}
      />

      {/* ========================================================
          LEFT SIDEBAR: Authentic ChatGPT Sidebar
          ======================================================== */}
      {isSidebarOpen ? (
        <aside className="w-[260px] bg-[#f9f9f9] dark:bg-[#171717] border-r border-black/[0.08] dark:border-white/[0.08] flex flex-col justify-between shrink-0 transition-all select-none z-30">
          {/* Top Bar: New Chat & Collapse */}
          <div className="p-3 space-y-2 flex flex-col h-full overflow-hidden">
            <div className="flex items-center justify-between px-2 pt-1 pb-1">
              <button
                onClick={onNewConversation}
                className="flex items-center gap-2 font-semibold text-sm text-[#0d0d0d] dark:text-[#ececec] hover:opacity-80 transition-opacity"
              >
                <span>CogniRAG</span>
              </button>
              <button
                onClick={() => setIsSidebarOpen(false)}
                className="p-1.5 rounded-lg text-black/50 hover:text-black dark:text-white/50 dark:hover:text-white hover:bg-black/5 dark:hover:bg-white/10 transition-colors"
                title="Close sidebar"
              >
                <PanelLeftClose className="w-4 h-4" />
              </button>
            </div>

            {/* New Chat Button */}
            <button
              onClick={onNewConversation}
              className="w-full flex items-center justify-between px-3 py-2 rounded-xl bg-white dark:bg-[#212121] border border-black/10 dark:border-white/10 hover:bg-black/5 dark:hover:bg-white/5 text-xs font-medium text-[#0d0d0d] dark:text-[#ececec] transition-all shadow-2xs"
            >
              <span className="flex items-center gap-2">
                <Plus className="w-3.5 h-3.5" />
                <span>New chat</span>
              </span>
              <kbd className="text-[10px] font-mono text-black/40 dark:text-white/40">⌘N</kbd>
            </button>

            {/* Conversations List */}
            <div className="flex-1 overflow-y-auto space-y-0.5 pr-1 mt-3">
              {conversations.length > 0 && (
                <div className="px-2 py-1 text-[11px] font-medium text-black/40 dark:text-white/40">
                  Recent
                </div>
              )}

              {conversations.length > 0 ? (
                conversations.map((conv) => {
                  const isActive = conv.id === activeConversationId;
                  return (
                    <div
                      key={conv.id}
                      onClick={() => onSelectConversation(conv.id)}
                      className={`group relative flex items-center justify-between px-2.5 py-2 rounded-xl cursor-pointer text-xs transition-colors ${
                        isActive
                          ? 'bg-black/[0.07] dark:bg-white/[0.08] text-[#0d0d0d] dark:text-white font-medium'
                          : 'text-black/70 dark:text-white/70 hover:bg-black/[0.04] dark:hover:bg-white/[0.04] hover:text-[#0d0d0d] dark:hover:text-white'
                      }`}
                    >
                      <span className="truncate pr-4">{conv.title || 'New chat'}</span>
                      <button
                        onClick={(e) => {
                          e.stopPropagation();
                          onDeleteConversation(conv.id);
                        }}
                        className="opacity-0 group-hover:opacity-100 p-1 text-black/40 dark:text-white/40 hover:text-red-500 rounded transition-opacity"
                        title="Delete chat"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  );
                })
              ) : (
                <div className="px-3 py-8 text-center text-xs text-black/40 dark:text-white/40">
                  No previous chats
                </div>
              )}
            </div>
          </div>

          {/* Bottom Bar: Documents Manager & Theme Toggle */}
          <div className="p-3 border-t border-black/[0.08] dark:border-white/[0.08] space-y-1">
            <button
              onClick={onOpenDocumentsDrawer}
              className="w-full flex items-center justify-between px-2.5 py-2 rounded-xl text-xs font-medium text-black/70 dark:text-white/70 hover:bg-black/[0.04] dark:hover:bg-white/[0.06] transition-colors"
            >
              <span className="flex items-center gap-2">
                <Files className="w-4 h-4 text-black/50 dark:text-white/50" />
                <span>Documents</span>
              </span>
              <span className="px-1.5 py-0.5 rounded-full bg-black/10 dark:bg-white/10 text-[10px] font-semibold">
                {documents.length}
              </span>
            </button>

            <button
              onClick={onOpenDiagnostics}
              className="w-full flex items-center justify-between px-2.5 py-2 rounded-xl text-xs font-medium text-black/70 dark:text-white/70 hover:bg-black/[0.04] dark:hover:bg-white/[0.06] transition-colors"
            >
              <span className="flex items-center gap-2">
                <Sliders className="w-4 h-4 text-black/50 dark:text-white/50" />
                <span>Settings & Pipeline</span>
              </span>
            </button>

            <button
              onClick={toggleTheme}
              className="w-full flex items-center justify-between px-2.5 py-2 rounded-xl text-xs font-medium text-black/70 dark:text-white/70 hover:bg-black/[0.04] dark:hover:bg-white/[0.06] transition-colors"
            >
              <span className="flex items-center gap-2">
                {theme === 'light' ? (
                  <Moon className="w-4 h-4 text-black/50" />
                ) : (
                  <Sun className="w-4 h-4 text-amber-400" />
                )}
                <span>{theme === 'light' ? 'Dark theme' : 'Light theme'}</span>
              </span>
            </button>
          </div>
        </aside>
      ) : null}

      {/* ========================================================
          MAIN CANVAS: ChatGPT Chat Surface
          ======================================================== */}
      <div className="flex-1 flex flex-col h-full overflow-hidden relative">
        {/* Top Header: Model Picker & Scope */}
        <header className="h-14 px-4 flex items-center justify-between shrink-0 bg-transparent z-20">
          <div className="flex items-center gap-2">
            {!isSidebarOpen && (
              <button
                onClick={() => setIsSidebarOpen(true)}
                className="p-2 rounded-xl text-black/60 dark:text-white/60 hover:bg-black/5 dark:hover:bg-white/10 transition-colors"
                title="Open sidebar"
              >
                <PanelLeftOpen className="w-4 h-4" />
              </button>
            )}

            {/* ChatGPT-style Model / Scope Pill */}
            <div className="relative flex items-center gap-2">
              <button
                onClick={onOpenDiagnostics}
                className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl hover:bg-black/5 dark:hover:bg-white/10 text-sm font-semibold text-[#0d0d0d] dark:text-[#ececec] transition-colors"
              >
                <span>CogniRAG</span>
                <span className="text-xs font-normal text-black/40 dark:text-white/40">
                  {health?.gemini_model || 'gemini-1.5-flash'}
                </span>
                <ChevronDown className="w-3.5 h-3.5 text-black/40 dark:text-white/40" />
              </button>

              {/* Document Scope Pill */}
              <div className="relative">
                <select
                  value={selectedDocumentId || ''}
                  onChange={(e) => onSelectDocumentFilter(e.target.value || null)}
                  className="appearance-none text-xs font-medium py-1.5 pl-3 pr-7 rounded-full border border-black/10 dark:border-white/15 bg-black/[0.02] dark:bg-white/[0.05] hover:bg-black/[0.05] dark:hover:bg-white/[0.08] text-[#0d0d0d] dark:text-[#ececec] focus:outline-none cursor-pointer transition-colors"
                >
                  <option value="">All Documents ({indexedDocs.length})</option>
                  {indexedDocs.map((doc) => (
                    <option key={doc.id} value={doc.id}>
                      {doc.filename}
                    </option>
                  ))}
                </select>
                <ChevronDown className="w-3 h-3 absolute right-2.5 top-1/2 -translate-y-1/2 text-black/40 dark:text-white/40 pointer-events-none" />
              </div>
            </div>
          </div>

          {/* Right Header: Documents & Retrieval Depth */}
          <div className="flex items-center gap-2">
            <div className="hidden sm:flex items-center gap-1 text-xs text-black/50 dark:text-white/50 pr-2">
              <span className="text-[11px]">Depth:</span>
              {[2, 4, 8].map((k) => (
                <button
                  key={k}
                  onClick={() => onSelectTopK(k)}
                  className={`px-2 py-0.5 rounded-full text-xs transition-colors ${
                    topK === k
                      ? 'bg-black text-white dark:bg-white dark:text-black font-semibold'
                      : 'hover:bg-black/5 dark:hover:bg-white/10'
                  }`}
                  title={`Retrieve ${k} chunks from vector index`}
                >
                  k={k}
                </button>
              ))}
            </div>

            <button
              onClick={onOpenDocumentsDrawer}
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-medium border border-black/10 dark:border-white/15 bg-white dark:bg-[#212121] hover:bg-black/5 dark:hover:bg-white/5 text-[#0d0d0d] dark:text-[#ececec] transition-colors shadow-2xs"
            >
              <Files className="w-3.5 h-3.5" />
              <span>Documents ({documents.length})</span>
            </button>

            <button
              onClick={toggleTheme}
              className="p-2 rounded-full border border-black/10 dark:border-white/15 bg-white dark:bg-[#212121] hover:bg-black/5 dark:hover:bg-white/5 text-[#0d0d0d] dark:text-[#ececec] transition-colors shadow-2xs"
              title={`Switch to ${theme === 'light' ? 'dark' : 'light'} theme`}
            >
              {theme === 'light' ? <Moon className="w-3.5 h-3.5 text-black/60" /> : <Sun className="w-3.5 h-3.5 text-amber-400" />}
            </button>
          </div>
        </header>

        {/* Central View: ChatGPT Centered Landing OR Message Stream */}
        {!hasMessages ? (
          /* ========================================================
             CHATGPT CENTERED LANDING VIEW
             ======================================================== */
          <div className="flex-1 flex flex-col items-center justify-center px-4 max-w-2xl mx-auto w-full -mt-10 space-y-7 select-none">
            {/* Friendly Minimalist Greeting */}
            <div className="text-center space-y-1.5">
              <h1 className="text-3xl font-semibold tracking-tight text-[#0d0d0d] dark:text-white">
                What can I help with?
              </h1>
              <p className="text-xs text-black/45 dark:text-white/45">
                Ask questions about your uploaded documents with grounded vector citations.
              </p>
            </div>

            {/* Big Centered ChatGPT Input Capsule */}
            <div className="w-full">
              <form
                onSubmit={handleSubmit}
                className="w-full rounded-[26px] border border-black/15 dark:border-white/15 bg-[#f4f4f4]/60 dark:bg-[#2f2f2f] focus-within:bg-white dark:focus-within:bg-[#2f2f2f] p-3 shadow-sm focus-within:shadow-md focus-within:border-black/30 dark:focus-within:border-white/30 transition-all"
              >
                {/* Active Document Tag Pill */}
                {selectedDoc && (
                  <div className="mb-2 inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-medium bg-black/5 dark:bg-white/10 text-[#0d0d0d] dark:text-[#ececec]">
                    <FileText className="w-3 h-3 text-black/50 dark:text-white/50" />
                    <span className="truncate max-w-[200px]">{selectedDoc.filename}</span>
                    <button
                      type="button"
                      onClick={() => onSelectDocumentFilter(null)}
                      className="hover:opacity-70 ml-0.5"
                    >
                      <X className="w-3 h-3" />
                    </button>
                  </div>
                )}

                <textarea
                  ref={textareaRef}
                  rows={2}
                  value={inputText}
                  onChange={(e) => setInputText(e.target.value)}
                  onKeyDown={handleKeyDown}
                  placeholder={
                    selectedDoc
                      ? `Ask questions about ${selectedDoc.filename}...`
                      : 'Ask anything about your documents, or start a query...'
                  }
                  className="w-full resize-none bg-transparent px-2 py-1 text-sm text-[#0d0d0d] dark:text-white placeholder-black/40 dark:placeholder-white/40 focus:outline-none leading-relaxed"
                />

                <div className="flex items-center justify-between pt-2">
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={() => fileInputRef.current?.click()}
                      className="p-1.5 text-black/50 hover:text-black dark:text-white/50 dark:hover:text-white rounded-full hover:bg-black/5 dark:hover:bg-white/10 transition-colors"
                      title="Attach documents"
                    >
                      <Paperclip className="w-4 h-4" />
                    </button>
                    <span className="text-[11px] text-black/40 dark:text-white/40 font-medium">
                      {indexedDocs.length > 0
                        ? `${indexedDocs.length} document(s) indexed`
                        : 'No documents yet (attach files)'}
                    </span>
                  </div>

                  <button
                    type="submit"
                    disabled={!inputText.trim() || isLoading}
                    className="w-8 h-8 rounded-full bg-black text-white dark:bg-white dark:text-black flex items-center justify-center disabled:opacity-20 hover:opacity-85 transition-opacity shadow-2xs"
                  >
                    <ArrowUp className="w-4 h-4 stroke-[2.5]" />
                  </button>
                </div>
              </form>
            </div>

            {/* Quick Suggestion Pills */}
            <div className="w-full flex flex-wrap justify-center gap-2">
              {suggestions.map((item, i) => (
                <button
                  key={i}
                  onClick={() => {
                    setInputText(item.prompt);
                    textareaRef.current?.focus();
                  }}
                  className="px-3.5 py-2 rounded-2xl border border-black/10 dark:border-white/10 bg-white dark:bg-[#212121] hover:bg-[#f4f4f4] dark:hover:bg-[#2f2f2f] text-xs text-black/70 dark:text-white/70 transition-colors shadow-2xs"
                >
                  {item.label}
                </button>
              ))}
            </div>
          </div>
        ) : (
          /* ========================================================
             ACTIVE CONVERSATION STREAM (ChatGPT Style)
             ======================================================== */
          <div className="flex-1 overflow-y-auto px-4 py-6 md:px-8 space-y-6">
            <div className="max-w-3xl mx-auto space-y-6">
              {messages.map((msg) => {
                const isUser = msg.role === 'user';
                return (
                  <div
                    key={msg.id}
                    className={`flex flex-col ${isUser ? 'items-end' : 'items-start'}`}
                  >
                    {/* Message Bubble / Stream Container */}
                    <div
                      className={`text-sm leading-relaxed ${
                        isUser
                          ? 'max-w-[80%] rounded-3xl px-5 py-3 bg-[#f4f4f4] dark:bg-[#303030] text-[#0d0d0d] dark:text-[#ececec]'
                          : 'w-full text-[#0d0d0d] dark:text-[#ececec] py-2'
                      }`}
                    >
                      <div className="prose prose-sm max-w-none dark:prose-invert prose-headings:font-semibold prose-a:text-blue-600 dark:prose-a:text-blue-400">
                        <ReactMarkdown
                          components={{
                            code: ({ node: _node, className, children, ...props }) => {
                              const match = /language-(\w+)/.exec(className || '');
                              const isInline = !match && !String(children).includes('\n');
                              if (isInline) {
                                return (
                                  <code
                                    className="px-1.5 py-0.5 rounded text-[13px] font-mono bg-black/5 dark:bg-white/10 text-[#0d0d0d] dark:text-[#ececec]"
                                    {...props}
                                  >
                                    {children}
                                  </code>
                                );
                              }
                              return (
                                <div className="my-3 rounded-xl overflow-hidden border border-black/10 dark:border-white/10 bg-[#171717] text-white font-mono text-xs">
                                  <div className="flex items-center justify-between px-3.5 py-1.5 bg-[#212121] border-b border-white/10 text-[11px] text-white/50 uppercase tracking-wider">
                                    <span>{match ? match[1] : 'code'}</span>
                                    <button
                                      type="button"
                                      onClick={() => navigator.clipboard.writeText(String(children).replace(/\n$/, ''))}
                                      className="hover:text-white flex items-center gap-1"
                                    >
                                      <Copy className="w-3 h-3" />
                                      <span>Copy code</span>
                                    </button>
                                  </div>
                                  <pre className="p-3.5 overflow-x-auto text-xs leading-relaxed">
                                    <code>{children}</code>
                                  </pre>
                                </div>
                              );
                            },
                          }}
                        >
                          {msg.content}
                        </ReactMarkdown>
                      </div>

                      {/* Source Citations (ChatGPT Search Style Pills) */}
                      {!isUser && msg.citations && msg.citations.length > 0 && (
                        <div className="mt-4 pt-3 border-t border-black/[0.08] dark:border-white/[0.08] space-y-2">
                          <div className="flex items-center gap-1.5 text-xs font-semibold text-black/50 dark:text-white/50">
                            <Sparkles className="w-3.5 h-3.5 text-blue-500" />
                            <span>Sources ({msg.citations.length})</span>
                          </div>

                          <div className="flex flex-wrap gap-2">
                            {msg.citations.map((cite: Citation, idx: number) => {
                              const citeKey = `${msg.id}-${idx}`;
                              const isExpanded = expandedCitationId === citeKey;
                              const scorePercent = Math.round((cite.similarity_score || 0) * 100);
                              const isCopied = copiedSnippetId === citeKey;

                              return (
                                <div key={citeKey} className="text-xs">
                                  <button
                                    onClick={() => toggleCitation(citeKey)}
                                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-black/5 dark:bg-white/10 hover:bg-black/10 dark:hover:bg-white/15 text-xs text-[#0d0d0d] dark:text-[#ececec] transition-colors"
                                  >
                                    <FileText className="w-3 h-3 text-black/40 dark:text-white/40" />
                                    <span className="font-medium truncate max-w-[150px]">
                                      {cite.document_name}
                                    </span>
                                    <span className="text-[11px] text-black/40 dark:text-white/40">
                                      p.{cite.page_number}
                                    </span>
                                    {scorePercent > 0 && (
                                      <span className="text-[10px] px-1 rounded bg-black/10 dark:bg-white/10 text-black/60 dark:text-white/60 font-mono">
                                        {scorePercent}%
                                      </span>
                                    )}
                                    {isExpanded ? (
                                      <ChevronUp className="w-3 h-3 text-black/40 dark:text-white/40" />
                                    ) : (
                                      <ChevronDown className="w-3 h-3 text-black/40 dark:text-white/40" />
                                    )}
                                  </button>

                                  {/* Expanded Snippet Excerpt Card */}
                                  {isExpanded && (
                                    <div className="mt-2 p-3 rounded-2xl bg-black/[0.03] dark:bg-white/[0.05] border border-black/10 dark:border-white/10 text-xs text-black/70 dark:text-white/70 max-w-lg space-y-1.5">
                                      <div className="flex items-center justify-between text-[11px] text-black/40 dark:text-white/40 font-mono">
                                        <span>Chunk: {cite.chunk_id}</span>
                                        <button
                                          onClick={() => handleCopySnippet(citeKey, cite.snippet)}
                                          className="hover:text-black dark:hover:text-white flex items-center gap-1 font-sans"
                                        >
                                          {isCopied ? (
                                            <>
                                              <Check className="w-2.5 h-2.5 text-emerald-500" />
                                              <span className="text-emerald-500">Copied</span>
                                            </>
                                          ) : (
                                            <>
                                              <Copy className="w-2.5 h-2.5" />
                                              <span>Copy excerpt</span>
                                            </>
                                          )}
                                        </button>
                                      </div>
                                      <p className="italic leading-relaxed whitespace-pre-wrap">
                                        "{cite.snippet}"
                                      </p>
                                    </div>
                                  )}
                                </div>
                              );
                            })}
                          </div>
                        </div>
                      )}
                    </div>

                    {/* Copy Response Button */}
                    {!isUser && (
                      <div className="flex items-center gap-2 pt-1 text-xs text-black/40 dark:text-white/40">
                        <button
                          onClick={() => handleCopy(msg.id, msg.content)}
                          className="hover:text-black dark:hover:text-white flex items-center gap-1 px-1 py-0.5 rounded transition-colors"
                        >
                          {copiedMessageId === msg.id ? (
                            <>
                              <Check className="w-3.5 h-3.5 text-emerald-500" />
                              <span className="text-emerald-500">Copied</span>
                            </>
                          ) : (
                            <>
                              <Copy className="w-3.5 h-3.5" />
                              <span>Copy</span>
                            </>
                          )}
                        </button>
                      </div>
                    )}
                  </div>
                );
              })}

              {/* Streaming Indicator */}
              {isLoading && (
                <div className="flex items-center gap-2 text-xs text-black/40 dark:text-white/40 py-2">
                  <span className="w-1.5 h-1.5 rounded-full bg-blue-500 animate-pulse" />
                  <span>Thinking...</span>
                </div>
              )}

              <div ref={messagesEndRef} />
            </div>
          </div>
        )}

        {/* Pinned Bottom Input Capsule (when chatting) */}
        {hasMessages && (
          <div className="p-4 bg-gradient-to-t from-white via-white dark:from-[#212121] dark:via-[#212121] to-transparent">
            <div className="max-w-3xl mx-auto space-y-1.5">
              <form
                onSubmit={handleSubmit}
                className="flex items-end gap-2 rounded-[26px] border border-black/15 dark:border-white/15 bg-[#f4f4f4]/70 dark:bg-[#2f2f2f] focus-within:bg-white dark:focus-within:bg-[#2f2f2f] px-3.5 py-2.5 shadow-sm focus-within:border-black/30 dark:focus-within:border-white/30 transition-all"
              >
                <button
                  type="button"
                  onClick={() => fileInputRef.current?.click()}
                  className="p-1.5 text-black/50 hover:text-black dark:text-white/50 dark:hover:text-white rounded-full hover:bg-black/5 dark:hover:bg-white/10 transition-colors shrink-0"
                  title="Attach document"
                >
                  <Paperclip className="w-4 h-4" />
                </button>

                <textarea
                  ref={textareaRef}
                  rows={1}
                  value={inputText}
                  onChange={(e) => setInputText(e.target.value)}
                  onKeyDown={handleKeyDown}
                  placeholder={
                    selectedDoc
                      ? `Ask questions about ${selectedDoc.filename}...`
                      : 'Ask a question or continue the conversation...'
                  }
                  className="flex-1 max-h-36 resize-none bg-transparent py-1 text-sm text-[#0d0d0d] dark:text-white placeholder-black/40 dark:placeholder-white/40 focus:outline-none leading-relaxed"
                />

                <button
                  type="submit"
                  disabled={!inputText.trim() || isLoading}
                  className="w-8 h-8 rounded-full bg-black text-white dark:bg-white dark:text-black flex items-center justify-center disabled:opacity-20 hover:opacity-85 transition-opacity shrink-0 shadow-2xs"
                >
                  <ArrowUp className="w-4 h-4 stroke-[2.5]" />
                </button>
              </form>

              <p className="text-center text-[11px] text-black/40 dark:text-white/40 select-none">
                CogniRAG can make mistakes. Verify important facts with document sources.
              </p>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
