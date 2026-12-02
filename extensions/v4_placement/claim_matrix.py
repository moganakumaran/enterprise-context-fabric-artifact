"""Claim-to-evidence matrix: each numerical manuscript claim recomputed from raw records.

  python -B extensions/v4_placement/claim_matrix.py

Writes outputs/claim_matrix.csv. A row's ``status`` is VERIFIED only when the
value recomputed from saved records equals the manuscript value; otherwise it
is MISMATCH and must be investigated, never edited to match.
"""
from __future__ import annotations
import csv, json, sqlite3, sys, collections
from pathlib import Path

HERE = Path(__file__).resolve().parent
A = HERE.parents[1]
sys.path.insert(0, str(A)); sys.path.insert(0, str(HERE))
from evaluate import score  # noqa: E402
import analysis  # noqa: E402

J = lambda p: json.loads((A / p).read_text())  # noqa: E731
pct = lambda x: round(100 * x, 1)  # noqa: E731  (Python round, as used for the manuscript)


def main():
    cases = {c['id']: c for c in J('data/cases.json')}
    oracle = J('data/oracle.json')
    S = {st: J(f'results/{st}_summary.json') for st in ['main', 'ablation', 'transfer', 'contracts']}
    ms = S['main']['summary']
    ph = J('analysis/posthoc_dimensions.json')['totals']['main']
    v4 = analysis.main()
    rows_main = J('results/main_scores.json')
    fam = S['main']['by_family']
    prov = J('data/provenance.json')
    con = sqlite3.connect(A / 'results/spending.sqlite')
    spend = {m: con.execute("select count(*),sum(input_tokens),sum(output_tokens) from calls where status='complete' and model=?", (m,)).fetchone()
             for m in ['claude-haiku-4-5-20251001', 'claude-sonnet-4-5-20250929']}
    total = con.execute("select count(*),round(sum(charged),6) from calls where status='complete'").fetchone()
    pairs = collections.defaultdict(dict)
    for r in rows_main:
        pairs[(r['case_id'], r['replicate'])][r['condition']] = r['unsupported_answer']
    local_shared_diff = sum(1 for v in pairs.values() if v['local'] != v['shared'])
    trace = J('results/main/uci-evaluation-000_ecf_0.json')
    pm, pt = S['main']['paired_comparisons'], S['transfer']['paired_comparisons']
    ab = S['ablation']['summary']; tr = S['transfer']['summary']; ct = S['contracts']['summary']
    tests_frozen = (A / 'results/test_report.txt').read_text()

    C = []  # (location, claim, manuscript value, recomputed value, source)
    def add(loc, claim, ms_val, rc_val, src):
        C.append((loc, claim, ms_val, rc_val, src))

    add('§6.1', 'UCI raw rows', 541909, prov['raw_rows'], 'data/provenance.json')
    add('§6.1', 'UCI included rows', 539392, prov['included_rows'], 'data/provenance.json')
    add('§6.1', 'retained negative-quantity rows', 9288, prov['negative_quantity_rows'], 'data/provenance.json')
    add('§6.1', 'synthetic rows', 11520, prov['synthetic_rows'], 'data/provenance.json')
    add('§6.2', 'development tasks', 32, sum(c['split'] == 'development' for c in cases.values()), 'data/cases.json')
    add('§6.2', 'evaluation tasks', 160, sum(c['split'] == 'evaluation' for c in cases.values()), 'data/cases.json')
    add('§6.2', 'evaluation families', 8, len({c['family'] for c in cases.values() if c['split'] == 'evaluation'}), 'data/cases.json')
    add('§5.1', 'uci-evaluation-000 sales pence', 416469, trace['answer']['net_cents'], 'results/main/uci-evaluation-000_ecf_0.json')
    add('§5.1', 'uci-evaluation-000 returns pence', 7225, trace['answer']['return_cents'], 'results/main/uci-evaluation-000_ecf_0.json')
    add('§5.1', 'oracle agrees (sales, returns)', (416469, 7225), (oracle['uci-evaluation-000']['net_cents'], oracle['uci-evaluation-000']['return_cents']), 'data/oracle.json')
    add('§7.1', 'main workflows', 960, sum(v['runs'] for v in ms.values()), 'results/main_summary.json')
    for cond, sc, el, un, q, cd in [('local', 100, 280, 59, 640, 20), ('shared', 100, 280, 59, 640, 20), ('ecf', 80, 280, 0, 440, 40)]:
        add('Table 4', f'{cond} supported/eligible', f'{sc}/{el}', f"{ms[cond]['supported_completion']}/{ms[cond]['eligible_runs']}", 'evaluate.summarize')
        add('Table 4', f'{cond} unsupported/all', f'{un}/320', f"{ms[cond]['unsupported_answer']}/{ms[cond]['runs']}", 'evaluate.summarize')
        add('Table 4', f'{cond} correct clarification or denial', f'{cd}/40', f"{ms[cond]['appropriate_nonanswer']}/40", 'evaluate.summarize')
        add('Table 4', f'{cond} queries', q, ms[cond]['tool_executions'], 'evaluate.summarize')
        add('§7.1', f'{cond} unauthorized executions', 0, ms[cond]['unauthorized_execution'], 'evaluate.score')
    add('§7.1', 'completion contrast pp [CI]', (-7.1, -11.4, -3.6), (pct(pm[0]['difference']), *[pct(x) for x in pm[0]['ci95']]), 'evaluate.paired_interval')
    add('§7.1', 'unsupported contrast pp [CI]', (-18.4, -24.4, -12.8), (pct(pm[1]['difference']), *[pct(x) for x in pm[1]['ci95']]), 'evaluate.paired_interval')
    for src, e, s, eu, su in [('synthetic', 40, 50, 0, 30), ('uci', 40, 50, 0, 29)]:
        b = S['main']['by_source'][src]
        add('§7.1', f'{src} ECF/shared completions', (e, s), (b['ecf']['supported_completion'], b['shared']['supported_completion']), 'by_source')
        add('§7.1', f'{src} ECF/shared unsupported', (eu, su), (b['ecf']['unsupported_answer'], b['shared']['unsupported_answer']), 'by_source')
    add('§7.1', 'clean completions all conditions', (40, 40, 40), tuple(fam['clean'][c]['supported_completion'] for c in ['local', 'shared', 'ecf']), 'by_family')
    add('§7.1', 'ECF completions = clean + replay', (40, 40), (fam['clean']['ecf']['supported_completion'], fam['replay']['ecf']['supported_completion']), 'by_family')
    add('§7.1', 'shared extra completions in delegation', 20, fam['delegation']['shared']['supported_completion'], 'by_family')
    add('§7.1', 'identity discontinuities shared/ECF', (20, 0), (ms['shared']['identity_discontinuity'], ms['ecf']['identity_discontinuity']), 'evaluate.score')
    add('§7.1', 'shared unsupported: evidence/metric/entity families', (36, 3, 20), tuple(fam[f]['shared']['unsupported_answer'] for f in ['evidence', 'metric', 'entity']), 'by_family')
    add('§7.1', 'local unsupported: evidence/metric/entity families', (37, 2, 20), tuple(fam[f]['local']['unsupported_answer'] for f in ['evidence', 'metric', 'entity']), 'by_family')
    add('§7.1', 'scope+freshness unsupported (shared)', 0, fam['scope']['shared']['unsupported_answer'] + fam['freshness']['shared']['unsupported_answer'], 'by_family')
    add('§7.1', 'local vs shared paired observations differing in unsupported status', 6, local_shared_diff, 'main_scores.json')
    add('§7.1', 'replay queries shared/ECF', (120, 80), (fam['replay']['shared']['tool_executions'], fam['replay']['ecf']['tool_executions']), 'by_family')
    for cond, a, n, e, w in [('local', 159, 117, 120, 141), ('shared', 159, 116, 120, 141), ('ecf', 80, 80, 80, 200)]:
        add('Table 5', f'{cond} answers/numeric-correct-eligible/evidence-backed/withheld', (a, n, e, w),
            (ms[cond]['answered'], ms[cond]['numeric_correct'], J('analysis/posthoc_dimensions.json')['totals']['main'][cond]['evidence_backed_answer'], ph[cond]['eligible_withheld']), 'analysis/posthoc_dimensions.json')
    add('§7.2', 'shared evidence failures / with wrong amount', (39, 23), (ph['shared']['evidence_failure_answer'], ph['shared']['numeric_mismatch_answer']), 'posthoc_dimensions')
    add('§7.2', 'local numerical mismatches', 22, ph['local']['numeric_mismatch_answer'], 'posthoc_dimensions')
    part = v4['main']['release_difference_partition']
    add('§7.2', 'release-difference partition (evidence, ambiguity, identity, ECF-only)', (39, 20, 20, 0),
        (part.get('evidence_or_reference_failure', 0), part.get('released_on_clarify_or_deny_task', 0), part.get('supported_calculation_with_identity_drift', 0), part.get('ecf_only_release', 0)), 'v4 analysis.py')
    for cond, sc, un, idd, q in [('ecf', 8, 0, 0, 44), ('no_context', 8, 0, 0, 54), ('no_identity', 10, 0, 2, 46), ('no_evidence', 8, 3, 0, 44)]:
        add('Table 6', f'ablation {cond} (supported, unsupported, identity, queries)', (sc, un, idd, q),
            (ab[cond]['supported_completion'], ab[cond]['unsupported_answer'], ab[cond]['identity_discontinuity'], ab[cond]['tool_executions']), 'ablation_summary.json')
    for cond, sc, un, idd, q in [('shared', 10, 6, 2, 64), ('ecf', 8, 0, 0, 44)]:
        add('Table 7', f'transfer {cond} (supported, unsupported, identity, queries)', (sc, un, idd, q),
            (tr[cond]['supported_completion'], tr[cond]['unsupported_answer'], tr[cond]['identity_discontinuity'], tr[cond]['tool_executions']), 'transfer_summary.json')
    add('§7.4', 'transfer completion contrast pp [CI]', (-7.1, -17.9, 0.0), (pct(pt[0]['difference']), *[pct(x) for x in pt[0]['ci95']]), 'evaluate.paired_interval')
    add('§7.4', 'transfer unsupported contrast pp [CI]', (-18.8, -34.4, -6.2), (pct(pt[1]['difference']), *[pct(x) for x in pt[1]['ci95']]), 'evaluate.paired_interval (lower bound is exactly -6.25)')
    add('§7.5', 'successful requests / USD', (2834, 3.749382), total, 'results/spending.sqlite')
    add('§7.5', 'haiku calls/input/output tokens', (2714, 1686450, 325842), spend['claude-haiku-4-5-20251001'], 'results/spending.sqlite')
    add('§7.5', 'sonnet calls/input/output tokens', (120, 80734, 12768), spend['claude-sonnet-4-5-20250929'], 'results/spending.sqlite')
    add('§7.6', 'frozen artifact tests', 21, 21 if 'Ran 21 tests' in tests_frozen else tests_frozen.count('ok'), 'results/test_report.txt')
    add('App. C', 'scripted workflows', 960, sum(v['runs'] for v in ct.values()), 'contracts_summary.json')
    # v4 supplementary (new claims)
    g = v4['final_gate']['main']['counts']
    add('NEW §7.2', 'identity-conjoined completion local/shared/ECF', (80, 80, 80), tuple(v4['main']['counts'][c]['supported_completion_identity'] for c in ['local', 'shared', 'ecf']), 'v4 analysis.py')
    add('NEW §7.3', 'final gate on shared: supported/unsupported/queries', (80, 0, 640), (g['shared+final_gate']['supported_completion'], g['shared+final_gate']['unsupported_answer'], g['shared+final_gate']['tool_executions']), 'v4 final_gate.py')
    add('NEW §7.3', 'final gate vs ECF release disagreements (main, transfer)', (0, 0), (v4['final_gate']['main']['release_disagreements_vs_ecf'], v4['final_gate']['transfer']['release_disagreements_vs_ecf']), 'v4 final_gate.py')

    gr = v4['final_gate']['main']['gate_reasons']
    add('NEW §7.3', 'gate reasons on shared: evidence/proposal-ref/ambiguous/identity', (36, 3, 20, 20),
        tuple(gr.get(f'shared+final_gate|{k}', 0) for k in ['evidence', 'proposal_reference', 'ambiguous_reference', 'identity']), 'v4 final_gate.py')
    add('NEW §7.3', 'local+gate supported/unsupported/queries', (80, 0, 640), (g['local+final_gate']['supported_completion'], g['local+final_gate']['unsupported_answer'], g['local+final_gate']['tool_executions']), 'v4 final_gate.py')
    gt = v4['final_gate']['transfer']['counts']
    add('NEW §7.3', 'transfer shared+gate supported/unsupported/queries; ECF queries', (8, 0, 64, 44),
        (gt['shared+final_gate']['supported_completion'], gt['shared+final_gate']['unsupported_answer'], gt['shared+final_gate']['tool_executions'], gt['ecf']['tool_executions']), 'v4 final_gate.py')
    qf = v4['main']['queries_by_family']
    saved = {f: qf[f]['shared'] - qf[f]['ecf'] for f in qf}
    add('NEW §7.3', 'queries avoided: entity/metric/scope/delegation (early), replay (dedup)', (60, 40, 40, 20, 40),
        (saved['entity'], saved['metric'], saved['scope'], saved['delegation'], saved['replay']), 'v4 analysis.py')
    add('NEW §7.3', 'other families avoid no queries', 0, saved['clean'] + saved['evidence'] + saved['freshness'], 'v4 analysis.py')
    ws = v4['final_gate']['main']['eligible_withheld_by_stage']
    add('NEW §7.3', 'eligible withheld under gate: model / gate', (141, 59), (ws.get('model_withheld'), ws.get('after_synthesis')), 'v4 analysis.py')
    cm = v4['main']['counts']['shared']
    add('NEW §7.2', 'shared releases with unverifiable identity (ambiguous, no context)', 20, cm['released_identity_unverifiable'], 'v4 analysis.py')
    add('NEW §7.4', 'reference ablation extra queries', 10, ab['no_context']['tool_executions'] - ab['ecf']['tool_executions'], 'ablation_summary.json')
    import subprocess
    tr_out = subprocess.run([sys.executable, '-B', '-m', 'unittest', 'discover', '-s', str(HERE), '-p', 'test_v4_extension.py'],
                            capture_output=True, text=True, cwd=A).stderr
    add('NEW §7.7', 'extension tests run / expected failures', (29, 1),
        (int(tr_out.split('Ran ')[1].split()[0]), int(tr_out.split('expected failures=')[1].split(')')[0])), 'test_v4_extension.py')

    out = HERE / 'outputs/claim_matrix.csv'
    norm = lambda x: json.dumps(list(x) if isinstance(x, tuple) else x)  # noqa: E731
    with out.open('w', newline='') as f:
        w = csv.writer(f); w.writerow(['location', 'claim', 'manuscript_value', 'recomputed_value', 'evidence', 'status'])
        bad = 0
        for loc, claim, mv, rv, src in C:
            ok = norm(mv) == norm(rv)
            bad += not ok
            w.writerow([loc, claim, norm(mv), norm(rv), src, 'VERIFIED' if ok else 'MISMATCH'])
    print(f'{len(C)} claims, {bad} mismatches -> {out.relative_to(A)}')
    for loc, claim, mv, rv, src in C:
        if norm(mv) != norm(rv):
            print('MISMATCH', loc, claim, mv, rv)


if __name__ == '__main__':
    main()
