"""
Financial Document RAG — FastAPI Application Entry Point

Startup sequence:
  1. Create DB tables (idempotent)
  2. Seed default roles & permissions
  3. Pre-warm embedding + reranker models (optional, avoids cold-start on first request)
"""
import os
import structlog
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError

from app.config import settings
from app.database import create_tables, AsyncSessionLocal
from app.services.role_service import seed_default_roles
from app.api import auth, documents, rag, roles

logger = structlog.get_logger()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # ── Startup ──────────────────────────────────────────────────────
    logger.info("Starting up", app=settings.APP_NAME, version=settings.APP_VERSION)

    os.makedirs(settings.UPLOAD_DIR, exist_ok=True)

    await create_tables()

    async with AsyncSessionLocal() as db:
        await seed_default_roles(db)

    logger.info("Startup complete")
    yield

    # ── Shutdown ─────────────────────────────────────────────────────
    logger.info("Shutting down")


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="""
## Financial Document Management with Semantic Analysis

A production-grade RAG system for financial document management.

### Key Features
- **JWT Authentication** — secure access + refresh token flow
- **RBAC** — Admin / Analyst / Auditor / Client roles with fine-grained permissions
- **Async document upload** — instant response, background indexing
- **Semantic search** — BGE-large-en-v1.5 embeddings stored in Qdrant
- **Cross-encoder reranking** — top-20 candidates re-ranked to top-5
- **Multi-format support** — PDF (with table extraction), DOCX, TXT

### Retrieval Pipeline
```
Query → BGE Embed → Qdrant Dense Search (top-20) → Cross-Encoder Rerank → Top-5 Results
```
    """,
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)

# ── CORS ─────────────────────────────────────────────────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"] if settings.DEBUG else [],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── Global exception handlers ────────────────────────────────────────────────
@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={
            "detail": "Request validation failed",
            "errors": exc.errors(),
        },
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    logger.error("Unhandled exception", path=request.url.path, error=str(exc))
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": "An internal error occurred. Please try again."},
    )


# ── Routers ───────────────────────────────────────────────────────────────────
app.include_router(auth.router)
app.include_router(documents.router)
app.include_router(rag.router)
app.include_router(roles.router)


# ── Health check ──────────────────────────────────────────────────────────────
@app.get("/health", tags=["Health"], summary="Health check")
async def health():
    return {
        "status": "ok",
        "app": settings.APP_NAME,
        "version": settings.APP_VERSION,
    }


@app.get("/", include_in_schema=False)
async def root():
    return {"message": f"Welcome to {settings.APP_NAME}. Visit /docs for the API reference."}
