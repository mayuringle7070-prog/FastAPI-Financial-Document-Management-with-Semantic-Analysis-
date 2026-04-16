"""
Extracts text from PDF, DOCX, and TXT files.
Returns a list of (page_number, text) tuples so we preserve page context.
"""
import io
import asyncio
from pathlib import Path
from typing import List, Tuple, Optional
import structlog

logger = structlog.get_logger()


async def extract_text(file_path: str) -> Tuple[List[Tuple[int, str]], int]:
    """
    Returns: ([(page_num, text), ...], total_pages)
    Runs CPU-bound extraction in a thread pool to keep event loop free.
    """
    path = Path(file_path)
    ext = path.suffix.lower()

    loop = asyncio.get_event_loop()
    if ext == ".pdf":
        pages, count = await loop.run_in_executor(None, _extract_pdf, file_path)
    elif ext == ".docx":
        pages, count = await loop.run_in_executor(None, _extract_docx, file_path)
    elif ext == ".txt":
        pages, count = await loop.run_in_executor(None, _extract_txt, file_path)
    else:
        raise ValueError(f"Unsupported file type: {ext}")

    return pages, count


def _extract_pdf(file_path: str) -> Tuple[List[Tuple[int, str]], int]:
    try:
        import pdfplumber
        pages = []
        with pdfplumber.open(file_path) as pdf:
            total = len(pdf.pages)
            for i, page in enumerate(pdf.pages):
                text = page.extract_text() or ""
                # Also extract any tables as structured text
                tables = page.extract_tables() or []
                for table in tables:
                    for row in table:
                        if row:
                            text += "\n" + " | ".join(str(c or "") for c in row)
                pages.append((i + 1, text.strip()))
        return pages, total
    except Exception as e:
        logger.error("PDF extraction failed", path=file_path, error=str(e))
        raise


def _extract_docx(file_path: str) -> Tuple[List[Tuple[int, str]], int]:
    try:
        from docx import Document
        doc = Document(file_path)
        full_text = []
        for para in doc.paragraphs:
            if para.text.strip():
                full_text.append(para.text)
        # Treat the whole docx as one page
        return [(1, "\n".join(full_text))], 1
    except Exception as e:
        logger.error("DOCX extraction failed", path=file_path, error=str(e))
        raise


def _extract_txt(file_path: str) -> Tuple[List[Tuple[int, str]], int]:
    try:
        with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
            text = f.read()
        return [(1, text)], 1
    except Exception as e:
        logger.error("TXT extraction failed", path=file_path, error=str(e))
        raise
