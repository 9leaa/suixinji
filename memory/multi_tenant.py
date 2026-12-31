"""Multi-user API key management, strict per-user space isolation, and Redis rate limiting."""

from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
import hmac
import os
import re
import secrets
import threading
import time
from typing import Any

from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.engine import Engine

from memory.models import new_id

_API_KEYS_DDL = """
CREATE TABLE IF NOT EXISTS api_keys (
    key_id TEXT PRIMARY KEY,
    key_hash TEXT UNIQUE NOT NULL,
    key_prefix TEXT NOT NULL,
    user_id TEXT NOT NULL,
    space_id TEXT NOT NULL,
    label TEXT NOT NULL DEFAULT '',
    role TEXT NOT NULL DEFAULT 'user',
    rpm_limit INTEGER NOT NULL DEFAULT 30,
    daily_limit INTEGER NOT NULL DEFAULT 500,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_used_at TIMESTAMPTZ,
    revoked_at TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS idx_api_keys_user ON api_keys(user_id);
CREATE INDEX IF NOT EXISTS idx_api_keys_space ON api_keys(space_id);
"""


def _hash_key(raw_key: str) -> str:
    return sha256(raw_key.encode("utf-8")).hexdigest()


def _slug_user(user_id: str) -> str:
    clean = re.sub(r"[^a-zA-Z0-9_-]+", "_", str(user_id or "user").strip()).strip("_").lower()
    return (clean or "user")[:32]


@dataclass(frozen=True)
class AuthIdentity:
    key_id: str
    user_id: str
    space_id: str
    role: str
    is_admin: bool
    rpm_limit: int = 0
    daily_limit: int = 0


class _FallbackMemoryLimiter:
    """In-process fixed-window fallback used only when Redis is unavailable (e.g., isolated unit tests)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._buckets: dict[str, tuple[int, float]] = {}

    def allow(self, key: str, limit: int, window_seconds: int = 60) -> tuple[bool, int, int]:
        now = time.monotonic()
        with self._lock:
            count, exp = self._buckets.get(key, (0, 0.0))
            if now >= exp:
                count, exp = 0, now + window_seconds
            count += 1
            self._buckets[key] = (count, exp)
            retry_ms = max(1000, int((exp - now) * 1000))
            return count <= limit, count, retry_ms


class TenantAuthManager:
    """Issues/revokes per-user API keys in Postgres, enforces strict space binding and Redis rate limits."""

    def __init__(self, engine: Engine | None = None, *, rate_limiter: Any = None) -> None:
        self.engine = engine
        self._rate_limiter = rate_limiter
        self._fallback = _FallbackMemoryLimiter()
        self._schema_ready = False
        self._lock = threading.Lock()

    def ensure_schema(self) -> None:
        if self.engine is None or self._schema_ready:
            return
        with self._lock:
            if self._schema_ready:
                return
            with self.engine.begin() as conn:
                for stmt in _API_KEYS_DDL.strip().split(";"):
                    s = stmt.strip()
                    if s:
                        conn.execute(text(s))
            self._schema_ready = True

    def _get_limiter(self):
        if self._rate_limiter is not None:
            return self._rate_limiter
        try:
            from infrastructure.redis_rate_limit import RedisRateLimiter

            self._rate_limiter = RedisRateLimiter()
            return self._rate_limiter
        except Exception:
            return None

    def check_rate_limit(self, identity: AuthIdentity, *, action: str = "api") -> None:
        if identity.is_admin:
            return
        limiter = self._get_limiter()
        checks = [
            (f"sxj:rl:m:{identity.user_id}:{action}", max(1, identity.rpm_limit), 60, "分钟请求频率"),
            (f"sxj:rl:d:{identity.user_id}", max(1, identity.daily_limit), 86400, "每日请求配额"),
        ]
        for key, limit, win, label in checks:
            allowed = True
            retry_ms = 60000
            if limiter is not None:
                try:
                    res = limiter.allow(key, limit, win)
                    allowed = bool(res.allowed)
                    retry_ms = int(res.retry_after_ms or 1000)
                except Exception:
                    allowed, _, retry_ms = self._fallback.allow(key, limit, win)
            else:
                allowed, _, retry_ms = self._fallback.allow(key, limit, win)
            if not allowed:
                retry_s = max(1, (retry_ms + 999) // 1000)
                raise HTTPException(
                    status_code=429,
                    detail=f"已触发{label}上限（{limit} 次），请 {retry_s} 秒后再试",
                    headers={"Retry-After": str(retry_s)},
                )

    def issue_key(
        self,
        user_id: str,
        *,
        space_id: str = "",
        label: str = "",
        rpm_limit: int = 30,
        daily_limit: int = 500,
        role: str = "user",
    ) -> dict[str, Any]:
        if self.engine is None:
            raise RuntimeError("Database engine unavailable")
        self.ensure_schema()
        uid = str(user_id or "").strip()
        if not uid:
            raise ValueError("user_id is required")
        sid = str(space_id or "").strip() or f"u_{_slug_user(uid)}_{secrets.token_hex(4)}"
        raw_key = f"sxj_{secrets.token_urlsafe(24)}"
        key_id = new_id("key")
        key_hash = _hash_key(raw_key)
        key_prefix = raw_key[:12]
        with self.engine.begin() as conn:
            conn.execute(
                text("""
                    INSERT INTO api_keys(key_id, key_hash, key_prefix, user_id, space_id, label, role, rpm_limit, daily_limit)
                    VALUES (:kid, :kh, :kp, :uid, :sid, :lbl, :role, :rpm, :daily)
                """),
                {
                    "kid": key_id,
                    "kh": key_hash,
                    "kp": key_prefix,
                    "uid": uid,
                    "sid": sid,
                    "lbl": str(label or "").strip()[:80],
                    "role": "admin" if role == "admin" else "user",
                    "rpm": max(1, min(600, int(rpm_limit))),
                    "daily": max(10, min(100000, int(daily_limit))),
                },
            )
        return {
            "key_id": key_id,
            "api_key": raw_key,
            "key_prefix": key_prefix,
            "user_id": uid,
            "space_id": sid,
            "label": str(label or "").strip()[:80],
            "role": "admin" if role == "admin" else "user",
            "rpm_limit": max(1, min(600, int(rpm_limit))),
            "daily_limit": max(10, min(100000, int(daily_limit))),
        }

    def list_keys(self) -> list[dict[str, Any]]:
        if self.engine is None:
            return []
        self.ensure_schema()
        with self.engine.connect() as conn:
            rows = conn.execute(
                text("""
                    SELECT key_id, key_prefix, user_id, space_id, label, role, rpm_limit, daily_limit,
                           is_active, created_at, last_used_at, revoked_at
                    FROM api_keys ORDER BY created_at DESC LIMIT 200
                """)
            ).mappings().all()
        out = []
        for r in rows:
            item = dict(r)
            for ts in ("created_at", "last_used_at", "revoked_at"):
                if item.get(ts) is not None and hasattr(item[ts], "isoformat"):
                    item[ts] = item[ts].isoformat()
            out.append(item)
        return out

    def revoke_key(self, key_id: str) -> bool:
        if self.engine is None:
            return False
        self.ensure_schema()
        with self.engine.begin() as conn:
            res = conn.execute(
                text("UPDATE api_keys SET is_active = FALSE, revoked_at = CURRENT_TIMESTAMP WHERE key_id = :kid AND is_active = TRUE"),
                {"kid": key_id},
            )
            return bool(res.rowcount)

    def require_admin(self, auth_header: str) -> AuthIdentity:
        owner_token = os.getenv("M9_OWNER_TOKEN", "").strip()
        if not owner_token:
            raise HTTPException(404, "Admin auth disabled")
        if hmac.compare_digest(auth_header.encode(), ("Bearer " + owner_token).encode()):
            return AuthIdentity(key_id="owner", user_id="owner", space_id="*", role="admin", is_admin=True)
        raise HTTPException(403, "Admin owner token required")

    def authenticate(
        self,
        auth_header: str,
        *,
        requested_space_id: str = "",
        action: str = "api",
    ) -> AuthIdentity:
        header = str(auth_header or "").strip()
        owner_token = os.getenv("M9_OWNER_TOKEN", "").strip()
        owner_space = os.getenv("M9_SPACE_ID", "").strip()

        # 1. Owner / admin token path (backward compatible with console & eval scripts).
        if owner_token and hmac.compare_digest(header.encode(), ("Bearer " + owner_token).encode()):
            if owner_space and owner_space != "*" and requested_space_id and requested_space_id != owner_space:
                raise HTTPException(403, "Agent owner scope required")
            return AuthIdentity(
                key_id="owner",
                user_id="owner",
                space_id=requested_space_id or (owner_space if owner_space != "*" else "demo"),
                role="admin",
                is_admin=True,
            )

        # 2. Per-user API key path (`Bearer sxj_...`).
        if not header.startswith("Bearer "):
            if not owner_token and self.engine is None:
                raise HTTPException(404, "Agent disabled")
            raise HTTPException(403, "Valid Bearer API key required")

        raw_token = header[7:].strip()
        if not raw_token.startswith("sxj_") or self.engine is None:
            raise HTTPException(403, "Invalid API key")

        self.ensure_schema()
        key_hash = _hash_key(raw_token)
        with self.engine.connect() as conn:
            row = conn.execute(
                text("""
                    SELECT key_id, user_id, space_id, role, rpm_limit, daily_limit, is_active
                    FROM api_keys WHERE key_hash = :kh
                """),
                {"kh": key_hash},
            ).mappings().one_or_none()

        if not row or not row["is_active"]:
            raise HTTPException(403, "Invalid or revoked API key")

        bound_space = str(row["space_id"])
        is_admin = row["role"] == "admin"
        if requested_space_id and not is_admin and requested_space_id != bound_space:
            raise HTTPException(403, "API key cannot access another user's space")

        identity = AuthIdentity(
            key_id=str(row["key_id"]),
            user_id=str(row["user_id"]),
            space_id=requested_space_id if (is_admin and requested_space_id) else bound_space,
            role=str(row["role"]),
            is_admin=is_admin,
            rpm_limit=int(row["rpm_limit"] or 30),
            daily_limit=int(row["daily_limit"] or 500),
        )
        self.check_rate_limit(identity, action=action)

        # Best-effort last_used_at stamp (never blocks request on lock contention).
        try:
            with self.engine.begin() as conn:
                conn.execute(text("UPDATE api_keys SET last_used_at = CURRENT_TIMESTAMP WHERE key_id = :kid"), {"kid": identity.key_id})
        except Exception:
            pass
        return identity
