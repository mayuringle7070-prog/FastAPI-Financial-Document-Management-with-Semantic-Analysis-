from fastapi import APIRouter, Depends, BackgroundTasks, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.core.deps import require_permission
from app.core.permissions import RAG_INDEX, RAG_SEARCH, RAG_DELETE
from app.models.user import User
from app.schemas.rag import (
    RAGSearchRequest,
    RAGSearchResponse,
    IndexDocumentResponse,
    DocumentContextResponse,
)
from app.services import rag_service

router = APIRouter(prefix="/rag", tags=["RAG / Semantic Search"])


@router.post(
    "/search",
    response_model=RAGSearchResponse,
    summary="Semantic search over financial documents",
    description=(
        "Two-stage retrieval: dense vector search (BGE-large) → cross-encoder reranking.\n\n"
        "Supports optional metadata filters to scope the search."
    ),
)
async def semantic_search(
    request: RAGSearchRequest,
    current_user: User = Depends(require_permission(RAG_SEARCH)),
):
    return await rag_service.semantic_search(
        query=request.query,
        top_k=request.top_k,
        document_type=request.document_type,
        company_name=request.company_name,
        fiscal_year=request.fiscal_year,
        use_reranking=request.use_reranking,
    )


@router.post(
    "/index-document",
    response_model=IndexDocumentResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Trigger indexing for a specific document",
)
async def index_document(
    document_id: str,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(RAG_INDEX)),
):
    """
    Queues a document for (re)indexing. The response is immediate.
    Indexing runs in the background — poll GET /documents/{id} for status.
    """
    return await rag_service.index_document(document_id, db, background_tasks)


@router.delete(
    "/remove-document/{document_id}",
    response_model=IndexDocumentResponse,
    summary="Remove document embeddings from vector store",
)
async def remove_embeddings(
    document_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(RAG_DELETE)),
):
    """
    Deletes all vector embeddings for a document from Qdrant.
    The document record in PostgreSQL is preserved.
    """
    return await rag_service.remove_document_embeddings(document_id, db)


@router.get(
    "/context/{document_id}",
    response_model=DocumentContextResponse,
    summary="Retrieve all indexed chunks for a document",
)
async def get_document_context(
    document_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(RAG_SEARCH)),
):
    """
    Returns every stored chunk for a document in order.
    Useful for reviewing what was actually indexed / building context windows.
    """
    return await rag_service.get_document_context(document_id, db)
