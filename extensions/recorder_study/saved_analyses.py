"""Post hoc analyses of previously frozen first-workload scores and TPC-DS dispositions."""
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ART = HERE.parents[1]
TPC = HERE.parent / 'v5_datasets' / 'tpcds'
sys.path.insert(0, str(ART))
from evaluate import paired_interval

SEED = 20261016
LABELS = ('answer', 'clarify', 'deny', 'unavailable')


def load(path):
    return json.loads(path.read_bytes())


def fixed_mix():
    scores = load(ART / 'results/main_scores.json')
    cases = {c['id']: c for c in load(ART / 'data/cases.json') if c['split'] == 'evaluation'}
    paired = defaultdict(dict)
    for row in scores:
        if row['condition'] in ('ecf', 'shared'):
            key = (row['condition'], row['replicate'])
            assert key not in paired[row['case_id']]
            paired[row['case_id']][key] = row
    assert len(cases) == 160 and paired.keys() == cases.keys()
    result = {}
    for metric in ('supported_completion', 'unsupported_answer'):
        strata = defaultdict(list)
        for case_id, case in sorted(cases.items()):
            group = paired[case_id]
            assert set(group) == {(condition, rep) for condition in ('ecf', 'shared') for rep in (0, 1)}
            assert len({r['eligible'] for r in group.values()}) == 1
            if metric == 'supported_completion' and not group['ecf', 0]['eligible']:
                continue
            differences = [group['ecf', i][metric] - group['shared', i][metric] for i in (0, 1)]
            subtype = case['variant'] % 2 if case['family'] in ('entity','delegation','freshness','evidence') else 0
            strata[case['source'], case['family'], subtype].append(np.mean(differences))
        n = sum(len(v) for v in strata.values())
        rng = np.random.default_rng(SEED)
        totals = np.zeros(10000)
        for key in sorted(strata):
            values = strata[key]
            totals += rng.choice(values, size=(10000, len(values)), replace=True).sum(axis=1)
        original = paired_interval(scores, metric=metric, seed=SEED)
        observed = sum(sum(v) for v in strata.values()) / n
        assert np.isclose(observed, original['difference'])
        result[metric] = {'n_cases': n, 'effect_pp': 100 * observed,
                          'unstratified_95_pp': [100*x for x in original['ci95']],
                          'fixed_mix_95_pp': np.quantile(100 * totals / n, [.025, .975]).tolist(),
                          'stratum_counts': {'/'.join(map(str,k)): len(v) for k,v in sorted(strata.items())}}
    return result


def paired_records(folder, condition):
    records = {}
    for path in sorted(folder.glob('*.json')):
        row = load(path)
        if row['condition'] == condition:
            key = (row['case_id'], row['replicate'])
            assert key not in records
            records[key] = row
    return records


def dispositions():
    boundary = paired_records(TPC / 'results/main', 'ecf')
    gate = paired_records(TPC / 'results_final_gate_keyed/main', 'final_gate')
    keys = {(c['id'], i) for c in load(TPC / 'data/cases.json') if c['split'] == 'evaluation' for i in (0,1)}
    assert len(keys) == 160 and keys == set(boundary) == set(gate)
    counts = {'stored': Counter(), 'recounted': Counter()}
    changes = []
    for cid, rep in sorted(keys):
        a, b = boundary[cid, rep], gate[cid, rep]
        assert a['model'] == b['model']
        left, stored = a['answer']['decision'], b['answer']['decision']
        reason = b['final_gate']['reason']
        # Reproduce the documented gate wrapper mapping on rejected candidates only.
        recounted = stored
        if stored != 'answer' and reason not in ('released', 'not_answer', None):
            recounted = 'clarify' if reason == 'ambiguous_reference' else 'unavailable'
        assert left in LABELS and stored in LABELS
        counts['stored'][left, stored] += 1
        counts['recounted'][left, recounted] += 1
        changes.append({'case':cid, 'replicate':rep, 'boundary':left, 'stored':stored,
                        'recounted':recounted, 'gate_reason':reason})
    matrices = {name: [[cnt[a,b] for b in LABELS] for a in LABELS] for name,cnt in counts.items()}
    return {'labels':LABELS, 'rows':'boundary', 'columns':'keyed final gate', 'n':len(keys), 'matrices':matrices,
            'changed_by_recount':sum(r['stored']!=r['recounted'] for r in changes), 'pairs':changes}


if __name__ == '__main__':
    result = {'case_bootstrap':fixed_mix(), 'dispositions':dispositions(),
              'resamples':10000, 'seed':SEED}
    (HERE / 'saved_analyses.json').write_text(json.dumps(result, indent=2)+'\n')
    print(result['case_bootstrap'])
    print(result['dispositions']['matrices'])
