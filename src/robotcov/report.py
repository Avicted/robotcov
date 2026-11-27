# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Victor Anderssén
"""Static model + run data = a report; and the terminal and JSON forms of it."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from robotcov.data import CoverageData
from robotcov.model import Arc, FileModel


@dataclass
class FileReport:
    path: str  # relative to the report's base
    lines: set[int]
    hit_lines: set[int]
    arcs: set[Arc]
    hit_arcs: set[Arc]
    keywords: dict[int, str]  # definition line -> name
    hit_keywords: set[int]

    @property
    def missing_lines(self) -> list[int]:
        return sorted(self.lines - self.hit_lines)

    @property
    def missing_arcs(self) -> list[Arc]:
        return sorted(self.arcs - self.hit_arcs)

    @property
    def missing_keywords(self) -> list[tuple[int, str]]:
        return sorted((n, name) for n, name in self.keywords.items() if n not in self.hit_keywords)

    @property
    def percent(self) -> float:
        return percent(len(self.hit_lines) + len(self.hit_arcs), len(self.lines) + len(self.arcs))


def percent(hit: int, total: int) -> float:
    return 100.0 if total == 0 else 100.0 * hit / total


@dataclass
class Report:
    base: Path
    files: list[FileReport] = field(default_factory=list)

    def _sum(self, attr: str) -> int:
        return sum(len(getattr(f, attr)) for f in self.files)

    @property
    def percent(self) -> float:
        hit = self._sum("hit_lines") + self._sum("hit_arcs")
        return percent(hit, self._sum("lines") + self._sum("arcs"))

    @property
    def keyword_percent(self) -> float:
        return percent(self._sum("hit_keywords"), self._sum("keywords"))


def build(models: Iterable[FileModel], data: CoverageData, base: Path) -> Report:
    """Intersect each file's executed lines, arcs and keywords with what the file has."""
    report = Report(base)
    for m in sorted(models, key=lambda m: m.path):
        keywords = {k.lineno: k.name for k in m.keywords}
        try:
            name = str(Path(m.path).relative_to(base))
        except ValueError:
            name = m.path
        report.files.append(
            FileReport(
                path=name,
                lines=m.lines,
                hit_lines=m.lines & data.lines.get(m.path, set()),
                arcs=m.arcs,
                hit_arcs=m.arcs & data.arcs.get(m.path, set()),
                keywords=keywords,
                hit_keywords=set(keywords) & data.keywords.get(m.path, set()),
            )
        )
    return report


def _ranges(numbers: list[int]) -> str:
    out: list[str] = []
    i = 0
    while i < len(numbers):
        j = i
        while j + 1 < len(numbers) and numbers[j + 1] == numbers[j] + 1:
            j += 1
        out.append(str(numbers[i]) if i == j else f"{numbers[i]}-{numbers[j]}")
        i = j + 1
    return ", ".join(out)


def terminal(report: Report) -> str:
    """A table in the style of coverage.py's, with the missing lines and branch outcomes."""
    rows = [("Name", "Kw", "Miss", "Lines", "Miss", "Arcs", "Miss", "Cover", "Missing")]
    for f in report.files:
        missing = _ranges(f.missing_lines)
        arcs = ", ".join(f"{n}->{label}" for n, label in f.missing_arcs)
        rows.append(
            (
                f.path,
                str(len(f.keywords)),
                str(len(f.missing_keywords)),
                str(len(f.lines)),
                str(len(f.missing_lines)),
                str(len(f.arcs)),
                str(len(f.missing_arcs)),
                f"{f.percent:.0f}%",
                "; ".join(x for x in (missing, arcs) if x),
            )
        )
    total_kw = sum(len(f.keywords) for f in report.files)
    rows.append(
        (
            "TOTAL",
            str(total_kw),
            str(sum(len(f.missing_keywords) for f in report.files)),
            str(sum(len(f.lines) for f in report.files)),
            str(sum(len(f.missing_lines) for f in report.files)),
            str(sum(len(f.arcs) for f in report.files)),
            str(sum(len(f.missing_arcs) for f in report.files)),
            f"{report.percent:.0f}%",
            "",
        )
    )
    widths = [max(len(r[i]) for r in rows) for i in range(len(rows[0]))]
    sep = "-" * (sum(widths) + 2 * (len(widths) - 1))
    lines = []
    for n, row in enumerate(rows):
        cells = [
            c.ljust(w) if i in (0, 8) else c.rjust(w)
            for i, (c, w) in enumerate(zip(row, widths, strict=True))
        ]
        lines.append("  ".join(cells).rstrip())
        if n == 0 or n == len(rows) - 2:
            lines.append(sep)
    uncalled = [(f.path, n, name) for f in report.files for n, name in f.missing_keywords]
    if uncalled:
        lines += ["", "Keywords never called:"]
        lines += [f"  {path}:{n}  {name}" for path, n, name in uncalled]
    return "\n".join(lines)


def as_json(report: Report) -> dict[str, Any]:
    return {
        "percent": round(report.percent, 2),
        "keyword_percent": round(report.keyword_percent, 2),
        "files": {
            f.path: {
                "percent": round(f.percent, 2),
                "keywords": {
                    "total": len(f.keywords),
                    "missing": [n for _, n in f.missing_keywords],
                },
                "lines": {"total": sorted(f.lines), "missing": f.missing_lines},
                "arcs": {"total": len(f.arcs), "missing": [list(a) for a in f.missing_arcs]},
            }
            for f in report.files
        },
    }
