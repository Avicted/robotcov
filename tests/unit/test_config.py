"""[tool.robotcov] in pyproject.toml: what is accepted, and the message for what is not."""

from dataclasses import fields
from pathlib import Path

import pytest

from robotcov import config


def load(tmp_path: Path, body: str) -> config.Config:
    (tmp_path / "pyproject.toml").write_text(body)
    return config.load(tmp_path)


def test_no_file_or_no_table_is_the_defaults(tmp_path: Path) -> None:
    assert config.load(tmp_path) == config.Config()
    assert load(tmp_path, '[project]\nname = "x"\n') == config.Config()


def test_every_key_with_the_right_type(tmp_path: Path) -> None:
    cfg = load(
        tmp_path,
        """
[tool.robotcov]
source = ["a", "b"]
omit = ["*/gen/*"]
include_test_files = true
fail_under = 80
data_dir = "out"
""",
    )
    assert cfg == config.Config(
        source=["a", "b"],
        omit=["*/gen/*"],
        include_test_files=True,
        fail_under=80.0,
        data_dir="out",
    )
    assert isinstance(cfg.fail_under, float)  # TOML's 80 is an int


def test_fail_under_may_be_fractional(tmp_path: Path) -> None:
    assert load(tmp_path, "[tool.robotcov]\nfail_under = 82.5\n").fail_under == 82.5


@pytest.mark.parametrize(
    ("line", "message"),
    [
        ('source = "tests"', "[tool.robotcov] source must be a list of strings, not 'tests'"),
        ("source = [1]", "[tool.robotcov] source must be a list of strings, not [1]"),
        ('omit = "*.x"', "[tool.robotcov] omit must be a list of strings, not '*.x'"),
        (
            'include_test_files = "yes"',
            "[tool.robotcov] include_test_files must be true or false, not 'yes'",
        ),
        (
            "include_test_files = 1",
            "[tool.robotcov] include_test_files must be true or false, not 1",
        ),
        ('fail_under = "80"', "[tool.robotcov] fail_under must be a number, not '80'"),
        ("fail_under = true", "[tool.robotcov] fail_under must be a number, not True"),
        ("data_dir = 3", "[tool.robotcov] data_dir must be a string, not 3"),
        ('data_dir = ["a"]', "[tool.robotcov] data_dir must be a string, not ['a']"),
        ("bogus = 1", "unknown [tool.robotcov] keys: bogus"),
    ],
)
def test_a_value_of_the_wrong_type_is_named(tmp_path: Path, line: str, message: str) -> None:
    with pytest.raises(ValueError) as e:
        load(tmp_path, f"[tool.robotcov]\n{line}\n")
    assert str(e.value) == f"{tmp_path / 'pyproject.toml'}: {message}"


def test_robotcov_must_be_a_table(tmp_path: Path) -> None:
    with pytest.raises(ValueError) as e:
        load(tmp_path, "[tool]\nrobotcov = 5\n")
    assert str(e.value) == f"{tmp_path / 'pyproject.toml'}: [tool.robotcov] must be a table"


def test_every_field_has_a_check() -> None:
    """A new Config field without a type check would be accepted unchecked."""
    assert set(config.CHECKS) == {f.name for f in fields(config.Config)}
