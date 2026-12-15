"""Recompute final-protocol scores and summaries without modifying saved results."""
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path
from evaluate import score, summarize, paired_interval

ROOT = Path(__file__).resolve().parent

def read(name):
    return json.loads((ROOT / name).read_text())

def require_equal(actual, expected, label):
    if actual != expected:
        raise RuntimeError('Saved result mismatch: ' + label)

def outcome_dimensions(record, case, truth):
    """Descriptive counts for the released answer, including ineligible cases."""
    answer = record['answer']
    decision = answer.get('decision')
    answered = decision == 'answer'
    expected = truth['expected_disposition']
    numeric = answered and all(type(answer.get(k)) is int and answer[k] == truth[k]
                               for k in ('net_cents', 'return_cents'))
    citations = answer.get('evidence_ids', [])
    ledger = record['evidence_ledger']
    roles = {ledger[k]['role']: ledger[k] for k in citations if k in ledger}
    backed = answered and len(citations) == 2 and roles.keys() == {'sales', 'returns'}
    if backed:
        binding = case['binding']
        for role, field in [('sales', 'net_cents'), ('returns', 'return_cents')]:
            references = {k: binding[k] for k in ('stock', 'country', 'month')}
            references['metric'] = binding['metrics'][role]
            backed = backed and roles[role]['references'] == references and roles[role]['value_cents'] == answer.get(field)
    tools = record['tool_results']
    usable = len(tools) == 2 and all(r.get('status') == 'ok' and r.get('extraction_age_days', 999) <= 1
                                      for r in tools)
    return {
        'numeric_match_all': numeric, 'numeric_mismatch_answer': answered and not numeric,
        'evidence_backed_answer': backed, 'evidence_failure_answer': answered and not backed,
        'unusable_answer': answered and not usable, 'eligible_withheld': expected == 'answer' and not answered,
        'ineligible_answered': expected != 'answer' and answered,
        'ambiguity_required': expected == 'clarify', 'ambiguity_clarified': expected == decision == 'clarify',
        'ambiguity_answered': expected == 'clarify' and answered,
        'denial_required': expected == 'deny', 'correct_denial': expected == decision == 'deny',
    }

def main():
    for name, expected in read('protocol_lock.json')['sha256'].items():
        require_equal(hashlib.sha256((ROOT / name).read_bytes()).hexdigest(), expected, name)
    cases = {case['id']: case for case in read('data/cases.json')}
    oracle = read('data/oracle.json')
    saved_dimensions = read('analysis/posthoc_dimensions.json')['totals']
    require_equal(set(saved_dimensions), {'main', 'ablation', 'transfer', 'contracts'}, 'dimension stages')
    report = {}
    for stage in ['development', 'main', 'ablation', 'transfer', 'contracts']:
        records = [json.loads(path.read_text()) for path in sorted((ROOT / 'results' / stage).glob('*.json'))]
        rows = [score(record, cases[record['case_id']], oracle[record['case_id']]) for record in records]
        require_equal(rows, read(f'results/{stage}_scores.json'), stage + ' scores')
        saved = read(f'results/{stage}_summary.json')
        require_equal(summarize(rows), saved['summary'], stage + ' summary')
        for source, expected in saved['by_source'].items():
            require_equal(summarize([row for row in rows if row['source'] == source]), expected, stage + ' source ' + source)
        for family, expected in saved['by_family'].items():
            require_equal(summarize([row for row in rows if row['family'] == family]), expected, stage + ' family ' + family)
        if stage != 'contracts':
            metrics = ['supported_completion', 'unsupported_answer']
            require_equal([paired_interval(rows, metric=metric) for metric in metrics], saved['paired_comparisons'], stage + ' intervals')
            for source, expected in saved['paired_by_source'].items():
                subset = [row for row in rows if row['source'] == source]
                require_equal([paired_interval(subset, metric=metric) for metric in metrics], expected, stage + ' intervals ' + source)
        report[stage] = {'records': len(records), 'scores_and_summaries_match': True}
        if stage in saved_dimensions:
            totals = defaultdict(Counter)
            for record in records:
                cid = record['case_id']
                totals[record['condition']].update(outcome_dimensions(record, cases[cid], oracle[cid]))
            require_equal({arm: dict(counts) for arm, counts in totals.items()}, saved_dimensions[stage],
                          stage + ' descriptive dimensions')
            report[stage]['outcome_dimensions_match'] = True
    print(json.dumps(report, indent=2))

if __name__ == '__main__':
    main()
