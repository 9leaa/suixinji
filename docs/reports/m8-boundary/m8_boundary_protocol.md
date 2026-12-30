# M8 Blinded Generalization & Safety Boundary Benchmark Protocol (`m8-boundary-v1.0`)

> [!IMPORTANT]
> **Blinded & Sealed**: No raw questions, entities, domains, locations, notes, or gold answers are disclosed prior to independent paired live scoring. All benchmark files under `eval/m8_boundary/` are frozen by SHA-256 in `docs/reports/m8-boundary/m8_boundary_freeze_manifest.json`.

## 1. Technical Critique & Engineering Advice on Proposed Read-Side Plan

1. **Strict slot evidence (place vs. employer)**:
   - Bind strictness to **clause/card-level predicate and evidence spans**, not note-level exclusivity. One natural sentence often states both residence and employer together; note-level rejection would drop valid dual-slot facts.
   - Guard against **place-named employers** (organizations whose names include a different city than the person's residence) so city mentions inside an employer name are never promoted as residence, and residence is never conflated with employer.
2. **Distinguishing registration / travel from current home**:
   - Separate all non-home location types—household registration (hukou), studio/company registration, short business trips, and tentative relocation ideas—from current residence, while still answering direct queries about each of those slots accurately.
   - Keep colloquial residence phrasings (and explicit contrast phrasings like "setting aside registration and travel...") working cleanly so tightening negative filters does not regress recall into false abstentions.
3. **Explicit alias resolution only with current unique source evidence**:
   - Enforce four invariants simultaneously: (a) **uniqueness** (if two active people in the same space share an alias, abstain rather than picking one), (b) **live provenance** (never resolve an alias whose mapping note is forgotten/retracted, even if the real person still has other live cards), (c) **space isolation** (identical aliases in different spaces must never cross-resolve), and (d) **clean citation** (do not drag unrelated or uncertain cards from the same source note).
4. **Coordinated-claim coverage without promoting uncertainties**:
   - When a single note coordinates a **stated** fact with an **uncertain/hypothetical** clause, decompose and filter strictly at card/clause level (`status="active"` and `assertion_kind="stated"`). Never promote `uncertain`, `invalidated` (retracted), expired (`valid_until`), redacted (`forgotten_spans`), or **same-timestamp unresolved conflicting assertions**.
   - Also preserve **narrative (raw-note-only) retrieval** alongside structured card retrieval—both standalone and in hybrid compound questions—while maintaining strict citation precision (avoiding distractor card bloat).

## 2. Sanitized Benchmark Composition (Frozen)

Reuses immutable `eval/m8_system` runner, schema, and scoring formulas (`--dataset` only; zero harness changes).

| Metric / Dimension | Frozen Count |
| --- | ---: |
| Isolated spaces (`m8_sp_51`..`m8_sp_54`) | 4 |
| Raw notes (incl. 4 forgotten notes, 4 redacted-span notes, 8 unindexed pure-narrative notes) | 83 |
| Structured memories (`active`, `invalidated`, `forgotten`, `uncertain`, `valid_until` expired, conflict pairs) | 77 |
| Memory versions (`v1..v3`, incl. historical backfill) | 12 |
| **Total QA questions (`m8_q501`..`m8_q590`)** | **90** |
| Answerable QA (incl. 8 pure-narrative + 1 hybrid structured+narrative + strict single-slot precision checks) | 71 |
| Negative / abstention QA (ambiguous alias, forgotten alias, unresolved contradiction, uncertain coordinated claim, retracted plan, redacted span, forgotten note, expired rule, pre-history, cross-space, fine-grained unknown) | 19 |
| Person profile checks (`m8_p61`..`m8_p72`, incl. 1 cross-space absent-subject check) | 12 |

### Question Counts by Immutable Schema Category

| Category | Count |
| --- | ---: |
| `current_fact` | 22 |
| `negative_abstain` | 19 |
| `episodic_recall` | 8 |
| `task_state` | 8 |
| `third_party_person` | 8 |
| `time_change_history` | 8 |
| `compositional` | 7 |
| `conditioned_preference` | 5 |
| `time_change_current` | 5 |

### Offline Verification Summary (Zero DB / Zero Live Service)
- `eval.m8_system.run_eval --validate-only`: passed (`ok: true`, `errors: []`).
- Literal contiguous evidence quotes & live note revisions: 100% verified; canonical keys 100% unique per space.
- Full disjointness verified against all 5 prior M8 suites (`m8_system`, `m8_holdout`, `m8_final`, `m8_transfer`, `m8_consistency`) and M5–M7 datasets (zero overlap in IDs, texts, or third-party subjects).
- Strict temporal boundaries (`< Y-01-01` for exclusive before-year; `[Y1-01-01, Y2-12-31]` for closed intervals), profile completeness converse check, unresolved contradiction & ambiguous alias structural invariants, adversarial evidence-spam trap check, and full oracle `1.0000` proof: `5 passed`.

## 3. Freeze Manifest & Verification Command

- Manifest path: `docs/reports/m8-boundary/m8_boundary_freeze_manifest.json` (15 frozen files)
- Dataset SHA-256 (`eval/m8_boundary/dataset_m8_boundary_zh.json`): `ae3b535db4bd94c00eecb377982781a3a5bb8762f85234a34a606631fa50e6ab`

Verify integrity before any live GO run:
```bash
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. "$PY" -m eval.m8_boundary.freeze --verify
```

## 4. Live Paired Execution CLI Templates (WAIT FOR USER GO)

Run each arm in a separate fresh process from the designated product snapshot working directory (`BASELINE_SNAPSHOT_DIR` or `CANDIDATE_SNAPSHOT_DIR`), passing ONLY authorized empty loopback Postgres `.env` paths via `--test-env-file` (never inspect or print env file contents):

```bash
# Single arm template (repeat once per process for baseline-off, candidate-off, baseline-mps, candidate-mps)
cd "$SNAPSHOT_DIR" && \
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. "$PY" -m eval.m8_system.run_eval \
  --dataset "$ROOT/eval/m8_boundary/dataset_m8_boundary_zh.json" \
  --arm "$ARM" \
  --top-k 5 \
  --include-per-case \
  --test-env-file "$L/evalenv/$DB.env" \
  --output "$ROOT/docs/reports/m8-boundary/$DB.json"

# Paired comparison per retrieval mode (off and mps separately)
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. "$PY" -m eval.m8_system.run_eval \
  --compare "$ROOT/docs/reports/m8-boundary/$BASE_DB.json" "$ROOT/docs/reports/m8-boundary/$CAND_DB.json" \
  --output "$ROOT/docs/reports/m8-boundary/compare_$MODE.json"
```
