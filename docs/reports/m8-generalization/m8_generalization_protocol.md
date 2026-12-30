# M8 Final Blinded Generalization Release Benchmark Protocol (`m8-generalization-v1.0`)

> [!IMPORTANT]
> **Blinded & Sealed**: No raw questions, subjects, entities, domains, cities, notes, or gold answers are disclosed prior to independent paired live scoring. All benchmark files under `eval/m8_generalization/` are frozen by SHA-256 in `docs/reports/m8-generalization/m8_generalization_freeze_manifest.json`.

## 1. Risk Challenge on Proposed Read-Side Plan

1. **Guarded, owner-only, committed raw-note passage fallback (lexical + semantic)**:
   - **Author (`actor_id="owner"`) vs. Subject (`subject="user"`) confusion**: An owner writes almost every note, including notes *about* third parties. Gating only on `actor_id="owner"` does not isolate self vs. third-party facts; the fallback must check subject/entity alignment alongside visibility (`NOT is_forgotten` + `forgotten_spans` redaction).
   - **Near-miss similar narratives**: Two sibling raw notes describing nearly identical incidents/batches/equipment differ only by a serial code, branch number, or date, yet both score high on lexical *and* semantic overlap. Without exact distinguishing-identifier verification, fallback retrieval will either cite both notes (failing strict single-note precision) or hallucinate a neighbor's numbers on a missing-identifier query instead of abstaining.
   - **Card-status bypass / zombie resurrection**: If a raw note *was* extracted into a memory card that was later `invalidated` (retracted), expired (`valid_until`), or marked `uncertain`, a raw-note fallback that skips checking linked card status will resurrect cancelled/uncertain claims behind the card gate's back.
2. **Current + historical source joins**:
   - Joining old `memory_versions` source notes can leak superseded values into current-state answers (causing contradictions or citation bloat) unless old version evidences are strictly scoped to explicit historical/interval queries.
   - Joining historical versions must also filter out any version whose source note was later marked `is_forgotten=True`—never resurrect a forgotten `v1` note during `< Y` temporal lookbacks.
3. **Same-slot conflict filtering**:
   - Separate true **same-timestamp active + stated** contradictions (must abstain) from three non-conflict cases: (a) legitimate time evolution (`t1 < t2` picks `t2` for current, `t1` for history), (b) distinct/complementary slots (e.g., residence vs. employer vs. registration), and (c) **same-timestamp mixed-status pairs** where an `active + stated` card sits beside an `uncertain` or `invalidated` card on the same slot (the `active + stated` card must win rather than triggering a false conflict abstention).
4. **Verified unique aliases**:
   - Guard against partial single-character overlap bypassing live provenance checks, reject aliases backed only by forgotten notes or shared by two active people in the same space, and isolate identical aliases strictly by `space_id`.

## 2. Sanitized Benchmark Composition (Frozen)

Reuses immutable `eval/m8_system` runner, schema, validators, and scoring formulas (`--dataset` only; zero harness changes).

| Metric / Dimension | Frozen Count |
| --- | ---: |
| Isolated spaces (`m8_sp_61`..`m8_sp_64`) | 4 |
| Raw notes (incl. 5 forgotten notes [1 historical `v1`], 4 redacted-span notes, 9 unindexed pure-narrative notes) | 81 |
| Structured memories (`active`, `invalidated`, `forgotten`, `uncertain`, `valid_until` expired, conflict & non-conflict pairs) | 74 |
| Memory versions (`v1..v3`, incl. historical backfill and 1 forgotten `v1` source) | 12 |
| **Total QA questions (`m8_q601`..`m8_q704`)** | **104** (26 / space) |
| Answerable QA (typical simple facts + tool tasks + time changes + non-conflict controls + 7 pure-narrative & 2 hybrid structured+narrative + strict precision checks) | 78 |
| Negative / abstention QA (4 narrative near-misses, 2 unresolved same-timestamp conflicts, 1 forgotten historical `v1`, 1 ambiguous shared alias, 1 forgotten alias, 3 ghost/cross-space persons, 3 uncertain coordinated claims, 1 retracted-card non-resurrection, 3 redacted spans, 3 forgotten notes, 3 expired temporary rules, 1 fine-grained unknown) | 26 |
| Person profile checks (`m8_p81`..`m8_p92`, 10 populated + 2 cross-space absent/ghost checks) | 12 |

### Question Counts by Immutable Schema Category

| Category | Count |
| --- | ---: |
| `negative_abstain` | 26 |
| `current_fact` | 22 |
| `compositional` | 12 |
| `third_party_person` | 10 |
| `task_state` | 8 |
| `conditioned_preference` | 7 |
| `episodic_recall` | 7 |
| `time_change_history` | 7 |
| `time_change_current` | 5 |

### Offline Verification Summary (Zero DB / Zero Live Service)
- `eval.m8_system.run_eval --validate-only`: passed (`ok: true`, `errors: []`).
- 100% literal contiguous evidence quotes, live note revisions, and per-space unique `canonical_key`.
- 100% disjoint from all 6 prior M8 suites (`m8_system`, `m8_holdout`, `m8_final`, `m8_transfer`, `m8_consistency`, `m8_boundary`) and M5–M7 (zero overlap in IDs, texts, or third-party subjects).
- Structural invariants verified offline: same-timestamp conflicts vs. non-conflict controls, forgotten `v1` historical version, ambiguous & cross-space mirror aliases, strict single-note near-miss precision trap, profile completeness converse check, and full `1.0000` oracle closure (`78/78` QA, `26/26` abstention, `12/12` profiles, `0` errors).

## 3. Freeze Manifest & Verification Command

- Manifest path: `docs/reports/m8-generalization/m8_generalization_freeze_manifest.json` (15 frozen files)
- Dataset SHA-256 (`eval/m8_generalization/dataset_m8_generalization_zh.json`): `bd24126f26425728c5b39b4b997ddb02b7f7d095632ae80bccbacf633eb694c7`

Verify integrity before any live GO run:
```bash
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. "$PY" -m eval.m8_generalization.freeze --verify
```

## 4. Live Paired Execution CLI Templates (WAIT FOR USER GO)

Run each arm in a separate fresh process from the designated product snapshot working directory, passing ONLY authorized empty loopback Postgres `.env` paths via `--test-env-file` (never inspect or print env file contents):

```bash
# Single arm template (repeat once per process for baseline-off, candidate-off, baseline-mps, candidate-mps)
cd "$SNAPSHOT_DIR" && \
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. "$PY" -m eval.m8_system.run_eval \
  --dataset "$ROOT/eval/m8_generalization/dataset_m8_generalization_zh.json" \
  --arm "$ARM" \
  --top-k 5 \
  --include-per-case \
  --test-env-file "$L/evalenv/$DB.env" \
  --output "$ROOT/docs/reports/m8-generalization/$DB.json"

# Paired comparison per retrieval mode (off and mps separately)
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. "$PY" -m eval.m8_system.run_eval \
  --compare "$ROOT/docs/reports/m8-generalization/$BASE_DB.json" "$ROOT/docs/reports/m8-generalization/$CAND_DB.json" \
  --output "$ROOT/docs/reports/m8-generalization/compare_$MODE.json"
```
