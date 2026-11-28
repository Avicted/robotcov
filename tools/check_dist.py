# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Victor Anderssén
"""Fail unless the built wheel and sdist ship exactly what they should, and nothing else.

PyPI uploads cannot be replaced, so a stray file (a cache, an editor's notes, a secret that
happened to sit in the tree) must stop the build, not be noticed afterwards: every file is
checked against an allowlist.
"""

import sys
import tarfile
import zipfile
from pathlib import Path

# The files at the root of the sdist (after its robotcov-X.Y.Z/ directory), and its directories.
SDIST_FILES = {
    "PKG-INFO",
    "pyproject.toml",
    "LICENSE",
    "README.md",
    "CHANGELOG.md",
    ".gitignore",  # hatchling always adds it
}
SDIST_DIRS = ("src/robotcov/",)
WHEEL_DIRS = ("robotcov/", "robotcov-")  # the package, and robotcov-X.Y.Z.dist-info/

# What a redistributor and a typed-package user need.
WHEEL_REQUIRED = ("robotcov/py.typed", "robotcov/listener.py")
SDIST_REQUIRED = ("LICENSE", "pyproject.toml", "src/robotcov/py.typed")
WHEEL_LICENSE = "dist-info/licenses/LICENSE"


def _sdist_name(name: str) -> str:
    """``robotcov-0.1.0/src/x.py`` -> ``src/x.py``."""
    return name.partition("/")[2]


def _bytecode(name: str) -> bool:
    return "__pycache__" in name or name.endswith(".pyc")


def problems(wheel: list[str], sdist: list[str]) -> list[str]:
    found = []
    found += [f"wheel ships {n}" for n in wheel if not n.startswith(WHEEL_DIRS) or _bytecode(n)]
    for name in map(_sdist_name, sdist):
        listed = name in SDIST_FILES or name.startswith(SDIST_DIRS)
        if not listed or _bytecode(name):
            found.append(f"sdist ships {name}")
    found += [f"wheel lacks {need}" for need in WHEEL_REQUIRED if need not in wheel]
    if not any(n.endswith(WHEEL_LICENSE) for n in wheel):
        found.append(f"wheel lacks {WHEEL_LICENSE}")
    names = {_sdist_name(n) for n in sdist}
    found += [f"sdist lacks {need}" for need in SDIST_REQUIRED if need not in names]
    return found


def main(dist: Path) -> int:
    wheels, sdists = sorted(dist.glob("*.whl")), sorted(dist.glob("*.tar.gz"))
    if len(wheels) != 1 or len(sdists) != 1:
        print(f"check_dist: want one wheel and one sdist in {dist}, got {wheels} {sdists}")
        return 1
    # Files only: a directory entry says nothing about what is inside it.
    with zipfile.ZipFile(wheels[0]) as z:
        wheel = [n for n in z.namelist() if not n.endswith("/")]
    with tarfile.open(sdists[0]) as t:
        sdist = [m.name for m in t.getmembers() if m.isfile()]
    found = problems(wheel, sdist)
    for p in found:
        print("check_dist:", p)
    return 1 if found else 0


if __name__ == "__main__":
    raise SystemExit(main(Path(sys.argv[1])))
