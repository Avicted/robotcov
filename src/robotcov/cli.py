# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Victor Anderssén
"""The `robotcov` command: run, combine, report."""

from __future__ import annotations

import argparse
import json
import os
import shlex
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

from robotcov import __version__, cobertura, config, htmlreport, report
from robotcov.data import DataFileError, combine, data_files, merge, write
from robotcov.model import analyze_file, find_robot_files

FORMATS = ("term", "html", "xml", "json")


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="robotcov", description="Coverage for Robot Framework keywords."
    )
    p.add_argument("--version", action="version", version=f"robotcov {__version__}")
    p.add_argument("--data-dir", help="where data files go (default .robotcov)")
    sub = p.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="run robot with the listener: robotcov run -- [robot args]")
    run.add_argument("--append", action="store_true", help="keep earlier data files")
    run.add_argument(
        "--runner",
        default=None,
        help="the command to run, split like a shell would, e.g. 'pabot --processes 4' "
        "(default: python -m robot)",
    )
    run.add_argument(
        "--python",
        action="store_true",
        help="run under coverage.py (--branch --parallel-mode) to measure the Python libraries; "
        "then: coverage combine && coverage report",
    )
    run.add_argument("robot_args", nargs=argparse.REMAINDER)

    comb = sub.add_parser("combine", help="merge data files, from other directories too")
    comb.add_argument("paths", nargs="*", type=Path, help="directories with data files to add")

    rep = sub.add_parser("report", help="write coverage reports")
    rep.add_argument("--format", action="append", choices=FORMATS, help="repeat; default term")
    rep.add_argument("--source", action="append", help="directory or file to measure; repeat")
    rep.add_argument("--include-tests", action="store_true", help="measure test case bodies too")
    rep.add_argument("--fail-under", type=float, help="exit 2 below this total percentage")
    rep.add_argument("--html-dir", type=Path, default=Path("htmlcov-robot"))
    rep.add_argument("--xml-file", type=Path, default=Path("robotcov.xml"))
    rep.add_argument("--json-file", type=Path, default=Path("robotcov.json"))
    return p


def _run(args: argparse.Namespace, data_dir: Path) -> int:
    robot_args = list(args.robot_args)
    if robot_args[:1] == ["--"]:  # only the separator; a later `--` belongs to robot
        robot_args = robot_args[1:]
    if not args.append:
        for old in data_dir.glob("data.*.json"):
            old.unlink()
    env = {**os.environ, "ROBOTCOV_DIR": str(data_dir.resolve())}
    runner = shlex.split(args.runner) if args.runner else [sys.executable, "-m", "robot"]
    if args.python:
        if runner[1:2] != ["-m"]:
            print(
                "robotcov: --python needs a runner of the form '<python> -m <module>'",
                file=sys.stderr,
            )
            return 1
        coverage = ["-m", "coverage", "run", "--parallel-mode", "--branch"]
        runner = [runner[0], *coverage, "-m", *runner[2:]]
    return subprocess.call([*runner, "--listener", "robotcov.Listener", *robot_args], env=env)


def _combine(args: argparse.Namespace, data_dir: Path) -> int:
    # One listing, used for both the merge and the delete: a file that appears while this runs
    # (a parallel process finishing) is in neither, and is kept for the next combine.
    olds = data_files(data_dir)
    merged = merge(olds)
    for path in args.paths:
        merged.update(combine(path))
    write(merged, data_dir)  # first: if this fails, nothing has been deleted
    for old in olds:
        old.unlink()
    return 0


def _report(args: argparse.Namespace, cfg: config.Config, data_dir: Path) -> int:
    base = Path.cwd()
    sources = [Path(s) for s in (args.source or cfg.source)]
    include_tests = args.include_tests or cfg.include_test_files
    models = [analyze_file(p, include_tests) for p in find_robot_files(sources, cfg.omit)]
    for m in models:
        if m.error:
            print(f"robotcov: skipped {m.path}: {m.error}", file=sys.stderr)
    if not any(data_dir.glob("data.*.json")):
        print(
            f"robotcov: no data files in {data_dir}: run `robotcov run` first, "
            "or point --data-dir at the right place",
            file=sys.stderr,
        )
        return 1
    data = combine(data_dir)
    recorded = {*data.keywords, *data.lines, *data.arcs}
    if recorded and models and not recorded & {m.path for m in models}:
        print(
            f"robotcov: warning: none of the {len(models)} measured files appears in the data, "
            "so every file reads as 0%. Was the data recorded from another checkout path "
            "(a container, another runner)? Paths are matched as absolute paths.",
            file=sys.stderr,
        )
    rep = report.build(models, data, base)
    formats = args.format or ["term"]
    if "term" in formats:
        print(report.terminal(rep))
    if "html" in formats:
        print(f"HTML report: {htmlreport.write(rep, args.html_dir)}")
    if "xml" in formats:
        args.xml_file.write_text(cobertura.cobertura(rep))
        print(f"XML report: {args.xml_file}")
    if "json" in formats:
        args.json_file.write_text(json.dumps(report.as_json(rep), indent=1) + "\n")
        print(f"JSON report: {args.json_file}")
    fail_under = cfg.fail_under if args.fail_under is None else args.fail_under
    if rep.percent < fail_under:
        print(
            f"robotcov: total {rep.percent:.1f}% is below fail-under {fail_under:g}%",
            file=sys.stderr,
        )
        return 2
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        cfg = config.load(Path.cwd())
    except ValueError as e:
        print(f"robotcov: {e}", file=sys.stderr)
        return 1
    data_dir = Path(args.data_dir or os.environ.get("ROBOTCOV_DIR") or cfg.data_dir)
    if args.command == "run":
        return _run(args, data_dir)
    try:
        if args.command == "combine":
            return _combine(args, data_dir)
        return _report(args, cfg, data_dir)
    except DataFileError as e:
        print(f"robotcov: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
