import json
import os
import shutil
import threading
from pathlib import Path
from typing import Dict, List, Optional, Tuple
import numpy as np
from pydantic import BaseModel
from sqlalchemy import text

try:
    import faiss
except ImportError:  # pragma: no cover - slim cloud deploys omit faiss-cpu
    faiss = None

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


class _NumpyIndexWrapper:
    """Minimal in-memory fallback matching the FAISS IndexIDMap2 calls when faiss is unavailable."""

    def __init__(self, dimension: int):
        self.dimension = dimension
        self.ids: List[int] = []
        self.vectors = np.empty((0, dimension), dtype=np.float32)

    @property
    def ntotal(self) -> int:
        return len(self.ids)

    def add_with_ids(self, embeddings: np.ndarray, ids_arr: np.ndarray) -> None:
        if len(ids_arr) == 0:
            return
        self.ids.extend(int(i) for i in ids_arr)
        self.vectors = np.vstack([self.vectors, embeddings.astype(np.float32)]) if self.vectors.size else embeddings.astype(np.float32)

    def search(self, query_vector: np.ndarray, k: int) -> Tuple[np.ndarray, np.ndarray]:
        if self.ntotal == 0 or k <= 0:
            return np.empty((1, 0), dtype=np.float32), np.empty((1, 0), dtype=np.int64)
        scores = np.dot(self.vectors, query_vector[0].astype(np.float32))
        top_idx = np.argsort(scores)[::-1][:k]
        top_scores = scores[top_idx].astype(np.float32)
        top_ids = np.array([self.ids[i] for i in top_idx], dtype=np.int64)
        return np.expand_dims(top_scores, axis=0), np.expand_dims(top_ids, axis=0)

    def remove_ids(self, remove_arr: np.ndarray) -> None:
        to_remove = set(int(i) for i in remove_arr)
        keep_mask = [i for i, vid in enumerate(self.ids) if vid not in to_remove]
        self.ids = [self.ids[i] for i in keep_mask]
        self.vectors = self.vectors[keep_mask] if keep_mask else np.empty((0, self.dimension), dtype=np.float32)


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

    def _create_empty_index(self):
        if faiss is not None:
            return faiss.IndexIDMap2(faiss.IndexFlatIP(self.dimension))
        return _NumpyIndexWrapper(self.dimension)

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
        Persists index and metadata atomically with backup copies.
        """
        try:
            # 1. Save index atomically
            tmp_index = self.index_dir / "faiss.index.tmp"
            if faiss is not None:
                faiss.write_index(self.index, str(tmp_index))
            else:
                with open(tmp_index, "wb") as f:
                    np.savez(f, ids=np.array(self.index.ids, dtype=np.int64), vectors=self.index.vectors)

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

    def _read_index_file(self, path: Path):
        if faiss is not None:
            return faiss.read_index(str(path))
        wrapper = _NumpyIndexWrapper(self.dimension)
        with np.load(path) as data:
            wrapper.ids = [int(i) for i in data["ids"]]
            wrapper.vectors = data["vectors"].astype(np.float32)
        return wrapper

    def _load(self) -> None:
        """
        Loads persisted index and metadata, recovering from backup if needed.
        """
        with self.lock:
            if not self.index_file.exists() or not self.metadata_file.exists():
                logger.info("No existing vector store found. Initialized empty store.")
                return

            try:
                self.index = self._read_index_file(self.index_file)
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
                self.index = self._read_index_file(bak_index)
                with open(bak_meta, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    self._next_id = data.get("next_id", 1)
                    self.metadata = {
                        int(k): VectorMetadata(**v) for k, v in data.get("metadata", {}).items()
                    }
                logger.info("Successfully recovered vector store from backup.")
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


def _vector_to_pg_literal(vec: np.ndarray) -> str:
    return "[" + ",".join(f"{float(v):.8f}" for v in vec.tolist()) + "]"


class PgVectorStore:
    """
    PostgreSQL + pgvector persistent vector store for stateless cloud deployments
    (e.g., Neon or Supabase Postgres paired with Render/Vercel).
    """

    _instance: Optional["PgVectorStore"] = None
    _singleton_lock: threading.Lock = threading.Lock()

    def __new__(cls, *args, **kwargs):
        if not cls._instance:
            with cls._singleton_lock:
                if not cls._instance:
                    cls._instance = super(PgVectorStore, cls).__new__(cls)
                    cls._instance._initialized = False
        return cls._instance

    def __init__(self, dimension: Optional[int] = None):
        if self._initialized:
            return
        with self._singleton_lock:
            if self._initialized:
                return
            self.dimension = dimension or settings.EMBEDDING_DIMENSION
            self._ensure_schema()
            self._initialized = True

    def _ensure_schema(self) -> None:
        from app.database.connection import engine

        with engine.begin() as conn:
            conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
            conn.execute(text(f"""
                CREATE TABLE IF NOT EXISTS document_chunks (
                    id BIGSERIAL PRIMARY KEY,
                    chunk_id VARCHAR(128) NOT NULL,
                    document_id VARCHAR(36) NOT NULL,
                    filename VARCHAR(255) NOT NULL,
                    page_number INTEGER NOT NULL,
                    chunk_index INTEGER NOT NULL,
                    content TEXT NOT NULL,
                    token_count INTEGER DEFAULT 0,
                    embedding vector({self.dimension}) NOT NULL
                )
            """))
            conn.execute(text(
                "CREATE INDEX IF NOT EXISTS ix_document_chunks_doc_id ON document_chunks (document_id)"
            ))

    def add_chunks(
        self,
        chunks: List[DocumentChunk],
        embeddings: np.ndarray
    ) -> List[int]:
        if not chunks:
            return []
        if len(chunks) != embeddings.shape[0]:
            raise ValueError(f"Chunks count ({len(chunks)}) does not match embeddings rows ({embeddings.shape[0]})")

        from app.database.connection import engine

        assigned_ids: List[int] = []
        insert_sql = text("""
            INSERT INTO document_chunks
                (chunk_id, document_id, filename, page_number, chunk_index, content, token_count, embedding)
            VALUES
                (:chunk_id, :document_id, :filename, :page_number, :chunk_index, :content, :token_count, CAST(:embedding AS vector))
            RETURNING id
        """)

        with engine.begin() as conn:
            for chunk, vec in zip(chunks, embeddings):
                res = conn.execute(
                    insert_sql,
                    {
                        "chunk_id": chunk.chunk_id,
                        "document_id": chunk.document_id,
                        "filename": chunk.filename,
                        "page_number": chunk.page_number,
                        "chunk_index": chunk.chunk_index,
                        "content": chunk.content,
                        "token_count": chunk.token_count,
                        "embedding": _vector_to_pg_literal(vec),
                    }
                )
                assigned_ids.append(int(res.scalar_one()))

        logger.info(f"Persisted {len(assigned_ids)} chunks to pgvector.")
        return assigned_ids

    def search(
        self,
        query_vector: np.ndarray,
        top_k: int = 4,
        filter_document_id: Optional[str] = None
    ) -> List[Tuple[VectorMetadata, float]]:
        from app.database.connection import engine

        vec_literal = _vector_to_pg_literal(np.asarray(query_vector, dtype=np.float32).reshape(-1))
        where_clause = "WHERE document_id = :doc_id" if filter_document_id else ""
        sql = text(f"""
            SELECT
                id, chunk_id, document_id, filename, page_number, chunk_index, content, token_count,
                1 - (embedding <=> CAST(:query_vec AS vector)) AS score
            FROM document_chunks
            {where_clause}
            ORDER BY embedding <=> CAST(:query_vec AS vector)
            LIMIT :top_k
        """)
        params: Dict[str, object] = {"query_vec": vec_literal, "top_k": top_k}
        if filter_document_id:
            params["doc_id"] = filter_document_id

        with engine.connect() as conn:
            rows = conn.execute(sql, params).fetchall()

        results: List[Tuple[VectorMetadata, float]] = []
        for row in rows:
            meta = VectorMetadata(
                vector_id=int(row.id),
                chunk_id=row.chunk_id,
                document_id=row.document_id,
                filename=row.filename,
                page_number=row.page_number,
                chunk_index=row.chunk_index,
                content=row.content,
                token_count=row.token_count or 0,
            )
            results.append((meta, float(row.score)))
        return results

    def delete_document(self, document_id: str) -> int:
        from app.database.connection import engine

        with engine.begin() as conn:
            res = conn.execute(
                text("DELETE FROM document_chunks WHERE document_id = :doc_id"),
                {"doc_id": document_id}
            )
            deleted = int(res.rowcount or 0)
        logger.info(f"Removed {deleted} pgvector chunks for document {document_id}.")
        return deleted

    def count(self) -> int:
        from app.database.connection import engine

        with engine.connect() as conn:
            return int(conn.execute(text("SELECT COUNT(*) FROM document_chunks")).scalar() or 0)

    def get_document_chunk_count(self, document_id: str) -> int:
        from app.database.connection import engine

        with engine.connect() as conn:
            return int(
                conn.execute(
                    text("SELECT COUNT(*) FROM document_chunks WHERE document_id = :doc_id"),
                    {"doc_id": document_id}
                ).scalar() or 0
            )

    def _save(self) -> None:
        # Persisted on write in PostgreSQL
        return

    def clear(self) -> None:
        from app.database.connection import engine

        with engine.begin() as conn:
            conn.execute(text("TRUNCATE TABLE document_chunks RESTART IDENTITY"))
        logger.info("Cleared pgvector document_chunks table.")


def get_vector_store():
    if settings.is_postgres:
        from app.services.embedding_service import get_embedding_service
        return PgVectorStore(dimension=get_embedding_service().dimension)
    return VectorStore()
