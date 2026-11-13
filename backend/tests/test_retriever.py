import os
import shutil
import tempfile
import pytest
from app.services.embedding_service import get_embedding_service
from app.services.vector_store import VectorStore
from app.services.text_chunker import DocumentChunk
from app.services.retriever import SemanticRetriever


@pytest.fixture
def temp_retriever():
    temp_dir = tempfile.mkdtemp()
    idx_dir = os.path.join(temp_dir, "indexes")
    meta_dir = os.path.join(temp_dir, "metadata")

    VectorStore._instance = None
    embedding_svc = get_embedding_service()
    store = VectorStore(dimension=embedding_svc.dimension, index_dir=idx_dir, metadata_dir=meta_dir)

    # Seed chunks
    chunks = [
        DocumentChunk(
            chunk_id="cotton_c0",
            document_id="doc_cotton",
            filename="cotton_disease.pdf",
            page_number=12,
            chunk_index=0,
            content="Cotton bacterial blight is caused by Xanthomonas albilineans bacteria and produces dark leaf lesions.",
            token_count=16
        ),
        DocumentChunk(
            chunk_id="cotton_c1",
            document_id="doc_cotton",
            filename="cotton_disease.pdf",
            page_number=13,
            chunk_index=1,
            content="Management of bacterial blight includes using certified disease-free seeds and crop rotation.",
            token_count=15
        ),
        DocumentChunk(
            chunk_id="astronomy_c0",
            document_id="doc_space",
            filename="astronomy.pdf",
            page_number=45,
            chunk_index=0,
            content="Supernovae are violent stellar explosions that briefly outshine an entire galaxy.",
            token_count=13
        )
    ]
    embeddings = embedding_svc.embed_texts([c.content for c in chunks])
    store.add_chunks(chunks, embeddings)

    retriever = SemanticRetriever(embedding_service=embedding_svc, vector_store=store)
    yield retriever

    VectorStore._instance = None
    shutil.rmtree(temp_dir, ignore_errors=True)


def test_retriever_query_relevance(temp_retriever):
    retriever = temp_retriever

    result = retriever.retrieve("What causes bacterial blight in cotton?", top_k=2)
    assert result.total_found > 0
    top_chunk = result.chunks[0]
    assert top_chunk.document_id == "doc_cotton"
    assert top_chunk.filename == "cotton_disease.pdf"
    assert top_chunk.page_number == 12
    assert "Xanthomonas" in top_chunk.content

    # Check formatted context contains citations info
    assert "Document: cotton_disease.pdf" in result.formatted_context
    assert "Page: 12" in result.formatted_context


def test_retriever_filter_by_document(temp_retriever):
    retriever = temp_retriever

    # Even if query is about stars, filter by cotton document
    result = retriever.retrieve("tell me about stars and space", top_k=2, filter_document_id="doc_cotton")
    for chunk in result.chunks:
        assert chunk.document_id == "doc_cotton"


def test_retriever_empty_query(temp_retriever):
    retriever = temp_retriever
    result = retriever.retrieve("   ", top_k=3)
    assert result.total_found == 0
    assert result.chunks == []
    assert result.formatted_context == ""
