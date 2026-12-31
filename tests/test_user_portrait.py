"""Unit tests for LLM-synthesized UserPortraitOrganizer normalization and lock preservation."""

from memory.user_portrait import _normalize_portrait


def test_normalize_portrait_respects_user_locks_and_deletions():
    existing = {
        "headline": "我亲手改过的总览",
        "headline_locked": True,
        "traits": ["极简主义"],
        "sections": [
            {"id": "identity", "label": "身份与生活底色", "content": "常住福州的技术研发者", "locked": True},
        ],
        "removed_section_ids": ["interests"],
        "removed_traits": ["生活家"],
    }
    llm_raw = {
        "headline": "模型新生成的总览（不应覆盖锁定项）",
        "traits": ["生活家", "极简主义", "品质导向"],
        "sections": [
            {"id": "identity", "label": "身份与生活底色", "content": "模型想覆盖的内容"},
            {"id": "lifestyle", "label": "作息与健康习惯", "content": "规律运动、午后不碰咖啡因。"},
            {"id": "interests", "label": "兴趣与日常喜好", "content": "用户已删除此维度，不应复活。"},
        ],
    }

    out = _normalize_portrait(llm_raw, existing_proj=existing, reset_locks=False)
    assert out["headline"] == "我亲手改过的总览"
    assert out["headline_locked"] is True
    assert "生活家" not in out["traits"]
    assert "极简主义" in out["traits"]
    assert "品质导向" in out["traits"]
    sec_map = {s["id"]: s for s in out["sections"]}
    assert sec_map["identity"]["content"] == "常住福州的技术研发者"
    assert sec_map["identity"]["locked"] is True
    assert "lifestyle" in sec_map
    assert "interests" not in sec_map


def test_normalize_portrait_reset_locks_clears_overrides():
    existing = {
        "headline": "旧手改总览",
        "headline_locked": True,
        "removed_section_ids": ["interests"],
        "removed_traits": ["生活家"],
    }
    llm_raw = {
        "headline": "全新提炼的总览",
        "traits": ["生活家", "自律"],
        "sections": [{"id": "interests", "label": "兴趣与日常喜好", "content": "喜欢胶片摄影与播客。"}],
    }
    out = _normalize_portrait(llm_raw, existing_proj=existing, reset_locks=True)
    assert out["headline"] == "全新提炼的总览"
    assert out["headline_locked"] is False
    assert "生活家" in out["traits"]
    assert [s["id"] for s in out["sections"]] == ["interests"]
