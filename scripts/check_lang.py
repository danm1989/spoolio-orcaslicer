#!/usr/bin/env python3
"""Check the translation files in lang/ against lang/en.json.

Errors (exit 1): a file that isn't a JSON object of strings, or a translation whose
{name} parts differ from its English text. Missing and unknown keys are listed only.

    python scripts/check_lang.py
"""

import json
import re
import sys
from pathlib import Path

LANG = Path(__file__).resolve().parent.parent / "lang"
PART = re.compile(r"\{(\w+)\}")


def load(f):
    data = json.loads(f.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("not a JSON object")
    bad = [k for k, v in data.items() if k != "_meta" and not isinstance(v, str)]
    if bad:
        raise ValueError(f"not text: {bad[:3]}")
    return {k: v for k, v in data.items() if k != "_meta"}


def main():
    errors = 0
    en = load(LANG / "en.json")
    for f in sorted(LANG.glob("*.json")):
        if f.stem == "en":
            continue
        try:
            m = load(f)
        except ValueError as exc:
            print(f"error: {f.name}: {exc}")
            errors += 1
            continue
        for k, v in m.items():
            if v and sorted(PART.findall(k)) != sorted(PART.findall(v)):
                print(f"error: {f.name}: {{}} parts differ in {k!r}")
                errors += 1
        done = [k for k in en if m.get(k)]
        extra = [k for k in m if k not in en]
        print(f"{f.name}: {len(done)} of {len(en)} translated")
        for k in [k for k in en if not m.get(k)]:
            print(f"  missing: {k}")
        for k in extra:
            print(f"  not used: {k}")
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
