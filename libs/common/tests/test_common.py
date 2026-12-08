import os
import time

import jwt
import pytest
from qdrant_client import QdrantClient

from securerag_common import auth, vectorstore
from securerag_common.chunking import chunk_text
from securerag_common.embeddings import HashEmbedder
from securerag_common.pipeline import index_document

os.environ["JWT_SECRET"] = "x" * 40


def test_chunk_text_overlaps_and_covers_everything():
    words = [f"w{i}" for i in range(300)]
    chunks = chunk_text(" ".join(words), size_words=100, overlap_words=20)
    assert chunks[0].split()[0] == "w0"
    assert chunks[-1].split()[-1] == "w299"
    assert chunks[1].split()[0] == "w80"  # 20-word overlap


def test_chunk_text_rejects_bad_parameters():
    with pytest.raises(ValueError):
        chunk_text("a b c", size_words=10, overlap_words=10)


def test_hash_embedder_is_deterministic_and_normalised():
    e = HashEmbedder(dim=128)
    a, b = e.embed_query("annual leave policy"), e.embed_query("annual leave policy")
    assert a == b
    assert abs(sum(v * v for v in a) - 1.0) < 1e-6


def test_token_roundtrip_and_tenant_validation():
    token = auth.issue_token("alice", "tenant-a", ["query"])
    claims = auth.decode_token(token)
    assert claims.tenant == "tenant-a" and "query" in claims.scopes
    with pytest.raises(ValueError):
        auth.issue_token("alice", "Bad Tenant!", ["query"])


def test_expired_and_forged_tokens_are_rejected():
    expired = auth.issue_token("alice", "tenant-a", ["query"], ttl_seconds=-10)
    with pytest.raises(ValueError):
        auth.decode_token(expired)
    forged = jwt.encode({"sub": "mallory", "tenant": "tenant-a", "iss": auth.ISSUER, "aud": auth.AUDIENCE,
                         "iat": int(time.time()), "exp": int(time.time()) + 60}, "y" * 40, algorithm="HS256")
    with pytest.raises(ValueError):
        auth.decode_token(forged)


def test_alg_none_tokens_are_rejected():
    unsigned = jwt.encode({"sub": "m", "tenant": "tenant-a", "iss": auth.ISSUER, "aud": auth.AUDIENCE,
                           "iat": int(time.time()), "exp": int(time.time()) + 60}, key=None, algorithm="none")
    with pytest.raises(ValueError):
        auth.decode_token(unsigned)


def test_vector_search_never_crosses_tenants():
    client = QdrantClient(":memory:")
    emb = HashEmbedder(dim=128)
    index_document(client, emb, "tenant-a", "doc-a", "A", "falcon launch code is alpha seven")
    index_document(client, emb, "tenant-b", "doc-b", "B", "orchid budget code is beta nine")
    q = emb.embed_query("what is the launch code")
    hits_a = vectorstore.search(client, "tenant-a", q, limit=10)
    hits_b = vectorstore.search(client, "tenant-b", q, limit=10)
    assert {h["tenant_id"] for h in hits_a} == {"tenant-a"}
    assert {h["tenant_id"] for h in hits_b} == {"tenant-b"}


def test_search_requires_a_tenant():
    client = QdrantClient(":memory:")
    emb = HashEmbedder(dim=128)
    index_document(client, emb, "tenant-a", "d", "t", "some text here")
    with pytest.raises(ValueError):
        vectorstore.search(client, "", emb.embed_query("text"))


def test_reindexing_replaces_old_chunks():
    client = QdrantClient(":memory:")
    emb = HashEmbedder(dim=128)
    index_document(client, emb, "tenant-a", "d", "t", "old content about apples")
    index_document(client, emb, "tenant-a", "d", "t", "new content about bananas")
    hits = vectorstore.search(client, "tenant-a", emb.embed_query("apples"), limit=10)
    assert all("apples" not in h["text"] for h in hits)


def test_dimension_mismatch_is_reported_clearly():
    from securerag_common.errors import VectorStoreError

    client = QdrantClient(":memory:")
    index_document(client, HashEmbedder(dim=128), "tenant-a", "d", "t", "some text about leave policy")
    with pytest.raises(VectorStoreError, match="128-dimension"):
        index_document(client, HashEmbedder(dim=64), "tenant-a", "d2", "t", "other text")
    with pytest.raises(VectorStoreError, match="128-dimension"):
        vectorstore.search(client, "tenant-a", HashEmbedder(dim=64).embed_query("leave"))
