#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Victor Anderssén
# Runs the example suite on two pabot processes and checks that the combined Robot coverage is
# identical to the serial run's. The serial data (.robotcov) comes from `make example-run`.
set -euo pipefail

parallel() { robotcov --data-dir .robotcov-parallel "$@"; }

parallel run --runner "python -m pabot.pabot --processes 2 --no-pabotlib" \
	-- --outputdir results-parallel --quiet example/tests >/dev/null
parallel combine
parallel report --format json --json-file results-parallel/robotcov.json >/dev/null
robotcov --data-dir .robotcov report --format json --json-file results/robotcov.json >/dev/null
cmp results/robotcov.json results-parallel/robotcov.json
echo "parallel == serial"
