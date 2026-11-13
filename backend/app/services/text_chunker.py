import re
import uuid
from typing import List, Optional
from pydantic import BaseModel, Field

from app.services.document_loader import ExtractedDocument
from app.services.text_cleaner import TextCleaner
from app.utils.logging import logger


class DocumentChunk(BaseModel):
    chunk_id: str
    document_id: str
    filename: str
    page_number: int
    chunk_index: int
    content: str
    token_count: int = Field(default=0)


class TextChunker:
    """
    Splits extracted document pages into semantic chunks with configurable size and overlap.
    Preserves exact document ID, filename, and page number metadata.
    """

    def __init__(self, chunk_size: int = 500, chunk_overlap: int = 100):
        if chunk_overlap >= chunk_size:
            raise ValueError("chunk_overlap must be strictly less than chunk_size")
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap

    @staticmethod
    def estimate_tokens(text: str) -> int:
        """
        Approximate token count based on whitespace and punctuation tokens.
        Roughly 1 word = ~1.3 tokens.
        """
        words = text.split()
        return max(1, int(len(words) * 1.3))

    def _split_into_sentences(self, text: str) -> List[str]:
        """
        Splits text into sentences while keeping punctuation.
        """
        # Split on period, exclamation, or question mark followed by space or newline
        sentences = re.split(r'(?<=[.!?])\s+', text)
        return [s.strip() for s in sentences if s.strip()]

    def chunk_page(
        self,
        text: str,
        document_id: str,
        filename: str,
        page_number: int,
        start_chunk_index: int = 0
    ) -> List[DocumentChunk]:
        """
        Chunks a single page's text, preserving page_number.
        """
        cleaned_text = TextCleaner.clean(text)
        if not cleaned_text:
            return []

        # If total page text is within chunk_size, return it as single chunk
        est_tokens = self.estimate_tokens(cleaned_text)
        if est_tokens <= self.chunk_size:
            chunk_id = f"{document_id}_p{page_number}_c{start_chunk_index}"
            return [
                DocumentChunk(
                    chunk_id=chunk_id,
                    document_id=document_id,
                    filename=filename,
                    page_number=page_number,
                    chunk_index=start_chunk_index,
                    content=cleaned_text,
                    token_count=est_tokens
                )
            ]

        # Break page into sentences for natural boundary chunking
        sentences = self._split_into_sentences(cleaned_text)
        if not sentences:
            # Fallback to word splitting if no sentence boundaries found
            words = cleaned_text.split()
            sentences = [" ".join(words[i:i+50]) for i in range(0, len(words), 50)]

        chunks: List[DocumentChunk] = []
        current_chunk_sentences: List[str] = []
        current_tokens = 0
        chunk_idx = start_chunk_index

        i = 0
        while i < len(sentences):
            sentence = sentences[i]
            sent_tokens = self.estimate_tokens(sentence)

            # If a single sentence exceeds chunk_size, split by words
            if sent_tokens > self.chunk_size:
                words = sentence.split()
                step = max(1, int(self.chunk_size / 1.3))
                overlap_words = max(1, int(self.chunk_overlap / 1.3))
                
                sub_start = 0
                while sub_start < len(words):
                    sub_words = words[sub_start:sub_start + step]
                    sub_text = " ".join(sub_words)
                    chunk_id = f"{document_id}_p{page_number}_c{chunk_idx}"
                    chunks.append(
                        DocumentChunk(
                            chunk_id=chunk_id,
                            document_id=document_id,
                            filename=filename,
                            page_number=page_number,
                            chunk_index=chunk_idx,
                            content=sub_text,
                            token_count=self.estimate_tokens(sub_text)
                        )
                    )
                    chunk_idx += 1
                    if sub_start + step >= len(words):
                        break
                    sub_start += (step - overlap_words)
                i += 1
                continue

            if current_tokens + sent_tokens > self.chunk_size and current_chunk_sentences:
                # Emit current chunk
                chunk_text = " ".join(current_chunk_sentences)
                chunk_id = f"{document_id}_p{page_number}_c{chunk_idx}"
                chunks.append(
                    DocumentChunk(
                        chunk_id=chunk_id,
                        document_id=document_id,
                        filename=filename,
                        page_number=page_number,
                        chunk_index=chunk_idx,
                        content=chunk_text,
                        token_count=self.estimate_tokens(chunk_text)
                    )
                )
                chunk_idx += 1

                # Calculate overlap: backtrack sentences until overlap target is met
                overlap_tokens = 0
                overlap_sentences = []
                for s in reversed(current_chunk_sentences):
                    s_tok = self.estimate_tokens(s)
                    if overlap_tokens + s_tok <= self.chunk_overlap:
                        overlap_sentences.insert(0, s)
                        overlap_tokens += s_tok
                    else:
                        break

                current_chunk_sentences = overlap_sentences
                current_tokens = overlap_tokens

            current_chunk_sentences.append(sentence)
            current_tokens += sent_tokens
            i += 1

        # Emit remaining sentences if any
        if current_chunk_sentences:
            chunk_text = " ".join(current_chunk_sentences)
            chunk_id = f"{document_id}_p{page_number}_c{chunk_idx}"
            chunks.append(
                DocumentChunk(
                    chunk_id=chunk_id,
                    document_id=document_id,
                    filename=filename,
                    page_number=page_number,
                    chunk_index=chunk_idx,
                    content=chunk_text,
                    token_count=self.estimate_tokens(chunk_text)
                )
            )

        return chunks

    def chunk_document(
        self,
        extracted_doc: ExtractedDocument,
        document_id: Optional[str] = None
    ) -> List[DocumentChunk]:
        """
        Chunks an entire document page by page, preserving page metadata.
        """
        doc_id = document_id or str(uuid.uuid4())
        all_chunks: List[DocumentChunk] = []
        global_chunk_idx = 0

        logger.info(f"Chunking document '{extracted_doc.filename}' ({extracted_doc.total_pages} pages)")

        for page in extracted_doc.pages:
            page_chunks = self.chunk_page(
                text=page.text,
                document_id=doc_id,
                filename=extracted_doc.filename,
                page_number=page.page_number,
                start_chunk_index=global_chunk_idx
            )
            all_chunks.extend(page_chunks)
            global_chunk_idx += len(page_chunks)

        logger.info(f"Generated {len(all_chunks)} chunks for '{extracted_doc.filename}'")
        return all_chunks
