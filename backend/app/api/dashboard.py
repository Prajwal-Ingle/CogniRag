from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.database.repository import DocumentRepository, ConversationRepository
from app.schemas.dashboard import DashboardStatsResponse
from app.schemas.document import DocumentResponse
from app.services.vector_store import get_vector_store

router = APIRouter(prefix="/api/dashboard", tags=["Dashboard"])


@router.get("/stats", response_model=DashboardStatsResponse)
def get_dashboard_stats(db: Session = Depends(get_db)):
    """
    Returns aggregated metrics and recent activity for the overview dashboard.
    """
    doc_repo = DocumentRepository(db)
    conv_repo = ConversationRepository(db)
    vector_store = get_vector_store()

    doc_stats = doc_repo.get_stats()
    conv_count = conv_repo.count_conversations()
    recent_docs = doc_repo.list_all(skip=0, limit=5)

    # Use max of DB total chunks and live FAISS index count for consistency
    indexed_chunks = max(doc_stats["indexed_chunks"], vector_store.count())

    return DashboardStatsResponse(
        total_documents=doc_stats["total_documents"],
        processed_documents=doc_stats["processed_documents"],
        indexed_chunks=indexed_chunks,
        total_conversations=conv_count,
        status_counts=doc_stats["status_counts"],
        recent_documents=[DocumentResponse.model_validate(d) for d in recent_docs]
    )
