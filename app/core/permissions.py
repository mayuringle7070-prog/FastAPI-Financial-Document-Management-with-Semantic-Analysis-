"""
Permission strings follow the pattern:  resource:action
This makes them composable and easy to reason about.
"""

# ── Document permissions ────────────────────────────────────────────
DOCUMENT_UPLOAD   = "document:upload"
DOCUMENT_READ     = "document:read"
DOCUMENT_EDIT     = "document:edit"
DOCUMENT_DELETE   = "document:delete"
DOCUMENT_SEARCH   = "document:search"

# ── RAG permissions ─────────────────────────────────────────────────
RAG_INDEX         = "rag:index"
RAG_SEARCH        = "rag:search"
RAG_DELETE        = "rag:delete"

# ── User / role management ──────────────────────────────────────────
USER_READ         = "user:read"
USER_MANAGE       = "user:manage"
ROLE_CREATE       = "role:create"
ROLE_ASSIGN       = "role:assign"
ROLE_READ         = "role:read"

# ── Pre-built role permission sets ──────────────────────────────────
ROLE_PERMISSIONS: dict[str, list[str]] = {
    "admin": [
        DOCUMENT_UPLOAD, DOCUMENT_READ, DOCUMENT_EDIT, DOCUMENT_DELETE, DOCUMENT_SEARCH,
        RAG_INDEX, RAG_SEARCH, RAG_DELETE,
        USER_READ, USER_MANAGE, ROLE_CREATE, ROLE_ASSIGN, ROLE_READ,
    ],
    "analyst": [
        DOCUMENT_UPLOAD, DOCUMENT_READ, DOCUMENT_EDIT, DOCUMENT_SEARCH,
        RAG_INDEX, RAG_SEARCH,
        USER_READ,
    ],
    "auditor": [
        DOCUMENT_READ, DOCUMENT_SEARCH,
        RAG_SEARCH,
        USER_READ,
    ],
    "client": [
        DOCUMENT_READ, DOCUMENT_SEARCH,
        RAG_SEARCH,
    ],
}
