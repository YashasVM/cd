import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { readFile } from 'node:fs/promises';
import { test } from 'node:test';
import { transform } from 'esbuild';

const source = await readFile(new URL('./resume-room.ts', import.meta.url), 'utf8');
const { code } = await transform(source, { loader: 'ts', format: 'esm' });
const { ResumeRoomProtocol } = await import(`data:text/javascript;base64,${Buffer.from(code).toString('base64')}`);

test('a valid sender join is rejected after its socket deadline, before the alarm runs', async () => {
  const token = Buffer.alloc(32, 1);
  const pending = { kind: 'resume-pending', expiresAt: Date.now() - 1, rootId: 'root', prefix: 'prefix' };
  const closes = [];
  const messages = [];
  let stored;
  const socket = {
    readyState: WebSocket.OPEN,
    deserializeAttachment: () => pending,
    serializeAttachment() {},
    send: message => messages.push(message),
    close: (code, reason) => closes.push([code, reason]),
  };
  const ctx = {
    getWebSockets: () => [socket],
    blockConcurrencyWhile: callback => callback(),
    storage: {
      async get() { return stored; },
      async put(_key, value) { stored = value; },
      async setAlarm() {},
    },
  };
  const protocol = new ResumeRoomProtocol(ctx, {}, async () => {});
  await protocol.message(socket, JSON.stringify({
    type: 'join',
    protocol: 'cd-transfer-v2',
    role: 'sender',
    senderToken: token.toString('base64url'),
    senderTokenHash: createHash('sha256').update(token).digest('base64url'),
    receiverTokenHash: Buffer.alloc(32, 2).toString('base64url'),
    sessionNonce: Buffer.alloc(32, 3).toString('base64url'),
    nonceProof: Buffer.alloc(32, 4).toString('base64url'),
  }));

  assert.deepEqual(closes, [[4408, 'join expired']]);
  assert.deepEqual(messages, []);
  assert.equal(stored, undefined);
});
