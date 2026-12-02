"""v5 extension: POST HOC final-only gate and identity-conjoined endpoint on the TPC-DS main traces.

Offline; reads saved records only; no model requests. Reuses the v4 gate (extensions/v4_placement/final_gate.py,
unchanged) and the frozen outcome definitions (tpcds/evaluate.py, a copy of the frozen file with only the source list changed).
The gate is applied to saved traces, so it supports no latency, cost, or end-to-end claim.
  .venv/bin/python analysis_tpcds.py
"""
from __future__ import annotations
import collections, hashlib, json, sys
from pathlib import Path
HERE=Path(__file__).resolve().parent;T=HERE/'tpcds';V4=HERE.parent/'v4_placement'
sys.path.insert(0,str(T))
from evaluate import score, paired_interval          # tpcds copy, imported first so later imports reuse it
sys.path.append(str(V4))
from final_gate import apply_gate                      # v4 gate, unchanged
from analysis import request_view, add_posthoc, counts  # v4 helpers, unchanged
KEYS=['answered','numeric_correct','supported_completion','unsupported_answer','appropriate_nonanswer','identity_discontinuity',
      'unauthorized_execution','tool_executions','supported_completion_identity','released_identity_not_verified',
      'released_identity_substituted','released_identity_unverifiable']
def load(stage):return [json.loads(p.read_text()) for p in sorted((T/'results'/stage).glob('*.json'))]
def main():
    cases={c['id']:c for c in json.loads((T/'data/cases.json').read_text())};oracle=json.loads((T/'data/oracle.json').read_text())
    report={'status':'POST HOC supplementary analysis of saved TPC-DS main traces; primary endpoints unchanged.','workload':'TPC-DS-derived; not a TPC Benchmark result'}
    recs=load('main');rows=add_posthoc([score(r,cases[r['case_id']],oracle[r['case_id']]) for r in recs],recs,cases)
    frozen=json.loads((T/'results/main_scores.json').read_text())
    assert [{k:v for k,v in r.items() if k in frozen[0]} for r in rows]==frozen,'recomputed scores differ from saved main_scores.json'
    report['frozen_endpoints_recomputed_match_saved_scores']=True
    report['counts']=counts(rows,KEYS)
    report['paired_identity_conjoined_completion']=paired_interval(rows,metric='supported_completion_identity')
    idx={(r['case_id'],r['replicate'],r['condition']):r for r in rows};part=collections.Counter()
    for (cid,rep,cond),r in idx.items():
        if cond!='shared':continue
        e=idx[(cid,rep,'ecf')]
        if r['answered'] and not e['answered']:
            if not r['eligible']:part['released_on_clarify_or_deny_task']+=1
            elif r['supported_completion'] and r['identity_discontinuity']:part['supported_calculation_with_identity_drift']+=1
            elif r['unsupported_answer']:part['evidence_or_reference_failure']+=1
            else:part['other']+=1
        if e['answered'] and not r['answered']:part['ecf_only_release']+=1
    report['release_difference_partition']=dict(part)
    gate={}
    for base in ['shared','local']:
        gr=[r for r in recs if r['condition']==base]
        gated=[apply_gate(request_view(cases[r['case_id']]),r) for r in gr]
        grows=add_posthoc([score(g,cases[g['case_id']],oracle[g['case_id']]) for g in gated],gated,cases)
        ecf=[r for r in rows if r['condition']=='ecf'];both=grows+ecf;name=base+'+final_gate'
        rel=collections.defaultdict(dict)
        for r in both:rel[(r['case_id'],r['replicate'])][r['condition']]=r['answered']
        reasons=collections.Counter(g['final_gate']['reason'] for g in gated)
        gate[name]={'counts':counts(both,KEYS)[name],'gate_reasons':dict(sorted(reasons.items())),
            'paired_vs_ecf':[paired_interval(both,left='ecf',right=name,metric=m) for m in ['supported_completion','unsupported_answer']],
            'release_disagreements_vs_ecf':sum(1 for v in rel.values() if name in v and 'ecf' in v and v[name]!=v['ecf']),
            'task_repetitions_compared':sum(1 for v in rel.values() if name in v and 'ecf' in v)}
    report['final_gate']=gate
    q=collections.defaultdict(collections.Counter)
    for r in rows:q[r['family']][r['condition']]+=r['tool_executions']
    report['queries_by_family']={f:dict(v) for f,v in sorted(q.items())}
    report['queries_total']={c:sum(r['tool_executions'] for r in rows if r['condition']==c) for c in ['local','shared','ecf']}
    (HERE/'outputs/posthoc_tpcds.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=1));print('sha256',hashlib.sha256((HERE/'outputs/posthoc_tpcds.json').read_bytes()).hexdigest())
if __name__=='__main__':main()
