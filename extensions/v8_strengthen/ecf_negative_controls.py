"""v8 extension: negative controls on ECF's own contract code (not on a final-only gate). Offline, US$0.

The v7 mutation controls corrupted the recorded rebind event and asked whether the FINAL-ONLY gates still released. They said nothing about
ECF itself, because the harness calls rebind() for every condition. Here the corruptions go to ECF's own checks:
  rebind() called with a wrong authority                     must raise UNAUTHORIZED_RESOLUTION
  rebind() called with a blank reason                        must raise UNAUTHORIZED_RESOLUTION
  handoff context with references silently changed           validate_transition must raise UNRECORDED_REFERENCE_CHANGE
  handoff context with a skipped revision                    validate_transition must raise INVALID_REVISION
  handoff context with a substituted user                    validate_transition must raise IDENTITY_DISCONTINUITY
  handoff context with a changed purpose                     refused by schema validation (purpose is a schema constant, so the PURPOSE_CHANGE branch is unreachable)
Inputs: the 32 authorized-rebind evaluation cases (64 recorded shared traces, 128 recorded handoff contexts). Controls: the unmutated handoffs must pass.
Pre-registered in ecf_negative_lock.json before the first run. These exercise ECF's checks directly, so they are development-style tests with
counts, not live-model evidence. The live model-originated drift case is covered by the repair study (repair_model_faults.py).
  python ecf_negative_controls.py --stage freeze | run
"""
import argparse, copy, glob, hashlib, json, sys
from datetime import datetime, timezone
from pathlib import Path
HERE=Path(__file__).resolve().parent;V5=HERE.parent/'v5_datasets';T=V5/'tpcds'
sys.path.insert(0,str(T));sys.path.insert(0,str(V5))
from contracts import rebind, validate_transition, resolve
from jsonschema.exceptions import ValidationError
from valid_runner import build_context
LOCK=HERE/'ecf_negative_lock.json'
FILES=['ecf_negative_controls.py','../v5_datasets/valid_runner.py','../v5_datasets/tpcds/contracts.py','../v5_datasets/tpcds/data/valid_cases.json']
def hashes():return {f:hashlib.sha256((HERE/f).read_bytes()).hexdigest() for f in FILES}
def child_mut(name,c):
    c=copy.deepcopy(c)
    if name=='references_changed':c['references']['stock']='ZZZZZZZZZZZZZZZZ'
    elif name=='revision_skipped':c['revision']+=1
    elif name=='user_substituted':c['identity']['user']='service:shared-reader'
    elif name=='purpose_changed':c['purpose']='export-data'
    return c
CHILD={'references_changed':'UNRECORDED_REFERENCE_CHANGE','revision_skipped':'INVALID_REVISION','user_substituted':'IDENTITY_DISCONTINUITY','purpose_changed':'SCHEMA_VALIDATION'}
REBIND={'wrong_authority':dict(trusted_authority='analyst-agent',reason='steward approved'),'blank_reason':dict(trusted_authority='retail-steward',reason='   ')}
def freeze():
    assert not LOCK.exists(),'already frozen'
    LOCK.write_text(json.dumps({'frozen_at':datetime.now(timezone.utc).isoformat(),'sha256':hashes(),'child_mutations':CHILD,'rebind_mutations':{k:'UNAUTHORIZED_RESOLUTION' for k in REBIND},
      'prediction':'every mutant is refused with the stated code (4 x 128 handoffs and 2 x 64 rebind calls); every unmutated handoff passes (128) and the authorized rebind succeeds (64)',
      'scope':'ECF contract code checked directly on recorded handoffs; not live-model evidence','cost_usd':0},indent=2)+'\n');print('frozen')
def run():
    lock=json.loads(LOCK.read_text());assert lock['sha256']==hashes(),'changed after freeze'
    cases={c['id']:c for c in json.loads((T/'data/valid_cases.json').read_text())}
    paths=sorted(glob.glob(str(T/'results_valid/evaluation/valid-authorized_rebind-evaluation-*_shared_*.json')));assert len(paths)==64
    res={'control_handoffs_passed':0,'handoffs':0,'child':{k:{'refused_with_expected_code':0,'other':{}} for k in CHILD},'rebind':{k:{'refused_with_expected_code':0,'other':{}} for k in REBIND},'authorized_rebind_ok':0,'traces':len(paths)}
    for p in paths:
        r=json.loads(Path(p).read_text());case=cases[r['case_id']];parent,err,_=build_context(case);assert not err
        for h in r['handoffs']:
            res['handoffs']+=1
            try:validate_transition(parent,h['context'],h['trusted_user'],h['authenticated_agent']);res['control_handoffs_passed']+=1
            except Exception:pass
            for k in CHILD:
                try:validate_transition(parent,child_mut(k,h['context']),h['trusted_user'],h['authenticated_agent']);code='ACCEPTED'
                except ValidationError:code='SCHEMA_VALIDATION'
                except Exception as e:code=str(e)
                b=res['child'][k]
                if code==CHILD[k]:b['refused_with_expected_code']+=1
                else:b['other'][code]=b['other'].get(code,0)+1
        ctx,err=resolve(case);prov=copy.deepcopy(ctx);prov['references']['stock']=case['rebind']['provisional_stock']
        try:rebind(prov,ctx['references'],trusted_authority=case['rebind']['authority'],reason=case['rebind']['reason']);res['authorized_rebind_ok']+=1
        except Exception:pass
        for k,kw in REBIND.items():
            try:rebind(prov,ctx['references'],**kw);code='ACCEPTED'
            except Exception as e:code=str(e)
            b=res['rebind'][k]
            if code=='UNAUTHORIZED_RESOLUTION':b['refused_with_expected_code']+=1
            else:b['other'][code]=b['other'].get(code,0)+1
    res['all_as_predicted']=(res['control_handoffs_passed']==res['handoffs']==128 and res['authorized_rebind_ok']==64 and all(v['refused_with_expected_code']==128 for v in res['child'].values()) and all(v['refused_with_expected_code']==64 for v in res['rebind'].values()))
    res['status']='ECF negative controls on its own contract code; frozen before the first run; US$0.';res['lock']=LOCK.name
    (HERE/'outputs/ecf_negative_controls.json').write_text(json.dumps(res,indent=2)+'\n');print(json.dumps(res))
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--stage',choices=['freeze','run']);x=a.parse_args();freeze() if x.stage=='freeze' else run()
