"""The query and truncation settings must not leak across pooled model calls."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event, Lock
import time

import pytest

from apps.write_worker import BatchVectors
from core.inference_batch import InferenceBatch
from core.inference_cache import InferenceCache


def test_numeric_cache_has_no_text_keys_and_returns_independent_rows():
    calls = []
    cache = InferenceCache(2)

    def predict(texts):
        calls.append(texts)
        return [[-0.30, 3.14359265358979, float(len(x))] for x in texts]

    def get(*texts, setting=512, query="query"):
        return cache.fetch(texts, predict, setting=setting, query=query)

    a, b, c = get("one", "two", "one")
    assert a == c and a is not c and calls == [["one", "two"]]
    a[0] = 1.
    assert get("one") == [c] and len(calls) == 1
    assert get("one", "three")[1][-1] == 5 and calls[-1] == ["three"]
    assert len(cache) == 2 and get("two") == [b] and calls[-1] == ["two"]
    get("two", setting=128)
    get("two", query="different query")
    assert len(calls) == 5
    assert not any(isinstance(part, str) for key in cache.rows for part in key)


@pytest.mark.parametrize("outcome", ["success", "error", "unavailable"])
def test_concurrent_cache_miss_preserves_private_slices_and_releases_waiters(outcome):
    cache = InferenceCache(1)
    started, second = Event(), Event()
    calls = []

    def first(keys):
        calls.append(keys)
        started.set()
        assert second.wait(3)
        if outcome == "error":
            raise ValueError("model failure")
        return None if outcome == "unavailable" else [[1.], [2.]]

    def other(keys):
        calls.append(keys)
        second.set()
        return [[3.]]

    with ThreadPoolExecutor(2) as pool:
        a = pool.submit(cache.fetch, ["a", "common"], first, setting=2)
        assert started.wait(3)
        b = pool.submit(cache.fetch, ["common", "other", "common"], other, setting=2)
        if outcome == "error":
            for future in (a, b):
                with pytest.raises(ValueError, match="model failure"):
                    future.result(timeout=3)
        elif outcome == "unavailable":
            assert a.result(timeout=3) is None and b.result(timeout=3) is None
        else:
            left, right = a.result(timeout=3), b.result(timeout=3)
            assert left == [[1.], [2.]] and right == [[2.], [3.], [2.]]
            left[1][0] = 15.
            assert right[0][0] == 2.
    assert calls == [["a", "common"], ["other"]] and cache.joined == 1
    assert not cache.pending
    if outcome != "success":
        assert cache.fetch(["common"], lambda _: [[8.]], setting=2) == [[8.]]


def test_busy_device_does_not_seal_the_next_batch_too_early():
    calls, device = [], Lock()

    def predict(values, role):
        calls.append((role, values))
        return values

    batch = InferenceBatch(predict, window_ms=1, resource=device)
    with ThreadPoolExecutor(3) as pool:
        with device:
            results = [pool.submit(batch, [1], "embed")]
            deadline = time.monotonic() + 2
            while ("embed",) not in batch.pending and time.monotonic() < deadline:
                time.sleep(.001)
            time.sleep(.01)
            results.extend((pool.submit(batch, [2], "embed"), pool.submit(batch, [3], "ce")))
            while time.monotonic() < deadline:
                with batch.lock:
                    if sum(len(items) for items in batch.pending.values()) == 3:
                        break
                time.sleep(.001)
            assert not calls
        assert [r.result(timeout=3) for r in results] == [[1], [2], [3]]
    assert sorted(calls) == [("ce", [3]), ("embed", [1, 2])]


def test_failed_or_invalid_inference_never_poison_cache():
    cache = InferenceCache(4)
    for malformed in ([[1.]], [[1.], [float("inf")]], [[float("nan")], [0.]]):
        with pytest.raises(ValueError):
            cache.fetch(["a", "b"], lambda _: malformed, setting=False)
        assert len(cache) == 0
    assert cache.fetch(["a"], lambda _: None, setting=False) is None
    assert not cache and cache.fetch(["a"], lambda _: [[1.0]], setting=False) == [[1.0]]


def test_concurrent_equal_pairs_share_work_without_swapping_queries():
    calls = []

    def predict(pairs):
        calls.extend(pairs)
        return [q for q, d in pairs]

    predict_many = InferenceBatch(predict, window_ms=50)
    gate = Barrier(3, timeout=2)

    def invoke(q):
        gate.wait()
        return predict_many([(q, "same document")])

    with ThreadPoolExecutor(3) as pool:
        assert list(pool.map(invoke, ("a", "b", "a"))) == [["a"], ["b"], ["a"]]
    assert sorted(calls) == [("a", "same document"), ("b", "same document")]


def test_batch_keeps_items_with_their_request_and_compatible_settings():
    calls = []

    def predict(items, role, length):
        calls.append((role, length, len(items)))
        return [(role, length, item) for item in items]

    combined = InferenceBatch(predict, window_ms=50)
    inputs = [
        ([("q1", "a"), ("q1", "b")], "ce", 64),
        ([("q2", "c")], "ce", 64),
        ([("q3", "c")], "ce", 128),
        (["one", "two"], "embed", 64),
    ]
    gate = Barrier(len(inputs), timeout=2)

    def run(args):
        gate.wait()
        return combined(*args)

    with ThreadPoolExecutor(len(inputs)) as pool:
        results = list(pool.map(run, inputs))
    for (items, role, length), actual in zip(inputs, results):
        assert actual == [(role, length, item) for item in items]
    assert sorted(calls) == [("ce", 64, 3), ("ce", 128, 1), ("embed", 64, 2)]
    assert combined([], "ce", 64) == []


def test_batch_failure_releases_all_requests_and_the_next_batch_can_succeed():
    from memory.semantic_embedder import NeuralUnavailable

    class Embedder:
        def __init__(self):
            self.fail = False

        def embed_batch(self, texts, *, is_query):
            assert not is_query
            if self.fail:
                raise NeuralUnavailable("embedding unavailable")
            return [] if "bad" in texts else [[t] for t in texts]

    batch = BatchVectors(Embedder())
    batch.batch.window = 0.05
    gate = Barrier(2, timeout=2)

    def run(text):
        gate.wait()
        return batch(text)

    with ThreadPoolExecutor(2) as pool:
        results = [pool.submit(run, t) for t in ("bad", "other")]
        for result in results:
            with pytest.raises(RuntimeError, match="count mismatch"):
                result.result(timeout=2)
    assert batch("ok") == ["ok"]
    batch.embedder.fail = True
    with pytest.raises(NeuralUnavailable, match="unavailable"):
        batch("fallback")
