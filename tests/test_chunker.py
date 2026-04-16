import pytest
from app.utils.text_chunker import chunk_document


SAMPLE_PAGES = [
    (1, """
BALANCE SHEET AS OF DECEMBER 31, 2023

Total Assets: $5,200,000
Current Assets: $1,800,000
Cash and equivalents: $450,000
Accounts receivable: $820,000
Inventory: $530,000

Non-current Assets: $3,400,000
Property, plant and equipment: $2,900,000
Intangible assets: $500,000

LIABILITIES AND EQUITY

Total Liabilities: $2,100,000
Current liabilities: $950,000
Accounts payable: $480,000
Short-term debt: $470,000

Long-term debt: $1,150,000

Total Equity: $3,100,000
Common stock: $500,000
Retained earnings: $2,600,000
    """),
    (2, """
INCOME STATEMENT FOR YEAR ENDED DECEMBER 31, 2023

Revenue: $8,400,000
Cost of goods sold: $5,200,000
Gross profit: $3,200,000

Operating expenses: $1,600,000
EBITDA: $1,600,000
Depreciation: $300,000
EBIT: $1,300,000

Interest expense: $115,000
Pre-tax income: $1,185,000
Tax expense: $296,250
Net income: $888,750
    """),
]


def test_chunk_produces_output():
    chunks = chunk_document(SAMPLE_PAGES, chunk_size=300, chunk_overlap=50, document_id="doc1")
    assert len(chunks) > 0


def test_chunk_has_required_fields():
    chunks = chunk_document(SAMPLE_PAGES, document_id="doc1")
    for c in chunks:
        assert "chunk_id" in c
        assert "document_id" in c
        assert "content" in c
        assert "page_number" in c
        assert "chunk_index" in c
        assert c["document_id"] == "doc1"


def test_chunk_ids_are_unique():
    chunks = chunk_document(SAMPLE_PAGES, document_id="doc1")
    ids = [c["chunk_id"] for c in chunks]
    assert len(ids) == len(set(ids))


def test_chunk_indices_are_sequential():
    chunks = chunk_document(SAMPLE_PAGES, document_id="doc1")
    for i, c in enumerate(chunks):
        assert c["chunk_index"] == i


def test_chunk_content_not_empty():
    chunks = chunk_document(SAMPLE_PAGES, document_id="doc1")
    for c in chunks:
        assert c["content"].strip()


def test_empty_pages_returns_empty():
    chunks = chunk_document([], document_id="doc1")
    assert chunks == []


def test_metadata_propagated():
    meta = {"company_name": "Acme", "document_type": "report"}
    chunks = chunk_document(SAMPLE_PAGES, document_id="doc1", metadata=meta)
    for c in chunks:
        assert c["metadata"]["company_name"] == "Acme"
        assert c["metadata"]["document_type"] == "report"


def test_chunk_size_respected():
    chunks = chunk_document(SAMPLE_PAGES, chunk_size=200, chunk_overlap=0, document_id="doc1")
    # With a small chunk size, most chunks should be <= 200 + one sentence spillover
    for c in chunks:
        # Allow some slack for single long sentences
        assert len(c["content"]) < 600, f"Chunk unexpectedly large: {len(c['content'])}"
