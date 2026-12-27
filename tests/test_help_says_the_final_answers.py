"""The Approvals Help and the guide say the answers as they are now (class review R5-8).

From a name's second question the main (highlighted) answer is Allow the name (pages_01_helpers.main_scope), and
Allow always of a connection keeps the name where its certificate proves it, else the address. The Help (en, de, pl,
fi) and the guide (en, de) said only "Allow for this run is the main button" and "Allow always (remembered for the
project)" - the guide's own Release more paragraph said otherwise.
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / "projects" / "sandbox-ai-app"


def app_module(name):
    sys.path.insert(0, str(APP))
    sys.dont_write_bytecode = True
    try:
        return __import__(f"sandbox_ai_app.{name}", fromlist=[name])
    finally:
        sys.path.remove(str(APP))


def approvals_help():
    found = [s for s in app_module("help_content").SECTIONS if s.id == "page-approvals"]
    assert found, "the Help has no page-approvals section"
    return found[0].body


def sentences(text):
    return [s for s in re.split(r"(?<=[.;:])\s+|\n", text) if s.strip()]


def test_the_help_names_allow_the_name_as_the_main_answer_from_a_names_second_question():
    body = approvals_help()
    main = [s for s in sentences(body.en) if "main (highlighted)" in s or "highlighted main" in s]
    assert main, "the Help says no main button"
    for line in main:
        assert "Allow the name" in line and "second question" in line, line
    main_de = [s for s in sentences(body.de) if "Hauptschaltfläche" in s]
    assert main_de
    for line in main_de:
        assert "Namen erlauben" in line and "zweiten Frage" in line, line


def test_the_help_says_what_allow_always_keeps():
    body = approvals_help()
    assert re.search(r"Allow always[^\n]*certificate proves it, else (its|the) address", body.en)
    assert re.search(r"Immer erlauben[^\n]*Zertifikat ihn beweist, sonst (ihre|die) Adresse", body.de)


def test_the_new_help_lines_are_in_polish_and_finnish():
    i18n = app_module("i18n")
    body = approvals_help()
    new = [line for line in body.en.split("\n") if "Allow the name" in line and "second question" in line]
    assert new
    for code in ("pl", "fi"):
        for line in new:
            assert i18n.lines_in(code, line) != line, f"{code} lacks: {line[:80]}"


def test_the_guide_says_one_main_button_rule():
    for path, run, name in ((ROOT / "docs/guide/approvals.md", "*Allow for this run*", "*Allow the name*"),
                            (ROOT / "docs/guide/de/approvals.md", "*Für diesen Lauf erlauben*", "*Namen erlauben*")):
        for line in path.read_text(encoding="utf-8").splitlines():
            if re.search(r"main \(highlighted\)|Hauptknopf \(hervorgehoben\)", line) and run in line:
                assert name in line, f"{path.name}: {line[:120]}"
