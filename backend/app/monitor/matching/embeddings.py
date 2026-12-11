"""Embedding providers behind one interface.

- `ngram` (default): hashed character 3/4-grams of the *normalized* title. No model download, deterministic,
  and strong here because normalization already maps all languages to one vocabulary.
- `e5`: intfloat/multilingual-e5-small via sentence-transformers (pip install -r requirements-ml.txt).
- `ollama`: any embedding model served by Ollama (e.g. `nomic-embed-text`, `bge-m3`).

Select with EMBEDDINGS_PROVIDER. Vectors are L2-normalized, so cosine similarity = dot product.
"""
from __future__ import annotations

import hashlib
import json
import os
import urllib.request
from functools import lru_cache

import numpy as np

from .normalize import normalize

DIM = 512


class EmbeddingProvider:
    name = "base"
    dim = DIM

    def embed(self, texts: list[str]) -> np.ndarray:  # pragma: no cover
        raise NotImplementedError


def _l2(m: np.ndarray) -> np.ndarray:
    n = np.linalg.norm(m, axis=1, keepdims=True)
    n[n == 0] = 1
    return m / n


def _fit_dim(m: np.ndarray, dim: int = DIM) -> np.ndarray:
    """Fold or pad any model's vectors to DIM so they fit the pgvector column."""
    if m.shape[1] == dim:
        return m
    if m.shape[1] > dim:
        out = np.zeros((m.shape[0], dim), dtype=np.float32)
        for i in range(0, m.shape[1], dim):
            chunk = m[:, i:i + dim]
            out[:, :chunk.shape[1]] += chunk
        return out
    return np.pad(m, ((0, 0), (0, dim - m.shape[1])))


class NgramEmbeddings(EmbeddingProvider):
    name = "ngram"

    def _vec(self, text: str) -> np.ndarray:
        v = np.zeros(DIM, dtype=np.float32)
        s = f" {normalize(text)} "
        for n in (3, 4):
            for i in range(len(s) - n + 1):
                h = int.from_bytes(hashlib.blake2b(s[i:i + n].encode(), digest_size=8).digest(), "little")
                v[h % DIM] += 1.0 if (h >> 63) & 1 else -1.0  # signed hashing reduces collision bias
        for tok in s.split():  # whole tokens weigh more than fragments
            h = int.from_bytes(hashlib.blake2b(("tok:" + tok).encode(), digest_size=8).digest(), "little")
            v[h % DIM] += 2.0
        return v

    def embed(self, texts):
        return _l2(np.stack([self._vec(t) for t in texts])) if texts else np.zeros((0, DIM), np.float32)


class E5Embeddings(EmbeddingProvider):
    name = "e5"

    def __init__(self, model: str | None = None):
        from sentence_transformers import SentenceTransformer  # optional dependency

        self.model = SentenceTransformer(model or os.getenv("E5_MODEL", "intfloat/multilingual-e5-small"))

    def embed(self, texts):
        # e5 expects a task prefix; titles are short "passages". Normalized text helps across scripts.
        vecs = self.model.encode([f"passage: {t} | {normalize(t)}" for t in texts], normalize_embeddings=True)
        return _l2(_fit_dim(np.asarray(vecs, dtype=np.float32)))


class OllamaEmbeddings(EmbeddingProvider):
    name = "ollama"

    def __init__(self):
        self.base = os.getenv("OLLAMA_BASE_URL", "http://host.docker.internal:11434").rstrip("/")
        self.model = os.getenv("OLLAMA_EMBED_MODEL", "bge-m3")

    def embed(self, texts):
        body = json.dumps({"model": self.model, "input": [f"{t} | {normalize(t)}" for t in texts]}).encode()
        req = urllib.request.Request(f"{self.base}/api/embed", data=body, headers={"content-type": "application/json"})
        with urllib.request.urlopen(req, timeout=60) as r:
            vecs = json.loads(r.read())["embeddings"]
        return _l2(_fit_dim(np.asarray(vecs, dtype=np.float32)))


@lru_cache
def get_embeddings() -> EmbeddingProvider:
    name = os.getenv("EMBEDDINGS_PROVIDER", "ngram").lower()
    try:
        if name == "e5":
            return E5Embeddings()
        if name == "ollama":
            return OllamaEmbeddings()
    except Exception:  # noqa: BLE001 — missing optional dependency or model: fall back, never crash ingestion
        pass
    return NgramEmbeddings()
