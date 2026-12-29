"""Delete stale GitHub Actions caches, keeping the newest cache per dependency family.

Usage: GH_TOKEN=... GITHUB_REPOSITORY=owner/repo python3 .github/scripts/prune_caches.py [--dry-run]

The first matching family (longest prefix first) decides how many of its caches stay: the newest ones by
last_accessed_at (or created_at). Experiment caches are deleted, unknown keys are left alone.
"""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request

API = 'https://api.github.com'

# (key prefix, how many newest caches to keep). Order matters: longer/more specific prefixes first.
FAMILIES = [
  ('installer-experiment-', 0),
  ('installer-cli-', 2),
  ('installer-', 2),
  ('electron-builder-', 1),
  ('electron-', 1),
  ('node-cache-', 1),
  ('setup-uv-', 1),
  ('ffmpeg-lgpl-', 1),
]


def family_of(key, families=FAMILIES):
  for prefix, keep in families:
    if key.startswith(prefix):
      return prefix, keep
  return None


def select_deletions(caches, families=FAMILIES):
  """Return caches to delete, keeping the newest `keep` entries of each known family."""
  grouped = {}
  for cache in caches:
    family = family_of(cache.get('key', ''), families)
    if family is None:
      continue
    grouped.setdefault(family[0], (family[1], []))[1].append(cache)
  delete = []
  for keep, entries in grouped.values():
    entries.sort(key=lambda entry: entry.get('last_accessed_at') or entry.get('created_at') or '', reverse=True)
    delete.extend(entries[keep:])
  return delete


def request(method, path, token):
  req = urllib.request.Request(
    f'{API}{path}',
    method=method,
    headers={
      'Authorization': f'Bearer {token}',
      'Accept': 'application/vnd.github+json',
      'X-GitHub-Api-Version': '2022-11-28',
    },
  )
  try:
    with urllib.request.urlopen(req, timeout=30) as response:
      body = response.read()
      return response.status, json.loads(body) if body else None
  except urllib.error.HTTPError as error:
    if error.code == 404:
      return 404, None
    raise


def list_caches(repo, token):
  caches = []
  page = 1
  while True:
    _, data = request('GET', f'/repos/{repo}/actions/caches?per_page=100&page={page}', token)
    items = (data or {}).get('actions_caches') or []
    caches.extend(items)
    if len(items) < 100:
      return caches
    page += 1


def main(argv):
  dry_run = '--dry-run' in argv
  repo = os.environ.get('GITHUB_REPOSITORY', '')
  token = os.environ.get('GH_TOKEN', '')
  if not repo or not token:
    print('GITHUB_REPOSITORY and GH_TOKEN are required', file=sys.stderr)
    return 2
  caches = list_caches(repo, token)
  delete = select_deletions(caches)
  total_mb = sum(cache.get('size_in_bytes', 0) for cache in caches) / 1048576
  freed_mb = sum(cache.get('size_in_bytes', 0) for cache in delete) / 1048576
  print(f'{len(caches)} caches ({total_mb:.0f} MB); {len(delete)} stale ({freed_mb:.0f} MB)')
  for cache in sorted(delete, key=lambda entry: entry.get('key', '')):
    mb = cache.get('size_in_bytes', 0) / 1048576
    print(f'{"would delete" if dry_run else "delete"} {cache.get("key")} ({mb:.0f} MB)')
    if not dry_run:
      status, _ = request('DELETE', f'/repos/{repo}/actions/caches/{cache.get("id")}', token)
      if status not in (204, 404):
        print(f'failed to delete cache {cache.get("id")}: HTTP {status}', file=sys.stderr)
  return 0


if __name__ == '__main__':
  raise SystemExit(main(sys.argv[1:]))
