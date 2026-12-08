"""HTTP client for the guardrail service. Fails closed: if it is unreachable, callers must reject."""
from __future__ import annotations

import os

import httpx


class GuardrailUnavailable(RuntimeError):
    pass


class GuardrailClient:
    def __init__(self, base_url: str | None = None, timeout: float = 5.0, transport: httpx.BaseTransport | None = None):
        self.base_url = (base_url or os.getenv("GUARDRAIL_URL", "http://guardrail:8080")).rstrip("/")
        self._http = httpx.Client(timeout=timeout, transport=transport)

    def _post(self, path: str, payload: dict) -> dict:
        try:
            response = self._http.post(f"{self.base_url}{path}", json=payload)
            response.raise_for_status()
            return response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise GuardrailUnavailable(str(exc)) from exc

    def check_input(self, text: str) -> dict:
        return self._post("/v1/check-input", {"text": text})

    def scan_document(self, text: str) -> dict:
        return self._post("/v1/scan-document", {"text": text})

    def check_output(self, text: str, canary: str | None = None) -> dict:
        return self._post("/v1/check-output", {"text": text, "canary": canary})
