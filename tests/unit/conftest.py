import io
from pathlib import Path

import pytest
import robot

from robotcov import Listener
from robotcov.data import CoverageData, combine

FIXTURES = Path(__file__).parent.parent / "fixtures"


def run_suite(suite: Path, out: Path, **options: object) -> int:
    """Run a suite in-process with the listener, writing its data file into ``out``."""
    return robot.run(
        suite,
        listener=Listener(str(out)),
        output=None,
        log=None,
        report=None,
        stdout=io.StringIO(),
        **options,
    )


@pytest.fixture
def flow() -> Path:
    return FIXTURES / "flow"


@pytest.fixture
def flow_data(flow: Path, tmp_path: Path) -> CoverageData:
    run_suite(flow / "suite.robot", tmp_path / "data")
    return combine(tmp_path / "data")
