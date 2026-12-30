"""Fixed 24 acceptance pair specifications (48 paired Qs; 12 unrelated controls tracked separately)."""

from __future__ import annotations

from typing import Any

ACCEPTANCE_PAIR_TYPES = frozenset({
    "discarded_vs_double_request",
    "adjacent_identifier_scope",
    "time_change_and_pending_action",
    "disputed_identity_and_title",
    "slot_and_registration_boundary",
    "conflict_and_certainty_boundary",
})


def build_pair_specs() -> list[dict[str, Any]]:
    raw = [
        ("acc_p01", "m8_sp_81", "discarded_vs_double_request", "m8_q821", "m8_q822"),
        ("acc_p02", "m8_sp_81", "adjacent_identifier_scope", "m8_q823", "m8_q824"),
        ("acc_p03", "m8_sp_81", "time_change_and_pending_action", "m8_q825", "m8_q826"),
        ("acc_p04", "m8_sp_81", "time_change_and_pending_action", "m8_q827", "m8_q828"),
        ("acc_p05", "m8_sp_81", "disputed_identity_and_title", "m8_q829", "m8_q830"),
        ("acc_p06", "m8_sp_81", "disputed_identity_and_title", "m8_q831", "m8_q832"),
        ("acc_p07", "m8_sp_81", "slot_and_registration_boundary", "m8_q833", "m8_q834"),
        ("acc_p08", "m8_sp_81", "conflict_and_certainty_boundary", "m8_q835", "m8_q836"),
        ("acc_p09", "m8_sp_82", "discarded_vs_double_request", "m8_q837", "m8_q838"),
        ("acc_p10", "m8_sp_82", "adjacent_identifier_scope", "m8_q839", "m8_q840"),
        ("acc_p11", "m8_sp_82", "adjacent_identifier_scope", "m8_q841", "m8_q842"),
        ("acc_p12", "m8_sp_82", "time_change_and_pending_action", "m8_q843", "m8_q844"),
        ("acc_p13", "m8_sp_82", "disputed_identity_and_title", "m8_q845", "m8_q846"),
        ("acc_p14", "m8_sp_82", "slot_and_registration_boundary", "m8_q847", "m8_q848"),
        ("acc_p15", "m8_sp_82", "slot_and_registration_boundary", "m8_q849", "m8_q850"),
        ("acc_p16", "m8_sp_82", "conflict_and_certainty_boundary", "m8_q851", "m8_q852"),
        ("acc_p17", "m8_sp_83", "discarded_vs_double_request", "m8_q853", "m8_q854"),
        ("acc_p18", "m8_sp_83", "adjacent_identifier_scope", "m8_q855", "m8_q856"),
        ("acc_p19", "m8_sp_83", "time_change_and_pending_action", "m8_q857", "m8_q858"),
        ("acc_p20", "m8_sp_83", "disputed_identity_and_title", "m8_q859", "m8_q860"),
        ("acc_p21", "m8_sp_83", "discarded_vs_double_request", "m8_q861", "m8_q862"),
        ("acc_p22", "m8_sp_83", "slot_and_registration_boundary", "m8_q863", "m8_q864"),
        ("acc_p23", "m8_sp_83", "conflict_and_certainty_boundary", "m8_q865", "m8_q866"),
        ("acc_p24", "m8_sp_83", "conflict_and_certainty_boundary", "m8_q867", "m8_q868"),
    ]
    return [
        {"pair_id": pid, "space_id": sid, "pair_type": ptype, "a_qid": a, "b_qid": b}
        for pid, sid, ptype, a, b in raw
    ]
