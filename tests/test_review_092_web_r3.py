"""Review 0.2.92, area web, round 3 (docs/reviews/092/web-r3.md): Attach to... of an MCP server read the host's
refusal JSON of `mcp attach START --json` ({"ok": false, ...}, exit status 1) as done; Log out that failed (a token of
an earlier login of this browser, the service not reached) showed the page logged in again, or the login, without a
word while the session stayed; a Logs card's Follow stopped for good after one read that failed."""
import json
from pathlib import Path
import shutil
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_web import FAKE_DOM, FakeRunner, run_driver, w  # noqa: E402

NODE = pytest.mark.skipif(not shutil.which("node"), reason="needs node")


def refusal(error, **more):
    """What launcher.live_refused prints for a program, as a host's sandbox-ai ends with status 1."""
    return 1, json.dumps({"ok": False, "error": error, "refused": error, "code": "refused", "restart": None,
                          "resume": None, "fixes": [], **more}), f"sandbox-ai mcp: {error}\n"


def call(api, method, path, body=None):
    try:
        return 200, api.dispatch(method, path, body or {})
    except w.Refused as exc:
        return exc.status, {"error": str(exc), "code": exc.code, "params": exc.params}


# --- W1: Attach to... of an MCP server: a refusal is said, never "demo -> undefined" -------------------------------

GONE = "nothing named web runs or is kept (see: sandbox-ai list)"


@pytest.mark.parametrize("restart", [False, True])
def test_an_mcp_attach_refused_by_the_host_is_said_never_an_answer(restart):
    api = w.Api(FakeRunner({("mcp", "attach"): refusal(GONE)}))
    status, answer = call(api, "POST", "/api/hosts/nas/mcp/files/attach",
                          {"start": "web", "restart": restart, "confirm": True})
    assert status != 200, answer
    assert "nothing named web" in answer["error"]


def test_an_mcp_attach_that_only_a_restart_gives_offers_the_restart():
    words = ["mcp", "attach", "files", "web", "--restart"]
    api = w.Api(FakeRunner({("mcp", "attach"): refusal(
        "web runs on macOS: it takes an MCP server only at a start: restart it now with: sandbox-ai mcp attach files "
        "web --restart", code="restart", restart=words)}))
    status, answer = call(api, "POST", "/api/hosts/nas/mcp/files/attach", {"start": "web", "confirm": True})
    assert status == 409 and answer["code"] == "restart-needed", answer
    assert json.loads(answer["params"]["restart"]) == words
    assert "sandbox-ai mcp attach" not in answer["error"]  # (the page's Restart with it, never the line to type)


def test_an_mcp_attach_that_worked_is_still_its_answer():
    done = {"server": "files", "start": "web", "attached": "after a restart", "message": "files joins web's options"}
    api = w.Api(FakeRunner({("mcp", "attach"): (0, json.dumps(done), "")}))
    assert call(api, "POST", "/api/hosts/nas/mcp/files/attach", {"start": "web", "confirm": True}) == (200, done)


# --- W2: Log out that failed is said; a token of an earlier login is no reason to stay logged in --------------------

LOGOUT_DRIVER = FAKE_DOM + r"""
(async () => {
  const result = {};
  const run = async (mode) => {
    vm.runInContext('state.me = { user: "admin", csrf: "old", terminals: true }; state.loginMessage = null;', context);
    let loggedIn = true, posts = [];
    answer = (method, path) => {
      if (path === "/api/logout") {
        posts.push(calls[calls.length - 1].headers["X-CSRF-Token"]);
        if (mode === "unreached") return new Error("the service was not reached");
        // (the cookie names the session of a later login of this browser: the old token is refused)
        if (calls[calls.length - 1].headers["X-CSRF-Token"] !== "new") return { __status: 403, __code: "page-outdated", __error: "the page is out of date: reload it" };
        loggedIn = false; return { ok: true };
      }
      if (path === "/api/me") return loggedIn ? { user: "admin", csrf: "new", terminals: true } : { __status: 401, __code: "login-needed" };
      if (path === "/api/hosts") return [{ name: "local", kind: "local" }];
      if (path === "/api/policy") return { confirm: {}, order: { mode: [], telemetry: [] }, defaults: {} };
      if (path === "/api/starts" || path === "/api/starts/all") return { starts: [], errors: {}, seen: {}, age: {}, asking: [] };
      return method === "GET" ? [] : {};
    };
    await vm.runInContext("logout()", context); await settle();
    return { posts, loggedIn, login: Boolean(body.all().find(n => n.tagName === "button" && n.textContent === "Log in")),
             page: vm.runInContext("Boolean(state.me)", context),
             toasts: toasts().filter(t => /log out/i.test(t)) };
  };
  result.outdated = await run("outdated");
  for (const t of (document.getElementById("toasts") || new Node("x")).children.slice()) t.remove();
  result.unreached = await run("unreached");
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@NODE
def test_log_out_ends_the_session_the_browser_has_or_says_that_it_could_not(tmp_path):
    result = run_driver(tmp_path, LOGOUT_DRIVER, "logout")
    # a token of an earlier login: the session the cookie names now is ended (its own token), the login is shown
    assert result["outdated"]["posts"] == ["old", "new"], result
    assert result["outdated"]["loggedIn"] is False and result["outdated"]["login"] is True, result
    # the service not reached: said, and the page stays as it is (never a login shown over a session that lives)
    assert result["unreached"]["loggedIn"] is True and result["unreached"]["page"] is True, result
    assert result["unreached"]["toasts"] and "Could not log out" in result["unreached"]["toasts"][0], result


# --- W3: a Logs card's Follow goes on after a read that failed ----------------------------------------------------

FOLLOW_DRIVER = FAKE_DOM + r"""
(async () => {
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "nas"; state.page = "starts";', context);
  const timers = [];
  context.setTimeout = (f, ms) => { if (typeof f === "function" && ms === 5000) timers.push(f); return timers.length + 1; };
  let reads = 0;
  answer = (method, path) => {
    if (!path.includes("/logs/supervisor")) return method === "GET" ? [] : {};
    reads += 1;
    if (reads === 2) return new Error("ssh: nas did not answer");
    return { log: "supervisor", path: "/x/supervisor.log", size: 10, end: 10 * reads, skipped_bytes: 0, restarted: false, limit: 5000, lines: [`line ${reads}`] };
  };
  const card = vm.runInContext('logsCard(__main, { name: "web", host: "nas", kind: "session", state: "running" })', context);
  card.all().find(n => n.tagName === "input" && n.id === "logs-follow").checked = true;  // (the fake DOM: an attribute)
  card.all().find(n => n.tagName === "button" && n.dataset && n.attributes["data-log"] === "supervisor").fire("click");
  await settle();
  const result = { afterFirst: timers.length };
  timers.shift()(); await settle();                       // read 2: fails
  result.afterFailure = timers.length;                    // the next read is still due
  result.saidFailure = /did not answer/.test(card.textContent);
  if (timers.length) { timers.shift()(); await settle(); } // read 3: works again
  result.reads = reads;
  result.saidAfter = /did not answer/.test(card.textContent);
  result.text = card.all().find(n => n.tagName === "pre").textContent;
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@NODE
def test_a_logs_cards_follow_goes_on_after_a_read_that_failed(tmp_path):
    result = run_driver(tmp_path, FOLLOW_DRIVER, "follow")
    assert result["afterFirst"] == 1 and result["saidFailure"] is True, result
    assert result["afterFailure"] == 1 and result["reads"] == 3, result
    assert result["saidAfter"] is False and result["text"] == "line 1\nline 3", result


# --- W4: an address without its host (a link, a bookmark, the bare address) is made whole in place ----------------

HISTORY_DRIVER = FAKE_DOM + r"""
(async () => {
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "nas"; state.startsHost = "nas"; state.hosts = [{ name: "local", kind: "local" }, { name: "nas", kind: "ssh", ssh: "u@nas" }];', context);
  answer = (method) => (method === "GET" ? [] : {});
  const pushed = [], replaced = [];
  const where = vm.runInContext("location", context);
  let hash = "";
  Object.defineProperty(where, "hash", { get: () => hash, set: (v) => { hash = v; pushed.push(v); } });
  context.history = { state: null, replaceState: (s, title, url) => { hash = url; replaced.push(url); } };
  const result = {};
  for (const [address, page] of [["#doctor", "doctor"], ["", "starts"], ["#doctor@nas", "logs"], ["#logs@nas", "logs"], ["#kits@local", "kits"]]) {
    hash = address; pushed.length = 0; replaced.length = 0;
    if (address === "#kits@local") vm.runInContext('state.host = "nas"', context);
    vm.runInContext(`show(${JSON.stringify(page)})`, context); await settle();
    result[`${address || "(none)"} -> ${page}`] = { pushed: [...pushed], replaced: [...replaced] };
  }
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@NODE
def test_an_address_without_its_host_is_made_whole_in_place_and_a_new_page_is_a_step_of_back(tmp_path):
    result = run_driver(tmp_path, HISTORY_DRIVER, "history")
    assert result == {
        "#doctor -> doctor": {"pushed": [], "replaced": ["#doctor@nas"]},     # a bookmark: Back never leads to it again
        "(none) -> starts": {"pushed": [], "replaced": ["#starts@nas"]},      # the bare address
        "#doctor@nas -> logs": {"pushed": ["#logs@nas"], "replaced": []},     # another page: a step of Back
        "#logs@nas -> logs": {"pushed": [], "replaced": []},                  # the same: nothing
        "#kits@local -> kits": {"pushed": ["#kits@nas"], "replaced": []},     # another host: a step of Back
    }, result
