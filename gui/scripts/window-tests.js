#!/usr/bin/env node
// Runs the window tests: the e2e shards in parallel, each with its own app, temp folders and servers, plus
// update.test.js. The packaged build (VA_E2E_EXE) runs the files as they were: most e2e tests are skipped there and
// only the packaged checks run.

'use strict';

const { spawn } = require('node:child_process');
const path = require('node:path');

const GUI = path.resolve(__dirname, '..');
const SHARDS = ['media', 'summary', 'unit', 'library', 'settings'];

if (!process.env.VA_E2E_EXE) {
  // In a fresh checkout the electron package fetches its binary on first require; do it once here, before the shards
  // start, so they do not all try to install it into node_modules at the same time.
  require('electron');
}

function run(args, env, exit) {
  const child = spawn(process.execPath, args, { cwd: GUI, env, stdio: exit ? 'inherit' : ['ignore', 'pipe', 'pipe'], windowsHide: true });
  return child;
}

if (process.env.VA_E2E_EXE) {
  const child = run(['--test', '--test-concurrency=1', 'test/e2e.test.js', 'test/update.test.js'], process.env, true);
  child.on('close', (code) => process.exit(code ?? 1));
} else {
  const jobs = [
    ...SHARDS.map((shard) => ({
      name: `e2e-${shard}`,
      args: ['--test', '--test-concurrency=1', 'test/e2e.test.js'],
      env: { ...process.env, VA_E2E_SHARD: shard },
    })),
    { name: 'update', args: ['--test', '--test-concurrency=1', 'test/update.test.js'], env: process.env },
  ];
  let pending = jobs.length;
  let failed = false;
  for (const job of jobs) {
    const child = run(job.args, job.env, false);
    let output = '';
    child.stdout.setEncoding('utf8');
    child.stderr.setEncoding('utf8');
    child.stdout.on('data', (chunk) => (output += chunk));
    child.stderr.on('data', (chunk) => (output += chunk));
    child.on('error', (error) => (output += `${error.message}\n`));
    child.on('close', (code) => {
      process.stdout.write(`\n--- ${job.name} (exit ${code}) ---\n${output}`);
      if (code !== 0) failed = true;
      if (--pending === 0) process.exit(failed ? 1 : 0);
    });
  }
}
