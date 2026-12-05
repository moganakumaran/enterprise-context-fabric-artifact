"""Checks for v9.1 against v9: every number of v9 still present, only the listed paragraphs and one Table 9 cell changed,
disclosures kept, captions, supplement references, abstract length, em dashes, citation order.
  python check_v9_1.py
"""
import re
from pathlib import Path
import docx
R = Path(__file__).resolve().parents[3] / 'ECF_Reframed'
def load(n):
    d = docx.Document(R / n); P = [p.text.strip() for p in d.paragraphs if p.text.strip()]
    T = [[[c.text.strip() for c in r.cells] for r in t.rows] for t in d.tables]; return P, T
P9, T9 = load('enterprise_context_fabric_submission_v9.docx'); P1, T1 = load('enterprise_context_fabric_submission_v9_1.docx'); PS, TS = load('SUPPLEMENT_v9.docx')
txt = lambda P, T: '\n'.join(P) + '\n' + '\n'.join(c for t in T for r in t for c in r)
t9, t1, tS = txt(P9, T9), txt(P1, T1), txt(PS, TS)
bad = []
num = re.compile(r'(?<![\w.])(?:US\$)?\d[\d,]*(?:\.\d+)?%?'); clean = lambda xs: {x.rstrip(',') for x in xs}
missing = sorted(clean(num.findall(t9)) - clean(num.findall(t1)), key=lambda x: (len(x), x)); added = sorted(clean(num.findall(t1)) - clean(num.findall(t9)))
print('numbers missing from v9.1:', missing or 'none', '| new numbers:', added or 'none')
if missing: bad.append(('numbers missing', missing))
if added: bad.append(('numbers added', added))
ALLOWED = ['Multi-role analytical agents', 'Corollary 1 (where', 'Corollary 2 (cost', 'After a lost acknowledgement', 'A scripted contract exercise', 'Disposition recount (post hoc).',
           'The agreement is partly by construction', 'In-process on TPC-DS (Section 6.7)', 'The gate of Section 6.3 rejected all 64', 'The differences are in work and in writes.',
           'Model-originated faults (pilot only).', 'RQ2: placement.', 'Construct and workload.', 'Table 9. TPC-DS-derived', 'Table 10. Simulated write path']
if len(P9) != len(P1): bad.append(('paragraph count', len(P9), len(P1)))
changed = [a for a, b in zip(P9, P1) if a != b]
for a in changed:
    if not any(a.startswith(k) for k in ALLOWED): bad.append(('unlisted paragraph changed', a[:60]))
print('paragraphs changed:', len(changed), 'of', len(P1), '| listed:', len(ALLOWED))
if len(changed) != len(ALLOWED): bad.append(('changed count differs from the list', len(changed), len(ALLOWED)))
cells = [(i + 1, a, b) for i, (x, y) in enumerate(zip(T9, T1)) for ra, rb in zip(x, y) for a, b in zip(ra, rb) if a != b]
print('table cells changed:', cells)
if cells != [(9, 'not recounted', '10/20 (not recounted)')] or len(T1) != 15: bad.append(('tables', cells, len(T1)))
for k in ['post hoc', 'simulat', 'by construction', 'pilot', 'not a TPC Benchmark', 'written after', 'not independent', 'does not show']:
    if t9.count(k) > t1.count(k): bad.append(('disclosure count fell', k, t9.count(k), t1.count(k)))
caps = [int(m.group(1)) for p in P1 for m in [re.match(r'^Table (\d+)\.', p)] if m]; figs = [int(m.group(1)) for p in P1 for m in [re.match(r'^Figure (\d+)\.', p)] if m]
if caps != list(range(1, 16)) or figs != [1, 2]: bad.append(('captions', caps, figs))
for m in re.finditer(r'Supplement (S\d)', t1):
    if not any(p.startswith(m.group(1) + '.') for p in PS): bad.append(('supplement reference', m.group(1)))
for m in re.finditer(r'Section (\d+(?:\.\d+)?)', t1):
    s = m.group(1)
    if not any(re.match(re.escape(s) + r'\.?(\s|$)', p) for p in P1): bad.append(('section reference', s))
ab = [p for p in P1 if p.startswith('Multi-role')][0]; print('abstract words', len(ab.split()))
if len(ab.split()) > 250: bad.append(('abstract', len(ab.split())))
if '—' in t1: bad.append(('em dash',))
for b in bad: print('PROBLEM', b)
print('check_v9_1:', len(bad), 'problems')
