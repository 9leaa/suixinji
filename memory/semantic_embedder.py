"""HTTP neural embedder and Cross-Encoder reranker clients with LRU caching.

Fail-fast only: never silently falls back to offline hash vectors or switches model families.
"""

from __future__ import annotations

import json
import os
from typing import Any
from urllib import request as urllib_request

from core.inference_cache import InferenceCache

DEFAULT_EMBED_DIM = 1024
POOL_MODELS = {"embed": "BAAI/bge-m3", "rerank": "BAAI/bge-reranker-v2-m3"}


class NeuralUnavailable(RuntimeError):
    """Raised when the configured neural inference service fails or returns unexpected model output."""


class PluggableEmbedder:
    """HTTP client for the BGE-M3 neural embedding service (`POST /embed`)."""

    def __init__(
        self,
        *,
        embed_url: str | None = None,
        dimension: int = DEFAULT_EMBED_DIM,
        timeout_seconds: float = 30.0,
        lang: str = "auto",
    ) -> None:
        self.embed_url = (embed_url if embed_url is not None else os.getenv("TRACETODO_EMBED_URL", "")).strip().rstrip("/")
        self.dimension = int(dimension)
        self.timeout_seconds = float(timeout_seconds)
        self.lang = lang
        # 32 MiB of numeric payload per embedder at the configured dimension.
        self._cache = InferenceCache((32 << 20) // (8 * self.dimension))
        self.active_backend = "pending" if self.embed_url else "unconfigured"
        self.active_model = POOL_MODELS["embed"]

    @property
    def model_tag(self) -> str:
        return self.active_model

    def embed(self, text: str, *, is_query: bool = False) -> list[float]:
        return self.embed_batch([text], is_query=is_query)[0]

    def _call_http_embed(self, texts: list[str], *, is_query: bool) -> list[list[float]]:
        out: list[list[float]] = []
        chunk_size = 64
        for start in range(0, len(texts), chunk_size):
            chunk = texts[start : start + chunk_size]
            payload = json.dumps({"texts": chunk, "lang": self.lang, "is_query": is_query}).encode("utf-8")
            req = urllib_request.Request(
                f"{self.embed_url}/embed",
                data=payload,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib_request.urlopen(req, timeout=self.timeout_seconds) as resp:
                data: dict[str, Any] = json.loads(resp.read().decode("utf-8"))
            if (
                data.get("model") != self.active_model
                or len(data["vectors"]) != len(chunk)
                or any(len(v) != self.dimension for v in data["vectors"])
            ):
                raise NeuralUnavailable("embedding model or shape mismatch")
            self.active_backend = "gpu_neural"
            out.extend(data["vectors"])
        return out

    def embed_batch(self, texts: list[str], *, is_query: bool = False) -> list[list[float]]:
        if not texts:
            return []
        if not self.embed_url:
            raise NeuralUnavailable("embedding endpoint not configured")

        def predict(missing: list[str]) -> list[list[float]]:
            try:
                return self._call_http_embed(missing, is_query=is_query)
            except NeuralUnavailable:
                raise
            except Exception as exc:
                raise NeuralUnavailable("embedding unavailable") from exc

        try:
            result = self._cache.fetch(texts, predict, setting=is_query)
        except NeuralUnavailable:
            raise
        except (TypeError, ValueError, OverflowError) as exc:
            raise NeuralUnavailable("invalid embedding output") from exc
        if result is None:
            raise NeuralUnavailable("embedding unavailable")
        return result


class PluggableReranker:
    """HTTP client for the BGE-Reranker-v2-M3 Cross-Encoder service (`POST /rerank`)."""

    def __init__(
        self,
        *,
        rerank_url: str | None = None,
        timeout_seconds: float = 30.0,
    ) -> None:
        env_url = os.getenv("TRACETODO_RERANK_URL", "") or os.getenv("TRACETODO_EMBED_URL", "")
        self.rerank_url = (rerank_url if rerank_url is not None else env_url).strip().rstrip("/")
        self.timeout_seconds = float(timeout_seconds)
        self.active = False
        self.active_model = POOL_MODELS["rerank"]
        self._cache = InferenceCache(80_000)

    def score_pairs(self, query: str, documents: list[str]) -> tuple[list[float], list[float]] | None:
        """Returns `(sigmoid_probs, raw_logits)` aligned with `documents`."""
        if not documents:
            return None
        if not self.rerank_url:
            raise NeuralUnavailable("reranker endpoint not configured")

        def predict(missing: list[str]) -> list[tuple[float, float]]:
            req = urllib_request.Request(
                f"{self.rerank_url}/rerank",
                data=json.dumps({"query": query, "documents": missing}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib_request.urlopen(req, timeout=self.timeout_seconds) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            if (
                data.get("model") != self.active_model
                or len(data["scores"]) != len(missing)
                or len(data["logits"]) != len(missing)
            ):
                raise NeuralUnavailable("reranker model or shape mismatch")
            self.active = True
            return list(zip(data["scores"], data["logits"], strict=True))

        try:
            rows = self._cache.fetch(documents, predict, setting=None, query=query)
        except NeuralUnavailable:
            raise
        except Exception as exc:
            raise NeuralUnavailable("reranker unavailable") from exc
        if rows is None:
            raise NeuralUnavailable("reranker unavailable")
        return [p for p, _ in rows], [lg for _, lg in rows]
