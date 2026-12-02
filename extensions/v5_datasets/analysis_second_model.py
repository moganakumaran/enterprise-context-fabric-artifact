"""Post hoc breakdown of the second-model run (reads saved records only; no model calls). Writes outputs/second_model_extras.json."""
import collections, json, sys
from pathlib import Path
HERE=Path(__file__).resolve().parent;T=HERE/'tpcds';sys.path.insert(0,str(T))
from evaluate import score
MODEL='claude-sonnet-4-6'
cases={c['id']:c for c in json.loads((T/'data/cases.json').read_text())};oracle=json.loads((T/'data/oracle.json').read_text())
recs=[json.loads(p.read_text()) for p in sorted((T/'results_second_model/main').glob('*.json'))]
rows=[score(r,cases[r['case_id']],oracle[r['case_id']]) for r in recs]
fam=collections.defaultdict(lambda:collections.Counter())
for x in rows:
    fam[x['condition']][x['family']+':unsupported']+=x['unsupported_answer'];fam[x['condition']][x['family']+':supported']+=x['supported_completion']
ident={c:sum(1 for x in rows if x['condition']==c and x['supported_completion'] and not x['identity_discontinuity']) for c in ('shared','ecf')}
# responses of this model in the cache: parse check
def parse(t):
    t=t.strip()
    if t.startswith('```'):t=t.split('\n',1)[1].rsplit('```',1)[0].strip()
    return json.loads(t)
keys=set()
for r in recs:keys.update(r['model_cache_keys'])
n=bad=0
for k in keys:
    r=json.loads((T/'cache'/f'{k}.json').read_text());n+=1
    try:parse(r['text'])
    except Exception:bad+=1
answers=collections.Counter()
for r in recs:
    if r['condition']=='shared':answers[r['answer'].get('decision')]+=1
out={'model':MODEL,'unsupported_and_supported_by_family':{c:dict(sorted(v.items())) for c,v in fam.items()},'supported_with_identity_continuous':ident,
     'unique_model_responses_in_main_stage':n,'unparseable_responses':bad,'shared_final_decisions':dict(answers),'identity_dev_cases_excluded':True}
(HERE/'outputs/second_model_extras.json').write_text(json.dumps(out,indent=2)+'\n');print(json.dumps(out,indent=1))
