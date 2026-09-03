"""
AI Output Cache Abstraction
============================

Provides a local in-memory TTL cache with bounded eviction for AI LLM narrative
explanations (Merchant Insights, Customer Recommendations, etc.).

ARCHITECTURAL NOTES:
- This is a local, best-effort, per-process in-memory cache intended for the
  single-instance / local deployment phase.
- It resets on process restart and does NOT provide distributed/multi-instance consistency.
- The interface (get, set, delete, clear, generate_cache_key) is designed so
  a distributed cache (such as Redis or Memcached) can replace it in a multi-instance production environment.
- Cache keys use stable SHA-256 hashes of canonicalized deterministic metrics,
  preventing sensitive prompt strings or raw customer credentials from appearing in keys.
- Financial decisions, prices, discounts, and authorization checks MUST NEVER be cached.
  Only natural language explanations and narrative summaries may be cached.
"""

import hashlib
import json
import threading
import time
from typing import Any, Optional


class LLMCache:
    """
    Thread-safe, bounded in-memory cache with Time-To-Live (TTL) expiration.
    """

    def __init__(self, default_ttl_seconds: int = 1800, max_entries: int = 1000):
        self._cache: dict[str, tuple[Any, float]] = {}  # key -> (value, expiry_timestamp)
        self._lock = threading.Lock()
        self._default_ttl = default_ttl_seconds
        self._max_entries = max_entries

    def generate_cache_key(
        self,
        service_name: str,
        entity_id: str,
        payload: dict,
        version: str = "v1"
    ) -> str:
        """
        Creates a deterministic, collision-resistant, sensitive-data-free cache key.
        The payload is canonicalized (sorted keys) and hashed using SHA-256.
        """
        canonical_json = json.dumps(payload, sort_keys=True, default=str)
        payload_hash = hashlib.sha256(canonical_json.encode("utf-8")).hexdigest()[:32]
        clean_service = service_name.strip().lower()
        clean_entity = str(entity_id).strip()
        return f"haggle:llm:{clean_service}:{clean_entity}:{payload_hash}:{version}"

    def get(self, key: str) -> Optional[Any]:
        """
        Retrieves an unexpired value from the cache. Returns None if missing or expired.
        """
        with self._lock:
            entry = self._cache.get(key)
            if entry is None:
                return None
            value, expiry = entry
            if time.time() > expiry:
                # Expired -> delete and return None
                del self._cache[key]
                return None
            return value

    def set(self, key: str, value: Any, ttl_seconds: Optional[int] = None) -> None:
        """
        Stores a value with an expiration timestamp. Performs eviction if capacity is reached.
        """
        ttl = ttl_seconds if ttl_seconds is not None else self._default_ttl
        expiry = time.time() + ttl

        with self._lock:
            # Evict if at max capacity
            if len(self._cache) >= self._max_entries and key not in self._cache:
                self._evict_expired_or_oldest()

            self._cache[key] = (value, expiry)

    def delete(self, key: str) -> None:
        """
        Removes an entry from the cache.
        """
        with self._lock:
            self._cache.pop(key, None)

    def clear(self) -> None:
        """
        Clears all cached items. Useful for testing and invalidation.
        """
        with self._lock:
            self._cache.clear()

    def size(self) -> int:
        """
        Returns count of non-expired items in the cache.
        """
        with self._lock:
            now = time.time()
            return sum(1 for _, exp in self._cache.values() if exp > now)

    def _evict_expired_or_oldest(self) -> None:
        """
        Helper method to evict expired items first. If still full, evicts oldest entry.
        Must be called with self._lock acquired.
        """
        now = time.time()
        # 1. Prune all expired entries
        expired_keys = [k for k, (_, exp) in self._cache.items() if exp <= now]
        for k in expired_keys:
            del self._cache[k]

        # 2. If still at or over capacity, remove oldest by expiry
        if len(self._cache) >= self._max_entries:
            oldest_key = min(self._cache.keys(), key=lambda k: self._cache[k][1])
            del self._cache[oldest_key]


# Global singleton instance for app services
llm_cache = LLMCache(default_ttl_seconds=1800, max_entries=1000)
