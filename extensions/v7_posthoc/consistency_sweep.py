"""v7 post hoc (T6): consistency sweep over the v7 manuscript. Offline, US$0.
Extracts every number in the manuscript, checks derived relations against each other and against saved records, and runs the extension test suites.
  ../v5_datasets/.venv/bin/python -B consistency_sweep.py [path-to-docx]"""
import json, math, re, subprocess, sys
from pathlib import Path
import docx
HERE=Path(__file__).resolve().parent;V5=HERE.parent/'v5_datasets';ART=HERE.parents[1];OUT=HERE/'outputs'
DOC=Path(sys.argv[1]) if len(sys.argv)>1 else ART.parent/'ECF_Reframed/enterprise_context_fabric_submission_v7.docx'
d=docx.Document(DOC);paras=[p.text for p in d.paragraphs];cells=[[c.text for c in r.cells] for t in d.tables for r in t.rows]
text='\n'.join(paras+[c for r in cells for c in r])
J=lambda p:json.loads(Path(p).read_text())
# ---- every number in the manuscript (for the record)
nums=re.findall(r'(?<![\w.])-?\d[\d,]*\.?\d*%?',text)
(OUT/'manuscript_numbers.json').write_text(json.dumps({'document':DOC.name,'numeric_tokens':len(nums),'distinct':len(set(nums))},indent=1)+'\n')
res=[]
def chk(name,expected,found,why=''):
    ok=expected==found;res.append({'check':name,'expected':expected,'found':found,'ok':ok,'source':why})
    if not ok:print('MISMATCH',name,expected,found)
def has(s):return s in text
def wilson(k,n,z=1.96):
    p=k/n;den=1+z*z/n;c=(p+z*z/(2*n))/den;h=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/den;return round(max(0,c-h),4),round(c+h,4)
# ---- derived sums
chk('queries saved, 160 + 40 = 200',200,160+40,'Section 7.3');chk('queries, first workload 640 - 440',200,640-440)
chk('TPC-DS queries saved, 80 + 20 = 100',100,80+20);chk('requests 5,585 + 120 + 615',6320,5585+120+615,'Section 7.6')
chk('requests by workload 2,834 + 3,486',6320,2834+3486);chk('spend 3.75 + 6.39',10.14,round(3.75+6.39,2))
chk('haiku calls: first workload + TPC-DS',5585,(2834-120)+(3486-615),'Section 7.6');chk('TPC-DS haiku responses 3,486 - 615',2871,3486-615,'Section 7.6')
chk('second-model calls 600 + 15 smoke',615,600+15)
chk('shared unsupported W1 59 = 39 + 20',59,39+20,'Section 7.2');chk('release gap 159 - 80',79,159-80)
chk('TPC-DS extra releases 38 = 18 + 10 + 10',38,18+10+10);chk('Sonnet 4.6 unsupported 31 = 20 + 10 + 1',31,20+10+1)
wp=J(V5/'outputs/write_path_tpcds.json')['totals'];chk('write path retractions ECF 100, final-only 210',(100,210),(wp['ecf']['retractions'],wp['final_gate']['retractions']),'outputs/write_path_tpcds.json')
# ---- Table 14 (cost identity) totals, read from the manuscript table
t14=[r for r in cells if r and r[0]=='Fault class'];rows=[]
for t in d.tables:
    if t.rows[0].cells[0].text=='Fault class':rows=[[c.text for c in r.cells] for r in t.rows[1:]]
body=[r for r in rows if r[0]!='Total'];tot=[r for r in rows if r[0]=='Total'][0]
for j,nm in ((2,'runs W1'),(3,'avoided W1'),(4,'runs TPC-DS'),(5,'avoided TPC-DS')):
    chk(f'Table 14 total, {nm}',int(tot[j]),sum(int(r[j]) for r in body))
for r in body:
    if r[1]:chk(f'Table 14 row {r[0]}: runs x rule',int(r[3]),int(r[2])*int(r[1]));chk(f'Table 14 row {r[0]}: TPC-DS runs x rule',int(r[5]),int(r[4])*int(r[1]))
ci=J(V5/'outputs/cost_identity.json');chk('cost identity file mentions 160 and 80',True,'160' in json.dumps(ci) and '80' in json.dumps(ci))
# ---- point estimates = count differences / denominators
chk('W1 unsupported contrast (0-59)/320 in points',-18.4,round(-59/320*100,1));chk('W1 completion contrast (80-100)/280',-7.1,round(-20/280*100,1))
chk('TPC-DS unsupported contrast (0-28)/160',-17.5,round(-28/160*100,1));chk('TPC-DS completion (40-50)/140',-7.1,round(-10/140*100,1))
chk('Sonnet 4.6 unsupported (0-31)/160',-19.4,round(-31/160*100,1))
rp=J(V5/'outputs/repair_tpcds.json');c=rp['paired_contrasts']['oneshot']['ecf_repair_minus_final_c']['M4']
chk('repair paired queries per task = (320-400)/160',-0.5,round((320-400)/160,2));chk('repair paired point in file',-0.5,c['difference'])
chk('repair CI as printed (0.37 to 0.64)',(0.37,0.64),(round(-c['ci95'][1],2),round(-c['ci95'][0],2)))
# ---- Wilson bounds
chk('Wilson upper 0/128',0.0291,wilson(0,128)[1],'Section 7.10');chk('Wilson text 2.9%',True,has('2.9%'))
v=J(V5/'outputs/valid_set_tpcds.json')['overall'];chk('Wilson in valid-set file',[0,0.0291],v['ecf']['case_level_wilson95'])
# ---- repair arithmetic and new v7 numbers
a=J(HERE/'outputs/repair_accounting.json');R=a['rows']
chk('ECF repair calls = 480 + 50',530,480+R['ecf_repair|oneshot']['reproposal']);chk('resume calls = 480 + 150',630,480+R['final_c|oneshot']['reproposal']+(R['final_c|oneshot']['synthesis']-160))
chk('ECF repair one-shot calls in file',530,R['ecf_repair|oneshot']['model_calls']);chk('terminal calls from cache keys',480,a['reconcile']['terminal_ecf_model_calls']['counted_from_cache_keys'])
chk('re-proposals 50 + 100',150,R['ecf_repair|oneshot']['reproposal']+R['ecf_repair|persistent']['reproposal'])
for k,s in (('final_c','oneshot'),('final_c','persistent'),('final_a','oneshot'),('final_a','persistent')):pass
chk('retractions resume 110/390, rerun 210/590',(110,390,210,590),(R['final_c|oneshot']['retracted'],R['final_c|persistent']['retracted'],R['final_a|oneshot']['retracted'],R['final_a|persistent']['retracted']))
for needle in ('480','Against the 480-call baseline','(20/20)','20/40','Appendix D. Repair Accounting','publish ordinal','31 in all','Fifteen of the 615','A development test found a defect','7.8 to 7.10, 7.12 and 7.13','every saved trace set: first-workload shared services (320 runs)','the counting rule of Section 6.10','each run twice','The completion gap is entirely identity substitution.','and what does placement still change?','Disposition recount (post hoc)','all 640 records','derived from structure','Ethics approval and consent. Not applicable: the study involves no human participants. The public data are UCI Online Retail under CC BY 4.0, imported without customer identifiers. TPC-DS data are generated. All identities, permissions, and faults are synthetic.'):chk(f'manuscript contains "{needle}"',True,has(needle))
chk('manuscript no longer says "One v4 test"',False,has('One v4 test'));chk('no em dashes',0,text.count('—'))
ab=[p for p in paras if p.startswith('Multi-role analytical agents')][0];chk('abstract words <= 225',True,len(ab.split())<=225,f'{len(ab.split())} words')
# ---- test suites
py=sys.executable;counts={}
for name,folder,pat in (('v4','../v4_placement','test_v4_extension.py'),('tpcds','../v5_datasets','test_tpcds.py'),('gate','../v5_datasets','test_final_gate_condition.py'),('write','../v5_datasets','test_write_path.py'),
        ('valid','../v5_datasets','test_valid_set.py'),('idem','../v5_datasets','test_idempotent_session.py'),('neg','../v5_datasets','test_negative_controls.py'),('keyed','../v5_datasets','test_keyed_session.py'),
        ('ablation','../v5_datasets','test_ablation_gate.py'),('repair','../v5_datasets','test_repair_run.py'),('posthoc','.','test_posthoc.py')):
    o=subprocess.run([py,'-B','-m','unittest','discover','-s',str((HERE/folder).resolve()),'-p',pat],cwd=ART,capture_output=True,text=True)
    m=re.search(r'Ran (\d+) tests?',o.stderr);counts[name]=(int(m.group(1)),o.returncode==0)
fro=subprocess.run([py,'-B','-m','unittest','test_artifact'],cwd=ART,capture_output=True,text=True);fm=re.search(r'Ran (\d+) tests?',fro.stderr)
counts['frozen artifact']=(int(fm.group(1)),fro.returncode==0)
ext=sum(v[0] for k,v in counts.items() if k!='frozen artifact');v5n=sum(counts[k][0] for k in ('tpcds','gate','write','valid','idem','neg','keyed','ablation','repair'))
chk('all suites pass',True,all(v[1] for v in counts.values()),json.dumps(counts))
chk('extension tests = 29 + 80 + 4',ext,counts['v4'][0]+v5n+counts['posthoc'][0]);chk('frozen artifact tests',21,counts['frozen artifact'][0])
chk('manuscript test count text',True,has(f'{ext} development tests (29 for the placement study, 80 for the two-workload study, {counts["posthoc"][0]} for the post hoc checks)'),f'extension tests run: {ext}')
out={'document':DOC.name,'checks':res,'mismatches':[r for r in res if not r['ok']],'test_counts':counts}
(OUT/'consistency_sweep.json').write_text(json.dumps(out,indent=1)+'\n')
print(f"{len(res)} checks, {len(out['mismatches'])} mismatches; tests {counts}; extension total {ext}")
