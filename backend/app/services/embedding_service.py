import importlib.util
import os
import threading
from typing import List, Optional
import numpy as np
from google import genai
from google.genai import types

from app.config import settings
from app.utils.logging import logger


def _l2_normalize(vectors: np.ndarray) -> np.ndarray:
    """L2-normalize a 1D or 2D float32 numpy array safely."""
    if vectors.size == 0:
        return vectors.astype(np.float32)
    arr = vectors.astype(np.float32)
    if arr.ndim == 1:
        norm = float(np.linalg.norm(arr))
        return (arr / norm) if norm > 0 else arr
    norms = np.linalg.norm(arr, axis=1, keepdims=True)
    norms = np.where(norms > 0, norms, 1.0)
    return (arr / norms).astype(np.float32)


class EmbeddingService:
    """
    Singleton service for generating L2-normalized text embeddings.
    Supports:
    - "local": SentenceTransformers (default all-MiniLM-L6-v2, 384-dim) for local/offline use.
    - "gemini": Google Gemini Embedding API (default gemini-embedding-001) for zero-footprint cloud deployment.
    """

    _instance: Optional["EmbeddingService"] = None
    _lock: threading.Lock = threading.Lock()

    def __new__(cls, *args, **kwargs):
        if not cls._instance:
            with cls._lock:
                if not cls._instance:
                    cls._instance = super(EmbeddingService, cls).__new__(cls)
                    cls._instance._initialized = False
        return cls._instance

    def __init__(self, model_name: Optional[str] = None, provider: Optional[str] = None):
        if self._initialized:
            return

        with self._lock:
            if self._initialized:
                return

            requested_provider = (provider or settings.EMBEDDING_PROVIDER or "auto").lower()
            if requested_provider == "auto":
                has_local = importlib.util.find_spec("sentence_transformers") is not None
                if settings.is_postgres or not has_local:
                    self.provider = "gemini"
                else:
                    self.provider = "local"
            else:
                self.provider = requested_provider

            self.model = None
            self._genai_client: Optional[genai.Client] = None

            if self.provider == "local":
                from sentence_transformers import SentenceTransformer

                self.model_name = model_name or settings.EMBEDDING_MODEL_NAME
                logger.info(f"Loading local embedding model: {self.model_name}")
                self.model = SentenceTransformer(self.model_name)
                if hasattr(self.model, "get_embedding_dimension"):
                    self.dimension = self.model.get_embedding_dimension()
                else:
                    self.dimension = self.model.get_sentence_embedding_dimension()
                logger.info(f"Local embedding model loaded. Dimension: {self.dimension}")
            elif self.provider == "gemini":
                self.model_name = model_name or settings.GEMINI_EMBEDDING_MODEL
                self.dimension = settings.EMBEDDING_DIMENSION
                api_key = settings.GEMINI_API_KEY or os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or ""
                if api_key:
                    self._genai_client = genai.Client(api_key=api_key)
                logger.info(
                    f"Initialized Gemini embedding service ({self.model_name}, dim={self.dimension}, "
                    f"configured={bool(api_key)})"
                )
            else:
                raise ValueError(f"Unsupported embedding provider: {self.provider}")

            self._initialized = True

    def _get_genai_client(self) -> genai.Client:
        if self._genai_client is not None:
            return self._genai_client
        api_key = settings.GEMINI_API_KEY or os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or ""
        if not api_key or api_key == "your_gemini_api_key_here":
            raise RuntimeError("GEMINI_API_KEY is required for Gemini embeddings.")
        self._genai_client = genai.Client(api_key=api_key)
        return self._genai_client

    def _embed_with_gemini(self, texts: List[str], task_type: str, batch_size: int = 100) -> np.ndarray:
        client = self._get_genai_client()
        all_vectors: List[List[float]] = []

        for start in range(0, len(texts), batch_size):
            batch = [t if t.strip() else " " for t in texts[start:start + batch_size]]
            response = client.models.embed_content(
                model=self.model_name,
                contents=batch,
                config=types.EmbedContentConfig(
                    task_type=task_type,
                    output_dimensionality=self.dimension
                )
            )
            for emb in response.embeddings:
                all_vectors.append(list(emb.values))

        arr = np.array(all_vectors, dtype=np.float32)
        return _l2_normalize(arr)

    def embed_texts(self, texts: List[str], batch_size: int = 32) -> np.ndarray:
        """
        Embed a list of text strings into L2-normalized float32 vectors.
        """
        if not texts:
            return np.empty((0, self.dimension), dtype=np.float32)

        if self.provider == "local":
            embeddings = self.model.encode(
                texts,
                batch_size=batch_size,
                show_progress_bar=False,
                normalize_embeddings=True,
                convert_to_numpy=True
            )
            return embeddings.astype(np.float32)

        return self._embed_with_gemini(texts, task_type="RETRIEVAL_DOCUMENT", batch_size=min(batch_size, 100))

    def embed_query(self, query: str) -> np.ndarray:
        """
        Embed a single query string into an L2-normalized float32 vector of shape (dimension,).
        """
        if not query or not query.strip():
            return np.zeros(self.dimension, dtype=np.float32)

        if self.provider == "local":
            embedding = self.model.encode(
                query.strip(),
                normalize_embeddings=True,
                convert_to_numpy=True
            )
            return embedding.astype(np.float32)

        vectors = self._embed_with_gemini([query.strip()], task_type="RETRIEVAL_QUERY", batch_size=1)
        return vectors[0]


# Helper function to get the singleton embedding service
def get_embedding_service() -> EmbeddingService:
    return EmbeddingService()
