import json
import os

import httpx
import pytest
from fastapi.testclient import TestClient

os.environ["JWT_SECRET"] = "x" * 40
os.environ["DEMO_USERS"] = "alice:alice-pw:tenant-a:ingest+query,bob:bob-pw:tenant-b:query"
os.environ["RATE_LIMIT_PER_MIN"] = "5"

from app import main  # noqa: E402
from securerag_common import auth  # noqa: E402

CALLS = []


def upstream(request: httpx.Request) -> httpx.Response:
    CALLS.append((request.method, str(request.url), request.headers.get("authorization")))
    return httpx.Response(200, json={"ok": True})


@pytest.fixture
def client(monkeypatch):
    CALLS.clear()
    main.reset_limiter()
    monkeypatch.setattr(main, "make_client", lambda: httpx.AsyncClient(transport=httpx.MockTransport(upstream)))
    return TestClient(main.app)


def login(client, user="alice", pw="alice-pw"):
    return client.post("/auth/token", json={"username": user, "password": pw})


def bearer(client, user="alice", pw="alice-pw"):
    return {"Authorization": f"Bearer {login(client, user, pw).json()['access_token']}"}


def test_login_success_and_claims(client):
    claims = auth.decode_token(login(client).json()["access_token"])
    assert claims.tenant == "tenant-a" and claims.scopes == {"ingest", "query"}


def test_login_failures_are_uniform(client):
    assert login(client, "alice", "wrong").status_code == 401
    assert login(client, "nobody", "whatever").status_code == 401


def test_query_is_forwarded_with_the_callers_token(client):
    headers = bearer(client)
    r = client.post("/v1/query", json={"question": "hello there"}, headers=headers)
    assert r.status_code == 200
    method, url, authz = CALLS[-1]
    assert url.endswith("/v1/query") and authz == headers["Authorization"]


def test_unauthenticated_requests_never_reach_upstream(client):
    assert client.post("/v1/query", json={"question": "hello there"}).status_code == 401
    assert CALLS == []


def test_scope_enforcement_at_the_gateway(client):
    headers = bearer(client, "bob", "bob-pw")  # bob only has the query scope
    r = client.post("/v1/documents", json={"doc_id": "d", "title": "t", "text": "x"}, headers=headers)
    assert r.status_code == 403 and CALLS == []


def test_rate_limit_returns_429(client):
    headers = bearer(client)
    codes = [client.post("/v1/query", json={"question": "hello there"}, headers=headers).status_code for _ in range(8)]
    assert codes[:5] == [200] * 5 and 429 in codes[5:]


def test_oversized_body_is_rejected(client):
    r = client.post("/auth/token", content=b"x" * 10, headers={"content-length": str(5_000_000), "content-type": "application/json"})
    assert r.status_code == 413


def test_security_headers_present(client):
    r = client.get("/healthz")
    assert r.headers["x-content-type-options"] == "nosniff" and "x-request-id" in r.headers
