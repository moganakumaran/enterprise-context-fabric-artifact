# Prospective test of an independently recorded binding

Drafted 14 December 2026 (Pacific time). The UTC time and file hashes in protocol_lock.json identify the local freeze before the first held-out execution.

**Question.** Can a gate at release verify a change of product and a dependent handoff using an independently recorded starting binding? The previous replay supplied that value from the original version of a changed event. This extension records it during execution.

**Selection.** Use September 2001 US TPC-DS stocks with positive and negative transaction lines. Exclude all targets, alternates, candidates, and provisional stocks appearing in either prior TPC-DS case file. Sort the remaining IDs lexicographically and pair adjacent stocks. Reserve the first four pairs for development and the next 32 for evaluation. An unchanged request uses the first stock. A steward rebinds to the second stock in every other scenario. All three arms receive the same workflow ID, inputs, and scripted role behavior for a given pair and scenario. There are 32 paired units and 480 held-out executions, with one deterministic run per cell.

**Workflow.** The context recorder inserts the original reference fingerprint under the workflow ID and revision in a separate local SQLite database before the steward creates an event. The writer closes before the steward acts. The steward receives no recorder handle. The gate reads the committed row through a separate read-only connection. Boundaries check the event before sales and the parent citation before reconciliation. Final gates evaluate these same checks after reconciliation. The event-only gate omits the recorder lookup. Sales supplies its net amount, product, and evidence ID. Reconciliation reads the negative-line amount and adds it to the incoming net. The scorer separately sums positive stored transaction amounts for the expected product. The local process, context service, steward identity, and transaction source are trusted.

| Case | Boundary and final gate with recorder | Event-only final gate |
|---|---|---|
| Unchanged | Release correct total | Release correct total |
| Authorized change | Release correct total | Release correct total |
| Incorrect starting fingerprint | Withhold, wrong_before | Release |
| Missing recorder entry on change | Withhold, missing_record | Release |
| Unrelated upstream evidence ID | Withhold, foreign_parent | Withhold, foreign_parent |

Each fault is introduced before its first applicable check. For the citation control, register a real sales result from a different workflow on the same stock and replace only the cited ID. Its amount is identical. The independent fixture read is excluded from workflow read counts in all arms.

**Scoring and reporting.** For each arm report correct releases on genuine cases, false releases and rejection reasons for each fault, and pairwise agreement on release across the same pair and scenario. Check every released amount against the independent query. Report counts and their denominators. The cases are designed controls and the three arms share inputs. The experiment estimates neither fault prevalence nor model behavior.

**Freeze and replay.** Develop on four pairs only. Freeze the design, case assignments, eligibility and scoring logic, dependency hashes, and the transaction inputs before evaluating the 32 held-out pairs. Preserve unexpected outcomes. Store run timestamps, lock digest, all decisions, evidence links, recorded snapshots, and candidate amounts. A subsequent replay checks the original results. The lock is local and has no external registration.
