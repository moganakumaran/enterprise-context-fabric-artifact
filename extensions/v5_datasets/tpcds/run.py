"""Frozen, resumable stages. Scripted contract exercises are always labeled."""
import argparse, concurrent.futures, hashlib, json
from datetime import datetime, timezone
from pathlib import Path
from client import MODELS, ledger
from runtime import run_case
from evaluate import analyze
ROOT=Path(__file__).resolve().parent
FROZEN=['agents.py','sales_agent.py','returns_agent.py','runtime.py','contracts.py','evaluate.py','run.py','client.py','data/cases.json','data/oracle.json','data/transactions.sqlite']

def hashes():return {n:hashlib.sha256((ROOT/n).read_bytes()).hexdigest() for n in FROZEN}
def freeze():
    p=ROOT/'protocol_lock.json'
    if p.exists():
        assert json.loads(p.read_text())['sha256']==hashes(),'Protocol changed after freeze; do not mix runs.'
    else:p.write_text(json.dumps({'frozen_at':datetime.now(timezone.utc).isoformat(),'sha256':hashes(),'primary_model':MODELS['primary'],'transfer_model':MODELS['transfer'],
        'temperature':.3,'replicates':'Independent API samples; no seed parameter is sent.','main':{'cases':80,'conditions':['local','shared','ecf'],'repetitions':2},
        'subset_rule':'First two evaluation cases per source/family in the frozen file; 16 cases (not used for TPC-DS).',
        'inferential_unit':'case; repeats clustered; identical requests shared across matched arms','budget_usd':10,'evaluation_type':'Controlled laboratory benchmark on a TPC-DS-derived workload (v5 extension); not field validation; not a TPC Benchmark result.'},indent=2)+'\n')

def run(stage,offline=False,workers=6):
    cases=json.loads((ROOT/'data/cases.json').read_text());model=MODELS['transfer'] if stage=='transfer' else MODELS['primary']
    if stage=='development':cases=[c for c in cases if c['split']=='development'];conditions=['local','shared','ecf'];reps=1
    else:
        cases=[c for c in cases if c['split']=='evaluation'];conditions=['local','shared','ecf'];reps=2
        if stage in ['ablation','transfer']:cases=[c for c in cases if c['variant']<2]
        if stage=='ablation':conditions=['ecf','no_context','no_identity','no_evidence'];reps=1
        if stage=='transfer':conditions=['shared','ecf'];reps=1
        if stage=='contracts':conditions=['local','shared','ecf','no_context','no_identity','no_evidence'];reps=1
        if stage!='contracts':freeze()
    if stage!='contracts' and not offline:
        status=json.loads((ROOT/'results/model_preflight.json').read_text())
        label='transfer' if stage=='transfer' else 'primary'
        if not status[label]['available']:raise RuntimeError('MODEL_ACCESS_BLOCKED: refresh credential and rerun client.py --preflight; no inference issued.')
    directory=ROOT/'results'/stage;directory.mkdir(exist_ok=True)
    jobs=[(c,k,r) for c in cases for k in conditions for r in range(reps)]
    def one(job):
        c,k,r=job;p=directory/f'{c["id"]}_{k}_{r}.json'
        if p.exists():return 'existing'
        result=run_case(c,k,model=model if stage!='contracts' else None,replicate=r,
            stage='primary' if stage in ['main','development','contracts'] else stage,offline=offline,scripted=stage=='contracts')
        p.write_text(json.dumps(result,indent=2)+'\n');return 'complete'
    done=0
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        futures=[pool.submit(one,j) for j in jobs]
        for f in concurrent.futures.as_completed(futures):
            f.result();done+=1
            if done%24==0:print(json.dumps({'stage':stage,'completed':done,'total':len(jobs),'spending':ledger()}),flush=True)
    summary=analyze(stage);print(json.dumps(summary['summary'],indent=2));print(json.dumps(ledger(),indent=2))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--stage',choices=['development','main','ablation','transfer','contracts']);p.add_argument('--offline',action='store_true');p.add_argument('--freeze',action='store_true');p.add_argument('--workers',type=int,default=6);a=p.parse_args()
    if a.freeze:freeze()
    if a.stage:run(a.stage,a.offline,a.workers)
