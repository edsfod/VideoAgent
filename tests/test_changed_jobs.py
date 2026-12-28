"""CI job selection of .github/scripts/changed_jobs.py, run on small git repositories."""

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / '.github' / 'scripts' / 'changed_jobs.py'
DOCS = 'docs/'
BASE_PYPROJECT = """[project]
name = "demo"
version = "1.0.0"
dependencies = ["requests>=2"]

[dependency-groups]
dev = ["pytest"]

[tool.ruff]
line-length = 120
"""
BASE_PACKAGE = {
  'name': 'demo',
  'version': '1.0.0',
  'scripts': {'test': 'node --test'},
  'build': {'appId': 'x'},
  'dependencies': {'a': '1'},
}


def git(root, *args):
  return subprocess.run(['git', *args], cwd=root, check=True, capture_output=True, text=True, encoding='utf-8').stdout


def write_files(root, files):
  for rel, text in files.items():
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding='utf-8')


def commit(root, files):
  write_files(root, files)
  git(root, 'add', '-A')
  git(root, '-c', 'user.name=test', '-c', 'user.email=test@example.com', 'commit', '-q', '-m', 'change')
  return git(root, 'rev-parse', 'HEAD').strip()


def make_repo(root, extra=None):
  git(root, 'init', '-q')
  files = {
    'src/video_agent/__init__.py': "__version__ = '1.0.0'\n",
    'pyproject.toml': BASE_PYPROJECT,
    'gui/package.json': json.dumps(BASE_PACKAGE, indent=2) + '\n',
    'README.md': '# Demo\n',
  }
  if extra:
    files.update(extra)
  commit(root, files)
  return git(root, 'rev-parse', 'HEAD').strip()


def jobs(root, base):
  head = git(root, 'rev-parse', 'HEAD').strip()
  result = subprocess.run(
    [sys.executable, str(SCRIPT), base, head], cwd=root, capture_output=True, text=True, encoding='utf-8', check=True
  )
  return next(line for line in result.stdout.splitlines() if line.startswith('jobs: '))


def test_docs_gitignore_and_workflow_run_no_test_job(tmp_path):
  base = make_repo(tmp_path)
  commit(
    tmp_path,
    {
      '.gitignore': '.coverage\n',
      '.github/workflows/test.yml': 'name: test\n',
      'README.md': '# Demo\n\nmore\n',
    },
  )
  assert jobs(tmp_path, base) == 'jobs: cli=false gui=false installer=false'


def test_dev_dependencies_and_tool_config_run_only_cli(tmp_path):
  base = make_repo(tmp_path, {'uv.lock': 'version = "1.0.0"\n'})
  dev_pyproject = BASE_PYPROJECT.replace('dev = ["pytest"]', 'dev = ["pytest", "pytest-cov"]').replace(
    'line-length = 120', 'line-length = 100'
  )
  commit(tmp_path, {'pyproject.toml': dev_pyproject, 'uv.lock': 'version = "1.1.0"\n'})
  assert jobs(tmp_path, base) == 'jobs: cli=true gui=false installer=false'


def test_runtime_dependencies_run_every_job(tmp_path):
  base = make_repo(tmp_path, {'uv.lock': 'version = "1.0.0"\n'})
  runtime_pyproject = BASE_PYPROJECT.replace(
    'dependencies = ["requests>=2"]', 'dependencies = ["requests>=2", "httpx>=1"]'
  )
  commit(tmp_path, {'pyproject.toml': runtime_pyproject, 'uv.lock': 'version = "1.1.0"\n'})
  assert jobs(tmp_path, base) == 'jobs: cli=true gui=true installer=true'


def test_gui_package_scripts_only_run_gui(tmp_path):
  base = make_repo(tmp_path)
  package = dict(BASE_PACKAGE, scripts={'test': 'node --test', 'coverage': 'node scripts/coverage.js'})
  commit(tmp_path, {'gui/package.json': json.dumps(package, indent=2) + '\n'})
  assert jobs(tmp_path, base) == 'jobs: cli=false gui=true installer=false'


def test_gui_package_build_or_dependencies_run_gui_and_installer(tmp_path):
  base = make_repo(tmp_path)
  package = dict(BASE_PACKAGE, dependencies={'a': '2'})
  commit(tmp_path, {'gui/package.json': json.dumps(package, indent=2) + '\n'})
  assert jobs(tmp_path, base) == 'jobs: cli=false gui=true installer=true'


def test_gui_dev_scripts_run_gui_only(tmp_path):
  base = make_repo(tmp_path)
  commit(tmp_path, {'gui/scripts/coverage.js': '// coverage helper\n'})
  assert jobs(tmp_path, base) == 'jobs: cli=false gui=true installer=false'


def test_src_tests_scripts_gui_and_packaging_map_to_their_jobs(tmp_path):
  base = make_repo(tmp_path)
  commit(tmp_path, {'src/video_agent/extra.py': 'x = 1\n'})
  assert jobs(tmp_path, base) == 'jobs: cli=true gui=true installer=false'
  base = git(tmp_path, 'rev-parse', 'HEAD').strip()
  commit(tmp_path, {'tests/test_extra.py': 'def test_x():\n  pass\n', 'scripts/extra.py': 'x = 1\n'})
  assert jobs(tmp_path, base) == 'jobs: cli=true gui=false installer=false'
  base = git(tmp_path, 'rev-parse', 'HEAD').strip()
  commit(tmp_path, {'gui/src/extra.js': 'const x = 1;\n'})
  assert jobs(tmp_path, base) == 'jobs: cli=false gui=true installer=false'
  base = git(tmp_path, 'rev-parse', 'HEAD').strip()
  commit(tmp_path, {'packaging/extra.txt': 'x\n'})
  assert jobs(tmp_path, base) == 'jobs: cli=false gui=false installer=true'
  base = git(tmp_path, 'rev-parse', 'HEAD').strip()
  commit(tmp_path, {'unknown.bin': 'x\n'})
  assert jobs(tmp_path, base) == 'jobs: cli=true gui=true installer=true'


def test_combined_test_tooling_and_gui_changes_skip_installer(tmp_path):
  base = make_repo(tmp_path, {'uv.lock': 'version = "1.0.0"\n'})
  dev_pyproject = BASE_PYPROJECT.replace('dev = ["pytest"]', 'dev = ["pytest", "import-linter"]')
  package = dict(BASE_PACKAGE, scripts={'test': 'node --test', 'coverage': 'node scripts/coverage.js'})
  commit(
    tmp_path,
    {
      '.gitignore': '.coverage\n',
      '.github/workflows/test.yml': 'name: test\n',
      DOCS + 'guide.md': 'demo\n',
      'pyproject.toml': dev_pyproject,
      'uv.lock': 'version = "1.1.0"\n',
      'gui/package.json': json.dumps(package, indent=2) + '\n',
      'gui/scripts/coverage.js': '// coverage helper\n',
      'gui/src/extra.js': 'const x = 1;\n',
      'tests/test_extra.py': 'def test_x():\n  pass\n',
    },
  )
  assert jobs(tmp_path, base) == 'jobs: cli=true gui=true installer=false'


def test_version_only_commit_runs_only_cli(tmp_path):
  base_files = {
    'src/video_agent/__init__.py': "__version__ = '1.0.0'\n",
    'pyproject.toml': '[project]\nname = "demo"\nversion = "1.0.0"\n',
    'gui/package.json': '{"name": "demo", "version": "1.0.0"}\n',
    'gui/package-lock.json': '{"version": "1.0.0", "packages": {"": {"version": "1.0.0"}}}\n',
    'uv.lock': 'version = "1.0.0"\n',
    'README.md': 'https://example.test/releases/download/v1.0.0/video_agent-1.0.0-py3-none-any.whl\n',
  }
  base = make_repo(tmp_path, base_files)
  changed = {
    'src/video_agent/__init__.py': "__version__ = '1.1.0'\n",
    'pyproject.toml': '[project]\nname = "demo"\nversion = "1.1.0"\n',
    'gui/package.json': '{"name": "demo", "version": "1.1.0"}\n',
    'gui/package-lock.json': '{"version": "1.1.0", "packages": {"": {"version": "1.1.0"}}}\n',
    'uv.lock': 'version = "1.1.0"\n',
    'README.md': 'https://example.test/releases/download/v1.1.0/video_agent-1.1.0-py3-none-any.whl\n',
    DOCS + 'releases/v1.1.0.md': '# 1.1.0\n',
  }
  commit(tmp_path, changed)
  assert jobs(tmp_path, base) == 'jobs: cli=true gui=false installer=false'
