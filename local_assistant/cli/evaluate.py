"""Evaluate synthetic labels against installed local Ollama models only.

RAW-MODEL SMOKE SUITE (separate from the production-path evaluation in
``local_assistant.cli.evaluate_production``). This harness talks to
``/api/chat`` directly with its own label prompts; it does not exercise
LocalClassifier/LocalSpecialistResponder. Scores are labeled
``suite=raw-model-smoke`` and must not be mixed with production-path results.
"""
import argparse
import datetime
import json
import os
import time
import urllib.request

from ..core.models import load_role_config
from .workflow import ROOT, validate_config


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError('Redirects are forbidden for local inference')


OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())


def request(base_url, path, body=None):
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(base_url.rstrip('/') + path, data=data, headers={'Content-Type': 'application/json'})
    with OPENER.open(req, timeout=120) as response:
        return json.load(response)


def atomic_write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_text(json.dumps(data, indent=2) + '\n')
    os.replace(temporary, path)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--models', nargs='+')
    parser.add_argument('--output', default='evals/results/latest.json')
    args = parser.parse_args()
    # Local overrides work here too: load_role_config() prefers
    # config/model_roles.local.yaml over the checked-in example.
    config = load_role_config()
    validate_config(config)
    models = args.models or config['evaluation_models']
    if any(model not in config['evaluation_models'] for model in models):
        parser.error('Choose only configured evaluation models')
    cases = json.loads((ROOT / 'evals/cases/smoke.json').read_text())
    endpoint = config['base_url']
    installed = {m['name']: m for m in request(endpoint, '/api/tags')['models']}
    result = {'schema_version': 1, 'suite': 'raw-model-smoke',
              'started_utc': datetime.datetime.now(datetime.timezone.utc).isoformat(),
              'synthetic_only': True, 'generated_code_executed': False,
              'settings': {'num_ctx': 4096, 'temperature': 0, 'num_predict': 256, 'think': False, 'keep_alive': 0},
              'limitation': 'Narrow label-based smoke tests, not a coding-agent benchmark. Latency includes loading.',
              'models': []}
    output = (ROOT / args.output).resolve()
    if not output.is_relative_to((ROOT / 'evals/results').resolve()):
        parser.error('Output must stay inside evals/results')
    for model in models:
        row = {'model': model, 'cases': []}
        result['models'].append(row)
        if model not in installed:
            row['status'] = 'missing_not_downloaded'
            atomic_write(output, result)
            print(model + ': missing; not downloaded', flush=True)
            continue
        metadata = request(endpoint, '/api/show', {'model': model})
        if metadata.get('remote_model') or metadata.get('remote_host'):
            row['status'] = 'remote_model_rejected'
            atomic_write(output, result)
            continue
        row['digest'] = installed[model].get('digest')
        row['status'] = 'completed'
        for case in cases:
            started = time.perf_counter()
            entry = {'case': case['id'], 'category': case['category'], 'passed': False}
            try:
                schema = {'type': 'object', 'properties': {key: {'type': 'string'} for key in case['expected']},
                          'required': list(case['expected']), 'additionalProperties': False}
                response = request(endpoint, '/api/chat', {
                    'model': model, 'messages': [{'role': 'system', 'content': 'Follow the task and return only the requested JSON object.'},
                                               {'role': 'user', 'content': case['prompt']}],
                    'stream': False, 'format': schema, 'think': False, 'keep_alive': 0,
                    'options': {'temperature': 0, 'num_ctx': 4096, 'num_predict': 256}})
                actual = json.loads(response['message']['content'])
                entry['passed'] = actual == case['expected'] and response.get('done_reason') != 'length'
                entry['reason'] = 'matched' if entry['passed'] else 'mismatch_or_truncated'
            except Exception as exc:
                entry['reason'] = type(exc).__name__
            entry['seconds'] = round(time.perf_counter() - started, 2)
            row['cases'].append(entry)
            atomic_write(output, result)
            print(f'{model} / {case["id"]}: {entry["reason"]} ({entry["seconds"]}s)', flush=True)
        row['passed'] = sum(c['passed'] for c in row['cases'])
        row['total'] = len(cases)
        row['total_seconds'] = round(sum(c['seconds'] for c in row['cases']), 2)
        atomic_write(output, result)
    print('Saved sanitized results to ' + str(output.relative_to(ROOT)), flush=True)


if __name__ == '__main__':
    main()
