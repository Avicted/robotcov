#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Victor Anderssén
# `make new-version <major|minor|patch>`: edits the version files and CHANGELOG, locks, runs the
# gate, then commits and tags. It never pushes: pushing the tag is what publishes the release
# (.github/workflows/release.yml). Runs on the host, where git and the prek hooks are.
#
# From the Makefile, in the environment: IN_IMAGE (the prefix that runs a command in the
# development image, empty inside it), LOCK and GATE (the commands run before the commit).
set -euo pipefail

bump=${1:?usage: new_version.sh <major|minor|patch>}

fail() {
	echo "release: $*" >&2
	exit 1
}

# IN_IMAGE holds shell syntax ($(id -u) and quotes), so it is evaluated, with the arguments
# passed through as "$@" rather than spliced into the string.
in_image() { eval "${IN_IMAGE:-}"' "$@"'; }

[ "$(git rev-parse --abbrev-ref HEAD)" = master ] || fail "not on master"
[ -z "$(git status --porcelain)" ] || fail "the working tree is not clean"

mapfile -t tags < <(git tag --list 'v*')
base=$(in_image python tools/release.py latest "${tags[@]}")
version=$(in_image python tools/release.py bump "$bump" --base "$base")
tag=v$version

{ eval "$LOCK" && eval "$GATE"; } ||
	fail "$tag failed; the edits are left in the tree (git checkout . undoes them)"

git add pyproject.toml src/robotcov/__init__.py README.md CHANGELOG.md uv.lock
git commit -q -m "chore(release): $tag"
git tag -a "$tag" -m "robotcov $version"
echo "release: $tag is committed and tagged here. To publish it:"
echo "  git push origin master $tag"
