#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Victor Anderssén
# Tests tools/runner/pick.sh with a stub `gh`, over the triggers it must and must not trust.
set -uo pipefail

here=$(cd "$(dirname "$0")" && pwd)
stub=$(mktemp -d)
trap 'rm -rf "$stub"' EXIT
cat >"$stub/gh" <<'STUB'
#!/bin/sh
# STUB_GH: a number to print, or "fail"
[ "$STUB_GH" = fail ] && exit 1
echo "$STUB_GH"
STUB
chmod +x "$stub/gh"

fail=0
# expect <hosted|self> <description> VAR=value...
expect() {
	want=$1 desc=$2
	shift 2
	got=$(env -i PATH="$stub:$PATH" REPO=o/r RUNNER_LABEL=avic-pc "$@" "$here/pick.sh")
	case "$want:$got" in
	hosted:'["ubuntu-latest"]' | self:'["self-hosted","linux","x64","avic-pc"]') echo "ok   $desc" ;;
	*)
		echo "FAIL $desc: wanted $want, got $got"
		fail=1
		;;
	esac
}

expect self   "push to master, runner idle"            EVENT_NAME=push REF=refs/heads/master GH_TOKEN=t STUB_GH=1
expect hosted "push to master, runner busy or offline" EVENT_NAME=push REF=refs/heads/master GH_TOKEN=t STUB_GH=0
expect hosted "push to master, no token"               EVENT_NAME=push REF=refs/heads/master STUB_GH=1
expect hosted "push to master, API call fails"         EVENT_NAME=push REF=refs/heads/master GH_TOKEN=t STUB_GH=fail
expect hosted "push to another branch"                 EVENT_NAME=push REF=refs/heads/topic GH_TOKEN=t STUB_GH=1
expect self   "PR from a branch of this repository"    EVENT_NAME=pull_request HEAD_REPO=o/r ACTOR=me GH_TOKEN=t STUB_GH=1
expect hosted "PR from a fork"                         EVENT_NAME=pull_request HEAD_REPO=evil/r ACTOR=evil GH_TOKEN=t STUB_GH=1
expect hosted "PR from Dependabot"                     EVENT_NAME=pull_request HEAD_REPO=o/r 'ACTOR=dependabot[bot]' GH_TOKEN=t STUB_GH=1
expect hosted "manual run (workflow_dispatch)"         EVENT_NAME=workflow_dispatch REF=refs/heads/master GH_TOKEN=t STUB_GH=1
expect hosted "no event at all"                        GH_TOKEN=t STUB_GH=1
exit $fail
