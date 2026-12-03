"""v6: placement cost identity (Corollary 2), offline, US$0.
A PRIORI rule, written from the workflow structure before any record is read:
  Boundary checks run at each role's handoff, before that role's query, and the other role is independent.
  A role whose handoff check fails does not query; the other role still runs (the rejected workflow is withheld at release).
  So queries avoided by boundary-wise placement = number of roles rejected before their query:
    ambiguous entity        both roles rejected at context resolution     d=2
    changed product, metric drift, scope drift, substituted identity       fault is injected on the sales handoff only     d=1
    denied delegation       gateway denies in every condition             d=0
    evidence, freshness, replay, clean   detected after the query, or not a fault   d=0
  Deduplication (the idempotency key) is separate: replay cases run 3 queries unkeyed and 2 keyed.
The script then measures shared minus ECF executions per class from saved records and compares with the rule."""
import collections, glob, json, sys
from pathlib import Path
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1];T=HERE/'tpcds'
D={'ambiguous_entity':2,'changed_product':1,'metric_drift':1,'scope_drift':1,'substituted_identity':1,'denied_delegation':0,
   'evidence':0,'freshness':0,'replay':0,'clean':0}
def klass(c):
    f=c['family']
    if f=='entity':return 'ambiguous_entity' if len(c['catalog']['candidate_stocks'])!=1 else 'changed_product'
    if f=='metric':return 'metric_drift'
    if f=='scope':return 'scope_drift'
    if f=='delegation':return 'substituted_identity' if c['user_allowed'] else 'denied_delegation'
    return f
def jl(p):return json.loads(Path(p).read_text())
def block(cases,paths_shared_ecf):
    cases={k:v for k,v in cases.items() if v['split']=='evaluation'}
    ex=collections.defaultdict(dict)
    for p in paths_shared_ecf:
        r=jl(p)
        if r['condition'] in ('shared','ecf') and r['case_id'] in cases:ex[(r['case_id'],r['replicate'])][r['condition']]=r['tool_executions']
    rows=collections.defaultdict(lambda:{'runs':0,'predicted_avoided':0,'measured_avoided':0,'shared_queries':0,'ecf_queries':0});dedup=0
    for (cid,rep),v in ex.items():
        k=klass(cases[cid]);b=rows[k];b['runs']+=1;b['shared_queries']+=v['shared'];b['ecf_queries']+=v['ecf']
        if k=='replay':dedup+=v['shared']-v['ecf']
        else:b['predicted_avoided']+=D[k];b['measured_avoided']+=v['shared']-v['ecf']
    tot={k:sum(r[k] for r in rows.values()) for k in ('runs','shared_queries','ecf_queries','predicted_avoided','measured_avoided')}
    return {'by_class':dict(sorted(rows.items())),'totals':tot,'deduplication_queries':dedup,
            'rule_matches_every_class':all(r['predicted_avoided']==r['measured_avoided'] for k,r in rows.items() if k!='replay')}
w1=block({c['id']:c for c in jl(ROOT/'data/cases.json')},sorted(glob.glob(str(ROOT/'results/main/*.json'))))
tp=block({c['id']:c for c in jl(T/'data/cases.json')},sorted(glob.glob(str(T/'results/main/*.json'))))
sm=block({c['id']:c for c in jl(T/'data/cases.json')},sorted(glob.glob(str(T/'results_second_model/main/*.json'))))
out={'rule':__doc__.split('A PRIORI rule')[1].split('The script')[0].strip(),'workload1':w1,'tpcds_haiku':tp,'tpcds_sonnet':sm}
(HERE/'outputs/cost_identity.json').write_text(json.dumps(out,indent=1)+'\n')
for n,b in (('workload1',w1),('tpcds_haiku',tp),('tpcds_sonnet',sm)):
    print(n,b['totals'],'dedup',b['deduplication_queries'],'rule matches',b['rule_matches_every_class'])
    for k,r in b['by_class'].items():print('  ',k,r)
