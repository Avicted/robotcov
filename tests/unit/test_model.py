from pathlib import Path
from textwrap import dedent

import pytest
from robot.version import VERSION

from robotcov.model import KeywordInfo, analyze_file, find_robot_files

RF_VERSION = tuple(int(x) for x in VERSION.split(".")[:2])


def model(tmp_path: Path, text: str, name: str = "k.resource", include_tests: bool = False):
    path = tmp_path / name
    path.write_text(dedent(text).lstrip("\n"))
    return analyze_file(path, include_tests)


def test_keywords_and_plain_statements(tmp_path: Path) -> None:
    m = model(
        tmp_path,
        """
        *** Keywords ***
        One
            [Documentation]    not executable
            [Arguments]    ${x}
            Log    ${x}
            ${v} =    Set Variable
            ...    1
            RETURN    ${v}

        Two
            VAR    ${y}    1
            [Teardown]    Log    bye
        """,
    )
    assert m.keywords == [KeywordInfo("One", 2), KeywordInfo("Two", 10)]
    # the continuation line (7) is part of the statement that starts on line 6
    assert m.lines == {5, 6, 8, 11, 12}
    assert m.arcs == set()


def test_if_else_chain_and_implicit_else(tmp_path: Path) -> None:
    m = model(
        tmp_path,
        """
        *** Keywords ***
        K
            IF    ${a}
                Log    a
            ELSE IF    ${b}
                Log    b
            ELSE
                Log    c
            END
            IF    ${a}
                Log    only
            END
            IF    ${a}    Log    inline
        """,
    )
    # ELSE IF and ELSE headers are branch outcomes, not statements
    assert m.lines == {3, 4, 6, 8, 10, 11, 13}
    assert m.arcs == {
        (3, "if"),
        (5, "else-if"),
        (7, "else"),
        (10, "if"),
        (10, "else-implicit"),
        (13, "if"),
        (13, "else-implicit"),
    }


def test_loops_try_and_group(tmp_path: Path) -> None:
    m = model(
        tmp_path,
        """
        *** Keywords ***
        K
            FOR    ${i}    IN    1    2
                Log    ${i}
            END
            WHILE    ${x}    limit=3
                Log    w
            END
            TRY
                Fail    boom
            EXCEPT    boom
                Log    caught
            ELSE
                Log    fine
            FINALLY
                Log    done
            END
        """,
    )
    assert m.lines == {3, 4, 6, 7, 9, 10, 12, 14, 16}
    assert m.arcs == {
        (3, "for-body"),
        (3, "for-skip"),
        (6, "while-body"),
        (6, "while-skip"),
        (11, "except"),
        (13, "else"),
        (15, "finally"),
    }


@pytest.mark.skipif(RF_VERSION < (7, 2), reason="GROUP is new in Robot 7.2")
def test_group(tmp_path: Path) -> None:
    m = model(
        tmp_path,
        """
        *** Keywords ***
        K
            GROUP    named
                Log    in group
            END
        """,
    )
    assert m.lines == {3, 4}
    assert m.arcs == set()


def test_ignore_marker(tmp_path: Path) -> None:
    m = model(
        tmp_path,
        """
        *** Keywords ***
        Kept
            Log    kept
            Log    skipped    # robotcov: ignore
            IF    ${a}    # robotcov: ignore
                Log    nested
            END

        Skipped    # robotcov: ignore
            Log    never counted
        """,
    )
    assert m.keywords == [KeywordInfo("Kept", 2)]
    assert m.lines == {3}
    assert m.arcs == set()


def test_test_bodies_only_when_asked(tmp_path: Path) -> None:
    text = """
        *** Test Cases ***
        T
            Log    in a test
        """
    assert model(tmp_path, text, "t.robot").lines == set()
    assert model(tmp_path, text, "t.robot", include_tests=True).lines == {3}


def test_suite_and_test_fixtures_in_settings_are_lines(tmp_path: Path) -> None:
    # Robot fires a SETUP/TEARDOWN keyword at the setting's own line for each of the four
    # (probed on 7.5.1), so the model must have them or the hits are dropped from the report.
    text = """
        *** Settings ***
        Suite Setup       Log    ss
        Suite Teardown    Log    st
        Test Setup        Log    ts
        Test Teardown     Log    tt

        *** Test Cases ***
        T
            Log    body
        """
    assert model(tmp_path, text, "t.robot").lines == set()
    assert model(tmp_path, text, "t.robot", include_tests=True).lines == {2, 3, 4, 5, 9}


def test_template_rows_are_lines(tmp_path: Path) -> None:
    # A row of a templated test runs the template keyword at the row's first line, as a
    # keyword call would; the `Test Template` and `[Template]` settings themselves do not run.
    text = """
        *** Settings ***
        Test Template    Log

        *** Test Cases ***
        T
            one
            two    x
            ...    y

        U
            [Template]    Log
            three
        """
    assert model(tmp_path, text, "t.robot", include_tests=True).lines == {6, 7, 12}


def test_inline_if_keyword_on_a_continuation_line(tmp_path: Path) -> None:
    # The parser gives the call the IF's line, but Robot reports the keyword at the line it is
    # written on (probed on 7.5.1: lines 3, 4 and 5 ran), so that is the line the model needs.
    text = """
        *** Test Cases ***
        T
            IF    True
            ...    Log    one
            IF    True    Log    two
        """
    assert model(tmp_path, text, "t.robot", include_tests=True).lines == {3, 4, 5}


def test_a_fixture_set_to_none_is_not_a_line(tmp_path: Path) -> None:
    # `NONE`, in any case, switches the fixture off: Robot runs nothing (probed on 7.5.1).
    text = """
        *** Settings ***
        Suite Setup       NONE
        Test Teardown     none

        *** Test Cases ***
        T
            [Setup]    NONE
            Log    body
        """
    assert model(tmp_path, text, "t.robot", include_tests=True).lines == {8}


def test_find_robot_files(tmp_path: Path) -> None:
    (tmp_path / "a").mkdir()
    for name in ("a/x.robot", "a/y.resource", "a/z.py", "skip.robot"):
        (tmp_path / name).write_text("")
    found = {p.name for p in find_robot_files([tmp_path], omit=[str(tmp_path / "skip*")])}
    assert found == {"x.robot", "y.resource"}


def _tree(root: Path, *names: str) -> None:
    for name in names:
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text("")


def test_find_robot_files_skips_what_is_not_the_projects_own(tmp_path: Path) -> None:
    _tree(
        tmp_path,
        "tests/a.resource",
        "tests/sub/b.robot",
        # not the project's own: environments, caches, vendored packages, VCS data
        ".venv/pyvenv.cfg",
        ".venv/lib/site-packages/lib/vendored.resource",
        ".tox/py/x/tox.resource",
        ".git/hooks/h.robot",
        "node_modules/pkg/n.resource",
        "tests/__pycache__/c.robot",
        "tools/envs/py311/pyvenv.cfg",  # a virtualenv under any name
        "tools/envs/py311/lib/site-packages/e.resource",
    )
    found = {p.relative_to(tmp_path).as_posix() for p in find_robot_files([tmp_path])}
    assert found == {"tests/a.resource", "tests/sub/b.robot"}


def test_find_robot_files_never_skips_what_it_was_asked_for(tmp_path: Path) -> None:
    _tree(tmp_path, ".hidden/h.resource", "node_modules/pkg/n.resource", "env/pyvenv.cfg")
    _tree(tmp_path, "env/e.resource", ".dot/x.robot")
    asked = [tmp_path / ".hidden", tmp_path / "node_modules", tmp_path / "env"]
    found = {p.name for p in find_robot_files(asked)}
    assert found == {"h.resource", "n.resource", "e.resource"}
    # a file named on its own is measured wherever it is
    assert [p.name for p in find_robot_files([tmp_path / ".dot" / "x.robot"])] == ["x.robot"]


def test_a_file_that_cannot_be_decoded_is_empty_and_says_why(tmp_path: Path) -> None:
    path = tmp_path / "latin1.resource"
    path.write_bytes(b"*** Keywords ***\nK\n    Log    caf\xe9\n")
    model = analyze_file(path)
    assert (model.keywords, model.lines, model.arcs) == ([], set(), set())
    assert model.error and "utf-8" in model.error


def test_keyword_setup_is_a_line(tmp_path: Path) -> None:
    # Probed against Robot 7.5.1: a keyword's [Setup] is reported as a SETUP item on its line.
    m = model(
        tmp_path,
        """
        *** Keywords ***
        K
            [Setup]    Log    up
            Log    body
            [Teardown]    Log    down
        """,
    )
    assert m.lines == {3, 4, 5}
