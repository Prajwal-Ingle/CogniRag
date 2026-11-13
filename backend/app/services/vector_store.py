import json
import os
import shutil
import threading
from pathlib import Path
from typing import Dict, List, Optional, Tuple
import faiss
import numpy as np
from pydantic import BaseModel

from app.config import settings
from app.services.text_chunker import DocumentChunk
from app.utils.logging import logger


class VectorMetadata(BaseModel):
    vector_id: int
    chunk_id: str
    document_id: str
    filename: str
    page_number: int
    chunk_index: int
    content: str
    token_count: int = 0


class VectorStore:
    """
    FAISS-based vector storage service with persistent index and metadata separation.
    Uses Inner Product (Cosine Similarity on normalized vectors) and IndexIDMap2
    for deterministic vector ID tracking and clean vector deletions.
    """

    _instance: Optional["VectorStore"] = None
    _singleton_lock: threading.Lock = threading.Lock()

    def __new__(cls, *args, **kwargs):
        if not cls._instance:
            with cls._singleton_lock:
                if not cls._instance:
                    cls._instance = super(VectorStore, cls).__new__(cls)
                    cls._instance._initialized = False
        return cls._instance

    def __init__(
        self,
        dimension: int = 384,
        index_dir: Optional[str] = None,
        metadata_dir: Optional[str] = None
    ):
        if self._initialized:
            return

        with self._singleton_lock:
            if self._initialized:
                return

            self.dimension = dimension
            self.index_dir = Path(index_dir or settings.FAISS_INDEX_PATH)
            self.metadata_dir = Path(metadata_dir or settings.METADATA_PATH)
            self.index_file = self.index_dir / "faiss.index"
            self.metadata_file = self.metadata_dir / "chunks_metadata.json"

            self.index_dir.mkdir(parents=True, exist_ok=True)
            self.metadata_dir.mkdir(parents=True, exist_ok=True)

            self.lock = threading.Lock()
            self.metadata: Dict[int, VectorMetadata] = {}
            self._next_id = 1
            self.index = self._create_empty_index()

            # Attempt loading existing index and metadata
            self._load()
            self._initialized = True

    def _create_empty_index(self) -> faiss.IndexIDMap2:
        return faiss.IndexIDMap2(faiss.IndexFlatIP(self.dimension))

    def add_chunks(
        self,
        chunks: List[DocumentChunk],
        embeddings: np.ndarray
    ) -> List[int]:
        """
        Adds chunks and corresponding embeddings to FAISS and persistent metadata.
        """
        if not chunks or len(chunks) == 0:
            return []

        if len(chunks) != embeddings.shape[0]:
            raise ValueError(f"Chunks count ({len(chunks)}) does not match embeddings rows ({embeddings.shape[0]})")

        with self.lock:
            # Ensure float32 and 2D
            if embeddings.dtype != np.float32:
                embeddings = embeddings.astype(np.float32)

            # Assign sequential IDs
            assigned_ids = []
            for chunk in chunks:
                assigned_ids.append(self._next_id)
                self.metadata[self._next_id] = VectorMetadata(
                    vector_id=self._next_id,
                    chunk_id=chunk.chunk_id,
                    document_id=chunk.document_id,
                    filename=chunk.filename,
                    page_number=chunk.page_number,
                    chunk_index=chunk.chunk_index,
                    content=chunk.content,
                    token_count=chunk.token_count
                )
                self._next_id += 1

            ids_arr = np.array(assigned_ids, dtype=np.int64)
            self.index.add_with_ids(embeddings, ids_arr)
            logger.info(f"Added {len(assigned_ids)} vectors to FAISS index. Total vectors: {self.index.ntotal}")

            self._save()
            return assigned_ids

    def search(
        self,
        query_vector: np.ndarray,
        top_k: int = 4
    ) -> List[Tuple[VectorMetadata, float]]:
        """
        Searches FAISS for top_k most similar vectors.
        Returns list of (VectorMetadata, similarity_score).
        """
        with self.lock:
            if self.index.ntotal == 0:
                return []

            if query_vector.ndim == 1:
                query_vector = np.expand_dims(query_vector, axis=0)
            if query_vector.dtype != np.float32:
                query_vector = query_vector.astype(np.float32)

            k = min(top_k, self.index.ntotal)
            distances, indices = self.index.search(query_vector, k)

            results: List[Tuple[VectorMetadata, float]] = []
            for score, vector_id in zip(distances[0], indices[0]):
                if vector_id == -1:
                    continue
                meta = self.metadata.get(int(vector_id))
                if meta:
                    results.append((meta, float(score)))

            return results

    def delete_document(self, document_id: str) -> int:
        """
        Removes all vectors and metadata associated with a document_id.
        Returns the number of chunks removed.
        """
        with self.lock:
            ids_to_remove = [
                vid for vid, meta in self.metadata.items()
                if meta.document_id == document_id
            ]

            if not ids_to_remove:
                logger.info(f"No vectors found for document {document_id} to delete.")
                return 0

            # Remove from FAISS index
            remove_arr = np.array(ids_to_remove, dtype=np.int64)
            self.index.remove_ids(remove_arr)

            # Remove from metadata dictionary
            for vid in ids_to_remove:
                self.metadata.pop(vid, None)

            logger.info(f"Removed {len(ids_to_remove)} vectors for document {document_id}. Remaining: {self.index.ntotal}")
            self._save()
            return len(ids_to_remove)

    def count(self) -> int:
        with self.lock:
            return self.index.ntotal

    def get_document_chunk_count(self, document_id: str) -> int:
        with self.lock:
            return sum(1 for meta in self.metadata.values() if meta.document_id == document_id)

    def _save(self) -> None:
        """
        Persists FAISS index and metadata atomically with backup copies.
        """
        try:
            # 1. Save FAISS index atomically
            tmp_index = self.index_dir / "faiss.index.tmp"
            faiss.write_index(self.index, str(tmp_index))

            if self.index_file.exists():
                shutil.copy2(self.index_file, self.index_dir / "faiss.index.bak")
            shutil.move(str(tmp_index), str(self.index_file))

            # 2. Save metadata JSON atomically
            tmp_meta = self.metadata_dir / "chunks_metadata.json.tmp"
            data = {
                "next_id": self._next_id,
                "metadata": {str(k): v.model_dump() for k, v in self.metadata.items()}
            }
            with open(tmp_meta, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)

            if self.metadata_file.exists():
                shutil.copy2(self.metadata_file, self.metadata_dir / "chunks_metadata.json.bak")
            shutil.move(str(tmp_meta), str(self.metadata_file))

            logger.info("Vector store and metadata persisted successfully.")
        except Exception as e:
            logger.error(f"Failed to persist vector store: {e}")
            raise

    def _load(self) -> None:
        """
        Loads persisted FAISS index and metadata, recovering from backup if needed.
        """
        with self.lock:
            if not self.index_file.exists() or not self.metadata_file.exists():
                logger.info("No existing vector store found. Initialized empty store.")
                return

            try:
                self.index = faiss.read_index(str(self.index_file))
                with open(self.metadata_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    self._next_id = data.get("next_id", 1)
                    raw_meta = data.get("metadata", {})
                    self.metadata = {
                        int(k): VectorMetadata(**v) for k, v in raw_meta.items()
                    }
                logger.info(f"Loaded vector store with {self.index.ntotal} vectors.")
            except Exception as e:
                logger.warning(f"Error loading primary index or metadata: {e}. Attempting recovery from backup.")
                self._recover_from_backup()

    def _recover_from_backup(self) -> None:
        bak_index = self.index_dir / "faiss.index.bak"
        bak_meta = self.metadata_dir / "chunks_metadata.json.bak"

        if bak_index.exists() and bak_meta.exists():
            try:
                self.index = faiss.read_index(str(bak_index))
                with open(bak_meta, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    self._next_id = data.get("next_id", 1)
                    self.metadata = {
                        int(k): VectorMetadata(**v) for k, v in data.get("metadata", {}).items()
                    }
                logger.info("Successfully recovered vector store from backup.")
                # Restore to main paths
                shutil.copy2(bak_index, self.index_file)
                shutil.copy2(bak_meta, self.metadata_file)
                return
            except Exception as rec_err:
                logger.error(f"Failed to recover from backup: {rec_err}")

        # Fallback to fresh store if backup also corrupted
        self.index = self._create_empty_index()
        self.metadata = {}
        self._next_id = 1
        logger.warning("Initialized brand new empty vector store due to corruption.")

    def clear(self) -> None:
        with self.lock:
            self.index = self._create_empty_index()
            self.metadata = {}
            self._next_id = 1
            if self.index_file.exists():
                self.index_file.unlink()
            if self.metadata_file.exists():
                self.metadata_file.unlink()
            logger.info("Vector store cleared.")


def get_vector_store() -> VectorStore:
    return VectorStore()
