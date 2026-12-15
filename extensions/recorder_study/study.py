"""Development, freeze, first evaluation and offline verification, in execution order."""
import argparse
import hashlib
import itertools
import json
import os
import sqlite3
from collections import Counter
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory

from workflow import ARMS, COUNTRY, MONTH, SCENARIOS, TPC, execute, initialize_recorder

HERE = Path(__file__).resolve().parent
DATA = TPC / 'data'
LOCK = HERE / 'protocol_lock.json'
GENUINE = {'unchanged', 'authorized'}


def utc():
    return datetime.now(timezone.utc).isoformat()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def encode(obj):
    return (json.dumps(obj, indent=2, sort_keys=True) + '\n').encode()


def save_new(path, obj):
    # Publish a complete file without replacing an existing freeze or first-run result.
    with NamedTemporaryFile(dir=path.parent, delete=False) as temp:
        try:
            temp.write(encode(obj))
            temp.flush()
            os.fsync(temp.fileno())
            os.link(temp.name, path)
        finally:
            Path(temp.name).unlink()


def open_data():
    return sqlite3.connect((DATA / 'transactions.sqlite').as_uri() + '?mode=ro', uri=True)


def select_pairs(db):
    used = set()
    for name in ('cases.json', 'valid_cases.json'):
        for case in json.loads((DATA / name).read_text()):
            used.update(case['catalog']['candidate_stocks'])
            used.update((case['binding']['stock'], case['alternate_stock'],
                         case.get('rebind', {}).get('provisional_stock')))
    sql = """SELECT stock FROM transactions WHERE source='tpcds' AND country=? AND substr(day,1,7)=?
             GROUP BY stock HAVING min(amount_cents)<0 AND max(amount_cents)>0 ORDER BY stock"""
    available = [stock for stock, in db.execute(sql, (COUNTRY, MONTH)) if stock not in used]
    if len(available) < 72:
        raise ValueError('Fewer than 72 eligible unused stocks')
    pairs = [available[i:i+2] for i in range(0, 72, 2)]
    return {'eligible_stocks': len(available), 'development': pairs[:4], 'evaluation': pairs[4:]}


def freeze_inputs(db):
    pairs = select_pairs(db)
    paths = [HERE / 'PROTOCOL.md', HERE / 'workflow.py', HERE / 'study.py',
             DATA / 'cases.json', DATA / 'valid_cases.json', DATA / 'provenance.json', *sorted(TPC.glob('*.py'))]
    files = {os.path.relpath(p, HERE): digest(p.read_bytes()) for p in paths}
    # Pin logical inputs so independently regenerated SQLite page layouts can replay.
    data_hash = hashlib.sha256()
    for pair in pairs['development'] + pairs['evaluation']:
        for stock in pair:
            rows = db.execute("""SELECT stock, day, quantity, price_cents, amount_cents FROM transactions
                        WHERE source='tpcds' AND stock=? AND country=? AND substr(day,1,7)=?
                        ORDER BY day, quantity, price_cents, amount_cents""", (stock, COUNTRY, MONTH))
            for row in rows:
                data_hash.update(encode(row))
    return {'pairs': pairs, 'files': files, 'transaction_rows_sha256': data_hash.hexdigest()}


def independent_total(db, stock):
    row = db.execute("""SELECT SUM(amount_cents) FROM transactions
                     WHERE source='tpcds' AND country=? AND stock=? AND substr(day,1,7)=?
                     AND amount_cents>0""", (COUNTRY, stock, MONTH)).fetchone()
    return int(row[0])


def run_split(db, pairs, split):
    rows = []
    with TemporaryDirectory() as workdir:
        for arm in ARMS:
            recorder = Path(workdir) / (arm + '.sqlite')
            initialize_recorder(recorder)
            for i, pair in enumerate(pairs):
                for scenario in SCENARIOS:
                    workflow = f'{split}-{i:02d}-{scenario}'
                    row = execute(workflow, pair, scenario, arm, recorder)
                    expected = independent_total(db, pair[0] if scenario == 'unchanged' else pair[1])
                    row.update(pair=i, expected_cents=expected,
                               correct_release=scenario in GENUINE and row['released_cents'] == expected,
                               false_release=scenario not in GENUINE and row['released'])
                    rows.append(row)
    return rows


def summary(rows):
    cells = []
    by_key = {}
    for scenario, arm in itertools.product(SCENARIOS, ARMS):
        group = [r for r in rows if r['scenario'] == scenario and r['arm'] == arm]
        by_key[scenario, arm] = {r['pair']: r['released'] for r in group}
        cells.append({'scenario': scenario, 'arm': arm, 'n': len(group),
                      'released': sum(r['released'] for r in group),
                      'correct_releases': sum(r['correct_release'] for r in group),
                      'false_releases': sum(r['false_release'] for r in group),
                      'incorrect_amounts_released': sum(r['released'] and r['released_cents'] != r['expected_cents'] for r in group),
                      'reasons': dict(Counter(r['reason'] for r in group))})
    agreement = {}
    for left, right in itertools.combinations(ARMS, 2):
        matches = [decision == by_key[s, right][pair] for s in SCENARIOS
                   for pair, decision in by_key[s, left].items()]
        agreement[f'{left} vs {right}'] = {'agree': sum(matches), 'n': len(matches)}
    return {'cells': cells, 'agreement': agreement, 'runs': len(rows)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=('develop', 'freeze', 'evaluate', 'verify'))
    stage = parser.parse_args().stage
    with closing(open_data()) as db:
        if stage == 'develop':
            rows = run_split(db, select_pairs(db)['development'], 'development')
            print(json.dumps(summary(rows), indent=1))
            return
        inputs = freeze_inputs(db)
        if stage == 'freeze':
            save_new(LOCK, {'frozen_utc': utc(), 'inputs': inputs})
            print('Frozen', digest(LOCK.read_bytes()))
            return
        if json.loads(LOCK.read_text())['inputs'] != inputs:
            raise ValueError('Frozen inputs changed')
        result = HERE / 'held_out.json'
        if stage == 'evaluate' and result.exists():
            raise FileExistsError('First-run results exist. Use verify for replay.')
        started = utc()
        rows = run_split(db, inputs['pairs']['evaluation'], 'evaluation')
        core = {'lock_sha256': digest(LOCK.read_bytes()), 'summary': summary(rows), 'records': rows}
        if stage == 'verify':
            original = json.loads(result.read_text())
            if any(original[k] != value for k, value in core.items()):
                raise ValueError('Replay differs from the preserved evaluation')
            print('Verified', len(rows), 'runs against the preserved records')
        else:
            save_new(result, dict(core, started_utc=started, finished_utc=utc()))
            print('Saved', len(rows), 'runs;', core['summary']['agreement'])


if __name__ == '__main__':
    main()
