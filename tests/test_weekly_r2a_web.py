"""Weekly bug-class review 2026-12-27, R2-A: the GB classes (B3 dead ends, B5 state not carried, B10 defaults, B19
hollow UI, B21 swallowed failures) x the web interface (class-review/weekly-2026-12-27/R2-A.md). Through the page's
own JavaScript (FAKE_DOM: only fetch answered), the service's real routes and the launcher's real commands."""
import json
from pathlib import Path
import re
import shutil
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_web import FAKE_DOM, home, logged_in, run_driver, w  # noqa: E402,F401 (home: HOME and XDG isolated)

NODE = pytest.mark.skipif(not shutil.which("node"), reason="needs node")
APP = (ROOT / "sandbox" / "web" / "app.js").read_text()

LOCKED = {"__status": 409, "__code": "secrets-locked", "__params": {"host": "ct1"}, "__error": "the secrets are locked"}
GONE = {"__status": 502, "__code": "host-unreachable", "__params": {"host": "ct1"}, "__error": "ct1 did not answer"}


def driver(tmp_path, answers, steps, name):
    """The page's JS with the service's ANSWERS ({"METHOD path": answer or [answers, the last one kept]}) and STEPS
    run in it; what it printed (result) as JSON."""
    return run_driver(tmp_path, FAKE_DOM + r"""
const ANSWERS = %s;
(async () => {
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "ct1"; state.hosts = [{ name: "ct1", kind: "ssh", ssh: "root@ct1", port: 22 }];', context);
  answer = (method, path) => {
    const key = `${method} ${path}`;
    if (Object.prototype.hasOwnProperty.call(ANSWERS, key)) { const a = ANSWERS[key]; return Array.isArray(a) && a.length && a[0] && a[0].__list ? (a.length > 2 ? a.splice(1, 1)[0] : a[1]) : a; }
    return method === "GET" ? [] : { output: "" };
  };
  const result = {};
  const texts = (node) => node.all().map(n => n.tagName === "#text" ? n.text : "").join("");
  const buttons = (node) => node.all().filter(n => n.tagName === "button" && !n.hidden).map(n => n.textContent);
  const click = async (node, text) => { const b = node.all().find(n => n.tagName === "button" && n.textContent === text && !n.hidden); if (!b) throw new Error(`no button ${text}: ` + buttons(node).join(" | ")); b.fire("click"); await settle(); };
  %s
  await settle();
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
""" % (json.dumps(answers), steps), name)


def seq(*answers):
    """Answers given one after another (the last one kept)."""
    return [{"__list": True}, *answers]


# --- B19: a refusal whose fix went on with the action goes (it stayed as an error above what then worked) -----------

@NODE
def test_an_error_toast_goes_once_its_fix_did_the_action_again(tmp_path):
    """B19.36 for every fix, not only the restart: "Could not ...: the secrets are locked" stayed as an error toast
    above the action that the toast's own Unlock and go on had done."""
    out = driver(tmp_path, {"POST /api/hosts/ct1/thing": seq(LOCKED, {"output": "done"}), "POST /api/hosts/ct1/vault/unlock": {}}, r"""
  vm.runInContext(`(async () => { const go = async () => { try { await api("POST", hostPath("/thing", "ct1"), {}); toast("success", "The thing is done", ""); }
    catch (e) { failed("Could not do the thing", go)(e); } }; await go(); })()`, context);
  await settle();
  result.before = toasts();
  const box = document.getElementById("toasts");
  const field = box.all().find(n => n.tagName === "input" && (n.id || "").startsWith("unlock-offer-password"));
  field.value = "pw";
  await click(box, "Unlock and go on");
  result.after = toasts();
""", "toast-goes")
    assert any("Could not do the thing" in t for t in out["before"]), out
    assert not any("Could not do the thing" in t for t in out["after"]), out
    assert any("The thing is done" in t for t in out["after"]), out


@NODE
def test_an_error_toast_whose_fix_did_not_help_says_the_new_failure(tmp_path):
    """The refusal goes once its fix went on; when the action is refused again, that is said anew (never lost)."""
    out = driver(tmp_path, {"POST /api/hosts/ct1/thing": seq(GONE, GONE, {"output": "done"})}, r"""
  vm.runInContext(`(async () => { const go = async () => { try { await api("POST", hostPath("/thing", "ct1"), {}); toast("success", "The thing is done", ""); }
    catch (e) { failed("Could not do the thing", go)(e); } }; await go(); })()`, context);
  await settle();
  await click(document.getElementById("toasts"), "Try again");
  result.once = toasts().filter(t => t.includes("Could not do the thing")).length;
  await click(document.getElementById("toasts"), "Try again");
  result.after = toasts();
""", "toast-again")
    assert out["once"] == 1, out
    assert not any("Could not do the thing" in t for t in out["after"]) and any("The thing is done" in t for t in out["after"]), out


@NODE
def test_an_error_notice_in_the_page_is_answered_once_its_fix_went_on(tmp_path):
    """In the page: the refusal's red words go once its fix went on with the action (as a trusted host key's did);
    the fix's own line stays."""
    out = driver(tmp_path, {"POST /api/hosts/ct1/thing": seq(LOCKED, {"output": "done"}), "POST /api/hosts/ct1/vault/unlock": {}}, r"""
  const holder = document.createElement("div"); body.append(holder); context.__holder = holder;
  vm.runInContext(`(async () => { const go = async () => { try { await api("POST", hostPath("/thing", "ct1"), {}); __holder.append(notice("The thing is done", "ok")); }
    catch (e) { __holder.append(errorNotice(e, "Could not do the thing", go)); } }; await go(); })()`, context);
  await settle();
  result.before = texts(holder);
  holder.all().find(n => n.tagName === "input").value = "pw";
  await click(holder, "Unlock and go on");
  result.after = texts(holder);
  result.errors = holder.all().filter(n => (n.className || "").split(" ").includes("error")).length;
""", "notice-answered")
    assert "are locked" in out["before"], out
    assert "are locked" not in out["after"] and "Could not do the thing" not in out["after"], out
    assert "Secrets unlocked on ct1" in out["after"] and "The thing is done" in out["after"] and out["errors"] == 0, out


# --- B21: what could not be read is said with its fix or Try again - never "none", an empty choice or a false state --

@NODE
def test_the_start_form_says_what_of_the_host_could_not_be_read(tmp_path):
    """The new start's LLM servers, VPN profiles, MCP servers and cloud models: `.catch(() => {})` left the choices
    empty, and every MCP server of a preset said "not added on HOST yet" (with Add it here) while it may be there."""
    preset = {"id": "p1", "title": "P1", "agents": ["claude"], "category": "dev", "mcp": ["hub:binwalk"], "values": []}
    out = driver(tmp_path, {
        "GET /api/hosts/ct1/llm": seq(GONE, []), "GET /api/hosts/ct1/vpn": seq(GONE, []),
        "GET /api/hosts/ct1/mcp": seq(GONE, [{"name": "binwalk"}]), "GET /api/hosts/ct1/models": seq(GONE, {"agents": {}}),
        "GET /api/hosts/ct1/presets": [{"id": "p1", "title": "P1", "agents": ["claude"], "category": "dev"}],
        "GET /api/hosts/ct1/presets/p1": preset,
    }, r"""
  const byId = (id) => body.all().find(n => n.id === id);
  vm.runInContext('state.page = "starts"; state.startsHost = "ct1"; openTerminal = () => {};', context);
  await vm.runInContext("pages.starts(__main)", context); await settle();
  byId("agent").value = "claude"; byId("agent").fire("change"); await settle();
  byId("preset").value = "p1"; byId("preset").fire("change"); await settle();
  result.unread = texts(byId("start-unread"));
  result.retries = buttons(byId("start-unread")).filter(b => b === "Try again").length;
  result.mcp = texts(main);
  result.add = buttons(main).includes("Add it here");
  await click(byId("start-unread"), "Try again");
  byId("agent").value = "claude"; byId("agent").fire("change"); await settle();
  byId("preset").value = "p1"; byId("preset").fire("change"); await settle();
  result.again = texts(byId("start-unread"));
  result.mcpAgain = texts(main);
""", "start-form-unread")
    for what in ("LLM servers", "VPN profiles", "MCP servers", "cloud models"):
        assert f"The {what} of ct1 could not be read" in out["unread"], out["unread"]
    assert out["retries"] == 4, out
    assert "not known: the MCP servers of ct1 could not be read" in out["mcp"] and "not added on ct1 yet" not in out["mcp"], out
    assert not out["add"], out
    assert out["again"] == "" and "added on ct1" in out["mcpAgain"], out


@NODE
def test_a_spend_and_a_history_that_could_not_be_read_are_no_nothing_counted(tmp_path):
    """The monitor's spend panel said "No model request of NAME counted yet" and its history "No history recorded in
    this window yet" for a read that failed."""
    out = driver(tmp_path, {"GET /api/hosts/ct1/spend/r1": seq(GONE, {"budgets": [], "total": {"requests": 0}})}, r"""
  const holder = document.createElement("div"); body.append(holder);
  holder.append(vm.runInContext('spendPanel("ct1", "r1", "web", () => {})', context)); await settle();
  result.panel = texts(holder);
  await click(holder, "Try again");
  result.after = texts(holder);
""", "spend-unread")
    assert "counted yet" not in out["panel"] and "ct1 cannot be reached" in out["panel"], out
    assert "cannot be reached" not in out["after"], out
    assert "historyError ? olderFailed(historyError, host, loadHistory)" in APP


@NODE
def test_the_secrets_page_says_a_protection_it_could_not_read(tmp_path):
    """Secrets: a vault status that could not be read hid the primary-password part (set one, unlock) as if an older
    host had none."""
    out = driver(tmp_path, {"GET /api/hosts/ct1/secrets": [{"name": "TOKEN"}], "GET /api/hosts/ct1/vault": seq(GONE, {"backend": "file", "protected": True, "unlocked": False})}, r"""
  vm.runInContext('state.page = "secrets"; show = (page) => { globalThis.__shown = (globalThis.__shown || 0) + 1; pages.secrets(__main); };', context);
  await vm.runInContext("pages.secrets(__main)", context); await settle();
  result.page = texts(main);
  result.buttons = buttons(main);
""", "secrets-unread")
    assert "The protection of the secrets on ct1 could not be read" in out["page"] and "Try again" in out["buttons"], out


@NODE
def test_the_package_guard_says_registries_it_could_not_read(tmp_path):
    out = driver(tmp_path, {"GET /api/hosts/ct1/packages": {"status": {}}, "GET /api/hosts/ct1/defaults": GONE}, r"""
  vm.runInContext('state.page = "packages";', context);
  await vm.runInContext("pages.packages(__main)", context); await settle();
  result.page = texts(main);
  result.buttons = buttons(main);
""", "packages-unread")
    assert "The registries of your own on ct1 could not be read" in out["page"] and "Try again" in out["buttons"], out


@NODE
def test_a_list_of_hosts_that_could_not_be_read_keeps_the_chosen_host(tmp_path):
    """render(): /api/hosts failed -> "this machine" only, and the chosen host was given up for it (stored)."""
    out = driver(tmp_path, {"GET /api/hosts": {"__status": 500, "__code": "hosts-unreadable", "__params": {"error": "broken"}, "__error": "hosts.json broken"},
                            "GET /api/approvals": {"questions": []}}, r"""
  const stored = []; vm.runInContext('localStorage.setItem = (k, v) => { globalThis.__stored = [k, v]; };', context);
  await vm.runInContext("render()", context); await settle();
  result.host = vm.runInContext("state.host", context);
  result.options = byIdAll("header-host");
  result.toasts = toasts();
  result.stored = context.__stored || null;
""".replace("byIdAll(\"header-host\")", "body.all().find(n => n.id === 'header-host').children.map(o => o.value !== undefined ? o.value : o.getAttribute('value'))"), "hosts-unread")
    assert out["host"] == "ct1" and "ct1" in out["options"] and out["stored"] is None, out
    assert any("The list of hosts could not be read" in t and "Try again" in t for t in out["toasts"]), out


@NODE
def test_a_stop_whose_keep_list_could_not_be_read_says_so(tmp_path):
    out = driver(tmp_path, {"GET /api/hosts/ct1/starts/web/keep": seq(GONE, {"setting": "off"})}, r"""
  const holder = document.createElement("div"); body.append(holder); context.__holder = holder;
  await vm.runInContext('confirmStop(__holder, "web", "ct1", "Stop web?", () => {})', context); await settle();
  result.text = texts(holder);
  await click(holder, "Try again");
  result.after = texts(holder);
  result.buttons = buttons(holder);
""", "stop-keep-unread")
    assert "What it could keep could not be read" in out["text"], out
    assert "could not be read" not in out["after"] and "Yes, stop it" in out["buttons"], out


@NODE
def test_a_resume_whose_released_list_could_not_be_read_asks_before_it_goes_on(tmp_path):
    """resume: GET .../again failed -> the resume went on as if its last run had released nothing."""
    out = driver(tmp_path, {"GET /api/hosts/ct1/starts/web/again": seq(GONE, {"setting": "ask", "items": []})}, r"""
  vm.runInContext('globalThis.__answer = "pending"; askAgain(__main, { name: "web", host: "ct1" }).then(a => { globalThis.__answer = a === undefined ? "undefined" : a; });', context);
  await settle();
  result.card = texts(main);
  result.pending = context.__answer;
  await click(main, "Try again");
  result.answer = context.__answer;
""", "resume-again-unread")
    assert "what its last run released for the run could not be read" in out["card"] and out["pending"] == "pending", out
    assert out["answer"] == "undefined", out


# The SCAN (B21): a read of the service or a host whose failure is turned into a default - nothing, null, [], {}, a
# bare return or continue, a comment - is said instead (errorNotice/olderFailed/failed, with its fix or Try again).
# HELD: the ones where the default is right, each with why. A new site fails here; a held one that is gone too.
SWALLOW = re.compile(r"""\.catch\(\(?\w*\)?\s*=>\s*\{\s*(/\*.*?\*/)?\s*\}\)|catch\s*\((\w+)\)\s*\{\s*(?:(?:[\w.\[\]]+\s*=\s*"""
                     r"""(?:null|\[\]|\{\}|false|true|""|new Set\(\)|\[\{[^}]*\}\]);\s*)+|return(?:\s+(?:null|undefined|\[\]|"""
                     r"""\{\}|false|true|\{[^}]*\}))?;\s*|continue;\s*|/\*.*?\*/\s*)\}""")
READ = re.compile(r"\bapi\(|\bfetch\(")
HELD = {
    "list.reading = null": "offerNames: a datalist's suggestions while typing; the field takes any name",
    'hostPath("/safeguards")); } catch (e) { return; }': "the background poll's toasts; the Safeguards page says its own failure",
    "state.safeguardMuted[host] = new Set()": "nothing muted: more toasts, never fewer (fails loud)",
    "state.themes = {}": "the page's own default theme (a static file of this service)",
    'api("GET", "/api/me"); } catch (e) { state.me = null; }': "no login read: the login page is shown",
    "state.policy = null": "no policy read: every question is asked (fails safe)",
    'api("POST", "/api/logout")': "the session is gone either way",
    "function dropUpload(id)": "a clean-up: the service drops an upload kept too long by itself",
    "} catch (e) { return true; }": "restartTakes: not known which answers a host takes - they are asked (fails safe)",
    ".catch(() => {}),": "preset categories: an older or unread host's are the page's own list (only a grouping)",
    "an older service: nothing to say": "the last install's result of this service, shown only when there is one",
    "/install`, undefined, { background: true }); } catch (e) { continue; }": "waitForInstall: asked again every 10 s until its end",
    'api("GET", "/api/me", undefined, { background: true }).catch(() => {})': "a keep-alive of the session; its end is said by the next answer",
}


def swallowed_reads():
    lines = APP.splitlines()
    found = []
    for number, line in enumerate(lines, 1):
        for match in SWALLOW.finditer(line):
            follows = line.lstrip().startswith(("}).catch", ".catch", "})", "catch", "} catch"))
            if READ.search(line[:match.start()]) or (follows and any(READ.search(x) for x in lines[max(0, number - 16):number - 1])):
                found.append((number, line.strip()))
    return found


def test_no_page_turns_a_failed_read_into_a_default_unsaid():
    found = swallowed_reads()
    unheld = [f"app.js:{n}: {line[:160]}" for n, line in found if not any(key in line for key in HELD)]
    assert not unheld, "a failed read turned into nothing - say it with errorNotice/olderFailed (its fix, Try again):\n" + "\n".join(unheld)
    stale = [key for key in HELD if not any(key in line for _, line in found)]
    assert not stale, f"held sites that are gone: {stale}"


def test_the_scan_finds_the_pattern():
    """The scan itself: the forms fixed here are found (in a copy of the old lines)."""
    for old in ('api("GET", hostPath("/mcp", host)).then((list) => { mcpNames.add(x.name); }).catch(() => {}),',
                'try { s = await api("GET", path); } catch (e) { s = null; }',
                'try { found = await api("GET", "/api/hosts-activity"); } catch (e) { found = {}; }'):
        assert any(READ.search(old[:m.start()]) for m in SWALLOW.finditer(old)), old


# --- B3: codes that were words only (r5 U6) get the one action that follows ------------------------------------------

@NODE
@pytest.mark.parametrize("code", ["answer-unreadable", "nothing-checked", "no-space", "no-console", "console-failed",
                                  "hosts-unreadable", None])
def test_a_refusal_that_one_more_try_can_answer_has_try_again(tmp_path, code):
    refusal = {"__status": 502 if code else 500, "__error": "it went wrong", **({"__code": code, "__params": {"host": "ct1", "command": "sandbox-ai x"}} if code else {})}
    out = driver(tmp_path, {"POST /api/hosts/ct1/thing": seq(refusal, {"output": "done"})}, r"""
  const holder = document.createElement("div"); body.append(holder); context.__holder = holder;
  vm.runInContext(`(async () => { const go = async () => { try { await api("POST", hostPath("/thing", "ct1"), {}); __holder.append(notice("The thing is done", "ok")); }
    catch (e) { __holder.append(errorNotice(e, "Could not do the thing", go)); } }; await go(); })()`, context);
  await settle();
  result.buttons = buttons(holder);
  await click(holder, "Try again");
  result.after = texts(holder);
""", f"retry-{code}")
    assert "Try again" in out["buttons"], out
    assert "The thing is done" in out["after"], out  # (Try again keeps the refusal's words: test_web_live_r7)


@NODE
def test_no_answer_at_all_has_try_again(tmp_path):
    """The service or the network down (fetch itself failed: a TypeError) - its words only."""
    out = driver(tmp_path, {}, r"""
  let down = true;
  const real = answer;
  answer = (method, path, b) => { if (down && path === "/api/hosts/ct1/thing") throw new TypeError("Failed to fetch"); return real(method, path, b); };
  const holder = document.createElement("div"); body.append(holder); context.__holder = holder;
  vm.runInContext(`(async () => { const go = async () => { try { await api("POST", hostPath("/thing", "ct1"), {}); __holder.append(notice("The thing is done", "ok")); }
    catch (e) { __holder.append(errorNotice(e, "Could not do the thing", go)); } }; await go(); })()`, context);
  await settle();
  result.buttons = buttons(holder);
  down = false;
  await click(holder, "Try again");
  result.after = texts(holder);
""", "retry-network")
    assert "Try again" in out["buttons"] and "The thing is done" in out["after"], out


@NODE
@pytest.mark.parametrize("code,label", [("no-server", "Read the list again"), ("doctor-again", "Check again")])
def test_a_refusal_about_what_the_page_showed_reads_it_again(tmp_path, code, label):
    out = driver(tmp_path, {"POST /api/hosts/ct1/thing": {"__status": 400 if code == "no-server" else 409, "__code": code, "__error": "gone"}}, r"""
  vm.runInContext('state.page = "llm"; show = (page) => { globalThis.__shown = page; };', context);
  const holder = document.createElement("div"); body.append(holder); context.__holder = holder;
  vm.runInContext(`(async () => { try { await api("POST", hostPath("/thing", "ct1"), {}); } catch (e) { __holder.append(errorNotice(e)); } })()`, context);
  await settle();
  await click(holder, "%s");
  result.shown = context.__shown || null;
""" % label, f"read-again-{code}")
    assert out["shown"] == "llm", out


@NODE
def test_a_bundle_too_large_for_a_request_is_uploaded_and_imported(tmp_path):
    """bundle-too-large: "give its path on that host instead" - the page sends it as an upload first and the import
    takes it from there."""
    out = driver(tmp_path, {"GET /api/uploads": {"limit": 1 << 34, "free": 1 << 34, "kept_seconds": 900},
                            "PUT /api/uploads": {"upload": "u" * 24, "bytes": 2000000},
                            "POST /api/hosts/ct1/board-import": {"problems": [], "folders": [], "values": []}}, r"""
  vm.runInContext('importCard(__main, "ct1")', context); await settle();
  const file = body.all().find(n => n.id === "import-file");
  body.all().find(n => n.id === "import-as").value = "";  // (a browser's empty field)
  file.files = [{ size: 2000000, name: "big.json", text: async () => { throw new Error("read whole"); } }];
  await click(main, "Check");
  await settle();
  result.posts = calls.filter(c => c.method === "POST").map(c => JSON.parse(c.body));
  result.puts = calls.filter(c => c.method === "PUT").length;
  result.text = texts(main); result.toasts = toasts();
""", "bundle-upload")
    assert out["puts"] == 1 and out["posts"] and out["posts"][0].get("upload") == "u" * 24 and "bundle" not in out["posts"][0], out


def test_the_service_imports_a_bundle_from_an_upload(tmp_path, logged_in):
    import time
    call = logged_in
    bundle = {"schema": "sandbox-ai-bundle", "board": {"name": "b"}, "pad": "x" * (2 << 20)}
    path = tmp_path / "upload.json"
    path.write_text(json.dumps(bundle))
    ident = "b" * 24
    w.UPLOADS[ident] = {"path": str(path), "when": time.monotonic(), "user": "admin", "bytes": path.stat().st_size}
    call.runner.answers[("board", "import")] = (0, json.dumps({"problems": [], "folders": []}), "")
    status, out = call("POST", "/api/hosts/local/board-import", {"upload": ident, "check": True})
    assert status == 200, out
    assert call.runner.calls[-1][1][:3] == ["board", "import", "-"] and json.loads(call.runner.inputs[-1]) == bundle
    path.write_text("not json")
    status, out = call("POST", "/api/hosts/local/board-import", {"upload": ident, "check": True})
    assert status == 400 and "no bundle" in out["error"], out
