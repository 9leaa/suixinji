"""Run one role per process against the isolated distributed evaluation DB."""

import argparse
import logging
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
import os
import time
from sqlalchemy import text
from sqlalchemy.exc import OperationalError
from core.settings import LLM_CONCURRENCY_LIMIT
from core.inference_batch import CallBatch, InferenceBatch
from infrastructure.database import get_engine
from memory.distributed_write import Pipeline, RECOVERY_QUOTAS
from memory.pg_evidence_store import PostgresEvidenceStore
from memory.llm_helper import LLMHelper
from memory.semantic_embedder import PluggableEmbedder
from repositories.postgres.outbox import relay_outbox_batch
from repositories.postgres.tasks import claim_tasks, commit_prepared_tasks, enqueue_due_retries
from runtime.streams.client import StreamClient
from runtime.streams.worker import StreamWorker


class BatchVectors:
    """Coalesce simultaneous model calls without holding a database session."""

    def __init__(self, embedder):
        self.embedder = embedder
        self.batch = InferenceBatch(self.encode, window_ms=int(os.getenv("WRITE_EMBED_BATCH_MS", "10")))

    def encode(self, texts):
        vectors = self.embedder.embed_batch(texts, is_query=False)
        if self.embedder.active_backend == "offline_hash":
            raise RuntimeError("embedding backend unavailable")
        return vectors

    def __call__(self, content):
        return self.batch([content])[0]


class ParallelWorker(StreamWorker):
    def __init__(self, *args, concurrency, **kwargs):
        super().__init__(*args, **kwargs)
        self.concurrency = concurrency
        self.pool = ThreadPoolExecutor(max_workers=concurrency, thread_name_prefix=self.task_type)
        self.pending = set()
        # Keep extraction and space heads independent. Their admission
        # latency also delays every following message in the same space.
        ms = int(os.getenv("WRITE_EMBED_DB_BATCH_MS", "3")) if self.task_type == "write_embed" and concurrency > 1 else 0
        self.claims = CallBatch(self._claim_many, ms) if ms else None
        self.commits = CallBatch(commit_prepared_tasks, ms) if ms else None
        self.acks = CallBatch(self._ack_many, 1) if concurrency > 1 else None

    def _claim_many(self, task_ids):
        return claim_tasks(task_ids, self.worker_id, task_type=self.task_type)

    def _ack_many(self, message_ids):
        # A database batch can release more threads than the Redis pool
        # has connections. XACK accepts all proven IDs in the same group.
        self.client.ack(self.task_type, *message_ids)
        return [None] * len(message_ids)

    def _ack(self, message_id):
        if self.acks:
            self.acks([message_id])
        else:
            super()._ack(message_id)

    def _claim(self, task_id):
        if self.claims:
            return self.claims([task_id])[0]
        return super()._claim(task_id)

    def _commit_prepared(self, task, apply_in_session):
        if self.commits:
            try:
                return self.commits([(task, apply_in_session)])[0]
            except Exception as exc:
                # The transaction rolled back, or its outcome is unknown.
                # Recheck each lease in its own transaction before retrying
                # the SQL-only callback. Never repeat model inference here.
                logging.warning("Retrying fenced vector commit individually after %s", type(exc).__name__)
        return super()._commit_prepared(task, apply_in_session)

    def run_forever(self):
        with self.pool:
            super().run_forever()

    def run_once(self, *, block_ms=1000):
        # A slow model call must not stall other messages behind a batch barrier.
        if len(self.pending) >= self.concurrency:
            wait(self.pending, return_when=FIRST_COMPLETED)
        # A failed XACK can affect a whole group. Drain the finished group
        # before propagating the error so there is only one backoff.
        done = {future for future in self.pending if future.done()}
        self.pending.difference_update(done)
        for future in done:
            future.result()
        slots = self.concurrency - len(self.pending)
        # A continuously nonempty stream must not starve work abandoned by
        # a crashed process. The staggered interval bounds reclaim traffic.
        messages = self._reclaim_if_due(count=slots)
        if not messages:
            messages = self.client.read(self.task_type, self.worker_id, count=slots, block_ms=block_ms)
        for message in messages:
            self.pending.add(self.pool.submit(self._handle, message))
        return len(messages)


def build_pipeline(store, role):
    mode = os.getenv("WRITE_EXTRACT_MODE", "single")
    if mode not in ("single", "dual", "dual_v3"):
        raise ValueError("WRITE_EXTRACT_MODE must be single, dual or dual_v3")
    if role not in ("extract", "commit"):
        return Pipeline(store)
    llm = LLMHelper() if os.getenv("WRITE_LLM") == "1" else None
    if llm and not llm.enabled:
        raise RuntimeError("Missing model credentials")
    extractor = None
    if mode in ("dual", "dual_v3"):
        if not llm:
            raise RuntimeError("Dual extraction requires WRITE_LLM=1")
        if role == "extract":
            if mode == "dual_v3":
                from memory.anchored_extraction import AnchoredExtractor as Extractor
            else:
                from memory.dual_extraction import DualExtractor as Extractor
            extractor = Extractor(llm, max_workers=LLM_CONCURRENCY_LIMIT)
    return Pipeline(store, llm, extractor=extractor, inline_commit=role == "extract" and os.getenv("WRITE_INLINE_COMMIT") == "1")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("role", choices=["relay", "extract", "commit", "embed"])
    role = parser.parse_args().role
    url = os.environ["DATABASE_URL"]
    if os.getenv("TRACETODO_DISTRIBUTED") != "1" or os.getenv("TRACETODO_EVAL_PG_URL", url) != url:
        raise RuntimeError("Explicit distributed mode and one isolated DATABASE_URL required")
    endpoint = os.getenv("TRACETODO_EMBED_URL")
    embedder = PluggableEmbedder(embed_url=endpoint) if endpoint else None
    store = PostgresEvidenceStore(url, engine=get_engine(), embedder=embedder)
    pipeline = build_pipeline(store, role)
    client = StreamClient()
    if role != "relay":
        args = ("write_" + role, pipeline.handle)
        if pipeline.extractor:
            worker = ParallelWorker(*args, client=client, concurrency=max(1, LLM_CONCURRENCY_LIMIT // 2))
        elif role in ("extract", "commit") and pipeline.llm:
            worker = ParallelWorker(*args, client=client, concurrency=LLM_CONCURRENCY_LIMIT)
        else:
            # Keep local work bounded separately from remote model slots.
            if role == "embed" and embedder:
                pipeline.encode = BatchVectors(embedder)
            default = "16" if role == "embed" and embedder else "4"
            slots = int(os.getenv("WRITE_" + role.upper() + "_CONCURRENCY", default))
            if slots < 1:
                raise ValueError("worker concurrency must be positive")
            worker = ParallelWorker(*args, client=client, concurrency=slots)
        try:
            worker.run_forever()
        finally:
            if pipeline.extractor:
                pipeline.extractor.close()
        return
    while True:
        try:
            relay(pipeline, store, client)
        except OperationalError:
            logging.warning("Write relay lost database access, retrying in 2s")
            time.sleep(2)


def relay(pipeline, store, client):
    idle = 0.002
    deadline = 0
    while True:
        if time.monotonic() >= deadline:
            pipeline.recover()
            with store.read_conn() as c:
                ids = []
                for role, quota in RECOVERY_QUOTAS:
                    ids.extend(c.execute(
                        text("""SELECT id FROM tasks WHERE status='retry' AND task_type=:role
                            AND next_retry_at<=now() ORDER BY next_retry_at,created_at,id LIMIT :quota"""),
                        dict(role=role, quota=quota),
                    ).scalars())
            if ids:
                enqueue_due_retries(task_ids=ids, limit=100)
            deadline = time.monotonic() + 2
        report = relay_outbox_batch(client, limit=100)
        if report["published"]:
            idle = 0.002
        else:
            time.sleep(idle)
            idle = min(0.05, idle * 2)


if __name__ == "__main__":
    main()
