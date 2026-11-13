export interface Citation {
  document_id: string;
  document_name: string;
  page_number: number;
  chunk_id: string;
  similarity_score: number;
  snippet: string;
}

export interface Message {
  id: string;
  conversation_id: string;
  role: 'user' | 'assistant';
  content: string;
  citations?: Citation[] | null;
  created_at: string;
}

export interface Conversation {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
  message_count?: number;
}

export interface ConversationDetail extends Conversation {
  messages: Message[];
}

export interface ChatResponse {
  conversation_id: string;
  message: Message;
  has_context: boolean;
  retrieved_chunks_count: number;
}

export interface HealthStatus {
  status: string;
  app_name: string;
  version: string;
  embedding_model: string;
  indexed_vectors_count: number;
  gemini_model: string;
  gemini_api_configured: boolean;
  storage_path: string;
}
