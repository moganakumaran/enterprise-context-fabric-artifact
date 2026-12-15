# Independent binding recorder and paired analyses

Use the artifact revision cited in the v9.5 manuscript. It includes this directory. Readers using the companion ZIP can also extract it at the root of the earlier checkout `9d524c5f4e717d205531e60d9cb7505d11c391fe`. Run the commands below from the checkout root with Python, NumPy, and jsonschema installed. The recorder experiment needs the prepared TPC-DS database at `extensions/v5_datasets/tpcds/data/transactions.sqlite`. The artifact supplies the generation recipe in `extensions/v5_datasets/prepare_tpcds.py`. The lock verifies the selected transaction rows across regenerated SQLite files. The paired analyses use the saved scores and traces in the pinned checkout and need no database or model access.

```sh
python -B extensions/recorder_study/study.py verify
python -B extensions/recorder_study/saved_analyses.py
```

| Manuscript result | Inputs and output |
|---|---|
| Figure 2, fixed fault mix | First-workload main scores and cases. The intervals and stratum counts are in the case_bootstrap object in saved_analyses.json. |
| Table 9a, paired dispositions | ECF and keyed final gate, primary model, TPC-DS main runs. The stored and recounted matrices and 160 paired records are in saved_analyses.json. |
| Table 12a, binding recorder | PROTOCOL.md and protocol_lock.json define the design and split. held_out.json contains all decisions, recorded events, role evidence, oracle amounts, cell counts and agreement. The summary is computed from the same records on replay. |

The original sequence was development, freeze, evaluate, then verify. The freeze uses the local UTC clock. The study used deterministic roles, a local trusted recorder, and no model calls.
