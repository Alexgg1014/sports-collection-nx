// The player's own cover picture on the launcher's cards and the icons. It stays in this tab.
// Same cuts as launcher/tools/make_assets.ps1: one game on the upper half of the cover, the other on the lower half.
const LEFT = 0.1, RIGHT = 0.984, TOP = [0.004, 0.417], ICON_TOP = 0.095;
const W = 500, H = 281, MAGIC = 0x414c5357;

function canvas(w, h) {
  const c = new OffscreenCanvas(w, h), g = c.getContext("2d", { willReadFrequently: true });
  g.fillStyle = "#fff";
  g.fillRect(0, 0, w, h);
  g.imageSmoothingQuality = "high";
  return [c, g];
}
const jpeg = async (c) => new Uint8Array(await (await c.convertToBlob({ type: "image/jpeg", quality: 0.9 })).arrayBuffer());

export async function cardsFrom(file) {
  let image;
  try { image = await createImageBitmap(file); } catch { throw new Error("The cover picture could not be read. Pick a .jpg, .png or .webp picture, or leave it out."); }
  const x = image.width * LEFT, w = image.width * (RIGHT - LEFT), h = w * H / W;
  const cards = [], icons = {};
  for (const [i, top] of TOP.entries()) {
    const [card, g] = canvas(W, H);
    g.drawImage(image, x, image.height * top, w, h, 0, 0, W, H);
    cards.push(new Uint8Array(g.getImageData(0, 0, W, H).data.buffer));
    const [icon, k] = canvas(256, 256);
    k.drawImage(card, 0, 56, 256, 144);
    icons[["icon-sports.jpg", "icon-resort.jpg"][i]] = await jpeg(icon);
  }
  const [both, g] = canvas(256, 256);
  g.drawImage(image, x, image.height * ICON_TOP, w, w, 0, 0, 256, 256);
  return { cards, icons, launcher: await jpeg(both) };
}

// The launcher's NRO ends with its icon, title block and files: the icon is replaced, and the cards inside assets.bin.
export function withCards(nro, { cards, launcher }) {
  const v = new DataView(nro.buffer, nro.byteOffset, nro.length), code = v.getUint32(0x18, true);
  const part = (i) => [8, 16].map((o) => Number(v.getBigUint64(code + o + i * 16, true)));
  const [nacp, files] = [1, 2].map((i) => { const [at, size] = part(i); return nro.slice(code + at, code + at + size); });
  const f = new DataView(files.buffer);
  let at = 0x200;
  while (at < files.length && f.getUint32(at, true) !== MAGIC) at += 16;
  if (at >= files.length) throw new Error("The launcher's pictures were not found.");
  at += 4;
  at += 8 + f.getUint32(at, true) * f.getUint32(at + 4, true) * 4; // the background
  for (const card of cards) {
    if (f.getUint32(at, true) !== W || f.getUint32(at + 4, true) !== H) throw new Error("The launcher's pictures have another size.");
    files.set(card, at + 8);
    at += 8 + W * H * 4;
  }
  const blocks = [launcher, nacp, files], out = new Uint8Array(code + 0x38 + blocks.reduce((n, b) => n + b.length, 0)), o = new DataView(out.buffer);
  out.set(nro.subarray(0, code + 8));
  let where = 0x38;
  blocks.forEach((b, i) => { o.setBigUint64(code + 8 + i * 16, BigInt(where), true); o.setBigUint64(code + 16 + i * 16, BigInt(b.length), true); out.set(b, code + where); where += b.length; });
  return out;
}
