import os
import shutil
import tempfile
import pytest
import pymupdf

from app.services.embedding_service import get_embedding_service
from app.services.vector_store import VectorStore
from app.services.retriever import SemanticRetriever
from app.services.gemini_service import GeminiService
from app.services.rag_pipeline import RAGPipeline


class MockGeminiService(GeminiService):
    def __init__(self):
        super().__init__(api_key="mock-key", model_name="mock-model")

    def generate_answer(self, query: str, context: str, conversation_history=None) -> str:
        if not context.strip():
            return "The provided documents do not contain sufficient information to answer this question."
        return (
            f"Cotton bacterial blight is associated with bacterial infection and causes leaf lesions.\n\n"
            f"Sources:\n- cotton_research.pdf — Page 1"
        )


@pytest.fixture
def temp_rag_pipeline():
    temp_dir = tempfile.mkdtemp()
    idx_dir = os.path.join(temp_dir, "indexes")
    meta_dir = os.path.join(temp_dir, "metadata")

    VectorStore._instance = None
    embedding_svc = get_embedding_service()
    store = VectorStore(dimension=embedding_svc.dimension, index_dir=idx_dir, metadata_dir=meta_dir)
    retriever = SemanticRetriever(embedding_service=embedding_svc, vector_store=store)
    mock_gemini = MockGeminiService()

    pipeline = RAGPipeline(
        retriever=retriever,
        gemini_service=mock_gemini,
        embedding_service=embedding_svc,
        vector_store=store
    )

    yield pipeline, temp_dir

    VectorStore._instance = None
    shutil.rmtree(temp_dir, ignore_errors=True)


def test_ingest_pdf_and_query_citations(temp_rag_pipeline):
    pipeline, temp_dir = temp_rag_pipeline

    # 1. Create a 2-page PDF
    pdf_path = os.path.join(temp_dir, "cotton_research.pdf")
    doc = pymupdf.open()
    p1 = doc.new_page()
    p1.insert_text((50, 72), "Cotton bacterial blight is caused by Xanthomonas and creates water-soaked lesions.")
    p2 = doc.new_page()
    p2.insert_text((50, 72), "Crop rotation and resistant cultivars reduce bacterial blight incidence.")
    doc.save(pdf_path)
    doc.close()

    # 2. Ingest document
    res = pipeline.ingest_document(pdf_path, document_id="doc_cotton_1", filename="cotton_research.pdf")
    assert res.status == "Indexed"
    assert res.total_pages == 2
    assert res.total_chunks >= 2

    # 3. Query
    rag_res = pipeline.answer_question("What causes cotton bacterial blight?")
    assert rag_res.has_context is True
    assert "leaf lesions" in rag_res.answer
    assert len(rag_res.citations) > 0

    top_citation = rag_res.citations[0]
    assert top_citation.document_name == "cotton_research.pdf"
    assert top_citation.page_number in (1, 2)
    assert top_citation.document_id == "doc_cotton_1"
    assert "Cotton bacterial blight" in top_citation.snippet or "lesions" in top_citation.snippet


def test_delete_document_cleans_vectors(temp_rag_pipeline):
    pipeline, temp_dir = temp_rag_pipeline

    # Create and ingest txt file
    txt_path = os.path.join(temp_dir, "notes.txt")
    with open(txt_path, "w", encoding="utf-8") as f:
        f.write("Important financial results for Q3 show 25% revenue growth.")

    res = pipeline.ingest_document(txt_path, document_id="doc_fin_1", filename="notes.txt")
    assert res.status == "Indexed"
    assert pipeline.vector_store.count() >= 1

    # Query before deletion
    ans1 = pipeline.answer_question("revenue growth")
    assert ans1.has_context is True

    # Delete
    deleted_count = pipeline.delete_document("doc_fin_1")
    assert deleted_count >= 1
    assert pipeline.vector_store.count() == 0

    # Query after deletion - no context
    ans2 = pipeline.answer_question("revenue growth")
    assert ans2.has_context is False
    assert len(ans2.citations) == 0
