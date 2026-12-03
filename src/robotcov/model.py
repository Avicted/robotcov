# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Victor Anderssén
"""Static analysis: what a Robot file *could* execute.

A run reports what did execute (see listener.py); the model says what exists, so a keyword
that was never called, or an ELSE that was never taken, shows up as a miss.

Measured per file:

* keywords: user keywords, by the line of their name;
* lines: executable statements (keyword calls, VAR, RETURN, BREAK, CONTINUE, [Setup],
  [Teardown]) and the headers of IF, FOR, WHILE, TRY and GROUP, by the first line of the
  statement;
* arcs: the outcomes of a branch point, as ``(line, label)``.
  IF: ``if``, ``else-if``, ``else`` and ``else-implicit`` (no branch taken, when there is no
  ELSE); FOR and WHILE: ``for-body``/``for-skip`` and ``while-body``/``while-skip``;
  TRY: ``except``, ``else`` and ``finally``.

``# robotcov: ignore`` as a comment on a statement, block header or keyword name leaves it
(and, for a block or keyword, everything in it) out of the model.
"""

from __future__ import annotations

import fnmatch
import os
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from robot.api import get_model, get_resource_model
from robot.errors import DataError
from robot.parsing.lexer.tokens import Token
from robot.parsing.model import blocks, statements

IGNORE_MARKER = "robotcov: ignore"
ROBOT_SUFFIXES = (".robot", ".resource")

Arc = tuple[int, str]

# GROUP exists from Robot 7.2; on older versions no file contains one.
_GROUP = getattr(blocks, "Group", None)

_EXECUTABLE = (
    statements.KeywordCall,
    statements.Var,
    statements.ReturnStatement,
    statements.Break,
    statements.Continue,
    statements.Setup,
    statements.Teardown,
    # The settings of a test file. Robot fires each as a SETUP/TEARDOWN keyword at its own line.
    statements.SuiteSetup,
    statements.SuiteTeardown,
    statements.TestSetup,
    statements.TestTeardown,
    # A row of a templated test or keyword: it calls the template at the row's line.
    statements.TemplateArguments,
)


@dataclass(frozen=True)
class KeywordInfo:
    name: str
    lineno: int


@dataclass
class FileModel:
    path: str
    keywords: list[KeywordInfo] = field(default_factory=list)
    lines: set[int] = field(default_factory=set)
    arcs: set[Arc] = field(default_factory=set)
    error: str | None = None  # why the file could not be read; the model is then empty


def _ignored(node: statements.Statement) -> bool:
    return any(t.type == Token.COMMENT and IGNORE_MARKER in t.value for t in node.tokens)


_LAYOUT = (Token.SEPARATOR, Token.EOL, Token.CONTINUATION, Token.EOS)


def _line(node: statements.Statement) -> int:
    """The line Robot reports for a statement: where its first real token is written.

    That is ``node.lineno`` except for the body of an inline IF continued on the next line,
    where the parser gives the call the IF's line and Robot the line of the keyword.
    """
    return int(next((t.lineno for t in node.tokens if t.type not in _LAYOUT), node.lineno))


def _disabled(node: statements.Statement) -> bool:
    """A fixture whose keyword is `NONE` (any case): Robot runs nothing, so there is no line."""
    return isinstance(node, statements.Fixture) and (node.name or "").upper() == "NONE"


class _Analyzer:
    def __init__(self, path: str, include_tests: bool) -> None:
        self.model = FileModel(path)
        self.include_tests = include_tests

    def file(self, node: blocks.File) -> FileModel:
        for section in node.sections:
            if isinstance(section, blocks.KeywordSection):
                for kw in section.body:
                    if isinstance(kw, blocks.Keyword):
                        self._keyword(kw)
            elif self.include_tests and isinstance(section, blocks.SettingSection):
                self._body(section.body)
            elif self.include_tests and isinstance(section, blocks.TestCaseSection):
                for test in section.body:
                    if isinstance(test, blocks.TestCase):
                        self._body(test.body)
        return self.model

    def _keyword(self, node: blocks.Keyword) -> None:
        if _ignored(node.header):
            return
        self.model.keywords.append(KeywordInfo(node.name, node.lineno))
        self._body(node.body)

    def _body(self, body: Iterable[object]) -> None:
        for node in body:
            if isinstance(node, blocks.If):
                self._if(node)
            elif isinstance(node, blocks.Try):
                self._try(node)
            elif isinstance(node, blocks.For):
                self._loop(node, "for")
            elif isinstance(node, blocks.While):
                self._loop(node, "while")
            elif _GROUP is not None and isinstance(node, _GROUP):
                self._group(node)
            elif isinstance(node, _EXECUTABLE) and not _ignored(node) and not _disabled(node):
                self.model.lines.add(_line(node))

    def _if(self, node: blocks.If) -> None:
        if _ignored(node.header):
            return
        line = node.header.lineno
        self.model.lines.add(line)
        labels = {statements.ElseIfHeader: "else-if", statements.ElseHeader: "else"}
        has_else = False
        branch: blocks.If | None = node
        while branch is not None:
            label = labels.get(type(branch.header), "if")
            has_else = has_else or label == "else"
            self.model.arcs.add((branch.header.lineno, label))
            self._body(branch.body)
            branch = branch.orelse
        if not has_else:
            self.model.arcs.add((line, "else-implicit"))

    def _try(self, node: blocks.Try) -> None:
        if _ignored(node.header):
            return
        self.model.lines.add(node.header.lineno)
        labels = {
            statements.ExceptHeader: "except",
            statements.ElseHeader: "else",
            statements.FinallyHeader: "finally",
        }
        branch: blocks.Try | None = node
        while branch is not None:
            label = labels.get(type(branch.header))
            if label is not None:
                self.model.arcs.add((branch.header.lineno, label))
            self._body(branch.body)
            branch = branch.next

    def _loop(self, node: blocks.For | blocks.While, kind: str) -> None:
        if _ignored(node.header):
            return
        line = node.header.lineno
        self.model.lines.add(line)
        self.model.arcs.update({(line, f"{kind}-body"), (line, f"{kind}-skip")})
        self._body(node.body)

    def _group(self, node: Any) -> None:
        if _ignored(node.header):
            return
        self.model.lines.add(node.header.lineno)
        self._body(node.body)


def analyze_file(path: Path, include_tests: bool = False) -> FileModel:
    """The model of one .robot or .resource file. A file that does not parse is empty."""
    parse = get_resource_model if path.suffix == ".resource" else get_model
    try:
        return _Analyzer(str(path), include_tests).file(parse(path))
    except (DataError, OSError) as e:  # not UTF-8, unreadable, ...
        return FileModel(str(path), error=str(e))


# Directories under a source that are not the project's own files, whatever their depth.
_NOT_OURS = {"node_modules", "__pycache__"}


def _skipped(directory: Path) -> bool:
    """Hidden (.git, .venv, .tox, ...), vendored, bytecode, or a virtualenv under any name."""
    return (
        directory.name.startswith(".")
        or directory.name in _NOT_OURS
        or (directory / "pyvenv.cfg").is_file()
    )


def _walk(root: Path) -> Iterator[Path]:
    """The files under ``root``, in order. ``root`` itself is never skipped: it was asked for."""
    for top, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if not _skipped(Path(top) / d))
        yield from (Path(top) / f for f in sorted(files))


def find_robot_files(roots: Sequence[Path], omit: Sequence[str] = ()) -> Iterator[Path]:
    """Every .robot and .resource file under ``roots``, minus ``omit`` (glob patterns).

    A directory below a root is skipped when it is hidden, is ``node_modules`` or
    ``__pycache__``, or holds a ``pyvenv.cfg`` (a virtualenv): `source = ["."]` then measures the
    project and not its environments. Name such a directory as a source to measure it anyway.
    """
    seen: set[Path] = set()
    for root in roots:
        candidates = [root] if root.is_file() else _walk(root)
        for p in candidates:
            if p.suffix not in ROBOT_SUFFIXES or not p.is_file():
                continue
            p = p.resolve()
            if p in seen or any(fnmatch.fnmatch(str(p), pat) for pat in omit):
                continue
            seen.add(p)
            yield p
