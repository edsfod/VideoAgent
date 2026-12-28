// The window's boundaries, checked on the real files: the page has no Node access, only preload.js bridges it.

const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const SRC = path.resolve(__dirname, '..', 'src');

function walk(dir, out = []) {
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) walk(full, out);
    else if (entry.name.endsWith('.js')) out.push(full);
  }
  return out;
}

// Relative path inside gui/src, with forward slashes.
function relOf(file) {
  return path.relative(SRC, file).split(path.sep).join('/');
}

/** Rule check on one source text; returns a list of messages (empty when clean). */
function violations(rel, text) {
  const found = [];
  const code = text.replace(/\/\*[\s\S]*?\*\//g, '').replace(/(^|[^:])\/\/.*$/gm, '$1');
  if (rel.startsWith('renderer/')) {
    for (const match of code.matchAll(/\brequire\s*\(\s*['"]([^'"]+)['"]\s*\)/g)) {
      found.push(`${rel}: renderer must not call require(${JSON.stringify(match[1])})`);
    }
    const imports = [
      ...code.matchAll(/^\s*(?:import|export)\s+(?:type\s+)?(?:[^'";]*?\sfrom\s+)?['"]([^'"]+)['"]/gm),
      ...code.matchAll(/\bimport\s*\(\s*['"]([^'"]+)['"]\s*\)/g),
    ];
    for (const match of imports) {
      const spec = match[1];
      if (!spec.startsWith('./') || spec.startsWith('../')) {
        found.push(`${rel}: renderer may only import ./ files, not ${JSON.stringify(spec)}`);
      }
    }
  }
  if (rel !== 'preload.js' && code.includes('contextBridge.exposeInMainWorld')) {
    found.push(`${rel}: only preload.js may call contextBridge.exposeInMainWorld`);
  }
  return found;
}

test('boundary helper catches Node access and bridge use outside preload', () => {
  assert.deepEqual(violations('renderer/app.js', "import { $ } from './state.js';\n"), []);
  assert.equal(violations('renderer/app.js', "const fs = require('node:fs');\n").length, 1);
  assert.equal(violations('renderer/app.js', "import fs from 'node:fs';\n").length, 1);
  assert.equal(violations('renderer/app.js', "import { x } from '../main.js';\n").length, 1);
  assert.equal(violations('renderer/app.js', "// import fs from 'fs'\nconst x = 1;\n").length, 0);
  assert.equal(violations('renderer/app.js', "contextBridge.exposeInMainWorld('x', {});\n").length, 1);
  assert.deepEqual(violations('preload.js', "const { contextBridge } = require('electron');\ncontextBridge.exposeInMainWorld('va', {});\n"), []);
});

test('renderer stays off Node and the main process, and preload is the only bridge', () => {
  const files = walk(SRC);
  const problems = files.flatMap((file) => {
    const rel = relOf(file);
    return violations(rel, fs.readFileSync(file, 'utf8'));
  });
  assert.deepEqual(problems, []);

  const preload = fs.readFileSync(path.join(SRC, 'preload.js'), 'utf8');
  assert.match(preload, /require\('electron'\)/);
  assert.match(preload, /contextBridge\.exposeInMainWorld\('va', va\)/);
  assert.ok(files.some((file) => relOf(file) === 'renderer/app.js'));
});
