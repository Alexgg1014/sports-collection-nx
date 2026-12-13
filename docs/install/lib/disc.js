// Reads the files of a Wii disc image in the browser: .iso, .wbfs and .nkit.iso. Nothing is uploaded.
// The container layouts follow KartPadNX's disc reader (KawaiiBunga, GPL-3.0); the common key is the public one it uses.
const KEY = Uint8Array.from("ebe42a225e8593e448d9c5457381aaf7".match(/../g), (h) => parseInt(h, 16));
const CLUSTER = 0x8000, HASHES = 0x400, PAYLOAD = CLUSTER - HASHES;

export class Stop extends Error {} // a problem the person can read and act on

const be32 = (b, at) => ((b[at] << 24) | (b[at + 1] << 16) | (b[at + 2] << 8) | b[at + 3]) >>> 0;
const text = (b, at, n) => new TextDecoder("latin1").decode(b.subarray(at, at + n)).replace(/\0.*$/s, "");

// `source` is a File, or anything with size and slice(a, b).arrayBuffer().
async function raw(source, at, size) {
  if (at + size > source.size) {
    const out = new Uint8Array(size);
    if (at < source.size) out.set(new Uint8Array(await source.slice(at, source.size).arrayBuffer()));
    return out;
  }
  return new Uint8Array(await source.slice(at, at + size).arrayBuffer());
}

async function container(source) {
  const head = await raw(source, 0, 0x220);
  const magic = text(head, 0, 4);
  if (magic === "WBFS") {
    const sector = 2 ** head[8], block = 2 ** head[9], count = 143432 >>> (head[9] - 15);
    if (head[8] < 9 || head[9] < 15 || head[9] > 31) throw new Stop("This .wbfs file is damaged.");
    const used = (await raw(source, 12, sector - 12)).findIndex((b) => b);
    if (used < 0) throw new Stop("This .wbfs file has no disc in it.");
    const info = Math.ceil((0x100 + count * 2) / sector) * sector;
    const map = await raw(source, sector + used * info + 0x100, count * 2);
    return async (at, size) => {
      const out = new Uint8Array(size);
      for (let done = 0; done < size;) {
        const n = Math.floor((at + done) / block), inside = (at + done) % block, part = Math.min(size - done, block - inside);
        const where = n < count ? (map[n * 2] << 8) | map[n * 2 + 1] : 0;
        if (where) out.set(await raw(source, where * block + inside, part), done);
        done += part;
      }
      return out;
    };
  }
  if (magic.startsWith("RVZ") || magic.startsWith("WIA")) throw new Stop("This is an .rvz or .wia file. Convert it to .iso in Dolphin first: right-click the game, Convert File, format ISO.");
  if (magic === "CISO" || be32(head, 0) === 0x01c00bb1) throw new Stop("This compressed image is not supported. Convert it to .iso in Dolphin first.");
  if (be32(head, 0x18) !== 0x5d1c9ea3) throw new Stop("This file is not a Wii disc image. Supported: .iso, .wbfs and .nkit.iso.");
  return (at, size) => raw(source, at, size);
}

export async function openDisc(source) {
  const read = await container(source);
  const head = await read(0, 0x100);
  const id = text(head, 0, 6), noHashes = head[0x60] === 1, plain = head[0x61] === 1;
  const groups = await read(0x40000, 32);
  let start = 0;
  for (let g = 0; g < 4 && !start; g++) {
    const count = be32(groups, g * 8);
    if (!count || count > 8) continue;
    const table = await read(be32(groups, g * 8 + 4) * 4, count * 8);
    for (let i = 0; i < count && !start; i++) if (be32(table, i * 8 + 4) === 0) start = be32(table, i * 8) * 4;
  }
  if (!start) throw new Stop("This disc image has no game partition. It may be incomplete.");
  const ticket = await read(start, 0x2c0);
  const base = start + be32(ticket, 0x2b8) * 4;

  let cluster = null;
  if (!plain) {
    const key = await crypto.subtle.importKey("raw", KEY, "AES-CBC", false, ["encrypt", "decrypt"]);
    const iv = new Uint8Array(16);
    iv.set(ticket.subarray(0x1dc, 0x1e4));
    const title = await crypto.subtle.importKey("raw", await decrypt(key, iv, ticket.slice(0x1bf, 0x1cf)), "AES-CBC", false, ["encrypt", "decrypt"]);
    cluster = async (n, count) => {
      const data = await read(base + n * CLUSTER, count * CLUSTER);
      const out = new Uint8Array(count * PAYLOAD);
      await Promise.all(Array.from({ length: count }, async (_, i) => {
        const c = data.subarray(i * CLUSTER, (i + 1) * CLUSTER);
        out.set(await decrypt(title, c.slice(0x3d0, 0x3e0), c.slice(HASHES)), i * PAYLOAD);
      }));
      return out;
    };
  } else if (!noHashes) {
    cluster = async (n, count) => {
      const data = await read(base + n * CLUSTER, count * CLUSTER), out = new Uint8Array(count * PAYLOAD);
      for (let i = 0; i < count; i++) out.set(data.subarray(i * CLUSTER + HASHES, (i + 1) * CLUSTER), i * PAYLOAD);
      return out;
    };
  }
  async function data(at, size) { // from the partition's plain contents
    if (!cluster) return read(base + at, size);
    const first = Math.floor(at / PAYLOAD), count = Math.ceil((at + size) / PAYLOAD) - first;
    return (await cluster(first, count)).subarray(at - first * PAYLOAD, at - first * PAYLOAD + size);
  }

  const boot = await data(0, 0x440);
  if (be32(boot, 0x18) !== 0x5d1c9ea3) throw new Stop("The game's partition could not be read. The disc image may be damaged.");
  const fstAt = be32(boot, 0x424) * 4, fst = await data(fstAt, be32(boot, 0x428) * 4);
  const total = be32(fst, 8), names = total * 12, files = [];
  const name = (i) => { const at = names + (be32(fst, i * 12) & 0xffffff); let end = at; while (fst[end]) end++; return new TextDecoder("shift_jis").decode(fst.subarray(at, end)); };
  const ends = [total], path = [];
  for (let i = 1; i < total; i++) {
    while (i >= ends[ends.length - 1]) { ends.pop(); path.pop(); }
    if (fst[i * 12]) { path.push(name(i)); ends.push(be32(fst, i * 12 + 8)); }
    else files.push({ path: [...path, name(i)].join("/"), at: be32(fst, i * 12 + 4) * 4, size: be32(fst, i * 12 + 8) });
  }
  return { id, files, boot, bi2: await data(0x440, 0x2000), fst, read: data };
}

// WebCrypto insists on PKCS#7 padding: one more block that decrypts to a full block of padding is added first.
async function decrypt(key, iv, bytes) {
  const last = bytes.subarray(bytes.length - 16);
  const pad = new Uint8Array(await crypto.subtle.encrypt({ name: "AES-CBC", iv: last }, key, new Uint8Array(0)));
  const all = new Uint8Array(bytes.length + 16);
  all.set(bytes);
  all.set(pad, bytes.length);
  return new Uint8Array(await crypto.subtle.decrypt({ name: "AES-CBC", iv }, key, all));
}
