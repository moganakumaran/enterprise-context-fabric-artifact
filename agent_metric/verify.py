"""Verify the archived primary study against independently rescored raw traces."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

if __package__:
    from . import score
else:
    import score

# The two public inventories have identical entries for every input checked below.
MANIFEST_REVISIONS = {
    "d6b0ab290d2a628ed1757212f2d4e6512df8ef10b99c3bb3827cc551d5bffb84":
        "15254249ea6cf087af0241a1c5a403dbb84ed72a",
    "9f392735f1bf4df60d38ce1856b2a54eb9a41101ea503ff7cb6efc538aeb3958":
        "0fde22340fbe4560cf9abe2e0a4250f13646840f",
}


def _digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check_inputs(root):
    """Use the release's own manifest and a fixed digest, never a new expected list."""
    manifest = root / "RELEASE_MANIFEST.json"
    revision = MANIFEST_REVISIONS.get(_digest(manifest))
    score.require(revision is not None, "unrecognized study manifest")
    files = score.read_json(manifest)["files"]
    traces = {name for name in files if name.startswith("results/main/") and name.endswith(".json")}
    actual = {p.relative_to(root).as_posix() for p in (root / "results/main").glob("*.json")}
    score.require(traces == actual and len(actual) == 960,
                  f"trace inventory changed: {sorted(traces ^ actual)[:3]}")
    inputs = traces | {"protocol_lock.json", "data/cases.json", "data/oracle.json", "evaluate.py",
                       "results/main_scores.json", "results/main_summary.json", "DATA_SOURCE.md"}
    for name in sorted(inputs):
        score.require(_digest(root / name) == files[name]["sha256"], f"changed input: {name}")
    return len(inputs), revision


def compare_rows(actual, saved):
    by_key = score.index_runs(saved, {score.run_key(r) for r in actual})
    differences = []
    checked = 0
    for row in actual:
        k = score.run_key(row)
        for name, value in by_key[k].items():
            checked += 1
            if name not in row or type(row[name]) is not type(value) or row[name] != value:
                differences.append((k, name))
    score.require(not differences, f"{len(differences)} field differences: {differences[:3]}")
    return checked


def check_summaries(rows, frozen):
    # The only approximate comparison is the sum of recorded floating-point costs.
    comparisons = 0
    for field in (None, "source", "family"):
        groups = defaultdict(list)
        for r in rows:
            groups[r[field] if field else "all"].append(r)
        saved = frozen["by_" + field] if field else {"all": frozen["summary"]}
        score.require(set(groups) == set(saved), f"unexpected {field} groups")
        for label, group in groups.items():
            arms = {r["condition"] for r in group}
            score.require(arms == set(saved[label]), f"missing condition for {label}")
            for arm in arms:
                rates = score._rates([r for r in group if r["condition"] == arm])
                for name, value in saved[label][arm].items():
                    got = rates[name]
                    ok = (math.isclose(got, value, abs_tol=1e-12, rel_tol=0)
                          if name == "cost_usd" else got == value)
                    score.require(ok, f"summary difference for {label}, {arm}, {name}")
                    comparisons += 1
    return comparisons


def paired_checks(rows, saved):
    """Repeat the published case bootstrap. Used only with --intervals."""
    import numpy as np
    results = []
    for source in (None, "synthetic", "uci"):
        comparisons = saved["paired_by_source"][source] if source else saved["paired_comparisons"]
        for spec in comparisons:
            metric = spec["metric"]
            pairs = defaultdict(lambda: defaultdict(list))
            for r in rows:
                if source and r["source"] != source:
                    continue
                if metric == "supported_completion" and not r["eligible"]:
                    continue
                pairs[r["case_id"]][r["condition"]].append(r[metric])
            diffs = np.array([np.mean(g[spec["left"]]) - np.mean(g[spec["right"]])
                              for g in pairs.values()])
            draws = np.random.default_rng(20261016).choice(diffs, (10000, len(diffs)), replace=True)
            interval = np.quantile(draws.mean(axis=1), [0.025, 0.975])
            score.require(len(diffs) == spec["distinct_cases"] and
                          abs(diffs.mean() - spec["difference"]) < 1e-12 and
                          np.allclose(interval, spec["ci95"], atol=1e-12, rtol=0),
                          f"{source} {metric}: interval changed")
            results.append({"source": source or "all", "metric": metric,
                            "comparison": spec["left"] + " minus " + spec["right"],
                            "distinct_cases": len(diffs), "estimate": float(diffs.mean()),
                            "ci95": interval.tolist()})
    return {"numpy": np.__version__, "seed": 20261016, "resamples": 10000, "results": results}


def verify(root, intervals=False):
    root = Path(root)
    n, revision = check_inputs(root)
    independent = score.evaluate_dir(root)
    rows = independent["scores"]
    compared = compare_rows(rows, score.read_json(root / "results/main_scores.json"))
    archived = score.read_json(root / "results/main_summary.json")
    summaries = check_summaries(rows, archived)
    examples = [r for r in rows if r["condition"] == "shared" and
                r["numeric_correct"] and r["unsupported_answer"]]
    score.require(len(examples) == 16 and len({x["case_id"] for x in examples}) == 9,
                  "unexpected evidence-only example counts")
    score.require(all(r["failure_reason"] == "unregistered_citation" and r["warned_release"]
                      for r in examples), "expected warned releases with unregistered citations")
    result = {
        "status": "PASS", "source_revision": revision, "scorer_version": score.__version__,
        "verified_input_files_excluding_manifest": n, "raw_runs_rescored": len(rows),
        "score_fields_compared_exactly": compared, "summary_values_compared": summaries,
        "mismatching_runs": 0, "summary": independent["summary"],
        "shared_warned_releases_with_correct_amounts_and_unregistered_citation":
            [{"case_id": r["case_id"], "replicate": r["replicate"]} for r in examples],
        "bootstrap": paired_checks(rows, archived) if intervals else None,
    }
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="Archived input root")
    parser.add_argument("--intervals", action="store_true", help="Also verify intervals using NumPy")
    args = parser.parse_args()
    try:
        result = verify(args.root, args.intervals)
    except (OSError, ImportError, ValueError) as exc:
        parser.exit(2, f"Verification failed: {exc}\n")
    json.dump(result, sys.stdout, indent=2, allow_nan=False)
    print()


if __name__ == "__main__":
    main()
