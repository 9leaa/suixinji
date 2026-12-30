"""Fixed 32 metamorphic pair specifications (64 paired Qs; 16 standalone balance Qs excluded)."""

from __future__ import annotations

from typing import Any

METAMORPHIC_TYPES = frozenset({
    "intro_clause_invariance",
    "slot_registration_vs_home",
    "clause_split_identifier",
    "similar_object_near_miss",
    "title_vs_name_boundary",
    "pronoun_alias_counterfactual",
    "temporal_state_flip",
    "certainty_conflict_flip",
})


def build_pair_specs() -> list[dict[str, Any]]:
    raw = [
        ("inv_p01", "m8_sp_71", "intro_clause_invariance", "m8_q721", "m8_q722"),
        ("inv_p02", "m8_sp_71", "slot_registration_vs_home", "m8_q723", "m8_q724"),
        ("inv_p03", "m8_sp_71", "clause_split_identifier", "m8_q725", "m8_q726"),
        ("inv_p04", "m8_sp_71", "similar_object_near_miss", "m8_q727", "m8_q728"),
        ("inv_p05", "m8_sp_71", "title_vs_name_boundary", "m8_q729", "m8_q730"),
        ("inv_p06", "m8_sp_71", "pronoun_alias_counterfactual", "m8_q731", "m8_q732"),
        ("inv_p07", "m8_sp_71", "pronoun_alias_counterfactual", "m8_q733", "m8_q734"),
        ("inv_p08", "m8_sp_71", "temporal_state_flip", "m8_q735", "m8_q736"),
        ("inv_p09", "m8_sp_71", "temporal_state_flip", "m8_q737", "m8_q738"),
        ("inv_p10", "m8_sp_71", "certainty_conflict_flip", "m8_q739", "m8_q740"),
        ("inv_p11", "m8_sp_71", "certainty_conflict_flip", "m8_q741", "m8_q742"),
        ("inv_p12", "m8_sp_72", "intro_clause_invariance", "m8_q743", "m8_q744"),
        ("inv_p13", "m8_sp_72", "slot_registration_vs_home", "m8_q745", "m8_q746"),
        ("inv_p14", "m8_sp_72", "clause_split_identifier", "m8_q747", "m8_q748"),
        ("inv_p15", "m8_sp_72", "similar_object_near_miss", "m8_q749", "m8_q750"),
        ("inv_p16", "m8_sp_72", "title_vs_name_boundary", "m8_q751", "m8_q752"),
        ("inv_p17", "m8_sp_72", "title_vs_name_boundary", "m8_q753", "m8_q754"),
        ("inv_p18", "m8_sp_72", "pronoun_alias_counterfactual", "m8_q755", "m8_q756"),
        ("inv_p19", "m8_sp_72", "temporal_state_flip", "m8_q757", "m8_q758"),
        ("inv_p20", "m8_sp_72", "certainty_conflict_flip", "m8_q759", "m8_q760"),
        ("inv_p21", "m8_sp_72", "intro_clause_invariance", "m8_q761", "m8_q762"),
        ("inv_p22", "m8_sp_72", "certainty_conflict_flip", "m8_q763", "m8_q764"),
        ("inv_p23", "m8_sp_73", "intro_clause_invariance", "m8_q765", "m8_q766"),
        ("inv_p24", "m8_sp_73", "slot_registration_vs_home", "m8_q767", "m8_q768"),
        ("inv_p25", "m8_sp_73", "clause_split_identifier", "m8_q769", "m8_q770"),
        ("inv_p26", "m8_sp_73", "similar_object_near_miss", "m8_q771", "m8_q772"),
        ("inv_p27", "m8_sp_73", "title_vs_name_boundary", "m8_q773", "m8_q774"),
        ("inv_p28", "m8_sp_73", "pronoun_alias_counterfactual", "m8_q775", "m8_q776"),
        ("inv_p29", "m8_sp_73", "temporal_state_flip", "m8_q777", "m8_q778"),
        ("inv_p30", "m8_sp_73", "certainty_conflict_flip", "m8_q779", "m8_q780"),
        ("inv_p31", "m8_sp_73", "slot_registration_vs_home", "m8_q781", "m8_q782"),
        ("inv_p32", "m8_sp_73", "similar_object_near_miss", "m8_q783", "m8_q784"),
    ]
    return [
        {"pair_id": pid, "space_id": sid, "pair_type": ptype, "a_qid": a, "b_qid": b}
        for pid, sid, ptype, a, b in raw
    ]
