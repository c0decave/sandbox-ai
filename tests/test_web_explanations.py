"""Approvals review 2026-12-21 r3 M7 / R5-3: the user forbids always-visible explanation lines; the desktop app puts
them behind its setting Show explanations (default off), the web had no such setting. It has one now, kept in this
browser and off by default, and the Approvals page's explanations follow it; warnings and data stay."""
import shutil

import pytest

from test_web import FAKE_DOM, run_driver

DRIVER = FAKE_DOM + r"""
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c" }; state.page = "approvals"; state.host = "local";', context);
  const open = [{ host: "local", id: "1-1", run: "r", sandbox: "r", kind: "tool", question: "call a tool", state: "timeout",
    seconds_left: 0, max_scope: "run", details: "{}", always: "Allow always: x.example" },
    { host: "local", id: "1-2", run: "r", sandbox: "r", kind: "connect", question: "connect to x.example:443", state: "open",
      seconds_left: 30, max_scope: "always", always: "Allow always: x.example" }];
  answer = (method, path) => method === "GET" ? { questions: open, errors: {} } : {};
  await vm.runInContext("pages.approvals(__main)", context);
  const hints = (root) => root.all().filter(n => (n.className || "").split(" ").includes("hint"));
  const shown = (root) => hints(root).filter(n => !(n.className || "").split(" ").includes("explain")).map(n => n.textContent);
  result.shown = shown(main);
  result.explained = hints(main).filter(n => (n.className || "").split(" ").includes("explain")).length;
  result.off = vm.runInContext("explanationsShown()", context);
  vm.runInContext("showExplanations(true)", context);
  result.bodyOn = document.body.className.split(" ").includes("explanations");
  vm.runInContext("showExplanations(false)", context);
  result.bodyOff = document.body.className.split(" ").includes("explanations");
  vm.runInContext('setLanguage("de")', context);
  result.german = vm.runInContext('t("Show explanations")', context);
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_approvals_page_shows_no_explanation_line_unless_explanations_are_on(tmp_path):
    result = run_driver(tmp_path, DRIVER, "explanations")
    assert result["off"] is False, "off by default, as the app's"
    assert result["explained"] >= 3, "the page's intro, the timed-out row's line and the arguments' line"
    allowed = ("No open questions.", "Loading…")
    assert [text for text in result["shown"] if not text.startswith(allowed) and "selected" not in text] == [], \
        result["shown"]
    assert result["bodyOn"] is True and result["bodyOff"] is False
    assert result["german"] == "Erklärungen anzeigen"
