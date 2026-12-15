// zip.ts: writes small zips for the tests of the pack reader, whole ones and
// ones with a fault a real file could have.
import { crc32, deflateRawSync } from "node:zlib";

export interface Packed {
  name: string;
  content: string | Uint8Array;
  stored?: boolean;
  // What the zip says of the file, where it is to say something untrue.
  size?: number;
  checksum?: number;
  flags?: number;
  method?: number;
}

export function zip(files: Packed[]): Uint8Array<ArrayBuffer> {
  const parts: Buffer[] = [];
  const list: Buffer[] = [];
  let at = 0;
  for (const file of files) {
    const name = Buffer.from(file.name);
    const content = Buffer.from(file.content as string);
    const packed = file.stored ? content : deflateRawSync(content);
    const method = file.method ?? (file.stored ? 0 : 8);
    const local = Buffer.alloc(30);
    local.writeUInt32LE(0x04034b50, 0);
    local.writeUInt16LE(method, 8);
    local.writeUInt16LE(name.length, 26);
    const listed = Buffer.alloc(46);
    listed.writeUInt32LE(0x02014b50, 0);
    listed.writeUInt16LE(file.flags ?? 0, 8);
    listed.writeUInt16LE(method, 10);
    listed.writeUInt32LE(file.checksum ?? crc32(content), 16);
    listed.writeUInt32LE(packed.length, 20);
    listed.writeUInt32LE(file.size ?? content.length, 24);
    listed.writeUInt16LE(name.length, 28);
    listed.writeUInt32LE(at, 42);
    parts.push(local, name, packed);
    list.push(listed, name);
    at += local.length + name.length + packed.length;
  }
  const listed = Buffer.concat(list);
  const end = Buffer.alloc(22);
  end.writeUInt32LE(0x06054b50, 0);
  end.writeUInt16LE(files.length, 8);
  end.writeUInt16LE(files.length, 10);
  end.writeUInt32LE(listed.length, 12);
  end.writeUInt32LE(at, 16);
  return new Uint8Array(Buffer.concat([...parts, listed, end]));
}
