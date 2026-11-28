# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Victor Anderssén
"""The Robot Framework listener that records what a run executed (listener API v3).

Robot reports an item that did not run (an untaken IF branch, everything after a failure,
the rest of a failed keyword) with the status NOT RUN, and it still calls the listener for it. So
nothing is recorded straight into the data: every item opens a frame, events go into the
innermost frame (a set, so a loop of a million iterations holds each event once), and a frame
is merged into its parent only if its item did run.

That also settles the cases where a reached statement reports NOT RUN: an inline IF whose
condition is false, and a FOR over an empty list. The statement itself is recorded in the
frame around it, which did run.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from robot.running.context import EXECUTION_CONTEXTS

from robotcov.data import DATA_DIR, CoverageData, write

NOT_RUN = "NOT RUN"

# Body items that are one line of the file. Branches and iterations are not: they are arcs.
_STATEMENTS = {"KEYWORD", "SETUP", "TEARDOWN", "VAR", "RETURN", "BREAK", "CONTINUE"}
_IF_LABELS = {"IF": "if", "ELSE IF": "else-if", "ELSE": "else"}
_TRY_LABELS = {"EXCEPT": "except", "ELSE": "else", "FINALLY": "finally"}

# Robot calls start_body_item for these but end_body_item only for some, so they open no frame.
# Their own end_if, end_for, ... carry what we need.
_CONTAINERS = {"IF/ELSE ROOT", "TRY/EXCEPT ROOT", "FOR", "WHILE", "GROUP"}

Event = tuple[str, str, Any]  # (kind, source, lineno | (lineno, label))


class Listener:
    ROBOT_LISTENER_API_VERSION = 3

    def __init__(self, directory: str | None = None) -> None:
        self.directory = Path(directory or os.environ.get("ROBOTCOV_DIR") or DATA_DIR)
        self.data = CoverageData()
        self._frames: list[set[Event]] = []
        self._dry_run = False
        # Path.resolve is a system call, and every body item asks for its file: once per source.
        self._resolved: dict[str, str] = {}

    def _resolve(self, source: Any) -> str:
        key = str(source)
        if key not in self._resolved:
            self._resolved[key] = str(Path(source).resolve())
        return self._resolved[key]

    def _source(self, item: Any) -> str | None:
        source = getattr(item, "source", None)
        return self._resolve(source) if source else None

    def start_suite(self, data: Any, result: Any) -> None:
        # A dry run executes nothing; what it reports would be taken for coverage.
        self._dry_run = self._dry_run or EXECUTION_CONTEXTS.current.dry_run

    # Frames ---------------------------------------------------------------------------

    def _event(self, kind: str, source: str | None, value: Any) -> None:
        if source is None:
            return
        if self._frames:
            self._frames[-1].add((kind, source, value))
        else:
            self._commit({(kind, source, value)})

    def _commit(self, events: set[Event]) -> None:
        for kind, source, value in events:
            if kind == "keyword":
                self.data.add_keyword(source, value)
            elif kind == "line":
                self.data.add_line(source, value)
            else:
                self.data.add_arc(source, value)

    def _pop(self, status: str) -> None:
        events = self._frames.pop()
        if status == NOT_RUN:
            return
        if self._frames:
            self._frames[-1].update(events)
        else:
            self._commit(events)

    # User keywords --------------------------------------------------------------------

    def start_user_keyword(self, data: Any, implementation: Any, result: Any) -> None:
        self._frames.append(set())
        lineno = implementation.lineno
        if implementation.source and lineno:
            self._event("keyword", self._resolve(implementation.source), lineno)

    def end_user_keyword(self, data: Any, implementation: Any, result: Any) -> None:
        self._pop(result.status)
        # With this method implemented Robot reports the call through it and not through
        # end_body_item, so the line that made the call is recorded here (`data` is the call).
        if result.status != NOT_RUN and data.lineno:
            self._event("line", self._source(data), data.lineno)

    # Body items: statements, and the branches and iterations of control structures ----

    def start_body_item(self, data: Any, result: Any) -> None:
        if data.type not in _CONTAINERS:
            self._frames.append(set())

    def end_body_item(self, data: Any, result: Any) -> None:
        if data.type in _CONTAINERS:
            return
        try:
            source, lineno, kind = self._source(data), data.lineno, data.type
            if lineno:
                if kind in _STATEMENTS:
                    self._event("line", source, lineno)
                self._structure(source, lineno, kind, data)
        finally:
            # Robot logs a listener error and carries on; a frame left open would take every
            # later event of the run into the wrong parent.
            self._pop(result.status)

    def _structure(self, source: str | None, lineno: int, kind: str, data: Any) -> None:
        owner = type(data).__name__
        if owner == "IfBranch":
            self._event("arc", source, (lineno, _IF_LABELS[kind]))
        elif owner == "TryBranch":
            if kind == "TRY":
                self._event("line", source, lineno)
            else:
                self._event("arc", source, (lineno, _TRY_LABELS[kind]))
        elif kind == "ITERATION":
            loop = "while" if owner.startswith("While") else "for"
            self._event("arc", source, (lineno, f"{loop}-body"))

    # Control structures, once they have ended -----------------------------------------

    def end_if(self, data: Any, result: Any) -> None:
        source = self._source(data)
        self._event("line", source, data.lineno)
        ran = any(branch.status != NOT_RUN for branch in result.body)
        has_else = any(branch.type == "ELSE" for branch in data.body)
        if not ran and not has_else:
            self._event("arc", source, (data.lineno, "else-implicit"))

    def end_for(self, data: Any, result: Any) -> None:
        self._loop(data, result, "for")

    def end_while(self, data: Any, result: Any) -> None:
        self._loop(data, result, "while")

    def _loop(self, data: Any, result: Any, kind: str) -> None:
        source = self._source(data)
        self._event("line", source, data.lineno)
        if result.status == NOT_RUN:  # reached, but no iteration ran
            self._event("arc", source, (data.lineno, f"{kind}-skip"))

    def end_group(self, data: Any, result: Any) -> None:
        self._event("line", self._source(data), data.lineno)

    # Output ---------------------------------------------------------------------------

    def close(self) -> None:
        if not self._dry_run:
            write(self.data, self.directory)
