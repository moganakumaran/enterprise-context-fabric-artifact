# Anonymous research artifact for governed enterprise context evaluation

Author and repository-owner metadata are withheld during double-anonymous review.

This repository contains the executable research artifact for Enterprise Context Fabric (ECF): bounded sales and returns agents, context and evidence checks, a frozen benchmark, recorded model responses, and evaluation results. The evaluation is a controlled laboratory study with injected integration faults. It does not establish production effectiveness.

## Reproduce without model calls

Use Python 3.13 on macOS or Linux; the frozen client uses POSIX file locking. The recorded environment is in [`results/environment.json`](results/environment.json).

```sh
git clone <ANONYMOUS_REPOSITORY_URL>
cd <ANONYMOUS_REPOSITORY_DIRECTORY>
python3.13 -m venv .venv
.venv/bin/python -m pip install -r requirements-locked.txt
.venv/bin/python -B verify_release.py
.venv/bin/python -B restore_frozen_data.py
.venv/bin/python -B -m unittest discover -s . -p test_artifact.py -v
.venv/bin/python -B verify_results.py
.venv/bin/python -B audit_results.py
```

Dependency installation uses the network. The verification, restoration, tests, and replay commands use local files and require no API key. `verify_results.py` explicitly uses offline mode: a missing model response fails instead of making a paid request. It replays 2,208 saved workflows and compares semantic outputs, proposals, context, evidence, events, tool counts, and cache keys. Timing and cache-hit fields are excluded. The initial development pilots remain available as historical observations; they are not replayed under the final prompts.

`restore_frozen_data.py` verifies the compressed snapshot and restores the exact SQLite file required by `protocol_lock.json`. It refuses to replace a different existing database. `audit_results.py` independently recomputes the saved scores, summaries, and paired confidence intervals without changing the observations. Run `make_figures.py` to generate plots in `figures/`.

## Contents

| Path | Purpose |
| --- | --- |
| `agents.py`, `sales_agent.py`, `returns_agent.py` | Frozen role prompts and synthesis |
| `contracts.py`, `runtime.py`, `*.schema.json` | Context transitions, bounded queries, authorization and evidence checks |
| `run.py`, `client.py`, `evaluate.py` | Frozen orchestration, cached model access, scoring and analysis |
| `protocol_lock.json` | Hashes recorded before held-out inference |
| `data/` | Prepared compressed database, cases, independent oracle and provenance |
| `cache/` | 2,834 recorded model request/response pairs |
| `results/` | Workflow traces, scores, summaries, development history and spending ledger |
| `analysis/` | Post hoc descriptive outcome dimensions and trace examples |
| `release_validation.json`, `RELEASE_MANIFEST.json` | Publication checks and file integrity inventory |

The release preserves the frozen experiment files. Its plotting helper differs from the local experiment copy only in writing figures inside this repository. The restoration, audit, and release-verification helpers were added after the experiment; they do not change its protocol or observations.

## Design and interpretation

The workload has 32 development cases and 160 held-out cases, split equally between synthetic and public-data cases across eight fault families. Main evaluation: 160 cases × three conditions × two repetitions = 960 workflows. Ablations use 32 cases in four configurations (128 workflows); transfer uses 32 cases in two configurations (64). Another 960 scripted workflows exercise the contracts and are not LLM performance measurements.

Matched conditions share identical domain proposals. Repetition indices identify separate API requests, not random seeds. Paired bootstrap intervals resample cases while keeping repetitions together. Source-specific summaries accompany pooled results.

In the main evaluation, ECF produced 80 supported completions out of 280 eligible workflows and zero unsupported answers out of 320 workflows. Shared services produced 100/280 supported completions and 59/320 unsupported answers. This is a tradeoff between withholding answers and completing tasks. The composite unsupported outcome includes violating required ambiguity clarification: 20 of the 59 shared-service answers had correct numbers and evidence but should have requested clarification. Faults, identities and policy assignments are simulated. Basic out-of-band authorization is retained in every condition.

## Data provenance

The public transaction source is D. Chen (2015), *Online Retail*, UCI Machine Learning Repository, DOI [10.24432/C5BW33](https://doi.org/10.24432/C5BW33), under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). See [`DATA_SOURCE.md`](DATA_SOURCE.md) and [`data/provenance.json`](data/provenance.json) for attribution and transformations. Customer IDs are omitted from the prepared database. Identity, authorization and fault fixtures are synthetic, including those applied to UCI transactions. Negative merchandise lines do not establish settled refunds.

`prepare_data.py` documents preprocessing and oracle construction. Rebuilding from the original archive is a separate operation that can replace prepared files; use the compressed snapshot for exact reproduction of this frozen release.

## Recorded model spending

The ledger records **US$3.749382** for **2,834 successful requests**, under the experiment's US$15 maximum. Replaying the recorded responses adds no inference charges. Per-workflow actual spend depends on which workflow first populated a shared cache; it is not a valid cost comparison between conditions. Cached request times likewise do not provide independent per-condition latency comparisons.

The recorded models and historical prices are pinned in `client.py`. A new live experiment requires current provider access and an `ANTHROPIC_API_KEY` environment variable. Run any new experiment in a separately identified copy so new observations are not mixed with this release. The client enforces both stage budgets and a US$15 aggregate reservation limit. Historical prices are not a promise of current provider billing.

## Citation

During double-anonymous review, cite this artifact as “Anonymous Authors, Anonymous research artifact for governed enterprise context evaluation.” Author and archival repository metadata can be restored after review. This release does not imply an archival DOI or manuscript acceptance.
