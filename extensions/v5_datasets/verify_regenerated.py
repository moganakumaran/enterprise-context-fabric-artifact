"""Verify a regenerated TPC-DS database and rescore the saved legitimate-request evaluation."""
import argparse
import hashlib
import json
from pathlib import Path
import sqlite3

HERE = Path(__file__).resolve().parent
TPC = HERE / 'tpcds'
DATABASE = TPC / 'data/transactions.sqlite'
# Computed from the original SQLite file pinned in both experimental locks.
TRANSACTIONS_SHA256 = 'd6671bd5dc0ba154ebd4e915bd9f44ae2b0bd026e96e9d8d8859b8a25f7b6456'
VALID_LOCK_SHA256 = '9e6f3fb66bb7dd38afd5b29b5e2e2df661f14958259e6dc114edcdad2620ef5c'


def verify_protocol_files():
    valid_lock = HERE / 'valid_protocol_lock.json'
    if hashlib.sha256(valid_lock.read_bytes()).hexdigest() != VALID_LOCK_SHA256:
        raise ValueError('Legitimate-request protocol lock changed')
    for lock in (valid_lock, TPC / 'protocol_lock.json'):
        for name, expected in json.loads(lock.read_bytes())['sha256'].items():
            path = lock.parent / name
            if path != DATABASE and hashlib.sha256(path.read_bytes()).hexdigest() != expected:
                raise ValueError(f'Frozen file differs: {name}')


def verify_transactions(db):
    # The recipe assigns invoice labels by output position. Hash every other field
    # as an ordered multiset, retaining duplicate transaction lines.
    rows = db.execute('''SELECT source, stock, day, country, description, quantity,
                                price_cents, amount_cents FROM transactions
                         ORDER BY 1, 2, 3, 4, 5, 6, 7, 8''')
    digest = hashlib.sha256()
    count = 0
    for row in rows:
        line = json.dumps(row, ensure_ascii=False, separators=(',', ':'))
        digest.update((line + '\n').encode('utf-8'))
        count += 1
    if digest.hexdigest() != TRANSACTIONS_SHA256:
        raise ValueError('Regenerated transaction content differs from the frozen data')
    return count


def verify_reference_answers(db, prefix):
    cases = json.loads((TPC / f'data/{prefix}cases.json').read_bytes())
    oracle = json.loads((TPC / f'data/{prefix}oracle.json').read_bytes())
    for case in cases:
        binding = case['binding']
        actual = db.execute('''SELECT SUM(quantity * price_cents),
                                      SUM(MAX(-quantity * price_cents, 0)), COUNT(*)
                               FROM transactions WHERE source=? AND stock=? AND country=?
                                 AND substr(day, 1, 7)=?''',
                            (case['source'], binding['stock'], binding['country'], binding['month'])).fetchone()
        expected = oracle[case['id']]
        if actual != (expected['net_cents'], expected['return_cents'], expected['rows']):
            raise ValueError(f'Reference answer differs for {case["id"]}')
    return len(cases)


def verify(database):
    verify_protocol_files()
    with sqlite3.connect(database.resolve().as_uri() + '?mode=ro', uri=True) as db:
        count = verify_transactions(db)
        main_cases = verify_reference_answers(db, '')
        valid_cases = verify_reference_answers(db, 'valid_')
    from analysis_valid import summarize
    summary = summarize()
    if summary != json.loads((HERE / 'outputs/valid_set_tpcds.json').read_bytes()):
        raise ValueError('Rescored legitimate-request results differ from the published summary')
    print(f'Verified {count:,} transactions, {main_cases} main and {valid_cases} legitimate-request '
          f'reference answers, and all {summary["n_records"]:,} saved legitimate-request runs.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database', type=Path, default=DATABASE, help='regenerated transactions.sqlite')
    args = parser.parse_args()
    try:
        verify(args.database)
    except (OSError, sqlite3.Error, ValueError) as error:
        parser.exit(1, f'Verification failed: {error}\n')
