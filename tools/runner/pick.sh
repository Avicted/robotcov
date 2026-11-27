#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Victor Anderssén
# Chooses the `runs-on` of the CI jobs and prints it as JSON: the runner on the maintainer's PC
# only for trusted triggers, only when it is online and idle; GitHub-hosted otherwise.
#
# Trusted: a push to master, or a pull request from a branch of this same repository by someone
# other than Dependabot. A pull request from a fork never is: it runs code the maintainer has not
# reviewed. Without GH_TOKEN, or if the API call fails, the answer is hosted: CI never waits for
# a PC, and never reaches for it by accident.
#
# Environment: EVENT_NAME REF REPO HEAD_REPO ACTOR GH_TOKEN RUNNER_LABEL (default avic-pc)
set -euo pipefail

hosted='["ubuntu-latest"]'
label=${RUNNER_LABEL:-avic-pc}
self='["self-hosted","linux","x64","'"$label"'"]'

trusted=false
case "${EVENT_NAME:-}" in
push) [ "${REF:-}" = refs/heads/master ] && trusted=true ;;
pull_request)
	[ "${HEAD_REPO:-}" = "${REPO:-x}" ] && [ "${ACTOR:-}" != "dependabot[bot]" ] && trusted=true
	;;
esac

if [ "$trusted" = true ] && [ -n "${GH_TOKEN:-}" ]; then
	idle=$(gh api "repos/$REPO/actions/runners" --jq \
		"[.runners[] | select(.status == \"online\" and .busy == false and ([.labels[].name] | index(\"$label\")))] | length" \
		2>/dev/null || echo 0)
	if [ "${idle:-0}" -gt 0 ]; then
		echo "$self"
		exit 0
	fi
fi
echo "$hosted"
