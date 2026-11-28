import json
import re
from html.parser import HTMLParser
from pathlib import Path
from xml.etree import ElementTree as ET

from robotcov import cobertura, htmlreport, report
from robotcov.data import CoverageData
from robotcov.model import analyze_file, find_robot_files


def build(flow: Path, data: CoverageData) -> report.Report:
    return report.build([analyze_file(p) for p in find_robot_files([flow])], data, flow)


def test_what_ran_and_what_did_not(flow: Path, flow_data: CoverageData) -> None:
    rep = build(flow, flow_data)
    f = next(f for f in rep.files if f.path == "flow.resource")
    assert f.missing_lines == [7, 9, 13, 23, 32, 36]
    assert f.missing_arcs == [
        (6, "else-if"),
        (8, "else"),
        (11, "if"),
        (12, "for-body"),
        (15, "for-skip"),
        (22, "else"),
    ]
    assert f.missing_keywords == [(31, "Unused")]
    assert (len(f.lines), len(f.arcs), len(f.keywords)) == (20, 12, 3)
    assert round(rep.percent) == 62  # (14 lines + 6 arcs) of (20 + 12)
    assert round(rep.keyword_percent) == 67


def test_nothing_ran(flow: Path) -> None:
    rep = build(flow, CoverageData())
    assert rep.percent == 0
    assert rep.keyword_percent == 0


def test_a_file_without_statements_is_fully_covered(flow: Path, flow_data: CoverageData) -> None:
    suite = next(f for f in build(flow, flow_data).files if f.path == "suite.robot")
    assert suite.percent == 100


def test_terminal(flow: Path, flow_data: CoverageData) -> None:
    text = report.terminal(build(flow, flow_data))
    assert "7, 9, 13, 23, 32, 36" in text
    assert "11->if" in text
    assert "TOTAL" in text
    assert "flow.resource:31  Unused" in text


def test_json(flow: Path, flow_data: CoverageData) -> None:
    j = report.as_json(build(flow, flow_data))
    assert j["percent"] == 62.5
    assert j["files"]["flow.resource"]["keywords"] == {"total": 3, "missing": ["Unused"]}
    json.dumps(j)  # serialisable


def test_cobertura(flow: Path, flow_data: CoverageData) -> None:
    root = ET.fromstring(cobertura.cobertura(build(flow, flow_data)))
    assert root.get("lines-valid") == "20" and root.get("lines-covered") == "14"
    assert root.get("branches-valid") == "12" and root.get("branches-covered") == "6"
    cls = next(c for c in root.iter("class") if c.get("filename") == "flow.resource")
    lines = {int(x.get("number", 0)): x for x in cls.iter("line")}
    assert lines[11].get("condition-coverage") == "50% (1/2)"
    assert lines[13].get("hits") == "0" and lines[13].get("branch") == "false"
    assert lines[22].get("hits") == "0"  # TRY's ELSE: a header that is only an arc


def test_html(flow: Path, flow_data: CoverageData, tmp_path: Path) -> None:
    index = htmlreport.write(build(flow, flow_data), tmp_path / "html")
    link = re.search(r'href="(flow\.resource[^"]*\.html)"', index.read_text())
    assert link, "the index links to the page of flow.resource"
    page = (tmp_path / "html" / link.group(1)).read_text()
    assert 'class="l miss"><span class="n">13' in page
    assert "keyword never called" in page
    assert "never: for-body" in page


def test_html_pages_of_similarly_named_files_do_not_collide(tmp_path: Path) -> None:
    for name in ("a/b_c.resource", "a_b/c.resource"):
        (tmp_path / name).parent.mkdir(exist_ok=True)
        (tmp_path / name).write_text(f"*** Keywords ***\n{name}\n    Log    x\n")
    rep = report.build(
        [analyze_file(p) for p in find_robot_files([tmp_path])], CoverageData(), tmp_path
    )
    out = tmp_path / "html"
    htmlreport.write(rep, out)
    pages = sorted(p.name for p in out.glob("*.html") if p.name != "index.html")
    assert len(pages) == 2
    assert [("a/b_c.resource" in (out / p).read_text()) for p in pages].count(True) == 1


def _html_of(tmp_path: Path, *names: str) -> tuple[Path, str]:
    for name in names:
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text("*** Keywords ***\nK\n    Log    x\n")
    rep = report.build(
        [analyze_file(p) for p in find_robot_files([tmp_path])], CoverageData(), tmp_path
    )
    out = tmp_path / "html"
    return out, htmlreport.write(rep, out).read_text()


def test_html_page_names_cannot_inject_markup(tmp_path: Path) -> None:
    out, index = _html_of(tmp_path, 'x" onmouseover="alert(1).resource', "<b>.resource")
    hrefs = re.findall(r'href="([^"]*)"', index)
    assert len(hrefs) == 2
    for href in hrefs:
        assert re.fullmatch(r"[A-Za-z0-9._-]+\.html", href), href
        assert (out / href).is_file()
    # the hostile name shows as escaped text, never as an attribute of a tag
    seen: list[str] = []

    class Attrs(HTMLParser):
        def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
            seen.extend(name for name, _ in attrs)

    Attrs().feed(index)
    assert "onmouseover" not in seen and "b" not in seen
    assert "&lt;b&gt;.resource" in index


def test_html_deep_paths_do_not_exceed_the_file_name_limit(tmp_path: Path) -> None:
    deep = "/".join(f"directory_with_a_long_name_{n:02d}" for n in range(9))
    out, index = _html_of(tmp_path, f"{deep}/k.resource")
    (href,) = re.findall(r'href="([^"]*)"', index)
    assert len(href) <= 120
    assert (out / href).is_file()


def test_html_long_paths_with_the_same_tail_stay_apart(tmp_path: Path) -> None:
    tail = "x" * 150 + "/k.resource"
    out, index = _html_of(tmp_path, f"a/{tail}", f"b/{tail}")
    hrefs = re.findall(r'href="([^"]*)"', index)
    assert len(set(hrefs)) == 2
    assert all((out / h).is_file() for h in hrefs)
