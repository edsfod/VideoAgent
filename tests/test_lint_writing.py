"""Checks of scripts/lint_writing.py run as a CLI on small made-up trees."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'scripts' / 'lint_writing.py'
CASES = json.loads((ROOT / 'tests' / 'fixtures' / 'lint_writing' / 'cases.json').read_text(encoding='utf-8'))


def write_tree(root, files):
  for rel, text in files.items():
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding='utf-8')


def git(root, *args):
  subprocess.run(['git', *args], cwd=root, check=True, capture_output=True, text=True, encoding='utf-8')


def run(root, case):
  setup = case.get('git')
  if setup:
    git(root, 'init', '-q')
    git(root, 'add', *setup['commit'])
    git(root, '-c', 'user.name=test', '-c', 'user.email=test@example.com', 'commit', '-q', '-m', 'init')
    git(root, 'add', *setup['stage'])
  stdin = None
  if 'stdin_file' in case:
    stdin = json.dumps({'tool_name': 'Write', 'tool_input': {'file_path': str(root / case['stdin_file'])}})
  env = {**os.environ, 'PYTHONIOENCODING': 'utf-8'}
  return subprocess.run(
    [sys.executable, str(SCRIPT), '--root', str(root), *case.get('args', [])],
    cwd=root,
    check=False,
    input=stdin,
    capture_output=True,
    text=True,
    encoding='utf-8',
    env=env,
  )


@pytest.mark.parametrize('case', CASES['cases'], ids=lambda case: case['name'])
def test_lint_writing(case, tmp_path):
  write_tree(tmp_path, case['files'])
  result = run(tmp_path, case)
  output = result.stdout + result.stderr
  assert result.returncode == case['code'], output
  for expected in case.get('contains', []):
    assert expected in output
  for unexpected in case.get('absent', []):
    assert unexpected not in output
