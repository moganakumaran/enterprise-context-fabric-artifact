"""v8 extension: second-provider replicate of the TPC-DS workload with OpenAI gpt-4.1-mini.

Mirrors second_model.py (Sonnet 4.6): conditions shared and ecf live, 80 evaluation tasks x 2 repetitions, then the in-process final-only gate
replayed offline from the shared calls. Frozen request shape: temperature 0.3, 600 output tokens, no tools, no thinking parameter. Only the provider
and model id differ. Prompts, runtime, tasks and scoring are the frozen TPC-DS ones, imported unchanged.
Data sent to the provider: synthetic TPC-DS-derived task prompts and the public catalog only. No personal data, no organisation data, no manuscript text.
Spend: own ledger (results_openai/spending_openai.sqlite), hard arm cap US$2.00; dry run from Haiku token counts estimated US$0.28 (US$0.37 with margin).
Key: OPENAI_API_KEY from the environment only; never printed.
  python second_provider_openai.py --stage smoke | freeze | main | analyze
"""
import argparse, collections, concurrent.futures, hashlib, json, sys
from datetime import datetime, timezone
from pathlib import Path
HERE=Path(__file__).resolve().parent;V5=HERE.parent/'v5_datasets';T=V5/'tpcds'
sys.path.insert(0,str(T));sys.path.insert(0,str(V5));sys.path.append(str(HERE.parent/'v4_placement'))
import openai_client as oc
import agents
agents.complete=oc.complete;agents.parse=oc.parse            # route the frozen agent code to the OpenAI client; nothing else changes
MODEL='gpt-4.1-mini';PRICE=(0.40,1.60)                        # standard tier, USD per 1M tokens (input, output), from OpenAI's pricing page, read 2026-12-04
oc.PRICES[MODEL]=PRICE
CAP_USD=2.0;LOCK=HERE/'second_provider_lock.json';OUT=HERE/'results_openai'
from runtime import run_case
from evaluate import score, paired_interval
cases_all=json.loads((T/'data/cases.json').read_text());oracle=json.loads((T/'data/oracle.json').read_text());cases={c['id']:c for c in cases_all}
FILES=['second_provider_openai.py','openai_client.py','test_openai_client.py','../v5_datasets/tpcds/data/cases.json','../v5_datasets/tpcds/data/oracle.json','../v5_datasets/tpcds/protocol_lock.json','../v5_datasets/tpcds/agents.py','../v5_datasets/tpcds/runtime.py','../v5_datasets/tpcds/contracts.py','../v5_datasets/tpcds/evaluate.py','../v5_datasets/final_gate_condition.py','../v4_placement/final_gate.py']
def hashes():return {f:hashlib.sha256((HERE/f).read_bytes()).hexdigest() for f in FILES}
def arm(start):oc.TOTAL_CAP=start+CAP_USD
def spent():return oc.conservative()
def freeze():
    assert not LOCK.exists(),'already frozen'
    LOCK.write_text(json.dumps({'frozen_at':datetime.now(timezone.utc).isoformat(),'sha256':hashes(),'provider':'OpenAI chat completions','model':MODEL,'prices_usd_per_1m_tokens':{'input':PRICE[0],'output':PRICE[1],'tier':'standard','source':'OpenAI pricing page, read 2026-12-04 via a fetch helper; verify against the live page'},
      'request_shape':{'temperature':0.3,'max_completion_tokens':600,'messages':'system + user','tools':'none','thinking':'none'},'ledger_at_freeze_usd':spent(),'cap_usd':CAP_USD,'dry_run_estimate_usd':0.284,
      'design':{'tasks':80,'conditions':['shared','ecf'],'repetitions':2,'gate':'in-process final-only gate replayed offline from the shared calls'},
      'endpoints':'same as the TPC-DS runs: supported completion / eligible, unsupported / all, queries, identity discontinuities; paired bootstrap ecf minus shared; release agreement gate vs ecf',
      'expectations':'ECF unsupported 0 by design; shared unsupported above 0; gate releases equal ECF releases; ECF queries below shared. Reported either way, nothing tuned after results',
      'stop_rules':'arm cap US$2.00 (hard); stop and report if more than 30 percent of unique responses do not parse',
      'smoke_test':'4 development cases, 1 repetition, shared and ecf; excluded from every reported figure',
      'data_sent':'synthetic TPC-DS-derived task prompts and the public catalog only'},indent=2)+'\n');print('frozen',spent())
def verify():
    d=json.loads(LOCK.read_text());assert d['sha256']==hashes(),'changed after freeze';return d
def run_jobs(jobs,out,start):
    out.mkdir(parents=True,exist_ok=True)
    def one(j):
        c,k,r=j;p=out/f'{c["id"]}_{k}_{r}.json'
        if p.exists():return
        if spent()>start+CAP_USD:raise RuntimeError('OPENAI_BUDGET_GUARD: stopped')
        p.write_text(json.dumps(run_case(c,k,model=MODEL,replicate=r),indent=2)+'\n')
    by=collections.defaultdict(list)
    for j in jobs:by[(j[0]['id'],j[2])].append(j)
    def group(g):
        for j in sorted(g,key=lambda x:x[1]!='shared'):one(j)
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        for f in concurrent.futures.as_completed([pool.submit(group,g) for g in by.values()]):f.result()
def smoke():
    start=spent();arm(start);dev=[c for c in cases_all if c['split']=='development'][:4]
    run_jobs([(c,k,0) for c in dev for k in ('shared','ecf')],OUT/'smoke',start);print('smoke spent',round(spent()-start,4),json.dumps(oc.ledger()))
    bad=n=0
    for p in (OUT/'smoke').glob('*.json'):
        r=json.loads(p.read_text())
        for k in r['model_cache_keys']:
            n+=1
            try:oc.parse(json.loads((HERE/'cache_openai'/f'{k}.json').read_text())['text'])
            except Exception:bad+=1
    print('smoke responses',n,'unparseable',bad)
def main():
    d=verify();start=d['ledger_at_freeze_usd'];arm(start);ev=[c for c in cases_all if c['split']=='evaluation']
    run_jobs([(c,k,r) for c in ev for k in ('shared','ecf') for r in range(2)],OUT/'main',start);print('spent since freeze',round(spent()-start,4),json.dumps(oc.ledger()))
def analyze():
    d=verify();import final_gate_condition as fgc;oc.TOTAL_CAP=0.0        # cap 0: the analysis cannot issue a request
    recs=[json.loads(p.read_text()) for p in sorted((OUT/'main').glob('*.json'))]
    gate=[];gdir=OUT/'final_gate';gdir.mkdir(exist_ok=True)
    for c in [c for c in cases_all if c['split']=='evaluation']:
        for r in range(2):
            g=fgc.run_case_final_gate(c,model=MODEL,replicate=r);gate.append(g);(gdir/f'{c["id"]}_final_gate_{r}.json').write_text(json.dumps(g,indent=2)+'\n')
    rows=[score(r,cases[r['case_id']],oracle[r['case_id']]) for r in recs];grows=[score(r,cases[r['case_id']],oracle[r['case_id']]) for r in gate]
    def blk(rs,cond):return {k:sum(x[k] for x in rs if x['condition']==cond) for k in ['answered','supported_completion','unsupported_answer','identity_discontinuity','unauthorized_execution','tool_executions','eligible','numeric_correct','appropriate_nonanswer']}|{'runs':sum(x['condition']==cond for x in rs)}
    ans={(x['case_id'],x['replicate']):x['answered'] for x in rows if x['condition']=='ecf'};gans={(x['case_id'],x['replicate']):x['answered'] for x in grows}
    qf=collections.defaultdict(lambda:collections.defaultdict(int))
    for x in rows:qf[x['condition']][x['family']+('' )]+=x['tool_executions']
    keys=set()
    for r in recs:keys.update(r['model_cache_keys'])
    bad=0
    for k in keys:
        try:oc.parse(json.loads((HERE/'cache_openai'/f'{k}.json').read_text())['text'])
        except Exception:bad+=1
    fam=collections.defaultdict(collections.Counter)
    for x in rows:fam[x['condition']][x['family']+':unsupported']+=x['unsupported_answer'];fam[x['condition']][x['family']+':supported']+=x['supported_completion']
    ident={c:sum(1 for x in rows if x['condition']==c and x['supported_completion'] and not x['identity_discontinuity']) for c in ('shared','ecf')}
    summ={'provider':'OpenAI','model':MODEL,'workload':'TPC-DS-derived; not a TPC Benchmark result','lock':LOCK.name,'ledger_at_freeze_usd':d['ledger_at_freeze_usd'],'spent_usd':round(spent()-d['ledger_at_freeze_usd'],4),
      'workflows':len(recs),'shared':blk(rows,'shared'),'ecf':blk(rows,'ecf'),'final_gate':{k:sum(x[k] for x in grows) for k in ['answered','supported_completion','unsupported_answer','identity_discontinuity','tool_executions','eligible']},
      'release_disagreements_gate_vs_ecf':sum(ans[k]!=gans[k] for k in ans),'paired':[paired_interval(rows,metric=m) for m in ['supported_completion','unsupported_answer']],
      'queries_by_family':{c:dict(sorted(v.items())) for c,v in qf.items()},'unique_responses':len(keys),'unparseable_responses':bad,'supported_with_identity_continuous':ident,
      'unsupported_and_supported_by_family':{c:dict(sorted(v.items())) for c,v in fam.items()},'all_gate_calls_cache_hits':all(g['cache_hits']==len(g['model_cache_keys']) for g in gate)}
    (HERE/'outputs/second_provider_openai.json').write_text(json.dumps(summ,indent=2)+'\n')
    print(json.dumps({k:summ[k] for k in ['spent_usd','workflows','shared','ecf','final_gate','release_disagreements_gate_vs_ecf','paired','unique_responses','unparseable_responses','all_gate_calls_cache_hits']},indent=1))
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--stage',choices=['smoke','freeze','main','analyze']);x=a.parse_args()
    {'smoke':smoke,'freeze':freeze,'main':main,'analyze':analyze}[x.stage]()
