#!/usr/bin/env python3
"""Minimal read-only RVZ reader: partitions and FST. Run directly to inspect a disc. Junk regions read as zeros."""
import hashlib
import os
import struct
import sys
from compression import zstd

SECTOR, SECTOR_DATA = 0x8000, 0x7C00


class Rvz:
    def __init__(self, path):
        self.f = open(path, "rb")
        h = self.f.read(0x48)
        if h[:4] not in (b"RVZ\x01", b"WIA\x01"):
            raise SystemExit("not RVZ/WIA")
        self.rvz = h[:4] == b"RVZ\x01"
        self.disc_size = struct.unpack(">I", h[12:16])[0]
        self.iso_size = struct.unpack(">Q", h[0x24:0x2C])[0]
        d = self.f.read(self.disc_size)
        self.disc_type, self.compression, _, self.chunk = struct.unpack(">IIiI", d[:16])
        self.dhead = d[16:16 + 0x80]
        if self.compression not in (0, 5):
            raise SystemExit(f"compression {self.compression} not handled")
        unz = zstd.decompress if self.compression == 5 else (lambda b: b)
        np, ps, po = struct.unpack(">IIQ", d[0x90:0xA0])
        nr, ro, rs, ng, go, gs = struct.unpack(">IQIIQI", d[0xB4:0xD4])
        self.f.seek(po)
        self.parts = []
        for _ in range(np):
            e = self.f.read(ps)
            pd = [struct.unpack(">IIII", e[16 + i * 16:32 + i * 16]) for i in range(2)]
            self.parts.append({"pd": pd})
        self.f.seek(ro)
        raw = unz(self.f.read(rs))
        self.raw = [struct.unpack(">QQII", raw[i * 24:i * 24 + 24]) for i in range(nr)]
        self.f.seek(go)
        tab = unz(self.f.read(gs))
        esize = 12 if self.rvz else 8
        self.groups = []
        for i in range(ng):
            v = struct.unpack(">" + ("III" if self.rvz else "II"), tab[i * esize:i * esize + esize])
            self.groups.append(v if self.rvz else (*v, 0))
        self.cache = {}

    def group(self, idx, is_part, outsize):
        key = (idx, is_part)
        if key in self.cache:
            return self.cache[key]
        off, size, packed = self.groups[idx]
        compressed = bool(size & 0x80000000)
        size &= 0x7FFFFFFF
        if size == 0:
            return bytes(outsize)
        self.f.seek(off << 2)
        data = self.f.read(size)
        if compressed:
            data = zstd.decompress(data)
        pos = 0
        if is_part:
            for _ in range(max(1, self.chunk // 0x200000)):  # one exception list per 2 MiB
                n = struct.unpack(">H", data[pos:pos + 2])[0]
                pos += 2 + n * 22
            if not compressed:
                pos = (pos + 3) & ~3
        if packed:
            out = bytearray()
            end = pos + packed
            while pos < end:
                s = struct.unpack(">I", data[pos:pos + 4])[0]
                pos += 4
                n = s & 0x7FFFFFFF
                if s & 0x80000000:
                    pos += 68
                    out += bytes(n)
                else:
                    out += data[pos:pos + n]
                    pos += n
            res = bytes(out)
        else:
            res = data[pos:]
        if len(self.cache) > 64:
            self.cache.clear()
        self.cache[key] = res
        return res

    def read_raw(self, offset, size):
        out = bytearray()
        while size:
            for ro, rs, gi, ng in self.raw:
                start = ro - ro % SECTOR
                if ro <= offset < ro + rs:
                    i = (offset - start) // self.chunk
                    g = self.group(gi + i, False, self.chunk)
                    o = (offset - start) % self.chunk
                    n = min(size, self.chunk - o, ro + rs - offset)
                    out += g[o:o + n].ljust(n, b"\0")
                    offset += n
                    size -= n
                    break
            else:
                raise ValueError(f"raw offset {offset:#x} not mapped")
        return bytes(out)

    def part_read(self, part, offset, size):
        secs = self.chunk // SECTOR
        gsize = secs * SECTOR_DATA
        first = part["pd"][0][0]
        out = bytearray()
        while size:
            abs_sec = first + offset // SECTOR_DATA
            for f, n, gi, ng in part["pd"]:
                if f <= abs_sec < f + n:
                    rel = abs_sec - f
                    g = self.group(gi + rel // secs, True, gsize)
                    o = (rel % secs) * SECTOR_DATA + offset % SECTOR_DATA
                    c = min(size, gsize - o)
                    out += g[o:o + c].ljust(c, b"\0")
                    offset += c
                    size -= c
                    break
            else:
                raise ValueError(f"partition offset {offset:#x} sector {abs_sec:#x} not mapped")
        return bytes(out)


def dol_size(h):
    off = struct.unpack(">18I", h[0:0x48])
    sz = struct.unpack(">18I", h[0x90:0xD8])
    return max(o + s for o, s in zip(off, sz) if s)


def fst_entries(fst):
    root = struct.unpack(">I", fst[8:12])[0]
    strs = fst[root * 12:]
    def name(o):
        return strs[o:strs.index(b"\0", o)].decode("shift_jis", "replace")
    out, stack = [], []
    for i in range(1, root):
        while stack and i >= stack[-1][1]:
            stack.pop()
        w0, w1, w2 = struct.unpack(">III", fst[i * 12:i * 12 + 12])
        n = name(w0 & 0xFFFFFF)
        path = "/".join([s[0] for s in stack] + [n])
        if w0 >> 24:
            stack.append((n, w2))
        else:
            out.append((path, w1 << 2, w2))
    return out


def main():
    r = Rvz(sys.argv[1])
    outdir = sys.argv[2]
    os.makedirs(outdir, exist_ok=True)
    print(f"format {'RVZ' if r.rvz else 'WIA'} iso_size={r.iso_size:#x} chunk={r.chunk:#x} "
          f"id={r.dhead[:6].decode()} title={r.dhead[0x20:0x60].split(bytes(1))[0].decode()}")
    print("parts in container:", len(r.parts), "raw regions:", len(r.raw), "groups:", len(r.groups))
    pt = r.read_raw(0x40000, 0x20)
    table = []
    for i in range(4):
        n, o = struct.unpack(">II", pt[i * 8:i * 8 + 8])
        if n:
            ents = r.read_raw(o << 2, n * 8)
            for j in range(n):
                a, t = struct.unpack(">II", ents[j * 8:j * 8 + 8])
                table.append((a << 2, t))
    for idx, (poff, ptype) in enumerate(table):
        phdr = r.read_raw(poff, 0x2C0)
        title = phdr[0x1DC:0x1E4].hex()
        data_off = struct.unpack(">I", phdr[0x2B8:0x2BC])[0] << 2
        abs_first = (poff + data_off) // SECTOR
        part = next((p for p in r.parts if p["pd"][0][0] == abs_first), None)
        tname = {0: "DATA", 1: "UPDATE", 2: "CHANNEL"}.get(ptype, repr(struct.pack(">I", ptype)))
        print(f"\n[{idx}] offset={poff:#x} type={tname} title={title}")
        if part is None:
            print("    no container entry")
            continue
        boot = r.part_read(part, 0, 0x440)
        gid = boot[:6].decode("ascii", "replace")
        rev = boot[7]
        name = boot[0x20:0x60].split(bytes(1))[0].decode("ascii", "replace")
        dol_off, fst_off, fst_sz = [v << 2 for v in struct.unpack(">III", boot[0x420:0x42C])]
        print(f"    game={gid} rev={rev} name={name!r} dol@{dol_off:#x} fst@{fst_off:#x}/{fst_sz:#x}")
        if ptype == 1:
            continue
        h = r.part_read(part, dol_off, 0x100)
        ds = dol_size(h)
        dol = r.part_read(part, dol_off, ds)
        path = os.path.join(outdir, f"part{idx}_{gid}_rev{rev}_main.dol")
        with open(path, "wb") as f:
            f.write(dol)
        print(f"    main.dol size={ds} sha1={hashlib.sha1(dol).hexdigest()}")
        print(f"             sha256={hashlib.sha256(dol).hexdigest()}")
        fst = r.part_read(part, fst_off, fst_sz)
        files = fst_entries(fst)
        total = sum(f[2] for f in files)
        print(f"    files={len(files)} bytes={total}")
        mods = [f for f in files if f[0].lower().endswith((".rel", ".rso", ".sel", ".dol", ".elf"))]
        print(f"    code modules ({len(mods)}):")
        for p, _, s in mods[:40]:
            print(f"      {s:>10} {p}")
        tops = {}
        for p, _, s in files:
            k = p.split("/")[0]
            tops[k] = tops.get(k, 0) + s
        for k, v in sorted(tops.items(), key=lambda x: -x[1])[:14]:
            print(f"      top {v:>11} {k}")


if __name__ == "__main__":
    main()
