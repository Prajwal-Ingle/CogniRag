from typing import List, Optional
from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.database.repository import ConversationRepository
from app.schemas.chat import (
    ChatRequest,
    ChatResponse,
    CitationItem,
    ConversationDetailResponse,
    ConversationResponse,
    MessageResponse
)
from app.services.rag_pipeline import get_rag_pipeline
from app.utils.logging import logger

router = APIRouter(prefix="/api", tags=["Chat"])


@router.post("/chat", response_model=ChatResponse)
def chat_with_assistant(
    request: ChatRequest,
    x_client_id: Optional[str] = Header(None, alias="X-Client-ID"),
    db: Session = Depends(get_db)
):
    """
    Main conversational RAG endpoint:
    1. Manages conversation state.
    2. Retrieves semantically relevant document chunks.
    3. Calls Gemini API for grounded answer generation.
    4. Records messages and structured citations.
    """
    query_text = request.message.strip()
    if not query_text:
        raise HTTPException(status_code=400, detail="Message cannot be empty.")

    conv_repo = ConversationRepository(db)

    # 1. Resolve or create conversation
    conv = None
    if request.conversation_id:
        conv = conv_repo.get_by_id(request.conversation_id)

    if not conv:
        # Generate title from query (up to 40 chars)
        auto_title = query_text[:40] + ("..." if len(query_text) > 40 else "")
        effective_client_id = request.client_id or x_client_id
        conv = conv_repo.create(title=auto_title, client_id=effective_client_id)

    # 2. Fetch past conversation turns for context
    existing_messages = conv_repo.get_messages(conv.id)
    history_turns = [
        {"role": m.role, "content": m.content}
        for m in existing_messages
    ]

    # 3. Save user message to database
    user_msg = conv_repo.add_message(
        conversation_id=conv.id,
        role="user",
        content=query_text
    )

    # 4. Run RAG Pipeline
    pipeline = get_rag_pipeline()
    try:
        rag_result = pipeline.answer_question(
            query=query_text,
            conversation_history=history_turns,
            filter_document_id=request.document_id,
            top_k=request.top_k or 4
        )
    except Exception as e:
        logger.error(f"Error in RAG generation: {e}")
        from app.services.rag_pipeline import RAGResponse
        rag_result = RAGResponse(
            query=query_text,
            answer=f"⚠️ An error occurred while generating the answer: {str(e)}",
            citations=[],
            has_context=False,
            retrieved_chunks_count=0
        )

    # 5. Serialize citations
    citations_data = [c.model_dump() for c in rag_result.citations]

    # 6. Save assistant message to database
    assistant_msg = conv_repo.add_message(
        conversation_id=conv.id,
        role="assistant",
        content=rag_result.answer,
        citations=citations_data
    )

    # Convert citations back to CitationItem schemas
    citation_items = [CitationItem(**c) for c in citations_data]

    message_response = MessageResponse(
        id=assistant_msg.id,
        conversation_id=conv.id,
        role=assistant_msg.role,
        content=assistant_msg.content,
        citations=citation_items,
        created_at=assistant_msg.created_at
    )

    return ChatResponse(
        conversation_id=conv.id,
        message=message_response,
        has_context=rag_result.has_context,
        retrieved_chunks_count=rag_result.retrieved_chunks_count
    )


@router.get("/conversations", response_model=List[ConversationResponse])
def list_conversations(
    x_client_id: Optional[str] = Header(None, alias="X-Client-ID"),
    db: Session = Depends(get_db)
):
    """
    Returns all conversations ordered by recent activity, scoped to the calling client/browser.
    """
    conv_repo = ConversationRepository(db)
    convs = conv_repo.list_all(limit=50, client_id=x_client_id)

    results = []
    for c in convs:
        count = len(c.messages)
        results.append(
            ConversationResponse(
                id=c.id,
                title=c.title,
                created_at=c.created_at,
                updated_at=c.updated_at,
                message_count=count
            )
        )
    return results


@router.get("/conversations/{conversation_id}", response_model=ConversationDetailResponse)
def get_conversation(conversation_id: str, db: Session = Depends(get_db)):
    """
    Returns full message history for a single conversation.
    """
    conv_repo = ConversationRepository(db)
    conv = conv_repo.get_by_id(conversation_id)
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found.")

    messages = conv_repo.get_messages(conversation_id)
    msg_responses = []
    for m in messages:
        c_items = [CitationItem(**c) for c in m.citations] if m.citations else None
        msg_responses.append(
            MessageResponse(
                id=m.id,
                conversation_id=m.conversation_id,
                role=m.role,
                content=m.content,
                citations=c_items,
                created_at=m.created_at
            )
        )

    return ConversationDetailResponse(
        id=conv.id,
        title=conv.title,
        created_at=conv.created_at,
        updated_at=conv.updated_at,
        messages=msg_responses
    )


@router.delete("/conversations/{conversation_id}", status_code=status.HTTP_200_OK)
def delete_conversation(conversation_id: str, db: Session = Depends(get_db)):
    """
    Deletes a conversation and all its messages.
    """
    conv_repo = ConversationRepository(db)
    success = conv_repo.delete(conversation_id)
    if not success:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return {"message": "Conversation deleted successfully."}
