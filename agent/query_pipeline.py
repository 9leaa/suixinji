"""Stages for the legacy /ask entry point; independent from ASK V2."""
from dataclasses import dataclass, field, asdict
import json
import re
import shlex

from agent.query_intent import classify_query_intent, route_for_intent
from core import settings
from core.sensitive import mentions_sensitive_topic
from core.answer_grounding import identity_for_run
from core.lifecycle import traced
from memory.trace import add_step, finish_trace, start_trace


@dataclass
class AskState:
    space_id: str
    question: str
    context: object
    trace: dict
    observations: list = field(default_factory=list)
    evidence: list = field(default_factory=list)
    decisions: dict = field(default_factory=dict)


def exact_route(question):
    """Only explicit command syntax bypasses the model."""
    for command, key in (("type", "type"), ("类型", "type"), ("tag", "tags"), ("标签", "tags")):
        match = re.fullmatch(r"/" + command + r"\s+(.+)", question)
        if match:
            value = match[1].strip()
            return {"action": "filter_notes", "args": {key: [value] if key == "tags" else value, "limit": 30}}
    text = question.removeprefix("/filter ")
    if not re.fullmatch(r"(?:type|tag|tags)\s*=.+", text):
        return None
    args = {"limit": 30}
    try:
        for token in shlex.split(text):
            key, value = token.split("=", 1)
            if key not in {"type", "tag", "tags"} or not value:
                return None
            args["type" if key == "type" else "tags"] = value if key == "type" else value.split(",")
    except ValueError:
        return None
    return {"action": "filter_notes", "args": args}


def merge_evidence(current, rows):
    from agent import query_agent as qa
    merged = {}
    for row in current + qa._evidence_items(rows):
        ident = row.get("id") or row.get("memory_id")
        if ident:
            merged[("memory" if row.get("memory_type") else "note", ident)] = row
    return list(merged.values())


def run_tool(state, route, stage):
    from agent import query_agent as qa
    action, args = route["action"], route["args"]
    add_step(state.trace, "query_routed", input_summary={"stage": stage}, output_summary={"tool": action, "args": args})
    result = qa._run_tool(state.space_id, action, args, trace=state.trace, hook_context=state.context)
    rows = qa._evidence_items(result)
    if action == "search_tasks" and args.get("view") == "timeline":
        from memory.service import _task_status_relevance_decision, _task_status_query_anchor
        anchor = _task_status_query_anchor(state.question)
        decisions = [{"id": row.get("id"), "memory_id": row.get("memory_id"), "content": row.get("content"),
                      **(_task_status_relevance_decision(row, query=state.question, anchor=anchor)
                         if row.get("memory_type") == "task" else {"accepted": False, "reason": "不是任务类型"})} for row in rows]
        accepted = [row for row, decision in zip(rows, decisions) if decision["accepted"]]
        add_step(state.trace, "task_timeline_identity_checked", input_summary={"query": state.question}, output_summary={
            "accepted_ids": qa._result_ids(accepted), "rejected_ids": [d["id"] for d in decisions if not d["accepted"]],
            "input_count": len(rows), "output_count": len(accepted), "decisions": decisions,
            "method": "固定规则，不调用模型；主题连续匹配或文字重合度 ≥ 0.45；无主题时检索分数 ≥ 0.62"})
        rows = result = accepted
    if args.get("date_range") and action != "list_tasks" and any(row.get("memory_type") == "task" for row in rows):
        from agent.query_dates import task_dates, task_date_matches
        accepted = []
        for row in rows:
            if row.get("memory_type") != "task":
                continue
            record = qa.get_memory(row.get("memory_id") or row["id"])
            if record is None:
                continue
            times = task_dates(record)
            matches = task_date_matches(times, args["date_range"])
            known = any(times.get(key) for key in ("recorded", "completion_recorded", "period_start", "period_end", "due"))
            if matches or not known:
                accepted.append({**row, "date_evidence": times, "date_matches": matches, "date_unknown": not known})
        rows = result = accepted
    state.observations.append({"tool": action, "args": args, "result": result})
    state.evidence = merge_evidence(state.evidence, rows)
    add_step(state.trace, "retrieval_result", output_summary={"stage": stage, "tool": action, "result_count": len(rows),
             "records": [{k: row.get(k) for k in ("id", "score", "lexical_score", "semantic_score", "memory_type")} for row in rows]})
    return rows


def finish(state, answer, source):
    from agent import query_agent as qa
    cited_ids = state.context.metadata.get("answer_citation_ids") if state.context is not None else None
    sources = state.evidence if cited_ids is None else [row for row in state.evidence if row.get("id") in cited_ids]
    answer = qa._with_sources(answer, sources)
    qa._log_final_answer(state.space_id, answer, source=source, observations=state.observations)
    qa._store_answer_evidence(state.context, answer_source=source, selected_evidence=state.evidence, observations=state.observations)
    add_step(state.trace, "answer_generated", output_summary={"source": source, "evidence_ids": qa._result_ids(sources), "retrieved_ids": qa._result_ids(state.evidence)})
    add_step(state.trace, "answer_returned", output_summary={"answer_len": len(answer), **({"answer": answer} if settings.FACT_MEMORY_ENABLED else {})})
    finish_trace(state.trace)
    return answer


def citation_owners(evidence):
    """Resolve IDs visible in retrieved cards to their top-level evidence IDs."""
    owners = {}
    for row in evidence:
        parent = row.get("id")
        if not parent:
            continue
        owners.setdefault(parent, set()).add(parent)
        children = [*row.get("sources", []), *row.get("details", [])]
        for detail in row.get("details", []):
            children.extend(detail.get("sources", []))
        for child in children:
            if child.get("id"):
                owners.setdefault(child["id"], set()).add(parent)
    return owners


def accept_answer(state, data):
    """Validate references, resolving card details and sources to their parent."""
    ids = data.get("evidence_ids")
    owners = citation_owners(state.evidence)
    answer = str(data.get("final_answer") or "").strip()
    if not answer or not isinstance(ids, list) or any(not isinstance(i, str) or i not in owners for i in ids):
        add_step(state.trace, "answer_citations_rejected", status="partial", reason="invalid_answer_or_unknown_citation")
        return None
    constraints = state.context.metadata.get("query_constraints", {}) if state.context else {}
    inventory = constraints.get("task_inventory")
    if inventory is not None:
        items = data.get("task_items")
        allowed = {item["number"]: item["id"] for item in inventory}
        if not isinstance(items, list):
            return None
        selected = []
        for item in items:
            if not isinstance(item, dict) or type(item.get("number")) is not int or allowed.get(item["number"]) != item.get("evidence_id") or not isinstance(item.get("text"), str):
                return None
            selected.append(item["number"])
        if len(selected) != len(set(selected)) or set(ids) != {item["evidence_id"] for item in items}:
            return None
        scope = data.get("selection_scope")
        if scope not in {"all", "filtered"} or (scope == "all" and set(selected) != set(allowed)):
            return None
        # Numbering is rendered from validated model selections, never rewritten by prose.
        if re.search(r"任务\s*\d+|(?m:^\s*\d+[.、：:])", answer):
            return None
        answer += "\n\n" + "\n\n".join(f"任务 {item['number']}：{item['text']}" for item in items)
    interpretation = data.get("interpretation")
    if constraints.get("date_range"):
        if not isinstance(interpretation, str) or not interpretation.strip():
            return None
        add_step(state.trace, "query_date_interpretation", output_summary={"date_range": constraints["date_range"], "interpretation": interpretation})
    resolved = list(dict.fromkeys(parent for ident in ids for parent in sorted(owners[ident])))
    if state.context is not None:
        state.context.metadata["answer_citation_ids"] = resolved
        update = data.get("session_update")
        if isinstance(update, dict):
            state.context.metadata["session_update"] = update
    add_step(state.trace, "answer_evidence_cited", output_summary={"ids": resolved, "model_ids": ids})
    # Keep the full evidence snapshot, including same-source records, for inspection.
    return answer if ids else "没有找到可直接支持回答的记录，暂时无法确认。"


@traced('空结果补救', 'agent', exclude=('state',))
def remedy(state, max_steps):
    from agent import query_agent as qa
    tools = {"search_notes", "get_note", "get_related_notes", "search_memories", "search_tasks"}
    seen = set()
    def fingerprint(action, args):
        aliases = {"semantic_search": "search_notes", "memory_note_fallback": "search_notes", "memory_search": "search_memories", "task_status_search": "search_tasks"}
        return aliases.get(action, action), str(args.get("query", args.get("note_id", ""))).strip()
    for observation in state.observations:
        seen.add(fingerprint(observation["tool"], observation["args"]))
    for step in range(min(2, max(1, max_steps))):
        try:
            data = qa._complete_json_with_hooks(state.context, name="query_react", system_prompt=qa.REMEDY_SYSTEM_PROMPT,
                user_prompt=json.dumps({"question": state.question, "observations": state.observations, "current_user": identity_for_run(state.context)}, ensure_ascii=False),
                llm_task="query_complex_reasoning")
        except Exception as error:
            add_step(state.trace, "react_remedy", status="partial", error=type(error).__name__, output_summary={"step": step + 1})
            break
        if data.get("final_answer"):
            answer = accept_answer(state, data)
            add_step(state.trace, "react_remedy", output_summary={"step": step + 1, "direct_answer": answer is not None}, reason="answer" if answer else "invalid_citations")
            if answer:
                return answer
            continue
        action, args = data.get("action"), data.get("args")
        if action not in tools or not isinstance(args, dict):
            add_step(state.trace, "react_remedy", status="partial", reason="invalid_tool", output_summary={"step": step + 1})
            continue
        key = fingerprint(action, args)
        if key in seen:
            add_step(state.trace, "react_remedy", status="partial", reason="duplicate_query", output_summary={"step": step + 1, "tool": action, "args": args})
            continue
        seen.add(key)
        rows = run_tool(state, {"action": action, "args": args}, "remedy")
        add_step(state.trace, "react_remedy", output_summary={"step": step + 1, "tool": action, "args": args, "result_count": len(rows), "direct_answer": False})
    return None


def answer_inventory(state, route, decision):
    from agent import query_agent as qa
    from agent.query_dates import task_dates, task_date_matches
    from memory.task_commands import _snapshot
    from memory.workflow import stable_id
    from memory import repository, task_cards
    from infrastructure.redis_lock import coordinated_lock
    context = state.context
    owner = str(context.metadata.get("access_context", {}).get("requester") or "owner")
    session_key = stable_id(context.tenant_id, owner, context.metadata.get("conversation_id") or state.space_id)
    span = route["args"].get("date_range")
    with coordinated_lock("task-list:" + stable_id(state.space_id, session_key), critical=True):
        rows = run_tool(state, route, "primary")
        records = [repository.get_memory(row["id"]) for row in rows]
        snapshot = _snapshot(state.space_id, session_key, records)
        candidates = []
        for row, record, item in zip(rows, records, snapshot["items"]):
            row["task_number"] = item["number"]
            row["task_label"] = item["label"]
            row["description"] = task_cards.project(record)["description"]
            if span:
                times = task_dates(record)
                matches = task_date_matches(times, span)
                row.update(date_evidence=times, date_matches=matches)
                known = any(times.get(key) for key in ("recorded", "completion_recorded", "period_start", "period_end", "due"))
                if not matches and known:
                    continue
                row["date_unknown"] = not known
            candidates.append(row)
    state.observations[-1]["result"] = candidates
    state.evidence = candidates
    constraints = context.metadata.setdefault("query_constraints", {})
    constraints["task_inventory"] = [{"id": row["id"], "number": row["task_number"]} for row in candidates]
    add_step(state.trace, "task_inventory_snapshot", output_summary={"snapshot_id": snapshot["id"], "full_count": len(rows), "candidate_count": len(candidates), "numbers": constraints["task_inventory"]})
    if not candidates:
        label = {"todo": "未完成", "done": "已结束"}.get(decision.status, "全部")
        text = "该日期范围内没有找到任务记录。" if span else f"当前没有已保存的{label}任务。"
        return finish(state, text, "empty_task_inventory")
    text = qa._synthesize_answer(state.question, state.observations, hook_context=context, trace=state.trace)
    return finish(state, text, "synthesis_degraded" if context.metadata.get("synthesis_degraded") else "model_first_synthesis")


@traced('模型优先查询流程', 'agent', exclude=('state',))
def answer(state, max_steps):
    from agent import query_agent as qa
    question = state.question
    session = state.context.session if state.context is not None else None
    add_step(state.trace, "ask_intake", output_summary={"question_len": len(question), "session_restored": bool(session)})
    if not question:
        add_step(state.trace, "ask_precheck", reason="empty_question")
        return finish(state, "你想问什么？可以这样发：/ask 上次说的那件事是什么", "empty_question")
    if mentions_sensitive_topic(question):
        add_step(state.trace, "ask_precheck", reason="sensitive_topic")
        return finish(state, "为保护安全，随心记不会保存或检索密码、密钥、令牌、身份证号、银行卡号等敏感凭据。", "sensitive_query_blocked")
    route = exact_route(question)
    add_step(state.trace, "ask_precheck", reason="explicit_filter" if route else "not_intercepted")
    if route:
        rows = run_tool(state, route, "precheck")
        return finish(state, qa._fallback_answer(state.observations), "explicit_filter")
    if session:
        state.observations.append({"tool": "session_context", "args": {}, "result": {
            key: session[key] for key in ("current_intent", "waiting_for", "pending_operation", "conversation_summary") if session.get(key) is not None}})
    decision = classify_query_intent(question)
    state.decisions["intent"] = asdict(decision)
    add_step(state.trace, "query_intent_classified", duration_ms=decision.duration_ms, output_summary=asdict(decision))
    route = route_for_intent(decision, question, memory_min_score=qa.DEFAULT_MEMORY_MIN_SCORE, note_min_score=qa.DEFAULT_QUERY_MIN_SCORE, top_k=qa.QUERY_TOP_K)
    if decision.intent in {"task", "note"}:
        from agent.query_dates import date_parameters
        try:
            span = date_parameters(question)
        except ValueError:
            return finish(state, "日期范围无效或暂时无法确定，请补充明确的起止日期。", "invalid_date_range")
        if span:
            route["args"]["date_range"] = span
            route.pop("fallback", None)
            state.context.metadata.setdefault("query_constraints", {})["date_range"] = span
            add_step(state.trace, "query_date_range", output_summary=span)
    barrier = qa.wait_for_memory_barrier(state.space_id) if decision.intent != "note" else {"status": "skipped"}
    add_step(state.trace, "memory_watermark_barrier", output_summary=barrier)
    if route["action"] == "list_tasks" and barrier.get("status") == "timeout":
        return finish(state, "还有消息正在处理，暂时无法确认完整任务清单，请稍后重试。", "memory_barrier_timeout")
    if route["action"] == "list_tasks" and settings.TASK_CARDS_ENABLED:
        # A structured inventory is complete even when empty. Keep its numbered
        # snapshot so subsequent explicit completion commands target this list.
        return answer_inventory(state, route, decision)
    provisional = [] if route["args"].get("date_range") else [{**row, "provisional": True} for row in qa.provisional_search(state.space_id, question, limit=5)]
    if provisional:
        # Use the same masking as normal tool results before feeding Notes to the model.
        if settings.FACT_MEMORY_ENABLED:
            from memory.fact_memory import mask_note
            provisional = [mask_note(state.space_id, row) for row in provisional]
        state.observations.append({"tool": "provisional_search", "args": {"query": question}, "result": provisional})
        state.evidence = merge_evidence(state.evidence, provisional)
    rows = run_tool(state, route, "primary")
    if route.get("also"):
        rows += run_tool(state, route["also"], "primary")
    fallback = not rows and bool(route.get("fallback"))
    if fallback:
        if decision.intent == "note":
            barrier = qa.wait_for_memory_barrier(state.space_id)
            add_step(state.trace, "memory_watermark_barrier", output_summary=barrier)
        rows = run_tool(state, route["fallback"], "fallback")
    add_step(state.trace, "evidence_supplement", output_summary={"executed": fallback, "result_count": len(rows), "method": "主检索过滤后为空才触发备用检索", "fallback_tool": route.get("fallback", {}).get("action")}, reason="empty_primary" if fallback else "not_needed")
    answer_text = None
    source = "model_first_synthesis"
    if not rows and provisional and barrier.get("status") == "timeout":
        answer_text, source = qa._memory_still_updating_answer(provisional), "memory_barrier_timeout"
        add_step(state.trace, "react_remedy", output_summary={"entered": False}, reason="provisional_barrier_timeout")
    elif not rows and not route["args"].get("date_range"):
        add_step(state.trace, "react_remedy", output_summary={"entered": True}, reason="empty_primary_and_fallback")
        answer_text = remedy(state, max_steps)
        if answer_text:
            source = "react_remedy_answer"
    else:
        add_step(state.trace, "react_remedy", output_summary={"entered": False}, reason="nonempty_results")
    if answer_text is None:
        # Synthesis validates citations; failed synthesis renders existing records.
        answer_text = qa._synthesize_answer(question, state.observations, hook_context=state.context, trace=state.trace)
        if state.context and state.context.metadata.get("synthesis_degraded"):
            source = "synthesis_degraded"
    return finish(state, answer_text, source)


def run(space_id, question, max_steps, context):
    state = AskState(space_id, question.strip(), context, start_trace("memory_query", space_id, query_len=len(question)))
    return answer(state, max_steps)
