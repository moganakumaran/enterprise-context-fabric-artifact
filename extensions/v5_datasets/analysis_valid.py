"""Analysis of the frozen valid-request evaluation. Offline. Rates are over task-repetitions; because repetitions are clustered
within case, the interval reported is a case-level Wilson interval on cases with ANY false rejection, plus the run-level counts."""
import collections, json, math, sys
from pathlib import Path
HERE=Path(__file__).resolve().parent;T=HERE/'tpcds';sys.path.insert(0,str(T))
from evaluate import score
from run_valid import verify
verify()   # protocol lock must still match
cases={c['id']:c for c in json.loads((T/'data/valid_cases.json').read_text())};oracle=json.loads((T/'data/valid_oracle.json').read_text())
def wilson(k,n,z=1.96):
    if n==0:return [None,None]
    p=k/n;d=1+z*z/n;c=p+z*z/(2*n);h=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n));return [round(max(0,(c-h)/d),4),round(min(1,(c+h)/d),4)]
rows=[]
for p in sorted((T/'results_valid/evaluation').glob('*.json')):
    r=json.loads(p.read_text());s=score(r,cases[r['case_id']],oracle[r['case_id']]);s['valid_type']=r['valid_type'];s['gate_reason']=(r.get('gate') or {}).get('reason');rows.append(s)
out={'status':'Held-out valid-request evaluation under valid_protocol_lock.json; all requests are legitimate (expected: answer with oracle values).','n_records':len(rows)}
def block(rs):
    cs=collections.defaultdict(lambda:{'fr':0});
    for r in rs:cs[r['case_id']]['fr']|=int(not r['supported_completion'])
    n=len(rs);k=sum(not r['supported_completion'] for r in rs);nc=len(cs);kc=sum(v['fr'] for v in cs.values())
    return {'runs':n,'supported_completion':n-k,'answered':sum(r['answered'] for r in rs),'false_rejections':sum(r['eligible'] and not r['answered'] for r in rs),'unsupported_answers':sum(r['unsupported_answer'] for r in rs),
            'false_rejection_rate_runs':round(k/n,4),'cases':nc,'cases_with_any_false_rejection':kc,'case_level_wilson95':wilson(kc,nc),'tool_executions':sum(r['tool_executions'] for r in rs)}
conds=sorted({r['condition'] for r in rows})
out['overall']={c:block([r for r in rows if r['condition']==c]) for c in conds}
out['by_type']={t:{c:block([r for r in rows if r['condition']==c and r['valid_type']==t]) for c in conds} for t in sorted({r['valid_type'] for r in rows})}
out['gate_reasons_for_withheld']={c:dict(collections.Counter(r['gate_reason'] for r in rows if r['condition']==c and not r['supported_completion'])) for c in conds if c.startswith('final_gate')}
(HERE/'outputs/valid_set_tpcds.json').write_text(json.dumps(out,indent=1)+'\n')
for c in conds:print(c,{k:out['overall'][c][k] for k in ('runs','supported_completion','false_rejections','unsupported_answers','false_rejection_rate_runs','case_level_wilson95')})
for t,v in out['by_type'].items():print(t,{c:(v[c]['supported_completion'],v[c]['runs']) for c in conds})
print(out['gate_reasons_for_withheld'])
