import json
from pathlib import Path

import pytest

from robotcov.cli import main
from robotcov.data import CoverageData, combine, write

QUIET = ["--output", "NONE", "--log", "NONE", "--report", "NONE"]


@pytest.fixture
def in_flow(flow: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.chdir(flow)
    return flow


def test_run_then_report(in_flow: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    d = str(tmp_path / "d")
    assert main(["--data-dir", d, "run", "--", *QUIET, "suite.robot"]) == 0
    capsys.readouterr()
    json_file = tmp_path / "r.json"
    assert main(["--data-dir", d, "report", "--format", "json", "--json-file", str(json_file)]) == 0
    assert json.loads(json_file.read_text())["percent"] == 62.5


def test_fail_under(in_flow: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    d = str(tmp_path / "d")
    main(["--data-dir", d, "run", "--", *QUIET, "suite.robot"])
    assert main(["--data-dir", d, "report", "--fail-under", "60"]) == 0
    assert main(["--data-dir", d, "report", "--fail-under", "70"]) == 2
    assert "below fail-under" in capsys.readouterr().err


def test_run_replaces_earlier_data_unless_append(in_flow: Path, tmp_path: Path) -> None:
    d = tmp_path / "d"
    args = ["--data-dir", str(d)]
    main([*args, "run", "--", *QUIET, "--test", "Normal", "suite.robot"])
    main([*args, "run", "--", *QUIET, "--test", "Normal", "suite.robot"])
    assert len(list(d.glob("data.*.json"))) == 1
    main([*args, "run", "--append", "--", *QUIET, "--test", "Normal", "suite.robot"])
    assert len(list(d.glob("data.*.json"))) == 2
    main([*args, "combine"])
    assert len(list(d.glob("data.*.json"))) == 1


def test_combine_adds_other_directories(in_flow: Path, tmp_path: Path) -> None:
    for name, test in (("a", "Normal"), ("b", "Failing Keyword")):
        main(
            ["--data-dir", str(tmp_path / name), "run", "--", *QUIET, "--test", test, "suite.robot"]
        )
    main(["--data-dir", str(tmp_path / "a"), "combine", str(tmp_path / "b")])
    out = tmp_path / "r.json"
    main(["--data-dir", str(tmp_path / "a"), "report", "--format", "json", "--json-file", str(out)])
    assert json.loads(out.read_text())["files"]["flow.resource"]["keywords"]["missing"] == [
        "Unused"
    ]


def test_a_failed_combine_keeps_the_data(in_flow: Path, tmp_path: Path) -> None:
    d = tmp_path / "d"
    main(["--data-dir", str(d), "run", "--", *QUIET, "suite.robot"])
    before = {p.name: p.read_text() for p in d.glob("data.*.json")}

    def full_disk(data: object, directory: Path) -> Path:
        raise OSError("no space left on device")

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr("robotcov.cli.write", full_disk)
        with pytest.raises(OSError):
            main(["--data-dir", str(d), "combine"])
    assert {p.name: p.read_text() for p in d.glob("data.*.json")} == before


def test_combine_keeps_a_data_file_that_arrives_while_it_runs(
    in_flow: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A process of a parallel run can end at any moment; a file not merged is not deleted."""
    d = tmp_path / "d"
    main(["--data-dir", str(d), "run", "--", *QUIET, "suite.robot"])
    late = CoverageData()
    late.add_line("/late.resource", 7)
    late_path: list[Path] = []
    real = CoverageData.from_json

    def from_json(raw: dict[str, object]) -> CoverageData:
        if not late_path:  # a process finishes after combine has read the first file
            late_path.append(write(late, d))
        return real(raw)  # type: ignore[arg-type]

    monkeypatch.setattr(CoverageData, "from_json", staticmethod(from_json))
    assert main(["--data-dir", str(d), "combine"]) == 0
    monkeypatch.undo()
    assert late_path[0].is_file(), "the late file was deleted without being merged"
    assert len(list(d.glob("data.*.json"))) == 2  # the merged file, and the late one
    assert combine(d).lines["/late.resource"] == {7}


@pytest.mark.parametrize("command", [["report"], ["combine"]])
def test_a_bad_data_file_is_an_error_not_a_traceback(
    in_flow: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str], command: list[str]
) -> None:
    d = tmp_path / "d"
    main(["--data-dir", str(d), "run", "--", *QUIET, "suite.robot"])
    good = {p.name: p.read_text() for p in d.glob("data.*.json")}
    bad = d / "data.host.1.deadbeef.json"
    bad.write_text('{"version": 1, "keywords": {}')
    capsys.readouterr()
    assert main(["--data-dir", str(d), *command]) == 1
    err = capsys.readouterr().err
    assert err.startswith(f"robotcov: {bad}: ")
    assert "Traceback" not in err
    # nothing was deleted or merged: the good file is still there, untouched
    assert {p.name: p.read_text() for p in d.glob("data.*.json") if p != bad} == good


def test_report_skips_and_names_a_file_it_cannot_read(
    in_flow: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    d = str(tmp_path / "d")
    main(["--data-dir", d, "run", "--", *QUIET, "suite.robot"])
    (tmp_path / "bad.resource").write_bytes(b"*** Keywords ***\nK\n    Log    caf\xe9\n")
    capsys.readouterr()
    assert main(["--data-dir", d, "report", "--source", str(tmp_path), "--source", "."]) == 0
    assert "skipped" in capsys.readouterr().err


def test_report_warns_when_no_data_matches_the_files(
    in_flow: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    d = str(tmp_path / "d")
    main(["--data-dir", d, "run", "--", *QUIET, "suite.robot"])
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    (elsewhere / "other.resource").write_text("*** Keywords ***\nK\n    Log    x\n")
    capsys.readouterr()
    assert main(["--data-dir", d, "report", "--source", str(elsewhere)]) == 0
    assert "none of the 1 measured files" in capsys.readouterr().err
    # the same data against the files it came from: no warning
    assert main(["--data-dir", d, "report"]) == 0
    assert "none of the" not in capsys.readouterr().err


def test_unknown_config_key(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "pyproject.toml").write_text("[tool.robotcov]\nbogus = 1\n")
    monkeypatch.chdir(tmp_path)
    assert main(["report"]) == 1


def test_python_wraps_the_runner_in_coverage(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[list[str]] = []
    monkeypatch.setattr("subprocess.call", lambda cmd, env: calls.append(cmd) or 0)
    d = ["--data-dir", str(tmp_path)]
    assert main([*d, "run", "--python", "--runner", "py -m pabot.pabot -p 2", "--", "tests"]) == 0
    assert calls[0] == [
        *["py", "-m", "coverage", "run", "--parallel-mode", "--branch"],
        *["-m", "pabot.pabot", "-p", "2", "--listener", "robotcov.Listener", "tests"],
    ]
    assert main([*d, "run", "--python", "--runner", "pabot", "--", "tests"]) == 1


def test_runner_is_split_like_a_shell(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[list[str]] = []
    monkeypatch.setattr("subprocess.call", lambda cmd, env: calls.append(cmd) or 0)
    d = ["--data-dir", str(tmp_path)]
    runner = "'/opt/My Projects/venv/bin/python' -m robot"
    assert main([*d, "run", "--runner", runner, "--", "tests"]) == 0
    assert calls[0][:3] == ["/opt/My Projects/venv/bin/python", "-m", "robot"]


def test_only_the_first_double_dash_is_the_separator(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[list[str]] = []
    monkeypatch.setattr("subprocess.call", lambda cmd, env: calls.append(cmd) or 0)
    assert main(["--data-dir", str(tmp_path), "run", "--", "--variable", "X:--", "--", "t"]) == 0
    assert calls[0][-4:] == ["--variable", "X:--", "--", "t"]


def test_report_without_data_is_an_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["--data-dir", str(tmp_path / "nothing"), "report"]) == 1
    assert "no data files" in capsys.readouterr().err


def test_version(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as e:
        main(["--version"])
    assert e.value.code == 0
    assert capsys.readouterr().out.startswith("robotcov ")
