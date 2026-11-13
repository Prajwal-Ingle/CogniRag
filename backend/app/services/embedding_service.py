import threading
from typing import List, Optional
import numpy as np
from sentence_transformers import SentenceTransformer

from app.config import settings
from app.utils.logging import logger


class EmbeddingService:
    """
    Singleton service for generating normalized sentence embeddings
    using SentenceTransformers (default: all-MiniLM-L6-v2).
    Ensures model is loaded only once across the application lifecycle.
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

    def __init__(self, model_name: Optional[str] = None):
        if self._initialized:
            return

        with self._lock:
            if self._initialized:
                return
            self.model_name = model_name or settings.EMBEDDING_MODEL_NAME
            logger.info(f"Loading embedding model: {self.model_name}")
            self.model = SentenceTransformer(self.model_name)
            if hasattr(self.model, "get_embedding_dimension"):
                self.dimension = self.model.get_embedding_dimension()
            else:
                self.dimension = self.model.get_sentence_embedding_dimension()
            logger.info(f"Embedding model loaded. Dimension: {self.dimension}")
            self._initialized = True

    def embed_texts(self, texts: List[str], batch_size: int = 32) -> np.ndarray:
        """
        Embed a list of text strings into L2-normalized float32 vectors.
        """
        if not texts:
            return np.empty((0, self.dimension), dtype=np.float32)

        embeddings = self.model.encode(
            texts,
            batch_size=batch_size,
            show_progress_bar=False,
            normalize_embeddings=True,  # L2 normalization for cosine similarity
            convert_to_numpy=True
        )

        return embeddings.astype(np.float32)

    def embed_query(self, query: str) -> np.ndarray:
        """
        Embed a single query string into an L2-normalized float32 vector of shape (dimension,).
        """
        if not query or not query.strip():
            # Return zeros if query is empty
            return np.zeros(self.dimension, dtype=np.float32)

        embedding = self.model.encode(
            query.strip(),
            normalize_embeddings=True,
            convert_to_numpy=True
        )

        return embedding.astype(np.float32)


# Helper function to get the singleton embedding service
def get_embedding_service() -> EmbeddingService:
    return EmbeddingService()
