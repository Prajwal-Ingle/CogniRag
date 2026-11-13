from typing import Dict, List
from pydantic import BaseModel
from app.schemas.document import DocumentResponse


class DashboardStatsResponse(BaseModel):
    total_documents: int
    processed_documents: int
    indexed_chunks: int
    total_conversations: int
    status_counts: Dict[str, int]
    recent_documents: List[DocumentResponse]
