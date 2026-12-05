"""Read-only review checks on the committed v8 manuscript: cross-reference resolution and prose numbers with no source. Offline, US$0.
Writes outputs/review_v8_checks.json. Sources searched for each prose number: table cells, all extensions/*/outputs JSON and CSV, and ledgers are not read.
  python review_v8_checks.py [docx]
"""
import json, re, subprocess, sys, tempfile, glob, collections
from pathlib import Path
import docx
from docx.table import Table
from docx.text.paragraph import Paragraph
HERE=Path(__file__).resolve().parent;REPO=HERE.parents[2]
if len(sys.argv)>1:DOCX=Path(sys.argv[1])
else:
    DOCX=Path(tempfile.mkdtemp())/'v8.docx';DOCX.write_bytes(subprocess.run(['git','show','v8:ECF_Reframed/enterprise_context_fabric_submission_v8.docx'],cwd=REPO,capture_output=True,check=True).stdout)
d=docx.Document(DOCX);items=[];heads=[];caps={};sec='front';ti=0
for el in d.element.body.iterchildren():
    tag=el.tag.split('}')[1]
    if tag=='p':
        p=Paragraph(el,d);t=p.text.strip()
        if not t:continue
        if p.style.name.startswith('Heading'):
            heads.append(t);sec=t;continue
        m=re.match(r'^(Table|Figure) (\d+)\.',t)
        if m:caps[f'{m.group(1)} {m.group(2)}']=t
        items.append((sec,t))
    elif tag=='tbl':
        ti+=1;tb=Table(el,d);items.append((sec,'[TABLE %d] '%ti+' | '.join(c.text for r in tb.rows for c in r.cells)))
# ---- cross references
nums_h={re.match(r'^(\d+(?:\.\d+)?)\.?\s',h).group(1) for h in heads if re.match(r'^\d+(?:\.\d+)?\.?\s',h)}
apps={re.match(r'^Appendix ([A-D])',h).group(1) for h in heads if h.startswith('Appendix')}|{re.match(r'^([A-D])\.\d',h).group(1)+'.'+re.match(r'^[A-D]\.(\d)',h).group(1) for h in heads if re.match(r'^[A-D]\.\d',h)}
bad=[];seen=collections.Counter()
for sec,t in items:
    if sec in('References',) or t.startswith('[TABLE'):pass
    for m in re.finditer(r'Sections? ((?:\d+(?:\.\d+)?)(?:(?:, | to | and )(?:\d+(?:\.\d+)?))*)',t):
        for n in re.findall(r'\d+(?:\.\d+)?',m.group(1)):
            seen['Section '+n]+=1
            if n not in nums_h:bad.append((sec,'Section '+n,t[max(0,m.start()-40):m.end()+30]))
    for m in re.finditer(r'(Table|Figure) (\d+)',t):
        k=f'{m.group(1)} {m.group(2)}';seen[k]+=1
        if k not in caps:bad.append((sec,k,t[max(0,m.start()-40):m.end()+30]))
    for m in re.finditer(r'Appendix ([A-D])',t):
        seen['Appendix '+m.group(1)]+=1
        if m.group(1) not in apps:bad.append((sec,'Appendix '+m.group(1),t[:80]))
# ---- prose numbers with no source
corpus=''
for p in glob.glob(str(HERE.parents[0]/'*/outputs/*'))+glob.glob(str(HERE.parents[0]/'*/outputs/*/*')):
    if p.endswith('review_v8_checks.json'):continue            # do not search the file this script writes
    try:corpus+=Path(p).read_text()+'\n'
    except Exception:pass
tabletxt='\n'.join(t for s,t in items if t.startswith('[TABLE'))
def variants(tok):
    v={tok,tok.replace(',','')}
    if '.' in tok or '%' in tok:v.add(tok.rstrip('%'))
    return v
unmatched=[]
for sec,t in items:
    if t.startswith('[TABLE') or sec in('References','front'):continue
    s=re.sub(r'\[\d+(?:[,–-]\s*\d+)*\]','',t);s=re.sub(r'Sections? [\d\., toand]+|Tables? \d+|Figures? \d+|Appendix [A-D]|\b[A-D]\.\d\b|\b(?:19|20)\d\d\b|claude-[\w.-]+|gpt-[\w.-]+|\bA[1-5]\b|\bE[0-5]\b|\bM[1-6]\b|\bRQ[1-4]\b','',s)
    for m in re.finditer(r'(?<![\w.])(?:US\$)?\d[\d,]*(?:\.\d+)?%?',s):
        tok=m.group(0);bare=tok.replace('US$','')
        if len(bare.replace(',','').rstrip('%'))<2:continue
        if not any(v in corpus or v in tabletxt for v in variants(bare)):unmatched.append((sec,tok,s[max(0,m.start()-45):m.end()+30].replace('\n',' ')))
(HERE/'outputs/review_v8_checks.json').write_text(json.dumps({'cross_ref_counts':dict(seen),'cross_ref_unresolved':bad,'headings':heads,'captions':caps,'prose_numbers_without_source':unmatched},indent=1,ensure_ascii=False))
print('headings',len(heads),'captions',len(caps),'cross-refs checked',sum(seen.values()),'unresolved',len(bad))
for b in bad:print('UNRESOLVED',b)
print('prose numbers with no source in tables or outputs:',len(unmatched))
for u in unmatched:print(' ',u[0][:28],'|',u[1],'|',u[2])
