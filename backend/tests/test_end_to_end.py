import os
import shutil
import tempfile
import time
import pytest
from fastapi.testclient import TestClient
import pymupdf

from app.config import settings
from app.main import app
from app.database.connection import init_db
from app.database.repository import DocumentRepository
from app.services.vector_store import VectorStore
from app.services.embedding_service import get_embedding_service
from app.services.gemini_service import GeminiServiceError, GeminiService
from app.services.rag_pipeline import get_rag_pipeline


@pytest.fixture(scope="module")
def e2e_env():
    # Setup temporary persistent storage
    temp_dir = tempfile.mkdtemp()
    settings.STORAGE_PATH = temp_dir
    settings.UPLOADS_PATH = os.path.join(temp_dir, "uploads")
    settings.FAISS_INDEX_PATH = os.path.join(temp_dir, "indexes")
    settings.METADATA_PATH = os.path.join(temp_dir, "metadata")
    settings.DATABASE_URL = f"sqlite:///{os.path.join(temp_dir, 'e2e_app.db')}"

    os.makedirs(settings.UPLOADS_PATH, exist_ok=True)
    os.makedirs(settings.FAISS_INDEX_PATH, exist_ok=True)
    os.makedirs(settings.METADATA_PATH, exist_ok=True)

    VectorStore._instance = None
    VectorStore(
        dimension=get_embedding_service().dimension,
        index_dir=settings.FAISS_INDEX_PATH,
        metadata_dir=settings.METADATA_PATH
    )

    init_db()

    with TestClient(app) as client:
        yield client, temp_dir

    VectorStore._instance = None
    shutil.rmtree(temp_dir, ignore_errors=True)


def test_e2e_case_1_2_upload_valid_single_and_multiple_pdfs(e2e_env):
    """Test Cases 1 & 2: Upload valid single and multiple PDFs"""
    client, temp_dir = e2e_env

    # Build PDF 1: Cotton Disease
    pdf1 = pymupdf.open()
    p1 = pdf1.new_page()
    p1.insert_text((50, 72), "Cotton bacterial blight is caused by Xanthomonas campestris pv malvacearum.")
    pdf1_bytes = pdf1.write()
    pdf1.close()

    # Build PDF 2: Wheat Rust
    pdf2 = pymupdf.open()
    p2 = pdf2.new_page()
    p2.insert_text((50, 72), "Wheat stripe rust causes yellow pustules on leaves during cool humid weather.")
    pdf2_bytes = pdf2.write()
    pdf2.close()

    # Upload multiple PDFs
    files = [
        ("files", ("cotton_guide.pdf", pdf1_bytes, "application/pdf")),
        ("files", ("wheat_guide.pdf", pdf2_bytes, "application/pdf"))
    ]
    resp = client.post("/api/documents/upload", files=files)
    assert resp.status_code == 202
    data = resp.json()
    assert len(data) == 2
    assert data[0]["filename"] == "cotton_guide.pdf"
    assert data[1]["filename"] == "wheat_guide.pdf"


def test_e2e_case_3_upload_invalid_document(e2e_env):
    """Test Case 3: Upload an invalid / unsupported document"""
    client, _ = e2e_env
    files = [
        ("files", ("script.sh", b"#!/bin/bash\necho hello", "application/x-sh"))
    ]
    resp = client.post("/api/documents/upload", files=files)
    assert resp.status_code == 400
    assert "unsupported extension" in resp.json()["detail"].lower()


def test_e2e_case_4_5_6_extraction_embeddings_vector_storage(e2e_env):
    """Test Cases 4, 5, 6: Extract PDF text, generate embeddings, store and retrieve vectors"""
    _, temp_dir = e2e_env
    pipeline = get_rag_pipeline()

    # Create a 2-page research document
    pdf_path = os.path.join(temp_dir, "crop_research.pdf")
    doc = pymupdf.open()
    p1 = doc.new_page()
    p1.insert_text((50, 72), "Tomato early blight is produced by Alternaria solani fungus.")
    p2 = doc.new_page()
    p2.insert_text((50, 72), "Treatment involves copper-based fungicides applied bi-weekly.")
    doc.save(pdf_path)
    doc.close()

    # Ingest document
    res = pipeline.ingest_document(pdf_path, document_id="doc_crop_res", filename="crop_research.pdf")
    assert res.status == "Indexed"
    assert res.total_pages == 2
    assert res.total_chunks == 2

    # Query vector retrieval directly
    query_res = pipeline.retriever.retrieve("How to treat tomato early blight?", top_k=2)
    assert len(query_res.chunks) > 0
    top_chunk = query_res.chunks[0]
    assert top_chunk.document_id == "doc_crop_res"
    assert "fungicides" in top_chunk.content or "Alternaria" in top_chunk.content


def test_e2e_case_7_8_9_ask_questions_accuracy_citations(e2e_env):
    """Test Cases 7, 8, 9: Ask questions about uploaded documents, verify accuracy and citations"""
    pipeline = get_rag_pipeline()

    # Direct RAG question
    result = pipeline.answer_question("What fungus causes tomato early blight?")
    assert result.has_context is True
    assert len(result.citations) > 0

    citation = result.citations[0]
    assert citation.document_name == "crop_research.pdf"
    assert citation.page_number in (1, 2)
    assert citation.similarity_score > 0.4
    assert len(citation.snippet) > 10


def test_e2e_case_10_unanswerable_question(e2e_env):
    """Test Case 10: Ask questions that cannot be answered from the documents"""
    pipeline = get_rag_pipeline()

    # Query about completely unrelated topic (e.g. quantum cryptography)
    result = pipeline.answer_question("What are the cryptographic properties of RSA public keys?")
    
    # Verify no irrelevant citations are fabricated
    assert len(result.citations) == 0
    assert result.has_context is False

    # Verify system instruction explicitly instructs Gemini to declare insufficiency
    system_instruction = pipeline.gemini_service.SYSTEM_PROMPT
    assert "clearly state that the answer cannot be found in the uploaded documents" in system_instruction


def test_e2e_case_11_delete_document_and_vectors(e2e_env):
    """Test Case 11: Delete documents and associated vectors"""
    client, _ = e2e_env
    pipeline = get_rag_pipeline()

    initial_vector_count = pipeline.vector_store.count()
    assert initial_vector_count > 0

    # Delete crop_research
    pipeline.delete_document("doc_crop_res")
    assert pipeline.vector_store.count() < initial_vector_count

    # Verify unretrievable
    res = pipeline.retriever.retrieve("fungicides applied bi-weekly", filter_document_id="doc_crop_res")
    assert len(res.chunks) == 0


def test_e2e_case_12_restart_backend_and_verify_persistence(e2e_env):
    """Test Case 12: Restart backend and verify persistence"""
    _, temp_dir = e2e_env
    idx_dir = os.path.join(temp_dir, "indexes")
    meta_dir = os.path.join(temp_dir, "metadata")

    # Ingest a fresh document
    txt_path = os.path.join(temp_dir, "persistent_data.txt")
    with open(txt_path, "w", encoding="utf-8") as f:
        f.write("Important enterprise security key rotation protocol for cloud services.")

    pipeline = get_rag_pipeline()
    pipeline.ingest_document(txt_path, document_id="doc_persist_1", filename="persistent_data.txt")
    count_before = pipeline.vector_store.count()

    # Simulate server process restart: wipe singleton
    VectorStore._instance = None
    restarted_store = VectorStore(
        dimension=get_embedding_service().dimension,
        index_dir=idx_dir,
        metadata_dir=meta_dir
    )
    assert restarted_store.count() == count_before

    # Search on restarted store
    q_vec = get_embedding_service().embed_query("enterprise security key rotation")
    results = restarted_store.search(q_vec, top_k=1)
    assert len(results) == 1
    assert results[0][0].document_id == "doc_persist_1"


def test_e2e_case_13_gemini_api_resilience():
    """Test Case 13: Test Gemini API failures handling"""
    gemini_svc = GeminiService(api_key="", model_name="gemini-2.5-flash")
    # Missing API key handled gracefully
    res = gemini_svc.generate_answer("Hello", "Context")
    assert "GEMINI_API_KEY" in res


def test_e2e_case_14_full_chat_api_integration(e2e_env):
    """Test Case 14: Test complete frontend-backend API chat integration"""
    client, _ = e2e_env

    # 1. Post a chat message
    chat_req = {
        "message": "Explain how key rotation protocol works.",
        "top_k": 3
    }
    chat_resp = client.post("/api/chat", json=chat_req)
    assert chat_resp.status_code == 200
    chat_data = chat_resp.json()
    assert "conversation_id" in chat_data
    assert chat_data["message"]["role"] == "assistant"
    conv_id = chat_data["conversation_id"]

    # 2. Get conversation history
    conv_resp = client.get(f"/api/conversations/{conv_id}")
    assert conv_resp.status_code == 200
    conv_data = conv_resp.json()
    assert len(conv_data["messages"]) == 2

    # 3. Get dashboard stats
    dash_resp = client.get("/api/dashboard/stats")
    assert dash_resp.status_code == 200
    dash_data = dash_resp.json()
    assert dash_data["total_conversations"] >= 1
