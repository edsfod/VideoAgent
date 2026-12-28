// The decisions deepseek.js makes around a DeepSeek web chat, without Electron or the page: what a response text or a
// watched request means, whether the message that went out is the one meant, how failed uploads and refusals are tried
// again, and when an answer is done and which text it returns.

const TRIES = 3;

/** @param {string} text */
function busyText(text) {
  return /服务器繁忙|稍后再试|server is busy|try again later|并发请求过多|too many concurrent requests/i.test(text);
}

/** @param {string} text */
function uploadFailed(text) {
  return /上传失败|重新上传|upload failed|failed to upload|服务器繁忙|server (?:is )?busy/i.test(text);
}

/** @param {string} text */
function uploadBusy(text) {
  return /服务器繁忙|server (?:is )?busy/i.test(text);
}

/** @param {string} body */
function refusedResponse(body) {
  return /"finish_reason":"rate_limit_reached"|"biz_msg":"rate limit reached"/.test(body);
}

/** @param {string} url */
function watchedUrl(url) {
  return /\/api\/v\d+\/(?:chat\/completion|file\/upload_file)\b/.test(url);
}

/** @param {string} url */
function sendUrl(url) {
  return /\/api\/v\d+\/chat\/completion\b/.test(url);
}

/** @param {string} text */
function readingImages(text) {
  return /正在分析图片|Analyzing image/i.test(text);
}

/**
 * The reason, if what went out is not what was meant to.
 * @param {string} text @param {string[]} files @param {boolean} newChat @param {any} sent the completion request's body
 */
function wrongMessage(text, files, newChat, sent) {
  const { parent_message_id: parent, prompt, ref_file_ids: attached } = sent || {};
  // Verify the outgoing request matches the intended new chat, prompt and attached files; a stale page state can
  // otherwise send into a previous conversation or drop the prompt/pictures.
  if (newChat && parent != null) return '这条消息接到了别的对话后面';
  if (typeof prompt === 'string' && prompt.length < text.length / 2) return '提示词没有发全';
  if (Array.isArray(attached) && attached.length < files.length) return `只带上了 ${attached.length} 张图，应该是 ${files.length} 张`;
  return '';
}

/**
 * What to do when attachments failed to upload: wait out a refusal when every one at its last try was only busy,
 * try the message again when one at its last try failed otherwise, or retry the failed attachments' cards.
 * @param {{ name: string, busy: boolean }[]} failed
 * @param {Map<string, number>} tries how many times each attachment was tried, by its name
 * @returns {{ action: 'refused' } | { action: 'again', names: string[] } | { action: 'retry', attempt: number, names: string[] }}
 */
function uploadFailure(failed, tries) {
  const lost = failed.filter(({ name }) => (tries.get(name) || TRIES) >= TRIES);
  if (lost.length && lost.every(({ busy }) => busy)) return { action: 'refused' };
  if (lost.length) return { action: 'again', names: lost.map(({ name }) => name) };
  const attempt = Math.max(...failed.map(({ name }) => tries.get(name) || 0)) + 1;
  return { action: 'retry', attempt, names: failed.map(({ name }) => name) };
}

/**
 * The wait after a refusal: longer for each refusal in a row, capped, and unchanged while one is still waited on.
 * @param {{ resumeAt: number, refusals: number }} state
 * @param {number} now @param {number} pause @param {number} most
 * @returns {{ resumeAt: number, refusals: number }}
 */
function afterRefusal({ resumeAt, refusals }, now, pause, most) {
  // Several windows are refused at about the same time; that is one refusal.
  if (now < resumeAt) return { resumeAt, refusals };
  return { resumeAt: now + Math.min(pause * 2 ** refusals, most), refusals: refusals + 1 };
}

/** A short busy notice with no code block, instead of an answer, is sent again. */
function busyNotice(read) {
  return !read.code && busyText(read.text) && read.text.length < 200;
}

/** The answer's longest code block when it has one, its text otherwise. */
function finalAnswer(read) {
  return read.code ? { answer: read.code, fenced: true } : { answer: read.text, fenced: false };
}

/** Whether the answer is done: once the send button's icon changed back (writing seen) or after a minute, and started. */
function answerDone(writing, started, elapsed) {
  return (writing || elapsed > 60000) && started;
}

/** Whether the answer has not started by the time its start is allowed. */
function startTimedOut(started, elapsed, limit) {
  return !started && elapsed > limit;
}

module.exports = {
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
};
