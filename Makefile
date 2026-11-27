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

##@ Test

.PHONY: test
test: sync ## Unit tests of robotcov itself (pytest under coverage.py)
	$(IN_IMAGE) coverage run -m pytest -q
	$(IN_IMAGE) coverage report

##@ CI

.PHONY: check
check: lint test ## The whole gate: what CI and the pre-push hook run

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

##@ Cleanup

.PHONY: clean
clean: ## Remove caches and generated reports (keeps the image)
	rm -rf .mypy_cache .ruff_cache .pytest_cache .coverage .coverage.* htmlcov coverage.xml .robotcov dist

##@ Help

.PHONY: help
help: ## Show this menu
	@awk 'BEGIN {FS = ":.*##"; printf "\n$(BOLD)robotcov$(RESET)\n"} \
	      /^[a-zA-Z_.-]+:.*?##/ { printf "  $(CYAN)%-18s$(RESET) %s\n", $$1, $$2 } \
	      /^##@/ { printf "\n$(YELLOW)$(BOLD)%s$(RESET)\n", substr($$0, 5) }' $(MAKEFILE_LIST)
	@printf "\n"
