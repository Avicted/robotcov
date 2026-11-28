# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Victor Anderssén
"""``[tool.robotcov]`` in pyproject.toml, and the command line over it."""

from __future__ import annotations

import tomllib
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from robotcov.data import DATA_DIR


@dataclass
class Config:
    # Directories (or files) holding the .robot and .resource files to measure. Files here
    # that no test ever loaded count as 0%, as with coverage.py's `source`.
    source: list[str] = field(default_factory=lambda: ["."])
    # Glob patterns (matched against the absolute path) left out of the report.
    omit: list[str] = field(default_factory=list)
    # Measure the bodies of test cases too, not only keywords.
    include_test_files: bool = False
    # Fail `robotcov report` below this total percentage.
    fail_under: float = 0.0
    data_dir: str = DATA_DIR


def _strings(value: Any) -> bool:
    return isinstance(value, list) and all(isinstance(v, str) for v in value)


def _number(value: Any) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool)  # True is an int


# key -> (is this value right?, what the message says it should be). One per Config field:
# without it `source = "tests"` would be read as the directories t, e, s, t, s.
CHECKS: dict[str, tuple[Callable[[Any], bool], str]] = {
    "source": (_strings, "a list of strings"),
    "omit": (_strings, "a list of strings"),
    "include_test_files": (lambda v: isinstance(v, bool), "true or false"),
    "fail_under": (_number, "a number"),
    "data_dir": (lambda v: isinstance(v, str), "a string"),
}


def load(directory: Path) -> Config:
    path = directory / "pyproject.toml"
    if not path.is_file():
        return Config()
    raw: Any = tomllib.loads(path.read_text()).get("tool", {}).get("robotcov", {})
    if not isinstance(raw, dict):
        raise ValueError(f"{path}: [tool.robotcov] must be a table")
    unknown = sorted(set(raw) - CHECKS.keys())
    if unknown:
        raise ValueError(f"{path}: unknown [tool.robotcov] keys: {', '.join(unknown)}")
    for key, value in raw.items():
        ok, wanted = CHECKS[key]
        if not ok(value):
            raise ValueError(f"{path}: [tool.robotcov] {key} must be {wanted}, not {value!r}")
    if "fail_under" in raw:
        raw["fail_under"] = float(raw["fail_under"])  # TOML's `80` is an int
    return Config(**raw)
