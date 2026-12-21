import asyncio
import json
import time
from typing import Any, Awaitable, Callable, Optional, Tuple


class TTLCache:
    def __init__(self, ttl_seconds: int = 1800, max_entries: int = 256) -> None:
        self.ttl_seconds = ttl_seconds
        self.max_entries = max_entries
        self._store: dict[str, Tuple[float, Any]] = {}
        self._inflight: dict[str, asyncio.Lock] = {}

    @staticmethod
    def make_key(endpoint: str, params: Optional[dict[str, Any]] = None) -> str:
        normalized = json.dumps(params or {}, sort_keys=True, ensure_ascii=False, default=str)
        return f"{endpoint}|{normalized}"

    def get(self, key: str) -> tuple[bool, Any]:
        entry = self._store.get(key)
        if not entry:
            return False, None
        expires_at, value = entry
        if time.monotonic() >= expires_at:
            self._store.pop(key, None)
            return False, None
        return True, value

    def set(self, key: str, value: Any, ttl_seconds: Optional[int] = None) -> None:
        if len(self._store) >= self.max_entries:
            oldest_key = next(iter(self._store))
            self._store.pop(oldest_key, None)
        ttl = self.ttl_seconds if ttl_seconds is None else ttl_seconds
        self._store[key] = (time.monotonic() + ttl, value)

    async def get_or_fetch(
        self,
        endpoint: str,
        params: Optional[dict[str, Any]],
        fetcher: Callable[[], Awaitable[Any]],
        ttl_seconds: Optional[int] = None,
    ) -> Any:
        key = self.make_key(endpoint, params)

        hit, cached = self.get(key)
        if hit:
            return cached

        lock = self._inflight.setdefault(key, asyncio.Lock())
        async with lock:
            hit, cached = self.get(key)
            if hit:
                return cached

            try:
                data = await fetcher()
            except Exception:
                stale = self._store.get(key)
                if stale is not None:
                    return stale[1]
                raise

            self.set(key, data, ttl_seconds=ttl_seconds)
            return data


tdx_cache = TTLCache(ttl_seconds=1800, max_entries=512)