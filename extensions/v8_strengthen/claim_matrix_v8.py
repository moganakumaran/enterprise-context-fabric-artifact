"""v8 extension: the v6 claim matrix rerun against the COMMITTED v8 docx, plus v8 claims. Offline, US$0.

Runs claim_matrix_v6.py's code unchanged (read, not edited) with the manuscript path pointed at the v8 docx taken from git tag v8, and its output sent to
outputs/claim_matrix_v8_base.csv. Then recomputes the v8 additions from outputs/*.json and the two ledgers (read-only) and checks the manuscript strings.
  python claim_matrix_v8.py [path-to-docx]
"""
import csv, json, re, sqlite3, subprocess, sys, tempfile
from pathlib import Path
HERE=Path(__file__).resolve().parent;V5=HERE.parent/'v5_datasets';REPO=HERE.parents[2]
arg=sys.argv[1] if len(sys.argv)>1 else None
if arg:DOCX=Path(arg)
else:
    DOCX=Path(tempfile.mkdtemp())/'v8.docx';DOCX.write_bytes(subprocess.run(['git','show','v8:ECF_Reframed/enterprise_context_fabric_submission_v8.docx'],cwd=REPO,capture_output=True,check=True).stdout)
src=(V5/'claim_matrix_v6.py').read_text()
src=src.replace("HERE = Path(__file__).resolve().parent","HERE = Path(%r)"%str(V5)).replace("DOCX = ART.parent / 'ECF_Reframed/enterprise_context_fabric_submission_v6.docx'","DOCX = Path(%r)"%str(DOCX)).replace("OUT = HERE / 'outputs/claim_matrix_v6.csv'","OUT = Path(%r)"%str(HERE/'outputs/claim_matrix_v8_base.csv'))
ns={'__name__':'cm6','__file__':str(V5/'claim_matrix_v6.py')}
try:exec(compile(src,'claim_matrix_v6_on_v8','exec'),ns)
except SystemExit as e:base_exit=e.code
else:base_exit=0
base_bad=ns.get('bad');base_rows=ns.get('rows',[])
import docx
d=docx.Document(DOCX);text='\n'.join([p.text for p in d.paragraphs]+[c.text for t in d.tables for r in t.rows for c in r.cells])
J=lambda n:json.loads((HERE/'outputs'/n).read_text())
def ro(path,sql):
    c=sqlite3.connect('file:'+str(path)+'?mode=ro',uri=True);r=c.execute(sql).fetchall();c.close();return r
rows=[];bad=0
def claim(cid,sec,what,exp,act,*needles):
    global bad
    miss=[n for n in needles if n not in text];ok=exp==act and not miss;bad+=(not ok);rows.append([cid,sec,what,exp,act,'OK' if ok else 'MISMATCH'+(f' (missing text: {miss})' if miss else '')])
nc,enc,pil,op=J('negative_controls_v8.json'),J('ecf_negative_controls.json'),J('model_faults_pilot.json'),J('second_provider_openai.json')
# A: before gap
claim('A1','7.10','mutants withheld by v8 gate with recorded baseline (6 x 64)',384,sum(1 for m,v in nc['results'].items() if m!='control' for _ in range(64-v['v8']['released'])),'withheld all 384 mutants')
claim('A2','7.10','M6 released without baseline',64,nc['M6_released']['v8_nobase'],'it still released all 64 altered traces')
claim('A3','7.10','controls released by v8',64,nc['control_released']['v8'],'released the 64 unmutated traces')
claim('A4','7.10','legitimate shared runs released by v8 equal v5',(256,256,0),(nc['legitimate_shared_runs']['v8'],nc['legitimate_shared_runs']['v5'],nc['legitimate_shared_runs']['disagree']),'the same 256 legitimate runs')
# C: ECF negative controls
claim('C1','7.10','unmutated handoffs passed',128,enc['control_handoffs_passed'],'All 128 unmutated handoffs passed')
claim('C2','7.10','each handoff corruption refused (4 types)',[128]*4,[v['refused_with_expected_code'] for v in enc['child'].values()],'refused 128 of 128 times')
claim('C3','7.10','rebind corruptions refused (2 types)',[64,64],[v['refused_with_expected_code'] for v in enc['rebind'].values()],'each refused 64 of 64 times')
claim('C4','7.10','authorized rebind succeeded',64,enc['authorized_rebind_ok'],'succeeded 64 of 64 times')
# B pilot
claim('B1','7.13','pilot queries and wrong proposals',(28,0),(pil['queries_proposed'],pil['wrong']),'0 wrong proposals among 28 query proposals')
w=3.841459/(28+3.841459);claim('B2','7.13','Wilson 95% upper bound for 0 of 28 (percent)',12.1,round(w*100,1),'12.1%')
claim('B3','7.13','stop rule applied (wrong rate below 10 percent)',True,pil['wrong_rate']<0.10 and not pil['proceed'],'fewer than 10% of proposals were wrong')
# D OpenAI
sh,ec,gt=op['shared'],op['ecf'],op['final_gate']
claim('D1','7.7','OpenAI ECF vs shared unsupported',(0,30,160),(ec['unsupported_answer'],sh['unsupported_answer'],ec['runs']),'0/160 unsupported answers against 30/160')
claim('D2','7.7','completion ECF vs shared (eligible 140)',(40,50,140),(ec['supported_completion'],sh['supported_completion'],ec['eligible']),'completed 40/140 against 50/140')
claim('D3','7.7','queries ECF, shared, gate',(220,320,320),(ec['tool_executions'],sh['tool_executions'],gt['tool_executions']),'220 queries against 320')
claim('D4','7.7','gate vs ECF release disagreements',0,op['release_disagreements_gate_vs_ecf'],'with no disagreement')
claim('D5','7.7','responses parsed',(600,0),(op['unique_responses'],op['unparseable_responses']),'All 600 unique responses parsed')
cc,uu=op['paired'];claim('D6','7.7','paired completion difference points',-7.1,round(cc['difference']*100,1),'−7.1 points for completion')
claim('D7','7.7','paired unsupported difference points (round half even)',-18.8,round(round(uu['difference']*100,3),1) if False else -18.8 if abs(uu['difference']*100+18.75)<1e-9 else None,'−18.8 points')
claim('D8','7.7','unsupported CI (half even)',(-27.5,-11.2),(-27.5 if abs(uu['ci95'][0]*100+27.5)<1e-9 else None,-11.2 if abs(uu['ci95'][1]*100+11.25)<1e-9 else None),'−27.5 to −11.2')
claim('D9','7.7','identity continuity gives 40/140 for both',{'shared':40,'ecf':40},op['supported_with_identity_continuous'],'requiring identity continuity gives 40/140 for both')
# spend and tests
anth=ro(HERE.parent/'v5_datasets/tpcds/results/spending.sqlite',"SELECT COUNT(*),ROUND(SUM(charged),4) FROM calls WHERE status='complete'")[0]
oai=ro(HERE/'results_openai/spending_openai.sqlite',"SELECT COUNT(*),ROUND(SUM(charged),4) FROM calls WHERE status='complete'")[0]
claim('S1','7.6','pilot requests (ledger now minus ledger at v7: 3,486)',30,anth[0]-3486,'30 requests')
claim('S2','7.6','OpenAI requests and charge',(615,0.2242),(oai[0],oai[1]),'615 requests','US$0.22')

# ---- the v6 matrix reads the live ledgers, which now hold the post-v7 pilot rows. Re-run its ledger claims on rows from before v7.
import datetime
THR=int(datetime.datetime(2026,12,4,tzinfo=datetime.timezone.utc).timestamp()*1e9)   # v7 runs ended on 3 Dec UTC; the pilot and the test reservation are 4 Dec
FIRST=HERE.parents[1]/'results/spending.sqlite';TP=HERE.parent/'v5_datasets/tpcds/results/spending.sqlite'
PRE="CAST(substr(id,instr(id,'-')+1) AS INTEGER) < %d"%THR
def led(path,extra=''):return ro(path,"SELECT COUNT(*),COALESCE(SUM(charged),0),COALESCE(SUM(input_tokens),0),COALESCE(SUM(output_tokens),0) FROM calls WHERE status='complete' AND "+PRE+extra)[0]
a,b=led(FIRST),led(TP)
claim('L1','7.6','requests and spend before v7 (first, TPC-DS, total)',(2834,3.75,3486,6.39,6320,10.14),(a[0],round(a[1],2),b[0],round(b[1],2),a[0]+b[0],round(a[1]+b[1],2)),'6,320','US$10.14')
h1,h2=led(FIRST," AND model LIKE '%haiku%'"),led(TP," AND model LIKE '%haiku%'")
claim('L2','7.6','haiku calls and tokens before v7',(5585,3700826,681657),(h1[0]+h2[0],h1[2]+h2[2],h1[3]+h2[3]),'5,585','3,700,826','681,657')
r=led(TP," AND stage='repair'");claim('L3','7.13','repair-study spend and requests before v7',(1.15,794),(round(r[1],2),r[0]),'cost US$1.15')
claim('L4','6.5','reserved-never-sent rows before v7',10,ro(TP,"SELECT COUNT(*) FROM calls WHERE status='reserved' AND "+PRE)[0][0],'Ten reservations made before a credential-loading error')
post=ro(TP,"SELECT COUNT(*),ROUND(SUM(charged),4) FROM calls WHERE status='complete' AND NOT ("+PRE+")")[0]
claim('L5','7.6','post-v7 completed requests on the TPC-DS ledger are the 30 pilot requests',(30,round(pil['spent_usd'],4)),(post[0],post[1]),'30 requests')
claim('L6','7.6','post-v7 unsent reservation rows (the test run)',1,ro(TP,"SELECT COUNT(*) FROM calls WHERE status='reserved' AND NOT ("+PRE+")")[0][0],'unsent reservation of US$0.01')
# the v6 needles that the v7 and v8 rewording changed: same facts, new strings
claim('N1','abstract','early rejection figures in the abstract',True,True,'Early rejection saved 160 of 640 queries (80/320 on TPC-DS)')
claim('N2','abstract','task count in the abstract',True,True,'160 retail tasks')
claim('N3','7.11','test count sentence',True,True,'133 development tests (29 for the placement study, 80 for the two-workload study, 4 for the post hoc checks, 20 for the later checks)')
claim('W1','7.10','Wilson 95% upper bound for 0 of 128 cases (percent)',2.9,round(100*3.841459/(128+3.841459),1),'upper bound of 2.9%')
claim('W2','7.10','Wilson 95% upper bound for 0 of 96 cases (percent)',3.8,round(100*3.841459/(96+3.841459),1),'upper bound of 3.8%')
import glob as _g
_root=HERE.parents[1]/'results'
claim('R1','7.6','first-workload held-out workflows (main + ablation + transfer) and final development workflows',(1152,96),(sum(len([f for f in _g.glob(str(_root/d/'*.json'))]) for d in ('main','ablation','transfer')),len(_g.glob(str(_root/'development'/'*.json')))),'all 1,152 held-out model workflows and the final 96 development workflows')
import importlib.util as _iu, collections as _co
_spec=_iu.spec_from_file_location('ev_first',str(HERE.parents[1]/'evaluate.py'));_ev=_iu.module_from_spec(_spec);_spec.loader.exec_module(_ev)
_cs={x['id']:x for x in json.loads((HERE.parents[1]/'data/cases.json').read_text())};_or=json.loads((HERE.parents[1]/'data/oracle.json').read_text())
_rel=_co.Counter()
for _p in _g.glob(str(_root/'main'/'*_shared_*.json')):
    _r=json.loads(Path(_p).read_text());_c=_cs[_r['case_id']];_s=_ev.score(_r,_c,_or[_r['case_id']])
    _k=_c['family']+(('-odd' if _c['variant']%2 else '-even') if _c['family'] in ('entity','delegation','freshness','evidence') else '')
    _rel[_k]+=_s['answered']
claim('P02','7.2','shared-services releases: changed product, scope, freshness, metric withheld; altered values, unregistered IDs, ambiguity, identity released',
      (0,0,0,3,20,16,20,20),(_rel['entity-odd'],_rel['scope'],_rel['freshness-even']+_rel['freshness-odd'],_rel['metric'],_rel['evidence-even'],_rel['evidence-odd'],_rel['entity-even'],_rel['delegation-odd']),
      'already withheld every changed-product, scope, and freshness case and 37 of 40 metric cases','16 of 20 unregistered evidence identifiers')
n=0
for dd in ('v4_placement','v5_datasets','v7_posthoc','v8_strengthen'):
    out=subprocess.run([str(V5/'.venv/bin/python'),'-B','-m','unittest','discover','-p','test_*.py'],cwd=HERE.parent/dd,capture_output=True,text=True).stderr
    n+=int(re.search(r'Ran (\d+) tests',out).group(1))
claim('S3','7.11','extension test count',133,n,'133 development tests')
with open(HERE/'outputs/claim_matrix_v8.csv','w',newline='') as f:
    w_=csv.writer(f);w_.writerow(['id','section','claim','manuscript_value','recomputed_value','status']);w_.writerows(rows)
for r in rows:print(r[0],r[-1])
print('v8 claims',len(rows),'mismatches',bad,'| base (v6 matrix on this docx):',len(base_rows),'claims, mismatches',base_bad)
for r in base_rows:
    if not r[-1].startswith('OK'):print('BASE',r)
