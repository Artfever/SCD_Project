"""Stand-in models for tests: no download, predictable results."""

import re
from collections.abc import Sequence

from src.intelligence import DIMENSIONS

SYNONYMS = {"accounting": "bookkeeping", "lodging": "rooms", "walkers": "hikers"}


class FakeModels:
    """Bag of words with a few synonyms, so vector search can find what keywords miss."""

    def _vector(self, text: str) -> list[float]:
        vector = [0.0] * DIMENSIONS
        vector[0] = 0.01
        for word in re.findall(r"[a-z]+", text.lower()):
            word = SYNONYMS.get(word, word)
            vector[sum(map(ord, word)) % (DIMENSIONS - 1) + 1] += 1.0
        return vector

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        return [self._vector(text) for text in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._vector(text)

    def rerank(self, query: str, documents: Sequence[str]) -> list[float]:
        wanted = {SYNONYMS.get(w, w) for w in query.lower().split()}
        return [len(wanted & set(d.lower().split())) / (len(wanted) or 1) for d in documents]
