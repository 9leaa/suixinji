"""Synthetic, independent contracts for attribution, time and compound questions."""

from dataclasses import replace

import pytest

from memory import grounded_answers as ga
from memory.fts_tokenizer import split_compound_query
from memory.pg_evidence_store import EvidenceRef, MemoryCardView, RawNoteRecord
from memory.pg_hybrid_retrieval import RankedMemoryHit, RankedNoteHit


def card(key, text, kind="semantic", **payload):
    return MemoryCardView(key, "s", kind, text, text, payload, event_time="2024-06-15",
                          evidences=(EvidenceRef("n-" + key, 1, text),))


def answer(q, *cards, versions=(), tasks=()):
    subjects = ga.named_subjects(q, cards)
    hits = [RankedMemoryHit(c, .1, 1, 1., 1, .9, rerank_score=.98) for c in cards]
    return ga.compose_answer(q, hits, versions, tasks, history=bool(versions), subjects=subjects,
                             multiple=bool(split_compound_query(q)) or len(subjects) > 1, task_list=bool(tasks))


def test_identifier_flows_forward_only_in_its_own_topic():
    q = "钥匙放在哪里，另外设备DK-80测量了什么，温度是多少？"
    assert not ga._selectors(q, "钥匙放在哪里")
    assert ga._selectors(q, "另外设备DK-80测量了什么") == {"dk-80"}
    assert ga._selectors(q, "温度是多少") == {"dk-80"}
    q = "DK-80的温度是多少，另外钥匙放在哪里，我本人长住在哪里？"
    assert not ga._selectors(q, "另外钥匙放在哪里")
    assert not ga._selectors(q, "我本人长住在哪里")
    assert ga.explicit_person("我本人长住在哪里") == "user"


def test_old_subject_labels_with_nicknames_require_explicit_quoted_support():
    decorated = "表弟吴浩（大家都喊他阿浩）"
    assert ga.person_labels(decorated) == {"表弟吴浩", "表弟", "吴浩"}
    assert ga.explicit_alias(decorated, decorated + "在码头值班") == "阿浩"
    assert not ga.explicit_alias(decorated, "他今天在码头值班")
    for other in ("吴浩（二组）", "吴浩（不再叫小明）", "吴浩（外号可能是小明）"):
        assert ga.person_name(other) == other


def test_document_heading_is_a_qualifier_not_an_independent_question():
    question = "温室值班记录里，棚位G-51读数是多少，做了什么处理？"
    parts = ga._clauses(question)
    assert parts == ["温室值班记录里，棚位G-51读数是多少", "做了什么处理"]
    assert all(ga._selectors(question, q) == {"g-51"} for q in parts)
    other = card("job", "我上次去温室看望同事", "episodic")
    assert not answer(question, other)[0]
    assert ga._clauses("谁负责值班，棚位G-51读数是多少？") == ["谁负责值班", "棚位G-51读数是多少"]


@pytest.mark.parametrize("opening", ["港区调度簿里", "上次那份排班表中", "档案室二号柜里面", "现场交班册之内"])
def test_locative_headers_constrain_unknown_objects_even_for_an_unseen_source_name(opening):
    question = opening + "，工位XS-38是几号启动的，操作员是谁？"
    other = card("unrelated", opening + "有一位操作员负责工位XS-37", predicate="statement")
    parts = ga._clauses(question)
    expected = {"xs-38", "二号"} if "二号" in opening else {"xs-38"}
    assert len(parts) == 2 and all(ga._selectors(question, part) == expected for part in parts)
    assert not answer(question, other)[0]
    assert len(ga._clauses("谁在" + opening + "，工位XS-38几点开机？")) == 2
    assert len(ga._clauses("文件在" + opening + "，另外小白在哪上班？")) == 2


def test_followup_uses_the_last_identified_question_rather_than_combining_distinct_objects():
    q = "谷仓CD-5有几台设备，谷仓YG-10放了什么，谁负责维护？"
    assert ga._selectors(q, "谁负责维护") == {"yg-10"}


def test_record_date_qualifies_a_named_record_only_and_is_not_a_generated_quote():
    text = "夜班笔记：接线台V-74换装了陶瓷面板"
    n = RawNoteRecord("a", "s", text, revision=3, event_time="2025-02-03T20:45:00+00:00")
    q = "2月4日接线台V-74换装了什么面板？"
    def ask(question, note=n):
        hit = RankedNoteHit(note, .1, 1, 1., 1, .9, rerank_score=.99)
        return ga.compose_answer(question, [], [], [], history=False, subjects=set(), multiple=False, raw_notes=[hit])
    result, refs, missing = ask(q)
    assert not missing and "2月4日的记录" in result
    assert refs["source_quotes"] == [dict(note_id="a", note_revision=3, quote=text)]
    for wrong in (q.replace("4日", "5日"), q.replace("V-74", ""), q.replace("V-74", "V-75"), "2024年" + q):
        assert not ask(wrong)[0]
    for other in (replace(n, event_time=""), replace(n, content="昨天" + text), replace(n, content="1月9日" + text)):
        assert not ask(q, other)[0]


def test_only_a_current_literal_nickname_supplies_a_named_subject():
    q = "办公室里南哥负责什么工作？"
    live = card("x", "秦南被喊作南哥", subject="秦南", predicate="statement")
    assert ga.named_subjects(q, [live]) == {"南哥"}
    for text in ("秦南以前被喊作南哥", "秦南可能被喊作南哥", "秦南与南哥在办公室"):
        assert "南哥" not in ga.named_subjects(q, [card("v", text, subject="秦南", predicate="statement")])


def test_background_scope_keeps_requests_and_qualifiers():
    assert ga.answer_scope("先不提之前的出差，我住在哪儿？") == "我住在哪儿？"
    assert ga.answer_scope("验收已经结束，顺便问一下，谁负责维修？") == "谁负责维修？"
    assert ga.answer_scope("刚把入库手续办妥，顺便问一句，我住在哪里？") == "我住在哪里？"
    assert ga.explicit_person("只确认我如今实际长住哪座城？") == "user"
    for q in ("我的车停在哪，顺便查一下，谁负责维修？", "告诉我订单进度，再问一下，谁负责维修？",
              "关于卡号L-40，查一下，什么时候到期？", "关于仪表，查一下，量程有多大？"):
        assert ga.answer_scope(q) == q
    q = "关于卡号L-40，查一下，什么时候到期？"
    assert ga._selectors(q, "什么时候到期") == {"l-40"}


def test_changed_dates_may_be_public_announcements_and_aliases_can_move():
    assert not ga.focus("春季花展最新改到哪天开放？")
    assert ga.focus("我提交花展申请的任务最新改到哪天？") == "task"
    assert ga.explicit_person("小田现在搬家定居在哪座城市？") == "小田"
    n = RawNoteRecord("r", "s", "传出下半年展销中心要整体搬迁，未经证实。")
    assert ga.qualified_source("展销中心下半年搬迁的消息确定了吗", [n])[2] == "未经证实"
    assert not ga.qualified_source("展销中心上半年搬迁的消息确定了吗", [n])


def test_profile_does_not_repeat_departure_or_move_history():
    c = card("addr", "白杨从兰州搬到平凉", subject="白杨", predicate="residence", value="平凉")
    old = EvidenceRef("n-origin", quote="白杨住兰州")
    c = replace(c, evidences=(old, *c.evidences), scope={"current_source_note_id": "n-addr"})
    clean, conflicts = ga.profile_assertions([c])
    assert not conflicts and len(clean) == 1
    assert "兰州" not in clean[0].title + clean[0].summary
    assert clean[0].evidences == c.evidences[-1:] and "兰州" in clean[0].evidences[0].quote
    text, refs, missing = answer("白杨现在住哪里？", c)
    assert not missing and "平凉" in text and "兰州" not in text and refs["note_ids"] == ["n-addr"]


def test_narrative_uses_one_span_and_requires_matching_ids_and_clause_scores():
    story = "3月6日夜班巡检时，林久给泵站TX-786换上了陶瓷密封圈"
    q = "3月6日夜班巡检时林久给泵站TX-786换了什么零件？"
    n = RawNoteRecord("a", "s", "其他：钥匙放在包里。" + story + "。", revision=4)
    hit = RankedNoteHit(n, .1, 1, 1., 1, .9, rerank_score=.98)

    def ask(text, *hits):
        return ga.compose_answer(text, [], [], [], history=False, subjects={"林久"}, multiple=False, raw_notes=hits)

    rendered, refs, missing = ask(q, hit)
    assert not missing and rendered == story
    assert refs == dict(memory_ids=[], note_ids=["a"], source_quotes=[dict(note_id="a", note_revision=4, quote=story)])
    assert not ask(q, replace(hit, clause_scores=(("其他问题", .99), (q, .08))))[0]
    for other in ("TX-78", "TX-7861", "BE-786"):
        assert not ask(q.replace("TX-786", other), hit)[0]
    for other in (q.replace("3月", "2月"), q.replace("什么零件", "什么零件价格是多少元"),
                  q.replace("换了什么零件", "的电压是多少")):
        assert not ask(other, hit)[0]
    for note in (replace(n, is_forgotten=True), replace(n, forgotten_spans=("陶瓷",)),
                 replace(n, content="听说" + story), replace(n, content=story.replace("林久", "同事"))):
        assert not ask(q, replace(hit, note=note))[0]
    conflict = replace(hit, note=replace(n, note_id="b", content=story.replace("陶瓷", "碳纤维")))
    assert not ask(q, hit, conflict)[0]


def test_story_can_supply_a_separate_clause_without_overriding_a_task_state():
    task = card("t", "领取邮包", "task", task_status="done")
    q1, q2 = "领取邮包的任务完成了吗", "维修记录中液压机的滤芯换成了哪种材质"
    story = "维修记录中液压机的滤芯换成了玻璃纤维"
    n = RawNoteRecord("n", "s", story + "。领取邮包仍有疑问。")
    raw = RankedNoteHit(n, .1, 1, 1., 1, .9, rerank_score=.98, clause_scores=((q1, .97), (q2, .98)))
    hit = RankedMemoryHit(task, .1, 1, 1., 1, .9, rerank_score=.98)
    text, refs, missing = ga.compose_answer(f"{q1}？{q2}？", [hit], [], [], history=False, task_list=True,
                                            subjects=set(), multiple=True, raw_notes=[raw])
    assert not missing and "已完成" in text and story in text and "疑问" not in text
    assert refs["memory_ids"] == ["t"] and refs["note_ids"] == ["n-t", "n"]
    for q in ("液压机的滤芯更换任务完成了吗", "我现在喜欢哪种液压机的滤芯", "林久现在住在哪儿"):
        assert not ga._narrative_source(q, set(), [raw])


@pytest.mark.parametrize("left,right", [("BH-7", "BH-71"), ("四号", "十四号"), ("机位K区", "机位H区")])
def test_object_identity_must_hold_for_the_followup_too(left, right):
    q = f"值班记录里{left}闸门更换了哪种电机，试车电压是多少？"
    story = f"值班记录：{right}闸门更换了三相电机，试车电压是380伏"
    n = RawNoteRecord("second", "s", story)
    h = RankedNoteHit(n, .1, 1, 1., 1, .9, rerank_score=.99)
    other = RankedMemoryHit(card("other", story), .1, 1, 1., 1, .9, rerank_score=.99)
    for cards, notes in [([], [h]), ([other], [])]:
        text, refs, missing = ga.compose_answer(q, cards, [], [], history=False, subjects=set(),
                                                multiple=True, raw_notes=notes)
        assert missing and not text and not refs["note_ids"]
    assert not ga._selectors("Q1待办有哪些？", "Q1待办有哪些")
    assert not ga._selectors("检查BH-7闸门。维修电机了吗？", "维修电机了吗")


def test_context_qualifiers_do_not_name_people_or_create_independent_questions():
    assert ga.explicit_person("林安在当前工作空间里住在哪里") == "林安"
    assert ga.explicit_person("林安如今常驻在哪里") == "林安"
    assert ga.explicit_person("我现如今给哪家公司工作") == "user"
    assert ga.explicit_person("我给哪家公司工作") == "user"
    assert ga.explicit_alias("林安", "唯有林安被称作小草，住在福州") == "小草"
    assert ga._clauses("根据最新的资料，我在哪个城市常住？") == ["我在哪个城市常住"]
    assert ga._clauses("根据什么决定的，我要带什么？") == ["根据什么决定的", "我要带什么"]


def test_legacy_slot_needs_its_value_in_the_quote_and_cannot_replace_residence():
    reg = card("registration", "我户籍在东莞", slot="household_registration", value="东莞")
    day = card("home", "我长住惠州", slot="residence_city", value="惠州")
    assert ga.profile_attribute(reg) == "household_registration"
    assert ga.profile_attribute(replace(reg, payload=dict(reg.payload, value="株洲"))) is None
    assert "东莞" in answer("我的户口还留在哪座城？", day, reg)[0]
    assert "惠州" in answer("我眼下长住在哪个市？", reg, day)[0]
    assert not answer("我的户口还留在哪座城？", day)[0]
    assert not answer("我眼下长住在哪个市？", reg)[0]
    assert not answer("我的籍贯是哪里？", reg)[0]


def test_an_expired_item_cannot_be_replaced_by_a_different_active_object_at_the_same_place():
    old = card("old", "海港沿线部署无线电中继台", value="无线电中继台", valid_until="2020-01-01")
    nearby = card("site", "海港的船舶观测点在北岸", value="北岸")
    query = "按照目前的部署，海港现在固定启用哪套无线电中继台？"
    assert not answer(query, nearby, old)[0]
    current = card("new", "海港的无线电中继台已换成W4", value="W4")
    assert "W4" in answer(query, nearby, old, current)[0]


def test_chronology_follows_event_time_and_only_cites_the_matching_version():
    c = card("addr", "我住南京", predicate="residence", value="南京")
    versions = [dict(memory_id="addr", title=city, summary=city, payload=dict(predicate="residence", value=city),
                     source_note_id="n"+date, event_time=date, evidences=[dict(note_id="n"+date)], change_reason="update")
                for date, city in (("2024-01-01", "南京"), ("2021-01-01", "杭州"), ("2022-01-01", "德清"))]
    text, refs, missing = answer("我2023年住哪里？", c, versions=versions)
    assert not missing and "德清" in text and "南京" not in text and refs["note_ids"] == ["n2022-01-01"]
    text, refs, _ = answer("我最早住哪里？", c, versions=versions)
    assert "杭州" in text and refs["note_ids"] == ["n2021-01-01"]
    text, refs, _ = answer("我2021年以前住哪里？", c, versions=versions)
    assert not text and not refs["note_ids"]


def test_same_time_contradictions_are_not_broken_by_retrieval_order():
    a = card("one", "小沐住宁波", subject="小沐", predicate="residence", value="宁波")
    b = card("two", "小沐住无锡", subject="小沐", predicate="residence", value="无锡")
    for pair in ((a, b), (b, a)):
        text, refs, _ = answer("小沐现在住哪？", *pair)
        assert not text and not refs["note_ids"] and ga.profile_assertions(pair)[1]
    locked = replace(b, user_locked=True)
    assert "无锡" in answer("小沐现在住哪？", a, locked)[0]


def test_active_withdrawal_suppresses_prior_dated_slot_and_respects_lock():
    old = card("first", "我住在滁州", predicate="residence", value="滁州")
    closed = replace(card("new", "我不再住在滁州", predicate="residence", value="滁州", retracted=True),
                     event_time="2024-08-01")
    assert ga.profile_assertions([closed, old]) == ([], [])
    assert not answer("我现在住在何处？", old, closed)[0]
    assert ga.profile_assertions([old, replace(closed, event_time=old.event_time)])[1]
    assert "滁州" in answer("我现在住在哪里？", replace(old, user_locked=True), closed)[0]
    assert "滁州" in answer("我现在住在哪里？", old, replace(closed, evidences=()))[0]


def test_period_pause_hides_a_daypart_routine_and_its_exact_copy_but_preserves_history_and_other_scopes():
    old = card("habit", "下午常喝苏打水", "preference", target="苏打水", conditions=["下午"], details="常喝苏打水")
    copy = replace(card("copy", old.summary, predicate="statement", value=old.summary), evidences=old.evidences)
    other = card("trip", "出差时常喝苏打水", "preference", target="苏打水", conditions=["出差时"])
    pause = replace(card("pause", "训练期间完全不喝苏打水了", "preference",
                         target="苏打水", conditions=["训练期间"], withdrawn=True), event_time="2025-01-01")
    def visible(*items):
        return {c.memory_id for c in ga.profile_assertions(items)[0]}
    assert visible(old, copy, other, pause) == {"trip"}
    assert visible(old, copy, other, replace(pause, evidences=())) == {"habit", "trip"}
    assert visible(old, copy, replace(pause, payload=dict(pause.payload, subject="小陆"))) == {"habit"}
    assert visible(replace(old, user_locked=True), copy, pause) == {"habit"}
    assert visible(old, replace(copy, payload=dict(copy.payload, attribute="配料")), pause) == {"copy"}
    assert visible(old, replace(copy, evidences=(EvidenceRef("other", 1, old.summary),)), pause) == {"copy"}


def test_more_specific_withdrawal_hides_overbroad_recommendations_only():
    broad = card("p1", "晨跑喜欢听电台", "preference", target="电台", conditions=["日常晨跑"])
    other = card("p2", "值班喜欢听电台", "preference", target="电台", conditions=["值班"])
    closed = replace(card("p3", "周末晨跑不再听电台", "preference", target="电台",
                          conditions=["周末晨跑"], withdrawn=True), event_time="2025-01-01")
    active, _ = ga.profile_assertions([broad, other, closed])
    assert [c.memory_id for c in active] == ["p2"]
    assert len(ga.profile_assertions([replace(broad, user_locked=True), other, closed])[0]) == 2
    assert len(ga.profile_assertions([broad, other, replace(closed, event_time="2019")])[0]) == 2


def test_literal_alias_is_not_a_guess_or_a_bare_verb():
    for alias in ("赵可被大家喊作小叶", "学校里大家都管赵可叫小叶", "赵可被大家叫做小叶"):
        assert ga.explicit_alias("赵可", alias) == "小叶"
    assert ga.explicit_alias("赵可", "表姐赵可大家都叫她小叶") == "小叶"
    assert ga.explicit_alias("赵可", "赵可也叫小叶，今天回来") == "小叶"
    for text in ["小叶和赵可", "赵可让我叫他过来", "赵可不再叫小叶", "赵可也叫小叶吗？", "赵可别名用户"]:
        assert not ga.explicit_alias("赵可", text)
    assert not ga.explicit_alias("user", "user昵称小叶")


def test_qualification_accepts_only_the_same_proposal_and_same_time():
    note = RawNoteRecord("n", "s", "东区体育场计划扩建游泳馆，纯属小道消息。")
    q = "东区体育场游泳馆的消息确定了吗？"
    assert ga.qualified_source(q, [note])[2] == "纯属小道消息"
    assert not ga.qualified_source(q.replace("东区", "南区"), [note])
    assert not ga.qualified_source(q.replace("游泳", "篮球"), [note])
    assert not ga.qualified_source(q, [replace(note, content="东区体育场计划取消游泳馆，纯属小道消息。")])
    assert ga.focus("体育场翻修公告改到了哪一天？") == ""
    assert ga.focus("体育场翻修任务截止时间改到了哪一天？") == "task"


def test_explicit_qualification_must_be_visible_unique_and_about_the_exact_claim():
    note = RawNoteRecord("n", "s", "我用黑墨水；下月分店可能要搬去万和，这事未经证实。", revision=2)
    question = "分店下月搬去万和的消息靠谱吗？"
    q = ga.qualified_source(question, [note])
    assert q and q[2] == "未经证实" and "墨水" not in q[1]
    for text in ["分店上月搬去万和的消息靠谱吗？", "分店下月不搬去万和的消息靠谱吗？", "总部搬去万和的消息靠谱吗？"]:
        assert ga.qualified_source(text, [note]) is None
    for notes in ([note, note], [replace(note, is_forgotten=True)],
                  [replace(note, forgotten_spans=("万和",))], [replace(note, content="分店下月搬去万和。其他消息未经证实。")]):
        assert not ga.qualified_source(question, notes)
    text, refs, missing = ga.compose_answer(question, [], (), (), history=False, subjects=set(), multiple=False,
                                              qualified_notes=[note])
    assert not missing and "未经证实" in text and "万和" not in text
    assert refs["note_ids"] == ["n"] and refs["source_quotes"][0]["note_revision"] == 2
    assert not answer(question, card("x", "我住在万和", predicate="residence", value="万和"))[0]


def test_residence_does_not_answer_an_unrelated_question_about_the_city():
    home = card("c", "我住在西安", predicate="residence", value="西安")
    for question in ["我定居城市的机场在哪里？", "我常住的城市附近有什么景点？", "我现居城市的户口地址在哪里？"]:
        assert not answer(question, home)[0]


def test_ce_coalesces_repeated_fields_without_changing_the_index_or_losing_provenance():
    phrase = "收到新书"
    item = replace(card("a", phrase, "episodic", event_summary=phrase), tags=("episode",))
    assert item.searchable_text() == "收到新书 | 收到新书 | episode | 收到新书"
    assert item.searchable_text(for_rerank=True) == item.evidences[0].quote
    extra = replace(item, title="读书", tags=("episode", "重要"), payload=dict(item.payload, location="开封"))
    assert extra.searchable_text(for_rerank=True) == "读书 | 收到新书 | 重要 | 开封"


def test_compound_schedule_uses_only_the_matching_tasks_first_evidence():
    q = "开发中心测噪声改到哪天？检测中心验温度原定哪天去？"
    first = card("sound", "开发中心测噪声", "task", task_status="todo", due_at="2026-07-28")
    second = card("heat", "检测中心验温度", "task", task_status="todo")
    older = dict(memory_id="sound", version=1, title=first.title, payload=dict(due_at="2026-07-20"),
                 evidences=[dict(note_id="old-sound")])
    initial = dict(memory_id="heat", version=1, title=second.title, source_time="2026-07-01T06:00:00+08:00",
                   payload=dict(description="7月25日上午九点去检测中心验温度"),
                   evidences=[dict(note_id="n-heat", quote="7月25日上午九点我要去检测中心验温度")])
    out, refs, missing = answer(q, first, second, versions=[older, initial])
    assert not missing and "07-28" in out and "07-25 09:00" in out and "07-20" not in out
    assert set(refs["note_ids"]) == {"n-sound", "n-heat"}
    for versions in ([older], [older, dict(initial, payload={})], [older, dict(initial, evidences=[])]):
        out, refs, missing = answer(q, first, second, versions=versions)
        assert missing == 1 and "07-20" not in out and refs["note_ids"] == ["n-sound"]


def test_initial_schedule_uses_first_live_task_version_even_if_event_ranks_first():
    past = dict(memory_id="task", version=1, title="递交报名表", payload=dict(task_status="todo", due_at="2026-07-22"),
                evidences=[dict(note_id="n-first")])
    current = dict(past, version=2, payload=dict(task_status="done", due_at="2026-07-29"))
    task = card("task", "递交报名表", "task", **current["payload"])
    event = card("e", "报名表已提交", "episodic")
    question = "报名表原定哪天递交？现在完成了吗？"
    text, refs, missing = answer(question, event, task, versions=(current, past))
    assert not missing and "原定截止 2026-07-22" in text and "改至 2026-07-29" in text and "已完成" in text
    assert refs["note_ids"] == ["n-first", "n-task"]
    assert not answer("报名表原定哪天递交？", event, task, versions=[current])[0]
    assert not answer("报名表原定几点递交？", event, task, versions=[past])[0]


def test_restriction_pair_does_not_infer_category_or_join_different_sources_or_people():
    cause = card("one", "对松子严重过敏", predicate="statement", value="松子")
    limit = card("two", "饼干里不能放松子", predicate="statement", value="松子")
    q = "我对哪种坚果过敏？饮食上需要避开什么？"
    limit = replace(limit, evidences=(EvidenceRef("n-one", 1, limit.summary),))
    text, refs, missing = answer(q, cause, limit)
    assert "过敏" in text and "不能放松子" in text and "坚果" not in text and missing == 1
    assert set(refs["memory_ids"]) == {"one", "two"}
    for other in [replace(limit, evidences=(EvidenceRef("other", 1, limit.summary),)),
                  replace(limit, payload=dict(limit.payload, subject="邻居"))]:
        assert not ga._dietary_limits("饮食需要避开什么", set(), [cause, other])


@pytest.mark.parametrize("q", ["小岑和小周分别住哪？", "小周和小岑分别住哪？", "小岑住哪？小周住哪？"])
def test_missing_person_is_not_replaced_by_a_different_person(q):
    a = card("one", "小岑住青岛", subject="小岑", predicate="residence", value="青岛")
    b = card("two", "我住昆明", predicate="residence", value="昆明")
    text, refs, missing = answer(q, b, a)
    assert "青岛" in text and "昆明" not in text and missing == 1 and refs["note_ids"] == ["n-one"]


@pytest.mark.parametrize("question", [
    "俱乐部里大家喊的灰鲸长年驻扎在哪个城市？",
    "之前组里提到的那个外号灰鲸现在住哪儿？",
    "线下活动认识的那位同伴长期驻扎在哪个城市？",
])
def test_a_high_scoring_matching_slot_cannot_establish_an_unknown_identity(question):
    a = card("one", "周营家住扬州", subject="周营", predicate="residence", value="扬州")
    b = card("two", "周营在金华驻扎", subject="周营", predicate="work_location", value="金华")
    text, refs, missing = answer(question, a, b)
    assert not text and missing and not refs["note_ids"]


def test_task_name_containing_list_word_is_not_a_request_for_open_tasks():
    done = card("close", "交设备清单", "task", task_status="done", close_reason="completed")
    todo = card("open", "交采购清单", "task", task_status="todo")
    listed = [dict(memory_id="open", title=todo.title, payload=todo.payload, evidences=[{"note_id": "n-open"}])]
    for q in ("设备清单任务完成了吗？", "设备清单任务是否已经完成？", "设备清单待办是什么状态？"):
        assert ga.task_status_question(q)
        text, refs, missing = answer(q, done, tasks=listed)
        assert not missing and "已完成" in text and refs["memory_ids"] == ["close"]
    for q in ("列出我的任务清单", "有哪些未完成的任务？"):
        assert not ga.task_status_question(q)
        assert "交采购清单" in answer(q, done, tasks=listed)[0]


def test_detached_expiry_needs_adjacent_spans_with_one_live_revision_and_no_later_qualification():
    name = "去年办理的通行证"
    result = "上个月已经过期了"
    note = RawNoteRecord("n", "s", name + result + "。", revision=3)
    q = name + "现在还能继续用吗？"
    def event(mid, quote):
        return replace(card(mid, quote, "episodic", predicate="statement"), evidences=(EvidenceRef("n", 3, quote),))
    first, second = event("identity", name), event("status", result)
    def join(a, b, source=note):
        return ga._joined_status(q, {"user"}, [a, b], {"n": source})
    assert join(first, second) == (name + result, "n", "identity", "status")
    assert not join(first, second, replace(note, revision=4))
    assert not join(first, replace(second, payload=dict(second.payload, subject="小方")))
    assert not join(first, second, RawNoteRecord("n", "s", name + "有效，另一证件" + result, revision=3))
    assert not join(first, second, RawNoteRecord("n", "s", name + result + "，但昨天已续费。", revision=3))
    assert not answer(q, first)[0]


def test_compared_task_status_requires_two_unique_subjects_and_a_shared_topic():
    first = card("east", "东院修理后门", "task", task_status="done", close_reason="cancelled")
    second = card("west", "西院修理后门", "task", task_status="todo")
    q = "东院和西院的两项修理后门安排，哪一项取消了、哪一项还保留？"
    out, refs, missing = answer(q, first, second)
    assert not missing and "东院修理后门（已取消）" in out and "西院修理后门（待办）" in out
    assert refs["memory_ids"] == ["east", "west"]
    for query, cards in [(q, [first]), (q, [first, second, replace(first, memory_id="dup")]),
                         (q.replace("修理后门", "修理铁制后门"), [first, second]),
                         (q.replace("修理后门", "更换玻璃"), [first, second])]:
        assert not ga._compared_tasks(query, [RankedMemoryHit(c, .1, 1, 1., 1, .9) for c in cards], set())


def test_unsupported_plan_cannot_borrow_a_discourse_marker_as_topic():
    plan = card("p", "另外打算夏天去海边", subject="user", predicate="intention")
    assert not answer("另外坏掉的旧柜子准备怎么处理？", plan)[0]


def test_explicit_replacement_requires_a_single_linked_source_and_same_old_item():
    q = "平时不再喝汽水后改喝什么"
    p = card("drink", "我不再喝汽水了，改喝豆浆", "preference", target="豆浆")
    assert ga._explicit_replacement(p, q, {"汽水"})
    assert not ga._explicit_replacement(p, q, {"苏打水"})
    assert not ga._explicit_replacement(p, "我喜欢汽水吗", {"汽水"})
    assert not ga._explicit_replacement(replace(p, evidences=(EvidenceRef("n", 1, "我不再喝汽水。改喝豆浆"),)), q, {"汽水"})


def test_switch_requires_a_withdrawal_at_the_same_revision_by_the_same_person():
    old = card("old", "我不再喝咖啡了", "preference", subject="用户", target="咖啡", withdrawn=True)
    new = card("new", "改喝麦茶", "preference", subject="用户", target="麦茶", attitude="喜欢")
    quote = "我不再喝咖啡了，改喝麦茶"
    new = replace(new, evidences=(EvidenceRef("n-old", 1, quote),))
    stale = card("stale", "我下午经常喝咖啡", predicate="statement")
    q = "我不再喝咖啡后改喝什么？"
    assert ga.replacement_ids(q, {"user"}, [old, new, stale]) == {"new"}
    assert answer(q, stale, old, new)[1]["memory_ids"] == ["new"]
    for bad in (replace(new, evidences=(EvidenceRef("n-new", 1, quote),)),
                replace(new, evidences=(EvidenceRef("n-old", 2, quote),)),
                replace(new, payload=dict(new.payload, subject="何亮")),
                replace(new, evidences=(EvidenceRef("n-old", 1, "我不再喝咖啡了。改喝麦茶"),))):
        assert not ga.replacement_ids(q, set(), [old, bad])
    assert not ga.replacement_ids("奶茶改喝什么？", set(), [old, new])


def test_profile_keeps_a_duty_only_from_the_current_employer_clause():
    job = card("work", "在天平研究院负责光学分析", subject="江岚", predicate="workplace", value="天平研究院")
    assert "光学分析" in ga.statement(ga.current_view(job))
    old = replace(job, evidences=job.evidences + (EvidenceRef("other", 1, "江岚在天平研究院工作"),))
    assert "光学分析" not in ga.statement(ga.current_view(old))


def test_separate_predicates_for_different_people_and_partial_attribute():
    a = card("one", "小岑住青岛", subject="小岑", predicate="residence", value="青岛")
    b = card("two", "我在瀚海工作", predicate="workplace", value="瀚海")
    other = card("three", "小岑在晨星工作", subject="小岑", predicate="workplace", value="晨星")
    text, refs, missing = answer("小岑的住址和我的工作单位各在哪儿？", other, a, b)
    assert not missing and "青岛" in text and "瀚海" in text and set(refs["memory_ids"]) == {"one", "two"}
    text, refs, missing = answer("小岑住在哪里？小岑的邮编是多少？", a, other)
    assert missing == 1 and "青岛" in text and refs["memory_ids"] == ["one"]


@pytest.mark.parametrize("q", ["周营现在常驻何处办公？", "周营被派驻在哪座城市工作？", "周营常驻哪儿上班？", "周营常年驻扎在哪个城市？"])
def test_duty_station_is_separate_from_home_and_employer(q):
    place = card("office", "周营在泰州工作", subject="周营", predicate="work_location", value="泰州")
    home = card("home", "周营家住徐州", subject="周营", predicate="residence", value="徐州")
    job = card("job", "周营在青峰工作", subject="周营", predicate="workplace", value="青峰")
    assert ga.asks_attribute_value(q, ga.focus(q))
    text, refs, missing = answer(q, home, job, place)
    assert "泰州" in text and not missing and refs["memory_ids"] == ["office"]
    assert not answer(q, home, job)[0]


def test_recipient_of_a_delivery_task_does_not_become_its_assignee():
    task = card("parcel", "把发票寄给吴芳", "task", assignee="self", task_status="todo")
    person = card("user", "吴芳在滨江工作", subject="吴芳")
    sender = card("sender", "张友在拱墅工作", subject="张友")
    cards = [task, person, sender]
    assert not ga.named_subjects("寄送发票给吴芳推迟到了哪天？", cards)
    assert ga.named_subjects("张友把发票寄给吴芳的任务完成了吗？", cards) == {"张友"}
    assert ga.named_subjects("吴芳哪天交材料？", cards) == {"吴芳"}
    assert ga.named_subjects("分配给吴芳的交材料任务完成了吗？", cards) == {"吴芳"}
    assert ga.named_subjects("寄送发票给吴芳，吴芳在哪工作？", cards) == {"吴芳"}


def test_only_an_explicit_station_is_used_when_home_and_work_are_different():
    duty = card("station", "梁立当前常驻重庆，负责物流", subject="梁立", predicate="statement")
    home = card("home", "梁立常住成都", subject="梁立", predicate="residence", value="成都")
    assert answer("梁立常驻哪座城市？", home, duty)[1]["memory_ids"] == ["station"]
    assert answer("梁立常住在哪座城市？", duty, home)[1]["memory_ids"] == ["home"]
    assert not answer("梁立常驻哪座城市？", home)[0]


def test_exact_attribute_does_not_prove_a_detail_about_it():
    office = card("office", "我在昆山上班", predicate="work_location", value="昆山")
    q = "我的办公地点的邮政编码是多少？"
    assert not ga.asks_attribute_value(q, ga.focus(q)) and not answer(q, office)[0]


@pytest.mark.parametrize("q", ["采集器的序列号是多少？", "采集器花费多少钱？"])
def test_a_high_rank_does_not_prove_an_unknown_field(q):
    a = card("device", "采集器今天已入库", subject="我", predicate="statement")
    text, refs, missing = answer(q, a)
    assert not text and missing == 1 and not refs["memory_ids"]


def test_followup_may_not_borrow_a_different_tasks_blocker():
    a = card("first", "申领车证", "task", assignee="self", task_status="todo")
    b = card("second", "申领工牌", "task", assignee="self", task_status="todo", blockers=["还缺照片"])
    text, refs, missing = answer("申领车证的任务进度如何？现在卡在哪里？", a, b)
    assert missing == 1 and "还缺照片" not in text and refs["memory_ids"] == ["first"]


def test_task_list_and_date_only_precision():
    t = card("appointment", "参观展馆", "task", task_status="todo", due_at="2026-07-06")
    text, refs, missing = answer("有哪些待办任务？具体做什么？几点？", tasks=[t.to_dict()])
    assert missing == 1 and "参观展馆" in text and refs["memory_ids"] == ["appointment"]


def test_task_list_can_recall_a_place_stored_separately_from_the_title():
    t = card("a", "修复油画", "task", task_status="todo", location="长江美术馆")
    text, refs, missing = answer("美术馆有哪些待办任务？具体做什么？", tasks=[t.to_dict()])
    assert "美术馆" in t.searchable_text()
    assert not missing and "长江美术馆" in text and "油画" in text and refs["memory_ids"] == ["a"]


def test_the_best_ce_score_on_an_unrelated_clause_does_not_prove_the_category():
    a = card("award", "我获得了羽毛球比赛奖牌", predicate="statement")
    b = card("home", "我住在九江", predicate="residence", value="九江")
    q = "我获得过哪种文学奖牌？我住在哪里？"
    hit = RankedMemoryHit(a, .1, 1, 1., 1, .9, rerank_score=.95,
                          clause_scores=(("我获得过哪种文学奖牌", .06), ("我住在哪里", .95)))
    text, refs, missing = ga.compose_answer(q, [hit, replace(hit, card=b)], [], [],
                                            history=False, subjects={"user"}, multiple=True)
    assert "九江" in text and "羽毛球" not in text and missing == 1 and refs["memory_ids"] == ["home"]


def test_current_residence_is_not_evidence_of_temporary_lodging_or_specific_floor():
    addr = card("addr", "我住在东山", predicate="residence", value="东山")
    for q in ("我住在哪家旅馆？", "我住在几楼？"):
        assert not answer(q, addr)[0]
    assert ga.named_subjects("我当前的居住地是哪里？", [addr]) == {"user"}


def test_preference_detail_is_rendered_only_if_literal():
    pref = card("taste", "我不喜欢焦糖，选原味", "preference", attitude="不喜欢", target="焦糖", details="选原味")
    assert "选原味" in ga.statement(pref)
    invented = replace(pref, payload=dict(pref.payload, details="选牛奶"))
    assert "选牛奶" not in ga.statement(invented)


def test_specific_field_must_exist_in_the_selected_version():
    home = card("addr", "我住青枫小区", predicate="residence", value="青枫小区")
    history = [dict(memory_id="addr", title=place, summary=place, payload=dict(predicate="residence", value=place),
                    source_note_id=year, event_time=year + "-01-01", change_reason="update", evidences=[dict(note_id=year)])
               for year, place in (("2022", "苏州"), ("2024", "青枫小区"))]
    assert "青枫小区" in answer("我住在哪个小区？", home)[0]
    assert not answer("我以前住在哪个小区？", home, versions=history)[0]
    assert not answer("我住在几号楼？", home)[0]
    assert not answer("我的居住地的门牌号是多少？", home)[0]
    assert not answer("我住在哪条街道？", home)[0]


def test_compound_clause_scores_include_the_main_clause_and_coordinated_questions():
    q = "阿星现居哪里，跑步与骑行各有什么要求？"
    assert {"阿星现居哪里", "跑步与骑行各有什么要求"}.issubset(ga.recall_queries(q))
    assert ga.focus("阿星现居哪里") == "residence"
    assert ga.focus("阿星在哪所机构工作") == "workplace"
    assert not ga.asks_attribute_value("阿星在哪所机构的几层工作？", "workplace")


def test_coordinated_task_outcomes_and_unrelated_events():
    a = card("a", "采购工牌", "task", assignee="严可", task_status="done")
    b = card("b", "更新门禁", "task", assignee="严可", task_status="done", close_reason="cancelled")
    q = "严可的门禁更新与工牌采购各自是什么结果？"
    text, refs, missing = answer(q, a, b)
    assert missing == 0 and "已完成" in text and "已取消" in text and set(refs["memory_ids"]) == {"a", "b"}
    assert "已取消" not in answer("严可的更新门禁任务依然有效吗？", b)[0]
    assert not answer("贺程现在在杭州负责哪项工作？", card("job", "严可负责巡检", subject="严可", role="巡检"))[0]


def test_health_restriction_needs_an_explicit_category_even_at_high_ce_score():
    c = card("food", "我对花生这种坚果过敏", predicate="statement")
    assert "花生" in answer("我对哪种食物过敏？", c)[0]
    assert "花生" in answer("我对哪类坚果过敏？", c)[0]
    assert not answer("我对哪种海鲜过敏？", c)[0]


def test_plan_with_explicit_negative_must_answer_the_same_action():
    c = card("one", "我打算周末去滑雪，目前还没订票", predicate="intention")
    assert "还没订票" in answer("去滑雪订票了吗？", c)[0]
    assert not answer("我去过滑雪了吗？", c)[0]
    assert not answer("我去过滑雪了吗？", replace(c, summary="我打算周末去滑雪"))[0]
    assert answer("去滑雪订票了吗？这件事有什么安排？", c)[2] == 0


@pytest.mark.parametrize("text", [
    "我定居的地方在哪里？", "我安家落脚的位置是哪座城市？", "小严居住的城市是哪一个？",
    "小娟长居何处？", "我现居地在哪儿？", "我目前定居在哪个城市？",
])
def test_location_question_accepts_a_place_but_no_other_field(text):
    assert ga.asks_attribute_value(text, ga.focus(text))


def test_residence_is_not_household_registration_or_a_detail_about_the_city():
    home = card("x", "我住在厦门", predicate="residence", value="厦门")
    for q in ["我的户籍登记地址在哪个城市？", "我常住的地方和户口在哪？", "我的籍贯是哪里？"]:
        assert not ga.asks_attribute_value(q, ga.focus(q))
        assert not answer(q, home)[0]
    assert not ga.asks_attribute_value("我定居的城市的机场在哪里？", "residence")
    assert not ga.asks_attribute_value("我安家后住在几层？", "residence")


def test_organization_noun_ends_before_the_next_role_predicate():
    from memory.pg_hybrid_retrieval import _extract_focus_attribute

    assert _extract_focus_attribute("马岑在哪家基金会负责什么？") == "基金会"
    assert _extract_focus_attribute("他在哪家事务所担任合伙人？") == "事务所"


def test_related_object_must_supply_each_requested_detail():
    location = card("loc", "投影仪放在墙角，采购价1200元，保修卡号P123")
    q = "投影仪的额定功率和发票号是多少？"
    for c in (location, card("partial", "投影仪功率250W，发票号没有填写，保修卡号P123")):
        assert not answer(q, c)[0]
    c = card("complete", "投影仪功率250W，发票号为XY-21，单价1200元")
    assert "XY-21" in answer(q, c)[0]
    assert "1200元" in answer("投影仪单价？", c)[0]
    assert not answer("投影仪电压？", c)[0]
    assert not answer("投影仪单价？", card("weight", "投影仪重1.2kg"))[0]


def test_activity_scope_is_distinct_from_subject_and_conjunctions_reset_ownership():
    like = card("p", "缝制衣服时我偏爱直针", "preference", conditions=["缝制衣服时"], target="直针")
    assert not ga.named_subjects("制作衣服平时用哪种针？", [like])
    assert ga.named_subjects("小唐平时用哪种针？", [like]) == {"小唐"}
    a = card("a", "赵林住南京", subject="赵林", predicate="residence", value="南京")
    b = card("b", "赵林希住连云港", subject="赵林希", predicate="residence", value="连云港")
    t = card("c", "电子琴待寄出", "task", assignee="self", due_at="2027-02-03")
    text, refs, missing = answer("赵林和赵林希分别住哪里，并且我自己寄出电子琴的任务何时截止？", a, b, t)
    assert missing == 0 and set(refs["memory_ids"]) == {"a", "b", "c"} and "2027-02-03" in text


def test_no_split_recall_score_is_shared_by_independent_tasks():
    a = card("a", "核对机房巡检清单", "task", assignee="小唐", task_status="done")
    b = card("b", "购置社区篮球场的照明设备", "task", assignee="小唐", task_status="done", close_reason="cancelled")
    q = "小唐负责的机房巡检清单核对和社区篮球场的照明设备购置目前分别是什么结果？"
    text, refs, missing = answer(q, a, b)
    assert missing == 0 and "已取消" in text and "已完成" in text and set(refs["memory_ids"]) == {"a", "b"}
    assert answer(q, a)[2] == 1


def test_first_person_with_an_adverb_does_not_become_a_different_person():
    home = card("home", "我住在台州", predicate="residence", value="台州")
    travel = card("travel", "我出差常住河畔酒店", predicate="statement")
    assert ga.named_subjects("我出差常住哪家酒店？", [home, travel]) == {"user"}
    assert ga.named_subjects("我先前住在哪里？", [home]) == {"user"}
    assert ga.named_subjects("我朋友许清现在住在哪里？", [card("c", "朋友许清住江阴", subject="朋友许清")]) == {"朋友许清"}
