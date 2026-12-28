"""The agy command line channel: turn execution, retries, logging and event parsing."""

import io
import json

import pytest

from video_agent import staged_agy


class FakeProcess:
  def __init__(self, lines, stderr='', write_error=None):
    self.stdout = [line if line.endswith('\n') else line + '\n' for line in lines]
    self.stderr = io.StringIO(stderr)
    self.stdin = self
    self.write_error = write_error
    self.killed = False
    self.waited = False
    self.written = ''

  def write(self, text):
    if self.write_error:
      raise self.write_error
    self.written = text

  def close(self):
    pass

  def kill(self):
    self.killed = True

  def wait(self):
    self.waited = True
    return 0


def success_lines(response='好', conversation='c1'):
  return [
    json.dumps({'conversation_id': 'found'}),
    json.dumps(
      {
        'event': 'step_update',
        'step_update': {
          'state': 'DONE',
          'step_type': 'agent_response',
          'usage': {
            'input_tokens': 4,
            'cache_read_tokens': 2,
            'output_tokens': 3,
            'thinking_tokens': 1,
          },
        },
      }
    ),
    json.dumps({'event': 'step_update', 'step_update': {'state': 'RUNNING', 'step_type': 'agent_response'}}),
    json.dumps({'event': 'step_update', 'step_update': {'state': 'ERROR', 'step_type': 'tool'}}),
    'not json',
    json.dumps(
      {
        'event': 'result',
        'result': {
          'status': 'SUCCESS',
          'response': response,
          'conversation_id': conversation,
          'denied_actions': [{'action': 'read outside'}],
        },
      }
    ),
  ]


def test_turn_reports_conversation_usage_denials_and_logs(tmp_path, monkeypatch):
  process = FakeProcess(success_lines(), stderr='some warning\n')
  commands = []
  monkeypatch.setattr(staged_agy.subprocess, 'Popen', lambda command, **options: (commands.append(command), process)[1])
  log = tmp_path / 'logs' / 'turn.log'
  found = staged_agy.turn('提示', tmp_path, log, conversation='c0')
  assert found['conversation'] == 'c1'
  assert found['response'] == '好'
  assert found['calls'] == 1 and found['failed'] == 0 and found['tools'] == 0
  assert found['usage'] == {'input': 4, 'cache_read': 2, 'output': 3, 'thinking': 1}
  assert found['denied'] == ['read outside']
  assert '--conversation' in commands[0] and commands[0][commands[0].index('--conversation') + 1] == 'c0'
  assert '提示' in process.written
  logged = log.read_text(encoding='utf-8')
  assert '--conversation c0' in logged and 'some warning' in logged


def test_turn_reports_missing_agy_and_read_failure(tmp_path, monkeypatch):
  def missing(*args, **kwargs):
    raise FileNotFoundError('agy')

  monkeypatch.setattr(staged_agy.subprocess, 'Popen', missing)
  with pytest.raises(staged_agy.ChannelError, match='找不到 agy'):
    staged_agy.turn('提示', tmp_path, tmp_path / 'log')

  attempts, slept = [], []

  def spawn(*args, **kwargs):
    attempts.append(1)
    return FakeProcess([], stderr='fatal boom', write_error=OSError(22, 'bad'))

  monkeypatch.setattr(staged_agy.subprocess, 'Popen', spawn)
  monkeypatch.setattr(staged_agy.time, 'sleep', slept.append)
  with pytest.raises(staged_agy.ChannelError, match='exited before it read the prompt.*fatal boom'):
    staged_agy.turn('提示', tmp_path, tmp_path / 'log')
  assert len(attempts) == 3 and slept == [15, 15]


def test_turn_retries_start_failures_up_to_three_times(tmp_path, monkeypatch):
  attempts, slept = [], []
  error = json.dumps({'event': 'result', 'result': {'status': 'ERROR', 'error': 'empty conversation id'}})

  def spawn(*args, **kwargs):
    attempts.append(1)
    return FakeProcess([error])

  monkeypatch.setattr(staged_agy.subprocess, 'Popen', spawn)
  monkeypatch.setattr(staged_agy.time, 'sleep', slept.append)
  with pytest.raises(staged_agy.ChannelError, match='empty conversation id'):
    staged_agy.turn('提示', tmp_path, tmp_path / 'log')
  assert len(attempts) == 3 and slept == [15, 15]


def test_turn_stops_a_turn_with_too_many_refused_tool_calls(tmp_path, monkeypatch):
  refused = json.dumps({'state': 'ERROR', 'step_type': 'tool'}, separators=(',', ':'))
  process = FakeProcess([refused, refused, refused, refused])
  monkeypatch.setattr(staged_agy.subprocess, 'Popen', lambda *a, **k: process)
  log = tmp_path / 'log'
  with pytest.raises(staged_agy.ChannelError, match=f'被拒绝的工具调用达到 {staged_agy.MAX_REFUSED} 次'):
    staged_agy.turn('提示', tmp_path, log)
  assert process.killed and log.is_file()
