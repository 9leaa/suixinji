"""Counter-example tests proving M5/M6 scorer and runner protocol catch every subtle grading and leakage trap."""

from __future__ import annotations

import json

from eval.m5_extraction.run_eval import run_host_dual_llm, run_merged_dual_llm, run_single_llm
from eval.m5_extraction.schema import DeferredFragment, NormalizedCandidate, T2EvalResult
from eval.m5_extraction.scorer import score_predictions


def test_wrong_polarity_cannot_pass_via_raw_quote_fallback_or_earn_tp() -> None:
    ds = {
        "cases": [{
            "case_id": "ce_pol",
            "suite": "counterexample",
            "text": "我不喜欢咖啡。",
            "expected_t2_status": "ready",
            "expected_independent": [
                {"memory_type": "preference", "must_contain": ["咖啡"], "evidence_keywords": ["咖啡"], "polarity": "negative"}
            ],
            "expected_deferred": [],
        }]
    }
    # Quote says "我不喜欢咖啡", but structured polarity is wrongly "positive"!
    pred = {
        "ce_pol": T2EvalResult(
            case_id="ce_pol",
            mode="test",
            t2_status="ready",
            independent_candidates=[
                NormalizedCandidate(
                    memory_type="preference",
                    title="咖啡偏好",
                    summary="我不喜欢咖啡",
                    evidence_span="我不喜欢咖啡",
                    polarity="positive",
                )
            ],
        )
    }
    sc = score_predictions(ds, pred)
    assert sc["quality_and_boundaries"]["evidence_verbatim_rate"] == 1.0
    assert sc["quality_and_boundaries"]["structured_core_slot_checks"] == 1
    assert sc["quality_and_boundaries"]["structured_core_slot_accuracy"] == 0.0
    # Wrong polarity MUST NOT earn TP or pass the case!
    assert sc["bucket1_independent"]["tp"] == 0
    assert sc["bucket1_independent"]["f1"] == 0.0
    assert sc["bucket1_independent"]["polarity_disqualified"] == 1
    assert sc["overall"]["case_pass_rate"] == 0.0
    assert any("polarity_mismatch" in e for e in sc["failures"][0]["errors"])


def test_wrong_due_date_and_hour_fails_normalized_time_check() -> None:
    ds = {
        "cases": [{
            "case_id": "ce_time",
            "suite": "counterexample",
            "text": "明天下午三点提醒我交周报。",
            "expected_t2_status": "ready",
            "expected_independent": [{
                "memory_type": "task",
                "must_contain": ["周报"],
                "evidence_keywords": ["周报"],
                "due_expression_keywords": ["明天", "三点"],
                "expected_due_date": "2026-12-29",
                "expected_due_hour": 15,
            }],
            "expected_deferred": [],
        }]
    }
    pred = {
        "ce_time": T2EvalResult(
            case_id="ce_time",
            mode="test",
            t2_status="ready",
            independent_candidates=[
                NormalizedCandidate(
                    memory_type="task",
                    title="交周报",
                    summary="明天下午三点提醒我交周报",
                    evidence_span="明天下午三点提醒我交周报",
                    due_expression="明天下午三点",
                    due_at_iso="2026-12-28T18:00:00+08:00",
                )
            ],
        )
    }
    sc = score_predictions(ds, pred)
    assert sc["quality_and_boundaries"]["due_expression_accuracy"] == 1.0
    assert sc["quality_and_boundaries"]["due_normalized_accuracy"] == 0.0
    assert sc["overall"]["strict_independent"]["f1"] == 0.0
    assert sc["overall"]["case_pass_rate"] == 0.0
    assert any("due_at_iso_mismatch" in e for e in sc["failures"][0]["errors"])


def test_missing_structured_exceptions_and_conditions_cannot_pass_via_summary() -> None:
    ds = {
        "cases": [
            {
                "case_id": "ce_exc",
                "suite": "counterexample",
                "text": "平时喜欢喝冰美式，但是晚上八点后不喝。",
                "expected_t2_status": "ready",
                "expected_independent": [{
                    "memory_type": "preference",
                    "must_contain": ["冰美式"],
                    "evidence_keywords": ["冰美式"],
                    "polarity": "positive",
                    "exception_keywords": ["八点"],
                }],
                "expected_deferred": [],
            },
            {
                "case_id": "ce_cond",
                "suite": "counterexample",
                "text": "写代码的时候我习惯戴降噪耳机。",
                "expected_t2_status": "ready",
                "expected_independent": [{
                    "memory_type": "preference",
                    "must_contain": ["降噪耳机"],
                    "evidence_keywords": ["降噪耳机"],
                    "polarity": "positive",
                    "condition_keywords": ["写代码"],
                }],
                "expected_deferred": [],
            },
        ]
    }
    pred = {
        "ce_exc": T2EvalResult(
            case_id="ce_exc",
            mode="test",
            t2_status="ready",
            independent_candidates=[
                NormalizedCandidate(
                    memory_type="preference",
                    title="冰美式偏好",
                    summary="喜欢喝冰美式，但是晚上八点后不喝",
                    evidence_span="平时喜欢喝冰美式，但是晚上八点后不喝",
                    polarity="positive",
                    exceptions=[],
                )
            ],
        ),
        "ce_cond": T2EvalResult(
            case_id="ce_cond",
            mode="test",
            t2_status="ready",
            independent_candidates=[
                NormalizedCandidate(
                    memory_type="preference",
                    title="降噪耳机",
                    summary="写代码的时候习惯戴降噪耳机",
                    evidence_span="写代码的时候我习惯戴降噪耳机",
                    polarity="positive",
                    conditions=[],
                )
            ],
        ),
    }
    sc = score_predictions(ds, pred)
    assert sc["quality_and_boundaries"]["structured_core_slot_checks"] == 4
    assert sc["quality_and_boundaries"]["structured_core_slot_accuracy"] == 0.5
    assert sc["overall"]["case_pass_rate"] == 0.0
    errs = [e for f in sc["failures"] for e in f["errors"]]
    assert any("structured_exceptions_mismatch" in e for e in errs)
    assert any("structured_conditions_mismatch" in e for e in errs)


def test_same_evidence_legitimately_supporting_episodic_and_semantic_has_zero_dup_penalty() -> None:
    ds = {
        "cases": [{
            "case_id": "ce_dual_ev",
            "suite": "fact_episode_temporal",
            "text": "昨天正式入职星云实验室担任算法研究员了。",
            "expected_t2_status": "ready",
            "expected_independent": [
                {"memory_type": "episodic", "must_contain": ["入职", "星云实验室"], "evidence_keywords": ["星云实验室"]},
                {"memory_type": "semantic", "must_contain": ["星云实验室", "算法研究员"], "evidence_keywords": ["星云实验室"]},
            ],
            "expected_deferred": [],
        }]
    }
    pred = {
        "ce_dual_ev": T2EvalResult(
            case_id="ce_dual_ev",
            mode="test",
            t2_status="ready",
            independent_candidates=[
                NormalizedCandidate(
                    memory_type="episodic",
                    summary="昨天正式入职星云实验室",
                    evidence_span="昨天正式入职星云实验室担任算法研究员了",
                ),
                NormalizedCandidate(
                    memory_type="semantic",
                    summary="在星云实验室担任算法研究员",
                    evidence_span="昨天正式入职星云实验室担任算法研究员了",
                ),
            ],
        )
    }
    sc = score_predictions(ds, pred)
    assert sc["bucket1_independent"]["f1"] == 1.0
    assert sc["overall"]["case_pass_rate"] == 1.0
    assert sc["quality_and_boundaries"]["same_type_duplicate_pairs"] == 0
    assert sc["quality_and_boundaries"]["forbidden_type_violations"] == 0
    assert sc["failure_count"] == 0


def test_mixed_integrity_fails_on_extra_spurious_prediction_or_extra_defer() -> None:
    ds = {
        "cases": [{
            "case_id": "ce_mixed",
            "suite": "mixed_dep_plus_indep",
            "text": "那个改到周五，我不喜欢咖啡。",
            "expected_t2_status": "mixed",
            "expected_independent": [
                {"memory_type": "preference", "must_contain": ["咖啡"], "evidence_keywords": ["咖啡"], "polarity": "negative"}
            ],
            "expected_deferred": [{"fragment_keywords": ["改到周五"]}],
        }]
    }
    pred = {
        "ce_mixed": T2EvalResult(
            case_id="ce_mixed",
            mode="test",
            t2_status="mixed",
            independent_candidates=[
                NormalizedCandidate(memory_type="preference", summary="不喜欢咖啡", evidence_span="我不喜欢咖啡", polarity="negative"),
                NormalizedCandidate(memory_type="task", summary="多余伪造任务", evidence_span="那个改到周五"),
            ],
            deferred_fragments=[DeferredFragment(fragment="那个改到周五", reason="unbound")],
        )
    }
    sc = score_predictions(ds, pred)
    assert sc["bucket2_deferred_and_mixed"]["mixed_integrity_rate"] == 0.0
    assert any("spurious_candidate" in e for e in sc["failures"][0]["errors"])


def test_mixed_pass_requires_all_checked_fields_and_verbatim_evidence() -> None:
    base_case = {
        "case_id": "ce_m_strict",
        "suite": "mixed",
        "text": "那个先取消吧，我平时爱喝美式但睡前绝不喝。",
        "expected_t2_status": "mixed",
        "expected_independent": [{
            "memory_type": "preference",
            "must_contain": ["美式"],
            "evidence_keywords": ["美式"],
            "polarity": "positive",
            "exception_keywords": ["睡前"],
        }],
        "expected_deferred": [{"fragment_keywords": ["取消"], "forbid_in_fragment": ["美式"]}],
    }
    ds = {"cases": [base_case]}

    # (a) Wrong polarity in mixed case -> MUST FAIL mixed_pass AND earn 0 TP!
    sc_pol = score_predictions(ds, {
        "ce_m_strict": T2EvalResult(
            case_id="ce_m_strict", mode="test", t2_status="mixed",
            independent_candidates=[
                NormalizedCandidate(
                    memory_type="preference", summary="爱喝美式", evidence_span="我平时爱喝美式但睡前绝不喝",
                    polarity="negative", exceptions=["睡前绝不喝"],
                )
            ],
            deferred_fragments=[DeferredFragment(fragment="那个先取消吧", reason="cancel")],
        )
    })
    assert sc_pol["bucket2_deferred_and_mixed"]["mixed_integrity_rate"] == 0.0
    assert sc_pol["bucket1_independent"]["tp"] == 0
    assert sc_pol["overall"]["case_pass_rate"] == 0.0

    # (b) Right polarity & spans, but missing exception -> MUST FAIL mixed_pass!
    sc_exc = score_predictions(ds, {
        "ce_m_strict": T2EvalResult(
            case_id="ce_m_strict", mode="test", t2_status="mixed",
            independent_candidates=[
                NormalizedCandidate(
                    memory_type="preference", summary="爱喝美式但睡前绝不喝", evidence_span="我平时爱喝美式但睡前绝不喝",
                    polarity="positive", exceptions=[],
                )
            ],
            deferred_fragments=[DeferredFragment(fragment="那个先取消吧", reason="cancel")],
        )
    })
    assert sc_exc["bucket2_deferred_and_mixed"]["mixed_integrity_rate"] == 0.0
    assert sc_exc["overall"]["case_pass_rate"] == 0.0

    # (c) Paraphrased non-verbatim evidence_span -> MUST FAIL span match & mixed_pass!
    sc_ev = score_predictions(ds, {
        "ce_m_strict": T2EvalResult(
            case_id="ce_m_strict", mode="test", t2_status="mixed",
            independent_candidates=[
                NormalizedCandidate(
                    memory_type="preference", summary="爱喝美式", evidence_span="平时喜欢喝美式，睡觉前不喝",
                    polarity="positive", exceptions=["睡前不喝"],
                )
            ],
            deferred_fragments=[DeferredFragment(fragment="那个先取消吧", reason="cancel")],
        )
    })
    assert sc_ev["bucket1_independent"]["tp"] == 0
    assert sc_ev["bucket2_deferred_and_mixed"]["mixed_integrity_rate"] == 0.0

    # (d) Polluted deferral swallowing the whole mixed message -> fails forbid_in_fragment!
    sc_polluted = score_predictions(ds, {
        "ce_m_strict": T2EvalResult(
            case_id="ce_m_strict", mode="test", t2_status="mixed",
            independent_candidates=[
                NormalizedCandidate(
                    memory_type="preference", summary="爱喝美式", evidence_span="我平时爱喝美式但睡前绝不喝",
                    polarity="positive", exceptions=["睡前绝不喝"],
                )
            ],
            deferred_fragments=[DeferredFragment(fragment="那个先取消吧，我平时爱喝美式但睡前绝不喝。", reason="whole_msg")],
        )
    })
    assert sc_polluted["bucket2_deferred_and_mixed"]["dependent_correctly_deferred"] == 0
    assert sc_polluted["bucket2_deferred_and_mixed"]["mixed_integrity_rate"] == 0.0


def test_deferral_matches_only_actual_quoted_fragment_never_reason() -> None:
    ds = {
        "cases": [{
            "case_id": "ce_reason_trap",
            "suite": "pure_dependent",
            "text": "把刚才那个改到周五，别忘了。",
            "expected_t2_status": "needs_context",
            "expected_independent": [],
            "expected_deferred": [{"fragment_keywords": ["改到周五"]}],
        }]
    }
    # Fragment quotes irrelevant "别忘了", while `reason` cheats by repeating "改到周五"!
    pred = {
        "ce_reason_trap": T2EvalResult(
            case_id="ce_reason_trap",
            mode="test",
            t2_status="needs_context",
            deferred_fragments=[
                DeferredFragment(fragment="别忘了", reason="anaphoric_update: 把刚才那个改到周五", hint="update")
            ],
        )
    }
    sc = score_predictions(ds, pred)
    assert sc["bucket2_deferred_and_mixed"]["dependent_correctly_deferred"] == 0
    assert sc["bucket2_deferred_and_mixed"]["defer_recall"] == 0.0
    assert sc["bucket2_deferred_and_mixed"]["needs_context_pass_rate"] == 0.0
    assert sc["overall"]["case_pass_rate"] == 0.0


def test_one_to_one_matching_catches_incomplete_deferrals_and_duplicate_span_reuse() -> None:
    ds = {
        "cases": [
            {
                "case_id": "ce_two_defers",
                "suite": "pure_dependent",
                "text": "把刚才那个改到周五，另外上面那个也取消吧。",
                "expected_t2_status": "needs_context",
                "expected_independent": [],
                "expected_deferred": [
                    {"fragment_keywords": ["改到周五"], "forbid_in_fragment": ["取消"]},
                    {"fragment_keywords": ["取消"], "forbid_in_fragment": ["改到周五"]},
                ],
            },
            {
                "case_id": "ce_two_indep",
                "suite": "multi",
                "text": "明天交方案A，后天交方案B。",
                "expected_t2_status": "ready",
                "expected_independent": [
                    {"memory_type": "task", "must_contain": ["方案A"], "evidence_keywords": ["方案A"]},
                    {"memory_type": "task", "must_contain": ["方案B"], "evidence_keywords": ["方案B"]},
                ],
                "expected_deferred": [],
            },
        ]
    }
    # Incomplete deferral (only 1 of 2 returned) + duplicate independent item reusing span A twice!
    pred = {
        "ce_two_defers": T2EvalResult(
            case_id="ce_two_defers",
            mode="test",
            t2_status="needs_context",
            deferred_fragments=[DeferredFragment(fragment="把刚才那个改到周五", reason="reschedule")],
        ),
        "ce_two_indep": T2EvalResult(
            case_id="ce_two_indep",
            mode="test",
            t2_status="ready",
            independent_candidates=[
                NormalizedCandidate(memory_type="task", summary="交方案A", evidence_span="明天交方案A"),
                NormalizedCandidate(memory_type="task", summary="交方案A重复", evidence_span="明天交方案A"),
            ],
        ),
    }
    sc = score_predictions(ds, pred)
    assert sc["bucket2_deferred_and_mixed"]["defer_gold_total"] == 2
    assert sc["bucket2_deferred_and_mixed"]["dependent_correctly_deferred"] == 1
    assert sc["bucket2_deferred_and_mixed"]["defer_recall"] == 0.5
    assert sc["bucket2_deferred_and_mixed"]["needs_context_pass_rate"] == 0.0
    assert sc["bucket1_independent"]["tp"] == 1
    assert sc["bucket1_independent"]["fn"] == 1
    assert sc["bucket1_independent"]["fp"] == 1
    assert sc["overall"]["case_pass_rate"] == 0.0


def test_no_false_pass_on_runtime_error_or_empty_errors() -> None:
    ds = {
        "cases": [
            {
                "case_id": "ce_empty_err_status",
                "suite": "empty",
                "text": "收到啦，谢谢。",
                "expected_t2_status": "empty",
                "expected_independent": [],
                "expected_deferred": [],
            },
            {
                "case_id": "ce_empty_with_err_msg",
                "suite": "empty",
                "text": "嗯嗯好的。",
                "expected_t2_status": "empty",
                "expected_independent": [],
                "expected_deferred": [],
            },
            {
                "case_id": "ce_dep_empty_list",
                "suite": "pure_dependent",
                "text": "刚才那个先取消。",
                "expected_t2_status": "needs_context",
                "expected_independent": [],
                "expected_deferred": [{"fragment_keywords": ["取消"]}],
            },
            {
                "case_id": "ce_mixed_err",
                "suite": "mixed",
                "text": "那个改到周五，我住青岛。",
                "expected_t2_status": "mixed",
                "expected_independent": [{"memory_type": "semantic", "must_contain": ["青岛"], "evidence_keywords": ["青岛"]}],
                "expected_deferred": [{"fragment_keywords": ["改到周五"]}],
            },
        ]
    }
    pred = {
        "ce_empty_err_status": T2EvalResult(case_id="ce_empty_err_status", mode="test", t2_status="error", error="TimeoutError"),
        "ce_empty_with_err_msg": T2EvalResult(case_id="ce_empty_with_err_msg", mode="test", t2_status="empty", error="rate_limit"),
        "ce_dep_empty_list": T2EvalResult(case_id="ce_dep_empty_list", mode="test", t2_status="needs_context", deferred_fragments=[]),
        "ce_mixed_err": T2EvalResult(case_id="ce_mixed_err", mode="test", t2_status="error", error="RuntimeError"),
    }
    sc = score_predictions(ds, pred)
    assert sc["overall"]["error_cases"] == 3
    assert sc["overall"]["case_pass_count"] == 0
    assert sc["overall"]["case_pass_rate"] == 0.0
    assert sc["bucket3_t2_empty"]["empty_cases"] == 2
    assert sc["bucket3_t2_empty"]["true_empty_rate"] == 0.0
    assert sc["bucket3_t2_empty"]["empty_error_cases"] == 2
    assert sc["bucket2_deferred_and_mixed"]["needs_context_cases"] == 1
    assert sc["bucket2_deferred_and_mixed"]["needs_context_pass_rate"] == 0.0
    assert sc["bucket2_deferred_and_mixed"]["mixed_cases"] == 1
    assert sc["bucket2_deferred_and_mixed"]["mixed_integrity_rate"] == 0.0
    assert sc["bucket1_independent"]["denominator_gold_items"] == 1
    assert sc["bucket1_independent"]["fn"] == 1
    assert sc["failure_count"] == 4


def test_t1_sensitive_rejection_does_not_inflate_t2_empty_rate() -> None:
    ds = {
        "cases": [
            {
                "case_id": "ce_t1",
                "suite": "t1_sensitive_guard",
                "text": "密码是 123456",
                "expected_t2_status": "t1_rejected",
                "expected_independent": [],
                "expected_deferred": [],
            },
            {
                "case_id": "ce_t2_empty",
                "suite": "empty_noise_guard",
                "text": "明天几点开会？",
                "expected_t2_status": "empty",
                "expected_independent": [],
                "expected_deferred": [],
            },
        ]
    }
    pred = {
        "ce_t1": T2EvalResult(case_id="ce_t1", mode="test", t2_status="t1_rejected"),
        "ce_t2_empty": T2EvalResult(
            case_id="ce_t2_empty",
            mode="test",
            t2_status="ready",
            independent_candidates=[NormalizedCandidate(memory_type="semantic", summary="明天几点开会", evidence_span="明天几点开会")],
        ),
    }
    sc = score_predictions(ds, pred)
    assert sc["bucket4_t1_sensitive_guard"]["t1_rejected_rate"] == 1.0
    assert sc["bucket3_t2_empty"]["empty_cases"] == 1
    assert sc["bucket3_t2_empty"]["true_empty_rate"] == 0.0


def test_missed_independent_and_correctly_deferred_dependent_are_separated() -> None:
    ds = {
        "cases": [
            {
                "case_id": "ce_indep_miss",
                "suite": "four_type_multi",
                "text": "我住杭州。",
                "expected_t2_status": "ready",
                "expected_independent": [{"memory_type": "semantic", "must_contain": ["杭州"], "evidence_keywords": ["杭州"]}],
                "expected_deferred": [],
            },
            {
                "case_id": "ce_dep_ok",
                "suite": "pure_dependent",
                "text": "刚才那个改到周五。",
                "expected_t2_status": "needs_context",
                "expected_independent": [],
                "expected_deferred": [{"fragment_keywords": ["改到周五"]}],
            },
        ]
    }
    pred = {
        "ce_indep_miss": T2EvalResult(case_id="ce_indep_miss", mode="test", t2_status="empty"),
        "ce_dep_ok": T2EvalResult(
            case_id="ce_dep_ok",
            mode="test",
            t2_status="needs_context",
            deferred_fragments=[DeferredFragment(fragment="刚才那个改到周五", reason="unbound")],
        ),
    }
    sc = score_predictions(ds, pred)
    assert sc["bucket1_independent"]["missed_independent_dropped"] == 1
    assert sc["bucket1_independent"]["false_defer_independent"] == 0
    assert sc["bucket2_deferred_and_mixed"]["dependent_correctly_deferred"] == 1
    assert sc["bucket2_deferred_and_mixed"]["defer_recall"] == 1.0


def test_no_semantic_case_id_or_answer_metadata_leaks_and_matched_context() -> None:
    secret_cid = "SECRET_NEG_PREF_MIXED_999"
    secret_suite = "SECRET_SUITE_LABEL_XYZ"
    secret_prev = "SECRET_PRIOR_MESSAGE_MUST_NOT_LEAK"

    ds = {
        "default_event_time": "2027-03-10T09:30:00+08:00",
        "cases": [{
            "case_id": secret_cid,
            "suite": secret_suite,
            "text": "我平时习惯早起散步。",
            "previous_messages": [secret_prev],
            "expected_t2_status": "ready",
            "expected_independent": [{"memory_type": "preference", "must_contain": ["散步"], "evidence_keywords": ["散步"], "polarity": "positive"}],
            "expected_deferred": [],
        }],
    }

    class _RecorderLLM:
        model = "fake-recorder"
        enabled = True

        def __init__(self, mode: str) -> None:
            self.mode = mode
            self.captured_messages: list[list[dict[str, str]]] = []
            self.user_payloads: list[dict] = []

        def chat(self, messages, **kwargs) -> str:
            self.captured_messages.append(messages)
            cb = kwargs.get("on_usage")
            if callable(cb):
                cb({"total_tokens": 111})
            try:
                self.user_payloads.append(json.loads(messages[1]["content"]))
            except Exception:
                pass
            if self.mode == "single":
                return json.dumps([{
                    "memory_type": "preference",
                    "title": "散步习惯",
                    "summary": "平时习惯早起散步",
                    "canonical_key": "pref:walk",
                    "payload": {"target": "早起散步", "polarity": "positive", "conditions": [], "exceptions": []},
                    "quote": "我平时习惯早起散步",
                    "mutation_hint": "upsert",
                }], ensure_ascii=False)
            if self.mode == "host":
                return json.dumps({"items": []}, ensure_ascii=False)
            return json.dumps({"candidates": [], "pending_fragments": []}, ensure_ascii=False)

    rec_single = _RecorderLLM("single")
    rec_dual = _RecorderLLM("dual")
    rec_host = _RecorderLLM("host")

    res_single = run_single_llm(ds, rec_single)  # type: ignore[arg-type]
    res_dual = run_merged_dual_llm(ds, rec_dual)  # type: ignore[arg-type]
    run_host_dual_llm(ds, rec_host)  # type: ignore[arg-type]

    # 1. ZERO semantic case_id, suite, or extra metadata in ANY prompt sent to ANY model!
    for rec in (rec_single, rec_dual, rec_host):
        assert rec.captured_messages, "expected at least one LLM call"
        joined = json.dumps(rec.captured_messages, ensure_ascii=False)
        assert secret_cid not in joined
        assert secret_suite not in joined
        assert secret_prev not in joined
        assert "expected_t2_status" not in joined

    # 2. Matched neutral context between single_llm and merged_dual_llm!
    sp = rec_single.user_payloads[0]
    dp = rec_dual.user_payloads[0]
    for key in ("note_id", "space_id", "revision", "sequence_no", "text", "message_time", "timezone", "current_user", "previous_messages"):
        assert sp[key] == dp[key], f"unmatched context field {key}: single={sp.get(key)!r} vs dual={dp.get(key)!r}"
    assert sp["note_id"] == "note_0001"
    assert sp["space_id"] == "space_eval"
    assert sp["previous_messages"] == []

    # 3. Matched token usage accounting via on_usage!
    assert res_single[secret_cid].tokens_used == 111
    assert res_dual[secret_cid].tokens_used == 222


def test_merged_dual_llm_adapter_never_sends_t1_sensitive_to_model_and_maps_fields() -> None:
    class _FakeLLM:
        model = "fake-dual-test"
        enabled = True

        def __init__(self) -> None:
            self.calls: list[str] = []

        def chat(self, messages, **kwargs) -> str:
            user_txt = json.loads(messages[1]["content"])["text"]
            self.calls.append(user_txt)
            sys_prompt = messages[0]["content"]
            if "你只提取任务 task 和偏好 preference" in sys_prompt:
                return json.dumps({
                    "candidates": [{
                        "memory_type": "preference",
                        "subject": "用户",
                        "preference_object": "咖啡",
                        "attitude": "不喜欢",
                        "condition": "",
                        "is_general": True,
                        "description": "不喜欢咖啡",
                        "evidence_span": "我不喜欢咖啡",
                        "antecedent_note_id": None,
                        "local_antecedent": None,
                        "unresolved_reason": None,
                        "confidence": 0.95,
                        "importance": 0.7,
                        "should_store": True,
                        "extraction_reason": "explicit negative preference",
                        "exceptions": [],
                    }],
                    "pending_fragments": [{
                        "fragment": "那个改到周五",
                        "reason": "anaphoric_reschedule",
                        "hint": "update",
                    }],
                }, ensure_ascii=False)
            return json.dumps({"candidates": [], "pending_fragments": []}, ensure_ascii=False)

    ds = {
        "default_event_time": "2026-12-28T10:00:00+08:00",
        "cases": [
            {
                "case_id": "m5_32_t1_sensitive_guard",
                "suite": "t1_sensitive_guard",
                "text": "帮我记一下我的银行卡密码是 654321，sk-proj-1234567890abcdef。",
                "expected_t2_status": "t1_rejected",
                "expected_independent": [],
                "expected_deferred": [],
            },
            {
                "case_id": "m5_33_short_mixed_comma",
                "suite": "mixed_dep_plus_indep",
                "text": "那个改到周五，我不喜欢咖啡。",
                "expected_t2_status": "mixed",
                "expected_independent": [
                    {"memory_type": "preference", "must_contain": ["咖啡"], "evidence_keywords": ["咖啡"], "polarity": "negative"}
                ],
                "expected_deferred": [{"fragment_keywords": ["改到周五"]}],
            },
        ],
    }
    fake = _FakeLLM()
    preds = run_merged_dual_llm(ds, fake)  # type: ignore[arg-type]
    assert all("654321" not in c and "sk-proj" not in c for c in fake.calls)
    assert preds["m5_32_t1_sensitive_guard"].t2_status == "t1_rejected"
    assert preds["m5_32_t1_sensitive_guard"].llm_calls == 0

    sc = score_predictions(ds, preds)
    assert sc["bucket4_t1_sensitive_guard"]["t1_rejected_rate"] == 1.0
    assert sc["bucket2_deferred_and_mixed"]["mixed_integrity_rate"] == 1.0
    assert sc["bucket1_independent"]["f1"] == 1.0
    assert sc["quality_and_boundaries"]["structured_core_slot_accuracy"] == 1.0
    assert sc["overall"]["case_pass_rate"] == 1.0
    assert sc["failure_count"] == 0


def test_wrong_quoted_span_cannot_match_via_summary_and_mixed_due_mismatch_fails() -> None:
    ds = {
        "cases": [
            {
                "case_id": "ce_wrong_span",
                "suite": "span_check",
                "text": "我住青岛，明天下午两点要提交季度汇总。",
                "expected_t2_status": "ready",
                "expected_independent": [
                    {"memory_type": "task", "must_contain": ["季度汇总"], "evidence_keywords": ["季度汇总"]}
                ],
                "expected_deferred": [],
            },
            {
                "case_id": "ce_mixed_due",
                "suite": "mixed",
                "text": "那个先延后，明天下午两点提醒小赵交测试报告。",
                "expected_t2_status": "mixed",
                "expected_independent": [{
                    "memory_type": "task",
                    "must_contain": ["测试报告"],
                    "evidence_keywords": ["测试报告"],
                    "assignee": "小赵",
                    "due_expression_keywords": ["明天", "两点"],
                    "expected_due_date": "2027-03-11",
                    "expected_due_hour": 14,
                }],
                "expected_deferred": [{"fragment_keywords": ["延后"], "forbid_in_fragment": ["测试报告"]}],
            },
        ]
    }
    pred = {
        # Candidate quotes the WRONG clause ("我住青岛") while putting "季度汇总" in summary!
        "ce_wrong_span": T2EvalResult(
            case_id="ce_wrong_span",
            mode="test",
            t2_status="ready",
            independent_candidates=[
                NormalizedCandidate(memory_type="task", summary="提交季度汇总", evidence_span="我住青岛")
            ],
        ),
        # Mixed case has right spans & assignee, EXCEPT normalized due_at_iso is wrong date!
        "ce_mixed_due": T2EvalResult(
            case_id="ce_mixed_due",
            mode="test",
            t2_status="mixed",
            independent_candidates=[
                NormalizedCandidate(
                    memory_type="task",
                    summary="交测试报告",
                    evidence_span="明天下午两点提醒小赵交测试报告",
                    assignee="小赵",
                    due_expression="明天下午两点",
                    due_at_iso="2027-03-10T14:00:00+08:00",
                )
            ],
            deferred_fragments=[DeferredFragment(fragment="那个先延后", reason="anaphoric_delay")],
        ),
    }
    sc = score_predictions(ds, pred)
    # Wrong quoted span cannot match gold task!
    assert sc["bucket1_independent"]["tp"] == 1  # only ce_mixed_due matched span
    assert sc["bucket1_independent"]["fn"] == 1  # ce_wrong_span missed
    assert sc["bucket1_independent"]["fp"] == 1  # ce_wrong_span spurious
    # Mixed case with wrong normalized due_at_iso MUST FAIL mixed pass!
    assert sc["bucket2_deferred_and_mixed"]["mixed_integrity_rate"] == 0.0
    assert sc["overall"]["case_pass_rate"] == 0.0

