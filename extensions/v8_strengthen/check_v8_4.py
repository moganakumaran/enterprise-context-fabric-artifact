"""Checks for v8.2: each of D1 to D16 applied (new strings present, old strings absent), citations in first-citation order, abstract length, dashes, RQ labels.
  python check_v8_4.py [docx]   (default: ECF_Reframed/enterprise_context_fabric_submission_v8_4.docx); v8.3 checks plus the audit package
"""
import re, sys
from pathlib import Path
import docx
HERE=Path(__file__).resolve().parent
P=Path(sys.argv[1]) if len(sys.argv)>1 else HERE.parents[2]/'ECF_Reframed/enterprise_context_fabric_submission_v8_4.docx'
d=docx.Document(P);paras=[p.text.strip() for p in d.paragraphs if p.text.strip()]
cells=[c.text for t in d.tables for r in t.rows for c in r.cells];text='\n'.join(paras+cells)
bad=[]
def has(s,why):
    if s not in text:bad.append(('missing',why,s[:70]))
def no(s,why):
    if s in text:bad.append(('still present',why,s[:70]))
has('We give a proof sketch that, under five assumptions','D1');has('we test the trace assumption and the no-retry assumption.','G2/R4');no('(A4) and the no-retry assumption (A3)','R4');has('written after the results, released exactly ECF’s answers','G1');has('under the same injected faults','G1');has('(by argument: a deferred commit cannot serve them)','G3');no('We prove that','D1')
has('On the declared faults, ECF released no unsupported answers (0/320)','D2');has('(a post hoc endpoint)','D2');has('On declared faults, ECF released 0/320','D2 conclusion')
has('showed which fault class each guards: carried contexts and trusted principals guard identity','E1 abstract');has('Hiding any of them let its fault class through (Section 7.12), except proposal references','D3 s8');has('hiding any other recorded element admitted its fault class','D3 s10');has('is consistent with the recorded trace meeting assumption A4','D3 RQ');no('each other recorded element mattered too','D3');no('Each of these was needed','D3');no('The experiment confirms that the recorded trace met','D3')
has('With injected one-shot faults and bounded repair','D4')
has('Proposition 1 restates, for analytical agent traces, the standard fact','D5');has('a restatement of release equivalence for agent traces','D5 table 1');has('(a standard monitoring result restated for agent traces)','D5 contribution')
has('A failing check withholds the answer and the failing role does not run again. Roles that do not depend on it still run.','D6');has('the queries that the failing boundaries guard','D6');no('No role proposes again','D6')
has('must first find the failing boundary in the trace (Section 7.13)','D7');no('has nothing to correct at release','D7')
has('Five assumptions are used.','D8');has('A3 enters through A2','D8');no('Five assumptions are needed','D8')
for s in ('OpenAI gpt-4.1-mini: shared services','OpenAI gpt-4.1-mini: full ECF','not recounted','The recount was not repeated for the OpenAI rows','The Sonnet rows of Table 9'):has(s,'D9')
has('0/128 (0/96 non-rebind)','D10');has('0 to 3.8% (non-rebind cases)','D10');has('no checks; rebind runs by construction','D10')
has('against designs that publish before the gate','D11');has('a deferred commit was not part of the repair study','D11');has('Under the stated assumptions, the same checks protect','D11')
has('Under persistent faults, each repairable role used both repairs.','D12');no('No role needed more than two repairs','D12')
has('The trace ablation and cost identity were not repeated for the OpenAI run','D14')
has('(sharing the declared preprocessing rules on TPC-DS)','D15')
has('which answers a design question','D16');has('Design question.','D16')
has('for legitimate requests, ECF and the rebind-aware gate rejected none of 128 cases','R3');has('reads on both workloads, and writes, legitimate requests, and repair on TPC-DS','R4')
has('The rebind-aware gate was written after reading the code (Section 6.9).','R6');has('For ECF and for shared services, the same count on the 96 non-rebind cases','R7')
has('as expected with a shared gateway','R8');has('has no release gate, so it never retracts','R9');has('The 12.1% bound exceeds the 10% criterion','R10')
has('(a post hoc endpoint).','R11 s8');has('(post hoc; Sections 7.2 and 7.7)','R11 s10');has('(Sections 6.7 and 7.8)','R12')
no('has no release decision','R9');no('make that comparison on two workloads','R4')
has('shows which fault class each one guards (Section 7.12)','E1 s8');has('So each of E1 to E4 guards a fault class that no other check covers','E1 7.12');has('In open mode, skipping a check releases its fault class by design','E1 7.12');has('shows which fault class each recorded element guards, on saved traces','E1 s9')
no('are each needed','E1');no('is therefore needed','E1');no('Each of E1 to E4 is therefore needed','E1');no('does, on saved traces of these workloads only','E1');no('which ones the gate needs','E1')
has('and so is comparing checking strategies on detection','E2');no('and comparisons between checking strategies are therefore prior work','E2')
has('The idempotency key is a deliberate exception','E3');no('not what the agents receive','E3')
has('under one-shot faults equal the early-rejection count','S2');has('released 28 unsupported answers and local integration 27','S3');has('was to stop if fewer than 10% of proposals were wrong','S5');has('The keys use the corrected session class of Section 7.11','S6');has('for both TPC-DS models (the table shows the primary model)','S7');has('(ECF’s rebind runs pass by construction)','S4')
has('The keyed row is the exact instance of Proposition 1.','R1');has('in the unkeyed gate rows, the absence of ECF’s idempotency key (Section 7.3)','R2')
has('should satisfy (proposed as design requirements)','R3');no('a released answer must satisfy','R3');has('ask the user, run a corrective action, or prompt self-examination [4]','R5')
has('Record by record, ECF’s 80 completions are the shared-services completions without a substituted identity.','R6');has('the outcome the obligations prescribe, with attribution treated as required','R7');no('withholding is the intended outcome','R7')
has('where placement could change which answers are released','R13');has('false-rejection evidence comes only from the clean and replay families','R14')
has('All conditions also use one synthesis prompt','P0-1');has('gateway checks and the prompted synthesis judgement but no deterministic checks','P0-1');no('gateway checks only','P0-1')
has('The shared synthesis prompt already withheld every changed-product, scope, and freshness case','P0-2');has('ledger integrity, the declared ambiguity policy, and identity continuity','P0-2')
has('at synthesis it checks that the answer’s values and cited evidence equal the accepted results','P1-1');no('Fresh at each returned result and again at synthesis','P1-1')
has('Under matched domain proposals, a shared synthesis prompt, and shared gateway authorization','P1-2');has('Domain proposals, the synthesis prompt, gateway authorization','P1-2')
has('which faults a prompted synthesis check already withholds and which need deterministic checks','P1-3');has('the deterministic checks added protection for ledger integrity, the ambiguity policy, and identity (post hoc)','P1-3')
rq=sorted(set(re.findall(r'\bRQ(\d)\b',text)));
if rq!=['1','2','3']:bad.append(('RQ labels',rq,''))
no('RQ4','D16')
# citations: first-citation order, all cited, list ascending
body=[];refs={}
inref=False
for p in paras:
    if p=='References':inref=True;continue
    if inref and p.startswith(('Appendix','Statements')):inref=False
    if inref:
        m=re.match(r'^\[(\d+)\] ',p)
        if m:refs[int(m.group(1))]=p
    else:body.append(p)
for t in d.tables:
    for r in t.rows:
        for c in r.cells:body.append(c.text)
first=[];seen=set()
for p in body:
    for m in re.finditer(r'\[(\d+(?:\s*[,–-]\s*\d+)*)\]',p):
        parts=re.split(r'\s*([,–-])\s*',m.group(1));nums=[]
        i=0
        while i<len(parts):
            n=int(parts[i]);nums.append(n)
            if i+2<len(parts) and parts[i+1] in '–-':nums+=list(range(n+1,int(parts[i+2])));nums.append(int(parts[i+2]));i+=3
            else:i+=2
        for n in nums:
            if n not in seen:seen.add(n);first.append(n)
cited=set(first)
if first!=sorted(first):bad.append(('first-citation order',first,''))
if cited!=set(refs):bad.append(('cited vs listed',sorted(cited^set(refs)),''))
if sorted(refs)!=list(range(1,28)):bad.append(('reference numbers',sorted(refs),''))
ab=[p for p in paras if p.startswith('Multi-role')][0];words=len(ab.split())
em=text.count('—');after=text.count('after v7')
print('abstract words',words,'| em dashes',em,'| "after v7"',after,'| first-citation order ok',first==sorted(first),'| refs',len(refs))
print('abstract length note: venue limit not applied (user decision), words =',words)
if em or after:bad.append(('residue',em,after))
for b in bad:print('PROBLEM',b)
print('checks complete,',len(bad),'problems')
