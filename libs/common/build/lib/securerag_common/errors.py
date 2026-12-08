"""Readable backend failures: turn opaque 500s into 503s that say what is wrong."""
from __future__ import annotations

import logging
from contextlib import contextmanager

import httpx
from fastapi import HTTPException, status
from qdrant_client.http.exceptions import ResponseHandlingException, UnexpectedResponse

log = logging.getLogger("securerag")


class ModelServerError(RuntimeError):
    """The model server (Ollama) answered with an error or could not be reached."""


class VectorStoreError(RuntimeError):
    """The vector store is reachable but misconfigured (for example a dimension mismatch)."""


@contextmanager
def backend_errors():
    """Map infrastructure failures to 503 with a message that names the failing component."""
    try:
        yield
    except ModelServerError as exc:
        log.exception("model server failure")
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, f"model server problem: {exc}") from None
    except VectorStoreError as exc:
        log.exception("vector store misconfiguration")
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, f"vector store problem: {exc}") from None
    except (ResponseHandlingException, UnexpectedResponse) as exc:
        log.exception("vector store failure")
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, f"vector store unreachable or rejected the request: {str(exc)[:200]}") from None
    except httpx.HTTPError as exc:
        log.exception("http failure")
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, f"backend unreachable ({type(exc).__name__}): {str(exc)[:200]}") from None
