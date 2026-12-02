"""TPC-DS: in-process final-only gate on the shared trajectory with ECF's idempotency key added (offline, US$0).
Writes tpcds/results_final_gate_keyed/main/*.json and outputs/keyed_gate_tpcds.json. Lock verified first."""
import collections, json, sys
from pathlib import Path
HERE=Path(__file__).resolve().parent;T=HERE/'tpcds'
sys.path.insert(0,str(HERE))
from freeze_keyed import verify
verify()
import final_gate_condition as fgc                      # imports tpcds runtime first
from keyed_session import make_keyed
fgc.ToolSession=make_keyed(fgc.ToolSession)
sys.path.insert(0,str(T))
from evaluate import score
MODEL='claude-haiku-4-5-20251001'
cases={c['id']:c for c in json.loads((T/'data/cases.json').read_text())};oracle=json.loads((T/'data/oracle.json').read_text())
load=lambda pat:{(r['case_id'],r['replicate']):r for r in (json.loads(p.read_text()) for p in (T/'results/main').glob(pat))}
shared=load('*_shared_*.json');ecf=load('*_ecf_*.json')
unkeyed={(r['case_id'],r['replicate']):r for r in (json.loads(p.read_text()) for p in (T/'results_final_gate/main').glob('*.json'))}
out=T/'results_final_gate_keyed'/'main';out.mkdir(parents=True,exist_ok=True)
recs=[];keymis=[]
for c in [c for c in cases.values() if c['split']=='evaluation']:
    for rep in range(2):
        r=fgc.run_case_final_gate(c,model=MODEL,replicate=rep)
        if r['model_cache_keys']!=shared[(c['id'],rep)]['model_cache_keys']:keymis.append((c['id'],rep))
        (out/f'{c["id"]}_final_gate_keyed_{rep}.json').write_text(json.dumps(r,indent=2)+'\n');recs.append(r)
rows=[score(r,cases[r['case_id']],oracle[r['case_id']]) for r in recs]
fam_q=collections.defaultdict(int);fam_q_unkeyed=collections.defaultdict(int)
for r in recs:fam_q[r['family']]+=r['tool_executions']
for r in unkeyed.values():fam_q_unkeyed[r['family']]+=r['tool_executions']
tot=lambda k:sum(x[k] for x in rows)
ecf_ans={k:v['answer'].get('decision')=='answer' for k,v in ecf.items()};ans={(r['case_id'],r['replicate']):r['answer'].get('decision')=='answer' for r in recs}
unk_ans={k:v['answer'].get('decision')=='answer' for k,v in unkeyed.items()}
summ={'workload':'TPC-DS-derived; not a TPC Benchmark result','workflows':len(recs),'paid_usd':0.0,'cache_key_mismatches_vs_shared':len(keymis),
 'all_model_calls_cache_hits':all(r['cache_hits']==len(r['model_cache_keys']) for r in recs),
 'keyed_gate':{k:tot(k) for k in ['answered','supported_completion','unsupported_answer','identity_discontinuity','unauthorized_execution','tool_executions']}|{'eligible':tot('eligible')},
 'queries_by_family_keyed':dict(sorted(fam_q.items())),'queries_by_family_unkeyed_gate':dict(sorted(fam_q_unkeyed.items())),
 'queries_ecf':sum(v['tool_executions'] for v in ecf.values()),'queries_shared':sum(v['tool_executions'] for v in shared.values()),
 'release_disagreements_vs_ecf':sum(ecf_ans[k]!=ans[k] for k in ecf_ans),'release_disagreements_vs_unkeyed_gate':sum(unk_ans[k]!=ans[k] for k in unk_ans)}
(HERE/'outputs/keyed_gate_tpcds.json').write_text(json.dumps(summ,indent=2)+'\n')
print(json.dumps({k:summ[k] for k in ['workflows','cache_key_mismatches_vs_shared','all_model_calls_cache_hits','keyed_gate','queries_ecf','queries_shared','release_disagreements_vs_ecf','release_disagreements_vs_unkeyed_gate']},indent=1))
print('by family keyed  ',summ['queries_by_family_keyed']);print('by family unkeyed',summ['queries_by_family_unkeyed_gate'])
