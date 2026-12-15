// zip.ts: reads a zip file on the device, as much as a download pack needs
// (ADR 0037). It reads the list of files at the end of the zip and then only
// the files asked for, so a large map stays on the disk. A pack may come from
// anywhere, so nothing the zip says about itself is trusted: every offset is
// checked against the file, no file unpacks to more than the caller allows,
// and its checksum must match.
//
// Not read: encrypted zips, zips in several parts, and zips over 4 GB. A pack
// is none of these.

// The file is not a zip this can read.
export class NotZip extends Error {
  override name = "NotZip";
}

// It is a zip, but a file in it is cut short, changed or too large.
export class Damaged extends Error {
  override name = "Damaged";
}

export interface Entry {
  name: string;
  // 0 is stored as it is, 8 is deflated. No other is read.
  method: number;
  checksum: number;
  packed: number;
  size: number;
  at: number;
}

const END = 0x06054b50;
const LISTED = 0x02014b50;
const LOCAL = 0x04034b50;
// The end record is 22 bytes and a comment of at most 65,535.
const TAIL = 22 + 0xffff;
const MOST_LISTED = 1_000_000;

async function bytes(file: Blob, from: number, length: number): Promise<DataView<ArrayBuffer>> {
  if (from < 0 || length < 0 || from + length > file.size) throw new Damaged("the zip points outside itself");
  return new DataView(await file.slice(from, from + length).arrayBuffer());
}

// The files in the zip, in the order it lists them. Folders are left out.
export async function entries(file: Blob): Promise<Entry[]> {
  const start = Math.max(0, file.size - TAIL);
  const tail = await bytes(file, start, file.size - start);
  let end = tail.byteLength - 22;
  while (end >= 0 && tail.getUint32(end, true) !== END) end -= 1;
  if (end < 0) throw new NotZip("no end record");
  const count = tail.getUint16(end + 10, true);
  const length = tail.getUint32(end + 12, true);
  const from = tail.getUint32(end + 16, true);
  if (tail.getUint16(end + 4, true) !== 0 || count === 0xffff || from === 0xffffffff || length > MOST_LISTED) {
    throw new NotZip("a kind of zip that is not read");
  }

  const list = await bytes(file, from, length);
  const found: Entry[] = [];
  const names = new TextDecoder();
  let at = 0;
  for (let index = 0; index < count; index += 1) {
    if (at + 46 > length || list.getUint32(at, true) !== LISTED) throw new Damaged("the list of files is cut short");
    const name = list.getUint16(at + 28, true);
    const next = at + 46 + name + list.getUint16(at + 30, true) + list.getUint16(at + 32, true);
    if (next > length) throw new Damaged("the list of files is cut short");
    const entry: Entry = {
      name: names.decode(new Uint8Array(list.buffer, at + 46, name)),
      method: list.getUint16(at + 10, true),
      checksum: list.getUint32(at + 16, true),
      packed: list.getUint32(at + 20, true),
      size: list.getUint32(at + 24, true),
      at: list.getUint32(at + 42, true),
    };
    const encrypted = (list.getUint16(at + 8, true) & 1) === 1;
    if (encrypted) throw new NotZip("an encrypted zip");
    if (!entry.name.endsWith("/")) found.push(entry);
    at = next;
  }
  return found;
}

// Where a file's packed bytes are in the zip.
async function packed(file: Blob, entry: Entry): Promise<Blob> {
  const header = await bytes(file, entry.at, 30);
  if (header.getUint32(0, true) !== LOCAL) throw new Damaged("a file is not where the list says");
  const from = entry.at + 30 + header.getUint16(26, true) + header.getUint16(28, true);
  if (from + entry.packed > file.size) throw new Damaged("a file is cut short");
  return file.slice(from, from + entry.packed);
}

const TABLE = Uint32Array.from({ length: 256 }, (_, index) => {
  let value = index;
  for (let bit = 0; bit < 8; bit += 1) value = value & 1 ? (value >>> 1) ^ 0xedb88320 : value >>> 1;
  return value;
});

function checksum(chunk: Uint8Array, before: number): number {
  let value = ~before;
  for (const byte of chunk) value = (TABLE[(value ^ byte) & 0xff] ?? 0) ^ (value >>> 8);
  return ~value >>> 0;
}

// A file's content, refused when it is larger than `most`. What the zip says
// is its size is the most that is ever unpacked, so a small file cannot fill
// the memory.
export async function content(file: Blob, entry: Entry, most: number): Promise<Blob> {
  if (entry.size > most) throw new Damaged(`${entry.name} is too large`);
  if (entry.method !== 0 && entry.method !== 8) throw new NotZip("packed in a way that is not read");
  const held = await packed(file, entry);
  const chunks: Uint8Array<ArrayBuffer>[] = [];
  let size = 0;
  let sum = 0;
  const take = (chunk: Uint8Array<ArrayBuffer>): void => {
    size += chunk.byteLength;
    if (size > entry.size) throw new Damaged(`${entry.name} is larger than the zip says`);
    sum = checksum(chunk, sum);
    chunks.push(chunk);
  };
  if (entry.method === 0) {
    take(new Uint8Array(await held.arrayBuffer()));
  } else {
    const reader = held.stream().pipeThrough(new DecompressionStream("deflate-raw")).getReader();
    try {
      for (let each = await reader.read(); !each.done; each = await reader.read()) take(each.value);
    } catch (error) {
      await reader.cancel().catch(() => undefined);
      throw error instanceof Damaged ? error : new Damaged(`${entry.name} could not be unpacked`);
    }
  }
  if (size !== entry.size || sum !== entry.checksum) throw new Damaged(`${entry.name} does not match its checksum`);
  return new Blob(chunks);
}

// A large file that the zip holds as it is, such as the map, left on the disk
// and read a piece at a time. Its checksum is not worked out, which would
// mean reading all of it. One that was packed again by other software has to
// be unpacked into memory.
export async function large(file: Blob, entry: Entry, most: number): Promise<Blob> {
  if (entry.method !== 0) return content(file, entry, most);
  if (entry.size !== entry.packed) throw new Damaged(`${entry.name} does not match its size`);
  return packed(file, entry);
}
