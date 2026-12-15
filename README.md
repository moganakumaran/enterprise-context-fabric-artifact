# Enterprise Context Fabric research artifact

This repository accompanies *Enterprise Context Fabric: A Controlled Study of Where Semantic, Identity, and Evidence Checks Belong in Analytical Agent Workflows*, by Mogana Kumaran Sivaraman. It includes the workflow code, frozen cases, model-response caches, recorded traces, and scoring scripts.

| Paper results | Reproduction materials |
| --- | --- |
| Primary workload, ablations, and model comparison | [Frozen protocol](protocol_lock.json), [saved results](results/), and [trace examples](analysis/) |
| Boundary checks and final-gate replay | [Placement study](extensions/v4_placement/README.md) |
| TPC-DS workload, writes, legitimate rebinds, and repair | [TPC-DS experiments](extensions/v5_datasets/) and [post hoc checks](extensions/v7_posthoc/) |
| Mutation controls and second-provider comparison | [Additional experiments](extensions/v8_strengthen/) |
| Figure 2 sensitivity, Table 9a response pairs, and Table 12a recorder test | [Recorder study and replay instructions](extensions/recorder_study/README.md) |

## Replay the primary study

Use Python 3.13 on macOS or Linux. The original client uses POSIX file locking. The [environment record](results/environment.json) lists the package versions.

```sh
git clone https://github.com/moganakumaran/enterprise-context-fabric-artifact.git
cd enterprise-context-fabric-artifact
python3.13 -m venv .venv
.venv/bin/python -m pip install -r requirements-locked.txt
.venv/bin/python -B verify_release.py
.venv/bin/python -B restore_frozen_data.py
.venv/bin/python -B -m unittest discover -s . -p test_artifact.py -v
.venv/bin/python -B verify_results.py
.venv/bin/python -B audit_results.py
```

The release verifier checks the primary artifact inventory. The restoration script verifies and unpacks the prepared SQLite database. Offline replay compares 2,208 workflows with their saved records and requires no model API key. The audit independently recomputes the scores and paired intervals. The extensions have their own protocol locks.

## Verify the TPC-DS results from a clean checkout

From the repository root, use the environment above and run the following commands. The first generation requires the DuckDB TPC-DS extension, which DuckDB downloads if needed.

```sh
.venv/bin/python -m pip install duckdb==2.0.1
.venv/bin/python -B extensions/v5_datasets/prepare_tpcds.py
.venv/bin/python -B extensions/v5_datasets/verify_regenerated.py
```

The offline verifier checks all 118,135 transaction lines, recomputes the reference amounts and row counts for 96 main and 152 legitimate-request cases, and rescores the 1,024 saved legitimate-request runs against the published summary. It checks every file in the two original protocol locks except the SQLite file, whose binary hash can change during regeneration. For that file it compares a SHA-256 digest of all transaction fields used in the study, preserving duplicate lines and excluding the synthetic invoice label assigned by row position. The original experimental locks retain their binary hashes.

## Data and citation

The [data notes](DATA_SOURCE.md) document the UCI Online Retail attribution, transformations, and license. The TPC-DS workload uses a [generation recipe](extensions/v5_datasets/prepare_tpcds.py) and [table checksums](extensions/v5_datasets/tpcds/data/provenance.json). Use the [software citation](CITATION.cff) and record the Git revision used for reproduction.
