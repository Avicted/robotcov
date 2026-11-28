import json
from pathlib import Path

import pytest

from robotcov.data import CoverageData, DataFileError, combine, write


def sample() -> CoverageData:
    data = CoverageData()
    data.add_keyword("/a.resource", 2)
    data.add_line("/a.resource", 3)
    data.add_arc("/a.resource", (4, "if"))
    return data


def test_json_round_trip() -> None:
    data = sample()
    assert CoverageData.from_json(json.loads(json.dumps(data.to_json()))) == data


def test_combine_is_a_union(tmp_path: Path) -> None:
    other = CoverageData()
    other.add_line("/a.resource", 9)
    other.add_line("/b.resource", 1)
    write(sample(), tmp_path)
    write(other, tmp_path)
    merged = combine(tmp_path)
    assert merged.lines == {"/a.resource": {3, 9}, "/b.resource": {1}}
    assert merged.arcs == {"/a.resource": {(4, "if")}}


def test_unknown_version_is_refused() -> None:
    with pytest.raises(ValueError, match="version"):
        CoverageData.from_json({"version": 99})


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ('{"version": 1, "keywords": {}', "Expecting"),  # cut off mid-write
        ("", "Expecting value"),
        ("[]", "top level is not an object"),
        ('{"version": 99}', "unsupported robotcov data version: 99"),
        ('{"version": 1, "keywords": {}, "lines": {}}', "missing 'arcs'"),
        ('{"version": 1, "keywords": {"/a": 5}, "lines": {}, "arcs": {}}', "not iterable"),
        ('{"version": 1, "keywords": {}, "lines": {}, "arcs": {"/a": [[1]]}}', "unpack"),
    ],
)
def test_a_bad_data_file_names_itself(tmp_path: Path, text: str, reason: str) -> None:
    write(sample(), tmp_path)
    bad = tmp_path / "data.host.1.deadbeef.json"
    bad.write_text(text)
    with pytest.raises(DataFileError, match=reason) as e:
        combine(tmp_path)
    assert str(e.value).startswith(f"{bad}: ")


def test_a_data_file_that_is_not_text_is_a_data_file_error(tmp_path: Path) -> None:
    (tmp_path / "data.host.1.deadbeef.json").write_bytes(b"\xff\xfe\x00")
    with pytest.raises(DataFileError, match="data.host.1.deadbeef.json"):
        combine(tmp_path)
