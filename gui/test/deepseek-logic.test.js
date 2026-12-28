// The DeepSeek web chat's decisions (deepseek-logic.js), read without a window.

const test = require('node:test');
const assert = require('node:assert/strict');
const {
  TRIES,
  uploadFailed,
  uploadBusy,
  refusedResponse,
  watchedUrl,
  sendUrl,
  readingImages,
  wrongMessage,
  uploadFailure,
  afterRefusal,
  busyNotice,
  finalAnswer,
  answerDone,
  startTimedOut,
} = require('../src/deepseek-logic');

test('the page texts that mean an upload failed or was refused, or that images are being read', () => {
  assert.equal(TRIES, 3);
  assert.ok(uploadFailed('上传失败，点击重新上传'));
  assert.ok(uploadFailed('服务器繁忙'));
  assert.ok(uploadFailed('Server busy'));
  assert.ok(uploadBusy('服务器繁忙'));
  assert.ok(uploadBusy('server is busy'));
  assert.ok(!uploadBusy('上传失败'));
  assert.ok(!uploadFailed('uploading...'));

  assert.ok(refusedResponse('{"hint":{"finish_reason":"rate_limit_reached"}}'));
  assert.ok(refusedResponse('{"biz_msg":"rate limit reached"}'));
  assert.ok(!refusedResponse('{"finish_reason":"stop"}'));
  assert.ok(readingImages('正在分析图片'));
  assert.ok(readingImages('Analyzing image...'));
  assert.ok(!readingImages('正在写'));
});

test('only chat completion and file upload requests are watched, and only completion is a send', () => {
  assert.ok(watchedUrl('https://chat.deepseek.com/api/v0/chat/completion'));
  assert.ok(watchedUrl('/api/v1/file/upload_file?x=1'));
  assert.ok(sendUrl('/api/v0/chat/completion'));
  assert.ok(!sendUrl('/api/v0/file/upload_file'));
  assert.ok(!watchedUrl('/api/v0/chat/completionX'));
  assert.ok(!watchedUrl('/api/v0/users/current'));
});

test('the outgoing request is checked for the new chat, the full prompt and every attached file', () => {
  assert.equal(wrongMessage('hello', [], true, null), '');
  assert.equal(wrongMessage('hello', [], true, {}), '');
  assert.equal(wrongMessage('hello', [], true, { parent_message_id: null, prompt: 'hello' }), '');
  assert.equal(wrongMessage('hello', [], true, { parent_message_id: 'p1', prompt: 'hello' }), '这条消息接到了别的对话后面');
  assert.equal(wrongMessage('hello', [], false, { parent_message_id: 'p1', prompt: 'hello' }), '');
  assert.equal(wrongMessage('hello world', [], false, { prompt: 'hello' }), '提示词没有发全');
  assert.equal(wrongMessage('hello', [], false, { prompt: 'hel' }), '');
  assert.equal(wrongMessage('hello', [], false, { prompt: 42 }), '');
  assert.equal(wrongMessage('hello', ['a.png', 'b.png'], false, { prompt: 'hello', ref_file_ids: ['1'] }), '只带上了 1 张图，应该是 2 张');
  assert.equal(wrongMessage('hello', ['a.png', 'b.png'], false, { prompt: 'hello', ref_file_ids: ['1', '2'] }), '');
  assert.equal(wrongMessage('hello', ['a.png'], false, { prompt: 'hello', ref_file_ids: '1' }), '');
});

test('failed uploads at their last try are refused when all busy, sent again otherwise; before that they are retried', () => {
  assert.deepEqual(uploadFailure([{ name: 'a.png', busy: true }], new Map([['a.png', 3]])), { action: 'refused' });
  assert.deepEqual(
    uploadFailure([{ name: 'a.png', busy: true }, { name: 'b.png', busy: true }], new Map([['a.png', 3], ['b.png', 3]])),
    { action: 'refused' },
  );
  assert.deepEqual(
    uploadFailure([{ name: 'a.png', busy: true }, { name: 'b.png', busy: true }], new Map([['a.png', 3], ['b.png', 2]])),
    { action: 'refused' },
  );
  assert.deepEqual(
    uploadFailure([{ name: 'a.png', busy: false }], new Map([['a.png', 3]])),
    { action: 'again', names: ['a.png'] },
  );
  assert.deepEqual(
    uploadFailure([{ name: 'a.png', busy: true }, { name: 'b.png', busy: false }], new Map([['a.png', 3], ['b.png', 3]])),
    { action: 'again', names: ['a.png', 'b.png'] },
  );
  assert.deepEqual(
    uploadFailure([{ name: 'a.png', busy: false }, { name: 'b.png', busy: true }], new Map([['a.png', 3], ['b.png', 2]])),
    { action: 'again', names: ['a.png'] },
  );
  assert.deepEqual(
    uploadFailure([{ name: 'a.png', busy: true }, { name: 'b.png', busy: false }], new Map([['a.png', 1], ['b.png', 2]])),
    { action: 'retry', attempt: 3, names: ['a.png', 'b.png'] },
  );
  assert.deepEqual(
    uploadFailure([{ name: 'a.png', busy: true }], new Map([['a.png', 2]])),
    { action: 'retry', attempt: 3, names: ['a.png'] },
  );
  assert.deepEqual(
    uploadFailure([{ name: 'unknown.png', busy: true }], new Map([['a.png', 1]])),
    { action: 'refused' },
  );
  assert.deepEqual(
    uploadFailure([{ name: 'unknown.png', busy: false }], new Map([['a.png', 1]])),
    { action: 'again', names: ['unknown.png'] },
  );
});

test('a refusal waits longer each time up to the cap and does not grow while still waiting', () => {
  const pause = 300000;
  const most = 6 * pause;
  assert.deepEqual(afterRefusal({ resumeAt: 0, refusals: 0 }, 1000, pause, most), { resumeAt: 301000, refusals: 1 });
  assert.deepEqual(afterRefusal({ resumeAt: 0, refusals: 1 }, 1000, pause, most), { resumeAt: 601000, refusals: 2 });
  assert.deepEqual(afterRefusal({ resumeAt: 0, refusals: 2 }, 1000, pause, most), { resumeAt: 1201000, refusals: 3 });
  assert.deepEqual(afterRefusal({ resumeAt: 0, refusals: 3 }, 1000, pause, most), { resumeAt: 1000 + most, refusals: 4 });
  assert.deepEqual(afterRefusal({ resumeAt: 0, refusals: 9 }, 1000, pause, most), { resumeAt: 1000 + most, refusals: 10 });
  assert.deepEqual(afterRefusal({ resumeAt: 5000, refusals: 2 }, 4999, pause, most), { resumeAt: 5000, refusals: 2 });
  assert.deepEqual(afterRefusal({ resumeAt: 5000, refusals: 2 }, 5000, pause, most), { resumeAt: 5000 + 4 * pause, refusals: 3 });
});

test('a short busy notice without a code block is sent again; a long one or one with code is the answer', () => {
  assert.equal(busyNotice({ code: null, text: '服务器繁忙，请稍后再试' }), true);
  assert.equal(busyNotice({ code: null, text: 'Server is busy' }), true);
  assert.equal(busyNotice({ code: null, text: 'TOO MANY CONCURRENT REQUESTS' }), true);
  assert.equal(busyNotice({ code: null, text: '服务器繁忙' + 'x'.repeat(194) }), true);
  assert.equal(busyNotice({ code: null, text: '服务器繁忙' + 'x'.repeat(195) }), false);
  assert.equal(busyNotice({ code: 'print(1)', text: '服务器繁忙' }), false);
  assert.equal(busyNotice({ code: null, text: 'the answer' }), false);
  assert.equal(busyNotice({ code: null, text: 'The answer is ready' }), false);
});

test('an answer with a code block returns the code fenced; otherwise its text is not fenced', () => {
  assert.deepEqual(finalAnswer({ code: 'console.log(1)', text: 'example' }), { answer: 'console.log(1)', fenced: true });
  assert.deepEqual(finalAnswer({ code: null, text: 'plain answer' }), { answer: 'plain answer', fenced: false });
  assert.deepEqual(finalAnswer({ code: '', text: 'plain answer' }), { answer: 'plain answer', fenced: false });
  assert.deepEqual(finalAnswer({ code: 'x', text: '服务器繁忙' }), { answer: 'x', fenced: true });
});

test('an answer is done once its icon is back after writing or a minute, and only after it started', () => {
  assert.equal(answerDone(false, true, 60000), false);
  assert.equal(answerDone(false, true, 60001), true);
  assert.equal(answerDone(true, true, 0), true);
  assert.equal(answerDone(false, false, 70000), false);
  assert.equal(answerDone(true, false, 70000), false);
  assert.equal(startTimedOut(false, 180000, 180000), false);
  assert.equal(startTimedOut(false, 180001, 180000), true);
  assert.equal(startTimedOut(true, 180001, 180000), false);
});
