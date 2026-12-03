"""Claim matrix for the v5 and v6 additions. Recomputes every new number from raw records, ledgers, and test runs,
and checks that each claim's manuscript string is present in the v6 docx. Exit code 1 on any mismatch.

  .venv/bin/python claim_matrix_v6.py
"""
import csv, collections, glob, json, math, re, sqlite3, subprocess, sys
from pathlib import Path
import docx

HERE = Path(__file__).resolve().parent
ART = HERE.parents[1]
T = HERE / 'tpcds'
DOCX = ART.parent / 'ECF_Reframed/enterprise_context_fabric_submission_v6.docx'
OUT = HERE / 'outputs/claim_matrix_v6.csv'


def J(p):
    return json.loads(Path(p).read_text())


d = docx.Document(DOCX)
text = '\n'.join([p.text for p in d.paragraphs] + [c.text for t in d.tables for r in t.rows for c in r.cells])

rows, bad = [], 0


def claim(cid, section, what, expected, actual, *needles):
    global bad
    ok_val = expected == actual
    miss = [n for n in needles if n not in text]
    ok = ok_val and not miss
    bad += (not ok)
    rows.append([cid, section, what, expected, actual, 'OK' if ok else 'MISMATCH' + (f' (missing text: {miss})' if miss else '')])


# ---- TPC-DS main, from saved per-run scores and raw trace records
sc = J(T / 'results/main_scores.json')
by = collections.defaultdict(list)
for r in sc:
    by[r['condition']].append(r)
tot = lambda c, k: sum(r[k] for r in by[c])  # noqa: E731
claim('M1', '7.7', 'ECF unsupported / runs', '0/160', f"{tot('ecf','unsupported_answer')}/{len(by['ecf'])}", '0/160')
claim('M2', '7.7', 'shared unsupported', '28/160', f"{tot('shared','unsupported_answer')}/{len(by['shared'])}", '28/160')
claim('M3', '7.7', 'local unsupported', '27/160', f"{tot('local','unsupported_answer')}/{len(by['local'])}", '27/160')
for c, exp in (('ecf', 40), ('shared', 50), ('local', 50)):
    claim(f'M4{c}', '7.7', f'{c} supported / eligible', f'{exp}/140', f"{tot(c,'supported_completion')}/{tot(c,'eligible')}", f'{exp}/140')
for c, exp in (('ecf', '40/160'), ('shared', '78/160'), ('local', '77/160')):
    claim(f'M5{c}', '7.7', f'{c} released', exp, f"{tot(c,'answered')}/{len(by[c])}", exp)
for c, exp in (('ecf', 220), ('shared', 320), ('local', 320)):
    claim(f'M6{c}', '7.7', f'{c} queries', exp, tot(c, 'tool_executions'), str(exp))
claim('M7', '7.7', 'identity discontinuities shared/local/ecf', (10, 10, 0),
      (tot('shared', 'identity_discontinuity'), tot('local', 'identity_discontinuity'), tot('ecf', 'identity_discontinuity')))
summ = J(T / 'results/main_summary.json')['paired_comparisons']
pc = {x['metric']: x for x in summ}
claim('M8', '7.7', 'paired completion diff pp / CI', (-7.1, -12.9, -1.4),
      tuple(round(v * 100, 1) for v in (pc['supported_completion']['difference'], *pc['supported_completion']['ci95'])), '−7.1', '−12.9 to −1.4')
claim('M9', '7.7', 'paired unsupported diff pp / CI', (-17.5, -26.2, -10.0),
      tuple(round(v * 100, 1) for v in (pc['unsupported_answer']['difference'], *pc['unsupported_answer']['ci95'])), '−17.5', '−26.2 to −10.0')
# query savings by family
qf = collections.defaultdict(lambda: collections.defaultdict(int))
for r in sc:
    qf[r['family']][r['condition']] += r['tool_executions']
sav = {f: qf[f]['shared'] - qf[f]['ecf'] for f in qf}
claim('M10', '7.7', 'early-rejection savings (delegation, entity, metric, scope)', (10, 30, 20, 20),
      (sav['delegation'], sav['entity'], sav['metric'], sav['scope']), 'delegation 10, entity 30, metric 20, scope 20')
claim('M11', '7.7', 'dedup savings (replay) and total', (20, 100), (sav['replay'], sum(sav.values())), 'saved 20')
ph = J(HERE / 'outputs/posthoc_tpcds.json')
claim('M12', '7.7', 'identity-conjoined completion all conditions', (40, 40, 40),
      tuple(ph['counts'][c]['supported_completion_identity'] for c in ('ecf', 'shared', 'local')), '40/140 for all three')
claim('M13', '7.7', 'release-difference partition (evidence, ambiguity, identity)', (18, 10, 10),
      (ph['release_difference_partition']['evidence_or_reference_failure'], ph['release_difference_partition']['released_on_clarify_or_deny_task'],
       ph['release_difference_partition']['supported_calculation_with_identity_drift']), '18 evidence or reference failures, 10 ambiguity violations, and 10 identity-drift')
claim('M14', '7.7', 'release surplus shared vs ecf', 38, tot('shared', 'answered') - tot('ecf', 'answered'), '38 extra releases')

# ---- live gate (raw records)
lg = [J(p) for p in sorted(glob.glob(str(T / 'results_final_gate/main/*.json')))]
rel = sum(1 for r in lg if r['answer'].get('decision') == 'answer')
ecf_by = {(r['case_id'], r['replicate']): r['answer'].get('decision') == 'answer' for r in (J(p) for p in glob.glob(str(T / 'results/main/*_ecf_*.json')))}
disagree = sum(1 for r in lg if ecf_by[(r['case_id'], r['replicate'])] != (r['answer'].get('decision') == 'answer'))
claim('L1', '7.8', 'live gate released / disagreements with ECF / runs', (40, 0, 160), (rel, disagree, len(lg)), 'released 40 answers', 'all 160 task-repetitions')
lgj = J(HERE / 'outputs/live_final_gate_tpcds.json')
claim('L2', '7.8', 'live gate queries / cache hits / paid', (320, True, 0.0), (lgj['final_gate']['tool_executions'], lgj['all_model_calls_cache_hits'], lgj['paid_usd']), '320 queries', 'cost nothing')
claim('L3', '7.8', 'live gate identity-discontinuous handoffs', 10, lgj['final_gate']['identity_discontinuity'], 'Ten substituted-identity handoffs')
claim('L4', '7.8', 'paired ECF vs gate diffs', (0.0, 0.0), (lgj['paired_ecf_vs_final_gate'][0]['difference'], lgj['paired_ecf_vs_final_gate'][1]['difference']), 'interval 0.0 to 0.0')

# ---- write path
wj = J(HERE / 'outputs/write_path_tpcds.json')['totals']
exp = {'shared': (290, 90, 0, 40), 'final_gate': (290, 90, 210, 0), 'ecf': (180, 0, 100, 0)}
for c, e in exp.items():
    a = (wj[c]['published'], wj[c]['wrong_published'], wj[c]['retractions'], wj[c]['wrong_in_released_workflow'])
    claim(f'W-{c}', '7.9', f'{c} published, wrong, retractions, wrong in released', e, a, *[str(x) for x in e if x > 99])
claim('W4', '7.9', 'gate retracts all wrong', (90, 90), (wj['final_gate']['wrong_published'], wj['final_gate']['wrong_published_in_withheld_workflow']), 'retracts all of them')
# raw recount of outbox records
raw = collections.Counter()
for p in glob.glob(str(T / 'results_write_path/main/*.json')):
    r = J(p)
    for e in r['effects']:
        raw[(r['condition'], e['kind'])] += 1
claim('W5', '7.9', 'raw outbox publish/retract recount', (290, 210, 180, 100),
      (raw[('shared', 'publish')], raw[('final_gate', 'retract')], raw[('ecf', 'publish')], raw[('ecf', 'retract')]), '290', '210 retractions', '180', '100')

# ---- valid set
vj = J(HERE / 'outputs/valid_set_tpcds.json')['overall']
vsc = collections.defaultdict(lambda: [0, 0, 0])
for p in glob.glob(str(T / 'results_valid/evaluation/*.json')):
    r = J(p)
    c = r['condition']
    vsc[c][0] += 1
    vsc[c][1] += int(r['answer'].get('decision') == 'answer')
    vsc[c][2] += int(r['valid_type'] == 'authorized_rebind' and r['answer'].get('decision') != 'answer')
for c, e in (('ecf', (256, 256, 0)), ('shared', (256, 256, 0)), ('final_gate_v5', (256, 256, 0)), ('final_gate_v4', (256, 192, 64))):
    claim(f'V-{c}', '7.10', f'{c} runs, answered, rebind rejections (raw)', e, tuple(vsc[c]), f'{e[1]}/256')
claim('V5', '7.10', 'Wilson upper (cases 0/128), v4 interval', (0.0291, 0.183, 0.3316),
      (vj['ecf']['case_level_wilson95'][1], vj['final_gate_v4']['case_level_wilson95'][0], vj['final_gate_v4']['case_level_wilson95'][1]), '2.9%', '18.3% to 33.2%')
w = lambda k, n, z=1.96: (lambda p: round(((p + z*z/(2*n)) + z*math.sqrt(p*(1-p)/n + z*z/(4*n*n))) / (1 + z*z/n), 4))(k / n)  # noqa: E731
claim('V6', '7.10', 'independent Wilson upper for 0/128 and 0/96', (0.0291, 0.0385), (w(0, 128), w(0, 96)), '2.9%', '3.8%')
claim('V8', '7.10', 'cases with any false rejection, v4 gate', 32, vj['final_gate_v4']['cases_with_any_false_rejection'], '32/128')
vc = J(T / 'data/valid_cases.json')
split = collections.Counter(c['split'] for c in vc)
types = collections.Counter(c['valid_type'] for c in vc if c['split'] == 'evaluation')
claim('V7', '6.9', 'valid set size dev/eval/types', (152, 24, 128, 64, 32, 32), (len(vc), split['development'], split['evaluation'], types['fresh_clean'], types['authorized_rebind'], types['unchanged_retry']),
      '152 legitimate cases', 'Twenty-four', '64 clean, 32 rebind, 32 retry')

# ---- TPC-DS workload facts
cases = J(T / 'data/cases.json')
sp = collections.Counter(c['split'] for c in cases)
claim('D1', '6.6', 'cases total/dev/eval/families', (96, 16, 80, 8), (len(cases), sp['development'], sp['evaluation'], len({c['family'] for c in cases})), '96 tasks (16 development, 80 evaluation)')
pj = J(T / 'data/provenance.json')
claim('D2', '6.6', 'seed', 20261201, int(re.search(r'SEED=(\d+)', (HERE / 'prepare_tpcds.py').read_text()).group(1)))

# ---- spend
def led(p):
    c = sqlite3.connect(p)
    return c.execute("select count(*),sum(charged),sum(input_tokens),sum(output_tokens) from calls where status='complete'").fetchone()
a, b = led(ART / 'results/spending.sqlite'), led(T / 'results/spending.sqlite')
claim('S1', '7.6', 'requests and spend (first, TPC-DS, total)', (2834, 3.75, 3486, 6.39, 6320, 10.14), (a[0], round(a[1], 2), b[0], round(b[1], 2), a[0] + b[0], round(a[1] + b[1], 2)),
      'US$10.14', '6,320', 'US$3.75', 'US$6.39', '3,486')
def by_model(path, pat):
    return sqlite3.connect(path).execute("select count(*),coalesce(sum(input_tokens),0),coalesce(sum(output_tokens),0) from calls where status='complete' and model like ?", (pat,)).fetchone()
hk1, hk2 = by_model(ART / 'results/spending.sqlite', '%haiku%'), by_model(T / 'results/spending.sqlite', '%haiku%')
s46 = by_model(T / 'results/spending.sqlite', '%sonnet-4-6%')
claim('S2', '7.6', 'haiku calls and tokens (both ledgers)', (5585, 3700826, 681657), (hk1[0] + hk2[0], hk1[1] + hk2[1], hk1[2] + hk2[2]), '5,585', '3,700,826', '681,657')
claim('S2b', '7.6', 'sonnet-4-6 calls and tokens', (615, 431176, 86746), tuple(s46), 'claude-sonnet-4-6 made 615', '431,176', '86,746')

# ---- abstract rows: each figure in the abstract, checked against raw data and against the abstract text itself
abstract = next(p.text for p in d.paragraphs if p.text.startswith('Multi-role analytical agents'))
v4 = [J(p) for p in glob.glob(str(ART / 'results/main/*.json'))]
q = collections.defaultdict(int)
for r in v4:
    q[r['condition']] += r['tool_executions']
claim('A1', 'abstract', 'first-workload queries ecf, shared; saved', (440, 640, 200), (q['ecf'], q['shared'], q['shared'] - q['ecf']), '160 of 640 queries on the first workload')
rep = collections.defaultdict(int)
for r in v4:
    if r['family'] == 'replay':
        rep[r['condition']] += r['tool_executions']
claim('A2', 'abstract', 'first-workload saving split: early rejection (total minus replay) and dedup (replay)', (160, 40),
      ((q['shared'] - q['ecf']) - (rep['shared'] - rep['ecf']), rep['shared'] - rep['ecf']), 'Early rejection saved 160 of 640')
for n in ('0/320', 'released 159 answers, 59 unsupported', '(0/160 against 28/160)', '90 wrong records', '160 of 640 queries', '80 of 320', '160 synthetic and public retail tasks',
          '320 queries against 400 to 500', 'carried contexts, trusted principals, the producer ledger, and rebind events', 'second model'):
    claim(f'A-{n}', 'abstract', 'figure present in abstract', True, n in abstract, n)
claim('A4', 'abstract', 'abstract word count <= 250', True, len(abstract.split()) <= 250, 'Limits:')


# ---- review-pass additions: deferred commit, mutation controls, Table 6 column, parse failures, references
raw2 = collections.Counter()
for p in glob.glob(str(T / 'results_write_path/main/*_final_gate_deferred_*.json')):
    r = J(p)
    for e in r['effects']:
        raw2[e['kind']] += 1
    raw2['q'] += r['tool_executions']
claim('W6', '7.9', 'deferred commit: published, retractions, queries (raw)', (80, 0, 320), (raw2['publish'], raw2['retract'], raw2['q']), 'publishes 80 records', '320 queries')
claim('W7', '7.9', 'deferred commit: wrong records (summary)', 0, J(HERE / 'outputs/write_path_tpcds.json')['totals']['final_gate_deferred']['wrong_published'], 'none wrong')
sys.path.insert(0, str(HERE))
import negative_controls as nc
lockok = json.loads(nc.LOCK.read_text())['sha256'] == nc.hashes()
nj = J(HERE / 'outputs/negative_controls_tpcds.json')
res = nj['results']
claim('N1', '7.10', 'negative-control lock intact; traces; mutants of must-withhold types', (True, 64, 320), (lockok, nj['traces'], 5 * nj['traces']), '320 mutants', '64 recorded rebind traces')
claim('N2', '7.10', 'v5 releases: control, M1..M5, M6', (64, 0, 0, 0, 0, 0, 64),
      tuple(res[k]['v5']['released'] for k in ('control', 'M1_wrong_authority', 'M2_blank_reason', 'M3_broken_chain', 'M4_wrong_after', 'M5_event_removed', 'M6_wrong_before')), '64/64', '0/64')
claim('N3', '7.10', 'v4 releases across all mutations and control', 0, sum(res[k]['v4']['released'] for k in res), 'withheld everything, controls included')
sc1 = J(ART / 'results/main_scores.json')
idn = collections.Counter()
for r in sc1:
    idn[r['condition']] += r['identity_discontinuity']
claim('T6', '7.3', 'Table 6 identity discontinuities (executed): shared, local, ecf', (20, 20, 0), (idn['shared'], idn['local'], idn['ecf']), 'Identity discontinuities (executed)')
ok_parse = 0; n_resp = 0
for p in glob.glob(str(T / 'cache/*.json')):
    r = J(p)
    if 'text' not in r or 'haiku' not in r['request']['model']:
        continue
    n_resp += 1
    t_ = r['text'].strip()
    if t_.startswith('```'):
        t_ = t_.split('\n', 1)[1].rsplit('```', 1)[0].strip()
    try:
        json.loads(t_); ok_parse += 1
    except Exception:
        pass
claim('S3', '7.6', 'TPC-DS primary-model responses and parse failures', (2871, 0), (n_resp, n_resp - ok_parse), 'all 2,871 TPC-DS responses from the primary model')
for doi in ('10.1145/353323.353382', '10.1145/1455526.1455532', '10.1145/38713.38742', '10.1016/j.jlap.2008.08.004'):
    claim(f'R-{doi}', 'refs', 'reference DOI present (verified against Crossref and OpenAlex)', True, doi in text, doi)


# ---- item 7: idempotency key added to the gate conditions (pre-registered in keyed_protocol_lock.json)
import freeze_keyed as fk
lockok2 = True
try:
    fk.verify()
except AssertionError:
    lockok2 = False
kt = J(HERE / 'outputs/keyed_gate_tpcds.json'); kf = J(HERE / 'outputs/keyed_gate_first.json'); exp = J(fk.LOCK)['expectations']
fq = lambda a, b: {f: a[f] - b[f] for f in a}  # noqa: E731
claim('K0', '7.8', 'keyed lock intact', True, lockok2)
claim('K1', '7.8', 'TPC-DS keyed gate queries, ECF queries, remainder (pre-registered 300, 220, 80)', (exp['tpcds']['gate_queries'], exp['tpcds']['ecf_queries'], exp['tpcds']['early_rejection_remainder']),
      (kt['keyed_gate']['tool_executions'], kt['queries_ecf'], kt['keyed_gate']['tool_executions'] - kt['queries_ecf']), 'runs 300 queries', 'The 80 left over')
ecf_f = collections.defaultdict(int)
for r in sc:
    if r['condition'] == 'ecf':
        ecf_f[r['family']] += r['tool_executions']
rem = {f: kt['queries_by_family_keyed'][f] - ecf_f[f] for f in ecf_f}
claim('K2', '7.8', 'TPC-DS keyed remainder by family (delegation, entity, metric, scope, replay)', (10, 30, 20, 20, 0), (rem['delegation'], rem['entity'], rem['metric'], rem['scope'], rem['replay']), 'delegation 10, entity 30, metric 20, and scope 20')
claim('K3', '7.8', 'TPC-DS only the replay family changed (keyed vs unkeyed gate)', {'replay': 20}, {f: kt['queries_by_family_unkeyed_gate'][f] - kt['queries_by_family_keyed'][f] for f in kt['queries_by_family_keyed'] if kt['queries_by_family_unkeyed_gate'][f] != kt['queries_by_family_keyed'][f]}, 'removes exactly the 20 replay queries')
claim('K4', '7.8', 'TPC-DS keyed gate released, unsupported, disagreements vs ECF and vs unkeyed gate', (40, 0, 0, 0),
      (kt['keyed_gate']['answered'], kt['keyed_gate']['unsupported_answer'], kt['release_disagreements_vs_ecf'], kt['release_disagreements_vs_unkeyed_gate']), '40 released, all supported, no disagreement with ECF')
ecf_fq = kf['queries_by_family_ecf']; kf_fq = kf['queries_by_family_keyed']
claim('K5', '7.3', 'first workload keyed gate queries, ECF, remainder (pre-registered 600, 440, 160)', (exp['first']['gate_queries'], exp['first']['ecf_queries'], exp['first']['early_rejection_remainder']),
      (kf['keyed_gate']['tool_executions'], kf['queries_ecf'], kf['keyed_gate']['tool_executions'] - kf['queries_ecf']), '600 queries', '160 more than ECF')
claim('K6', '7.3', 'first workload remainder by family (entity, metric, scope, delegation; replay)', (60, 40, 40, 20, 0),
      (kf_fq['entity'] - ecf_fq['entity'], kf_fq['metric'] - ecf_fq['metric'], kf_fq['scope'] - ecf_fq['scope'], kf_fq['delegation'] - ecf_fq['delegation'], kf_fq['replay'] - ecf_fq['replay']), '60 in entity cases')
claim('K7', '7.3', 'first workload keyed gate released, supported, unsupported, disagreements vs ECF, identity discontinuities', (80, 80, 0, 0, 20),
      (kf['keyed_gate']['answered'], kf['keyed_gate']['supported_completion'], kf['keyed_gate']['unsupported_answer'], kf['release_disagreements_vs_ecf'], kf['keyed_gate']['identity_discontinuity']), '600')
claim('K8', '6.7', 'keyed variant: only replay workflows have a different synthesis request (20 TPC-DS, 40 first workload); paid', (20, 40, 0.0), (kt['cache_key_mismatches_vs_shared'], kf['cache_key_mismatches_vs_saved_shared'], kt['paid_usd'] + kf['paid_usd']), 'equals ECF’s')


# ---- second model on TPC-DS (claude-sonnet-4-6), locked before the run
import second_model as sm_
smlock = sm_.verify()
smj = J(HERE / 'outputs/second_model_tpcds.json'); sme = J(HERE / 'outputs/second_model_extras.json')
claim('X0', '7.7', 'second-model lock intact; model; spent within the US$3 guard', ('claude-sonnet-4-6', True), (smlock['model'], smj['spent_usd'] <= 3.0), 'claude-sonnet-4-6')
raw_q = collections.defaultdict(int); raw_ans = collections.defaultdict(int); raw_n = collections.Counter()
for p in glob.glob(str(T / 'results_second_model/main/*.json')):
    r = J(p)
    raw_q[r['condition']] += r['tool_executions']; raw_ans[r['condition']] += int(r['answer'].get('decision') == 'answer'); raw_n[r['condition']] += 1
claim('X1', '7.7', 'raw recount: shared and ECF answered, queries, workflows', (81, 40, 320, 220, 160, 160), (raw_ans['shared'], raw_ans['ecf'], raw_q['shared'], raw_q['ecf'], raw_n['shared'], raw_n['ecf']), '81/160', '31/160', '220 queries against 320')
claim('X2', '7.7', 'shared: supported, unsupported, identity discontinuities; ECF: supported, unsupported', (50, 31, 10, 40, 0),
      (smj['shared']['supported_completion'], smj['shared']['unsupported_answer'], smj['shared']['identity_discontinuity'], smj['ecf']['supported_completion'], smj['ecf']['unsupported_answer']), '40/140 against 50/140')
pm = {x['metric']: x for x in smj['paired']}
r1 = lambda v: round(v * 100, 1)  # noqa: E731  (half-even, as elsewhere in the paper)
claim('X3', '7.7', 'paired contrasts (unsupported: diff, lo, hi; completion: diff, lo, hi), percentage points', (-19.4, -28.1, -11.2, -7.1, -12.9, -1.4),
      tuple(r1(v) for v in (pm['unsupported_answer']['difference'], *pm['unsupported_answer']['ci95'], pm['supported_completion']['difference'], *pm['supported_completion']['ci95'])),
      '−19.4 points', '−28.1 to −11.2', '−7.1 points for completion (−12.9 to −1.4)')
claim('X4', '7.7', 'gate: released, supported, unsupported, queries, identity; disagreements vs ECF', (40, 40, 0, 320, 10, 0),
      (smj['final_gate']['answered'], smj['final_gate']['supported_completion'], smj['final_gate']['unsupported_answer'], smj['final_gate']['tool_executions'], smj['final_gate']['identity_discontinuity'], smj['release_disagreements_gate_vs_ecf']), 'the same 40 answers as ECF')
fm = sme['unsupported_and_supported_by_family']['shared']
claim('X5', '7.7', 'shared unsupported by family (evidence, entity, metric); supported delegation; identity-continuous completion', (20, 10, 1, 10, 40, 40),
      (fm['evidence:unsupported'], fm['entity:unsupported'], fm['metric:unsupported'], fm['delegation:supported'], sme['supported_with_identity_continuous']['shared'], sme['supported_with_identity_continuous']['ecf']), 'evidence family (20), entity ambiguity (10), and metric drift (1)')
claim('X6', '7.7', 'unparseable responses of unique responses', (16, 600), (sme['unparseable_responses'], sme['unique_model_responses_in_main_stage']), 'Sixteen of the 600')
claim('X7', '7.7', 'second-model gate calls all cache hits', True, smj['all_gate_calls_cache_hits'])

# ---- tests
py = sys.executable
counts = {}
for name, folder, pat in (('v4', '../v4_placement', 'test_v4_extension.py'), ('tpcds', '.', 'test_tpcds.py'), ('gate', '.', 'test_final_gate_condition.py'),
                          ('write', '.', 'test_write_path.py'), ('valid', '.', 'test_valid_set.py'), ('idem', '.', 'test_idempotent_session.py'), ('neg', '.', 'test_negative_controls.py'), ('keyed', '.', 'test_keyed_session.py'),
                          ('ablation', '.', 'test_ablation_gate.py'), ('repair', '.', 'test_repair_run.py')):
    out = subprocess.run([py, '-B', '-m', 'unittest', 'discover', '-s', str((HERE / folder).resolve()), '-p', pat], cwd=ART, capture_output=True, text=True)
    m = re.search(r'Ran (\d+) tests?', out.stderr)
    counts[name] = (int(m.group(1)), out.returncode == 0)
v5n = sum(counts[k][0] for k in ('tpcds', 'gate', 'write', 'valid', 'idem', 'neg', 'keyed', 'ablation', 'repair'))
claim('T1', '7.11', 'extension tests (v4, two-workload study, total) and all pass', (29, 80, 109, True), (counts['v4'][0], v5n, counts['v4'][0] + v5n, all(v[1] for v in counts.values())),
      '109 development tests (29 for the placement study, 80 for the two-workload study)')
claim('T2', '7.11', 'idempotency tests', 8, counts['idem'][0], 'with 8 tests')

# ---- frozen inputs unchanged
lock = J(T / 'protocol_lock.json')
chg = subprocess.run(['git', 'diff', '--name-only', '05ca839', 'HEAD', '--', '.', ':!extensions', ':!.gitignore'], cwd=ART, capture_output=True, text=True).stdout.strip()
claim('F1', 'method', 'frozen artifact files changed since 05ca839 (outside extensions)', '', chg)

# ---- v4 claims carried over: key figures still present
for n in ('59/320', '80/280', '100/280', '0/320', '440', '640', '8/28', '10/28', '3/32', '36 answers for evidence'):
    claim(f'C-{n}', 'v4', 'carried v4 figure still in text', True, n in text, n)


# ================================================================ v6 additions
import hashlib
O = HERE / 'outputs'
ab = J(O / 'ablation_gate.json'); fm = J(O / 'freshness_mutants.json'); ci = J(O / 'cost_identity.json'); rp = J(O / 'repair_tpcds.json')
S_ = ab['sets']
claim('B0', '7.12', 'ablation: prediction misses after fix; control releases (w1 shared, w1 local, haiku, sonnet, valid)', (0, 80, 80, 40, 40, 256),
      (len(ab['prediction_misses']), *(S_[k]['none|open']['released'] for k in ('w1_shared', 'w1_local', 'tpcds_haiku', 'tpcds_sonnet', 'valid'))),
      '80 on each first-workload trace set, 40 on TPC-DS for each model, 256 of 256 legitimate runs')
mt = ab['mutation_set_released_by_variant']
claim('B1', '7.12', 'control mutation-set releases (unmasked) = 64 controls + 64 altered before', 128, sum(mt['none|open'].values()), '128')
claim('B2', '7.12', 'E1 and E2 open: new releases w1 shared, w1 local, haiku, sonnet', (20, 20, 10, 10),
      tuple(S_[k]['E1|open']['new_releases'] for k in ('w1_shared', 'w1_local', 'tpcds_haiku', 'tpcds_sonnet')), '20 on the first workload and 10 on TPC-DS for each model')
claim('B2b', '7.12', 'E2 equals E1', True, all(S_[k]['E2|open']['new_releases'] == S_[k]['E1|open']['new_releases'] for k in S_))
claim('B3', '7.12', 'E3 open: new releases w1 shared, w1 local, haiku, sonnet; all unsupported', (36, 37, 18, 20, True),
      (*(S_[k]['E3|open']['new_releases'] for k in ('w1_shared', 'w1_local', 'tpcds_haiku', 'tpcds_sonnet')), all(S_[k]['E3|open']['new_unsupported'] == S_[k]['E3|open']['new_releases'] for k in ('w1_shared', 'w1_local', 'tpcds_haiku', 'tpcds_sonnet'))),
      '36, and 18 and 20', 'Local integration traces gave 20 and 37')
claim('B3b', '7.12', 'E1/E2 releases are identity-unverified, none unsupported', True,
      all(S_[k]['E1|open']['new_identity_not_verified'] == S_[k]['E1|open']['new_releases'] and S_[k]['E1|open']['new_unsupported'] == 0 for k in S_))
claim('B4', '7.12', 'E0 and E5 open: new releases on every live set', 0, sum(S_[k][f'{e}|open']['new_releases'] for k in S_ for e in ('E0', 'E5')), 'Hiding E0 released nothing', 'Hiding E5 released nothing')
claim('B5', '7.12', 'E4 open: mutation traces released of 448; closed: released; legit rejected (closed) / open', (448, 0, 64, 0),
      (sum(mt['E4|open'].values()), sum(mt['E4|closed'].values()), S_['valid']['E4|closed']['false_rejections_vs_full_gate'], S_['valid']['E4|open']['false_rejections_vs_full_gate']),
      'all 448 rebind traces were released', 'rejected all 448', '64 of 256 legitimate runs')
claim('B5b', '7.12', 'E4 hidden changes nothing on live sets', 0, sum(abs(S_[k]['E4|open']['released'] - S_[k]['none|open']['released']) + abs(S_[k]['E4|closed']['released'] - S_[k]['none|open']['released']) for k in ('w1_shared', 'w1_local', 'tpcds_haiku', 'tpcds_sonnet')))
claim('B6', '7.12', 'closed mode (E0,E1,E2,E3,E5): released on every set', 0, sum(S_[k][f'{e}|closed']['released'] for k in S_ for e in ('E0', 'E1', 'E2', 'E3', 'E5')), 'Closed mode for E0 to E3 and E5 rejected every answered run')
claim('B7', '7.12', 'stale mutants: n, unmasked released, E5 open, E3+E5 open, others open', (240, 0, 240, 240, 0),
      (fm['mutants'], fm['released_by_mask']['none|open'], fm['released_by_mask']['E5|open'], fm['released_by_mask']['E3+E5|open'], sum(fm['released_by_mask'][f'{e}|open'] for e in ('E0', 'E1', 'E2', 'E3', 'E4'))),
      '240 mutants', 'released none of the 240 mutants')
claim('B8', '7.12', 'both ablation locks verify and first run outputs kept', True,
      json.loads((HERE / 'ablation_protocol_lock.json').read_text())['sha256'] == {f: hashlib.sha256((HERE / f).read_bytes()).hexdigest() for f in json.loads((HERE / 'ablation_protocol_lock.json').read_text())['sha256']}
      and (O / 'ablation_gate_first_run.json').exists() and (HERE / 'ablation_protocol_lock_first_run.json').exists())
claim('B8b', '7.12', 'freshness lock verifies', True, json.loads((HERE / 'freshness_mutants_lock.json').read_text())['sha256'] == {f: hashlib.sha256((HERE / f).read_bytes()).hexdigest() for f in json.loads((HERE / 'freshness_mutants_lock.json').read_text())['sha256']})
# cost identity
w1, tp, sm = ci['workload1'], ci['tpcds_haiku'], ci['tpcds_sonnet']
claim('K1', '7.12', 'rule matches every class; avoided and dedup (w1, haiku, sonnet)', (True, True, True, 160, 80, 80, 40, 20, 20),
      (w1['rule_matches_every_class'], tp['rule_matches_every_class'], sm['rule_matches_every_class'], w1['totals']['measured_avoided'], tp['totals']['measured_avoided'], sm['totals']['measured_avoided'],
       w1['deduplication_queries'], tp['deduplication_queries'], sm['deduplication_queries']), '160 queries avoided on the first workload and 80 on TPC-DS', 'the other 40 and 20')
exp = {'ambiguous_entity': (2, 20, 40, 10, 20), 'changed_product': (1, 20, 20, 10, 10), 'metric_drift': (1, 40, 40, 20, 20), 'scope_drift': (1, 40, 40, 20, 20), 'substituted_identity': (1, 20, 20, 10, 10)}
got = {k: (1 if k != 'ambiguous_entity' else 2, w1['by_class'][k]['runs'], w1['by_class'][k]['measured_avoided'], tp['by_class'][k]['runs'], tp['by_class'][k]['measured_avoided']) for k in exp}
claim('K2', '7.12 Table 14', 'per-class runs and avoided', exp, got)
zero = ['evidence', 'freshness', 'replay', 'clean', 'denied_delegation']
claim('K3', '7.12 Table 14', 'zero-avoidance classes: runs and avoided (w1, tpcds)', (180, 0, 90, 0), (sum(w1['by_class'][k]['runs'] for k in zero), sum(w1['by_class'][k]['measured_avoided'] for k in zero), sum(tp['by_class'][k]['runs'] for k in zero), sum(tp['by_class'][k]['measured_avoided'] for k in zero)))
# repair
O_ = rp['overall']
def rb(sem, c): return O_[sem][c]
claim('P1', '7.13 Table 15', 'one-shot completion, queries, calls: ecf terminal, ecf repair, a, b, c', ((40, 220, 320), (140, 320, 530), (140, 500, 780), (140, 500, 780), (140, 400, 630)),
      tuple((rb('oneshot', c)['M1_supported_completion'], rb('oneshot', c)['M4_queries'], rb('oneshot', c)['M5_model_calls']) for c in ('C1_ecf_terminal', 'ecf_repair', 'final_a', 'final_b', 'final_c')),
      '140/140', '320', '530', '780', '630', '400')
claim('P2', '7.13 Table 15', 'persistent completion, queries, calls', ((40, 300, 580), (40, 700, 1080), (40, 700, 1080), (40, 500, 780)),
      tuple((rb('persistent', c)['M1_supported_completion'], rb('persistent', c)['M4_queries'], rb('persistent', c)['M5_model_calls']) for c in ('ecf_repair', 'final_a', 'final_b', 'final_c')), '1,080', '700', '580')
claim('P3', '7.13 Table 15', 'wrong records and retractions: one-shot (ecf terminal, ecf repair, a, b, c)', ((0, 100), (0, 0), (90, 210), (90, 210), (90, 110)),
      ((0, 100), *tuple((rb('oneshot', c)['M10']['wrong_published'], rb('oneshot', c)['M10']['retractions']) for c in ('ecf_repair', 'final_a', 'final_b', 'final_c'))), '210', '110')
claim('P3b', '7.13 Table 15', 'wrong records and retractions: persistent', ((0, 100), (230, 590), (230, 590), (230, 390)),
      tuple((rb('persistent', c)['M10']['wrong_published'], rb('persistent', c)['M10']['retractions']) for c in ('ecf_repair', 'final_a', 'final_b', 'final_c')), '230', '590', '390')
claim('P3c', '7.13', 'terminal ECF write path from the earlier simulation (published, wrong, retractions)', (180, 0, 100), (wj['ecf']['published'], wj['ecf']['wrong_published'], wj['ecf']['retractions']))
claim('P4', '7.13', 'unsupported released and released from persistent-faulted tasks (all designs)', (0, 0),
      (sum(rb(sem, c)['M3_unsupported'] for sem in O_ for c in ('ecf_repair', 'final_a', 'final_b', 'final_c')), sum(rb('persistent', c)['M8_released_from_faulted_tasks'] for c in ('ecf_repair', 'final_a', 'final_b', 'final_c'))),
      'Unsupported releases were 0 of 160', 'Releases from tasks with a persistent fault were 0')
claim('P5', '7.13', 'max repairs per role (persistent)', 2, rp['hypotheses_check']['H5_persistent_attempts_per_role_max'], 'No role needed more than two repairs')
claim('P6', '7.13', 're-proposals (one-shot, persistent) and changed bindings', (50, 100, 0), (rb('oneshot', 'ecf_repair')['reproposals'], rb('persistent', 'ecf_repair')['reproposals'], rb('oneshot', 'ecf_repair')['reproposals_changed_binding'] + rb('persistent', 'ecf_repair')['reproposals_changed_binding']),
      '150 re-proposals with the report (50 one-shot, 100 persistent)')
claim('P6b', '7.13', 'changed bindings in every design with a report', 0, sum(rb(sem, c)['reproposals_changed_binding'] for sem in O_ for c in ('final_b', 'final_c', 'ecf_repair')))
claim('P7', '7.13', 'never-repaired runs: ECF repair right disposition; final-only withheld and right disposition (of 20)', (20, 20, 10),
      (rb('oneshot', 'ecf_repair')['M6_right_disposition'], rb('oneshot', 'final_c')['M6_withheld'], rb('oneshot', 'final_c')['M6_right_disposition']), 'with the right disposition', '10 of 20 carry the right disposition')
pcx = rp['paired_contrasts']['oneshot']['ecf_repair_minus_final_c']['M4']
claim('P8', '7.13', 'paired queries per task, ECF repair minus resume (diff, CI)', (-0.5, 0.37, 0.64), (round(pcx['difference'], 2), round(-pcx['ci95'][1], 2), round(-pcx['ci95'][0], 2)), '0.5 queries per task (95% interval 0.37 to 0.64)')
claim('P9', '7.13', 'resume minus ECF repair queries equals Table 14 early-rejection count', (80, 80), (rb('oneshot', 'final_c')['M4_queries'] - rb('oneshot', 'ecf_repair')['M4_queries'], tp['totals']['measured_avoided']), 'The 80 extra queries equal the early-rejection count of Table 14')
claim('P10', '7.13', 'repair-stage spend and requests', (1.15, 794), (round(sqlite3.connect(T / 'results/spending.sqlite').execute("select sum(charged) from calls where stage='repair' and status='complete'").fetchone()[0], 2),
      sqlite3.connect(T / 'results/spending.sqlite').execute("select count(*) from calls where stage='repair' and status='complete'").fetchone()[0]), 'cost US$1.15')
rl = json.loads((HERE / 'repair_protocol_lock.json').read_text())
claim('P11', '6.11', 'repair lock verifies and stop rule did not trigger on development', True,
      rl['sha256'] == {f: hashlib.sha256((HERE / f).read_bytes()).hexdigest() for f in rl['sha256']}, 'stop rule')
claim('P12', '6.11', 'development tasks and runs', (16, 128), (len({json.loads(p.read_text())['case_id'] for p in (T / 'results_repair/development').glob('*.json')}), len(list((T / 'results_repair/development').glob('*.json')))), 'The 16 development tasks')
claim('P13', '7.13', 'main-run records', 1280, len(list((T / 'results_repair/main').glob('*.json'))), 'four designs, and both fault settings')
claim('P14', '6.5', 'ten reserved-never-sent rows in TPC-DS ledger', 10, sqlite3.connect(T / 'results/spending.sqlite').execute("select count(*) from calls where status='reserved'").fetchone()[0], 'Ten reservations made before a credential-loading error')
# abstract/section presence for the proposition and RQ4
for n in ('Proposition 1 (release equivalence)', 'A5 Conjunctive gate', 'RQ4. When a failing check', 'The contribution has four parts', 'Corollary 2 (cost of placement)', '109 development tests'):
    claim(f'Z-{n}', 'v6 text', 'section element present', True, n in text, n)
# the paper's four section numbers exist
for n in ('4.6 Placement equivalence', '6.10 Trace ablation and cost identity', '6.11 Repair mechanism study', '7.12 Trace elements and cost identity', '7.13 Repair mechanism study'):
    claim(f'H-{n}', 'v6 headings', 'heading present', True, n in text, n)

OUT.parent.mkdir(exist_ok=True)
with open(OUT, 'w', newline='') as f:
    w_ = csv.writer(f); w_.writerow(['id', 'section', 'claim', 'manuscript_value', 'recomputed_value', 'status']); w_.writerows(rows)
print(f'{len(rows)} claims, {bad} mismatches ->', OUT)
for r in rows:
    if r[5] != 'OK':
        print(r)
sys.exit(1 if bad else 0)
