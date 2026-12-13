const FORMAT = "deflate-raw";
const HEADER_SIZE = 5;
const INVALID_FRAME = "Invalid compressed chunk";

let supported;
export function supportsCompression() {
  if (supported !== undefined) return supported;
  try {
    new CompressionStream(FORMAT);
    new DecompressionStream(FORMAT);
    supported = true;
  } catch {
    supported = false;
  }
  return supported;
}

function streamBytes(bytes, blockSize = bytes.length) {
  let offset = 0;
  return new ReadableStream({
    pull(controller) {
      const end = Math.min(offset + blockSize, bytes.length);
      controller.enqueue(bytes.subarray(offset, end));
      offset = end;
      if (offset === bytes.length) controller.close();
    },
  });
}

export async function encodeChunk(raw) {
  if (raw.length === 0 || raw.length > 0xffffffff) {
    throw new RangeError("Invalid chunk length");
  }

  if (raw.length >= 1024) {
    const distinct = new Set(raw.subarray(0, 4096)).size;
    if (distinct <= 224 && supportsCompression()) {
      const stream = streamBytes(raw).pipeThrough(new CompressionStream(FORMAT));
      const compressed = new Uint8Array(await new Response(stream).arrayBuffer());
      if (HEADER_SIZE + compressed.length < Math.floor((raw.length + 1) * 9 / 10)) {
        const frame = new Uint8Array(HEADER_SIZE + compressed.length);
        frame[0] = 1;
        new DataView(frame.buffer).setUint32(1, raw.length);
        frame.set(compressed, HEADER_SIZE);
        return frame;
      }
    }
  }

  const frame = new Uint8Array(raw.length + 1);
  frame.set(raw, 1);
  return frame;
}

export async function decodeChunk(frame, limit) {
  if (!Number.isSafeInteger(limit) || limit < 1 || frame.length < 2) {
    throw new Error(INVALID_FRAME);
  }
  if (frame[0] === 0 && frame.length - 1 <= limit) {
    return frame.subarray(1);
  }
  if (frame[0] !== 1 || frame.length <= HEADER_SIZE) {
    throw new Error(INVALID_FRAME);
  }

  const size = new DataView(frame.buffer, frame.byteOffset, frame.byteLength).getUint32(1);
  if (size === 0 || size > limit) {
    throw new Error(INVALID_FRAME);
  }

  const output = new Uint8Array(size);
  // Feed small blocks so a single native write cannot inflate the whole frame
  // before the reader gets a chance to enforce the declared size.
  const reader = streamBytes(frame.subarray(HEADER_SIZE), 1024)
    .pipeThrough(new DecompressionStream(FORMAT))
    .getReader();
  let offset = 0;
  try {
    // Read to EOF so the native decoder validates the end of the stream and
    // rejects trailing bytes, even after producing the advertised length.
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      if (value.length > size - offset) {
        await reader.cancel();
        throw new Error(INVALID_FRAME);
      }
      output.set(value, offset);
      offset += value.length;
    }
  } catch (cause) {
    throw new Error(INVALID_FRAME, { cause });
  } finally {
    reader.releaseLock();
  }

  if (offset !== size) {
    throw new Error(INVALID_FRAME);
  }
  return output;
}
