# Erratum for `repair_tpcds.json` (locked output; not edited)

**D1. Baseline model calls.** In `repair_tpcds.json`, `overall.*.C1_ecf_terminal.M5_model_calls` and `overall.*.C4_shared.M5_model_calls` are 320. That undercounts. `analysis_repair.py` reads `r.get('model_calls', 2)`, and the saved baseline records have no `model_calls` field, so each record counted 2 (domain calls) and synthesis was omitted. The corrected value is **480** for both (160 workflows x 3 calls: 2 domain + 1 synthesis), counted from `model_cache_keys` by `../../v7_posthoc/repair_accounting.py` (`outputs/repair_accounting.json`, `reconcile`).

Not affected: queries, retractions, wrong records, spend, `M5_new_model_calls`, and all repair-row model-call totals (530, 780, 780, 630; 580, 1,080, 1,080, 780).

Which checker covers what: `claim_matrix_v6.py` checks the v6 manuscript against the locked output (it still expects 320 and 109 tests, and passes 140/0). `../../v7_posthoc/consistency_sweep.py` checks the v7 manuscript (480, 113 tests).

See `ECF_Reframed/DISCREPANCIES.md` (D1) and `CHANGES.md`.
