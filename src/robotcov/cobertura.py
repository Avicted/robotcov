# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Victor Anderssén
"""Cobertura XML, which GitHub, Codecov and most IDEs read next to coverage.py's."""

from __future__ import annotations

from xml.etree import ElementTree as ET

from robotcov.report import FileReport, Report, percent


def _rate(hit: int, total: int) -> str:
    return f"{percent(hit, total) / 100:.4f}"


def _class(f: FileReport) -> ET.Element:
    cls = ET.Element(
        "class",
        {
            "name": f.path,
            "filename": f.path,
            "line-rate": _rate(len(f.hit_lines), len(f.lines)),
            "branch-rate": _rate(len(f.hit_arcs), len(f.arcs)),
            "complexity": "0",
        },
    )
    ET.SubElement(cls, "methods")
    lines = ET.SubElement(cls, "lines")
    for n in sorted(f.lines | {a for a, _ in f.arcs}):
        arcs = {a for a in f.arcs if a[0] == n}
        hit = len(arcs & f.hit_arcs)
        # a line that is only a branch header (ELSE, EXCEPT) counts through its arcs
        ran = n in f.hit_lines if n in f.lines else hit > 0
        attrs = {"number": str(n), "hits": "1" if ran else "0", "branch": "false"}
        if arcs:
            attrs["branch"] = "true"
            attrs["condition-coverage"] = f"{percent(hit, len(arcs)):.0f}% ({hit}/{len(arcs)})"
        ET.SubElement(lines, "line", attrs)
    return cls


def cobertura(report: Report) -> str:
    hit_lines = sum(len(f.hit_lines) for f in report.files)
    all_lines = sum(len(f.lines) for f in report.files)
    hit_arcs = sum(len(f.hit_arcs) for f in report.files)
    all_arcs = sum(len(f.arcs) for f in report.files)
    rates = {
        "line-rate": _rate(hit_lines, all_lines),
        "branch-rate": _rate(hit_arcs, all_arcs),
    }
    root = ET.Element(
        "coverage",
        {
            **rates,
            "lines-covered": str(hit_lines),
            "lines-valid": str(all_lines),
            "branches-covered": str(hit_arcs),
            "branches-valid": str(all_arcs),
            "complexity": "0",
            "version": "robotcov",
            "timestamp": "0",
        },
    )
    ET.SubElement(ET.SubElement(root, "sources"), "source").text = str(report.base)
    package = ET.SubElement(
        ET.SubElement(root, "packages"), "package", {"name": ".", **rates, "complexity": "0"}
    )
    classes = ET.SubElement(package, "classes")
    for f in report.files:
        classes.append(_class(f))
    ET.indent(root)
    return '<?xml version="1.0" ?>\n' + ET.tostring(root, encoding="unicode") + "\n"
