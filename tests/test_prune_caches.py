"""Selection logic of .github/scripts/prune_caches.py."""

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / '.github' / 'scripts' / 'prune_caches.py'


def script_module():
  spec = importlib.util.spec_from_file_location('prune_caches_under_test', SCRIPT)
  module = importlib.util.module_from_spec(spec)
  spec.loader.exec_module(module)
  return module


def cache(cid, key, accessed):
  return {'id': cid, 'key': key, 'size_in_bytes': 1, 'last_accessed_at': accessed, 'created_at': accessed}


def test_keeps_newest_per_family_and_specific_prefixes_win():
  module = script_module()
  caches = [
    cache(1, 'electron-aaa', '2026-12-18T00:00:00Z'),
    cache(2, 'electron-bbb', '2026-12-29T00:00:00Z'),
    cache(3, 'electron-builder-aaa', '2026-12-18T00:00:00Z'),
    cache(4, 'electron-builder-bbb', '2026-12-29T00:00:00Z'),
    cache(5, 'node-cache-aaa', '2026-12-18T00:00:00Z'),
    cache(6, 'node-cache-bbb', '2026-12-29T00:00:00Z'),
    cache(7, 'setup-uv-aaa', '2026-12-18T00:00:00Z'),
    cache(8, 'setup-uv-bbb', '2026-12-29T00:00:00Z'),
    cache(9, 'ffmpeg-lgpl-2-aaa', '2026-12-18T00:00:00Z'),
    cache(10, 'ffmpeg-lgpl-2-bbb', '2026-12-29T00:00:00Z'),
    cache(11, 'installer-v1-aaa', '2026-12-18T00:00:00Z'),
    cache(12, 'installer-v1-bbb', '2026-12-20T00:00:00Z'),
    cache(13, 'installer-v1-ccc', '2026-12-29T00:00:00Z'),
    cache(14, 'installer-experiment-v2-aaa', '2026-12-29T00:00:00Z'),
    cache(15, 'other-cache', '2026-12-01T00:00:00Z'),
    cache(16, 'installer-cli-v1-aaa', '2026-12-18T00:00:00Z'),
    cache(17, 'installer-cli-v1-bbb', '2026-12-20T00:00:00Z'),
    cache(18, 'installer-cli-v1-ccc', '2026-12-29T00:00:00Z'),
  ]
  deleted = {entry['id'] for entry in module.select_deletions(caches)}
  assert deleted == {1, 3, 5, 7, 9, 11, 14, 16}
