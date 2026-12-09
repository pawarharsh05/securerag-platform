"""Qdrant access with mandatory per-tenant filtering.

Every read and write goes through this module so the tenant filter cannot be
forgotten by a caller. The tenant id always comes from a verified JWT.
"""
from __future__ import annotations

import os
import uuid
from typing import Any

from qdrant_client import QdrantClient, models

from .errors import VectorStoreError

COLLECTION = os.getenv("QDRANT_COLLECTION", "securerag_chunks")
_NAMESPACE = uuid.UUID("6f1c2f8e-3b1a-4c55-9a0e-5d3b7c1e2a10")
_client: QdrantClient | None = None


def get_client() -> QdrantClient:
    global _client
    if _client is None:
        url = os.getenv("QDRANT_URL", "http://qdrant:6333")
        if url == ":memory:":
            _client = QdrantClient(":memory:")
        else:
            _client = QdrantClient(url=url, api_key=os.getenv("QDRANT_API_KEY") or None, timeout=30)
    return _client


def set_client(client: QdrantClient | None) -> None:
    """Replace the shared client (used by tests and the offline eval gate)."""
    global _client
    _client = client


def _tenant_filter(tenant: str, doc_id: str | None = None) -> models.Filter:
    if not tenant:
        raise ValueError("tenant is required")
    must = [models.FieldCondition(key="tenant_id", match=models.MatchValue(value=tenant))]
    if doc_id is not None:
        must.append(models.FieldCondition(key="doc_id", match=models.MatchValue(value=doc_id)))
    return models.Filter(must=must)


def ensure_collection(client: QdrantClient, dim: int) -> None:
    if client.collection_exists(COLLECTION):
        params = client.get_collection(COLLECTION).config.params.vectors
        existing = getattr(params, "size", None)
        if existing is not None and existing != dim:
            raise VectorStoreError(
                f"collection '{COLLECTION}' stores {existing}-dimension vectors but the embedder produces {dim}; "
                "reset the vector store (docker compose down -v) after changing the embedding model"
            )
        return
    client.create_collection(
        COLLECTION,
        vectors_config=models.VectorParams(size=dim, distance=models.Distance.COSINE),
    )
    for field in ("tenant_id", "doc_id"):
        try:
            client.create_payload_index(COLLECTION, field, models.PayloadSchemaType.KEYWORD)
        except Exception:  # local/in-memory mode ignores payload indexes
            pass


def delete_document(client: QdrantClient, tenant: str, doc_id: str) -> None:
    client.delete(COLLECTION, points_selector=models.FilterSelector(filter=_tenant_filter(tenant, doc_id)))


def upsert_chunks(
    client: QdrantClient,
    tenant: str,
    doc_id: str,
    title: str,
    chunks: list[str],
    vectors: list[list[float]],
) -> int:
    points = [
        models.PointStruct(
            id=str(uuid.uuid5(_NAMESPACE, f"{tenant}:{doc_id}:{i}")),
            vector=vector,
            payload={"tenant_id": tenant, "doc_id": doc_id, "title": title, "chunk_index": i, "text": chunk},
        )
        for i, (chunk, vector) in enumerate(zip(chunks, vectors))
    ]
    if points:
        client.upsert(COLLECTION, points=points, wait=True)
    return len(points)


def search(client: QdrantClient, tenant: str, vector: list[float], limit: int = 4) -> list[dict[str, Any]]:
    if not client.collection_exists(COLLECTION):
        return []
    existing = getattr(client.get_collection(COLLECTION).config.params.vectors, "size", None)
    if existing is not None and existing != len(vector):
        raise VectorStoreError(
            f"collection '{COLLECTION}' stores {existing}-dimension vectors but the query embedding has {len(vector)}; "
            "reset the vector store (docker compose down -v) after changing the embedding model"
        )
    result = client.query_points(
        COLLECTION,
        query=vector,
        query_filter=_tenant_filter(tenant),
        limit=limit,
        with_payload=True,
    )
    return [{"score": float(p.score), **(p.payload or {})} for p in result.points]
