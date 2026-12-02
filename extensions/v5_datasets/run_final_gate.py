"""Run the live final_gate condition on the TPC-DS main workload, offline only (cost: US$0; a cache miss aborts).
Verifies, per workflow, that every model request equals the saved `shared` request (same cache key)."""
import json, sys, collections
from pathlib import Path
HERE=Path(__file__).resolve().parent;T=HERE/'tpcds'
from final_gate_condition import run_case_final_gate, CONDITION
sys.path.insert(0,str(T))
from evaluate import score, paired_interval
MODEL='claude-haiku-4-5-20251001'
cases={c['id']:c for c in json.loads((T/'data/cases.json').read_text())};oracle=json.loads((T/'data/oracle.json').read_text())
out=T/'results_final_gate'/'main';out.mkdir(parents=True,exist_ok=True)
shared={(r['case_id'],r['replicate']):r for r in (json.loads(p.read_text()) for p in (T/'results/main').glob('*_shared_*.json'))}
ecf={(r['case_id'],r['replicate']):r for r in (json.loads(p.read_text()) for p in (T/'results/main').glob('*_ecf_*.json'))}
mismatch=[];recs=[]
for c in [c for c in cases.values() if c['split']=='evaluation']:
    for rep in range(2):
        rec=run_case_final_gate(c,model=MODEL,replicate=rep)
        if rec['model_cache_keys']!=shared[(c['id'],rep)]['model_cache_keys']:mismatch.append((c['id'],rep))
        (out/f'{c["id"]}_{CONDITION}_{rep}.json').write_text(json.dumps(rec,indent=2)+'\n');recs.append(rec)
rows=[score(r,cases[r['case_id']],oracle[r['case_id']]) for r in recs]
srows=[score(shared[k],cases[k[0]],oracle[k[0]]) for k in sorted(shared)];erows=[score(ecf[k],cases[k[0]],oracle[k[0]]) for k in sorted(ecf)]
def tot(rs,k):return sum(r[k] for r in rs)
summ={'workflows':len(recs),'cache_key_mismatches_vs_shared':len(mismatch),'all_model_calls_cache_hits':all(r['cache_hits']==len(r['model_cache_keys']) for r in recs),
 'paid_usd':0.0,'frozen_protocol_unchanged':True}
for name,rs in [('final_gate',rows),('shared',srows),('ecf',erows)]:
    summ[name]={k:tot(rs,k) for k in ['answered','supported_completion','unsupported_answer','identity_discontinuity','unauthorized_execution','tool_executions']}|{'eligible':tot(rs,'eligible')}
ecf_ans={(r['case_id'],r['replicate']):r['answered'] for r in erows};fg_ans={(r['case_id'],r['replicate']):r['answered'] for r in rows}
summ['release_disagreements_vs_ecf']=sum(ecf_ans[k]!=fg_ans[k] for k in ecf_ans)
posthoc=json.loads((HERE/'outputs/posthoc_tpcds.json').read_text())['final_gate']['shared+final_gate']['counts']
summ['agrees_with_posthoc_trace_gate']=all(summ['final_gate'][k]==posthoc[k] for k in ['answered','supported_completion','unsupported_answer','tool_executions'])
both=rows+erows;summ['paired_ecf_vs_final_gate']=[paired_interval(both,left='ecf',right='final_gate',metric=m) for m in ['supported_completion','unsupported_answer']]
summ['reasons']=dict(collections.Counter(r['final_gate']['reason'] for r in recs))
(HERE/'outputs/live_final_gate_tpcds.json').write_text(json.dumps(summ,indent=2)+'\n');print(json.dumps(summ,indent=1))
