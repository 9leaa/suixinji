"""Frozen 48 fixed diagnostic pairs for m8_consistency (must succeed jointly)."""

from __future__ import annotations

from typing import Any

PAIR_TYPES = frozenset(
    {
        "paraphrase_invariance",
        "counterfactual_subject_swap",
        "known_vs_unknown_granularity",
        "temporal_current_vs_history",
        "condition_default_vs_exception",
        "true_vs_false_scalar",
        "mixed_clause_compositional_vs_atomic",
    }
)


def build_pair_specs() -> list[dict[str, Any]]:
    raw = [
        # Space 41 (11 pairs)
        ("cp01", "paraphrase_invariance", "m8_q401", "m8_q402"),
        ("cp02", "temporal_current_vs_history", "m8_q403", "m8_q404"),
        ("cp03", "temporal_current_vs_history", "m8_q405", "m8_q406"),
        ("cp04", "condition_default_vs_exception", "m8_q407", "m8_q408"),
        ("cp05", "counterfactual_subject_swap", "m8_q409", "m8_q410"),
        ("cp06", "known_vs_unknown_granularity", "m8_q411", "m8_q412"),
        ("cp07", "known_vs_unknown_granularity", "m8_q413", "m8_q414"),
        ("cp08", "true_vs_false_scalar", "m8_q415", "m8_q416"),
        ("cp09", "mixed_clause_compositional_vs_atomic", "m8_q417", "m8_q418"),
        ("cp10", "paraphrase_invariance", "m8_q419", "m8_q420"),
        ("cp11", "known_vs_unknown_granularity", "m8_q421", "m8_q422"),
        # Space 42 (11 pairs)
        ("cp12", "paraphrase_invariance", "m8_q423", "m8_q424"),
        ("cp13", "temporal_current_vs_history", "m8_q425", "m8_q426"),
        ("cp14", "temporal_current_vs_history", "m8_q427", "m8_q428"),
        ("cp15", "counterfactual_subject_swap", "m8_q429", "m8_q430"),
        ("cp16", "counterfactual_subject_swap", "m8_q431", "m8_q432"),
        ("cp17", "condition_default_vs_exception", "m8_q433", "m8_q434"),
        ("cp18", "known_vs_unknown_granularity", "m8_q435", "m8_q436"),
        ("cp19", "known_vs_unknown_granularity", "m8_q437", "m8_q438"),
        ("cp20", "true_vs_false_scalar", "m8_q439", "m8_q440"),
        ("cp21", "mixed_clause_compositional_vs_atomic", "m8_q441", "m8_q442"),
        ("cp22", "known_vs_unknown_granularity", "m8_q443", "m8_q444"),
        # Space 43 (11 pairs)
        ("cp23", "paraphrase_invariance", "m8_q445", "m8_q446"),
        ("cp24", "temporal_current_vs_history", "m8_q447", "m8_q448"),
        ("cp25", "temporal_current_vs_history", "m8_q449", "m8_q450"),
        ("cp26", "counterfactual_subject_swap", "m8_q451", "m8_q452"),
        ("cp27", "counterfactual_subject_swap", "m8_q453", "m8_q454"),
        ("cp28", "condition_default_vs_exception", "m8_q455", "m8_q456"),
        ("cp29", "paraphrase_invariance", "m8_q457", "m8_q458"),
        ("cp30", "known_vs_unknown_granularity", "m8_q459", "m8_q460"),
        ("cp31", "true_vs_false_scalar", "m8_q461", "m8_q462"),
        ("cp32", "mixed_clause_compositional_vs_atomic", "m8_q463", "m8_q464"),
        ("cp33", "known_vs_unknown_granularity", "m8_q465", "m8_q466"),
        # Space 44 (11 pairs)
        ("cp34", "paraphrase_invariance", "m8_q467", "m8_q468"),
        ("cp35", "temporal_current_vs_history", "m8_q469", "m8_q470"),
        ("cp36", "temporal_current_vs_history", "m8_q471", "m8_q472"),
        ("cp37", "condition_default_vs_exception", "m8_q473", "m8_q474"),
        ("cp38", "condition_default_vs_exception", "m8_q475", "m8_q476"),
        ("cp39", "counterfactual_subject_swap", "m8_q477", "m8_q478"),
        ("cp40", "known_vs_unknown_granularity", "m8_q479", "m8_q480"),
        ("cp41", "known_vs_unknown_granularity", "m8_q481", "m8_q482"),
        ("cp42", "true_vs_false_scalar", "m8_q483", "m8_q484"),
        ("cp43", "mixed_clause_compositional_vs_atomic", "m8_q485", "m8_q486"),
        ("cp44", "known_vs_unknown_granularity", "m8_q487", "m8_q488"),
        # Extra cross-space compositional & control pairs (4 pairs)
        ("cp45", "known_vs_unknown_granularity", "m8_q489", "m8_q490"),
        ("cp46", "known_vs_unknown_granularity", "m8_q491", "m8_q492"),
        ("cp47", "mixed_clause_compositional_vs_atomic", "m8_q493", "m8_q494"),
        ("cp48", "known_vs_unknown_granularity", "m8_q495", "m8_q496"),
    ]
    return [{"pair_id": pid, "pair_type": ptype, "a_qid": a, "b_qid": b} for pid, ptype, a, b in raw]
