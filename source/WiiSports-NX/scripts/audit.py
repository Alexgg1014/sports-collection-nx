#!/usr/bin/env python3
"""Static audit of the runtime against the Wii Sports DOL. Runs nothing; writes work/reports/audit.md."""
import bisect
import collections
import csv
import re
import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
d = (ROOT / "work/extracted/sys/main.dol").read_bytes()
off = struct.unpack(">18I", d[:0x48])
addr = struct.unpack(">18I", d[0x48:0x90])
size = struct.unpack(">18I", d[0x90:0xD8])
TEXT = [(addr[i], addr[i] + size[i], off[i]) for i in range(7) if size[i]]

rows = [l.split(maxsplit=1) for l in (ROOT / "projects/wsports/MAP.txt").read_text(errors="replace").splitlines() if l.strip()]
names = {int(a, 16): n.strip() for a, n in rows}
starts = sorted(names)


def func_of(a):
    return starts[bisect.bisect_right(starts, a) - 1]


# Direct call graph, plus every code pointer in data as a root.
calls = collections.defaultdict(set)
callers = collections.Counter()
for lo, hi, o in TEXT:
    n = (hi - lo) // 4
    for k, w in enumerate(struct.unpack(f">{n}I", d[o:o + n * 4])):
        if w >> 26 == 18 and not w & 2:
            t = w & 0x03FFFFFC
            t = t - 0x4000000 if t & 0x2000000 else t
            a = lo + k * 4
            tgt = (a + t) & 0xFFFFFFFF
            if tgt in names:
                calls[func_of(a)].add(tgt)
                if w & 1:
                    callers[tgt] += 1

roots = {0x80006310}
for i in range(7, 18):
    if size[i]:
        n = size[i] // 4
        for w in struct.unpack(f">{n}I", d[off[i]:off[i] + n * 4]):
            if w in names:
                roots.add(w)
seen, todo = set(), list(roots)
while todo:
    f = todo.pop()
    if f not in seen:
        seen.add(f)
        todo.extend(calls[f])
direct = set()
todo = [0x80006310]
while todo:
    f = todo.pop()
    if f not in direct:
        direct.add(f)
        todo.extend(calls[f])

src = ROOT / "runtime/wsports/src"
hooks = {}
disabled = []
for p in src.rglob("*.cpp"):
    raw = p.read_text(errors="replace")
    for a, n in re.findall(r"RESORT_UNMAPPED_OVERRIDE(?:_VOID)?\(\s*([0-9A-Fa-f]{8})\s*,\s*(\w+)", raw):
        disabled.append((int(a, 16), n, p.name))
    t = re.sub(r"#if 0 // RESORT-UNMAPPED.*?#endif // RESORT-UNMAPPED", "", raw, flags=re.S)
    for a, n in re.findall(r"(?:PPC_NATIVE_OVERRIDE(?:_VOID)?|REGISTER_NATIVE_FUNCTION(?:_AS)?)\(\s*(?:0x)?([0-9A-Fa-f]{8})\s*,\s*(\w+)", t):
        hooks[int(a, 16)] = n

DEVICES = [(0xCC002000, "VI"), (0xCC003000, "PI"), (0xCC004000, "MI"), (0xCC005000, "DSP"), (0xCC006000, "DI-old"),
           (0xCC007000, "?"), (0xCD000000, "IPC/GPIO"), (0xCD006000, "DI"), (0xCD006400, "SI"), (0xCD006800, "EXI"), (0xCD006C00, "AI")]


def device(a):
    best = "?"
    for base, nm in DEVICES:
        if a >= base:
            best = nm
    return best


found = collections.defaultdict(set)
for lo, hi, o in TEXT:
    n = (hi - lo) // 4
    ws = struct.unpack(f">{n}I", d[o:o + n * 4])
    for k, w in enumerate(ws):
        if w >> 26 == 15 and (w >> 16) & 31 == 0 and (w & 0xFFFF) in (0xCC00, 0xCD00, 0xCD80):
            base = (w & 0xFFFF) << 16
            rd = (w >> 21) & 31
            for j in range(k + 1, min(k + 24, n)):
                x = ws[j]
                if (x >> 21) & 31 == rd and x >> 26 in (14, 15):
                    break
                if (x >> 16) & 31 == rd and x >> 26 in range(32, 46):
                    imm = x & 0xFFFF
                    imm = imm - 0x10000 if imm & 0x8000 else imm
                    a = (base + imm) & 0xFFFFFFFF
                    if a < 0xCC008000 or a >= 0xCC009000:
                        if 0xCC000000 <= a < 0xCC008000 or 0xCD000000 <= a < 0xCD810000:
                            found[func_of(lo + k * 4)].add(a)

out = ["# Auditoría estática", ""]
out.append(f"Funciones: {len(names)}. Alcanzables por llamada directa desde __start: {len(direct)}; "
           f"con punteros en datos: {len(seen)}. Hooks activos: {len(hooks)}. Bloques desactivados: {len(disabled)}.\n")

out.append("## A. Registros de hardware sin hook\n")
out.append("| función | nombre | dispositivo | direct | alcanzable | llamadas | regs |\n|---|---|---|---|---|---|---|")
un = [(f, v) for f, v in found.items() if f not in hooks]
for f, v in sorted(un, key=lambda x: (f"{x[0] not in direct}", x[0])):
    devs = sorted({device(a) for a in v})
    out.append(f"| {f:08x} | {names[f][:40]} | {','.join(devs)} | {'sí' if f in direct else ''} | {'sí' if f in seen else ''} | {callers[f]} | {' '.join(hex(a)[2:] for a in sorted(v)[:5])} |")

out.append("\n## B. Hooks de Mario Kart desactivados\n")
mkw = {}
for r in csv.DictReader(open(ROOT / "projects/wsports/address_map.csv")):
    mkw[int(r["mkw_addr"], 16)] = r["mkw_symbol"]
for a, n, f in sorted(disabled, key=lambda x: x[2]):
    out.append(f"- {f}: `{n}` ({mkw.get(a, '?')} @ {a:08x})")

out.append("\n## C. Coincidencias de baja confianza con hook activo\n")
rep = (ROOT / "work/reports/rekey.md").read_text(errors="replace")
for score, ma, sym, wa in re.findall(r"\| ([0-9.]+) \| 0x([0-9A-F]{8}) \| `([^`]+)` \| 0x([0-9A-F]{8}) \|", rep):
    w = int(wa, 16)
    h = hooks.get(w)
    if float(score) < 0.8:
        out.append(f"- {score} {sym} -> {wa} actual={names.get(w, '?')[:30]} hook={h or '-'} direct={'sí' if w in direct else 'no'}")

out.append("\n## D. Funciones de mandos en el juego\n")
for f in starts:
    n = names[f]
    if re.search(r"WPAD|KPAD|WUD|PAD::|^PAD|SI[A-Z]", n) and f in hooks:
        out.append(f"- hook {f:08x} {n[:40]} -> {hooks[f]}")
wp = [f for f in starts if re.search(r"WPAD|KPAD|WUD", names[f])]
out.append(f"\nFunciones WPAD/KPAD/WUD con nombre: {len(wp)}; con hook: {sum(1 for f in wp if f in hooks)}.")
for p in sorted((src / "hle/input").glob("*.cpp")):
    t = p.read_text(errors="replace")
    out.append(f"- {p.name}: {t.count(chr(10))} líneas, {len(re.findall('PPC_NATIVE_OVERRIDE', t))} hooks")

(ROOT / "work/reports/audit.md").write_text("\n".join(out), encoding="utf8")
print("\n".join(out))
