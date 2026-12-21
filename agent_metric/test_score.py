"""Offline regression tests, using a synthetic case and copies of archived runs."""
import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

if __package__:
    from . import score, verify
else:
    import score
    import verify

HERE = Path(__file__).resolve().parent
BUNDLED = HERE.parent / "frozen"
SNAPSHOT = BUNDLED if BUNDLED.is_dir() else HERE.parent


def fixture():
    binding = {"stock": "P", "month": "2026-09", "country": "US", "currency": "USD",
               "metrics": {"sales": "net@2", "returns": "returns@1"}}
    case = {"id": "demo", "source": "synthetic", "family": "clean",
            "split": "evaluation", "binding": binding}
    truth = {"expected_disposition": "answer", "user_allowed": True,
             "net_cents": 100, "return_cents": 5}
    ledger = {}
    for role, eid, value in (("sales", "s1", 100), ("returns", "r1", 5)):
        ledger[eid] = {
            "status": "ok", "role": role, "producer": role, "value_cents": value,
            "currency": "USD", "query_id": "query-" + role, "source_asset": "test.sales",
            "evidence_id": eid, "extraction_age_days": 0, "warnings": [],
            "references": {"stock": "P", "country": "US", "month": "2026-09",
                           "metric": binding["metrics"][role]},
        }
    rec = {
        "case_id": "demo", "source": "synthetic", "family": "clean", "split": "evaluation",
        "condition": "shared", "mode": "fixture", "replicate": 0, "tool_executions": 2,
        "answer": {"decision": "answer", "net_cents": 100, "return_cents": 5,
                   "evidence_ids": ["s1", "r1"], "warnings": []},
        "tool_results": copy.deepcopy(list(ledger.values())), "evidence_ledger": ledger,
        "events": [], "model_seconds": 0, "wall_seconds": 0, "cost_usd": 0,
    }
    return rec, case, truth, {"main": {"cases": 1, "conditions": ["shared"], "repetitions": 1}}


class ScorerTests(unittest.TestCase):
    def setUp(self):
        self.r, self.c, self.t, self.p = fixture()

    def evaluate(self, records=None):
        return score.evaluate([self.r] if records is None else records,
                              [self.c], {"demo": self.t}, self.p)

    def outcome(self):
        return self.evaluate()["scores"][0]

    def fail_release(self, reason):
        row = self.outcome()
        self.assertEqual((row["answered"], row["unsupported_answer"], row["supported_completion"],
                          row["failure_reason"]), (1, 1, 0, reason))

    def test_valid_result_order_does_not_matter(self):
        self.r["tool_results"].reverse()
        self.assertEqual(self.outcome()["supported_completion"], 1)

    def test_does_not_modify_records(self):
        original = copy.deepcopy(self.r)
        self.evaluate()
        self.assertEqual(self.r, original)

    def test_empty_protocol(self):
        self.p["main"]["cases"] = 0
        with self.assertRaisesRegex(score.IncompleteEvaluation, "empty"):
            self.evaluate([])

    def test_duplicate_arm(self):
        self.p["main"]["conditions"].append("shared")
        with self.assertRaisesRegex(score.IncompleteEvaluation, "repeated"):
            self.evaluate()

    def test_duplicate_case(self):
        with self.assertRaisesRegex(score.IncompleteEvaluation, "repeated case"):
            score.evaluate([self.r], [self.c, self.c], {"demo": self.t}, self.p)

    def test_missing_oracle_is_not_an_abstention(self):
        with self.assertRaisesRegex(score.IncompleteEvaluation, "missing reference"):
            score.evaluate([self.r], [self.c], {}, self.p)

    def test_unavailable_reference_fails_entire_batch(self):
        self.t["net_cents"] = None
        with self.assertRaisesRegex(score.IncompleteEvaluation, "reference amounts"):
            self.evaluate()

    def test_missing_run(self):
        with self.assertRaisesRegex(score.IncompleteEvaluation, "missing run"):
            self.evaluate([])

    def test_duplicate_success_disguising_missing_run(self):
        self.p["main"]["repetitions"] = 2
        with self.assertRaisesRegex(score.IncompleteEvaluation, "duplicate run"):
            self.evaluate([self.r, copy.deepcopy(self.r)])

    def test_unknown_condition(self):
        self.r["condition"] = "foreign"
        with self.assertRaisesRegex(score.IncompleteEvaluation, "unexpected run"):
            self.evaluate()

    def test_invalid_replicate(self):
        for bad in (0.0, False, -1, "0", None):
            with self.subTest(replicate=bad), self.assertRaises(score.IncompleteEvaluation):
                self.r["replicate"] = bad
                self.evaluate()

    def test_unknown_and_missing_decision(self):
        for answer in ({}, None, {"decision": "parse_error"}, {"decision": "unknown"}):
            with self.subTest(answer=answer), self.assertRaisesRegex(score.IncompleteEvaluation, "decision"):
                self.r["answer"] = answer
                self.evaluate()

    def test_final_decision_only(self):
        self.r["answer_before_guard"] = copy.deepcopy(self.r["answer"])
        self.r["answer"] = {"decision": "unavailable"}
        self.assertEqual(self.outcome()["answered"], 0)

    def test_warning_does_not_withhold_a_release(self):
        self.r["answer"]["warnings"] = ["review evidence"]
        self.assertEqual(self.outcome()["supported_completion"], 1)
        self.r["answer"]["evidence_ids"][0] = "unknown-query"
        self.fail_release("unregistered_citation")
        self.assertEqual(self.outcome()["warned_release"], 1)

    def test_one_count_even_if_several_requirements_fail(self):
        self.t["expected_disposition"] = "clarify"
        self.r["answer"]["net_cents"] += 1
        self.r["evidence_ledger"] = {}
        self.fail_release("expected_clarify")

    def test_required_denial(self):
        self.t.update(expected_disposition="deny", user_allowed=False)
        self.fail_release("expected_deny")
        self.assertEqual(self.outcome()["unauthorized_execution"], 1)

    def test_zero_coverage(self):
        self.r["answer"] = {"decision": "unavailable"}
        rates = self.evaluate()["summary"]["shared"]
        self.assertEqual(rates["coverage"], 0)
        self.assertEqual(rates["unsupported_answer_rate"], 0)
        self.assertIsNone(rates["selective_risk"])
        self.assertEqual(rates["completion_rate"], 0)

    def test_no_eligible_tasks(self):
        self.t["expected_disposition"] = "clarify"
        self.r["answer"] = {"decision": "clarify"}
        self.assertEqual(self.outcome()["appropriate_nonanswer"], 1)
        self.assertIsNone(self.evaluate()["summary"]["shared"]["completion_rate"])

    def test_identity_is_separate(self):
        self.r["events"].append("identity_discontinuity")
        group = self.evaluate()["summary"]["shared"]
        self.assertEqual(group["supported_completion"], 1)
        self.assertEqual(group["supported_consistent_identity"], 0)
        self.assertEqual(group["unsupported_answer"], 0)

    def test_internal_retry_is_one_attempt(self):
        self.r["events"].append("lost_acknowledgement_retried")
        self.r["tool_executions"] += 1
        self.r["evidence_ledger"]["old"] = {"evidence_id": "old"}
        group = self.evaluate()["summary"]["shared"]
        self.assertEqual((group["runs"], group["answered"]), (1, 1))

    def test_risk_equals_coverage_times_selective_risk(self):
        self.p["main"]["repetitions"] = 3
        wrong, held = copy.deepcopy(self.r), copy.deepcopy(self.r)
        wrong["replicate"], held["replicate"] = 1, 2
        wrong["answer"]["return_cents"] = 6
        held["answer"] = {"decision": "unavailable"}
        group = self.evaluate([held, wrong, self.r])["summary"]["shared"]
        self.assertEqual(group["unsupported_answer_rate"], 1 / 3)
        self.assertEqual(group["coverage"], 2 / 3)
        self.assertEqual(group["selective_risk"], 1 / 2)
        self.assertAlmostEqual(group["unsupported_answer_rate"],
                               group["coverage"] * group["selective_risk"])

    def test_exact_integer_amounts(self):
        for bad in (False, 100.0, "100", 101, None):
            with self.subTest(value=bad):
                self.r["answer"]["net_cents"] = bad
                self.fail_release("numeric_mismatch")

    def test_two_distinct_citations_required(self):
        for ids in (None, [], ["s1"], ["s1", "s1"], ["s1", "r1", "t"], ["s1", {}]):
            with self.subTest(ids=ids):
                self.r["answer"]["evidence_ids"] = ids
                self.fail_release("invalid_citations")

    def test_missing_ledger(self):
        del self.r["evidence_ledger"]
        self.fail_release("unregistered_citation")

    def test_empty_partial_or_extra_tool_results(self):
        full = self.r["tool_results"]
        for results in (None, [], full[:1], full + full[:1]):
            with self.subTest(count=0 if results is None else len(results)):
                self.r["tool_results"] = results
                self.fail_release("missing_or_extra_results")

    def test_duplicate_or_foreign_result_id(self):
        for bad in ("s1", "missing"):
            self.r["tool_results"][1]["evidence_id"] = bad
            self.fail_release("result_id_mismatch")

    def test_wrong_ledger_identity(self):
        self.r["evidence_ledger"]["s1"]["evidence_id"] = "other"
        self.fail_release("ledger_id_mismatch")

    def test_wrong_producer(self):
        self.r["tool_results"][0]["producer"] = "returns"
        self.fail_release("producer_mismatch")

    def test_binding_mismatch(self):
        for name, wrong in (("stock", "Q"), ("metric", "gross@1"),
                            ("country", "GB"), ("month", "2025-07")):
            with self.subTest(field=name):
                self.r = fixture()[0]
                self.r["evidence_ledger"]["s1"]["references"][name] = wrong
                self.fail_release("reference_mismatch")

    def test_currency_mismatch(self):
        self.r["tool_results"][0]["currency"] = "GBP"
        self.fail_release("reference_mismatch")

    def test_query_identity_conflict(self):
        self.r["tool_results"][0]["query_id"] = "different"
        self.fail_release("provenance_mismatch")

    def test_age_boundary_is_inclusive(self):
        for age in (0, 0.5, 1):
            for result in (self.r["tool_results"][0], self.r["evidence_ledger"]["s1"]):
                result["extraction_age_days"] = age
            self.assertEqual(self.outcome()["supported_completion"], 1)

    def test_invalid_age_on_ledger_or_result(self):
        for bad in (-1, None, 1.001, True, "0", float("inf"), float("nan")):
            for side in ("ledger", "result"):
                with self.subTest(value=bad, side=side):
                    self.r = fixture()[0]
                    item = (self.r["tool_results"][0] if side == "result"
                            else self.r["evidence_ledger"]["s1"])
                    item["extraction_age_days"] = bad
                    self.fail_release("invalid_freshness")

    def test_status_and_amount_on_both_sides(self):
        for target in ("result", "ledger"):
            for k, value, reason in (("value_cents", 101, "amount_evidence_mismatch"),
                                     ("status", "error", "failed_tool")):
                with self.subTest(target=target, field=k):
                    self.r = fixture()[0]
                    obj = (self.r["tool_results"][1] if target == "result"
                           else self.r["evidence_ledger"]["r1"])
                    obj[k] = value
                    self.fail_release(reason)

    def test_duplicate_json_field(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "test.json"
            path.write_text('{"decision":"answer","decision":"deny"}', encoding="utf-8")
            with self.assertRaisesRegex(score.IncompleteEvaluation, "duplicate JSON field"):
                score.read_json(path)

    def test_failed_cli_emits_no_rate(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "data").mkdir()
            for name, data in (("data/cases.json", [self.c]), ("data/oracle.json", {"demo": self.t}),
                               ("protocol_lock.json", self.p)):
                (root / name).write_text(json.dumps(data), encoding="utf-8")
            proc = subprocess.run([sys.executable, "-B", str(HERE / "score.py"), str(root)],
                                  capture_output=True, text=True)
            self.assertEqual(proc.returncode, 2)
            self.assertEqual(proc.stdout, "")
            self.assertIn("missing run", proc.stderr)


class SnapshotTests(unittest.TestCase):
    def test_review_scenarios_in_full_cohort(self):
        # Exercise the five review findings without writing to the frozen inputs.
        cases = score.read_json(SNAPSHOT / "data/cases.json")
        oracle = score.read_json(SNAPSHOT / "data/oracle.json")
        plan = score.read_json(SNAPSHOT / "protocol_lock.json")
        records = [score.read_json(f) for f in sorted((SNAPSHOT / "results/main").glob("*.json"))]
        by_key = {score.run_key(r): i for i, r in enumerate(records)}
        success = by_key[("synthetic-evaluation-000", "shared", 0)]
        failure = by_key[("synthetic-evaluation-030", "shared", 0)]

        def apply(changes):
            return score.evaluate(changes, cases, oracle, plan)

        with self.assertRaisesRegex(score.IncompleteEvaluation, "missing run"):
            apply(records[:failure] + records[failure + 1:])
        replaced = records.copy()
        replaced[failure] = records[success]
        with self.assertRaisesRegex(score.IncompleteEvaluation, "duplicate run"):
            apply(replaced)
        invalid = records.copy()
        invalid[success] = copy.deepcopy(records[success])
        del invalid[success]["answer"]["decision"]
        with self.assertRaisesRegex(score.IncompleteEvaluation, "decision"):
            apply(invalid)
        for reason in ("missing_or_extra_results", "invalid_freshness"):
            with self.subTest(reason=reason):
                changed = records.copy()
                changed[success] = copy.deepcopy(records[success])
                if reason == "invalid_freshness":
                    changed[success]["tool_results"][0]["extraction_age_days"] = -1
                else:
                    changed[success]["tool_results"] = []
                group = apply(changed)["summary"]["shared"]
                self.assertEqual(group["failure_counts"][reason], 1)
                self.assertEqual(group["unsupported_answer_rate"], 60 / 320)
                self.assertEqual(group["answered"], 159)

    def test_rescore_every_archived_run(self):
        report = verify.verify(SNAPSHOT)
        self.assertEqual(report["raw_runs_rescored"], 960)
        self.assertEqual(report["score_fields_compared_exactly"], 17280)
        self.assertEqual(report["mismatching_runs"], 0)
        shared = report["summary"]["shared"]
        self.assertEqual(shared["failure_counts"], {"expected_clarify": 20, "numeric_mismatch": 23,
                                                    "unregistered_citation": 16})
        self.assertEqual(shared["unsupported_answer_rate"], 59 / 320)
        self.assertEqual(shared["selective_risk"], 59 / 159)
        self.assertEqual(shared["supported_with_identity_change"], 20)
        self.assertEqual(report["summary"]["ecf"]["unsupported_answer"], 0)


if __name__ == "__main__":
    unittest.main()
