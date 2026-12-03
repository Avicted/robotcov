"""tools/battle_check.py: the checks `make battle-test` runs on a large Robot code base."""

import importlib.util
import io
from pathlib import Path

import robot

from robotcov.data import CoverageData
from robotcov.model import FileModel, KeywordInfo

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("battle_check", ROOT / "tools" / "battle_check.py")
assert _spec and _spec.loader
battle_check = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(battle_check)


def _model(path: Path) -> FileModel:
    return FileModel(
        str(path),
        keywords=[KeywordInfo("Kw", 3)],
        lines={4, 5},
        arcs={(5, "if"), (5, "else-implicit")},
    )


def _data(path: Path, keywords=(3,), lines=(4,), arcs=((5, "if"),)) -> CoverageData:
    data = CoverageData()
    for n in keywords:
        data.add_keyword(str(path), n)
    for n in lines:
        data.add_line(str(path), n)
    for arc in arcs:
        data.add_arc(str(path), arc)
    return data


def test_data_inside_the_model_is_clean(tmp_path):
    f = tmp_path / "a.resource"
    assert battle_check.outside_model([_model(f)], _data(f), [tmp_path]) == []


def test_each_kind_of_extra_is_reported(tmp_path):
    f = tmp_path / "a.resource"
    data = _data(f, keywords=(3, 9), lines=(4, 7), arcs=((5, "if"), (5, "else")))
    assert battle_check.outside_model([_model(f)], data, [tmp_path]) == [
        f"{f}:9: keyword ran, not in the model",
        f"{f}:7: line ran, not in the model",
        f"{f}:5: outcome 'else' happened, not in the model",
    ]


def test_a_file_the_model_lacks_or_could_not_read_is_reported(tmp_path):
    missing, broken = tmp_path / "missing.robot", tmp_path / "broken.robot"
    data = _data(missing)
    data.update(_data(broken))
    found = battle_check.outside_model([FileModel(str(broken), error="bad")], data, [tmp_path])
    assert found == [
        f"{broken}: ran, but the model could not read it: bad",
        f"{missing}: ran, but the model has no such file",
    ]


def test_files_outside_the_roots_or_of_another_suffix_are_not_judged(tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    elsewhere, other = tmp_path / "x.resource", root / "notes.txt"
    data = _data(elsewhere)
    data.update(_data(other))
    assert battle_check.outside_model([], data, [root]) == []


def _statuses(tmp_path: Path, name: str, body: str) -> dict[str, str]:
    suite = tmp_path / f"{name}.robot"
    suite.write_text(f"*** Test Cases ***\nPasses\n    No Operation\nOther\n    {body}\n")
    xml = tmp_path / f"{name}.xml"
    robot.run(suite, output=xml, log=None, report=None, stdout=io.StringIO())
    return battle_check.statuses(xml)


def test_statuses_and_their_diff(tmp_path):
    same = _statuses(tmp_path, "one", "No Operation")
    other = _statuses(tmp_path, "two", "Fail    boom")
    assert set(same.values()) == {"PASS"}
    assert battle_check.verdict_diff(same, dict(same)) == []
    # The suite is named after the file, so the full names differ: line them up by test.
    renamed = {k.replace("Two", "One"): v for k, v in other.items()}
    assert battle_check.verdict_diff(same, renamed) == [
        "One.Other: PASS without the listener, FAIL with it"
    ]


def test_a_test_in_only_one_run_is_reported():
    assert battle_check.verdict_diff({"S.A": "PASS"}, {}) == [
        "S.A: PASS without the listener, missing with it"
    ]
    assert battle_check.verdict_diff({}, {"S.A": "PASS"}) == ["S.A: only ran with the listener"]


def test_a_run_in_which_most_tests_fail_is_not_a_real_run():
    mostly_failing = {"S.A": "PASS", "S.B": "FAIL", "S.C": "FAIL"}
    assert battle_check.unhealthy(mostly_failing) == [
        "only 1 of 3 tests pass without the listener: not a real run"
    ]
    assert battle_check.unhealthy({"S.A": "PASS", "S.B": "FAIL"}) == []  # half is the limit
    assert battle_check.unhealthy({}) == []


def test_a_model_that_crashes_is_a_violation(tmp_path, monkeypatch):
    (tmp_path / "a.robot").write_text("*** Test Cases ***\nT\n    No Operation\n")

    def boom(*_args, **_kwargs):
        raise RuntimeError("bang")

    monkeypatch.setattr(battle_check, "analyze_file", boom)
    models, problems = battle_check.build_models([tmp_path])
    assert models == []
    assert problems == [f"{tmp_path / 'a.robot'}: model crashed: RuntimeError: bang"]


def test_a_file_robot_rejects_is_not_a_crash(tmp_path):
    (tmp_path / "bad.robot").write_bytes(b"*** Test Cases ***\n\xff\xfe\n")
    models, problems = battle_check.build_models([tmp_path])
    assert problems == []
    assert [bool(m.error) for m in models] == [True]


def test_wrong_arguments_print_the_usage_and_exit_2(capsys):
    for argv in (
        [],
        ["nope"],
        ["models"],
        ["subset", "data"],
        ["verdicts", "a"],
        ["verdicts", *"abc"],
    ):
        assert battle_check.main(argv) == 2, argv
    assert "battle_check.py models" in capsys.readouterr().err


def test_models_command_exits_0_on_clean_files_and_1_on_a_crash(tmp_path, monkeypatch, capsys):
    (tmp_path / "a.robot").write_text("*** Test Cases ***\nT\n    No Operation\n")
    assert battle_check.main(["models", str(tmp_path)]) == 0
    assert "1 file(s) modelled, 0 rejected by Robot" in capsys.readouterr().out

    def boom(*_args, **_kwargs):
        raise RuntimeError("bang")

    monkeypatch.setattr(battle_check, "analyze_file", boom)
    assert battle_check.main(["models", str(tmp_path)]) == 1
