#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Victor Anderssén
# Battle test: robotcov against Robot Framework's own acceptance tests (atest/), a large code base
# that uses every syntax construct. Needs the network (one shallow clone, cached in .cache/).
#
#   tools/battle_test.sh [SUITE]     SUITE: a path in the clone, e.g. atest/robot/running (default all)
#
# 1. the model survives every .robot and .resource file in atest/, test data included
# 2. atest runs twice, without and with the listener: no test changes status
# 3. what the listener recorded is a subset of what the model has
# 4. every report format is written
# Wall times of both runs are printed; they are not gated.
set -euo pipefail

TAG=v7.5.1
SHA=327ad2d38b0d468f03dbca97c7607b6b923730e0 # the commit of $TAG, so a moved tag is caught
CLONE=.cache/battle/robotframework
OUT=$PWD/results-battle
DATA=$PWD/.robotcov-battle
SUITE=${1:-}

if [ "$(git -C "$CLONE" rev-parse HEAD 2>/dev/null || true)" != "$SHA" ]; then
	rm -rf "$CLONE"
	git clone --quiet --depth 1 --branch "$TAG" https://github.com/robotframework/robotframework "$CLONE"
	[ "$(git -C "$CLONE" rev-parse HEAD)" = "$SHA" ] || { echo "battle: $TAG is not $SHA" >&2; exit 1; }
fi
ATEST=$PWD/$CLONE/atest
rm -rf "$OUT" "$DATA"
mkdir -p "$OUT"

# atest/run.py excludes `no-ci` itself, unless it is given a suite.
suite=()
[ -z "$SUITE" ] || suite=(--exclude no-ci "$PWD/$CLONE/$SUITE")
[ -z "$SUITE" ] || [ -e "${suite[2]}" ] || { echo "battle: no such suite: $SUITE" >&2; exit 1; }

# Failing tests are normal (Robot's own suite on a newer Python); 251 and up is a run that broke.
# It runs from the root of the clone: the suite opens doc/schema/*.xsd relative to it.
atest() {
	local name=$1 rc=0
	shift
	SECONDS=0
	(cd "$PWD/$CLONE" && "$@") >"$OUT/$name.log" 2>&1 || rc=$?
	echo "$name: $SECONDS s, robot exit $rc (log: $OUT/$name.log)"
	[ "$rc" -lt 251 ] || { tail -20 "$OUT/$name.log" >&2; exit 1; }
}

echo "== 1. model"
python tools/battle_check.py models "$ATEST"

echo "== 2. atest without and with the listener"
atest plain python "$ATEST/run.py" -d "$OUT/plain" "${suite[@]}"
atest listened robotcov --data-dir "$DATA" run --runner "python $ATEST/run.py" \
	-- -d "$OUT/listened" "${suite[@]}"
python tools/battle_check.py verdicts "$OUT/plain/output.xml" "$OUT/listened/output.xml"

echo "== 3. data is a subset of the model"
robotcov --data-dir "$DATA" combine
python tools/battle_check.py subset "$DATA" "$ATEST/robot" "$ATEST/resources"

echo "== 4. reports"
robotcov --data-dir "$DATA" report --include-tests --fail-under 0 \
	--source "$ATEST/robot" --source "$ATEST/resources" \
	--format term --format html --format xml --format json \
	--html-dir "$OUT/html" --xml-file "$OUT/robotcov.xml" --json-file "$OUT/robotcov.json" \
	>"$OUT/report.txt"
python -I -c 'import sys, xml.etree.ElementTree as ET; ET.parse(sys.argv[1])' "$OUT/robotcov.xml"
grep -m1 '^TOTAL' "$OUT/report.txt"
echo "battle test passed"
