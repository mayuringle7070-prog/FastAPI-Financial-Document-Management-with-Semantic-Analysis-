# Financial Document RAG System

A production-grade FastAPI application for managing and semantically searching financial documents using a full RAG (Retrieval-Augmented Generation) pipeline.

---

## Architecture Overview

```
┌─────────────────────────────────────────────────────────┐
│                    FastAPI Application                   │
│                                                          │
│  /auth        /documents      /rag          /roles       │
│  Register     Upload          Semantic      Create Role  │
│  Login        List/Search     Search        Assign Role  │
│  Me           CRUD            Rerank        Permissions  │
└──────────┬──────────┬─────────────┬───────────┬─────────┘
           │          │             │           │
    ┌──────▼──┐  ┌────▼─────┐ ┌───▼────┐ ┌───▼──────┐
    │  JWT    │  │PostgreSQL│ │ Qdrant │ │  RBAC    │
    │  Auth   │  │Metadata  │ │Vector  │ │Perm Sys  │
    └─────────┘  │+ Files   │ │Store   │ └──────────┘
                 └──────────┘ └────────┘
```

### Retrieval Pipeline

```
User Query
    │
    ▼
BGE-large-en-v1.5 Embedding
    │
    ▼
Qdrant Cosine Dense Search ──── (metadata filters: company, type, year)
    │
    ▼  top-20 candidates
Cross-Encoder Reranking (ms-marco-MiniLM-L-12-v2)
    │
    ▼  top-5 results
Response with scores + source attribution
```

---

## Features

- **Async throughout** — SQLAlchemy async, aiofiles, background tasks; zero blocking I/O
- **RBAC** — Admin / Analyst / Auditor / Client with 13 fine-grained permissions
- **Document pipeline** — PDF (text + table extraction), DOCX, TXT support
- **Financial-aware chunking** — sentence-boundary splits that respect section headers
- **Hybrid retrieval** — dense BGE embeddings in Qdrant
- **Cross-encoder reranking** — top-20 → top-5, dramatically improves precision
- **Background indexing** — upload returns instantly, indexing runs async
- **Docker Compose** — one command to run Postgres + Qdrant + API

---

## Quick Start

### 1. Clone and configure

```bash
git clone <repo>
cd financial-doc-rag
cp .env.example .env
# Edit .env if needed (defaults work with Docker Compose)
```

### 2. Run with Docker Compose

```bash
docker-compose up --build
```

This starts:
- **PostgreSQL** on port 5432
- **Qdrant** on port 6333 (dashboard: http://localhost:6333/dashboard)
- **FastAPI** on port 8000 (docs: http://localhost:8000/docs)

On first boot the app automatically:
- Creates all DB tables
- Seeds the four default roles with correct permissions

### 3. Run locally (without Docker)

```bash
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt

# Start Postgres and Qdrant separately, then:
uvicorn app.main:app --reload --port 8000
```

---

## API Reference

Interactive docs at **http://localhost:8000/docs**

### Authentication

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/auth/register` | Register (auto-assigned `client` role) |
| POST | `/auth/login` | Login → access + refresh tokens |
| GET | `/auth/me` | Current user profile |

### Documents

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/documents/upload` | Upload file + metadata (multipart/form-data) |
| GET | `/documents` | List all documents (paginated) |
| GET | `/documents/search` | Metadata-based search |
| GET | `/documents/{id}` | Document details + indexing status |
| PATCH | `/documents/{id}` | Update document metadata |
| DELETE | `/documents/{id}` | Delete document + embeddings |
| POST | `/documents/{id}/reindex` | Force re-extraction and re-embedding |

### RAG / Semantic Search

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/rag/search` | Semantic search with optional reranking |
| POST | `/rag/index-document` | Trigger background indexing |
| DELETE | `/rag/remove-document/{id}` | Remove embeddings from Qdrant |
| GET | `/rag/context/{id}` | Fetch all chunks for a document |

### Roles & Permissions

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/roles/create` | Create a custom role |
| POST | `/users/assign-role` | Assign role to user |
| GET | `/users/{id}/roles` | View user roles |
| GET | `/users/{id}/permissions` | View all user permissions |

---

## Role Permissions Matrix

| Permission | Admin | Analyst | Auditor | Client |
|-----------|-------|---------|---------|--------|
| document:upload | ✅ | ✅ | ❌ | ❌ |
| document:read | ✅ | ✅ | ✅ | ✅ |
| document:edit | ✅ | ✅ | ❌ | ❌ |
| document:delete | ✅ | ❌ | ❌ | ❌ |
| document:search | ✅ | ✅ | ✅ | ✅ |
| rag:index | ✅ | ✅ | ❌ | ❌ |
| rag:search | ✅ | ✅ | ✅ | ✅ |
| rag:delete | ✅ | ❌ | ❌ | ❌ |
| user:read | ✅ | ✅ | ✅ | ❌ |
| user:manage | ✅ | ❌ | ❌ | ❌ |
| role:create | ✅ | ❌ | ❌ | ❌ |
| role:assign | ✅ | ❌ | ❌ | ❌ |
| role:read | ✅ | ❌ | ❌ | ❌ |

---

## Example: Semantic Search

```bash
curl -X POST http://localhost:8000/rag/search \
  -H "Authorization: Bearer <your_token>" \
  -H "Content-Type: application/json" \
  -d '{
    "query": "financial risk related to high debt ratio",
    "top_k": 5,
    "document_type": "report",
    "fiscal_year": "2023",
    "use_reranking": true
  }'
```

Response:
```json
{
  "query": "financial risk related to high debt ratio",
  "total_candidates": 20,
  "results": [
    {
      "chunk_id": "abc123_chunk_4",
      "document_id": "abc123",
      "document_title": "Annual Risk Report 2023",
      "company_name": "Acme Corp",
      "document_type": "report",
      "content": "The debt-to-equity ratio of 2.3x as of Q4 2023...",
      "page_number": 12,
      "chunk_index": 4,
      "score": 0.91,
      "rerank_score": 4.72
    }
  ],
  "search_time_ms": 143.5,
  "reranking_applied": true
}
```

---

## Example: Upload a Document

```bash
curl -X POST http://localhost:8000/documents/upload \
  -H "Authorization: Bearer <your_token>" \
  -F "file=@annual_report_2023.pdf" \
  -F "title=Annual Report 2023" \
  -F "company_name=Acme Corp" \
  -F "document_type=report" \
  -F "fiscal_year=2023" \
  -F "currency=USD"
```

Response is **immediate** (202 Accepted):
```json
{
  "id": "abc-123",
  "title": "Annual Report 2023",
  "indexing_status": "pending",
  ...
}
```

Poll `GET /documents/abc-123` — `indexing_status` transitions:
`pending` → `processing` → `indexed` (or `failed`)

---

## Running Tests

```bash
pip install aiosqlite pytest-asyncio
pytest -v
```

Tests use an in-memory SQLite DB and mock Qdrant calls — no external services needed.

---

## Project Structure

```
financial-doc-rag/
├── app/
│   ├── api/
│   │   ├── auth.py          # Auth endpoints
│   │   ├── documents.py     # Document CRUD endpoints
│   │   ├── rag.py           # RAG/search endpoints
│   │   └── roles.py         # RBAC management endpoints
│   ├── core/
│   │   ├── deps.py          # FastAPI dependencies (auth, permission guards)
│   │   ├── permissions.py   # Permission constants + role→permission map
│   │   └── security.py      # JWT creation/verification, password hashing
│   ├── models/
│   │   ├── user.py          # User ORM model
│   │   ├── role.py          # Role + Permission ORM models
│   │   └── document.py      # Document ORM model
│   ├── schemas/
│   │   ├── auth.py          # Pydantic schemas for auth
│   │   ├── document.py      # Pydantic schemas for documents
│   │   ├── role.py          # Pydantic schemas for roles
│   │   └── rag.py           # Pydantic schemas for RAG
│   ├── services/
│   │   ├── auth_service.py      # Register + login logic
│   │   ├── document_service.py  # Upload, CRUD, background indexing
│   │   ├── rag_service.py       # Search, index, context retrieval
│   │   ├── role_service.py      # Role/permission management + seeding
│   │   └── vector_service.py    # Qdrant wrapper, embeddings, reranking
│   ├── utils/
│   │   ├── pdf_extractor.py     # Multi-format text extraction
│   │   └── text_chunker.py      # Financial-aware semantic chunker
│   ├── config.py            # Pydantic settings (loads .env)
│   ├── database.py          # Async SQLAlchemy engine + session
│   └── main.py              # App factory, lifespan, routers
├── alembic/                 # DB migration scripts
├── tests/
│   ├── conftest.py          # Fixtures (test DB, client, auth)
│   ├── test_auth.py
│   ├── test_documents.py
│   ├── test_rag.py
│   └── test_chunker.py      # Pure unit tests (no I/O)
├── Dockerfile
├── docker-compose.yml
├── .env.example
└── requirements.txt
```

---

## Design Decisions Worth Noting

**Why BGE-large-en-v1.5 over OpenAI embeddings?**
BGE (BAAI General Embedding) is consistently top-ranked on MTEB benchmarks and runs locally — no API cost, no data leaving your infrastructure. Critical for financial data.

**Why cross-encoder reranking?**
Bi-encoder (dense) search is fast but imprecise at high ranks. A cross-encoder jointly processes (query, chunk) pairs and scores relevance directly. The two-stage approach (dense top-20 → rerank to top-5) gives near-generative quality retrieval at low latency.

**Why background indexing?**
Embedding a 100-page PDF takes 3-15 seconds. Blocking the upload response would create a poor UX and risk client timeouts. The upload returns 202 immediately; clients poll for `indexing_status`.

**Why sentence-boundary chunking?**
Fixed-length character splitting can cut a financial figure in half (e.g., splitting `debt-to-equity ratio of 2.3x` across chunks). Sentence-aware splitting preserves semantic units, which is directly reflected in retrieval quality.
