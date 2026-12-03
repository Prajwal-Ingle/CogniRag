from typing import List, Optional
from pydantic import BaseModel, Field

from app.config import settings
from app.services.embedding_service import EmbeddingService, get_embedding_service
from app.services.vector_store import VectorStore, get_vector_store
from app.utils.logging import logger


class RetrievedChunk(BaseModel):
    chunk_id: str
    document_id: str
    filename: str
    page_number: int
    content: str
    similarity_score: float


class RetrievalResult(BaseModel):
    query: str
    chunks: List[RetrievedChunk]
    formatted_context: str
    total_found: int = 0


class SemanticRetriever:
    """
    Retrieves semantically relevant document chunks given a user query,
    preserves metadata for citations, and formats context for the LLM.
    """

    def __init__(
        self,
        embedding_service: Optional[EmbeddingService] = None,
        vector_store: Optional[VectorStore] = None
    ):
        self.embedding_service = embedding_service or get_embedding_service()
        self.vector_store = vector_store or get_vector_store()

    def retrieve(
        self,
        query: str,
        top_k: Optional[int] = None,
        score_threshold: float = 0.0,
        filter_document_id: Optional[str] = None
    ) -> RetrievalResult:
        k = top_k or settings.TOP_K
        cleaned_query = query.strip()
        if not cleaned_query:
            return RetrievalResult(query=query, chunks=[], formatted_context="", total_found=0)

        # 1. Embed query
        query_vector = self.embedding_service.embed_query(cleaned_query)

        # 2. Search vector store (pgvector supports SQL-side filtering; FAISS filters post-search)
        if filter_document_id and hasattr(self.vector_store, "_ensure_schema"):
            raw_results = self.vector_store.search(query_vector, top_k=k, filter_document_id=filter_document_id)
        else:
            search_k = k * 3 if filter_document_id else k
            raw_results = self.vector_store.search(query_vector, top_k=search_k)

        # 3. Filter and construct RetrievedChunk objects
        chunks: List[RetrievedChunk] = []
        for meta, score in raw_results:
            if score < score_threshold:
                continue
            if filter_document_id and meta.document_id != filter_document_id:
                continue

            chunks.append(
                RetrievedChunk(
                    chunk_id=meta.chunk_id,
                    document_id=meta.document_id,
                    filename=meta.filename,
                    page_number=meta.page_number,
                    content=meta.content,
                    similarity_score=round(float(score), 4)
                )
            )
            if len(chunks) >= k:
                break

        # 4. Construct formatted context with clear source delimiters
        context_blocks = []
        for idx, chunk in enumerate(chunks, start=1):
            # Guard against potential prompt injection inside retrieved text:
            # We sanitize backticks or delimiters and explicitly tag context
            sanitized_content = chunk.content.replace("```", "'''")
            block = (
                f"--- SOURCE CHUNK {idx} ---\n"
                f"Document: {chunk.filename}\n"
                f"Page: {chunk.page_number}\n"
                f"Content: {sanitized_content}\n"
            )
            context_blocks.append(block)

        formatted_context = "\n".join(context_blocks)
        logger.info(f"Retrieved {len(chunks)} chunks for query: '{cleaned_query[:40]}...'")

        return RetrievalResult(
            query=cleaned_query,
            chunks=chunks,
            formatted_context=formatted_context,
            total_found=len(chunks)
        )


def get_retriever() -> SemanticRetriever:
    return SemanticRetriever()
