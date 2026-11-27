#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Victor Anderssén
# Runs the prek (pre-commit) hooks of one git stage inside the development image, so the
# host needs only docker, or directly when already in a container (ROBOTCOV_IN_CONTAINER=1).
# Installed by `make hooks` (core.hooksPath).
# Usage: tools/git-hooks/run.sh <pre-commit|commit-msg|pre-push> [args git passes to the hook]
set -eu

stage=$1
shift

root=$(git rev-parse --show-toplevel)
cd "$root"

case "$stage" in
commit-msg) set -- --hook-stage commit-msg --commit-msg-filename "$1" ;;
pre-push) set -- --hook-stage pre-push --all-files ;; # git passes remote name and url: not files
*) set -- --hook-stage "$stage" ;;
esac

if [ -n "${ROBOTCOV_IN_CONTAINER:-}" ]; then
	uv sync --frozen --quiet
	exec prek run --show-diff-on-failure "$@"
fi

image=${DEV_IMAGE:-robotcov-dev}
docker image inspect "$image" >/dev/null 2>&1 \
	|| docker build -q -t "$image" - <docker/Dockerfile.dev >/dev/null
mkdir -p "$root/.cache/home"

# A partial commit (git commit <path>) runs the hooks against a temporary index named by
# GIT_INDEX_FILE; without it prek would see the repo's locked, real index.
index=
if [ -n "${GIT_INDEX_FILE:-}" ]; then
	case "$GIT_INDEX_FILE" in
	"$root"/*) index=/workspace/${GIT_INDEX_FILE#"$root"/} ;;
	*) index=$GIT_INDEX_FILE ;;
	esac
fi

exec docker run --rm --init \
	--user "$(id -u):$(id -g)" -e HOME=/workspace/.cache/home \
	${index:+-e "GIT_INDEX_FILE=$index"} \
	-v "$root:/workspace" -w /workspace \
	"$image" sh -c 'uv sync --frozen --quiet && exec prek run --show-diff-on-failure "$@"' sh "$@"
