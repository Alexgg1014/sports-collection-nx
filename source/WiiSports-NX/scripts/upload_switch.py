#!/usr/bin/env python3
"""Upload out-switch/SD over FTP, skipping files already there with the right size."""
import ftplib
import sys
import time
from pathlib import Path

SD = Path(__file__).resolve().parent.parent / "out-switch/SD"
HOST, PORT = sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 5000


def connect():
    ftp = ftplib.FTP()
    ftp.connect(HOST, PORT, timeout=60)
    ftp.login()
    ftp.voidcmd("TYPE I")
    return ftp


def ensure_dir(ftp, path, made=set()):
    parts = path.split("/")
    for i in range(1, len(parts) + 1):
        d = "/" + "/".join(parts[:i])
        if d not in made:
            try:
                ftp.mkd(d)
            except ftplib.error_perm:
                pass
            made.add(d)


def remote_size(ftp, path):
    try:
        return ftp.size("/" + path)
    except ftplib.all_errors:
        return None


files = sorted(f for f in SD.rglob("*") if f.is_file())
ftp = connect()
done = 0
for f in files:
    rel = f.relative_to(SD).as_posix()
    size = f.stat().st_size
    for attempt in range(6):
        try:
            # Two builds can have the same size, so the NRO always goes up.
            if f.suffix == ".nro" or remote_size(ftp, rel) != size:
                ensure_dir(ftp, rel.rsplit("/", 1)[0])
                with f.open("rb") as src:
                    ftp.storbinary("STOR /" + rel, src, 1 << 18)
                if remote_size(ftp, rel) != size:
                    raise ftplib.Error("size mismatch")
            break
        except (OSError, EOFError, ftplib.all_errors) as e:
            print("retry", rel, e, flush=True)
            time.sleep(3)
            try:
                ftp.close()
            except OSError:
                pass
            ftp = connect()
    else:
        sys.exit(f"could not upload {rel}")
    done += 1
    if done % 20 == 0 or done == len(files):
        print(f"{done}/{len(files)}", flush=True)
print("UPLOAD_OK")
