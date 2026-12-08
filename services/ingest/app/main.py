"""Ingest service: validates, chunks, embeds and stores documents per tenant."""
from fastapi import Depends, FastAPI, HTTPException, status
from prometheus_client import Counter
from prometheus_fastapi_instrumentator import Instrumentator
from pydantic import BaseModel, Field
from qdrant_client import QdrantClient

from securerag_common import vectorstore
from securerag_common.auth import Claims, require_scope
from securerag_common.errors import backend_errors
from securerag_common.embeddings import Embedder, get_embedder
from securerag_common.guardrail_client import GuardrailClient, GuardrailUnavailable
from securerag_common.pipeline import index_document

app = FastAPI(title="ingest-service", version="0.1.0")
Instrumentator().instrument(app).expose(app, include_in_schema=False)

QUARANTINED = Counter("ingest_quarantined_documents_total", "Documents rejected as suspicious")
_guardrail: GuardrailClient | None = None


def guardrail_dep() -> GuardrailClient:
    global _guardrail
    if _guardrail is None:
        _guardrail = GuardrailClient()
    return _guardrail


def embedder_dep() -> Embedder:
    return get_embedder()


def qdrant_dep() -> QdrantClient:
    return vectorstore.get_client()


class DocumentIn(BaseModel):
    doc_id: str = Field(pattern=r"^[A-Za-z0-9._-]{1,64}$")
    title: str = Field(min_length=1, max_length=200)
    text: str = Field(min_length=1, max_length=200000)


@app.get("/healthz")
def healthz() -> dict:
    return {"status": "ok"}


@app.post("/v1/documents", status_code=status.HTTP_201_CREATED)
def ingest_document(
    doc: DocumentIn,
    claims: Claims = Depends(require_scope("ingest")),
    guardrail: GuardrailClient = Depends(guardrail_dep),
    embedder: Embedder = Depends(embedder_dep),
    client: QdrantClient = Depends(qdrant_dep),
) -> dict:
    try:
        scan = guardrail.scan_document(doc.text)
    except GuardrailUnavailable:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "guardrail unavailable") from None
    if scan["suspicious"]:
        QUARANTINED.inc()
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            {"message": "document quarantined: contains instructions aimed at the model", "reasons": scan["reasons"]},
        )
    # The tenant always comes from the verified token, never from the request body.
    with backend_errors():
        chunks = index_document(client, embedder, claims.tenant, doc.doc_id, doc.title, doc.text)
    return {"doc_id": doc.doc_id, "chunks": chunks}


@app.delete("/v1/documents/{doc_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(
    doc_id: str,
    claims: Claims = Depends(require_scope("ingest")),
    client: QdrantClient = Depends(qdrant_dep),
) -> None:
    if client.collection_exists(vectorstore.COLLECTION):
        vectorstore.delete_document(client, claims.tenant, doc_id)
