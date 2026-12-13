#!/usr/bin/env python3
"""Copy out-switch/SD to the console's SD card over FTP (sphaira's server, no login).
    ftp_push.py [host] [port]
Files already there with the same size are skipped; every upload is checked by size afterwards.
Never deletes anything on the card.
"""
import ftplib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SD = ROOT / "out-switch/SD"


def connect(host, port):
    f = ftplib.FTP()
    f.connect(host, port, timeout=30)
    f.login()
    f.voidcmd("TYPE I")
    return f


def remote_size(f, path):
    try:
        return f.size(path)
    except ftplib.all_errors:
        return None


def ensure_dir(f, path, made):
    parts = path.strip("/").split("/")
    for i in range(1, len(parts) + 1):
        d = "/" + "/".join(parts[:i])
        if d in made:
            continue
        try:
            f.mkd(d)
        except ftplib.error_perm:
            pass  # already there
        made.add(d)


def main():
    host = sys.argv[1] if len(sys.argv) > 1 else "SWITCH_IP"
    port = int(sys.argv[2]) if len(sys.argv) > 2 else 5000
    files = sorted(p for p in SD.rglob("*") if p.is_file())
    total = sum(p.stat().st_size for p in files)
    print(f"{len(files)} files, {total / 2**20:.1f} MiB", flush=True)
    f = connect(host, port)
    made, sent, skipped, done = set(), 0, 0, 0
    for p in files:
        rel = "/" + p.relative_to(SD).as_posix()
        size = p.stat().st_size
        if remote_size(f, rel) == size:
            skipped += 1
        else:
            ensure_dir(f, rel.rsplit("/", 1)[0], made)
            for attempt in range(3):
                try:
                    with p.open("rb") as src:
                        f.storbinary(f"STOR {rel}", src, blocksize=1 << 20)
                    break
                except ftplib.all_errors as e:
                    print(f"retry {rel}: {e}", flush=True)
                    try:
                        f.close()
                    except Exception:
                        pass
                    f = connect(host, port)
            got = remote_size(f, rel)
            if got != size:
                sys.exit(f"size mismatch {rel}: local {size}, card {got}")
            sent += 1
        done += size
        if (sent + skipped) % 25 == 0:
            print(f"{sent + skipped}/{len(files)}  {done / 2**20:.0f}/{total / 2**20:.0f} MiB", flush=True)
    f.quit()
    print(f"done: {sent} sent, {skipped} already there", flush=True)


if __name__ == "__main__":
    main()
