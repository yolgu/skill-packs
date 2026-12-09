"""In-process TTL cache used by the catalog read path."""

import logging
from dataclasses import dataclass
from typing import cast

from stockroom.clock import Clock

_log: logging.Logger = logging.getLogger("stockroom.cache")


@dataclass(frozen=True)
class CacheKey[V]:
    """Names one cached value; the type parameter records what the entry holds."""

    namespace: str
    name: str

    def __str__(self) -> str:
        return f"{self.namespace}:{self.name}"


@dataclass
class CacheStats:
    hits: int = 0
    misses: int = 0
    fills: int = 0
    evictions: int = 0
    expirations: int = 0


@dataclass(frozen=True)
class _Entry:
    value: object
    expires_at: float


class TTLCache:
    """Holds values until their time-to-live runs out or someone evicts them."""

    def __init__(self, clock: Clock) -> None:
        self._clock: Clock = clock
        self._entries: dict[str, _Entry] = {}
        self.stats: CacheStats = CacheStats()

    def get[V](self, key: CacheKey[V]) -> V | None:
        name: str = str(key)
        entry: _Entry | None = self._entries.get(name)
        if entry is None:
            self.stats.misses += 1
            _log.debug("miss %s", name)
            return None
        if entry.expires_at <= self._clock.now():
            del self._entries[name]
            self.stats.expirations += 1
            self.stats.misses += 1
            _log.debug("expired %s", name)
            return None
        self.stats.hits += 1
        _log.debug("hit %s", name)
        return cast(V, entry.value)

    def put[V](self, key: CacheKey[V], value: V, ttl_seconds: float) -> None:
        if ttl_seconds <= 0:
            raise ValueError(f"ttl must be positive, got {ttl_seconds}")
        name: str = str(key)
        self._entries[name] = _Entry(value=value, expires_at=self._clock.now() + ttl_seconds)
        self.stats.fills += 1
        _log.debug("fill %s ttl=%gs", name, ttl_seconds)

    def evict(self, key: CacheKey[object]) -> None:
        name: str = str(key)
        if self._entries.pop(name, None) is None:
            _log.debug("evict %s (not cached)", name)
            return
        self.stats.evictions += 1
        _log.debug("evict %s", name)

    def clear(self) -> None:
        count: int = len(self._entries)
        self._entries.clear()
        self.stats.evictions += count
        _log.debug("clear %d entries", count)

    def __len__(self) -> int:
        return len(self._entries)
