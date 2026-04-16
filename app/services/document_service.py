"""
Document service handles:
- File upload, validation, and storage
- Metadata persistence
- Background indexing trigger
- CRUD with pagination and filtered search
"""
import os
import uuid
import asyncio
import aiofiles
from pathlib import Path
from datetime import datetime, timezone
from typing import Optional, Tuple

from fastapi import HTTPException, UploadFile, status, BackgroundTasks
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_, or_
from sqlalchemy.orm import selectinload

from app.config import settings
from app.models.document import Document, DocumentType, IndexingStatus
from app.models.user import User
from app.schemas.document import DocumentCreate, DocumentUpdate, DocumentSearchParams
import structlog

logger = structlog.get_logger()


# ── File validation ──────────────────────────────────────────────────────────

def _validate_file(file: UploadFile) -> None:
    ext = Path(file.filename).suffix.lstrip(".").lower()
    if ext not in settings.allowed_extensions_list:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"File type '.{ext}' not allowed. Allowed: {settings.allowed_extensions_list}",
        )


async def _save_file(file: UploadFile, dest_dir: str) -> Tuple[str, int]:
    """Saves uploaded file to dest_dir. Returns (file_path, file_size_bytes)."""
    os.makedirs(dest_dir, exist_ok=True)
    ext = Path(file.filename).suffix.lower()
    safe_name = f"{uuid.uuid4()}{ext}"
    file_path = os.path.join(dest_dir, safe_name)

    total_size = 0
    async with aiofiles.open(file_path, "wb") as f:
        while chunk := await file.read(1024 * 1024):  # 1 MB chunks
            total_size += len(chunk)
            if total_size > settings.max_file_size_bytes:
                await f.close()
                os.remove(file_path)
                raise HTTPException(
                    status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                    detail=f"File exceeds maximum size of {settings.MAX_FILE_SIZE_MB}MB",
                )
            await f.write(chunk)

    return file_path, total_size


# ── Background indexing ──────────────────────────────────────────────────────

async def _index_document_background(document_id: str) -> None:
    """
    Called in background after upload.
    Extracts text → chunks → embeds → stores in Qdrant.
    Updates indexing_status on the Document row.
    """
    from app.database import AsyncSessionLocal
    from app.utils.pdf_extractor import extract_text
    from app.utils.text_chunker import chunk_document
    from app.services.vector_service import get_vector_service

    async with AsyncSessionLocal() as db:
        try:
            result = await db.execute(select(Document).where(Document.id == document_id))
            doc = result.scalar_one_or_none()
            if not doc:
                logger.error("Document not found for indexing", document_id=document_id)
                return

            # Mark as processing
            doc.indexing_status = IndexingStatus.processing
            await db.commit()

            # Extract text
            pages, page_count = await extract_text(doc.file_path)
            doc.page_count = page_count

            # Chunk
            metadata = {
                "title": doc.title,
                "company_name": doc.company_name,
                "document_type": doc.document_type.value,
                "fiscal_year": doc.fiscal_year,
                "currency": doc.currency,
            }
            chunks = chunk_document(
                pages=pages,
                document_id=str(doc.id),
                metadata=metadata,
            )

            if not chunks:
                raise ValueError("No text content could be extracted from document")

            # Embed and store
            vs = get_vector_service()
            chunk_count = await vs.index_chunks(chunks)

            # Mark as indexed
            doc.indexing_status = IndexingStatus.indexed
            doc.chunk_count = chunk_count
            doc.indexed_at = datetime.now(timezone.utc)
            doc.indexing_error = None
            await db.commit()
            logger.info("Document indexed successfully", document_id=document_id, chunks=chunk_count)

        except Exception as e:
            logger.error("Indexing failed", document_id=document_id, error=str(e))
            async with AsyncSessionLocal() as err_db:
                err_result = await err_db.execute(select(Document).where(Document.id == document_id))
                doc = err_result.scalar_one_or_none()
                if doc:
                    doc.indexing_status = IndexingStatus.failed
                    doc.indexing_error = str(e)[:500]
                    await err_db.commit()


# ── CRUD ─────────────────────────────────────────────────────────────────────

async def upload_document(
    file: UploadFile,
    metadata: DocumentCreate,
    current_user: User,
    db: AsyncSession,
    background_tasks: BackgroundTasks,
) -> Document:
    _validate_file(file)

    user_upload_dir = os.path.join(settings.UPLOAD_DIR, str(current_user.id))
    file_path, file_size = await _save_file(file, user_upload_dir)

    doc = Document(
        title=metadata.title,
        company_name=metadata.company_name,
        document_type=metadata.document_type,
        description=metadata.description,
        fiscal_year=metadata.fiscal_year,
        currency=metadata.currency,
        filename=file.filename,
        file_path=file_path,
        file_size=file_size,
        mime_type=file.content_type,
        uploaded_by=current_user.id,
        indexing_status=IndexingStatus.pending,
    )
    db.add(doc)
    await db.flush()
    await db.refresh(doc)

    # Kick off indexing in background - upload response is instant
    background_tasks.add_task(_index_document_background, str(doc.id))
    logger.info("Document uploaded", document_id=str(doc.id), filename=file.filename)
    return doc


async def get_document(document_id: str, db: AsyncSession) -> Document:
    result = await db.execute(select(Document).where(Document.id == document_id))
    doc = result.scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    return doc


async def list_documents(params: DocumentSearchParams, db: AsyncSession):
    conditions = []
    if params.title:
        conditions.append(Document.title.ilike(f"%{params.title}%"))
    if params.company_name:
        conditions.append(Document.company_name.ilike(f"%{params.company_name}%"))
    if params.document_type:
        conditions.append(Document.document_type == params.document_type)
    if params.fiscal_year:
        conditions.append(Document.fiscal_year == params.fiscal_year)

    base_query = select(Document)
    if conditions:
        base_query = base_query.where(and_(*conditions))

    # Total count
    count_result = await db.execute(
        select(func.count()).select_from(base_query.subquery())
    )
    total = count_result.scalar_one()

    # Paginated results
    result = await db.execute(
        base_query.order_by(Document.created_at.desc())
        .offset(params.skip)
        .limit(params.limit)
    )
    docs = result.scalars().all()
    return total, docs


async def update_document(document_id: str, data: DocumentUpdate, db: AsyncSession) -> Document:
    doc = await get_document(document_id, db)
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(doc, field, value)
    await db.flush()
    await db.refresh(doc)
    return doc


async def delete_document(document_id: str, db: AsyncSession) -> None:
    from app.services.vector_service import get_vector_service

    doc = await get_document(document_id, db)

    # Remove file from disk
    try:
        if os.path.exists(doc.file_path):
            os.remove(doc.file_path)
    except Exception as e:
        logger.warning("Could not delete file from disk", path=doc.file_path, error=str(e))

    # Remove embeddings from vector store
    try:
        vs = get_vector_service()
        await vs.delete_document(document_id)
    except Exception as e:
        logger.warning("Could not delete embeddings", document_id=document_id, error=str(e))

    await db.delete(doc)
    logger.info("Document deleted", document_id=document_id)


async def trigger_reindex(document_id: str, db: AsyncSession, background_tasks: BackgroundTasks) -> Document:
    doc = await get_document(document_id, db)
    doc.indexing_status = IndexingStatus.pending
    doc.indexing_error = None
    await db.flush()
    background_tasks.add_task(_index_document_background, document_id)
    return doc
