#!/usr/bin/env python3
"""Build the plugin wheel that Orca Cloud and OrcaSlicer install into dist/.

One pure-Python wheel serves every operating system. It holds the spoolio package
from plugin/spoolio and the translations from lang/.

    python scripts/build.py
"""

import base64
import hashlib
import json
import re
import shutil
import sys
import zipfile
from pathlib import Path

import check_version

ROOT = Path(__file__).resolve().parent.parent
PKG = ROOT / "plugin" / "spoolio"
DIST = ROOT / "dist"
NAME = "Spoolio"
SUMMARY = "A Bambu Lab inspired inventory management overview for OrcaSlicer"
AUTHOR = "Dan J Moore"
STAMP = (2026, 1, 1, 0, 0, 0)


def files():
    for f in sorted(PKG.rglob("*")):
        if f.is_file() and "__pycache__" not in f.parts and f.suffix != ".pyc":
            yield f"spoolio/{f.relative_to(PKG).as_posix()}", f.read_bytes()
    for f in sorted((ROOT / "lang").glob("*.json")):
        try:
            if not isinstance(json.loads(f.read_text(encoding="utf-8")), dict):
                raise ValueError("not a JSON object")
        except ValueError as exc:
            sys.exit(f"error: {f.relative_to(ROOT)} is not valid: {exc}")
        yield f"spoolio/lang/{f.name}", f.read_bytes()


def digest(data):
    return "sha256=" + base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode()


def build():
    version = check_version.main(["build.py"])
    info = f"spoolio-{version}.dist-info"
    meta = {
        f"{info}/METADATA": (
            f"Metadata-Version: 2.1\nName: {NAME}\nVersion: {version}\nSummary: {SUMMARY}\n"
            f"Author: {AUTHOR}\nLicense: PolyForm Shield 1.0.0\nRequires-Python: >=3.12\n"
        ),
        f"{info}/WHEEL": "Wheel-Version: 1.0\nGenerator: scripts/build.py\nRoot-Is-Purelib: true\nTag: py3-none-any\n",
        f"{info}/top_level.txt": "spoolio\n",
    }
    entries = list(files()) + [(k, v.encode()) for k, v in meta.items()]
    entries.append((f"{info}/LICENSE", (ROOT / "LICENSE").read_bytes()))
    record = "".join(f"{n},{digest(d)},{len(d)}\n" for n, d in entries) + f"{info}/RECORD,,\n"
    entries.append((f"{info}/RECORD", record.encode()))
    if DIST.exists():
        shutil.rmtree(DIST)
    DIST.mkdir()
    out = DIST / f"spoolio-{version}-py3-none-any.whl"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for n, d in entries:
            zi = zipfile.ZipInfo(n, STAMP)
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = 0o644 << 16
            z.writestr(zi, d)
    print(f"built {out.relative_to(ROOT)} ({len(entries)} files)")
    return out


if __name__ == "__main__":
    if len(sys.argv) > 1 and not re.fullmatch(r"-h|--help", sys.argv[1]):
        sys.exit("usage: python scripts/build.py")
    build()
