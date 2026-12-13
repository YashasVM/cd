import assert from "node:assert/strict";
import { test } from "node:test";
import { deflateRawSync, deflateSync, inflateRawSync } from "node:zlib";
import { decodeChunk, encodeChunk, supportsCompression } from "./chunk-compression.js";

const raw = new TextEncoder().encode("CD transfer chunk\n".repeat(1024));

function compressedFrame(body, size = raw.length) {
  const frame = new Uint8Array(5 + body.length);
  frame[0] = 1;
  new DataView(frame.buffer).setUint32(1, size);
  frame.set(body, 5);
  return frame;
}

test("encodes deflate-v1 chunks that zlib can inflate", async () => {
  assert.equal(supportsCompression(), true);
  const frame = await encodeChunk(raw);
  assert.equal(frame[0], 1);
  assert.equal(new DataView(frame.buffer).getUint32(1), raw.length);
  assert.deepEqual(inflateRawSync(frame.subarray(5)), Buffer.from(raw));
});

test("decodes zlib raw deflate from a frame with a nonzero byte offset", async () => {
  const frame = compressedFrame(deflateRawSync(raw));
  const padded = new Uint8Array(frame.length + 2);
  padded.set(frame, 1);
  assert.deepEqual(await decodeChunk(padded.subarray(1, -1), raw.length), raw);
});

test("uses raw framing for small, high-entropy, and poorly compressible chunks", async () => {
  // Deterministic samples. The restricted alphabet passes the distinct-byte
  // check while yielding too little savings to warrant compression.
  let state = 12345;
  const sample = Uint8Array.from({ length: 8192 }, () => {
    state ^= state << 13;
    state ^= state >>> 17;
    state ^= state << 5;
    return state & 255;
  });
  for (const input of [raw.subarray(0, 32), sample, sample.map(byte => byte % 224)]) {
    const frame = await encodeChunk(input);
    assert.equal(frame[0], 0);
    assert.equal(frame.length, input.length + 1);
    assert.deepEqual(await decodeChunk(frame, input.length), input);
    await assert.rejects(decodeChunk(frame, input.length - 1), /Invalid compressed chunk/);
  }
  await assert.rejects(encodeChunk(new Uint8Array()), /Invalid chunk length/);
});

test("rejects invalid frames, sizes, streams, and trailing data", async () => {
  const body = deflateRawSync(raw);
  const invalidFrames = [
    Uint8Array.of(),
    Uint8Array.of(0),
    Uint8Array.of(2, 1),
    Uint8Array.of(1, 0, 0, 0, 1),
    compressedFrame(body, 0),
    compressedFrame(body, raw.length + 1),
    compressedFrame(body, raw.length - 1),
    compressedFrame(deflateRawSync(raw.subarray(1))),
    compressedFrame(body.subarray(0, -1)),
    compressedFrame(deflateSync(raw)),
    compressedFrame(Buffer.concat([body, Buffer.of(0)])),
    compressedFrame(Buffer.concat([body, body])),
  ];
  for (const frame of invalidFrames) {
    await assert.rejects(decodeChunk(frame, raw.length), /Invalid compressed chunk/);
  }
  await assert.rejects(decodeChunk(compressedFrame(body), Infinity), /Invalid compressed chunk/);
});
