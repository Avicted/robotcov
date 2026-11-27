# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/); versions follow
[Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added
- Keyword, line and branch coverage of `.robot` and `.resource` files, from a Robot Framework
  listener (`robotcov.Listener`) and a static model of each file.
- `robotcov run`, `combine` and `report` (terminal, HTML, Cobertura XML, JSON; `--fail-under`).
- `robotcov run --python`: Robot under coverage.py, for the Python keyword libraries.
- pabot support: one data file per process, merged by `report` and `combine`.
- `# robotcov: ignore` and `[tool.robotcov]` configuration.

### Not yet released
No version has been tagged or published.
