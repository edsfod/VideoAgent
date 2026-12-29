"""CI job selection of .github/scripts/changed_jobs.py, run on small git repositories."""

import importlib.util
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


def installer_tests(root, base):
  head = git(root, 'rev-parse', 'HEAD').strip()
  result = subprocess.run(
    [sys.executable, str(SCRIPT), base, head], cwd=root, capture_output=True, text=True, encoding='utf-8', check=True
  )
  return next(line for line in result.stdout.splitlines() if line.startswith('installer tests: '))


def changed_jobs_module():
  spec = importlib.util.spec_from_file_location('changed_jobs_under_test', SCRIPT)
  module = importlib.util.module_from_spec(spec)
  spec.loader.exec_module(module)
  return module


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
  assert jobs(tmp_path, base) == 'jobs: cli=false gui_unit=false gui_window=false installer=false'


def test_dev_dependencies_and_tool_config_run_only_cli(tmp_path):
  base = make_repo(tmp_path, {'uv.lock': 'version = "1.0.0"\n'})
  dev_pyproject = BASE_PYPROJECT.replace('dev = ["pytest"]', 'dev = ["pytest", "pytest-cov"]').replace(
    'line-length = 120', 'line-length = 100'
  )
  commit(tmp_path, {'pyproject.toml': dev_pyproject, 'uv.lock': 'version = "1.1.0"\n'})
  assert jobs(tmp_path, base) == 'jobs: cli=true gui_unit=false gui_window=false installer=false'


def test_runtime_dependencies_run_every_job(tmp_path):
  base = make_repo(tmp_path, {'uv.lock': 'version = "1.0.0"\n'})
  runtime_pyproject = BASE_PYPROJECT.replace(
    'dependencies = ["requests>=2"]', 'dependencies = ["requests>=2", "httpx>=1"]'
  )
  commit(tmp_path, {'pyproject.toml': runtime_pyproject, 'uv.lock': 'version = "1.1.0"\n'})
  assert jobs(tmp_path, base) == 'jobs: cli=true gui_unit=true gui_window=true installer=true'


def test_gui_package_scripts_only_run_gui(tmp_path):
  base = make_repo(tmp_path)
  package = dict(BASE_PACKAGE, scripts={'test': 'node --test', 'coverage': 'node scripts/coverage.js'})
  commit(tmp_path, {'gui/package.json': json.dumps(package, indent=2) + '\n'})
  assert jobs(tmp_path, base) == 'jobs: cli=false gui_unit=true gui_window=true installer=false'


def test_gui_package_build_or_dependencies_run_gui_and_installer(tmp_path):
  base = make_repo(tmp_path)
  package = dict(BASE_PACKAGE, dependencies={'a': '2'})
  commit(tmp_path, {'gui/package.json': json.dumps(package, indent=2) + '\n'})
  assert jobs(tmp_path, base) == 'jobs: cli=false gui_unit=true gui_window=true installer=true'


def test_gui_scripts_under_test_run_gui_unit_only(tmp_path):
  base = make_repo(tmp_path)
  commit(tmp_path, {'gui/scripts/coverage.js': '// coverage helper\n'})
  assert jobs(tmp_path, base) == 'jobs: cli=false gui_unit=true gui_window=false installer=false'


def test_src_tests_scripts_gui_and_packaging_map_to_their_jobs(tmp_path):
  base = make_repo(tmp_path)
  commit(tmp_path, {'src/video_agent/extra.py': 'x = 1\n'})
  assert jobs(tmp_path, base) == 'jobs: cli=true gui_unit=true gui_window=true installer=false'
  base = git(tmp_path, 'rev-parse', 'HEAD').strip()
  commit(tmp_path, {'tests/test_extra.py': 'def test_x():\n  pass\n', 'scripts/extra.py': 'x = 1\n'})
  assert jobs(tmp_path, base) == 'jobs: cli=true gui_unit=false gui_window=false installer=false'
  base = git(tmp_path, 'rev-parse', 'HEAD').strip()
  commit(tmp_path, {'gui/src/extra.js': 'const x = 1;\n'})
  assert jobs(tmp_path, base) == 'jobs: cli=false gui_unit=true gui_window=true installer=false'
  base = git(tmp_path, 'rev-parse', 'HEAD').strip()
  commit(tmp_path, {'packaging/extra.txt': 'x\n'})
  assert jobs(tmp_path, base) == 'jobs: cli=false gui_unit=false gui_window=false installer=true'
  base = git(tmp_path, 'rev-parse', 'HEAD').strip()
  commit(tmp_path, {'unknown.bin': 'x\n'})
  assert jobs(tmp_path, base) == 'jobs: cli=true gui_unit=true gui_window=true installer=true'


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
  assert jobs(tmp_path, base) == 'jobs: cli=true gui_unit=true gui_window=true installer=false'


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
  assert jobs(tmp_path, base) == 'jobs: cli=true gui_unit=false gui_window=false installer=false'


def test_version_bump_with_code_fix_only_runs_jobs_for_the_code(tmp_path):
  base_files = {
    'src/video_agent/__init__.py': "__version__ = '1.0.0'\n",
    'pyproject.toml': BASE_PYPROJECT,
    'gui/package.json': json.dumps(BASE_PACKAGE, indent=2) + '\n',
    'gui/package-lock.json': json.dumps(
      {'name': 'demo', 'version': '1.0.0', 'lockfileVersion': 3, 'packages': {'': {'version': '1.0.0'}}},
      indent=2,
    )
    + '\n',
    'uv.lock': '[[package]]\nname = "video-agent"\nversion = "1.0.0"\n',
    'README.md': 'https://example.test/releases/download/v1.0.0/video_agent-1.0.0-py3-none-any.whl\n',
  }
  base = make_repo(tmp_path, base_files)
  changed = {
    'src/video_agent/__init__.py': "__version__ = '1.1.0'\n",
    'pyproject.toml': BASE_PYPROJECT.replace('version = "1.0.0"', 'version = "1.1.0"'),
    'gui/package.json': json.dumps(dict(BASE_PACKAGE, version='1.1.0'), indent=2) + '\n',
    'gui/package-lock.json': json.dumps(
      {'name': 'demo', 'version': '1.1.0', 'lockfileVersion': 3, 'packages': {'': {'version': '1.1.0'}}},
      indent=2,
    )
    + '\n',
    'uv.lock': '[[package]]\nname = "video-agent"\nversion = "1.1.0"\n',
    'README.md': 'https://example.test/releases/download/v1.1.0/video_agent-1.1.0-py3-none-any.whl\n',
    'src/video_agent/staged_chat.py': 'def fix():\n  return 1\n',
    'tests/test_staged_chat.py': 'def test_fix():\n  pass\n',
    DOCS + 'releases/v1.1.0.md': '# 1.1.0\n',
  }
  commit(tmp_path, changed)
  assert jobs(tmp_path, base) == 'jobs: cli=true gui_unit=true gui_window=true installer=false'
  assert installer_tests(tmp_path, base) == 'installer tests: path=false dist=false update=false'
  base = git(tmp_path, 'rev-parse', 'HEAD').strip()
  gui_changed = {
    'src/video_agent/__init__.py': "__version__ = '1.2.0'\n",
    'pyproject.toml': BASE_PYPROJECT.replace('version = "1.0.0"', 'version = "1.2.0"'),
    'gui/package.json': json.dumps(dict(BASE_PACKAGE, version='1.2.0'), indent=2) + '\n',
    'gui/package-lock.json': json.dumps(
      {'name': 'demo', 'version': '1.2.0', 'lockfileVersion': 3, 'packages': {'': {'version': '1.2.0'}}},
      indent=2,
    )
    + '\n',
    'uv.lock': '[[package]]\nname = "video-agent"\nversion = "1.2.0"\n',
    'README.md': 'https://example.test/releases/download/v1.2.0/video_agent-1.2.0-py3-none-any.whl\n',
    'gui/src/fix.js': '// fix\n',
  }
  commit(tmp_path, gui_changed)
  assert jobs(tmp_path, base) == 'jobs: cli=true gui_unit=true gui_window=true installer=false'
  assert installer_tests(tmp_path, base) == 'installer tests: path=false dist=false update=false'


def test_gui_test_and_script_files_run_their_own_job(tmp_path):
  base = make_repo(tmp_path)
  commit(tmp_path, {'gui/test/e2e.test.js': '// e2e\n'})
  assert jobs(tmp_path, base) == 'jobs: cli=false gui_unit=false gui_window=true installer=false'
  base = git(tmp_path, 'rev-parse', 'HEAD').strip()
  commit(tmp_path, {'gui/test/accounts-logic.test.js': '// unit\n'})
  assert jobs(tmp_path, base) == 'jobs: cli=false gui_unit=true gui_window=false installer=false'
  base = git(tmp_path, 'rev-parse', 'HEAD').strip()
  commit(tmp_path, {'gui/test/update-install.test.js': '// installer\n'})
  assert jobs(tmp_path, base) == 'jobs: cli=false gui_unit=false gui_window=false installer=true'
  base = git(tmp_path, 'rev-parse', 'HEAD').strip()
  commit(tmp_path, {'gui/scripts/screenshots.js': '// screenshot helper\n'})
  assert jobs(tmp_path, base) == 'jobs: cli=false gui_unit=false gui_window=false installer=false'
  base = git(tmp_path, 'rev-parse', 'HEAD').strip()
  commit(tmp_path, {'gui/scripts/window-tests.js': '// window test runner\n'})
  assert jobs(tmp_path, base) == 'jobs: cli=false gui_unit=false gui_window=true installer=false'
  base = git(tmp_path, 'rev-parse', 'HEAD').strip()
  commit(tmp_path, {'gui/scripts/sign-update.js': '// sign helper\n'})
  assert jobs(tmp_path, base) == 'jobs: cli=false gui_unit=true gui_window=false installer=false'


def test_main_push_compares_with_the_last_successful_main_run(tmp_path, monkeypatch, capsys):
  base = make_repo(tmp_path)
  commit(tmp_path, {'src/video_agent/extra.py': 'x = 1\n'})
  head = commit(tmp_path, {DOCS + 'guide.md': 'only docs after the middle commit\n'})
  module = changed_jobs_module()
  real_run = module.subprocess.run

  def fake_run(args, **kwargs):
    if args and args[0] == 'gh':
      return subprocess.CompletedProcess(args, 0, json.dumps({'workflow_runs': [{'head_sha': base}]}), '')
    return real_run(args, **kwargs)

  monkeypatch.setattr(module.subprocess, 'run', fake_run)
  monkeypatch.setenv('EVENT', 'push')
  monkeypatch.setenv('REF', 'main')
  monkeypatch.setenv('SHA', head)
  monkeypatch.setenv('REPO', 'example/demo')
  monkeypatch.setenv('GH_TOKEN', 'test-token')
  monkeypatch.delenv('BEFORE', raising=False)
  monkeypatch.chdir(tmp_path)
  module.main([])
  out = capsys.readouterr().out
  # The middle commit changed CLI code, so comparing with the last success covers cli and gui even when head only
  # touches docs; comparing with BEFORE would skip both.
  assert 'jobs: cli=true gui_unit=true gui_window=true installer=false' in out


def test_main_push_runs_all_jobs_when_no_main_run_is_available(tmp_path, monkeypatch, capsys):
  make_repo(tmp_path)
  head = commit(tmp_path, {DOCS + 'guide.md': 'docs\n'})
  module = changed_jobs_module()
  real_run = module.subprocess.run

  def fake_run(args, **kwargs):
    if args and args[0] == 'gh':
      return subprocess.CompletedProcess(args, 1, '', 'gh failed')
    return real_run(args, **kwargs)

  monkeypatch.setattr(module.subprocess, 'run', fake_run)
  monkeypatch.setenv('EVENT', 'push')
  monkeypatch.setenv('REF', 'main')
  monkeypatch.setenv('SHA', head)
  monkeypatch.setenv('REPO', 'example/demo')
  monkeypatch.setenv('GH_TOKEN', 'test-token')
  monkeypatch.delenv('GITHUB_OUTPUT', raising=False)
  monkeypatch.chdir(tmp_path)
  module.main([])
  assert 'jobs: cli=true gui_unit=true gui_window=true installer=true' in capsys.readouterr().out


def test_installer_job_runs_only_the_installer_tests_its_change_needs(tmp_path):
  base = make_repo(tmp_path)
  commit(tmp_path, {'gui/test/installer-path.test.js': '// path test\n'})
  assert jobs(tmp_path, base) == 'jobs: cli=false gui_unit=false gui_window=false installer=true'
  assert installer_tests(tmp_path, base) == 'installer tests: path=true dist=false update=false'
  base = git(tmp_path, 'rev-parse', 'HEAD').strip()
  commit(tmp_path, {'gui/test/update-install.test.js': '// update test\n'})
  assert jobs(tmp_path, base) == 'jobs: cli=false gui_unit=false gui_window=false installer=true'
  assert installer_tests(tmp_path, base) == 'installer tests: path=false dist=false update=true'
  base = git(tmp_path, 'rev-parse', 'HEAD').strip()
  commit(tmp_path, {'gui/installer/installer.nsh': '; nsh\n'})
  assert jobs(tmp_path, base) == 'jobs: cli=false gui_unit=false gui_window=false installer=true'
  assert installer_tests(tmp_path, base) == 'installer tests: path=true dist=false update=true'
  base = git(tmp_path, 'rev-parse', 'HEAD').strip()
  commit(tmp_path, {'gui/src/updater.js': '// updater\n'})
  assert jobs(tmp_path, base) == 'jobs: cli=false gui_unit=true gui_window=true installer=true'
  assert installer_tests(tmp_path, base) == 'installer tests: path=false dist=true update=true'
  base = git(tmp_path, 'rev-parse', 'HEAD').strip()
  commit(tmp_path, {'packaging/notices.py': '# notices\n'})
  assert jobs(tmp_path, base) == 'jobs: cli=false gui_unit=false gui_window=false installer=true'
  assert installer_tests(tmp_path, base) == 'installer tests: path=false dist=true update=true'
