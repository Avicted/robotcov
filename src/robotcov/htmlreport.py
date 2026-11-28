# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Victor Anderssén
"""A static HTML report: an index and one page per file, no scripts."""

from __future__ import annotations

import hashlib
import re
from html import escape
from pathlib import Path

from robotcov.report import FileReport, Report

_CSS = """
body{font:14px/1.4 system-ui,sans-serif;margin:2rem;color:#222}
table{border-collapse:collapse}td,th{padding:.2rem .8rem;text-align:right}
td:first-child,th:first-child{text-align:left}
pre{margin:0;font:13px/1.5 ui-monospace,monospace}
.l{display:block;white-space:pre}.n{display:inline-block;width:4em;color:#888;text-align:right;padding-right:1em}
.hit{background:#e6f4ea}.miss{background:#fde7e9}.part{background:#fff4ce}
.legend span{padding:0 .6em;margin-right:.6em}
"""


def _page(title: str, body: str) -> str:
    return (
        f"<!doctype html><meta charset=utf-8><title>{escape(title)}</title>"
        f"<style>{_CSS}</style><h1>{escape(title)}</h1>{body}\n"
    )


_UNSAFE = re.compile(r"[^A-Za-z0-9._-]")
_READABLE = 100  # characters of the path in a page name; file names top out at 255 bytes


def _slug(path: str) -> str:
    # Only [A-Za-z0-9._-] survives, so a name never carries markup into the index or leaves the
    # directory. The tail is kept (the file name is the useful part). The hash of the whole
    # path keeps `a/b_c` and `a_b/c`, and long paths with the same tail, apart.
    readable = _UNSAFE.sub("_", path)[-_READABLE:]
    return f"{readable}.{hashlib.sha256(path.encode()).hexdigest()[:8]}.html"


def _file_page(f: FileReport, source: str) -> str:
    arc_lines: dict[int, list[str]] = {}
    for n, label in f.missing_arcs:
        arc_lines.setdefault(n, []).append(label)
    rows = []
    for n, text in enumerate(source.splitlines(), 1):
        css, note = "", ""
        if n in arc_lines:
            css = "part" if n in f.hit_lines or n not in f.lines else "miss"
            note = f"  # never: {', '.join(arc_lines[n])}"
        if n in f.lines:
            css = css or ("hit" if n in f.hit_lines else "miss")
        elif not css and n in f.keywords:
            css = "hit" if n in f.hit_keywords else "miss"
            note = "" if n in f.hit_keywords else "  # keyword never called"
        rows.append(f'<span class="l {css}"><span class="n">{n}</span>{escape(text + note)}</span>')
    legend = (
        '<p class="legend"><span class="hit">ran</span><span class="miss">did not run</span>'
        '<span class="part">ran, but a branch outcome never happened</span></p>'
    )
    return _page(
        f.path,
        f'<p><a href="index.html">index</a> · {f.percent:.0f}%</p>{legend}'
        f"<pre>{''.join(rows)}</pre>",
    )


def write(report: Report, directory: Path) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    rows = []
    for f in report.files:
        source = (report.base / f.path).read_text(errors="replace")
        (directory / _slug(f.path)).write_text(_file_page(f, source))
        rows.append(
            f'<tr><td><a href="{escape(_slug(f.path))}">{escape(f.path)}</a></td>'
            f"<td>{len(f.keywords) - len(f.missing_keywords)}/{len(f.keywords)}</td>"
            f"<td>{len(f.hit_lines)}/{len(f.lines)}</td>"
            f"<td>{len(f.hit_arcs)}/{len(f.arcs)}</td><td>{f.percent:.0f}%</td></tr>"
        )
    table = (
        "<table><tr><th>File<th>Keywords called<th>Lines<th>Branch outcomes<th>Cover</tr>"
        + "".join(rows)
        + f"<tr><th>Total<th>{report.keyword_percent:.0f}%<th><th>"
        + f"<th>{report.percent:.0f}%</tr></table>"
    )
    index = directory / "index.html"
    index.write_text(_page("robotcov", table))
    return index
