"""OpenAI-compatible Chat Completions client for extraction, reference resolution, and M9 QA."""

from __future__ import annotations

import asyncio
import json
import os
import time
from typing import Any, Callable


def _load_provider_json(path: str | None = None) -> dict[str, Any]:
    p = (path or os.getenv("MEMORY_PROVIDER_JSON", "")).strip()
    if not p or not os.path.exists(p):
        return {}
    try:
        with open(p, "r", encoding="utf-8") as f:
            return dict(json.load(f) or {})
    except Exception:
        return {}


async def _request_json(url: str, payload: bytes, headers: dict[str, str], timeout: float) -> dict[str, Any]:
    """Enforce one wall-clock deadline even when the provider sends keepalives."""
    import httpx

    async with httpx.AsyncClient(timeout=timeout) as client:
        response = await asyncio.wait_for(client.post(url, content=payload, headers=headers), timeout)
        response.raise_for_status()
        return response.json()


class LLMHelper:
    """Lightweight OpenAI-compatible Chat Completions client (DashScope / Qwen / DeepSeek / OpenAI)."""

    def __init__(
        self,
        *,
        api_base: str | None = None,
        api_key: str | None = None,
        model: str | None = None,
        provider_json: str | None = None,
        timeout_seconds: float = 75.0,
    ) -> None:
        cfg = _load_provider_json(provider_json)
        self.api_base = (api_base or os.getenv("MEMORY_LLM_BASE_URL") or cfg.get("openai_base_url") or "").strip().rstrip("/")
        self.api_key = (api_key or os.getenv("MEMORY_LLM_API_KEY") or cfg.get("openai_api_key") or "").strip()
        self.model = (model or os.getenv("MEMORY_LLM_MODEL") or cfg.get("llm_model") or "qwen3.8-flash").strip()
        self.timeout_seconds = float(timeout_seconds)

    @property
    def enabled(self) -> bool:
        return bool(self.api_base and self.api_key and self.model)

    def chat(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float = 0.0,
        max_tokens: int = 512,
        model: str | None = None,
        retries: int = 4,
        json_object: bool = False,
        response_schema: dict[str, Any] | None = None,
        on_usage: Callable[[dict[str, Any]], None] | None = None,
    ) -> str:
        if not self.enabled:
            return ""
        options: dict[str, Any] = {}
        if json_object or response_schema is not None:
            from core.config import ChatConfig
            from core.llm_client import _structured_json_completion_options

            config = ChatConfig(None, self.api_base, model or self.model, int(self.timeout_seconds), retries)
            options = _structured_json_completion_options(config, response_schema)
            # The HTTP request uses the SDK extra_body fields at the top level.
            options.update(options.pop("extra_body", {}))
            options.setdefault("response_format", {"type": "json_object"})
        payload = json.dumps(
            {
                "model": model or self.model,
                "messages": messages,
                "temperature": temperature,
                "max_tokens": max_tokens,
                **options,
            }
        ).encode("utf-8")
        url = f"{self.api_base}/chat/completions"
        headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}
        for attempt in range(retries + 1):
            try:
                data = asyncio.run(_request_json(url, payload, headers, self.timeout_seconds))
                content = str(data["choices"][0]["message"]["content"] or "").strip()
            except Exception as exc:
                if attempt < retries:
                    time.sleep(1.5 * (attempt + 1))
                elif isinstance(exc, TimeoutError):
                    raise TimeoutError("model request timed out") from None
                else:
                    raise RuntimeError(f"model request failed: {type(exc).__name__}") from None
            else:
                if on_usage is not None and data.get("usage"):
                    on_usage(data["usage"])
                return content
        return ""
