"""Embedding and reranking models, run on CPU with ONNX (decision record 0006)."""

import math
import os
import threading
from collections.abc import Sequence
from typing import Protocol

EMBEDDING_MODEL = "BAAI/bge-small-en-v1.5"
RERANK_MODEL = "Xenova/ms-marco-MiniLM-L-6-v2"
DIMENSIONS = 384
# Memory of an inference grows with the batch, so batches stay small
EMBED_BATCH = 16
RERANK_BATCH = 8


class Models(Protocol):
    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]: ...

    def embed_query(self, text: str) -> list[float]: ...

    def rerank(self, query: str, documents: Sequence[str]) -> list[float]:
        """Relevance of each document to the query, between 0 and 1."""
        ...


class OnnxModels:
    def __init__(self, cache_dir: str | None = None, offline: bool = False) -> None:
        # Imported here so that keyword-only use does not load the model libraries
        import onnxruntime
        from fastembed import TextEmbedding
        from fastembed.rerank.cross_encoder import TextCrossEncoder

        # The service sends nothing to third parties
        onnxruntime.disable_telemetry_events()
        threads = int(os.environ.get("MODEL_THREADS", "2"))
        # Requests are served in parallel, but only one at a time runs a model. Parallel runs each
        # claim their own memory, which got the service killed under four scorers at once.
        self._lock = threading.Lock()
        self._embedder = TextEmbedding(
            EMBEDDING_MODEL, cache_dir=cache_dir, threads=threads, local_files_only=offline
        )
        self._reranker = TextCrossEncoder(
            RERANK_MODEL, cache_dir=cache_dir, threads=threads, local_files_only=offline
        )

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        with self._lock:
            vectors = self._embedder.passage_embed(list(texts), batch_size=EMBED_BATCH)
            return [vector.tolist() for vector in vectors]

    def embed_query(self, text: str) -> list[float]:
        with self._lock:
            return list(next(iter(self._embedder.query_embed(text))).tolist())

    def rerank(self, query: str, documents: Sequence[str]) -> list[float]:
        with self._lock:
            logits = list(self._reranker.rerank(query, list(documents), batch_size=RERANK_BATCH))
        return [1.0 / (1.0 + math.exp(-score)) for score in logits]


def load_models() -> Models | None:
    """Models as configured. SEARCH_MODELS=off gives keyword search only."""
    if os.environ.get("SEARCH_MODELS", "on").lower() == "off":
        return None
    return OnnxModels(
        cache_dir=os.environ.get("MODEL_DIR") or None,
        offline=os.environ.get("MODELS_OFFLINE", "") == "1",
    )
