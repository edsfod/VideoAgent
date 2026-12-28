"""The yt-dlp adapter's discovery, list checks, failures and process-output handling."""

import sys

import pytest

from video_agent import download


def test_executable_explicit_env_and_fallbacks(tmp_path, monkeypatch):
  exe = tmp_path / 'yt-dlp.exe'
  exe.write_bytes(b'')
  assert download.executable(str(exe)) == [str(exe.resolve())]
  monkeypatch.setattr(download.shutil, 'which', lambda name: '/tools/yt-dlp' if name == 'yt-dlp' else None)
  assert download.executable('yt-dlp') == ['/tools/yt-dlp']
  monkeypatch.setattr(download.shutil, 'which', lambda name: None)
  with pytest.raises(download.DownloadError, match='executable not found'):
    download.executable('missing-yt-dlp')

  monkeypatch.setenv('YT_DLP_EXECUTABLE', str(exe))
  assert download.executable() == [str(exe.resolve())]
  monkeypatch.setenv('YT_DLP_EXECUTABLE', 'yt-dlp')
  monkeypatch.setattr(download.shutil, 'which', lambda name: '/tools/yt-dlp' if name == 'yt-dlp' else None)
  assert download.executable() == ['/tools/yt-dlp']
  monkeypatch.setenv('YT_DLP_EXECUTABLE', 'missing-yt-dlp')
  monkeypatch.setattr(download.shutil, 'which', lambda name: None)
  with pytest.raises(download.DownloadError, match='does not point to an executable'):
    download.executable()

  monkeypatch.delenv('YT_DLP_EXECUTABLE', raising=False)
  monkeypatch.setenv('APPDATA', str(tmp_path / 'appdata'))
  monkeypatch.setenv('LOCALAPPDATA', str(tmp_path / 'localappdata'))
  managed = tmp_path / 'appdata' / 'media-downloader' / 'bin' / 'yt-dlp.exe'
  managed.parent.mkdir(parents=True)
  managed.write_bytes(b'')
  assert download.executable() == [str(managed.resolve())]
  managed.unlink()
  monkeypatch.setattr(download.importlib.util, 'find_spec', lambda name: object())
  assert download.executable() == [sys.executable, '-m', 'yt_dlp']
  monkeypatch.setattr(download.sys, 'frozen', True, raising=False)
  assert download.executable() == [sys.executable, '_yt-dlp']
  monkeypatch.setattr(download.importlib.util, 'find_spec', lambda name: None)
  with pytest.raises(download.DownloadError, match='yt-dlp is not installed'):
    download.executable()


def _fake_program(tmp_path, monkeypatch, body):
  script = tmp_path / 'fake_yt_dlp.py'
  script.write_text(body, encoding='utf-8')
  monkeypatch.setattr(download, 'executable', lambda explicit=None: [sys.executable, str(script)])
  return script


def test_download_urls_reports_list_check_failures_and_download_failures(tmp_path, monkeypatch):
  _fake_program(
    tmp_path,
    monkeypatch,
    """
import json, sys
from pathlib import Path
url = sys.argv[-1]
mode = url.rsplit('/', 1)[-1]
if '--dump-single-json' in sys.argv:
  if mode == 'exit':
    sys.exit(2)
  if mode == 'badjson':
    print('not json')
  elif mode == 'list':
    entries = [{'title': f't{i}'} for i in range(6)] + [{}, 'str']
    print(json.dumps({'_type': 'playlist', 'title': 'T', 'playlist_count': 9, 'entries': entries}))
  elif mode == 'multi':
    print(json.dumps({'_type': 'multi_video', 'entries': [{'title': 'a'}, {}]}))
  elif mode == 'notdict':
    print(json.dumps(['x']))
  else:
    print(json.dumps({'_type': 'video'}))
""",
  )
  messages, lists = [], []
  paths, failed = download.download_urls(
    ['https://example.com/exit', 'https://example.com/badjson'],
    tmp_path / 'out',
    status=messages.append,
  )
  assert paths == [] and failed == 2
  assert any('URL check failed' in message and 'exit status 2' in message for message in messages)
  assert any('invalid JSON' in message for message in messages)

  paths, failed = download.download_urls(
    [
      'https://example.com/list',
      'https://example.com/multi',
      'https://example.com/video',
      'https://example.com/notdict',
    ],
    tmp_path / 'out2',
    status=messages.append,
    found_list=lists.append,
  )
  assert paths == [] and failed == 4
  assert lists == [
    {'url': 'https://example.com/list', 'title': 'T', 'count': 9, 'titles': ['t0', 't1', 't2', 't3', 't4']},
    {'url': 'https://example.com/multi', 'title': '', 'count': 2, 'titles': ['a']},
  ]
  assert sum('finished without reporting a saved video path' in message for message in messages) == 2


def test_download_urls_checks_config_and_reports_spawn_errors(tmp_path, monkeypatch):
  _fake_program(tmp_path, monkeypatch, "import json, sys\nprint(json.dumps({'_type': 'video'}))\n")
  with pytest.raises(download.DownloadError, match='config file does not exist'):
    download.download_urls(['https://example.com/v'], tmp_path / 'out', config_path=tmp_path / 'missing.yml')
  messages = []
  monkeypatch.setattr(download.subprocess, 'Popen', lambda *a, **k: (_ for _ in ()).throw(OSError('boom')))
  paths, failed = download.download_urls(
    ['https://example.com/v'], tmp_path / 'out', playlist=True, status=messages.append
  )
  assert paths == [] and failed == 1
  assert any('could not run (OSError)' in message for message in messages)


def test_download_urls_passes_config_and_cookies(tmp_path, monkeypatch):
  _fake_program(
    tmp_path,
    monkeypatch,
    """
import sys
from pathlib import Path
if '--dump-single-json' in sys.argv:
  print('{"_type":"video"}')
else:
  template = sys.argv[sys.argv.index('--output') + 1]
  saved = Path(template.replace('%(title)s', 'T').replace('%(id)s', 'id').replace('%(ext)s', 'mp4'))
  saved.write_bytes(b'video')
  print(saved)
""",
  )
  config = tmp_path / 'yt-dlp.conf'
  config.write_text('--no-color\n', encoding='utf-8')
  cookies = tmp_path / 'cookies.txt'
  cookies.write_text('# Netscape HTTP Cookie File\n', encoding='utf-8')
  commands = []
  real_popen = download.subprocess.Popen

  def spy(command, **options):
    commands.append(command)
    return real_popen(command, **options)

  monkeypatch.setattr(download.subprocess, 'Popen', spy)
  paths, failed = download.download_urls(
    ['https://example.com/v'], tmp_path / 'out', config_path=config, cookies_path=cookies, status=lambda message: None
  )
  assert failed == 0 and [path.name for path in paths] == ['T [id].mp4']
  assert len(commands) == 2
  for command in commands:
    assert command[command.index('--config-locations') + 1] == str(config.resolve())
    assert command[command.index('--cookies') + 1] == str(cookies.resolve())


def test_run_reads_blank_relative_missing_and_absolute_paths(tmp_path):
  out = tmp_path / 'out'
  out.mkdir()
  (out / 'rel.mp4').write_bytes(b'')
  absolute = tmp_path / 'abs.mp4'
  absolute.write_bytes(b'')
  script = tmp_path / 'emit.py'
  script.write_text(
    'import sys\nprint()\nprint("rel.mp4")\nprint("missing.mp4")\nprint(sys.argv[1])\n',
    encoding='utf-8',
  )
  code, paths = download._run([sys.executable, str(script), str(absolute)], out)
  assert code == 0
  assert paths == [(out / 'rel.mp4').resolve(), absolute.resolve()]


def test_run_terminates_a_child_when_interrupted(tmp_path, monkeypatch):
  class Running:
    def __init__(self):
      self.terminated = False
      self.stdout = self

    def __iter__(self):
      raise KeyboardInterrupt

    def poll(self):
      return None

    def terminate(self):
      self.terminated = True

    def wait(self):
      return 0

  process = Running()
  monkeypatch.setattr(download.subprocess, 'Popen', lambda *a, **k: process)
  with pytest.raises(KeyboardInterrupt):
    download._run(['fake'], tmp_path)
  assert process.terminated
