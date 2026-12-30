"""GPU Neural Embedding & Cross-Encoder Reranking Server (runs on RTX 4090 server 406).

Serves:
- POST /embed  -> BAAI/bge-m3 (1024-dim L2-normalized multilingual embeddings, fp16)
- POST /rerank -> BAAI/bge-reranker-v2-m3 (multilingual Cross-Encoder relevance scores 0..1)
- GET  /health -> device, VRAM, loaded models, cache stats
"""

from __future__ import annotations

import math
import os
import threading
import time
from typing import Any

from fastapi import FastAPI
from pydantic import BaseModel, Field
import torch
from transformers import AutoModel, AutoModelForSequenceClassification, AutoTokenizer

from core.inference_batch import InferenceBatch
from core.inference_cache import InferenceCache

EMBED_MODEL_ID = os.getenv("NEURAL_EMBED_MODEL", "BAAI/bge-m3")
RERANK_MODEL_ID = os.getenv("NEURAL_RERANK_MODEL", "BAAI/bge-reranker-v2-m3")
DEVICE = "cuda" if torch.cuda.is_available() else ("mps" if torch.backends.mps.is_available() else "cpu")
DTYPE = torch.float16 if DEVICE in ("cuda", "mps") else torch.float32

app = FastAPI(title="Suixinji GPU Neural Server (BGE-M3 + BGE-Reranker-v2-M3)")

_state_lock = threading.Lock()
# Both models use the same Metal stream. Protect tokenization, device work
# and the CPU copy together, without serializing independent CUDA requests.
_inference_lock = threading.Lock() if DEVICE == "mps" else None
_embed_tok: Any = None
_embed_model: Any = None
_rerank_tok: Any = None
_rerank_model: Any = None
_embed_cache = InferenceCache(16_384)  # 128 MiB of 1024-dimensional numeric payload
_rerank_cache = InferenceCache(80_000)
_stats = {"embed_calls": 0, "rerank_calls": 0,
          "embed_batches": 0, "rerank_batches": 0}


def _predict(items, role, max_length, batch_size):
    """A CE item is a (query, document) pair. Never share the query across callers."""
    tokenizer, model = (_embed_tok, _embed_model) if role == "embed" else (_rerank_tok, _rerank_model)
    results = []
    with torch.inference_mode():
        for start in range(0, len(items), batch_size):
            chunk = items[start:start + batch_size]
            encoded = tokenizer(chunk, padding=True, truncation=True, max_length=max_length,
                                return_tensors="pt").to(DEVICE)
            out = model(**encoded, return_dict=True)
            if role == "embed":
                # BGE-M3 uses CLS pooling + L2 normalization.
                values = torch.nn.functional.normalize(out.last_hidden_state[:, 0].float(), p=2, dim=-1)
            else:
                values = out.logits.view(-1).float()
            results.extend(values.cpu().tolist())
            with _state_lock:
                _stats[role + "_batches"] += 1
    return results


_infer = InferenceBatch(_predict, window_ms=int(os.getenv("NEURAL_BATCH_WINDOW_MS", "0")), resource=_inference_lock)


def _weights(model_id: str) -> str:
    root = os.getenv("NEURAL_MODEL_ROOT")
    return os.path.join(root, model_id.split("/")[-1]) if root else model_id


def _load_models() -> None:
    global _embed_tok, _embed_model, _rerank_tok, _rerank_model
    with _state_lock:
        if _embed_model is None:
            t0 = time.perf_counter()
            _embed_tok = AutoTokenizer.from_pretrained(_weights(EMBED_MODEL_ID))
            _embed_model = AutoModel.from_pretrained(_weights(EMBED_MODEL_ID), torch_dtype=DTYPE).to(DEVICE)
            _embed_model.eval()
            print(f"[gpu_neural_server] loaded embed={EMBED_MODEL_ID} on {DEVICE} ({DTYPE}) in {time.perf_counter()-t0:.2f}s", flush=True)
        if _rerank_model is None:
            t0 = time.perf_counter()
            _rerank_tok = AutoTokenizer.from_pretrained(_weights(RERANK_MODEL_ID))
            _rerank_model = AutoModelForSequenceClassification.from_pretrained(_weights(RERANK_MODEL_ID), torch_dtype=DTYPE).to(DEVICE)
            _rerank_model.eval()
            print(f"[gpu_neural_server] loaded rerank={RERANK_MODEL_ID} on {DEVICE} ({DTYPE}) in {time.perf_counter()-t0:.2f}s", flush=True)


@app.on_event("startup")
def _startup() -> None:
    _load_models()


class EmbedRequest(BaseModel):
    texts: list[str]
    lang: str = "auto"
    is_query: bool = False
    batch_size: int = Field(default=64, ge=1, le=256)
    max_length: int = Field(default=512, ge=64, le=2048)


class RerankRequest(BaseModel):
    query: str
    documents: list[str]
    batch_size: int = Field(default=32, ge=1, le=128)
    max_length: int = Field(default=512, ge=64, le=1024)


@app.get("/health")
def health() -> dict[str, Any]:
    vram = {}
    if DEVICE == "cuda":
        vram = {
            "allocated_mb": round(torch.cuda.memory_allocated() / 1024 / 1024, 1),
            "reserved_mb": round(torch.cuda.memory_reserved() / 1024 / 1024, 1),
            "device_name": torch.cuda.get_device_name(0),
        }
    return {
        "status": "ok",
        "device": DEVICE,
        "dtype": str(DTYPE),
        "embed_model": EMBED_MODEL_ID,
        "rerank_model": RERANK_MODEL_ID,
        "zh_model": EMBED_MODEL_ID,
        "en_model": EMBED_MODEL_ID,
        "dimension": 1024,
        "vram": vram,
        "stats": dict(_stats, embed_cache_hits=_embed_cache.hits, rerank_cache_hits=_rerank_cache.hits,
                      embed_joined=_embed_cache.joined, rerank_joined=_rerank_cache.joined),
        "cache_sizes": {"embed": len(_embed_cache), "rerank": len(_rerank_cache)},
    }


@app.post("/embed")
def embed(req: EmbedRequest) -> dict[str, Any]:
    _load_models()
    t0 = time.perf_counter()
    texts = [str(t or "") for t in req.texts]
    if not texts:
        return {"vectors": [], "model": EMBED_MODEL_ID, "dimension": 1024, "latency_ms": 0.0}

    with _state_lock:
        _stats["embed_calls"] += len(texts)
    results = _embed_cache.fetch(
        texts, lambda batch: _infer(batch, "embed", req.max_length, req.batch_size), setting=req.max_length,
    )

    return {
        "vectors": results,
        "model": EMBED_MODEL_ID,
        "dimension": len(results[0]) if results and results[0] else 1024,
        "latency_ms": round((time.perf_counter() - t0) * 1000, 2),
    }


@app.post("/rerank")
def rerank(req: RerankRequest) -> dict[str, Any]:
    _load_models()
    t0 = time.perf_counter()
    query = str(req.query or "")
    docs = [str(d or "") for d in req.documents]
    if not docs:
        return {"scores": [], "logits": [], "model": RERANK_MODEL_ID, "latency_ms": 0.0}

    def predict(batch):
        pairs = [(query, doc) for doc in batch]
        logits = _infer(pairs, "rerank", req.max_length, req.batch_size)
        return [(round(1.0 / (1.0 + math.exp(-max(min(float(lg), 40.0), -40.0))), 6), round(float(lg), 6))
                for lg in logits]

    with _state_lock:
        _stats["rerank_calls"] += len(docs)
    scores, logits_out = zip(*_rerank_cache.fetch(docs, predict, setting=req.max_length, query=query))

    return {
        "scores": scores,
        "logits": logits_out,
        "model": RERANK_MODEL_ID,
        "latency_ms": round((time.perf_counter() - t0) * 1000, 2),
    }
