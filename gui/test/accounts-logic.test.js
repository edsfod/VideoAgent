// The pure parts of site accounts (accounts-logic.js): site links, cookies.txt lines, user agent and browser errors.

const test = require('node:test');
const assert = require('node:assert/strict');
const { SITES, siteOf, plainAgent, isFresh, domainInSite, cookiesForSite, formatCookies, browserError } = require('../src/accounts-logic');

test('siteOf: each site\'s links and null for other links', () => {
  assert.equal(siteOf('https://www.bilibili.com/video/BV1xx411c7mD'), 'bilibili');
  assert.equal(siteOf('https://b23.tv/abc123'), 'bilibili');
  assert.equal(siteOf('https://space.bilibili.com/1'), 'bilibili');
  assert.equal(siteOf('https://www.douyin.com/video/1'), 'douyin');
  assert.equal(siteOf('https://www.iesdouyin.com/share/video/1'), 'douyin');
  assert.equal(siteOf('https://www.youtube.com/watch?v=1'), 'youtube');
  assert.equal(siteOf('https://youtu.be/abc'), 'youtube');
  assert.equal(siteOf('https://WWW.YOUTUBE.COM/watch?v=1'), 'youtube');
  assert.equal(siteOf('https://evilbilibili.com/video/1'), null);
  assert.equal(siteOf('https://example.com/'), null);
  assert.equal(siteOf(''), null);
  assert.equal(siteOf(undefined), null);
});

test('cookiesForSite: reads Netscape lines for the site as cookie details, skipping comments, blanks and short lines', () => {
  const text =
    '# Netscape HTTP Cookie File\r\n' +
    '\r\n' +
    '   \n' +
    '#HttpOnly_.youtube.com\tTRUE\t/\tTRUE\t1893456000\tSAPISID\tvalue\twith\ttabs\r\n' +
    '.youtube.com\tFALSE\t\tTRUE\t0\tPREF\tf1=1\n' +
    '.youtube.com\tTRUE\t/\tFALSE\t-1\tSID\tsid\r\n' +
    '.other.com\tTRUE\t/\tTRUE\t1893456000\tX\ty\r\n' +
    'short\tline\r\n' +
    '# a comment\twith\ttabs\n' +
    'www.youtube.com\tTRUE\t/watch\tFALSE\t-5\tOLD\to\n';
  assert.deepEqual(cookiesForSite(text, SITES.youtube), [
    {
      url: 'https://youtube.com/',
      name: 'SAPISID',
      value: 'value\twith\ttabs',
      path: '/',
      secure: true,
      httpOnly: true,
      domain: '.youtube.com',
      expirationDate: 1893456000,
    },
    {
      url: 'https://youtube.com/',
      name: 'PREF',
      value: 'f1=1',
      path: '/',
      secure: true,
      httpOnly: false,
    },
    {
      url: 'http://youtube.com/',
      name: 'SID',
      value: 'sid',
      path: '/',
      secure: false,
      httpOnly: false,
      domain: '.youtube.com',
    },
    {
      url: 'http://www.youtube.com/watch',
      name: 'OLD',
      value: 'o',
      path: '/watch',
      secure: false,
      httpOnly: false,
      domain: '.www.youtube.com',
    },
  ]);
  assert.deepEqual(cookiesForSite('', SITES.youtube), []);
});

test('formatCookies: header, tab-joined fields, leading dot, hostOnly, #HttpOnly_, defaults and trailing newline', () => {
  const cookies = [
    { domain: '.youtube.com', hostOnly: false, path: '/', secure: true, httpOnly: true, expirationDate: 1893456000.9, name: 'SAPISID', value: 'v' },
    { domain: 'www.youtube.com', hostOnly: true, secure: false, httpOnly: false, expirationDate: 0, name: 'PREF', value: 'p=1' },
    { domain: '.youtube.com', hostOnly: false, secure: false, httpOnly: false, name: 'SID', value: 's' },
  ];
  assert.equal(
    formatCookies(cookies),
    '# Netscape HTTP Cookie File\n' +
      '#HttpOnly_.youtube.com\tTRUE\t/\tTRUE\t1893456000\tSAPISID\tv\n' +
      'www.youtube.com\tFALSE\t/\tFALSE\t0\tPREF\tp=1\n' +
      '.youtube.com\tTRUE\t/\tFALSE\t0\tSID\ts\n',
  );
  assert.equal(formatCookies([]), '# Netscape HTTP Cookie File\n\n');
});

test('plainAgent: removes the video-agent-gui and Electron tokens from the user agent', () => {
  const ua =
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) video-agent-gui/1.0.0 ' +
    'Chrome/130.0.0.0 Electron/33.0.0 Safari/537.36';
  assert.equal(
    plainAgent(ua),
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36',
  );
  assert.equal(plainAgent('Mozilla/5.0 Chrome/130.0.0.0 Safari/537.36'), 'Mozilla/5.0 Chrome/130.0.0.0 Safari/537.36');
});

test('isFresh: no expiration time or still in the future', () => {
  const now = 1893456000000;
  assert.equal(isFresh(undefined, now), true);
  assert.equal(isFresh(0, now), true);
  assert.equal(isFresh(1893456001, now), true);
  assert.equal(isFresh(1893456000.001, now), true);
  assert.equal(isFresh(1893456000, now), false);
  assert.equal(isFresh(1893455999, now), false);
});

test('domainInSite: a site\'s cookie domains with or without a leading dot', () => {
  assert.equal(domainInSite(SITES.bilibili, 'bilibili.com'), true);
  assert.equal(domainInSite(SITES.bilibili, '.bilibili.com'), true);
  assert.equal(domainInSite(SITES.bilibili, 'www.bilibili.com'), true);
  assert.equal(domainInSite(SITES.bilibili, 'evilbilibili.com'), false);
  assert.equal(domainInSite(SITES.bilibili, 'youtube.com'), false);
  assert.equal(domainInSite(SITES.youtube, '.youtube.com'), true);
  assert.equal(domainInSite(SITES.douyin, 'douyin.com'), true);
  assert.equal(domainInSite(SITES.douyin, undefined), false);
});

test('browserError: locked database, encrypted cookies, and the last line of any other error', () => {
  assert.equal(
    browserError('chrome', 'ERROR: Could not copy C:\\Users\\me\\AppData\\Local\\Google\\Chrome\\User Data\\Default\\Network\\Cookies: cookie database is locked'),
    'Chrome 正开着，Cookie 文件被它锁住了。完全关掉 Chrome（包括托盘里的）再试。',
  );
  assert.equal(
    browserError('edge', 'ERROR: failed to decrypt cookies'),
    '新版 Edge 把 Cookie 加密成只有它自己能读，读不出来。可以改用 Firefox 导入、点「登录」在本程序里登录，或者照下面的步骤用扩展导出 cookies.txt。',
  );
  assert.equal(
    browserError('firefox', 'ERROR: app.bound encryption'),
    '新版 Firefox 把 Cookie 加密成只有它自己能读，读不出来。可以改用 Firefox 导入、点「登录」在本程序里登录，或者照下面的步骤用扩展导出 cookies.txt。',
  );
  assert.equal(browserError('firefox', 'ERROR: first line\nlast line\n'), '没有读到 Firefox 的 Cookie：last line');
  const long = 'x'.repeat(250);
  assert.equal(browserError('brave', `ERROR: first line\n${long}`), `没有读到 Brave 的 Cookie：${'x'.repeat(200)}`);
  assert.equal(browserError('safari', 'nope'), '没有读到 safari 的 Cookie：nope');
});
