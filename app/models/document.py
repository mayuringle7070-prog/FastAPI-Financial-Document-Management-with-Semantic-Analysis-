from sqlalchemy import Column, String, DateTime, Enum, Text, Integer, ForeignKey, Float
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.database import Base
import uuid
import enum


class DocumentType(str, enum.Enum):
    invoice = "invoice"
    report = "report"
    contract = "contract"
    agreement = "agreement"
    balance_sheet = "balance_sheet"
    income_statement = "income_statement"
    other = "other"


class IndexingStatus(str, enum.Enum):
    pending = "pending"
    processing = "processing"
    indexed = "indexed"
    failed = "failed"


class Document(Base):
    __tablename__ = "documents"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    title = Column(String(300), nullable=False)
    company_name = Column(String(200), nullable=False, index=True)
    document_type = Column(Enum(DocumentType), nullable=False, index=True)
    description = Column(Text, nullable=True)

    # File info
    filename = Column(String(500), nullable=False)
    file_path = Column(String(1000), nullable=False)
    file_size = Column(Integer, nullable=True)              # bytes
    mime_type = Column(String(100), nullable=True)
    page_count = Column(Integer, nullable=True)

    # Extracted metadata
    fiscal_year = Column(String(10), nullable=True)
    currency = Column(String(10), nullable=True)
    extracted_metadata = Column(JSONB, default={})          # any additional extracted fields

    # Indexing
    indexing_status = Column(
        Enum(IndexingStatus),
        default=IndexingStatus.pending,
        nullable=False,
        index=True,
    )
    indexing_error = Column(Text, nullable=True)
    chunk_count = Column(Integer, default=0)
    indexed_at = Column(DateTime(timezone=True), nullable=True)

    # Relations
    uploaded_by = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    owner = relationship("User", back_populates="documents")

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
