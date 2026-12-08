"""API gateway: login, JWT verification, rate limiting and request forwarding."""
import hmac
import os
import threading
import time
import uuid

import httpx
from fastapi import Depends, FastAPI, HTTPException, Request, Response, status
from fastapi.responses import JSONResponse
from prometheus_client import Counter
from prometheus_fastapi_instrumentator import Instrumentator
from pydantic import BaseModel, Field

from securerag_common.auth import Claims, issue_token, require_scope

app = FastAPI(title="api-gateway", version="0.1.0")
Instrumentator().instrument(app).expose(app, include_in_schema=False)

RATE_LIMITED = Counter("gateway_rate_limited_total", "Requests rejected by the rate limiter")
LOGIN_FAILURES = Counter("gateway_login_failures_total", "Failed login attempts")
MAX_BODY_BYTES = int(os.getenv("MAX_BODY_BYTES", "1000000"))


def _urls() -> tuple[str, str]:
    return os.getenv("INGEST_URL", "http://ingest:8080"), os.getenv("RAG_URL", "http://rag:8080")


def make_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(timeout=float(os.getenv("UPSTREAM_TIMEOUT", "300")))


# ---------- demo identity provider (replace with OIDC/Keycloak in production) ----------
def load_users() -> dict[str, tuple[str, str, list[str]]]:
    """DEMO_USERS format: user:password:tenant:scope+scope,user2:..."""
    users: dict[str, tuple[str, str, list[str]]] = {}
    for entry in filter(None, os.getenv("DEMO_USERS", "").split(",")):
        username, password, tenant, scopes = entry.split(":")
        users[username] = (password, tenant, scopes.split("+"))
    return users


class LoginIn(BaseModel):
    username: str = Field(max_length=64)
    password: str = Field(max_length=128)


# ---------- rate limiting: in-memory token bucket per subject ----------
class TokenBucket:
    def __init__(self, per_minute: int) -> None:
        self.capacity = float(per_minute)
        self.rate = per_minute / 60.0
        self._state: dict[str, tuple[float, float]] = {}
        self._lock = threading.Lock()

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        with self._lock:
            tokens, last = self._state.get(key, (self.capacity, now))
            tokens = min(self.capacity, tokens + (now - last) * self.rate)
            if tokens < 1:
                self._state[key] = (tokens, now)
                return False
            self._state[key] = (tokens - 1, now)
            return True


_bucket: TokenBucket | None = None


def limiter() -> TokenBucket:
    global _bucket
    if _bucket is None:
        _bucket = TokenBucket(int(os.getenv("RATE_LIMIT_PER_MIN", "30")))
    return _bucket


def reset_limiter() -> None:
    global _bucket
    _bucket = None


def enforce_rate_limit(claims: Claims, bucket: TokenBucket) -> None:
    if not bucket.allow(f"{claims.tenant}:{claims.subject}"):
        RATE_LIMITED.inc()
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "rate limit exceeded", headers={"Retry-After": "5"})


def ingest_claims(claims: Claims = Depends(require_scope("ingest")), bucket: TokenBucket = Depends(limiter)) -> Claims:
    enforce_rate_limit(claims, bucket)
    return claims


def query_claims(claims: Claims = Depends(require_scope("query")), bucket: TokenBucket = Depends(limiter)) -> Claims:
    enforce_rate_limit(claims, bucket)
    return claims


@app.middleware("http")
async def hardening(request: Request, call_next):
    length = request.headers.get("content-length")
    if length and length.isdigit() and int(length) > MAX_BODY_BYTES:
        return JSONResponse({"detail": "request body too large"}, status_code=413)
    request_id = request.headers.get("x-request-id") or str(uuid.uuid4())
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Cache-Control"] = "no-store"
    return response


async def forward(method: str, url: str, request: Request, body: bytes | None = None) -> Response:
    headers = {"authorization": request.headers["authorization"], "content-type": "application/json"}
    if rid := request.headers.get("x-request-id"):
        headers["x-request-id"] = rid
    try:
        async with make_client() as client:
            upstream = await client.request(method, url, content=body, headers=headers)
    except httpx.HTTPError:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "upstream unavailable") from None
    return Response(content=upstream.content, status_code=upstream.status_code, media_type=upstream.headers.get("content-type"))


@app.get("/healthz")
def healthz() -> dict:
    return {"status": "ok"}


@app.post("/auth/token")
def login(body: LoginIn) -> dict:
    users = load_users()
    record = users.get(body.username)
    # Compare against a dummy value for unknown users so timing does not reveal valid usernames.
    expected = record[0] if record else "x" * 16
    ok = hmac.compare_digest(body.password.encode(), expected.encode()) and record is not None
    if not ok:
        LOGIN_FAILURES.inc()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid credentials")
    _, tenant, scopes = record
    return {"access_token": issue_token(body.username, tenant, scopes), "token_type": "bearer", "expires_in": 3600}


@app.post("/v1/documents")
async def upload_document(request: Request, _: Claims = Depends(ingest_claims)) -> Response:
    ingest_url, _rag = _urls()
    return await forward("POST", f"{ingest_url}/v1/documents", request, await request.body())


@app.delete("/v1/documents/{doc_id}")
async def delete_document(doc_id: str, request: Request, _: Claims = Depends(ingest_claims)) -> Response:
    ingest_url, _rag = _urls()
    return await forward("DELETE", f"{ingest_url}/v1/documents/{doc_id}", request)


@app.post("/v1/query")
async def query(request: Request, _: Claims = Depends(query_claims)) -> Response:
    _ingest, rag_url = _urls()
    return await forward("POST", f"{rag_url}/v1/query", request, await request.body())
