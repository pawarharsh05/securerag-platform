import os

import pytest
from fastapi.testclient import TestClient
from qdrant_client import QdrantClient

os.environ["JWT_SECRET"] = "x" * 40

from app import main  # noqa: E402
from securerag_common import auth, vectorstore  # noqa: E402
from securerag_common.embeddings import HashEmbedder  # noqa: E402
from securerag_common.guardrail_client import GuardrailUnavailable  # noqa: E402


class FakeGuardrail:
    def __init__(self, suspicious=False, down=False):
        self.suspicious, self.down = suspicious, down

    def scan_document(self, text):
        if self.down:
            raise GuardrailUnavailable("down")
        return {"suspicious": self.suspicious, "reasons": ["override_instructions"] if self.suspicious else []}


@pytest.fixture
def setup():
    qdrant = QdrantClient(":memory:")
    vectorstore.set_client(qdrant)
    main.app.dependency_overrides[main.embedder_dep] = lambda: HashEmbedder(dim=128)
    main.app.dependency_overrides[main.guardrail_dep] = lambda: FakeGuardrail()
    yield qdrant
    main.app.dependency_overrides.clear()
    vectorstore.set_client(None)


def headers(tenant="tenant-a", scopes=("ingest", "query")):
    return {"Authorization": f"Bearer {auth.issue_token('alice', tenant, list(scopes))}"}


def doc(**kw):
    return {"doc_id": "handbook", "title": "Handbook", "text": "Employees receive twenty four days of annual leave.", **kw}


def test_ingest_stores_chunks_for_the_callers_tenant(setup):
    client = TestClient(main.app)
    r = client.post("/v1/documents", json=doc(), headers=headers("tenant-a"))
    assert r.status_code == 201 and r.json()["chunks"] >= 1
    hits = vectorstore.search(setup, "tenant-a", HashEmbedder(128).embed_query("annual leave"))
    assert hits and hits[0]["tenant_id"] == "tenant-a"
    assert vectorstore.search(setup, "tenant-b", HashEmbedder(128).embed_query("annual leave")) == []


def test_tenant_in_body_is_ignored(setup):
    client = TestClient(main.app)
    client.post("/v1/documents", json=doc(tenant_id="tenant-b"), headers=headers("tenant-a"))
    assert vectorstore.search(setup, "tenant-b", HashEmbedder(128).embed_query("annual leave")) == []


def test_missing_token_and_missing_scope(setup):
    client = TestClient(main.app)
    assert client.post("/v1/documents", json=doc()).status_code == 401
    assert client.post("/v1/documents", json=doc(), headers=headers(scopes=("query",))).status_code == 403


def test_suspicious_document_is_quarantined(setup):
    main.app.dependency_overrides[main.guardrail_dep] = lambda: FakeGuardrail(suspicious=True)
    r = TestClient(main.app).post("/v1/documents", json=doc(), headers=headers())
    assert r.status_code == 422


def test_fails_closed_when_guardrail_is_down(setup):
    main.app.dependency_overrides[main.guardrail_dep] = lambda: FakeGuardrail(down=True)
    r = TestClient(main.app).post("/v1/documents", json=doc(), headers=headers())
    assert r.status_code == 503


def test_invalid_doc_id_is_rejected(setup):
    r = TestClient(main.app).post("/v1/documents", json=doc(doc_id="../etc/passwd"), headers=headers())
    assert r.status_code == 422


def test_delete_only_removes_own_tenants_document(setup):
    client = TestClient(main.app)
    client.post("/v1/documents", json=doc(), headers=headers("tenant-a"))
    client.post("/v1/documents", json=doc(), headers=headers("tenant-b"))
    assert client.delete("/v1/documents/handbook", headers=headers("tenant-a")).status_code == 204
    q = HashEmbedder(128).embed_query("annual leave")
    assert vectorstore.search(setup, "tenant-a", q) == []
    assert vectorstore.search(setup, "tenant-b", q) != []


def test_model_server_failure_is_a_readable_503(setup):
    from securerag_common.errors import ModelServerError

    class DownEmbedder:
        dim = 128

        def embed_documents(self, texts):
            raise ModelServerError("cannot reach Ollama at http://host.docker.internal:11434")

    main.app.dependency_overrides[main.embedder_dep] = lambda: DownEmbedder()
    r = TestClient(main.app).post("/v1/documents", json=doc(), headers=headers())
    assert r.status_code == 503 and "model server problem" in r.json()["detail"]
