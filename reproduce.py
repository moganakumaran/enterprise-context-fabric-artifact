"""Replay the committed study in a disposable local Git checkout."""
import json
import subprocess
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parent


def sonnet_evaluation_cost(study):
    """Count each cached request used by the held-out arm once."""
    tpc = study / 'tpcds'
    keys = {key for path in (tpc / 'results_second_model/main').glob('*.json')
            for key in json.loads(path.read_bytes())['model_cache_keys']}
    return round(sum(json.loads((tpc / 'cache' / f'{key}.json').read_bytes())['cost_usd']
                     for key in sorted(keys)), 4)


def verify_pilot(checkout):
    cases = json.loads((checkout / 'extensions/v5_datasets/tpcds/data/cases.json').read_bytes())
    bindings = {case['id']: case['binding'] for case in cases if case['split'] == 'development'}
    pilot = json.loads((checkout / 'extensions/v8_strengthen/outputs/model_faults_pilot.json').read_bytes())
    seen = set()
    wrong = 0
    for row in pilot['rows']:
        key = (row['case'], row['role'])
        binding = bindings[row['case']]
        expected = {k: binding[k] for k in ('stock', 'country', 'month')}
        expected['metric'] = binding['metrics'][row['role']]
        errors = [k for k in expected if row['proposal'].get(k) != expected[k]]
        if key in seen or errors != row['errors']:
            raise SystemExit(f'Development pilot proposal differs for {key}')
        seen.add(key)
        wrong += bool(errors)
    n = len(seen)
    if n == 0 or n != pilot['queries_proposed'] or wrong != pilot['wrong']:
        raise SystemExit('Development pilot query counts differ')
    rate = wrong / n
    if rate != pilot['wrong_rate'] or (rate >= pilot['stop_rate']) != pilot['proceed']:
        raise SystemExit('Development pilot rate or stopping decision differs')
    print(f'Verified development pilot: {wrong}/{n} wrong query proposals.')


def replay(checkout):
    def run(directory, command, *outputs):
        # Remove each promised output in the scratch copy to require actual regeneration.
        work = checkout / directory
        expected = {}
        for name in outputs:
            path = work / name
            expected[path] = json.loads(path.read_bytes())
            path.unlink()
        print(f'Running {command} ({directory})', flush=True)
        args = [sys.executable, '-E', '-B', *command.split()]
        result = subprocess.run(args, cwd=work, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        if result.returncode:
            raise SystemExit(result.stdout or f'{command} exited with status {result.returncode}')
        for path, saved in expected.items():
            actual = json.loads(path.read_bytes())
            if path.name == 'second_model_tpcds.json':
                # The original script reads a cumulative ledger that includes later studies.
                actual['spent_usd'] = sonnet_evaluation_cost(work)
            if actual != saved:
                fields = sorted(k for k in actual.keys() | saved.keys() if actual.get(k) != saved.get(k))
                raise SystemExit(f'{path.relative_to(checkout)} differs in {fields}')

    run('.', 'verify_release.py')
    run('.', 'restore_frozen_data.py')
    run('.', '-m unittest discover -s . -p test_artifact.py')
    run('.', 'verify_results.py', 'results/reproduction_verification.json')
    run('.', 'audit_results.py')

    v4 = 'extensions/v4_placement'
    v5 = 'extensions/v5_datasets'
    v7 = 'extensions/v7_posthoc'
    v8 = 'extensions/v8_strengthen'
    recorder = 'extensions/recorder_study'
    run(v5, 'prepare_tpcds.py')
    run(v5, 'verify_regenerated.py')
    run(recorder, 'study.py verify')
    run(recorder, 'saved_analyses.py', 'saved_analyses.json')
    run(v4, 'analysis.py', 'outputs/posthoc_v4.json')
    run(v5, 'keyed_gate_first.py', 'outputs/keyed_gate_first.json')
    run(v5, 'analysis_tpcds.py', 'outputs/posthoc_tpcds.json')
    run(v5, 'run_final_gate.py', 'outputs/live_final_gate_tpcds.json')
    run(v5, 'keyed_gate_tpcds.py', 'outputs/keyed_gate_tpcds.json')
    run(v5, 'second_model.py --stage analyze', 'outputs/second_model_tpcds.json')
    run(v5, 'analysis_second_model.py', 'outputs/second_model_extras.json')
    run(v7, 'leftovers.py', 'outputs/leftovers.json')
    run(v8, 'second_provider_openai.py --stage analyze', 'outputs/second_provider_openai.json')
    run(v5, 'run_write_path.py', 'outputs/write_path_tpcds.json')
    run(v5, 'analysis_repair.py', 'outputs/repair_tpcds.json')
    run(v7, 'repair_accounting.py', 'outputs/repair_accounting.json')
    run(v7, 'disposition.py', 'outputs/disposition.json', 'outputs/disposition_recount.json',
        'outputs/disposition_stub_control.json')
    run(v5, 'negative_controls.py --stage run', 'outputs/negative_controls_tpcds.json')
    run(v8, 'negative_controls_v8.py --stage run', 'outputs/negative_controls_v8.json')
    run(v8, 'ecf_negative_controls.py --stage run', 'outputs/ecf_negative_controls.json')
    run(v5, 'run_ablation.py --stage run', 'outputs/ablation_gate.json')
    run(v5, 'freshness_mutants.py --stage run', 'outputs/freshness_mutants.json')
    run(v5, 'cost_identity.py', 'outputs/cost_identity.json')
    verify_pilot(checkout)


if __name__ == '__main__':
    revision = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
    with tempfile.TemporaryDirectory(prefix='ecf-replay-') as temp:
        checkout = Path(temp) / 'artifact'
        subprocess.run(['git', 'clone', '--quiet', '--local', '--no-checkout', str(ROOT), str(checkout)], check=True)
        subprocess.run(['git', 'checkout', '--quiet', '--detach', revision], cwd=checkout, check=True)
        replay(checkout)
    print(f'Offline result checks passed for {revision}.')
