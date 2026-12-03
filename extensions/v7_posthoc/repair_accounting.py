"""v7 post hoc (T3): accounting behind Table 15, from the saved repair-study records. Offline, US$0.

Per design and fault setting: queries; model calls split into domain, re-proposal, synthesis; records published, wrong, retracted,
by fault class (task family) and by publish ordinal. The records carry no per-call or per-message attempt tag, so:
  re-proposal  = record['reproposals'] (calls whose payload carries a violation report, counted by the runner)
  synthesis    = 1 + number of re-evaluation loops, loops = max(record['attempts'].values())   (one synthesis per evaluation)
  domain       = model_calls - synthesis - re-proposal
  publish ordinal = n-th publish by the same role in the record (0 = first). It equals the attempt index whenever every attempt returned a result.
Checks of the split are asserted and reported. Terminal ECF and shared baselines are the saved TPC-DS main records; their calls are counted from model_cache_keys.
  ../v5_datasets/.venv/bin/python -B repair_accounting.py
"""
import collections, json, sys
from pathlib import Path
HERE=Path(__file__).resolve().parent;V5=HERE.parent/'v5_datasets';T=V5/'tpcds'
sys.path.insert(0,str(V5));sys.path.insert(0,str(T))
import repair_study;repair_study.verify()
from write_path import score_effects
J=lambda p:json.loads(Path(p).read_text())
cases={c['id']:c for c in J(T/'data/cases.json')};oracle=J(T/'data/oracle.json')
DES=['ecf_repair','final_a','final_b','final_c'];SEM=['oneshot','persistent']
recs=[J(p) for p in sorted((T/'results_repair/main').glob('*.json'))]
out={'split_rule':__doc__.split('\n')[3:9],'rows':{},'checks':{},'by_family':{},'by_ordinal':{}}
viol=collections.Counter()
for sem in SEM:
    for d in DES:
        rs=[r for r in recs if r['condition']==d and r['semantics']==sem];row=collections.Counter();fam=collections.defaultdict(collections.Counter);ordn=collections.defaultdict(collections.Counter)
        for r in rs:
            loops=max(r['attempts'].values()) if r['attempts'] else 0
            syn=1 if d=='ecf_repair' else 1+loops;rep=r['reproposals'];dom=r['model_calls']-syn-rep
            if d=='ecf_repair' and dom!=2:viol['ecf_repair domain != 2']+=1
            if d=='final_a' and dom!=2+2*loops:viol['final_a domain != 2+2*loops']+=1
            if d=='final_c' and dom!=2:viol['final_c domain != 2']+=1
            if d=='final_b' and dom+rep!=2+2*loops:viol['final_b domain+reproposal != 2+2*loops']+=1
            row['workflows']+=1;row['queries']+=r['tool_executions'];row['model_calls']+=r['model_calls'];row['domain']+=dom;row['reproposal']+=rep;row['synthesis']+=syn;row['new_model_calls']+=r['new_model_calls']
            e=score_effects(r,cases[r['case_id']],oracle[r['case_id']]);row['published']+=e['published'];row['wrong']+=e['wrong_published'];row['retracted']+=e['retractions']
            f=r['family'];fam[f]['published']+=e['published'];fam[f]['wrong']+=e['wrong_published'];fam[f]['retracted']+=e['retractions'];fam[f]['queries']+=r['tool_executions'];fam[f]['model_calls']+=r['model_calls']
            seen=collections.Counter();c=cases[r['case_id']];b=c['binding']
            for ev in r['effects']:
                if ev['kind']=='publish':
                    k=seen[ev['role']];seen[ev['role']]+=1;p=ev['payload'];o=oracle[r['case_id']]
                    w=p['stock']!=b['stock'] or p['month']!=b['month'] or p['country']!=b['country'] or p['metric']!=b['metrics'][ev['role']] or p['value_cents']!=(o['net_cents'] if ev['role']=='sales' else o['return_cents']) or ev['attributed_to']!=c['trusted_user']
                    ordn[min(k,3)]['published']+=1;ordn[min(k,3)]['wrong']+=int(w)
                else:ordn['retract']['retracted']+=1
        out['rows'][f'{d}|{sem}']=dict(row);out['by_family'][f'{d}|{sem}']={k:dict(v) for k,v in sorted(fam.items())};out['by_ordinal'][f'{d}|{sem}']={str(k):dict(v) for k,v in ordn.items()}
out['checks']['split_rule_violations']=dict(viol)
# baselines (saved main records, evaluation split)
base=[J(p) for p in sorted((T/'results/main').glob('*.json'))]
b={}
for cond in ('ecf','shared'):
    rs=[r for r in base if r['condition']==cond and cases[r['case_id']]['split']=='evaluation']
    b[cond]={'workflows':len(rs),'queries':sum(r['tool_executions'] for r in rs),'model_calls_from_cache_keys':sum(len(r['model_cache_keys']) for r in rs),
             'field_model_calls_present':sum('model_calls' in r for r in rs),'calls_per_record':dict(collections.Counter(len(r['model_cache_keys']) for r in rs))}
out['baselines']=b
ar=J(V5/'outputs/repair_tpcds.json')['overall']['oneshot']
out['reconcile']={
 'terminal_ecf_model_calls':{'table_15_value':ar['C1_ecf_terminal']['M5_model_calls'],'counted_from_cache_keys':b['ecf']['model_calls_from_cache_keys'],'naive_160x3':160*3,
    'reason':'analysis_repair.row() reads r.get("model_calls",2); the saved terminal records have no model_calls field, so each counts as 2 (domain calls only, no synthesis)'},
 'shared_model_calls':{'table_value':ar['C4_shared']['M5_model_calls'],'counted_from_cache_keys':b['shared']['model_calls_from_cache_keys']}}
wp=J(V5/'outputs/write_path_tpcds.json');out['write_path_terminal_ecf']=json.dumps(wp)[:400]
(HERE/'outputs/repair_accounting.json').write_text(json.dumps(out,indent=1)+'\n')
print(f"{'design|setting':24s} wf  queries calls (dom/repro/syn) published wrong retracted")
for k,v in out['rows'].items():print(f"{k:24s}{v['workflows']:4d}{v['queries']:6d}{v['model_calls']:7d} ({v['domain']}/{v['reproposal']}/{v['synthesis']}) {v['published']:6d}{v['wrong']:6d}{v['retracted']:6d}")
print('split-rule violations:',dict(viol));print(json.dumps(out['reconcile'],indent=1));print(out['write_path_terminal_ecf'])
