import type { DashboardStats, DocumentItem } from '../types/document';
import type {
  ChatResponse,
  Citation,
  Conversation,
  ConversationDetail,
  Message,
} from '../types/chat';
import {
  chunkDocument,
  extractDocumentFromFile,
  type DocumentChunk,
} from './documentParser';

interface StoredChunk extends DocumentChunk {
  embedding: number[];
}

interface StoredConversation {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
  messages: Message[];
}

const MAX_FILE_SIZE_BYTES = 25 * 1024 * 1024;
const ALLOWED_EXTENSIONS = new Set(['.pdf', '.txt']);

const GREETING_PHRASES = new Set([
  'hi',
  'hello',
  'hey',
  'hola',
  'greetings',
  'good morning',
  'good afternoon',
  'good evening',
  'how are you',
  'who are you',
  'what can you do',
  'thanks',
  'thank you',
  'bye',
  'goodbye',
]);

function makeId(): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return crypto.randomUUID();
  }
  return 'id_' + Math.random().toString(36).slice(2, 11) + '_' + Date.now().toString(36);
}

function dotProduct(a: number[], b: number[]): number {
  const len = Math.min(a.length, b.length);
  let sum = 0;
  for (let i = 0; i < len; i++) {
    sum += a[i] * b[i];
  }
  return sum;
}

async function requestEmbeddings(
  baseUrl: string,
  texts: string[],
  taskType: 'RETRIEVAL_DOCUMENT' | 'RETRIEVAL_QUERY'
): Promise<number[][]> {
  if (texts.length === 0) return [];
  const res = await fetch(`${baseUrl}/api/embed`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ texts, taskType }),
  });

  if (!res.ok) {
    let detail = `Embedding request failed (${res.status})`;
    try {
      const err = await res.json();
      if (err?.detail) detail = String(err.detail);
    } catch {
      // ignore parse failure
    }
    throw new Error(detail);
  }

  const data = (await res.json()) as { embeddings: number[][] };
  return data.embeddings || [];
}

class BrowserRagStore {
  private documents = new Map<string, DocumentItem>();
  private chunks: StoredChunk[] = [];
  private conversations = new Map<string, StoredConversation>();

  getVectorCount(): number {
    return this.chunks.length;
  }

  listDocuments(skip = 0, limit = 100): DocumentItem[] {
    return Array.from(this.documents.values())
      .sort((a, b) => b.created_at.localeCompare(a.created_at))
      .slice(skip, skip + limit);
  }

  getDocument(documentId: string): DocumentItem {
    const doc = this.documents.get(documentId);
    if (!doc) throw new Error('Document not found.');
    return doc;
  }

  getDashboardStats(): DashboardStats {
    const docs = this.listDocuments(0, 1000);
    const statusCounts: Record<string, number> = {};
    let processed = 0;
    for (const d of docs) {
      statusCounts[d.status] = (statusCounts[d.status] || 0) + 1;
      if (d.status === 'Indexed') processed++;
    }
    return {
      total_documents: docs.length,
      processed_documents: processed,
      indexed_chunks: this.chunks.length,
      total_conversations: this.conversations.size,
      status_counts: statusCounts,
      recent_documents: docs.slice(0, 5),
    };
  }

  async uploadDocuments(baseUrl: string, files: File[]): Promise<DocumentItem[]> {
    if (!files || files.length === 0) {
      throw new Error('No files provided for upload.');
    }

    const created: DocumentItem[] = [];

    for (const file of files) {
      const filename = file.name || 'uploaded_file';
      const dotIdx = filename.lastIndexOf('.');
      const ext = dotIdx >= 0 ? filename.slice(dotIdx).toLowerCase() : '';

      if (!ALLOWED_EXTENSIONS.has(ext)) {
        throw new Error(
          `File '${filename}' has unsupported extension '${ext}'. Allowed: .pdf, .txt`
        );
      }
      if (file.size > MAX_FILE_SIZE_BYTES) {
        throw new Error(`File '${filename}' exceeds maximum allowed size of 25MB.`);
      }

      const now = new Date().toISOString();
      const docId = makeId();
      const docItem: DocumentItem = {
        id: docId,
        filename,
        file_size_bytes: file.size,
        file_type: ext.replace('.', ''),
        total_pages: 0,
        total_chunks: 0,
        status: 'Processing',
        error_message: null,
        created_at: now,
        updated_at: now,
      };
      this.documents.set(docId, docItem);

      try {
        const extracted = await extractDocumentFromFile(file);
        const docChunks = chunkDocument(extracted, docId);

        if (docChunks.length > 0) {
          const batchSize = 50;
          for (let i = 0; i < docChunks.length; i += batchSize) {
            const batch = docChunks.slice(i, i + batchSize);
            const embeddings = await requestEmbeddings(
              baseUrl,
              batch.map((c) => c.content),
              'RETRIEVAL_DOCUMENT'
            );
            for (let j = 0; j < batch.length; j++) {
              this.chunks.push({
                ...batch[j],
                embedding: embeddings[j] || [],
              });
            }
          }
        }

        const updated: DocumentItem = {
          ...docItem,
          total_pages: extracted.totalPages,
          total_chunks: docChunks.length,
          status: 'Indexed',
          updated_at: new Date().toISOString(),
        };
        this.documents.set(docId, updated);
        created.push(updated);
      } catch (err: unknown) {
        const message = err instanceof Error ? err.message : 'Failed to process document';
        const failed: DocumentItem = {
          ...docItem,
          status: 'Failed',
          error_message: message,
          updated_at: new Date().toISOString(),
        };
        this.documents.set(docId, failed);
        created.push(failed);
        throw new Error(message);
      }
    }

    return created;
  }

  deleteDocument(documentId: string): { message: string } {
    const doc = this.documents.get(documentId);
    if (!doc) throw new Error('Document not found.');
    this.chunks = this.chunks.filter((c) => c.document_id !== documentId);
    this.documents.delete(documentId);
    return { message: `Document '${doc.filename}' deleted successfully.` };
  }

  listConversations(): Conversation[] {
    return Array.from(this.conversations.values())
      .sort((a, b) => b.updated_at.localeCompare(a.updated_at))
      .map((c) => ({
        id: c.id,
        title: c.title,
        created_at: c.created_at,
        updated_at: c.updated_at,
        message_count: c.messages.length,
      }));
  }

  getConversation(conversationId: string): ConversationDetail {
    const conv = this.conversations.get(conversationId);
    if (!conv) throw new Error('Conversation not found.');
    return {
      id: conv.id,
      title: conv.title,
      created_at: conv.created_at,
      updated_at: conv.updated_at,
      messages: [...conv.messages],
    };
  }

  deleteConversation(conversationId: string): { message: string } {
    if (!this.conversations.has(conversationId)) {
      throw new Error('Conversation not found.');
    }
    this.conversations.delete(conversationId);
    return { message: 'Conversation deleted successfully.' };
  }

  async sendMessage(
    baseUrl: string,
    message: string,
    conversationId?: string | null,
    documentId?: string | null,
    topK = 4
  ): Promise<ChatResponse> {
    const query = message.trim();
    if (!query) throw new Error('Message cannot be empty.');

    const now = new Date().toISOString();
    let conv = conversationId ? this.conversations.get(conversationId) : undefined;
    if (!conv) {
      const id = makeId();
      const autoTitle = query.length > 40 ? query.slice(0, 40) + '...' : query;
      conv = {
        id,
        title: autoTitle,
        created_at: now,
        updated_at: now,
        messages: [],
      };
      this.conversations.set(id, conv);
    }

    const history = conv.messages.slice(-6).map((m) => ({
      role: m.role,
      content: m.content,
    }));

    const userMsg: Message = {
      id: makeId(),
      conversation_id: conv.id,
      role: 'user',
      content: query,
      created_at: now,
    };
    conv.messages.push(userMsg);

    const cleanQ = query.toLowerCase().replace(/[!?.,]+$/g, '');
    const isGreeting = GREETING_PHRASES.has(cleanQ);

    // Retrieve matching chunks in-browser
    const candidateChunks = documentId
      ? this.chunks.filter((c) => c.document_id === documentId)
      : this.chunks;

    let retrieved: Array<{ chunk: StoredChunk; score: number }> = [];
    if (!isGreeting && candidateChunks.length > 0) {
      const [queryVec] = await requestEmbeddings(baseUrl, [query], 'RETRIEVAL_QUERY');
      if (queryVec && queryVec.length > 0) {
        retrieved = candidateChunks
          .map((chunk) => ({
            chunk,
            score: dotProduct(queryVec, chunk.embedding),
          }))
          .filter((item) => item.score >= 0.35)
          .sort((a, b) => b.score - a.score)
          .slice(0, topK);
      }
    }

    const formattedContext = retrieved
      .map((item, idx) => {
        const sanitized = item.chunk.content.replace(/```/g, "'''");
        return (
          `--- SOURCE CHUNK ${idx + 1} ---\n` +
          `Document: ${item.chunk.filename}\n` +
          `Page: ${item.chunk.page_number}\n` +
          `Content: ${sanitized}\n`
        );
      })
      .join('\n');

    const res = await fetch(`${baseUrl}/api/chat`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        message: query,
        context: formattedContext,
        history,
      }),
    });

    if (!res.ok) {
      let detail = `Chat request failed (${res.status})`;
      try {
        const err = await res.json();
        if (err?.detail) detail = String(err.detail);
      } catch {
        // ignore
      }
      throw new Error(detail);
    }

    const chatData = (await res.json()) as { answer: string };
    const answer = chatData.answer || '';
    const lowerAnswer = answer.toLowerCase();
    const noInfo =
      lowerAnswer.includes('cannot be found in the uploaded documents') ||
      lowerAnswer.includes('not contain sufficient information');

    const citations: Citation[] = [];
    if (!isGreeting && !noInfo) {
      const seen = new Set<string>();
      for (const item of retrieved) {
        const key = `${item.chunk.document_id}:${item.chunk.page_number}`;
        if (!seen.has(key)) {
          seen.add(key);
          const content = item.chunk.content;
          citations.push({
            document_id: item.chunk.document_id,
            document_name: item.chunk.filename,
            page_number: item.chunk.page_number,
            chunk_id: item.chunk.chunk_id,
            similarity_score: Number(item.score.toFixed(4)),
            snippet: content.slice(0, 160).trim() + (content.length > 160 ? '...' : ''),
          });
        }
      }
    }

    const assistantMsg: Message = {
      id: makeId(),
      conversation_id: conv.id,
      role: 'assistant',
      content: answer,
      citations,
      created_at: new Date().toISOString(),
    };
    conv.messages.push(assistantMsg);
    conv.updated_at = assistantMsg.created_at;

    return {
      conversation_id: conv.id,
      message: assistantMsg,
      has_context: retrieved.length > 0 && !isGreeting,
      retrieved_chunks_count: retrieved.length,
    };
  }
}

export const browserRagStore = new BrowserRagStore();
