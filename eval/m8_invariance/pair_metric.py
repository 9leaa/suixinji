"""Reproducible pair-level metamorphic metric for m8_invariance (operates on m8_system redacted JSON)."""

from __future__ import annotations

import argparse
from collections import defaultdict
import json
from pathlib import Path
from typing import Any

from eval.m8_invariance import INVARIANCE_VERSION, PAIR_METRIC_VERSION
from eval.m8_invariance.pairs_spec import build_pair_specs
from eval.m8_system.scorer_retrieval import metric_ratio


def score_pairs_from_redacted(
    per_question_redacted: list[dict[str, Any]],
    pairs: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    specs = build_pair_specs() if pairs is None else list(pairs)
    qmap = {str(r["question_id"]): r for r in per_question_redacted}
    paired_qids: set[str] = set()

    both_pass = only_a = only_b = both_fail = unavail = 0
    by_type_counts: dict[str, dict[str, int]] = defaultdict(
        lambda: {"both_pass": 0, "only_a": 0, "only_b": 0, "both_fail": 0, "unavailable": 0}
    )
    per_pair: list[dict[str, Any]] = []

    for p in specs:
        paired_qids.update((p["a_qid"], p["b_qid"]))
        ra, rb = qmap.get(p["a_qid"]), qmap.get(p["b_qid"])
        a_ok = ra is not None and ra.get("qa_status") == "available"
        b_ok = rb is not None and rb.get("qa_status") == "available"
        if not (a_ok and b_ok):
            unavail += 1
            by_type_counts[p["pair_type"]]["unavailable"] += 1
            outcome = "unavailable"
        else:
            pa, pb = bool(ra.get("passed")), bool(rb.get("passed"))
            if pa and pb:
                both_pass += 1
                outcome = "both_pass"
            elif pa and not pb:
                only_a += 1
                outcome = "only_a"
            elif not pa and pb:
                only_b += 1
                outcome = "only_b"
            else:
                both_fail += 1
                outcome = "both_fail"
            by_type_counts[p["pair_type"]][outcome] += 1
        per_pair.append({"pair_id": p["pair_id"], "pair_type": p["pair_type"], "outcome": outcome})

    avail = both_pass + only_a + only_b + both_fail
    by_type = {}
    for ptype, c in sorted(by_type_counts.items()):
        t_avail = c["both_pass"] + c["only_a"] + c["only_b"] + c["both_fail"]
        by_type[ptype] = {
            "joint_pass_rate": metric_ratio(c["both_pass"], t_avail, unavailable=c["unavailable"]),
            "asymmetry_rate": metric_ratio(c["only_a"] + c["only_b"], t_avail, unavailable=c["unavailable"]),
            "counts": dict(c),
        }

    # Standalone balance controls (all questions not in a metamorphic pair)
    bal_pass = bal_avail = bal_unavail = 0
    for qid, r in qmap.items():
        if qid in paired_qids:
            continue
        if r.get("qa_status") == "available":
            bal_avail += 1
            if r.get("passed"):
                bal_pass += 1
        else:
            bal_unavail += 1

    return {
        "invariance_version": INVARIANCE_VERSION,
        "pair_metric_version": PAIR_METRIC_VERSION,
        "pairs_total": len(specs),
        "pair_joint_pass_rate": metric_ratio(both_pass, avail, unavailable=unavail),
        "single_side_asymmetry_rate": metric_ratio(only_a + only_b, avail, unavailable=unavail),
        "counts": {"both_pass": both_pass, "only_a": only_a, "only_b": only_b, "both_fail": both_fail, "unavailable": unavail},
        "by_pair_type": by_type,
        "standalone_balance_pass_rate": metric_ratio(bal_pass, bal_avail, unavailable=bal_unavail),
        "per_pair_redacted": per_pair,
    }


def compare_pair_metrics(base: dict[str, Any], cand: dict[str, Any]) -> dict[str, Any]:
    def _delta(k: str) -> dict[str, Any]:
        bv, cv = base[k].get("value"), cand[k].get("value")
        return {"baseline": base[k], "candidate": cand[k], "delta": round(cv - bv, 4) if bv is not None and cv is not None else None}

    bm = {r["pair_id"]: r["outcome"] for r in base.get("per_pair_redacted") or ()}
    cm = {r["pair_id"]: r["outcome"] for r in cand.get("per_pair_redacted") or ()}
    gained = sorted(pid for pid in bm if bm[pid] != "both_pass" and cm.get(pid) == "both_pass")
    lost = sorted(pid for pid in bm if bm[pid] == "both_pass" and cm.get(pid) != "both_pass")
    return {
        "pair_metric_version": PAIR_METRIC_VERSION,
        "pair_joint_pass_rate": _delta("pair_joint_pass_rate"),
        "single_side_asymmetry_rate": _delta("single_side_asymmetry_rate"),
        "standalone_balance_pass_rate": _delta("standalone_balance_pass_rate"),
        "gained_pairs": gained,
        "lost_pairs": lost,
        "baseline_by_type": {k: v["joint_pass_rate"] for k, v in base["by_pair_type"].items()},
        "candidate_by_type": {k: v["joint_pass_rate"] for k, v in cand["by_pair_type"].items()},
    }


def _load_per_q(path: Path) -> list[dict[str, Any]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    per_q = (data.get("scores") or {}).get("per_question_redacted")
    if not isinstance(per_q, list):
        raise ValueError(f"{path} missing scores.per_question_redacted (run eval with --include-per-case)")
    return per_q


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Score or compare m8_invariance metamorphic pairs.")
    ap.add_argument("--run", type=Path, help="Single m8_system run JSON with --include-per-case")
    ap.add_argument("--compare", nargs=2, type=Path, metavar=("BASE_JSON", "CAND_JSON"))
    ap.add_argument("--output", type=Path)
    args = ap.parse_args(argv)
    if args.compare:
        b = score_pairs_from_redacted(_load_per_q(args.compare[0]))
        c = score_pairs_from_redacted(_load_per_q(args.compare[1]))
        out: dict[str, Any] = {"comparison": compare_pair_metrics(b, c), "baseline": b, "candidate": c}
    elif args.run:
        out = score_pairs_from_redacted(_load_per_q(args.run))
    else:
        ap.error("Provide --run or --compare")
    txt = json.dumps(out, ensure_ascii=False, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(txt + "\n", encoding="utf-8")
    print(txt)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
