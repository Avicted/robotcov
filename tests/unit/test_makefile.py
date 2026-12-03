"""FROM_REF and TO_REF of Makefile.pre-commit: the defaults, and that both can be overridden."""

import os
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def dry_run(target: str, *args: str, **env: str) -> str:
    """What `make -n TARGET ARGS` would run, with FROM_REF and TO_REF unset unless given in env."""
    base = {k: v for k, v in os.environ.items() if k not in ("FROM_REF", "TO_REF")}
    done = subprocess.run(
        ["make", "-n", "-C", str(ROOT), target, *args],
        env={**base, **env},
        capture_output=True,
        text=True,
        check=True,
    )
    return done.stdout


# Written out by hand: what each target must hand to its tool for a given range.
def commit_check(from_ref: str, to_ref: str) -> str:
    return f"'{from_ref}..{to_ref}' | conventional-commits"


def pr_run(from_ref: str, to_ref: str) -> str:
    return f"--from-ref '{from_ref}' --to-ref '{to_ref}'"


CASES = [("commit-check", commit_check), ("pre-commit-pr-run", pr_run)]


@pytest.mark.parametrize(("target", "expected"), CASES)
def test_the_range_defaults_to_origin_master_and_head(target, expected) -> None:
    assert expected("origin/master", "HEAD") in dry_run(target)


@pytest.mark.parametrize(("target", "expected"), CASES)
def test_both_ends_can_be_overridden_on_the_command_line(target, expected) -> None:
    assert expected("a", "b") in dry_run(target, "FROM_REF=a", "TO_REF=b")


@pytest.mark.parametrize(("target", "expected"), CASES)
def test_overriding_one_end_keeps_the_default_of_the_other(target, expected) -> None:
    assert expected("topic", "HEAD") in dry_run(target, "FROM_REF=topic")
    assert expected("origin/master", "topic") in dry_run(target, "TO_REF=topic")


@pytest.mark.parametrize(("target", "expected"), CASES)
def test_both_ends_can_be_overridden_from_the_environment(target, expected) -> None:
    assert expected("x", "y") in dry_run(target, FROM_REF="x", TO_REF="y")


@pytest.mark.parametrize(
    ("target", "args"),
    [("test-cell", []), ("test-cell", ["RF=7.5.1"]), ("release", []), ("release-publish", [])],
)
def test_a_missing_argument_prints_usage_to_stderr_and_fails(target, args) -> None:
    done = subprocess.run(
        ["make", "-s", "-C", str(ROOT), target, *args],
        capture_output=True,
        text=True,
        env={**os.environ, "ROBOTCOV_IN_CONTAINER": "1"},
    )
    assert done.returncode != 0
    assert done.stderr.startswith(f"usage: make {target} ")
    assert done.stdout == ""
