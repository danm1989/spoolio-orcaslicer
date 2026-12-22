#!/usr/bin/env python3
"""Print the plugin version, and fail if it doesn't match a release tag.

    python scripts/check_version.py            # version only
    python scripts/check_version.py v0.2.0     # also require the tag to match
"""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CORE = ROOT / "plugin" / "spoolio" / "core.py"


def main(argv):
    found = re.search(r'^PLUGIN_VERSION = "([^"]+)"', CORE.read_text(encoding="utf-8"), re.M)
    if not found:
        sys.exit(f"error: could not find PLUGIN_VERSION in {CORE.relative_to(ROOT)}")
    version = found.group(1)
    if not re.fullmatch(r"\d+\.\d+\.\d+([-.+]?\w+)*", version):
        sys.exit(f"error: {version!r} is not a version number")
    if len(argv) > 1 and argv[1].lstrip("v") != version:
        sys.exit(f"error: tag {argv[1]!r} does not match plugin version {version!r}")
    print(f"version {version} ok")
    return version


if __name__ == "__main__":
    main(sys.argv)
