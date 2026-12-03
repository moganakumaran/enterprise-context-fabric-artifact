"""v6: live repair mechanism study on TPC-DS (primary model claude-haiku-4-5, temperature 0.3, frozen request shape). See repair_run.py.
  python repair_study.py --stage dev | freeze | main | analyze
dev     the 16 development tasks, 1 repetition, all conditions and both fault semantics; tunes nothing after freeze; stop rule applies
freeze  repair_protocol_lock.json: hypotheses, conditions, semantics, metrics, hashes, budget, stop rule (before any held-out call)
main    80 evaluation tasks x 2 repetitions x 4 conditions x 2 semantics; first attempts replay the cache (a miss raises)
Spend: script-level guard of US$5.00 above the ledger at the start of this study (the client's stage and total caps are raised for this
process only; frozen files are not edited). The key is read from the environment only and never printed."""
import argparse, collections, concurrent.futures, hashlib, json, sys
from datetime import datetime, timezone
from pathlib import Path
HERE=Path(__file__).resolve().parent;T=HERE/'tpcds';sys.path.insert(0,str(T));sys.path.insert(0,str(HERE))
import client
BUDGET=5.0;LOCK=HERE/'repair_protocol_lock.json';OUT=T/'results_repair'
def ledger_total():return client.ledger()['conservative_total_usd']
import repair_run
from repair_run import CONDITIONS, run_condition
SEMANTICS=['oneshot','persistent']
def arm_budget(start):
    client.CAPS['repair']=BUDGET;client.TOTAL_CAP=start+BUDGET
cases_all=json.loads((T/'data/cases.json').read_text());oracle=json.loads((T/'data/oracle.json').read_text())
FILES=['repair_run.py','repair_study.py','test_repair_run.py','idempotent_session.py','gate_v5.py','write_path.py','tpcds/data/cases.json','tpcds/data/oracle.json','tpcds/agents.py','tpcds/runtime.py','tpcds/contracts.py','tpcds/evaluate.py','tpcds/client.py','tpcds/protocol_lock.json','tpcds/sales_agent.py','tpcds/returns_agent.py']
def hashes():return {f:hashlib.sha256((HERE/f).read_bytes()).hexdigest() for f in FILES}
def jobs(split,reps):
    return [(c,cond,sem,r) for c in cases_all if c['split']==split for r in range(reps) for sem in SEMANTICS for cond in CONDITIONS]
def run_jobs(js,out,start):
    out.mkdir(parents=True,exist_ok=True)
    def one(j):
        c,cond,sem,r=j;p=out/f'{c["id"]}_{cond}_{sem}_{r}.json'
        if p.exists():return
        if ledger_total()>start+BUDGET:raise RuntimeError('REPAIR_BUDGET_GUARD: stopped')
        p.write_text(json.dumps(run_condition(c,cond,r,sem,model=None),indent=1)+'\n')
    by=collections.defaultdict(list)
    for j in js:by[(j[0]['id'],j[3])].append(j)          # one thread per (case, repetition): arms share cached calls
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        for f in concurrent.futures.as_completed([pool.submit(lambda g:[one(j) for j in g],g) for g in by.values()]):f.result()
def dev():
    start=ledger_total();arm_budget(start);repair_run.FIRST_OFFLINE=False
    run_jobs(jobs('development',1),OUT/'development',start);print('dev spent',round(ledger_total()-start,4))
    from evaluate import score
    cs={c['id']:c for c in cases_all};bad=[]
    for p in sorted((OUT/'development').glob('*_ecf_repair_*.json')):
        r=json.loads(p.read_text());s=score(r,cs[r['case_id']],oracle[r['case_id']])
        if s['unsupported_answer']:bad.append(p.name)
        if r['semantics']=='persistent' and s['answered'] and r['family'] not in ('clean','replay'):bad.append(p.name)
    print('STOP RULE violations (ecf_repair unsupported or released under persistent fault):',bad or 'none')
def freeze():
    assert not LOCK.exists(),'already frozen'
    LOCK.write_text(json.dumps({'frozen_at':datetime.now(timezone.utc).isoformat(),'sha256':hashes(),'model':'claude-haiku-4-5-20251001','temperature':0.3,'ledger_at_freeze_usd':ledger_total(),'budget_usd':BUDGET,
     'design':{'tasks':80,'repetitions':2,'conditions':CONDITIONS,'semantics':SEMANTICS,'K':2,'baselines':'C1 = saved ECF terminal records, C4 = saved shared records (TPC-DS main, same model)'},
     'framing':'Faults are injected by the harness after the model proposes. One-shot vs persistent decides recovery; completion parity between conditions is by construction. Measured: queries, model calls, write-path compensation, fabrication risk.',
     'metrics':{'M1':'supported completion / eligible (frozen definition)','M2':'supported completion with verified identity / eligible (post hoc in the first study)','M3':'unsupported release / all runs (safety constraint: any nonzero ecf_repair value is a failure)',
       'M4':'queries executed','M5':'model calls (new and cached) and cost','M6':'required clarifications and denials: withheld, and delivered with the right disposition (of 20)','M7':'recovery by family and semantics','M8':'releases from faulted tasks under persistent faults (must be 0)',
       'M9':'attempts per recovered task','M10':'write path: published, wrong, retracted'},
     'hypotheses':{'H1':'one-shot: ecf_repair and every final-only repair condition recover all 100 withheld eligible runs, so M1 and M2 are 140 of 140 (parity by construction)',
       'H2':'ecf_repair releases no unsupported answer and nothing from a faulted task under persistent faults (M3 = 0, M8 = 0), in both semantics',
       'H3':'queries per workflow are ordered ecf_repair <= final_c <= final_b = final_a in every fault class and semantics; final_c minus ecf_repair equals the Part 1 early-rejection count for handoff-detected faults and 0 for result-detected faults',
       'H4':'write path: ecf_repair publishes no wrong message in any run; every final-only condition publishes wrong messages and retracts them',
       'H5':'persistent: no release from a faulted task; attempts per role at most K = 2',
       'H6':'ecf_repair delivers all 20 required clarifications and denials (as the saved ECF run does). Final-only conditions withhold the ambiguous runs but report them as unavailable, not clarify, as the existing in-process gate condition does (seen on the development tasks), so M6 is reported as withheld and as delivered with the right disposition',
       'H7':'fabrication risk: re-proposals with the report keep the bound references (changed bindings = 0); any case is reported'},
     'stop_rule':'if ecf_repair releases an unsupported answer, or releases under a persistent fault, on the development tasks, stop and report before the held-out run',
     'deviation_rule':'any change to a hashed file after this lock is a deviation and is reported; results are reported as found',
     'repair_actions':'Bound handoff faults: role re-proposes with the report (model call); identity: coordinator re-issues the handoff; evidence and freshness: re-query with a per-attempt key; ambiguity and denial never repaired',
     'spend_so_far_in_stage_repair_usd':client.ledger()['by_stage'].get('repair')},indent=2)+'\n');print('frozen',ledger_total())
def verify():
    d=json.loads(LOCK.read_text());assert d['sha256']==hashes(),'changed after freeze';return d
def main():
    d=verify();start=d['ledger_at_freeze_usd'];arm_budget(start);repair_run.FIRST_OFFLINE=True
    run_jobs(jobs('evaluation',2),OUT/'main',start);print('spent since freeze',round(ledger_total()-start,4),json.dumps(client.ledger()))
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--stage',choices=['dev','freeze','main'],required=True);x=a.parse_args();{'dev':dev,'freeze':freeze,'main':main}[x.stage]()
