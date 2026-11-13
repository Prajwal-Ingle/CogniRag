from datetime import datetime
from typing import Any, List, Optional
from pydantic import BaseModel, ConfigDict


class CitationItem(BaseModel):
    document_id: str
    document_name: str
    page_number: int
    chunk_id: str
    similarity_score: float
    snippet: str


class ChatRequest(BaseModel):
    message: str
    conversation_id: Optional[str] = None
    document_id: Optional[str] = None  # Optional filter by document
    top_k: Optional[int] = 4
    client_id: Optional[str] = None


class MessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    conversation_id: str
    role: str
    content: str
    citations: Optional[List[CitationItem]] = None
    created_at: datetime


class ChatResponse(BaseModel):
    conversation_id: str
    message: MessageResponse
    has_context: bool
    retrieved_chunks_count: int


class ConversationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    created_at: datetime
    updated_at: datetime
    message_count: Optional[int] = 0


class ConversationDetailResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    created_at: datetime
    updated_at: datetime
    messages: List[MessageResponse]
