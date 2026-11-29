import sys
import threading
import time
import types
from collections.abc import Iterator
from typing import Any

import pytest

from src.intelligence import EMBED_BATCH, RERANK_BATCH, OnnxModels


class Recorder:
    """Stands in for both libraries and notes how many calls run at the same time."""

    running = 0
    most = 0
    batches: list[int] = []

    def __init__(self, *_: Any, **__: Any) -> None:
        pass

    def _work(self, size: int) -> None:
        Recorder.batches.append(size)
        Recorder.running += 1
        Recorder.most = max(Recorder.most, Recorder.running)
        time.sleep(0.01)
        Recorder.running -= 1

    def passage_embed(self, texts: list[str], batch_size: int) -> Iterator[Any]:
        self._work(batch_size)
        yield from []

    def rerank(self, query: str, documents: list[str], batch_size: int) -> Iterator[float]:
        self._work(batch_size)
        yield from [0.0 for _ in documents]


def test_only_one_inference_runs_at_a_time(monkeypatch: pytest.MonkeyPatch) -> None:
    modules: dict[str, dict[str, Any]] = {
        "onnxruntime": {"disable_telemetry_events": lambda: None},
        "fastembed": {"TextEmbedding": Recorder},
        "fastembed.rerank.cross_encoder": {"TextCrossEncoder": Recorder},
    }
    for name, members in modules.items():
        module = types.ModuleType(name)
        module.__dict__.update(members)
        monkeypatch.setitem(sys.modules, name, module)
    models = OnnxModels()

    def use() -> None:
        assert models.rerank("q", ["a", "b"]) == [0.5, 0.5]
        models.embed_documents(["a"])

    threads = [threading.Thread(target=use) for _ in range(6)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert Recorder.most == 1
    assert set(Recorder.batches) == {EMBED_BATCH, RERANK_BATCH}
