"""The languages added to English and German (Polish, Finnish): their files in lang/ read only when chosen, English
for a text they do not have yet, the locale and the settings, plural forms, and the guards every language file must
pass (sandbox_ai_app/i18n_catalog.py; scripts/i18n_coverage.py reports and writes the chunks)."""
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from sandbox_ai_app import i18n, i18n_catalog as C
from sandbox_ai_app.tours import Text

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parents[1]


PL_PARTS = sorted(path.stem for path in (ROOT / "sandbox_ai_app" / "lang").glob("pl_app_[0-9][0-9].py"))


@pytest.fixture(autouse=True)
def english_after():
    yield
    i18n.set_language("en")


def test_the_languages_and_their_own_names():
    assert i18n.LANGUAGES == ("en", "de", "pl", "fi") and i18n.BUILT_IN == ("en", "de") and i18n.ADDED == ("pl", "fi")
    assert i18n.NAMES == {"en": "English", "de": "Deutsch", "pl": "Polski", "fi": "Suomi"}


@pytest.mark.parametrize("environ, expected", [
    ({"LANG": "pl_PL.UTF-8"}, "pl"), ({"LC_ALL": "fi_FI.UTF-8", "LANG": "de_DE.UTF-8"}, "fi"),
    ({"LANGUAGE": "fi:en"}, "fi"), ({"LC_MESSAGES": "pl"}, "pl"), ({"LANG": "sv_SE.UTF-8"}, "en"),
    ({"SANDBOX_AI_APP_LANGUAGE": "pl", "LANG": "de_DE.UTF-8"}, "pl"),
    ({"SANDBOX_AI_APP_LANGUAGE": "fi", "LANG": "C"}, "fi"), ({"SANDBOX_AI_APP_LANGUAGE": "xx", "LANG": "pl_PL"}, "pl"),
])
def test_the_locale_and_the_variable_choose_them(environ, expected):
    assert i18n.system_language(environ) == expected


def test_a_language_file_is_read_when_it_is_chosen_not_at_import():
    code = ("import sys; from sandbox_ai_app import i18n; "
            "assert not [m for m in sys.modules if m.startswith('sandbox_ai_app.lang')], 'read at import'; "
            "i18n.set_language('de'); assert not [m for m in sys.modules if m.startswith('sandbox_ai_app.lang.')]; "
            "i18n.set_language('pl'); print(sorted(m for m in sys.modules if m.startswith('sandbox_ai_app.lang.')))")
    run = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, timeout=60,
                         env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
    assert run.returncode == 0, run.stderr
    assert run.stdout.strip() == str(sorted(["sandbox_ai_app.lang.pl", *[f"sandbox_ai_app.lang.{n}" for n in PL_PARTS]])), \
        "only the app's texts (lang/pl.py and its parts); the Help's when it is shown"


def test_an_added_language_shows_its_texts_and_english_for_the_rest(monkeypatch):
    assert i18n.set_language("pl") == "pl"
    assert i18n.tr("Approvals") == "Zatwierdzenia" and i18n.tr("Sessions") == "Sesje"
    # Two texts the language does not have (taken out here: its file may hold every text by now).
    untranslated = next(key for key in i18n.TEXTS if "{" not in key and not i18n.CONTEXT.match(key)
                        and key not in ("Approvals", "Sessions"))
    context = next(key for key in i18n.TEXTS if i18n.CONTEXT.match(key))
    monkeypatch.setitem(i18n._loaded, ("pl", "app"), {
        key: text for key, text in i18n.table("pl").items() if key not in (untranslated, context)})
    i18n.set_language("pl")  # (the table chosen is the one read now)
    assert i18n.tr(untranslated) == i18n.CONTEXT.sub("", i18n.TEXTS[untranslated]["en"], count=1)
    assert i18n.tr(context) == i18n.TEXTS[context]["en"].split("|", 1)[1], "the English without its context"
    assert i18n.tr("not a key {x}", x=1) == "not a key 1"
    i18n.set_language("fi")
    assert i18n.tr("Approvals") == "Hyväksynnät" and i18n.tr("Language") == "Kieli"
    i18n.set_language("de")
    assert i18n.tr("Approvals") == "Freigaben"


@pytest.mark.parametrize("language", i18n.ADDED)
def test_never_an_empty_text_in_an_added_language(language):
    i18n.set_language(language)
    for key in i18n.TEXTS:
        shown = i18n.tr(key, **{name: "7" for name in C.placeholders(i18n.TEXTS[key]["en"]) if name})
        assert shown.strip(), key


def test_the_help_the_tips_and_the_tours_fall_back_line_by_line(monkeypatch):
    from sandbox_ai_app import help_content, help_texts, labels, tours
    i18n.set_language("pl")
    section = help_content.BY_ID["page-launch"]
    assert help_texts.say(section.title) == "Strona Board"
    assert help_texts.say(help_texts.tip("help.language").title) == "Język pomocy"
    assert help_texts.say(help_texts.tip("settings.appearance").title) == "Wygląd", "an app key: from lang/pl.py"
    assert labels.label("--workspace-ro") == "Montuj wszystkie foldery robocze tylko do odczytu"
    # What a language does not have (here: nothing, whatever its files hold by now) is shown in English.
    monkeypatch.setitem(i18n._loaded, ("pl", "texts"), {})
    body = help_texts.say(section.body)
    assert body == section.body.en, "nothing of it translated: English, every line"
    assert i18n.say(Text("A label no table has", "Ein Etikett")) == "A label no table has", "not translated: English"
    step = next(iter(tours.AREA_TOURS.values()))[0]
    assert tours.say(step.title) == step.title.en
    monkeypatch.setitem(i18n._loaded, ("pl", "texts"), {"Second line": "Druga linia"})
    assert i18n.say(Text("First line\n\nSecond line", "Erste\n\nZweite")) == "First line\n\nDruga linia"
    assert i18n.say(Text("A", "B"), "de") == "B" and i18n.say(("A", "B"), "en") == "A"
    i18n.set_language("de")
    assert help_texts.say(section.title) == "Seite Board" and labels.label("--workspace") == "Arbeitsordner"


@pytest.mark.parametrize("count, polish", [
    (0, "many"), (1, "one"), (2, "few"), (4, "few"), (5, "many"), (11, "many"), (12, "many"), (14, "many"),
    (21, "many"), (22, "few"), (24, "few"), (25, "many"), (102, "few"), (112, "many"), (122, "few"), (1.5, "other"),
    ("1 234", "few"), ("1.000", "many"), ("x", "other"), (None, "other")])
def test_the_plural_categories_are_cldrs(count, polish):
    assert i18n.plural_category("pl", count) == polish
    english = "other" if polish == "other" else ("one" if count == 1 else "other")
    for language in ("en", "de", "fi"):
        assert i18n.plural_category(language, count) == english


def test_a_counting_text_takes_its_plural_form():
    i18n.set_language("pl")
    assert [i18n.tr("{count} error(s)", count=n) for n in (1, 3, 5, 22)] == [
        "1 błąd", "3 błędy", "5 błędów", "22 błędy"]
    assert i18n.tr("{days} days ago", days=2) == "2 dni temu", "the count named by n"
    i18n.set_language("fi")
    assert [i18n.tr("{count} items", count=n) for n in (1, 2)] == ["1 kohde", "2 kohdetta"]
    i18n.set_language("en")
    assert i18n.tr("{count} error(s)", count=1) == "1 error(s)", "English and German keep their texts"
    assert i18n.text_in("pl", "{count} error(s)", count=5) == "5 błędów" and i18n.text_in("de", "Approvals") == \
        "Freigaben"


@pytest.mark.parametrize("language", i18n.ADDED)
def test_no_help_paragraph_is_left_in_english(language):
    """Four long Help paragraphs (Look inside > Logs, New from this sandbox, the tab that waits for you, the package
    copy's refresh) were English in Polish and Finnish (user 2026-12-12): every text of the Help has its translation."""
    table = i18n.table(language, "help")
    missing = [key[:70] for key in C.entries("help") if key not in table]
    assert missing == [], f"{len(missing)} Help texts not translated into {language}: {missing}"


@pytest.mark.parametrize("language", i18n.ADDED)
@pytest.mark.parametrize("area", [area for area in i18n.AREAS if area != "help"])
def test_no_text_of_an_area_is_left_in_english(language, area):
    """Nine (?) texts (the prompt library, the project tabs' pages, the MCP network default and the TLS name check)
    were English in Polish and Finnish, the tips at 97.7 %: scripts/i18n_coverage.py --check leaves the tips out
    where there is no PySide6 (the core's Python) and said nothing was missing. Here, with the app's Python, every
    area is complete."""
    table = i18n.table(language, area)
    missing = [key[:70] for key in C.entries(area) if key not in table]
    assert missing == [], f"{len(missing)} {area} texts not translated into {language}: {missing}"


@pytest.mark.parametrize("language", i18n.ADDED)
def test_every_language_file_passes_the_guards(language):
    assert C.problems(language) == []


def test_the_guards_find_each_problem():
    english = {"Open {name}": "Open {name}", "tab|Open": "tab|Open", "Use `sandbox-ai list`": "Use `sandbox-ai list`",
               "{count} item(s)": "{count} item(s)", "Plain": "Plain"}
    found = C.check("pl", "app", {
        "Gone text": "x", "Open {name}": "Otwórz {nazwa}", "tab|Open": "", "Use `sandbox-ai list`": "Użyj `lista`",
        "Plain": "<b>Zwykły</b>", "{count} item(s)": {"one": "{count} element", "other": "{count} elementu"}}, english)
    joined = "\n".join(found)
    for needle in ("orphan", "placeholders ['nazwa']", "empty", "`code`", "HTML", "['few', 'many'] missing"):
        assert needle in joined, (needle, joined)
    assert C.check("pl", "app", {"tab|Open": "tab|Otwarte"}, english) == [
        "pl app: a \"context|\" left in: 'tab|Open'"]
    assert C.check("fi", "app", {"{count} item(s)": {"one": "{count} kohde", "other": "{count} kohdetta"},
                                 "tab|Open": "Avoin", "Open {name}": "Avaa {name}"}, english) == []
    assert "the count 'n'" not in joined
    assert C.check("fi", "help", {"Plain": {"one": "a", "other": "b"}}, english)[0].startswith(
        "fi help: plural forms only in")


def test_every_area_is_listed_and_its_chunks_never_move():
    for area in i18n.AREAS:
        listed = C.entries(area)
        assert listed and all(C.worded(key) for key in listed), area
        assert all(1 <= C.chunk_of(area, key) <= C.CHUNKS[area] for key in listed)
        sizes = {}
        for key in listed:
            sizes[C.chunk_of(area, key)] = sizes.get(C.chunk_of(area, key), 0) + 1
        assert max(sizes.values()) <= 2 * C.CHUNK_SIZE, (area, sizes)
    assert C.chunk_of("app", "Approvals") == 12, "a hash of the key: fixed"
    assert not C.worded("$ sandbox-ai list") and not C.worded("{what}: {mode}") and C.worded("Teams")
    # A word that ends in a full stop is a word (it counted as a path: "Saved.", "{count} files." stayed English);
    # a file or host name is not.
    assert C.worded("Saved.") and C.worded("{count} files.") and C.worded("{name}: done.")
    assert not C.worded("config.json") and not C.worded("{name}@example.org") and not C.worded("/etc/hosts")
    assert "Approvals" in C.entries("app") and "Board page" in C.entries("help")
    assert "Approvals" not in C.entries("help"), "an app key is translated once, in lang/pl.py"


def test_no_language_file_says_a_key_twice():
    """A key written twice is read as its last entry, silently - what a merge that keeps both sides' lines leaves
    behind (seen 2026-11-26: 17 keys twice, with the older wording winning in some). The app's files and the web's."""
    import ast
    import collections
    twice = []
    for path in sorted((ROOT / "sandbox_ai_app" / "lang").glob("*.py")):
        for node in ast.parse(path.read_text(encoding="utf-8")).body:
            if isinstance(node, ast.Assign) and isinstance(node.value, ast.Dict):
                keys = [key.value for key in node.value.keys if isinstance(key, ast.Constant)]
                twice += [f"{path.name}: {key[:60]}" for key, n in collections.Counter(keys).items() if n > 1]
    for path in sorted((REPO / "sandbox" / "web" / "lang").glob("*.js")):
        keys = []
        for line in path.read_text(encoding="utf-8").splitlines():
            text = line.strip()
            if text.startswith('"') and '": ' in text:
                try:
                    keys.append(next(iter(json.loads("{" + text.rstrip(",") + "}"))))
                except ValueError:
                    pass
        assert len(keys) > 2000, path.name
        twice += [f"{path.name}: {key[:60]}" for key, n in collections.Counter(keys).items() if n > 1]
    assert twice == []


def test_each_language_file_has_every_chunks_marker():
    for language in i18n.ADDED:
        for area in i18n.AREAS:
            name = i18n.file_name(language, area)
            files = sorted((ROOT / "sandbox_ai_app" / "lang").glob(f"{name}_app_[0-9][0-9].py")) if area == "app" else \
                [ROOT / "sandbox_ai_app" / "lang" / f"{name}.py"]  # the app's texts: lang/pl_app_01.py ...
            text = "\n".join(path.read_text() for path in files)
            markers = [C.marker(area, n) for n in range(1, C.CHUNKS[area] + 1)]
            assert [line.strip() for line in text.splitlines() if line.strip().startswith("# == ")] == markers


def test_the_coverage_script_reports_and_writes_the_chunks(tmp_path):
    script = REPO / "scripts" / "i18n_coverage.py"
    run = subprocess.run([sys.executable, str(script), "--check", "--language", "fi"], capture_output=True, text=True,
                         timeout=300, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
    assert run.returncode == 0, run.stderr
    assert "fi (Suomi):" in run.stdout and "pl (" not in run.stdout
    for area in ("app", "help", "tips", "tours", "labels", "web"):
        assert f"  {area}" in run.stdout, run.stdout
    assert "lang/fi.py" in run.stdout and "sandbox/web/lang/fi.js" in run.stdout
    spec = __import__("importlib.util").util.spec_from_file_location("i18n_coverage", script)
    coverage = __import__("importlib.util").util.module_from_spec(spec)
    spec.loader.exec_module(coverage)
    coverage.CHUNK_DIR = tmp_path / "chunks"
    # (as on the first day: one text translated - whatever the language files hold by now, a chunk translated whole
    # has no file)
    coverage.table_of = lambda i18n_, language, area: {"Approvals": "Zatwierdzenia"} if area == "app" else {}
    (tmp_path / "chunks" / "pl").mkdir(parents=True)
    (tmp_path / "chunks" / "pl" / "app-99.json").write_text("{}")
    assert coverage.main(["--language", "pl"]) == 0
    written = sorted(p.name for p in (tmp_path / "chunks" / "pl").iterdir())
    assert "app-99.json" not in written, "a chunk with nothing missing has no file"
    assert {f"app-{n:02d}.json" for n in range(1, C.CHUNKS["app"] + 1)} <= set(written)
    chunk = json.loads((tmp_path / "chunks" / "pl" / "app-12.json").read_text())
    assert chunk["file"] == "projects/sandbox-ai-app/sandbox_ai_app/lang/pl_app_02.py" and chunk["marker"] == "# == app-12 =="
    assert chunk["missing"] == len(chunk["entries"]) and "Approvals" not in [e["key"] for e in chunk["entries"]]
    counted = [e for p in (tmp_path / "chunks" / "pl").glob("app-*.json") for e in json.loads(p.read_text())["entries"]
               if e["key"] == "{count} item(s) cut: Paste ({shortcut}) moves them into the folder shown."]
    assert counted and counted[0]["counts"] == ["count"] and counted[0]["de"]
    web = json.loads(next((tmp_path / "chunks" / "pl").glob("web-*.json")).read_text())
    assert web["file"] == "sandbox/web/lang/pl.js" and web["marker"].startswith("// == web-")


needs_sandbox_ai = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not __import__("shutil").which(
    "sandbox-ai"), reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")


@needs_sandbox_ai
def test_the_window_and_the_settings_in_polish(qapp, tmp_path, monkeypatch):
    """The real window in Polish: the navigation's texts from lang/pl.py, English where it has none yet, never an
    empty label; Settings > Appearance lists every language by its own name and saves the one chosen; the Help
    shows a translated section title and offers the languages too."""
    pytest.importorskip("PySide6.QtWidgets")
    from sandbox_ai_app import backend, terminal, widgets
    from sandbox_ai_app.settings import SettingsDialog
    from sandbox_ai_app.ui import MainWindow
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "runtime"),
                      ("XDG_DATA_HOME", "data")):
        monkeypatch.setenv(name, str(tmp_path / sub))
    (tmp_path / "runtime").mkdir()
    monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")
    monkeypatch.setattr(terminal, "available", lambda web=None: (False, "x"))
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    i18n.set_language("pl")
    w = MainWindow(backend.SandboxAI(), check_updates=False, approvals_interval=0)
    try:
        shown = [w.nav.item(i).text() for i in range(w.nav.count())]
        assert shown[:5] == ["PROJEKT", "Board", "Sesje", "Terminale", "Zatwierdzenia"], shown
        assert "Menedżer plików" in shown and "Pomoc" in shown and all(text.strip() for text in shown)
        assert w.approvals.allow_button.text().strip() not in ("", "Allow once"), "translated, never empty"
        dialog = SettingsDialog(w.sai)
        combo = dialog.fields["language"]
        assert [(combo.itemData(i), combo.itemText(i)) for i in range(combo.count())] == [
            ("system", "jak w systemie"), ("en", "English"), ("de", "Deutsch"), ("pl", "Polski"), ("fi", "Suomi")]
        combo.setCurrentIndex(combo.findData("fi"))
        assert w.sai.settings()["language"] == "fi"
        dialog.deleteLater()
        page = w.show_help("page-launch")
        assert [page.language.itemData(i) for i in range(page.language.count())] == [None, "en", "de", "pl", "fi"]
        assert page.items["page-launch"].text().strip() == "Strona Board"
        page.language.setCurrentIndex(page.language.findData("de"))
        assert page.items["page-launch"].text().strip() == "Seite Board"
    finally:
        w.shutdown()
        w.close()
        w.deleteLater()


def test_a_list_placeholder_is_not_counted():
    """A placeholder whose name sounds like a number ({folders}, {items}) is a count only when words follow it on its
    line ("{folders} folder(s)", "{count} requests"); one on a line of its own is a list (the videos' folders, a
    configuration's items), and the chunk files asked for its plural forms."""
    assert C.counted("The app looks for them in:\n{folders}\n\nDownload them once?") == []
    assert C.counted("On this machine, its configuration gives the sandbox:\n{items}\nImport it?") == []
    assert C.counted("{folders} folders looked at") == ["folders"]
    assert C.counted("{count}\u00a0requests") == ["count"]
    assert C.counted("{files} file(s)") == ["files"]
    for key in ("The videos about the app's pages are not on this computer. The app looks for them in:\n{folders}\n\n"
                "Download them once from the release {version} ({size})? They are used only after the release's "
                "signed SHA256SUMS checked out: its signature by a release key this sandbox-ai trusts, the archive's "
                "SHA-256, its files.",
                "On this machine, its configuration gives the sandbox:\n{items}\nImport it with these options?"):
        assert key in i18n.TEXTS and C.counted(key) == [], key


def test_the_apps_texts_are_in_files_of_at_most_3000_lines_that_the_aggregators_all_read():
    """lang/pl.py (fi.py) is the merge of lang/pl_app_NN.py: every part file is in its PARTS (none left out, none
    missing), each part is a literal dict TEXTS, and each stays under the size guard."""
    import importlib
    for language in i18n.ADDED:
        files = sorted((ROOT / "sandbox_ai_app" / "lang").glob(f"{language}_app_[0-9][0-9].py"))
        module = importlib.import_module(f"sandbox_ai_app.lang.{language}")
        assert list(module.PARTS) == [path.stem for path in files] and files
        assert all(len(path.read_text().splitlines()) <= 3000 for path in files)
        assert len(module.TEXTS) == sum(len(importlib.import_module(f"sandbox_ai_app.lang.{n}").TEXTS) for n in module.PARTS)
        assert i18n.table(language) == module.TEXTS


def test_the_coverage_script_names_the_part_file_a_chunk_is_in():
    spec = __import__("importlib.util").util.spec_from_file_location("i18n_coverage_files", REPO / "scripts" / "i18n_coverage.py")
    coverage = __import__("importlib.util").util.module_from_spec(spec)
    spec.loader.exec_module(coverage)
    for language in i18n.ADDED:
        for chunk in range(1, C.CHUNKS["app"] + 1):
            path = coverage.chunk_file(i18n, C, language, "app", chunk)
            assert path.name.startswith(f"{language}_app_") and C.marker("app", chunk) in path.read_text(), (language, chunk)
