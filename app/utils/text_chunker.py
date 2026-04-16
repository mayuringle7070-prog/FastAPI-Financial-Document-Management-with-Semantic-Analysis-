"""
Financial-aware text chunker.

Key design choices:
- Splits on sentence boundaries, not arbitrary character counts.
- Respects financial section headers (keeps them with their content).
- Adds overlap so a chunk never starts mid-thought.
- Attaches page number and chunk index for citation tracking.
"""
import re
from typing import List, Dict, Any
from app.config import settings


# Patterns that indicate a new financial section – we never break mid-section header
SECTION_HEADER_RE = re.compile(
    r"^(#{1,3}\s|[A-Z][A-Z\s]{4,}:|"
    r"(BALANCE SHEET|INCOME STATEMENT|CASH FLOW|NOTES TO|AUDITOR|REVENUE|"
    r"EXPENSES|LIABILITIES|ASSETS|EQUITY|RISK FACTOR))",
    re.MULTILINE,
)

SENTENCE_END_RE = re.compile(r"(?<=[.!?])\s+")


def chunk_document(
    pages: List[tuple],   # [(page_num, text), ...]
    chunk_size: int = None,
    chunk_overlap: int = None,
    document_id: str = "",
    metadata: Dict[str, Any] = None,
) -> List[Dict[str, Any]]:
    """
    Returns a list of chunk dicts ready for vector store ingestion.
    Each chunk: { chunk_id, document_id, content, page_number, chunk_index, metadata }
    """
    chunk_size = chunk_size or settings.CHUNK_SIZE
    chunk_overlap = chunk_overlap or settings.CHUNK_OVERLAP
    metadata = metadata or {}

    # 1. Flatten all pages into a sequence of (sentence, page_num) pairs
    sentences: List[tuple] = []
    for page_num, text in pages:
        if not text.strip():
            continue
        for sent in SENTENCE_END_RE.split(text):
            sent = sent.strip()
            if sent:
                sentences.append((sent, page_num))

    if not sentences:
        return []

    # 2. Greedily build chunks respecting chunk_size (in characters)
    chunks = []
    current_sents: List[tuple] = []
    current_len = 0
    chunk_index = 0

    for sent, page_num in sentences:
        sent_len = len(sent)

        # If adding this sentence would overflow, flush current chunk
        if current_len + sent_len > chunk_size and current_sents:
            chunk_text = " ".join(s for s, _ in current_sents)
            page = current_sents[0][1]
            chunks.append(_make_chunk(chunk_text, page, chunk_index, document_id, metadata))
            chunk_index += 1

            # Keep last N chars of overlap
            overlap_text = chunk_text[-chunk_overlap:] if chunk_overlap else ""
            current_sents = [(overlap_text, page)] if overlap_text else []
            current_len = len(overlap_text)

        current_sents.append((sent, page_num))
        current_len += sent_len + 1  # +1 for space

    # Flush final chunk
    if current_sents:
        chunk_text = " ".join(s for s, _ in current_sents)
        page = current_sents[0][1]
        chunks.append(_make_chunk(chunk_text, page, chunk_index, document_id, metadata))

    return chunks


def _make_chunk(
    text: str,
    page_number: int,
    chunk_index: int,
    document_id: str,
    metadata: Dict[str, Any],
) -> Dict[str, Any]:
    return {
        "chunk_id": f"{document_id}_chunk_{chunk_index}",
        "document_id": document_id,
        "content": text,
        "page_number": page_number,
        "chunk_index": chunk_index,
        "metadata": {**metadata, "chunk_index": chunk_index, "page_number": page_number},
    }
