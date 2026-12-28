// The summary page's rules (summary-logic.js), read without a window.

const test = require('node:test');
const assert = require('node:assert/strict');
const logic = import('../src/renderer/summary-logic.js');

const ENV = { agy: true };
const TOOLS = { writers: { claude: 'claude.exe', codex: 'codex.exe' } };
const SETTINGS = { deepseekWeb: false };

test('writers are named for task titles and every offered route has a note', async () => {
  const { ROUTE_NOTES, AUTO_ROUTES, writerName } = await logic;
  assert.equal(writerName('staged'), 'agy');
  assert.equal(writerName('api'), '模型 API');
  assert.equal(writerName('deepseek'), 'DeepSeek 网页');
  assert.equal(writerName('codex'), 'Codex');
  assert.equal(writerName('dsh'), 'DeepSeek Harness');
  assert.equal(writerName('unknown'), undefined);
  for (const route of AUTO_ROUTES) assert.ok(ROUTE_NOTES[route]?.length > 0, route);
});

test('the suggested way is one conversation up to 20 minutes, stages after that', async () => {
  const { suggestedWay } = await logic;
  assert.equal(suggestedWay(0), 'one');
  assert.equal(suggestedWay(1200), 'one');
  assert.equal(suggestedWay(1201), 'staged');
});

test('a saved way wins; otherwise the video length decides, and no length means stages', async () => {
  const { stagedWay } = await logic;
  const short = { info: { duration_s: 600 } };
  const long = { info: { duration_s: 1800 } };
  assert.equal(stagedWay(short, {}), 'one');
  assert.equal(stagedWay(long, {}), 'staged');
  assert.equal(stagedWay(short, { stagedWay: 'staged' }), 'staged');
  assert.equal(stagedWay(long, { stagedWay: 'one' }), 'one');
  assert.equal(stagedWay({ info: { duration_s: 0 } }, {}), 'staged');
  assert.equal(stagedWay({ info: null }, {}), 'staged');
  assert.equal(stagedWay(null, {}), 'staged');
});

test('the summary name carries the way for staged routes and no prefix for the web routes', async () => {
  const { summaryWay } = await logic;
  const short = { info: { duration_s: 600 } };
  const long = { info: { duration_s: 1800 } };
  assert.deepEqual(summaryWay('staged', short, {}), { one: true, name: '一个对话 agy' });
  assert.deepEqual(summaryWay('staged', long, {}), { one: false, name: '分单元写 agy' });
  assert.deepEqual(summaryWay('api', short, {}), { one: true, name: '一个对话 模型 API' });
  assert.deepEqual(summaryWay('api', long, {}), { one: false, name: '分单元写 模型 API' });
  assert.deepEqual(summaryWay('claude', short, {}), { one: true, name: '一个对话 Claude Code' });
  assert.deepEqual(summaryWay('claude', long, {}), { one: false, name: '分单元写 Claude Code' });
  assert.deepEqual(summaryWay('staged', short, { stagedWay: 'staged' }), { one: false, name: '分单元写 agy' });
  assert.deepEqual(summaryWay('deepseek', short, {}), { one: false, name: 'DeepSeek 网页' });
});

test('a route is missing when its tool is not there; only DeepSeek can be off', async () => {
  const { routeMissing, routeOff } = await logic;
  assert.equal(routeMissing('staged', { agy: '' }, TOOLS), true);
  assert.equal(routeMissing('staged', ENV, TOOLS), false);
  assert.equal(routeMissing('staged', null, null), true);
  assert.equal(routeMissing('claude', ENV, TOOLS), false);
  assert.equal(routeMissing('codex', ENV, { writers: { claude: 'claude.exe' } }), true);
  assert.equal(routeMissing('codex', ENV, null), true);
  assert.equal(routeMissing('api', { agy: false }, null), false);
  assert.equal(routeMissing('deepseek', { agy: false }, null), false);
  assert.equal(routeOff('deepseek', { deepseekWeb: false }), true);
  assert.equal(routeOff('deepseek', { deepseekWeb: true }), false);
  assert.equal(routeOff('deepseek', {}), true);
  assert.equal(routeOff('staged', { deepseekWeb: false }), false);
  assert.equal(routeOff('api', {}), false);
});

test('only the staged routes take a model and a thinking level', async () => {
  const { modelTakes } = await logic;
  for (const route of ['staged', 'api', 'claude', 'codex', 'pi', 'grok', 'hermes', 'dsh']) {
    assert.equal(modelTakes(route), true, route);
  }
  for (const route of ['deepseek', 'copy', '']) assert.equal(modelTakes(route), false, route);
});

test('the automatic route keeps the last choice when it is there, else the first available, else the model API', async () => {
  const { autoRoute } = await logic;
  assert.equal(autoRoute('claude', ENV, TOOLS, SETTINGS), 'claude');
  assert.equal(autoRoute('pi', ENV, TOOLS, SETTINGS), 'staged');
  assert.equal(autoRoute('staged', { agy: false }, TOOLS, SETTINGS), 'api');
  assert.equal(autoRoute('deepseek', ENV, TOOLS, SETTINGS), 'staged');
  assert.equal(autoRoute('deepseek', ENV, TOOLS, { deepseekWeb: true }), 'deepseek');
  assert.equal(autoRoute('deepseek', { agy: false }, TOOLS, SETTINGS), 'api');
  assert.equal(autoRoute(null, ENV, TOOLS, SETTINGS), 'staged');
  assert.equal(autoRoute(null, { agy: false }, null, SETTINGS), 'api');
  assert.equal(autoRoute(null, { agy: false }, TOOLS, { deepseekWeb: true }), 'api');
});

test('a version label names its time, source, note and origin, with its parent time when revised', async () => {
  const { versionLabel } = await logic;
  const when = (iso) => `T(${iso})`;
  const current = { id: 'v1', created: '2026-01-01T10:00:00Z', source: '网页 AI', note: '初稿', origin: 'fresh' };
  assert.equal(versionLabel(current, { current, versions: [] }, when), 'T(2026-01-01T10:00:00Z) · 网页 AI · 初稿 · 从头写');
  const revised = { id: 'v2', created: '2026-01-02T10:00:00Z', based_on: 'v1', origin: 'revised', file: '总结-2.md' };
  assert.equal(versionLabel(revised, { current, versions: [revised] }, when), 'T(2026-01-02T10:00:00Z) · 改自 T(2026-01-01T10:00:00Z)');
  assert.equal(versionLabel(revised, { current: null, versions: [current, revised] }, when), 'T(2026-01-02T10:00:00Z) · 改自 T(2026-01-01T10:00:00Z)');
  const orphan = { ...revised, based_on: 'gone' };
  assert.equal(versionLabel(orphan, { current, versions: [orphan] }, when), 'T(2026-01-02T10:00:00Z) · 改自 一个已删除的版本');
  const unknown = { id: 'v3', created: '2026-01-03T10:00:00Z', origin: 'unknown', source: '', note: null };
  assert.equal(versionLabel(unknown, { current, versions: [] }, when), 'T(2026-01-03T10:00:00Z)');
  const bare = { id: 'v4', created: '2026-01-04T10:00:00Z' };
  assert.equal(versionLabel(bare, { current, versions: [] }, when), 'T(2026-01-04T10:00:00Z)');
});

test('a video is busy writing while an active processing or summary task is on it', async () => {
  const { busyWriting } = await logic;
  const ACTIVE = new Set(['queued', 'running']);
  const sameVideo = (a, b) => !!a && !!b && a.replace(/\//g, '\\').toLowerCase() === b.replace(/\//g, '\\').toLowerCase();
  const video = { path: 'C:\\v\\one.mp4' };
  const task = (kind, status, path = video.path) => ({ kind, status, video: path });
  assert.equal(busyWriting([task('process', 'queued')], video, ACTIVE, sameVideo), true);
  assert.equal(busyWriting([task('summary', 'running')], video, ACTIVE, sameVideo), true);
  assert.equal(busyWriting([task('process', 'running', 'c:/v/ONE.mp4')], video, ACTIVE, sameVideo), true);
  assert.equal(busyWriting([task('process', 'done')], video, ACTIVE, sameVideo), false);
  assert.equal(busyWriting([task('process', 'failed')], video, ACTIVE, sameVideo), false);
  assert.equal(busyWriting([task('download', 'queued')], video, ACTIVE, sameVideo), false);
  assert.equal(busyWriting([task('compress', 'running')], video, ACTIVE, sameVideo), false);
  assert.equal(busyWriting([task('process', 'running', 'C:\\v\\two.mp4')], video, ACTIVE, sameVideo), false);
  assert.equal(busyWriting([], video, ACTIVE, sameVideo), false);
});

test('pack arguments add --new-chat only when the video is the one set for a new conversation', async () => {
  const { packArgs } = await logic;
  const video = { path: 'C:\\v\\one.mp4' };
  assert.deepEqual(packArgs(video, 'D:\\work', null), ['pack', 'C:\\v\\one.mp4', '-o', 'D:\\work']);
  assert.deepEqual(packArgs(video, 'D:\\work', 'C:\\v\\one.mp4'), ['pack', 'C:\\v\\one.mp4', '-o', 'D:\\work', '--new-chat']);
  assert.deepEqual(packArgs(video, 'D:\\work', 'C:\\v\\two.mp4'), ['pack', 'C:\\v\\one.mp4', '-o', 'D:\\work']);
  assert.deepEqual(packArgs(video, 'D:\\work', undefined), ['pack', 'C:\\v\\one.mp4', '-o', 'D:\\work']);
});

test('a summary link is an external page, a picture or a file resolved from the video folder', async () => {
  const { resolveTarget } = await logic;
  const info = { folder: 'C:\\videos\\one' };
  assert.deepEqual(resolveTarget(info, 'https://example.com/a?b=1'), { external: true, href: 'https://example.com/a?b=1' });
  assert.deepEqual(resolveTarget(info, 'http://example.com/pic.jpg'), { external: true, href: 'http://example.com/pic.jpg' });
  assert.deepEqual(resolveTarget(info, 'images/a.jpg'), {
    external: false, image: true, file: 'C:\\videos\\one\\images\\a.jpg', target: 'images/a.jpg',
  });
  assert.deepEqual(resolveTarget(info, 'notes/a.md'), {
    external: false, image: false, file: 'C:\\videos\\one\\notes\\a.md', target: 'notes/a.md',
  });
  assert.deepEqual(resolveTarget(info, '<C:/pics/图.PNG>'), {
    external: false, image: true, file: 'C:\\pics\\图.PNG', target: 'C:/pics/图.PNG',
  });
  assert.deepEqual(resolveTarget(info, 'C:\\pics\\a.jpeg'), {
    external: false, image: true, file: 'C:\\pics\\a.jpeg', target: 'C:\\pics\\a.jpeg',
  });
  assert.deepEqual(resolveTarget(info, 'C:/pics/a.gif'), {
    external: false, image: false, file: 'C:\\pics\\a.gif', target: 'C:/pics/a.gif',
  });
  assert.deepEqual(resolveTarget(info, '%E5%9B%BE/%E7%89%87.png'), {
    external: false, image: true, file: 'C:\\videos\\one\\图\\片.png', target: '图/片.png',
  });
  assert.deepEqual(resolveTarget({ folder: 'C:\\videos\\one\\' }, 'a.jpg'), {
    external: false, image: true, file: 'C:\\videos\\one\\a.jpg', target: 'a.jpg',
  });
});
