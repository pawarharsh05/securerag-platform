"""One indexing code path, used by the ingest service and the offline eval gate."""
from __future__ import annotations

from qdrant_client import QdrantClient

from . import vectorstore
from .chunking import chunk_text
from .embeddings import Embedder


def index_document(
    client: QdrantClient,
    embedder: Embedder,
    tenant: str,
    doc_id: str,
    title: str,
    text: str,
) -> int:
    chunks = chunk_text(text)
    if not chunks:
        return 0
    vectors = embedder.embed_documents(chunks)
    vectorstore.ensure_collection(client, embedder.dim)
    # Re-ingesting a document replaces its old chunks (idempotent).
    vectorstore.delete_document(client, tenant, doc_id)
    return vectorstore.upsert_chunks(client, tenant, doc_id, title, chunks, vectors)
