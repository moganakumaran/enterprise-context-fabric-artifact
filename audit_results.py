"""Recompute final-protocol scores and summaries without modifying saved results."""
import hashlib
import json
from pathlib import Path
from evaluate import score, summarize, paired_interval

ROOT = Path(__file__).resolve().parent

def read(name):
    return json.loads((ROOT / name).read_text())

def require_equal(actual, expected, label):
    if actual != expected:
        raise RuntimeError('Saved result mismatch: ' + label)

def main():
    for name, expected in read('protocol_lock.json')['sha256'].items():
        require_equal(hashlib.sha256((ROOT / name).read_bytes()).hexdigest(), expected, name)
    cases = {case['id']: case for case in read('data/cases.json')}
    oracle = read('data/oracle.json')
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
    print(json.dumps(report, indent=2))

if __name__ == '__main__':
    main()
