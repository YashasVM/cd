// Reproducible compressible counterpart to the fresh runner's random input.
// Set CD_FRESH_INPUT to a new file, then use the same path for both builds
// with CD_FRESH_MIB=64, CD_FRESH_ROUTES=relay and CD_FRESH_UPLOAD_MBPS=10.
import { writeFile } from 'node:fs/promises';
import { createHash } from 'node:crypto';

const target = process.env.CD_FRESH_INPUT;
if (!target) throw new Error('Set CD_FRESH_INPUT to a new file path.');
const bytes = Buffer.alloc(64 * 1048576);
let offset = 0;
for (let n = 0; offset < bytes.length; n++) {
  const row = {
    timestamp: new Date(1730000000000 + n * 25).toISOString(),
    level: 'info', method: 'GET', path: '/api/items/' + (n % 531),
    status: 200, bytes: (n * 43) % 9837, requestId: n
  };
  offset += bytes.write(JSON.stringify(row) + '\n', offset);
}
await writeFile(target, bytes, { flag: 'wx' });
console.log(createHash('sha256').update(bytes).digest('hex'));
