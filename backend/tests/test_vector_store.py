import os
import shutil
import tempfile
import numpy as np
import pytest
from app.services.text_chunker import DocumentChunk
from app.services.vector_store import VectorStore


@pytest.fixture
def temp_vector_store():
    temp_dir = tempfile.mkdtemp()
    idx_dir = os.path.join(temp_dir, "indexes")
    meta_dir = os.path.join(temp_dir, "metadata")

    # Reset singleton state for tests
    VectorStore._instance = None
    store = VectorStore(dimension=4, index_dir=idx_dir, metadata_dir=meta_dir)
    yield store, idx_dir, meta_dir

    # Cleanup
    VectorStore._instance = None
    shutil.rmtree(temp_dir, ignore_errors=True)


def test_add_and_search_vector_store(temp_vector_store):
    store, _, _ = temp_vector_store

    chunks = [
        DocumentChunk(
            chunk_id="doc1_p1_c0",
            document_id="doc1",
            filename="cotton.pdf",
            page_number=1,
            chunk_index=0,
            content="Cotton blight symptoms include leaf lesions.",
            token_count=10
        ),
        DocumentChunk(
            chunk_id="doc2_p1_c0",
            document_id="doc2",
            filename="wheat.pdf",
            page_number=1,
            chunk_index=0,
            content="Wheat rust affects leaves and grain yield.",
            token_count=10
        )
    ]

    # Two normalized 4D vectors
    embeddings = np.array([
        [1.0, 0.0, 0.0, 0.0],
        [0.0, 1.0, 0.0, 0.0]
    ], dtype=np.float32)

    assigned_ids = store.add_chunks(chunks, embeddings)
    assert len(assigned_ids) == 2
    assert store.count() == 2

    # Query close to doc1
    q_vec = np.array([0.9, 0.1, 0.0, 0.0], dtype=np.float32)
    q_vec = q_vec / np.linalg.norm(q_vec)

    results = store.search(q_vec, top_k=2)
    assert len(results) == 2
    top_meta, top_score = results[0]
    assert top_meta.document_id == "doc1"
    assert top_meta.filename == "cotton.pdf"
    assert top_meta.page_number == 1
    assert "leaf lesions" in top_meta.content
    assert top_score > 0.8


def test_delete_document_vectors(temp_vector_store):
    store, _, _ = temp_vector_store

    chunks = [
        DocumentChunk(
            chunk_id="docA_c0", document_id="docA", filename="a.pdf", page_number=1, chunk_index=0, content="Doc A chunk 0"
        ),
        DocumentChunk(
            chunk_id="docA_c1", document_id="docA", filename="a.pdf", page_number=2, chunk_index=1, content="Doc A chunk 1"
        ),
        DocumentChunk(
            chunk_id="docB_c0", document_id="docB", filename="b.pdf", page_number=1, chunk_index=0, content="Doc B chunk 0"
        )
    ]
    embeddings = np.array([
        [1.0, 0.0, 0.0, 0.0],
        [0.8, 0.2, 0.0, 0.0],
        [0.0, 1.0, 0.0, 0.0]
    ], dtype=np.float32)

    store.add_chunks(chunks, embeddings)
    assert store.count() == 3

    # Delete docA
    deleted_count = store.delete_document("docA")
    assert deleted_count == 2
    assert store.count() == 1

    # Search should now only return docB
    q_vec = np.array([1.0, 0.0, 0.0, 0.0], dtype=np.float32)
    results = store.search(q_vec, top_k=5)
    assert len(results) == 1
    assert results[0][0].document_id == "docB"


def test_persistence_and_reload(temp_vector_store):
    store, idx_dir, meta_dir = temp_vector_store

    chunks = [
        DocumentChunk(
            chunk_id="docP_c0", document_id="docP", filename="p.pdf", page_number=1, chunk_index=0, content="Persisted chunk"
        )
    ]
    embeddings = np.array([[0.5, 0.5, 0.5, 0.5]], dtype=np.float32)
    store.add_chunks(chunks, embeddings)

    # Reset singleton to simulate fresh server startup
    VectorStore._instance = None
    reloaded_store = VectorStore(dimension=4, index_dir=idx_dir, metadata_dir=meta_dir)

    assert reloaded_store.count() == 1
    q_vec = np.array([0.5, 0.5, 0.5, 0.5], dtype=np.float32)
    results = reloaded_store.search(q_vec, top_k=1)
    assert len(results) == 1
    assert results[0][0].document_id == "docP"
    assert results[0][0].content == "Persisted chunk"
