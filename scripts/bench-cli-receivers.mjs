// Compare CLI builds with the same file. Use CD_VERIFY_ASSET_DIR for a previous web build.
import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { createHash } from 'node:crypto';
import { createReadStream } from 'node:fs';
import { mkdtemp, mkdir, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { basename, join, resolve } from 'node:path';
import { chromium } from 'playwright-core';
import { captureOutput, childExit, cliEnv, findChromium, firstLine, startWorker, stopChild } from './harness.mjs';

async function digest(path) {
  const hash = createHash('sha256');
  for await (const bytes of createReadStream(path)) hash.update(bytes);
  return hash.digest('hex');
}

const [cli, input, target, runs = '3'] = process.argv.slice(2);
assert.ok(cli && input && ['cli', 'browser'].includes(target) && Number.isSafeInteger(+runs) && +runs > 0);
const expected = await digest(input);
const work = await mkdtemp(join(tmpdir(), 'cd-receivers-'));
let worker, browser;
try {
  worker = await startWorker(work);
  if (target === 'browser') browser = await chromium.launch({ executablePath: await findChromium(), headless: true });
  for (let i = 0; i < +runs; i++) {
    const out = join(work, String(i));
    await mkdir(out);
    const env = cliEnv(worker, { CD_STATE_DIR: join(out, 'state'), CD_TRANSPORT_REPORT: '1' });
    const launch = args => spawn(cli, args, { env, windowsHide: true, stdio: ['ignore', 'pipe', 'pipe'] });
    const page = await browser?.newPage({ acceptDownloads: true });
    if (page) {
      await page.goto(worker.publicBase);
      await page.locator('#receive-mode-btn').click();
    }
    const sender = launch(['send', '--wait', resolve(input)]);
    const output = captureOutput(sender);
    let receiver;
    try {
      const code = await firstLine(sender.stdout, 30000);
      assert.match(code, /^\d{4,5}$/);
      const path = join(out, basename(input));
      const start = performance.now();
      if (page) {
        const [download] = await Promise.all([page.waitForEvent('download', { timeout: 90000 }), page.locator('#code-input').fill(code)]);
        await download.saveAs(path);
      } else {
        receiver = launch(['receive', code, '--out', out]);
        captureOutput(receiver);
        assert.equal(await childExit(receiver), 0);
      }
      const ms = Math.round(performance.now() - start);
      assert.equal(await childExit(sender), 0);
      await output.finished;
      assert.equal(await digest(path), expected);
      const line = output.stderr.split(/\r?\n/).find(line => line.startsWith('{"transport"'));
      console.log(JSON.stringify({ target, ms, sha256: expected, ...JSON.parse(line) }));
    } finally {
      await stopChild(receiver);
      await stopChild(sender);
      await page?.close();
    }
  }
} finally {
  await browser?.close();
  await worker?.stop();
  await rm(work, { recursive: true, force: true, maxRetries: 6 });
}
