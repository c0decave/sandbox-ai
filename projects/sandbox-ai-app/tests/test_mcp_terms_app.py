"""An MCP server whose license has terms (CodeQL: GitHub's CodeQL Terms; no image is published, so it is built on this
machine only): the app asks - the terms, their key sentences and the link to the full text, Accept / Cancel - before
anything is built (user, 2026-11-30: "the sandbox-ai app asks whether to use CodeQL, with the terms and Accept -> then
build it in locally"). On Accept the build runs with `--accept-terms` (kept once for the user, not per start); on
Cancel nothing is built. The pages: the MCP page's catalog (Add on an entry with no image builds it), the Board's
start (a server a preset names: asked in the plan's license questions, never by "Fix all"), a licensed fix of the
launcher's own plan."""
import json

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import backend, prerequisites, widgets  # noqa: E402

TERMS = {"build_only": True, "name": "GitHub CodeQL Terms and Conditions",
         "url": "https://github.com/github/codeql-cli-binaries/blob/main/LICENSE.md",
         "file": "servers/codeql/LICENSES/GitHub-CodeQL-Terms-and-Conditions.txt",
         "summary": "CodeQL may be used only for academic research, demonstrations and the analysis of open source "
                    "code; any other code needs a paid GitHub Advanced Security licence.",
         "accept_env": "CODEQL_TERMS_ACCEPTED", "accept_value": "1", "accepted": False,
         "kept_in": "/home/me/.config/sandbox-ai/mcp-terms.json"}
COMMIT, ARCHIVE = "1" * 40, "a" * 64
ENTRY = {"name": "codeql", "network": "none", "hosts": [], "title": "CodeQL (GitHub): build it yourself",
         "digest": None, "_signature": {"state": "good"}, "_catalog_name": "sandbox-ai-mcp",
         "terms": {"name": TERMS["name"], "url": TERMS["url"], "build_only": True, "accepted": False}}


def plan(accepted=False):
    return {"entry": "mcp:codeql", "name": "codeql", "title": ENTRY["title"],
            "repository": "https://github.com/c0decave/sandbox-ai-mcp", "commit": COMMIT,
            "path": "servers/codeql", "archive_sha256": ARCHIVE, "catalog_label": "sandbox-ai-mcp", "signature": "good",
            "image": "x", "question": "...", "terms": {**TERMS, "accepted": accepted}}


# --- the words ------------------------------------------------------------------------------------------------------

def test_the_terms_dialog_shows_the_sentences_the_link_the_place_it_is_kept_and_cancel_is_the_default(monkeypatch):
    monkeypatch.setattr(widgets, "SHOWN", [])
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    assert widgets.accept_terms(None, "codeql", TERMS, building="Built on this machine from ...") is True
    ((title, text, _),) = widgets.SHOWN
    for must in (TERMS["name"], TERMS["summary"], TERMS["url"], TERMS["file"], TERMS["kept_in"],
                 "CODEQL_TERMS_ACCEPTED=1", "Built on this machine from ..."):
        assert must in text, must
    assert "codeql" in title and "once for your user" in text and "not per start" in text
    monkeypatch.setattr(widgets, "AUTO_ANSWER", False)
    assert widgets.accept_terms(None, "codeql", TERMS) is False


def test_a_plans_terms_are_checked_and_the_build_carries_the_acceptance_only_where_it_is_new():
    checked = prerequisites.checked_plan(json.dumps(plan()))
    assert checked["terms"]["url"] == TERMS["url"] and checked["terms"]["accepted"] is False
    assert prerequisites.plan_terms(checked) == checked["terms"]
    entry = {"signature": "good"}
    assert "--accept-terms" in prerequisites.build_args(checked, entry)
    kept = prerequisites.checked_plan(json.dumps(plan(accepted=True)))
    assert prerequisites.plan_terms(kept) is None and "--accept-terms" not in prerequisites.build_args(kept, entry)
    without = prerequisites.checked_plan(json.dumps({k: v for k, v in plan().items() if k != "terms"}))
    assert "terms" not in without and prerequisites.plan_terms(without) is None
    with pytest.raises(ValueError, match="terms"):  # (terms that are none are no "no terms")
        prerequisites.checked_plan(json.dumps({**plan(), "terms": {"name": "x", "url": "http://insecure", "summary": "y"}}))
    assert prerequisites.checked_terms({"name": "n\nx", "url": "https://e.example/x", "summary": "s"})["name"] == "n x"


def test_an_entry_without_an_image_is_built_on_the_host_not_pulled():
    assert backend.mcp_entry_unpublished(ENTRY) is True
    assert backend.mcp_entry_unpublished({**ENTRY, "digest": "published"}) is False
    assert backend.mcp_entry_unpublished({**ENTRY, "_listed": True}) is False  # (a host older than 0.1.95)
    prefix, remote = backend.SandboxAI().remote_catalog_entry(
        {"name": "codeql", "prefix": "mcp", "published": False, "signature": "good",
         "terms": {"name": TERMS["name"], "url": TERMS["url"], "build_only": True, "accepted": False,
                   "summary": "x" * 5000}})
    assert remote["digest"] is None and remote["terms"] == {"name": TERMS["name"], "url": TERMS["url"],
                                                          "build_only": True, "accepted": False}


# --- the MCP page -----------------------------------------------------------------------------------------------------

@pytest.fixture
def page(qapp, tmp_path, monkeypatch):
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "runtime"),
                      ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache")):
        monkeypatch.setenv(name, str(tmp_path / sub))
    (tmp_path / "runtime").mkdir()
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    from sandbox_ai_app import ui
    pending = []

    def background(function, *args, done, source=None, **kw):
        if kw.get("work"):  # the build, with no terminal tab in this test: held until the test lets it end
            pending.append((function, args, done))
            return
        done(function(*args), None)
    monkeypatch.setattr(ui, "background", background)
    sai = backend.SandboxAI()
    sai.ran, sai.accepted = [], False

    def host_run(host, *args, timeout=120, input=None):
        sai.ran.append(args)
        if "--build-plan" in args:
            return 0, json.dumps(plan(sai.accepted)), ""
        return 0, "codeql added\n", ""
    monkeypatch.setattr(sai, "host_run", host_run)
    monkeypatch.setattr(sai, "host_mcp_servers", lambda host: [])
    monkeypatch.setattr(sai, "host_mcp_catalog", lambda host, catalogs=(): ([("mcp", dict(ENTRY))], []))
    monkeypatch.setattr(ui, "ask_first", lambda *a, **k: widgets.AUTO_ANSWER and (sai.ran.append(("asked", a[2])) or True))
    monkeypatch.setattr(ui.AddServerDialog, "exec", lambda self: QtWidgets.QDialog.DialogCode.Accepted)
    shown = ui.McpPage(sai)
    shown.sai_, shown.pending = sai, pending
    shown.load_catalog()
    yield shown
    shown.close()


def add(page):
    page.catalog.selectRow(0)
    page.add()


def builds(page):
    return [args for args in page.sai_.ran if "--build" in args]


def test_the_catalog_says_it_is_built_here(page):
    assert page.catalog.item(0, 3).text() == "build here"


def test_accept_builds_with_the_acceptance_and_nothing_before_it(page):
    add(page)
    plans = [args for args in page.sai_.ran if "--build-plan" in args]
    assert len(plans) == 1 and plans[0][-1] == "--build-plan" and plans[0][-2] == "mcp:codeql"
    ((title, text, _),) = [shown for shown in widgets.SHOWN if "Licence terms" in shown[0]]
    assert TERMS["summary"] in text and TERMS["url"] in text and COMMIT in text and ARCHIVE in text
    assert not [args for args in page.sai_.ran if args and args[0] == "asked"], "one question: the terms, not a second"
    assert len(page.pending) == 1 and builds(page) == []
    function, args, done = page.pending.pop()
    done(function(*args), None)
    (build,) = builds(page)
    assert build[-7:] == ("--build", "--commit", COMMIT, "--source-sha256", ARCHIVE, "--yes", "--accept-terms")


def test_cancel_builds_and_adds_nothing(page, monkeypatch):
    monkeypatch.setattr(widgets, "AUTO_ANSWER", False)
    add(page)
    assert builds(page) == [] and page.pending == []
    assert "license terms were not accepted" in page.catalog_status.text()
    assert [args for args in page.sai_.ran if "--build-plan" in args]  # (what would be built was read: nothing else)


def test_terms_accepted_before_are_not_asked_again_and_the_build_is_asked_as_any_build(page):
    page.sai_.accepted = True
    add(page)
    assert not [shown for shown in widgets.SHOWN if "Licence terms" in shown[0]]
    assert ("asked", "Build mcp:codeql") in page.sai_.ran
    function, args, done = page.pending.pop()
    done(function(*args), None)
    (build,) = builds(page)
    assert "--accept-terms" not in build and build[-4:] == ("--source-sha256", ARCHIVE, "--yes") or \
        "--accept-terms" not in build


def test_a_host_that_lists_it_as_unpublished_but_has_an_image_adds_it_as_before(page):
    real = page.sai_.host_run

    def run(host, *args, **kw):
        if "--build-plan" in args:
            page.sai_.ran.append(args)
            return 1, "", "sandbox-ai mcp: codeql has a published image in its catalog: sandbox-ai mcp add codeql adds it"
        return real(host, *args, **kw)
    page.sai_.host_run = run
    add(page)
    function, args, done = page.pending.pop()
    done(function(*args), None)
    adds = [args for args in page.sai_.ran if "--build-plan" not in args and args and args[0] == "mcp"]
    assert adds and "--build" not in adds[-1] and adds[-1][-1] == "mcp:codeql"
