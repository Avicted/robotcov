# Contributing to robotcov

The rules (tests with every change, verify against Robot, conventional commits, pinned tools) are
in [CLAUDE.md](CLAUDE.md) and apply to people and AI agents alike. What the tool does:
[README.md](README.md). Reporting a vulnerability: [SECURITY.md](SECURITY.md).

## Setup

Everything runs in a Docker image (`docker/Dockerfile.dev`), so the machine needs only `make` and
`docker`. `make` lists the targets.

```sh
make hooks    # once per clone: prek hooks in Docker on commit, commit message and push
make          # the menu
```

**Devcontainer:** "Reopen in Container" in VS Code builds the same image (`.devcontainer/`),
installs the locked environment, and puts `robot`, `robocop`, `pabot`, `ruff` and `mypy` on the
PATH, with the RobotCode extension for editing `.robot` files.

## Targets

| I want to... | Run | Takes |
|---|---|---|
| check my change while developing | `make test` | seconds |
| run only the unit tests | `make test-unit` | seconds |
| run the example suite and its coverage gates | `make test-example` | seconds |
| see the coverage reports (HTML, XML, JSON) | `make coverage` | seconds |
| check that pabot gives the same coverage as a serial run | `make test-parallel` | ~half a minute |
| test one Robot x Python pair | `make test-cell RF=7.2.2 PY=3.13` | seconds |
| test every supported Robot x Python pair | `make test-matrix` | a few minutes, downloads Pythons |
| run every test | `make test-all` | a few minutes |
| run what CI runs (lint, tests, build, audits) | `make check` | a few minutes |
| format | `make format` | seconds |
| cut a release (bump, CHANGELOG, lock, gate, commit, tag) | `make new-version minor` | a few minutes |
| see what a release will ship | `make release TAG=v0.1.0` | a few minutes |

Hooks and PR checks live in `Makefile.pre-commit` (included by the `Makefile`):

| I want to... | Run |
|---|---|
| run every hook on every file | `make pre-commit-run` |
| run the hooks on what a PR holds | `make pre-commit-pr-run FROM_REF=origin/master` |
| check commit subjects (Conventional Commits) | `make commit-check FROM_REF=origin/master` |
| scan the tree and history for secrets | `make secrets` |
| bump the hook revisions | `make autoupdate` |
| remove the git hooks | `make unhook` |

Before pushing a branch for review: `make pre-commit-pr-run commit-check FROM_REF=master`.

## The example suite

`example/` is both the demo and the test bed. It has an unused keyword, an untaken branch and an
unused Python function on purpose, so every report has something to show. `make test-parallel`
checks that a pabot run's combined coverage equals the serial run's.

## Supporting a new Robot release

Add the pair to `MATRIX` in the `Makefile`, run `make test-cell RF=<version> PY=<python>`, then add
it to the table under "Supported versions" in the README. `tests/unit/test_docs.py` fails when the
`Makefile`, the README and its own list disagree, so update that list too: the range is a decision.

## Releasing

Releases are GitHub Releases, not PyPI. Put the user-visible changes under `## [Unreleased]` in
`CHANGELOG.md` as you work, then, on a clean `master`:

```sh
make new-version minor      # or major, or patch
git push origin master v0.2.0
```

`make new-version` works out the next version from the latest `vX.Y.Z` tag (none yet: the first
`minor` is 0.1.0), then in order: refuses unless you are on `master` with a clean tree; sets the
version in `pyproject.toml` and `src/robotcov/__init__.py`; turns `[Unreleased]` into a dated
section (and refuses if it is empty: a release needs notes); runs `uv lock`; runs `make check`;
commits `chore(release): vX.Y.Z` and creates the annotated tag. If anything fails, nothing is
committed and the edits stay in the tree (`git checkout .` undoes them). It never pushes.

Pushing the tag starts `.github/workflows/release.yml` on a GitHub-hosted runner: it checks that
the tag, both version files and the CHANGELOG agree, runs the whole gate, builds, writes
`SHA256SUMS` and the release notes, and creates the release (`make release`, then
`make release-publish`, which also refuses a tag that is not on `master`).
`make release TAG=vX.Y.Z` does the first half locally. The release carries the checksums but no
build attestation.

## Security and supply chain

`make check` (and CI) includes `make audit`: `pip-audit` over the locked dependencies, whose
hashes `uv sync --frozen` verifies, and a Trivy scan of the image (on the host; inside the image,
where the pre-push hook runs, only the dependency audit). Actions are pinned by commit SHA,
images by digest, and Dependabot proposes updates weekly. `make sbom` writes a CycloneDX SBOM.

## CI and the self-hosted runner

`.github/workflows/ci.yml` runs `make check`. A small hosted job (`pick-runner`) chooses where:
the runner on the maintainer's PC when it is online and idle, GitHub's `ubuntu-latest` otherwise.
Stopping the PC never blocks CI; it only costs hosted minutes.

The PC is used only for pushes to `master` and pull requests from this repository's own branches,
never forks or Dependabot (`tools/runner/pick.sh`, tested by `pick_test.sh`). That is **only safe
for a private repository**: a pull request can edit the workflow itself, so read
[SECURITY.md](SECURITY.md) before using it anywhere else.

One-time setup:

1. `make runner-install` downloads the pinned runner (checksum-verified), registers it with the
   label `avic-pc` and starts it as a systemd *user* service. Run `loginctl enable-linger $USER`
   once so it keeps running when you are logged out. Your user must reach the Docker daemon.
2. Create a fine-grained personal access token limited to this repository with
   **Administration: read** and save it as the Actions secret `RUNNER_STATUS_TOKEN`:
   `gh secret set RUNNER_STATUS_TOKEN`. (`GITHUB_TOKEN` cannot list runners. Without the secret,
   CI always uses GitHub-hosted runners.)

Afterwards: `make runner-status`, `runner-stop`, `runner-start`, `runner-remove`.

GitHub offers no branch protection on a private repository on the Free plan, so the pre-push hook
(`make check`) is the gate on `master`.
