"""Unpack a Wii .carc (LZ77/LZ11 or Yaz0 over U8) and list or extract its files."""
import struct
import sys
from pathlib import Path


def lz(data):
    kind = data[0]
    size = int.from_bytes(data[1:4], "little")
    pos = 4
    if size == 0:
        size = int.from_bytes(data[4:8], "little")
        pos = 8
    out = bytearray()
    while len(out) < size:
        flags = data[pos]
        pos += 1
        for bit in range(8):
            if len(out) >= size:
                break
            if flags & (0x80 >> bit):
                if kind == 0x10:
                    b0, b1 = data[pos], data[pos + 1]
                    pos += 2
                    length = (b0 >> 4) + 3
                    disp = (((b0 & 0xF) << 8) | b1) + 1
                else:
                    b0 = data[pos]
                    ind = b0 >> 4
                    if ind == 0:
                        length = (((b0 & 0xF) << 4) | (data[pos + 1] >> 4)) + 0x11
                        disp = (((data[pos + 1] & 0xF) << 8) | data[pos + 2]) + 1
                        pos += 3
                    elif ind == 1:
                        length = (((b0 & 0xF) << 12) | (data[pos + 1] << 4) | (data[pos + 2] >> 4)) + 0x111
                        disp = (((data[pos + 2] & 0xF) << 8) | data[pos + 3]) + 1
                        pos += 4
                    else:
                        length = ind + 1
                        disp = (((b0 & 0xF) << 8) | data[pos + 1]) + 1
                        pos += 2
                for _ in range(length):
                    out.append(out[-disp])
            else:
                out.append(data[pos])
                pos += 1
    return bytes(out)


def yaz0(data):
    size = struct.unpack(">I", data[4:8])[0]
    pos, out = 16, bytearray()
    while len(out) < size:
        flags = data[pos]
        pos += 1
        for bit in range(8):
            if len(out) >= size:
                break
            if flags & (0x80 >> bit):
                out.append(data[pos])
                pos += 1
            else:
                b0, b1 = data[pos], data[pos + 1]
                pos += 2
                disp = (((b0 & 0xF) << 8) | b1) + 1
                n = b0 >> 4
                if n == 0:
                    n = data[pos] + 0x12
                    pos += 1
                else:
                    n += 2
                for _ in range(n):
                    out.append(out[-disp])
    return bytes(out)


def u8(data):
    root, header_size, data_off = struct.unpack(">III", data[4:16])
    count = struct.unpack(">I", data[root + 8:root + 12])[0]
    names_off = root + count * 12
    files = []
    stack = []
    path = []
    for i in range(count):
        typ_name, off, size = struct.unpack(">III", data[root + i * 12:root + i * 12 + 12])
        is_dir = typ_name >> 24
        name_off = typ_name & 0xFFFFFF
        end = data.index(b"\0", names_off + name_off)
        name = data[names_off + name_off:end].decode("latin1")
        while stack and i >= stack[-1]:
            stack.pop()
            path.pop()
        if is_dir:
            if i:
                path.append(name)
                stack.append(size)
        else:
            files.append(("/".join(path + [name]), data[off:off + size]))
    return files


def open_archive(path):
    data = Path(path).read_bytes()
    if data[:4] == b"Yaz0":
        data = yaz0(data)
    elif data[0] in (0x10, 0x11):
        data = lz(data)
    return u8(data)


if __name__ == "__main__":
    files = open_archive(sys.argv[1])
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else None
    for name, blob in files:
        print(f"{len(blob):8d} {name}")
        if out:
            p = out / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(blob)
