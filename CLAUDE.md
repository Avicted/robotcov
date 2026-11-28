# Working on robotcov

These rules apply to everyone who changes this repository, people and AI agents alike.
What the tool does and how to use it: [README.md](README.md). Targets and CI setup: [CONTRIBUTING.md](CONTRIBUTING.md).

## Principles

1. **Everything is tested.** A change comes with the tests that prove it, in the same commit.
   Coverage numbers in the tests are asserted by hand-checked sets, not by snapshots.
2. **Verify against Robot, not against belief.** The listener depends on what Robot Framework
   really reports (statuses, `lineno`, which events fire). When behaviour is in doubt, run a
   probe listener and read the events; do not guess. Known quirk: Robot calls
   `start_body_item` for IF/FOR/WHILE/GROUP containers but not always `end_body_item`.
3. **Git hygiene.** [Conventional commits](https://www.conventionalcommits.org/), one logical
   change per commit, each commit green on its own (`make check`).
4. **Everything is a make target, and runs in the image.** CI runs the same targets as a
   developer. Do not add a CI step that is not a target.
5. **Pin what judges the code.** Linters, formatters and base images are pinned (the image by
   digest); a verdict that changes between rebuilds is worse than no verdict.
   One input is deliberately not pinned: `apt-get upgrade` in `docker/Dockerfile.dev` takes the
   Debian security fixes on every rebuild, because the Trivy audit in `make check` fails on a
   fixable HIGH or CRITICAL finding in an aged base image. Everything else is locked.
6. **State what was not run.** If a path could not be exercised (a GitHub runner, a Robot
   version other than 7.5.1), say so rather than implying it works.

## Layout

* `src/robotcov/model.py`: static model of a Robot file (keywords, lines, branch outcomes).
* `src/robotcov/listener.py`: what a run executed. Items open frames; a frame is merged into its
  parent only if its item did not end `NOT RUN`.
* `src/robotcov/data.py`: data files, one per process, and `combine`.
* `src/robotcov/report.py`, `cobertura.py`, `htmlreport.py`: report = model ∩ data.
* `tests/fixtures/flow/`: a fixture whose line numbers the tests assert. Changing it means
  recounting the sets in `tests/unit/`.
* `Makefile.pre-commit`: the hook, PR-check and commit-check targets (`pre-commit-pr-run` etc.),
  included by `Makefile`.
* `example/`: demo and test bed (`make coverage`, `make test-parallel`).
* `.github/workflows/`: `ci.yml` runs `make check` and the matrix; `release.yml` publishes a tag.

## Before a commit

| Change | Run |
|---|---|
| anything | `make check` (the pre-push hook runs it; commit hooks run `prek` in Docker) |
| a hook or Dockerfile change | `make pre-commit-run` |
| the workflow | `docker run --rm -v "$PWD:/repo" -w /repo rhysd/actionlint` |
| reviewing a branch | `make pre-commit-pr-run commit-check` (`FROM_REF`/`TO_REF` default to `origin/master`/`HEAD`) |
