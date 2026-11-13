from typing import Dict, List, Optional
from pydantic import BaseModel, Field

from app.services.document_loader import DocumentLoader, ExtractedDocument
from app.services.text_chunker import TextChunker, DocumentChunk
from app.services.embedding_service import EmbeddingService, get_embedding_service
from app.services.vector_store import VectorStore, get_vector_store
from app.services.retriever import SemanticRetriever, get_retriever, RetrievedChunk
from app.services.gemini_service import GeminiService, get_gemini_service
from app.config import settings
from app.utils.logging import logger


class Citation(BaseModel):
    document_id: str
    document_name: str
    page_number: int
    chunk_id: str
    similarity_score: float
    snippet: str


class RAGResponse(BaseModel):
    query: str
    answer: str
    citations: List[Citation]
    has_context: bool
    retrieved_chunks_count: int


class IngestionResult(BaseModel):
    document_id: str
    filename: str
    total_pages: int
    total_chunks: int
    status: str
    error: Optional[str] = None


class RAGPipeline:
    """
    End-to-end orchestration pipeline for:
    1. Document ingestion: Extract -> Clean & Chunk -> Embed -> FAISS Vector Store.
    2. Retrieval & Generation: Query -> Retrieve -> Grounded Prompting -> Gemini Answer & Citations.
    """

    def __init__(
        self,
        retriever: Optional[SemanticRetriever] = None,
        gemini_service: Optional[GeminiService] = None,
        chunker: Optional[TextChunker] = None,
        embedding_service: Optional[EmbeddingService] = None,
        vector_store: Optional[VectorStore] = None
    ):
        self.embedding_service = embedding_service or get_embedding_service()
        self.vector_store = vector_store or get_vector_store()
        self.retriever = retriever or get_retriever()
        self.gemini_service = gemini_service or get_gemini_service()
        self.chunker = chunker or TextChunker(
            chunk_size=settings.CHUNK_SIZE,
            chunk_overlap=settings.CHUNK_OVERLAP
        )

    def ingest_document(
        self,
        file_path: str,
        document_id: str,
        filename: Optional[str] = None
    ) -> IngestionResult:
        """
        Executes the complete document ingestion pipeline.
        """
        try:
            # Step 1: Extract text
            extracted: ExtractedDocument = DocumentLoader.extract(
                file_path=file_path,
                original_filename=filename
            )

            # Step 2 & 3: Clean and Chunk
            chunks: List[DocumentChunk] = self.chunker.chunk_document(
                extracted_doc=extracted,
                document_id=document_id
            )

            if not chunks:
                logger.warning(f"No textual chunks generated for document {extracted.filename}")
                return IngestionResult(
                    document_id=document_id,
                    filename=extracted.filename,
                    total_pages=extracted.total_pages,
                    total_chunks=0,
                    status="Indexed"  # Document had pages but was empty of text
                )

            # Step 4: Generate Embeddings
            chunk_texts = [c.content for c in chunks]
            embeddings = self.embedding_service.embed_texts(chunk_texts)

            # Step 5: Store in FAISS
            self.vector_store.add_chunks(chunks=chunks, embeddings=embeddings)

            logger.info(f"Successfully ingested '{extracted.filename}': {extracted.total_pages} pages, {len(chunks)} chunks.")
            return IngestionResult(
                document_id=document_id,
                filename=extracted.filename,
                total_pages=extracted.total_pages,
                total_chunks=len(chunks),
                status="Indexed"
            )

        except Exception as e:
            logger.error(f"Failed ingestion for document_id {document_id}: {e}")
            return IngestionResult(
                document_id=document_id,
                filename=filename or "unknown",
                total_pages=0,
                total_chunks=0,
                status="Failed",
                error=str(e)
            )

    def delete_document(self, document_id: str) -> int:
        """
        Removes all vectors and chunk metadata for the specified document.
        """
        return self.vector_store.delete_document(document_id)

    def answer_question(
        self,
        query: str,
        conversation_history: Optional[List[Dict[str, str]]] = None,
        filter_document_id: Optional[str] = None,
        top_k: Optional[int] = None
    ) -> RAGResponse:
        """
        Executes query retrieval and generates a grounded response with source citations.
        """
        k = top_k or settings.TOP_K
        retrieval_result = self.retriever.retrieve(
            query=query,
            top_k=k,
            score_threshold=0.35,
            filter_document_id=filter_document_id
        )

        has_context = len(retrieval_result.chunks) > 0

        # Generate answer via Gemini
        answer = self.gemini_service.generate_answer(
            query=query,
            context=retrieval_result.formatted_context,
            conversation_history=conversation_history
        )

        # Build citations from actually retrieved chunks
        citations: List[Citation] = []
        clean_q = query.strip().lower().rstrip("!?.,")
        is_greeting = clean_q in {
            "hi", "hello", "hey", "hola", "greetings",
            "good morning", "good afternoon", "good evening",
            "how are you", "who are you", "what can you do",
            "thanks", "thank you", "bye", "goodbye"
        }
        no_info = (
            "cannot be found in the uploaded documents" in answer.lower()
            or "not contain sufficient information" in answer.lower()
        )

        if not is_greeting and not no_info:
            seen_citations = set()
            for chunk in retrieval_result.chunks:
                citation_key = (chunk.document_id, chunk.page_number)
                if citation_key not in seen_citations:
                    seen_citations.add(citation_key)
                    snippet = chunk.content[:160].strip() + ("..." if len(chunk.content) > 160 else "")
                    citations.append(
                        Citation(
                            document_id=chunk.document_id,
                            document_name=chunk.filename,
                            page_number=chunk.page_number,
                            chunk_id=chunk.chunk_id,
                            similarity_score=chunk.similarity_score,
                            snippet=snippet
                        )
                    )

        return RAGResponse(
            query=query,
            answer=answer,
            citations=citations,
            has_context=has_context and not is_greeting,
            retrieved_chunks_count=len(retrieval_result.chunks)
        )


def get_rag_pipeline() -> RAGPipeline:
    return RAGPipeline()
