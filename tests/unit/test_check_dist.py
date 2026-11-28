"""tools/check_dist.py: the wheel and sdist ship their allowlist and nothing else."""

import importlib.util
import io
import tarfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("check_dist", ROOT / "tools" / "check_dist.py")
assert _spec and _spec.loader
check_dist = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(check_dist)

WHEEL = [
    "robotcov/__init__.py",
    "robotcov/listener.py",
    "robotcov/py.typed",
    "robotcov-0.1.0.dist-info/METADATA",
    "robotcov-0.1.0.dist-info/licenses/LICENSE",
]
SDIST = [
    "robotcov-0.1.0/.gitignore",
    "robotcov-0.1.0/CHANGELOG.md",
    "robotcov-0.1.0/LICENSE",
    "robotcov-0.1.0/PKG-INFO",
    "robotcov-0.1.0/README.md",
    "robotcov-0.1.0/pyproject.toml",
    "robotcov-0.1.0/src/robotcov/listener.py",
    "robotcov-0.1.0/src/robotcov/py.typed",
]


def test_what_is_meant_to_ship_passes() -> None:
    assert check_dist.problems(WHEEL, SDIST) == []


def test_every_stray_file_is_named() -> None:
    sdist = [
        *SDIST,
        "robotcov-0.1.0/CLAUDE.md",
        "robotcov-0.1.0/.robocop_cache/cache.msgpack",
        "robotcov-0.1.0/.env",
        "robotcov-0.1.0/src/robotcov/__pycache__/cli.cpython-314.pyc",
    ]
    wheel = [*WHEEL, "tests/test_x.py", "robotcov/__pycache__/cli.cpython-314.pyc"]
    assert check_dist.problems(wheel, sdist) == [
        "wheel ships tests/test_x.py",
        "wheel ships robotcov/__pycache__/cli.cpython-314.pyc",
        "sdist ships CLAUDE.md",
        "sdist ships .robocop_cache/cache.msgpack",
        "sdist ships .env",
        # under src/robotcov/, so only the cache rule catches it
        "sdist ships src/robotcov/__pycache__/cli.cpython-314.pyc",
    ]


def test_a_missing_license_or_marker_is_named() -> None:
    wheel = [n for n in WHEEL if "LICENSE" not in n and "py.typed" not in n]
    sdist = [n for n in SDIST if not n.endswith(("/LICENSE", "py.typed"))]
    assert check_dist.problems(wheel, sdist) == [
        "wheel lacks robotcov/py.typed",
        "wheel lacks dist-info/licenses/LICENSE",
        "sdist lacks LICENSE",
        "sdist lacks src/robotcov/py.typed",
    ]


def _archives(dist: Path, wheel: list[str], sdist: list[str]) -> None:
    dist.mkdir()
    with zipfile.ZipFile(dist / "robotcov-0.1.0-py3-none-any.whl", "w") as z:
        z.writestr("robotcov/", "")  # a directory entry, as some builders write
        for name in wheel:
            z.writestr(name, "")
    with tarfile.open(dist / "robotcov-0.1.0.tar.gz", "w:gz") as t:
        for directory in ("robotcov-0.1.0", "robotcov-0.1.0/src", "robotcov-0.1.0/src/robotcov"):
            info = tarfile.TarInfo(directory)
            info.type = tarfile.DIRTYPE
            t.addfile(info)
        for name in sdist:
            t.addfile(tarfile.TarInfo(name), io.BytesIO(b""))


def test_main_reads_real_archives(tmp_path: Path, capsys) -> None:  # type: ignore[no-untyped-def]
    _archives(tmp_path / "good", WHEEL, SDIST)
    assert check_dist.main(tmp_path / "good") == 0
    _archives(tmp_path / "bad", WHEEL, [*SDIST, "robotcov-0.1.0/CLAUDE.md"])
    assert check_dist.main(tmp_path / "bad") == 1
    assert "check_dist: sdist ships CLAUDE.md" in capsys.readouterr().out


def test_main_wants_exactly_one_of_each(tmp_path: Path, capsys) -> None:  # type: ignore[no-untyped-def]
    (tmp_path / "empty").mkdir()
    assert check_dist.main(tmp_path / "empty") == 1
    assert "want one wheel and one sdist" in capsys.readouterr().out
