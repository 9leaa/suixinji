"""Synthetic contract and safety tests for source-bound dual extraction."""
from dataclasses import replace
import json

import pytest

from memory.anchored_extraction import (
    AnchoredExtractor, Change, bind_change, due_patch, select_task, source_units,
)
from memory.distributed_write import _cancellation_context, _joint_tasks, _withdraws_scope, pending_operations, task_change
from memory.pg_evidence_store import RawNoteRecord

CLOCK = "2026-12-28T23:57:00+08:00"


def test_prompt_examples_follow_the_strict_schema():
    for lane, prompt in AnchoredExtractor.prompts.items():
        for line in prompt.splitlines():
            if line.startswith(('{"preferences"', '{"observations"')):
                example = json.loads(line)
                parsed = AnchoredExtractor.schemas[lane].model_validate(example, strict=True)
                assert parsed.model_dump() == example


def test_echoed_message_time_is_not_a_new_temporal_assertion():
    raw = "我的驻点改为扬州"
    x = AnchoredExtractor
    obs = dict(subject="用户", predicate="work_location", value="扬州", content=raw, evidence_span=raw)
    def extract(**kwargs):
        return x.convert("B", x.schemas["B"](observations=[dict(obs, **kwargs)]), raw, CLOCK)
    assert extract(valid_from=CLOCK) == extract()
    assert extract(valid_from=CLOCK[:10]) == extract()
    assert extract(valid_from="2023-01-01")["review_reason"] == "unverified_evidence"
    assert extract(valid_until=CLOCK)["review_reason"] == "unverified_evidence"


def test_role_is_kept_as_literal_activity_and_never_used_as_an_employer():
    x = AnchoredExtractor
    for text in ("林林主抓客运规划", "林林负责土壤采样", "林林分管预算编制"):
        obs = dict(subject="林林", predicate="workplace", content=text, value=text[4:],
                   attribute="workplace", cardinality="single", evidence_span=text)
        out = x.convert("B", x.schemas["B"](observations=[obs]), text, CLOCK)
        row, = out["independent"]
        assert row["payload"]["predicate"] == "statement" and row["summary"] == text
        assert "attribute" not in row["payload"]
        assert row["canonical_key"] != "fact:林林:workplace"


def test_dated_report_needs_two_grounded_lanes_and_cannot_erase_task_requests():
    x = AnchoredExtractor
    field = "展出日期改为1月19日"

    def extract(prefix, intent="reported", *, observation=True, separate=None):
        raw = prefix + "，" + field
        op = change("reschedule", (2, "展出日期"), (2, "改为"), (2, "1月19日"), intent=intent)
        a = x.convert("A", x.schemas["A"](changes=[op], tasks=[], preferences=[]), raw, CLOCK)
        obs = dict(subject="用户", predicate="statement", content=raw, evidence_span=raw)
        rows = [obs] if observation else []
        if separate:
            rows = [dict(obs, content=prefix, evidence_span=prefix), dict(
                obs, content=field, subject=separate, evidence_span=field,
                attribute="展出日期", value="1月19日", cardinality="single",
            )]
        b = x.convert("B", x.schemas["B"](observations=rows), raw, CLOCK)
        return x.assemble([a, b], raw=raw)

    prefix = "海岸灯塔图册已经校核"
    ready = extract(prefix)
    assert ready["status"] == "ready" and not ready["pending_fragments"]
    assert [r["memory_type"] for r in ready["independent"]] == ["semantic"]
    split = extract(prefix, separate="用户")
    assert split["status"] == "ready" and split["independent"][-1]["quote"] == prefix + "，" + field
    assert "attribute" not in split["independent"][-1]["payload"]
    assert extract(prefix, separate="同事")["pending_fragments"]
    for out in (extract(prefix, "request"), extract(prefix, observation=False),
                extract("那件事已经校核"), extract("展出任务已经校核"), extract("帮我记一下")):
        assert out["pending_fragments"] and out["pending_fragments"][0]["operation"] == "reschedule"


def test_two_fields_on_a_revised_event_must_share_one_literal_action():
    x = AnchoredExtractor(None)
    title = "邻里读书会"
    body = "1月15日下午改在图书馆。"
    raw = title + "换场地了，" + body
    when = change("reschedule", (1, title), (2, "改在"), (2, "1月15日下午"), intent="reported")
    where = change("update", (1, title), (2, "改在"), (2, "图书馆"), intent="reported")
    def extract(a, revision=True, subject=title):
        source = dict(text=raw, replacement=revision, message_time=CLOCK)
        facts = x.schemas["B"](observations=[dict(subject=subject, content=body, value="图书馆", evidence_span=body)])
        acts = x.schemas["A"](changes=[when, a], tasks=[], preferences=[])
        return x.assemble([x._convert_source("A", acts, source), x._convert_source("B", facts, source)], raw=raw)
    try:
        result = extract(where)
        assert result["event_subject"] == title and result["fresh_only"]
        assert not result["pending_fragments"] and result["independent"][0]["quote"] == raw
        for invalid in (extract(where, revision=False), extract(where, subject="他人"),
                        extract(where.model_copy(update={"intent": "request"})),
                        extract(change("update", (1, title), (1, "换场地"), (2, "图书馆"), intent="reported"))):
            assert "event_subject" not in invalid
    finally:
        x.close()


def test_only_exact_reproducible_normalized_date_can_restore_a_literal_bound():
    x = AnchoredExtractor
    def observed(raw, time):
        row = dict(subject="唐青", predicate="workplace", value="星海", content=raw, evidence_span=raw, valid_from=time)
        return x.convert("B", x.schemas["B"](observations=[row]), raw, CLOCK)

    raw = "唐青12月28日上午八点正式入职星海"
    iso = "2026-12-28T08:00:00+08:00"
    item, = observed(raw, iso)["independent"]
    assert item["payload"]["valid_from_expression"] == "12月28日上午八点"
    assert item["event_time"] == iso and item["canonical_key"] == "fact:唐青:workplace"
    for text, value in [(raw, "2026-12-28"), (raw, iso.replace("08:00:00", "09:00:00")),
                        (raw + "，12月29日到岗", iso), ("唐青入职星海", iso)]:
        assert observed(text, value)["review_reason"] == "unverified_evidence"


def test_current_time_scope_is_safe_only_on_a_linked_default_start():
    x = AnchoredExtractor
    clause = "改用电子版"
    obs = dict(subject="用户", content=clause, evidence_span=clause, valid_from="即日起")
    def extract(raw, row):
        return x.convert("B", x.schemas["B"](observations=[row]), raw, CLOCK)

    raw = "即日起停止印刷，改用电子版"
    item, = extract(raw, obs)["independent"]
    assert item["event_time"] == CLOCK and item["quote"] == clause
    assert not item["payload"]["valid_from"]
    assert extract(raw.replace("，", "。"), obs)["review_reason"] == "unverified_evidence"
    assert extract(raw, dict(obs, valid_until="即日起"))["review_reason"] == "unverified_evidence"
    assert extract(raw, dict(obs, valid_from="下周"))["review_reason"] == "unverified_evidence"


def test_wrong_assignment_label_cannot_create_a_home():
    x = AnchoredExtractor
    raw = "队长晓明长期驻扎在拉萨"
    for predicate in ("residence", "workplace", "work_location"):
        row = dict(subject="晓明", content=raw, predicate=predicate, value="拉萨", evidence_span=raw)
        item, = x.convert("B", x.schemas["B"](observations=[row]), raw, CLOCK)["independent"]
        assert item["payload"]["predicate"] == "work_location"


def test_explicit_local_correction_requires_the_same_slot_and_literal_confirmation():
    x = AnchoredExtractor
    raw = "起初以为展架是木制的，核实材料是铝合金，木制的说法有误。"
    first = dict(subject="用户", state="retracted", attribute="材料", value="木制", cardinality="single",
                 content="木制的说法有误", evidence_span="起初以为展架是木制的，木制的说法有误。")
    verified = dict(subject="用户", attribute="材料", value="铝合金", cardinality="single",
                    content="材料是铝合金", evidence_span="核实材料是铝合金")
    def extract(text, new):
        return x.convert("B", x.schemas["B"](observations=[first, new], experiences=[
            dict(subject="用户", content="展架是木制的", evidence_span="起初以为展架是木制的")
        ]), text, CLOCK)
    row, = extract(raw, verified)["independent"]
    assert row["payload"]["value"] == "铝合金" and "木制" not in row["summary"]
    corrected = "一直记错材料了，展架不是木制的，核实材料是铝合金，木制的说法有误。"
    first.update(evidence_span="展架不是木制的，木制的说法有误。")
    corrected_row, = extract(corrected, verified)["independent"]
    assert corrected_row["payload"]["value"] == "铝合金"
    assert extract(corrected.replace("核实", "还没核实"), verified)["review_reason"] == "unverified_evidence"
    first.update(evidence_span="起初以为展架是木制的，木制的说法有误。")
    for changed in (dict(verified, subject="同事"), dict(verified, attribute="材质"),
                    dict(verified, value="玻璃"), dict(verified, state="past")):
        assert extract(raw, changed)["review_reason"] == "unverified_evidence"
    for altered in ("尚未核实", "。[REDACTED]核实", "如果核实"):
        assert extract(raw.replace("核实", altered), verified)["review_reason"] == "unverified_evidence"
    denied = dict(first, evidence_span="木制的说法有误")
    solo = x.convert("B", x.schemas["B"](observations=[denied]), denied["evidence_span"], CLOCK)
    assert solo["independent"][0]["payload"]["retracted"]


def test_ending_an_external_state_cannot_authorize_an_operation():
    raw = "我的年卡已经到期。"
    x = AnchoredExtractor
    event = change("complete_task", (1, "年卡"), (1, "已经到期"), intent="reported")
    a = x.schemas["A"](tasks=[], preferences=[], changes=[event])
    assert not x.convert("A", a, raw, CLOCK).get("review_reason")
    event.intent = "request"
    assert x.convert("A", a, raw, CLOCK)["review_reason"] == "unverified_change"
    expired = dict(subject="我", content=raw, value="年卡", evidence_span=raw)
    row, = x.convert("B", x.schemas["B"](observations=[expired]), raw, CLOCK)["independent"]
    assert row["memory_type"] == "episodic" and "到期" in row["summary"]


def test_a_misclassified_configuration_needs_an_exact_independent_observation():
    x = AnchoredExtractor
    raw = "办公室打印机固定开双面模式。"
    pref = dict(subject="用户", preference_object="办公室打印机", description="固定开双面模式",
                condition="使用时", attitude="喜欢", evidence_span=raw)
    a = x.convert("A", x.schemas["A"](tasks=[], preferences=[pref], changes=[]), raw, CLOCK)
    assert a["review_reason"] == "unverified_evidence"
    for span in [raw, "办公室打印机", "固定开双面模式"]:
        obs = dict(subject="办公室打印机", content=span, value="双面模式", evidence_span=span)
        b = x.convert("B", x.schemas["B"](observations=[obs]), raw, CLOCK)
        result = x.assemble([a, b], raw=raw)
        assert result["status"] == ("ready" if span == raw else "pending_review")
        assert all(i["memory_type"] == "semantic" for i in result["independent"])
        assert a["review_reason"] == "unverified_evidence"
    assert x.assemble([a, dict(b, review_reason="unverified_subject")], raw=raw)["status"] == "pending_review"


def test_use_is_not_a_like_and_a_qualified_choice_keeps_both_anchors():
    x = AnchoredExtractor
    choice = dict(subject="用户", preference_object="丝巾", description="用的是丝巾",
                  condition="", attitude="喜欢", evidence_span="我用的是丝巾")
    def infer(p):
        return x.convert("A", x.schemas["A"](tasks=[], preferences=[p], changes=[]), p["evidence_span"], CLOCK)
    assert infer(choice)["independent"] == []
    p = dict(choice, evidence_span="周五晚上用丝巾做头饰", condition="周五晚上做头饰", description="用丝巾做头饰")
    row, = infer(p)["independent"]
    assert row["payload"]["conditions"] == ["周五晚上", "做头饰"]
    assert infer(dict(p, condition="周五晚上做装饰"))["review_reason"] == "unverified_evidence"
    p = dict(choice, evidence_span="拍照用帽子，不再戴发箍，只有刮风时才用丝巾。",
             condition="拍照且刮风时", description="用丝巾")
    row, = infer(p)["independent"]
    assert row["payload"]["conditions"] == ["拍照", "刮风时"]
    assert infer(dict(p, condition="旅游且刮风时"))["review_reason"] == "unverified_evidence"


@pytest.mark.parametrize("field,phrase", [
    ("due_expression", "2月31日"), ("due_expression", "今天26点"),
    ("period_expression", "3月7日到3月6日"),
])
def test_invalid_source_time_needs_review_not_a_transport_retry(field, phrase):
    raw = phrase + "提交进度表"
    candidate = dict(subject="我", task="提交进度表", description="提交进度表", evidence_span=raw)
    candidate[field] = phrase
    lane = AnchoredExtractor.schemas["A"](preferences=[], tasks=[candidate], changes=[])
    result = AnchoredExtractor.convert("A", lane, raw, CLOCK)
    assert result["review_reason"] == "unverified_evidence" and result["independent"] == []


def test_direct_residence_phrase_and_visit_are_distinct():
    raw = "王鹏住柳州。王鹏到南宁出差。"
    lane = AnchoredExtractor.schemas["B"](observations=[
        dict(subject="王鹏", predicate="residence", value=city, content=s, evidence_span=s)
        for city, s in zip(("柳州", "南宁"), raw.split("。")[:2], strict=True)
    ])
    fact, = AnchoredExtractor.convert("B", lane, raw, CLOCK)["independent"]
    assert fact["payload"]["value"] == "柳州"


def test_a_city_of_work_cannot_be_promoted_to_an_address_by_truncation():
    raw = "同学林音常驻大连办公。"
    rows = [
        dict(subject="同学林音", predicate=predicate, content="常驻大连", value="大连", evidence_span=evidence)
        for predicate, evidence in [("residence", "同学林音常驻大连"), ("work_location", raw)]
    ]
    x = AnchoredExtractor
    fact, = x.convert("B", x.schemas["B"](observations=rows), raw, CLOCK)["independent"]
    assert fact["canonical_key"] == "fact:同学林音:work_location"
    assert fact["payload"]["predicate"] == "work_location" and fact["quote"] == raw


def test_scope_withdrawal_requires_exact_recombination_not_a_shared_substring():
    old = dict(target="长江公园", conditions=["平时晨练"])
    new = dict(target="长江公园晨练", conditions=["最近运动"])
    quote = "最近运动改为骑车，不再去长江公园晨练"
    assert _withdraws_scope(old, new, quote)
    assert not _withdraws_scope(dict(old, conditions=["晚饭后"]), new, quote)
    assert not _withdraws_scope(dict(old, target="公园"), new, quote)
    assert not _withdraws_scope(old, dict(new, conditions=["周末"]), "周末不再去长江公园晨练")
    assert not _withdraws_scope(old, dict(target="长江公园", conditions=["周日"]), "周日不去长江公园")


def test_a_missing_preference_scope_needs_an_exact_current_source():
    old = dict(target="临江广场", conditions=[])
    new = dict(target="临江广场滑冰", conditions=["最近运动"])
    quote = "最近运动只打球，不再去临江广场滑冰了"
    assert _withdraws_scope(old, new, quote, "平时滑冰喜欢去临江广场。")
    for source in (None, "我喜欢去临江广场", "散步喜欢去临江广场", "滑冰喜欢去临江广场北区", "周末滑冰喜欢去临江广场"):
        assert not _withdraws_scope(old, new, quote, source)
    assert not _withdraws_scope(old, new, "夏天不再去临江广场滑冰了", "滑冰时喜欢去临江广场")


def test_explicit_withdrawal_covers_a_literal_serving_option_only():
    old = dict(target="冰茶不加糖", conditions=["点饮料"])
    new = dict(target="冰茶", conditions=[])
    phrase, source = "我从此彻底戒掉冰茶了，改喝水", "点饮料我只要冰茶不加糖。"
    assert _withdraws_scope(old, new, phrase, source)
    assert not _withdraws_scope(old, new, phrase, None)
    assert not _withdraws_scope(old, new, phrase, "点饮料我只要冰茶。")
    assert not _withdraws_scope(old, new, "午休时戒掉冰茶了", source)
    assert not _withdraws_scope(old, new, "我想戒掉冰茶", source)
    assert not _withdraws_scope(old, new, "我戒掉冰茶粉了", source)
    assert not _withdraws_scope(old, dict(new, conditions=["午休"]), phrase, source)
    assert not _withdraws_scope(dict(old, target="冰茶粉"), new, phrase, "我喜欢冰茶粉")


def test_withdrawal_requires_the_whole_action_and_original_scope():
    old = dict(target="在办公室喝红茶", conditions=["平时开会"])
    new = dict(target="红茶", conditions=["平日开会"])
    phrase = "以后平日开会我不喝红茶了"
    source = "平时开会我习惯在办公室喝红茶"
    assert _withdraws_scope(old, new, phrase, source)
    assert not _withdraws_scope(old, new, phrase, None)
    assert not _withdraws_scope(old, new, "开会不再用红茶了", source)
    assert not _withdraws_scope(dict(old, conditions=["周末开会"]), new, phrase, source)
    assert not _withdraws_scope(old, dict(new, target="茶"), "开会不喝茶了", source)


def test_withdrawal_recovers_identical_activity_across_object_boundaries_only():
    old = dict(target="研磨咖啡豆", conditions=["平时早起"])
    new = dict(target="咖啡豆", conditions=["早起"])
    source = "平时早起习惯研磨咖啡豆"
    quote = "早起彻底不研磨咖啡豆了，换成牛奶"
    assert _withdraws_scope(old, new, quote, source)
    assert not _withdraws_scope(old, new, "早起不采购咖啡豆了", source)
    assert not _withdraws_scope(old, new, "不研磨咖啡豆样品", source)
    assert not _withdraws_scope(old, new, quote, "研磨咖啡豆是课程要求")
    assert not _withdraws_scope(old, dict(new, conditions=["开会"]), quote, source)


def test_narrower_copy_of_a_preference_is_not_a_permanent_fact():
    raw = "我偏爱细面，不加葱。"
    a = dict(tasks=[], changes=[], preferences=[dict(subject="我", evidence_span=raw, preference_object="细面",
             attitude="喜欢", description="我偏爱细面", exceptions=["不加葱"])])
    b = dict(observations=[dict(subject="我", content="我偏爱细面", evidence_span="我偏爱细面", value="细面"),
                           dict(subject="我", content="不加葱", evidence_span="不加葱")])
    x = AnchoredExtractor
    result = x.assemble([x.convert(k, x.schemas[k].model_validate(data), raw, CLOCK) for k, data in [("A", a), ("B", b)]])
    assert [i["memory_type"] for i in result["independent"]] == ["preference"]


def test_adjacent_errand_can_cite_the_shared_time_but_not_another_owner():
    raw = "刚说的领材料改到周三，顺便把快递也拿了。"
    note = RawNoteRecord("n", "s", raw, event_time=CLOCK)
    change = dict(fragment="领材料改到周三", end=raw.index("，"))
    second = dict(memory_type="task", title="拿快递", quote=raw, payload=dict(assignee="self"))
    wrong = dict(second, title="领信件", payload=dict(assignee="小佳"))
    linked, span = _joint_tasks(note, change, {"assignee": "self"}, [second, wrong])
    assert linked == ["拿快递"] and span in raw and "周三" in span and "快递" in span


def change(operation, target, action, argument=None, intent="request"):
    def anchor(pair):
        return dict(unit=pair[0], quote=pair[1]) if pair else None

    return Change(operation=operation, intent=intent, target=anchor(target), action=anchor(action), argument=anchor(argument))


@pytest.mark.parametrize("target", [(2, "晚宴"), (3, "打球")])
def test_replacement_activity_is_an_intention_not_a_second_mutation(target):
    raw = "协议书已经提交了；晚宴取消，改成周日打球。"
    x = AnchoredExtractor
    a = x.schemas["A"](changes=[
        change("complete_task", (1, "协议书"), (1, "已经提交了"), intent="reported"),
        change("cancel_task", (2, "晚宴"), (2, "取消")),
        change("reschedule", target, (3, "改成"), (3, "周日"))],
        plans=[dict(subject="我", evidence_span="改成周日打球")], tasks=[], preferences=[])
    b = x.schemas["B"](observations=[], experiences=[dict(subject="我", evidence_span="改成周日打球", content="打球")])
    result = x.assemble([x.convert("A", a, raw, CLOCK), x.convert("B", b, raw, CLOCK)])
    plan, = result["independent"]
    assert plan["payload"]["predicate"] == "intention"
    assert [f["operation"] for f in result["pending_fragments"]] == ["complete_task", "cancel_task"]


def test_cancellation_and_a_date_alone_remain_ambiguous():
    raw = "晚宴取消，改成周日。"
    x = AnchoredExtractor
    a = x.schemas["A"](changes=[
        change("cancel_task", (1, "晚宴"), (1, "取消")),
        change("reschedule", (1, "晚宴"), (2, "改成"), (2, "周日"))],
        plans=[dict(subject="我", evidence_span="改成周日")], tasks=[], preferences=[])
    result = x.convert("A", a, raw, CLOCK)
    assert not result["independent"]
    assert result.get("review_reason") or len(result["pending_fragments"]) == 2


def test_future_fact_is_separate_from_current_until_its_effective_date(monkeypatch):
    from datetime import datetime
    from memory import grounded_answers
    from memory.pg_evidence_store import EvidenceRef, MemoryCardView

    x = AnchoredExtractor
    raw = "从下周开始，陈平在合肥办公。"
    observation = dict(subject="陈平", content="陈平在合肥办公", value="合肥", predicate="work_location",
                       evidence_span=raw, valid_from="从下周开始")
    row, = x.convert("B", x.schemas["B"](observations=[observation]), raw, CLOCK)["independent"]
    assert row["canonical_key"] == "fact:陈平:work_location:from:2027-01-04"
    assert row["payload"]["valid_from_expression"] == "从下周开始"
    future = MemoryCardView("new", "s", "semantic", "工作地点", row["summary"], row["payload"],
                            event_time=row["event_time"], evidences=(EvidenceRef("n-new", quote=raw),))
    old = replace(future, memory_id="old", payload=dict(subject="陈平", predicate="work_location", value="铜陵"),
                  event_time="2026-12-18", evidences=(EvidenceRef("n-old", quote="陈平在铜陵办公"),))
    for day, expected in [("2027-01-03", "old"), ("2027-01-04", "new")]:
        now = datetime.fromisoformat(day + "T08:00:00+08:00")
        monkeypatch.setattr(grounded_answers, "beijing_now", lambda: now)
        active, conflicts = grounded_answers.profile_assertions([future, old])
        assert not conflicts and [c.memory_id for c in active] == [expected]


def test_character_offsets_keep_short_and_repeated_clauses():
    raw = "那个申请，取消。\n🧪A+B，那个申请，取消。"
    units = source_units(raw)
    assert "".join(u["text"] for u in units) == raw
    assert all(raw[u["start"]:u["end"]] == u["text"] for u in units)
    c = change("cancel_task", (4, "那个申请"), (5, "取消"))
    item = bind_change(raw, units, c)
    assert item["start"] == raw.rindex("那个申请")
    assert pending_operations(raw, [item]) == [item]
    item["anchors"]["action"]["start"] -= 1
    assert pending_operations(raw, [item]) is None


@pytest.mark.parametrize("s", ["别取消", "不要取消", "如果取消会如何", "取消吗？", "是否取消", "没取消"])
def test_unasserted_operation_cannot_be_authorized_by_two_models(s):
    raw = "那个会议" + s
    c = change("cancel_task", (1, "那个会议"), (1, "取消"))
    assert bind_change(raw, source_units(raw), c) is None
    f = dict(branch="A", operation="cancel_task", fragment=raw, start=0, end=len(raw))
    assert task_change(f, "cancel_task", raw, {}, CLOCK) is None
    assert pending_operations(raw, [dict(f, fragment="取消", start=raw.index("取消"), end=raw.index("取消")+2)]) is None


def test_no_action_or_time_laundering_from_another_clause():
    raw = "修改那个行程，周四去公园。"
    item = change("reschedule", (1, "那个行程"), (1, "修改"), (2, "周四"))
    assert bind_change(raw, source_units(raw), item) is None
    assert task_change(dict(operation="cancel_task", fragment="那个行程"), "cancel_task", "那个行程", {}, CLOCK) is None
    assert bind_change(raw, source_units(raw), item.model_copy(update={"intent": "hypothetical"})) is None


def test_correction_can_precede_the_denied_mistake_but_both_must_be_anchored():
    x = AnchoredExtractor
    def extract(middle):
        yes, wrong = "这批灯罩其实用的是亚麻布", "以前以为是棉布"
        raw = "一直记错了，" + yes + middle + wrong
        common = dict(subject="用户", predicate="statement", attribute="灯罩材料", cardinality="single")
        facts = [dict(common, content=yes, value="亚麻布", evidence_span=yes),
                 dict(common, content=wrong, state="retracted", value="棉布", evidence_span=wrong)]
        return x.convert("B", x.schemas["B"](observations=facts), raw, CLOCK)["independent"]
    assert [c["payload"]["value"] for c in extract("，不是棉布，")] == ["亚麻布"]
    for middle in ("，", "，可能不是棉布，", "，不是棉布。[REDACTED]"):
        assert len(extract(middle)) == 2


def test_same_person_requires_an_uninterrupted_chain_of_literal_clauses():
    x = AnchoredExtractor
    def extract(lead, rest, *, omit=False):
        raw = lead + "，" + rest
        clauses = raw.split("，")
        facts = [dict(subject="田黎", content=t, evidence_span=t) for t in clauses]
        lane = x.schemas["B"](observations=facts[1:] if omit else facts, references=[clauses[-1]])
        part = x.convert("B", lane, raw, CLOCK)
        return part["pending_fragments"] or part.get("review_reason")
    name, fact = "同事田黎在出版社上班", "她对芒果过敏"
    assert not extract(name, fact)
    assert extract(name, fact, omit=True)
    for lead in ("小王和田黎在出版社上班", "同事田黎在出版社上班。另有一条", name + "[REDACTED]"):
        assert extract(lead, fact)
    for rest in ("他的姐姐对芒果过敏", "他在出差，她对芒果过敏", "李晨也来了，她对芒果过敏"):
        assert extract(name, rest)


def test_never_did_one_thing_does_not_erase_a_separate_habit():
    x = AnchoredExtractor
    raw = "我排版固定用双栏，从没用过单栏。"
    choices = [dict(subject="用户", preference_object=t, attitude=a, description=d, evidence_span=raw)
               for t, a, d in [("双栏", "喜欢", "固定用双栏"), ("单栏", "不喜欢", "从没用过单栏")]]
    a = x.schemas["A"](tasks=[], preferences=choices, changes=[])
    keep, = x.convert("A", a, raw, CLOCK)["independent"]
    assert keep["payload"]["target"] == "双栏"


def test_same_clause_preference_keeps_literal_qualified_subject_and_key():
    x = AnchoredExtractor
    quote = "她平时很喜欢打排球"
    def extract(raw, label="同事方晴", span=quote):
        a = x.schemas["A"](tasks=[], changes=[], preferences=[dict(
            subject="方晴", preference_object="排球", attitude="喜欢", description="喜欢打排球",
            condition="", evidence_span=quote,
        )])
        b = x.schemas["B"](observations=[dict(subject=label, content=span, evidence_span=span)])
        result = x.assemble([x.convert("A", a, raw, CLOCK), x.convert("B", b, raw, CLOCK)], raw=raw)
        return next(y for y in result["independent"] if y["memory_type"] == "preference")
    item = extract("同事方晴值晚班，" + quote)
    assert item["payload"]["subject"] == "同事方晴"
    assert item["canonical_key"].startswith("pref:同事方晴:")
    for item in (extract("同事方晴和同学方晴，" + quote),
                 extract("同事方晴值晚班，" + quote, span="同事方晴值晚班")):
        assert item["payload"]["subject"] == "方晴"


def test_literal_residence_and_handover_require_the_right_subject():
    x = AnchoredExtractor
    def extract(who, text, place, predicate="statement"):
        lane = x.schemas["B"](observations=[dict(subject=who, content=text, value=place, evidence_span=text, predicate=predicate)])
        return x.convert("B", lane, text, CLOCK)["independent"][0]["payload"]
    assert extract("何琳", "何琳刚搬家定居在嘉兴", "嘉兴")["predicate"] == "residence"
    assert extract("何琳", "何琳说方原定居在嘉兴", "嘉兴")["predicate"] == "statement"
    assert extract("何琳", "何琳打算搬家定居在嘉兴", "嘉兴")["predicate"] == "statement"
    item = extract("会务工作", "会务工作移交给何琳接手了", "何琳", "residence")
    assert item["predicate"] == "statement"


def test_only_confirmed_future_visit_in_plan_lane_becomes_a_task():
    x = AnchoredExtractor
    def tasks(body):
        lane = x.schemas["A"](plans=[dict(subject="用户", evidence_span=body)],
                              tasks=[], preferences=[], changes=[])
        return [c for c in x.convert("A", lane, body, CLOCK)["independent"] if c["memory_type"] == "task"]
    raw = "另外12月30日早上九点工程师上门安装净水器。"
    t, = tasks(raw)
    assert t["title"] == "工程师上门安装净水器" and t["quote"] in raw
    assert t["payload"]["due_at"] == "2026-12-30T09:00:00+08:00"
    for s in ("暂定" + raw, "取消" + raw, raw.replace("上门", "出差"),
              raw.replace("九点", ""), raw.replace("。", "吗？"), raw.replace("30日", "28日"),
              raw.replace("上门", "上门[REDACTED]"), "下月打算去公园。"):
        assert not tasks(s)


def test_withdrawal_can_reuse_another_literal_choice_but_cannot_bridge_a_gap():
    x = AnchoredExtractor
    start, end = "我不再喝果茶，", "只有到家乡才破例。"
    def extract(middle, who="用户"):
        raw = start + middle + end
        old = dict(subject="用户", preference_object="果茶", attitude="不喜欢", description="不再喝果茶",
                   evidence_span=start + end, withdrawn=True, exceptions=["到家乡"])
        new = dict(subject=who, preference_object="花茶", attitude="喜欢", description="改喝花茶", evidence_span=raw)
        lane = x.schemas["A"](preferences=[old, new], changes=[], tasks=[])
        return x.convert("A", lane, raw, CLOCK)
    middle = "改喝花茶；"
    a, b = extract(middle)["independent"]
    assert a["quote"] == b["quote"] == start + middle + end
    assert a["payload"]["withdrawn"] and not b["payload"]["withdrawn"]
    assert extract(middle, "邻居")["review_reason"] == "unverified_evidence"
    for unsafe in ("改喝花茶。[REDACTED]", "改喝花茶。", "也许改喝花茶，", "改喝花茶，邻居过来，"):
        assert extract(unsafe)["review_reason"] == "unverified_evidence"


def test_wall_time_and_existing_deadline_have_distinct_precision():
    old = "2027-01-31T16:10:00+08:00"
    assert due_patch("明天", CLOCK, old)["due_at"] == "2026-12-29"
    assert due_patch("明天下午", CLOCK, old) == {"due_at": "2026-12-29", "due_expression": "明天下午"}
    assert due_patch("往后推两天", CLOCK, old)["due_at"] == "2027-02-02T16:10:00+08:00"
    assert due_patch("下午三点", CLOCK, old)["due_at"] == "2027-01-31T15:00:00+08:00"
    assert due_patch("提前一周", CLOCK, "2027-02-02")["due_at"] == "2027-01-26"
    assert due_patch("延后一天", CLOCK) is None
    assert due_patch("提前两小时", CLOCK, "2027-01-01") is None


def test_shift_binds_the_time_field_with_no_loss_of_object_identity():
    raw = "把车间北门验电的截止时间往后推迟四天。"
    fragment = bind_change(raw, source_units(raw),
                           change("reschedule", (1, "把车间北门验电的截止时间"), (1, "往后推迟"), (1, "四天")))
    a = dict(title="车间北门验电", assignee="self", type="task", due_at="2027-01-31T16:10:00+08:00", task_status="todo")
    b = dict(a, title="车间南门验电")
    assert select_task(fragment, [a, b]) == a
    assert not select_task(fragment, [b])
    assert not select_task(fragment, [a, dict(a, due_at="2027-02-15")])
    patch = task_change(fragment, "upsert", fragment["fragment"], {"due_expression": "四天"}, CLOCK, a["due_at"])
    assert patch == {"due_at": "2027-02-04T16:10:00+08:00", "due_expression": "往后推迟四天"}
    assert due_patch("向前提前两周", CLOCK, "2027-01-14")["due_at"] == "2026-12-31"


def test_bound_shift_cannot_use_a_different_task_or_date():
    raw = "把收据往后推三天，合同提前一天。"
    fragment = bind_change(raw, source_units(raw), change("reschedule", (1, "收据"), (1, "往后推"), (1, "三天")))
    result = task_change(fragment, "upsert", fragment["fragment"], {"due_expression": "三天"}, CLOCK, "2027-01-31")
    assert result == {"due_at": "2027-02-03", "due_expression": "往后推三天"}
    for raw, first, action, argument in [
        ("先别动收据，合同改到周五", 1, 2, 2),
        ("收据提前一天和合同改到周五", 1, 1, 1),
        ("收据。合同改到周五", 1, 2, 2),
    ]:
        invalid = change("reschedule", (first, "收据"), (action, "改到"), (argument, "周五"))
        assert bind_change(raw, source_units(raw), invalid) is None


def test_duplicate_past_state_is_collapsed_but_distinct_shared_evidence_survives():
    raw = "我曾在江宁工作也喜欢那里的公园"
    a = dict(preferences=[dict(subject="用户", preference_object="公园", attitude="喜欢", description="喜欢公园", evidence_span=raw)],
             tasks=[], changes=[])
    old = dict(subject="用户", content="曾在江宁工作", evidence_span=raw)
    b = dict(observations=[dict(old, state="past"), dict(old, content="工作地点在江宁")], experiences=[old])
    x = AnchoredExtractor
    result = x.assemble([x.convert(k, x.schemas[k].model_validate(v), raw, CLOCK) for k, v in [("A", a), ("B", b)]])
    assert [i["memory_type"] for i in result["independent"]] == ["preference", "episodic", "semantic"]
    assert result["independent"][1]["payload"]["historical_only"]


def test_nested_identical_structured_claims_keep_one_precise_quote_without_merging_fields():
    x = AnchoredExtractor
    raw = "陈宇长期驻扎在嘉兴，负责设备维护。"
    short = "陈宇长期驻扎在嘉兴，"
    obj = dict(subject="陈宇", predicate="work_location", value="嘉兴", content=short[:-1], evidence_span=short)

    def assembled(text, *rows):
        b = x.convert("B", x.schemas["B"](observations=list(rows)), text, CLOCK)
        return x.assemble([b], raw=text)["independent"]

    wide = dict(obj, predicate="residence", content=raw[:-1], evidence_span=raw)
    for rows in ((obj, wide), (wide, obj)):
        item, = assembled(raw, *rows)
        assert item["quote"] == short and item["payload"]["predicate"] == "work_location"
    same = "我住在海宁也在海宁工作"
    row = dict(subject="用户", predicate="residence", value="海宁", content=same, evidence_span=same)
    result = assembled(same, row, dict(row, predicate="work_location"))
    assert {x["payload"]["predicate"] for x in result} == {"residence", "work_location"}
    assert len(assembled(same, row, dict(row, state="retracted"))) == 2
    disputed = "陈宇长期驻扎在嘉兴，现已改为驻扎在温州。"
    assert len(assembled(disputed, obj, dict(obj, value="温州", evidence_span=disputed, content=disputed))) == 2


def test_request_is_not_an_event_and_does_not_swallow_an_independent_property():
    raw = "取消健身课。我目前住在岳阳"
    x = AnchoredExtractor
    a = x.schemas["A"](changes=[change("cancel_task", (1, "健身课"), (1, "取消"))], tasks=[], preferences=[])
    copy = dict(subject="我", content="取消健身课", evidence_span="取消健身课")
    b = x.schemas["B"](observations=[copy, dict(copy, content="我目前住在岳阳", evidence_span=raw, predicate="residence", value="岳阳")],
                       experiences=[copy])
    result = x.assemble([x.convert("A", a, raw, CLOCK), x.convert("B", b, raw, CLOCK)])
    assert len(result["pending_fragments"]) == 1
    fact, = result["independent"]
    assert fact["payload"]["predicate"] == "residence" and fact["payload"]["value"] == "岳阳"


def test_task_resolution_requires_unique_owner_and_correct_state():
    raw = "把验收单取消。"
    fragment = bind_change(raw, source_units(raw), change("cancel_task", (1, "验收单"), (1, "取消")))
    one = dict(title="提交验收单", type="task", task_status="todo", assignee="甲")
    two = dict(one, assignee="乙")
    assert select_task(fragment, [one, two]) is None
    assert select_task(fragment, [dict(one, task_status="done")]) is None
    assert select_task(fragment, [one]) == one
    raw = "把第三组的验收单取消"
    f = bind_change(raw, source_units(raw), change("cancel_task", (1, "第三组的验收单"), (1, "取消")))
    assert select_task(f, [dict(one, title="提交第二组的验收单")]) is None


def test_named_relation_in_attribute_uses_same_key_and_evidence_gate():
    x = AnchoredExtractor
    raw = "吕青在沧州定居。"
    fields = dict(content=raw, subject="吕青", value="沧州", evidence_span=raw, cardinality="single")
    normal = x.schemas["B"](observations=[dict(fields, predicate="residence")])
    shifted = x.schemas["B"](observations=[dict(fields, predicate="statement", attribute="residence")])
    assert x.convert("B", normal, raw, CLOCK) == x.convert("B", shifted, raw, CLOCK)
    shifted.observations[0].attribute = "workplace"
    assert not x.convert("B", shifted, raw, CLOCK)["independent"]


@pytest.mark.parametrize("attr", ["过敏", "技能", "证书"])
def test_coexisting_values_do_not_become_exclusive_when_the_model_guesses_single(attr):
    x = AnchoredExtractor
    rows = [dict(content=f"我的{attr}有{value}", subject="用户", value=value, attribute=attr,
                 evidence_span=f"我的{attr}有{value}", cardinality="single") for value in ("甲项", "乙项")]
    lane = x.schemas["B"](observations=rows)
    raw = "。".join(row["content"] for row in rows)
    a, b = x.convert("B", lane, raw, CLOCK)["independent"]
    assert a["canonical_key"] != b["canonical_key"]
    assert all("attribute" not in item["payload"] for item in (a, b))


def test_explicit_negation_is_not_ability_residence_or_a_completed_event():
    raw = "我从没去过宁波。"
    x = AnchoredExtractor
    fact = dict(subject="用户", predicate="residence", value="宁波", content="住在宁波", evidence_span=raw)
    lane = x.schemas["B"](observations=[fact], experiences=[
        dict(subject="用户", content="去了宁波", evidence_span=raw),
    ])
    b = x.convert("B", lane, raw, CLOCK)
    item, = x.assemble([b])["independent"]
    assert item["memory_type"] == "semantic"
    assert item["payload"]["predicate"] == "statement" and item["payload"]["value"] == "我从没去过宁波"


def test_restricted_choice_requires_verbatim_activity_and_object():
    x = AnchoredExtractor
    raw = "日常阅读我用纸质书，只有出差时才用电子书。"
    like = dict(subject="用户", preference_object="电子书", description="用电子书",
                evidence_span="只有出差时才用电子书。", attitude="喜欢", condition="出差时阅读")
    lane = x.schemas["A"](tasks=[], preferences=[like], changes=[])
    row, = x.convert("A", lane, raw, CLOCK)["independent"]
    assert row["quote"] == raw and row["payload"]["conditions"] == ["阅读", "出差时"]
    lane.preferences[0].evidence_span = raw
    assert x.convert("A", lane, raw, CLOCK)["independent"] == [row]
    lane.preferences[0].condition = "出差时通勤"
    assert x.convert("A", lane, raw, CLOCK)["review_reason"] == "unverified_evidence"
    raw = "晨会纪要一律速记在白板上。"
    lane.preferences[0] = lane.preferences[0].model_copy(update=dict(
        condition="晨会纪要", preference_object="速记晨会纪要", evidence_span=raw, description="一律速记在白板上"))
    row, = x.convert("A", lane, raw, CLOCK)["independent"]
    assert row["payload"]["target"] == "速记在白板上"


@pytest.mark.parametrize("separator", ["，", "。[REDACTED]", "。取消订票。", "。我不再喝茶。", "。我住杭州。"])
def test_unverified_choice_cannot_mask_a_mutation_or_ambiguous_evidence(separator):
    raw = "我喜欢胡琴" + separator + "我住杭州。"
    x = AnchoredExtractor
    like = dict(subject="用户", preference_object="钢琴", description="喜欢", evidence_span="我喜欢胡琴", attitude="喜欢")
    a = x.schemas["A"](tasks=[], preferences=[like], changes=[])
    b = x.schemas["B"](observations=[dict(subject="用户", predicate="residence", value="杭州",
                                         content="我住杭州", evidence_span="我住杭州。")])
    parts = [x.convert("A", a, raw, CLOCK), x.convert("B", b, raw, CLOCK)]
    result = x.assemble(parts, raw=raw)
    assert result["status"] == "pending_review" and not result.get("fresh_only")


def test_unsupported_claim_has_a_review_receipt_without_retrying_the_model():
    class Model:
        model = "synthetic"
        calls = []

        def chat(self, messages, **kwargs):
            if "observations" in kwargs["response_schema"]["properties"]:
                self.calls.append("B")
                return json.dumps(dict(observations=[]))
            self.calls.append("A")
            return json.dumps(dict(changes=[], preferences=[],
                                   tasks=[dict(subject="用户", task="取件", description="取件", due_expression="后天",
                                               evidence_span="明天取件")]))

    model = Model()
    ex = AnchoredExtractor(model)
    try:
        result = ex.extract(RawNoteRecord("n", "s", "明天取件", event_time=CLOCK))
    finally:
        ex.close()
    assert result["status"] == "pending_review" and result["review_reason"] == "unverified_evidence"
    assert not result["independent"] and sorted(model.calls) == ["A", "B"]


def test_dual_v3_checkpoint_assembly_and_isolation():
    raw = "结算单往后推两天；我住无锡。我喜欢看展。"
    answers = {
        "A": dict(tasks=[], preferences=[dict(subject="用户", preference_object="看展", attitude="喜欢", condition="",
                description="喜欢看展", evidence_span="我喜欢看展")],
                changes=[change("reschedule", (1, "结算单"), (1, "往后推"), (1, "往后推两天")).model_dump()]),
        "B": dict(observations=[
            dict(memory_type="semantic", subject="用户", predicate="residence", value="无锡", content="我住无锡", evidence_span="我住无锡"),
            dict(memory_type="semantic", subject="用户", content="用户喜欢看展", evidence_span="我喜欢看展。"),
        ]),
    }

    class Mock:
        model = "synthetic"
        calls = []
        replacements = []

        def chat(self, messages, **kw):
            name = "A" if "changes" in kw["response_schema"]["properties"] else "B"
            prompt = json.loads(messages[-1]["content"])
            if "replacement" in prompt:
                assert prompt.pop("replacement") is True
                self.replacements.append(name)
            assert set(prompt) == {"text", "message_time", "timezone", "atoms"}
            self.calls.append(name)
            if len([n for n in self.calls if n == "B"]) == 1 and name == "B":
                raise TimeoutError
            return json.dumps(answers[name])

    model, saved = Mock(), []
    note = RawNoteRecord("n", "s", raw, event_time=CLOCK)
    extractor = AnchoredExtractor(model)
    try:
        with pytest.raises(RuntimeError):
            extractor.extract(note, save_partial=saved.append)
        result = extractor.extract(note, checkpoint=saved[0])
        assert result["schema_version"] == 3 and result["status"] == "mixed"
        assert [i["memory_type"] for i in result["independent"]] == ["preference", "semantic"]
        assert model.calls.count("A") == 1
        assert not model.replacements
        extractor.extract(replace(note, revision=2), checkpoint=saved[0])
        assert model.calls.count("A") == 2
        assert sorted(model.replacements) == ["A", "B"]
        extractor.extract(replace(note, space_id="other"), checkpoint=saved[0])
        assert model.calls.count("A") == 3
        extractor.extract(replace(note, revision=3, content=raw + "[REDACTED]"), checkpoint=saved[0])
        assert sorted(model.replacements) == ["A", "B"]
    finally:
        extractor.close()


def test_due_precision_and_coordinated_tasks_are_bound_to_full_quotes():
    assert due_patch("明天早上八点半前", CLOCK)["due_at"] == "2026-12-29T08:30:00+08:00"
    assert due_patch("往后顺延两天", CLOCK, "2026-12-31")["due_at"] == "2027-01-02"
    assert due_patch("明天中午十二点", CLOCK)["due_at"] == "2026-12-29T12:00:00+08:00"
    assert due_patch("下午四点半", CLOCK, "2027-01-02")["due_at"] == "2027-01-02T16:30:00+08:00"
    span = "同时寄走信封。"
    first = "明天上午十点去邮局，"
    a = dict(changes=[], tasks=[dict(task="寄信封", subject="我", description="寄信封",
                                     due_expression="明天上午十点", evidence_span=span)], preferences=[])
    x = AnchoredExtractor
    lane = x.schemas["A"].model_validate(a)
    item, = x.convert("A", lane, first + span, CLOCK)["independent"]
    assert item["quote"] == first + span and item["payload"]["due_at"].startswith("2026-12-29T10:")
    for prefix in ["如果明天上午十点去邮局，", "明天上午十点去邮局。"]:
        assert x.convert("A", lane, prefix + span, CLOCK)["review_reason"] == "unverified_evidence"


def test_missing_clock_recovered_only_from_the_same_task_and_single_explicit_schedule():
    from memory.anchored_extraction import explicit_task_schedule

    x = AnchoredExtractor
    schedule, action = "12月30日上午十点半", "去东湖会场领胸牌"
    description = schedule + action
    evidence = "还有" + schedule + "我要" + action + "。"
    task = dict(subject="我", task="领胸牌", description=description, evidence_span=evidence)
    row, = x.convert("A", x.schemas["A"](tasks=[task], changes=[], preferences=[]), evidence, CLOCK)["independent"]
    assert row["quote"] == evidence and row["payload"]["description"] == action
    assert row["payload"]["due_at"] == "2026-12-30T10:30:00+08:00"
    for raw in (schedule + "去西湖会场领胸牌", "如果" + description, schedule + "开会，之后" + action,
                "之前" + description, "明天去领胸牌", description + "，12月31日还回去"):
        assert not explicit_task_schedule(description, raw, CLOCK)
    for lead in ("12月30日", "12月25日九点", "12月30日九点至十点", "12月30日九点之后",
                 "12月30日九点或12月31日九点", "12月32日九点", "12月30日九点不要"):
        assert not explicit_task_schedule(lead + action, lead + action, CLOCK)


def test_resolver_keeps_identity_constraints_when_details_are_omitted():
    def cancel(who):
        raw = f"取消{who}。"
        return bind_change(raw, source_units(raw), change("cancel_task", (1, who), (1, "取消")))

    first = dict(title="和亚宁到南门取钥匙", assignee="self", type="task", due_at="2027-02-06", task_status="todo")
    second = dict(first, title="和亚宁到西门取钥匙", due_at="2027-02-07")
    assert select_task(cancel("和亚宁取钥匙那件事"), [first]) == first
    assert select_task(cancel("和亚宁取钥匙"), [first, second]) is None
    assert select_task(cancel("2月7日和亚宁取钥匙"), [first, second]) == second
    assert select_task(cancel("2月5日和亚宁取钥匙"), [first]) is None
    assert select_task(cancel("和小林取钥匙"), [first]) is None
    assert select_task(cancel("订单13"), [dict(first, title="核对订单135")]) is None


def test_a_task_date_and_daypart_constrain_the_same_identity():
    def cancel(s, name=None):
        return bind_change("取消" + s, source_units("取消" + s),
                           change("cancel_task", (1, name or s), (1, "取消")))

    a = dict(title="去体育中心学游泳", assignee="self", type="task", task_status="todo",
             due_at="2027-03-05T09:30:00+08:00")
    b = dict(a, due_at="2027-03-05T16:00:00+08:00")
    other = dict(a, title="去社区医院体检")
    assert select_task(cancel("3月5日上午去体育中心学游泳的安排"), [a, b, other]) == a
    assert select_task(cancel("3月5日下午四点去体育中心学游泳", a["title"]), [a, b]) == b
    assert not select_task(cancel("3月5日下午四点去体育中心学游泳"), [a])
    assert not select_task(cancel("3月5日上午九点去体育中心学游泳"), [a])
    assert not select_task(cancel("3月5日去体育中心学游泳"), [a, b])
    assert not select_task(cancel("3月5日上午去体育中心学游泳"), [dict(a, due_at="2027-03-05")])
    assert not select_task(cancel("3月5日上午去体育中心学游泳"), [other])
    assert not select_task(cancel("3月5日和3月6日去体育中心学游泳"), [a])


def test_preference_object_is_not_the_verb_or_a_hallucinated_variant():
    raw = "平时出门习惯用帆布包。"
    like = dict(subject="我", preference_object="出门用帆布包", description="习惯用",
                attitude="喜欢", evidence_span=raw, condition="平时")
    x = AnchoredExtractor

    def convert(pref):
        return x.convert("A", x.schemas["A"](preferences=[pref], changes=[], tasks=[]), raw, CLOCK)

    value = convert(like)["independent"][0]["payload"]
    assert value["target"] == "帆布包" and value["conditions"] == ["出门"]
    assert convert(dict(like, preference_object="红色帆布包"))["review_reason"] == "unverified_evidence"


def test_exception_must_be_grounded_and_can_only_expand_within_the_sentence():
    span = "我上班骑车"
    x = AnchoredExtractor
    lane = x.schemas["A"](preferences=[dict(subject="我", preference_object="骑车", condition="上班", description=span,
                            evidence_span=span, exceptions=["大雨"], attitude="喜欢")], changes=[], tasks=[])
    raw = span + "，大雨除外。"
    value, = x.convert("A", lane, raw, CLOCK)["independent"]
    assert value["quote"] == raw and value["payload"]["exceptions"] == ["大雨"]
    for remainder in ("。大雨除外。", "，别人不喜欢大雨。", "，暴雨除外。"):
        assert x.convert("A", lane, span + remainder, CLOCK)["review_reason"] == "unverified_evidence"


def test_profession_and_habitual_travel_lodging_cannot_replace_employer_or_home():
    x = AnchoredExtractor
    raw = "我从事材料研究工作，出差经常住东湖旅舍。"
    lane = x.schemas["B"](observations=[
        dict(subject="用户", predicate="workplace", value="材料研究", content="材料研究", evidence_span="我从事材料研究工作"),
        dict(subject="用户", predicate="residence", value="东湖旅舍", content="我住东湖旅舍", evidence_span="出差经常住东湖旅舍"),
    ])
    rows = x.convert("B", lane, raw, CLOCK)["independent"]
    assert all(v["payload"]["predicate"] == "statement" for v in rows)
    assert [v["summary"] for v in rows] == ["我从事材料研究工作", "出差经常住东湖旅舍"]


@pytest.mark.parametrize("suffix,included", [
    ("今年还没开始骑过车。", True), ("现在还没买车票。", False), ("小周还没开始骑车。", False),
])
def test_plan_retains_only_its_own_explicit_progress(suffix, included):
    span = "周末打算去骑车，"
    x = AnchoredExtractor
    lane = x.schemas["A"](changes=[], tasks=[], preferences=[], plans=[dict(subject="我", evidence_span=span)])
    plan, = x.convert("A", lane, span + suffix, CLOCK)["independent"]
    assert (suffix.strip("。") in plan["quote"]) is included
    assert plan["quote"] in span + suffix and plan["summary"] == plan["quote"]


def test_scoped_preference_and_blocker_must_be_literal_evidence():
    raw = "通勤的时候，我喜欢听播客。提交计划书，等审批通知。"
    a = dict(changes=[], preferences=[dict(subject="我", preference_object="播客", attitude="喜欢",
                                          condition="通勤时", description="听播客", evidence_span="我喜欢听播客")],
             tasks=[dict(task="提交计划书", subject="我", description="提交计划书", blockers=["等审批通知"],
                         evidence_span="提交计划书，等审批通知。")])
    x = AnchoredExtractor
    result = x.convert("A", x.schemas["A"].model_validate(a), raw, CLOCK)
    task, pref = result["independent"]
    assert task["payload"]["blockers"] == ["等审批通知"]
    assert pref["payload"]["conditions"] == ["通勤"] and pref["quote"] == "通勤的时候，我喜欢听播客。"
    a["tasks"][0]["blockers"] = ["负责人休假"]
    assert x.convert("A", x.schemas["A"].model_validate(a), raw, CLOCK)["review_reason"] == "unverified_evidence"


def test_inferred_places_are_not_durable_attributes_and_plans_are_not_completed_events():
    x = AnchoredExtractor
    raw = "去市民公园晨练。在江河诊所量血压。我住在江北。明年打算去昆明旅行。"
    lane = x.schemas["B"].model_validate(dict(observations=[
        dict(subject="用户", predicate="residence", value="市民公园",
             content="用户住在市民公园附近", evidence_span="去市民公园晨练"),
        dict(subject="用户", predicate="workplace", value="江河诊所",
             content="用户在江河诊所上班", evidence_span="在江河诊所量血压"),
        dict(subject="用户", predicate="residence", value="江北",
             content="用户住在江北，有两套房", evidence_span="我住在江北"),
    ]))
    fact, = x.convert("B", lane, raw, CLOCK)["independent"]
    assert fact["payload"]["value"] == "江北" and fact["summary"] == "我住在江北"
    a = x.schemas["A"].model_validate(dict(tasks=[], changes=[], preferences=[], plans=[
        dict(subject="用户", evidence_span="明年打算去昆明旅行")]))
    plan, = x.convert("A", a, raw, CLOCK)["independent"]
    assert plan["payload"]["predicate"] == "intention" and plan["memory_type"] == "semantic"


def test_action_recovery_only_inserts_the_verified_aspect_marker():
    raw = "发票扫描件已经发给设计部。"
    c = change("complete_task", (1, "发票扫描件发给设计部"), (1, "已经发给"), intent="reported")
    item = bind_change(raw, source_units(raw), c)
    assert item["fragment"] == raw[:-1]
    assert pending_operations(raw, [item]) == [item]
    wrong = c.model_copy(update={"target": c.target.model_copy(update={"quote": "发票扫描件发给财务部"})})
    assert bind_change(raw, source_units(raw), wrong) is None


@pytest.mark.parametrize("tail", ["已发给前台。", "已经发给前台啦，这事办完了。", "刚才已经发给前台了，这项待办已完成。"])
def test_completion_keeps_recipient_even_with_short_model_anchors(tail):
    raw = "回执照片" + tail
    action = (2, "已完成" if "已完成" in raw else "办完了") if "，" in raw else (1, "已发给")
    c = change("complete_task", (1, "回执照片"), action, intent="reported")
    item = bind_change(raw, source_units(raw), c)
    assert "前台" in item["fragment"] and pending_operations(raw, [item]) == [item]
    assert pending_operations(raw, [dict(item, recipient="后台")]) is None
    a = dict(type="task", title="把回执照片发给前台", task_status="todo", assignee="self")
    b = dict(a, title="把回执照片发给后台")
    assert select_task(item, [a, b]) == a
    assert select_task(item, [b]) is None
    assert select_task(item, [dict(a, source="记得把回执照片发给后台。")]) is None
    assert select_task(item, [dict(b, source="记得把回执照片发给前台。")]) is None


def test_delivery_word_order_may_change_but_receiver_and_document_must_still_match():
    raw = "寄送报销凭证给会计的截止日期延后两天。"
    item = bind_change(raw, source_units(raw),
                       change("reschedule", (1, "寄送报销凭证给会计的截止日期"), (1, "延后"), (1, "两天")))
    a = dict(type="task", title="把报销凭证寄给会计", task_status="todo", assignee="self")
    b = dict(a, title="把报销凭证寄给会计助理")
    assert select_task(item, [a, b]) == a
    for other in (b, dict(a, title="把决算凭证寄给会计"), dict(a, title="寄送报销凭证给会计主管")):
        assert select_task(item, [other]) is None
    assert select_task(item, [a, dict(a, title="寄送报销凭证给会计")]) is None


def test_dated_handoff_requires_the_exact_place_object_and_direction_in_the_live_source():
    raw = "取消1月5日去北楼服务站交水费存根。"
    item = bind_change(raw, source_units(raw), change("cancel_task", (1, raw[2:-1]), (1, "取消")))
    a = dict(type="task", assignee="self", title="递交水费存根", task_status="todo",
             location="北楼服务站", due_at="2027-01-05", source="一月初把水费存根送到北楼服务站办理过户。")
    assert select_task(item, [a]) == a
    for other in (dict(a, source="把水费存根送到北楼服务站二楼。"), dict(a, source="把电费存根送到北楼服务站。"),
                  dict(a, source="到北楼服务站取水费存根。"), dict(a, location="南楼服务站"),
                  dict(a, due_at="2027-01-06"), dict(a, source=None)):
        assert select_task(item, [other]) is None
    assert select_task(item, [a, dict(a, title="再次递交")]) is None
    raw = "把向北楼服务站提交水费存根的日期往后推两天。"
    item = bind_change(raw, source_units(raw), change("reschedule",
        (1, "向北楼服务站提交水费存根的日期"), (1, "往后推"), (1, "两天")))
    assert select_task(item, [a]) == a
    assert select_task(item, [a, dict(a, due_at="2027-02-05")]) is None
    assert select_task(item, [dict(a, location="北楼服务站二楼")]) is None


def test_parenthesized_alias_is_evidence_not_part_of_the_subject_or_a_new_person():
    x = AnchoredExtractor
    label = "师姐方琪（大家都叫她小琪）"
    raw = label + "住在海宁。"
    b = x.schemas["B"](observations=[dict(subject=label, predicate="residence", content=raw,
                                          evidence_span=raw, value="海宁")])
    item, = x.convert("B", b, raw, CLOCK)["independent"]
    assert item["payload"]["subject"] == "师姐方琪" and item["quote"] == raw
    assert label not in item["canonical_key"]


def test_carrying_task_can_omit_modifier_but_not_substitute_location_or_partial_number():
    raw = "取消带编号12的样机去西站检修的任务。"
    item = bind_change(raw, source_units(raw), change("cancel_task", (1, raw[2:-1]), (1, "取消")))
    a = dict(type="task", title="带仓库里的编号12的样机去西站检修", task_status="todo", assignee="self")
    assert select_task(item, [a]) == a
    for title in ("带编号312的样机去西站检修", "带编号12的样机去东站检修", "拿编号12的样机去西站检修"):
        assert select_task(item, [dict(a, title=title)]) is None


def test_adjacent_acknowledgement_cannot_steal_another_task_or_ignore_a_denial():
    c = change("complete_task", (1, "申请表"), (2, "办完了"), intent="reported")
    for raw in ("申请表，报销办完了。", "申请表还没交，这事办完了。", "申请表只完成了一半，这事办完了。"):
        assert not bind_change(raw, source_units(raw), c)
    raw = "不用上门了。去大厅取文件不用去了，彻底取消。"
    lane = AnchoredExtractor.schemas["A"](changes=[
        change("cancel_task", (2, "去大厅取文件"), (2, "不用去了"), intent="reported"),
        change("cancel_task", (3, "彻底取消"), (3, "取消"), intent="reported"),
    ], preferences=[], tasks=[])
    result = AnchoredExtractor.convert("A", lane, raw, CLOCK)
    item, = result["pending_fragments"]
    assert item["fragment"] == "去大厅取文件不用去了，彻底取消"
    assert pending_operations(raw, [item]) == [item]


def test_context_on_cancellation_requires_an_observed_adjacent_clause_for_same_subject_and_topic():
    before, decision = "刚才已经上传成绩单", "取消邮寄纸质成绩单"
    raw = before + "，" + decision
    note = RawNoteRecord("n", "s", raw)
    fragment = dict(start=len(before)+1, hint="邮寄纸质成绩单", fragment=decision)
    report = dict(memory_type="episodic", payload=dict(subject="user"), quote=before)
    assert _cancellation_context(note, fragment, [report]) == (before, raw)
    for changed in ([], [dict(report, payload=dict(subject="李超"))], [dict(report, quote="上传成绩单")]):
        assert _cancellation_context(note, fragment, changed) == ("", decision)
    assert not _cancellation_context(note, dict(fragment, hint="领取车票"), [report])[0]
    assert not _cancellation_context(replace(note, content=raw.replace("，", "。")), fragment, [report])[0]


def test_only_fully_grounded_cross_lane_references_can_be_released():
    x = AnchoredExtractor
    raw = "同事陆江住在南宁，陆江在展馆工作。"
    a = x.schemas["A"](tasks=[], changes=[], preferences=[], references=[raw])
    claims = [dict(subject="陆江", content=s, evidence_span=s) for s in ["同事陆江住在南宁", "陆江在展馆工作"]]
    for selected in (claims, claims[:1]):
        b = x.schemas["B"](observations=selected)
        out = x.assemble([x.convert("A", a, raw, CLOCK), x.convert("B", b, raw, CLOCK)])
        assert out["status"] == ("ready" if len(selected) == 2 else "mixed")
    for span in ("请提醒我交费", "合同任务延期", "我不再吃糖", "我打算去商场"):
        a = x.schemas["A"](tasks=[], changes=[], preferences=[], references=[span])
        b = x.schemas["B"](observations=[dict(subject="我", content=span, evidence_span=span)])
        out = x.assemble([x.convert("A", a, span, CLOCK), x.convert("B", b, span, CLOCK)])
        assert out["pending_fragments"]


def test_reported_process_outcome_requires_independent_evidence_and_cannot_complete_a_task():
    x = AnchoredExtractor
    def parse(first, observed):
        raw = first + "，取消明天的电话咨询。"
        a = x.schemas["A"](preferences=[], tasks=[], changes=[
            change("complete_task", (1, first), (1, "审核通过"), intent="reported"),
            change("cancel_task", (2, "明天的电话咨询"), (2, "取消")),
        ])
        b = x.schemas["B"](observations=[dict(subject="用户", content=observed, evidence_span=observed)])
        return x.assemble([x.convert("A", a, raw, CLOCK), x.convert("B", b, raw, CLOCK)], raw=raw)

    fact = "我的资格审核通过"
    result = parse(fact, fact)
    assert result["status"] == "mixed"
    assert [op["operation"] for op in result["pending_fragments"]] == ["cancel_task"]
    assert parse(fact, "资格审核通过")["status"] == "pending_review"
    for text in ("如果资格审核通过", "没有审核通过", "把待办标记为审核通过"):
        assert parse(text, text)["status"] == "pending_review"


def test_read_only_references_can_contain_a_note_request_or_the_exact_source_speaker():
    x = AnchoredExtractor
    event = "值班组已经搬到新楼"

    def process(prefix):
        raw = prefix + event + "。"
        a = x.schemas["A"](tasks=[], changes=[], preferences=[], references=[raw])
        b = x.schemas["B"](observations=[], experiences=[dict(subject="林敏", content=event, evidence_span=event)])
        return x.assemble([x.convert("A", a, raw, CLOCK), x.convert("B", b, raw, CLOCK)], raw=raw)

    for prefix in ("林敏说", "林敏发消息说"):
        assert process(prefix)["status"] == "ready"
    for prefix in ("林敏没有说", "林敏问", "林敏的同事说", "林敏提醒我", "林敏说要是"):
        assert process(prefix)["pending_fragments"]
    raw = "顺便记一下陆凯目前供职于南城美术馆。"
    a = x.schemas["A"](tasks=[], changes=[], preferences=[], references=[raw])
    b = x.schemas["B"](observations=[dict(subject="陆凯", content=raw[5:-1], evidence_span=raw[5:-1])])
    out = x.assemble([x.convert("A", a, raw, CLOCK), x.convert("B", b, raw, CLOCK)], raw=raw)
    assert out["status"] == "ready"


def test_positive_action_under_exclusive_condition_is_not_a_negative_preference():
    x = AnchoredExtractor
    raw = "只有去山区才会改用纸地图。"
    bad = dict(subject="我", preference_object="纸地图", attitude="不喜欢", withdrawn=True,
               description="用纸地图", condition="导航", evidence_span=raw)

    def parse(text, **patch):
        pref = dict(bad, evidence_span=text, **patch)
        lane = x.schemas["A"](tasks=[], changes=[], preferences=[pref])
        return x.convert("A", lane, text, CLOCK)

    item, = parse(raw)["independent"]
    assert item["memory_type"] == "semantic" and item["quote"] == raw[:-1]
    assert item["payload"]["value"] == raw[:-1] and not item["payload"].get("withdrawn")
    for other in ("只有去山区才会改用纸地图吗？", "只有去山区才会改用电子地图。", "只有去山区才不喜欢用纸地图。"):
        assert parse(other)["review_reason"] == "unverified_evidence"
    assert parse("小刘" + raw, subject="小刘")["review_reason"] == "unverified_evidence"


def test_attributed_advice_is_not_a_user_preference_or_task_change():
    x = AnchoredExtractor
    for text in ["老师建议每天朗读", "她建议每天朗读", "老师不建议每天朗读", "老师建议取消那件事"]:
        lane = x.schemas["B"](observations=[], references=[text])
        out = x.convert("B", lane, text, CLOCK)
        if text.startswith("老师建议每天"):
            item, = out["independent"]
            assert (item["memory_type"], item["payload"]["subject"], item["quote"]) == ("episodic", "老师", text)
        else:
            assert out["pending_fragments"] and not out["independent"]


def test_literal_alias_references_need_one_confirmed_subject_and_a_positive_relation():
    x = AnchoredExtractor
    for prefix, accepted in (("同事郭航（朋友们都喊他小航）", True),
                             ("同事郭航（以前朋友们都喊他小航）", False),
                             ("同事郭航和小航", False)):
        raw = prefix + "，郭航住在苏州。"
        lane = x.schemas["B"](references=[prefix], observations=[
            dict(subject="郭航", content="郭航住在苏州", value="苏州", predicate="residence", evidence_span="郭航住在苏州"),
        ])
        result = x.convert("B", lane, raw, CLOCK)
        assert bool(result["pending_fragments"]) != accepted
        assert [v["quote"] for v in result["independent"]] == ["郭航住在苏州"] + ([prefix] if accepted else [])
