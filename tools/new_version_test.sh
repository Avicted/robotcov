#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Victor Anderssén
# Tests `make new-version` end to end in a throwaway git repository: the edits, the commit, the
# annotated tag, and every refusal (no argument, dirty tree, wrong branch, no notes). The gate
# and `uv lock` are replaced by `true` (GATE=, LOCK=): they need the network and the image.
set -uo pipefail

root=$(cd "$(dirname "$0")/.." && pwd)
work=$(mktemp -d)
log=$(mktemp)
trap 'rm -rf "$work" "$log"' EXIT
cd "$work" || exit 1

mkdir -p src/robotcov tools
cp "$root"/Makefile* .
cp "$root"/tools/release.py "$root"/tools/new_version.sh tools/
printf '[project]\nversion = "0.0.0"\n' >pyproject.toml
printf '__version__ = "0.0.0"\n' >src/robotcov/__init__.py
printf 'lock\n' >uv.lock
printf 'pip install git+https://github.com/o/robotcov@v0.0.0\n' >README.md
printf '# Changelog\n\n## [Unreleased]\n\n### Added\n- First.\n' >CHANGELOG.md
git init -q -b master . && git config user.name t && git config user.email t@example.com
git add -A && git commit -q -m "chore: start"

fail=0
ok() { echo "ok   $1"; }
bad() { echo "FAIL $1"; fail=1; }
check() { # description, then a command that must succeed
	local what=$1
	shift
	if "$@"; then ok "$what"; else bad "$what"; fi
}
nv() { make -s new-version "$@" GATE=true LOCK=true >"$log" 2>&1; }
expect() { # description, expected status, then the new-version arguments
	local what=$1 want=$2
	shift 2
	nv "$@"
	local got=$?
	if { [ "$want" = ok ] && [ $got = 0 ]; } || { [ "$want" = refuse ] && [ $got != 0 ]; }; then
		ok "$what"
	else
		bad "$what (exit $got)"
		sed 's/^/       | /' "$log"
	fi
}

expect "no argument is refused" refuse
expect "an unknown word is refused" refuse huge
expect "two words are refused" refuse minor patch
check "refusals tagged nothing" test -z "$(git tag)"

touch dirt
expect "a dirty tree is refused" refuse minor
rm dirt
git checkout -q -b other
expect "a branch other than master is refused" refuse minor
git checkout -q master

expect "the first minor release" ok minor
check "tag v0.1.0" test "$(git tag)" = v0.1.0
check "the tag is annotated" test "$(git cat-file -t v0.1.0)" = tag
check "commit subject" test "$(git log -1 --format=%s)" = "chore(release): v0.1.0"
check "pyproject version" grep -q 'version = "0.1.0"' pyproject.toml
check "__version__" grep -q '__version__ = "0.1.0"' src/robotcov/__init__.py
check "CHANGELOG cut" grep -q '^## \[0.1.0\] - [0-9-]*$' CHANGELOG.md
check "README install tag" grep -q 'robotcov@v0.1.0$' README.md
check "README is in the release commit" sh -c 'git show --name-only --format= HEAD | grep -qx README.md'
check "everything is committed" test -z "$(git status --porcelain)"

expect "a release without notes is refused" refuse patch
check "a refused release changed nothing" test -z "$(git status --porcelain)"
check "...and tagged nothing more" test "$(git tag)" = v0.1.0

printf '\n### Fixed\n- Second.\n' >>CHANGELOG.md
python3 - <<'PY'
import re, pathlib
p = pathlib.Path("CHANGELOG.md")
t = p.read_text()
# the new entry belongs under [Unreleased], i.e. before the 0.1.0 heading
tail = "\n### Fixed\n- Second.\n"
t = t.removesuffix(tail).replace("## [Unreleased]\n", "## [Unreleased]\n" + tail.lstrip("\n"), 1)
p.write_text(t)
PY
git commit -qam "docs: a note"
expect "a patch release after a note" ok patch
check "tag v0.1.1" test "$(git tag | sort | tr '\n' ' ')" = "v0.1.0 v0.1.1 "
check "version 0.1.1" grep -q 'version = "0.1.1"' pyproject.toml
check "README install tag follows" grep -q 'robotcov@v0.1.1$' README.md

expect "a major release after another note" refuse major
[ $fail = 0 ] && echo "ok   make new-version"
exit $fail
