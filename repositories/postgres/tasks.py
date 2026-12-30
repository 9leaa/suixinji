"""文件作用：Task 与 attempt 数据访问。

项目关系：本文件依赖 `core.settings`、`infrastructure.database`、`infrastructure.schema`、`memory.models` 等 6 个模块；被 `apps.outbox_relay`、`apps.scheduler`、`runtime.streams.worker`、`tests.test_stage5_dispatch_performance` 等 5 个模块。
"""



from __future__ import annotations

from core.lifecycle import traced

from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import func, or_, select, text, tuple_, update
from sqlalchemy.dialects.postgresql import insert

from infrastructure.database import session_scope
from core.settings import TASK_LEASE_SECONDS
from infrastructure.schema import OutboxEvent, Task, TaskAttempt
from memory.models import new_id
from repositories.postgres.common import DEFAULT_TENANT_ID, ensure_tenant_space, parse_datetime
from repositories.postgres.dispatch import (
    activate_task_in_session,
    complete_inbox_stage_in_session,
    finalize_inbox_in_session,
    mark_inbox_memory_completed_in_session,
)


def create_task(task: dict[str, Any]) -> bool:
    """函数功能：`create_task` 负责创建 task，服务于本文件职责：Task 与 attempt 数据访问。
    传参：
        task: task 参数，由调用方传入，类型为 `dict[str, Any]`。
    返回结果说明：
        返回 `bool`，表示判断、写入或处理是否成功。
    """
    space_id = str(task["space_id"])
    tenant_id = str(task.get("tenant_id") or DEFAULT_TENANT_ID)
    with session_scope() as session:
        space_id = ensure_tenant_space(session, space_id, tenant_id=tenant_id)
        created = session.execute(
            insert(Task)
            .values(
                id=str(task["id"]),
                task_type=str(task["task_type"]),
                tenant_id=tenant_id,
                space_id=space_id,
                source_message_id=task.get("source_message_id"),
                idempotency_key=str(task["idempotency_key"]),
                status=str(task.get("status") or "queued"),
                priority=int(task.get("priority") or 0),
                attempt_count=int(task.get("attempt_count") or 0),
                failure_count=int(task.get("failure_count") or 0),
                defer_count=int(task.get("defer_count") or 0),
                max_attempts=int(task.get("max_attempts") or 3),
                payload_json=dict(task.get("payload") or task.get("payload_json") or {}),
                next_retry_at=parse_datetime(task["next_retry_at"]) if task.get("next_retry_at") else None,
            )
            .on_conflict_do_nothing(index_elements=[Task.idempotency_key])
            .returning(Task.id)
        ).scalar_one_or_none()
        return created is not None


def get_task(task_id: str) -> dict[str, Any] | None:
    """函数功能：`get_task` 负责获取 task，服务于本文件职责：Task 与 attempt 数据访问。
    传参：
        task_id: 任务标识，用于查询、更新或幂等处理任务状态，类型为 `str`。
    返回结果说明：
        返回 `dict[str, Any] | None`，表示结构化结果、载荷或状态映射。
    """
    with session_scope() as session:
        row = session.get(Task, task_id)
        if row is None:
            return None
        return {column.name: getattr(row, column.name) for column in Task.__table__.columns}


def update_task_status(task_id: str, status: str, **updates: Any) -> None:
    """函数功能：`update_task_status` 负责更新 task status，服务于本文件职责：Task 与 attempt 数据访问。
    传参：
        task_id: 任务标识，用于查询、更新或幂等处理任务状态，类型为 `str`。
        status: status 参数，由调用方传入，类型为 `str`。
        **updates: updates 参数，由调用方传入，类型为 `Any`。
    返回结果说明：
        无返回值；主要通过副作用、状态更新、持久化写入或断言体现结果。
    """
    allowed = {
        "attempt_count",
        "failure_count",
        "defer_count",
        "next_retry_at",
        "started_at",
        "completed_at",
        "last_error",
    }
    values = {key: value for key, value in updates.items() if key in allowed}
    values["status"] = status
    with session_scope() as session:
        session.execute(update(Task).where(Task.id == task_id).values(**values))


@traced('PostgreSQL · 认领与租约', 'database')
def claim_task(task_id: str, worker_id: str, *, stale_after_seconds: int = TASK_LEASE_SECONDS) -> dict[str, Any] | None:
    """函数功能：`claim_task` 负责认领 task，服务于本文件职责：Task 与 attempt 数据访问。
    传参：
        task_id: 任务标识，用于查询、更新或幂等处理任务状态，类型为 `str`。
        worker_id: worker id 参数，由调用方传入，类型为 `str`。
        stale_after_seconds: stale after seconds 参数，由调用方传入，类型为 `int`，默认值为 `TASK_LEASE_SECONDS`。
    返回结果说明：
        返回 `dict[str, Any] | None`，表示结构化结果、载荷或状态映射。
    """
    return claim_tasks([task_id], worker_id, stale_after_seconds=stale_after_seconds)[0]


def claim_tasks(task_ids, worker_id, *, task_type=None, stale_after_seconds=TASK_LEASE_SECONDS):
    """One lock order and one fresh lease per task. Duplicate deliveries have one owner."""
    with session_scope() as session:
        now = session.execute(text("SELECT clock_timestamp()")).scalar_one()
        stale_before = now - timedelta(seconds=max(1, stale_after_seconds))
        lease_expires_at = now + timedelta(seconds=max(1, int(stale_after_seconds)))
        rows = session.execute(
            text(
                """
                WITH candidate AS (
                    SELECT task.*
                    FROM tasks AS task
                    WHERE task.id = ANY(:task_ids)
                      AND (CAST(:task_type AS TEXT) IS NULL OR task.task_type = :task_type)
                      AND task.status NOT IN ('blocked', 'cancelled', 'completed', 'dead_letter')
                      AND (task.next_retry_at IS NULL OR task.next_retry_at <= :now)
                      AND (
                          task.status <> 'running'
                          OR (task.lease_expires_at IS NOT NULL AND task.lease_expires_at <= :now)
                          OR (
                              task.lease_expires_at IS NULL
                              AND (task.started_at IS NULL OR task.started_at <= :stale_before)
                          )
                      )
                    ORDER BY task.id FOR UPDATE
                ), expired_attempt AS (
                    UPDATE task_attempts AS attempt
                    SET status = 'lease_expired', finished_at = :now
                    FROM candidate
                    WHERE candidate.status = 'running'
                      AND attempt.task_id = candidate.id
                      AND attempt.attempt_no = candidate.attempt_count
                      AND attempt.status = 'running'
                    RETURNING attempt.task_id
                ), claimed AS (
                    UPDATE tasks AS task
                    SET status = 'running',
                        started_at = :now,
                        attempt_count = candidate.attempt_count + 1,
                        claimed_by = :worker_id,
                        lease_token = replace(gen_random_uuid()::text, '-', ''),
                        lease_expires_at = :lease_expires_at,
                        claim_version = candidate.claim_version + 1
                    FROM candidate
                    WHERE task.id = candidate.id
                    RETURNING task.*,
                              candidate.status AS previous_status,
                              candidate.claimed_by AS previous_claimed_by,
                              candidate.lease_expires_at AS previous_lease_expires_at
                ), recorded_attempt AS (
                    INSERT INTO task_attempts(task_id, worker_id, attempt_no, status, started_at)
                    SELECT id, :worker_id, attempt_count, 'running', :now
                    FROM claimed
                    RETURNING task_id
                )
                SELECT claimed.*
                FROM claimed
                JOIN recorded_attempt ON recorded_attempt.task_id = claimed.id
                """
            ),
            {
                "task_ids": task_ids,
                "task_type": task_type,
                "worker_id": worker_id,
                "lease_expires_at": lease_expires_at,
                "now": now,
                "stale_before": stale_before,
            },
        ).mappings().all()
        claimed = {row["id"]: dict(row) for row in rows}
        return [claimed.pop(tid, None) for tid in task_ids]


def renew_task_lease(
    task_id: str,
    *,
    lease_token: str,
    claim_version: int,
    lease_seconds: int = TASK_LEASE_SECONDS,
    session_role: str | None = None,
) -> bool:
    """函数功能：`renew_task_lease` 负责处理 renew task lease，服务于本文件职责：Task 与 attempt 数据访问。
    传参：
        task_id: 任务标识，用于查询、更新或幂等处理任务状态，类型为 `str`。
        lease_token: lease token 参数，由调用方传入，类型为 `str`。
        claim_version: claim version 参数，由调用方传入，类型为 `int`。
        lease_seconds: lease seconds 参数，由调用方传入，类型为 `int`，默认值为 `TASK_LEASE_SECONDS`。
        session_role: session role 参数，由调用方传入，类型为 `str | None`，默认值为 `None`。
    返回结果说明：
        返回 `bool`，表示判断、写入或处理是否成功。
    """
    with session_scope(role=session_role) as session:
        now = func.clock_timestamp()
        renewed = session.execute(
            update(Task)
            .where(
                Task.id == task_id,
                Task.status == "running",
                Task.lease_token == lease_token,
                Task.claim_version == int(claim_version),
            )
            .where(Task.lease_expires_at > now)
            .values(lease_expires_at=now + timedelta(seconds=max(1, int(lease_seconds))))
            .returning(Task.id)
        ).scalar_one_or_none()
        return renewed is not None


def _owned_running_task(
    session: Any,
    task_id: str,
    *,
    lease_token: str,
    claim_version: int,
    now: datetime,
) -> Task | None:
    """函数功能：`_owned_running_task` 负责处理 owned running task，服务于本文件职责：Task 与 attempt 数据访问。
    传参：
        session: 数据库会话或运行会话对象，由调用方管理生命周期，类型为 `Any`。
        task_id: 任务标识，用于查询、更新或幂等处理任务状态，类型为 `str`。
        lease_token: lease token 参数，由调用方传入，类型为 `str`。
        claim_version: claim version 参数，由调用方传入，类型为 `int`。
        now: now 参数，由调用方传入，类型为 `datetime`。
    返回结果说明：
        返回 `Task | None`；未命中或无需处理时可返回 `None`。
    """
    return session.execute(
        select(Task)
        .where(
            Task.id == task_id,
            Task.status == "running",
            Task.lease_token == lease_token,
            Task.claim_version == int(claim_version),
            Task.lease_expires_at > now,
        )
        .with_for_update()
    ).scalar_one_or_none()


def _complete_task_with_inbox_outcome(
    session: Any,
    task_id: str,
    *,
    lease_token: str,
    claim_version: int,
    inbox_id: str,
    note_completed: bool,
    memory_completed: bool,
    finalize: bool,
    now: datetime,
) -> bool:
    """函数功能：`_complete_task_with_inbox_outcome` 负责完成 task with inbox outcome，服务于本文件职责：Task 与 attempt 数据访问。
    传参：
        session: 数据库会话或运行会话对象，由调用方管理生命周期，类型为 `Any`。
        task_id: 任务标识，用于查询、更新或幂等处理任务状态，类型为 `str`。
        lease_token: lease token 参数，由调用方传入，类型为 `str`。
        claim_version: claim version 参数，由调用方传入，类型为 `int`。
        inbox_id: inbox id 参数，由调用方传入，类型为 `str`。
        note_completed: note completed 参数，由调用方传入，类型为 `bool`。
        memory_completed: memory completed 参数，由调用方传入，类型为 `bool`。
        finalize: finalize 参数，由调用方传入，类型为 `bool`。
        now: now 参数，由调用方传入，类型为 `datetime`。
    返回结果说明：
        返回 `bool`，表示判断、写入或处理是否成功。
    """
    completed = session.execute(
        text(
            """
            WITH target_inbox AS MATERIALIZED (
                SELECT inbox.id, inbox.tenant_id, inbox.space_id, inbox.sequence_no
                FROM inbox_messages AS inbox
                WHERE inbox.id = :inbox_id
            ), locked_inbox AS MATERIALIZED (
                SELECT target_inbox.*,
                       pg_advisory_xact_lock(
                           hashtext(target_inbox.tenant_id || ':' || target_inbox.space_id)
                       ) AS lock_acquired
                FROM target_inbox
            ), completed AS (
                UPDATE tasks AS task
                SET status = 'completed',
                    completed_at = :now,
                    next_retry_at = NULL,
                    last_error = NULL,
                    claimed_by = NULL,
                    lease_token = NULL,
                    lease_expires_at = NULL
                FROM locked_inbox
                WHERE task.id = :task_id
                  AND task.tenant_id = locked_inbox.tenant_id
                  AND task.space_id = locked_inbox.space_id
                  AND task.status = 'running'
                  AND task.lease_token = :lease_token
                  AND task.claim_version = :claim_version
                  AND task.lease_expires_at > :now
                RETURNING task.id, task.attempt_count
            ), completed_attempt AS (
                UPDATE task_attempts AS attempt
                SET status = 'completed', finished_at = :now
                FROM completed
                WHERE attempt.task_id = completed.id
                  AND attempt.attempt_no = completed.attempt_count
                RETURNING attempt.task_id
            ), updated_inbox AS (
                UPDATE inbox_messages AS inbox
                SET note_status = CASE
                        WHEN :note_completed THEN 'completed' ELSE inbox.note_status
                    END,
                    note_completed_at = CASE
                        WHEN :note_completed THEN :now ELSE inbox.note_completed_at
                    END,
                    memory_status = CASE
                        WHEN :memory_completed THEN 'completed' ELSE inbox.memory_status
                    END,
                    memory_completed_at = CASE
                        WHEN :memory_completed THEN :now ELSE inbox.memory_completed_at
                    END,
                    status = CASE
                        WHEN :finalize AND inbox.status NOT IN ('processed', 'failed')
                            THEN 'processed'
                        ELSE inbox.status
                    END
                FROM completed, locked_inbox
                WHERE inbox.id = locked_inbox.id
                RETURNING inbox.id, inbox.space_id, inbox.sequence_no,
                          inbox.note_status, inbox.memory_status, inbox.status
            ), progress AS (
                SELECT space.id AS space_id,
                       updated_inbox.sequence_no,
                       GREATEST(
                           space.note_watermark,
                           COALESCE(
                               (
                                   SELECT MIN(candidate.sequence_no) - 1
                                   FROM inbox_messages AS candidate
                                   WHERE candidate.space_id = space.id
                                     AND candidate.sequence_no > space.note_watermark
                                     AND CASE
                                         WHEN candidate.id = updated_inbox.id
                                             THEN updated_inbox.note_status
                                         ELSE candidate.note_status
                                     END NOT IN ('completed', 'failed')
                               ),
                               (
                                   SELECT MAX(candidate.sequence_no)
                                   FROM inbox_messages AS candidate
                                   WHERE candidate.space_id = space.id
                                     AND candidate.sequence_no > space.note_watermark
                               ),
                               space.note_watermark
                           )
                       ) AS note_watermark,
                       GREATEST(
                           space.memory_watermark,
                           COALESCE(
                               (
                                   SELECT MIN(candidate.sequence_no) - 1
                                   FROM inbox_messages AS candidate
                                   WHERE candidate.space_id = space.id
                                     AND candidate.sequence_no > space.memory_watermark
                                     AND CASE
                                         WHEN candidate.id = updated_inbox.id
                                             THEN updated_inbox.memory_status
                                         ELSE candidate.memory_status
                                     END NOT IN ('completed', 'failed')
                               ),
                               (
                                   SELECT MAX(candidate.sequence_no)
                                   FROM inbox_messages AS candidate
                                   WHERE candidate.space_id = space.id
                                     AND candidate.sequence_no > space.memory_watermark
                               ),
                               space.memory_watermark
                           )
                       ) AS memory_watermark
                FROM updated_inbox
                JOIN spaces AS space ON space.id = updated_inbox.space_id
            ), updated_space AS (
                UPDATE spaces AS space
                SET note_watermark = progress.note_watermark,
                    memory_watermark = progress.memory_watermark,
                    processed_sequence_no = CASE
                        WHEN :finalize
                            THEN GREATEST(space.processed_sequence_no, progress.sequence_no)
                        ELSE space.processed_sequence_no
                    END
                FROM progress
                WHERE space.id = progress.space_id
                RETURNING space.id, space.note_watermark, space.memory_watermark
            ), activated AS (
                UPDATE tasks AS task
                SET status = 'queued',
                    next_retry_at = NULL,
                    claimed_by = NULL,
                    lease_token = NULL,
                    lease_expires_at = NULL
                FROM updated_space
                WHERE task.space_id = updated_space.id
                  AND task.status = 'blocked'
                  AND (
                      COALESCE(task.payload_json ->> 'consistency', 'weak') NOT IN ('note', 'memory')
                      OR (
                          task.payload_json ->> 'consistency' = 'note'
                          AND COALESCE(
                              NULLIF(task.payload_json ->> 'required_watermark', '')::bigint,
                              0
                          ) <= updated_space.note_watermark
                      )
                      OR (
                          task.payload_json ->> 'consistency' = 'memory'
                          AND COALESCE(
                              NULLIF(task.payload_json ->> 'required_watermark', '')::bigint,
                              0
                          ) <= updated_space.memory_watermark
                      )
                  )
                RETURNING task.id, task.task_type, task.attempt_count, task.payload_json
            ), published AS (
                INSERT INTO outbox_events(
                    id, event_type, aggregate_type, aggregate_id, payload_json,
                    status, publish_attempt_count, max_attempts
                )
                SELECT 'event_' || MD5(activated.id || ':' || (activated.attempt_count + 1)::text),
                       'task.requested',
                       'task',
                       activated.id,
                       jsonb_build_object(
                           'task_id', activated.id,
                           'task_type', activated.task_type,
                           'attempt', activated.attempt_count + 1,
                           '_trace', COALESCE(activated.payload_json -> '_trace', '{}'::jsonb),
                           'requested_at', :now
                       ),
                       'pending',
                       0,
                       10
                FROM activated
                ON CONFLICT (id) DO NOTHING
                RETURNING aggregate_id
            )
            SELECT id FROM completed
            """
        ),
        {
            "task_id": task_id,
            "lease_token": lease_token,
            "claim_version": int(claim_version),
            "inbox_id": inbox_id,
            "note_completed": bool(note_completed),
            "memory_completed": bool(memory_completed),
            "finalize": bool(finalize),
            "now": now,
        },
    ).scalar_one_or_none()
    return completed is not None


@traced('PostgreSQL · 完成任务与水位线', 'database')
def complete_task(
    task_id: str,
    *,
    lease_token: str,
    claim_version: int,
    release_inbox_id: str | None = None,
    activate_task_id: str | None = None,
    note_ready_inbox_id: str | None = None,
    memory_ready_inbox_id: str | None = None,
    ingest_complete_inbox_id: str | None = None,
) -> bool:
    """函数功能：`complete_task` 负责完成 task，服务于本文件职责：Task 与 attempt 数据访问。
    传参：
        task_id: 任务标识，用于查询、更新或幂等处理任务状态，类型为 `str`。
        lease_token: lease token 参数，由调用方传入，类型为 `str`。
        claim_version: claim version 参数，由调用方传入，类型为 `int`。
        release_inbox_id: release inbox id 参数，由调用方传入，类型为 `str | None`，默认值为 `None`。
        activate_task_id: activate task id 参数，由调用方传入，类型为 `str | None`，默认值为 `None`。
        note_ready_inbox_id: note ready inbox id 参数，由调用方传入，类型为 `str | None`，默认值为 `None`。
        memory_ready_inbox_id: memory ready inbox id 参数，由调用方传入，类型为 `str | None`，默认值为 `None`。
        ingest_complete_inbox_id: ingest complete inbox id 参数，由调用方传入，类型为 `str | None`，默认值为 `None`。
    返回结果说明：
        返回 `bool`，表示判断、写入或处理是否成功。
    """
    outcomes = [release_inbox_id, activate_task_id, note_ready_inbox_id, memory_ready_inbox_id, ingest_complete_inbox_id]
    if sum(value is not None for value in outcomes) > 1:
        raise ValueError("a task may produce only one Inbox/dependency outcome")
    now = datetime.now().astimezone()
    with session_scope() as session:
        inbox_outcome = (
            (note_ready_inbox_id, True, False, False),
            (memory_ready_inbox_id, False, True, True),
            (ingest_complete_inbox_id, True, True, True),
            (release_inbox_id, False, False, True),
        )
        for inbox_id, note_completed, memory_completed, finalize in inbox_outcome:
            if inbox_id is not None:
                return _complete_task_with_inbox_outcome(
                    session,
                    task_id,
                    lease_token=lease_token,
                    claim_version=claim_version,
                    inbox_id=inbox_id,
                    note_completed=note_completed,
                    memory_completed=memory_completed,
                    finalize=finalize,
                    now=now,
                )
        if not any(outcomes):
            completed = session.execute(
                text(
                    """
                    WITH completed AS (
                        UPDATE tasks
                        SET status = 'completed',
                            completed_at = :now,
                            next_retry_at = NULL,
                            last_error = NULL,
                            claimed_by = NULL,
                            lease_token = NULL,
                            lease_expires_at = NULL
                        WHERE id = :task_id
                          AND status = 'running'
                          AND lease_token = :lease_token
                          AND claim_version = :claim_version
                          AND lease_expires_at > :now
                        RETURNING id, attempt_count
                    ), completed_attempt AS (
                        UPDATE task_attempts AS attempt
                        SET status = 'completed', finished_at = :now
                        FROM completed
                        WHERE attempt.task_id = completed.id
                          AND attempt.attempt_no = completed.attempt_count
                        RETURNING attempt.task_id
                    )
                    SELECT id FROM completed
                    """
                ),
                {
                    "task_id": task_id,
                    "lease_token": lease_token,
                    "claim_version": int(claim_version),
                    "now": now,
                },
            ).scalar_one_or_none()
            return completed is not None
        row = _owned_running_task(
            session,
            task_id,
            lease_token=lease_token,
            claim_version=claim_version,
            now=now,
        )
        if row is None:
            return False
        row.status = "completed"
        row.completed_at = now
        row.next_retry_at = None
        row.last_error = None
        row.claimed_by = None
        row.lease_token = None
        row.lease_expires_at = None
        session.execute(
            update(TaskAttempt)
            .where(TaskAttempt.task_id == task_id, TaskAttempt.attempt_no == row.attempt_count)
            .values(status="completed", finished_at=now)
        )
        if activate_task_id:
            activate_task_in_session(session, activate_task_id)
        elif note_ready_inbox_id:
            complete_inbox_stage_in_session(session, note_ready_inbox_id, note=True)
        elif memory_ready_inbox_id:
            complete_inbox_stage_in_session(session, memory_ready_inbox_id, memory=True, finalize=True)
        elif ingest_complete_inbox_id:
            complete_inbox_stage_in_session(
                session,
                ingest_complete_inbox_id,
                note=True,
                memory=True,
                finalize=True,
            )
        elif release_inbox_id:
            complete_inbox_stage_in_session(session, release_inbox_id, finalize=True)
        return True


def _barrier_inbox_id(row: Task) -> str | None:
    """函数功能：`_barrier_inbox_id` 负责处理 barrier inbox id，服务于本文件职责：Task 与 attempt 数据访问。
    传参：
        row: row 参数，由调用方传入，类型为 `Task`。
    返回结果说明：
        返回 `str | None`；未命中或无需处理时可返回 `None`。
    """
    payload = dict(row.payload_json or {})
    value = payload.get("barrier_inbox_id") or payload.get("inbox_id")
    return str(value) if value else None


def _cancel_blocked_dependents(session: Any, parent_task_id: str, error: str, now: datetime) -> None:
    """函数功能：`_cancel_blocked_dependents` 负责处理 cancel blocked dependents，服务于本文件职责：Task 与 attempt 数据访问。
    传参：
        session: 数据库会话或运行会话对象，由调用方管理生命周期，类型为 `Any`。
        parent_task_id: parent task id 参数，由调用方传入，类型为 `str`。
        error: 当前捕获的异常对象，类型为 `str`。
        now: now 参数，由调用方传入，类型为 `datetime`。
    返回结果说明：
        无返回值；主要通过副作用、状态更新、持久化写入或断言体现结果。
    """
    rows = list(
        session.execute(
            select(Task)
            .where(
                Task.status == "blocked",
                Task.payload_json["parent_task_id"].as_string() == parent_task_id,
            )
            .with_for_update()
        ).scalars()
    )
    for dependent in rows:
        dependent.status = "cancelled"
        dependent.completed_at = now
        dependent.last_error = f"parent task failed: {error}"[:2000]


@traced('PostgreSQL · 失败与重试', 'database')
def fail_task(
    task_id: str,
    error: str,
    *,
    retry_delay_seconds: float,
    lease_token: str,
    claim_version: int,
) -> str:
    """函数功能：`fail_task` 负责处理 fail task，服务于本文件职责：Task 与 attempt 数据访问。
    传参：
        task_id: 任务标识，用于查询、更新或幂等处理任务状态，类型为 `str`。
        error: 当前捕获的异常对象，类型为 `str`。
        retry_delay_seconds: retry delay seconds 参数，由调用方传入，类型为 `float`。
        lease_token: lease token 参数，由调用方传入，类型为 `str`。
        claim_version: claim version 参数，由调用方传入，类型为 `int`。
    返回结果说明：
        返回 `str`，通常是格式化后的文本、标识或路径。
    """
    now = datetime.now().astimezone()
    with session_scope() as session:
        row = _owned_running_task(
            session,
            task_id,
            lease_token=lease_token,
            claim_version=claim_version,
            now=now,
        )
        if row is None:
            return "stale"
        row.failure_count += 1
        exhausted = row.failure_count >= row.max_attempts
        row.status = "dead_letter" if exhausted else "retry"
        row.last_error = error[:2000]
        row.next_retry_at = None if exhausted else now + timedelta(seconds=max(0.1, retry_delay_seconds))
        row.completed_at = now if exhausted else None
        row.claimed_by = None
        row.lease_token = None
        row.lease_expires_at = None
        session.execute(
            update(TaskAttempt)
            .where(TaskAttempt.task_id == task_id, TaskAttempt.attempt_no == row.attempt_count)
            .values(
                status="dead_letter" if exhausted else "failed",
                finished_at=now,
                error_type=error.split(":", 1)[0][:255],
                error_summary=error[:2000],
            )
        )
        if exhausted:
            payload = dict(row.payload_json or {})
            if payload.get("inbox_id"):
                _cancel_blocked_dependents(session, row.id, error, now)
            barrier_inbox_id = _barrier_inbox_id(row)
            if barrier_inbox_id:
                if row.task_type == "memory":
                    mark_inbox_memory_completed_in_session(
                        session,
                        barrier_inbox_id,
                        success=False,
                        error=error,
                    )
                finalize_inbox_in_session(session, barrier_inbox_id, success=False, error=error)
        return row.status


def defer_task(
    task_id: str,
    reason: str,
    *,
    retry_delay_seconds: float,
    lease_token: str,
    claim_version: int,
) -> bool:
    """函数功能：`defer_task` 负责处理 defer task，服务于本文件职责：Task 与 attempt 数据访问。
    传参：
        task_id: 任务标识，用于查询、更新或幂等处理任务状态，类型为 `str`。
        reason: reason 参数，由调用方传入，类型为 `str`。
        retry_delay_seconds: retry delay seconds 参数，由调用方传入，类型为 `float`。
        lease_token: lease token 参数，由调用方传入，类型为 `str`。
        claim_version: claim version 参数，由调用方传入，类型为 `int`。
    返回结果说明：
        返回 `bool`，表示判断、写入或处理是否成功。
    """
    now = datetime.now().astimezone()
    with session_scope() as session:
        row = _owned_running_task(
            session,
            task_id,
            lease_token=lease_token,
            claim_version=claim_version,
            now=now,
        )
        if row is None:
            return False
        row.status = "retry"
        row.defer_count += 1
        row.last_error = reason[:2000]
        row.next_retry_at = now + timedelta(seconds=max(0.1, retry_delay_seconds))
        row.claimed_by = None
        row.lease_token = None
        row.lease_expires_at = None
        session.execute(
            update(TaskAttempt)
            .where(TaskAttempt.task_id == task_id, TaskAttempt.attempt_no == row.attempt_count)
            .values(status="deferred", finished_at=now, error_summary=reason[:2000])
        )
        return True


def enqueue_due_retries(*, limit: int = 50, task_ids: list[str] | None = None) -> int:
    """函数功能：`enqueue_due_retries` 负责处理 enqueue due retries，服务于本文件职责：Task 与 attempt 数据访问。
    传参：
        limit: 数量上限，用于限制返回、扫描或处理规模，类型为 `int`，默认值为 `50`。
        task_ids: task ids 参数，由调用方传入，类型为 `list[str] | None`，默认值为 `None`。
    返回结果说明：
        返回 `int`，表示计算得到的数值结果。
    """
    now = datetime.now().astimezone()
    count = 0
    with session_scope() as session:
        statement = select(Task).where(Task.status == "retry", or_(Task.next_retry_at.is_(None), Task.next_retry_at <= now))
        if task_ids is not None:
            statement = statement.where(Task.id.in_(task_ids))
        rows = list(
            session.execute(
                statement.order_by(Task.next_retry_at, Task.created_at)
                .limit(max(1, int(limit)))
                .with_for_update(skip_locked=True)
            ).scalars()
        )
        for row in rows:
            event_id = new_id("event")
            session.add(
                OutboxEvent(
                    id=event_id,
                    event_type="task.requested",
                    aggregate_type="task",
                    aggregate_id=row.id,
                    payload_json={"task_id": row.id, "task_type": row.task_type, "attempt": row.attempt_count + 1, "_trace": dict((row.payload_json or {}).get("_trace") or {}), "requested_at": now.isoformat()},
                )
            )
            row.status = "queued"
            row.next_retry_at = None
            row.claimed_by = None
            row.lease_token = None
            row.lease_expires_at = None
            count += 1
    return count

def commit_prepared_task(task, apply_in_session):
    """Atomically apply a prepared mutation and close its attempt before ACK."""
    return commit_prepared_tasks([(task, apply_in_session)])[0]


def commit_prepared_tasks(prepared):
    """Fence each item independently. A cohort contains only deferred vector writes."""
    if len(prepared) > 1 and any(t["task_type"] != "write_embed" for t, _ in prepared):
        raise ValueError("only vector writes can share a commit")
    with session_scope() as session:
        ids = [t["id"] for t, _ in prepared]
        rows = {row.id: row for row in session.scalars(
            select(Task).where(Task.id.in_(ids)).order_by(Task.id).with_for_update()
        )}
        now = session.execute(text("SELECT clock_timestamp()")).scalar_one()
        accepted = [False] * len(prepared)
        owned = []
        for i, (task, apply) in enumerate(prepared):
            row = rows.get(task["id"])
            if (row is None or row.status != "running" or row.lease_token != task["lease_token"]
                    or row.claim_version != task["claim_version"] or row.lease_expires_at <= now):
                continue
            del rows[row.id]
            accepted[i] = True
            owned.append((row, apply))
        if not owned:
            return accepted
        # Lock source rows in a deterministic order, after task rows. The
        # callbacks re-read the exact revision and checksum under this lock.
        if len(owned) > 1:
            owned.sort(key=lambda pair: (pair[0].payload_json["kind"] != "note",
                                         pair[0].space_id, pair[0].payload_json["oid"]))
        for _, apply in owned:
            apply(session)
        finished = session.execute(text("SELECT clock_timestamp()")).scalar_one()
        if any(row.lease_expires_at <= finished for row, _ in owned):
            raise RuntimeError("lease expired during commit")
        for row, _ in owned:
            row.status = "completed"
            row.completed_at = finished
            row.claimed_by = row.lease_token = row.lease_expires_at = None
            row.last_error = row.next_retry_at = None
        attempts = [(row.id, row.attempt_count) for row, _ in owned]
        session.execute(update(TaskAttempt).where(
            tuple_(TaskAttempt.task_id, TaskAttempt.attempt_no).in_(attempts)
        ).values(status="completed", finished_at=finished))
        return accepted
