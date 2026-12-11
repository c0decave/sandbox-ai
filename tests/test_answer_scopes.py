"""User 2026-11-27 (docs/reviews/released-holds-2026-11-27.md, proposal 1): one name per scope everywhere. "Allow once"
(this one connection), "Allow for this run" (until this sandbox stops), "Allow always" (this project, later starts
too) - the same three words for the same three scopes in the desktop notification, the CLI's help and outputs, the
web interface, the app, the Help and the READMEs; "Allow the name ..." likewise. And a lookup question says what its
answer opens: HTTPS (port 443) of the name's addresses (proposal 4)."""
import importlib.util
import json
from pathlib import Path
import re

from docs_text import guide_files

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("approvals_scopes_test", ROOT / "sandbox/approvals.py")
ap = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ap)

LABELS = {"once": "Allow once", "run": "Allow for this run", "always": "Allow always"}
NAMES = {"once": "Allow the name once", "run": "Allow the name for this run", "always": "Allow the name always"}
# The names a scope had before (2026-11-27): none of them may be left where a human reads it.
OLD = re.compile(r"Always allow(?! everything)(?!ed\b)|Always, also for later sessions|Always allowed|"
                 r"Allow the name until this sandbox stops|The name allowed until this sandbox stops|"
                 r"Immer, auch für Folgesitzungen|Namen erlauben, bis diese Sandbox stoppt")
READ_BY_HUMANS = ["README.md", "README_DE.md", "projects/sandbox-ai-app/README.md", "sandbox/web/app.js",
                  "sandbox/web/i18n.js", "sandbox/web/help.json", "sandbox/web/lang/pl.js", "sandbox/web/lang/fi.js",
                  "sandbox/approvals.py", *[str(p.relative_to(ROOT)) for lang in ("en", "de") for p in guide_files(lang)],
                  *[str(p.relative_to(ROOT)) for p in sorted(
                      (ROOT / "projects/sandbox-ai-app/sandbox_ai_app").glob("**/*.py"))]]


def test_the_desktop_notification_and_the_cli_name_each_scope_as_everywhere():
    allow = {scope: label for decision, scope, label in ap.CHOICES if decision == "allow"}
    assert allow == LABELS
    assert [label for decision, _, label in ap.CHOICES if decision == "deny"] == ["Deny for this run", "Block always"]
    assert ap.NAME_LABELS == NAMES
    words = {name: label for name, decision, scope, label in ap.QUESTION_ACTIONS}
    assert words["always"] == "Allow always" and words["deny"] == "Deny for this run"


def test_the_cli_help_names_the_three_answers_and_the_default_of_an_open_question(capsys):
    try:
        ap.main(["allow", "--help"])
    except SystemExit:
        pass
    text = " ".join(capsys.readouterr().out.split())
    for label in LABELS.values():
        assert label in text, text
    assert "once (Allow once: this one connection; the default for a question still open" in text, text


def test_the_cli_says_how_long_an_answer_holds_in_the_button_s_words():
    assert ap.held_text("allow", "once") == "Allow once: this one connection or request"
    assert ap.held_text("allow", "run").startswith("Allow for this run: until this sandbox stops")
    assert ap.held_text("allow", "always") == "Allow always: this project, its later starts too"
    assert ap.held_text("deny", "run") == "Deny for this run: until this sandbox stops"


def test_the_web_interface_names_each_scope_as_the_app_and_the_notification():
    text = (ROOT / "sandbox/web/app.js").read_text()
    buttons = re.search(r"const ALLOW_BUTTONS = \[(.*?)\];\n", text, re.S).group(1)
    assert re.findall(r'\["(once|run|always)", N_\("([^"]+)"\)', buttons) == list(LABELS.items())
    names = re.search(r"const NAME_BUTTONS = \[(.*?)\];\n", text, re.S).group(1)
    assert re.findall(r'\["(once|run|always)", N_\("([^"]+)"\)', names) == list(NAMES.items())


def test_no_scope_keeps_a_second_name_where_a_human_reads_it():
    found = []
    for name in READ_BY_HUMANS:
        for number, line in enumerate((ROOT / name).read_text(encoding="utf-8").splitlines(), 1):
            if OLD.search(line):
                found.append(f"{name}:{number}: {line.strip()[:160]}")
    assert not found, "\n".join(found)


def test_the_german_words_of_the_three_scopes_are_one_each():
    web = (ROOT / "sandbox/web/i18n.js").read_text()
    german = {key: json.loads(f'"{value}"') for key, value in re.findall(r'^  "([^"]+)": \{ "de": "((?:[^"\\]|\\.)*)" \}',
                                                                            web, re.M)}
    assert [german[label] for label in LABELS.values()] == ["Einmal erlauben", "Für diesen Lauf erlauben",
                                                            "Immer erlauben"]


def test_a_lookup_question_says_that_its_answer_opens_https_only():
    text = ap.describe({"kind": "dns", "name": "cdn.example.net", "id": "1-a-1"})
    assert "look up cdn.example.net" in text and "HTTPS (port 443)" in text, text
    asked = {"kind": "connect", "destination": "93.184.216.34:80", "address": "93.184.216.34", "port": 80,
             "https_only": "cdn.example.net"}
    assert "cdn.example.net is released for HTTPS (port 443) only: this port asks" in ap.describe(asked)
    assert "HTTPS (port 443)" in ap.DNS_RELEASE and "port 443" in ap.choices({"kind": "dns", "name": "a.example"},
                                                                             {}, "always")[1]["why"]
