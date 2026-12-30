"""Pure stdlib loopback-only black-box HTTP client."""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any, Protocol

from eval.m8_lifecycle.schema import validate_loopback_url


@dataclass(frozen=True)
class HttpResponse:
    status_code: int
    body: Any
    raw_text: str
    elapsed_ms: float
    error: str | None = None


class HttpClientProtocol(Protocol):
    def request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
        timeout: float = 30.0,
    ) -> HttpResponse: ...


class LoopbackHttpClient:
    """Black-box HTTP client restricted strictly to loopback URLs."""

    def __init__(self, base_url: str, *, default_timeout: float = 30.0) -> None:
        self.base_url = validate_loopback_url(base_url)
        self.default_timeout = default_timeout
        # Bypass environment HTTP proxies so loopback calls never leave localhost.
        self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
        timeout: float | None = None,
    ) -> HttpResponse:
        if not path.startswith("/"):
            raise ValueError(f"HTTP path must start with '/': {path!r}")
        url = f"{self.base_url}{path}"
        if params is not None:
            encoded = urllib.parse.urlencode(
                [(k, "" if v is None else str(v)) for k, v in params.items()]
            )
            url = f"{url}?{encoded}"

        # Re-validate loopback invariant on final URL.
        parsed_base = f"{urllib.parse.urlparse(url).scheme}://{urllib.parse.urlparse(url).netloc}"
        validate_loopback_url(parsed_base)

        headers = {"Accept": "application/json"}
        data: bytes | None = None
        if json_body is not None:
            data = json.dumps(json_body, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json; charset=utf-8"

        req = urllib.request.Request(
            url=url,
            data=data,
            headers=headers,
            method=method.upper(),
        )
        t0 = time.monotonic()
        effective_timeout = self.default_timeout if timeout is None else timeout
        try:
            with self._opener.open(req, timeout=effective_timeout) as resp:
                raw_bytes = resp.read()
                status_code = int(resp.getcode())
        except urllib.error.HTTPError as err:
            raw_bytes = err.read() if err.fp is not None else b""
            status_code = int(err.code)
        except Exception as exc:  # noqa: BLE001
            elapsed_ms = (time.monotonic() - t0) * 1000.0
            return HttpResponse(
                status_code=0,
                body=None,
                raw_text="",
                elapsed_ms=elapsed_ms,
                error=f"{type(exc).__name__}: {exc}",
            )

        elapsed_ms = (time.monotonic() - t0) * 1000.0
        raw_text = raw_bytes.decode("utf-8", errors="replace")
        parsed_body: Any = None
        if raw_text.strip():
            try:
                parsed_body = json.loads(raw_text)
            except json.JSONDecodeError:
                parsed_body = raw_text
        return HttpResponse(
            status_code=status_code,
            body=parsed_body,
            raw_text=raw_text,
            elapsed_ms=elapsed_ms,
            error=None,
        )
