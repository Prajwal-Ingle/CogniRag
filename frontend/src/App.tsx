import React, { useState, useEffect, useCallback } from 'react';
import { ChatView } from './components/ChatView';
import { DocumentsDrawer } from './components/DocumentsDrawer';
import { DiagnosticsModal } from './components/DiagnosticsModal';
import { api } from './services/api';
import type { DocumentItem } from './types/document';
import type { Conversation, Message, HealthStatus } from './types/chat';

export const App: React.FC = () => {
  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [activeConversationId, setActiveConversationId] = useState<string | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [selectedDocumentFilter, setSelectedDocumentFilter] = useState<string | null>(null);
  const [topK, setTopK] = useState<number>(4);
  const [health, setHealth] = useState<HealthStatus | null>(null);

  const [isLoadingDocs, setIsLoadingDocs] = useState(false);
  const [isLoadingChat, setIsLoadingChat] = useState(false);
  const [isDocsDrawerOpen, setIsDocsDrawerOpen] = useState(false);
  const [isDiagnosticsOpen, setIsDiagnosticsOpen] = useState(false);
  const [notification, setNotification] = useState<{ message: string; type: 'success' | 'error' | 'info' } | null>(null);

  const showNotification = (message: string, type: 'success' | 'error' | 'info' = 'success') => {
    setNotification({ message, type });
    setTimeout(() => setNotification(null), 3500);
  };

  // Fetch Health Diagnostics
  const fetchHealth = useCallback(async () => {
    try {
      const data = await api.getHealth();
      setHealth(data);
    } catch {
      // Backend may be offline or starting up
    }
  }, []);

  // Fetch Documents
  const fetchDocuments = useCallback(async () => {
    setIsLoadingDocs(true);
    try {
      const data = await api.listDocuments();
      setDocuments(data.documents);
    } catch (err) {
      console.error('Failed to fetch documents:', err);
    } finally {
      setIsLoadingDocs(false);
    }
  }, []);

  // Fetch Conversations
  const fetchConversations = useCallback(async () => {
    try {
      const data = await api.listConversations();
      setConversations(data);
    } catch (err) {
      console.error('Failed to fetch conversations:', err);
    }
  }, []);

  // Fetch active conversation messages
  const fetchMessages = useCallback(async (convId: string) => {
    try {
      const detail = await api.getConversation(convId);
      setMessages(detail.messages);
    } catch (err) {
      console.error('Failed to fetch conversation messages:', err);
    }
  }, []);

  useEffect(() => {
    fetchHealth();
    fetchDocuments();
    fetchConversations();
  }, [fetchHealth, fetchDocuments, fetchConversations]);

  useEffect(() => {
    if (activeConversationId) {
      fetchMessages(activeConversationId);
    } else {
      setMessages([]);
    }
  }, [activeConversationId, fetchMessages]);

  // Polling for processing documents
  useEffect(() => {
    const hasProcessing = documents.some((d) => d.status === 'Processing' || d.status === 'Uploaded');
    if (!hasProcessing) return;

    const interval = setInterval(() => {
      fetchDocuments();
      fetchHealth();
    }, 2500);

    return () => clearInterval(interval);
  }, [documents, fetchDocuments, fetchHealth]);

  // New Conversation Handler
  const handleNewConversation = useCallback(() => {
    setActiveConversationId(null);
    setMessages([]);
  }, []);

  // Global Keyboard Shortcuts
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key === 'n') {
        e.preventDefault();
        handleNewConversation();
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [handleNewConversation]);

  // File Upload Handler
  const handleUploadFiles = async (files: File[]) => {
    try {
      showNotification(`Extracting & indexing ${files.length} document(s) in browser...`, 'info');
      await api.uploadDocuments(files);
      showNotification('Documents indexed in browser session.', 'success');
    } catch (err: any) {
      showNotification(err.message || 'Upload failed', 'error');
    } finally {
      await fetchDocuments();
      await fetchHealth();
    }
  };

  // Delete Document Handler
  const handleDeleteDocument = async (docId: string) => {
    try {
      await api.deleteDocument(docId);
      showNotification('Document deleted from repository.', 'success');
      if (selectedDocumentFilter === docId) {
        setSelectedDocumentFilter(null);
      }
      await fetchDocuments();
      await fetchHealth();
    } catch (err: any) {
      showNotification(err.message || 'Failed to delete document', 'error');
    }
  };


  // Delete Conversation Handler
  const handleDeleteConversation = async (convId: string) => {
    try {
      await api.deleteConversation(convId);
      if (activeConversationId === convId) {
        setActiveConversationId(null);
        setMessages([]);
      }
      await fetchConversations();
      showNotification('Session removed.', 'success');
    } catch (err: any) {
      showNotification(err.message || 'Failed to delete session', 'error');
    }
  };

  // Send Message Handler
  const handleSendMessage = async (text: string) => {
    setIsLoadingChat(true);

    const tempUserMsg: Message = {
      id: `temp-${Date.now()}`,
      conversation_id: activeConversationId || '',
      role: 'user',
      content: text,
      created_at: new Date().toISOString(),
    };
    setMessages((prev) => [...prev, tempUserMsg]);

    try {
      const response = await api.sendMessage(
        text,
        activeConversationId,
        selectedDocumentFilter,
        topK
      );

      if (!activeConversationId || activeConversationId !== response.conversation_id) {
        setActiveConversationId(response.conversation_id);
        await fetchConversations();
      }

      setMessages((prev) => [...prev, response.message]);
    } catch (err: any) {
      showNotification(err.message || 'Failed to synthesize answer', 'error');
      const errorMsg: Message = {
        id: `err-${Date.now()}`,
        conversation_id: activeConversationId || '',
        role: 'assistant',
        content: `**Retrieval / Generation Error:** ${err.message || 'An error occurred while generating the grounded answer. Verify that the backend daemon is running.'}`,
        created_at: new Date().toISOString(),
      };
      setMessages((prev) => [...prev, errorMsg]);
    } finally {
      setIsLoadingChat(false);
    }
  };

  const totalChunks = documents.reduce((acc, d) => acc + (d.total_chunks || 0), 0);

  return (
    <div className="h-screen w-screen overflow-hidden bg-white dark:bg-[#212121] text-[#0d0d0d] dark:text-[#ececec] font-sans">
      {/* Toast Notification */}
      {notification && (
        <div
          className={`fixed bottom-6 right-6 z-50 px-4 py-2 rounded-full shadow-lg border text-xs font-medium transition-all animate-in slide-in-from-bottom-2 ${
            notification.type === 'error'
              ? 'bg-red-50 text-red-700 dark:bg-red-950/90 dark:text-red-300 border-red-200 dark:border-red-900'
              : notification.type === 'info'
              ? 'bg-blue-50 text-blue-700 dark:bg-blue-950/90 dark:text-blue-300 border-blue-200 dark:border-blue-900'
              : 'bg-black text-white dark:bg-white dark:text-black border-transparent'
          }`}
        >
          {notification.message}
        </div>
      )}

      {/* Main Intelligence Workstation */}
      <ChatView
        conversations={conversations}
        activeConversationId={activeConversationId}
        messages={messages}
        documents={documents}
        selectedDocumentId={selectedDocumentFilter}
        topK={topK}
        health={health}
        isLoading={isLoadingChat}
        onSelectConversation={setActiveConversationId}
        onNewConversation={handleNewConversation}
        onDeleteConversation={handleDeleteConversation}
        onSendMessage={handleSendMessage}
        onSelectDocumentFilter={setSelectedDocumentFilter}
        onSelectTopK={setTopK}
        onOpenDocumentsDrawer={() => setIsDocsDrawerOpen(true)}
        onOpenDiagnostics={() => setIsDiagnosticsOpen(true)}
        onUploadFiles={handleUploadFiles}
      />

      {/* Integrated Knowledge Base Drawer */}
      <DocumentsDrawer
        isOpen={isDocsDrawerOpen}
        onClose={() => setIsDocsDrawerOpen(false)}
        documents={documents}
        isLoading={isLoadingDocs}
        selectedDocumentId={selectedDocumentFilter}
        onSelectDocumentFilter={setSelectedDocumentFilter}
        onUploadFiles={handleUploadFiles}
        onDeleteDocument={handleDeleteDocument}
      />

      {/* Diagnostics Modal */}
      <DiagnosticsModal
        isOpen={isDiagnosticsOpen}
        onClose={() => setIsDiagnosticsOpen(false)}
        health={health}
        totalDocuments={documents.length}
        totalChunks={totalChunks}
      />
    </div>
  );
};

export default App;
