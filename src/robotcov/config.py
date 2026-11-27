# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Victor Anderssén
"""``[tool.robotcov]`` in pyproject.toml, and the command line over it."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, field, fields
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


def load(directory: Path) -> Config:
    path = directory / "pyproject.toml"
    if not path.is_file():
        return Config()
    raw: dict[str, Any] = tomllib.loads(path.read_text()).get("tool", {}).get("robotcov", {})
    known = {f.name for f in fields(Config)}
    unknown = sorted(set(raw) - known)
    if unknown:
        raise ValueError(f"{path}: unknown [tool.robotcov] keys: {', '.join(unknown)}")
    return Config(**raw)
