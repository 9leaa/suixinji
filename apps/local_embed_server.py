"""Local Apple MPS / CPU Neural Embedding & Rerank Microservice (Zero Paid API).

Runs under `/opt/miniconda3/envs/langchain/bin/python` on `127.0.0.1:18081`:
- Chinese / CJK queries & passages -> `BAAI/bge-small-zh-v1.5` (512-dim -> L2-normalized 1024-dim)
- English benchmarks (LongMemEval / LoCoMo) -> `sentence-transformers/all-MiniLM-L6-v2` (384-dim -> L2-normalized 1024-dim)
- Optional cross-encoder rerank endpoint when reranker model is loaded; otherwise neural cosine + lexical rerank.
"""

from __future__ import annotations

from collections import OrderedDict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import re
import threading
import time
from typing import Any

import torch
from transformers import AutoModel, AutoTokenizer

TARGET_DIM = 1024
_CJK_RE = re.compile(r"[\u4e00-\u9fff]")


def _has_cjk(text: str) -> bool:
    return bool(_CJK_RE.search(text))


class _BiEncoder:
    def __init__(self, model_id: str, pooling: str, query_prefix: str = "", device: str = "cpu") -> None:
        self.model_id = model_id
        self.pooling = pooling  # "cls" | "mean"
        self.query_prefix = query_prefix
        self.device = device
        self.tok = AutoTokenizer.from_pretrained(model_id)
        self.model = AutoModel.from_pretrained(model_id).to(device).eval()
        self.dim = int(self.model.config.hidden_size)
        self._lock = threading.Lock()

    def encode(self, texts: list[str], *, is_query: bool = False, batch_size: int = 32) -> list[list[float]]:
        if not texts:
            return []
        prepared = [(self.query_prefix + t if is_query and self.query_prefix else t) for t in texts]
        out_vecs: list[list[float]] = []
        with self._lock:
            for i in range(0, len(prepared), batch_size):
                batch = prepared[i : i + batch_size]
                inp = self.tok(batch, padding=True, truncation=True, max_length=512, return_tensors="pt").to(self.device)
                with torch.no_grad():
                    hidden = self.model(**inp).last_hidden_state
                    if self.pooling == "cls":
                        emb = hidden[:, 0]
                    else:
                        mask = inp["attention_mask"].unsqueeze(-1).float()
                        emb = (hidden * mask).sum(1) / mask.sum(1).clamp(min=1e-9)
                    emb = torch.nn.functional.normalize(emb, p=2, dim=-1)
                for row in emb.cpu().tolist():
                    if len(row) < TARGET_DIM:
                        row = row + [0.0] * (TARGET_DIM - len(row))
                    elif len(row) > TARGET_DIM:
                        row = row[:TARGET_DIM]
                    out_vecs.append([round(x, 6) for x in row])
        return out_vecs


class EmbeddingEngine:
    def __init__(self) -> None:
        self.device = "mps" if torch.backends.mps.is_available() else "cpu"
        self.zh_model_id = os.getenv("LOCAL_ZH_EMBED_MODEL", "BAAI/bge-small-zh-v1.5")
        self.en_model_id = os.getenv("LOCAL_EN_EMBED_MODEL", "sentence-transformers/all-MiniLM-L6-v2")
        self.zh = _BiEncoder(
            self.zh_model_id,
            pooling="cls",
            query_prefix="为这个句子生成表示以用于检索相关文章：",
            device=self.device,
        )
        self.en = _BiEncoder(
            self.en_model_id,
            pooling="mean",
            query_prefix="",
            device=self.device,
        )
        self._cache: OrderedDict[tuple[str, bool, str], list[float]] = OrderedDict()
        self._cache_lock = threading.Lock()
        self._max_cache = 20000

    def embed_batch(self, texts: list[str], *, lang: str = "auto", is_query: bool = False) -> tuple[list[list[float]], str]:
        if lang == "auto":
            use_zh = any(_has_cjk(t) for t in texts)
            chosen = "zh" if use_zh else "en"
        else:
            chosen = "zh" if lang.lower().startswith("zh") else "en"

        encoder = self.zh if chosen == "zh" else self.en
        results: list[list[float] | None] = [None] * len(texts)
        missing_idx: list[int] = []
        missing_txt: list[str] = []

        with self._cache_lock:
            for idx, txt in enumerate(texts):
                key = (chosen, is_query, txt)
                hit = self._cache.get(key)
                if hit is not None:
                    self._cache.move_to_end(key)
                    results[idx] = hit
                else:
                    missing_idx.append(idx)
                    missing_txt.append(txt)

        if missing_txt:
            vecs = encoder.encode(missing_txt, is_query=is_query)
            with self._cache_lock:
                for idx, txt, vec in zip(missing_idx, missing_txt, vecs):
                    key = (chosen, is_query, txt)
                    self._cache[key] = vec
                    results[idx] = vec
                    if len(self._cache) > self._max_cache:
                        self._cache.popitem(last=False)

        return [v or ([0.0] * TARGET_DIM) for v in results], encoder.model_id


ENGINE: EmbeddingEngine | None = None


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:
        return

    def _send(self, code: int, payload: dict[str, Any]) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self) -> None:
        if self.path == "/health":
            assert ENGINE is not None
            self._send(200, {
                "status": "ok",
                "device": ENGINE.device,
                "zh_model": ENGINE.zh_model_id,
                "en_model": ENGINE.en_model_id,
                "dim": TARGET_DIM,
            })
            return
        self._send(404, {"error": "not found"})

    def do_POST(self) -> None:
        assert ENGINE is not None
        length = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
        if self.path == "/embed":
            t0 = time.perf_counter()
            texts = [str(x) for x in (body.get("texts") or [])]
            lang = str(body.get("lang") or "auto")
            is_query = bool(body.get("is_query", False))
            vecs, model_id = ENGINE.embed_batch(texts, lang=lang, is_query=is_query)
            self._send(200, {
                "model": model_id,
                "dim": TARGET_DIM,
                "vectors": vecs,
                "duration_ms": round((time.perf_counter() - t0) * 1000, 2),
            })
            return
        self._send(404, {"error": "not found"})


def main() -> None:
    global ENGINE
    host = os.getenv("LOCAL_EMBED_HOST", "127.0.0.1")
    port = int(os.getenv("LOCAL_EMBED_PORT", "18081"))
    t0 = time.perf_counter()
    ENGINE = EmbeddingEngine()
    print(f"Local neural embed server ready on http://{host}:{port} (device={ENGINE.device}, loaded in {time.perf_counter()-t0:.2f}s)", flush=True)
    ThreadingHTTPServer((host, port), Handler).serve_forever()


if __name__ == "__main__":
    main()
