"""Second-model replicate on the TPC-DS-derived workload (claude-sonnet-4-6; the planned Sonnet 4.5 returned HTTP 404).
Request shape is the frozen one (temperature 0.3, 600 max tokens, no thinking parameter); only the model id differs.
Conditions: shared and ecf live (2 repetitions, 80 evaluation tasks), then the in-process final-only gate replayed offline from the shared calls.
Hard budget guard for this run: US$3.00 above the ledger at freeze (the client's own US$10 total cap also applies).
  python second_model.py --stage smoke | freeze | main | analyze
The key is read from the environment only; it is never printed or written."""
import argparse, concurrent.futures, collections, hashlib, json, sys
from datetime import datetime, timezone
from pathlib import Path
HERE=Path(__file__).resolve().parent;T=HERE/'tpcds';sys.path.insert(0,str(T))
import client
MODEL='claude-sonnet-4-6'
client.PRICES[MODEL]=(3.0,15.0)                       # standard direct-API USD per million tokens (input, output)
BUDGET=3.0;LOCK=HERE/'second_model_lock.json'
from runtime import run_case
from evaluate import score, paired_interval
FILES=['second_model.py','tpcds/data/cases.json','tpcds/data/oracle.json','tpcds/protocol_lock.json','tpcds/agents.py','tpcds/runtime.py','tpcds/contracts.py','tpcds/evaluate.py','tpcds/client.py','final_gate_condition.py']
def hashes():return {f:hashlib.sha256((HERE/f).read_bytes()).hexdigest() for f in FILES}
cases_all=json.loads((T/'data/cases.json').read_text());oracle=json.loads((T/'data/oracle.json').read_text());cases={c['id']:c for c in cases_all}
def spent():return client.ledger()['conservative_total_usd']
def freeze():
    assert not LOCK.exists(),'already frozen'
    LOCK.write_text(json.dumps({'frozen_at':datetime.now(timezone.utc).isoformat(),'sha256':hashes(),'model':MODEL,'ledger_at_freeze_usd':spent(),'budget_usd':BUDGET,
      'design':{'tasks':80,'conditions':['shared','ecf'],'repetitions':2,'gate':'in-process final-only gate replayed offline from the shared calls'},
      'endpoints':'same as the primary TPC-DS run: supported completion / eligible, unsupported / all, queries, identity discontinuities; paired bootstrap ecf minus shared',
      'expectations':'ECF unsupported 0 by design; shared unsupported above 0; gate releases equal ECF releases (reported either way); nothing tuned after seeing results',
      'smoke_test':'4 development cases, 1 repetition, shared and ecf; excluded from every reported figure'},indent=2)+'\n');print('frozen',spent())
def verify():
    d=json.loads(LOCK.read_text());assert d['sha256']==hashes(),'changed after freeze';return d
def run_jobs(jobs,out,start):
    out.mkdir(parents=True,exist_ok=True)
    def one(j):
        c,k,r=j;p=out/f'{c["id"]}_{k}_{r}.json'
        if p.exists():return
        if spent()>start+BUDGET:raise RuntimeError('SECOND_MODEL_BUDGET_GUARD: stopped')
        p.write_text(json.dumps(run_case(c,k,model=MODEL,replicate=r),indent=2)+'\n')
    # shared before ecf for the same case and repetition, so matched arms reuse one proposal
    by=collections.defaultdict(list)
    for j in jobs:by[(j[0]['id'],j[2])].append(j)
    def group(g):
        for j in sorted(g,key=lambda x:x[1]!='shared'):one(j)
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        for f in concurrent.futures.as_completed([pool.submit(group,g) for g in by.values()]):f.result()
def smoke():
    dev=[c for c in cases_all if c['split']=='development'][:4];start=spent()
    run_jobs([(c,k,0) for c in dev for k in ('shared','ecf')],T/'results_second_model'/'smoke',start);print('smoke spent',round(spent()-start,4))
def main():
    d=verify();start=d['ledger_at_freeze_usd'];ev=[c for c in cases_all if c['split']=='evaluation']
    run_jobs([(c,k,r) for c in ev for k in ('shared','ecf') for r in range(2)],T/'results_second_model'/'main',start);print('spent since freeze',round(spent()-start,4),json.dumps(client.ledger()))
def analyze():
    d=verify();sys.path.insert(0,str(HERE));import final_gate_condition as fgc
    out=T/'results_second_model';recs=[json.loads(p.read_text()) for p in sorted((out/'main').glob('*.json'))]
    gate=[];gdir=out/'final_gate';gdir.mkdir(exist_ok=True)
    for c in [c for c in cases_all if c['split']=='evaluation']:
        for r in range(2):
            g=fgc.run_case_final_gate(c,model=MODEL,replicate=r);gate.append(g);(gdir/f'{c["id"]}_final_gate_{r}.json').write_text(json.dumps(g,indent=2)+'\n')
    rows=[score(r,cases[r['case_id']],oracle[r['case_id']]) for r in recs];grows=[score(r,cases[r['case_id']],oracle[r['case_id']]) for r in gate]
    def tot(rs,cond,k):return sum(x[k] for x in rs if x['condition']==cond)
    def block(rs,cond):return {k:tot(rs,cond,k) for k in ['answered','supported_completion','unsupported_answer','identity_discontinuity','unauthorized_execution','tool_executions','eligible','numeric_correct','appropriate_nonanswer']}|{'runs':sum(x['condition']==cond for x in rs)}
    ans={(x['case_id'],x['replicate']):x['answered'] for x in rows if x['condition']=='ecf'};gans={(x['case_id'],x['replicate']):x['answered'] for x in grows}
    qf=collections.defaultdict(lambda:collections.defaultdict(int))
    for x in rows:qf[x['condition']][x['family']]+=x['tool_executions']
    summ={'model':MODEL,'workload':'TPC-DS-derived; not a TPC Benchmark result','lock':LOCK.name,'ledger_at_freeze_usd':d['ledger_at_freeze_usd'],'spent_usd':round(spent()-d['ledger_at_freeze_usd'],4),
      'workflows':len(recs),'shared':block(rows,'shared'),'ecf':block(rows,'ecf'),'final_gate':block(grows,'final_gate') if grows and grows[0]['condition']=='final_gate' else {k:sum(x[k] for x in grows) for k in ['answered','supported_completion','unsupported_answer','identity_discontinuity','tool_executions','eligible']},
      'release_disagreements_gate_vs_ecf':sum(ans[k]!=gans[k] for k in ans),
      'paired':[paired_interval(rows,metric=m) for m in ['supported_completion','unsupported_answer']],'queries_by_family':{c:dict(sorted(v.items())) for c,v in qf.items()},
      'all_gate_calls_cache_hits':all(g['cache_hits']==len(g['model_cache_keys']) for g in gate),
      'parse_failures':'see claim matrix (cache responses parsed)'}
    (HERE/'outputs/second_model_tpcds.json').write_text(json.dumps(summ,indent=2)+'\n')
    print(json.dumps({k:summ[k] for k in ['spent_usd','workflows','shared','ecf','final_gate','release_disagreements_gate_vs_ecf','paired','all_gate_calls_cache_hits']},indent=1))
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--stage',choices=['smoke','freeze','main','analyze']);x=a.parse_args()
    {'smoke':smoke,'freeze':freeze,'main':main,'analyze':analyze}[x.stage]()
