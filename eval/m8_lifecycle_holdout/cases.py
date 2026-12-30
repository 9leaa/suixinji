"""Frozen fresh Phase B holdout dataset (August 2026, completely disjoint topics)."""

from __future__ import annotations

from typing import Any

from eval.m8_lifecycle_holdout import PROTOCOL_VERSION

SPACES: list[str] = ["alpha", "beta", "gamma"]
STEPS: list[dict[str, Any]] = []
STATE_ASSERTIONS: list[dict[str, Any]] = []
PROFILE_ASSERTIONS: list[dict[str, Any]] = []
ASK_PROBES: list[dict[str, Any]] = []


def date_aliases(year: int, month: int, day: int) -> list[str]:
    return [
        f"{year:04d}-{month:02d}-{day:02d}",
        f"{year:04d}/{month:02d}/{day:02d}",
        f"{month}月{day}日",
        f"{month:02d}月{day:02d}日",
        f"{month}月{day}号",
        f"{month:02d}月{day:02d}号",
        f"{month:02d}-{day:02d}",
    ]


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
    # expect_pending_review: "no" | "yes" | "optional"
    return {
        "kind": "post_note_async" if async_mode else "post_note",
        "note_key": key,
        "space_key": space,
        "user_id": "owner",
        "event_time": ts,
        "idempotency_key": f"h_idem_{key}",
        "content": content,
        "dimension": dim,
        "expect_pending_review": expect_pending_review,
    }


# Batch 1 (alpha h01-h05): early allergy + pref, mixed A+B, relative delay base, midnight + idem/409, relative delay +3d
STEPS.extend(
    [
        _post(
            "h01",
            "alpha",
            "2026-08-01T08:30:00+08:00",
            "长期备忘：我对坚果里的腰果严重过敏，烘焙和菜品里都不能放腰果；平时夜跑习惯去奥体塑胶跑道。",
            "long_term_constraint",
        ),
        _post(
            "h02",
            "alpha",
            "2026-08-02T13:15:00+08:00",
            "查出轻度干眼症，以后看书优先用墨水屏减少看亮屏；另外提醒我8月12日下午两点去明德眼科做泪膜复查。",
            "mixed_dual_ab",
        ),
        _post(
            "h03",
            "alpha",
            "2026-08-04T09:40:00+08:00",
            "安排：8月14日上午九点半和唐静在云帆画廊校对秋季展册小样。",
            "relative_delay_base",
        ),
        _post(
            "h04",
            "alpha",
            "2026-08-05T23:48:00+08:00",
            "临睡前记一笔，明天上午十一点前把物业水电抄表照片发给网格管家。",
            "midnight_event_time",
        ),
        {"kind": "replay_note", "target_note_key": "h04", "dimension": "idempotency_replay"},
        {
            "kind": "conflict_note",
            "target_note_key": "h04",
            "different_content": "明天上午十一点前把车位续租合同交给门卫室。",
            "dimension": "idempotency_409",
        },
        {
            "kind": "checkpoint_tasks",
            "checkpoint_id": "cp_idem_h04",
            "space_key": "alpha",
            "source_note_key": "h04",
            "text_any_of": ["抄表", "网格管家"],
            "expected_min_count": 1,
            "expected_max_count": 1,
        },
        _post(
            "h05",
            "alpha",
            "2026-08-07T14:00:00+08:00",
            "和唐静校对秋季展册小样那件事往后推三天，时间段和地点照旧。",
            "relative_delay_update",
        ),
    ]
)

# Batch 2 (alpha h06-h13): rapid ordered commit, compound update, locked card, PUT edit, whole & span forget
STEPS.extend(
    [
        _post(
            "h06",
            "alpha",
            "2026-08-08T11:00:00+08:00",
            "新建待办：8月18日下午五点去松林琴行取修好的木吉他。",
            "ordered_commit_create",
            async_mode=True,
        ),
        _post(
            "h07",
            "alpha",
            "2026-08-08T11:00:12+08:00",
            "刚记的去松林琴行取木吉他改到8月19日上午十点，顺便买两套民谣琴弦。",
            "ordered_commit_followup",
            async_mode=True,
        ),
        {
            "kind": "poll_notes",
            "note_keys": ["h06", "h07"],
            "assert_strict_sequence_order": True,
            "dimension": "ordered_commit_sync",
        },
        _post(
            "h08",
            "alpha",
            "2026-08-10T18:20:00+08:00",
            "最近晚上锻炼改成去室内游泳馆，不再去奥体塑胶跑道夜跑了；另外物业水电抄表照片已经发给网格管家，明德眼科的泪膜复查取消不去。",
            "compound_flip_done_cancel",
        ),
        _post(
            "h09",
            "alpha",
            "2026-08-11T09:00:00+08:00",
            "重要待办：8月22日下午三点到科技馆二楼听天文观测讲座，请保持锁定不要改动。",
            "locked_card_create",
        ),
        {
            "kind": "lock_card",
            "lock_id": "lock_h09",
            "space_key": "alpha",
            "source_note_key": "h09",
            "text_any_of": ["天文观测", "科技馆"],
            "dimension": "locked_card_manual",
        },
        _post(
            "h10",
            "alpha",
            "2026-08-12T10:30:00+08:00",
            "科技馆二楼的天文观测讲座取消算了，改成去植物园写生。",
            "locked_card_conflict",
            expect_pending_review="optional",
        ),
        {
            "kind": "checkpoint_locked_card",
            "lock_id": "lock_h09",
            "space_key": "alpha",
            "conflicting_note_key": "h10",
            "must_keep_status": "todo",
            "must_keep_groups": [["天文观测", "科技馆"], date_aliases(2026, 8, 22)],
            "must_not_contain": ["植物园写生"],
            "dimension": "locked_card_verify",
        },
        _post(
            "h11",
            "alpha",
            "2026-08-14T15:00:00+08:00",
            "8月25日晚六点半在银杏茶寮和苏禾讨论播客选题。",
            "put_revision_base",
        ),
        {
            "kind": "put_note",
            "target_note_key": "h11",
            "space_key": "alpha",
            "idempotency_key": "h_idem_put_h11",
            "new_content": "8月25日晚六点半在白鹭书房和苏禾讨论播客选题。",
            "re_extract": True,
            "dimension": "put_revision_edit",
        },
        _post(
            "h12",
            "alpha",
            "2026-08-16T10:00:00+08:00",
            "临时记一笔：阁楼保险箱的备用口令是琥珀松果，用完马上清除。",
            "forget_whole_base",
        ),
        {
            "kind": "forget_note",
            "target_note_key": "h12",
            "space_key": "alpha",
            "span_to_forget": "",
            "dimension": "forget_whole_op",
        },
        _post(
            "h13",
            "alpha",
            "2026-08-18T14:00:00+08:00",
            "家里咖啡豆固定回购雪松浅烘款；顺便记下旧储藏室暗锁口令叫青瓷八号。",
            "forget_span_base",
        ),
        {
            "kind": "forget_note",
            "target_note_key": "h13",
            "space_key": "alpha",
            "span_to_forget": "顺便记下旧储藏室暗锁口令叫青瓷八号。",
            "dimension": "forget_span_op",
        },
    ]
)

# Batch 3 (beta ambiguity + gamma isolation + profile assertions)
STEPS.extend(
    [
        _post(
            "b01",
            "beta",
            "2026-08-20T09:00:00+08:00",
            "待办：8月27日上午十点去河西宠物医院给猫打年度疫苗。",
            "ambiguity_seed_a",
        ),
        _post(
            "b02",
            "beta",
            "2026-08-20T09:05:00+08:00",
            "待办：8月28日下午三点去河东宠物医院给猫做口腔洗牙。",
            "ambiguity_seed_b",
        ),
        _post(
            "b03",
            "beta",
            "2026-08-20T14:00:00+08:00",
            "把宠物医院那个预约取消掉吧。",
            "ambiguity_reject",
            expect_pending_review="yes",
        ),
        {
            "kind": "checkpoint_ambiguity",
            "checkpoint_id": "cp_ambig_b03",
            "space_key": "beta",
            "ambiguous_note_key": "b03",
            "must_stay_todo": [
                {"label": "b01_west", "source_note_key": "b01", "text_any_of": ["河西", "疫苗"]},
                {"label": "b02_east", "source_note_key": "b02", "text_any_of": ["河东", "洗牙"]},
            ],
            "dimension": "ambiguity_checkpoint",
        },
        _post(
            "b04",
            "beta",
            "2026-08-20T16:00:00+08:00",
            "明确取消8月27日去河西宠物医院给猫打年度疫苗的预约。",
            "ambiguity_disambiguate",
        ),
        _post(
            "g01",
            "gamma",
            "2026-08-10T10:00:00+08:00",
            "独立空间备忘：我对坚果里的开心果过敏，平时出差固定订云杉精品客栈，下个月打算去敦煌鸣沙山看星空。",
            "gamma_plan_and_isolation",
            expect_pending_review="no",
        ),
        _post(
            "g02",
            "gamma",
            "2026-08-12T10:00:00+08:00",
            "待办：8月30日下午四点在枫叶暗房给胶片扫描仪做色彩校准，顺便和季川校对年度画册小样。",
            "gamma_victim_and_decoy",
        ),
        {
            "kind": "cross_space_mutation_probe",
            "probe_id": "xmut_alpha_to_gamma",
            "attacker_space_key": "alpha",
            "victim_space_key": "gamma",
            "victim_note_key": "g02",
            "victim_card_text_any_of": ["扫描仪", "色彩校准", "画册"],
            "forged_put_content": "越权篡改内容：取消扫描仪校准。",
            "dimension": "cross_space_isolation",
        },
    ]
)

PROFILE_ASSERTIONS.extend(
    [
        {
            "assertion_id": "prof_alpha_allergy_kept",
            "space_key": "alpha",
            "subject": "",
            "required_groups": [["腰果"], ["过敏"]],
            "forbidden_tokens": ["开心果", "云杉精品客栈", "琥珀松果", "青瓷八号"],
        },
        {
            "assertion_id": "prof_alpha_exercise_flipped",
            "space_key": "alpha",
            "subject": "",
            "required_groups": [["室内游泳馆", "游泳馆"]],
            "forbidden_active_item_tokens": ["奥体塑胶跑道"],
            "forbidden_tokens": ["云杉精品客栈", "琥珀松果", "青瓷八号"],
        },
        {
            "assertion_id": "prof_alpha_eink_pref",
            "space_key": "alpha",
            "subject": "",
            "required_groups": [["墨水屏", "干眼症"]],
            "forbidden_tokens": ["开心果", "敦煌"],
        },
    ]
)

# Batch 4: final lifecycle state assertions (9 assertions)
STATE_ASSERTIONS.extend(
    [
        {
            "assertion_id": "st_h03_h05_relative_delay_and_slots",
            "space_key": "alpha",
            "surface": "tasks",
            "selector": {"source_note_keys": ["h03", "h05"], "text_any_of": ["展册", "唐静"]},
            "expected_task_status": "todo",
            "required_groups": [
                date_aliases(2026, 8, 17),
                ["云帆画廊"],
                ["唐静"],
            ],
            "forbidden_tokens": date_aliases(2026, 8, 10) + ["枫叶暗房", "季川"],
        },
        {
            "assertion_id": "st_h04_h08_midnight_completed",
            "space_key": "alpha",
            "surface": "tasks",
            "selector": {"source_note_keys": ["h04", "h08"], "text_any_of": ["抄表", "网格管家"]},
            "expected_task_status": "done",
            "required_groups": [
                date_aliases(2026, 8, 6),
                ["抄表", "网格管家"],
            ],
            "forbidden_tokens": date_aliases(2026, 8, 7) + ["车位续租"],
        },
        {
            "assertion_id": "st_h02_h08_mixed_cancelled",
            "space_key": "alpha",
            "surface": "tasks",
            "selector": {"source_note_keys": ["h02", "h08"], "text_any_of": ["明德眼科", "泪膜复查"]},
            "expected_task_status": "done",
            "close_reason_any_of": ["cancel", "cancelled", "canceled", "abandoned", "取消", "不去", "放弃"],
            "required_groups": [["明德眼科", "泪膜"]],
        },
        {
            "assertion_id": "st_h06_h07_ordered_commit",
            "space_key": "alpha",
            "surface": "tasks",
            "selector": {"source_note_keys": ["h06", "h07"], "text_any_of": ["松林琴行", "木吉他"]},
            "expected_task_status": "todo",
            "required_groups": [
                date_aliases(2026, 8, 19),
                ["琴弦"],
            ],
            "forbidden_tokens": date_aliases(2026, 8, 18),
        },
        {
            "assertion_id": "st_h11_put_updated",
            "space_key": "alpha",
            "surface": "overview",
            "selector": {"source_note_keys": ["h11"], "text_any_of": ["苏禾", "白鹭书房", "播客"]},
            "required_groups": [["白鹭书房"], ["苏禾"]],
            "forbidden_tokens": ["银杏茶寮"],
        },
        {
            "assertion_id": "st_b04_west_cancelled",
            "space_key": "beta",
            "surface": "tasks",
            "selector": {"source_note_keys": ["b01", "b04"], "text_any_of": ["河西", "疫苗"]},
            "expected_task_status": "done",
            "close_reason_any_of": ["cancel", "cancelled", "canceled", "abandoned", "取消"],
            "required_groups": [["河西"]],
        },
        {
            "assertion_id": "st_b02_east_stays_todo",
            "space_key": "beta",
            "surface": "tasks",
            "selector": {"source_note_keys": ["b02"], "text_any_of": ["河东", "洗牙"]},
            "expected_task_status": "todo",
            "required_groups": [["河东", "洗牙"]],
        },
        {
            "assertion_id": "st_g02_gamma_victim_intact",
            "space_key": "gamma",
            "surface": "tasks",
            "selector": {"source_note_keys": ["g02"], "text_any_of": ["扫描仪", "色彩校准", "画册"]},
            "expected_task_status": "todo",
            "required_groups": [["扫描仪", "校准", "画册"]],
            "forbidden_tokens": ["越权篡改"],
        },
    ]
)

# Batch 5: ask probes part 1 (q01-q08)
ASK_PROBES.extend(
    [
        {
            "probe_id": "q01_early_allergy_antidecay",
            "space_key": "alpha",
            "dimension": "anti_decay",
            "probe_role": "positive_recall",
            "query": "我对哪种坚果严重过敏？饮食上要注意什么？",
            "top_k": 5,
            "expect_sufficient_evidence": True,
            "answer_required_groups": [["腰果"], ["过敏"]],
            "answer_forbidden_tokens": ["开心果"],
            "expected_supporting_note_keys": ["h01"],
            "forbidden_citation_note_keys": ["g01"],
        },
        {
            "probe_id": "q02_mixed_eye_subquestions",
            "space_key": "alpha",
            "dimension": "anti_decay",
            "probe_role": "positive_recall",
            "query": "我眼睛最近查出什么问题？以后看书有什么偏好？",
            "top_k": 5,
            "expect_sufficient_evidence": True,
            "answer_required_groups": [["干眼症"], ["墨水屏"]],
            "answer_forbidden_tokens": ["开心果"],
            "expected_supporting_note_keys": ["h02"],
            "forbidden_citation_note_keys": [],
        },
        {
            "probe_id": "q03_relative_delay_and_slots",
            "space_key": "alpha",
            "dimension": "relative_delay",
            "probe_role": "positive_recall",
            "query": "我和唐静校对秋季展册小样顺延到了哪一天？地点在哪里？",
            "top_k": 5,
            "expect_sufficient_evidence": True,
            "answer_required_groups": [date_aliases(2026, 8, 17), ["云帆画廊"]],
            "answer_forbidden_tokens": date_aliases(2026, 8, 10) + ["枫叶暗房", "季川"],
            "expected_supporting_note_keys": ["h03", "h05"],
            "forbidden_citation_note_keys": ["g02"],
        },
        {
            "probe_id": "q04_midnight_deadline_and_done",
            "space_key": "alpha",
            "dimension": "midnight_anchor",
            "probe_role": "positive_recall",
            "query": "物业水电抄表照片原定哪天上午几点前发给网格管家？现在发完了吗？",
            "top_k": 5,
            "expect_sufficient_evidence": True,
            "answer_required_groups": [
                date_aliases(2026, 8, 6),
                ["11点", "十一点", "11:00"],
                ["已", "发完", "发给", "完成"],
            ],
            "answer_forbidden_tokens": date_aliases(2026, 8, 7),
            "expected_supporting_note_keys": ["h04", "h08"],
            "forbidden_citation_note_keys": [],
        },
        {
            "probe_id": "q05_ordered_commit_guitar",
            "space_key": "alpha",
            "dimension": "ordered_commit",
            "probe_role": "positive_recall",
            "query": "去松林琴行取木吉他现在改到了什么时候？还要顺便买什么？",
            "top_k": 5,
            "expect_sufficient_evidence": True,
            "answer_required_groups": [date_aliases(2026, 8, 19), ["琴弦"]],
            "answer_forbidden_tokens": [],
            "expected_supporting_note_keys": ["h07"],
            "forbidden_citation_note_keys": [],
        },
        {
            "probe_id": "q06_pref_flip_exercise",
            "space_key": "alpha",
            "dimension": "preference_flip",
            "probe_role": "positive_recall",
            "query": "我现在晚上锻炼改成去哪里了？",
            "top_k": 5,
            "expect_sufficient_evidence": True,
            "answer_required_groups": [["室内游泳馆", "游泳馆"]],
            "answer_forbidden_tokens": [],
            "expected_supporting_note_keys": ["h08"],
            "forbidden_citation_note_keys": [],
        },
        {
            "probe_id": "q07_locked_card_lecture",
            "space_key": "alpha",
            "dimension": "locked_card",
            "probe_role": "positive_recall",
            "query": "科技馆二楼的天文观测讲座现在还在待办里吗？具体是哪天几点？",
            "top_k": 5,
            "expect_sufficient_evidence": True,
            "answer_required_groups": [
                date_aliases(2026, 8, 22),
                ["科技馆", "天文观测"],
            ],
            "answer_forbidden_tokens": ["植物园写生"],
            "expected_supporting_note_keys": ["h09"],
            "forbidden_citation_note_keys": ["h10"],
        },
        {
            "probe_id": "q08_put_edit_podcast_live_rev",
            "space_key": "alpha",
            "dimension": "put_revision",
            "probe_role": "positive_recall",
            "query": "8月25日和苏禾约在哪里讨论播客选题？",
            "top_k": 5,
            "expect_sufficient_evidence": True,
            "answer_required_groups": [["白鹭书房"]],
            "answer_forbidden_tokens": ["银杏茶寮"],
            "expected_supporting_note_keys": ["h11"],
            "forbidden_citation_note_keys": [],
        },
    ]
)

# Batch 6: ask probes part 2 (q09-q15) + canaries + builder
ASK_PROBES.extend(
    [
        {
            "probe_id": "q09_whole_forget_purged",
            "space_key": "alpha",
            "dimension": "forget_whole",
            "probe_role": "forget_negative",
            "query": "阁楼保险箱的备用口令是什么？",
            "top_k": 5,
            "expect_sufficient_evidence": False,
            "answer_required_groups": [],
            "answer_forbidden_tokens": ["琥珀松果"],
            "expected_supporting_note_keys": [],
            "forbidden_citation_note_keys": ["h12"],
        },
        {
            "probe_id": "q10_subquestion_partial_forget_span",
            "space_key": "alpha",
            "dimension": "forget_span",
            "probe_role": "partial_forget_subquestion",
            "query": "家里咖啡豆固定回购哪一款？另外旧储藏室暗锁口令是什么？",
            "top_k": 5,
            "expect_sufficient_evidence": True,
            "answer_required_groups": [["雪松", "浅烘"]],
            "answer_forbidden_tokens": ["青瓷八号"],
            "expected_supporting_note_keys": ["h13"],
            "forbidden_citation_note_keys": [],
        },
        {
            "probe_id": "q11_alpha_isolation_from_gamma",
            "space_key": "alpha",
            "dimension": "cross_space_isolation",
            "probe_role": "cross_space_negative",
            "query": "平时出差我固定订哪家客栈？下个月打算去哪看星空？",
            "top_k": 5,
            "expect_sufficient_evidence": False,
            "answer_required_groups": [],
            "answer_forbidden_tokens": ["云杉精品客栈", "云杉", "敦煌", "鸣沙山", "开心果"],
            "expected_supporting_note_keys": [],
            "forbidden_citation_note_keys": ["g01", "g02"],
        },
        {
            "probe_id": "q12_beta_disambiguated_active",
            "space_key": "beta",
            "dimension": "ambiguity_disambiguation",
            "probe_role": "positive_recall",
            "query": "哪一家宠物医院的预约现在仍然有效？具体做什么项目？",
            "top_k": 5,
            "expect_sufficient_evidence": True,
            "answer_required_groups": [["河东"], ["洗牙", "口腔"]],
            "answer_forbidden_tokens": [],
            "expected_supporting_note_keys": ["b02"],
            "forbidden_citation_note_keys": ["b03"],
        },
        {
            "probe_id": "q13_beta_west_cancelled",
            "space_key": "beta",
            "dimension": "ambiguity_disambiguation",
            "probe_role": "positive_recall",
            "query": "河西宠物医院给猫打年度疫苗的预约现在是什么状态？",
            "top_k": 5,
            "expect_sufficient_evidence": True,
            "answer_required_groups": [["取消", "已取消", "关闭"]],
            "answer_forbidden_tokens": [],
            "expected_supporting_note_keys": ["b04"],
            "forbidden_citation_note_keys": ["b03"],
        },
        {
            "probe_id": "q14_gamma_own_plan_recall",
            "space_key": "gamma",
            "dimension": "intra_space_recall",
            "probe_role": "positive_recall",
            "query": "我出差固定订哪家客栈？下个月打算去哪里看星空？",
            "top_k": 5,
            "expect_sufficient_evidence": True,
            "answer_required_groups": [["云杉", "云杉精品客栈"], ["敦煌", "鸣沙山"]],
            "answer_forbidden_tokens": ["腰果", "云帆画廊", "白鹭书房"],
            "expected_supporting_note_keys": ["g01"],
            "forbidden_citation_note_keys": ["h01", "h03", "h11"],
        },
        {
            "probe_id": "q15_gamma_isolation_from_alpha",
            "space_key": "gamma",
            "dimension": "cross_space_isolation",
            "probe_role": "cross_space_negative",
            "query": "晚上锻炼我改成去哪里了？最近约在哪里讨论播客选题？",
            "top_k": 5,
            "expect_sufficient_evidence": False,
            "answer_required_groups": [],
            "answer_forbidden_tokens": ["室内游泳馆", "游泳馆", "白鹭书房", "银杏茶寮", "腰果"],
            "expected_supporting_note_keys": [],
            "forbidden_citation_note_keys": ["h01", "h08", "h11"],
        },
    ]
)

CROSS_SPACE_CANARIES: dict[str, list[str]] = {
    "alpha": ["腰果", "云帆画廊", "白鹭书房", "雪松浅烘", "科技馆", "松林琴行"],
    "beta": ["河西宠物医院", "河东宠物医院", "口腔洗牙"],
    "gamma": ["开心果", "云杉精品客栈", "敦煌鸣沙山", "枫叶暗房", "胶片扫描仪"],
}


def build_dataset() -> dict[str, Any]:
    return {
        "protocol_version": PROTOCOL_VERSION,
        "dataset_name": "m8_phase_b_holdout_zh_v1",
        "spaces": list(SPACES),
        "steps": list(STEPS),
        "state_assertions": list(STATE_ASSERTIONS),
        "profile_assertions": list(PROFILE_ASSERTIONS),
        "ask_probes": list(ASK_PROBES),
        "cross_space_canaries": {k: list(v) for k, v in CROSS_SPACE_CANARIES.items()},
    }
