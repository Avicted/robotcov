"""The Robot x Python pairs the README claims are the ones `make test-matrix` runs."""

import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

# Written out by hand: changing the supported range is a decision, not a side effect.
SUPPORTED = {
    ("7.0.1", "3.11"),
    ("7.0.1", "3.14"),
    ("7.0.1", "3.15"),
    ("7.1.1", "3.13"),
    ("7.2.2", "3.13"),
    ("7.3.2", "3.12"),
    ("7.3.2", "3.13"),
    ("7.4.2", "3.13"),
    ("7.5.1", "3.11"),
    ("7.5.1", "3.14"),
    ("7.5.1", "3.15"),
}


def makefile_matrix() -> set[tuple[str, str]]:
    line = re.search(r"^MATRIX :=(.*)$", (ROOT / "Makefile").read_text(), re.MULTILINE)
    assert line, "no MATRIX in the Makefile"
    cells = [cell.split(":") for cell in line.group(1).split()]
    return {(robot, python) for robot, python in cells}


def readme_table() -> set[tuple[str, str]]:
    text = (ROOT / "README.md").read_text()
    section = re.search(r"^## Supported versions\n(.*?)(?=^## )", text, re.MULTILINE | re.DOTALL)
    assert section, "no 'Supported versions' section in the README"
    pairs = set()
    for row in re.findall(r"^\| ([\d., ]+) \| ([\d., ]+) \|$", section.group(1), re.MULTILINE):
        robots, pythons = (re.split(r",\s*", cell.strip()) for cell in row)
        pairs |= {(robot, python) for robot in robots for python in pythons}
    return pairs


def test_makefile_matrix_is_the_supported_set() -> None:
    assert makefile_matrix() == SUPPORTED


def test_readme_table_is_the_supported_set() -> None:
    assert readme_table() == SUPPORTED


def test_pyproject_classifiers_are_the_supported_pythons() -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    declared = {
        c.rsplit(" :: ", 1)[1]
        for c in project["classifiers"]
        if c.startswith("Programming Language :: Python :: 3.")
    }
    assert declared == {python for _, python in SUPPORTED}
    assert project["requires-python"] == f">={min(declared)}"
