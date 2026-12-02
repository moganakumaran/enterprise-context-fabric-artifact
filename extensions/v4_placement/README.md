# Extension v4_placement — post hoc analyses for the v4 manuscript

Everything here was added **after** the frozen experiment (artifact HEAD `05ca839`). None of it changes frozen files, observations, prompts, protocol hashes, or the spending ledger, and none of it issues model requests.

| File | What it is |
| --- | --- |
| `BASELINE.json` | Git HEAD and sha256 of frozen files, recorded before any revision work |
| `final_gate.py` | Final-only release gate (post hoc, trace-level comparator). Reuses the frozen predicates `contracts.resolve`, `validate_transition`, and `proposal_errors`. It reads no oracle, task binding, fault family, or variant |
| `analysis.py` | Recomputes frozen endpoints, adds the identity-conjoined endpoint, partitions the release difference, applies the gate to main and transfer traces, and breaks queries down by family |
| `claim_matrix.py` | Recomputes every numerical manuscript claim from raw records and writes `outputs/claim_matrix.csv` (72 claims, 0 mismatches) |
| `test_v4_extension.py` | 29 **development** tests (not held-out): gate on valid and faulted traces, valid/faulted interface pairs, and one `expectedFailure` recording a defect |
| `RELATED_WORK_VERIFICATION.md` | Primary-source check of refs [1]–[23] and of the SOCA author guidelines (accessed 2026-12-01) |
| `outputs/posthoc_v4.json`, `outputs/claim_matrix.csv` | Generated outputs |

## Reproduce (offline)

```sh
python -B restore_frozen_data.py                      # once, from the artifact root
python -B extensions/v4_placement/analysis.py
python -B extensions/v4_placement/claim_matrix.py     # also runs the extension tests
python -B -m unittest discover -s extensions/v4_placement -p 'test_v4_extension.py' -v
```

## Results (all post hoc)

- **Identity-conjoined completion:** 80/280 for local, shared, and ECF. Paired ECF − shared = 0.0 pp, CI [0.0, 0.0].
- **Release partition (shared vs ECF):** 39 evidence/reference failures, 20 ambiguity-policy violations, and 20 identity-drift supported calculations. There are 0 ECF-only releases.
- **Final-only gate on shared traces:** 80 released, 80/280 supported, 0/320 unsupported, 640 queries. It releases the same answers as ECF on 320/320 main task-repetitions and on 32/32 transfer observations. The gate on local traces gives the same totals.
- **Queries ECF avoids (200):** 160 come from early rejection (entity 60, metric 40, scope 40, delegation 20) and 40 from read deduplication in the replay family.

## What this does *not* show

- The gate is **not** a live condition, and it supports no latency or cost claim.
- It was written after the results were seen and reuses ECF's own predicates, so its agreement with ECF is partly by construction.

## Finding

`ToolSession.memo` is keyed only by the idempotency key. A reused key with different arguments therefore returns the earlier result. The frozen ECF path cannot reach this, because the key is per case and role and the proposal check runs before execution. The finding is reported, and the frozen code is not modified.
