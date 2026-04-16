"""
RAG service orchestrates the full retrieval pipeline:
  Query → Embed → Qdrant dense search → Cross-encoder rerank → Return chunks
"""
import time
from typing import Optional
from fastapi import BackgroundTasks, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.models.document import Document, IndexingStatus
from app.schemas.rag import RAGSearchResponse, DocumentChunk, DocumentContextResponse, IndexDocumentResponse
from app.services.vector_service import get_vector_service
from app.services.document_service import _index_document_background
from app.config import settings
import structlog

logger = structlog.get_logger()


def _to_chunk_schema(raw: dict) -> DocumentChunk:
    return DocumentChunk(
        chunk_id=raw.get("chunk_id", ""),
        document_id=raw.get("document_id", ""),
        document_title=raw.get("title", "Unknown"),
        company_name=raw.get("company_name", ""),
        document_type=raw.get("document_type", ""),
        content=raw.get("content", ""),
        page_number=raw.get("page_number"),
        chunk_index=raw.get("chunk_index", 0),
        score=float(raw.get("score", 0.0)),
        rerank_score=raw.get("rerank_score"),
    )


async def semantic_search(
    query: str,
    top_k: int = settings.TOP_K_RERANKED,
    document_type: Optional[str] = None,
    company_name: Optional[str] = None,
    fiscal_year: Optional[str] = None,
    use_reranking: bool = True,
) -> RAGSearchResponse:
    start = time.perf_counter()

    filters = {}
    if document_type:
        filters["document_type"] = document_type
    if company_name:
        filters["company_name"] = company_name
    if fiscal_year:
        filters["fiscal_year"] = fiscal_year

    vs = get_vector_service()

    # Retrieve more candidates than needed for reranking to work well
    retrieval_k = settings.TOP_K_RETRIEVAL if use_reranking else top_k

    raw_results = await vs.semantic_search(
        query=query,
        top_k=retrieval_k,
        filters=filters or None,
        use_reranking=use_reranking,
        final_top_k=top_k,
    )

    elapsed_ms = (time.perf_counter() - start) * 1000
    chunks = [_to_chunk_schema(r) for r in raw_results]

    return RAGSearchResponse(
        query=query,
        total_candidates=retrieval_k,
        results=chunks,
        search_time_ms=round(elapsed_ms, 2),
        reranking_applied=use_reranking and len(raw_results) > 0,
    )


async def index_document(
    document_id: str,
    db: AsyncSession,
    background_tasks: BackgroundTasks,
) -> IndexDocumentResponse:
    result = await db.execute(select(Document).where(Document.id == document_id))
    doc = result.scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")

    if doc.indexing_status == IndexingStatus.processing:
        return IndexDocumentResponse(
            document_id=document_id,
            status="processing",
            message="Document is already being indexed",
        )

    doc.indexing_status = IndexingStatus.pending
    await db.flush()

    background_tasks.add_task(_index_document_background, document_id)
    return IndexDocumentResponse(
        document_id=document_id,
        status="queued",
        message="Document queued for indexing. Check /documents/{id} for status.",
    )


async def remove_document_embeddings(
    document_id: str,
    db: AsyncSession,
) -> IndexDocumentResponse:
    result = await db.execute(select(Document).where(Document.id == document_id))
    doc = result.scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")

    vs = get_vector_service()
    await vs.delete_document(document_id)

    doc.indexing_status = IndexingStatus.pending
    doc.chunk_count = 0
    doc.indexed_at = None
    await db.flush()

    return IndexDocumentResponse(
        document_id=document_id,
        status="removed",
        message="Embeddings removed. Document can be re-indexed via POST /rag/index-document.",
    )


async def get_document_context(
    document_id: str,
    db: AsyncSession,
) -> DocumentContextResponse:
    result = await db.execute(select(Document).where(Document.id == document_id))
    doc = result.scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")

    if doc.indexing_status != IndexingStatus.indexed:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Document is not yet indexed (status: {doc.indexing_status.value})",
        )

    vs = get_vector_service()
    raw_chunks = await vs.get_document_chunks(document_id)
    chunks = [_to_chunk_schema(r) for r in raw_chunks]

    return DocumentContextResponse(
        document_id=document_id,
        document_title=doc.title,
        company_name=doc.company_name,
        document_type=doc.document_type.value,
        chunk_count=len(chunks),
        chunks=chunks,
    )
