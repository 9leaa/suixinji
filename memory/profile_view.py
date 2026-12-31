"""Subject identity, alias parsing, current profile projection, and statement rendering."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import replace
import re

from core.time_tools import beijing_now, parse_iso_datetime

SELF = ("user", "self", "owner", "用户", "我", "本人", "我自己")
_ATTRIBUTES = {
    "work_location": ("工作地点",),
    "residence": ("居住地",),
    "workplace": ("工作单位",),
    "household_registration": ("户籍",),
}

_PERSON_LABEL = re.compile(
    r"(?:我的?)?(同事|领导|朋友|发小|客户|同学|室友|老师|同桌|同伴|邻居|妻子|丈夫|父亲|母亲|"
    r"[堂表师学][兄哥弟姐妹]|叔叔|阿姨|[哥弟姐妹爸妈]{2})([\u4e00-\u9fff]{2,4}|[a-z]{2,24})"
)
_CALLERS = r"(?:大家|家人|(?:同事|朋友|同学|队友|组员)们|[家圈队群组班]里(?:的)?人)(?:都|常)?"
_ALIAS_AFTER = (
    r"又名|也叫|别名|别称|昵称|绰号|外号|小名|人称|被(?:叫|称|喊)(?:作|做|为)|"
    rf"被?{_CALLERS}(?:叫|称|喊)(?:作|做|为|他|她)?"
)
ALIAS_MARKERS = rf"{_ALIAS_AFTER}|{_CALLERS}管"
_NAME_WITH_ALIAS = re.compile(
    rf"([\u4e00-\u9fff·]{{2,10}})[（(](?:{_ALIAS_AFTER})(?:是|为|叫)?"
    r'[“「‘"]?([\u4e00-\u9fff]{2,4}|[a-z][a-z0-9_-]{1,23})[”」’"]?[）)]',
    re.I,
)


def subject_id(value: str | None) -> str:
    name = str(value or "user").strip().casefold()
    return "user" if name in SELF else name


def subject_of(card) -> str:
    return subject_id(card.payload.get("assignee" if card.memory_type == "task" else "subject"))


def person_name(label: str) -> str:
    """Split a literal parenthetical nickname, never arbitrary bracketed identity qualifiers."""
    match = _NAME_WITH_ALIAS.fullmatch(label)
    if match and match[1] not in SELF and match[2] not in SELF and match[1] != match[2]:
        return match[1]
    return label


def person_labels(name: str) -> set[str]:
    """Read-only lookup for a literal relationship and name, never a fuzzy name merge."""
    base = person_name(name)
    match = _PERSON_LABEL.fullmatch(base)
    labels = {base} if base != name else set()
    if match:
        labels.update(match.groups())
    return labels


def explicit_alias(owner: str, quote: str) -> str:
    """A literal naming relation, never a shared substring or a graph traversal."""
    if owner == "user" or len(owner) < 2 or re.search(r"可能|如果|不再|不是|并非|未曾|没叫|以前|过去|[?？]", quote):
        return ""
    if owner in quote.casefold():
        owner = person_name(owner)
    match = re.search(
        rf"(?:{re.escape(owner)}[（(，, ]?(?:的)?(?:{_ALIAS_AFTER})(?:是|为|叫)?|"
        rf"{_CALLERS}管{re.escape(owner)}(?:叫|喊|称作))[“「‘\"]?"
        r"([\u4e00-\u9fff]{2,4}|[a-z][a-z0-9_-]{1,23})[”」’\"]?(?=[）)，,。；;！!\s]|$)",
        quote.casefold(),
    )
    return match[1] if match and match[1] != owner and match[1] not in SELF else ""


def profile_attribute(card) -> str | None:
    if card.memory_type != "semantic":
        return None
    pred = card.payload.get("predicate")
    return pred if pred in _ATTRIBUTES else None


def present(card, now=None, *, include_withdrawals: bool = False) -> bool:
    """Only explicit, non-expired observations may establish a current profile."""
    if card.status != "active" or not card.evidences or card.assertion_kind in {"inferred", "hypothetical", "uncertain", "question"}:
        return False
    if card.payload.get("historical_only"):
        return False
    if not include_withdrawals and (card.payload.get("retracted") or card.payload.get("withdrawn")):
        return False
    if card.payload.get("attitude") == "不确定" or card.payload.get("polarity") == "uncertain":
        return False
    now = now or beijing_now()
    start = parse_iso_datetime(str(card.payload.get("valid_from") or ""), date_end_of_day=False)
    end = parse_iso_datetime(str(card.payload.get("valid_until") or ""))
    return (not start or start <= now) and (not end or now < end)


def current_view(card):
    """Keep provenance of the current claim separate from cumulative revision links."""
    payload = {k: v for k, v in card.payload.items() if k != "previous_values"}
    sources = card.evidences
    if card.memory_type in {"semantic", "preference"} and sources:
        mid = card.scope.get("current_source_note_id")
        sources = tuple(e for e in sources if e.note_id == mid) if mid else sources[-1:]
    if card.memory_type == "task" and sources:
        if refs := card.scope.get("field_sources"):
            sources = tuple(e for e in sources if e.note_id in refs.values())
        else:
            mid = card.scope.get("current_source_note_id")
            sources = tuple(e for e in sources if e.note_id == mid) if mid else sources[-1:]
    current = replace(card, evidences=sources, payload=payload, scope=dict(card.scope, payload=payload))
    if current.memory_type == "semantic" and payload.get("predicate") in _ATTRIBUTES and payload.get("value"):
        text = statement(current)
        current = replace(current, title=text[:80], summary=text)
    return current


def profile_slot(card):
    p = card.payload
    if card.memory_type == "preference":
        return ("preference", str(p.get("target") or card.title).casefold(), tuple(sorted(p.get("conditions") or [])))
    if field := profile_attribute(card):
        return ("semantic", field)
    if card.memory_type == "semantic" and p.get("attribute"):
        return ("attribute", str(p["attribute"]).casefold())
    return ("key", card.memory_type, card.canonical_key or card.memory_id)


def preference_clause(payload: dict) -> str:
    """The complete literal scope and action, with no free-form summary matching."""
    return ("".join(payload.get("conditions") or []) + (payload.get("details") or "")).strip(" ，。；,;！!")


def _daypart_overlap(before, withdrawal) -> bool:
    if not before or not all(
        re.fullmatch(r"(?:每天|每日)?(?:清晨|早晨|早上|上午|中午|午后|下午|傍晚|晚上|夜间)", x) for x in before
    ):
        return False
    periods = withdrawal.payload.get("conditions") or []
    return (
        len(periods) == 1
        and bool(re.fullmatch(r".+期间(?:平时|平常|日常)?", periods[0]))
        and any(re.search(r"(?:彻底|完全|一律|一概)不", e.quote) for e in withdrawal.evidences)
    )


def _narrower_scope(before, after) -> bool:
    def normalized(items):
        return [re.sub(r"^(?:日常|通常|平时|一般|平日)", "", item).removesuffix("时") for item in items]

    new = normalized(after)
    return bool(new) and all(
        not s or any(s == t or (len(s) >= 2 and t.endswith(s)) for t in new) for s in normalized(before)
    )


def profile_assertions(cards, *, same_person: bool = False, aliases=()):
    grouped = defaultdict(list)
    withdrawals = defaultdict(list)
    now = beijing_now()
    for card in cards:
        card = current_view(card)
        if (
            card.memory_type in {"semantic", "preference"}
            and present(card, now, include_withdrawals=True)
            and card.payload.get("predicate") != "intention"
        ):
            owner = None if same_person or subject_of(card) in aliases else subject_of(card)
            slot = profile_slot(card)
            grouped[(owner, slot)].append(card)
            if slot[0] == "preference" and card.payload.get("withdrawn"):
                withdrawals[owner, slot[1]].append(card)
    active, conflicts = [], []
    for (owner, slot), group in grouped.items():
        locked = [c for c in group if c.user_locked]
        eligible = locked or group
        last = max(c.event_time for c in eligible)
        eligible = [c for c in eligible if c.event_time == last]
        claims = {
            (
                bool(c.payload.get("retracted") or c.payload.get("withdrawn")),
                str(c.payload.get("value") or c.payload.get("polarity") or c.summary),
            )
            for c in eligible
        }
        if len(claims) > 1:
            conflicts.append({"reason": "conflicting_assertions", "memory_ids": [c.memory_id for c in eligible]})
        elif present(eligible[0], now):
            card = eligible[0]
            if slot[0] == "preference" and not locked and any(
                w.event_time > last
                and (_narrower_scope(slot[2], w.payload.get("conditions") or []) or _daypart_overlap(slot[2], w))
                for w in withdrawals.get((owner, slot[1]), ())
            ):
                continue
            active.append(card)
    return active, conflicts


def _task_status(p: dict) -> str:
    return (
        "待办"
        if p.get("task_status") != "done"
        else {"cancelled": "已取消", "dropped": "已放弃"}.get(p.get("close_reason"), "已完成")
    )


def task_statement(title: str, p: dict) -> str:
    status = _task_status(p)
    due = p.get("due_at") or p.get("due_expression")
    expression = p.get("due_expression") or ""
    if due and len(due) == 10 and (part := re.search(r"(上午|下午|晚上|早上|中午)$", expression)):
        due += part[1]
    result = f"{title}（{status}）" + (f"，截止 {due}" if due else "")
    details = p.get("description", "")
    if details and details not in result and not re.search(
        r"\d+月|\d{4}-|[今明昨后]天|周[一二三四五六日天]|(?:\d|[零一二三四五六七八九十两])[点:]", details
    ):
        result += "，" + details
    if p.get("location") and p["location"] not in result:
        result += "，地点为" + p["location"]
    if p.get("related_items") and status == "待办":
        result += "，同次安排包括" + "、".join(p["related_items"])
    if p.get("blockers") and status == "待办":
        result += "，阻塞原因是" + "、".join(p["blockers"])
    return result


def statement(card) -> str:
    """Render only values already present in the selected evidence."""
    p = card.payload
    if p.get("retracted") or p.get("withdrawn"):
        return card.summary
    if card.memory_type == "task":
        text = task_statement(card.title, p)
        if p.get("task_status") == "done" and p.get("close_reason") == "cancelled" and card.summary:
            source = card.scope.get("field_sources", {}).get("task_status")
            if any(e.note_id == source and e.quote.startswith((card.summary + "，", card.summary + ",")) for e in card.evidences):
                text += f"，同条记录还提到“{card.summary}”"
        return text
    if p.get("predicate") == "intention":
        return f"{card.event_time[:10]} 记录的打算为“{card.summary}”"
    if card.memory_type == "preference" and p.get("target"):
        attitude = p.get("attitude") or {"positive": "喜欢", "negative": "不喜欢", "neutral": "无所谓"}.get(p.get("polarity"))
        if attitude:
            who = "我" if subject_of(card) == "user" else p.get("subject")
            when = "、".join(p.get("conditions") or [])
            except_for = "、".join(p.get("exceptions") or [])
            result = (f"{when}，" if when else "") + f"{who}{attitude}{p['target']}"
            if except_for:
                result += "，" + (except_for if re.search(r"例外|除外|除非", except_for) else "例外为" + except_for)
            detail = (p.get("details") or "").strip(" ，。！？；,;!?")
            if detail and detail not in result and p["target"] not in detail:
                for e in card.evidences:
                    if p["target"] not in e.quote:
                        continue
                    clauses = re.split(r"[，。；,;\n]", e.quote)
                    if detail in clauses:
                        result += "，" + detail
                        break
                    clause = next((s for s in clauses if detail in s and p["target"] in s), "")
                    if clause and not re.search(r"不再|曾经|以前|过去", clause):
                        return f"{who}的偏好记录为“{clause}”"
            return result
    if card.memory_type == "semantic" and p.get("predicate") in _ATTRIBUTES and p.get("value"):
        who = "我" if subject_of(card) == "user" else p.get("subject")
        result = f"{who}的{_ATTRIBUTES[p['predicate']][0]}是{p['value']}"
        role = p.get("role") or p.get("occupation")
        if role and role not in result:
            result += f"，职业为{role}"
        elif p["predicate"] == "workplace":
            for e in card.evidences:
                clause = e.quote.strip(" ，。！？；,;!?")
                if re.fullmatch(
                    rf"(?:{re.escape(str(who))}|[我他她])?(?:现在|目前)?在{re.escape(str(p['value']))}"
                    r"(?:负责|主管|从事|搞|担任|主持|管理|带领)[^，。！？；,;!?\n]{2,40}",
                    clause,
                ) and not re.search(r"过去|曾经|之前|不再|已离|改为|[原曾拟]任", clause):
                    return f"{who}{clause}" if clause.startswith("在") else clause
        return result
    return card.summary or card.title
