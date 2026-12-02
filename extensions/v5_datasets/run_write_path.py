"""Run the write-path experiment on the TPC-DS main workload, offline only (US$0)."""
import collections, json, sys
from pathlib import Path
HERE=Path(__file__).resolve().parent;T=HERE/'tpcds'
from write_path import run_write_case, score_effects, CONDITIONS
MODEL='claude-haiku-4-5-20251001'
cases={c['id']:c for c in json.loads((T/'data/cases.json').read_text())};oracle=json.loads((T/'data/oracle.json').read_text())
saved={}
for d,conds in [('results/main',['shared','ecf']),('results_final_gate/main',['final_gate'])]:
    for p in (T/d).glob('*.json'):
        r=json.loads(p.read_text())
        if r['condition'] in conds:saved[(r['case_id'],r['replicate'],r['condition'])]=r
out=T/'results_write_path'/'main';out.mkdir(parents=True,exist_ok=True)
tot={c:collections.Counter() for c in CONDITIONS};fam={c:collections.defaultdict(collections.Counter) for c in CONDITIONS};fidelity_bad=[];keymis=[]
for c in [c for c in cases.values() if c['split']=='evaluation']:
    for rep in range(2):
        for cond in CONDITIONS:
            rec=run_write_case(c,cond,model=MODEL,replicate=rep)
            ref=saved[(c['id'],rep,'final_gate' if cond=='final_gate_deferred' else cond)]
            if rec['answer']!=ref['answer'] or rec['tool_executions']!=ref['tool_executions']:fidelity_bad.append((c['id'],rep,cond))
            if rec['model_cache_keys']!=ref['model_cache_keys'] and cond!='ecf':keymis.append((c['id'],rep,cond))
            s=score_effects(rec,c,oracle[c['id']]);tot[cond].update(s);fam[cond][c['family']].update(s);tot[cond]['workflows']+=1
            (out/f'{c["id"]}_{cond}_{rep}.json').write_text(json.dumps({**rec,'effect_score':s},indent=2)+'\n')
summ={'status':'Controlled write-path simulation; sandbox append-only outbox; model calls replayed from cache; US$0.',
      'workflows_per_condition':tot['ecf']['workflows'],'replay_fidelity_mismatches_vs_saved_records(answer,tool_executions)':len(fidelity_bad),
      'cache_key_mismatches_vs_saved(shared,final_gate)':len(keymis),
      'totals':{c:dict(v) for c,v in tot.items()},'by_family':{c:{f:dict(v) for f,v in sorted(d.items())} for c,d in fam.items()}}
(HERE/'outputs/write_path_tpcds.json').write_text(json.dumps(summ,indent=2)+'\n')
keys=['published','wrong_published','published_in_withheld_workflow','wrong_in_released_workflow','wrong_published_in_withheld_workflow','retractions','released_workflow','tool_executions']
print(json.dumps({'fidelity_mismatches':len(fidelity_bad),'first':fidelity_bad[:3],'key_mismatches':len(keymis)}))
for c in CONDITIONS:print(c,{k:tot[c][k] for k in keys})
