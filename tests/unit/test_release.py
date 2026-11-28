"""tools/release.py: the version bump, the CHANGELOG cut and the checks of a release."""

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("release", ROOT / "tools" / "release.py")
assert _spec and _spec.loader
release = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(release)

CHANGELOG = """\
# Changelog

## [Unreleased]

### Added
- A thing.
  continued here.

## [0.1.0] - 2026-01-02

### Added
- The first thing.
"""

README = """\
# x

    uv add --dev git+https://github.com/o/robotcov@v0.1.0
    # or: pip install git+https://github.com/o/robotcov@v0.1.0

Not a tag line: robotcov@main, and v0.1.0 alone.
"""


@pytest.fixture
def tree(tmp_path: Path) -> Path:
    (tmp_path / "src/robotcov").mkdir(parents=True)
    (tmp_path / "pyproject.toml").write_text('[project]\nname = "x"\nversion = "0.1.0"\n')
    (tmp_path / "src/robotcov/__init__.py").write_text('"""x"""\n__version__ = "0.1.0"\n')
    (tmp_path / "CHANGELOG.md").write_text(CHANGELOG)
    (tmp_path / "README.md").write_text(README)
    return tmp_path


@pytest.mark.parametrize(
    "version, kind, expected",
    [
        ("0.1.0", "patch", "0.1.1"),
        ("0.1.9", "minor", "0.2.0"),
        ("0.9.9", "major", "1.0.0"),
        ("0.0.0", "minor", "0.1.0"),  # the first release, no tag yet
    ],
)
def test_bump(version: str, kind: str, expected: str) -> None:
    assert release.bump(version, kind) == expected


def test_bump_rejects_nonsense() -> None:
    with pytest.raises(release.ReleaseError):
        release.bump("0.1.0", "huge")
    with pytest.raises(release.ReleaseError):
        release.bump("0.1", "patch")


def test_latest_tag_is_by_number_and_ignores_other_tags() -> None:
    tags = ["v0.9.0", "v0.10.0", "v0.2.0", "latest", "v1.0", "v0.11.0-rc1", "x0.99.0"]
    assert release.latest_tag(tags) == "v0.10.0"
    assert release.latest_tag(["latest", "v1"]) is None
    assert release.latest_tag([]) is None


def test_latest_command(capsys: pytest.CaptureFixture[str]) -> None:
    assert release.main(["latest", "v0.2.0", "v0.10.0", "junk"]) == 0
    assert release.main(["latest"]) == 0
    assert capsys.readouterr().out == "v0.10.0\n\n"


def test_cut_changelog_moves_the_entries_and_leaves_an_empty_unreleased() -> None:
    cut = release.cut_changelog(CHANGELOG, "0.2.0", "2026-03-04")
    assert "## [Unreleased]\n\n## [0.2.0] - 2026-03-04\n\n### Added\n- A thing." in cut
    assert cut.index("## [0.2.0]") < cut.index("## [0.1.0]")
    assert release.notes(cut, "0.2.0") == "### Added\n- A thing.\n  continued here.\n"


def test_cut_changelog_refuses_a_release_without_notes() -> None:
    empty = CHANGELOG.replace("### Added\n- A thing.\n  continued here.\n\n", "")
    with pytest.raises(release.ReleaseError, match="nothing under"):
        release.cut_changelog(empty, "0.2.0", "2026-03-04")
    with pytest.raises(release.ReleaseError, match="already has"):
        release.cut_changelog(CHANGELOG, "0.1.0", "2026-03-04")


def test_notes_are_one_version_only() -> None:
    assert release.notes(CHANGELOG, "0.1.0") == "### Added\n- The first thing.\n"
    with pytest.raises(release.ReleaseError):
        release.notes(CHANGELOG, "0.3.0")


def test_bump_command_edits_all_four_files(tree: Path, capsys: pytest.CaptureFixture[str]) -> None:
    args = ["--root", str(tree), "bump", "minor", "--base", "v0.1.0", "--date", "2026-03-04"]
    assert release.main(args) == 0
    assert capsys.readouterr().out == "0.2.0\n"
    assert release.read_version(tree) == ("0.2.0", "0.2.0")
    assert "## [0.2.0] - 2026-03-04" in (tree / "CHANGELOG.md").read_text()
    assert release.main(["--root", str(tree), "check", "v0.2.0"]) == 0


def test_bump_rewrites_both_install_lines_and_nothing_else_in_the_readme(tree: Path) -> None:
    release.set_version(tree, "0.2.0")
    new = (tree / "README.md").read_text()
    assert new.count("robotcov@v0.2.0") == 2
    assert "v0.1.0" not in new.replace("and v0.1.0 alone", "")  # the prose is left as it was
    assert "robotcov@main, and v0.1.0 alone." in new


def test_a_readme_without_an_install_tag_refuses_the_bump_and_changes_nothing(tree: Path) -> None:
    (tree / "README.md").write_text("# x\n\nInstall it somehow.\n")
    before = {p: p.read_text() for p in tree.rglob("*") if p.is_file()}
    args = ["--root", str(tree), "bump", "patch", "--base", "v0.1.0", "--date", "2026-03-04"]
    assert release.main(args) == 1
    assert {p: p.read_text() for p in tree.rglob("*") if p.is_file()} == before


def test_check_rejects_a_readme_that_installs_another_tag(tree: Path) -> None:
    assert release.check(tree, "v0.1.0") == "0.1.0"
    stale = README.replace("robotcov@v0.1.0\n    #", "robotcov@v0.0.9\n    #")
    (tree / "README.md").write_text(stale)
    with pytest.raises(release.ReleaseError, match="README.md installs robotcov@v0.0.9, "):
        release.check(tree, "v0.1.0")
    (tree / "README.md").write_text("no install line\n")
    with pytest.raises(release.ReleaseError, match="installs no tag"):
        release.check(tree, "v0.1.0")


def test_a_refused_bump_changes_nothing(tree: Path) -> None:
    (tree / "CHANGELOG.md").write_text("## [Unreleased]\n\n## [0.1.0] - 2026-01-02\n")
    before = {p: p.read_text() for p in tree.rglob("*") if p.is_file()}
    assert release.main(["--root", str(tree), "bump", "patch", "--base", "v0.1.0"]) == 1
    assert {p: p.read_text() for p in tree.rglob("*") if p.is_file()} == before


def test_first_release_without_a_tag_is_0_1_0(tree: Path) -> None:
    (tree / "pyproject.toml").write_text('[project]\nversion = "0.0.0"\n')
    (tree / "CHANGELOG.md").write_text("## [Unreleased]\n\n### Added\n- First.\n")
    assert release.main(["--root", str(tree), "bump", "minor", "--date", "2026-03-04"]) == 0
    assert release.read_version(tree)[0] == "0.1.0"


def test_check_catches_a_tag_that_disagrees(tree: Path) -> None:
    assert release.check(tree, "v0.1.0") == "0.1.0"
    with pytest.raises(release.ReleaseError, match="pyproject.toml says 0.1.0"):
        release.check(tree, "v0.2.0")
    (tree / "src/robotcov/__init__.py").write_text('__version__ = "0.1.1"\n')
    with pytest.raises(release.ReleaseError, match="__version__ says 0.1.1"):
        release.check(tree, "v0.1.0")
    with pytest.raises(release.ReleaseError, match="vX.Y.Z"):
        release.check(tree, "0.1.0")


def test_check_needs_a_dated_changelog_section(tree: Path) -> None:
    (tree / "CHANGELOG.md").write_text(CHANGELOG.replace("[0.1.0] - 2026-01-02", "[0.1.0]"))
    with pytest.raises(release.ReleaseError, match="no dated"):
        release.check(tree, "v0.1.0")


def test_this_repository_agrees_with_itself() -> None:
    declared, in_code = release.read_version(ROOT)
    assert declared == in_code
    from robotcov import __version__

    assert __version__ == declared
    readme = (ROOT / "README.md").read_text()
    assert set(release._README_TAG.findall(readme)) == {f"robotcov@v{declared}"}
