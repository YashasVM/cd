// Time opening a staged, disk-backed archive. Exclude creation and file downloads.
import assert from 'node:assert/strict';
import { openAsBlob } from 'node:fs';
import { mkdtemp, rm, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { createZipBundle } from '../src/zip-bundle.js';
import { readBundle, downloadNames } from '../src/zip-unbundle.js';

const dir = await mkdtemp(join(tmpdir(), 'cd-zip-open-'));
try {
  const archive = join(dir, 'files.zip');
  const files = Array.from({ length: 5000 }, (_, i) => new File(['x'.repeat(256)], `note-${i}.txt`));
  const parts = [];
  for await (const part of createZipBundle(files).stream()) parts.push(part);
  await writeFile(archive, Buffer.concat(parts));
  const blob = await openAsBlob(archive);
  const times = [];
  for (let run = 0; run < 6; run++) {
    const start = performance.now();
    const entries = await readBundle(blob);
    const names = downloadNames(entries.map(entry => entry.path));
    const elapsed = performance.now() - start;
    assert.deepEqual(names, files.map(file => file.name));
    assert.equal(await entries.at(-1).blob.text(), 'x'.repeat(256));
    if (run) times.push(Math.round(elapsed * 10) / 10);
  }
  console.log({ files: files.length, times, medianMs: times.toSorted((a, b) => a - b)[2] });
} finally {
  await rm(dir, { recursive: true });
}
