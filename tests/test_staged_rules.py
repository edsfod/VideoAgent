"""Small rule helpers of staged.py: fix replies, M1 marks, unit tables and step names."""

from video_agent import staged


def test_valid_fix_accepts_a_reply_that_answers_with_a_section():
  assert staged.valid_fix('## 正文\n\n- **S0** 已有内容\n') is True
  assert staged.valid_fix('## 正文\n\n- **S1** 删除\n') is True
  assert staged.valid_fix('## 边界\n- 起点应挪到 `00:01:10`\n') is True
  assert staged.valid_fix('## 正文\n无\n## 画面\n无\n') is False
  assert staged.valid_fix('## 正文\n\n只有一段说不清的话\n') is False


def test_parse_regular_reads_fixes_anchors_and_empty_spans():
  text = (
    '## 改正\n'
    '- `旧词` → `新词`\n'
    '- 同一个 -> 同一个\n'
    '- 格式不对的行\n\n'
    '## 锚点\n'
    '- `00:02:00`–`00:03:00` 必看：核对公式\n'
    '- `00:00:10`–`00:00:20` 细节：小字\n'
    '- 没有时间的行\n\n'
    '## 无内容\n'
    '- `00:00:30`–`00:00:40` 纯过渡\n'
    '- 没有时间的行\n'
  )
  found = staged.parse_regular(text)
  assert found['fixes'] == [('旧词', '新词')]
  assert found['anchors'] == [
    {'start': 10, 'end': 20, 'kind': '细节', 'what': '小字', 'id': 'A1'},
    {'start': 120, 'end': 180, 'kind': '必看', 'what': '核对公式', 'id': 'A2'},
  ]
  assert found['empty'] == [{'start': 30, 'end': 40, 'why': '纯过渡'}]


def test_parse_units_skips_bad_rows_and_defaults_kind():
  units = staged.parse_units('## 单元\n- 没有时间的行\n- `00:01:00` 标题\n- `00:02:00` 标题 | 略过\n', 180)
  assert [(u['id'], u['start'], u['kind'], u['skip']) for u in units] == [
    ('U000100', 60, '论证', False),
    ('U000200', 120, '略过', True),
  ]


def test_text_helpers_without_body_and_duplicate_propositions():
  assert staged.mark_unchecked('## 画面\n- #1 无正文\n') == ('## 画面\n- #1 无正文\n', 0)
  assert staged.clean('## 画面\n- #1 无正文\n') == '## 画面\n- #1 无正文\n'
  draft = '## 正文\n\n- **S0** 甲公司把项目拆分成了若干部分。\n'
  other = '## 正文\n\n- **S0** 甲公司把项目拆分成了若干部分。\n'
  duplicated = staged.duplicates([('U1', draft), ('U2', other)])
  assert list(duplicated) == ['U2']
  assert '说的是同一件事' in duplicated['U2'][0] and 'U1' in duplicated['U2'][0]
  assert staged.step_name('W-U000110') == '写 00:01:10 起的单元'
  assert staged.step_name('W-U000110-fix') == '改 00:01:10 起的单元'
  assert staged.step_name('other') == '改查出的问题'
