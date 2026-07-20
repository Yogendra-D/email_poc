"""
Shared SentenceTransformer singleton — loaded ONCE at process startup.

All services that need embeddings should import `get_embed_model()` from here
instead of instantiating SentenceTransformer themselves. This prevents multiple
84MB weight loads on startup (one per importing module), which was hanging uvicorn.
"""
from __future__ import annotations

import threading
from loguru import logger

_model = None
_lock = threading.Lock()


def get_embed_model():
    """Return the shared SentenceTransformer instance, loading it on first call."""
    global _model
    if _model is None:
        with _lock:
            if _model is None:
                from sentence_transformers import SentenceTransformer
                logger.info("Loading SentenceTransformer (all-MiniLM-L6-v2) — once per process...")
                _model = SentenceTransformer("all-MiniLM-L6-v2")
                logger.info("SentenceTransformer loaded successfully.")
    return _model
