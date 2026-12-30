"""In-process LRU for numeric inference results. Inference runs outside the lock."""
from array import array
from collections import OrderedDict
from concurrent.futures import Future
from hashlib import sha256
import math
from threading import Lock


class InferenceCache:
    """Store doubles without Python float objects or the input strings."""

    def __init__(self, capacity: int):
        self.capacity = capacity
        self.rows = OrderedDict()
        self.lock = Lock()
        self.hits = 0
        self.pending = {}
        self.joined = 0

    def __len__(self):
        with self.lock:
            return len(self.rows)

    def fetch(self, texts, predict, *, setting, query=None):
        # Keep query and document identities separate. A delimiter in
        # either string must not change how a pair is interpreted.
        owner = sha256(query.encode()).digest() if query is not None else None
        keys = [(setting, owner, sha256(t.encode()).digest()) for t in texts]
        found, missing, waits = {}, {}, {}
        with self.lock:
            for key, text in zip(keys, texts):
                if key in self.rows:
                    self.hits += 1
                    self.rows.move_to_end(key)
                    found[key] = self.rows[key]
                elif key in self.pending:
                    if key not in waits:
                        waits[key] = self.pending[key]
                        self.joined += 1
                else:
                    waits[key] = self.pending[key] = Future()
                    missing[key] = text
        # Resolve all keys owned by this caller before waiting for anyone
        # else. Concurrent, partially overlapping batches cannot form a cycle.
        if missing:
            try:
                values = predict(list(missing.values()))
                computed = {}
                if values is not None:
                    if len(values) != len(missing):
                        raise ValueError("inference output count mismatch")
                    computed = {k: array("d", row) for k, row in zip(missing, values)}
                    if any(not all(map(math.isfinite, row)) for row in computed.values()):
                        raise ValueError("non-finite inference output")
            except BaseException as exc:
                with self.lock:
                    for key in missing:
                        self.pending.pop(key).set_exception(exc)
                raise
            with self.lock:
                for k, row in computed.items():
                    self.rows[k] = row
                    self.rows.move_to_end(k)
                    if len(self.rows) > self.capacity:
                        self.rows.popitem(last=False)
                for k in missing:
                    self.pending.pop(k).set_result(computed.get(k))
        for k, future in waits.items():
            row = future.result()
            if row is None:
                return None
            found[k] = row
        # Copy returned rows, including repeated entries within a batch.
        return [found[k].tolist() for k in keys]
