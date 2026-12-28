"""Checks of scripts/verify_doc_references.py run as a CLI on small made-up repositories."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'scripts' / 'verify_doc_references.py'
CASES = json.loads((ROOT / 'tests' / 'fixtures' / 'doc_references' / 'cases.json').read_text(encoding='utf-8'))


def write_tree(root, files):
  for rel, text in files.items():
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding='utf-8')


def run(root):
  env = {**os.environ, 'PYTHONIOENCODING': 'utf-8'}
  return subprocess.run(
    [sys.executable, str(SCRIPT), '--root', str(root)],
    cwd=root,
    check=False,
    capture_output=True,
    text=True,
    encoding='utf-8',
    env=env,
  )


@pytest.mark.parametrize('case', CASES['cases'], ids=lambda case: case['name'])
def test_verify_doc_references(case, tmp_path):
  files = dict(CASES['base'])
  files.update(case.get('files', {}))
  write_tree(tmp_path, files)
  result = run(tmp_path)
  output = result.stdout + result.stderr
  assert result.returncode == case['code'], output
  for expected in case.get('contains', []):
    assert expected in output
  for unexpected in case.get('absent', []):
    assert unexpected not in output
