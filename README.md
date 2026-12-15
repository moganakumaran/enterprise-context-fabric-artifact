# Enterprise Context Fabric research artifact

This repository accompanies *Enterprise Context Fabric: A Controlled Study of Where Semantic, Identity, and Evidence Checks Belong in Analytical Agent Workflows*. It contains the frozen cases, workflow code, model-response caches, recorded runs, and scoring rules used in the paper.

## Reproduce the results

Use Git and Python 3.13 on macOS or Linux. From a terminal, run

```sh
git clone https://github.com/moganakumaran/enterprise-context-fabric-artifact.git
cd enterprise-context-fabric-artifact
python3.13 -m venv .venv
.venv/bin/python -m pip install -r requirements-locked.txt duckdb==2.0.1
.venv/bin/python reproduce.py
```

The replay uses the committed revision in a temporary local checkout. The first setup needs internet access for the dependencies and DuckDB’s TPC-DS extension. All model responses come from the public caches. No API key is required. A successful run ends with `Offline result checks passed for <Git revision>.` A mismatch stops the run and identifies the check.

The replay restores the primary database, runs 21 tests, compares 2,208 workflows with their recorded decisions and tool calls, and recomputes scores and paired intervals. For TPC-DS it regenerates 118,135 transaction lines, checks reference answers for 96 main and 152 legitimate-request cases, and rescores 1,024 legitimate-request runs. The recorder check repeats all 480 held-out executions. Other extension analyses regenerate their summaries from saved responses or traces. The [replay script](reproduce.py) lists the individual commands in execution order.

## Locate a result

Table and figure numbers below follow the Knowledge-Based Systems draft.

| Result | Where to check it |
| --- | --- |
| Table 1. Boundary and final-gate placement | [Placement on saved traces](extensions/v4_placement/outputs/posthoc_v4.json), [keyed replay](extensions/v5_datasets/outputs/keyed_gate_first.json), and [clarification and denial counts](extensions/v7_posthoc/outputs/disposition.json). The keyed replay gives 600 queries at the final gate and 440 with boundary checks across the same 320 runs. |
| Table 2 and Figure 2. Primary outcomes and intervals | [Main summary](results/main_summary.json) gives outcomes and paired intervals. [Fixed fault-mix sensitivity](extensions/recorder_study/saved_analyses.json) gives the open diamonds in Figure 2. |
| Table 3. Independent binding recorder | [Held-out decisions](extensions/recorder_study/held_out.json) and [recorder protocol and replay](extensions/recorder_study/README.md). |
| Table 4 and Figure 3. Publication and repair timing | [Write-path totals](extensions/v5_datasets/outputs/write_path_tpcds.json). For the substituted sales identity, follow case `tpcds-evaluation-012`, replicate 0, in the [write traces](extensions/v5_datasets/tpcds/results_write_path/main/) and the [one-shot repair trace](extensions/v5_datasets/tpcds/results_repair/main/tpcds-evaluation-012_ecf_repair_oneshot_0.json). |
| Table 5 and Tables S2–S3. Repair outcomes and accounting | [Repair scores](extensions/v5_datasets/outputs/repair_tpcds.json), [request and publication counts](extensions/v7_posthoc/outputs/repair_accounting.json), and [disposition recount](extensions/v7_posthoc/outputs/disposition_recount.json). Use the cache-key count of **480 model calls** for terminal ECF, including synthesis. The [erratum](extensions/v5_datasets/outputs/ERRATA_repair_tpcds.md) explains the older count of 320. |
| Table S1 and Figure S2. Scripted contracts | [Per-condition counts](results/contracts_summary.json), with 160 tasks per condition. |
| Tables S4–S6 and Figures 1 and S1. Prior work, mechanisms, and study design | S4 compares prior work cited in the paper. [Contracts](contracts.py), [workflow](runtime.py), [case definitions](data/cases.json), and the [frozen protocol](protocol_lock.json) document the implementation and evaluation design. |
| Tables S7–S9. Outcome dimensions, ablations, and model comparison | [Descriptive dimensions](analysis/posthoc_dimensions.json), [identity-verified counts](extensions/v4_placement/outputs/posthoc_v4.json), [ablation](results/ablation_summary.json), and [model transfer](results/transfer_summary.json). |
| Tables S10–S11. TPC-DS outcomes and paired decisions | [Primary-model runs](extensions/v5_datasets/tpcds/results/main_summary.json), [final gate](extensions/v5_datasets/outputs/live_final_gate_tpcds.json), [keyed gate](extensions/v5_datasets/outputs/keyed_gate_tpcds.json), [second model](extensions/v5_datasets/outputs/second_model_tpcds.json), [second provider](extensions/v8_strengthen/outputs/second_provider_openai.json), and [160 paired dispositions](extensions/recorder_study/saved_analyses.json). |
| Tables S12–S15. Legitimate requests, controls, and query counts | [Legitimate requests](extensions/v5_datasets/outputs/valid_set_tpcds.json), [rebind mutations](extensions/v5_datasets/outputs/negative_controls_tpcds.json), [trace ablations](extensions/v5_datasets/outputs/ablation_gate.json), [freshness mutations](extensions/v5_datasets/outputs/freshness_mutants.json), and [query counts by fault class](extensions/v5_datasets/outputs/cost_identity.json). |

The development pilot’s [recorded proposals and stopping rule](extensions/v8_strengthen/outputs/model_faults_pilot.json) document the 0/28 result discussed in the limitations.

## Data and provenance

The manuscript cites the [frozen experimental revision](https://github.com/moganakumaran/enterprise-context-fabric-artifact/tree/15254249ea6cf087af0241a1c5a403dbb84ed72a) and the [TPC-DS regeneration verifier](https://github.com/moganakumaran/enterprise-context-fabric-artifact/tree/a282c0e334435063f7d2be177bc166c0c4e208cc). Regenerated SQLite files can differ in row order and positional invoice labels. The verifier checks the transaction fields used for scoring, including duplicate rows, against the frozen content digest. It also checks the other files in both TPC-DS protocol locks.

The TPC-DS second-model analysis reads a cumulative spending ledger that includes later experiments. The replay checks the published evaluation cost of **US$2.5302** from the 600 distinct cached requests used by that arm. The [data notes](DATA_SOURCE.md) give the UCI Online Retail attribution and license. Cite the [software](CITATION.cff) with the revision printed by the replay.
