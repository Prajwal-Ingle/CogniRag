import type { DashboardStats, DocumentItem, DocumentListResponse } from '../types/document';
import type { ChatResponse, Conversation, ConversationDetail, HealthStatus } from '../types/chat';
import { browserRagStore } from './browserRagStore';

const BASE_URL = (import.meta.env.VITE_API_URL || '').replace(/\/+$/, '');

export const api = {
  // Health
  getHealth: async (): Promise<HealthStatus> => {
    const res = await fetch(`${BASE_URL}/health`);
    if (!res.ok) {
      throw new Error(`Health check failed with status ${res.status}`);
    }
    const data = (await res.json()) as HealthStatus;
    return {
      ...data,
      indexed_vectors_count: browserRagStore.getVectorCount(),
    };
  },

  // Dashboard
  getDashboardStats: async (): Promise<DashboardStats> => {
    return browserRagStore.getDashboardStats();
  },

  // Documents (in-browser session store)
  listDocuments: async (skip = 0, limit = 100): Promise<DocumentListResponse> => {
    const docs = browserRagStore.listDocuments(skip, limit);
    return {
      documents: docs,
      total: browserRagStore.listDocuments(0, 10000).length,
    };
  },

  getDocument: async (documentId: string): Promise<DocumentItem> => {
    return browserRagStore.getDocument(documentId);
  },

  getDocumentStatus: async (documentId: string): Promise<DocumentItem> => {
    return browserRagStore.getDocument(documentId);
  },

  uploadDocuments: async (files: File[]): Promise<DocumentItem[]> => {
    return browserRagStore.uploadDocuments(BASE_URL, files);
  },

  deleteDocument: async (documentId: string): Promise<{ message: string }> => {
    return browserRagStore.deleteDocument(documentId);
  },

  // Chat (in-browser retrieval + stateless Gemini API function)
  sendMessage: async (
    message: string,
    conversationId?: string | null,
    documentId?: string | null,
    topK = 4
  ): Promise<ChatResponse> => {
    return browserRagStore.sendMessage(BASE_URL, message, conversationId, documentId, topK);
  },

  listConversations: async (): Promise<Conversation[]> => {
    return browserRagStore.listConversations();
  },

  getConversation: async (conversationId: string): Promise<ConversationDetail> => {
    return browserRagStore.getConversation(conversationId);
  },

  deleteConversation: async (conversationId: string): Promise<{ message: string }> => {
    return browserRagStore.deleteConversation(conversationId);
  },
};
