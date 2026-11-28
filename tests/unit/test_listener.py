import io
from pathlib import Path

import pytest
import robot
from conftest import FIXTURES
from conftest import run_suite as run

from robotcov import Listener
from robotcov.data import combine


def rel(by_source: dict[str, set], base: Path) -> dict[str, set]:
    return {str(Path(s).relative_to(base)): v for s, v in by_source.items()}


def test_flow_fixture(tmp_path: Path) -> None:
    flow = FIXTURES / "flow"
    assert run(flow / "suite.robot", tmp_path) == 0
    data = combine(tmp_path)

    # Used (2) and Fails Early (34) were called; Unused (31) was not.
    assert rel(data.keywords, flow) == {"flow.resource": {2, 34}}
    lines = rel(data.lines, flow)["flow.resource"]
    # Not run: the ELSE IF/ELSE bodies (7, 9), the body of the empty FOR (13), the TRY's ELSE
    # (23), the line after a failure (36), the unused keyword (32); 28 continues line 27.
    assert lines == {3, 4, 5, 11, 12, 15, 16, 18, 19, 21, 25, 27, 29, 35}
    assert rel(data.arcs, flow)["flow.resource"] == {
        (4, "if"),  # IF ${TRUE} taken
        (11, "else-implicit"),  # inline IF without ELSE, condition false
        (12, "for-skip"),  # FOR over an empty list
        (15, "for-body"),
        (20, "except"),
        (24, "finally"),
    }


def test_test_files_are_recorded_too(tmp_path: Path) -> None:
    flow = FIXTURES / "flow"
    run(flow / "suite.robot", tmp_path)
    # Filtering to the files a project cares about is the report's job.
    assert rel(combine(tmp_path).lines, flow)["suite.robot"] == {6, 7, 10}


def test_an_error_in_one_item_does_not_unbalance_the_frames(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    flow = FIXTURES / "flow"
    listener = Listener(str(tmp_path))
    real = Listener._structure
    failed: list[int] = []

    def flaky(self: Listener, source: str | None, lineno: int, kind: str, data: object) -> None:
        if not failed:
            failed.append(lineno)
            raise RuntimeError("probe")
        real(self, source, lineno, kind, data)

    monkeypatch.setattr(Listener, "_structure", flaky)
    robot.run(
        flow / "suite.robot",
        listener=listener,
        output=None,
        log=None,
        report=None,
        stdout=io.StringIO(),
    )
    assert failed
    assert listener._frames == []  # every frame that opened was closed
    # The keywords are credited whatever happened to the first item.
    assert rel(listener.data.keywords, flow) == {"flow.resource": {2, 34}}


def test_dry_run_records_nothing(tmp_path: Path) -> None:
    run(FIXTURES / "flow" / "suite.robot", tmp_path, dryrun=True)
    assert not list(tmp_path.glob("data.*.json"))


def test_each_run_writes_its_own_file_and_combine_merges(tmp_path: Path) -> None:
    flow = FIXTURES / "flow"
    run(flow / "suite.robot", tmp_path / "d", test=["Failing Keyword"])
    run(flow / "suite.robot", tmp_path / "d", test=["Normal"])
    assert len(list((tmp_path / "d").glob("data.*.json"))) == 2
    assert rel(combine(tmp_path / "d").keywords, flow) == {"flow.resource": {2, 34}}


@pytest.mark.parametrize("test, expected", [("Normal", {2}), ("Failing Keyword", {34})])
def test_only_the_keywords_of_the_selected_test(tmp_path: Path, test: str, expected: set) -> None:
    flow = FIXTURES / "flow"
    run(flow / "suite.robot", tmp_path, test=[test])
    assert rel(combine(tmp_path).keywords, flow) == {"flow.resource": expected}


def test_a_long_loop_holds_each_event_once(tmp_path: Path) -> None:
    suite = tmp_path / "loop.robot"
    suite.write_text(
        "*** Test Cases ***\nT\n    Spin\n\n*** Keywords ***\nSpin\n"
        "    FOR    ${i}    IN RANGE    3000\n        Log    ${i}\n    END\n"
    )
    listener = Listener(str(tmp_path / "d"))
    biggest = 0
    pop = Listener._pop

    def watching(self: Listener, status: str) -> None:
        nonlocal biggest
        biggest = max(biggest, max((len(f) for f in self._frames), default=0))
        pop(self, status)

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(Listener, "_pop", watching)
        robot.run(
            suite, listener=listener, output=None, log=None, report=None, stdout=io.StringIO()
        )
    assert biggest < 20  # a list would hold about 6000 events here
    assert rel(listener.data.lines, tmp_path)["loop.robot"] == {3, 7, 8}


def test_the_line_of_a_user_keyword_call_counts_only_if_it_ran(tmp_path: Path) -> None:
    # Probed on Robot 7.5.1: a listener with start/end_user_keyword is not given the call
    # through end_body_item, so the call line must come from end_user_keyword.
    suite = tmp_path / "nested.robot"
    suite.write_text(
        "*** Test Cases ***\n"  # 1
        "T\n"  # 2
        "    Outer\n"  # 3: ran
        "\n"  # 4
        "*** Keywords ***\n"  # 5
        "Outer\n"  # 6
        "    Inner\n"  # 7: ran
        "    Fail    stop\n"  # 8: ran, and fails
        "    Inner\n"  # 9: NOT RUN, after the failure
        "\n"  # 10
        "Inner\n"  # 11
        "    Log    y\n"  # 12: ran
    )
    run(suite, tmp_path / "d")
    data = combine(tmp_path / "d")
    assert rel(data.lines, tmp_path)["nested.robot"] == {3, 7, 8, 12}
    assert rel(data.keywords, tmp_path)["nested.robot"] == {6, 11}


def test_a_source_is_resolved_once_not_once_per_event(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Path.resolve is a system call; a loop of 50 calls would otherwise make hundreds."""
    (tmp_path / "k.resource").write_text("*** Keywords ***\nStep\n    No Operation\n")
    (tmp_path / "s.robot").write_text(
        "*** Settings ***\nResource    k.resource\n"
        "*** Test Cases ***\nLoop\n    FOR    ${i}    IN RANGE    50\n        Step\n    END\n"
    )
    resolved: list[str] = []

    class Counting(type(Path())):  # type: ignore[misc]
        def resolve(self, strict: bool = False) -> "Counting":
            resolved.append(str(self))
            return super().resolve(strict)  # type: ignore[no-any-return]

    monkeypatch.setattr("robotcov.listener.Path", Counting)
    assert run(tmp_path / "s.robot", tmp_path / "d") == 0
    monkeypatch.undo()

    data = combine(tmp_path / "d")
    assert {Path(s).name for s in data.lines} == {"k.resource", "s.robot"}
    # the data, unchanged: the keyword ran, the loop body, and the call on every iteration
    assert data.keywords[str(tmp_path / "k.resource")] == {2}
    assert sorted(resolved) == sorted({str(tmp_path / "k.resource"), str(tmp_path / "s.robot")})
