// The summary tab's rules without the page: routes, writers, ways, versions, packing and links, for tests in Node.

// The command lines besides agy that write through the staged run (staged_cli.py), by their route and --channel name.
export const COMMAND_LINES = { claude: 'Claude Code', codex: 'Codex', pi: 'pi', grok: 'Grok', hermes: 'Hermes', dsh: 'DeepSeek Harness' };
/** @type {Record<string, string>} */
export const ROUTE_NOTES = {
  ...Object.fromEntries(
    Object.entries(COMMAND_LINES).map(([route, name]) => [route, `程序检查写出的内容，有问题自己让模型改。用你在 ${name} 里的登录和额度。`]),
  ),
  staged: '程序检查写出的内容，有问题自己让模型改。用你的 Antigravity 账号和额度。',
  api: '程序检查写出的内容，有问题自己让模型改。字幕和画面会发给该服务商，用量按它的价格计。',
  deepseek: '程序打开 DeepSeek 窗口一轮轮地发（第一次要在里面登录），每一轮都能在窗口里看到。',
};
export const PROVIDERS = { anthropic: 'Anthropic', openai: 'OpenAI 兼容接口', deepseek: 'DeepSeek' };

// Who writes, as a task's title names it: the names 谁来写 lists (agy without its brackets, which the title has).
/** @param {string} route */
export const writerName = (route) => /** @type {Record<string, string>} */ ({
  staged: 'agy', api: '模型 API', deepseek: 'DeepSeek 网页', ...COMMAND_LINES,
})[route];
/**
 * @param {string} route @param {any} env @param {any} tools
 * @returns {boolean}
 */
export const routeMissing = (route, env, tools) =>
  (route === 'staged' && !env?.agy) || (route in COMMAND_LINES && !tools?.writers?.[route]);
// DeepSeek's web chat is a route only when turned on in the settings.
/** @param {string} route @param {any} settings */
export const routeOff = (route, settings) => route === 'deepseek' && !settings?.deepseekWeb;
// The routes that write through the staged run (summarize --staged): agy, the model API and the other command lines.
export const STAGED_ROUTES = ['staged', 'api', ...Object.keys(COMMAND_LINES)];

// The routes under 程序自动写, as 谁来写 lists them; `copy` is the other way, 自己交给网页 AI.
export const AUTO_ROUTES = ['staged', ...Object.keys(COMMAND_LINES), 'api', 'deepseek'];
/** @param {string} route */
export const modelTakes = (route) => STAGED_ROUTES.includes(route);
// The staged route's fix turns run on a model of their own, kept as the route 'staged-fix'.
export const FIX_ROUTE = 'staged-fix';
// The model and thinking level each route runs with, chosen on the summary page and kept per route. A model not in the
// list is typed in under 自定义….
export const CUSTOM_MODEL = '\u0000custom';
// How the staged route writes (staged.suggested): by default as the video's length suggests, up to 20 minutes in one
// conversation, longer in stages; a way chosen here is kept.
export const SHORT_S = 20 * 60;
export const WAYS = { staged: '分单元写', one: '一个对话写完' };
/** @param {number} seconds @returns {'one' | 'staged'} */
export const suggestedWay = (seconds) => (seconds <= SHORT_S ? 'one' : 'staged');
// A video not processed has no length, and no summary can be started for it.
/** @param {any} video @param {any} settings */
export const stagedWay = (video, settings) =>
  settings?.stagedWay || (video?.info?.duration_s ? suggestedWay(video.info.duration_s) : 'staged');
/**
 * Whether a summary by `route` is written in one conversation, and its name in the task's title.
 * @param {string} route @param {any} video @param {any} settings
 */
export const summaryWay = (route, video, settings) => {
  const one = STAGED_ROUTES.includes(route) && stagedWay(video, settings) === 'one';
  const way = !STAGED_ROUTES.includes(route) ? '' : one ? '一个对话 ' : '分单元写 ';
  return { one, name: way + writerName(route) };
};

// The writer 程序自动写 starts with: the one used last, else the first that is there.
/**
 * @param {string | null} chosen @param {any} env @param {any} tools @param {any} settings
 * @returns {string}
 */
export const autoRoute = (chosen, env, tools, settings) =>
  [chosen, 'staged', 'api'].find((route) => route && !routeOff(route, settings) && !routeMissing(route, env, tools)) || 'api';

// Where a text came from (versions.py): written afresh, or from another version, named by its time.
/**
 * @param {any} entry @param {{ current?: any, versions: any[] }} list @param {(iso: string) => string} when
 */
export const versionLabel = (entry, list, when) => {
  const all = [list.current, ...list.versions].filter((other) => !!other);
  const parent = all.find((other) => other.id === entry.based_on);
  const origin = /** @type {Record<string, string>} */ ({
    fresh: '从头写',
    revised: `改自 ${parent ? when(parent.created) : '一个已删除的版本'}`,
    unknown: '',
  })[entry.origin];
  return [when(entry.created), entry.source, entry.note, origin].filter(Boolean).join(' · ');
};

// A video with a running or queued processing or summary task would be written twice.
/**
 * @param {any[]} tasks @param {{ path: string }} video @param {Set<string>} activeKinds
 * @param {(a: string, b: string) => boolean} sameVideo
 */
export function busyWriting(tasks, video, activeKinds, sameVideo) {
  return tasks.some((task) => activeKinds.has(task.status) && ['process', 'summary'].includes(task.kind) && sameVideo(task.video, video.path));
}

// The messages for a chat AI come from the CLI (`pack`): the first, or what the checks found in the reply imported
// last. `--new-chat` gives it with everything before it, for a conversation that has seen nothing.
/**
 * @param {{ path: string }} video @param {string} workspace @param {string | null} newChatPath
 */
export const packArgs = (video, workspace, newChatPath) => [
  'pack', video.path, '-o', workspace,
  ...(newChatPath === video.path ? ['--new-chat'] : []),
];

const joinPath = (/** @type {string} */ folder, /** @type {string} */ relative) =>
  folder.replace(/[\\/]+$/, '') + '\\' + relative.replace(/\//g, '\\');

/**
 * @typedef {{ external: true, href: string } | { external: false, image: boolean, file: string, target: string }} Target
 */
// A link in a summary: a web page, a picture (shown in the app), or a file of the video's folder or an absolute one.
/**
 * @param {{ folder: string }} info @param {string} href
 * @returns {Target}
 */
export const resolveTarget = (info, href) => {
  if (/^https?:/.test(href)) return { external: true, href };
  const target = decodeURIComponent(href.replace(/^<|>$/g, ''));
  const file = /^[a-z]:/i.test(target) ? target.replace(/\//g, '\\') : joinPath(info.folder, target);
  return { external: false, image: /\.(jpe?g|png)$/i.test(file), file, target };
};
