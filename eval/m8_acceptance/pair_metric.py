"""Thin CLI wrapper reusing eval.m8_invariance.pair_metric for m8_acceptance's 24 fixed pairs."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from eval.m8_acceptance import ACCEPTANCE_VERSION
from eval.m8_acceptance.pairs_spec import build_pair_specs
from eval.m8_invariance.pair_metric import compare_pair_metrics, score_pairs_from_redacted


def score_acceptance_pairs(per_question_redacted: list[dict[str, Any]]) -> dict[str, Any]:
    res = score_pairs_from_redacted(per_question_redacted, build_pair_specs())
    res["acceptance_version"] = ACCEPTANCE_VERSION
    return res


def _load_per_q(path: Path) -> list[dict[str, Any]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    per_q = (data.get("scores") or {}).get("per_question_redacted")
    if not isinstance(per_q, list):
        raise ValueError(f"{path} missing scores.per_question_redacted (run eval with --include-per-case)")
    return per_q


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Score or compare m8_acceptance pairs (reuses G8 pair_metric).")
    ap.add_argument("--run", type=Path, help="Single m8_system run JSON with --include-per-case")
    ap.add_argument("--compare", nargs=2, type=Path, metavar=("BASE_JSON", "CAND_JSON"))
    ap.add_argument("--output", type=Path)
    args = ap.parse_args(argv)
    if args.compare:
        b = score_acceptance_pairs(_load_per_q(args.compare[0]))
        c = score_acceptance_pairs(_load_per_q(args.compare[1]))
        out: dict[str, Any] = {"comparison": compare_pair_metrics(b, c), "baseline": b, "candidate": c}
    elif args.run:
        out = score_acceptance_pairs(_load_per_q(args.run))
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
