"""LLM providers: a local Ollama model, or an offline `echo` provider for tests and CI."""
from __future__ import annotations

import os
from functools import lru_cache
from typing import Protocol

import httpx

from securerag_common.errors import ModelServerError


class LLM(Protocol):
    def chat(self, system: str, user: str) -> str: ...


class OllamaLLM:
    def __init__(self, base_url: str, model: str, timeout: float = 300.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout = timeout

    def chat(self, system: str, user: str) -> str:
        payload = {
            "model": self.model,
            "stream": False,
            "options": {"temperature": 0},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        }
        try:
            response = httpx.post(f"{self.base_url}/api/chat", json=payload, timeout=self.timeout)
        except httpx.HTTPError as exc:
            raise ModelServerError(f"cannot reach Ollama at {self.base_url} ({type(exc).__name__})") from exc
        if response.status_code != 200:
            raise ModelServerError(f"Ollama chat returned HTTP {response.status_code}: {response.text[:200]} (model '{self.model}' pulled?)")
        return response.json()["message"]["content"]


class EchoLLM:
    """Returns the first retrieved passage. Lets the whole pipeline run without a model."""

    def chat(self, system: str, user: str) -> str:
        start = user.find(">")
        end = user.find("</context>")
        passage = user[start + 1 : end].strip() if start != -1 and end != -1 else "no context"
        return f"Based on the knowledge base: {passage[:400]}"


@lru_cache(maxsize=1)
def get_llm() -> LLM:
    provider = os.getenv("LLM_PROVIDER", "ollama").lower()
    if provider == "echo":
        return EchoLLM()
    if provider == "ollama":
        return OllamaLLM(os.getenv("OLLAMA_URL", "http://localhost:11434"), os.getenv("LLM_MODEL", "llama3.2:3b"))
    raise RuntimeError(f"unknown LLM_PROVIDER: {provider}")
