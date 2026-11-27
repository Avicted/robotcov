# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Victor Anderssén
"""Fail unless the built wheel and sdist ship the license text a redistributor must keep."""

import sys
import tarfile
import zipfile
from pathlib import Path

REQUIRED = ("LICENSE",)


def main(dist: Path) -> int:
    wheels, sdists = sorted(dist.glob("*.whl")), sorted(dist.glob("*.tar.gz"))
    if len(wheels) != 1 or len(sdists) != 1:
        print(f"check_dist: want one wheel and one sdist in {dist}, got {wheels} {sdists}")
        return 1
    with zipfile.ZipFile(wheels[0]) as z:
        wheel = z.namelist()
    with tarfile.open(sdists[0]) as t:
        sdist = t.getnames()
    problems = [
        f"{what} lacks {need}"
        for what, names, needs in (
            ("wheel", wheel, (*REQUIRED, "robotcov/py.typed", "robotcov/listener.py")),
            ("sdist", sdist, (*REQUIRED, "src/robotcov/py.typed", "pyproject.toml")),
        )
        for need in needs
        if not any(n.endswith("/" + need) or n == need for n in names)
    ]
    for p in problems:
        print("check_dist:", p)
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main(Path(sys.argv[1])))
