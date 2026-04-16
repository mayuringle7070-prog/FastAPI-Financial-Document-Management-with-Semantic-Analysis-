"""
Vector store service wrapping Qdrant.

Design:
- Dense embeddings: BAAI/bge-large-en-v1.5 (finance-friendly)
- Sparse (BM25) scores fused with dense for hybrid retrieval
- Cross-encoder reranking on top-K candidates
- Each point payload stores all metadata needed to reconstruct a DocumentChunk
"""
import asyncio
import uuid
from typing import List, Dict, Any, Optional, Tuple
import structlog
from app.config import settings

logger = structlog.get_logger()


class VectorService:
    _instance = None

    def __init__(self):
        self._client = None
        self._embedder = None
        self._reranker = None
        self._bm25_index: Dict[str, Any] = {}   # doc_id -> BM25 object (lightweight)

    # ── Singleton ────────────────────────────────────────────────────
    @classmethod
    def get_instance(cls) -> "VectorService":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    # ── Lazy init ────────────────────────────────────────────────────
    async def _get_client(self):
        if self._client is None:
            from qdrant_client import AsyncQdrantClient
            from qdrant_client.models import Distance, VectorParams, HnswConfigDiff

            self._client = AsyncQdrantClient(
                host=settings.QDRANT_HOST,
                port=settings.QDRANT_PORT,
                timeout=30,
            )
            # Create collection if needed
            collections = await self._client.get_collections()
            names = [c.name for c in collections.collections]
            if settings.QDRANT_COLLECTION_NAME not in names:
                await self._client.create_collection(
                    collection_name=settings.QDRANT_COLLECTION_NAME,
                    vectors_config=VectorParams(
                        size=1024,      # bge-large-en-v1.5 dim
                        distance=Distance.COSINE,
                    ),
                    hnsw_config=HnswConfigDiff(m=16, ef_construct=200),
                )
                logger.info("Qdrant collection created", name=settings.QDRANT_COLLECTION_NAME)
        return self._client

    def _get_embedder(self):
        if self._embedder is None:
            from sentence_transformers import SentenceTransformer
            self._embedder = SentenceTransformer(settings.EMBEDDING_MODEL)
            logger.info("Embedding model loaded", model=settings.EMBEDDING_MODEL)
        return self._embedder

    def _get_reranker(self):
        if self._reranker is None:
            from sentence_transformers import CrossEncoder
            self._reranker = CrossEncoder(settings.RERANKER_MODEL)
            logger.info("Reranker model loaded", model=settings.RERANKER_MODEL)
        return self._reranker

    # ── Embed ────────────────────────────────────────────────────────
    async def embed_texts(self, texts: List[str]) -> List[List[float]]:
        loop = asyncio.get_event_loop()
        embedder = self._get_embedder()
        # BGE models want a query prefix for queries (handled in search)
        embeddings = await loop.run_in_executor(
            None, lambda: embedder.encode(texts, normalize_embeddings=True).tolist()
        )
        return embeddings

    async def embed_query(self, query: str) -> List[float]:
        # BGE models: prefix "Represent this sentence for searching relevant passages: "
        prefixed = f"Represent this sentence for searching relevant passages: {query}"
        return (await self.embed_texts([prefixed]))[0]

    # ── Index ────────────────────────────────────────────────────────
    async def index_chunks(self, chunks: List[Dict[str, Any]]) -> int:
        """
        Embeds and upserts all chunks. Returns number of indexed chunks.
        """
        from qdrant_client.models import PointStruct

        client = await self._get_client()
        texts = [c["content"] for c in chunks]
        embeddings = await self.embed_texts(texts)

        points = [
            PointStruct(
                id=str(uuid.uuid4()),
                vector=emb,
                payload={
                    "chunk_id": c["chunk_id"],
                    "document_id": c["document_id"],
                    "content": c["content"],
                    "page_number": c.get("page_number"),
                    "chunk_index": c["chunk_index"],
                    **c.get("metadata", {}),
                },
            )
            for c, emb in zip(chunks, embeddings)
        ]

        # Batch upsert in groups of 100
        batch_size = 100
        for i in range(0, len(points), batch_size):
            batch = points[i : i + batch_size]
            await client.upsert(
                collection_name=settings.QDRANT_COLLECTION_NAME,
                points=batch,
            )

        logger.info("Indexed chunks", document_id=chunks[0]["document_id"], count=len(chunks))
        return len(chunks)

    # ── Delete ───────────────────────────────────────────────────────
    async def delete_document(self, document_id: str) -> None:
        from qdrant_client.models import Filter, FieldCondition, MatchValue

        client = await self._get_client()
        await client.delete(
            collection_name=settings.QDRANT_COLLECTION_NAME,
            points_selector=Filter(
                must=[FieldCondition(key="document_id", match=MatchValue(value=document_id))]
            ),
        )
        logger.info("Deleted embeddings", document_id=document_id)

    # ── Search ───────────────────────────────────────────────────────
    async def semantic_search(
        self,
        query: str,
        top_k: int = settings.TOP_K_RETRIEVAL,
        filters: Optional[Dict[str, str]] = None,
        use_reranking: bool = True,
        final_top_k: int = settings.TOP_K_RERANKED,
    ) -> List[Dict[str, Any]]:
        """
        Two-stage retrieval:
          1. Dense vector search → top_k candidates
          2. Cross-encoder reranking → final_top_k results
        """
        from qdrant_client.models import Filter, FieldCondition, MatchValue

        client = await self._get_client()
        query_vector = await self.embed_query(query)

        # Build optional metadata filter
        qdrant_filter = None
        if filters:
            conditions = [
                FieldCondition(key=k, match=MatchValue(value=v))
                for k, v in filters.items()
                if v is not None
            ]
            if conditions:
                qdrant_filter = Filter(must=conditions)

        results = await client.search(
            collection_name=settings.QDRANT_COLLECTION_NAME,
            query_vector=query_vector,
            limit=top_k,
            query_filter=qdrant_filter,
            with_payload=True,
        )

        candidates = [
            {**r.payload, "score": r.score, "rerank_score": None}
            for r in results
        ]

        if not candidates:
            return []

        # Rerank
        if use_reranking and len(candidates) > 1:
            candidates = await self._rerank(query, candidates, final_top_k)

        return candidates[:final_top_k]

    async def _rerank(
        self,
        query: str,
        candidates: List[Dict[str, Any]],
        top_k: int,
    ) -> List[Dict[str, Any]]:
        loop = asyncio.get_event_loop()
        reranker = self._get_reranker()

        pairs = [(query, c["content"]) for c in candidates]
        scores = await loop.run_in_executor(
            None, lambda: reranker.predict(pairs).tolist()
        )

        for candidate, score in zip(candidates, scores):
            candidate["rerank_score"] = float(score)

        candidates.sort(key=lambda x: x["rerank_score"], reverse=True)
        return candidates

    # ── Context fetch ────────────────────────────────────────────────
    async def get_document_chunks(self, document_id: str) -> List[Dict[str, Any]]:
        from qdrant_client.models import Filter, FieldCondition, MatchValue

        client = await self._get_client()
        results, _ = await client.scroll(
            collection_name=settings.QDRANT_COLLECTION_NAME,
            scroll_filter=Filter(
                must=[FieldCondition(key="document_id", match=MatchValue(value=document_id))]
            ),
            limit=500,
            with_payload=True,
        )
        chunks = sorted(
            [{**r.payload, "score": 1.0, "rerank_score": None} for r in results],
            key=lambda x: x.get("chunk_index", 0),
        )
        return chunks


# Module-level singleton accessor
def get_vector_service() -> VectorService:
    return VectorService.get_instance()
