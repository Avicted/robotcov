# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Victor Anderssén
"""The file edits and checks of a release; `make new-version` and `make release` call this.

    release.py latest [TAG ...]            the latest vX.Y.Z of the tags (or nothing)
    release.py bump KIND [--base vX.Y.Z]   edit the version files, the README's install tag
                                           and the CHANGELOG
    release.py check TAG                   TAG, pyproject, __version__, CHANGELOG and the
                                           README's install tag agree
    release.py notes TAG                   the CHANGELOG section of TAG, for the release page

No dependencies: it runs before anything is installed, and in the image.
"""

from __future__ import annotations

import argparse
import datetime
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KINDS = ("major", "minor", "patch")
_TAG = re.compile(r"^v(\d+)\.(\d+)\.(\d+)$")
_VERSION = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")
# The install lines of the README: `pip install git+https://github.com/.../robotcov@vX.Y.Z`.
_README_TAG = re.compile(r"robotcov@v\d+\.\d+\.\d+")


class ReleaseError(Exception):
    pass


def parse(version: str) -> tuple[int, int, int]:
    m = _VERSION.match(version)
    if not m:
        raise ReleaseError(f"not a version X.Y.Z: {version!r}")
    return int(m[1]), int(m[2]), int(m[3])


def bump(version: str, kind: str) -> str:
    major, minor, patch = parse(version)
    if kind == "major":
        return f"{major + 1}.0.0"
    if kind == "minor":
        return f"{major}.{minor + 1}.0"
    if kind == "patch":
        return f"{major}.{minor}.{patch + 1}"
    raise ReleaseError(f"bump kind must be one of {', '.join(KINDS)}, not {kind!r}")


def latest_tag(tags: list[str]) -> str | None:
    """The highest vX.Y.Z by number (so v0.10.0 beats v0.9.0); other tags are ignored."""
    versions = [(parse(t[1:]), t) for t in tags if _TAG.match(t)]
    return max(versions)[1] if versions else None


def _substituted(path: Path, pattern: str, replacement: str, *, several: bool = False) -> str:
    """path's text with pattern replaced; raises unless it matches once (several: at least once)."""
    new, count = re.subn(pattern, replacement, path.read_text(), flags=re.MULTILINE)
    if count < 1 or (count != 1 and not several):
        wanted = "a match" if several else "one match"
        raise ReleaseError(f"{path}: expected {wanted} of {pattern!r}, found {count}")
    return new


def set_version(root: Path, version: str) -> None:
    """Version in pyproject and __version__, and the tag the README installs. All or nothing."""
    edits = {
        root / "pyproject.toml": _substituted(
            root / "pyproject.toml", r'^version = "[^"]*"$', f'version = "{version}"'
        ),
        root / "src/robotcov/__init__.py": _substituted(
            root / "src/robotcov/__init__.py",
            r'^__version__ = "[^"]*"$',
            f'__version__ = "{version}"',
        ),
        root / "README.md": _substituted(
            root / "README.md", _README_TAG.pattern, f"robotcov@v{version}", several=True
        ),
    }
    for path, text in edits.items():
        path.write_text(text)


def read_version(root: Path) -> tuple[str, str]:
    """(pyproject's version, __version__)."""
    found = []
    for path, pattern in (
        (root / "pyproject.toml", r'^version = "([^"]*)"$'),
        (root / "src/robotcov/__init__.py", r'^__version__ = "([^"]*)"$'),
    ):
        m = re.search(pattern, path.read_text(), flags=re.MULTILINE)
        if not m:
            raise ReleaseError(f"{path}: no version found")
        found.append(m[1])
    return found[0], found[1]


def _unreleased(text: str) -> str:
    m = re.search(r"^## \[Unreleased\]\n(.*?)(?=^## \[|\Z)", text, flags=re.MULTILINE | re.DOTALL)
    if not m:
        raise ReleaseError("CHANGELOG.md has no '## [Unreleased]' section")
    return m[1]


def cut_changelog(text: str, version: str, date: str) -> str:
    """Move the Unreleased entries under a dated heading; leave an empty Unreleased on top."""
    if not re.search(r"^\s*[-*] \S", _unreleased(text), flags=re.MULTILINE):
        raise ReleaseError("CHANGELOG.md: nothing under [Unreleased]; a release needs notes")
    if re.search(rf"^## \[{re.escape(version)}\]", text, flags=re.MULTILINE):
        raise ReleaseError(f"CHANGELOG.md already has a section for {version}")
    return text.replace("## [Unreleased]\n", f"## [Unreleased]\n\n## [{version}] - {date}\n", 1)


def notes(text: str, version: str) -> str:
    m = re.search(
        rf"^## \[{re.escape(version)}\] - \d{{4}}-\d{{2}}-\d{{2}}\n(.*?)(?=^## \[|\Z)",
        text,
        flags=re.MULTILINE | re.DOTALL,
    )
    if not m or not m[1].strip():
        raise ReleaseError(f"CHANGELOG.md has no dated, non-empty section for {version}")
    return m[1].strip() + "\n"


def check(root: Path, tag: str) -> str:
    """Raise unless the tag, both version files and the CHANGELOG agree; return the version."""
    if not _TAG.match(tag):
        raise ReleaseError(f"tag must look like vX.Y.Z, not {tag!r}")
    version = tag[1:]
    declared, in_code = read_version(root)
    if declared != version or in_code != version:
        raise ReleaseError(
            f"tag {tag}, but pyproject.toml says {declared} and __version__ says {in_code}"
        )
    notes((root / "CHANGELOG.md").read_text(), version)
    installs = set(_README_TAG.findall((root / "README.md").read_text()))
    if installs != {f"robotcov@{tag}"}:
        named = ", ".join(sorted(installs)) or "no tag"
        raise ReleaseError(f"tag {tag}, but README.md installs {named}")
    return version


def main(argv: list[str] | None = None, root: Path = ROOT) -> int:
    p = argparse.ArgumentParser(prog="release.py", description=__doc__.splitlines()[0])
    p.add_argument("--root", type=Path, default=root, help=argparse.SUPPRESS)
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("latest").add_argument("tags", nargs="*")
    b = sub.add_parser("bump")
    b.add_argument("kind", choices=KINDS)
    b.add_argument("--base", default="", help="the latest tag, empty if there is none")
    b.add_argument("--date", default=None, help="YYYY-MM-DD (default: today)")
    sub.add_parser("check").add_argument("tag")
    sub.add_parser("notes").add_argument("tag")
    args = p.parse_args(argv)
    try:
        if args.command == "latest":
            tag = latest_tag(args.tags)
            print(tag or "")
        elif args.command == "bump":
            base = args.base[1:] if args.base.startswith("v") else args.base
            version = bump(base or "0.0.0", args.kind)
            changelog = args.root / "CHANGELOG.md"
            # Everything that can refuse runs before anything is written.
            date = args.date or datetime.date.today().isoformat()
            cut = cut_changelog(changelog.read_text(), version, date)
            set_version(args.root, version)
            changelog.write_text(cut)
            print(version)
        elif args.command == "check":
            print(check(args.root, args.tag))
        else:
            text = (args.root / "CHANGELOG.md").read_text()
            print(notes(text, args.tag.removeprefix("v")), end="")
    except ReleaseError as e:
        print(f"release: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
