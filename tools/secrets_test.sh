#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Victor Anderssén
# Tests .gitleaks.toml: a secret under .cache/ is ignored, a secret anywhere else is still found.
# The fake key is made up at run time, so no secret-shaped text is ever committed. A control scan
# without the config proves the planted key is one gitleaks reports, so "ignored" is not vacuous.
set -uo pipefail

root=$(cd "$(dirname "$0")/.." && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

# An AWS access key id: AKIA and 16 characters of A-Z2-7 (what the aws-access-token rule matches).
suffix=$(LC_ALL=C tr -dc 'A-Z2-7' </dev/urandom | head -c 16)
[ "${#suffix}" = 16 ] || { echo "FAIL could not make a fake key"; exit 1; }
key="AKIA$suffix"

# plant DIR [CONFIG]: DIR/.cache/leak.txt holds the key; with CONFIG, the config sits in DIR too.
plant() {
	mkdir -p "$1/.cache"
	echo "aws_access_key_id = $key" >"$1/.cache/leak.txt"
	[ -z "${2:-}" ] || cp "$2" "$1/.gitleaks.toml"
}

# scan DIR: the exit status of gitleaks, its output kept for a failure message. Scans "." from
# inside DIR, as make secrets does: the allowlist paths are relative to what is scanned.
scan() { (cd "$1" && gitleaks dir --redact --no-banner .) >"$work/out.txt" 2>&1; }

fail=0
expect() { # expect WANT DESCRIPTION: WANT is "clean" or "found", the result of the last scan
	local got=found
	[ "$status" = 0 ] && got=clean
	if [ "$got" = "$1" ]; then
		echo "ok   $2"
	else
		echo "FAIL $2 (wanted $1, gitleaks exited $status)"
		sed 's/^/     /' "$work/out.txt"
		fail=1
	fi
}

plant "$work/control"
scan "$work/control"
status=$?
expect found "control: without the config, a key under .cache/ is reported"

plant "$work/cache" "$root/.gitleaks.toml"
scan "$work/cache"
status=$?
expect clean "with the config, a key under .cache/ is ignored"

plant "$work/root" "$root/.gitleaks.toml"
echo "aws_access_key_id = $key" >"$work/root/leak.txt"
scan "$work/root"
status=$?
expect found "with the config, the same key outside .cache/ is reported"

mkdir -p "$work/near/not.cache"
cp "$root/.gitleaks.toml" "$work/near/"
echo "aws_access_key_id = $key" >"$work/near/not.cache/leak.txt"
scan "$work/near"
status=$?
expect found "with the config, a directory merely ending in .cache is reported"

exit $fail
