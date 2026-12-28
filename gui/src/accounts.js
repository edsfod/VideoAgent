// Site accounts for downloads (ordered and hideable per site; docs/processing-design.md). yt-dlp cannot read the
// cookies of a running Edge or Chrome (locked database, app-bound encryption since Chromium 127), so each site is
// opened once in a window of our own; its cookies live in a persistent partition of its own (encrypted with DPAPI in
// the packaged app, see `electronFuses` in package.json) and are exported to a Netscape
// cookies file only for the length of a download from that site.
//
// What each site needs, from yt-dlp's source (2026.10.26): Bilibili lists subtitles, AI ones included, only to a
// logged-in account; Douyin refuses without fresh cookies, "not necessarily logged in", which visiting the site sets
// (`s_v_web_id`); YouTube needs them for age-restricted and members-only videos and when it asks to "confirm you're not
// a bot". Google may refuse to sign in inside an embedded browser, so a site's cookies can also come from a browser:
// read by yt-dlp (`--cookies-from-browser`), which works for Firefox but not for a running Edge (locked database) or
// Chrome 127 and later (app-bound encryption; tried 2026-10-29), or from a cookies.txt an extension exported.

const { BrowserWindow, session, shell } = require('electron');
const fs = require('node:fs');
const path = require('node:path');
const {
  SITES, BROWSERS, siteOf, plainAgent, isFresh, domainInSite, cookiesForSite, formatCookies, browserError,
} = require('./accounts-logic');

const NAV_URL = 'https://api.bilibili.com/x/web-interface/nav';

// Bilibili keeps its old partition name, so a login from before stays.
const store = (key) => session.fromPartition(`persist:${key}`);

async function cookie(key, name) {
  const site = SITES[key];
  const found = (await store(key).cookies.get({ name })).find((item) => domainInSite(site, item.domain));
  return found && isFresh(found.expirationDate) ? found : null;
}

// { key, name, why, ready, loggedIn, user? }. Bilibili's account name comes from its own endpoint; without network the
// login still counts.
async function status(key) {
  const site = SITES[key];
  const base = { key, name: site.name, why: site.why, home: site.home, urls: site.urls.source }; // the window tells links apart too
  const ready = !!(await cookie(key, site.ready));
  const loggedIn = !!(await cookie(key, site.account));
  if (key !== 'bilibili' || !loggedIn) return { ...base, ready, loggedIn };
  try {
    const response = await store(key).fetch(NAV_URL, { headers: { 'User-Agent': plainAgent(store(key).getUserAgent()) } });
    const body = /** @type {{ code?: number, data?: { uname?: string } }} */ (await response.json());
    if (body.code === -101) return { ...base, ready: false, loggedIn: false }; // the server no longer accepts the cookie
    return { ...base, ready, loggedIn, user: body.data?.uname };
  } catch {
    return { ...base, ready, loggedIn };
  }
}

const list = () => Promise.all(Object.keys(SITES).map(status));

// Opens the site's login page and resolves with `status()` once the login cookie appears or the window is closed. A
// window of its own, not a child of the main one, so it minimizes alone.
function login(key) {
  const site = SITES[key];
  return new Promise((resolve) => {
    const window = new BrowserWindow({
      width: 960,
      height: 720,
      title: `登录${site.name}`,
      autoHideMenuBar: true,
      webPreferences: { partition: `persist:${key}`, contextIsolation: true, sandbox: true },
    });
    window.webContents.setUserAgent(plainAgent(store(key).getUserAgent()));
    window.webContents.setWindowOpenHandler(({ url }) => {
      if (/^https?:\/\//.test(url)) shell.openExternal(url); // agreements and help pages
      return { action: 'deny' };
    });
    let timer;
    const changed = (_, item, __, removed) => {
      // Give the page a moment to set the rest of its cookies after the login one.
      if (item.name === site.account && !removed && site.cookies.test(item.domain.replace(/^\./, ''))) {
        timer ??= setTimeout(() => window.isDestroyed() || window.close(), 1500);
      }
    };
    store(key).cookies.on('changed', changed);
    window.on('closed', async () => {
      clearTimeout(timer);
      store(key).cookies.removeListener('changed', changed);
      resolve(await status(key));
    });
    window.loadURL(site.loginUrl);
  });
}

async function logout(key) {
  await store(key).clearStorageData();
  return status(key);
}

// Reads a Netscape cookies file (as browser extensions and `yt-dlp --cookies-from-browser … --cookies` write it) and
// keeps the site's cookies from it. Returns { count, status }.
async function importCookies(key, file) {
  const site = SITES[key];
  let count = 0;
  for (const details of cookiesForSite(fs.readFileSync(file, 'utf8'), site)) {
    await store(key).cookies.set(details);
    count++;
  }
  return { count, status: await status(key) };
}

// Writes the partition's cookies for the site to `file` in the Netscape format yt-dlp reads; returns null when there
// is nothing to give.
async function writeCookies(key, file) {
  const site = SITES[key];
  if (!(await cookie(key, site.ready))) return null;
  const cookies = (await store(key).cookies.get({})).filter((item) => domainInSite(site, item.domain));
  fs.mkdirSync(path.dirname(file), { recursive: true });
  fs.writeFileSync(file, formatCookies(cookies), { mode: 0o600 });
  return file;
}

const browsers = () => BROWSERS.filter((browser) => fs.existsSync(browser.folder())).map(({ key, name }) => ({ key, name }));

module.exports = {
  browsers,
  browserError, SITES, siteOf, status, list, login, logout, importCookies, writeCookies };
