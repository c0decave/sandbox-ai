"""The README stays a README (user, 2026-12-10: "die Readme immer kurz knapp halten mit Screenshots, 10 points sales
pitch und Quickstart ... Keine Romane ... keine Wall of Text ... Es muss lesbar bleiben"): a title and one line, a few
screenshots, exactly ten one-line points, a quickstart of a handful of commands, and the links to the guide - in
English and German alike. Everything else is a page of docs/guide, each with its own summary line and, when it is
long, a table of contents."""
import re

import pytest

from docs_text import ROOT, README, guide_files

MAX_LINES = 100        # the README: a person reads it in two minutes
MAX_POINT = 240        # characters of one pitch point (one line, wrapped by the reader's screen only)
MAX_PARAGRAPH = 500    # characters of a paragraph of prose in the README
PAGE_WITH_TOC = 150    # a guide page longer than this has a table of contents after its summary


def sections(text):
    """{heading: [lines]} of the `## ` sections of TEXT, and "" for what comes before the first."""
    found, current = {"": []}, ""
    for line in text.splitlines():
        if line.startswith("## "):
            current = line[3:].strip()
            found[current] = []
        else:
            found[current].append(line)
    return found


@pytest.mark.parametrize("lang", ("en", "de"))
def test_the_readme_is_short(lang):
    text = (ROOT / README[lang]).read_text(encoding="utf-8")
    assert len(text.splitlines()) <= MAX_LINES, f"{README[lang]} has {len(text.splitlines())} lines: move it to docs/guide"
    assert text.startswith("# sandbox-ai\n")
    assert 2 <= len(re.findall(r"!\[[^\]]*\]\(", text)) <= 4, "two to four screenshots"
    for paragraph in re.split(r"\n\s*\n", text):
        prose = not paragraph.lstrip().startswith(("|", "```", "#", "1.", "!", "["))
        assert not prose or len(paragraph) <= MAX_PARAGRAPH, f"a wall of text in {README[lang]}: {paragraph[:60]}"


@pytest.mark.parametrize("lang", ("en", "de"))
def test_the_readme_has_exactly_ten_points_a_quickstart_and_the_links(lang):
    parts = sections((ROOT / README[lang]).read_text(encoding="utf-8"))
    names = list(parts)[1:]
    assert len(names) == 3, names  # the points, the quickstart, the documentation: nothing else
    points = [line for line in parts[names[0]] if re.match(r"\d+\. ", line)]
    assert [int(line.split(".")[0]) for line in points] == list(range(1, 11)), "exactly ten points, numbered 1 to 10"
    assert all(len(line) <= MAX_POINT and re.match(r"\d+\. \*\*[^*]+\*\* ", line) for line in points), \
        "each point one line: a bold lead, then a sentence"
    quickstart = "\n".join(parts[names[1]])
    assert names[1] in ("Quickstart", "Schnellstart")
    block = re.search(r"```bash\n(.*?)```", quickstart, re.S).group(1).strip().splitlines()
    assert 4 <= len(block) <= 7 and all(" # " in line for line in block), "4 to 7 commands, each described on its line"
    assert "install.sh | bash" in block[0] and any(line.startswith("sandbox-ai doctor") for line in block)
    documentation = "\n".join(parts[names[2]])
    rows = re.findall(r"^\| \[[^\]]+\]\(([^)]+)\) \| .+ \|$", documentation, re.M)
    assert 6 <= len(rows) <= 14 and any(row.endswith("guide/README.md") or row.endswith("guide/de/README.md")
                                        for row in rows), rows


def test_the_two_readmes_say_the_same_in_shape():
    texts = [(ROOT / README[lang]).read_text(encoding="utf-8") for lang in ("en", "de")]
    assert len(sections(texts[0])) == len(sections(texts[1]))
    counts = [(len(re.findall(r"^\d+\. ", text, re.M)), len(re.findall(r"!\[", text)),
               len(re.findall(r"^\| \[", text, re.M)), text.count("```")) for text in texts]
    assert counts[0] == counts[1], counts


@pytest.mark.parametrize("lang", ("en", "de"))
def test_every_guide_page_says_what_it_is_and_a_long_one_has_a_contents_list(lang):
    pages = guide_files(lang)
    assert len(pages) >= 15
    for page in pages:
        lines = page.read_text(encoding="utf-8").splitlines()
        assert lines[0].startswith("# ") and lines[1] == "", page.name
        summary = [line for line in lines[2:12] if line and not line.startswith(("[", "**", "-", "#", "|"))]
        assert summary and len(summary[0]) <= 300, f"{page.name}: a short line saying what the page is, below the title"
        if len(lines) > PAGE_WITH_TOC and page.name != "README.md":
            assert any(re.match(r"\s*- \[[^\]]+\]\(#[^)]+\)$", line) for line in lines[:60]), \
                f"{page.name}: long, with no table of contents"


def test_the_guide_index_lists_every_page():
    for lang, prefix in (("en", ""), ("de", "de/")):
        index = (ROOT / "docs" / "guide" / prefix / "README.md").read_text(encoding="utf-8")
        for page in guide_files(lang):
            assert page.name == "README.md" or f"]({page.name})" in index, (lang, page.name)
