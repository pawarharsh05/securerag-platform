"""Embedding providers.

* `ollama` - real embeddings from a local Ollama server (default for running the platform).
* `hash`   - deterministic hashing-trick embeddings. Used by unit tests and the CI
             retrieval gate so they run offline, without any model download.
"""
from __future__ import annotations

import hashlib
import math
import os
import re
from functools import lru_cache
from typing import Protocol

import httpx

from .errors import ModelServerError

_TOKEN = re.compile(r"[a-z0-9]+")
_STOP = frozenset(
    "a an and are as at be by can do does for from how i in is it its of on or our that the "
    "their there this to was we what when where which who will with you your".split()
)


class Embedder(Protocol):
    dim: int

    def embed_documents(self, texts: list[str]) -> list[list[float]]: ...

    def embed_query(self, text: str) -> list[float]: ...


def _stem(word: str) -> str:
    for suffix in ("ing", "ed", "es", "s"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 3:
            return word[: -len(suffix)]
    return word


class HashEmbedder:
    def __init__(self, dim: int = 512) -> None:
        self.dim = dim

    def _features(self, text: str) -> list[tuple[str, float]]:
        tokens = [_stem(t) for t in _TOKEN.findall(text.lower()) if t not in _STOP]
        feats = [(t, 1.0) for t in tokens]
        feats += [(f"{a}_{b}", 0.5) for a, b in zip(tokens, tokens[1:])]
        return feats

    def _embed(self, text: str) -> list[float]:
        vec = [0.0] * self.dim
        for feature, weight in self._features(text):
            # Feature hashing for bucketing only (not a security use); SHA-256 keeps static analysers quiet.
            digest = int(hashlib.sha256(feature.encode()).hexdigest(), 16)
            sign = 1.0 if (digest >> 64) & 1 else -1.0
            vec[digest % self.dim] += sign * weight
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [v / norm for v in vec]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._embed(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._embed(text)


class OllamaEmbedder:
    def __init__(self, base_url: str, model: str, dim: int, timeout: float = 120.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.dim = dim
        self.timeout = timeout

    def _embed(self, texts: list[str], prefix: str) -> list[list[float]]:
        # nomic-embed-text expects task prefixes for best retrieval quality.
        payload = {"model": self.model, "input": [prefix + t for t in texts]}
        try:
            response = httpx.post(f"{self.base_url}/api/embed", json=payload, timeout=self.timeout)
        except httpx.HTTPError as exc:
            raise ModelServerError(f"cannot reach Ollama at {self.base_url} ({type(exc).__name__}); is it running and listening for Docker?") from exc
        if response.status_code != 200:
            raise ModelServerError(f"Ollama embed returned HTTP {response.status_code}: {response.text[:200]} (model '{self.model}' pulled?)")
        vectors = response.json()["embeddings"]
        if len(vectors) != len(texts) or any(len(v) != self.dim for v in vectors):
            raise ModelServerError(f"embedding size {len(vectors[0]) if vectors else 0} does not match EMBED_DIM={self.dim}")
        return vectors

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self._embed(texts, os.getenv("EMBED_DOC_PREFIX", "search_document: "))

    def embed_query(self, text: str) -> list[float]:
        return self._embed([text], os.getenv("EMBED_QUERY_PREFIX", "search_query: "))[0]


@lru_cache(maxsize=1)
def get_embedder() -> Embedder:
    provider = os.getenv("EMBED_PROVIDER", "ollama").lower()
    if provider == "hash":
        return HashEmbedder(dim=int(os.getenv("EMBED_DIM", "512")))
    if provider == "ollama":
        return OllamaEmbedder(
            base_url=os.getenv("OLLAMA_URL", "http://localhost:11434"),
            model=os.getenv("EMBED_MODEL", "nomic-embed-text"),
            dim=int(os.getenv("EMBED_DIM", "768")),
        )
    raise RuntimeError(f"unknown EMBED_PROVIDER: {provider}")
