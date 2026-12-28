// Pure parts of the site accounts (accounts.js) without Electron: which links belong to which site, reading and
// writing Netscape cookies files, the plain Chrome user agent and browser error messages.

const path = require('node:path');

// `ready`: the cookie without which there is nothing to give yt-dlp; `account`: the one a login sets (the login window
// closes by itself once it appears); `cookies`: the domains whose cookies yt-dlp gets; `urls`: links from this site.
const SITES = {
  bilibili: {
    name: '哔哩哔哩',
    why: 'B 站只给登录的账号看字幕（包括 AI 字幕）。登录后下载 B 站视频会把字幕一起存下来，处理时直接用，不用转录。',
    loginUrl: 'https://passport.bilibili.com/login',
    home: 'https://www.bilibili.com/',
    ready: 'SESSDATA',
    account: 'SESSDATA',
    cookies: /(^|\.)bilibili\.com$/,
    urls: /(^|[/.])(bilibili\.com|b23\.tv)([/:?#]|$)/i,
  },
  douyin: {
    name: '抖音',
    why: '不先打开一次抖音网页，yt-dlp 下载抖音视频会被拒绝；打开就行，不一定要登录，网页加载完关掉窗口即可。',
    loginUrl: 'https://www.douyin.com/',
    home: 'https://www.douyin.com/',
    ready: 's_v_web_id',
    account: 'sessionid',
    cookies: /(^|\.)douyin\.com$/,
    urls: /(^|[/.])(douyin\.com|iesdouyin\.com)([/:?#]|$)/i,
  },
  youtube: {
    name: 'YouTube',
    why: '一般的视频和字幕不用登录；年龄限制、会员视频，以及 YouTube 要求“登录以确认你不是机器人”时才需要。Google 可能不让在这里登录，那就从浏览器导出 cookies.txt 再导入。',
    loginUrl: 'https://accounts.google.com/ServiceLogin?service=youtube&continue=https%3A%2F%2Fwww.youtube.com%2F',
    home: 'https://www.youtube.com/',
    ready: 'SAPISID',
    account: 'SAPISID',
    cookies: /(^|\.)youtube\.com$/,
    urls: /(^|[/.])(youtube\.com|youtu\.be)([/:?#]|$)/i,
  },
};

// Browsers yt-dlp can be asked for (its names), when they are installed.
const BROWSERS = [
  { key: 'firefox', name: 'Firefox', folder: () => path.join(process.env.APPDATA || '', 'Mozilla', 'Firefox', 'Profiles') },
  { key: 'edge', name: 'Edge', folder: () => path.join(process.env.LOCALAPPDATA || '', 'Microsoft', 'Edge', 'User Data') },
  { key: 'chrome', name: 'Chrome', folder: () => path.join(process.env.LOCALAPPDATA || '', 'Google', 'Chrome', 'User Data') },
  { key: 'brave', name: 'Brave', folder: () => path.join(process.env.LOCALAPPDATA || '', 'BraveSoftware', 'Brave-Browser', 'User Data') },
];

function siteOf(url) {
  return Object.keys(SITES).find((key) => SITES[key].urls.test(url || '')) || null;
}

// Sites refuse or degrade for an "Electron/…" user agent; send the plain Chrome one.
function plainAgent(userAgent) {
  return userAgent.replace(/ (Electron|video-agent-gui)\/\S+/g, '');
}

// A cookie without an expiration time stays valid; one past its time is not usable.
function isFresh(expirationDate, now = Date.now()) {
  return !expirationDate || expirationDate * 1000 > now;
}

// Whether `domain` (with or without a leading dot) belongs to the site's cookie domains.
function domainInSite(site, domain) {
  return site.cookies.test((domain || '').replace(/^\./, ''));
}

// Reads a Netscape cookies file (as browser extensions and `yt-dlp --cookies-from-browser … --cookies` write it) into
// one entry per cookie line: the fields split by tab, `#HttpOnly_` kept as a flag, and the leading dot taken off `host`.
function parseCookiesText(text) {
  const entries = [];
  for (const line of text.split(/\r?\n/)) {
    const httpOnly = line.startsWith('#HttpOnly_');
    if (!line.trim() || (line.startsWith('#') && !httpOnly)) continue;
    const fields = (httpOnly ? line.slice('#HttpOnly_'.length) : line).split('\t');
    if (fields.length < 7) continue;
    const [domain, subdomains, cookiePath, secure, expires, name, ...value] = fields;
    entries.push({
      domain,
      host: domain.replace(/^\./, ''),
      httpOnly,
      subdomains: subdomains === 'TRUE',
      path: cookiePath,
      secure: secure === 'TRUE',
      expires: Number(expires),
      name,
      value: value.join('\t'),
    });
  }
  return entries;
}

// The `session.cookies.set` details of one parsed entry: an empty path becomes `/`, subdomains TRUE keeps the domain
// with a leading dot, and a non-positive expiration time is left out.
function cookieDetails(entry) {
  const { host, path: cookiePath, secure, httpOnly, subdomains, expires, name, value } = entry;
  return {
    url: `${secure ? 'https' : 'http'}://${host}${cookiePath || '/'}`,
    name,
    value,
    path: cookiePath || '/',
    secure,
    httpOnly,
    ...(subdomains ? { domain: `.${host}` } : {}),
    ...(expires > 0 ? { expirationDate: expires } : {}),
  };
}

// The cookies for `site` from a Netscape cookies file, as `session.cookies.set` details.
function cookiesForSite(text, site) {
  return parseCookiesText(text)
    .filter((entry) => domainInSite(site, entry.domain))
    .map(cookieDetails);
}

// The text of a Netscape cookies file for `cookies`: one tab-joined line per cookie, header first and newline last.
function formatCookies(cookies) {
  const lines = cookies.map((item) => {
    const domain = item.hostOnly || item.domain?.startsWith('.') ? item.domain : `.${item.domain}`;
    return [
      (item.httpOnly ? '#HttpOnly_' : '') + domain,
      item.hostOnly ? 'FALSE' : 'TRUE',
      item.path || '/',
      item.secure ? 'TRUE' : 'FALSE',
      Math.floor(item.expirationDate || 0),
      item.name,
      item.value,
    ].join('\t');
  });
  return `# Netscape HTTP Cookie File\n${lines.join('\n')}\n`;
}

// What to tell the user when yt-dlp could not read a browser's cookies, from its error.
function browserError(browser, text) {
  const name = BROWSERS.find((item) => item.key === browser)?.name || browser;
  if (/Could not copy .*cookie database/i.test(text)) return `${name} 正开着，Cookie 文件被它锁住了。完全关掉 ${name}（包括托盘里的）再试。`;
  if (/decrypt|app.bound/i.test(text)) {
    return `新版 ${name} 把 Cookie 加密成只有它自己能读，读不出来。可以改用 Firefox 导入、点「登录」在本程序里登录，或者照下面的步骤用扩展导出 cookies.txt。`;
  }
  return `没有读到 ${name} 的 Cookie：${(text.trim().split('\n').pop() || '').slice(0, 200)}`;
}

module.exports = {
  SITES, BROWSERS, siteOf, plainAgent, isFresh, domainInSite, cookiesForSite, formatCookies, browserError };
