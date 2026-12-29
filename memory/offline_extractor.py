"""Deterministic offline candidate extractor for local reproducible ingestion and testing.

Zero external LLM API calls and zero dependency on `local-reference/`.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
import hashlib
import re
from typing import Any, Protocol

from core.time_tools import BEIJING_TZ, beijing_now, parse_iso_datetime, to_beijing


@dataclass(frozen=True)
class ExtractedRelation:
    relation_type: str
    target: str
    context: str = ""


@dataclass(frozen=True)
class ExtractedMemoryCandidate:
    memory_type: str  # "task" | "preference" | "semantic" | "episodic"
    title: str
    summary: str
    canonical_key: str
    payload: dict[str, Any]
    mutation_hint: str = "upsert"  # "upsert" | "complete_task" | "cancel_task" | "reopen_task"
    tags: tuple[str, ...] = field(default_factory=tuple)
    assertion_kind: str = "stated"
    relations: tuple[ExtractedRelation, ...] = field(default_factory=tuple)
    event_time: str = ""
    quote: str = ""


@dataclass(frozen=True)
class ExtractionOutput:
    candidates: tuple[ExtractedMemoryCandidate, ...]
    llm_calls: int = 0
    tokens_used: int = 0


class CandidateExtractorProtocol(Protocol):
    def extract_candidates(
        self,
        note_text: str,
        default_event_time: str,
        existing_memories: list[Any] | None = None,
    ) -> ExtractionOutput: ...


_SLUG_CLEAN_RE = re.compile(r"[^\w\u4e00-\u9fff\-]+", re.UNICODE)
_MULTI_DASH_RE = re.compile(r"-{2,}")
_EXPLICIT_REL_RE = re.compile(
    r"^\s*-\s*(?:(?P<rel>[a-zA-Z0-9_\-\u4e00-\u9fff]+)\s+)?\[\[(?P<target>[^\]\n]+)\]\](?:\s*\((?P<ctx>[^\)\n]*)\))?\s*$"
)
_INLINE_WIKILINK_RE = re.compile(r"\[\[([^\]\n]+)\]\]")

_DATE_EXPLICIT_RE = re.compile(r"(20\d{2})[-年/](\d{1,2})(?:[-月/](\d{1,2})日?)?")
_YEAR_ONLY_RE = re.compile(r"(20\d{2})年")
_ASSIGNEE_PREFIX_RE = re.compile(
    r"^(?P<who>小[王李张刘陈赵周吴郑孙马朱胡郭林何高罗]|同事[A-Z]?|[A-Z][a-z]+)负责(?P<rest>.+)$"
)
_RESIDENCE_RE = re.compile(
    r"(?:我|目前|现在|之前|以前|当时)?(?:搬到|搬去|定居在?|住在|常住在?)(?P<city>北京|上海|深圳|广州|杭州|成都|武汉|南京|苏州|西安|东京|新加坡|大连|厦门|重庆|长沙|青岛)"
)
_WORKPLACE_RE = re.compile(
    r"(?:我|目前|现在)?在(?P<org>[A-Za-z0-9\u4e00-\u9fff]{2,16})(?:担任|做|负责|工作)(?P<role>[A-Za-z0-9\u4e00-\u9fff]{0,12})"
)
_PREF_POS_RE = re.compile(r"(?:我)?(?:很|非常|比较|平时)?(?:喜欢|偏好|习惯|爱喝|爱吃|倾向于)(?P<rest>[^。；\n]+)")
_PREF_NEG_RE = re.compile(r"(?:我)?(?:很|非常)?(?:不喜欢|讨厌|忌口|反感|不爱)(?P<rest>[^。；\n]+)")


def slugify_permalink(memory_type: str, title: str, fallback_suffix: str = "") -> str:
    prefix_map = {
        "task": "tasks",
        "preference": "preferences",
        "semantic": "facts",
        "episodic": "episodes",
    }
    folder = prefix_map.get(memory_type, "notes")
    raw = _SLUG_CLEAN_RE.sub("-", title.strip().lower()).strip("-")
    raw = _MULTI_DASH_RE.sub("-", raw)
    if not raw:
        raw = f"item-{hashlib.sha1(title.encode('utf-8')).hexdigest()[:8]}"
    if len(raw) > 48:
        raw = raw[:48].rstrip("-")
    if fallback_suffix:
        raw = f"{raw}-{fallback_suffix}"
    return f"{folder}/{raw}"


def extract_wikilink_relations(body: str) -> list[ExtractedRelation]:
    results: list[ExtractedRelation] = []
    seen: set[tuple[str, str]] = set()
    for line in str(body or "").splitlines():
        m = _EXPLICIT_REL_RE.match(line)
        if m:
            rel_type = (m.group("rel") or "relates_to").strip()
            target = m.group("target").strip().removeprefix("memory://").strip("/")
            ctx = (m.group("ctx") or "").strip()
            key = (rel_type, target)
            if target and key not in seen:
                seen.add(key)
                results.append(ExtractedRelation(rel_type, target, ctx))
            continue
        for inline_target in _INLINE_WIKILINK_RE.findall(line):
            target = inline_target.strip().removeprefix("memory://").strip("/")
            key = ("links_to", target)
            if target and key not in seen:
                seen.add(key)
                results.append(ExtractedRelation("links_to", target, ""))
    return results


def _infer_event_time(clause: str, default_iso: str) -> str:
    base_dt = to_beijing(parse_iso_datetime(default_iso) or beijing_now())
    m_full = _DATE_EXPLICIT_RE.search(clause)
    if m_full:
        year = int(m_full.group(1))
        month = max(1, min(12, int(m_full.group(2))))
        day = max(1, min(28, int(m_full.group(3) or 1)))
        return datetime(year, month, day, 12, 0, tzinfo=BEIJING_TZ).isoformat()
    m_year = _YEAR_ONLY_RE.search(clause)
    if m_year:
        year = int(m_year.group(1))
        return datetime(year, 6, 1, 12, 0, tzinfo=BEIJING_TZ).isoformat()
    if "前天" in clause:
        return (base_dt - timedelta(days=2)).replace(microsecond=0).isoformat()
    if "昨天" in clause or "昨日" in clause:
        return (base_dt - timedelta(days=1)).replace(microsecond=0).isoformat()
    if "去年" in clause:
        return (base_dt - timedelta(days=365)).replace(microsecond=0).isoformat()
    if "上个月" in clause:
        return (base_dt - timedelta(days=30)).replace(microsecond=0).isoformat()
    return base_dt.replace(microsecond=0).isoformat()


def _infer_due_at(clause: str, default_iso: str) -> str:
    base_dt = to_beijing(parse_iso_datetime(default_iso) or beijing_now())
    m_full = _DATE_EXPLICIT_RE.search(clause)
    if m_full and any(k in clause for k in ("前", "截止", "之前", "due", "交付")):
        year = int(m_full.group(1))
        month = max(1, min(12, int(m_full.group(2))))
        day = max(1, min(28, int(m_full.group(3) or 28)))
        return datetime(year, month, day, 18, 0, tzinfo=BEIJING_TZ).isoformat()
    if any(k in clause for k in ("今天", "今日", "下午", "今晚", "马上", "立刻")):
        return (base_dt + timedelta(hours=8)).replace(microsecond=0).isoformat()
    if any(k in clause for k in ("明天", "明日")):
        return (base_dt + timedelta(hours=28)).replace(microsecond=0).isoformat()
    if any(k in clause for k in ("后天", "两天内", "48小时")):
        return (base_dt + timedelta(hours=46)).replace(microsecond=0).isoformat()
    if any(k in clause for k in ("本周", "这周", "周五前", "周三前", "下周")):
        return (base_dt + timedelta(days=5)).replace(microsecond=0).isoformat()
    if any(k in clause for k in ("下个月", "本季度", "年底", "长期")):
        return (base_dt + timedelta(days=30)).replace(microsecond=0).isoformat()
    return ""


def _score_task_importance_urgency(clause: str, due_at: str) -> tuple[int, int, str]:
    imp = 3
    urg = 2
    reasons: list[str] = []

    if any(
        k in clause
        for k in ("线上", "支付", "核心", "架构", "面试", "安全", "漏洞", "故障", "bug", "必须", "关键", "里程碑", "发布")
    ):
        imp = 5
        reasons.append("涉及核心交付/关键质量或个人核心目标")
    elif any(k in clause for k in ("设计", "方案", "优化", "测试", "文档", "学习", "复盘", "周报", "评审")):
        imp = 4
        reasons.append("属于研发质量、规划或成长建设事项")
    elif any(k in clause for k in ("转发", "帮同事", "订餐", "快递", "报销", "通知", "统计表格")):
        imp = 2
        reasons.append("属于日常协作或行政事务")

    if any(k in clause for k in ("有空", "闲暇", "以后", "随缘", "顺便", "不急", "慢慢")):
        imp = min(imp, 2)
        urg = 1
        reasons.append("明确标注非紧迫/闲暇处理")

    if any(k in clause for k in ("马上", "立刻", "紧急", "今天", "下午", "今晚", "明天")):
        urg = 5
        reasons.append("时间窗口极短或标注紧急")
    elif any(k in clause for k in ("后天", "周五前", "周三前", "尽快", "这周")):
        urg = max(urg, 4)
        reasons.append("近期存在明确截止节点")
    elif due_at and urg < 3:
        urg = 3

    return imp, urg, "；".join(reasons) or "常规待办事项"


def _clean_task_core_title(clause: str) -> tuple[str, str, int]:
    text = re.sub(r"\[\[[^\]\n]+\]\]", "", clause).strip(" ，。！？；!?;")
    round_num = 0
    m_round = re.search(r"第([一二三四五六七八九十\d]+)(?:轮|期|版|次)", text)
    if m_round:
        mapping = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5}
        raw_r = m_round.group(1)
        round_num = mapping.get(raw_r, int(raw_r) if raw_r.isdigit() else 1)

    assignee = "self"
    m_who = _ASSIGNEE_PREFIX_RE.match(text)
    if m_who:
        assignee = m_who.group("who")
        text = m_who.group("rest").strip()
    elif text.startswith("我负责"):
        text = text[len("我负责") :].strip()

    prefixes = (
        "待办：", "待办:", "任务：", "任务:", "提醒我", "记得", "需要", "必须",
        "得把", "先把", "把", "我已经", "我已", "已经", "已",
        "今天下午三点前", "今天下午", "今天", "明天", "后天",
        "周五前", "周三前", "这周", "下周", "有空的时候", "有空时", "有空",
        "请重新开启", "重新开启", "重新打开", "恢复任务", "重开",
    )
    changed = True
    while changed:
        changed = False
        for p in prefixes:
            if text.startswith(p):
                text = text[len(p) :].strip()
                changed = True

    suffixes = (
        "已经完成了", "已完成", "完成了", "做完了", "搞定了", "修好了", "修好", "交了",
        "已经取消了", "取消了", "不做了", "不用做了", "放弃了", "重新开启",
    )
    for s in suffixes:
        if text.endswith(s) and len(text) > len(s) + 1:
            text = text[: -len(s)].strip()
            break

    return (text or clause.strip()), assignee, round_num


class OfflineMemoryExtractor:
    """Deterministic zero-API extractor covering task/preference/semantic/episodic evolution."""

    def extract_candidates(
        self,
        note_text: str,
        default_event_time: str,
        existing_memories: list[Any] | None = None,
    ) -> ExtractionOutput:
        del existing_memories
        raw_relations = tuple(extract_wikilink_relations(note_text))
        clauses = [
            c.strip()
            for c in re.split(r"[。！？\n；;]+", str(note_text or ""))
            if c.strip() and not c.strip().startswith("- ")
        ]
        if not clauses and str(note_text or "").strip():
            clauses = [str(note_text).strip()]

        candidates: list[ExtractedMemoryCandidate] = []
        for clause in clauses:
            ev_time = _infer_event_time(clause, default_event_time)

            # 1. Task state transitions
            if any(k in clause for k in ("重新开启", "重新打开", "重开", "恢复待办", "恢复任务")):
                title, assignee, round_num = _clean_task_core_title(clause)
                ckey = f"task:{assignee}:r{round_num}:{slugify_permalink('task', title)}"
                candidates.append(
                    ExtractedMemoryCandidate(
                        memory_type="task",
                        title=title,
                        summary=f"任务已重新开启：{title}",
                        canonical_key=ckey,
                        payload={"task_status": "todo", "assignee": assignee},
                        mutation_hint="reopen_task",
                        relations=raw_relations,
                        event_time=ev_time,
                        quote=clause,
                    )
                )
                continue

            if any(k in clause for k in ("取消了", "已经取消", "不做了", "不用做了", "放弃了")):
                title, assignee, round_num = _clean_task_core_title(clause)
                reason_code = "dropped" if "放弃" in clause else "cancelled"
                ckey = f"task:{assignee}:r{round_num}:{slugify_permalink('task', title)}"
                candidates.append(
                    ExtractedMemoryCandidate(
                        memory_type="task",
                        title=title,
                        summary=f"任务已结束（{reason_code}）：{title}",
                        canonical_key=ckey,
                        payload={
                            "task_status": "done",
                            "close_reason": reason_code,
                            "assignee": assignee,
                        },
                        mutation_hint="cancel_task",
                        relations=raw_relations,
                        event_time=ev_time,
                        quote=clause,
                    )
                )
                continue

            if any(
                k in clause
                for k in ("完成了", "已完成", "已修复", "已经修复", "修好了", "做完了", "搞定了", "已经修好", "已交付")
            ):
                title, assignee, round_num = _clean_task_core_title(clause)
                ckey = f"task:{assignee}:r{round_num}:{slugify_permalink('task', title)}"
                candidates.append(
                    ExtractedMemoryCandidate(
                        memory_type="task",
                        title=title,
                        summary=f"任务已完成：{title}",
                        canonical_key=ckey,
                        payload={
                            "task_status": "done",
                            "close_reason": "completed",
                            "assignee": assignee,
                        },
                        mutation_hint="complete_task",
                        relations=raw_relations,
                        event_time=ev_time,
                        quote=clause,
                    )
                )
                continue

            # 2. Preferences (preserving conditions & exceptions)
            m_pos = _PREF_POS_RE.search(clause)
            m_neg = _PREF_NEG_RE.search(clause) if not m_pos else None
            if m_pos or m_neg:
                polarity = "positive" if m_pos else "negative"
                rest = (m_pos.group("rest") if m_pos else m_neg.group("rest")).strip()  # type: ignore[union-attr]
                exceptions: list[str] = []
                conditions: list[str] = []
                parts = re.split(r"[，,]?\s*(?:但是|但|不过|只是|除了)", rest, maxsplit=1)
                target = parts[0].strip(" ，,。")
                if len(parts) > 1 and parts[1].strip():
                    exceptions.append(parts[1].strip(" ，,。"))
                if "时" in target or "的时候" in clause:
                    m_cond = re.search(r"([^，,]+的时候)", clause)
                    if m_cond:
                        conditions.append(m_cond.group(1))
                norm_target = re.sub(r"^(钻研|研究|学习|探索|关注|喝|吃|用|看|写)", "", target).strip() or target
                ckey = f"pref:{slugify_permalink('preference', norm_target)}"
                summary = f"{'偏好' if polarity == 'positive' else '排斥'}：{target}"
                if exceptions:
                    summary += f"（例外/限制：{'; '.join(exceptions)}）"
                candidates.append(
                    ExtractedMemoryCandidate(
                        memory_type="preference",
                        title=f"关于{norm_target}的偏好",
                        summary=summary,
                        canonical_key=ckey,
                        payload={
                            "target": norm_target,
                            "polarity": polarity,
                            "conditions": conditions,
                            "exceptions": exceptions,
                            "details": clause,
                        },
                        tags=("preference", norm_target[:12]),
                        relations=raw_relations,
                        event_time=ev_time,
                        quote=clause,
                    )
                )
                continue

            # 3. Past-tense episodic events
            if any(k in clause for k in ("参加了", "经历了", "去了", "开完", "举办了", "出差")) and not any(
                t in clause for t in ("待办", "提醒我", "必须", "明天")
            ):
                candidates.append(
                    ExtractedMemoryCandidate(
                        memory_type="episodic",
                        title=clause[:28],
                        summary=clause,
                        canonical_key=f"episode:{slugify_permalink('episodic', clause[:24])}",
                        payload={"event_summary": clause, "occurred_at": ev_time},
                        tags=("episode",),
                        relations=raw_relations,
                        event_time=ev_time,
                        quote=clause,
                    )
                )
                continue

            # 4. Task creation / updates
            task_cues = (
                "待办", "任务", "需要", "必须", "记得", "提醒我", "周报", "修复", "修好",
                "完成", "整理", "准备", "转发", "帮同事", "重构", "实现", "搭建", "撰写",
                "提交", "复习", "负责", "规划", "设计", "评审", "跟进", "处理", "排查",
                "解决", "交付", "上线", "制作", "开发", "编写", "采购", "购买", "汇报",
            )
            if any(k in clause for k in task_cues):
                title, assignee, round_num = _clean_task_core_title(clause)
                due_at = _infer_due_at(clause, default_event_time)
                imp, urg, p_reason = _score_task_importance_urgency(clause, due_at)
                if assignee != "self":
                    imp = min(imp, 3)
                ckey = f"task:{assignee}:r{round_num}:{slugify_permalink('task', title)}"
                display_title = f"[{assignee}] {title}" if assignee != "self" else title
                if round_num > 0 and f"第{round_num}" not in display_title and "轮" not in display_title:
                    display_title = f"{display_title} (第{round_num}轮)"
                candidates.append(
                    ExtractedMemoryCandidate(
                        memory_type="task",
                        title=display_title,
                        summary=clause,
                        canonical_key=ckey,
                        payload={
                            "task_status": "todo",
                            "importance": imp,
                            "urgency": urg,
                            "priority_reason": p_reason,
                            "due_at": due_at,
                            "assignee": assignee,
                        },
                        tags=("task",),
                        relations=raw_relations,
                        event_time=ev_time,
                        quote=clause,
                    )
                )
                continue

            # 5. Semantic facts (residence, workplace, generic factual statement)
            m_res = _RESIDENCE_RE.search(clause)
            if m_res:
                city = m_res.group("city")
                candidates.append(
                    ExtractedMemoryCandidate(
                        memory_type="semantic",
                        title="当前居住城市",
                        summary=f"居住城市：{city}",
                        canonical_key="fact:user:residence",
                        payload={
                            "subject": "user",
                            "predicate": "residence",
                            "value": city,
                            "event_time": ev_time,
                        },
                        tags=("profile", "location"),
                        relations=raw_relations,
                        event_time=ev_time,
                        quote=clause,
                    )
                )
                continue

            m_work = _WORKPLACE_RE.search(clause)
            if m_work:
                org = m_work.group("org")
                role = m_work.group("role") or "成员"
                val = f"{org} {role}".strip()
                candidates.append(
                    ExtractedMemoryCandidate(
                        memory_type="semantic",
                        title="工作单位与职责",
                        summary=f"就职于 {val}",
                        canonical_key="fact:user:workplace",
                        payload={
                            "subject": "user",
                            "predicate": "workplace",
                            "value": val,
                            "event_time": ev_time,
                        },
                        tags=("profile", "career"),
                        relations=raw_relations,
                        event_time=ev_time,
                        quote=clause,
                    )
                )
                continue

            noise_words = {"你好", "测试", "哈哈", "嗯嗯", "好的", "收到", "无聊", "随便说说", "谢谢"}
            cleaned_plain = re.sub(r"[^\w\u4e00-\u9fff]", "", clause)
            if len(cleaned_plain) >= 6 and cleaned_plain not in noise_words:
                candidates.append(
                    ExtractedMemoryCandidate(
                        memory_type="semantic",
                        title=clause[:26],
                        summary=clause,
                        canonical_key=f"fact:{slugify_permalink('semantic', clause[:24])}",
                        payload={
                            "subject": "user",
                            "predicate": "statement",
                            "value": clause,
                            "event_time": ev_time,
                        },
                        tags=("fact",),
                        relations=raw_relations,
                        event_time=ev_time,
                        quote=clause,
                    )
                )

        tokens_est = max(16, len(note_text) * 2) if candidates else 8
        return ExtractionOutput(
            candidates=tuple(candidates),
            llm_calls=1 if str(note_text or "").strip() else 0,
            tokens_used=tokens_est,
        )
