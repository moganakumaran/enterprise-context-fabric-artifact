"""First workload: replay the shared trajectory with ECF's idempotency key added (offline, US$0), then apply the v4 final-only gate to each
record. Uses the frozen ROOT runtime (a different module set from tpcds/), so run it as its own process.
Writes outputs/keyed_gate_first.json. Lock verified first."""
import collections, json, sys
from pathlib import Path
HERE=Path(__file__).resolve().parent;ART=HERE.parents[1];sys.path.insert(0,str(HERE))
from freeze_keyed import verify
verify()
sys.path.insert(0,str(ART));sys.path.append(str(ART/'extensions/v4_placement'))
import runtime
from keyed_session import make_keyed
runtime.ToolSession=make_keyed(runtime.ToolSession)
from evaluate import score
from final_gate import apply_gate
from analysis import request_view
MODEL='claude-haiku-4-5-20251001'
cases={c['id']:c for c in json.loads((ART/'data/cases.json').read_text())};oracle=json.loads((ART/'data/oracle.json').read_text())
saved={}
for p in (ART/'results/main').glob('*.json'):
    r=json.loads(p.read_text());saved[(r['case_id'],r['replicate'],r['condition'])]=r
recs=[];keymis=[]
for c in [c for c in cases.values() if c['split']=='evaluation']:
    for rep in range(2):
        r=runtime.run_case(c,'shared',model=MODEL,replicate=rep,offline=True)
        if r['model_cache_keys']!=saved[(c['id'],rep,'shared')]['model_cache_keys']:keymis.append((c['id'],rep))
        recs.append(apply_gate(request_view(c),r))
rows=[score(r,cases[r['case_id']],oracle[r['case_id']]) for r in recs]
tot=lambda k:sum(x[k] for x in rows)
fam=collections.defaultdict(int)
for r in recs:fam[r['family']]+=r['tool_executions']
famE=collections.defaultdict(int);famS=collections.defaultdict(int)
for (cid,rep,cond),r in saved.items():
    if cond=='ecf':famE[r['family']]+=r['tool_executions']
    if cond=='shared':famS[r['family']]+=r['tool_executions']
ans={(r['case_id'],r['replicate']):r['answer'].get('decision')=='answer' for r in recs}
ecf_ans={(k[0],k[1]):v['answer'].get('decision')=='answer' for k,v in saved.items() if k[2]=='ecf'}
summ={'workflows':len(recs),'paid_usd':0.0,'cache_key_mismatches_vs_saved_shared':len(keymis),
 'keyed_gate':{k:tot(k) for k in ['answered','supported_completion','unsupported_answer','identity_discontinuity','unauthorized_execution','tool_executions']}|{'eligible':tot('eligible')},
 'queries_by_family_keyed':dict(sorted(fam.items())),'queries_by_family_ecf':dict(sorted(famE.items())),'queries_by_family_shared_unkeyed':dict(sorted(famS.items())),
 'queries_ecf':sum(famE.values()),'queries_shared_unkeyed':sum(famS.values()),'release_disagreements_vs_ecf':sum(ecf_ans[k]!=ans[k] for k in ecf_ans)}
(HERE/'outputs/keyed_gate_first.json').write_text(json.dumps(summ,indent=2)+'\n')
print(json.dumps({k:summ[k] for k in ['workflows','cache_key_mismatches_vs_saved_shared','keyed_gate','queries_ecf','queries_shared_unkeyed','release_disagreements_vs_ecf']},indent=1))
print('keyed',summ['queries_by_family_keyed']);print('ecf  ',summ['queries_by_family_ecf'])
