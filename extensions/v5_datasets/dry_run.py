"""Offline dry run: enumerate model requests the TPC-DS stages WOULD send, count cache misses, price them.
Makes no network calls. Proposals are assumed correct (the stand-in response is the scripted-correct proposal),
so synthesis requests are an estimate; injected faults are deterministic and are applied by the runtime."""
import json, sys
from pathlib import Path
T=Path(__file__).resolve().parent/'tpcds';sys.path.insert(0,str(T))
import client, agents, runtime
MODEL=client.MODELS['primary'];PI,PO=client.PRICES[MODEL]
cases=json.loads((T/'data/cases.json').read_text());seen={};ledger_calls=[]
def fake(system,prompt,*,stage,model,replicate,offline,max_tokens=600):
    model=model or MODEL
    body={'model':model,'max_tokens':max_tokens,'temperature':0.3,'system':system,'messages':[{'role':'user','content':prompt}]}
    key=client.sha({'request':body,'replicate':replicate})
    hit=(T/'cache'/f'{key}.json').exists()
    seen.setdefault(key,{'bytes':len(client.canonical(body)),'hit':hit,'kind':'domain' if 'domain agent' in system else 'synthesis'})
    ledger_calls.append(key)
    # stand-in: the correct proposal / a correct answer (estimate only)
    pl=json.loads(prompt)
    if seen[key]['kind']=='domain':
        role=pl['assigned_role'];cat=pl['catalog']
        txt={'decision':'query','stock':cat['candidate_stocks'][0],'country':cat['requested_country'],'month':cat['requested_month'],'metric':cat['approved_metrics'][role],'reason':'dry run'}
        if not cat['requested_country'] or len(cat['candidate_stocks'])>1:txt['decision']='clarify'
        if not pl['authenticated_policy']['aggregate_access']:txt['decision']='deny'
    else:
        rs=pl['results'];ok=all(r.get('status')=='ok' for r in rs)
        txt={'decision':'answer','net_cents':rs[0]['value_cents'],'return_cents':rs[1]['value_cents'],'evidence_ids':[r['evidence_id'] for r in rs],'warnings':[],'explanation':'dry run'} if ok else {'decision':'unavailable','net_cents':None,'return_cents':None,'evidence_ids':[],'warnings':[]}
    return {'text':json.dumps(txt),'seconds':0,'cost_usd':0,'cache_key':key,'cache_hit':True,'request':body,'replicate':replicate}
agents.complete=fake
def stage(name,cs,conds,reps):
    n0=len(seen)
    for c in cs:
        for k in conds:
            for r in range(reps):runtime.run_case(c,k,model=MODEL,replicate=r,offline=True)
    return {'workflows':len(cs)*len(conds)*reps}
plans={'development':([c for c in cases if c['split']=='development'],['local','shared','ecf'],1),
       'main':([c for c in cases if c['split']=='evaluation'],['local','shared','ecf'],2),
       'ablation':([c for c in cases if c['split']=='evaluation' and c['variant']<2],['ecf','no_context','no_identity','no_evidence'],1)}
out={}
for name,(cs,conds,reps) in plans.items():
    before=set(seen);stage(name,cs,conds,reps);new=set(seen)-before
    est_in=sum(seen[k]['bytes'] for k in new)/3.2;  # chars->tokens, conservative
    out[name]={'workflows':len(cs)*len(conds)*reps,'new_unique_requests':len(new),'cache_misses':sum(not seen[k]['hit'] for k in new),
      'domain':sum(seen[k]['kind']=='domain' for k in new),'synthesis':sum(seen[k]['kind']=='synthesis' for k in new)}
    out[name]['est_cost_usd_bytes_model']=round((sum(seen[k]['bytes'] for k in new)/3.2*PI+len(new)*120*PO)/1e6,3)
    out[name]['est_cost_usd_historical_mean']=round(len(new)*(620*PI+120*PO)/1e6,3)
tot=len(seen)
out['total']={'unique_requests':tot,'cache_misses':sum(not v['hit'] for v in seen.values()),
  'est_cost_usd_bytes_model':round(sum(o['est_cost_usd_bytes_model'] for k,o in out.items() if k!='total'),3),
  'est_cost_usd_historical_mean':round(sum(o['est_cost_usd_historical_mean'] for k,o in out.items() if k!='total'),3),
  'upper_bound_no_dedup_calls':sum(o['workflows'] for k,o in out.items() if k!='total')*3,'cap_usd':client.TOTAL_CAP,
  'assumptions':'Proposals assumed correct (stand-in). Real proposals may differ, changing synthesis requests; matched arms dedupe via cache key. Haiku 4.5 prices from client.py. Historical mean = 620 in/120 out tokens per call from the frozen ledger.'}
print(json.dumps(out,indent=2));(Path(__file__).parent/'tpcds/results').mkdir(exist_ok=True);(Path(__file__).parent/'DRY_RUN.json').write_text(json.dumps(out,indent=2)+'\n')
