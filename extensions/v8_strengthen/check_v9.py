"""Checks for the v9 trim: nothing protected lost, every number of v8.4 still present in v9 or the supplement, references resolve.
  python check_v9.py
"""
import re, sys
from pathlib import Path
import docx
R = Path(__file__).resolve().parents[3] / 'ECF_Reframed'
def load(n):
    d = docx.Document(R / n); P = [p.text.strip() for p in d.paragraphs if p.text.strip()]
    T = [[[c.text.strip() for c in r.cells] for r in t.rows] for t in d.tables]; return d, P, T
d4, P4, T4 = load('enterprise_context_fabric_submission_v8_4.docx'); d9, P9, T9 = load('enterprise_context_fabric_submission_v9.docx'); dS, PS, TS = load('SUPPLEMENT_v9.docx')
def body(P):
    out = []
    for p in P:
        if p == 'References': break
        out.append(p)
    return out
txt4 = '\n'.join(body(P4)) + '\n' + '\n'.join(c for t in T4 for r in t for c in r)
txt9 = '\n'.join(P9) + '\n' + '\n'.join(c for t in T9 for r in t for c in r)
txtS = '\n'.join(PS) + '\n' + '\n'.join(c for t in TS for r in t for c in r)
bad = []
# 1 numbers
num = re.compile(r'(?<![\w.])(?:US\$)?\d[\d,]*(?:\.\d+)?%?')
clean = lambda xs: {x.rstrip(',') for x in xs}
n4 = clean(num.findall(txt4)); n9 = clean(num.findall(txt9 + '\n' + txtS))
n4.discard('5.3')   # the dropped Section 5.3 heading number
missing = sorted(n4 - n9, key=lambda x: (len(x), x))
print('numbers in v8.4 body:', len(n4), '| missing from v9 + supplement:', missing or 'none')
if missing: bad.append(('numbers missing', missing))
# 2 disclosures
keys = ['post hoc', 'simulat', 'by construction', 'pilot', 'not a TPC Benchmark', 'partly by construction', 'written after', 'lock', 'not held-out', 'not a validated model', 'does not show', 'not independent']
for k in keys:
    a, b, s = txt4.count(k), txt9.count(k), txtS.count(k)
    flag = '' if b > 0 or a == 0 else '  <-- gone from main'
    print(f'  {k!r}: v8.4 {a} | v9 {b} | supplement {s}{flag}')
    if a and not b: bad.append(('disclosure gone from main', k))
# 3 protected paragraphs unchanged
PROT = ['RQ1.', 'RQ2.', 'RQ3.', 'The contribution has four parts.', 'A1 Deterministic', 'A2 Passing', 'A3 Terminal', 'A4 Trace', 'A5 Conjunctive', 'Proposition 1 (release', 'Proof sketch.', 'Proposition 1 restates', 'Corollary 1', 'Corollary 2',
        'Context Kubernetes addresses', 'Closer enforcement precedents', 'VIGIL blocks pending', 'The placement question is older', 'Cravero, Díaz-Villegas', 'ECF reuses these contract',
        'An eligible task has', 'Ambiguous and unauthorized tasks', 'Scripted counts describe', 'A supplementary analysis, added', 'A second post hoc endpoint',
        'Of shared services’ 59', 'Requiring identity continuity in addition', 'Table 6 compares full ECF', 'Placement changed when unsupported', 'Read deduplication on lost', 'The agreement is partly by construction',
        'Closing the gap (post hoc)', 'ECF’s own checks.', 'Model-originated faults (pilot only)', 'Comparison and inference.', 'The shared-services baseline has', 'Cost and repair.', 'Legitimate requests.', 'Trust and execution boundary.',
        'Final-only gate.', 'Domain proposals, the synthesis prompt', 'Three ablations disable']
for pre in PROT:
    a = [p for p in P4 if p.startswith(pre)]; b = [p for p in P9 if p.startswith(pre)]
    if len(a) != 1 or len(b) != 1: bad.append(('protected paragraph not found once', pre, len(a), len(b))); continue
    if a[0] != b[0] and pre not in ('Cost and repair.',): bad.append(('protected paragraph changed', pre))
    if pre == 'Cost and repair.' and a[0].replace('Appendix D', 'Supplement S6') != b[0]: bad.append(('protected paragraph changed beyond the reference', pre))
# 4 tables
print('tables v8.4', len(T4), '| v9', len(T9), '| supplement', len(TS))
if len(T9) != 15: bad.append(('main table count', len(T9)))
for i in range(15):
    if T4[i] != T9[i]: bad.append(('table changed', i + 1))
caps = [int(m.group(1)) for p in P9 for m in [re.match(r'^Table (\d+)\.', p)] if m]
figs = [int(m.group(1)) for p in P9 for m in [re.match(r'^Figure (\d+)\.', p)] if m]
print('table captions', caps, '| figure captions', figs)
if caps != list(range(1, 16)) or figs != [1, 2]: bad.append(('caption numbering', caps, figs))
for m in re.finditer(r'Supplement (S\d)', txt9):
    if not any(p.startswith(m.group(1) + '.') for p in PS): bad.append(('supplement reference unresolved', m.group(1)))
for m in re.finditer(r'(Appendix [A-D]|Table 1[6-8]|Figure [34])', txt9): bad.append(('stale reference in main', m.group(1)))
# 5 abstract, dashes, citations
ab = [p for p in P9 if p.startswith('Multi-role')][0]; aw = len(ab.split()); print('abstract words', aw)
if aw > 250: bad.append(('abstract', aw))
if '—' in txt9 or '—' in txtS: bad.append(('em dash', txt9.count('—'), txtS.count('—')))
first = []
for p in body(P9):
    for m in re.finditer(r'\[(\d+(?:\s*[,–-]\s*\d+)*)\]', p):
        parts = re.split(r'\s*([,–-])\s*', m.group(1)); i = 0
        while i < len(parts):
            n = int(parts[i])
            if i + 2 < len(parts) and parts[i + 1] in '–-':
                for k in range(n, int(parts[i + 2]) + 1):
                    if k not in first: first.append(k)
                i += 3
            else:
                if n not in first: first.append(n)
                i += 2
print('first-citation order ascending:', first == sorted(first), '| cited', len(first))
if first != sorted(first) or len(first) != 27: bad.append(('citations', first))
for b_ in bad: print('PROBLEM', b_)
print('check_v9:', len(bad), 'problems')
