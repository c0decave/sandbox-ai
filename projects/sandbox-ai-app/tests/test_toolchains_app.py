"""Build toolchains in the app, offscreen: the Board's part Toolchains (--toolchain in the start's arguments, kept in
the board's state, said in the review), and for a running sandbox Add toolchain… and Remove toolchain… on the
Sessions page - its buttons, its row's right-click menu, and a terminal tab's menu under While it runs - each asked
first, against a stand-in that records what was asked of the host (`sandbox-ai toolchain ...`): nothing is mounted."""
import json
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import backend, board as B, help_content, help_texts, i18n  # noqa: E402

from test_live_mcp_ui import page_on, ran, sai, ui  # noqa: E402,F401 - shared fixtures
from test_projects import env, window  # noqa: E402,F401

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")

GO = {"name": "go", "version": "1.27.3", "commands": ["go", "gofmt"], "hosts": ["proxy.golang.org"],
      "allow": ["github"], "size": 250 << 20, "signed_by": "SHA256:x", "used_by": []}
JDK = {"name": "jdk", "version": "21.0.13+9", "commands": ["java", "mvn"], "hosts": ["repo.maven.apache.org"],
       "allow": [], "size": 500 << 20}


def catalog(*rows, state="good"):
    return 0, json.dumps({"toolchains": list(rows), "signature": {"state": state, "reason": "no signature"},
                          "problems": [], "arch": "x86_64"}), ""


def running(host="local"):
    more = {"host": host} if host != "local" else {}
    return backend.Instance("session", "session:api", "api", run="claude-1", session="api", state="running",
                            agent="claude", record={}, **more)


@pytest.fixture
def picked(ui, monkeypatch):
    """QInputDialog.getItem answered with the first item (or the one whose text starts with picked.want)."""
    seen = []

    def get_item(parent, title, label, items, current=0, editable=False):
        seen.append((title, list(items)))
        wanted = [item for item in items if item.startswith(get_item.want)] if get_item.want else list(items)
        return (wanted[0], True) if wanted and get_item.ok else ("", False)
    get_item.want, get_item.ok = None, True
    monkeypatch.setattr(ui.QInputDialog, "getItem", get_item)
    notices = []
    monkeypatch.setattr(ui, "report", lambda parent, title, result, error: notices.append((title, result, error)) or 0)
    monkeypatch.setattr(ui, "inform", lambda parent, title, text: notices.append((title, text)))
    monkeypatch.setattr(ui, "short_notice", lambda parent, title, text: notices.append((title, text)))
    monkeypatch.setattr(ui, "warn", lambda parent, title, text, **more: notices.append((title, text)))
    get_item.seen, get_item.notices = seen, notices
    return get_item


# --- the Board ---------------------------------------------------------------------------------------------------


def test_the_board_has_a_toolchains_part_with_help_in_both_languages():
    kind = B.KINDS["toolchains"]
    assert kind.options == ("--toolchain", "--toolchain-offline") and kind.single
    assert ("toolchains", "agent") in B.EDGES and B.OWNER["--toolchain"] == "toolchains"
    assert any("toolchains" in column for column in B.Board.FLOW)
    tip = help_texts.tips()["kind.toolchains"] if hasattr(help_texts, "tips") else None
    assert help_texts.KIND_SECTIONS["toolchains"] == "toolchains" and len(help_texts.KIND_DOES["toolchains"]) == 2
    section = next(s for s in help_content.SECTIONS if s.id == "toolchains")
    assert "/opt/toolchains/NAME" in section.body.en and "nur lesbar" in section.body.de
    assert "sandbox-ai toolchain attach" in section.cli
    for text in (kind.title, kind.help, "Add toolchain…", "Remove toolchain…"):
        assert i18n.TEXTS[text]["de"]
    assert tip is None or tip.cli.startswith("--toolchain")


def test_a_board_with_the_part_starts_with_its_toolchains_and_keeps_them(sai, tmp_path):
    """--toolchain on a command line (a preset's options: presets.build goes through from_argv) becomes the part
    Toolchains, connected to the agent; the board's start has the options again, and its saved state keeps them."""
    board = B.from_argv(sai, "claude", ["--toolchain", "go", "--toolchain", "jdk@21.0.13+9"], [], [str(tmp_path)])
    node = board.first("toolchains")
    assert node is not None and node.props["--toolchain"] == ["go", "jdk@21.0.13+9"]
    assert (node.id, board.first("agent").id) in board.edges
    argv = B.check_argv(sai, board)
    pairs = [(argv[i], argv[i + 1]) for i in range(len(argv) - 1) if argv[i] == "--toolchain"]
    assert pairs == [("--toolchain", "go"), ("--toolchain", "jdk@21.0.13+9")]
    again = B.Board.from_state(json.loads(json.dumps(board.state())))
    assert again.first("toolchains").props["--toolchain"] == ["go", "jdk@21.0.13+9"]
    node.props["--toolchain-offline"] = True
    assert "--toolchain-offline" in B.check_argv(sai, board)
    fresh = B.from_argv(sai, "claude", [], [], [str(tmp_path)])
    assert fresh.first("toolchains") is None  # only on a board that names one (or where you add the part)
    added = fresh.add("toolchains")
    assert (added.id, fresh.first("agent").id) in fresh.edges


# --- a running sandbox: Add toolchain…, Remove toolchain… -----------------------------------------------------------


def test_add_toolchain_to_a_running_sandbox_from_the_store(ui, sai, picked, monkeypatch):
    page = page_on(ui, sai, monkeypatch, running())
    page.update_buttons()
    assert page.run_named["add-toolchain"].isEnabled() and page.run_named["remove-toolchain"].isEnabled()
    assert "sandbox-ai toolchain attach" in page.run_named["add-toolchain"].toolTip()
    sai.answers[("toolchain", "list", "--json")] = (0, json.dumps([GO]), "")
    sai.answers[("toolchain", "catalog")] = catalog(GO, JDK)
    sai.answers[("toolchain", "list", "--run")] = (0, "[]", "")
    sai.answers[("toolchain", "attach")] = (0, "attached go 1.27.3 to claude-1 at /opt/toolchains/go", "")
    page.run_named["add-toolchain"].click()
    title, items = picked.seen[0]
    assert title == "Add toolchain to claude-1" and len(items) == 2
    assert items[0] == "go 1.27.3: go, gofmt" and "downloaded from the signed catalog first" in items[1]
    action, text, accept = ui.asked[-1]
    assert action == "toolchain-add" and accept == "Add"
    assert "/opt/toolchains/go" in text and "proxy.golang.org, --allow-github" in text and "MiB" not in text
    assert ran(sai, "local", "toolchain", "attach") == ("local", "toolchain", "attach", "claude-1", "go", "--json")
    assert ran(sai, "local", "toolchain", "add") is None  # in the store: nothing is downloaded
    assert picked.notices[-1][1] == (0, "attached go 1.27.3 to claude-1 at /opt/toolchains/go", "")


def test_a_toolchain_of_the_catalog_is_downloaded_first_and_not_attached_when_that_fails(ui, sai, picked, monkeypatch):
    page = page_on(ui, sai, monkeypatch, running("box"))
    sai.answers[("toolchain", "list", "--json")] = (0, "[]", "")
    sai.answers[("toolchain", "catalog")] = catalog(JDK)
    sai.answers[("toolchain", "add")] = (0, "added jdk", "")
    page.add_toolchain()
    assert picked.seen[0][0] == "Add toolchain to api on box"
    assert "downloaded from the signed catalog into the store first (500 MiB)" in ui.asked[-1][1]
    assert ran(sai, "box", "toolchain", "add") == ("box", "toolchain", "add", "jdk")
    assert ran(sai, "box", "toolchain", "attach") == ("box", "toolchain", "attach", "api", "jdk", "--json")
    sai.asked.clear()
    sai.answers[("toolchain", "add")] = (1, "", "sandbox-ai toolchain: SHA-256 ... the signed catalog says ...")
    page.add_toolchain()
    assert ran(sai, "box", "toolchain", "attach") is None and picked.notices[-1][1][0] == 1


ANDROID = {"name": "android-sdk", "version": "37.0.0", "commands": ["adb", "aapt2"], "hosts": ["dl.google.com"],
           "allow": [], "size": 1064 << 20, "recipe": True, "signed": True,
           "terms": {"id": "android-sdk-license", "title": "Android Software Development Kit License Agreement",
                     "by": "Google", "url": "https://developer.android.com/studio/terms",
                     "option": "--accept-android-sdk-license"}}


def test_a_toolchain_under_a_license_is_added_only_after_its_own_question(ui, sai, picked, monkeypatch):
    """android-sdk (2026-11-24): built on the host from Google's downloads, under their license. The list says so, the
    license is a question of its own after the usual one (its default: No), and only a yes hands the option on -
    without it nothing is added or attached."""
    page = page_on(ui, sai, monkeypatch, running("box"))
    sai.answers[("toolchain", "list", "--json")] = (0, "[]", "")
    sai.answers[("toolchain", "catalog")] = catalog(ANDROID)
    sai.answers[("toolchain", "add")] = (0, "added android-sdk", "")
    licenses = []
    monkeypatch.setattr(ui.widgets, "accept_license",
                        lambda parent, what, terms=None, text=None: licenses.append((what, terms)) or False)
    page.add_toolchain()
    assert "a licence to accept" in picked.seen[0][1][0] and "downloaded from the signed catalog" not in \
        picked.seen[0][1][0]
    assert "built in the store first from Google's downloads (1064 MiB" in ui.asked[-1][1]
    assert licenses == [("The toolchain android-sdk", ANDROID["terms"])]
    assert ran(sai, "box", "toolchain", "add") is None and ran(sai, "box", "toolchain", "attach") is None
    monkeypatch.setattr(ui.widgets, "accept_license", lambda parent, what, terms=None, text=None: True)
    page.add_toolchain()
    assert ran(sai, "box", "toolchain", "add") == ("box", "toolchain", "add", "android-sdk",
                                                    "--accept-android-sdk-license")
    assert ran(sai, "box", "toolchain", "attach") == ("box", "toolchain", "attach", "api", "android-sdk", "--json")
    # A row whose option this app does not know is no license it accepts for you: added as any other (the host's
    # sandbox-ai then refuses without its option, and says so).
    sai.asked.clear()
    sai.answers[("toolchain", "catalog")] = catalog({**ANDROID, "terms": {**ANDROID["terms"], "option": "--yes"}})
    page.add_toolchain()
    assert ran(sai, "box", "toolchain", "add") == ("box", "toolchain", "add", "android-sdk")


def test_the_boards_field_says_which_toolchain_is_built_on_the_host_under_a_license():
    choices = backend.toolchain_choices({"installed": [], "catalog": [dict(ANDROID, toolchain="android-sdk"),
                                                                    dict(JDK, toolchain="jdk", signed=True)]})
    by_name = {choice["name"]: choice for choice in choices}
    assert backend.license_terms(by_name["android-sdk"]["row"])["option"] == "--accept-android-sdk-license"
    assert backend.license_terms(by_name["jdk"]["row"]) is None
    assert i18n.TEXTS["{name} {version} (built on the host first, from its publisher's downloads: the start offers "
                      "it and asks for its licence)"]["de"].startswith("{name} {version} (wird zuerst auf dem Host")


def test_what_is_attached_or_not_signed_is_not_offered(ui, sai, picked, monkeypatch):
    page = page_on(ui, sai, monkeypatch, running())
    sai.answers[("toolchain", "list", "--json")] = (0, json.dumps([GO]), "")
    sai.answers[("toolchain", "catalog")] = catalog(JDK, state="unsigned")  # nobody vouched: never offered
    sai.answers[("toolchain", "list", "--run")] = (0, json.dumps([{"name": "go", "version": "1.27.3",
                                                                  "source": "start"}]), "")
    page.add_toolchain()
    assert picked.seen == [] and "attached to it already" in picked.notices[-1][1]
    assert ran(sai, "local", "toolchain", "attach") is None
    ui.answer_yes = False  # asked, and answered no: nothing happens
    sai.answers[("toolchain", "list", "--run")] = (0, "[]", "")
    page.add_toolchain()
    assert ui.asked[-1][0] == "toolchain-add" and ran(sai, "local", "toolchain", "attach") is None


def test_remove_toolchain_takes_one_added_during_the_run_and_asks_before_it_forces(ui, sai, picked, monkeypatch):
    page = page_on(ui, sai, monkeypatch, running())
    sai.answers[("toolchain", "list", "--run")] = (0, json.dumps([
        {"name": "go", "version": "1.27.3", "source": "start"}, {"name": "jdk", "version": "21", "source": "added"},
        {"name": "node", "version": "26", "source": "added"}]), "")
    picked.want = "node"
    busy = (1, "", "sandbox-ai toolchain: could not detach node: /opt/toolchains/node is in use in the sandbox (a "
                  "process runs from it or has a file of it open): --force detaches it anyway")
    sai.answers[("toolchain", "detach")] = lambda host, args: (0, "detached node", "") if "--force" in args else busy
    page.update_buttons()
    page.run_named["remove-toolchain"].click()
    assert picked.seen[0] == ("Remove toolchain from claude-1", ["go", "jdk", "node"])  # the start's too (R05)
    assert ui.asked[-1][0] == "toolchain-force" and "still in use" in ui.asked[-1][1]
    assert [call for call in sai.asked if call[1:3] == ("toolchain", "detach")] == [
        ("local", "toolchain", "detach", "claude-1", "node"),
        ("local", "toolchain", "detach", "claude-1", "node", "--force")]
    sai.answers[("toolchain", "list", "--run")] = (0, "[]", "")
    page.remove_toolchain()
    assert "No toolchain is attached to claude-1." in picked.notices[-1][1]


START_GIVEN = ("sandbox-ai toolchain: go was given at the start of claude-1 and stays for this run; it is out of the "
               "session's options now: its next start is without it - restart it now with: sandbox-ai resume api "
               "--restart")


def test_remove_toolchain_of_one_given_at_the_start_offers_the_restart_without_it(ui, sai, picked, monkeypatch):
    """Dead-end R05: one given at the start was not offered at all ("toolchains given at the start stay"); now it
    leaves the session's options there and the restart without it is asked, then done on that host."""
    page = page_on(ui, sai, monkeypatch, running("nas"))
    sai.answers[("toolchain", "list", "--run")] = (0, json.dumps([{"name": "go", "version": "1", "source": "start"}]),
                                                  "")
    sai.answers[("toolchain", "detach")] = (1, "", START_GIVEN)
    restarted = []
    monkeypatch.setattr(page, "restart_agent", lambda host, start, title, options=(): restarted.append((host, start)))
    page.remove_toolchain()
    action, text, _accept = ui.asked[-1]
    assert action == "start-restart" and "Restart api now without go?" in text
    assert restarted == [("nas", "api")]


def test_remove_toolchain_that_others_require_detaches_them_first_after_one_question(ui, sai, picked, monkeypatch):
    page = page_on(ui, sai, monkeypatch, running())
    sai.answers[("toolchain", "list", "--run")] = (0, json.dumps([{"name": "cc", "version": "14", "source": "added"},
                                                                  {"name": "rust", "version": "1", "source": "added"}]),
                                                  "")
    picked.want = "cc"
    detached = []

    def detach(host, args):
        if args[-1] == "cc" and "rust" not in detached:
            return 1, "", "sandbox-ai toolchain: rust requires cc: detach it first"
        detached.append(args[-1])
        return 0, f"detached {args[-1]} from claude-1", ""
    sai.answers[("toolchain", "detach")] = detach
    page.remove_toolchain()
    assert ui.asked[-1][0] == "toolchain-detach" and "Detach rust first, then cc?" in ui.asked[-1][1]
    assert detached == ["rust", "cc"]


def test_the_backend_names_only_valid_runs_and_toolchains(sai):
    assert backend.valid_toolchain("go") and backend.valid_toolchain("jdk@21.0.13+9")
    for bad in ("Go", "bin", "go;rm", "--force", "go@", "", None):
        assert not backend.valid_toolchain(bad)
    assert sai.toolchain_attach("claude-1", "--offline")[0] == 2 and sai.toolchain_detach("x y", "go")[0] == 2
    assert sai.toolchain_add("../go")[0] == 2 and sai.asked == []
    sai.answers[("toolchain", "list", "--json")] = (0, json.dumps([GO, {"name": "BAD"}, "x"]), "")
    sai.answers[("toolchain", "catalog")] = (1, "", "sandbox-ai toolchain: not published there (yet)")
    found = sai.host_toolchains("local")
    assert [row["name"] for row in found["installed"]] == ["go"] and found["catalog"] == []
    assert "not published" in found["problem"]
    # A refusal of several lines keeps them (a message, printable_text), not "\\x0a"
    sai.answers[("toolchain", "catalog")] = (1, "", "sandbox-ai toolchain: not read:\n  - no network")
    assert "not read:\n  - no network" in sai.host_toolchains("local")["problem"]


def test_the_actions_are_on_the_rows_right_click_and_in_a_terminal_tabs_menu(window, monkeypatch):
    """The buttons of While it runs are what a row's menu and a terminal tab's While it runs submenu are made of."""
    page = window.sandboxes
    texts = [getattr(button, "label", "") or button.accessibleName() for button in page.run_buttons]
    assert "Add toolchain…" in texts and "Remove toolchain…" in texts
    instance = running()
    page.instances[instance.key] = instance
    monkeypatch.setattr(window, "select_quietly", lambda key: True)
    clicked = []
    monkeypatch.setattr(page, "target", lambda: clicked.append("add"))  # (add_toolchain asks for its target first)
    page.run_named["add-toolchain"].setEnabled(True)
    page.run_named["remove-toolchain"].setEnabled(False)
    menu = window.run_menu_for(window, instance)
    # (under Add… and Remove…, one level down since 0.1.234: the user's shorter menu)
    entries = {action.text(): action for top in menu.actions()
               for action in ([top] + (top.menu().actions() if top.menu() is not None else []))}
    assert entries["Add toolchain…"].isEnabled() and not entries["Remove toolchain…"].isEnabled()
    assert entries["Add toolchain…"].toolTip() == page.run_named["add-toolchain"].toolTip()  # with its reason
    # ... and the right click on a row of the Sessions page offers the same two buttons
    from sandbox_ai_app import widgets
    offered = [inner for entry in page.table.menu_entries()
               for inner in (entry.entries if isinstance(entry, widgets.MenuGroup) else [entry])]
    assert page.run_named["add-toolchain"] in offered and page.run_named["remove-toolchain"] in offered
    entries["Add toolchain…"].trigger()
    assert clicked == ["add"]


# --- versions (the user 2026-11-23: "add toolchain support for older toolchain versions") -------------------------


def jdk_row(version, toolchain=None, **more):
    row = {"name": "jdk", "version": version, "commands": ["java"], "hosts": [], "allow": [], "size": 300 << 20,
           **more}
    if toolchain:
        row["toolchain"] = toolchain
    return row


STORE_TWO = [jdk_row("17.0.21+9", "jdk@17"), jdk_row("21.0.13+9", "jdk")]
CATALOG_THREE = [jdk_row("21.0.13+9", "jdk"), jdk_row("17.0.21+9", "jdk@17"), jdk_row("11.0.33+10", "jdk@11")]


def test_every_version_is_offered_by_what_the_host_takes_for_it():
    choices = backend.toolchain_choices({"installed": STORE_TWO, "catalog": CATALOG_THREE})
    assert [(c["value"], c["version"], c["stored"]) for c in choices] == [
        ("jdk", "21.0.13+9", True), ("jdk@17", "17.0.21+9", True), ("jdk@11", "11.0.33+10", False)]
    # a toolchain attached is left out with all its versions (one version of a toolchain per sandbox)
    assert backend.toolchain_choices({"installed": STORE_TWO, "catalog": CATALOG_THREE}, attached={"jdk"}) == []
    # the catalog's newest while the store has an older one: never NAME alone (at a start that is the store's newest)
    only_17 = backend.toolchain_choices({"installed": [jdk_row("17.0.21+9", "jdk")], "catalog": CATALOG_THREE})
    assert [(c["value"], c["version"], c["stored"]) for c in only_17] == [
        ("jdk@17", "17.0.21+9", True), ("jdk@21", "21.0.13+9", False), ("jdk@11", "11.0.33+10", False)]
    # a host's sandbox-ai before versions names no "toolchain" and takes exact versions only: the store's newest by
    # its name, every other by its exact version
    old = backend.toolchain_choices({"installed": [jdk_row("21.0.9+10")],
                                     "catalog": [jdk_row("21.0.13+9"), jdk_row("17.0.21+9")]})
    assert [(c["value"], c["stored"]) for c in old] == [("jdk", True), ("jdk@21.0.13+9", False),
                                                        ("jdk@17.0.21+9", False)]
    assert [c["value"] for c in backend.toolchain_choices({"installed": [], "catalog": [jdk_row("21.0.13+9"),
                                                                                        jdk_row("17.0.21+9")]})] == \
        ["jdk", "jdk@17.0.21+9"]


def test_the_boards_toolchains_field_lists_the_qt_toolchains_with_their_versions(sai, qapp, monkeypatch):
    """The user, 2026-11-24: Qt for Python and C++ as toolchains - the Board's field (and its inspector) offers
    pyside6 and qt with their versions, the long-term line by its start (pyside6@6.11, qt@6.11), as the host names
    them; nothing of it is a list in the app."""
    from conftest import wait_until
    from sandbox_ai_app.board_view import BoardPage

    def row(name, version, toolchain, commands):
        return {"name": name, "version": version, "toolchain": toolchain, "commands": commands, "hosts": [],
                "allow": [], "size": 700 << 20}
    store = [row("pyside6", "6.12.0", "pyside6", ["pyside6-uic"])]
    catalog = [row("pyside6", "6.12.0", "pyside6", ["pyside6-uic"]),
               row("pyside6", "6.11.3", "pyside6@6.11", ["pyside6-uic"]),
               row("qt", "6.12.0", "qt", ["qmake", "moc"]), row("qt", "6.11.3", "qt@6.11", ["qmake", "moc"])]
    assert [(c["value"], c["version"], c["stored"]) for c in backend.toolchain_choices(
        {"installed": store, "catalog": catalog})] == [
        ("pyside6", "6.12.0", True), ("pyside6@6.11", "6.11.3", False), ("qt", "6.12.0", False),
        ("qt@6.11", "6.11.3", False)]
    view = BoardPage(sai, lambda *a, **k: None, lambda: {"board_grid": 20})
    monkeypatch.setattr(sai, "host_toolchains", lambda host="local": {
        "installed": store, "catalog": catalog, "signed": True, "problem": None})
    filled = []
    view.value_provider("--toolchain")(lambda items, note=None: filled.append((items, note)))
    wait_until(qapp, lambda: filled, 10.0)
    assert filled[0] == ([("pyside6 6.12.0 (in the store)", "pyside6"),
                          ("pyside6 6.11.3 (not in the store: the start adds it, asked first)", "pyside6@6.11"),
                          ("qt 6.12.0 (not in the store: the start adds it, asked first)", "qt"),
                          ("qt 6.11.3 (not in the store: the start adds it, asked first)", "qt@6.11")], None)


def test_the_boards_toolchains_field_lists_every_version(sai, qapp, monkeypatch):
    from conftest import wait_until
    from sandbox_ai_app.board_view import BoardPage
    view = BoardPage(sai, lambda *a, **k: None, lambda: {"board_grid": 20})
    monkeypatch.setattr(sai, "host_toolchains", lambda host="local": {
        "installed": STORE_TWO, "catalog": CATALOG_THREE, "signed": True, "problem": None})
    filled = []
    view.value_provider("--toolchain")(lambda items, note=None: filled.append((items, note)))
    wait_until(qapp, lambda: filled, 10.0)
    assert filled[0] == ([("jdk 21.0.13+9 (in the store)", "jdk"), ("jdk 17.0.21+9 (in the store)", "jdk@17"),
                          ("jdk 11.0.33+10 (not in the store: the start adds it, asked first)", "jdk@11")], None)
    # (round 3, A8/A9: no command to copy in the list - the start adds what the store lacks, asked first)
    assert "{name} {version} (add it first: sandbox-ai toolchain add {value})" not in i18n.TEXTS
    assert "toolchain add" not in i18n.TEXTS["{name} {version} (not in the store: the start adds it, asked first)"]["de"]
    view.deleteLater()


def test_add_toolchain_offers_each_version_and_attaches_the_one_chosen(ui, sai, picked, monkeypatch):
    page = page_on(ui, sai, monkeypatch, running())
    sai.answers[("toolchain", "list", "--json")] = (0, json.dumps(STORE_TWO), "")
    sai.answers[("toolchain", "catalog")] = catalog(*CATALOG_THREE)
    sai.answers[("toolchain", "list", "--run")] = (0, "[]", "")
    sai.answers[("toolchain", "attach")] = (0, "attached jdk 17.0.21+9", "")
    sai.answers[("toolchain", "add")] = (0, "added jdk 11.0.33+10", "")
    picked.want = "jdk 17.0.21+9"
    page.add_toolchain()
    assert picked.seen[0][1] == ["jdk 21.0.13+9: java", "jdk 17.0.21+9: java",
                                 "jdk 11.0.33+10 (downloaded from the signed catalog first)"]
    assert ran(sai, "local", "toolchain", "attach") == ("local", "toolchain", "attach", "claude-1", "jdk@17", "--json")
    assert ran(sai, "local", "toolchain", "add") is None
    sai.asked.clear()
    picked.want = "jdk 11"
    page.add_toolchain()
    assert ran(sai, "local", "toolchain", "add") == ("local", "toolchain", "add", "jdk@11")
    assert ran(sai, "local", "toolchain", "attach") == ("local", "toolchain", "attach", "claude-1", "jdk@11", "--json")
    # one version is attached: no other version of it is offered
    sai.answers[("toolchain", "list", "--run")] = (0, json.dumps([{"name": "jdk", "version": "17.0.21+9",
                                                                  "source": "added"}]), "")
    picked.seen.clear()
    page.add_toolchain()
    assert picked.seen == [] and "attached to it already" in picked.notices[-1][1]


# --- a toolchain its host's store lacks after all: the app builds what it needs, on that host (user report 2026-12-25)

PYSIDE = {"name": "pyside6", "version": "6.10.1", "commands": ["pyside6-uic", "pyside6-rcc"], "hosts": [],
          "allow": [], "size": 300 << 20}
LACKING = ("sandbox-ai toolchain: the toolchain pyside6 is not in the store: sandbox-ai toolchain add pyside6\n"
           "What fixes it (copy these lines), then attach it again:\n  sandbox-ai toolchain add pyside6\n"
           "Or attach it again with --yes: sandbox-ai does it first, without asking.\n")


def lacking_once(attaches, then=(0, "attached pyside6 6.10.1 to api at /opt/toolchains/pyside6", "")):
    def attach(host, args):
        attaches.append((host, *args))
        return (1, "", LACKING) if len(attaches) == 1 else then
    return attach


def toolchain_commands(sai):
    return [asked[:3] for asked in sai.asked if asked[1:2] == ("toolchain",) and asked[2] in ("add", "attach")]


def test_a_toolchain_the_remote_hosts_store_lacks_is_added_there_after_one_question_then_attached(ui, sai, picked,
                                                                                                    monkeypatch):
    page = page_on(ui, sai, monkeypatch, running("mac"))
    sai.answers[("toolchain", "list", "--json")] = (0, json.dumps([PYSIDE]), "")  # (its list said it was there)
    sai.answers[("toolchain", "catalog")] = catalog(PYSIDE)
    sai.answers[("toolchain", "add")] = (0, "added pyside6 6.10.1", "")
    attaches = []
    sai.answers[("toolchain", "attach")] = lacking_once(attaches)
    page.add_toolchain()
    offers = [asked for asked in ui.asked if "not in the store" in asked[1]]
    assert len(offers) == 1, ui.asked
    action, text, accept = offers[0]
    assert action == "toolchain-add" and "pyside6" in text and "mac" in text and "api" in text
    assert accept == "Add and attach"
    assert toolchain_commands(sai) == [("mac", "toolchain", "attach"), ("mac", "toolchain", "add"),
                                       ("mac", "toolchain", "attach")]
    assert ran(sai, "mac", "toolchain", "add") == ("mac", "toolchain", "add", "pyside6")
    assert attaches[-1] == ("mac", "toolchain", "attach", "api", "pyside6", "--json")
    assert picked.notices[-1][1] == (0, "attached pyside6 6.10.1 to api at /opt/toolchains/pyside6", "")


def test_declined_the_refusal_is_shown_and_nothing_is_added(ui, sai, picked, monkeypatch):
    page = page_on(ui, sai, monkeypatch, running("mac"))
    sai.answers[("toolchain", "list", "--json")] = (0, json.dumps([PYSIDE]), "")
    sai.answers[("toolchain", "catalog")] = catalog(PYSIDE)
    attaches = []
    sai.answers[("toolchain", "attach")] = lacking_once(attaches)
    answers = iter([True, False])  # the mount: yes; the add on mac: no
    monkeypatch.setattr(ui, "ask_first", lambda parent, action, title, text, accept, **more:
                        ui.asked.append((action, text, accept)) or next(answers))
    page.add_toolchain()
    assert toolchain_commands(sai) == [("mac", "toolchain", "attach")]
    assert picked.notices[-1][1] == (1, "", LACKING)


def test_a_failed_add_is_said_first_and_nothing_is_attached(ui, sai, picked, monkeypatch):
    page = page_on(ui, sai, monkeypatch, running("mac"))
    sai.answers[("toolchain", "list", "--json")] = (0, json.dumps([PYSIDE]), "")
    sai.answers[("toolchain", "catalog")] = catalog(PYSIDE)
    sai.answers[("toolchain", "add")] = (1, "downloading pyside6 ...\n", "sandbox-ai toolchain: the download failed\n")
    attaches = []
    sai.answers[("toolchain", "attach")] = lacking_once(attaches)
    page.add_toolchain()
    assert toolchain_commands(sai) == [("mac", "toolchain", "attach"), ("mac", "toolchain", "add")]
    status, out, err = picked.notices[-1][1]
    shown = (out + err).strip()
    assert status == 1 and shown.startswith("pyside6 was not added on mac, so it was not attached")
    assert shown.index("the download failed") < shown.index("downloading pyside6")  # (the error before the progress)


def test_the_refusals_name_the_toolchains_to_add():
    assert backend.toolchains_lacking(LACKING) == ["pyside6"]
    assert backend.toolchains_lacking("sandbox-ai toolchain: the toolchain go, python is not in the store: "
                                      "sandbox-ai toolchain add go python") == ["go", "python"]
    assert backend.toolchains_lacking("the toolchain jdk 17 is not in the store (installed: 21.0.9): sandbox-ai "
                                      "toolchain add jdk@17") == ["jdk@17"]
    assert backend.toolchains_lacking("could not attach go: the helper failed") == []
    assert backend.toolchains_lacking("is not in the store: sandbox-ai toolchain add ../x; rm -rf /") == []


KEPT = ("sandbox-ai toolchain: claude-01205c72 runs in podman machine's VM: a toolchain cannot be mounted into it while "
        "it runs. --toolchain python is kept in the session's options: its next start has it - restart it now with: "
        "sandbox-ai resume api --restart\n")


def test_where_only_a_restart_attaches_it_the_restart_is_offered(ui, sai, picked, monkeypatch):
    """A host where a running sandbox takes no toolchain (a Mac: podman machine's VM) keeps it for the next start:
    the restart that gives it is offered, asked first (its sandbox ends), and done on that host."""
    page = page_on(ui, sai, monkeypatch, running("mac"))
    sai.answers[("toolchain", "list", "--json")] = (0, "[]", "")
    sai.answers[("toolchain", "catalog")] = catalog({**GO, "name": "python", "version": "3.14.10"})
    sai.answers[("toolchain", "add")] = (0, "added python 3.14.10", "")
    sai.answers[("toolchain", "attach")] = (1, "", KEPT)
    restarted = []
    monkeypatch.setattr(page, "restart_agent", lambda host, start, title, options=(): restarted.append((host, start)))
    page.add_toolchain()
    action, text, accept = ui.asked[-1]
    assert action == "start-restart" and "kept in the session's options" in text and "Restart api now" in text
    assert restarted == [("mac", "api")]
    answers = iter([True, False])  # the add and mount: yes; the restart: no - what the host said is shown
    monkeypatch.setattr(ui, "ask_first", lambda parent, action, title, text, accept, **more: next(answers))
    restarted.clear()
    page.add_toolchain()
    assert restarted == [] and picked.notices[-1][1] == (1, "", KEPT)
    assert backend.toolchain_restart(KEPT) == "api" and backend.toolchain_restart("resume x; y --restart") is None


# --- what the catalog cannot offer here, said as that (audit 5 F1, F3) -------------------------------------------

def test_a_toolchain_only_for_other_machines_is_said_as_that(ui, sai, picked, monkeypatch):
    """Audit 5 F3: pyside6 on an arm64 Mac was said as "attached already, or neither store nor catalog has it"."""
    page = page_on(ui, sai, monkeypatch, running("mac"))
    sai.answers[("toolchain", "list", "--json")] = (0, "[]", "")
    sai.answers[("toolchain", "catalog")] = (0, json.dumps({
        "toolchains": [GO], "signature": {"state": "good"}, "arch": "aarch64",
        "elsewhere": [{"name": "pyside6", "arch": ["x86_64"]}]}), "")
    sai.answers[("toolchain", "list", "--run")] = (0, "[]", "")
    page.toolchain_for("mac", "claude-1", "pyside6")
    assert picked.notices[-1][1] == ("pyside6 is not available for this machine (aarch64): the signed catalog has it "
                                     "for x86_64 only.")
    assert ran(sai, "mac", "toolchain", "attach") is None and ran(sai, "mac", "toolchain", "add") is None


def test_an_unverifiable_catalog_says_why_and_offers_what_makes_the_check_possible(ui, sai, picked, monkeypatch):
    """Audit 5 F1: the catalog went silently ("In a terminal: sandbox-ai toolchain catalog"). Now why, how many, and
    its fix (here: sandbox-ai update, done there), then the choice anew."""
    page = page_on(ui, sai, monkeypatch, running("mac"))
    sai.answers[("toolchain", "list", "--json")] = (0, "[]", "")
    update = {"id": "catalog-key", "kind": "catalog", "name": "toolchains", "missing": "no trusted key",
              "title": "get sandbox-ai's keys", "commands": [["sandbox-ai", "update"]], "verdict": "manual"}
    reads = []

    def read(host, args):
        reads.append(args)
        return (0, json.dumps({"toolchains": [GO, JDK], "signature": {"state": "unverifiable", "reason":
                                                                     "no trusted key"}, "signature_fixes": [update],
                               "arch": "aarch64"}), "")
    sai.answers[("toolchain", "catalog")] = read
    monkeypatch.setattr(ui.widgets, "AUTO_ANSWER", False)  # (declined: nothing is done, said once)
    shown = []
    monkeypatch.setattr(ui.widgets, "choose", lambda parent, title, text, choices, **kw: shown.append(
        (text, choices)))
    page.toolchain_for("mac", "claude-1")
    text, choices = shown[0]
    assert text.startswith("The toolchain catalog of mac could not be verified (no trusted key), so its 2 "
                           "toolchains are not offered.")
    assert "In a terminal" not in text and choices == [("again", "Check again")]
    assert len(reads) == 1
