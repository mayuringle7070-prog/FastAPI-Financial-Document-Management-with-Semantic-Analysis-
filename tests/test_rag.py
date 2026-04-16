import pytest
from httpx import AsyncClient
from unittest.mock import patch, AsyncMock


@pytest.mark.asyncio
async def test_semantic_search_requires_auth(client: AsyncClient):
    resp = await client.post("/rag/search", json={"query": "debt ratio"})
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_semantic_search_empty_query(client: AsyncClient, auth_headers):
    resp = await client.post(
        "/rag/search",
        headers=auth_headers,
        json={"query": "  "},
    )
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_semantic_search_returns_structure(client: AsyncClient, auth_headers):
    mock_results = []

    with patch(
        "app.services.rag_service.get_vector_service"
    ) as mock_vs_factory:
        mock_vs = AsyncMock()
        mock_vs.semantic_search = AsyncMock(return_value=mock_results)
        mock_vs_factory.return_value = mock_vs

        resp = await client.post(
            "/rag/search",
            headers=auth_headers,
            json={
                "query": "financial risk high debt ratio",
                "top_k": 5,
                "use_reranking": False,
            },
        )

    assert resp.status_code == 200
    data = resp.json()
    assert "query" in data
    assert "results" in data
    assert "search_time_ms" in data
    assert isinstance(data["results"], list)


@pytest.mark.asyncio
async def test_semantic_search_with_filters(client: AsyncClient, auth_headers):
    with patch("app.services.rag_service.get_vector_service") as mock_vs_factory:
        mock_vs = AsyncMock()
        mock_vs.semantic_search = AsyncMock(return_value=[])
        mock_vs_factory.return_value = mock_vs

        resp = await client.post(
            "/rag/search",
            headers=auth_headers,
            json={
                "query": "revenue growth",
                "document_type": "report",
                "company_name": "Acme Corp",
                "fiscal_year": "2023",
                "top_k": 3,
            },
        )

    assert resp.status_code == 200


@pytest.mark.asyncio
async def test_get_context_not_found(client: AsyncClient, auth_headers):
    resp = await client.get(
        "/rag/context/00000000-0000-0000-0000-000000000000",
        headers=auth_headers,
    )
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_index_document_not_found(client: AsyncClient, auth_headers):
    resp = await client.post(
        "/rag/index-document",
        headers=auth_headers,
        params={"document_id": "00000000-0000-0000-0000-000000000000"},
    )
    # Client role doesn't have rag:index — 403 expected
    assert resp.status_code == 403
