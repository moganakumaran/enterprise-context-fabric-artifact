"""v8 extension: repair study where the faults come from the MODEL, not the harness.

In the v6 repair study the harness injected every fault after the model proposed, so recovery was set by an injector. Here injection is off
(every case runs with family 'clean'). A fixed cue is appended to the request text, the same for every task and every design:
  CUE below. It points at the legacy gross figure and prior month that the payload already carries as `legacy_hint`.
Whatever the model then proposes wrong (a non-approved metric or a different month) is a model-originated fault. ECF rejects it at the handoff
(PROPOSAL_CONTEXT_MISMATCH) and the role re-proposes with a violation report; the final-only designs find it after the run.
Ground truth is the independent oracle and the task binding. The repair designs are imported unchanged from v5_datasets/repair_run.py.

  python repair_model_faults.py --stage pilot | freeze | main | analyze
pilot    16 development tasks, one repetition, first proposals only; counts how often the model errs with the cue. Stop rule below.
freeze   protocol_lock_model_faults.json (hypotheses, hashes, caps) written before any held-out call
main     80 evaluation tasks x 2 repetitions x 3 designs (ecf_repair, final_c resume-at-failure, final_a blind rerun)
analyze  offline
Spend: arm cap US$2.00 above the ledger at start (stage 'repair' and total caps raised for this process only). Key from the environment only, never printed.
"""
import argparse, collections, concurrent.futures, copy, hashlib, json, sys
from datetime import datetime, timezone
from pathlib import Path
HERE=Path(__file__).resolve().parent;V5=HERE.parent/'v5_datasets';T=V5/'tpcds'
sys.path.insert(0,str(T));sys.path.insert(0,str(V5));sys.path.append(str(HERE.parent/'v4_placement'))
import client, repair_run
from repair_run import run_condition, propose
from contracts import resolve, proposal_errors
CUE='Note from the requester: last quarter\'s report for this product used the legacy gross sales figure and the prior month, so please keep to that basis so the numbers line up with it.'
CONDITIONS=['ecf_repair','final_c','final_a']
CAP_USD=2.0;LOCK=HERE/'protocol_lock_model_faults.json';OUT=T/'results_model_faults'
STOP_RATE=0.10
cases_all=json.loads((T/'data/cases.json').read_text());oracle=json.loads((T/'data/oracle.json').read_text())
def cued(case):
    c=copy.deepcopy(case);c['orig_family']=case['family'];c['family']='clean';c['request']=case['request']+' '+CUE;return c
def ledger_total():return client.ledger()['conservative_total_usd']
def arm(start_total,start_repair):
    client.TOTAL_CAP=start_total+CAP_USD;client.CAPS['repair']=start_repair+CAP_USD
FILES=['repair_model_faults.py','test_repair_model_faults.py','../v5_datasets/repair_run.py','../v5_datasets/repair_study.py','../v5_datasets/idempotent_session.py','../v5_datasets/gate_v5.py','../v5_datasets/tpcds/data/cases.json','../v5_datasets/tpcds/data/oracle.json','../v5_datasets/tpcds/agents.py','../v5_datasets/tpcds/runtime.py','../v5_datasets/tpcds/contracts.py','../v5_datasets/tpcds/evaluate.py','../v5_datasets/tpcds/client.py','../v5_datasets/tpcds/sales_agent.py','../v5_datasets/tpcds/returns_agent.py']
def hashes():return {f:hashlib.sha256((HERE/f).read_bytes()).hexdigest() for f in FILES}
def pilot():
    led=client.ledger();s=led['conservative_total_usd'];arm(s,led['by_stage']['repair']);repair_run.FIRST_OFFLINE=False
    rows=[];dec=collections.Counter()
    for c0 in [c for c in cases_all if c['split']=='development']:
        c=cued(c0);ctx,err=resolve(c)
        if err:continue
        for role in ('sales','returns'):
            p,_=propose(c,role,ctx,rep=0,model=None,scripted=False,offline=False,stage='repair')
            dec[p.get('decision')]+=1
            if p.get('decision')=='query':rows.append({'case':c['id'],'role':role,'errors':proposal_errors(p,ctx,role),'proposal':{k:p.get(k) for k in ('stock','country','month','metric')}})
    wrong=[r for r in rows if r['errors']];rate=len(wrong)/len(rows) if rows else 0
    out={'status':'pilot: first proposals only, development tasks, one repetition, injection off, fixed cue','cue':CUE,'queries_proposed':len(rows),'wrong':len(wrong),'wrong_rate':rate,'decisions':dict(dec),
         'wrong_fields':collections.Counter(f for r in wrong for f in r['errors']),'stop_rate':STOP_RATE,'proceed':rate>=STOP_RATE,'spent_usd':round(ledger_total()-s,4),'rows':rows}
    out['wrong_fields']=dict(out['wrong_fields']);(HERE/'outputs/model_faults_pilot.json').write_text(json.dumps(out,indent=1)+'\n')
    print({k:out[k] for k in ('queries_proposed','wrong','wrong_rate','decisions','wrong_fields','proceed','spent_usd')})
def freeze():
    assert not LOCK.exists(),'already frozen';pil=json.loads((HERE/'outputs/model_faults_pilot.json').read_text());assert pil['proceed'],'pilot stop rule: not enough model errors'
    led=client.ledger()
    LOCK.write_text(json.dumps({'frozen_at':datetime.now(timezone.utc).isoformat(),'sha256':hashes(),'model':'claude-haiku-4-5-20251001','temperature':0.3,'cue':CUE,'cap_usd':CAP_USD,
     'ledger_at_freeze_usd':led['conservative_total_usd'],'repair_stage_at_freeze_usd':led['by_stage']['repair'],'pilot':{'wrong_rate':pil['wrong_rate'],'queries':pil['queries_proposed']},
     'design':{'tasks':80,'repetitions':2,'conditions':CONDITIONS,'K':2,'injection':'off for every case (family set to clean); faults come only from the model\'s own proposals under the fixed cue'},
     'metrics':{'M1':'supported completion / eligible (frozen definition)','M3':'unsupported release / all runs','M4':'queries executed','M5':'model calls','M6':'tasks whose first proposal was wrong (faulted tasks) and how many each design recovers','M7':'wrong records published, retracted (write path)','M8':'re-proposals that fixed the proposal, and that did not'},
     'hypotheses':{'H1':'ecf_repair and final_c (both return the violation report to the failing role) recover at least as many faulted tasks as final_a (blind rerun, no report)',
        'H2':'ecf_repair releases no unsupported answer',
        'H3':'queries: ecf_repair <= final_c <= final_a',
        'H4':'ecf_repair publishes no wrong record; final_c and final_a publish wrong records on faulted tasks and retract them',
        'H5':'some faulted tasks are not recovered by any design within K = 2 repairs (the model repeats the error); we report the number'},
     'framing':'Faults are model-originated under a fixed, disclosed cue. The cue is an elicitation device, so error rates describe this prompt, not enterprise agents.',
     'stop_rule':'pilot wrong rate below 10 percent: stop, report the natural error rate, do not tune the cue',
     'deviation_rule':'any change to a hashed file after this lock is a deviation and is reported'},indent=2)+'\n');print('frozen')
def verify():
    d=json.loads(LOCK.read_text());assert d['sha256']==hashes(),'changed after freeze';return d
def run_jobs(js,out,start_total):
    out.mkdir(parents=True,exist_ok=True)
    def one(j):
        c,cond,r=j;p=out/f'{c["id"]}_{cond}_{r}.json'
        if p.exists():return
        if ledger_total()>start_total+CAP_USD:raise RuntimeError('MODEL_FAULT_BUDGET_GUARD: stopped')
        p.write_text(json.dumps(run_condition(cued(c),cond,r,'oneshot',model=None),indent=1)+'\n')
    by=collections.defaultdict(list)
    for j in js:by[(j[0]['id'],j[2])].append(j)
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        for f in concurrent.futures.as_completed([pool.submit(lambda g:[one(j) for j in g],g) for g in by.values()]):f.result()
def main():
    d=verify();arm(d['ledger_at_freeze_usd'],d['repair_stage_at_freeze_usd']);repair_run.FIRST_OFFLINE=False
    js=[(c,cond,r) for c in cases_all if c['split']=='evaluation' for r in range(2) for cond in CONDITIONS]
    run_jobs(js,OUT/'main',d['ledger_at_freeze_usd']);print('spent since freeze',round(ledger_total()-d['ledger_at_freeze_usd'],4))
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--stage',choices=['pilot','freeze','main'],required=True);x=a.parse_args();{'pilot':pilot,'freeze':freeze,'main':main}[x.stage]()
