"""Replay recorded observations from local response caches; never send inference."""
import concurrent.futures, json
from pathlib import Path
from client import ledger
from run import freeze
from runtime import run_case

ROOT=Path(__file__).resolve().parent
FIELDS=['case_id','source','family','split','condition','replicate','mode','model','proposals','context','tool_results',
        'evidence_ledger','answer_before_guard','answer','events','handoffs','tool_executions','model_cache_keys']

def verify():
    freeze()
    before=ledger()
    cases={c['id']:c for c in json.loads((ROOT/'data/cases.json').read_text())}
    expected={'development':96,'main':960,'ablation':128,'transfer':64,'contracts':960}
    counts={}
    for stage,count in expected.items():
        files=sorted((ROOT/'results'/stage).glob('*.json'));assert len(files)==count,(stage,len(files),count)
        def replay(path):
            original=json.loads(path.read_text())
            current=run_case(cases[original['case_id']],original['condition'],model=original['model'],
                replicate=original['replicate'],stage='primary' if stage in ['main','development','contracts'] else stage,
                offline=True,scripted=stage=='contracts')
            for field in FIELDS:assert original[field]==current[field],(path.name,field)
            assert current['cost_usd']==0
            return True
        with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
            counts[stage]=sum(pool.map(replay,files))
        print(stage,counts[stage],flush=True)
    after=ledger();assert before==after
    assert after['conservative_total_usd']<=15
    report={'offline_replay_matches':counts,'ledger_unchanged':True,'protocol_hashes_match':True,'spending':after,
            'replay_comparison':'All semantic outputs, proposals, context, ledger, events, tool counts, and cache keys; timing and cache-hit fields excluded.'}
    (ROOT/'results/reproduction_verification.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))

if __name__=='__main__':verify()
