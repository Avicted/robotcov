#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Victor Anderssén
# Tests `make clean`: every generated path is gone afterwards, and a file that is not generated
# is still there. Runs in a throwaway copy of the Makefile(s), so the working tree is untouched.
set -uo pipefail

root=$(cd "$(dirname "$0")/.." && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cp "$root"/Makefile* "$work"/
cd "$work" || exit 1

# The generated set, written out by hand rather than read from the Makefile.
generated=(
	.mypy_cache .ruff_cache .pytest_cache .coverage .coverage.host.1234 .coverage-robot
	.coverage-robot.host.1234 htmlcov htmlcov-robot htmlcov-robot-python coverage.xml
	coverage-robot.xml robotcov.xml robotcov.json .robotcov .robotcov-parallel .robotcov-battle
	results results-parallel results-battle dist .pabotsuitenames sbom.cdx.json
)
kept=(README.md src/keep.py)

mkdir -p src
for path in "${generated[@]}"; do
	case "$path" in
	*cache | htmlcov* | .robotcov* | results* | dist) mkdir -p "$path" && touch "$path/x" ;;
	*) touch "$path" ;;
	esac
done
for path in "${kept[@]}"; do touch "$path"; done

make -s clean >/dev/null || { echo "FAIL make clean exited non-zero"; exit 1; }

fail=0
for path in "${generated[@]}"; do
	[ -e "$path" ] && { echo "FAIL still there: $path"; fail=1; }
done
for path in "${kept[@]}"; do
	[ -e "$path" ] || { echo "FAIL removed a file that is not generated: $path"; fail=1; }
done
[ $fail = 0 ] && echo "ok   make clean removes exactly the generated paths"
exit $fail
