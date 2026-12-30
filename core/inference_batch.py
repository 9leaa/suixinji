"""Join concurrent calls by settings and return each caller's result slice."""

from concurrent.futures import Future
from contextlib import nullcontext
from threading import Lock
import time


class CallBatch:
    """The first caller runs one bounded cohort. Equal inputs stay independent."""

    def __init__(self, predict, window_ms, *, resource=None):
        if window_ms < 0:
            raise ValueError("batch window must be nonnegative")
        self.predict = predict
        self.window = window_ms / 1000
        self.lock = Lock()
        self.pending = {}
        self.resource = resource if resource is not None else nullcontext()

    def _run(self, inputs, settings):
        return self.predict(inputs, *settings)

    def __call__(self, items, *settings):
        if not items:
            return []
        if not self.window:
            with self.resource:
                return self.predict(items, *settings)
        future = Future()
        with self.lock:
            group = self.pending.setdefault(settings, [])
            leader = not group
            group.append((items, future))
        if leader:
            time.sleep(self.window)
            # Keep a busy device's next batch open until the device is
            # actually available. Never hold the admission lock while waiting.
            try:
                with self.resource:
                    with self.lock:
                        self.pending.pop(settings)
                    inputs = [x for batch, _ in group for x in batch]
                    outputs = self._run(inputs, settings)
                if len(outputs) != len(inputs):
                    raise RuntimeError("batch output count mismatch")
            except Exception as exc:
                for _, waiter in group:
                    waiter.set_exception(exc)
            else:
                start = 0
                for batch, waiter in group:
                    waiter.set_result(outputs[start:start + len(batch)])
                    start += len(batch)
        return future.result()


class InferenceBatch(CallBatch):
    """Only pure inference calls may share the result for equal inputs."""

    def _run(self, inputs, settings):
        distinct = list(dict.fromkeys(inputs))
        values = self.predict(distinct, *settings)
        if len(values) != len(distinct):
            raise RuntimeError("inference output count mismatch")
        lookup = dict(zip(distinct, values))
        return [lookup[x] for x in inputs]
