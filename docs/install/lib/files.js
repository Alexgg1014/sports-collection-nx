// Many files as one block of bytes plus an index, so a worker gets them in one go.
export function pack(files) {
  const list = [...files], data = new Uint8Array(list.reduce((n, [, b]) => n + b.length, 0)), index = [];
  let at = 0;
  for (const [path, bytes] of list) { data.set(bytes, at); index.push([path, at, bytes.length]); at += bytes.length; }
  return { index, data };
}

export function* entries({ index, data }) {
  for (const [path, at, size] of index) yield [path, data.subarray(at, at + size)];
}

// A hosted .gz-packed file, with progress in packed bytes.
export async function fetchPacked(url, progress) {
  const response = await fetch(url);
  if (!response.ok) throw new Error(`${url.pathname.split("/").pop()} could not be loaded (${response.status}). Reload the page and try again.`);
  const counted = response.body.pipeThrough(new TransformStream({ transform(part, out) { progress?.(part.length); out.enqueue(part); } }));
  return new Response(counted.pipeThrough(new DecompressionStream("gzip")), { headers: { "Content-Type": "application/wasm" } });
}

// The files of a kit (web/make_kit.py): its own, and those both games share.
export class Kit {
  constructor(buffer, shared) {
    const size = new DataView(buffer).getUint32(0, true);
    this.info = JSON.parse(new TextDecoder().decode(new Uint8Array(buffer, 4, size)));
    this.own = new Uint8Array(buffer, 4 + size);
    this.shared = shared;
  }
  get(path) { const [at, size, common] = this.info.files[path]; return (common ? this.shared : this.own).subarray(at, at + size); }
  pick(wanted, rename = (p) => p) { return pack(Object.keys(this.info.files).filter(wanted).map((p) => [rename(p), this.get(p)])); }
}

// Where the finished files go: a folder the player picked...
export class FolderOutput {
  constructor(root) { this.root = root; }
  async place(path) {
    const parts = path.split("/"), name = parts.pop();
    let dir = this.root;
    for (const p of parts) dir = await dir.getDirectoryHandle(p, { create: true });
    return [dir, name];
  }
  async add(path, size, parts) {
    const [dir, name] = await this.place(path);
    const out = await (await dir.getFileHandle(name, { create: true })).createWritable();
    for await (const part of parts instanceof Uint8Array ? [parts] : parts) await out.write(part);
    await out.close();
  }
  async remove(path) { const [dir, name] = await this.place(path); await dir.removeEntry(name).catch(() => {}); }
  async end() { return null; }
}

// ...or, in browsers that cannot write to a folder, one .zip in the browser's own storage, saved at the end.
export class ZipOutput {
  static async create(Zip) {
    const root = await navigator.storage.getDirectory(), it = new ZipOutput();
    it.handle = await root.getFileHandle("sports-collection.zip", { create: true });
    it.out = await it.handle.createWritable();
    it.zip = new Zip((b) => it.out.write(b));
    it.last = Promise.resolve();
    return it;
  }
  add(path, size, parts) { // one after another: a zip has no room for two at once
    const job = this.last.then(() => this.zip.add(path, size, parts));
    this.last = job.catch(() => {});
    return job;
  }
  async remove() {}
  async end() { await this.last; await this.zip.end(); await this.out.close(); return this.handle.getFile(); }
}
