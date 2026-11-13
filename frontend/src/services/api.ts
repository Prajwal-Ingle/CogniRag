import type { DashboardStats, DocumentItem, DocumentListResponse } from '../types/document';
import type { ChatResponse, Conversation, ConversationDetail, HealthStatus } from '../types/chat';

const BASE_URL = import.meta.env.VITE_API_URL || '';

export function getClientId(): string {
  const KEY = 'cognirag_browser_client_id';
  let id = localStorage.getItem(KEY);
  if (!id) {
    id = 'browser_' + Math.random().toString(36).substring(2, 11) + '_' + Date.now().toString(36);
    localStorage.setItem(KEY, id);
  }
  return id;
}

async function handleResponse<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let errorDetail = `Request failed with status ${res.status}`;
    try {
      const data = await res.json();
      if (data && data.detail) {
        errorDetail = typeof data.detail === 'string' ? data.detail : JSON.stringify(data.detail);
      }
    } catch {
      errorDetail = res.statusText || errorDetail;
    }
    throw new Error(errorDetail);
  }
  return res.json() as Promise<T>;
}

export const api = {
  // Health
  getHealth: async (): Promise<HealthStatus> => {
    const res = await fetch(`${BASE_URL}/health`);
    return handleResponse<HealthStatus>(res);
  },

  // Dashboard
  getDashboardStats: async (): Promise<DashboardStats> => {
    const res = await fetch(`${BASE_URL}/api/dashboard/stats`);
    return handleResponse<DashboardStats>(res);
  },

  // Documents
  listDocuments: async (skip = 0, limit = 100): Promise<DocumentListResponse> => {
    const res = await fetch(`${BASE_URL}/api/documents?skip=${skip}&limit=${limit}`);
    return handleResponse<DocumentListResponse>(res);
  },

  getDocument: async (documentId: string): Promise<DocumentItem> => {
    const res = await fetch(`${BASE_URL}/api/documents/${documentId}`);
    return handleResponse<DocumentItem>(res);
  },

  getDocumentStatus: async (documentId: string): Promise<DocumentItem> => {
    const res = await fetch(`${BASE_URL}/api/documents/${documentId}/status`);
    return handleResponse<DocumentItem>(res);
  },

  uploadDocuments: async (files: File[]): Promise<DocumentItem[]> => {
    const formData = new FormData();
    files.forEach((file) => formData.append('files', file));

    const res = await fetch(`${BASE_URL}/api/documents/upload`, {
      method: 'POST',
      body: formData,
    });
    return handleResponse<DocumentItem[]>(res);
  },

  deleteDocument: async (documentId: string): Promise<{ message: string }> => {
    const res = await fetch(`${BASE_URL}/api/documents/${documentId}`, {
      method: 'DELETE',
    });
    return handleResponse<{ message: string }>(res);
  },

  // Chat (Scoped per Browser Client ID)
  sendMessage: async (
    message: string,
    conversationId?: string | null,
    documentId?: string | null,
    topK = 4
  ): Promise<ChatResponse> => {
    const res = await fetch(`${BASE_URL}/api/chat`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'X-Client-ID': getClientId(),
      },
      body: JSON.stringify({
        message,
        conversation_id: conversationId || undefined,
        document_id: documentId || undefined,
        top_k: topK,
        client_id: getClientId(),
      }),
    });
    return handleResponse<ChatResponse>(res);
  },

  listConversations: async (): Promise<Conversation[]> => {
    const res = await fetch(`${BASE_URL}/api/conversations`, {
      headers: {
        'X-Client-ID': getClientId(),
      },
    });
    return handleResponse<Conversation[]>(res);
  },

  getConversation: async (conversationId: string): Promise<ConversationDetail> => {
    const res = await fetch(`${BASE_URL}/api/conversations/${conversationId}`, {
      headers: {
        'X-Client-ID': getClientId(),
      },
    });
    return handleResponse<ConversationDetail>(res);
  },

  deleteConversation: async (conversationId: string): Promise<{ message: string }> => {
    const res = await fetch(`${BASE_URL}/api/conversations/${conversationId}`, {
      method: 'DELETE',
      headers: {
        'X-Client-ID': getClientId(),
      },
    });
    return handleResponse<{ message: string }>(res);
  },
};
