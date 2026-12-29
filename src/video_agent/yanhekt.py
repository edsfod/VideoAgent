"""Yanhekt recordings downloaded by AutoSlides: an optional feature (`process --no-yanhekt` turns it off), kept
apart from processing, which knows nothing of the platform. AutoSlides saves a screen recording as `screen_<name>.mp4`
with the slides it made, and their times, in `slides_<name>/` beside it; its subtitles, `screen_<name>.srt`, are found
as any video's are."""

import json
from pathlib import Path

from .processor import Prepared
from .slide_extractor import IMAGES


def slide_folder(video):
  """Where AutoSlides puts a screen recording's slides: `slides_<name>/` beside `screen_<name>.mp4`."""
  video = Path(video).expanduser()
  return video.with_name('slides_' + video.stem.removeprefix('screen_'))


def _all_excluded(folder):
  """An empty folder is conclusive only when AutoSlides explicitly excluded every event."""
  try:
    data = json.loads((folder / 'timeline.json').read_text(encoding='utf-8-sig'))
  except (OSError, ValueError):
    return False
  if not isinstance(data, dict):
    return False
  events, resolutions = data.get('events'), data.get('resolutions')
  if not isinstance(events, list) or not events or not isinstance(resolutions, dict):
    return False
  seen = set()
  for event in events:
    if not isinstance(event, dict) or not isinstance(event.get('id'), str):
      return False
    key = event['id']
    if not key or key in seen:
      return False
    seen.add(key)
    result = resolutions.get(key)
    if not isinstance(result, dict) or result.get('state') != 'gap' or result.get('gapReason') != 'exclusion':
      return False
  return True


def prepared(video):
  """What AutoSlides made for this video, or None when it is not one of its screen recordings."""
  video = Path(video).expanduser()
  if not video.stem.startswith('screen_'):
    return None
  folder = slide_folder(video)
  if not folder.is_dir():
    return None
  if any(any(folder.glob(pattern)) for pattern in IMAGES):
    return Prepared(slides=folder, whole_screen=True)
  if _all_excluded(folder):
    return Prepared(slides=folder, whole_screen=True, confirmed_empty=True)
  return None
