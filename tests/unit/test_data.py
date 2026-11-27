import json
from pathlib import Path

import pytest

from robotcov.data import CoverageData, combine, write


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
