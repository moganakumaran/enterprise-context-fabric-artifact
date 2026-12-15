# Independent binding recorder and paired analyses

Table 3 reports the held-out recorder experiment. Figure 2 and Table S11 use the paired analyses. The [repository replay](../../README.md#reproduce-the-results) runs both. To run just these checks, install the dependencies in the root README and execute the following commands from the repository root.

```sh
.venv/bin/python -B extensions/v5_datasets/prepare_tpcds.py
.venv/bin/python -B extensions/recorder_study/study.py verify
.venv/bin/python -B extensions/recorder_study/saved_analyses.py
git diff --exit-code HEAD -- extensions/recorder_study/saved_analyses.json
```

| Result | Inputs and output |
| --- | --- |
| Table 3. Binding recorder | The [protocol](PROTOCOL.md) and [lock](protocol_lock.json) fix the design and split. Replay checks all 480 held-out executions against [held_out.json](held_out.json), including decisions, recorded events, and reference amounts. |
| Figure 2. Fixed fault mix | The paired analysis reads the first-workload scores and cases. The `case_bootstrap` object in [saved_analyses.json](saved_analyses.json) gives intervals and stratum counts. |
| Table S11. Paired dispositions | The `dispositions` object in [saved_analyses.json](saved_analyses.json) contains stored and recounted decision matrices and the 160 paired TPC-DS runs behind them. |

The recorder uses deterministic roles and a local trusted recorder. The paired analyses need only the saved scores and traces. In the earlier v9.5 paper, Tables S11 and 3 were Tables 9a and 12a, respectively. Readers using its standalone companion ZIP can extract it at the root of [the companion’s base revision](https://github.com/moganakumaran/enterprise-context-fabric-artifact/tree/9d524c5f4e717d205531e60d9cb7505d11c391fe).
