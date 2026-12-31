"""The web interface's dead ends of the 0.2.90 gate, round R09: the Images page showed "No images yet: build one
below." where its host has no Podman (the refusal with its fix was dropped), the network card of a run said "on that
host: sandbox-ai net revoke" and did not list the TLS settings given during the run (no way to take them back), the
web service's own logins could be managed only with `sandbox-ai web user` on the server (the desktop app has them on
its Hosts page), a change for a start that is not there any more offered "Try again" with "see sandbox-ai list",
Give to a running sandbox offered only running ones (a stopped one: nothing but "Choose a sandbox that runs first."),
the DNS blocklist catalog's note named `sandbox-ai dns-lists allow NAME` beside the page's own Exceptions card, and the
System monitor said "an older sandbox-ai there" on this machine. Through the service's real routes and the page's JS."""
import json
from pathlib import Path
import re
import shutil

import pytest

from test_web import FAKE_DOM, FakeRunner, logged_in, run_driver, w  # noqa: F401

ROOT = Path(__file__).resolve().parents[1]
NODE = pytest.mark.skipif(not shutil.which("node"), reason="needs node")
APP = (ROOT / "sandbox" / "web" / "app.js").read_text()

PODMAN_REFUSAL = {"ok": False, "error": "sandbox-ai images: podman is not installed here",
                  "refused": "sandbox-ai images: podman is not installed here", "code": "fixes", "restart": None,
                  "resume": None, "fixes": [{"id": "tool:podman", "kind": "tool", "name": "podman",
                                             "missing": "podman is not installed on this host", "title": "install it",
                                             "commands": [["sudo", "apt", "install", "-y", "podman"]],
                                             "needed": True, "verdict": "manual"}]}


def page(tmp_path, answers, setup, steps, name):
    """The page with the service's ANSWERS ({"METHOD path": answer, or a list of them in turn}); SETUP (JS) draws
    what is tested into __main, STEPS act on it. {"posts", "text", "buttons", "opened"}."""
    return run_driver(tmp_path, FAKE_DOM + r"""
const ANSWERS = %s;
(async () => {
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "ct1"; state.page = "hosts"; state.hosts = [{ name: "local", kind: "local" }, { name: "ct1", kind: "ssh", ssh: "root@ct1", port: 22 }];', context);
  vm.runInContext('openTerminal = (params, title, done) => { globalThis.__opened = params; if (done) done(); }', context);
  answer = (method, path) => {
    const key = `${method} ${path}`;
    if (Object.prototype.hasOwnProperty.call(ANSWERS, key)) { const a = ANSWERS[key]; return Array.isArray(a) && a.length && a[0] && a[0].__seq ? (a.length > 2 ? a.splice(1, 1)[0] : a[1]) : a; }
    if (method === "GET") return [];
    return { output: "done" };
  };
  %s
  await settle();
  const click = async (text) => { const b = body.all().find(n => n.tagName === "button" && n.textContent === text && !n.hidden); if (!b) throw new Error(`no button ${text}: ` + body.all().filter(n => n.tagName === "button").map(n => n.textContent).join(" | ")); b.fire("click"); await settle(); };
  %s
  console.log(JSON.stringify({ opened: context.__opened || null, posts: calls.filter(c => c.method !== "GET").map(c => [c.method, c.path, c.body ? JSON.parse(c.body) : null]), gets: calls.filter(c => c.method === "GET").map(c => c.path), text: body.textContent, buttons: body.all().filter(n => n.tagName === "button" && !n.hidden).map(n => n.textContent) }));
})().catch(e => { console.error(e.stack); process.exit(1); });
""" % (json.dumps(answers), setup, steps), name)


def seq(*answers):
    """Answers given in turn (the last one again and again)."""
    return [{"__seq": True}, *answers]


# --- the Images page of a host without Podman ------------------------------------------------------------------------

def test_the_image_list_of_a_host_without_podman_is_refused_with_its_fix(logged_in):
    """images --json answered its refusal ({"ok": false, "code": "fixes"}) and the page drew "No images yet"."""
    logged_in.runner.answers[("images", "--json")] = (1, json.dumps(PODMAN_REFUSAL) + "\n", "podman is not installed")
    status, out = logged_in("GET", "/api/hosts/ct1/images")
    assert status == 409 and out["code"] == "fix-there", out
    assert out["params"]["host"] == "ct1" and str(out["params"]["steps"]) == "0", out
    assert w.seen_fix("ct1", out["params"]["fix"]) == [["sudo", "apt", "install", "-y", "podman"]]
    assert "podman is not installed" in out["error"]


def test_the_image_list_as_it_was_stays(logged_in):
    images = [{"target": "claude", "status": "current"}]
    logged_in.runner.answers[("images", "--json")] = (0, json.dumps(images), "")
    assert logged_in("GET", "/api/hosts/ct1/images") == (200, images)


@NODE
def test_the_images_page_offers_the_podman_fix_and_reads_the_list_again(tmp_path):
    refused = {"__status": 409, "__error": "sandbox-ai images: podman is not installed here", "__code": "fix-there",
               "__params": {"host": "ct1", "fix": "said:0123456789abcdef", "steps": 0,
                            "commands": "sudo apt install -y podman"}}
    result = page(tmp_path, {"GET /api/hosts/ct1/images": seq(refused, [{"target": "claude", "status": "current"}])},
                  "vm.runInContext('pages.images(__main)', context);", "await click(\"Fix it\");", "images-fix")
    assert result["opened"] == {"host": "ct1", "kind": "fix-root", "id": "said:0123456789abcdef"}, result
    assert result["gets"].count("/api/hosts/ct1/images") >= 2, result["gets"]
    assert "No images yet" not in result["text"].split("Fix it")[0], result["text"][:400]


# --- the network card: the TLS settings of the run, each with Revoke; no command to copy -----------------------------

def test_a_ca_of_yours_is_taken_back_through_the_service(logged_in):
    status, out = logged_in("POST", "/api/hosts/ct1/net/web", {"op": "revoke", "upstream_ca": ["git.example.org"]})
    assert status == 200, out
    assert logged_in.runner.calls[-1] == ("ct1", ["net", "revoke", "web", "--upstream-ca=git.example.org", "--json"])
    status, out = logged_in("POST", "/api/hosts/ct1/net/web", {"op": "revoke", "upstream_ca": ["not a host!"]})
    assert status == 400, out
    status, out = logged_in("POST", "/api/hosts/ct1/net/web", {"op": "allow", "upstream_ca": ["git.example.org"],
                                                                "confirm": True})
    assert status == 400 and "revoke" in out["error"], out


@NODE
def test_the_network_card_lists_the_tls_settings_with_revoke(tmp_path):
    shown = {"run": "web", "host_wildcards": [], "https": [], "tcp": [], "host_ports": [], "dns": [], "git": [],
             "api_keys": [], "all_ports": [], "tls": {"no_inspect": ["registry.npmjs.org"],
                                                      "upstream_ca": ["git.example.org"]}}
    result = page(tmp_path, {"GET /api/hosts/ct1/net/web": shown, "GET /api/hosts/ct1/blocked/web": []},
                  "vm.runInContext('networkCard(__main, { name: \"web\", id: \"web-1\", host: \"ct1\", state: \"running\" })', context);",
                  "const rev = body.all().filter(n => n.tagName === 'button' && n.textContent === 'Revoke'); for (const b of rev) { b.fire('click'); await settle(); }",
                  "net-tls")
    posts = [p[2] for p in result["posts"] if p[1] == "/api/hosts/ct1/net/web"]
    assert {"op": "revoke", "no_inspect": ["registry.npmjs.org"]} in posts, result["posts"]
    assert {"op": "revoke", "upstream_ca": ["git.example.org"]} in posts, result["posts"]
    assert "sandbox-ai net revoke" not in result["text"]


def test_the_network_card_names_no_command_to_copy():
    card = APP[APP.index("function networkCard("):APP.index("function networkCard(") + 20000]
    assert "on that host: {command}" not in card and 'command: "sandbox-ai net revoke"' not in card


# --- the logins of the web service, on the Hosts page ----------------------------------------------------------------

def test_the_web_logins_of_a_host_are_listed_and_removed(logged_in):
    logged_in.runner.answers[("web", "user", "list")] = (
        0, "alice  since 2026-12-01T10:00:00Z\nbob  since 2026-12-02T11:00:00Z  (no TOTP)\nnot a login line\n", "")
    status, out = logged_in("GET", "/api/hosts/ct1/web-users")
    assert status == 200 and out == [{"name": "alice", "since": "2026-12-01T10:00:00Z", "totp": True},
                                     {"name": "bob", "since": "2026-12-02T11:00:00Z", "totp": False}], out
    status, out = logged_in("POST", "/api/hosts/ct1/web-users/bob/remove", {})
    assert status == 400 and out.get("confirm") == "web-user-remove", out
    status, out = logged_in("POST", "/api/hosts/ct1/web-users/Not!/remove", {"confirm": True})
    assert status == 400, out
    status, out = logged_in("POST", "/api/hosts/ct1/web-users/bob/remove", {"confirm": True})
    assert status == 200, out
    assert logged_in.runner.calls[-1] == ("ct1", ["web", "user", "remove", "bob"])


def test_a_web_login_is_added_or_given_a_new_password_in_a_terminal_there():
    assert w.tool_command("web-user", {"action": "add", "name": "carol"}) == ["web", "user", "add", "carol"]
    assert w.tool_command("web-user", {"action": "reset", "name": "carol"}) == ["web", "user", "reset", "carol"]
    for bad in ({"action": "remove", "name": "carol"}, {"action": "add", "name": "-x"}, {"action": "add"}):
        with pytest.raises(w.Refused):
            w.tool_command("web-user", bad)


@NODE
def test_the_hosts_page_manages_the_web_logins(tmp_path):
    users = [{"name": "alice", "since": "2026-12-01T10:00:00Z", "totp": True}]
    result = page(tmp_path, {"GET /api/hosts/ct1/web-users": users},
                  "vm.runInContext('webLoginsCard(__main, \"ct1\")', context);",
                  'await click("Remove…"); await click("Yes, remove it");', "web-logins")
    posts = [p for p in result["posts"] if "/web-users/" in p[1]]
    assert posts == [["POST", "/api/hosts/ct1/web-users/alice/remove", {"confirm": True}]], result["posts"]
    assert "alice" in result["text"] and "New password…" in result["buttons"]


@NODE
def test_add_a_web_login_opens_its_terminal(tmp_path):
    result = page(tmp_path, {"GET /api/hosts/ct1/web-users": []},
                  "vm.runInContext('webLoginsCard(__main, \"ct1\")', context);",
                  'document.getElementById("web-user-name").value = "carol"; await click("Add a login…");', "web-add")
    assert result["opened"] == {"host": "ct1", "kind": "web-user", "action": "add", "name": "carol"}, result


def test_every_host_row_has_web_logins():
    hosts = APP[APP.index("const rows = state.hosts.map(h => {"):APP.index("const progress = el(\"progress\"")]
    assert "webLoginsCard(main, h.name)" in hosts


# --- a change for a start that is not there (any more) ---------------------------------------------------------------

def test_no_start_of_that_name_reads_the_list_again(logged_in):
    logged_in.runner.answers[("mode",)] = (1, "", "sandbox-ai mode: no start named gone; nothing runs (see sandbox-ai list)")
    status, out = logged_in("POST", "/api/hosts/ct1/mode/gone", {"mode": "low", "confirm": True})
    assert out["code"] == "no-start" and out["params"]["name"] == "gone", out
    assert "sandbox-ai list" not in out["error"], out


@NODE
def test_the_page_reads_the_list_again_for_a_start_not_there(tmp_path):
    result = run_driver(tmp_path, FAKE_DOM + r"""
(async () => {
  vm.runInContext('state.page = "starts"; show = (p) => { globalThis.__shown = p; };', context);
  const e = vm.runInContext('new ApiError(404, "no start named gone", null, "no-start", { name: "gone", host: "ct1" })', context);
  const offer = context.fixOffer(e, () => {});
  const words = context.errorText(e);
  offer.children[0].fire("click");
  console.log(JSON.stringify({ text: offer.textContent, words, shown: context.__shown || null }));
})().catch(e => { console.error(e.stack); process.exit(1); });
""", "no-start")
    assert result["text"] == "Read the list again" and result["shown"] == "starts", result
    assert "gone" in result["words"] and "sandbox-ai" not in result["words"], result


# --- Give to a running sandbox: a stopped one resumed first ----------------------------------------------------------

@NODE
def test_give_lists_the_stopped_sandboxes_after_the_running_ones(tmp_path):
    starts = [{"name": "zeta", "state": "running", "kind": "session"}, {"name": "alpha", "state": "stopped", "kind": "session", "keep": True},
              {"name": "Beta", "state": "paused", "kind": "session"}, {"name": "mcp1", "state": "running", "kind": "mcp"}]
    result = run_driver(tmp_path, FAKE_DOM + r"""
const STARTS = %s;
(async () => {
  answer = (method, path) => path === "/api/hosts/ct1/starts" ? STARTS : [];
  const card = vm.runInContext('giveCredentialsCard("ct1")', context);
  await settle();
  const select = card.box.all().find(n => n.id === "give-run");
  console.log(JSON.stringify(select.children.map(o => [o.attributes.value === undefined ? o.value : o.attributes.value, o.textContent, Boolean(o.disabled || "disabled" in o.attributes)])));
})().catch(e => { console.error(e.stack); process.exit(1); });
""" % json.dumps(starts), "give-stopped")
    values = [v for v, _, disabled in result if not disabled]
    assert values == ["Beta", "zeta", "alpha"], result


# --- the DNS blocklists: no command beside the page's own Exceptions card ---------------------------------------------

@NODE
def test_the_dns_list_notes_name_no_command(tmp_path):
    catalog = json.loads((ROOT / "sandbox" / "dns_lists.json").read_text())
    entry = next(e for e in catalog["lists"] if "dns-lists allow" in e.get("note", ""))
    result = run_driver(tmp_path, FAKE_DOM + r"""
const ENTRY = %s;
console.log(JSON.stringify([vm.runInContext('dnsText', context)(ENTRY, "note")]));
""" % json.dumps(entry), "dns-note")
    assert "sandbox-ai" not in result[0].replace("Shipped with sandbox-ai", ""), result
    assert "Your exceptions" in result[0], result


# --- the System monitor of this machine: never "an older sandbox-ai there" -------------------------------------------

@NODE
def test_the_monitor_says_no_samples_rather_than_older(tmp_path):
    result = run_driver(tmp_path, FAKE_DOM + r"""
const charts = vm.runInContext('monitorCharts', context)("local", [], [0, 100], "24 hours", true);
console.log(JSON.stringify(charts.map(c => c.textContent)));
""", "monitor-empty")
    assert not any("older sandbox-ai" in text for text in result), result


# --- the folder chooser of an older host: its update right there ------------------------------------------------------

@NODE
def test_the_folder_chooser_of_an_older_host_offers_its_update(tmp_path):
    listing = {"path": "/srv", "older": True, "entries": [{"name": "data", "kind": "dir"}]}
    result = page(tmp_path, {"POST /api/hosts/ct1/folder-browse": listing},
                  "vm.runInContext('__main.append(hostBrowser(\"ct1\", { mode: \"file\" }))', context);", "", "browse-older")
    assert "Update ct1 now" in result["buttons"], result["buttons"]


# --- the LLM page: a cloud provider an older host does not know - its update right there -------------------------------

@NODE
def test_a_provider_the_host_does_not_know_offers_its_update(tmp_path):
    provider = re.search(r'const LLM_PROVIDER_NAMES = \{\s*"?([a-z0-9-]+)"?:', APP)[1]
    result = page(tmp_path, {"GET /api/hosts/ct1/llm-providers": [], "GET /api/hosts/ct1/llm": []},
                  "vm.runInContext('pages.llm(__main)', context);",
                  'await settle(); body.all().filter(n => ["input", "textarea"].includes(n.tagName) && n.value === undefined).forEach(n => { n.value = ""; }); const sel = body.all().find(n => n.id === "llm-provider"); sel.value = %s; sel.fire("change"); await settle();' % json.dumps(provider),
                  "llm-provider-older")
    assert "does not know the provider" in result["text"], result["text"][-300:]
    assert "Update ct1 now" in result["buttons"], result["buttons"]


@NODE
def test_give_with_no_sandbox_at_all_offers_a_start(tmp_path):
    result = run_driver(tmp_path, FAKE_DOM + r"""
(async () => {
  answer = (method, path) => [];
  vm.runInContext('show = (p) => { globalThis.__shown = p; }; chooseHost = (h) => { globalThis.__host = h; };', context);
  const card = vm.runInContext('giveCredentialsCard("ct1")', context);
  __main.append(card.box);
  await settle();
  card.box.all().find(n => n.id === "give-run").value = "";
  card.box.all().find(n => n.tagName === "button" && n.textContent === "Give…").fire("click"); await settle();
  const start = card.box.all().find(n => n.tagName === "button" && n.textContent === "Start one…");
  if (start) start.fire("click");
  console.log(JSON.stringify({ start: Boolean(start), shown: context.__shown || null, host: context.__host || null }));
})().catch(e => { console.error(e.stack); process.exit(1); });
""".replace("__main.append", "context.__main.append"), "give-none")
    assert result == {"start": True, "shown": "starts", "host": "ct1"}, result
