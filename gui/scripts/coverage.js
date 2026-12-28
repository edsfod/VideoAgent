// Runs the unit tests that need no Electron window with Node's built-in coverage report (report only, no threshold).
const { spawnSync } = require('node:child_process');
const fs = require('node:fs');
const path = require('node:path');

const GUI = path.resolve(__dirname, '..');
// These drive a real window or a packaged installer, so they are left to `npm test` and the installer job.
const WINDOW_TESTS = new Set(['e2e.test.js', 'update.test.js', 'update-install.test.js', 'installer-path.test.js']);
const tests = fs
  .readdirSync(path.join(GUI, 'test'))
  .filter((name) => name.endsWith('.test.js') && !WINDOW_TESTS.has(name))
  .sort();
const args = [
  '--test',
  '--test-concurrency=1',
  '--experimental-test-coverage',
  '--test-coverage-include=src/**',
  ...tests.map((name) => path.join('test', name)),
];
const result = spawnSync(process.execPath, args, { cwd: GUI, stdio: 'inherit' });
process.exit(result.status ?? 1);
