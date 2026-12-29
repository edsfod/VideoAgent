"""Which test.yml jobs a push needs, from the files it changed.

Usage: python3 .github/scripts/changed_jobs.py [base [head]]; head defaults to HEAD. Prints the jobs and appends
cli=, gui_unit=, gui_window=, installer= and the installer test flags to $GITHUB_OUTPUT (or prints them when run by
hand).

The jobs follow how the parts depend on each other: the window drives the real CLI (it must not duplicate its
logic), its unit tests run apart from its window tests, and the installer bundles the CLI and the window. CLI code
runs cli and both GUI jobs; window code runs both GUI jobs; a GUI test file runs its own job; installer and packaging
changes run installer. Multi-purpose files are classified by their change: pyproject.toml only runs the cli job when
its dev tools or tool config changed (runtime dependencies or build settings run everything), gui/package.json only
runs the GUI jobs when only its scripts changed, and a lockfile follows a dev-only pyproject change. A file changed
only where scripts/bump_version.py writes the version runs only the cli job, whose version test checks that every
file agrees, also when the commit carries other changes. Documentation, workflow and tooling config changes run no
test job. A file no rule knows runs every job, so a missing rule costs time, never a test.

Without a base every job runs. The base is what the branch adds to main (all its commits, also those of runs a later
push cancelled), what a push to main added since the last successful main run, or a pull request's base. A push to
main compares with the latest successful `test` run on main, so commits of a cancelled or failed run are covered by
the next one.

A push to main is a fast-forward to a commit that already passed on its branch, so main repeats nothing, except to fill
the caches that later branches read (a branch reads only main's caches and its own): the npm and Electron downloads when
gui/package-lock.json changed, the LGPL FFmpeg when its build script or its cache key changed.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tomllib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts'))
import bump_version

VERSION_ONLY = Path(__file__).with_name('version_only.py')
ZERO = '0' * 40


def git(*args, check=True):
  result = subprocess.run(['git', *args], capture_output=True, text=True, encoding='utf-8', errors='replace')
  if check and result.returncode:
    raise RuntimeError(f'git {" ".join(args)}: {result.stderr}')
  return result


def show(ref, path):
  result = subprocess.run(
    ['git', 'show', f'{ref}:{path}'], capture_output=True, text=True, encoding='utf-8', errors='replace'
  )
  return result.stdout if result.returncode == 0 else None


def latest_main_success(repo, head):
  """Head SHA of the newest successful `test` run on main that is an ancestor of head, or ''."""
  if not repo or not os.environ.get('GH_TOKEN'):
    return ''
  try:
    result = subprocess.run(
      [
        'gh', 'api',
        f'repos/{repo}/actions/workflows/test.yml/runs?branch=main&status=success&per_page=30',
      ],
      capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=30, check=False,
    )
    if result.returncode:
      return ''
    runs = json.loads(result.stdout).get('workflow_runs') or []
  except (OSError, subprocess.TimeoutExpired, ValueError):
    return ''
  for run in runs:
    candidate = run.get('head_sha') or ''
    if not candidate or git('cat-file', '-e', f'{candidate}^{{commit}}', check=False).returncode:
      continue
    if git('merge-base', '--is-ancestor', candidate, head, check=False).returncode == 0:
      return candidate
  return ''


def runtime_toml_changed(old_text, new_text):
  """Whether pyproject.toml changed anything beyond dev dependencies and tool config."""
  if old_text is None or new_text is None:
    return True
  try:
    old, new = tomllib.loads(old_text), tomllib.loads(new_text)
  except tomllib.TOMLDecodeError:
    return True

  def runtime(data):
    project = dict(data.get('project') or {})
    project.pop('version', None)
    tool = data.get('tool') or {}
    return project, data.get('build-system') or {}, tool.get('setuptools') if isinstance(tool, dict) else None

  return runtime(old) != runtime(new)


def gui_package_kind(old_text, new_text):
  """'scripts' when gui/package.json changed only its scripts section, else 'package'."""
  if old_text is None or new_text is None:
    return 'package'
  try:
    old, new = json.loads(old_text), json.loads(new_text)
  except json.JSONDecodeError:
    return 'package'
  if not isinstance(old, dict) or not isinstance(new, dict):
    return 'package'
  keys = {key for key in old.keys() | new.keys() if old.get(key) != new.get(key)}
  return 'scripts' if keys and keys <= {'scripts'} else 'package'


def version_only_change(file, base, head):
  """Whether `file` changed only where bump_version.py writes the version from base to head."""
  change = bump_version.CHANGES.get(file)
  if change is None:
    return False
  old_text, new_text = show(base, file), show(head, file)
  old_match = re.search(r"__version__ = '([^']+)'", show(base, 'src/video_agent/__init__.py') or '')
  new_match = re.search(r"__version__ = '([^']+)'", show(head, 'src/video_agent/__init__.py') or '')
  if old_text is None or new_text is None or not old_match or not new_match or old_match[1] == new_match[1]:
    return False
  try:
    return change(old_text, old_match[1], new_match[1]) == new_text
  except (KeyError, ValueError):
    return False


def classify(file, base, head, pyproject_runtime):
  if file == 'pyproject.toml':
    if pyproject_runtime:
      return 'CLI runtime dependencies or build: all', (True, True, True, True, False, True, True)
    return 'CLI dev tooling or tool config: cli', (True, False, False, False, False, False, False)
  if file == 'uv.lock':
    if pyproject_runtime is not None and not pyproject_runtime:
      return 'lockfile follows pyproject dev tooling: cli', (True, False, False, False, False, False, False)
    return 'CLI dependencies or lockfile: all', (True, True, True, True, False, True, True)
  if file == 'gui/package.json':
    if gui_package_kind(show(base, file), show(head, file)) == 'scripts':
      return 'GUI scripts: gui_unit, gui_window', (False, True, True, False, False, False, False)
    return 'package config or dependencies: gui_unit, gui_window, installer', (False, True, True, True, True, True, True)
  if file in ('gui/test/installer-path.test.js', 'gui/test/update-install.test.js'):
    if file == 'gui/test/installer-path.test.js':
      return 'installer path test: installer path test', (False, False, False, True, True, False, False)
    return 'installer update test: installer update test', (False, False, False, True, False, False, True)
  if file in ('gui/test/e2e.test.js', 'gui/test/update.test.js', 'gui/scripts/window-tests.js'):
    return 'window tests: gui_window', (False, False, True, False, False, False, False)
  if file.startswith('gui/test/'):
    return 'GUI unit tests: gui_unit', (False, True, False, False, False, False, False)
  if file.startswith('gui/scripts/'):
    if file in ('gui/scripts/coverage.js', 'gui/scripts/sign-update.js'):
      return 'GUI scripts under test: gui_unit', (False, True, False, False, False, False, False)
    return 'GUI dev script: none', (False, False, False, False, False, False, False)
  if file == 'gui/installer/installer.nsh':
    return 'installer script: installer path and update tests', (False, False, False, True, True, False, True)
  if file.startswith('gui/'):
    installer = (
      file in ('gui/package-lock.json', 'gui/dev-app-update.yml', 'gui/src/updater.js', 'gui/src/update-plan.js',
               'gui/src/update-signature.js')
      or file.startswith(('gui/installer/', 'gui/assets/'))
    )
    if installer:
      path = file.startswith('gui/installer/') or file == 'gui/package-lock.json'
      return 'package, install or update: gui_unit, gui_window, installer', (False, True, True, True, path, True, True)
    return 'window code: gui_unit, gui_window', (False, True, True, False, False, False, False)
  if file.startswith('src/'):
    return 'CLI: cli, gui_unit, gui_window', (True, True, True, False, False, False, False)
  if file.startswith(('tests/', 'scripts/')):
    return 'CLI tests or maintenance scripts: cli', (True, False, False, False, False, False, False)
  if file.startswith(('packaging/', '.github/actions/ffmpeg/')):
    return 'packaging: installer', (False, False, False, True, False, True, True)
  if (
    file in ('.gitignore', '.gitattributes', 'LICENSE')
    or file.endswith('.md')
    or file.startswith(('docs/', 'notes/', '.github/'))
  ):
    return 'documentation or tooling config: none', (False, False, False, False, False, False, False)
  return 'unknown: all', (True, True, True, True, True, True, True)


def main(argv):
  base = argv[0] if argv else ''
  head = argv[1] if len(argv) > 1 else 'HEAD'
  if not base:
    event = os.environ.get('EVENT', '')
    if event == 'pull_request':
      base = os.environ.get('PR_BASE', '')
    elif event == 'push':
      if os.environ.get('REF') == 'main':
        base = latest_main_success(os.environ.get('REPO', ''), head)
      else:
        result = git('merge-base', 'HEAD', 'origin/main', check=False)
        base = result.stdout.strip() if result.returncode == 0 else ''
  if base == ZERO:
    base = ''
  if base and git('cat-file', '-e', f'{base}^{{commit}}', check=False).returncode:
    base = ''

  cli = gui_unit = gui_window = installer = installer_path = installer_dist = installer_update = False
  if not base:
    print('no base to compare with: every job runs')
    cli = gui_unit = gui_window = installer = installer_path = installer_dist = installer_update = True
  else:
    changed = [name for name in git('diff', '--name-only', base, head).stdout.splitlines() if name]
    print(f'files changed since {git("rev-parse", "--short", base).stdout.strip()}:')
    pyproject_runtime = None
    if 'pyproject.toml' in changed:
      pyproject_runtime = runtime_toml_changed(show(base, 'pyproject.toml'), show(head, 'pyproject.toml'))
    for file in changed:
      if version_only_change(file, base, head):
        cli = True
        print(f'  {file} (version only: cli)')
        continue
      why, flags = classify(file, base, head, pyproject_runtime)
      use_cli, use_gui_unit, use_gui_window, use_installer, use_path, use_dist, use_update = flags
      cli = cli or use_cli
      gui_unit = gui_unit or use_gui_unit
      gui_window = gui_window or use_gui_window
      installer = installer or use_installer
      installer_path = installer_path or use_path
      installer_dist = installer_dist or use_dist
      installer_update = installer_update or use_update
      print(f'  {file} ({why})')

  # A release commit (scripts/bump_version.py and its notes) changes nothing but the version where it is written; the
  # code it carries passed on the commit before, so only the cli job's check that every file agrees runs, and the
  # release workflow builds the installer itself.
  if base and (gui_unit or gui_window or installer):
    result = subprocess.run(
      [sys.executable, str(VERSION_ONLY), base, head], capture_output=True, text=True, encoding='utf-8', check=False
    )
    if result.returncode == 0 and result.stdout.strip() == 'yes':
      print('only the version changed: the cli job checks that every file agrees; gui and installer have nothing new to test')
      cli, gui_unit, gui_window, installer, installer_path, installer_dist, installer_update = (
        True, False, False, False, False, False, False
      )

  if base and os.environ.get('EVENT') == 'push' and os.environ.get('REF') == 'main' and os.environ.get('SHA'):
    tested = 0
    try:
      result = subprocess.run(
        [
          'gh', 'api',
          f'repos/{os.environ.get("REPO", "")}/actions/runs?head_sha={os.environ["SHA"]}&status=success&per_page=30',
          '--jq', '[.workflow_runs[] | select(.name == "test" and .head_branch != "main")] | length',
        ],
        capture_output=True, text=True, encoding='utf-8', check=False,
      )
      tested = int(result.stdout.strip() or '0') if result.returncode == 0 else 0
    except (OSError, ValueError):
      tested = 0
    if tested > 0:
      print(f'{os.environ["SHA"][:7]} already passed on its branch: main only fills caches that changed')
      changed = [name for name in git('diff', '--name-only', base, head).stdout.splitlines() if name]
      cli = gui_unit = gui_window = installer = installer_path = installer_dist = installer_update = False
      if 'gui/package-lock.json' in changed:
        gui_unit = gui_window = installer = installer_path = installer_dist = installer_update = True
      if any(name in ('packaging/ffmpeg/build.sh', '.github/actions/ffmpeg/action.yml') for name in changed):
        installer = installer_dist = installer_update = True

  values = (
    f'cli={str(cli).lower()}\ngui_unit={str(gui_unit).lower()}\n'
    f'gui_window={str(gui_window).lower()}\ninstaller={str(installer).lower()}\n'
    f'installer_path={str(installer_path).lower()}\ninstaller_dist={str(installer_dist).lower()}\n'
    f'installer_update={str(installer_update).lower()}\n'
  )
  print(
    f'jobs: cli={str(cli).lower()} gui_unit={str(gui_unit).lower()} '
    f'gui_window={str(gui_window).lower()} installer={str(installer).lower()}'
  )
  print(
    f'installer tests: path={str(installer_path).lower()} '
    f'dist={str(installer_dist).lower()} update={str(installer_update).lower()}'
  )
  output = os.environ.get('GITHUB_OUTPUT')
  if output:
    with open(output, 'a', encoding='utf-8') as file:
      file.write(values)
  else:
    print(values, end='')


if __name__ == '__main__':
  main(sys.argv[1:])
