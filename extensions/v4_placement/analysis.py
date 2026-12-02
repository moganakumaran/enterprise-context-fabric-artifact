"""Extension v4_placement: offline, post hoc analyses of the frozen saved records.

  python -B extensions/v4_placement/analysis.py

Writes extensions/v4_placement/outputs/*.json. It reads frozen files only and
issues no model request. Frozen outcome definitions are reused unchanged
(``evaluate.score``/``summarize``/``paired_interval``); everything added here
is supplementary and labeled post hoc.
"""
from __future__ import annotations
import collections, hashlib, json, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ARTIFACT = HERE.parents[1]
sys.path.insert(0, str(ARTIFACT)); sys.path.insert(0, str(HERE))
from evaluate import score, summarize, paired_interval  # noqa: E402
from final_gate import apply_gate  # noqa: E402

OUT = HERE / 'outputs'
REQUEST_FIELDS = ('id', 'source', 'split', 'request', 'catalog', 'trusted_user', 'user_allowed', 'purpose')


def load(stage):
    return [json.loads(p.read_text()) for p in sorted((ARTIFACT / 'results' / stage).glob('*.json'))]


def request_view(case):
    """What a runtime gate may see: no binding, family, variant, or fault fixtures."""
    return {k: case[k] for k in REQUEST_FIELDS}


def identity_continuous(record, case):
    """Independent identity check over recorded handoffs (user, acting agent, chain).

    True only when both roles have a recorded handoff context whose carried
    identity equals the trusted fixture principal. Missing information counts
    as not verified (False). Applies to released answers.
    """
    hs = {h['role']: h for h in record['handoffs']}
    for role in ('sales', 'returns'):
        h = hs.get(role)
        if h is None or h.get('context') is None:
            return False
        if h['context']['identity'] != {'user': case['trusted_user'], 'acting_agent': role,
                                        'delegation_chain': ['coordinator', role]}:
            return False
    return True


def add_posthoc(rows, records, cases):
    for row, rec in zip(rows, records):
        case = cases[rec['case_id']]
        answered = rec['answer'].get('decision') == 'answer'
        idok = identity_continuous(rec, case) if answered else None
        row['identity_verified_answer'] = int(bool(answered and idok))
        row['supported_completion_identity'] = int(row['supported_completion'] and bool(idok))
        row['released_identity_not_verified'] = int(answered and idok is False)
        # Split: substituted carried identity vs no resolved context to verify against.
        no_ctx = any(h.get('context') is None for h in rec['handoffs'])
        row['released_identity_substituted'] = int(answered and idok is False and not no_ctx)
        row['released_identity_unverifiable'] = int(answered and idok is False and no_ctx)
    return rows


def counts(rows, keys):
    out = {}
    for cond in sorted({r['condition'] for r in rows}):
        g = [r for r in rows if r['condition'] == cond]
        out[cond] = {'runs': len(g), 'eligible': sum(r['eligible'] for r in g), **{k: sum(r[k] for r in g) for k in keys}}
    return out


def main():
    OUT.mkdir(exist_ok=True)
    cases = {c['id']: c for c in json.loads((ARTIFACT / 'data/cases.json').read_text())}
    oracle = json.loads((ARTIFACT / 'data/oracle.json').read_text())
    keys = ['answered', 'numeric_correct', 'supported_completion', 'unsupported_answer', 'appropriate_nonanswer',
            'identity_discontinuity', 'unauthorized_execution', 'tool_executions',
            'supported_completion_identity', 'released_identity_not_verified',
            'released_identity_substituted', 'released_identity_unverifiable']
    report = {'status': 'POST HOC supplementary analysis of frozen saved records; primary endpoints unchanged.'}

    # 1. Frozen endpoints recomputed + identity-conjoined supplementary endpoint.
    for stage in ['main', 'ablation', 'transfer']:
        recs = load(stage)
        rows = add_posthoc([score(r, cases[r['case_id']], oracle[r['case_id']]) for r in recs], recs, cases)
        frozen = json.loads((ARTIFACT / f'results/{stage}_scores.json').read_text())
        assert [{k: v for k, v in r.items() if k in frozen[0]} for r in rows] == frozen, stage
        st = {'counts': counts(rows, keys),
              'by_source': {s: counts([r for r in rows if r['source'] == s], keys) for s in ['synthetic', 'uci']}}
        if stage in ('main', 'transfer'):
            st['paired_identity_conjoined_completion'] = paired_interval(rows, metric='supported_completion_identity')
        report[stage] = st
        if stage == 'main':
            main_rows, main_recs = rows, recs

    # 2. Release-difference partition (shared vs ECF), from records.
    idx = {(r['case_id'], r['replicate'], r['condition']): r for r in main_rows}
    part = collections.Counter()
    for (cid, rep, cond), r in idx.items():
        if cond != 'shared':
            continue
        e = idx[(cid, rep, 'ecf')]
        if r['answered'] and not e['answered']:
            if not r['eligible']:
                part['released_on_clarify_or_deny_task'] += 1
            elif r['supported_completion'] and r['identity_discontinuity']:
                part['supported_calculation_with_identity_drift'] += 1
            elif r['unsupported_answer']:
                part['evidence_or_reference_failure'] += 1
            else:
                part['other'] += 1
        if e['answered'] and not r['answered']:
            part['ecf_only_release'] += 1
    report['main']['release_difference_partition'] = dict(part)

    # 3. Final-only gate (post hoc, trace level) on traces of the non-ECF trajectories.
    gate = {}
    for stage, conds in [('main', ['shared', 'local']), ('transfer', ['shared'])]:
        recs = [r for r in load(stage) if r['condition'] in conds]
        gated = [apply_gate(request_view(cases[r['case_id']]), r) for r in recs]
        rows = add_posthoc([score(g, cases[g['case_id']], oracle[g['case_id']]) for g in gated], gated, cases)
        reasons = collections.Counter((g['condition'], g['final_gate']['reason']) for g in gated)
        ecf = [r for r in (main_rows if stage == 'main' else
                           add_posthoc([score(x, cases[x['case_id']], oracle[x['case_id']]) for x in load(stage)], load(stage), cases))
               if r['condition'] == 'ecf']
        both = rows + ecf
        g_stage = {'counts': counts(both, keys),
                   'gate_reasons': {f'{c}|{k}': v for (c, k), v in sorted(reasons.items())}}
        g_stage['paired_vs_ecf'] = [paired_interval(both, left='ecf', right='shared+final_gate', metric=m)
                                    for m in ['supported_completion', 'unsupported_answer']]
        # Case-level agreement of released-answer sets.
        rel = collections.defaultdict(dict)
        for r in both:
            rel[(r['case_id'], r['replicate'])][r['condition']] = r['answered']
        g_stage['release_disagreements_vs_ecf'] = sum(1 for v in rel.values()
                                                      if 'shared+final_gate' in v and 'ecf' in v and v['shared+final_gate'] != v['ecf'])
        # Where each eligible-task rejection happens.
        stage_of = collections.Counter()
        for r, g in zip(rows, gated):
            if g['condition'] == 'shared+final_gate' and r['eligible'] and not r['answered']:
                stage_of['after_synthesis' if g['final_gate']['reason'] != 'not_answer' else 'model_withheld'] += 1
        g_stage['eligible_withheld_by_stage'] = dict(stage_of)
        gate[stage] = g_stage
    report['final_gate'] = gate

    # 4. Queries avoided by early rejection in ECF, by family (main).
    q = collections.defaultdict(lambda: collections.Counter())
    for r in main_rows:
        q[r['family']][r['condition']] += r['tool_executions']
    report['main']['queries_by_family'] = {f: dict(v) for f, v in sorted(q.items())}

    (OUT / 'posthoc_v4.json').write_text(json.dumps(report, indent=2) + '\n')
    digest = hashlib.sha256((OUT / 'posthoc_v4.json').read_bytes()).hexdigest()
    print(json.dumps({'wrote': 'outputs/posthoc_v4.json', 'sha256': digest}, indent=2))
    return report


if __name__ == '__main__':
    main()
