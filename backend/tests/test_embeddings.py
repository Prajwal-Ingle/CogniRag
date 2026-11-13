import numpy as np
import pytest
from app.services.embedding_service import EmbeddingService, get_embedding_service


def test_embedding_service_singleton():
    svc1 = get_embedding_service()
    svc2 = get_embedding_service()
    assert svc1 is svc2
    assert svc1.dimension == 384


def test_embed_texts_shape_and_normalization():
    svc = get_embedding_service()
    texts = [
        "Cotton bacterial blight is a disease affecting leaves.",
        "Symptoms include angular water-soaked lesions."
    ]
    embeddings = svc.embed_texts(texts)
    assert embeddings.shape == (2, 384)
    assert embeddings.dtype == np.float32

    # Check that vectors are L2-normalized
    norms = np.linalg.norm(embeddings, axis=1)
    for norm in norms:
        assert np.isclose(norm, 1.0, atol=1e-5)


def test_embed_query_semantic_similarity():
    svc = get_embedding_service()
    
    q_emb = svc.embed_query("What causes cotton blight disease?")
    doc1_emb = svc.embed_query("Cotton bacterial blight is caused by Xanthomonas albilineans.")
    doc2_emb = svc.embed_query("Quantum computing qubits use superconducting circuits.")

    # Dot product with normalized vectors = cosine similarity
    sim_relevant = float(np.dot(q_emb, doc1_emb))
    sim_irrelevant = float(np.dot(q_emb, doc2_emb))

    assert sim_relevant > sim_irrelevant
    assert sim_relevant > 0.5


def test_embed_empty_input():
    svc = get_embedding_service()
    empty_result = svc.embed_texts([])
    assert empty_result.shape == (0, 384)

    empty_query = svc.embed_query("")
    assert empty_query.shape == (384,)
