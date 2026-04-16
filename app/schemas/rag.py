from pydantic import BaseModel, field_validator
from typing import Optional, Dict, Any
from datetime import datetime


class RAGSearchRequest(BaseModel):
    query: str
    top_k: Optional[int] = 5
    document_type: Optional[str] = None
    company_name: Optional[str] = None
    fiscal_year: Optional[str] = None
    use_reranking: bool = True

    @field_validator("query")
    @classmethod
    def query_not_empty(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Query cannot be empty")
        return v.strip()

    @field_validator("top_k")
    @classmethod
    def top_k_limit(cls, v: int) -> int:
        return min(max(v, 1), 20)


class DocumentChunk(BaseModel):
    chunk_id: str
    document_id: str
    document_title: str
    company_name: str
    document_type: str
    content: str
    page_number: Optional[int]
    chunk_index: int
    score: float                    # relevance score (0-1)
    rerank_score: Optional[float]   # reranker score if applied


class RAGSearchResponse(BaseModel):
    query: str
    total_candidates: int           # before reranking
    results: list[DocumentChunk]
    search_time_ms: float
    reranking_applied: bool


class IndexDocumentResponse(BaseModel):
    document_id: str
    status: str
    message: str
    chunk_count: Optional[int] = None


class DocumentContextResponse(BaseModel):
    document_id: str
    document_title: str
    company_name: str
    document_type: str
    chunk_count: int
    chunks: list[DocumentChunk]
