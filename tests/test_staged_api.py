"""The model API as the staged summary's channel (staged_api.py), against the fake Anthropic and OpenAI-compatible
servers: the view_file tool inside the video's folder only, the conversation kept and gone on with, the usage."""

import json

import pytest

from video_agent import model_api, staged_agy, staged_api


def config(provider, url, model='test-model'):
  return {'provider': provider, 'model': model, 'base_url': url if provider == 'anthropic' else f'{url}/v1'}


def chunk(delta, finish=None, **usage):
  return {'choices': [{'index': 0, 'delta': delta, 'finish_reason': finish}], 'usage': usage or None}


def anthropic_stream(stop_reason, blocks, usage=None):
  """The server-sent events of a streamed Anthropic reply for `blocks` in a whole reply."""
  usage = dict(usage or {})
  output = usage.pop('output_tokens', 0)
  events = [{'type': 'message_start', 'message': {'usage': usage | {'output_tokens': 1}}}]
  for index, block in enumerate(blocks):
    kind = block['type']
    if kind == 'text':
      text = block.get('text', '')
      events.append({'type': 'content_block_start', 'index': index, 'content_block': {'type': 'text', 'text': ''}})
      events.append({'type': 'content_block_delta', 'index': index, 'delta': {'type': 'text_delta', 'text': text[:2]}})
      events.append({'type': 'content_block_delta', 'index': index, 'delta': {'type': 'text_delta', 'text': text[2:]}})
    elif kind == 'thinking':
      thinking = block.get('thinking', '')
      events.append(
        {'type': 'content_block_start', 'index': index, 'content_block': {'type': 'thinking', 'thinking': ''}}
      )
      events.append(
        {'type': 'content_block_delta', 'index': index, 'delta': {'type': 'thinking_delta', 'thinking': thinking[:1]}}
      )
      events.append(
        {'type': 'content_block_delta', 'index': index, 'delta': {'type': 'thinking_delta', 'thinking': thinking[1:]}}
      )
      events.append(
        {
          'type': 'content_block_delta',
          'index': index,
          'delta': {'type': 'signature_delta', 'signature': block.get('signature', '')},
        }
      )
    elif kind == 'tool_use':
      events.append(
        {
          'type': 'content_block_start',
          'index': index,
          'content_block': {'type': 'tool_use', 'id': block['id'], 'name': block['name'], 'input': {}},
        }
      )
      payload = json.dumps(block.get('input') or {})
      events.append(
        {
          'type': 'content_block_delta',
          'index': index,
          'delta': {'type': 'input_json_delta', 'partial_json': payload[:5]},
        }
      )
      events.append(
        {
          'type': 'content_block_delta',
          'index': index,
          'delta': {'type': 'input_json_delta', 'partial_json': payload[5:]},
        }
      )
    events.append({'type': 'content_block_stop', 'index': index})
  events.append({'type': 'message_delta', 'delta': {'stop_reason': stop_reason}, 'usage': {'output_tokens': output}})
  events.append({'type': 'message_stop'})
  return {'_stream': events}


@pytest.fixture
def folder(tmp_path):
  asset = tmp_path / 'video'
  (asset / 'units').mkdir(parents=True)
  (asset / 'units' / 'sheet.jpg').write_bytes(b'\xff\xd8 a picture')  # sent as it is, never decoded
  (tmp_path / 'secret.txt').write_text('no', encoding='utf-8')
  run = asset / 'staged' / 'run'
  return asset, run / 'log' / 'W-U1.log'


def test_an_anthropic_turn_opens_pictures_in_the_folder_and_goes_on_in_its_conversation(
  folder, tmp_path, fake_model, no_proxy
):
  asset, log = folder
  sheet = (asset / 'units' / 'sheet.jpg').as_posix()
  server = fake_model(
    [
      anthropic_stream(
        'tool_use',
        [
          {'type': 'text', 'text': '先看图'},
          {'type': 'tool_use', 'id': 't1', 'name': 'view_file', 'input': {'AbsolutePath': sheet}},
          {
            'type': 'tool_use',
            'id': 't2',
            'name': 'view_file',
            'input': {'AbsolutePath': str(tmp_path / 'secret.txt')},
          },
        ],
        {'input_tokens': 100, 'cache_creation_input_tokens': 20, 'output_tokens': 30},
      ),
      anthropic_stream(
        'end_turn',
        [{'type': 'text', 'text': '单元正文'}],
        {'input_tokens': 5, 'cache_read_input_tokens': 120, 'output_tokens': 40},
      ),
      anthropic_stream('end_turn', [{'type': 'text', 'text': '改好了'}], {'output_tokens': 7}),
    ]
  )
  channel = staged_api.Channel(config('anthropic', server.url), 'secret')
  assert (channel.NAME, channel.MODEL, channel.FIX_MODEL) == ('模型 API', 'test-model', 'test-model')
  found = channel.turn('写单元 U1', asset, log)
  assert found['response'] == '单元正文'
  assert (found['calls'], found['tools'], found['tool_names']) == (2, 2, {'view_file': 2})
  assert found['usage'] == {'input': 125, 'cache_read': 120, 'output': 70, 'thinking': 0}
  assert len(found['denied']) == 1 and 'secret.txt' in found['denied'][0]
  first, second = [request['body'] for request in server.requests if request['body']][:2]
  assert first['tools'][0]['name'] == 'view_file' and first['max_tokens'] == staged_api.MAX_TOKENS
  assert first['stream'] is True
  assert first['messages'][0]['content'][-1]['cache_control'] == {'type': 'ephemeral'}
  results = second['messages'][-1]['content']
  assert results[0]['content'][1]['type'] == 'image' and results[0]['is_error'] is False
  assert results[1]['content'][0]['text'] == staged_agy.REFUSAL and results[1]['is_error'] is True
  # only the request carries the cache mark; the history kept has none, so marks do not pile up
  kept = json.loads((log.parent.parent / 'conversations' / f'{found["conversation"]}.json').read_text('utf-8'))
  assert 'cache_control' not in json.dumps(kept)

  again = channel.turn('改这些', asset, log, conversation=found['conversation'], model='fix-model')
  assert again['conversation'] == found['conversation'] and again['response'] == '改好了'
  third = [request['body'] for request in server.requests if request['body']][2]
  assert third['model'] == 'fix-model'
  assert [m['role'] for m in third['messages']] == ['user', 'assistant', 'user', 'assistant', 'user']
  assert third['messages'][-1]['content'][-1]['text'] == '改这些'
  assert 'sheet.jpg' in log.read_text('utf-8') and 'base64' not in log.read_text('utf-8')


def test_an_openai_compatible_turn_sends_the_pictures_after_the_tool_messages(folder, fake_model, no_proxy):
  asset, log = folder
  sheet = str(asset / 'units' / 'sheet.jpg')
  arguments = json.dumps({'AbsolutePath': sheet})
  call = {'index': 0, 'id': 'c1', 'type': 'function', 'function': {'name': 'view_file', 'arguments': arguments}}
  server = fake_model(
    [
      {
        '_stream': [
          chunk({'reasoning_content': '先看总图', 'tool_calls': [call]}),
          chunk(
            {},
            'tool_calls',
            prompt_tokens=50,
            completion_tokens=10,
            prompt_tokens_details={'cached_tokens': 0},
          ),
        ],
      },
      {
        '_stream': [
          chunk({'content': '正'}),
          chunk({'content': '文'}),
          chunk(
            {},
            'stop',
            prompt_tokens=80,
            completion_tokens=30,
            prompt_cache_hit_tokens=50,
            completion_tokens_details={'reasoning_tokens': 20},
          ),
        ],
      },
    ]
  )
  found = staged_api.Channel(config('openai', server.url), None).turn('写', asset, log)
  assert found['response'] == '正文'
  assert found['usage'] == {'input': 80, 'cache_read': 50, 'output': 40, 'thinking': 20}
  assert server.requests[0]['body']['stream'] is True
  messages = server.requests[1]['body']['messages']
  assert messages[0] == {'role': 'system', 'content': staged_api.SYSTEM}
  assert [m['role'] for m in messages[1:]] == ['user', 'assistant', 'tool', 'user']
  assert messages[2]['reasoning_content'] == '先看总图'  # DeepSeek refuses a tool round without its thinking
  assert messages[-1]['content'][1]['image_url']['url'].startswith('data:image/jpeg;base64,')


def test_the_output_limit_is_the_models_maximum(folder, fake_model, no_proxy):
  asset, log = folder
  claude = fake_model([anthropic_stream('end_turn', [], {})], limit=128000)
  staged_api.Channel(config('anthropic', claude.url), 'k').turn('写', asset, log)
  assert [r['path'] for r in claude.requests] == ['/v1/models/test-model', '/v1/messages']
  assert claude.requests[1]['body']['max_tokens'] == 128000


def test_deepseek_gets_the_maximum_and_its_streamed_reply_is_put_together(folder, fake_model, no_proxy):
  asset, log = folder
  sheet = str(asset / 'sheet.jpg')

  arguments = json.dumps({'AbsolutePath': sheet})
  call = {'index': 0, 'id': 'c1', 'type': 'function', 'function': {'name': 'view_file', 'arguments': arguments[:9]}}
  deepseek = fake_model(
    [
      {
        '_stream': [
          chunk({'reasoning_content': '先看'}),
          chunk({'reasoning_content': '总图', 'tool_calls': [call]}),
          chunk({'tool_calls': [{'index': 0, 'function': {'arguments': arguments[9:]}}]}),
          chunk({}, 'tool_calls', prompt_tokens=10, completion_tokens=3),
        ]
      },
      {
        '_stream': [
          chunk({'content': '正'}),
          chunk({'content': '文'}),
          chunk({'content': ''}, 'stop', prompt_tokens=30, completion_tokens=5, prompt_cache_hit_tokens=10),
        ]
      },
    ]
  )
  channel = staged_api.Channel(config('deepseek', deepseek.url), 'k')
  found = channel.turn('写', asset, log)
  assert found['response'] == '正文' and found['tools'] == 1 and not found['denied']
  assert found['usage'] == {'input': 30, 'cache_read': 10, 'output': 8, 'thinking': 0}
  first, second = (request['body'] for request in deepseek.requests)
  assert first['max_tokens'] == 393216 and first['stream'] is True
  assert second['messages'][2]['reasoning_content'] == '先看总图'
  assert second['messages'][2]['tool_calls'][0]['function']['arguments'] == arguments


def test_a_model_the_provider_does_not_have_stops_the_run_and_a_cut_reply_fails_the_turn(folder, fake_model, no_proxy):
  asset, log = folder
  server = fake_model(
    [
      {'_status': 404, 'error': {'message': 'model not found'}},
      anthropic_stream('max_tokens', [{'type': 'text', 'text': '写到一半'}], {}),
    ]
  )
  channel = staged_api.Channel(config('anthropic', server.url, 'nope'), 'k')
  with pytest.raises(staged_agy.ModelError):
    channel.turn('写', asset, log)
  with pytest.raises(staged_agy.ChannelError, match='输出上限'):
    channel.turn('写', asset, log)
  assert not (log.parent.parent / 'conversations').exists()  # failed turns keep no conversation
  with pytest.raises(staged_agy.ChannelError, match='找不到对话'):
    channel.turn('写', asset, log, conversation='missing')


def test_a_provider_that_needs_a_key_says_so_before_the_run(no_proxy):
  with pytest.raises(staged_api.SummaryError, match='No API key'):
    staged_api.Channel(config('anthropic', 'http://127.0.0.1:1'), None)


def test_retry_transient_rate_limit_but_not_an_empty_account(fake_model, no_proxy):
  server = fake_model(
    [
      {'_status': 429, 'message': 'rate limit reached'},
      {'_status': 429, 'error': {'code': 'insufficient_quota'}},
      {'unexpected': 'third request'},
    ]
  )
  with model_api._session() as http, pytest.raises(model_api.SummaryError, match='insufficient_quota'):
    model_api._post(http, server.url, {}, {})
  assert len(server.requests) == 2


def test_quota_error_inside_a_stream_stops_the_channel(folder, fake_model, no_proxy):
  asset, log = folder
  server = fake_model([{'_stream': [{'error': {'code': 'insufficient_quota'}}]}])
  channel = staged_api.Channel(config('deepseek', server.url), 'test-key')
  for _ in range(2):
    with pytest.raises(staged_agy.ChannelError, match='insufficient_quota'):
      channel.turn('写', asset, log)
  assert len(server.requests) == 1


def test_an_anthropic_thinking_block_and_tool_input_are_put_back_together(folder, fake_model, no_proxy):
  asset, log = folder
  sheet = str(asset / 'units' / 'sheet.jpg')
  thinking = {'type': 'thinking', 'thinking': '先想一想', 'signature': 'signed'}
  tool = {'type': 'tool_use', 'id': 't1', 'name': 'view_file', 'input': {'AbsolutePath': sheet}}
  server = fake_model(
    [
      anthropic_stream('tool_use', [thinking, tool], {'input_tokens': 10, 'output_tokens': 8}),
      anthropic_stream('end_turn', [{'type': 'text', 'text': '看完了'}], {'output_tokens': 4}),
    ]
  )
  found = staged_api.Channel(config('anthropic', server.url), 'k').turn('写', asset, log)
  assert found['response'] == '看完了' and found['tools'] == 1
  second = server.requests[-1]['body']
  assert second['stream'] is True
  assert second['messages'][1]['content'] == [thinking, tool]


@pytest.mark.parametrize('provider', ['openai', 'anthropic'])
def test_a_stream_that_ends_early_is_sent_again(folder, fake_model, no_proxy, provider):
  asset, log = folder
  if provider == 'openai':
    short = {'_stream': [chunk({'content': '写到一半'})]}
    whole = {'_stream': [chunk({'content': '写完'}), chunk({}, 'stop', prompt_tokens=5, completion_tokens=2)]}
  else:
    short = {
      '_stream': [
        {'type': 'message_start', 'message': {'usage': {'input_tokens': 5}}},
        {'type': 'content_block_start', 'index': 0, 'content_block': {'type': 'text', 'text': ''}},
        {'type': 'content_block_delta', 'index': 0, 'delta': {'type': 'text_delta', 'text': '写到一半'}},
      ]
    }
    whole = anthropic_stream('end_turn', [{'type': 'text', 'text': '写完'}], {'input_tokens': 5, 'output_tokens': 2})
  server = fake_model([short, whole])
  found = staged_api.Channel(config(provider, server.url), 'k' if provider == 'anthropic' else None).turn(
    '写', asset, log
  )
  assert found['response'] == '写完'
  assert len([request for request in server.requests if request['body']]) == 2


def test_a_stream_that_keeps_ending_early_fails_the_turn(folder, fake_model, no_proxy, monkeypatch):
  asset, log = folder
  monkeypatch.setattr(model_api.time, 'sleep', lambda _: None)
  server = fake_model([{'_stream': [chunk({'content': '写了'})]} for _ in range(3)])
  with pytest.raises(staged_agy.ChannelError, match='ended before'):
    staged_api.Channel(config('openai', server.url), None).turn('写', asset, log)
  assert len(server.requests) == 3


def test_a_server_that_refuses_stream_options_gets_the_stream_without_them(folder, fake_model, no_proxy):
  asset, log = folder
  server = fake_model(
    [
      {'_status': 400, 'error': {'message': 'Unrecognized request argument supplied: stream_options'}},
      {'_stream': [chunk({'content': '正文'}), chunk({}, 'stop', prompt_tokens=5, completion_tokens=2)]},
    ]
  )
  found = staged_api.Channel(config('openai', server.url), None).turn('写', asset, log)
  assert found['response'] == '正文'
  first, second = (request['body'] for request in server.requests)
  assert first['stream'] is True and 'stream_options' in first
  assert second['stream'] is True and 'stream_options' not in second


def test_a_server_that_refuses_streaming_gets_the_request_whole(folder, fake_model, no_proxy):
  asset, log = folder
  server = fake_model(
    [
      {'_status': 400, 'error': {'message': 'streaming is not supported'}},
      {
        'choices': [{'message': {'content': '正文'}, 'finish_reason': 'stop'}],
        'usage': {'prompt_tokens': 5, 'completion_tokens': 2},
      },
    ]
  )
  found = staged_api.Channel(config('openai', server.url), None).turn('写', asset, log)
  assert found['response'] == '正文'
  first, second = (request['body'] for request in server.requests)
  assert first['stream'] is True
  assert 'stream' not in second


def test_an_anthropic_server_that_refuses_streaming_gets_the_request_whole(folder, fake_model, no_proxy):
  asset, log = folder
  server = fake_model(
    [
      {'_status': 400, 'error': {'message': 'stream is not supported'}},
      {'stop_reason': 'end_turn', 'content': [{'type': 'text', 'text': '正文'}], 'usage': {'output_tokens': 3}},
    ]
  )
  found = staged_api.Channel(config('anthropic', server.url), 'k').turn('写', asset, log)
  assert found['response'] == '正文'
  posts = [request['body'] for request in server.requests if request['body']]
  assert len(posts) == 2 and posts[0]['stream'] is True and 'stream' not in posts[1]
