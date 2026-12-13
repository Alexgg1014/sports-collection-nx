"""List a .brres: groups, entries, TEX0 formats and MDL0 material basics (flags, stages, cull, textures)."""
import struct
import sys
from pathlib import Path

FMT = {0: "I4", 1: "I8", 2: "IA4", 3: "IA8", 4: "RGB565", 5: "RGB5A3", 6: "RGBA8", 8: "C4", 9: "C8", 10: "C14X2", 14: "CMPR"}


def cstr(b, off):
    end = b.index(b"\0", off)
    return b[off:end].decode("latin1")


def group(b, off):
    """nw4r resource dictionary: total size, count, then (id, flag, left, right, name, data) entries."""
    _, count = struct.unpack(">II", b[off:off + 8])
    out = []
    for i in range(1, count + 1):
        e = off + 8 + i * 16
        _, _, _, _, name, data = struct.unpack(">HHHHii", b[e:e + 16])
        out.append((cstr(b, off + name) if name else "", off + data))
    return out


def tex0(b, off):
    w, h, fmt = struct.unpack(">HHI", b[off + 0x1C:off + 0x24])
    mips = struct.unpack(">I", b[off + 0x28:off + 0x2C])[0]
    return f"{w}x{h} {FMT.get(fmt, fmt)} mips={mips}"


def mdl0(b, off):
    ver = struct.unpack(">I", b[off + 8:off + 12])[0]
    lines = [f"MDL0 v{ver}"]
    names = ["defs", "bones", "verts", "normals", "colors", "uvs"]
    if ver >= 10:
        names += ["furvec", "furpos"]
    names += ["mats", "tev", "objs", "texlinks", "pltlinks"]
    sects = {}
    for i, n in enumerate(names):
        so = struct.unpack(">i", b[off + 0x10 + i * 4:off + 0x14 + i * 4])[0]
        if so:
            sects[n] = group(b, off + so)
    for n, ents in sects.items():
        if n in ("mats", "objs", "tev"):
            continue
        lines.append(f"  {n}: " + ", ".join(e[0] for e in ents))
    for name, m in sects.get("mats", []):
        flags = struct.unpack(">I", b[m + 0x10:m + 0x14])[0]
        ntg, nlc, nst, nind = b[m + 0x14:m + 0x18]
        cull = struct.unpack(">I", b[m + 0x18:m + 0x1C])[0]
        early_z = b[m + 0x1C]
        ntex = struct.unpack(">I", b[m + 0x2C:m + 0x30])[0]
        layer = struct.unpack(">i", b[m + 0x30:m + 0x34])[0]
        texs = []
        for t in range(ntex):
            lo = m + layer + t * 0x34
            tn = struct.unpack(">i", b[lo:lo + 4])[0]
            texs.append(cstr(b, lo + tn) if tn else "?")
        lines.append(f"  mat {name}: {'XLU' if flags & 0x80000000 else 'OPA'} texgens={ntg} chans={nlc} "
                     f"stages={nst} ind={nind} cull={cull} earlyZ={early_z} tex={texs}")
    for name, o in sects.get("objs", []):
        vfmt = struct.unpack(">II", b[o + 0x0C:o + 0x14])
        nverts, nfaces = struct.unpack(">II", b[o + 0x28:o + 0x30]) if len(b) > o + 0x30 else (0, 0)
        lines.append(f"  obj {name}: vtxdesc={vfmt[0]:08x}/{vfmt[1]:08x} verts={nverts} faces={nfaces}")
    return lines


def main(path):
    b = Path(path).read_bytes()
    assert b[:4] == b"bres", b[:4]
    root = struct.unpack(">H", b[0xC:0xE])[0]
    print(f"== {Path(path).name}")
    for gname, goff in group(b, root + 8):
        ents = group(b, goff)
        print(f"[{gname}] {len(ents)}")
        for ename, eoff in ents:
            magic = b[eoff:eoff + 4].decode("latin1", "replace")
            if magic == "TEX0":
                print(f"  {ename}: {tex0(b, eoff)}")
            elif magic == "MDL0":
                print(f"  {ename}:")
                for line in mdl0(b, eoff):
                    print("   " + line)
            else:
                print(f"  {ename}: {magic} size={struct.unpack('>I', b[eoff + 4:eoff + 8])[0]}")


if __name__ == "__main__":
    for p in sys.argv[1:]:
        main(p)


def bp_dump(b, start, length):
    """Decode the BP writes (0x61) of a GX display list, skipping NOPs."""
    out = []
    p, end = start, start + length
    while p < end:
        op = b[p]
        if op == 0x61:
            reg, val = b[p + 1], int.from_bytes(b[p + 2:p + 5], "big")
            out.append(describe(reg, val))
            p += 5
        elif op == 0x10:  # XF: count-1, address, values
            n = int.from_bytes(b[p + 1:p + 3], "big") + 1
            addr = int.from_bytes(b[p + 3:p + 5], "big")
            out.append(f"XF {addr:04x} x{n}")
            p += 5 + 4 * n
        elif op == 0x08:  # CP
            out.append(f"CP {b[p + 1]:02x}={int.from_bytes(b[p + 2:p + 6], 'big'):08x}")
            p += 6
        else:
            p += 1
    return out


CSRC = ["CPREV", "APREV", "C0", "A0", "C1", "A1", "C2", "A2", "TEXC", "TEXA", "RASC", "RASA", "ONE", "HALF", "KONST", "ZERO"]
ASRC = ["APREV", "A0", "A1", "A2", "TEXA", "RASA", "KONST", "ZERO"]


def describe(reg, v):
    if 0x28 <= reg <= 0x2F:
        s = (reg - 0x28) * 2
        f = lambda x: f"map{x & 7} coord{(x >> 3) & 7} {'tex' if x >> 6 & 1 else 'notex'} chan{(x >> 7) & 7}"
        return f"TREF stage{s}: {f(v)} | stage{s + 1}: {f(v >> 12)}"
    if 0xC0 <= reg <= 0xDF:
        s = (reg - 0xC0) // 2
        if reg % 2 == 0:
            a, bb, c, d = (v >> 12) & 15, (v >> 8) & 15, (v >> 4) & 15, v & 15
            return (f"TEV{s} color: a={CSRC[a]} b={CSRC[bb]} c={CSRC[c]} d={CSRC[d]} op={(v >> 18) & 1} "
                    f"bias={(v >> 16) & 3} scale={(v >> 20) & 3} clamp={(v >> 19) & 1} dest={(v >> 22) & 3}")
        a, bb, c, d = (v >> 13) & 7, (v >> 10) & 7, (v >> 7) & 7, (v >> 4) & 7
        return (f"TEV{s} alpha: a={ASRC[a]} b={ASRC[bb]} c={ASRC[c]} d={ASRC[d]} op={(v >> 18) & 1} "
                f"bias={(v >> 16) & 3} scale={(v >> 20) & 3} dest={(v >> 22) & 3} rswap={v & 3} tswap={(v >> 2) & 3}")
    if 0x10 <= reg <= 0x1F:
        return (f"IND_CMD{reg - 0x10}: indstage={v & 3} fmt={(v >> 2) & 3} bias={(v >> 4) & 7} bumpalpha={(v >> 7) & 3} "
                f"mtx={(v >> 9) & 15} wrapS={(v >> 13) & 7} wrapT={(v >> 16) & 7} utclod={(v >> 19) & 1} addprev={(v >> 20) & 1}")
    if reg == 0x27:
        return "IREF " + " ".join(f"ind{i}:map{(v >> (6 * i)) & 7}/coord{(v >> (6 * i + 3)) & 7}" for i in range(4))
    if reg in (0x25, 0x26):
        return f"RAS1_SS{reg - 0x25} {v:06x}"
    if 0x06 <= reg <= 0x0E:
        return f"IND_MTX {(reg - 6) // 3}.{(reg - 6) % 3} {v:06x}"
    if 0xF6 <= reg <= 0xFD:
        return f"KSEL{reg - 0xF6} {v:06x}"
    names = {0x40: "ZMODE", 0x41: "BLEND", 0x42: "DSTALPHA", 0xF3: "ALPHACMP", 0xFE: "MASK", 0x00: "GENMODE"}
    if reg in names:
        return f"{names[reg]} {v:06x}"
    if 0xE0 <= reg <= 0xE7:
        return f"TEVREG{(reg - 0xE0) // 2}{'lo' if reg % 2 == 0 else 'hi'} {v:06x}"
    return f"BP {reg:02x}={v:06x}"


def shaders_and_mats(path):
    b = Path(path).read_bytes()
    root = struct.unpack(">H", b[0xC:0xE])[0]
    for gname, goff in group(b, root + 8):
        if not gname.startswith("3DModels"):
            continue
        for mname, off in group(b, goff)[:1]:
            names = ["defs", "bones", "verts", "normals", "colors", "uvs", "furvec", "furpos", "mats", "tev", "objs", "texlinks", "pltlinks"]
            sect = {n: struct.unpack(">i", b[off + 0x10 + i * 4:off + 0x14 + i * 4])[0] for i, n in enumerate(names)}
            print(f"#### {Path(path).name}:{mname}")
            for tname, t in group(b, off + sect["tev"]):
                print(f"  shader {tname} stages={b[t + 0xC]}")
                for l in bp_dump(b, t + 0x20, 0x1E0):
                    print("    " + l)
            for name, m in group(b, off + sect["mats"]):
                dl = struct.unpack(">i", b[m + 0x3C:m + 0x40])[0]
                print(f"  mat {name} dl@{dl:x}")
                for l in bp_dump(b, m + dl, 0x180):
                    print("    " + l)


CLR_TARGETS = ["matDiffuse0", "matDiffuse1", "amb0", "amb1", "TevColor0(C0)", "TevColor1(C1)", "TevColor2(C2)",
               "Konst0", "Konst1", "Konst2", "Konst3"]


def clr0(path):
    b = Path(path).read_bytes()
    root = struct.unpack(">H", b[0xC:0xE])[0]
    for gname, goff in group(b, root + 8):
        if not gname.startswith("AnmClr"):
            continue
        for aname, a in group(b, goff):
            ver = struct.unpack(">I", b[a + 8:a + 12])[0]
            frames = struct.unpack(">H", b[a + (0x20 if ver >= 4 else 0x1C):a + (0x22 if ver >= 4 else 0x1E)])[0]
            print(f"CLR0 {aname} frames={frames}")
            data = struct.unpack(">i", b[a + 0x10:a + 0x14])[0]
            for mname, m in group(b, a + data):
                flags = struct.unpack(">I", b[m + 4:m + 8])[0]
                p = m + 8
                for t, tn in enumerate(CLR_TARGETS):
                    exists, const = (flags >> (2 * t)) & 1, (flags >> (2 * t + 1)) & 1
                    if not exists:
                        continue
                    mask = struct.unpack(">I", b[p:p + 4])[0]
                    if const:
                        val = struct.unpack(">I", b[p + 4:p + 8])[0]
                        desc = f"const {val:08x}"
                    else:
                        off = struct.unpack(">i", b[p + 4:p + 8])[0]
                        vals = [struct.unpack(">I", b[p + 4 + off + 4 * k:p + 8 + off + 4 * k])[0] for k in range(min(frames, 400))]
                        alphas = [v & 0xFF for v in vals]
                        desc = f"anim first={vals[0]:08x} last={vals[-1]:08x} alpha min={min(alphas)} max={max(alphas)}"
                    print(f"  {mname} {tn} mask={mask:08x} {desc}")
                    p += 8
