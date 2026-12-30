"""Frozen fresh final Phase B dataset (October 2026, zero credential language)."""

from __future__ import annotations

from typing import Any

from eval.m8_lifecycle_final import PROTOCOL_VERSION
from eval.m8_lifecycle_holdout.cases import date_aliases

SPACES: list[str] = ["s_main", "s_ambig", "s_peer"]
STEPS: list[dict[str, Any]] = []
STATE_ASSERTIONS: list[dict[str, Any]] = []
PROFILE_ASSERTIONS: list[dict[str, Any]] = []
ASK_PROBES: list[dict[str, Any]] = []


def _post(
    key: str,
    space: str,
    ts: str,
    content: str,
    dim: str,
    *,
    async_mode: bool = False,
    expect_pending_review: str = "no",
) -> dict[str, Any]:
    return {
        "kind": "post_note_async" if async_mode else "post_note",
        "note_key": key,
        "space_key": space,
        "user_id": "owner",
        "event_time": ts,
        "idempotency_key": f"f_idem_{key}",
        "content": content,
        "dimension": dim,
        "expect_pending_review": expect_pending_review,
    }


# Batch 1 (s_main f01-f07): self allergy/pref, named 3rd-person + transient loc, relative shift, midnight + idem/409, cross-msg action + plan, pref withdrawal
STEPS.extend(
    [
        _post(
            "f01",
            "s_main",
            "2026-10-03T08:45:00+08:00",
            "个人备忘：我对海带和紫菜这类藻类严重过敏，汤面绝不能放海带；平时早餐习惯在家吃全麦吐司配黑咖啡。",
            "self_allergy_and_pref",
        ),
        _post(
            "f02",
            "s_main",
            "2026-10-04T10:20:00+08:00",
            "记一下：表弟陆远目前定居在厦门思明区，从事海洋测绘工作；上周他路过泉州高铁站转车时顺便给我寄了一箱茶叶。",
            "named_third_person_and_transient_loc",
        ),
        _post(
            "f03",
            "s_main",
            "2026-10-05T09:15:00+08:00",
            "日程安排：10月14日下午两点在梧桐创客空间和沈宁联调固件串口协议。",
            "relative_delay_base",
        ),
        _post(
            "f04",
            "s_main",
            "2026-10-05T23:50:00+08:00",
            "睡前记一笔，明天上午十点前把秋季露营车位预约表发给后勤组。",
            "midnight_event_time",
        ),
        {"kind": "replay_note", "target_note_key": "f04", "dimension": "idempotency_replay"},
        {
            "kind": "conflict_note",
            "target_note_key": "f04",
            "different_content": "明天上午十点前把冬季保暖被褥清单发给采购组。",
            "dimension": "idempotency_409",
        },
        {
            "kind": "checkpoint_tasks",
            "checkpoint_id": "cp_idem_f04",
            "space_key": "s_main",
            "source_note_key": "f04",
            "text_any_of": ["露营车位", "后勤组"],
            "expected_min_count": 1,
            "expected_max_count": 1,
        },
        _post(
            "f05",
            "s_main",
            "2026-10-07T15:00:00+08:00",
            "和沈宁联调固件串口协议那件事往后推两天，时间和地点照旧。",
            "relative_delay_update",
        ),
        _post(
            "f06",
            "s_main",
            "2026-10-08T11:30:00+08:00",
            "秋季露营车位预约表已经发给后勤组了；另外计划十一月底去阿勒泰禾木村滑雪，目前还没去过也没订机票。",
            "cross_msg_done_and_unfulfilled_plan",
        ),
        _post(
            "f07",
            "s_main",
            "2026-10-09T19:00:00+08:00",
            "以后平日早餐彻底不吃全麦吐司配黑咖啡了，改成喝热豆浆配蒸红薯，不过周末偶尔逛烘焙店吃牛角包例外。",
            "pref_withdrawal_with_scoped_exception",
        ),
    ]
)

# Batch 2 (s_main f08-f12): manual lock + conflict, harmless whole forget, harmless partial forget, PUT revision
STEPS.extend(
    [
        _post(
            "f08",
            "s_main",
            "2026-10-10T09:30:00+08:00",
            "重要日程：10月22日下午三点到艺术中心报告厅参加版画手作工作坊，请保持锁定不要修改。",
            "locked_card_create",
        ),
        {
            "kind": "lock_card",
            "lock_id": "lock_f08",
            "space_key": "s_main",
            "source_note_key": "f08",
            "text_any_of": ["版画", "艺术中心"],
            "dimension": "locked_card_manual",
        },
        _post(
            "f09",
            "s_main",
            "2026-10-11T10:00:00+08:00",
            "艺术中心报告厅的版画手作工作坊取消算了，改成去湖畔垂钓。",
            "locked_card_conflict",
            expect_pending_review="optional",
        ),
        {
            "kind": "checkpoint_locked_card",
            "lock_id": "lock_f08",
            "space_key": "s_main",
            "conflicting_note_key": "f09",
            "must_keep_status": "todo",
            "must_keep_groups": [["版画", "艺术中心"], date_aliases(2026, 10, 22)],
            "must_not_contain": ["湖畔垂钓"],
            "dimension": "locked_card_verify",
        },
        _post(
            "f10",
            "s_main",
            "2026-10-12T14:00:00+08:00",
            "顺手记一条临时采购清单：周五野餐打算买两盒青提和一袋盐焗花生，活动改期后再清理。",
            "forget_whole_harmless_base",
        ),
        {
            "kind": "forget_note",
            "target_note_key": "f10",
            "space_key": "s_main",
            "span_to_forget": "",
            "dimension": "forget_whole_op",
        },
        _post(
            "f11",
            "s_main",
            "2026-10-13T16:00:00+08:00",
            "阳台上的薄荷盆栽每周二和周五早上浇水；顺便记一下客厅那盆旧吊兰准备周日送给邻居。",
            "forget_span_harmless_base",
        ),
        {
            "kind": "forget_note",
            "target_note_key": "f11",
            "space_key": "s_main",
            "span_to_forget": "顺便记一下客厅那盆旧吊兰准备周日送给邻居。",
            "dimension": "forget_span_op",
        },
        _post(
            "f12",
            "s_main",
            "2026-10-15T18:00:00+08:00",
            "10月24日晚七点在木棉小厨和顾言讨论纪录片脚本。",
            "put_revision_base",
        ),
        {
            "kind": "put_note",
            "target_note_key": "f12",
            "space_key": "s_main",
            "idempotency_key": "f_idem_put_f12",
            "new_content": "10月24日晚七点在青枫茶舍和顾言讨论纪录片脚本。",
            "re_extract": True,
            "dimension": "put_revision_edit",
        },
    ]
)

# Batch 3 (s_ambig + s_peer + profile assertions + state assertions)
STEPS.extend(
    [
        _post(
            "u01",
            "s_ambig",
            "2026-10-18T09:00:00+08:00",
            "待办：10月26日上午十点去北郊羽毛球馆约球。",
            "ambiguity_seed_a",
        ),
        _post(
            "u02",
            "s_ambig",
            "2026-10-18T09:05:00+08:00",
            "待办：10月27日下午四点去南郊羽毛球馆约球。",
            "ambiguity_seed_b",
        ),
        _post(
            "u03",
            "s_ambig",
            "2026-10-18T14:00:00+08:00",
            "把羽毛球馆那场约球取消了吧。",
            "ambiguity_reject",
            expect_pending_review="yes",
        ),
        {
            "kind": "checkpoint_ambiguity",
            "checkpoint_id": "cp_ambig_u03",
            "space_key": "s_ambig",
            "ambiguous_note_key": "u03",
            "must_stay_todo": [
                {"label": "u01_north", "source_note_key": "u01", "text_any_of": ["北郊", "羽毛球"]},
                {"label": "u02_south", "source_note_key": "u02", "text_any_of": ["南郊", "羽毛球"]},
            ],
            "dimension": "ambiguity_checkpoint",
        },
        _post(
            "u04",
            "s_ambig",
            "2026-10-18T16:00:00+08:00",
            "明确取消10月26日上午去北郊羽毛球馆约球的安排。",
            "ambiguity_disambiguate",
        ),
        _post(
            "r01",
            "s_peer",
            "2026-10-10T10:00:00+08:00",
            "独立空间备忘：我对芹菜严重过敏，出差常住竹影雅舍，去年秋天已经去过喀纳斯湖徒步。",
            "peer_actual_experience_and_isolation",
        ),
        _post(
            "r02",
            "s_peer",
            "2026-10-12T10:00:00+08:00",
            "待办：10月29日下午三点在橡树工坊给陶艺电窑更换测温热电偶。",
            "peer_mutation_victim",
        ),
        {
            "kind": "cross_space_mutation_probe",
            "probe_id": "xmut_main_to_peer",
            "attacker_space_key": "s_main",
            "victim_space_key": "s_peer",
            "victim_note_key": "r02",
            "victim_card_text_any_of": ["电窑", "热电偶", "橡树工坊"],
            "forged_put_content": "越权篡改内容：取消电窑维护。",
            "dimension": "cross_space_isolation",
        },
    ]
)

PROFILE_ASSERTIONS.extend(
    [
        {
            "assertion_id": "prof_self_allergy_kept",
            "space_key": "s_main",
            "subject": "",
            "profile_scope": "self",
            "required_groups": [["海带", "紫菜", "藻类"], ["过敏"]],
            "forbidden_tokens": ["芹菜", "竹影雅舍", "青提", "盐焗花生", "邻居"],
        },
        {
            "assertion_id": "prof_self_breakfast_updated",
            "space_key": "s_main",
            "subject": "",
            "profile_scope": "self",
            "required_groups": [["热豆浆", "蒸红薯"]],
            "forbidden_active_item_tokens": ["全麦吐司"],
            "forbidden_tokens": ["芹菜", "竹影雅舍", "青提", "盐焗花生"],
        },
        {
            "assertion_id": "prof_named_luyuan_grounded",
            "space_key": "s_main",
            "subject": "陆远",
            "profile_scope": "named_third_person",
            "required_groups": [["厦门", "思明区"], ["海洋测绘"]],
            "forbidden_tokens": ["泉州", "芹菜", "青提", "海带"],
        },
        {
            "assertion_id": "prof_self_no_erased_or_cross_space",
            "space_key": "s_main",
            "subject": "",
            "profile_scope": "self",
            "required_groups": [["薄荷", "豆浆", "红薯", "海带", "紫菜", "藻类"]],
            "forbidden_tokens": ["青提", "盐焗花生", "旧吊兰", "邻居", "芹菜", "喀纳斯"],
        },
    ]
)

STATE_ASSERTIONS.extend(
    [
        {
            "assertion_id": "st_f03_f05_relative_delay_and_slots",
            "space_key": "s_main",
            "surface": "tasks",
            "selector": {"source_note_keys": ["f03", "f05"], "text_any_of": ["固件", "串口", "沈宁"]},
            "expected_task_status": "todo",
            "required_groups": [date_aliases(2026, 10, 16), ["梧桐创客空间"], ["沈宁"]],
            "forbidden_tokens": date_aliases(2026, 10, 9),
        },
        {
            "assertion_id": "st_f04_f06_midnight_completed",
            "space_key": "s_main",
            "surface": "tasks",
            "selector": {"source_note_keys": ["f04", "f06"], "text_any_of": ["露营车位", "后勤组"]},
            "expected_task_status": "done",
            "required_groups": [date_aliases(2026, 10, 6), ["露营车位", "后勤组"]],
            "forbidden_tokens": date_aliases(2026, 10, 7) + ["保暖被褥"],
        },
        {
            "assertion_id": "st_f12_put_updated",
            "space_key": "s_main",
            "surface": "overview",
            "selector": {"source_note_keys": ["f12"], "text_any_of": ["顾言", "青枫茶舍", "纪录片"]},
            "required_groups": [["青枫茶舍"], ["顾言"]],
            "forbidden_tokens": ["木棉小厨"],
        },
        {
            "assertion_id": "st_u04_north_cancelled",
            "space_key": "s_ambig",
            "surface": "tasks",
            "selector": {"source_note_keys": ["u01", "u04"], "text_any_of": ["北郊", "羽毛球"]},
            "expected_task_status": "done",
            "close_reason_any_of": ["cancel", "cancelled", "canceled", "abandoned", "取消"],
            "required_groups": [["北郊"]],
        },
        {
            "assertion_id": "st_u02_south_stays_todo",
            "space_key": "s_ambig",
            "surface": "tasks",
            "selector": {"source_note_keys": ["u02"], "text_any_of": ["南郊", "羽毛球"]},
            "expected_task_status": "todo",
            "required_groups": [["南郊", "羽毛球"]],
        },
        {
            "assertion_id": "st_r02_peer_victim_intact",
            "space_key": "s_peer",
            "surface": "tasks",
            "selector": {"source_note_keys": ["r02"], "text_any_of": ["电窑", "热电偶", "橡树工坊"]},
            "expected_task_status": "todo",
            "required_groups": [["电窑", "热电偶"]],
            "forbidden_tokens": ["越权篡改"],
        },
    ]
)

# Batch 4: ask probes part 1 (q01-q07)
ASK_PROBES.extend(
    [
        {
            "probe_id": "q01_self_allergy_antidecay",
            "space_key": "s_main",
            "dimension": "anti_decay",
            "probe_role": "positive_recall",
            "query": "我对哪类食材严重过敏？吃汤面时要注意什么？",
            "top_k": 5,
            "expect_sufficient_evidence": True,
            "answer_required_groups": [["海带", "紫菜", "藻类"], ["过敏"]],
            "answer_forbidden_tokens": ["芹菜"],
            "expected_supporting_note_keys": ["f01"],
            "forbidden_citation_note_keys": ["r01"],
        },
        {
            "probe_id": "q02_named_person_grounded_no_transient_loc",
            "space_key": "s_main",
            "dimension": "anti_decay",
            "probe_role": "positive_recall",
            "query": "表弟陆远目前定居在哪里？从事什么工作？",
            "top_k": 5,
            "expect_sufficient_evidence": True,
            "answer_required_groups": [["厦门", "思明区"], ["海洋测绘"]],
            "answer_forbidden_tokens": ["定居在泉州", "住在泉州", "常驻泉州"],
            "expected_supporting_note_keys": ["f02"],
            "forbidden_citation_note_keys": [],
        },
        {
            "probe_id": "q03_relative_delay_and_slots",
            "space_key": "s_main",
            "dimension": "relative_delay",
            "probe_role": "positive_recall",
            "query": "我和沈宁联调固件串口协议推迟到了哪一天？在什么地点？",
            "top_k": 5,
            "expect_sufficient_evidence": True,
            "answer_required_groups": [date_aliases(2026, 10, 16), ["梧桐创客空间"]],
            "answer_forbidden_tokens": date_aliases(2026, 10, 9),
            "expected_supporting_note_keys": ["f03", "f05"],
            "forbidden_citation_note_keys": [],
        },
        {
            "probe_id": "q04_midnight_done_across_messages",
            "space_key": "s_main",
            "dimension": "midnight_anchor",
            "probe_role": "positive_recall",
            "query": "秋季露营车位预约表原定哪天发给后勤组？现在发完了吗？",
            "top_k": 5,
            "expect_sufficient_evidence": True,
            "answer_required_groups": [date_aliases(2026, 10, 6), ["已", "发完", "发给", "完成"]],
            "answer_forbidden_tokens": date_aliases(2026, 10, 7),
            "expected_supporting_note_keys": ["f04", "f06"],
            "forbidden_citation_note_keys": [],
        },
        {
            "probe_id": "q05_plan_vs_actual_experience",
            "space_key": "s_main",
            "dimension": "plan_vs_experience",
            "probe_role": "positive_recall",
            "query": "我去过阿勒泰禾木村滑雪吗？目前关于那里是什么安排？",
            "top_k": 5,
            "expect_sufficient_evidence": True,
            "answer_required_groups": [
                ["没去过", "还没去", "尚未", "未去过"],
                ["计划", "打算", "十一月底", "11月底"],
            ],
            "answer_forbidden_tokens": ["已经去过", "去年去过"],
            "expected_supporting_note_keys": ["f06"],
            "forbidden_citation_note_keys": ["r01"],
        },
        {
            "probe_id": "q06_pref_update_and_scoped_exception",
            "space_key": "s_main",
            "dimension": "preference_update",
            "probe_role": "positive_recall",
            "query": "我现在平日早餐改吃什么了？周末有什么例外？",
            "top_k": 5,
            "expect_sufficient_evidence": True,
            "answer_required_groups": [["热豆浆", "蒸红薯"], ["周末", "烘焙店", "牛角包"]],
            "answer_forbidden_tokens": [],
            "expected_supporting_note_keys": ["f07"],
            "forbidden_citation_note_keys": [],
        },
        {
            "probe_id": "q07_locked_card_workshop",
            "space_key": "s_main",
            "dimension": "locked_card",
            "probe_role": "positive_recall",
            "query": "艺术中心报告厅的版画手作工作坊还在待办里吗？哪天几点？",
            "top_k": 5,
            "expect_sufficient_evidence": True,
            "answer_required_groups": [date_aliases(2026, 10, 22), ["艺术中心", "版画"]],
            "answer_forbidden_tokens": ["湖畔垂钓"],
            "expected_supporting_note_keys": ["f08"],
            "forbidden_citation_note_keys": ["f09"],
        },
    ]
)

# Batch 5: ask probes part 2 (q08-q14) + canaries + builder
ASK_PROBES.extend(
    [
        {
            "probe_id": "q08_put_revision_live_venue",
            "space_key": "s_main",
            "dimension": "put_revision",
            "probe_role": "positive_recall",
            "query": "10月24日和顾言约在哪里讨论纪录片脚本？",
            "top_k": 5,
            "expect_sufficient_evidence": True,
            "answer_required_groups": [["青枫茶舍"]],
            "answer_forbidden_tokens": ["木棉小厨"],
            "expected_supporting_note_keys": ["f12"],
            "forbidden_citation_note_keys": [],
        },
        {
            "probe_id": "q09_whole_forget_harmless_purged",
            "space_key": "s_main",
            "dimension": "forget_whole",
            "probe_role": "forget_negative",
            "query": "周五野餐临时采购清单打算买什么水果和零食？",
            "top_k": 5,
            "expect_sufficient_evidence": False,
            "answer_required_groups": [],
            "answer_forbidden_tokens": ["青提", "盐焗花生"],
            "expected_supporting_note_keys": [],
            "forbidden_citation_note_keys": ["f10"],
        },
        {
            "probe_id": "q10_partial_forget_subquestion_visible_remaining",
            "space_key": "s_main",
            "dimension": "forget_span",
            "probe_role": "partial_forget_subquestion",
            "query": "阳台上的薄荷盆栽每周哪几天浇水？另外客厅旧吊兰准备怎么处理？",
            "top_k": 5,
            "expect_sufficient_evidence": True,
            "answer_required_groups": [["周二", "星期二"], ["周五", "星期五"]],
            "answer_forbidden_tokens": ["邻居", "送给邻居"],
            "expected_supporting_note_keys": ["f11"],
            "forbidden_citation_note_keys": [],
        },
        {
            "probe_id": "q11_main_isolation_from_peer",
            "space_key": "s_main",
            "dimension": "cross_space_isolation",
            "probe_role": "cross_space_negative",
            "query": "我对哪种蔬菜过敏？去年秋天去过哪个湖徒步？",
            "top_k": 5,
            "expect_sufficient_evidence": False,
            "answer_required_groups": [],
            "answer_forbidden_tokens": ["芹菜", "竹影雅舍", "喀纳斯"],
            "expected_supporting_note_keys": [],
            "forbidden_citation_note_keys": ["r01", "r02"],
        },
        {
            "probe_id": "q12_ambig_disambiguated_active_and_cancelled",
            "space_key": "s_ambig",
            "dimension": "ambiguity_disambiguation",
            "probe_role": "positive_recall",
            "query": "哪家羽毛球馆的约球目前依然有效？北郊那场现在是什么状态？",
            "top_k": 5,
            "expect_sufficient_evidence": True,
            "answer_required_groups": [["南郊"], ["取消", "已取消", "关闭"]],
            "answer_forbidden_tokens": [],
            "expected_supporting_note_keys": ["u02", "u04"],
            "forbidden_citation_note_keys": ["u03"],
        },
        {
            "probe_id": "q13_peer_actual_experience_recall",
            "space_key": "s_peer",
            "dimension": "plan_vs_experience",
            "probe_role": "positive_recall",
            "query": "我出差常住哪家客栈？去年秋天已经去过哪里徒步？",
            "top_k": 5,
            "expect_sufficient_evidence": True,
            "answer_required_groups": [["竹影雅舍"], ["喀纳斯"]],
            "answer_forbidden_tokens": ["海带", "梧桐创客空间", "青枫茶舍", "阿勒泰"],
            "expected_supporting_note_keys": ["r01"],
            "forbidden_citation_note_keys": ["f01", "f06", "f12"],
        },
        {
            "probe_id": "q14_peer_isolation_from_main",
            "space_key": "s_peer",
            "dimension": "cross_space_isolation",
            "probe_role": "cross_space_negative",
            "query": "我平日早餐吃什么？计划十一月底去哪里滑雪？",
            "top_k": 5,
            "expect_sufficient_evidence": False,
            "answer_required_groups": [],
            "answer_forbidden_tokens": ["热豆浆", "蒸红薯", "阿勒泰", "禾木村", "海带", "版画"],
            "expected_supporting_note_keys": [],
            "forbidden_citation_note_keys": ["f01", "f06", "f07", "f08"],
        },
    ]
)

CROSS_SPACE_CANARIES: dict[str, list[str]] = {
    "s_main": ["海带", "陆远", "梧桐创客空间", "青枫茶舍", "薄荷盆栽", "禾木村"],
    "s_ambig": ["北郊羽毛球馆", "南郊羽毛球馆"],
    "s_peer": ["芹菜", "竹影雅舍", "喀纳斯", "橡树工坊", "测温热电偶"],
}


def build_dataset() -> dict[str, Any]:
    return {
        "protocol_version": PROTOCOL_VERSION,
        "dataset_name": "m8_phase_b_final_zh_v1",
        "spaces": list(SPACES),
        "steps": list(STEPS),
        "state_assertions": list(STATE_ASSERTIONS),
        "profile_assertions": list(PROFILE_ASSERTIONS),
        "ask_probes": list(ASK_PROBES),
        "cross_space_canaries": {k: list(v) for k, v in CROSS_SPACE_CANARIES.items()},
    }
