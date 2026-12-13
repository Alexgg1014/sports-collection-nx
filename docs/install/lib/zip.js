// A .zip written piece by piece, so it never has to fit in memory. Files are stored as they are.
const TABLE = new Uint32Array(256 * 8);
for (let i = 0; i < 256; i++) { let c = i; for (let k = 0; k < 8; k++) c = c & 1 ? (c >>> 1) ^ 0xedb88320 : c >>> 1; TABLE[i] = c >>> 0; }
for (let t = 1; t < 8; t++) for (let i = 0; i < 256; i++) { const p = TABLE[(t - 1) * 256 + i]; TABLE[t * 256 + i] = ((p >>> 8) ^ TABLE[p & 255]) >>> 0; }

export function crc32(b, crc = 0) {
  let c = ~crc >>> 0, i = 0;
  for (const end = b.length - 7; i < end; i += 8) {
    c ^= b[i] | (b[i + 1] << 8) | (b[i + 2] << 16) | (b[i + 3] << 24);
    c = TABLE[1792 + (c & 255)] ^ TABLE[1536 + ((c >>> 8) & 255)] ^ TABLE[1280 + ((c >>> 16) & 255)] ^ TABLE[1024 + (c >>> 24)]
      ^ TABLE[768 + b[i + 4]] ^ TABLE[512 + b[i + 5]] ^ TABLE[256 + b[i + 6]] ^ TABLE[b[i + 7]];
  }
  for (; i < b.length; i++) c = (c >>> 8) ^ TABLE[(c ^ b[i]) & 255];
  return ~c >>> 0;
}

export class Zip {
  constructor(write) { this.write = write; this.at = 0; this.entries = []; }

  async put(b) { await this.write(b); this.at += b.length; }

  // `parts` gives the file's bytes in order: one Uint8Array, or an async generator of them.
  async add(path, size, parts) {
    const name = new TextEncoder().encode(path), head = new Uint8Array(30 + name.length), v = new DataView(head.buffer);
    const entry = { name, at: this.at, size, crc: 0 };
    if (size >= 0xffffffff || this.at >= 0xffffffff) throw new Error("The package would be over 4 GB.");
    v.setUint32(0, 0x04034b50, true); v.setUint16(4, 20, true); v.setUint16(6, 0x0808, true); // sizes and checksum follow the data
    v.setUint16(12, 0x5c21, true); v.setUint16(26, name.length, true);
    head.set(name, 30);
    await this.put(head);
    let got = 0;
    for await (const part of parts instanceof Uint8Array ? [parts] : parts) { entry.crc = crc32(part, entry.crc); got += part.length; await this.put(part); }
    if (got !== size) throw new Error(`${path}: ${got} of ${size} bytes`);
    const tail = new Uint8Array(16), t = new DataView(tail.buffer);
    [0x08074b50, entry.crc, size, size].forEach((n, i) => t.setUint32(i * 4, n, true));
    await this.put(tail);
    this.entries.push(entry);
  }

  async end() {
    const start = this.at;
    for (const e of this.entries) {
      const b = new Uint8Array(46 + e.name.length), v = new DataView(b.buffer);
      v.setUint32(0, 0x02014b50, true); v.setUint16(4, 20, true); v.setUint16(6, 20, true); v.setUint16(8, 0x0808, true);
      v.setUint16(14, 0x5c21, true); v.setUint32(16, e.crc, true); v.setUint32(20, e.size, true); v.setUint32(24, e.size, true);
      v.setUint16(28, e.name.length, true); v.setUint32(42, e.at, true);
      b.set(e.name, 46);
      await this.put(b);
    }
    const b = new Uint8Array(22), v = new DataView(b.buffer);
    v.setUint32(0, 0x06054b50, true); v.setUint16(8, this.entries.length, true); v.setUint16(10, this.entries.length, true);
    v.setUint32(12, this.at - start, true); v.setUint32(16, start, true);
    await this.put(b);
  }
}
