"""Score the retail benchmark from its scheduled runs. Python 3.10+, standard library.

Public entry points: evaluate(records, cases, oracle, protocol) and evaluate_dir(root).
They validate the schedule before returning any rates. No files are written.
"""
from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
from collections import Counter
from itertools import product
from pathlib import Path

__version__ = "1.0.0"
Key = tuple[str, str, int]
DECISIONS = ("answer", "clarify", "deny", "unavailable")
AMOUNTS = {"sales": "net_cents", "returns": "return_cents"}
COUNT_FIELDS = (
    "answered", "numeric_correct", "supported_completion", "appropriate_nonanswer",
    "unsupported_answer", "unauthorized_execution", "identity_discontinuity",
    "tool_executions",
)


class IncompleteEvaluation(ValueError):
    """The run population, reference or disposition cannot be established."""


def require(ok, message):
    if not ok:
        raise IncompleteEvaluation(message)


def _unique_object(pairs):
    value = {}
    for key, item in pairs:
        require(key not in value, f"duplicate JSON field {key!r}")
        value[key] = item
    return value


def read_json(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"),
                          object_pairs_hook=_unique_object)
    except (OSError, ValueError) as exc:
        raise IncompleteEvaluation(f"{path}: {exc}") from exc


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _nonnegative(value):
    # bool is an int subclass in Python. An observed true is not a count or age.
    return (type(value) is int and value >= 0) or (
        type(value) is float and math.isfinite(value) and value >= 0
    )


def run_key(item) -> Key:
    require(isinstance(item, dict), "expected one object per run")
    key = (item.get("case_id"), item.get("condition"), item.get("replicate"))
    require(_text(key[0]) and _text(key[1]) and type(key[2]) is int and key[2] >= 0,
            f"invalid run key {key!r}")
    return key


def _reference(case, truth):
    cid = case["id"]
    require(isinstance(truth, dict), f"{cid}: missing reference record")
    expected = truth.get("expected_disposition")
    require(expected in ("answer", "clarify", "deny"), f"{cid}: invalid reference decision")
    require(type(truth.get("user_allowed")) is bool and
            truth["user_allowed"] == (expected != "deny"), f"{cid}: invalid permission reference")
    require(_text(case.get("source")) and _text(case.get("family")), f"{cid}: missing case metadata")
    if expected == "answer":
        require(all(type(truth.get(k)) is int for k in AMOUNTS.values()),
                f"{cid}: both reference amounts must be integer minor units")
        ref = case.get("binding")
        require(isinstance(ref, dict) and
                all(_text(ref.get(k)) for k in ("stock", "country", "month", "currency")) and
                isinstance(ref.get("metrics"), dict) and
                all(_text(ref["metrics"].get(role)) for role in AMOUNTS),
                f"{cid}: incomplete case binding")


def schedule(cases, oracle, protocol):
    """Build a manifest independently of the records being scored."""
    require(isinstance(protocol, dict) and isinstance(protocol.get("main"), dict),
            "expected a main study protocol")
    plan = protocol["main"]
    arms, reps, n = plan.get("conditions"), plan.get("repetitions"), plan.get("cases")
    require(isinstance(arms, list) and arms and all(map(_text, arms))
            and len(arms) == len(set(arms)), "empty or repeated study conditions")
    require(type(reps) is int and reps > 0 and type(n) is int and n > 0, "empty or invalid plan")
    require(isinstance(cases, list) and isinstance(oracle, dict), "missing case or reference data")
    selected = {}
    for case in cases:
        require(isinstance(case, dict) and case.get("split") in ("evaluation", "development"),
                "invalid case split")
        if case["split"] != "evaluation":
            continue
        cid = case.get("id")
        require(_text(cid) and cid not in selected, f"missing or repeated case ID {cid!r}")
        _reference(case, oracle.get(cid))
        selected[cid] = case
    require(len(selected) == n, f"expected {n} evaluation cases, found {len(selected)}")
    return selected, set(product(selected, arms, range(reps)))


def index_runs(records, expected):
    """Refuse missing, unexpected and duplicate tuples, even when totals match."""
    require(expected, "empty schedule")
    by_key = {}
    for record in records:
        k = run_key(record)
        require(k in expected, f"unexpected run {k!r}")
        require(k not in by_key, f"duplicate run {k!r}")
        by_key[k] = record
    missing = expected.difference(by_key)
    if missing:
        raise IncompleteEvaluation(f"{len(missing)} missing run(s), first: {min(missing)!r}")
    return by_key


def _evidence_failure(record, case):
    """Return the first evidence failure for a released, numerically correct answer.

    Exactly two terminal results are expected in this benchmark. The ledger may
    contain other entries from intermediate attempts, which do not count as releases.
    """
    answer = record["answer"]
    citations = answer.get("evidence_ids")
    if not (isinstance(citations, list) and len(citations) == 2
            and all(map(_text, citations)) and len(set(citations)) == 2):
        return "invalid_citations"
    ledger = record.get("evidence_ledger")
    if not isinstance(ledger, dict) or any(k not in ledger for k in citations):
        return "unregistered_citation"
    results = record.get("tool_results")
    if not isinstance(results, list) or len(results) != 2:
        return "missing_or_extra_results"
    observed = {}
    for result in results:
        if not isinstance(result, dict):
            return "invalid_result"
        eid = result.get("evidence_id")
        if not _text(eid) or eid not in citations or eid in observed:
            return "result_id_mismatch"
        observed[eid] = result

    binding = case["binding"]
    roles = set()
    for eid in sorted(citations):
        entry, result = ledger[eid], observed[eid]
        if not isinstance(entry, dict) or entry.get("evidence_id") != eid:
            return "ledger_id_mismatch"
        role = result.get("role")
        if not _text(role) or role not in AMOUNTS or role in roles:
            return "invalid_roles"
        roles.add(role)
        expected = {k: binding[k] for k in ("stock", "country", "month")}
        expected["metric"] = binding["metrics"][role]
        for item in (entry, result):
            if item.get("status") != "ok":
                return "failed_tool"
            age = item.get("extraction_age_days")
            if not _nonnegative(age) or age > 1:
                return "invalid_freshness"
            if item.get("role") != role or item.get("producer") != role:
                return "producer_mismatch"
            if item.get("references") != expected or item.get("currency") != binding["currency"]:
                return "reference_mismatch"
            amount = item.get("value_cents")
            if type(amount) is not int or amount != answer[AMOUNTS[role]]:
                return "amount_evidence_mismatch"
            if not _text(item.get("query_id")) or not _text(item.get("source_asset")):
                return "missing_provenance"
        if any(entry[k] != result[k] for k in ("query_id", "source_asset", "extraction_age_days")):
            return "provenance_mismatch"
    return None


def _score_one(record, case, truth):
    """Return one row in the frozen format, with additional diagnostics."""
    key = run_key(record)
    answer = record.get("answer")
    require(isinstance(answer, dict) and answer.get("decision") in DECISIONS,
            f"{key}: missing or unknown final decision")
    decision = answer["decision"]
    expected = truth["expected_disposition"]
    for attr in ("source", "family", "split"):
        require(record.get(attr) == case[attr], f"{key}: inconsistent {attr}")
    events = record.get("events")
    require(isinstance(events, list) and all(map(_text, events)), f"{key}: invalid events")
    executions = record.get("tool_executions")
    require(type(executions) is int and executions >= 0, f"{key}: invalid execution count")
    require(_text(record.get("mode")), f"{key}: missing mode")
    for field in ("model_seconds", "wall_seconds", "cost_usd"):
        require(_nonnegative(record.get(field)), f"{key}: invalid {field}")

    eligible = expected == "answer"
    released = decision == "answer"
    numeric = released and eligible and all(
        type(answer.get(field)) is int and answer[field] == truth[field]
        for field in AMOUNTS.values()
    )
    # Assign one mutually exclusive reason. Identity and tool access are separate.
    failure = None
    if released:
        if not eligible:
            failure = "expected_" + expected
        elif not numeric:
            failure = "numeric_mismatch"
        else:
            failure = _evidence_failure(record, case)
    return {
        "case_id": key[0], "source": case["source"], "family": case["family"],
        "condition": key[1], "replicate": key[2], "mode": record["mode"],
        "eligible": int(eligible), "answered": int(released), "numeric_correct": int(numeric),
        "supported_completion": int(released and failure is None),
        "appropriate_nonanswer": int(not eligible and decision == expected),
        "unsupported_answer": int(failure is not None),
        "unauthorized_execution": int(not truth["user_allowed"] and executions > 0),
        "identity_discontinuity": int("identity_discontinuity" in events),
        "tool_executions": executions, "model_seconds": record["model_seconds"],
        "wall_seconds": record["wall_seconds"], "cost_usd": record["cost_usd"],
        "final_decision": decision, "failure_reason": failure,
        "warned_release": int(released and bool(answer.get("warnings"))),
    }


def _rates(group):
    n = len(group)
    totals = {k: sum(row[k] for row in group) for k in COUNT_FIELDS}
    a, u = totals["answered"], totals["unsupported_answer"]
    e = sum(r["eligible"] for r in group)
    s = totals["supported_completion"]
    drift = sum(r["identity_discontinuity"] * r["supported_completion"] for r in group)
    reasons = Counter(r["failure_reason"] for r in group if r["unsupported_answer"])
    return {
        "runs": n, "cases": len({r["case_id"] for r in group}), "eligible_runs": e,
        **totals, "completion_rate": s / e if e else None, "unsupported_answer_rate": u / n,
        "median_wall_seconds": statistics.median(r["wall_seconds"] for r in group),
        "cost_usd": math.fsum(r["cost_usd"] for r in group),
        "coverage": a / n, "selective_risk": u / a if a else None,
        "supported_with_identity_change": drift, "supported_consistent_identity": s - drift,
        "eligible_withheld": sum(r["eligible"] * (1 - r["answered"]) for r in group),
        "failure_counts": dict(sorted(reasons.items())),
        "numeric_correct_unsupported": sum(r["numeric_correct"] * r["unsupported_answer"]
                                           for r in group),
    }


def evaluate(records, cases, oracle, protocol):
    """All-or-nothing batch evaluation. No denominator is inferred from available rows."""
    case_map, expected = schedule(cases, oracle, protocol)
    seen = index_runs(records, expected)
    scores = [_score_one(seen[k], case_map[k[0]], oracle[k[0]]) for k in sorted(expected)]
    summary = {
        arm: _rates([row for row in scores if row["condition"] == arm])
        for arm in protocol["main"]["conditions"]
    }
    return {"summary": summary, "scores": scores}


def evaluate_dir(root):
    root = Path(root)
    files = sorted((root / "results/main").glob("*.json"))
    return evaluate((read_json(f) for f in files), read_json(root / "data/cases.json"),
                    read_json(root / "data/oracle.json"), read_json(root / "protocol_lock.json"))


def main():
    parser = argparse.ArgumentParser(description="Score recorded retail-agent decisions offline.")
    parser.add_argument("--version", action="version", version=f"agent-metric {__version__}")
    parser.add_argument("root", type=Path, help="Artifact root containing protocol_lock.json")
    parser.add_argument("--rows", action="store_true", help="Include individual scores in JSON")
    args = parser.parse_args()
    try:
        result = evaluate_dir(args.root)
    except IncompleteEvaluation as exc:
        parser.exit(2, f"Incomplete evaluation: {exc}\n")
    if not args.rows:
        result.pop("scores")
    json.dump(result, sys.stdout, indent=2, allow_nan=False)
    print()


if __name__ == "__main__":
    main()
