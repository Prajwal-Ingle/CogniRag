import * as pdfjsLib from 'pdfjs-dist';
import pdfWorkerUrl from 'pdfjs-dist/build/pdf.worker.min.mjs?url';

pdfjsLib.GlobalWorkerOptions.workerSrc = pdfWorkerUrl;

export interface ExtractedPage {
  pageNumber: number;
  text: string;
}

export interface ExtractedDocument {
  filename: string;
  fileType: 'pdf' | 'txt';
  totalPages: number;
  pages: ExtractedPage[];
}

export interface DocumentChunk {
  chunk_id: string;
  document_id: string;
  filename: string;
  page_number: number;
  chunk_index: number;
  content: string;
  token_count: number;
}

export function cleanText(rawText: string): string {
  if (!rawText) return '';
  let text = rawText.replace(/\x00/g, '');
  // Repair broken hyphenation across line breaks
  text = text.replace(/(\w+)-\s*\r?\n\s*(\w+)/g, '$1$2');
  text = text.replace(/\r\n/g, '\n').replace(/\r/g, '\n');
  text = text.replace(/\n{3,}/g, '\n\n');
  const lines = text.split('\n').map((line) => line.replace(/[ \t]+/g, ' ').trim());
  return lines.join('\n').trim();
}

export async function extractDocumentFromFile(file: File): Promise<ExtractedDocument> {
  const filename = file.name || 'uploaded_file';
  const ext = filename.slice(filename.lastIndexOf('.')).toLowerCase();

  if (ext === '.txt') {
    const content = await file.text();
    const rawPages = content.includes('\x0c') ? content.split('\x0c') : [content];
    const pages: ExtractedPage[] = rawPages.map((text, idx) => ({
      pageNumber: idx + 1,
      text,
    }));
    return {
      filename,
      fileType: 'txt',
      totalPages: pages.length,
      pages,
    };
  }

  if (ext === '.pdf') {
    const buffer = await file.arrayBuffer();
    const loadingTask = pdfjsLib.getDocument({ data: new Uint8Array(buffer) });
    const pdf = await loadingTask.promise;
    const pages: ExtractedPage[] = [];

    for (let i = 1; i <= pdf.numPages; i++) {
      const page = await pdf.getPage(i);
      const textContent = await page.getTextContent();
      const strings = textContent.items
        .map((item) => ('str' in item ? item.str : ''))
        .filter(Boolean);
      pages.push({
        pageNumber: i,
        text: strings.join(' '),
      });
    }

    if (pages.length === 0) {
      pages.push({ pageNumber: 1, text: '' });
    }

    return {
      filename,
      fileType: 'pdf',
      totalPages: pages.length,
      pages,
    };
  }

  throw new Error(`Unsupported file format '${ext}'. Allowed: .pdf, .txt`);
}

export function chunkDocument(
  extracted: ExtractedDocument,
  documentId: string,
  chunkSize = 500,
  chunkOverlap = 100
): DocumentChunk[] {
  const chunks: DocumentChunk[] = [];
  let globalIndex = 0;

  for (const page of extracted.pages) {
    const cleaned = cleanText(page.text);
    if (!cleaned) continue;

    const words = cleaned.split(/\s+/).filter(Boolean);
    if (words.length === 0) continue;

    if (words.length <= chunkSize) {
      chunks.push({
        chunk_id: `${documentId}_p${page.pageNumber}_c${globalIndex}`,
        document_id: documentId,
        filename: extracted.filename,
        page_number: page.pageNumber,
        chunk_index: globalIndex,
        content: words.join(' '),
        token_count: words.length,
      });
      globalIndex++;
      continue;
    }

    const step = Math.max(1, chunkSize - chunkOverlap);
    for (let start = 0; start < words.length; start += step) {
      const slice = words.slice(start, start + chunkSize);
      if (slice.length === 0) break;
      chunks.push({
        chunk_id: `${documentId}_p${page.pageNumber}_c${globalIndex}`,
        document_id: documentId,
        filename: extracted.filename,
        page_number: page.pageNumber,
        chunk_index: globalIndex,
        content: slice.join(' '),
        token_count: slice.length,
      });
      globalIndex++;
      if (start + chunkSize >= words.length) break;
    }
  }

  return chunks;
}
