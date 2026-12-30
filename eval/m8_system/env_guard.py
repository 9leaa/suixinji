"""Strict loopback-only test env loader for M8 system evaluation.

Security & isolation invariants:
- Never reads repo `.env`, `core.config`, `MEMORY_PROVIDER_JSON`, or existing DB/settings.
- Requires an explicit `--test-env-file PATH` before any live DB/API run.
- Parses ONLY a narrow whitelist of keys into a local dict.
- Rejects any non-loopback database, embedder, or reranker host (fail closed).
- Never prints, logs, or serializes raw URLs, passwords, tokens, or env values.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})

ALLOWED_ENV_KEYS = frozenset(
    {
        "TRACETODO_EVAL_PG_URL",
        "DATABASE_URL",
        "TRACETODO_EMBED_URL",
        "TRACETODO_RERANK_URL",
        "TRACETODO_DISTRIBUTED",
    }
)

# Inherited keys that must be scrubbed in the runner process so no hidden external
# provider or repo default can silently activate during evaluation.
SCRUB_INHERITED_KEYS = (
    "TRACETODO_EVAL_PG_URL",
    "DATABASE_URL",
    "TRACETODO_EMBED_URL",
    "TRACETODO_RERANK_URL",
    "TRACETODO_DISTRIBUTED",
    "MEMORY_PROVIDER_JSON",
    "MEMORY_USE_API_EMBED",
    "MEMORY_EMBED_API_BASE",
    "MEMORY_EMBED_API_KEY",
    "MEMORY_EMBED_MODEL",
    "OPENAI_API_KEY",
    "OPENAI_BASE_URL",
    "DASHSCOPE_API_KEY",
    "LLM_API_KEY",
    "REDIS_URL",
)


class EnvGuardError(ValueError):
    """Raised when test env configuration violates loopback or isolation constraints."""


@dataclass(frozen=True)
class LoopbackTestConfig:
    """Validated, sanitized configuration parsed strictly from `--test-env-file`."""

    pg_url: str
    embed_url: str = ""
    rerank_url: str = ""
    distributed: bool = False
    pg_port: int | None = None
    embed_port: int | None = None
    rerank_port: int | None = None

    def safe_summary(self) -> dict[str, Any]:
        """Return non-sensitive metadata safe for reports (zero URLs, credentials, or hosts)."""
        return {
            "pg_loopback_verified": True,
            "pg_port": self.pg_port,
            "embed_configured": bool(self.embed_url),
            "embed_loopback_verified": bool(self.embed_url),
            "embed_port": self.embed_port,
            "rerank_configured": bool(self.rerank_url),
            "rerank_loopback_verified": bool(self.rerank_url),
            "rerank_port": self.rerank_port,
            "distributed": self.distributed,
        }

    def to_isolated_env(self) -> dict[str, str]:
        """Build minimal process env dictionary for importing `apps.merged_eval_api`."""
        env = {
            "TRACETODO_EVAL_PG_URL": self.pg_url,
            "DATABASE_URL": self.pg_url,
            "TRACETODO_DISTRIBUTED": "1" if self.distributed else "0",
        }
        if self.embed_url:
            env["TRACETODO_EMBED_URL"] = self.embed_url
        if self.rerank_url:
            env["TRACETODO_RERANK_URL"] = self.rerank_url
        return env


def _strip_quotes(val: str) -> str:
    v = val.strip()
    if len(v) >= 2 and v[0] == v[-1] and v[0] in {"'", '"'}:
        return v[1:-1].strip()
    return v


def _parse_whitelisted_env_file(path: Path) -> dict[str, str]:
    if not path.exists() or not path.is_file():
        raise EnvGuardError("Explicit --test-env-file path does not exist or is not a regular file.")
    parsed: dict[str, str] = {}
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export ") :].strip()
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        if key not in ALLOWED_ENV_KEYS:
            continue
        # Strip inline comments only when unquoted
        raw_val = value.strip()
        if raw_val and raw_val[0] not in {"'", '"'} and " #" in raw_val:
            raw_val = raw_val.split(" #", 1)[0].strip()
        parsed[key] = _strip_quotes(raw_val)
    return parsed


def _assert_loopback_url(url: str, *, label: str, allowed_schemes: frozenset[str]) -> int | None:
    try:
        parsed = urlparse(url)
    except Exception as exc:
        raise EnvGuardError(f"{label} is not a valid URL.") from exc
    scheme = (parsed.scheme or "").lower()
    if scheme not in allowed_schemes:
        raise EnvGuardError(f"{label} uses disallowed scheme '{scheme}'.")
    host = (parsed.hostname or "").strip().lower()
    if host not in LOOPBACK_HOSTS:
        raise EnvGuardError(f"{label} must target a loopback host (127.0.0.1/localhost/::1); rejected non-loopback target.")
    try:
        port = parsed.port
    except ValueError as exc:
        raise EnvGuardError(f"{label} has invalid port.") from exc
    return port


def load_loopback_test_env(path: Path | str | None) -> LoopbackTestConfig:
    """Parse and validate an explicit loopback test env file without touching os.environ or leaking secrets."""
    if path is None or not str(path).strip():
        raise EnvGuardError("Missing required explicit --test-env-file PATH.")
    env_path = Path(path).expanduser()
    values = _parse_whitelisted_env_file(env_path)

    pg_url = (values.get("TRACETODO_EVAL_PG_URL") or values.get("DATABASE_URL") or "").strip()
    if not pg_url:
        raise EnvGuardError(
            "Test env file must explicitly specify TRACETODO_EVAL_PG_URL or DATABASE_URL pointing to loopback PostgreSQL."
        )
    pg_port = _assert_loopback_url(
        pg_url,
        label="PostgreSQL URL",
        allowed_schemes=frozenset({"postgresql", "postgres", "postgresql+psycopg", "postgresql+psycopg2"}),
    )

    embed_url = values.get("TRACETODO_EMBED_URL", "").strip()
    embed_port: int | None = None
    if embed_url:
        embed_port = _assert_loopback_url(
            embed_url,
            label="Embedder URL",
            allowed_schemes=frozenset({"http", "https"}),
        )

    rerank_url = values.get("TRACETODO_RERANK_URL", "").strip()
    rerank_port: int | None = None
    if rerank_url:
        rerank_port = _assert_loopback_url(
            rerank_url,
            label="Reranker URL",
            allowed_schemes=frozenset({"http", "https"}),
        )

    distributed = values.get("TRACETODO_DISTRIBUTED", "0").strip() == "1"
    if distributed:
        raise EnvGuardError(
            "TRACETODO_DISTRIBUTED=1 is disabled for Phase A fixture seeding via load_space_fixture; use isolated non-distributed test env."
        )

    return LoopbackTestConfig(
        pg_url=pg_url,
        embed_url=embed_url,
        rerank_url=rerank_url,
        distributed=False,
        pg_port=pg_port,
        embed_port=embed_port,
        rerank_port=rerank_port,
    )


def apply_isolated_env(os_environ: Any, config: LoopbackTestConfig) -> None:
    """Scrub inherited sensitive/provider keys and apply ONLY validated loopback config keys."""
    for key in SCRUB_INHERITED_KEYS:
        os_environ.pop(key, None)
    for key, val in config.to_isolated_env().items():
        os_environ[key] = val
