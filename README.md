# robotcov

Coverage for [Robot Framework](https://robotframework.org) keywords. coverage.py measures the
Python behind your tests; robotcov measures the `.robot` and `.resource` files: which keywords
were called, which lines ran, which branches were taken.

```
$ robotcov report
Name                                   Kw  Miss  Lines  Miss  Arcs  Miss  Cover  Missing
-------------------------------------------------------------------------------------------------------------
example/resources/calculator.resource   4     1     11     2     4     2    73%  17, 34; 16->if, 27->for-skip
example/tests/calculator.robot          0     0      0     0     0     0   100%
-------------------------------------------------------------------------------------------------------------
TOTAL                                   4     1     11     2     4     2    73%

Keywords never called:
  example/resources/calculator.resource:32  Never Called
```

## Install

Robot Framework 7.0+ and Python 3.11+. Not on PyPI: install a release from GitHub. Each release
on the [releases page](https://github.com/Avicted/robotcov/releases) has the wheel, the sdist and
their SHA-256 checksums.

```sh
uv add --dev git+https://github.com/Avicted/robotcov@v0.2.0
# or: pip install git+https://github.com/Avicted/robotcov@v0.2.0
```

## Quickstart

```sh
robotcov run -- tests/      # runs robot with the listener; data goes to .robotcov/
robotcov report             # terminal table
```

Everything after `--` is passed to `robot` unchanged. To use the listener without the wrapper:
`robot --listener robotcov.Listener tests/` (data goes to `$ROBOTCOV_DIR`, default `.robotcov/`).

Each `robotcov run` starts fresh: it deletes the data files of earlier runs first. To add several
runs into one report, give every one but the first `--append`:

```sh
robotcov run -- tests/smoke
robotcov run --append -- tests/regression
```

Other report formats, and a gate for CI:

```sh
robotcov report --format html --format xml --format json --fail-under 80
```

| Format | Written to | Use |
|---|---|---|
| `term` | stdout | default |
| `html` | `htmlcov-robot/` | browse per file |
| `xml` | `robotcov.xml` (Cobertura) | GitHub, Codecov and IDEs read it next to coverage.py's |
| `json` | `robotcov.json` | scripts |

`--fail-under N` exits with status 2 when the total is below N%.

Data and reports are build output: add `.robotcov/`, `htmlcov-robot/`, `robotcov.xml` and
`robotcov.json` to your `.gitignore`.

## What is measured

| | Counted |
|---|---|
| Keywords | user keywords called or not |
| Lines | executable statements: keyword calls, `VAR`, `RETURN`, `BREAK`, `CONTINUE`, `[Setup]`, `[Teardown]` (not when set to `NONE`), and the `IF`, `FOR`, `WHILE`, `TRY`, `GROUP` headers |
| Branches | `IF`/`ELSE IF`/`ELSE` (and the implicit else), `TRY`'s `EXCEPT`/`ELSE`/`FINALLY`, `FOR`/`WHILE` entered or skipped |

The total is `(lines hit + branch outcomes hit) / (lines + branch outcomes)`, like coverage.py
with branches on. Files under `source` that no test loads count as 0%.

Only what a run executed gets credit: untaken branches, the rest of a failed keyword and
anything in a `--dryrun` (which records nothing) are not counted as hit.

## Reading the report

| Column | Meaning |
|---|---|
| `Kw`, `Miss` | user keywords defined in the file, and how many were never called |
| `Lines`, `Miss` | executable statements, and how many never ran |
| `Arcs`, `Miss` | branch outcomes, and how many never happened |
| `Cover` | `(lines hit + arcs hit) / (lines + arcs)` |
| `Missing` | the misses: line numbers (`17, 34`, ranges as `20-24`), then `;`, then branch outcomes as `line->outcome` |

In the example above, `calculator.resource` has two missed lines and two missed outcomes:

* `17`: the `RETURN undefined` inside `IF ${b} == 0` never ran, and `16->if` says why: no test
  took that branch (no test divides by zero).
* `27->for-skip`: the `FOR` at line 27 was never skipped, because no test passed an empty list.
* `34`: the body of `Never Called`, which the last block lists as a keyword nobody called.

Outcomes: `if`, `else-if`, `else`, and `else-implicit` (the `IF` ran no branch, when it has no
`ELSE`); `for-body` and `for-skip`, `while-body` and `while-skip`; `except`, `else` and `finally`
for `TRY`.

## How it works

robotcov builds a static model of each `.robot` and `.resource` file (every keyword, line and
branch outcome that could run). A Robot Framework listener records what did run, into one data
file per process. The report is the model with the data laid over it, so a file no test loads
shows up at 0% instead of not at all.

## Configuration

`[tool.robotcov]` in `pyproject.toml`:

```toml
[tool.robotcov]
source = ["resources", "libraries"]   # where the .robot and .resource files are (default ".")
omit = ["*/generated/*"]              # globs against the absolute path
include_test_files = false            # true: measure test case bodies and the `Suite`/`Test Setup`/`Teardown` settings too, not only keywords
fail_under = 80
```

Under a `source`, directories that are hidden (`.git`, `.venv`, `.tox`), `node_modules`,
`__pycache__` and any virtualenv (a directory with a `pyvenv.cfg`) are skipped, so the default
`"."` measures your project and not its environments. Name one of them as a `source` to measure
it anyway.

`report` also takes `--source`, `--include-tests` and `--fail-under`, and the output paths
`--html-dir`, `--xml-file` and `--json-file`. `--data-dir` (before the subcommand) moves the
data directory.

## Excluding code

A comment `# robotcov: ignore` on a statement leaves it out. On a block header (`IF`, `FOR`, ...)
or a keyword name it leaves out everything inside.

```robotframework
Debug Dump
    [Documentation]    Only used by hand.    # robotcov: ignore
```

## Python libraries too

robotcov installs only Robot Framework. For this you also need coverage.py
(`pip install coverage`, or `uv add --dev coverage`):

```sh
robotcov run --python -- tests/
coverage combine && coverage report
```

`--python` runs Robot under `coverage run --branch --parallel-mode`. What coverage.py measures
is set in your coverage config (`source = ...`).

## Parallel runs and CI shards

The runner is yours to install; for pabot that is `pip install robotframework-pabot`.

```sh
robotcov run --runner "python -m pabot.pabot --processes 4" -- tests/
```

Every process writes its own data file and `report` merges them. `robotcov combine` merges them
into one file, and `robotcov combine other-dir/ ...` adds data files from other directories, such
as the shards of a CI matrix.

## Supported versions

These Robot Framework x Python pairs pass the unit tests in CI; nothing outside them is claimed.

| Robot Framework | Python |
|---|---|
| 7.0.1 | 3.11, 3.14, 3.15 |
| 7.1.1, 7.2.2, 7.4.2 | 3.13 |
| 7.3.2 | 3.12, 3.13 |
| 7.5.1 | 3.11, 3.14, 3.15 |

`GROUP` blocks need Robot 7.2; on 7.0 and 7.1 no file can contain one.

## Known limits

* A keyword called through a string (`Run Keyword    ${name}`) counts as a line at the call site;
  the keyword it reaches is credited as called, and its own lines as run.
* `IF a  K1  ELSE IF b  K2  ELSE IF c  K3` on one line counts its `ELSE IF` outcomes once.
* Template tests and `[Template]` bodies are not analysed.
* The line a statement runs on is its first line; `...` continuation lines are not statements.
* A process writes its data when Robot closes the listener at the end of the run. A process that
  is killed (a timeout, a worker pabot stops) loses what it had recorded.
* Data files hold absolute paths and `report` matches them as they are, so shards from a CI matrix
  combine only if they ran from the same checkout path. There is no path remapping yet; `report`
  warns when none of the measured files appears in the data.
* Only Linux has been run. Windows and macOS are untested, and so are suites much larger than the
  example; there are no performance figures.

## Contributing

See [CONTRIBUTING.md](https://github.com/Avicted/robotcov/blob/master/CONTRIBUTING.md).
Report vulnerabilities as described in
[SECURITY.md](https://github.com/Avicted/robotcov/blob/master/SECURITY.md).

## License

GPL-3.0-or-later, see [LICENSE](https://github.com/Avicted/robotcov/blob/master/LICENSE). Using robotcov to measure your tests does not make
your tests GPL.
