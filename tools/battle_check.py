# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Victor Anderssén
"""The checks of `make battle-test`, run against a large Robot Framework code base.

    battle_check.py models DIR...             the model survives every file
    battle_check.py subset DATA_DIR DIR...    what ran is a subset of what the model has
    battle_check.py verdicts PLAIN LISTENED   the listener changed no test's status

Each prints one violation per line and exits 1 if there is any.
"""

from __future__ import annotations

import sys
from collections.abc import Iterable
from pathlib import Path

from robot.api import ExecutionResult, ResultVisitor
from robot.result import TestCase

from robotcov.data import CoverageData, combine
from robotcov.model import ROBOT_SUFFIXES, FileModel, analyze_file, find_robot_files


def build_models(roots: list[Path]) -> tuple[list[FileModel], list[str]]:
    """Model every file under ``roots`` with test bodies; a crash is a violation.

    A file Robot rejects comes back as an empty model with ``error`` set: that is the
    contract, not a crash, and is not reported here.
    """
    models, problems = [], []
    for path in find_robot_files(roots):
        try:
            models.append(analyze_file(path, include_tests=True))
        except Exception as e:  # noqa: BLE001 - the point is to find what raises
            problems.append(f"{path}: model crashed: {type(e).__name__}: {e}")
    return models, problems


def outside_model(models: Iterable[FileModel], data: CoverageData, roots: list[Path]) -> list[str]:
    """Everything the data records that the static model of that file does not have.

    ``report.build`` intersects the two, so such a line is silently dropped from the report:
    this is where a listener/model disagreement about a line number or a source shows up.
    A file outside ``roots`` (a library's own resource, say) or with another suffix is not ours
    to judge.
    """
    by_path = {m.path: m for m in models}
    resolved = [r.resolve() for r in roots]
    problems = []
    recorded = {*data.keywords, *data.lines, *data.arcs}
    for source in sorted(recorded):
        path = Path(source)
        if path.suffix not in ROBOT_SUFFIXES or not any(path.is_relative_to(r) for r in resolved):
            continue
        model = by_path.get(source)
        if model is None:
            problems.append(f"{source}: ran, but the model has no such file")
            continue
        if model.error:
            problems.append(f"{source}: ran, but the model could not read it: {model.error}")
            continue
        keywords = {k.lineno for k in model.keywords}
        problems += [
            f"{source}:{n}: keyword ran, not in the model"
            for n in sorted(data.keywords.get(source, set()) - keywords)
        ]
        problems += [
            f"{source}:{n}: line ran, not in the model"
            for n in sorted(data.lines.get(source, set()) - model.lines)
        ]
        problems += [
            f"{source}:{n}: outcome {label!r} happened, not in the model"
            for n, label in sorted(data.arcs.get(source, set()) - model.arcs)
        ]
    return problems


class _Statuses(ResultVisitor):
    def __init__(self) -> None:
        self.by_name: dict[str, str] = {}

    def visit_test(self, test: TestCase) -> None:
        self.by_name[test.full_name] = test.status


def statuses(output_xml: Path) -> dict[str, str]:
    """Status of every test in an output.xml, by full name."""
    visitor = _Statuses()
    ExecutionResult(str(output_xml)).visit(visitor)
    return visitor.by_name


def verdict_diff(plain: dict[str, str], listened: dict[str, str]) -> list[str]:
    """Tests whose status differs between the run without the listener and the one with it."""
    problems = [
        f"{name}: {plain[name]} without the listener, {listened.get(name, 'missing')} with it"
        for name in sorted(plain)
        if listened.get(name) != plain[name]
    ]
    problems += [
        f"{name}: only ran with the listener" for name in sorted(listened.keys() - plain.keys())
    ]
    return problems


def unhealthy(plain: dict[str, str]) -> list[str]:
    """A run in which most tests fail is a broken environment (a library that does not import
    fails every suite setup), and comparing it with another such run proves nothing: coverage of
    test bodies that never ran is meaningless too."""
    passed = sum(1 for status in plain.values() if status == "PASS")
    if plain and passed * 2 < len(plain):
        return [f"only {passed} of {len(plain)} tests pass without the listener: not a real run"]
    return []


def _finish(problems: list[str], ok: str) -> int:
    for p in problems:
        print(p)
    print(f"{len(problems)} violation(s)" if problems else ok)
    return 1 if problems else 0


def main(argv: list[str]) -> int:
    command, args = (argv[0], argv[1:]) if argv else ("", [])
    # Arguments each command needs at least (verdicts: exactly two).
    needs = {"models": 1, "subset": 2, "verdicts": 2}
    if (
        command not in needs
        or len(args) < needs[command]
        or (command == "verdicts" and len(args) > 2)
    ):
        print(__doc__, file=sys.stderr)
        return 2
    if command == "verdicts":
        plain, listened = statuses(Path(args[0])), statuses(Path(args[1]))
        passed = sum(1 for status in plain.values() if status == "PASS")
        return _finish(
            unhealthy(plain) + verdict_diff(plain, listened),
            f"{len(plain)} test(s), same status ({passed} pass)",
        )
    if command == "models":
        roots = [Path(a) for a in args]
        models, problems = build_models(roots)
        unreadable = sum(1 for m in models if m.error)
        print(f"{len(models)} file(s) modelled, {unreadable} rejected by Robot")
        return _finish(problems, "no crash")
    roots = [Path(a) for a in args[1:]]
    models, problems = build_models(roots)
    problems += outside_model(models, combine(Path(args[0])), roots)
    return _finish(problems, "data is a subset of the model")


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
