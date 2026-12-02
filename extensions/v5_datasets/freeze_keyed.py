"""Writes (once) and verifies keyed_protocol_lock.json: hashes of the new scripts and the pre-registered expectations."""
import hashlib, json, sys
from datetime import datetime, timezone
from pathlib import Path
HERE=Path(__file__).resolve().parent;LOCK=HERE/'keyed_protocol_lock.json'
FILES=['keyed_session.py','keyed_gate_tpcds.py','keyed_gate_first.py','final_gate_condition.py','../v4_placement/final_gate.py','../v4_placement/analysis.py']
def hashes():return {f:hashlib.sha256((HERE/f).read_bytes()).hexdigest() for f in FILES}
EXPECT={'tpcds':{'gate_queries':300,'ecf_queries':220,'early_rejection_remainder':80,'released':40,'unsupported':0,'release_disagreements_vs_ecf':0,
                 'only_replay_family_changes':True},
        'first':{'gate_queries':600,'ecf_queries':440,'early_rejection_remainder':160,'released':80,'unsupported':0,'release_disagreements_vs_ecf':0,
                 'only_replay_family_changes':True}}
def freeze():
    assert not LOCK.exists(),'already frozen'
    LOCK.write_text(json.dumps({'frozen_at':datetime.now(timezone.utc).isoformat(),'sha256':hashes(),'expectations':EXPECT,
      'design':'shared trajectory plus ECF idempotency key (case_id:role) via a ToolSession subclass; no ECF check added; offline replay; US$0',
      'if_expectations_fail':'report as found and change the manuscript text to match'},indent=2)+'\n');print('frozen')
def verify():
    assert LOCK.exists(),'freeze first';assert json.loads(LOCK.read_text())['sha256']==hashes(),'changed after freeze'
if __name__=='__main__':freeze()
