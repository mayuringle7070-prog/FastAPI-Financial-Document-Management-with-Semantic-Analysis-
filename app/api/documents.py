from fastapi import APIRouter, Depends, UploadFile, File, Form, BackgroundTasks, Query, status
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession
from typing import Optional
import os

from app.database import get_db
from app.core.deps import require_permission, get_current_user
from app.core.permissions import DOCUMENT_UPLOAD, DOCUMENT_READ, DOCUMENT_EDIT, DOCUMENT_DELETE, DOCUMENT_SEARCH
from app.models.user import User
from app.models.document import DocumentType
from app.schemas.document import DocumentOut, DocumentCreate, DocumentUpdate, DocumentListResponse, DocumentSearchParams
from app.services import document_service

router = APIRouter(prefix="/documents", tags=["Documents"])


@router.post(
    "/upload",
    response_model=DocumentOut,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Upload a financial document",
    description=(
        "Upload a file and provide metadata. "
        "The document is saved immediately and indexing (text extraction + embedding) "
        "runs in the background. Poll GET /documents/{id} to check indexing_status."
    ),
)
async def upload_document(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    title: str = Form(...),
    company_name: str = Form(...),
    document_type: DocumentType = Form(...),
    description: Optional[str] = Form(None),
    fiscal_year: Optional[str] = Form(None),
    currency: Optional[str] = Form(None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(DOCUMENT_UPLOAD)),
):
    metadata = DocumentCreate(
        title=title,
        company_name=company_name,
        document_type=document_type,
        description=description,
        fiscal_year=fiscal_year,
        currency=currency,
    )
    doc = await document_service.upload_document(file, metadata, current_user, db, background_tasks)
    return _to_out(doc)


@router.get("", response_model=DocumentListResponse, summary="List all documents")
async def list_documents(
    title: Optional[str] = Query(None),
    company_name: Optional[str] = Query(None),
    document_type: Optional[DocumentType] = Query(None),
    fiscal_year: Optional[str] = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(DOCUMENT_READ)),
):
    params = DocumentSearchParams(
        title=title,
        company_name=company_name,
        document_type=document_type,
        fiscal_year=fiscal_year,
        skip=skip,
        limit=limit,
    )
    total, docs = await document_service.list_documents(params, db)
    return DocumentListResponse(
        total=total, skip=skip, limit=limit,
        documents=[_to_out(d) for d in docs],
    )


@router.get("/search", response_model=DocumentListResponse, summary="Search documents by metadata")
async def search_documents(
    q: Optional[str] = Query(None, description="Full-text search across title and company"),
    company_name: Optional[str] = Query(None),
    document_type: Optional[DocumentType] = Query(None),
    fiscal_year: Optional[str] = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(DOCUMENT_SEARCH)),
):
    """Metadata-based search. For semantic/AI search use POST /rag/search instead."""
    params = DocumentSearchParams(
        title=q,
        company_name=company_name,
        document_type=document_type,
        fiscal_year=fiscal_year,
        skip=skip,
        limit=limit,
    )
    total, docs = await document_service.list_documents(params, db)
    return DocumentListResponse(
        total=total, skip=skip, limit=limit,
        documents=[_to_out(d) for d in docs],
    )


@router.get("/{document_id}", response_model=DocumentOut, summary="Get document details")
async def get_document(
    document_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(DOCUMENT_READ)),
):
    doc = await document_service.get_document(document_id, db)
    return _to_out(doc)


@router.patch("/{document_id}", response_model=DocumentOut, summary="Update document metadata")
async def update_document(
    document_id: str,
    data: DocumentUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(DOCUMENT_EDIT)),
):
    doc = await document_service.update_document(document_id, data, db)
    return _to_out(doc)


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete a document")
async def delete_document(
    document_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(DOCUMENT_DELETE)),
):
    await document_service.delete_document(document_id, db)


@router.post("/{document_id}/reindex", response_model=DocumentOut, summary="Re-trigger indexing")
async def reindex_document(
    document_id: str,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(DOCUMENT_UPLOAD)),
):
    """Force re-extraction and re-embedding of a document."""
    doc = await document_service.trigger_reindex(document_id, db, background_tasks)
    return _to_out(doc)


# ── Internal helper ──────────────────────────────────────────────────────────

def _to_out(doc) -> DocumentOut:
    return DocumentOut(
        id=str(doc.id),
        title=doc.title,
        company_name=doc.company_name,
        document_type=doc.document_type,
        description=doc.description,
        filename=doc.filename,
        file_size=doc.file_size,
        page_count=doc.page_count,
        fiscal_year=doc.fiscal_year,
        currency=doc.currency,
        indexing_status=doc.indexing_status,
        chunk_count=doc.chunk_count or 0,
        uploaded_by=str(doc.uploaded_by) if doc.uploaded_by else None,
        created_at=doc.created_at,
        indexed_at=doc.indexed_at,
    )
