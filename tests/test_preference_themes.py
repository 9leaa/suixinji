"""Tests for dynamic theme preference consolidation and non-user memory isolation."""

from types import SimpleNamespace

from memory.preference_themes import (
    PRESET_THEMES,
    _normalize_themes,
    _preserves_fidelity,
    compute_preferences_hash,
    is_non_user_memory,
    is_pure_non_user_note,
    query_mentions_third_party,
)


def _card(
    mid: str,
    *,
    memory_type: str = "preference",
    title: str = "偏好",
    summary: str = "",
    subject: str = "user",
    assignee: str = "",
    quote: str = "",
    conditions: list[str] | None = None,
    exceptions: list[str] | None = None,
    scope: dict | None = None,
    version: int = 1,
):
    payload = {"subject": subject}
    if assignee:
        payload["assignee"] = assignee
    if conditions:
        payload["conditions"] = conditions
    if exceptions:
        payload["exceptions"] = exceptions
    evs = (SimpleNamespace(note_id=f"n_{mid}", note_revision=1, quote=quote or summary),)
    return SimpleNamespace(
        memory_id=mid,
        memory_type=memory_type,
        title=title,
        summary=summary or quote,
        version=version,
        payload=payload,
        scope=scope or {},
        evidences=evs,
    )


def test_non_user_classification_distinguishes_relevant_vs_unrelated():
    # Personal / strongly relevant -> must NOT be flagged as non-user.
    personal_cases = [
        _card("u1", quote="下雨天只坐地铁，绝对不骑共享单车"),
        _card("u2", quote="午饭前喜欢喝冰美式，午后不喝咖啡"),
        _card("u3", memory_type="task", assignee="user", quote="明天下午3点我要给产品经理发记忆方案"),
        _card("u4", memory_type="semantic", subject="记录对象", quote="物流回调失败告警编号是 LOG_4029"),
    ]
    for c in personal_cases:
        flag, _, _, _ = is_non_user_memory(c)
        assert flag is False, f"unexpectedly flagged personal card: {c.memory_id}"

    # Pure third-party unrelated -> MUST be flagged as non-user.
    third_party_cases = [
        _card("t1", subject="user", quote="小林喜欢喝牛奶"),
        _card("t2", subject="user", quote="他喜欢喝鲜牛奶"),
        _card("t3", memory_type="task", assignee="小王", quote="小王负责整理接口压测报告"),
        _card("t4", memory_type="semantic", subject="记录对象", quote="群里收集大家的活动偏好，多数人填写默认方案"),
        _card("t5", memory_type="preference", subject="妈妈", quote="妈妈对海鲜过敏", scope={"non_user_review": "kept"}),
    ]
    for c in third_party_cases:
        flag, label, _, kept = is_non_user_memory(c)
        assert flag is True and label, f"missed non-user card: {c.memory_id}"
        assert kept is (c.memory_id == "t5")


def test_fidelity_guard_preserves_preconditions_and_dynamic_themes_on_unseen_sentences():
    # Unseen sentences (generalization check per prompt-constraint-hierarchy)
    cards = [
        _card(
            "p_rain",
            quote="下雨天只坐地铁，绝对不骑共享单车。",
            conditions=["下雨天"],
            exceptions=["不骑共享单车"],
        ),
        _card(
            "p_swim",
            quote="游泳只去室内恒温泳池，不游室外冷水池。",
            conditions=["室内恒温泳池"],
            exceptions=["不游室外冷水池"],
        ),
        _card("p_box", quote="每周三晚上去拳击馆训练，周末不排高强度课。", conditions=["每周三晚上"]),
        _card("p_tea", quote="晚上八点后不喝含咖啡因的饮料。", conditions=["晚上八点后"]),
    ]

    # Lossy summary strips preconditions/negations -> fidelity check rejects it.
    assert _preserves_fidelity("喜欢坐地铁", [cards[0]]) is False
    assert _preserves_fidelity("下雨天只坐地铁，绝对不骑共享单车", [cards[0]]) is True

    # Simulate LLM response that: (1) dynamically adds "运动", (2) compresses p_rain lossily, (3) forgets p_tea.
    llm_output = {
        "themes": [
            {
                "theme": "运动",
                "items": [
                    {"summary": "游泳只去室内恒温泳池，不游室外冷水池", "memory_ids": ["p_swim"]},
                    {"summary": "每周三晚上去拳击馆训练，周末不排高强度课", "memory_ids": ["p_box"]},
                ],
            },
            {
                "theme": "出行",
                "items": [
                    {"summary": "喜欢坐地铁", "memory_ids": ["p_rain"]},  # lossy -> must auto-restore
                ],
            },
        ]
    }
    themes = _normalize_themes(llm_output, cards)
    by_theme = {t["theme"]: t for t in themes}

    # Dynamic themes flagged properly vs preset themes
    assert by_theme["运动"]["is_dynamic"] is True
    assert by_theme["出行"]["is_dynamic"] is True
    assert all(by_theme[t]["is_dynamic"] is False for t in by_theme if t in PRESET_THEMES)

    # Lossy item restored with full preconditions & negation
    rain_item = by_theme["出行"]["items"][0]
    assert "下雨天" in rain_item["summary"] and "不骑共享单车" in rain_item["summary"]

    # Zero-drop guarantee: omitted p_tea was deterministically attached
    all_ids = {mid for t in themes for it in t["items"] for mid in it["memory_ids"]}
    assert all_ids == {"p_rain", "p_swim", "p_box", "p_tea"}


def test_preferences_hash_changes_on_condition_edit():
    c1 = _card("p1", quote="午饭前喜欢冰美式，午后不喝咖啡", conditions=["午饭前"])
    c2 = _card("p1", quote="全天都不喝咖啡", conditions=["全天"], version=2)
    assert compute_preferences_hash([c1]) != compute_preferences_hash([c2])


def test_conditional_subject_filter_for_raw_notes():
    assert query_mentions_third_party("喜欢喝什么") is False
    assert query_mentions_third_party("我喜欢喝什么鸭") is False
    assert query_mentions_third_party("小林喜欢喝什么") is True
    assert query_mentions_third_party("妈妈对什么过敏") is True
    assert query_mentions_third_party("张三喜欢啥", known_labels={"张三"}) is True

    user_card = _card("u1", quote="我午饭前喜欢喝冰美式")
    other_card = _card("o1", subject="小林", quote="小林喜欢喝牛奶")
    # Pure third-party note -> excluded when query is personal
    assert is_pure_non_user_note("小林喜欢喝牛奶", [other_card]) is True
    assert is_pure_non_user_note("他喜欢喝鲜牛奶", []) is True
    # Mixed note (contains both user and third-party) -> MUST NOT be excluded
    assert is_pure_non_user_note("我午饭前喜欢喝冰美式，小林喜欢喝牛奶", [user_card, other_card]) is False
    assert is_pure_non_user_note("午饭前喜欢喝冰美式，午后不喝咖啡", [user_card]) is False


def test_dynamic_themes_shrink_when_below_min_size_at_scale():
    cards = [_card(f"p{i}", quote=f"偏好条目{i}测试保留细节") for i in range(12)]
    llm_output = {
        "themes": [
            {"theme": "饮食", "items": [{"summary": f"偏好条目{i}测试保留细节", "memory_ids": [f"p{i}"]} for i in range(4)]},
            {"theme": "工作", "items": [{"summary": f"偏好条目{i}测试保留细节", "memory_ids": [f"p{i}"]} for i in range(4, 7)]},
            {"theme": "运动", "items": [{"summary": f"偏好条目{i}测试保留细节", "memory_ids": [f"p{i}"]} for i in range(7, 10)]},
            {"theme": "零碎主题", "items": [{"summary": f"偏好条目{i}测试保留细节", "memory_ids": [f"p{i}"]} for i in range(10, 12)]},
        ]
    }
    themes = _normalize_themes(llm_output, cards)
    names = {t["theme"] for t in themes}
    assert "运动" in names          # 3 items -> stays dynamic
    assert "零碎主题" not in names  # 2 items (<3) -> auto-merged back into preset 生活
    assert "生活" in names
    all_ids = {mid for t in themes for it in t["items"] for mid in it["memory_ids"]}
    assert len(all_ids) == 12


def test_parse_turn_accepts_single_fenced_json_block():
    from agent.memory_qa import parse_turn

    fenced = '```json\n{"action":"answer","claims":[{"text":"你喜欢喝黑咖啡","evidence":["E1"]}]}\n```'
    dec = parse_turn({"content": fenced}, True)
    assert dec.action == "answer" and dec.claims[0].evidence == ["E1"]


