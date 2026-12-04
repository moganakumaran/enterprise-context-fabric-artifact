"""v8 extension: rebind-aware gate that also checks the `before` fingerprint. Offline, US$0.

Written AFTER the v7 negative controls showed that gate_v5 releases an altered `before` fingerprint (M6, 64 of 64 released).
gate_v5.py is hash-locked, so this is a new file. It is a strict extension: it runs gate_check_v5 first and returns its decision and
reason unchanged unless v5 would release.

Finding while building it: the `before` fingerprint cannot be checked from the catalog and the recorded trace alone. The references a
rebind starts from are the pre-steward (provisional) ones. They are not in the catalog and no recorded handoff carries them. This is
assumption A4 (trace sufficiency) applied to rebind events. So the check has two forms:
  without a recorded baseline   chain check only: each later event's `before` equals the previous event's `after`.
  with trace['rebind_baseline']  a list holding the fingerprint of the references before each rebind, recorded by the context service when the
                                 rebind happened (a new trace field). Each event's `before` must equal its baseline entry.
A failure returns (False, 'rebind_before'). It reads only the recorded trace. No oracle, family or variant.
"""
from __future__ import annotations
import sys
from pathlib import Path
HERE=Path(__file__).resolve().parent;V5=HERE.parent/'v5_datasets'
sys.path.insert(0,str(V5/'tpcds'));sys.path.insert(0,str(V5))
from gate_v5 import gate_check_v5
def gate_check_v8(case,trace):
    ok,reason=gate_check_v5(case,trace)
    if not ok:return ok,reason
    events=trace.get('rebinds',[]);base=trace.get('rebind_baseline')
    if events:
        if base is not None and (len(base)!=len(events) or any(e.get('before')!=b for e,b in zip(events,base))):return False,'rebind_before'
        for prev,e in zip(events,events[1:]):
            if e.get('before')!=prev.get('after'):return False,'rebind_before'
    return True,'released'
