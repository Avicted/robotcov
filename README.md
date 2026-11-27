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

## Known limits

* Tested with Robot Framework 7.5.1. The listener needs the v3 `start_body_item` events (7.0+).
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
make check         # what CI runs: lint, unit tests, the example under robotcov, pabot, thresholds
make coverage      # reports of the example suite: Robot (robotcov) and Python (coverage.py)
```

**Devcontainer:** "Reopen in Container" in VS Code builds the same image (`.devcontainer/`),
installs the locked environment, and puts `robot`, `robocop`, `pabot`, `ruff` and `mypy` on the
PATH, with the RobotCode extension for editing `.robot` files.

`example/` is both the demo and the test bed. It has an unused keyword, an untaken branch and an
unused Python function on purpose, so every report has something to show; `make test-parallel`
checks that a pabot run's combined coverage equals the serial run's.

### CI and the self-hosted runner

`.github/workflows/ci.yml` runs `make check`. A small hosted job (`pick-runner`) chooses where:
the runner on the maintainer's PC when it is online and idle, GitHub's `ubuntu-latest`
otherwise. Stopping the PC never blocks CI; it only costs hosted minutes.

One-time setup, for the repository (private: a self-hosted runner runs the repository's code on
your machine, so do not use this on a public repository with outside pull requests):

1. `make runner-install`: downloads the pinned runner (checksum-verified), registers it with the
   label `avic-pc` and starts it as a systemd *user* service. Run `loginctl enable-linger $USER`
   once so it keeps running when you are logged out. Your user must reach the Docker daemon.
2. Create a fine-grained personal access token limited to this repository with
   **Administration: read**, and save it as the Actions secret `RUNNER_STATUS_TOKEN`:
   `gh secret set RUNNER_STATUS_TOKEN`. (`GITHUB_TOKEN` cannot list runners. Without the secret,
   CI always uses GitHub-hosted runners.)

`make runner-status`, `runner-stop`, `runner-start` and `runner-remove` do what they say.
