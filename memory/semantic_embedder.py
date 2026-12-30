"""Pluggable neural/API/offline embedder and Cross-Encoder reranker clients with LRU caching."""

from __future__ import annotations

import json
import os
from typing import Any
from urllib import request as urllib_request

from core.inference_cache import InferenceCache
from memory.fts_tokenizer import SemanticHashEmbedder

DEFAULT_EMBED_DIM = 1024
POOL_MODELS = {"embed": "BAAI/bge-m3", "rerank": "BAAI/bge-reranker-v2-m3"}


class NeuralUnavailable(RuntimeError):
    """A distributed request cannot silently switch model families."""



def _load_provider_json(path: str | None = None) -> dict[str, Any]:
    p = (path or os.getenv("MEMORY_PROVIDER_JSON", "")).strip()
    if not p or not os.path.exists(p):
        return {}
    try:
        with open(p, "r", encoding="utf-8") as f:
            return dict(json.load(f) or {})
    except Exception:
        return {}


class PluggableEmbedder:
    """Supports:
    1) Local/Remote GPU neural HTTP server (`TRACETODO_EMBED_URL`, e.g. BAAI/bge-m3 on RTX 4090)
    2) OpenAI-compatible Embeddings API (`MEMORY_EMBED_API_BASE` + `MEMORY_EMBED_API_KEY`, e.g. DashScope text-embedding-v3)
    3) Zero-network deterministic `SemanticHashEmbedder` fallback (for fast offline unit tests)
    """

    def __init__(
        self,
        *,
        embed_url: str | None = None,
        api_base: str | None = None,
        api_key: str | None = None,
        api_model: str | None = None,
        dimension: int = DEFAULT_EMBED_DIM,
        timeout_seconds: float = 30.0,
        lang: str = "auto",
    ) -> None:
        cfg = _load_provider_json()
        self.embed_url = (embed_url if embed_url is not None else os.getenv("TRACETODO_EMBED_URL", "")).strip().rstrip("/")
        self.api_base = (
            api_base
            if api_base is not None
            else os.getenv("MEMORY_EMBED_API_BASE", cfg.get("openai_base_url", "") if os.getenv("MEMORY_USE_API_EMBED") == "1" else "")
        ).strip().rstrip("/")
        self.api_key = (
            api_key
            if api_key is not None
            else os.getenv("MEMORY_EMBED_API_KEY", cfg.get("openai_api_key", "") if self.api_base else "")
        ).strip()
        self.api_model = (
            api_model
            if api_model is not None
            else os.getenv("MEMORY_EMBED_MODEL", cfg.get("embedding_model", "text-embedding-v3"))
        ).strip()
        self.dimension = int(dimension)
        self.timeout_seconds = float(timeout_seconds)
        self.lang = lang
        self._fallback = SemanticHashEmbedder(dimension=self.dimension)
        # 32 MiB of numeric payload per embedder at the configured dimension.
        self._cache = InferenceCache((32 << 20) // (8 * self.dimension))
        self.active_backend = "offline_hash"
        self.active_model = "offline-semantic-hash-1024"
        if self.embed_url and os.getenv("TRACETODO_DISTRIBUTED") == "1":
            # Enqueuing work only requires the model identity. Validate the
            # configured service on each response, including the first one.
            self.active_backend = "pending"
            self.active_model = POOL_MODELS["embed"]
        elif self.embed_url:
            self._probe()
        elif self.api_base and self.api_key:
            self.active_backend = "api_neural"
            self.active_model = self.api_model

    @property
    def model_tag(self) -> str:
        return self.active_model

    def _probe(self) -> None:
        try:
            req = urllib_request.Request(f"{self.embed_url}/health", method="GET")
            with urllib_request.urlopen(req, timeout=3.0) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                if data.get("status") == "ok":
                    self.active_backend = "gpu_neural"
                    self.active_model = str(data.get("embed_model") or data.get("zh_model") or "bge-m3")
        except Exception:
            if self.api_base and self.api_key:
                self.active_backend = "api_neural"
                self.active_model = self.api_model
            else:
                self.active_backend = "offline_hash"
                self.active_model = "offline-semantic-hash-1024"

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
            if os.getenv("TRACETODO_DISTRIBUTED") == "1" and (
                data.get("model") != self.active_model or len(data["vectors"]) != len(chunk)
                or any(len(v) != self.dimension for v in data["vectors"])
            ):
                raise NeuralUnavailable("embedding model or shape mismatch")
            self.active_backend = "gpu_neural"
            self.active_model = str(data.get("model") or self.active_model)
            out.extend(data["vectors"])
        return out

    def _call_api_embed(self, texts: list[str]) -> list[list[float]]:
        out: list[list[float]] = []
        # DashScope text-embedding-v3 accepts up to 10 texts per call
        chunk_size = 10
        for start in range(0, len(texts), chunk_size):
            chunk = [t if t.strip() else " " for t in texts[start : start + chunk_size]]
            payload = json.dumps(
                {"model": self.api_model, "input": chunk, "dimensions": self.dimension}
            ).encode("utf-8")
            req = urllib_request.Request(
                f"{self.api_base}/embeddings",
                data=payload,
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                },
                method="POST",
            )
            with urllib_request.urlopen(req, timeout=self.timeout_seconds) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            ordered = sorted(data["data"], key=lambda item: int(item["index"]))
            self.active_backend = "api_neural"
            self.active_model = self.api_model
            out.extend([item["embedding"] for item in ordered])
        return out

    def embed_batch(self, texts: list[str], *, is_query: bool = False) -> list[list[float]]:
        if not texts:
            return []
        if not self.embed_url and not (self.api_base and self.api_key):
            return [self._fallback.embed(t) for t in texts]

        def predict(missing):
            if self.embed_url:
                try:
                    return self._call_http_embed(missing, is_query=is_query)
                except Exception as exc:
                    if os.getenv("TRACETODO_DISTRIBUTED") == "1":
                        raise NeuralUnavailable("embedding unavailable") from exc
            if self.api_base and self.api_key:
                try:
                    return self._call_api_embed(missing)
                except Exception:
                    return None
            return None

        try:
            result = self._cache.fetch(texts, predict, setting=is_query)
        except (TypeError, ValueError, OverflowError) as exc:
            if os.getenv("TRACETODO_DISTRIBUTED") == "1":
                raise NeuralUnavailable("invalid embedding output") from exc
            result = None
        if result is None:
            self.active_backend = "offline_hash"
            return [self._fallback.embed(t) for t in texts]
        return result


class PluggableReranker:
    """Calls GPU Cross-Encoder Reranker (`POST /rerank`, e.g. BAAI/bge-reranker-v2-m3)."""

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
        self.active_model = "none"
        self._cache = InferenceCache(80_000)
        if self.rerank_url and os.getenv("TRACETODO_DISTRIBUTED") == "1":
            self.active_model = POOL_MODELS["rerank"]
        elif self.rerank_url:
            self._probe()

    def _probe(self) -> None:
        try:
            req = urllib_request.Request(f"{self.rerank_url}/health", method="GET")
            with urllib_request.urlopen(req, timeout=3.0) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                if data.get("status") == "ok" and data.get("rerank_model"):
                    self.active = True
                    self.active_model = str(data["rerank_model"])
        except Exception:
            self.active = False
            self.active_model = "none"

    def score_pairs(self, query: str, documents: list[str]) -> tuple[list[float], list[float]] | None:
        """Returns `(sigmoid_probs, raw_logits)` aligned with `documents`, or `None` if disabled/unavailable."""
        if not self.rerank_url or not documents:
            return None

        def predict(missing):
            req = urllib_request.Request(
                f"{self.rerank_url}/rerank",
                data=json.dumps({"query": query, "documents": missing}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib_request.urlopen(req, timeout=self.timeout_seconds) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            if os.getenv("TRACETODO_DISTRIBUTED") == "1" and (
                data.get("model") != self.active_model or len(data["scores"]) != len(missing)
                or len(data["logits"]) != len(missing)
            ):
                raise NeuralUnavailable("reranker model or shape mismatch")
            self.active = True
            self.active_model = str(data.get("model") or self.active_model)
            return list(zip(data["scores"], data.get("logits") or data["scores"], strict=True))

        try:
            rows = self._cache.fetch(documents, predict, setting=None, query=query)
        except Exception as exc:
            if os.getenv("TRACETODO_DISTRIBUTED") == "1":
                raise NeuralUnavailable("reranker unavailable") from exc
            return None
        return [p for p, _ in rows], [lg for _, lg in rows]
