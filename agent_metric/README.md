# Generalized risk for unsupported agent answers

**Agent metric v1.0.0** · [Mogana Kumaran Sivaraman](https://github.com/moganakumaran)

How often does an analytical agent release an answer that fails a required check? This offline scorer measures unsupported releases per scheduled run. It also reports coverage, error among released answers and completion on eligible requests. The original study evaluator and all study inputs remain unchanged.

## Run the scorer

Use Python 3.10 or later. From the top level of this version of the repository, run the following commands. The standard library is sufficient. Scoring reads the archived JSON files and makes no network or model calls.

```sh
python3 -B agent_metric/score.py --version
python3 -B agent_metric/score.py .
python3 -B agent_metric/verify.py .
python3 -B -m unittest discover -s agent_metric -v
```

Add `--rows` to the scoring command for each run's outcome and first failure reason. Run `python3 -B agent_metric/verify.py . --intervals` to repeat the six paired confidence intervals with NumPy. The optional check draws 10,000 bootstrap samples of tasks and keeps the two repetitions together. The release was tested with Python 3.12 and NumPy 2.3.5.

The verifier checks the original manifest, 967 input files, all 960 recorded runs, 17,280 saved fields and 495 aggregate values. It accepts the original [study inventory](https://github.com/moganakumaran/enterprise-context-fabric-artifact/tree/15254249ea6cf087af0241a1c5a403dbb84ed72a) and the [updated inventory](https://github.com/moganakumaran/enterprise-context-fabric-artifact/tree/0fde22340fbe4560cf9abe2e0a4250f13646840f). The inputs it uses are identical across the two inventories. Use the score command to evaluate a different set of compatible records.

## Definition

At a fixed policy, count one final decision for each scheduled run. An answer with a warning is still a release. Internal retries do not add runs. Clarification, denial and unavailability are recorded non-releases.

- Set A to one for a release and zero otherwise.
- Set S to one exactly when the answer is released, eligible, numerically correct and supported by the required evidence. Set S to zero otherwise.
- Average `A * (1 - S)` over all scheduled runs in one condition. This applies [Traub et al., equation (3)](https://proceedings.neurips.cc/paper_files/paper/2024/file/047c84ec50bd8ea29349b996fc64af4b-Paper-Conference.pdf#page=4) to a binary answer-support check.

A missing or duplicate run, an unexpected run or an unrecognized decision prevents a valid rate. The command exits with status 2 and prints the reason on standard error. A recorded release with missing evidence counts as unsupported.

In this retail study, the reference determines whether an answer is permitted and unambiguous. Both integer amounts must match. The two citations must resolve to distinct registered results for sales and returns. The scorer checks the producer, query, source, product, reporting scope, metric, currency, amount, successful status and matching extraction ages between zero and one day inclusive. An evidence ledger may retain earlier retry results.

## Reproduced results

| Condition | Unsupported / scheduled | Released / scheduled | Unsupported / released | Supported / eligible |
| --- | ---: | ---: | ---: | ---: |
| Local | 59/320 | 159/320 | 59/159 | 100/280 |
| Shared services | 59/320 | 159/320 | 59/159 | 100/280 |
| Boundary checks | 0/320 | 80/320 | 0/80 | 80/280 |

The same 59 failures occurred on 18.44% of scheduled runs and 37.11% of released answers under shared services. Among them, 20 requests needed clarification, 23 eligible answers failed the numerical check, and 16 had the correct amounts but cited an unregistered result. See [one recorded example](../results/main/synthetic-evaluation-030_shared_0.json).

A system that withholds everything has zero coverage and zero unsupported releases per run. Its conditional error is undefined. The scorer returns JSON null for that rate, and for completion if no requests are eligible. Report requester identity changes and unauthorized tool use separately.

## Scope and data

These are controlled benchmark results with deliberately introduced faults. They do not estimate field incidence. The scorer relies on trusted cases, reference answers, event logs and terminal decisions. It scores the existing records without rerunning the agents. The first failure reason is diagnostic. Additional checks may also have failed.

See the [study protocol](../protocol_lock.json), [saved scores](../results/main_scores.json), [summary](../results/main_summary.json) and [data attribution](../DATA_SOURCE.md). Cite the [research artifact](../CITATION.cff) and D. Chen's [Online Retail dataset](https://doi.org/10.24432/C5BW33) when using the corresponding data.
