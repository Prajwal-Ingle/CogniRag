export type DocumentStatus = 'Uploaded' | 'Processing' | 'Indexed' | 'Failed';

export interface DocumentItem {
  id: string;
  filename: string;
  file_size_bytes: number;
  file_type: string;
  total_pages: number;
  total_chunks: number;
  status: DocumentStatus;
  error_message?: string | null;
  created_at: string;
  updated_at: string;
}

export interface DocumentListResponse {
  documents: DocumentItem[];
  total: number;
}

export interface DashboardStats {
  total_documents: number;
  processed_documents: number;
  indexed_chunks: number;
  total_conversations: number;
  status_counts: Record<string, number>;
  recent_documents: DocumentItem[];
}
