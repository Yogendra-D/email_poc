"""
Redis Q&A cache for m.Stock RAG.

Caches GPT answers by semantic similarity of the query.
Falls back silently if Redis is unavailable so the app always works.

Cache key:  qa:<index>
Cache TTL:  60 days (configurable via REDIS_CACHE_TTL_SECONDS env var)
Threshold:  0.88 cosine similarity to count as a cache hit
"""

import json
import os
import re

import numpy as np
from loguru import logger
from app.core.model_singleton import get_embed_model

try:
    import redis
    _redis_available = True
except ImportError:
    _redis_available = False
    logger.warning("redis-py not installed — caching disabled.")

# How long to keep a cached answer (default 60 days).
# Redis removes each entry automatically when this TTL expires.
_TTL = int(os.getenv("REDIS_CACHE_TTL_SECONDS", 60 * 24 * 60 * 60))
# Minimum cosine similarity to count as a cache hit
_THRESHOLD = float(os.getenv("REDIS_CACHE_THRESHOLD", 0.84))


class RedisQACache:
    """Semantic Q&A cache backed by Redis.

    Usage::

        cache = RedisQACache()

        # On every request — try cache first
        cached = cache.retrieve_answer(query)
        if cached:
            return cached            # free, instant

        # Otherwise generate normally, then store
        answer = call_azure_gpt(...)
        cache.store_answer(query, answer)
    """

    def __init__(self, host: str = "localhost", port: int = 6379, db: int = 1):
        self._enabled = False
        if not _redis_available:
            return
        try:
            self._client = redis.StrictRedis(
                host=host, port=port, db=db,
                decode_responses=True,
                socket_connect_timeout=1,
                socket_timeout=1,
            )
            self._client.ping()          # confirm connection
            self._enabled = True
            logger.info("Redis cache connected at {}:{} db={}", host, port, db)
        except Exception as exc:
            logger.warning("Redis unavailable — cache disabled. ({})", exc)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def retrieve_answer(self, query: str) -> str | None:
        """Return a cached answer if one is similar enough, else None."""
        if not self._enabled:
            return None
        try:
            q_emb = self._embed(self._clean(query))
            if q_emb is None:
                return None

            best_score = -1.0
            best_answer = None

            for key in self._client.keys("qa:*"):
                raw = self._client.get(key)
                if not raw:
                    continue
                data = json.loads(raw)
                stored_emb = np.array(data["embedding"], dtype=np.float32)
                score = float(self._cosine(q_emb, stored_emb))
                if score > best_score:
                    best_score = score
                    best_answer = data.get("answer")

            if best_answer and best_score >= _THRESHOLD:
                logger.info("Cache HIT  (score={:.3f})", best_score)
                return best_answer

            logger.debug("Cache MISS (best={:.3f})", best_score)
            return None
        except Exception as exc:
            logger.warning("Cache retrieve error — skipping. ({})", exc)
            return None

    def store_answer(self, query: str, answer: str) -> bool:
        """Store a query→answer pair in Redis with TTL."""
        if not self._enabled:
            return False
        try:
            cleaned = self._clean(query)
            embedding = self._embed(cleaned)
            if embedding is None:
                return False

            existing = self._client.keys("qa:*")
            index = len(existing)

            self._client.setex(
                f"qa:{index}",
                _TTL,
                json.dumps({
                    "question": cleaned,
                    "answer": answer,
                    "embedding": embedding.tolist(),
                }),
            )
            logger.debug("Cache stored entry qa:{}", index)
            return True
        except Exception as exc:
            logger.warning("Cache store error — skipping. ({})", exc)
            return False

    def delete_answer(self, query: str) -> bool:
        """Delete cached answers that are semantically similar to the query."""
        if not self._enabled:
            return False
        try:
            q_emb = self._embed(self._clean(query))
            if q_emb is None:
                return False

            keys_to_delete = []
            for key in self._client.keys("qa:*"):
                raw = self._client.get(key)
                if not raw:
                    continue
                data = json.loads(raw)
                stored_emb = np.array(data["embedding"], dtype=np.float32)
                score = float(self._cosine(q_emb, stored_emb))
                if score >= _THRESHOLD:
                    keys_to_delete.append(key)

            if keys_to_delete:
                self._client.delete(*keys_to_delete)
                logger.info("Removed {} cached entries matching query: {!r:.80}", len(keys_to_delete), query)
                return True
            return False
        except Exception as exc:
            logger.warning("Cache delete error — skipping. ({})", exc)
            return False

    def flush(self) -> int:
        """Clear all cached Q&A pairs. Returns number removed."""
        if not self._enabled:
            return 0
        try:
            keys = self._client.keys("qa:*")
            if keys:
                self._client.delete(*keys)
            return len(keys)
        except Exception:
            return 0

    @property
    def is_enabled(self) -> bool:
        return self._enabled

    def stats(self) -> dict:
        if not self._enabled:
            return {"enabled": False, "cached_count": 0}
        try:
            count = len(self._client.keys("qa:*"))
            return {"enabled": True, "cached_count": count, "ttl_seconds": _TTL, "threshold": _THRESHOLD}
        except Exception:
            return {"enabled": False, "cached_count": 0}

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _clean(text: str) -> str:
        t = (text or "").lower().strip()
        # Remove list prefixes like "1. ", "2. "
        t = re.sub(r"^\d+\.\s*", "", t)
        # Remove common greeting words and request fillers
        noise = [
            r"\bhi\b", r"\bhello\b", r"\bgreetings\b", r"\bdear customer\b", 
            r"\bdear team\b", r"\bgood morning\b", r"\bgood afternoon\b", 
            r"\bplease\b", r"\bkindly\b", r"\bmstock\b", r"\bm\.stock\b"
        ]
        for pattern in noise:
            t = re.sub(pattern, "", t)
        # Remove all punctuation characters
        t = re.sub(r"[^\w\s]", " ", t)
        # Collapse multiple spaces into one
        t = " ".join(t.split()).strip()
        return t

    @staticmethod
    def _embed(text: str):
        try:
            # get_embed_model() loads lazily on first call — safe to call here
            # because _embed is only called during actual requests, never at import time.
            return np.array(get_embed_model().encode([text])[0], dtype=np.float32)
        except Exception as exc:
            logger.error("Embedding error: {}", exc)
            return None

    @staticmethod
    def _cosine(a: np.ndarray, b: np.ndarray) -> float:
        na, nb = np.linalg.norm(a), np.linalg.norm(b)
        if na == 0 or nb == 0:
            return 0.0
        return float(np.dot(a, b) / (na * nb))


# Lazy singleton — initialised on first access, not at import time.
# This prevents blocking uvicorn startup with a 27-second model load.
_qa_cache_instance: "RedisQACache | None" = None


def _get_qa_cache() -> "RedisQACache":
    global _qa_cache_instance
    if _qa_cache_instance is None:
        host = os.getenv("REDIS_HOST", "localhost")
        port = int(os.getenv("REDIS_PORT", 6379))
        _qa_cache_instance = RedisQACache(host=host, port=port)
    return _qa_cache_instance


class _LazyCacheProxy:
    """Drop-in proxy for RedisQACache that defers construction until first use."""

    def retrieve_answer(self, query: str):
        return _get_qa_cache().retrieve_answer(query)

    def store_answer(self, query: str, answer: str) -> bool:
        return _get_qa_cache().store_answer(query, answer)

    def delete_answer(self, query: str) -> bool:
        return _get_qa_cache().delete_answer(query)

    def flush(self) -> int:
        return _get_qa_cache().flush()

    def stats(self) -> dict:
        return _get_qa_cache().stats()

    @property
    def is_enabled(self) -> bool:
        return _get_qa_cache().is_enabled


# qa_cache is imported by retrieval_service and api.py — keep the same name.
qa_cache = _LazyCacheProxy()
