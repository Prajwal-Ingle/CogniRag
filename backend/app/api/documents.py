import os
import shutil
import uuid
from pathlib import Path
from typing import List
from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.config import settings
from app.database.connection import get_db, SessionLocal
from app.database.repository import DocumentRepository
from app.schemas.document import DocumentListResponse, DocumentResponse, DocumentStatusResponse
from app.services.rag_pipeline import get_rag_pipeline
from app.utils.logging import logger

router = APIRouter(prefix="/api/documents", tags=["Documents"])


def process_document_background(document_id: str, file_path: str, filename: str):
    """
    Background worker function that runs the ingestion pipeline and updates the database.
    Does not block the HTTP request thread.
    """
    db = SessionLocal()
    try:
        repo = DocumentRepository(db)
        repo.update_status(document_id, status="Processing")
        logger.info(f"Starting background ingestion for {filename} (ID: {document_id})")

        pipeline = get_rag_pipeline()
        result = pipeline.ingest_document(
            file_path=file_path,
            document_id=document_id,
            filename=filename
        )

        if result.status == "Indexed":
            repo.update_status(
                document_id=document_id,
                status="Indexed",
                total_pages=result.total_pages,
                total_chunks=result.total_chunks
            )
            logger.info(f"Background ingestion succeeded for {filename}")
        else:
            repo.update_status(
                document_id=document_id,
                status="Failed",
                error_message=result.error or "Unknown extraction failure"
            )
            logger.error(f"Background ingestion failed for {filename}: {result.error}")
    except Exception as e:
        logger.error(f"Unhandled exception during background ingestion of {filename}: {e}")
        try:
            repo = DocumentRepository(db)
            repo.update_status(
                document_id=document_id,
                status="Failed",
                error_message=str(e)
            )
        except Exception:
            pass
    finally:
        if settings.DELETE_UPLOADED_FILE_AFTER_INGEST and file_path and os.path.exists(file_path):
            try:
                os.remove(file_path)
            except Exception:
                pass
        db.close()


@router.post("/upload", response_model=List[DocumentResponse], status_code=status.HTTP_202_ACCEPTED)
async def upload_documents(
    background_tasks: BackgroundTasks,
    files: List[UploadFile] = File(...),
    db: Session = Depends(get_db)
):
    """
    Accepts multiple PDF or TXT files, validates format and size,
    saves them to persistent storage, and schedules background vector indexing.
    """
    if not files:
        raise HTTPException(status_code=400, detail="No files provided for upload.")

    repo = DocumentRepository(db)
    created_documents: List[DocumentResponse] = []
    max_bytes = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024

    for file in files:
        filename = os.path.basename(file.filename or "uploaded_file")
        ext = Path(filename).suffix.lower()

        # Validate file extension
        if ext not in settings.ALLOWED_EXTENSIONS:
            raise HTTPException(
                status_code=400,
                detail=f"File '{filename}' has unsupported extension '{ext}'. Allowed: {', '.join(settings.ALLOWED_EXTENSIONS)}"
            )

        doc_id = str(uuid.uuid4())
        safe_filename = f"{doc_id}_{filename}"
        dest_path = Path(settings.UPLOADS_PATH) / safe_filename

        # Write file with size guard
        size_bytes = 0
        try:
            with open(dest_path, "wb") as f_out:
                while chunk := await file.read(1024 * 64):  # 64KB chunks
                    size_bytes += len(chunk)
                    if size_bytes > max_bytes:
                        dest_path.unlink(missing_ok=True)
                        raise HTTPException(
                            status_code=413,
                            detail=f"File '{filename}' exceeds maximum allowed size of {settings.MAX_UPLOAD_SIZE_MB}MB."
                        )
                    f_out.write(chunk)
        except HTTPException:
            raise
        except Exception as write_err:
            dest_path.unlink(missing_ok=True)
            logger.error(f"Failed to write file {filename}: {write_err}")
            raise HTTPException(status_code=500, detail=f"Failed to save file '{filename}': {str(write_err)}")

        # Create database record
        doc_record = repo.create(
            id=doc_id,
            filename=filename,
            file_path=str(dest_path),
            file_size_bytes=size_bytes,
            file_type=ext.replace(".", ""),
            status="Uploaded"
        )

        if settings.SYNC_INGESTION:
            # Serverless platforms (e.g. Vercel) terminate background tasks once response is sent
            process_document_background(
                document_id=doc_id,
                file_path=str(dest_path),
                filename=filename
            )
            refreshed = repo.get_by_id(doc_id)
            created_documents.append(DocumentResponse.model_validate(refreshed or doc_record))
        else:
            created_documents.append(DocumentResponse.model_validate(doc_record))
            background_tasks.add_task(
                process_document_background,
                document_id=doc_id,
                file_path=str(dest_path),
                filename=filename
            )

    return created_documents


@router.get("", response_model=DocumentListResponse)
def list_documents(
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db)
):
    """
    Returns list of all uploaded documents with pagination.
    """
    repo = DocumentRepository(db)
    docs = repo.list_all(skip=skip, limit=limit)
    stats = repo.get_stats()
    return DocumentListResponse(
        documents=[DocumentResponse.model_validate(d) for d in docs],
        total=stats["total_documents"]
    )


@router.get("/{document_id}", response_model=DocumentResponse)
def get_document(document_id: str, db: Session = Depends(get_db)):
    """
    Fetches details for a single document.
    """
    repo = DocumentRepository(db)
    doc = repo.get_by_id(document_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")
    return DocumentResponse.model_validate(doc)


@router.get("/{document_id}/status", response_model=DocumentStatusResponse)
def get_document_status(document_id: str, db: Session = Depends(get_db)):
    """
    Returns the real-time processing status of a document.
    """
    repo = DocumentRepository(db)
    doc = repo.get_by_id(document_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")
    return DocumentStatusResponse.model_validate(doc)


@router.delete("/{document_id}", status_code=status.HTTP_200_OK)
def delete_document(document_id: str, db: Session = Depends(get_db)):
    """
    Deletes the document from the database, deletes associated vectors and chunk metadata,
    and removes the physical file from persistent storage.
    """
    repo = DocumentRepository(db)
    doc = repo.get_by_id(document_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")

    # 1. Remove vectors from FAISS and persistent metadata
    try:
        pipeline = get_rag_pipeline()
        pipeline.delete_document(document_id)
    except Exception as e:
        logger.error(f"Error removing vectors for document {document_id}: {e}")

    # 2. Remove physical file
    if doc.file_path and os.path.exists(doc.file_path):
        try:
            os.remove(doc.file_path)
            logger.info(f"Deleted physical file {doc.file_path}")
        except Exception as e:
            logger.warning(f"Could not delete physical file {doc.file_path}: {e}")

    # 3. Delete DB record
    repo.delete(document_id)
    return {"message": f"Document '{doc.filename}' deleted successfully."}
