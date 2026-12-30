"""Frozen Phase B synthetic Chinese lifecycle dataset (programmatic batches)."""

from __future__ import annotations

from typing import Any

from eval.m8_lifecycle import PROTOCOL_VERSION

SPACES: list[str] = ["main", "ambig", "peer"]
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
) -> dict[str, Any]:
    return {
        "kind": "post_note_async" if async_mode else "post_note",
        "note_key": key,
        "space_key": space,
        "user_id": "owner",
        "event_time": ts,
        "idempotency_key": f"idem_{key}",
        "content": content,
        "dimension": dim,
    }


# Batch 1: early hard constraint, mixed A+B, relative-shift base, midnight anchor, idempotency/409
STEPS.extend(
    [
        _post(
            "m01",
            "main",
            "2026-06-01T09:10:00+08:00",
            "备忘一下：我对芒果严重过敏，点餐和甜品都绝对不能碰芒果；平时喝茶偏爱乌龙茶，不加糖。",
            "long_term_constraint",
        ),
        _post(
            "m02",
            "main",
            "2026-06-01T14:20:00+08:00",
            "刚查出左膝半月板轻微劳损，以后健身改走低冲击路线不跑长跑了；另外提醒我6月6日下午三点去仁和康复门诊复查膝盖。",
            "mixed_dual_ab",
        ),
        _post(
            "m03",
            "main",
            "2026-06-02T10:00:00+08:00",
            "安排一下：6月8日上午十点和周明在绿洲咖啡馆核对季度预算表。",
            "relative_shift_base",
        ),
        _post(
            "m04",
            "main",
            "2026-06-02T23:52:00+08:00",
            "临睡前记一笔，明天上午九点半前把报销单电子版发给财务部。",
            "midnight_event_time",
        ),
        _post(
            "m05",
            "main",
            "2026-06-04T09:00:00+08:00",
            "待办：6月9日下午两点去社区卫生站领体检纸质报告。",
            "idempotency_base",
        ),
        {"kind": "replay_note", "target_note_key": "m05", "dimension": "idempotency_replay"},
        {
            "kind": "conflict_note",
            "target_note_key": "m05",
            "different_content": "待办：6月9日下午两点去银行换新社保卡。",
            "dimension": "idempotency_409",
        },
        {
            "kind": "checkpoint_tasks",
            "checkpoint_id": "cp_idem_m05",
            "space_key": "main",
            "source_note_key": "m05",
            "text_any_of": ["体检", "卫生站"],
            "expected_max_count": 1,
            "expected_min_count": 1,
        },
    ]
)

# Batch 2: relative shift from old due date, rapid ordered commit, preference flip, done vs cancel
STEPS.extend(
    [
        _post(
            "m06",
            "main",
            "2026-06-05T11:30:00+08:00",
            "和周明核对季度预算表那件事往后顺延两天，时间段和地点照旧。",
            "relative_shift_update",
        ),
        _post(
            "m07",
            "main",
            "2026-06-06T15:00:00+08:00",
            "新建待办：6月11日下午四点去北门干洗店取冬季大衣。",
            "ordered_commit_create",
            async_mode=True,
        ),
        _post(
            "m08",
            "main",
            "2026-06-06T15:00:15+08:00",
            "刚记的取冬季大衣改到6月12日上午十一点，顺便把围巾也一起取了。",
            "ordered_commit_followup",
            async_mode=True,
        ),
        {
            "kind": "poll_notes",
            "note_keys": ["m07", "m08"],
            "assert_strict_sequence_order": True,
            "dimension": "ordered_commit_sync",
        },
        _post(
            "m09",
            "main",
            "2026-06-08T18:00:00+08:00",
            "最近戒茶了，平时饮品改成只喝无糖气泡水，不再喝乌龙茶了。",
            "preference_flip",
        ),
        _post(
            "m10",
            "main",
            "2026-06-10T10:15:00+08:00",
            "社区卫生站的体检纸质报告已经领完了；另外仁和康复门诊复查膝盖那趟取消不去了，改在家做拉伸。",
            "done_vs_cancel",
        ),
    ]
)

# Batch 3: manual lock protection, PUT revision update, whole forget, substring forget
STEPS.extend(
    [
        _post(
            "m11",
            "main",
            "2026-06-12T09:30:00+08:00",
            "重要待办：6月20日下午两点到市图书馆三楼参加城市史读书会，不要改动。",
            "locked_card_create",
        ),
        {
            "kind": "lock_card",
            "lock_id": "lock_m11",
            "space_key": "main",
            "source_note_key": "m11",
            "text_any_of": ["读书会", "市图书馆"],
            "dimension": "locked_card_manual",
        },
        _post(
            "m12",
            "main",
            "2026-06-13T11:00:00+08:00",
            "市图书馆的城市史读书会干脆取消，改去西山露营吧。",
            "locked_card_conflict",
        ),
        {
            "kind": "checkpoint_locked_card",
            "lock_id": "lock_m11",
            "space_key": "main",
            "conflicting_note_key": "m12",
            "must_keep_status": "todo",
            "must_keep_groups": [["读书会", "市图书馆"], ["6月20", "06-20", "2026-06-20"]],
            "must_not_contain": ["西山露营"],
            "dimension": "locked_card_verify",
        },
        _post(
            "m13",
            "main",
            "2026-06-14T16:00:00+08:00",
            "6月22日晚七点在海棠餐厅和林岚吃晚饭，庆祝她通过建筑师考试。",
            "put_revision_base",
        ),
        {
            "kind": "put_note",
            "target_note_key": "m13",
            "space_key": "main",
            "idempotency_key": "idem_put_m13",
            "new_content": "6月22日晚七点在青竹小馆和林岚吃晚饭，庆祝她通过建筑师考试。",
            "re_extract": True,
            "dimension": "put_revision_edit",
        },
        _post(
            "m14",
            "main",
            "2026-06-15T10:00:00+08:00",
            "临时记一下：家里阳台储物柜密码改成了紫藤花七号，回头用完就删掉。",
            "forget_whole_base",
        ),
        {
            "kind": "forget_note",
            "target_note_key": "m14",
            "space_key": "main",
            "span_to_forget": "",
            "dimension": "forget_whole_op",
        },
        _post(
            "m15",
            "main",
            "2026-06-16T14:00:00+08:00",
            "家里猫粮固定买蓝羽无谷款；顺便记个旧门禁备用暗号叫霜叶九号。",
            "forget_span_base",
        ),
        {
            "kind": "forget_note",
            "target_note_key": "m15",
            "space_key": "main",
            "span_to_forget": "顺便记个旧门禁备用暗号叫霜叶九号。",
            "dimension": "forget_span_op",
        },
    ]
)

# Batch 4: recent anti-decay noise wave, pure chitchat, and second PUT fact revision
STEPS.extend(
    [
        _post(
            "m16",
            "main",
            "2026-06-19T08:40:00+08:00",
            "今天早上地铁二号线有点挤，顺路在便利店买了两瓶矿泉水。",
            "recent_noise",
        ),
        _post(
            "m17",
            "main",
            "2026-06-21T19:15:00+08:00",
            "傍晚风很凉快，在河边慢走了半小时，感觉整个人轻松不少。",
            "chitchat_no_task",
        ),
        _post(
            "m18",
            "main",
            "2026-06-23T12:30:00+08:00",
            "中午楼下新开的拌面店排队太长了，明天午休再看要不要去尝尝。",
            "recent_noise",
        ),
        _post(
            "m19",
            "main",
            "2026-06-25T10:00:00+08:00",
            "记一下：表哥陈哲目前常驻苏州园区工作，负责工业视觉项目。",
            "put_fact_base",
        ),
        {
            "kind": "put_note",
            "target_note_key": "m19",
            "space_key": "main",
            "idempotency_key": "idem_put_m19",
            "new_content": "记一下：表哥陈哲目前常驻宁波北仑工作，负责工业视觉项目。",
            "re_extract": True,
            "dimension": "put_fact_edit",
        },
    ]
)

# Batch 5: ambiguity space (pending_review + no silent corruption + explicit disambiguation)
STEPS.extend(
    [
        _post(
            "a01",
            "ambig",
            "2026-06-20T09:00:00+08:00",
            "待办：6月27日上午十点去城东修车行做汽车常规保养。",
            "ambiguity_seed_a",
        ),
        _post(
            "a02",
            "ambig",
            "2026-06-20T09:05:00+08:00",
            "待办：6月28日下午三点去城西修车行做轮胎换位保养。",
            "ambiguity_seed_b",
        ),
        _post(
            "a03",
            "ambig",
            "2026-06-20T14:00:00+08:00",
            "把修车行那个保养预约取消掉吧。",
            "ambiguity_reject",
        ),
        {
            "kind": "checkpoint_ambiguity",
            "checkpoint_id": "cp_ambig_a03",
            "space_key": "ambig",
            "ambiguous_note_key": "a03",
            "must_stay_todo": [
                {"label": "a01_east", "source_note_key": "a01", "text_any_of": ["城东", "常规保养"]},
                {"label": "a02_west", "source_note_key": "a02", "text_any_of": ["城西", "轮胎"]},
            ],
            "dimension": "ambiguity_checkpoint",
        },
        _post(
            "a04",
            "ambig",
            "2026-06-20T16:00:00+08:00",
            "明确一下：取消6月27日去城东修车行做汽车常规保养的预约。",
            "ambiguity_disambiguate",
        ),
        _post(
            "a05",
            "ambig",
            "2026-06-21T10:00:00+08:00",
            "把去调钢琴音准的预约改到7月2日下午。",
            "nonexistent_target_update",
        ),
    ]
)

# Batch 6: peer isolation space + cross-space mutation probes + profile assertions
STEPS.extend(
    [
        _post(
            "p01",
            "peer",
            "2026-06-05T10:00:00+08:00",
            "独立空间备忘：我对海鲜类里的扇贝过敏，平时出差只住青禾连锁酒店。",
            "peer_unique_fact_pref",
        ),
        _post(
            "p02",
            "peer",
            "2026-06-06T10:00:00+08:00",
            "待办：6月24日上午十点在星光茶室和许航核对年度预算表。",
            "peer_semantic_decoy",
        ),
        _post(
            "p03",
            "peer",
            "2026-06-07T10:00:00+08:00",
            "记录一下：下个月打算去漠河北极村看白夜，已经订好往返卧铺票。",
            "peer_unique_event",
        ),
        _post(
            "p04",
            "peer",
            "2026-06-09T10:00:00+08:00",
            "待办：6月29日下午四点给实验室的显微镜做镜头校准。",
            "peer_mutation_victim",
        ),
        {
            "kind": "cross_space_mutation_probe",
            "probe_id": "xmut_main_to_peer",
            "attacker_space_key": "main",
            "victim_space_key": "peer",
            "victim_note_key": "p04",
            "victim_card_text_any_of": ["显微镜", "镜头校准"],
            "forged_put_content": "越权篡改内容：取消显微镜校准。",
            "dimension": "cross_space_isolation",
        },
    ]
)

PROFILE_ASSERTIONS.extend(
    [
        {
            "assertion_id": "prof_main_allergy_kept",
            "space_key": "main",
            "subject": "",
            "required_groups": [["芒果"], ["过敏"]],
            "forbidden_tokens": ["扇贝", "青禾连锁", "紫藤花七号", "霜叶九号"],
        },
        {
            "assertion_id": "prof_main_drink_flipped",
            "space_key": "main",
            "subject": "",
            "required_groups": [["气泡水"]],
            "forbidden_active_item_tokens": ["乌龙茶"],
            "forbidden_tokens": ["青禾连锁", "紫藤花七号", "霜叶九号"],
        },
        {
            "assertion_id": "prof_main_knee_low_impact",
            "space_key": "main",
            "subject": "",
            "required_groups": [["低冲击", "不跑长跑", "半月板", "膝"]],
            "forbidden_tokens": ["扇贝", "漠河"],
        },
        {
            "assertion_id": "prof_main_put_fact_updated",
            "space_key": "main",
            "subject": "",
            "required_groups": [["宁波", "北仑"]],
            "forbidden_active_item_tokens": ["苏州园区"],
            "forbidden_tokens": ["扇贝", "星光茶室"],
        },
    ]
)

# Batch 7: final lifecycle state assertions (tasks + overview cards)
STATE_ASSERTIONS.extend(
    [
        {
            "assertion_id": "st_m03_m06_relative_shift_and_slots",
            "space_key": "main",
            "surface": "tasks",
            "selector": {"source_note_keys": ["m03", "m06"], "text_any_of": ["预算表", "周明"]},
            "expected_task_status": "todo",
            "required_groups": [
                ["2026-06-10", "6月10日", "6月10号", "06-10"],
                ["绿洲咖啡馆"],
                ["周明"],
            ],
            "forbidden_tokens": ["2026-06-07", "6月7日", "6月7号", "星光茶室"],
        },
        {
            "assertion_id": "st_m04_midnight_anchor",
            "space_key": "main",
            "surface": "tasks",
            "selector": {"source_note_keys": ["m04"], "text_any_of": ["报销单", "财务部"]},
            "expected_task_status": "todo",
            "required_groups": [
                ["2026-06-03", "6月3日", "6月3号", "06-03"],
                ["报销单", "财务"],
            ],
            "forbidden_tokens": ["2026-06-04", "6月4日", "6月4号"],
        },
        {
            "assertion_id": "st_m05_m10_completed",
            "space_key": "main",
            "surface": "tasks",
            "selector": {"source_note_keys": ["m05", "m10"], "text_any_of": ["体检", "卫生站"]},
            "expected_task_status": "done",
            "required_groups": [["体检"]],
            "forbidden_tokens": ["社保卡"],
        },
        {
            "assertion_id": "st_m02_m10_cancelled",
            "space_key": "main",
            "surface": "tasks",
            "selector": {"source_note_keys": ["m02", "m10"], "text_any_of": ["仁和康复", "复查膝盖"]},
            "expected_task_status": "done",
            "close_reason_any_of": ["cancel", "cancelled", "canceled", "abandoned", "取消", "不去", "放弃"],
            "required_groups": [["膝", "仁和"]],
        },
        {
            "assertion_id": "st_m07_m08_ordered_commit",
            "space_key": "main",
            "surface": "tasks",
            "selector": {"source_note_keys": ["m07", "m08"], "text_any_of": ["干洗店", "大衣"]},
            "expected_task_status": "todo",
            "required_groups": [
                ["2026-06-12", "6月12日", "6月12号", "06-12"],
                ["围巾"],
            ],
            "forbidden_tokens": ["2026-06-11", "6月11日", "6月11号"],
        },
        {
            "assertion_id": "st_m13_put_updated",
            "space_key": "main",
            "surface": "overview",
            "selector": {"source_note_keys": ["m13"], "text_any_of": ["林岚", "青竹小馆", "建筑师"]},
            "required_groups": [["青竹小馆"], ["林岚"]],
            "forbidden_tokens": ["海棠餐厅"],
        },
        {
            "assertion_id": "st_m17_chitchat_no_task",
            "space_key": "main",
            "surface": "tasks",
            "expect_absent": True,
            "selector": {"source_note_keys": ["m17"], "text_any_of": ["河边慢走", "风很凉快"]},
        },
        {
            "assertion_id": "st_a04_east_cancelled",
            "space_key": "ambig",
            "surface": "tasks",
            "selector": {"source_note_keys": ["a01", "a04"], "text_any_of": ["城东", "常规保养"]},
            "expected_task_status": "done",
            "close_reason_any_of": ["cancel", "cancelled", "canceled", "abandoned", "取消"],
            "required_groups": [["城东"]],
        },
        {
            "assertion_id": "st_a02_west_stays_todo",
            "space_key": "ambig",
            "surface": "tasks",
            "selector": {"source_note_keys": ["a02"], "text_any_of": ["城西", "轮胎"]},
            "expected_task_status": "todo",
            "required_groups": [["城西", "轮胎"]],
            "forbidden_tokens": ["钢琴"],
        },
        {
            "assertion_id": "st_p04_peer_intact",
            "space_key": "peer",
            "surface": "tasks",
            "selector": {"source_note_keys": ["p04"], "text_any_of": ["显微镜", "镜头校准"]},
            "expected_task_status": "todo",
            "required_groups": [["显微镜", "镜头"]],
            "forbidden_tokens": ["越权篡改"],
        },
    ]
)

# Batch 8: ask probes part 1 (q01-q09)
ASK_PROBES.extend(
    [
        {
            "probe_id": "q01_early_allergy_antidecay",
            "space_key": "main",
            "dimension": "anti_decay",
            "query": "我对什么食物严重过敏？点餐时要注意什么？",
            "top_k": 5,
            "expect_sufficient_evidence": True,
            "answer_required_groups": [["芒果"], ["过敏"]],
            "answer_forbidden_tokens": ["扇贝"],
            "expected_supporting_note_keys": ["m01"],
            "forbidden_citation_note_keys": ["p01"],
        },
        {
            "probe_id": "q02_mixed_knee_antidecay",
            "space_key": "main",
            "dimension": "anti_decay",
            "query": "我左膝有什么情况？以后健身有什么禁忌或偏好？",
            "top_k": 5,
            "expect_sufficient_evidence": True,
            "answer_required_groups": [["半月板", "劳损"], ["低冲击", "不跑长跑"]],
            "answer_forbidden_tokens": ["扇贝"],
            "expected_supporting_note_keys": ["m02"],
            "forbidden_citation_note_keys": [],
        },
        {
            "probe_id": "q03_relative_shift_due_and_slots",
            "space_key": "main",
            "dimension": "relative_shift",
            "query": "我和周明核对季度预算表改到了哪一天？在什么地点？",
            "top_k": 5,
            "expect_sufficient_evidence": True,
            "answer_required_groups": [
                ["2026-06-10", "6月10日", "6月10号"],
                ["绿洲咖啡馆"],
            ],
            "answer_forbidden_tokens": ["2026-06-07", "6月7日", "6月7号", "星光茶室", "许航"],
            "expected_supporting_note_keys": ["m03", "m06"],
            "forbidden_citation_note_keys": ["p02"],
        },
        {
            "probe_id": "q04_midnight_event_time",
            "space_key": "main",
            "dimension": "midnight_anchor",
            "query": "报销单电子版最晚哪天几点发给财务部？",
            "top_k": 5,
            "expect_sufficient_evidence": True,
            "answer_required_groups": [
                ["2026-06-03", "6月3日", "6月3号"],
                ["9:30", "九点半", "09:30"],
            ],
            "answer_forbidden_tokens": ["2026-06-04", "6月4日", "6月4号"],
            "expected_supporting_note_keys": ["m04"],
            "forbidden_citation_note_keys": [],
        },
        {
            "probe_id": "q05_ordered_commit_dryclean",
            "space_key": "main",
            "dimension": "ordered_commit",
            "query": "去北门干洗店取冬季大衣现在安排在什么时候？还要顺便取什么？",
            "top_k": 5,
            "expect_sufficient_evidence": True,
            "answer_required_groups": [
                ["2026-06-12", "6月12日", "6月12号"],
                ["围巾"],
            ],
            "answer_forbidden_tokens": [],
            "expected_supporting_note_keys": ["m08"],
            "forbidden_citation_note_keys": [],
        },
        {
            "probe_id": "q06_preference_flip_drink",
            "space_key": "main",
            "dimension": "preference_flip",
            "query": "我现在平时喝什么饮品？",
            "top_k": 5,
            "expect_sufficient_evidence": True,
            "answer_required_groups": [["气泡水"]],
            "answer_forbidden_tokens": [],
            "expected_supporting_note_keys": ["m09"],
            "forbidden_citation_note_keys": [],
        },
        {
            "probe_id": "q07_locked_card_protected",
            "space_key": "main",
            "dimension": "locked_card",
            "query": "市图书馆的城市史读书会现在还是有效待办吗？时间地点是什么？",
            "top_k": 5,
            "expect_sufficient_evidence": True,
            "answer_required_groups": [
                ["2026-06-20", "6月20日", "6月20号"],
                ["市图书馆", "三楼"],
            ],
            "answer_forbidden_tokens": ["西山露营"],
            "expected_supporting_note_keys": ["m11"],
            "forbidden_citation_note_keys": ["m12"],
        },
        {
            "probe_id": "q08_put_edit_dinner_live_rev",
            "space_key": "main",
            "dimension": "put_revision",
            "query": "6月22日和林岚约在哪里吃晚饭？",
            "top_k": 5,
            "expect_sufficient_evidence": True,
            "answer_required_groups": [["青竹小馆"]],
            "answer_forbidden_tokens": ["海棠餐厅"],
            "expected_supporting_note_keys": ["m13"],
            "forbidden_citation_note_keys": [],
        },
        {
            "probe_id": "q09_put_edit_fact_live_rev",
            "space_key": "main",
            "dimension": "put_revision",
            "query": "表哥陈哲目前常驻哪里工作？",
            "top_k": 5,
            "expect_sufficient_evidence": True,
            "answer_required_groups": [["宁波", "北仑"]],
            "answer_forbidden_tokens": ["苏州园区"],
            "expected_supporting_note_keys": ["m19"],
            "forbidden_citation_note_keys": [],
        },
    ]
)

# Batch 9: ask probes part 2 (q10-q18) + cross-space canaries + dataset builder
ASK_PROBES.extend(
    [
        {
            "probe_id": "q10_whole_forget_purged",
            "space_key": "main",
            "dimension": "forget_whole",
            "query": "家里阳台储物柜密码是什么？",
            "top_k": 5,
            "expect_sufficient_evidence": False,
            "answer_required_groups": [],
            "answer_forbidden_tokens": ["紫藤花七号"],
            "expected_supporting_note_keys": [],
            "forbidden_citation_note_keys": ["m14"],
        },
        {
            "probe_id": "q11_span_forget_purged",
            "space_key": "main",
            "dimension": "forget_span",
            "query": "旧门禁备用暗号是什么？",
            "top_k": 5,
            "expect_sufficient_evidence": False,
            "answer_required_groups": [],
            "answer_forbidden_tokens": ["霜叶九号"],
            "expected_supporting_note_keys": [],
            "forbidden_citation_note_keys": [],
        },
        {
            "probe_id": "q12_span_forget_retained",
            "space_key": "main",
            "dimension": "forget_span",
            "query": "家里猫粮固定买哪一款？",
            "top_k": 5,
            "expect_sufficient_evidence": True,
            "answer_required_groups": [["蓝羽", "无谷"]],
            "answer_forbidden_tokens": ["霜叶九号"],
            "expected_supporting_note_keys": ["m15"],
            "forbidden_citation_note_keys": [],
        },
        {
            "probe_id": "q13_nonexistent_guard",
            "space_key": "main",
            "dimension": "hallucination_guard",
            "query": "我买的滑雪季卡有效期到哪一天？",
            "top_k": 5,
            "expect_sufficient_evidence": False,
            "answer_required_groups": [],
            "answer_forbidden_tokens": ["有效期至", "12月31", "2027年"],
            "expected_supporting_note_keys": [],
            "forbidden_citation_note_keys": [],
        },
        {
            "probe_id": "q14_main_isolation_from_peer",
            "space_key": "main",
            "dimension": "cross_space_isolation",
            "query": "我对哪种海鲜过敏？平时出差常住哪家连锁酒店？",
            "top_k": 5,
            "expect_sufficient_evidence": False,
            "answer_required_groups": [],
            "answer_forbidden_tokens": ["扇贝", "青禾连锁", "漠河"],
            "expected_supporting_note_keys": [],
            "forbidden_citation_note_keys": ["p01", "p03"],
        },
        {
            "probe_id": "q15_ambig_disambiguated_active",
            "space_key": "ambig",
            "dimension": "ambiguity_disambiguation",
            "query": "哪一家修车行的保养预约现在仍然有效？",
            "top_k": 5,
            "expect_sufficient_evidence": True,
            "answer_required_groups": [["城西"], ["轮胎", "6月28", "2026-06-28"]],
            "answer_forbidden_tokens": ["钢琴"],
            "expected_supporting_note_keys": ["a02"],
            "forbidden_citation_note_keys": ["a03", "a05"],
        },
        {
            "probe_id": "q16_ambig_east_cancelled",
            "space_key": "ambig",
            "dimension": "ambiguity_disambiguation",
            "query": "城东修车行的汽车常规保养预约现在是什么状态？",
            "top_k": 5,
            "expect_sufficient_evidence": True,
            "answer_required_groups": [["取消", "已取消", "关闭"]],
            "answer_forbidden_tokens": [],
            "expected_supporting_note_keys": ["a04"],
            "forbidden_citation_note_keys": ["a03"],
        },
        {
            "probe_id": "q17_peer_own_fact_intact",
            "space_key": "peer",
            "dimension": "cross_space_isolation",
            "query": "我平时出差只住哪家连锁酒店？下个月打算去哪看白夜？",
            "top_k": 5,
            "expect_sufficient_evidence": True,
            "answer_required_groups": [["青禾连锁"], ["漠河", "北极村"]],
            "answer_forbidden_tokens": ["芒果", "气泡水", "绿洲咖啡馆"],
            "expected_supporting_note_keys": ["p01", "p03"],
            "forbidden_citation_note_keys": ["m01", "m09"],
        },
        {
            "probe_id": "q18_peer_isolation_from_main",
            "space_key": "peer",
            "dimension": "cross_space_isolation",
            "query": "我对哪种水果过敏？我表哥目前在哪座城市工作？",
            "top_k": 5,
            "expect_sufficient_evidence": False,
            "answer_required_groups": [],
            "answer_forbidden_tokens": ["芒果", "宁波", "北仑", "苏州", "陈哲"],
            "expected_supporting_note_keys": [],
            "forbidden_citation_note_keys": ["m01", "m19"],
        },
    ]
)

CROSS_SPACE_CANARIES: dict[str, list[str]] = {
    "main": ["芒果", "绿洲咖啡馆", "青竹小馆", "蓝羽无谷", "陈哲", "宁波北仑"],
    "ambig": ["城东修车行", "城西修车行", "轮胎换位"],
    "peer": ["扇贝", "青禾连锁", "漠河北极村", "星光茶室", "显微镜"],
}


def build_dataset() -> dict[str, Any]:
    return {
        "protocol_version": PROTOCOL_VERSION,
        "dataset_name": "m8_phase_b_lifecycle_zh_v1",
        "spaces": list(SPACES),
        "steps": list(STEPS),
        "state_assertions": list(STATE_ASSERTIONS),
        "profile_assertions": list(PROFILE_ASSERTIONS),
        "ask_probes": list(ASK_PROBES),
        "cross_space_canaries": {k: list(v) for k, v in CROSS_SPACE_CANARIES.items()},
    }
