"""The web interface's running start: its Resources card's Browser (POST /api/hosts/HOST/starts/NAME/browser:
`sandbox-ai browser start` there). The user (2026-11-28): a session that predefines no browser (sandbox-ai list's
browser_preset is null) is asked which browser opens now - each kind with the line that tells it apart (behind Tor
what Tor means for it) - and nothing is sent until one is chosen; one that predefines one starts it as before. The
handler's side: test_web_matrix.py (browser start's words)."""
import json
import shutil

import pytest

from test_web import FAKE_DOM, logged_in, run_driver  # noqa: F401

DRIVER = FAKE_DOM + r"""
const posts = () => calls.filter(c => c.method !== "GET").map(c => [c.path, JSON.parse(c.body)]);
const byId = (id) => document.getElementById(id);
const START = __START__;
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "ct1"; state.page = "logs"; state.hosts = [{ name: "ct1", kind: "ssh", ssh: "root@ct1", port: 22 }];', context);
  answer = (method, path, sent) => {
    if (path === "/api/hosts/ct1/starts/web/browser") return { ok: true, kind: JSON.parse(sent).kind || "chromium", message: "web has its browser now" };
    if (method === "GET") return path.includes("/limits/") ? {} : [];
    return { output: "done" };
  };
  vm.runInContext(`resourcesCard(__main, ${JSON.stringify(START)})`, context);
  await settle();
  const card = byId("resources-card"), kind = byId("browser-live-kind");
  result.offered = kind.children.map(o => [o.value, o.textContent]);
  result.disabled = kind.children.filter(o => "disabled" in o.attributes).map(o => o.value);
  result.line = byId("browser-live-line").textContent;
  button(card, "Start its browser now").fire("click"); await settle();
  result.unchosen = [posts().length, card.all().map(n => n.textContent).find(text => text === "Choose which browser opens now.") || null];
  kind.value = "firefox"; kind.fire("change");
  result.chosenLine = byId("browser-live-line").textContent;
  const yes = () => card.all().find(n => n.tagName === "button" && n.textContent === "Yes, start it");
  if (!yes()) { button(card, "Start its browser now").fire("click"); await settle(); }
  yes().fire("click"); await settle();
  result.posts = posts();
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""

START = {"name": "web", "id": "web-1", "host": "ct1", "state": "running", "kind": "session", "directory": "/d",
         "keep": True}


def drive(tmp_path, start, name):
    return run_driver(tmp_path, DRIVER.replace("__START__", json.dumps(start)), name)


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_none_predefined_asks_which_browser_opens_now(tmp_path):
    result = drive(tmp_path, {**START, "browser_preset": None}, "browser_choice")
    assert result["offered"] == [["", "Which browser opens now? Choose one"], ["chromium", "Chromium"],
                                 ["firefox", "Firefox ESR"], ["torbrowser", "Tor Browser (only in a Tor start)"]]
    assert result["disabled"] == ["torbrowser"], "greyed outside a Tor start, with why"
    assert "Chromium: You, or the agent too (DevTools)" in result["line"] and "Firefox ESR: You, or the agent too (WebDriver BiDi)" in result["line"]
    assert result["unchosen"] == [0, "Choose which browser opens now."], "nothing sent before a choice"
    assert result["chosenLine"] == "You, or the agent too (WebDriver BiDi). Sites see an ordinary Firefox."
    assert result["posts"] == [["/api/hosts/ct1/starts/web/browser", {"confirm": True, "kind": "firefox"}]]


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_a_predefined_browser_is_its_own_and_behind_tor_its_line_says_so(tmp_path):
    result = drive(tmp_path, {**START, "vpn_type": "tor",
                              "browser_preset": {"kind": "firefox", "control": "human", "from": "start"}},
                   "browser_preset")
    assert result["offered"][0] == ["", "Its own: Firefox ESR"]
    assert [kind for kind, _ in result["offered"][1:]] == ["torbrowser", "chromium", "firefox"], "Tor Browser first"
    assert not result["disabled"]
    assert result["line"] == "You, or the agent too. Behind Tor sites see a Tor exit, but can fingerprint it."
    assert result["unchosen"][1] is None, "its own: asked and started without a choice"
    assert result["posts"] == [["/api/hosts/ct1/starts/web/browser", {"confirm": True, "kind": "firefox"}]]


def test_the_handler_takes_tor_browser_and_an_older_host_is_told_it_needs_a_newer_sandbox_ai(logged_in):
    import test_web as tw
    status, out = logged_in("POST", "/api/hosts/ct1/starts/web/browser", {"kind": "torbrowser", "confirm": True})
    assert status == 200, out
    assert logged_in.runner.calls[-1] == ("ct1", ["browser", "start", "--json", "--", "web", "torbrowser"])
    gate = next(entry for entry in tw.w.NEWER if entry[2](["browser", "start", "--json", "--", "web", "torbrowser"]))
    assert gate[0] == tw.w.TORBROWSER_SINCE and "Tor Browser" in gate[1]
    assert gate[2](["claude", "--vpn", "anon", "--browser", "torbrowser"]) and gate[2](["build", "torbrowser"])
    assert next(entry for entry in tw.w.NEWER if entry[2](["browser", "start", "--json", "--", "web"]))[0] != \
        tw.w.TORBROWSER_SINCE, "a plain browser start needs no newer host"


DRIVEN = FAKE_DOM + r"""
const posts = () => calls.filter(c => c.method !== "GET").map(c => [c.path, JSON.parse(c.body)]);
const byId = (id) => document.getElementById(id);
const START = __START__;
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "ct1"; state.page = "logs"; state.hosts = [{ name: "ct1", kind: "ssh", ssh: "root@ct1", port: 22 }];', context);
  answer = (method, path, sent) => {
    if (path === "/api/hosts/ct1/starts/web/browser") return { ok: true, kind: "chromium", message: "web has its browser now" };
    if (method === "GET") return path.includes("/limits/") ? {} : [];
    return { output: "done" };
  };
  vm.runInContext(`resourcesCard(__main, ${JSON.stringify(START)})`, context);
  await settle();
  const card = byId("resources-card");
  result.control = byId("browser-live-control").children.map(o => o.textContent)[0];
  button(card, "Start its browser now").fire("click"); await settle();
  result.asked = card.all().map(n => n.textContent).filter(text => text.startsWith("Start a browser beside"));
  card.all().find(n => n.tagName === "button" && n.textContent === "Yes, start it").fire("click"); await settle();
  result.posts = posts();
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
@pytest.mark.parametrize("control, who", [("agent", "The agent"), ("both", "You and the agent"), ("human", None)])
def test_a_session_whose_own_browser_the_agent_drives_names_the_driver(tmp_path, control, who):
    """Review 2026-11-28 (revtb 7): the session's own browser was chosen with the agent driving it (session.json
    browser_chosen): the control list's first entry said "Its own (else you only)" and the confirmation named no
    driver - the browser came up agent-driven. Both name it now, and the request says it."""
    result = run_driver(tmp_path, DRIVEN.replace("__START__", json.dumps(
        {**START, "browser_preset": {"kind": "chromium", "control": control, "from": "chosen"}})), f"driven_{control}")
    if who:
        assert result["control"] == f"Its own: {who}"
        assert result["asked"] and f"driven by {who}?" in result["asked"][0] and "the agent can use" in \
            result["asked"][0]
        assert result["posts"] == [["/api/hosts/ct1/starts/web/browser", {"confirm": True, "control": control}]]
    else:
        assert result["control"] == "Its own (else you only)"
        assert result["asked"] and "driven by" not in result["asked"][0]
        assert result["posts"] == [["/api/hosts/ct1/starts/web/browser", {"confirm": True}]]
