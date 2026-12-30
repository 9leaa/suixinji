"""Separate offline pair-level consistency diagnostic over unchanged m8_system run_eval JSON outputs.

Reads `scores.per_question_redacted` (requires `--include-per-case` on the unchanged runner)
and scores the 48 pre-registered fixed pairs that must succeed jointly. Never touches
`eval/m8_system` primary formulas and never outputs raw question text or gold answers.
"""

from __future__ import annotations

import argparse
from collections import defaultdict
import json
from pathlib import Path
from typing import Any

from eval.m8_consistency import PAIR_DIAGNOSTIC_VERSION
from eval.m8_consistency.pairs_spec import build_pair_specs
from eval.m8_system.scorer_retrieval import metric_ratio


def score_pairs_from_redacted(per_question: list[dict[str, Any]], pairs: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    specs = pairs if pairs is not None else build_pair_specs()
    qmap = {str(x["question_id"]): x for x in per_question}

    both_pass = only_a = only_b = both_fail = unavail = 0
    by_type: dict[str, dict[str, int]] = defaultdict(lambda: {"both_pass": 0, "only_a": 0, "only_b": 0, "both_fail": 0, "unavail": 0})
    per_pair: list[dict[str, Any]] = []

    for p in specs:
        pid, ptype, a_id, b_id = p["pair_id"], p["pair_type"], p["a_qid"], p["b_qid"]
        qa, qb = qmap.get(a_id), qmap.get(b_id)
        if not qa or not qb or qa.get("qa_status") != "available" or qb.get("qa_status") != "available":
            unavail += 1
            by_type[ptype]["unavail"] += 1
            per_pair.append({"pair_id": pid, "pair_type": ptype, "status": "unavailable"})
            continue

        pa, pb = bool(qa.get("passed")), bool(qb.get("passed"))
        if pa and pb:
            outcome = "both_pass"
            both_pass += 1
        elif pa and not pb:
            outcome = "only_a"
            only_a += 1
        elif not pa and pb:
            outcome = "only_b"
            only_b += 1
        else:
            outcome = "both_fail"
            both_fail += 1
        by_type[ptype][outcome] += 1
        per_pair.append({"pair_id": pid, "pair_type": ptype, "status": "available", "outcome": outcome, "a_qid": a_id, "b_qid": b_id})

    den = both_pass + only_a + only_b + both_fail
    asym = only_a + only_b
    return {
        "pair_diagnostic_version": PAIR_DIAGNOSTIC_VERSION,
        "total_pairs": len(specs),
        "pair_joint_pass_rate": metric_ratio(both_pass, den, unavailable=unavail),
        "single_side_asymmetry_rate": metric_ratio(asym, den, unavailable=unavail),
        "counts": {
            "both_pass": both_pass,
            "only_a": only_a,
            "only_b": only_b,
            "both_fail": both_fail,
            "unavailable": unavail,
        },
        "by_pair_type": {
            pt: {
                "total": st["both_pass"] + st["only_a"] + st["only_b"] + st["both_fail"] + st["unavail"],
                "joint_pass_rate": metric_ratio(st["both_pass"], st["both_pass"] + st["only_a"] + st["only_b"] + st["both_fail"], unavailable=st["unavail"]),
                "single_side_asymmetry_rate": metric_ratio(st["only_a"] + st["only_b"], st["both_pass"] + st["only_a"] + st["only_b"] + st["both_fail"], unavailable=st["unavail"]),
                "counts": st,
            }
            for pt, st in sorted(by_type.items())
        },
        "per_pair_redacted": per_pair,
    }


def score_run_json(path: Path) -> dict[str, Any]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    scores = raw.get("scores", raw)
    pq = scores.get("per_question_redacted")
    if not isinstance(pq, list):
        raise ValueError("Input JSON missing scores.per_question_redacted (run with --include-per-case).")
    return score_pairs_from_redacted(pq)


def compare_pair_diagnostics(base: dict[str, Any], cand: dict[str, Any]) -> dict[str, Any]:
    bv, cv = base["pair_joint_pass_rate"]["value"], cand["pair_joint_pass_rate"]["value"]
    ba, ca = base["single_side_asymmetry_rate"]["value"], cand["single_side_asymmetry_rate"]["value"]
    b_map = {x["pair_id"]: x for x in base["per_pair_redacted"]}
    c_map = {x["pair_id"]: x for x in cand["per_pair_redacted"]}
    gained = [pid for pid in c_map if b_map[pid].get("outcome") != "both_pass" and c_map[pid].get("outcome") == "both_pass"]
    regressed = [pid for pid in c_map if b_map[pid].get("outcome") == "both_pass" and c_map[pid].get("outcome") != "both_pass"]
    return {
        "pair_diagnostic_version": PAIR_DIAGNOSTIC_VERSION,
        "pair_joint_pass_rate": {"baseline": base["pair_joint_pass_rate"], "candidate": cand["pair_joint_pass_rate"], "delta": round(cv - bv, 4) if (bv is not None and cv is not None) else None},
        "single_side_asymmetry_rate": {"baseline": base["single_side_asymmetry_rate"], "candidate": cand["single_side_asymmetry_rate"], "delta": round(ca - ba, 4) if (ba is not None and ca is not None) else None},
        "by_pair_type": {
            pt: {
                "baseline": base["by_pair_type"][pt]["joint_pass_rate"],
                "candidate": cand["by_pair_type"][pt]["joint_pass_rate"],
            }
            for pt in sorted(cand["by_pair_type"])
        },
        "gained_pairs": gained,
        "regressed_pairs": regressed,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Score or compare fixed consistency pairs from m8_system run_eval outputs.")
    parser.add_argument("--input", type=Path, default=None, help="Single run_eval JSON output")
    parser.add_argument("--compare", nargs=2, metavar=("BASE_JSON", "CAND_JSON"), default=None)
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args(argv)

    if args.compare:
        res = compare_pair_diagnostics(score_run_json(Path(args.compare[0])), score_run_json(Path(args.compare[1])))
    elif args.input:
        res = score_run_json(args.input)
    else:
        raise SystemExit("Pass --input JSON or --compare BASE_JSON CAND_JSON")

    text_out = json.dumps(res, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text_out, encoding="utf-8")
    print(text_out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
