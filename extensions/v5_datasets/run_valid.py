"""Stages for the valid-request set. `development` is for debugging only; `freeze` writes valid_protocol_lock.json;
`evaluation` refuses to run unless the lock verifies. Live calls: shared and ecf only (US$10 cap enforced by tpcds/client.py).
Gate conditions replay the shared calls offline."""
import argparse, concurrent.futures, hashlib, json, sys
from datetime import datetime, timezone
from pathlib import Path
HERE=Path(__file__).resolve().parent;T=HERE/'tpcds';sys.path.insert(0,str(T))
from valid_runner import run_valid_case, CONDITIONS
from client import MODELS, ledger
LOCK=HERE/'valid_protocol_lock.json'
FILES=['valid_runner.py','gate_v5.py','run_valid.py','tpcds/data/valid_cases.json','tpcds/data/valid_oracle.json','tpcds/data/transactions.sqlite','tpcds/protocol_lock.json',
       'tpcds/agents.py','tpcds/runtime.py','tpcds/contracts.py','tpcds/evaluate.py','tpcds/client.py','../v4_placement/final_gate.py','../v4_placement/analysis.py']
def hashes():return {f:hashlib.sha256((HERE/f).read_bytes()).hexdigest() for f in FILES}
def freeze():
    assert not LOCK.exists(),'valid protocol already frozen'
    LOCK.write_text(json.dumps({'frozen_at':datetime.now(timezone.utc).isoformat(),'sha256':hashes(),'primary_model':MODELS['primary'],'temperature':.3,
      'evaluation':{'cases':128,'live_conditions':['shared','ecf'],'replayed_conditions':['final_gate_v4','final_gate_v5'],'repetitions':2},
      'endpoints':'false rejection = eligible request not answered; unsupported = answered but not supported completion; Wilson 95% intervals per condition and type',
      'development_rule':'24 development cases were used for debugging; they are excluded from every reported rate',
      'rebind_gate_note':'final_gate_v4 re-resolves from the catalog only and was expected to reject a legitimate rebind (code reading before any run); final_gate_v5 is the rebind-aware variant. Both are reported.',
      'budget_usd':10,'evaluation_type':'Held-out valid-request set; development tests are not held-out evidence.'},indent=2)+'\n');print('frozen')
def verify():
    lock=json.loads(LOCK.read_text());assert lock['sha256']==hashes(),'Valid protocol changed after freeze'
def run(stage,workers=4):
    split='development' if stage=='development' else 'evaluation'
    if stage=='evaluation':verify()
    cases=[c for c in json.loads((T/'data/valid_cases.json').read_text()) if c['split']==split];reps=1 if stage=='development' else 2
    d=T/'results_valid'/stage;d.mkdir(parents=True,exist_ok=True);model=MODELS['primary']
    jobs=[(c,k,r) for c in cases for k in ['shared','ecf'] for r in range(reps)]
    def one(j):
        c,k,r=j;p=d/f'{c["id"]}_{k}_{r}.json'
        if p.exists():return
        p.write_text(json.dumps(run_valid_case(c,k,model=model,replicate=r),indent=2)+'\n')
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        for f in concurrent.futures.as_completed([pool.submit(one,j) for j in jobs]):f.result()
    for c in cases:                                   # gate conditions: offline replay of the shared calls
        for r in range(reps):
            for k in ['final_gate_v4','final_gate_v5']:
                p=d/f'{c["id"]}_{k}_{r}.json'
                if not p.exists():p.write_text(json.dumps(run_valid_case(c,k,model=model,replicate=r),indent=2)+'\n')
    print(json.dumps(ledger()))
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--stage',choices=['development','evaluation','freeze']);a.add_argument('--workers',type=int,default=4);x=a.parse_args()
    freeze() if x.stage=='freeze' else run(x.stage,x.workers)
