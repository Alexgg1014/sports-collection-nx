// ELF to NRO, with icon, title block and files. Follows switch-tools' elf2nro.c and romfs.c (ISC licence).
const align = (v, a) => Math.ceil(v / a) * a;
const bytes = (s) => new TextEncoder().encode(s);
const NONE = 0xffffffff;

function order(a, b) { // by bytes
  const x = bytes(a), y = bytes(b);
  for (let i = 0; i < Math.min(x.length, y.length); i++) if (x[i] !== y[i]) return x[i] - y[i];
  return x.length - y.length;
}
function buckets(n) {
  if (n < 3) return 3;
  if (n < 19) return n | 1;
  while ([2, 3, 5, 7, 11, 13, 17].some((p) => n % p === 0)) n++;
  return n;
}
function hash(parent, name) {
  let h = (parent ^ 123456789) >>> 0;
  for (const b of name) h = (((h >>> 5) | (h << 27)) ^ b) >>> 0;
  return h;
}

// entries: Map of "deko/x.bin" to bytes
export function romfs(entries) {
  const files = [...entries.keys()].sort(order).map((path) => ({ path, data: entries.get(path) }));
  const dirs = new Set([""]);
  for (const f of files) for (let d = f.path; d.includes("/");) { d = d.slice(0, d.lastIndexOf("/")); dirs.add(d); }
  const dirList = [...dirs].sort(order).map((path) => ({ path }));
  const parentOf = (p) => (p.includes("/") ? p.slice(0, p.lastIndexOf("/")) : "");
  const nameOf = (p) => bytes(p.slice(p.lastIndexOf("/") + 1));
  let at = 0, entry = 0;
  for (const f of files) { at = align(at, 16); f.at = at; at += f.data.length; f.entry = entry; f.name = nameOf(f.path); entry += 0x20 + align(f.name.length, 4); }
  const fileTable = new Uint8Array(entry), dataEnd = at;
  entry = 0;
  for (const d of dirList) { d.entry = entry; d.name = d.path ? nameOf(d.path) : new Uint8Array(0); entry += 0x18 + align(d.name.length, 4); }
  const dirTable = new Uint8Array(entry), byPath = new Map(dirList.map((d) => [d.path, d]));
  const chain = (list) => { // each folder's first child, and each entry's next brother
    const first = new Map();
    for (const e of [...list].reverse()) { if (e.path === "") continue; const p = parentOf(e.path); e.sibling = first.get(p) ?? null; first.set(p, e); }
    return first;
  };
  const firstFile = chain(files), firstDir = chain(dirList);
  const fileHash = new Uint32Array(buckets(files.length)).fill(NONE), dirHash = new Uint32Array(buckets(dirList.length)).fill(NONE);
  const fv = new DataView(fileTable.buffer), dv = new DataView(dirTable.buffer);
  for (const f of files) {
    const parent = byPath.get(parentOf(f.path)).entry, h = hash(parent, f.name) % fileHash.length;
    [parent, f.sibling ? f.sibling.entry : NONE].forEach((v, i) => fv.setUint32(f.entry + i * 4, v, true));
    fv.setBigUint64(f.entry + 8, BigInt(f.at), true);
    fv.setBigUint64(f.entry + 16, BigInt(f.data.length), true);
    fv.setUint32(f.entry + 24, fileHash[h], true);
    fv.setUint32(f.entry + 28, f.name.length, true);
    fileTable.set(f.name, f.entry + 0x20);
    fileHash[h] = f.entry;
  }
  for (const d of dirList) {
    const parent = d.path ? byPath.get(parentOf(d.path)).entry : 0, h = hash(parent, d.name) % dirHash.length;
    [parent, d.sibling ? d.sibling.entry : NONE, firstDir.get(d.path)?.entry ?? NONE, firstFile.get(d.path)?.entry ?? NONE, dirHash[h], d.name.length]
      .forEach((v, i) => dv.setUint32(d.entry + i * 4, v, true));
    dirTable.set(d.name, d.entry + 0x18);
    dirHash[h] = d.entry;
  }
  const a = align(dataEnd + 0x200, 4), b = a + dirHash.byteLength, c = b + dirTable.length, e = c + fileHash.byteLength;
  const out = new Uint8Array(e + fileTable.length), view = new DataView(out.buffer);
  [0x50, a, dirHash.byteLength, b, dirTable.length, c, fileHash.byteLength, e, fileTable.length, 0x200].forEach((v, i) => view.setBigUint64(i * 8, BigInt(v), true));
  for (const f of files) out.set(f.data, 0x200 + f.at);
  out.set(new Uint8Array(dirHash.buffer), a);
  out.set(dirTable, b);
  out.set(new Uint8Array(fileHash.buffer), c);
  out.set(fileTable, e);
  return out;
}

export function nro(elf, { icon, nacp, files }) {
  const v = new DataView(elf.buffer, elf.byteOffset, elf.length), num = (at) => Number(v.getBigUint64(at, true));
  if (v.getUint32(0) !== 0x7f454c46 || v.getUint16(0x12, true) !== 183) throw new Error("The linker's output is not a Switch program.");
  const at = num(0x20), count = v.getUint16(0x38, true), load = [];
  for (let i = 0; i < count; i++) { const p = at + i * 56; if (v.getUint32(p, true) === 1) load.push({ offset: num(p + 8), address: num(p + 16), size: num(p + 32), memory: num(p + 40) }); }
  if (load.length !== 3) throw new Error(`The linker's output has ${load.length} parts, not 3.`);
  const code = load.reduce((n, s) => n + align(s.size, 0x1000), 0), last = load[2], filled = align(last.size, 0x1000);
  const assets = [icon, nacp, romfs(files)];
  const out = new Uint8Array(code + 0x38 + assets.reduce((n, a) => n + a.length, 0)), o = new DataView(out.buffer);
  let pos = 0;
  for (const s of load) { out.set(elf.subarray(s.offset, s.offset + s.size), pos); pos += align(s.size, 0x1000); }
  out.set(bytes("NRO0"), 0x10);
  [0, code, 0].forEach((n, i) => o.setUint32(0x14 + i * 4, n, true));
  load.forEach((s, i) => { o.setUint32(0x20 + i * 8, s.address, true); o.setUint32(0x24 + i * 8, align(s.size, 0x1000), true); });
  o.setUint32(0x38, last.memory > filled ? align(last.memory - filled, 0x1000) : 0, true);
  out.fill(0, 0x3c, 0x80);
  const sections = num(0x28), sectionCount = v.getUint16(0x3c, true);
  for (let i = 0; i < sectionCount; i++) { // the build id
    const s = sections + i * 64;
    if (v.getUint32(s + 4, true) !== 7) continue;
    const n = num(s + 24);
    if (v.getUint32(n, true) === 4 && v.getUint32(n + 8, true) === 3 && v.getUint32(n + 12) === 0x474e5500) out.set(elf.subarray(n + 16, n + 16 + Math.min(v.getUint32(n + 4, true), 32)), 0x40);
  }
  out.set(bytes("ASET"), code);
  let where = 0x38;
  assets.forEach((a, i) => { o.setBigUint64(code + 8 + i * 16, BigInt(where), true); o.setBigUint64(code + 16 + i * 16, BigInt(a.length), true); out.set(a, code + where); where += a.length; });
  return out;
}
