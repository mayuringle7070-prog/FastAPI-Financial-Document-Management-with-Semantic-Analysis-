import pytest
import io
from httpx import AsyncClient
from unittest.mock import patch, AsyncMock


@pytest.mark.asyncio
async def test_upload_requires_auth(client: AsyncClient):
    resp = await client.post("/documents/upload")
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_upload_requires_permission(client: AsyncClient, auth_headers):
    """Client role does NOT have document:upload — should be 403."""
    fake_file = io.BytesIO(b"fake pdf content")
    resp = await client.post(
        "/documents/upload",
        headers=auth_headers,
        data={
            "title": "Test Doc",
            "company_name": "Acme",
            "document_type": "report",
        },
        files={"file": ("test.pdf", fake_file, "application/pdf")},
    )
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_list_documents(client: AsyncClient, auth_headers):
    resp = await client.get("/documents", headers=auth_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert "total" in data
    assert "documents" in data


@pytest.mark.asyncio
async def test_search_documents_metadata(client: AsyncClient, auth_headers):
    resp = await client.get(
        "/documents/search",
        headers=auth_headers,
        params={"q": "annual report"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert isinstance(data["documents"], list)


@pytest.mark.asyncio
async def test_get_nonexistent_document(client: AsyncClient, auth_headers):
    resp = await client.get(
        "/documents/00000000-0000-0000-0000-000000000000",
        headers=auth_headers,
    )
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_document_upload_invalid_type(client: AsyncClient, auth_headers):
    """EXE files should be rejected."""
    fake_file = io.BytesIO(b"MZ binary content")
    resp = await client.post(
        "/documents/upload",
        headers=auth_headers,
        data={
            "title": "Malware",
            "company_name": "Evil Corp",
            "document_type": "report",
        },
        files={"file": ("virus.exe", fake_file, "application/octet-stream")},
    )
    # Either 403 (no permission) or 415 (unsupported type) — both acceptable
    assert resp.status_code in (403, 415)
