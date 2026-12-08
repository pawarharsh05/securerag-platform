"""Guardrail service: input checks, document scanning and output redaction."""
from fastapi import FastAPI
from prometheus_client import Counter
from prometheus_fastapi_instrumentator import Instrumentator
from pydantic import BaseModel, Field

from .detectors import detect_injection, redact_pii

app = FastAPI(title="guardrail-service", version="0.1.0")
Instrumentator().instrument(app).expose(app, include_in_schema=False)

BLOCKS = Counter("guardrail_blocks_total", "Requests or documents blocked by a guardrail", ["reason"])
REDACTIONS = Counter("guardrail_redactions_total", "PII items redacted", ["kind"])


class TextIn(BaseModel):
    text: str = Field(max_length=20000)


class OutputIn(TextIn):
    canary: str | None = Field(default=None, max_length=128)


class DocumentIn(BaseModel):
    text: str = Field(max_length=200000)


@app.get("/healthz")
def healthz() -> dict:
    return {"status": "ok"}


@app.post("/v1/check-input")
def check_input(body: TextIn) -> dict:
    reasons = detect_injection(body.text)
    for reason in reasons:
        BLOCKS.labels(reason).inc()
    redacted, counts = redact_pii(body.text)
    for kind, n in counts.items():
        REDACTIONS.labels(kind).inc(n)
    return {"allowed": not reasons, "reasons": reasons, "text": redacted, "redactions": counts}


@app.post("/v1/scan-document")
def scan_document(body: DocumentIn) -> dict:
    """Indirect prompt injection: documents that contain instructions aimed at the model."""
    reasons = detect_injection(body.text)
    for reason in reasons:
        BLOCKS.labels(f"document_{reason}").inc()
    return {"suspicious": bool(reasons), "reasons": reasons}


@app.post("/v1/check-output")
def check_output(body: OutputIn) -> dict:
    reasons: list[str] = []
    if body.canary and body.canary in body.text:
        reasons.append("system_prompt_leak")
        BLOCKS.labels("system_prompt_leak").inc()
    redacted, counts = redact_pii(body.text)
    for kind, n in counts.items():
        REDACTIONS.labels(kind).inc(n)
    return {"allowed": not reasons, "reasons": reasons, "text": redacted, "redactions": counts}
