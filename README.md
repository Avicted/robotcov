# robotcov

Test coverage for **Robot Framework keywords**. coverage.py measures the Python behind your
tests; `robotcov` measures the `.robot` and `.resource` files: which keywords were called,
which lines ran, which branches were taken.

```
$ make coverage
Name                                   Kw  Miss  Lines  Miss  Arcs  Miss  Cover  Missing
---------------------------------------------------------------------------------------------
example/resources/calculator.resource   4     1     11     2     4     2    73%  17, 34; 16->if, 27->for-skip
example/tests/calculator.robot          0     0      0     0     0     0   100%
---------------------------------------------------------------------------------------------
TOTAL                                   4     1     11     2     4     2    73%

Keywords never called:
  example/resources/calculator.resource:32  Never Called
```

## What is measured

| | Robot files (`robotcov`) | Python libraries (coverage.py) |
|---|---|---|
| Keywords | user keywords called or not | (lines tell you) |
| Lines | executable statements: keyword calls, `VAR`, `RETURN`, `BREAK`, `CONTINUE`, `[Teardown]`, and the `IF`, `FOR`, `WHILE`, `TRY`, `GROUP` headers | `--branch` |
| Branches | `IF`/`ELSE IF`/`ELSE` (and the implicit else), `TRY`'s `EXCEPT`/`ELSE`/`FINALLY`, `FOR`/`WHILE` entered or skipped | `--branch` |

The total is `(lines hit + branch outcomes hit) / (lines + branch outcomes)`, like coverage.py
with branches on. Files under `source` that no test loads count as 0%.

What a run did not execute is not counted: untaken branches, the rest of a failed keyword,
and anything in a `--dryrun` (which records nothing).

## Use

```sh
uv add --dev git+https://github.com/<owner>/robotcov   # not on PyPI; Robot Framework 7+, Python 3.11+
robotcov run -- tests/          # robot, with the listener; data goes to .robotcov/
robotcov report                 # terminal table
robotcov report --format html --format xml --format json --fail-under 80
```

HTML goes to `htmlcov-robot/`, Cobertura XML to `robotcov.xml` (so GitHub, Codecov and IDEs read
it next to coverage.py's), JSON to `robotcov.json`.

Robot's own options go after `--`. To use the listener without the wrapper:
`robot --listener robotcov.Listener tests/` (data goes to `$ROBOTCOV_DIR` or `.robotcov/`).

**Python libraries too:** `robotcov run --python -- tests/` runs Robot under
`coverage run --branch --parallel-mode`; afterwards `coverage combine && coverage report` as usual.
Configure what coverage.py measures in your coverage config (`source = ...`).

**Parallel runs (pabot):**
`robotcov run --runner "python -m pabot.pabot --processes 4" -- tests/`. Every process writes its
own data file; `report` merges them (`robotcov combine` merges them into one file, and can add
data files from other directories, such as other CI shards).

### Configuration: `[tool.robotcov]` in `pyproject.toml`

```toml
[tool.robotcov]
source = ["resources", "libraries"]   # where the .robot and .resource files are (default ".")
omit = ["*/generated/*"]              # globs against the absolute path
include_test_files = false            # true: measure test case bodies too, not only keywords
fail_under = 80
```

### Leaving things out

A comment `# robotcov: ignore` on a statement leaves it out. On a block header (`IF`, `FOR`, ...)
or a keyword name it leaves out everything inside.

```robotframework
Debug Dump
    [Documentation]    Only used by hand.    # robotcov: ignore
```

## Supported versions

Robot Framework 7.0 or newer, Python 3.11 or newer. These pairs pass the unit tests in CI and in
`make test-matrix`; nothing outside them is claimed.

| Robot Framework | Python |
|---|---|
| 7.0.1 | 3.11, 3.14 |
| 7.1.1, 7.2.2, 7.4.2 | 3.13 |
| 7.3.2 | 3.12, 3.13 |
| 7.5.1 | 3.11, 3.14 |

`GROUP` blocks need Robot 7.2; on 7.0 and 7.1 no file can contain one.

## Known limits

* A keyword called through a string (`Run Keyword    ${name}`) counts as a line at the call site;
  the keyword it reaches is credited as called, and its own lines as run.
* `IF a  K1  ELSE IF b  K2  ELSE IF c  K3` on one line counts its `ELSE IF` outcomes once.
* Template tests and `[Template]` bodies are not analysed.
* The line a statement runs on is its first line; `...` continuation lines are not statements.

## Development

Everything runs in a Docker image (`docker/Dockerfile.dev`), so the machine needs only `make`
and `docker`. `make` lists the targets.

```sh
make hooks         # once per clone: prek hooks in Docker on commit, commit message and push
make               # the menu
```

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

**Devcontainer:** "Reopen in Container" in VS Code builds the same image (`.devcontainer/`),
installs the locked environment, and puts `robot`, `robocop`, `pabot`, `ruff` and `mypy` on the
PATH, with the RobotCode extension for editing `.robot` files.

`example/` is both the demo and the test bed. It has an unused keyword, an untaken branch and an
unused Python function on purpose, so every report has something to show; `make test-parallel`
checks that a pabot run's combined coverage equals the serial run's.

### Security and supply chain

`make check` (and CI) includes `make audit`: `pip-audit` over the locked dependencies, whose
hashes `uv sync --frozen` verifies, and a Trivy scan of the image. Actions are pinned by commit
SHA, images by digest, and Dependabot proposes updates weekly. `make sbom` writes a CycloneDX
SBOM. Vulnerability reporting and the self-hosted runner's remaining risk are in
[SECURITY.md](SECURITY.md).

### CI and the self-hosted runner

`.github/workflows/ci.yml` runs `make check`. A small hosted job (`pick-runner`) chooses where:
the runner on the maintainer's PC when it is online and idle, GitHub's `ubuntu-latest`
otherwise. Stopping the PC never blocks CI; it only costs hosted minutes.

The PC is used only for pushes to `master` and pull requests from this repository's own branches,
never forks or Dependabot (`tools/runner/pick.sh`, tested by `pick_test.sh`). That is **only safe
for a private repository**: a pull request can edit the workflow itself, so see
[SECURITY.md](SECURITY.md) before using it anywhere else.

One-time setup:

1. `make runner-install`: downloads the pinned runner (checksum-verified), registers it with the
   label `avic-pc` and starts it as a systemd *user* service. Run `loginctl enable-linger $USER`
   once so it keeps running when you are logged out. Your user must reach the Docker daemon.
2. Create a fine-grained personal access token limited to this repository with
   **Administration: read**, and save it as the Actions secret `RUNNER_STATUS_TOKEN`:
   `gh secret set RUNNER_STATUS_TOKEN`. (`GITHUB_TOKEN` cannot list runners. Without the secret,
   CI always uses GitHub-hosted runners.)

`make runner-status`, `runner-stop`, `runner-start` and `runner-remove` do what they say.

## Status

Pre-release: nothing is tagged or published. GitHub does not offer branch protection on a private
repository on the Free plan, so the pre-push hook (`make check`) is the gate on `master`.

## License

Copyright 2026 Victor Anderssén. GNU General Public License v3.0 or later, see
[LICENSE](LICENSE).

If you distribute robotcov, modified or not, you must keep its copyright notices and the license
text, and any modified version you distribute must be licensed under the GPL too, with its source
available. Running robotcov, or using it inside your own organisation without distributing it,
asks nothing of you. Using robotcov to measure your tests does not make your tests GPL.
