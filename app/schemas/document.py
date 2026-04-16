from pydantic import BaseModel, field_validator
from typing import Optional, Dict, Any
from datetime import datetime
from app.models.document import DocumentType, IndexingStatus
import uuid


class DocumentCreate(BaseModel):
    title: str
    company_name: str
    document_type: DocumentType
    description: Optional[str] = None
    fiscal_year: Optional[str] = None
    currency: Optional[str] = None


class DocumentUpdate(BaseModel):
    title: Optional[str] = None
    company_name: Optional[str] = None
    document_type: Optional[DocumentType] = None
    description: Optional[str] = None
    fiscal_year: Optional[str] = None
    currency: Optional[str] = None


class DocumentOut(BaseModel):
    id: str
    title: str
    company_name: str
    document_type: DocumentType
    description: Optional[str]
    filename: str
    file_size: Optional[int]
    page_count: Optional[int]
    fiscal_year: Optional[str]
    currency: Optional[str]
    indexing_status: IndexingStatus
    chunk_count: int
    uploaded_by: Optional[str]
    created_at: datetime
    indexed_at: Optional[datetime]

    model_config = {"from_attributes": True}


class DocumentSearchParams(BaseModel):
    title: Optional[str] = None
    company_name: Optional[str] = None
    document_type: Optional[DocumentType] = None
    fiscal_year: Optional[str] = None
    skip: int = 0
    limit: int = 20

    @field_validator("limit")
    @classmethod
    def limit_cap(cls, v: int) -> int:
        return min(v, 100)


class DocumentListResponse(BaseModel):
    total: int
    skip: int
    limit: int
    documents: list[DocumentOut]
