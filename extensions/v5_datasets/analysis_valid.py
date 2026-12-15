"""Offline scoring of the frozen legitimate-request evaluation."""
from collections import Counter, defaultdict
import json
import math
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
TPC = HERE / 'tpcds'
sys.path.insert(0, str(TPC))
from evaluate import score


def wilson(k, n, z=1.96):
    if n == 0:
        return [None, None]
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return [round(max(0, (c - h) / d), 4), round(min(1, (c + h) / d), 4)]


def block(rows):
    rejected = defaultdict(bool)
    for row in rows:
        rejected[row['case_id']] |= not row['supported_completion']
    k = sum(not r['supported_completion'] for r in rows)
    cases_rejected = sum(rejected.values())
    return {
        'runs': len(rows), 'supported_completion': len(rows) - k,
        'answered': sum(r['answered'] for r in rows),
        'false_rejections': sum(r['eligible'] and not r['answered'] for r in rows),
        'unsupported_answers': sum(r['unsupported_answer'] for r in rows),
        'false_rejection_rate_runs': round(k / len(rows), 4), 'cases': len(rejected),
        'cases_with_any_false_rejection': cases_rejected,
        'case_level_wilson95': wilson(cases_rejected, len(rejected)),
        'tool_executions': sum(r['tool_executions'] for r in rows),
    }


def summarize():
    cases = {c['id']: c for c in json.loads((TPC / 'data/valid_cases.json').read_bytes())}
    oracle = json.loads((TPC / 'data/valid_oracle.json').read_bytes())
    design = json.loads((HERE / 'valid_protocol_lock.json').read_bytes())['evaluation']
    conditions = sorted(design['live_conditions'] + design['replayed_conditions'])
    remaining = {(c['id'], condition, rep) for c in cases.values() if c['split'] == 'evaluation'
                 for condition in conditions for rep in range(design['repetitions'])}
    rows = []
    for path in sorted((TPC / 'results_valid/evaluation').glob('*.json')):
        record = json.loads(path.read_bytes())
        case = cases[record['case_id']]
        key = (case['id'], record['condition'], record['replicate'])
        if key not in remaining or record['valid_type'] != case['valid_type']:
            raise ValueError(f'Unexpected evaluation record: {path.name}')
        remaining.remove(key)
        row = score(record, case, oracle[case['id']])
        row['valid_type'] = case['valid_type']
        row['gate_reason'] = (record.get('gate') or {}).get('reason')
        rows.append(row)
    if remaining:
        raise ValueError(f'Missing {len(remaining)} legitimate-request records')
    by_condition = {c: [r for r in rows if r['condition'] == c] for c in conditions}
    valid_types = sorted({r['valid_type'] for r in rows})
    return {
        'status': 'Held-out valid-request evaluation under valid_protocol_lock.json; all requests are legitimate (expected: answer with oracle values).',
        'n_records': len(rows),
        'overall': {c: block(group) for c, group in by_condition.items()},
        'by_type': {t: {c: block([r for r in group if r['valid_type'] == t])
                        for c, group in by_condition.items()} for t in valid_types},
        'gate_reasons_for_withheld': {
            c: dict(Counter(r['gate_reason'] for r in group if not r['supported_completion']))
            for c, group in by_condition.items() if c.startswith('final_gate')
        },
    }


if __name__ == '__main__':
    from run_valid import verify
    verify()
    out = summarize()
    (HERE / 'outputs/valid_set_tpcds.json').write_text(json.dumps(out, indent=1) + '\n')
    for c, result in out['overall'].items():
        print(c, {k: result[k] for k in ('runs', 'supported_completion', 'false_rejections',
                                         'unsupported_answers', 'false_rejection_rate_runs', 'case_level_wilson95')})
    for t, values in out['by_type'].items():
        print(t, {c: (v['supported_completion'], v['runs']) for c, v in values.items()})
    print(out['gate_reasons_for_withheld'])
