"""GPU Neural Embedding & Cross-Encoder Reranking Server (runs on RTX 4090 server 406).

Serves:
- POST /embed  -> BAAI/bge-m3 (1024-dim L2-normalized multilingual embeddings, fp16)
- POST /rerank -> BAAI/bge-reranker-v2-m3 (multilingual Cross-Encoder relevance scores 0..1)
- GET  /health -> device, VRAM, loaded models, cache stats
"""

from __future__ import annotations

from collections import OrderedDict
import math
import os
import threading
import time
from typing import Any

from fastapi import FastAPI
from pydantic import BaseModel, Field
import torch
from transformers import AutoModel, AutoModelForSequenceClassification, AutoTokenizer

EMBED_MODEL_ID = os.getenv("NEURAL_EMBED_MODEL", "BAAI/bge-m3")
RERANK_MODEL_ID = os.getenv("NEURAL_RERANK_MODEL", "BAAI/bge-reranker-v2-m3")
DEVICE = "cuda" if torch.cuda.is_available() else ("mps" if torch.backends.mps.is_available() else "cpu")
DTYPE = torch.float16 if DEVICE == "cuda" else torch.float32

app = FastAPI(title="Suixinji GPU Neural Server (BGE-M3 + BGE-Reranker-v2-M3)")

_state_lock = threading.Lock()
_embed_tok: Any = None
_embed_model: Any = None
_rerank_tok: Any = None
_rerank_model: Any = None
_embed_cache: OrderedDict[str, list[float]] = OrderedDict()
_rerank_cache: OrderedDict[tuple[str, str], tuple[float, float]] = OrderedDict()
_MAX_EMBED_CACHE = 80_000
_MAX_RERANK_CACHE = 80_000
_stats = {"embed_calls": 0, "embed_cache_hits": 0, "rerank_calls": 0, "rerank_cache_hits": 0}


def _load_models() -> None:
    global _embed_tok, _embed_model, _rerank_tok, _rerank_model
    with _state_lock:
        if _embed_model is None:
            t0 = time.perf_counter()
            _embed_tok = AutoTokenizer.from_pretrained(EMBED_MODEL_ID)
            _embed_model = AutoModel.from_pretrained(EMBED_MODEL_ID, torch_dtype=DTYPE).to(DEVICE)
            _embed_model.eval()
            print(f"[gpu_neural_server] loaded embed={EMBED_MODEL_ID} on {DEVICE} ({DTYPE}) in {time.perf_counter()-t0:.2f}s", flush=True)
        if _rerank_model is None:
            t0 = time.perf_counter()
            _rerank_tok = AutoTokenizer.from_pretrained(RERANK_MODEL_ID)
            _rerank_model = AutoModelForSequenceClassification.from_pretrained(RERANK_MODEL_ID, torch_dtype=DTYPE).to(DEVICE)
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
        "stats": dict(_stats),
        "cache_sizes": {"embed": len(_embed_cache), "rerank": len(_rerank_cache)},
    }


@app.post("/embed")
def embed(req: EmbedRequest) -> dict[str, Any]:
    _load_models()
    t0 = time.perf_counter()
    texts = [str(t or "") for t in req.texts]
    if not texts:
        return {"vectors": [], "model": EMBED_MODEL_ID, "dimension": 1024, "latency_ms": 0.0}

    results: list[list[float] | None] = [None] * len(texts)
    missing_idx: list[int] = []
    missing_txt: list[str] = []
    with _state_lock:
        _stats["embed_calls"] += len(texts)
        for i, txt in enumerate(texts):
            hit = _embed_cache.get(txt)
            if hit is not None:
                _embed_cache.move_to_end(txt)
                results[i] = hit
                _stats["embed_cache_hits"] += 1
            else:
                missing_idx.append(i)
                missing_txt.append(txt)

    if missing_txt:
        computed: list[list[float]] = []
        with torch.inference_mode():
            for start in range(0, len(missing_txt), req.batch_size):
                chunk = missing_txt[start : start + req.batch_size]
                encoded = _embed_tok(
                    chunk,
                    padding=True,
                    truncation=True,
                    max_length=req.max_length,
                    return_tensors="pt",
                ).to(DEVICE)
                out = _embed_model(**encoded)
                # BGE-M3 uses CLS pooling + L2 normalization
                cls_emb = out.last_hidden_state[:, 0]
                cls_emb = torch.nn.functional.normalize(cls_emb.float(), p=2, dim=-1)
                computed.extend(cls_emb.cpu().tolist())
        with _state_lock:
            for idx, txt, vec in zip(missing_idx, missing_txt, computed):
                results[idx] = vec
                _embed_cache[txt] = vec
                if len(_embed_cache) > _MAX_EMBED_CACHE:
                    _embed_cache.popitem(last=False)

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

    scores: list[float | None] = [None] * len(docs)
    logits_out: list[float | None] = [None] * len(docs)
    missing_idx: list[int] = []
    missing_pairs: list[tuple[str, str]] = []

    with _state_lock:
        _stats["rerank_calls"] += len(docs)
        for i, doc in enumerate(docs):
            key = (query, doc)
            hit = _rerank_cache.get(key)
            if hit is not None:
                _rerank_cache.move_to_end(key)
                scores[i], logits_out[i] = hit
                _stats["rerank_cache_hits"] += 1
            else:
                missing_idx.append(i)
                missing_pairs.append(key)

    if missing_pairs:
        computed_logits: list[float] = []
        with torch.inference_mode():
            for start in range(0, len(missing_pairs), req.batch_size):
                chunk = missing_pairs[start : start + req.batch_size]
                encoded = _rerank_tok(
                    chunk,
                    padding=True,
                    truncation=True,
                    max_length=req.max_length,
                    return_tensors="pt",
                ).to(DEVICE)
                raw = _rerank_model(**encoded, return_dict=True).logits.view(-1).float()
                computed_logits.extend(raw.cpu().tolist())
        with _state_lock:
            for idx, key, lg in zip(missing_idx, missing_pairs, computed_logits):
                prob = 1.0 / (1.0 + math.exp(-max(min(float(lg), 40.0), -40.0)))
                scores[idx] = round(prob, 6)
                logits_out[idx] = round(float(lg), 6)
                _rerank_cache[key] = (scores[idx], logits_out[idx])  # type: ignore[assignment]
                if len(_rerank_cache) > _MAX_RERANK_CACHE:
                    _rerank_cache.popitem(last=False)

    return {
        "scores": scores,
        "logits": logits_out,
        "model": RERANK_MODEL_ID,
        "latency_ms": round((time.perf_counter() - t0) * 1000, 2),
    }
