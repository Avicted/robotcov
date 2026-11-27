#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Victor Anderssén
# The GitHub Actions runner on this machine, as a systemd *user* service (no sudo).
# CI (.github/workflows/ci.yml) prefers it when it is online and falls back to GitHub-hosted
# runners when it is not, so stopping it is always safe.
#
# Usage: tools/runner/runner.sh <install|start|stop|status|remove>
#   REPO=owner/name   the repository (default: the one `gh` resolves for this directory)
#   RUNNER_NAME       also the label CI looks for (default avic-pc, see ci.yml)
set -euo pipefail

# Pinned, and verified against the sha256 GitHub publishes for the release asset.
VERSION=2.338.2
SHA256=baebf204307bac6193480852732f0aba2ae97b6c5597c244f4d5558390147c40

NAME=${RUNNER_NAME:-avic-pc}
REPO=${REPO:-$(gh repo view --json nameWithOwner --jq .nameWithOwner)}
DIR=$HOME/.local/share/github-runner/${REPO//\//_}
UNIT=github-runner-${REPO//\//_}.service
UNIT_FILE=$HOME/.config/systemd/user/$UNIT

token() { gh api -X POST "repos/$REPO/actions/runners/$1-token" --jq .token; }

install() {
	command -v docker >/dev/null || { echo "runner: docker is needed (CI runs everything in the dev image)" >&2; exit 1; }
	docker info >/dev/null 2>&1 || { echo "runner: your user cannot reach the docker daemon (docker group?)" >&2; exit 1; }
	if [ ! -x "$DIR/run.sh" ]; then
		mkdir -p "$DIR"
		tmp=$(mktemp -d)
		trap 'rm -rf "$tmp"' EXIT
		tarball=actions-runner-linux-x64-$VERSION.tar.gz
		curl -fsSL -o "$tmp/$tarball" "https://github.com/actions/runner/releases/download/v$VERSION/$tarball"
		echo "$SHA256  $tmp/$tarball" | sha256sum -c -
		tar xzf "$tmp/$tarball" -C "$DIR"
	fi
	if [ ! -f "$DIR/.runner" ]; then
		(cd "$DIR" && ./config.sh --unattended --replace --name "$NAME" --labels "$NAME" \
			--url "https://github.com/$REPO" --token "$(token registration)" --work _work)
	fi
	mkdir -p "$(dirname "$UNIT_FILE")"
	cat >"$UNIT_FILE" <<EOF
[Unit]
Description=GitHub Actions runner for $REPO
After=network-online.target docker.service

[Service]
WorkingDirectory=$DIR
ExecStart=$DIR/run.sh
Restart=always
RestartSec=10
# Lets a running job finish on stop; the runner then exits by itself.
KillSignal=SIGINT
TimeoutStopSec=5min

[Install]
WantedBy=default.target
EOF
	systemctl --user daemon-reload
	systemctl --user enable --now "$UNIT"
	echo "runner: $NAME is registered for $REPO and running."
	echo "runner: to keep it running when you are logged out, once: loginctl enable-linger $USER"
}

status() {
	echo "service: $(systemctl --user is-active "$UNIT" 2>/dev/null || true)"
	gh api "repos/$REPO/actions/runners" \
		--jq '.runners[] | "github:  \(.name)  \(.status)  busy=\(.busy)  labels=\([.labels[].name] | join(","))"'
}

remove() {
	systemctl --user disable --now "$UNIT" 2>/dev/null || true
	rm -f "$UNIT_FILE"
	systemctl --user daemon-reload
	if [ -f "$DIR/.runner" ]; then
		(cd "$DIR" && ./config.sh remove --token "$(token remove)")
	fi
	rm -rf "$DIR"
	echo "runner: removed. CI now runs on GitHub-hosted runners."
}

case "${1:-}" in
install) install ;;
start) systemctl --user start "$UNIT" ;;
stop) systemctl --user stop "$UNIT" ;;
status) status ;;
remove) remove ;;
*) echo "usage: $0 <install|start|stop|status|remove>" >&2; exit 2 ;;
esac
