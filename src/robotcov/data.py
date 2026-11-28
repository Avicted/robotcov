# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Victor Anderssén
"""What a run executed, and how runs are merged.

One data file per process (``data.<host>.<pid>.<n>.json``), so parallel runs (pabot) and
repeated runs never write the same file; ``combine`` reads them all.
"""

from __future__ import annotations

import json
import os
import socket
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from robotcov.model import Arc

DATA_DIR = ".robotcov"
FORMAT_VERSION = 1


class DataFileError(ValueError):
    """A data file that cannot be read: truncated, from another version, not ours."""


@dataclass
class CoverageData:
    """Executed keywords, lines and branch outcomes, keyed by absolute source path."""

    keywords: dict[str, set[int]] = field(default_factory=dict)
    lines: dict[str, set[int]] = field(default_factory=dict)
    arcs: dict[str, set[Arc]] = field(default_factory=dict)

    def add_keyword(self, source: str, lineno: int) -> None:
        self.keywords.setdefault(source, set()).add(lineno)

    def add_line(self, source: str, lineno: int) -> None:
        self.lines.setdefault(source, set()).add(lineno)

    def add_arc(self, source: str, arc: Arc) -> None:
        self.arcs.setdefault(source, set()).add(arc)

    def update(self, other: CoverageData) -> None:
        for mine, theirs in (
            (self.keywords, other.keywords),
            (self.lines, other.lines),
            (self.arcs, other.arcs),
        ):
            for source, values in theirs.items():
                mine.setdefault(source, set()).update(values)  # type: ignore[arg-type]

    def to_json(self) -> dict[str, Any]:
        return {
            "version": FORMAT_VERSION,
            "keywords": {s: sorted(v) for s, v in sorted(self.keywords.items())},
            "lines": {s: sorted(v) for s, v in sorted(self.lines.items())},
            "arcs": {s: sorted(map(list, v)) for s, v in sorted(self.arcs.items())},
        }

    @classmethod
    def from_json(cls, raw: dict[str, Any]) -> CoverageData:
        if not isinstance(raw, dict):
            raise ValueError("not a robotcov data file: the top level is not an object")
        if raw.get("version") != FORMAT_VERSION:
            raise ValueError(f"unsupported robotcov data version: {raw.get('version')!r}")
        return cls(
            keywords={s: set(v) for s, v in raw["keywords"].items()},
            lines={s: set(v) for s, v in raw["lines"].items()},
            arcs={s: {(a, b) for a, b in v} for s, v in raw["arcs"].items()},
        )


def write(data: CoverageData, directory: Path) -> Path:
    """Write ``data`` as a new, uniquely named file in ``directory``."""
    directory.mkdir(parents=True, exist_ok=True)
    name = f"data.{socket.gethostname()}.{os.getpid()}.{uuid.uuid4().hex[:8]}.json"
    path = directory / name
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data.to_json(), indent=1))
    tmp.replace(path)  # a reader never sees half a file
    return path


def data_files(directory: Path) -> list[Path]:
    """The data files in ``directory`` now. A run that ends later adds a file this list lacks."""
    return sorted(directory.glob("data.*.json"))


def combine(directory: Path) -> CoverageData:
    """Merge every data file in ``directory``; a file that cannot be read raises DataFileError."""
    return merge(data_files(directory))


def merge(paths: list[Path]) -> CoverageData:
    """Merge exactly these data files, so a caller can delete exactly what it merged."""
    merged = CoverageData()
    for path in paths:
        try:
            merged.update(CoverageData.from_json(json.loads(path.read_text())))
        except (OSError, ValueError, KeyError, TypeError) as e:
            # json.JSONDecodeError and UnicodeDecodeError are ValueErrors; a missing key or a
            # value of the wrong type (a hand-edited or half-written file) is not.
            reason = f"missing {e}" if isinstance(e, KeyError) else str(e)
            raise DataFileError(f"{path}: {reason}") from e
    return merged
