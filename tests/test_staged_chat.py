"""A chat AI as the staged run's channel (staged_chat.py): pack gives the message with its pictures, summarize --import
--chat takes the reply, the checks answer it with the next message in the same conversation, and the last reply saves
the summary."""

import io
import json
import re
import zipfile
from pathlib import Path

import pytest
from test_staged import OneChannel

from video_agent import cli, files, staged, staged_chat, versions
from video_agent.evidence import SUMMARY_NAME
from video_agent.processor import process_video


@pytest.fixture
def processed(sample_video, tmp_path):
  workspace = tmp_path / 'my work'  # a space in the path, which the pictures' paths carry
  process_video(sample_video, workspace, interval=2, max_frames=6, status=lambda message: None)
  return sample_video, workspace


def waiting(video, workspace):
  asset = staged.evidence.processed(video.resolve(), workspace.resolve())[2]
  found = staged.open_run(asset, 'one', staged_chat.KIND)
  return found and staged_chat.waiting(found)


def reply(prompt):
  """What a chat AI that does as it is asked writes to the first message."""
  return OneChannel().turn(prompt, None, None)['response']


def import_reply(monkeypatch, video, workspace, text, *more):
  monkeypatch.setattr('sys.stdin', io.TextIOWrapper(io.BytesIO(text.encode('utf-8'))))
  return cli.main(['summarize', str(video), '-o', str(workspace), '--import', '-', '--chat', *more])


def test_many_units_share_a_fix_without_a_long_reply_path(processed):
  channel = staged_chat.Channel()
  run = staged.Run(*processed, one=True, channel=channel)
  key = 'W-' + '+'.join(f'U{i:06}' for i in range(49)) + '-fix1'
  with pytest.raises(staged_chat.Waiting):
    run.turn(key, '修改')
  assert staged_chat.answer(run.dir, '回答') == key
  (reply,) = (run.dir / 'chat').glob('*.md')
  assert len(files.temporary_beside(reply).name) < 64
  assert run.turn(key, '修改')['response'] == '回答\n'
  assert staged_chat.history(run.dir)[0]['key'] == key
  run.reject_fix(key)
  with pytest.raises(staged_chat.Waiting):
    run.turn(key, '修改')


def test_a_long_key_without_plus_also_gets_a_short_reply_path(tmp_path):
  key = 'M-' + 'x' * 300
  path = staged_chat.reply_path(tmp_path / 'chat', key)
  assert len(str(path)) <= 240 and path.name.startswith('batch-') and path.suffix == '.md'


def test_a_batch_reply_saved_under_its_old_name_still_works(tmp_path):
  key = 'W-U000000+U000004-fix1'
  files.write_text(tmp_path / 'chat' / f'{key}.md', '回答')
  log = tmp_path / 'log' / f'{key}.log'
  assert staged_chat.Channel().turn('修改', tmp_path, log)['response'] == '回答\n'


def test_a_chat_ai_writes_in_one_conversation_and_is_answered_with_what_the_checks_found(
  processed, tmp_path, monkeypatch, capsys
):
  video, workspace = processed
  # nothing to answer before a message has gone out
  with pytest.raises(SystemExit):
    import_reply(monkeypatch, video, workspace, '……')
  assert 'no message is waiting' in capsys.readouterr().err

  assert (
    cli.main(['pack', str(video), '-o', str(workspace), '--folder', str(tmp_path / 'out'), '--max-files', '3']) == 0
  )
  folder = tmp_path / 'out' / f'{video.stem}-第1条消息'
  assert capsys.readouterr().out.strip() == f'{folder} (2 pictures)'
  text = (folder / staged_chat.PROMPT_NAME).read_text(encoding='utf-8')
  sent = sorted(p.name for p in folder.iterdir() if p.name != staged_chat.PROMPT_NAME)
  # the pictures by the names of the files sent, the sheets first; the rest named as not sent; no path of this PC
  assert len(sent) == 2 and all(name in text for name in sent) and '-sheet' in sent[0] or 'sheet' in sent[0]
  assert staged_chat.NOT_SENT in text and str(workspace.resolve().as_posix()) not in text
  assert '先看附上的这些总图' in text and 'view_file' not in text and text.endswith(staged_chat.FENCE)

  # `show` says which message waits, for the window
  def message_number():
    capsys.readouterr()
    assert cli.main(['show', str(video), '-o', str(workspace)]) == 0
    return json.loads(capsys.readouterr().out)['chat_message']

  assert message_number() == 1

  # a reply with the second unit left out: the checks send it back, in the same conversation
  first = waiting(video, workspace)['prompt']
  whole = reply(first)
  cut = re.sub(r'===== U000004 =====.*?(?=={5} 全局)', '===== U000004 =====\n\n', whole, flags=re.DOTALL)
  assert import_reply(monkeypatch, video, workspace, f'````markdown\n{cut}````\n') == 0
  said = capsys.readouterr().err
  assert 'pack the next message with' in said
  fix = waiting(video, workspace)
  assert fix['key'] == 'W-U000004-fix1' and '「图表」' in fix['prompt']
  assert message_number() == 2

  # pack gives that next message; for a new conversation, with the one before and its reply
  assert cli.main(['pack', str(video), '-o', str(workspace)]) == 0
  assert capsys.readouterr().out.startswith(staged_chat.for_chat(fix['prompt'], tmp_path)[0][:40])
  assert cli.main(['pack', str(video), '-o', str(workspace), '--new-chat']) == 0
  again = capsys.readouterr().out
  assert again.startswith('下面是之前一个对话里的全部消息') and '===== 你对第 1 条的回答 =====' in again

  # the fixed unit: the run goes on and saves the summary
  unit = re.search(r'===== U000004 =====\n(.*?)(?=={5} 全局)', whole, re.DOTALL)[1]
  assert import_reply(monkeypatch, video, workspace, unit, '--source', '网页 AI') == 0
  target = capsys.readouterr().out.strip().splitlines()[-1]
  assert target.endswith(SUMMARY_NAME)
  current = versions.listing(target)['current']
  assert current['source'] == '网页 AI 一个对话' and current['note'] == '2 轮'
  assert '- **S0** `事实` `00:00:05`' in Path(target).read_text(encoding='utf-8')
  assert waiting(video, workspace) is None
  assert message_number() is None


@pytest.mark.parametrize(
  'reviewed',
  [
    '无',
    '- `00:00:05` 仍听不清是允许还是禁止，影响图表结论。',
    '- `00:00:05`–`00:00:06` 仍听不清是允许还是禁止，影响图表结论。',
  ],
)
def test_review_after_unit_fixes_replaces_only_the_final_list(processed, monkeypatch, capsys, reviewed):
  video, workspace = processed
  pack = ['pack', str(video), '-o', str(workspace)]
  assert cli.main(pack) == 0
  whole = reply(waiting(video, workspace)['prompt'])
  unit = re.search(r'===== U000004 =====\n(.*?)(?=={5} 全局)', whole, re.DOTALL)[1]
  first = whole.replace(unit, '\n').replace('## 需确认\n无', '## 需确认\n- `00:00:01` 博主姓名不详')
  assert import_reply(monkeypatch, video, workspace, first) == 0
  assert waiting(video, workspace)['key'] == 'W-U000004-fix1'
  assert import_reply(monkeypatch, video, workspace, unit + '\n## 需确认\n- `00:00:05` 图表有歧义') == 0
  review = waiting(video, workspace)
  assert review['key'] == 'ONE-review'
  assert '博主姓名不详' in review['prompt'] and '图表有歧义' in review['prompt']
  assert 'S0** `事实` `00:00:05`' in review['prompt']

  # A bad reply must neither clear the list nor be replayed when the user packs again.
  with pytest.raises(SystemExit):
    import_reply(monkeypatch, video, workspace, '## 需确认\n说不准')
  assert cli.main(pack) == 0
  assert waiting(video, workspace) == review
  capsys.readouterr()
  assert import_reply(monkeypatch, video, workspace, f'## 需确认\n{reviewed}\n\n## 概要\n不要覆盖') == 0
  text = Path(capsys.readouterr().out.strip().splitlines()[-1]).read_text(encoding='utf-8')
  assert '不要覆盖' not in text and '博主姓名不详' not in text and '图表有歧义' not in text
  assert f'需确认 {int(reviewed != "无")} 处' in text
  assert reviewed in staged.section(text, '需确认')
  assert waiting(video, workspace) is None


def test_a_fix_can_add_the_first_doubt_to_a_unit_without_a_list():
  draft = '## 正文\n- **S0** `事实` `00:00:01` 正文\n'
  merged, _ = staged.merge(draft, '## 需确认\n- `00:00:01` 允许还是禁止')
  assert staged.section(merged, '需确认') == '- `00:00:01` 允许还是禁止'


def test_pack_zips_the_message_with_every_picture_and_prints_it_without(processed, tmp_path, capsys):
  video, workspace = processed
  assert cli.main(['pack', str(video), '-o', str(workspace)]) == 0
  text = capsys.readouterr().out
  assert text.startswith('你在做视频总结，一个对话写完整篇') and '我们看看这张图表' in text
  assert staged_chat.TEXT_ONLY in text and '.jpg' not in text  # no picture is named as if it came along
  archive = tmp_path / 'm.zip'
  assert cli.main(['pack', str(video), '-o', str(workspace), '--zip', str(archive)]) == 0
  with zipfile.ZipFile(archive) as opened:
    names = opened.namelist()
    zipped = opened.read(staged_chat.PROMPT_NAME).decode('utf-8')
  assert names[0] == staged_chat.PROMPT_NAME and len(names) > 3 and staged_chat.NOT_SENT not in zipped
  assert staged_chat.TEXT_ONLY not in zipped
  # the same message, not a new run: one run waits
  runs = [p for p in (workspace / '*').parent.glob('*/staged/2*')]
  assert len(runs) == 1 and json.loads((runs[0] / 'run.json').read_text('utf-8'))['channel'] == staged_chat.KIND


def test_a_later_message_copied_as_text_does_not_disown_the_pictures_sent_before(tmp_path):
  message = f'看上一条消息附上的图，然后改：{tmp_path.resolve().as_posix()}/staged/captured/001.jpg'
  first = staged_chat.for_chat(message, tmp_path, attach=False)[0]
  later = staged_chat.for_chat(message, tmp_path, attach=False, earlier=True)[0]
  assert staged_chat.TEXT_ONLY in first and staged_chat.TEXT_ONLY_LATER not in first
  assert staged_chat.TEXT_ONLY_LATER in later and staged_chat.TEXT_ONLY not in later
