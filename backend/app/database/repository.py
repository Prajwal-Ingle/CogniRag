from datetime import datetime, timezone
from typing import Dict, List, Optional
from sqlalchemy.orm import Session
from sqlalchemy import desc, func

from app.database.models import DocumentModel, ConversationModel, MessageModel
from app.utils.logging import logger


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class DocumentRepository:
    def __init__(self, db: Session):
        self.db = db

    def create(
        self,
        id: str,
        filename: str,
        file_path: str,
        file_size_bytes: int,
        file_type: str,
        status: str = "Uploaded"
    ) -> DocumentModel:
        doc = DocumentModel(
            id=id,
            filename=filename,
            file_path=file_path,
            file_size_bytes=file_size_bytes,
            file_type=file_type,
            status=status
        )
        self.db.add(doc)
        self.db.commit()
        self.db.refresh(doc)
        return doc

    def get_by_id(self, document_id: str) -> Optional[DocumentModel]:
        return self.db.query(DocumentModel).filter(DocumentModel.id == document_id).first()

    def get_by_filename(self, filename: str) -> Optional[DocumentModel]:
        return self.db.query(DocumentModel).filter(DocumentModel.filename == filename).first()

    def list_all(self, skip: int = 0, limit: int = 100) -> List[DocumentModel]:
        return (
            self.db.query(DocumentModel)
            .order_by(desc(DocumentModel.created_at))
            .offset(skip)
            .limit(limit)
            .all()
        )

    def update_status(
        self,
        document_id: str,
        status: str,
        total_pages: Optional[int] = None,
        total_chunks: Optional[int] = None,
        error_message: Optional[str] = None
    ) -> Optional[DocumentModel]:
        doc = self.get_by_id(document_id)
        if not doc:
            return None

        doc.status = status
        if total_pages is not None:
            doc.total_pages = total_pages
        if total_chunks is not None:
            doc.total_chunks = total_chunks
        if error_message is not None:
            doc.error_message = error_message
        doc.updated_at = utcnow()

        self.db.commit()
        self.db.refresh(doc)
        return doc

    def delete(self, document_id: str) -> bool:
        doc = self.get_by_id(document_id)
        if not doc:
            return False

        self.db.delete(doc)
        self.db.commit()
        return True

    def get_stats(self) -> Dict:
        total = self.db.query(func.count(DocumentModel.id)).scalar() or 0
        indexed = self.db.query(func.count(DocumentModel.id)).filter(DocumentModel.status == "Indexed").scalar() or 0
        total_chunks = self.db.query(func.sum(DocumentModel.total_chunks)).scalar() or 0

        # Status breakdown
        counts_by_status = {}
        for status, count in self.db.query(DocumentModel.status, func.count(DocumentModel.id)).group_by(DocumentModel.status).all():
            counts_by_status[status] = count

        return {
            "total_documents": total,
            "processed_documents": indexed,
            "indexed_chunks": int(total_chunks),
            "status_counts": counts_by_status
        }


class ConversationRepository:
    def __init__(self, db: Session):
        self.db = db

    def create(self, id: Optional[str] = None, title: Optional[str] = None, client_id: Optional[str] = None) -> ConversationModel:
        conv = ConversationModel(
            title=title or "New Research Chat",
            client_id=client_id
        )
        if id:
            conv.id = id
        self.db.add(conv)
        self.db.commit()
        self.db.refresh(conv)
        return conv

    def get_by_id(self, conversation_id: str) -> Optional[ConversationModel]:
        return self.db.query(ConversationModel).filter(ConversationModel.id == conversation_id).first()

    def list_all(self, limit: int = 50, client_id: Optional[str] = None) -> List[ConversationModel]:
        query = self.db.query(ConversationModel)
        if client_id:
            query = query.filter(ConversationModel.client_id == client_id)
        return (
            query
            .order_by(desc(ConversationModel.updated_at))
            .limit(limit)
            .all()
        )

    def update_title(self, conversation_id: str, title: str) -> Optional[ConversationModel]:
        conv = self.get_by_id(conversation_id)
        if not conv:
            return None
        conv.title = title
        conv.updated_at = utcnow()
        self.db.commit()
        self.db.refresh(conv)
        return conv

    def delete(self, conversation_id: str) -> bool:
        conv = self.get_by_id(conversation_id)
        if not conv:
            return False
        self.db.delete(conv)
        self.db.commit()
        return True

    def add_message(
        self,
        conversation_id: str,
        role: str,
        content: str,
        citations: Optional[List[Dict]] = None
    ) -> MessageModel:
        msg = MessageModel(
            conversation_id=conversation_id,
            role=role,
            content=content,
            citations=citations
        )
        self.db.add(msg)

        # Update parent conversation updated_at
        conv = self.get_by_id(conversation_id)
        if conv:
            conv.updated_at = utcnow()

        self.db.commit()
        self.db.refresh(msg)
        return msg

    def get_messages(self, conversation_id: str) -> List[MessageModel]:
        return (
            self.db.query(MessageModel)
            .filter(MessageModel.conversation_id == conversation_id)
            .order_by(MessageModel.created_at.asc())
            .all()
        )

    def count_conversations(self) -> int:
        return self.db.query(func.count(ConversationModel.id)).scalar() or 0
