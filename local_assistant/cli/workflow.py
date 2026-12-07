"""Read-only validation of the shared workflow foundation."""
import argparse
import json
import subprocess
from pathlib import Path

from ..core.models import ConfigError, validate_role_config
from ..core.paths import PROJECT_ROOT

ROOT = PROJECT_ROOT


def validate_config(config: dict) -> None:
    """Validate using the single role-config validator (ValueError-compatible)."""

    try:
        validate_role_config(config)
    except ConfigError as error:
        raise ValueError(str(error)) from error


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('command', choices=['validate', 'status'])
    args = parser.parse_args()
    state = json.loads((ROOT / 'work/active.yaml').read_text())
    config = json.loads((ROOT / 'config/model_roles.example.yaml').read_text())
    validate_config(config)
    task_dir = (ROOT / state['task_directory']).resolve()
    if not task_dir.is_relative_to(ROOT / 'work/tasks'):
        raise ValueError('Task directory must stay inside work/tasks')
    for name in ['intent.md', 'design.md', 'plan.md', 'handoff.md', 'review.md']:
        if not (task_dir / name).is_file():
            raise ValueError('Missing task artifact: ' + name)
    cases = json.loads((ROOT / 'evals/cases/smoke.json').read_text())
    if len({c['id'] for c in cases}) != len(cases):
        raise ValueError('Duplicate evaluation case IDs')
    production_cases = json.loads((ROOT / 'evals/cases/production.json').read_text())
    if len({c['id'] for c in production_cases}) != len(production_cases):
        raise ValueError('Duplicate production evaluation case IDs')
    for case in production_cases:
        if case.get('role') not in {'classifier', 'assistant', 'coding'}:
            raise ValueError('Invalid production case role: ' + str(case.get('id')))
    if args.command == 'status':
        print(json.dumps(state, indent=2))
        subprocess.run(['git', 'status', '--short'], cwd=ROOT, check=True)
    else:
        print(f'Workflow valid: {state["task"]}; {len(cases)} synthetic cases; '
              f'{len(production_cases)} production-path cases; local Ollama only.')


if __name__ == '__main__':
    main()
