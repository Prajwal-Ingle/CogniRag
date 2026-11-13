import io
import os
import shutil
import tempfile
import pytest
from fastapi.testclient import TestClient
import pymupdf

from app.config import settings
from app.main import app
from app.database.connection import init_db
from app.services.vector_store import VectorStore
from app.services.embedding_service import get_embedding_service


@pytest.fixture(scope="module")
def client():
    # Use temporary sqlite database and storage for API testing
    temp_dir = tempfile.mkdtemp()
    settings.STORAGE_PATH = temp_dir
    settings.UPLOADS_PATH = os.path.join(temp_dir, "uploads")
    settings.FAISS_INDEX_PATH = os.path.join(temp_dir, "indexes")
    settings.METADATA_PATH = os.path.join(temp_dir, "metadata")
    settings.DATABASE_URL = f"sqlite:///{os.path.join(temp_dir, 'test_app.db')}"

    os.makedirs(settings.UPLOADS_PATH, exist_ok=True)
    os.makedirs(settings.FAISS_INDEX_PATH, exist_ok=True)
    os.makedirs(settings.METADATA_PATH, exist_ok=True)

    # Re-init vector store singleton
    VectorStore._instance = None
    VectorStore(
        dimension=get_embedding_service().dimension,
        index_dir=settings.FAISS_INDEX_PATH,
        metadata_dir=settings.METADATA_PATH
    )

    init_db()

    with TestClient(app) as test_client:
        yield test_client

    VectorStore._instance = None
    shutil.rmtree(temp_dir, ignore_errors=True)


def test_health_check(client):
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert "embedding_model" in data
    assert "indexed_vectors_count" in data


def test_dashboard_stats_empty(client):
    response = client.get("/api/dashboard/stats")
    assert response.status_code == 200
    data = response.json()
    assert "total_documents" in data
    assert "processed_documents" in data
    assert "indexed_chunks" in data
    assert "total_conversations" in data


def test_upload_and_process_pdf_and_txt(client):
    # 1. Create in-memory PDF
    pdf_doc = pymupdf.open()
    p1 = pdf_doc.new_page()
    p1.insert_text((50, 72), "Cotton bacterial blight research notes. Angular leaf spots appear first.")
    pdf_bytes = pdf_doc.write()
    pdf_doc.close()

    # 2. Upload both PDF and TXT
    files = [
        ("files", ("cotton_notes.pdf", pdf_bytes, "application/pdf")),
        ("files", ("farm_guide.txt", b"Crop rotation is vital for controlling cotton diseases.", "text/plain"))
    ]

    upload_res = client.post("/api/documents/upload", files=files)
    assert upload_res.status_code == 202
    created_docs = upload_res.json()
    assert len(created_docs) == 2
    doc1_id = created_docs[0]["id"]

    # 3. List documents
    list_res = client.get("/api/documents")
    assert list_res.status_code == 200
    docs = list_res.json()["documents"]
    assert len(docs) >= 2

    # 4. Check document status
    status_res = client.get(f"/api/documents/{doc1_id}/status")
    assert status_res.status_code == 200
    assert status_res.json()["id"] == doc1_id


def test_upload_unsupported_file(client):
    files = [
        ("files", ("malicious.exe", b"fake binary content", "application/octet-stream"))
    ]
    response = client.post("/api/documents/upload", files=files)
    assert response.status_code == 400
    assert "unsupported extension" in response.json()["detail"].lower()


def test_chat_and_conversations_flow(client):
    # Send a question
    chat_payload = {
        "message": "What is vital for controlling cotton diseases?",
        "top_k": 3
    }
    chat_res = client.post("/api/chat", json=chat_payload)
    assert chat_res.status_code == 200
    data = chat_res.json()
    assert "conversation_id" in data
    assert "message" in data
    assert data["message"]["role"] == "assistant"
    conv_id = data["conversation_id"]

    # List conversations
    convs_res = client.get("/api/conversations")
    assert convs_res.status_code == 200
    convs = convs_res.json()
    assert any(c["id"] == conv_id for c in convs)

    # Get conversation details
    detail_res = client.get(f"/api/conversations/{conv_id}")
    assert detail_res.status_code == 200
    detail = detail_res.json()
    assert len(detail["messages"]) >= 2  # user and assistant

    # Delete conversation
    del_res = client.delete(f"/api/conversations/{conv_id}")
    assert del_res.status_code == 200
