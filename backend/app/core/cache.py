from __future__ import annotations

import json
import time
from typing import Any, Dict, Optional

import fakeredis
import redis

from app.core.config import settings


class RedisRuntime:
    def __init__(self) -> None:
        self._client: Any = None
        self.mode: str = "uninitialized"

    @property
    def client(self) -> Any:
        if self._client is None:
            self._connect()
        return self._client

    def _connect(self) -> None:
        if settings.REDIS_URL:
            try:
                candidate = redis.Redis.from_url(
                    settings.REDIS_URL,
                    decode_responses=True,
                    socket_connect_timeout=0.75,
                    socket_timeout=0.75,
                )
                candidate.ping()
                self._client = candidate
                self.mode = "redis_server"
                return
            except Exception:
                pass
        self._client = fakeredis.FakeStrictRedis(decode_responses=True)
        self.mode = "fakeredis_embedded"

    def health(self) -> Dict[str, Any]:
        t0 = time.perf_counter()
        try:
            ok = bool(self.client.ping())
            latency_ms = round((time.perf_counter() - t0) * 1000, 2)
            queue_depth = int(self.client.llen("nova:ai_request_queue") or 0)
            return {
                "status": "online" if ok else "offline",
                "mode": self.mode,
                "latency_ms": latency_ms,
                "ai_queue_depth": queue_depth,
            }
        except Exception as exc:
            return {"status": "offline", "mode": self.mode, "error": str(exc)}

    def check_rate_limit(self, bucket_key: str, limit: int, window_seconds: int) -> bool:
        """Atomic fixed-window rate limiter; returns True if allowed, False if rate-limited."""
        window = int(time.time() // window_seconds)
        key = f"nova:rl:{bucket_key}:{window}"
        count = self.client.incr(key)
        if count == 1:
            self.client.expire(key, window_seconds + 2)
        return int(count) <= limit

    def enqueue_ai_job(self, job_payload: Dict[str, Any]) -> int:
        return int(self.client.rpush("nova:ai_request_queue", json.dumps(job_payload)))

    def complete_ai_job(self) -> None:
        self.client.lpop("nova:ai_request_queue")

    def cache_get_json(self, key: str) -> Optional[Any]:
        raw = self.client.get(f"nova:cache:{key}")
        if not raw:
            return None
        try:
            return json.loads(raw)
        except Exception:
            return None

    def cache_set_json(self, key: str, value: Any, ttl_seconds: int = 60) -> None:
        self.client.setex(f"nova:cache:{key}", ttl_seconds, json.dumps(value, default=str))


redis_runtime = RedisRuntime()
