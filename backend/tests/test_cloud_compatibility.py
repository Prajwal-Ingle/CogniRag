import os
import shutil
import tempfile
from types import SimpleNamespace
import numpy as np
import pymupdf

from app.config import _normalize_database_url
from app.services.document_loader import DocumentLoader
from app.services.embedding_service import EmbeddingService
from app.services.text_chunker import DocumentChunk
import app.services.vector_store as vs_mod


def test_normalize_database_url():
    assert _normalize_database_url("postgres://u:p@host:5432/db") == "postgresql+psycopg://u:p@host:5432/db"
    assert _normalize_database_url("postgresql://u:p@host:5432/db") == "postgresql+psycopg://u:p@host:5432/db"
    assert _normalize_database_url("sqlite:///./storage/rag_app.db") == "sqlite:///./storage/rag_app.db"


def test_gemini_embedding_provider_mocked(monkeypatch):
    class FakeModels:
        def embed_content(self, *, model, contents, config):
            embs = []
            for idx, _ in enumerate(contents):
                vec = [float(idx + 1), 2.0, 3.0, 4.0]
                embs.append(SimpleNamespace(values=vec))
            return SimpleNamespace(embeddings=embs)

    class FakeClient:
        def __init__(self, api_key):
            self.models = FakeModels()

    monkeypatch.setattr("app.services.embedding_service.genai.Client", FakeClient)
    monkeypatch.setenv("GEMINI_API_KEY", "test-fake-key")

    EmbeddingService._instance = None
    try:
        svc = EmbeddingService(model_name="gemini-embedding-001", provider="gemini")
        vecs = svc.embed_texts(["first doc", "second doc"])
        assert vecs.shape[0] == 2
        assert vecs.dtype == np.float32
        for row in vecs:
            assert np.isclose(np.linalg.norm(row), 1.0, atol=1e-5)

        q_vec = svc.embed_query("search query")
        assert q_vec.ndim == 1
        assert np.isclose(np.linalg.norm(q_vec), 1.0, atol=1e-5)
    finally:
        EmbeddingService._instance = None


def test_document_loader_pypdf_fallback(monkeypatch):
    temp_dir = tempfile.mkdtemp()
    try:
        pdf_path = os.path.join(temp_dir, "sample.pdf")
        doc = pymupdf.open()
        page = doc.new_page()
        page.insert_text((50, 72), "Hello cloud PDF extraction via pypdf.")
        doc.save(pdf_path)
        doc.close()

        # Force fallback to pypdf
        monkeypatch.setattr("app.services.document_loader.pymupdf", None)
        extracted = DocumentLoader.extract(pdf_path, original_filename="sample.pdf")
        assert extracted.total_pages == 1
        assert "Hello cloud PDF extraction" in extracted.pages[0].text
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


def test_vector_store_numpy_fallback(monkeypatch):
    temp_dir = tempfile.mkdtemp()
    idx_dir = os.path.join(temp_dir, "indexes")
    meta_dir = os.path.join(temp_dir, "metadata")

    monkeypatch.setattr(vs_mod, "faiss", None)
    vs_mod.VectorStore._instance = None
    try:
        store = vs_mod.VectorStore(dimension=4, index_dir=idx_dir, metadata_dir=meta_dir)
        chunks = [
            DocumentChunk(
                chunk_id="c1", document_id="d1", filename="a.txt",
                page_number=1, chunk_index=0, content="Alpha content"
            ),
            DocumentChunk(
                chunk_id="c2", document_id="d2", filename="b.txt",
                page_number=1, chunk_index=0, content="Beta content"
            ),
        ]
        embs = np.array([[1.0, 0.0, 0.0, 0.0], [0.0, 1.0, 0.0, 0.0]], dtype=np.float32)
        store.add_chunks(chunks, embs)
        assert store.count() == 2

        results = store.search(np.array([0.95, 0.05, 0.0, 0.0], dtype=np.float32), top_k=1)
        assert len(results) == 1
        assert results[0][0].document_id == "d1"

        # Reload from disk without faiss
        vs_mod.VectorStore._instance = None
        reloaded = vs_mod.VectorStore(dimension=4, index_dir=idx_dir, metadata_dir=meta_dir)
        assert reloaded.count() == 2
        assert reloaded.delete_document("d1") == 1
        assert reloaded.count() == 1
    finally:
        vs_mod.VectorStore._instance = None
        shutil.rmtree(temp_dir, ignore_errors=True)
