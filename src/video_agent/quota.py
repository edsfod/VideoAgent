"""Explicit usage caps, not short-lived request rate limits. Concurrent desktop jobs on the same route
share a notice until they finish; a manual retry starts with a fresh allowance check."""

import os
import re
from pathlib import Path

from . import files


class Exhausted(RuntimeError):
  pass


def exhausted(error):
  return bool(
    re.search(
      r'hit your usage limit|usage_limit_reached|insufficient_quota|exceeded your current quota|'
      r'quota (?:is )?(?:exhausted|depleted)|insufficient[_ ]balance|credit balance is too low|'
      r'余额不足|额度(?:已)?(?:用完|耗尽)|已达到用量上限',
      str(error),
      re.IGNORECASE,
    )
  )


def check():
  if (path := os.environ.get('VA_QUOTA_FILE')) and Path(path).is_file():
    raise Exhausted(Path(path).read_text(encoding='utf-8'))


def notify(message):
  if path := os.environ.get('VA_QUOTA_FILE'):
    files.write_text(path, message)
