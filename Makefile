# robotcov - single entry point. Run `make` for the menu.
#
# Every target runs in the development image (docker/Dockerfile.dev), so the host
# needs only make and docker, and CI runs exactly what a developer runs. Inside the
# image (ROBOTCOV_IN_CONTAINER=1) the same targets call the tools directly.

SHELL := /bin/bash
.SHELLFLAGS := -eu -o pipefail -c

DEV_IMAGE ?= robotcov-dev
WORKSPACE := /workspace
CACHE     := .cache

BOLD   := \033[1m
YELLOW := \033[33m
CYAN   := \033[36m
GREEN  := \033[32m
RESET  := \033[0m

# -t only when attached to a terminal, so colors work interactively while git hooks
# and CI get plain output. The user is yours: nothing written into the repo is root-owned.
DEV_RUN = docker run --rm --init $$([ -t 1 ] && echo -t) \
	--user "$$(id -u):$$(id -g)" -e HOME=$(WORKSPACE)/$(CACHE)/home \
	-v "$(CURDIR):$(WORKSPACE)" -w $(WORKSPACE) $(DEV_IMAGE)

IN_IMAGE   = $(if $(ROBOTCOV_IN_CONTAINER),,$(DEV_RUN))
NEED_IMAGE = $(if $(ROBOTCOV_IN_CONTAINER),,dev-image)

# The range pre-commit-pr-run and commit-check look at: what a PR from HEAD holds.
FROM_REF ?= origin/master
TO_REF   ?= HEAD

# prek --all-files sees only tracked files: pass tracked and untracked-but-not-ignored
# files explicitly, so a new file is checked before its first commit. NUL-separated.
ALL_FILES := git ls-files -z -co --exclude-standard

.DEFAULT_GOAL := help

# The example targets share data directories (.robotcov, .coverage-robot*).
.NOTPARALLEL:

##@ Setup

# CI builds the image with a layer cache first and passes IMAGE_BUILD= to skip this.
IMAGE_BUILD ?= 1

.PHONY: dev-image
dev-image: ## Build the development image (docker/Dockerfile.dev)
	@mkdir -p $(CACHE)/home
	$(if $(IMAGE_BUILD),docker build -q -t $(DEV_IMAGE) - < docker/Dockerfile.dev >/dev/null)

.PHONY: sync
sync: $(NEED_IMAGE) ## Install the locked Python environment into .cache/venv
	$(IN_IMAGE) uv sync --frozen --quiet

.PHONY: lock
lock: $(NEED_IMAGE) ## Update uv.lock after changing dependencies in pyproject.toml
	$(IN_IMAGE) uv lock

.PHONY: shell
shell: dev-image sync ## Interactive shell in the development image
	docker run --rm --init -it --user "$$(id -u):$$(id -g)" -e HOME=$(WORKSPACE)/$(CACHE)/home \
		-v "$(CURDIR):$(WORKSPACE)" -w $(WORKSPACE) $(DEV_IMAGE) bash

.PHONY: hooks
hooks: $(NEED_IMAGE) ## Run the prek hooks in Docker on every commit, commit message (Conventional Commits) and push
	git config core.hooksPath tools/git-hooks
	@printf '$(GREEN)Hooks installed$(RESET) (tools/git-hooks). Remove with: make unhook\n'

.PHONY: unhook
unhook: ## Remove the git hooks
	git config --unset core.hooksPath || true

##@ Test (start with `make test`; `make check` is the CI gate; `make test-all` is everything)

# The example suite (example/) is robotcov's own test bed: its Robot files are measured by
# robotcov and its Python library by coverage.py (example/coveragerc), in one run.
ROBOT_COV := env COVERAGE_RCFILE=example/coveragerc robotcov

.PHONY: test
test: test-unit test-example ## FAST, run while developing: unit tests, then the example suite with its coverage gates

.PHONY: test-unit
test-unit: sync ## Unit tests of robotcov (pytest under coverage.py, fails below 90%), the runner-selection test and make clean
	$(IN_IMAGE) coverage run -m pytest -q
	$(IN_IMAGE) coverage report
	$(IN_IMAGE) tools/runner/pick_test.sh
	$(IN_IMAGE) tools/make_clean_test.sh

# The run itself, no verdict: the data that test-example, test-parallel and coverage read.
.PHONY: example-run
example-run: sync
	$(IN_IMAGE) $(ROBOT_COV) run --python -- --outputdir results --quiet example/tests

.PHONY: test-example
test-example: example-run ## The example suite under robotcov --python; fails below fail_under (Robot 70%, Python 65%)
	$(IN_IMAGE) robotcov report
	$(IN_IMAGE) sh -c 'export COVERAGE_RCFILE=example/coveragerc; \
		coverage combine --quiet && coverage report >/dev/null'

# Same suite on two pabot processes; the combined Robot coverage must equal the serial run's.
.PHONY: test-parallel
test-parallel: example-run ## SLOWER: the example under pabot; its combined coverage must equal the serial run's
	$(IN_IMAGE) sh -c '\
		robotcov --data-dir .robotcov-parallel run --runner "python -m pabot.pabot --processes 2 --no-pabotlib" \
			-- --outputdir results-parallel --quiet example/tests >/dev/null && \
		robotcov --data-dir .robotcov-parallel combine && \
		robotcov --data-dir .robotcov-parallel report --format json --json-file results-parallel/robotcov.json >/dev/null && \
		robotcov --data-dir .robotcov report --format json --json-file results/robotcov.json >/dev/null && \
		cmp results/robotcov.json results-parallel/robotcov.json && echo "parallel == serial"'

# Robot x Python cells the unit tests must pass on: the oldest and newest Robot on the oldest
# and newest Python, the releases in between on one Python. The supported range in
# pyproject.toml and the README is whatever passes here.
MATRIX := 7.0.1:3.11 7.0.1:3.14 7.1.1:3.13 7.2.2:3.13 7.3.2:3.12 7.3.2:3.13 7.4.2:3.13 7.5.1:3.11 7.5.1:3.14

# One cell: make test-cell RF=7.2.2 PY=3.13. Isolated: the project and a pinned Robot in a
# throwaway environment, so nothing of the locked dev environment leaks in.
.PHONY: test-cell
test-cell: $(NEED_IMAGE) ## Unit tests on ONE Robot x Python pair: make test-cell RF=7.2.2 PY=3.13
	@test -n "$(RF)" -a -n "$(PY)" || { echo "test-cell: give RF= and PY=, e.g. make test-cell RF=7.2.2 PY=3.13"; exit 1; }
	$(IN_IMAGE) uv run --isolated --no-dev --python $(PY) --with robotframework==$(RF) --with pytest \
		pytest -q -p no:cacheprovider

.PHONY: test-matrix
test-matrix: $(NEED_IMAGE) ## SLOW (downloads Pythons): unit tests on every Robot x Python pair of MATRIX
	@for cell in $(MATRIX); do \
		echo "== Robot $${cell%%:*} / Python $${cell##*:}"; \
		$(MAKE) --no-print-directory test-cell RF=$${cell%%:*} PY=$${cell##*:} IMAGE_BUILD= || exit 1; \
	done

.PHONY: test-all
test-all: test test-parallel test-matrix ## EVERYTHING that tests: test, test-parallel, test-matrix (no lint, audits or build: see check)

##@ Coverage

.PHONY: coverage
coverage: example-run ## Reports of the example run: terminal, HTML, XML and JSON for Robot, HTML and XML for Python
	$(IN_IMAGE) robotcov report --format term --format html --format xml --format json
	$(IN_IMAGE) sh -c 'export COVERAGE_RCFILE=example/coveragerc; \
		coverage combine --quiet && coverage report && coverage html --quiet && coverage xml --quiet'

##@ CI (the gate: lint, test, test-parallel, build, audit)

.PHONY: check
check: lint test test-parallel build audit ## The whole gate: what CI and the pre-push hook run

##@ Quality

.PHONY: lint
lint: sync ## ruff check, ruff format --check, mypy
	$(IN_IMAGE) sh -c 'ruff check . && ruff format --check . && mypy'

.PHONY: format
format: sync ## ruff format and ruff check --fix
	$(IN_IMAGE) sh -c 'ruff check --fix . ; ruff format .'

.PHONY: pre-commit-run
pre-commit-run: sync ## Run every prek hook on every file (tracked and untracked)
	$(IN_IMAGE) sh -c '$(ALL_FILES) | xargs -0 -r prek run --show-diff-on-failure --files'

.PHONY: pre-commit-pr-run
pre-commit-pr-run: sync ## Run the hooks on the files changed in FROM_REF..TO_REF (what CI runs on a PR)
	@git rev-parse -q --verify '$(FROM_REF)^{commit}' >/dev/null && git rev-parse -q --verify '$(TO_REF)^{commit}' >/dev/null \
		|| { echo "pre-commit-pr-run: $(FROM_REF)..$(TO_REF) is not a valid range here"; exit 1; }
	$(IN_IMAGE) prek run --show-diff-on-failure --from-ref '$(FROM_REF)' --to-ref '$(TO_REF)'

.PHONY: commit-check
commit-check: $(NEED_IMAGE) ## Check every commit subject in FROM_REF..TO_REF against Conventional Commits
	$(IN_IMAGE) sh -c "git log --no-merges --format='%h %s' '$(FROM_REF)..$(TO_REF)' | conventional-commits"

.PHONY: secrets
secrets: $(NEED_IMAGE) ## Scan the working tree and the full git history for secrets (gitleaks)
	$(IN_IMAGE) gitleaks dir --redact --no-banner .
	$(IN_IMAGE) gitleaks git --redact --no-banner .

.PHONY: autoupdate
autoupdate: sync ## Bump the hook revisions in .pre-commit-config.yaml
	$(IN_IMAGE) prek autoupdate

##@ Runner

# The GitHub Actions runner on this machine (systemd user service); CI uses it when it is
# online and idle, GitHub-hosted runners otherwise. See tools/runner/runner.sh.
.PHONY: runner-install runner-start runner-stop runner-status runner-remove
runner-install: ## Download, register (needs `gh` access to the repo) and start the self-hosted runner
	tools/runner/runner.sh install

runner-start: ## Start the runner service
	tools/runner/runner.sh start

runner-stop: ## Stop the runner: CI falls back to GitHub-hosted runners
	tools/runner/runner.sh stop

runner-status: ## Service state, and what GitHub sees of the runner
	tools/runner/runner.sh status

runner-remove: ## Stop, unregister and delete the runner
	tools/runner/runner.sh remove

##@ Build

.PHONY: build
build: sync ## Build the wheel and sdist into dist/, and check what they ship (nothing is published)
	$(IN_IMAGE) uv build --quiet --clear
	$(IN_IMAGE) python tools/check_dist.py dist

##@ Security

# Pinned by digest, like everything that judges the code. Needs the docker socket, so these
# run from the host, not inside the image.
TRIVY       := aquasec/trivy:0.76.2@sha256:8f6bb947dbc528902e11f2f5be52f7b519f6a39d5d148f41166f2040499768fb
TRIVY_CACHE := $(CURDIR)/$(CACHE)/trivy
TRIVY_RUN    = mkdir -p "$(TRIVY_CACHE)" && docker run --rm \
	--user "$$(id -u):$$(id -g)" --group-add "$$(stat -c %g /var/run/docker.sock)" \
	-v /var/run/docker.sock:/var/run/docker.sock -v "$(TRIVY_CACHE):/cache" \
	-v "$(CURDIR):/work" -w /work $(TRIVY) --cache-dir /cache

.PHONY: audit-deps
audit-deps: sync ## Known vulnerabilities in the locked Python dependencies (pip-audit, hashes from uv.lock)
	$(IN_IMAGE) sh -c 'uv export --frozen --no-emit-project --quiet | pip-audit --strict --no-deps --disable-pip -r /dev/stdin'

.PHONY: audit-image
audit-image: dev-image ## HIGH/CRITICAL fixable vulnerabilities in the dev image (Trivy)
	$(TRIVY_RUN) image --quiet --severity HIGH,CRITICAL --ignore-unfixed --ignorefile .trivyignore.yaml --exit-code 1 $(DEV_IMAGE)

# The image scan needs the host's docker (Trivy reads the image from its socket), so inside the
# image, which is where the pre-push hook runs `make check`, only the dependency audit runs.
# CI and `make audit` on the host run both.
.PHONY: audit
audit: audit-deps $(if $(ROBOTCOV_IN_CONTAINER),,audit-image) ## Both audits (inside the image: only the dependency audit)
	@$(if $(ROBOTCOV_IN_CONTAINER),echo "audit: image scan skipped inside the image; run 'make audit' on the host or see CI",true)

.PHONY: sbom
sbom: dev-image ## CycloneDX SBOM of the dev image into sbom.cdx.json
	$(TRIVY_RUN) image --quiet --format cyclonedx --output sbom.cdx.json $(DEV_IMAGE)

##@ Cleanup

.PHONY: clean
clean: ## Remove caches and generated reports (keeps the image)
	rm -rf .mypy_cache .ruff_cache .pytest_cache .coverage .coverage.* .coverage-robot* htmlcov htmlcov-robot \
		htmlcov-robot-python coverage.xml coverage-robot.xml robotcov.xml robotcov.json \
		.robotcov .robotcov-parallel results results-parallel dist

##@ Help

.PHONY: help
help: ## Show this menu
	@awk 'BEGIN {FS = ":.*##"; printf "\n$(BOLD)robotcov$(RESET)\n  Start here: $(CYAN)make test$(RESET) (fast) · $(CYAN)make check$(RESET) (the CI gate) · $(CYAN)make test-all$(RESET) (everything)\n"} \
	      /^[a-zA-Z_.-]+:.*?##/ { printf "  $(CYAN)%-18s$(RESET) %s\n", $$1, $$2 } \
	      /^##@/ { printf "\n$(YELLOW)$(BOLD)%s$(RESET)\n", substr($$0, 5) }' $(MAKEFILE_LIST)
	@printf "\n"
