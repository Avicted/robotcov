# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/); versions follow
[Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.2.0] - 2026-12-03

### Fixed
- With `include_test_files`, the `Suite Setup`, `Suite Teardown`, `Test Setup` and `Test Teardown`
  settings are lines. Robot runs them and the listener recorded them, but the model had no such
  line, so the report dropped the hit. Found by running robotcov on Robot Framework's own
  acceptance tests.
- With `include_test_files`, the rows of a templated test (`Test Template`, `[Template]`) are
  lines: Robot calls the template at each row, and the model had none of them (261 hits dropped
  in Robot's own acceptance tests).
- The keyword of an inline `IF` continued on the next line (`IF    cond` then `...    Keyword`) is
  the line Robot reports, not the `IF` line the parser gave it.
- A setup or teardown set to `NONE` is not a line: Robot runs nothing for it, and `[Setup]    NONE`
  used to read as a line no test ever ran.

## [0.1.1] - 2026-11-28

### Added
- Python 3.15 is supported: Robot 7.0.1 and 7.5.1 pass the unit tests on it, and `make check`
  already ran on it.

### Changed
- The listener resolves each source file once instead of once per executed item. On a loop of
  20,000 keyword calls (7.4 s without it) its overhead went from about 2.0 s to about 0.5 s.
- The `pre-commit-hooks` revision is pinned by commit SHA, and `make autoupdate` keeps it so
  (a tag can be moved; what judges the code must not change between runs).

### Fixed
- `make secrets` ignores `.cache/`, the container's venv and tool caches. On a used checkout the
  working-tree scan read them, reported 431 findings in third-party files and took about 8
  minutes. Everything else, and the git history, is scanned as before.
- A truncated, hand-edited or foreign data file makes `report` and `combine` print
  `robotcov: <file>: <reason>` and exit 1, instead of a traceback. Nothing is deleted.
- A `source` no longer walks hidden directories (`.git`, `.venv`, `.tox`), `node_modules`,
  `__pycache__` or virtualenvs (a `pyvenv.cfg`): with the default `"."`, the `.robot` and
  `.resource` files of installed packages used to be measured and read as 0%. A directory named
  as a source is still measured.
- `robotcov combine` deletes only the data files it merged: a file written by a parallel process
  while it ran (it used to be listed after the merge) is kept for the next `combine`.
- `[tool.robotcov]` values are type-checked: `source = "tests"` (read as five one-letter
  directories) and `fail_under = "80"` (a traceback) now stop with a message naming the key.
- The HTML report names its pages from `[A-Za-z0-9._-]` only and caps the readable part at 100
  characters. A file name with a quote or `<` no longer reaches the index as markup, and a deeply
  nested path no longer fails with "File name too long".
- The sdist ships the package, `LICENSE`, `README.md`, `CHANGELOG.md` and `pyproject.toml` only
  (it carried the whole repository: `CLAUDE.md`, `.github/`, the Makefile, ...).

## [0.1.0] - 2026-11-28

### Added
- Keyword, line and branch coverage of `.robot` and `.resource` files, from a Robot Framework
  listener (`robotcov.Listener`) and a static model of each file.
- `robotcov run`, `combine` and `report` (terminal, HTML, Cobertura XML, JSON; `--fail-under`).
- `robotcov run --python`: Robot under coverage.py, for the Python keyword libraries.
- pabot support: one data file per process, merged by `report` and `combine`.
- `# robotcov: ignore` and `[tool.robotcov]` configuration.
- Lines counted: calls to user keywords, a keyword's `[Setup]` and `[Teardown]`, `VAR`, `RETURN`,
  `BREAK`, `CONTINUE` and the headers of `IF`, `FOR`, `WHILE`, `TRY` and `GROUP`.
- `report` names a `.robot` or `.resource` file it cannot read (for example, not UTF-8) and skips
  it, and warns when none of the measured files appears in the data (data recorded from another
  checkout path).
- Releases: `make new-version <major|minor|patch>` and a workflow that publishes a GitHub Release.
