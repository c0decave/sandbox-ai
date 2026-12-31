"""Split out of test_web.py: test_web_round4."""
import importlib.util  # noqa: F401
import json  # noqa: F401
import pytest  # noqa: F401
import re  # noqa: F401
import shutil  # noqa: F401
import time  # noqa: F401
from test_web import (  # noqa: F401
    FAKE_DOM, FakeRunner, HEADERS, ROOT, WEB, add_user, cookie_of, home, logged_in, login, run_driver, w,
)


# --- round 4: error codes, teams, images, the privacy check's answer, a bound install, a kept allow ---------------

def test_the_common_refusals_say_their_code_for_the_pages_own_words(logged_in, monkeypatch):
    """{"error", "code", "params"}: the page shows its own (German) text for a known code with the English message
    below it. A refusal naming a code the page cannot know is a bug, never a pass."""
    hosts = w.module("hosts")
    hosts.save({"ct1": hosts.check("ct1", {"ssh": "root@192.0.2.10"})})
    status, out = logged_in("GET", "/api/hosts/Bad;id/starts")
    assert status == 400 and out["code"] == "no-host" and out["params"] == {"host": "Bad;id"}
    status, out = logged_in("DELETE", "/api/hosts/ct9", {"confirm": True})
    assert status == 404 and out["code"] == "no-host" and out["params"] == {"host": "ct9"}
    status, out = logged_in("POST", "/api/hosts/ct1/starts/web/stop", {})
    assert status == 400 and out["code"] == "confirm-needed" and out["confirm"] == "start-stop"
    assert out["params"] == {"action": "start-stop", "detail": ""}
    status, out = logged_in("POST", "/api/hosts/ct1/workspaces/web", {"path": "relative", "read_only": True})
    assert status == 400 and out["code"] == "bad-path" and out["params"] == {"what": "path"}
    status, out = logged_in("POST", "/api/hosts/ct1/starts/-x/pause", {})
    assert status == 400 and out["code"] == "bad-name"
    status, out = logged_in("POST", "/api/hosts/ct1/presets/tor/check", {"values": {"Bad key": "x"}})
    assert status == 400 and out["code"] == "unknown-preset-value"
    assert out["params"] == {"preset": "tor", "value": "Bad key"}
    status, out = logged_in("GET", "/api/hosts/ct1/presets/-x")
    assert status == 400 and out["code"] == "no-preset"
    logged_in.runner.answers[("doctor",)] = (255, "", "ssh: connect to host 192.0.2.10 port 22: No route to host")
    status, out = logged_in("GET", "/api/hosts/ct1/doctor")
    assert status == 502 and out["code"] == "host-unreachable" and out["params"]["host"] == "ct1"
    logged_in.runner.answers[("logs",)] = (3, "", "no logs here")
    status, out = logged_in("POST", "/api/hosts/ct1/logs", {"directory": "/srv/logs"})
    assert status == 502 and out["code"] == "command-failed"
    assert out["params"] == {"host": "ct1", "command": "sandbox-ai logs", "status": "3"}
    assert "no logs here" in out["error"]
    logged_in.runner.answers[("vpn", "check")] = (124, "", "")
    status, out = logged_in("POST", "/api/hosts/ct1/vpn/home/check", {})
    assert status == 502 and out["code"] == "timeout"
    svc = logged_in.svc
    status, _, body = svc.handle("GET", "/api/hosts/ct1/starts", HEADERS, b"", "192.0.2.1")
    assert status == 401 and json.loads(body)["code"] == "login-needed"
    with pytest.raises(KeyError):
        w.Refused(400, "x", code="no-such-code")
    script = (WEB / "app.js").read_text()
    table = script.split("const ERROR_TEXTS = {", 1)[1].split("\n};", 1)[0]
    assert set(re.findall(r'^  "([a-z-]+)":', table, re.M)) == set(w.ERROR_CODES), "the page knows every code"


def test_an_allow_kept_for_later_starts_is_also_asked_as_keeping(logged_in, monkeypatch):
    """net allow --keep widens the run now (net-allow) and writes the project's file for every later start
    (net-keep): both are checked."""
    asked, real = [], w.confirmed
    monkeypatch.setattr(w, "confirmed", lambda body, action, detail=None: (asked.append(action),
                                                                          real(body, action, detail)))
    status, out = logged_in("POST", "/api/hosts/ct1/net/web", {"op": "allow", "dns": True, "keep": True,
                                                               "confirm": True})
    assert status == 200 and asked == ["net-allow", "net-keep"]
    assert logged_in.runner.calls[-1] == ("ct1", ["net", "allow", "web", "--dns", "--keep", "--json"])
    asked.clear()
    status, out = logged_in("POST", "/api/hosts/ct1/net/web", {"op": "allow", "dns": True, "confirm": True})
    assert status == 200 and asked == ["net-allow"]
    routes = {pattern: actions for _, pattern, _, actions in w.Api(FakeRunner()).routes}
    assert routes[r"/api/hosts/(?P<host>[^/]+)/net/(?P<name>[^/]+)"] == ("net-allow", "net-keep", "shared-wildcard")


def test_teams_are_listed_shown_posted_to_stopped_and_deleted(logged_in):
    """team list has no --json: its lines are read; a task goes after "--" (never an option); a team's name as
    team.py takes it; stop and delete are confirmed (CONFIRM_CASES)."""
    logged_in.runner.answers[("team", "list")] = (0, "review               claude, codex            /srv/project\n"
                                                     "trio                 opencode, claude, codex  /home/u/my src\n"
                                                     "bad                  (damaged)                remove it with: "
                                                     "sandbox-ai team delete bad --yes\n"
                                                     "garbage\n", "")
    status, out = logged_in("GET", "/api/hosts/ct1/teams")
    # Review 6 W-F1: a team whose record is damaged is listed too, so that it can be deleted
    assert status == 200 and out == [{"name": "review", "members": ["claude", "codex"], "workspace": "/srv/project"},
                                     {"name": "trio", "members": ["opencode", "claude", "codex"],
                                      "workspace": "/home/u/my src"},
                                     {"name": "bad", "members": [], "workspace": "", "damaged": True}]
    status, out = logged_in("DELETE", "/api/hosts/ct1/teams/bad", {"confirm": True})
    assert status == 200 and logged_in.runner.calls[-1] == ("ct1", ["team", "delete", "bad", "--yes"])
    status, out = logged_in("GET", "/api/hosts/ct1/teams/review")
    assert status == 200 and logged_in.runner.calls[-1] == ("ct1", ["team", "show", "review", "--json"])
    status, out = logged_in("POST", "/api/hosts/ct1/teams/review/post", {"agent": "codex",
                                                                         "task": "--help me\n  please"})
    assert status == 200 and logged_in.runner.calls[-1] == ("ct1", ["team", "post", "--", "review", "codex",
                                                                    "--help me\n  please"])
    for path, body in (("/api/hosts/ct1/teams/Review/post", {"agent": "codex", "task": "x"}),
                       ("/api/hosts/ct1/teams/-x/post", {"agent": "codex", "task": "x"}),
                       ("/api/hosts/ct1/teams/review/post", {"agent": "bash", "task": "x"}),
                       ("/api/hosts/ct1/teams/review/post", {"agent": "codex", "task": "  "}),
                       ("/api/hosts/ct1/teams/review/post", {"agent": "codex", "task": "a\x1b[2Jb"})):
        calls = len(logged_in.runner.calls)
        status, out = logged_in("POST", path, body)
        assert status == 400 and len(logged_in.runner.calls) == calls, (path, body)
    logged_in.runner.answers[("team", "show")] = (1, "", "sandbox-ai team: no team nope")
    status, out = logged_in("GET", "/api/hosts/ct1/teams/nope")
    assert status == 502 and "no team nope" in out["error"]


def test_an_images_extension_is_changed_checked_and_removed_as_the_command_takes_it(logged_in):
    """images extend: each package as --add-KIND=PKG, a host file as --add-file=SRC:TARGET[:MODE] (asked first:
    image-file), a fragment on standard input (--fragment=-); images check answers with its findings even when they
    are errors (exit status 1); remove keeps the image when asked."""
    status, out = logged_in("POST", "/api/hosts/ct1/images/data/extend", {
        "add_apt": ["ffmpeg", "jq=1.7"], "remove_pip": ["ruff"], "add_npm": ["@scope/tool@1.2"],
        "fragment": "RUN echo hi\n", "remove_files": ["/usr/local/bin/old"]})
    assert status == 200, out
    assert logged_in.runner.calls[-1] == ("ct1", ["images", "extend", "data", "--add-apt=ffmpeg", "--add-apt=jq=1.7",
                                                  "--add-npm=@scope/tool@1.2", "--remove-pip=ruff",
                                                  "--remove-file=/usr/local/bin/old", "--fragment=-", "--json"])
    inputs = []
    logged_in.svc.api.runner = lambda host, args, timeout=120, input=None: (inputs.append(input), (0, "{}", ""))[1]
    logged_in("POST", "/api/hosts/ct1/images/data/extend", {"fragment": "RUN echo hi\n"})
    logged_in("POST", "/api/hosts/ct1/images/data/check", {"fragment": "FROM x\n"})
    assert inputs == ["RUN echo hi\n", "FROM x\n"], "a fragment only ever on standard input"
    logged_in.svc.api.runner = logged_in.runner
    findings = {"findings": [{"severity": "error", "message": "FROM"}], "containerfile": "FROM x"}
    logged_in.runner.answers[("images", "check")] = (1, json.dumps(findings), "")
    status, out = logged_in("POST", "/api/hosts/ct1/images/data/check", {})
    assert status == 200 and out["findings"][0]["message"] == "FROM", "errors found are its answer"
    logged_in.runner.answers[("images", "extend")] = (1, "", "sandbox-ai images: error: line 1: FROM is not allowed")
    status, out = logged_in("POST", "/api/hosts/ct1/images/data/extend", {"add_apt": ["jq"]})
    assert status == 502 and "FROM is not allowed" in out["error"], "a refused change is no answer"
    for body in ({"add_apt": ["--privileged"]}, {"add_apt": ["a b"]},
                 {"add_files": [{"source": "rel", "target": "/t"}]},
                 {"add_files": [{"source": "/a:b", "target": "/t"}], "confirm": True},
                 {"add_files": [{"source": "/a", "target": "/t", "mode": "4755"}], "confirm": True},
                 {"add_files": [{"source": "/a/../etc/shadow", "target": "/t"}], "confirm": True},
                 {"fragment": "x", "clear_fragment": True}, {}, {"fragment": "x" * (65 << 10)}):
        calls = len(logged_in.runner.calls)
        status, out = logged_in("POST", "/api/hosts/ct1/images/data/extend", body)
        assert status == 400 and len(logged_in.runner.calls) == calls, body
    for path in ("/api/hosts/ct1/images/--all/extend", "/api/hosts/ct1/images/Data/remove"):
        assert logged_in("POST", path, {"add_apt": ["jq"], "confirm": True})[0] == 400
    assert logged_in("POST", "/api/hosts/ct1/images-new", {"name": "codex", "from": "codex"})[0] == 400
    assert logged_in("POST", "/api/hosts/ct1/images-recipe", {"recipe": "evil", "from": "codex"})[0] == 400
    status, out = logged_in("POST", "/api/hosts/ct1/images/data/remove", {"keep_image": True, "confirm": True})
    assert status == 200 and logged_in.runner.calls[-1] == ("ct1", ["images", "remove", "data", "--keep-image"])


def test_the_privacy_check_is_an_all_clear_only_for_what_it_checked(logged_in):
    """privacy-check --json names each repository, checked or refused ("checked": false, why in "refused"; exit
    status 2): passed on as it is; a list that names none, or a failure, is never an empty all-clear."""
    path = "/api/hosts/ct1/privacy-check"
    refused = [{"repository": "/r", "checked": False, "refused": "no rules", "findings": []}]
    logged_in.runner.answers[("privacy-check",)] = (2, json.dumps(refused),
                                                    "sandbox-ai privacy-check: REFUSED: no rules")
    assert logged_in("POST", path, {"paths": ["/r"]}) == (200, refused)
    logged_in.runner.answers[("privacy-check",)] = (2, "[]", "sandbox-ai privacy-check: REFUSED: no rules")
    status, out = logged_in("POST", path, {"paths": ["/r"]})
    assert status == 502 and out["code"] == "nothing-checked" and "REFUSED" in out["error"]
    logged_in.runner.answers[("privacy-check",)] = (0, "[]", "")
    assert logged_in("POST", path, {"paths": ["/r"]})[1]["code"] == "nothing-checked"
    logged_in.runner.answers[("privacy-check",)] = (3, json.dumps(refused), "Traceback ...")
    assert logged_in("POST", path, {"paths": ["/r"]})[1]["code"] == "command-failed"
    # an older sandbox-ai: exit status 2 with the checked ones only: none of them is an all-clear
    logged_in.runner.answers[("privacy-check",)] = (2, json.dumps([{"repository": "/a", "scanned": 3, "findings": []}]),
                                                    "sandbox-ai privacy-check: REFUSED: /b: no rules")
    status, out = logged_in("POST", path, {"paths": ["/a", "/b"]})
    assert status == 200 and out[0]["checked"] is False and "REFUSED" in out[0]["refused"]
    found = [{"repository": "/a", "checked": True, "refused": None, "scanned": 3,
              "findings": [{"path": "k", "id": "key", "severity": "block", "reason": "a key"}]}]
    logged_in.runner.answers[("privacy-check",)] = (1, json.dumps(found), "")
    assert logged_in("POST", path, {"paths": ["/a"]}) == (200, found)


def test_a_host_install_goes_where_the_question_said_and_one_at_a_time(home):
    """The confirmation names the SSH target with its port; "expected" binds it: a host whose entry changed since
    (another page, the command line) is not installed (409). The terminal install waits for the route's."""
    hosts = w.module("hosts")
    hosts.save({"ct1": hosts.check("ct1", {"ssh": "admin@192.0.2.10", "port": 2222})})
    runner = FakeRunner({("hosts", "install"): (0, json.dumps({"name": "ct1", "after": "0.1.80"}), "")})
    api = w.Api(runner)
    with pytest.raises(w.Refused) as refused:
        api.dispatch("POST", "/api/hosts/ct1/install", {"mode": "user"})
    assert "ct1 (admin@192.0.2.10:2222): for the SSH user, without sudo" in str(refused.value)
    with pytest.raises(w.Refused) as refused:
        api.dispatch("POST", "/api/hosts/ct1/install", {"mode": "user", "confirm": True,
                                                        "expected": {"ssh": "admin@192.0.2.10", "port": 22}})
    assert refused.value.status == 409 and refused.value.code == "changed-meanwhile" and runner.calls == []
    with pytest.raises(w.Refused):
        api.dispatch("POST", "/api/hosts/ct1/install", {"mode": "user", "confirm": True, "expected": "admin@x"})
    assert api.dispatch("POST", "/api/hosts/ct1/install", {"mode": "user", "confirm": True, "expected": {
        "ssh": "admin@192.0.2.10", "port": 2222}})["after"] == "0.1.80"
    assert runner.calls == [("local", ["hosts", "install", "ct1", "--user", "--from-here", "--json"])]
    # the terminal where sudo asks: refused while the route's install runs there
    secret = add_user()
    svc = w.Service({"localhost:8443"}, api=api)
    _, headers, body = login(svc, secret)
    api.installing["ct1"] = time.monotonic() - 3
    query = "kind=install&host=ct1&mode=system&confirm=1&csrf=" + body["csrf"]
    with pytest.raises(w.Refused) as refused:
        svc.websocket("/api/terminal?" + query, {**HEADERS, "Cookie": cookie_of(headers)}, "192.0.2.1")
    assert refused.value.status == 409 and refused.value.code == "busy"
    del api.installing["ct1"]
    argv, _ = svc.websocket("/api/terminal?" + query, {**HEADERS, "Cookie": cookie_of(headers)}, "192.0.2.1")
    assert "install" in argv


def test_the_help_is_the_apps_exported_and_current():
    """sandbox/web/help.json is what scripts/export_web_help.py makes of the app's help_content.py now (its
    sections about sandbox-ai itself, both languages); every section a page's (?) names is in it; it is served."""
    spec_ = importlib.util.spec_from_file_location("export_web_help", ROOT / "scripts" / "export_web_help.py")
    script = importlib.util.module_from_spec(spec_)
    spec_.loader.exec_module(script)
    shipped = (WEB / "help.json").read_text(encoding="utf-8")
    assert shipped == script.text(), "help.json is out of date: run python3 scripts/export_web_help.py"
    sections = json.loads(shipped)["sections"]
    ids = {s["id"] for s in sections}
    assert {"sessions", "approvals", "presets", "teams", "llm", "vpn-tor", "hosts"} <= ids
    for s in sections:
        assert s["title"]["en"] and s["title"]["de"] and s["body"]["en"] and s["body"]["de"], s["id"]
        assert set(s["see"]) <= ids
    app = (WEB / "app.js").read_text()
    named = set(re.findall(r'"([a-z-]+)"', app.split("const HELP_FOR = {", 1)[1].split("\n};", 1)[0]))
    assert named and named <= ids, sorted(named - ids)
    assert w.STATIC_FILES["help.json"] == "application/json"


def test_the_demo_devices_port_is_its_default():
    spec_ = importlib.util.spec_from_file_location("demo_for_web", ROOT / "sandbox" / "demo_device.py")
    demo = importlib.util.module_from_spec(spec_)
    spec_.loader.exec_module(demo)
    app = (WEB / "app.js").read_text()
    assert f'id: "demo-port", type: "number", min: 1024, max: 65535, placeholder: "{demo.DEFAULT_PORT}"' in app
    assert "-mm sonnet" in app and "-m sonnet" not in app, "the model's flag is -mm (-m is --mount)"


ROUND4_DRIVER = FAKE_DOM + r"""
const buttonIn = (node, text) => node.all().find(n => n.tagName === "button" && n.textContent === text);
const byId = (id) => body.all().find(n => n.id === id);
const confirmText = (node) => { const c = node.all().find(n => n.className === "confirm"); return c ? c.textContent : null; };
const posts = () => calls.filter(c => c.method !== "GET").map(c => [c.method, c.path, JSON.parse(c.body)]);
const reset = () => { vm.runInContext("clear(__main); terminalsOpened.length = 0", context); calls.length = 0; };
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "ct1"; state.hosts = [{ name: "local", kind: "local" }, { name: "ct1", kind: "ssh", ssh: "root@ct1" }]; var terminalsOpened = []; openTerminal = (params, title) => { terminalsOpened.push(params); };', context);
  // 1. the start form: its host, presets by category for the agent, one field per value, checked before it starts
  let checkAnswer = { ok: false, output: "missing: tor: no VPN profile anon\nmissing: preset tor is for claude" };
  const presets = [{ id: "tor", title: "Everything through Tor", category: "privacy", agents: ["claude", "codex", "opencode"] },
    { id: "ollama", title: "Ollama", category: "llm", agents: ["claude", "codex", "opencode"] },
    { id: "sand-chess", title: "Sand chess", category: "fun", agents: ["claude", "opencode"] },
    { id: "software-analysis", title: "Software analysis", category: "analysis", agents: ["claude", "codex", "opencode"] }];
  answer = (method, path, sent) => {
    if (path.endsWith("/starts")) return [{ name: "web", agent: "claude", kind: "session", state: "running", keep: true, home: "kept", directory: "/d", attachable: true }];
    if (path.endsWith("/presets")) return presets;
    if (path.endsWith("/presets/tor")) return { id: "tor", description: "Every connection through Tor", values: { tor: { label: "Tor profile (sandbox-ai vpn list)", kind: "vpn" } }, notes: ["a note"] };
    if (path.endsWith("/presets/ollama")) return { id: "ollama", values: { llm: { label: "Ollama server", kind: "llm", default: "ollama" } } };
    if (path.endsWith("/presets/software-analysis")) return { id: "software-analysis", values: { samples: { label: "Folder with the samples", kind: "folder" } }, mcp: ["hub:capa", "hub:yara"] };
    if (path.endsWith("/check")) return checkAnswer;
    if (path.endsWith("/vpn")) return [{ profile: "anon", type: "tor" }, { profile: "home", type: "wireguard" }];
    if (path.endsWith("/mcp")) return [{ name: "capa" }];
    if (path.endsWith("/llm")) return [{ name: "ollama", kind: "ollama", agents: ["claude", "codex", "opencode"] }, { name: "gpu", kind: "vllm", agents: ["codex", "opencode"] }];
    if (path.includes("/models")) return [];
    return { output: "ok" };
  };
  vm.runInContext('state.page = "starts"; state.startsHost = "ct1";', context);
  await vm.runInContext("pages.starts(__main)", context); await settle();
  result.formHosts = byId("start-host").children.map(o => o.value);
  const ticked = (box) => (box.checked === undefined ? "checked" in box.attributes : box.checked);  // as a browser has it
  result.only = [ticked(byId("start-only-server")), byId("start-only-server").disabled];
  result.example = byId("options").getAttribute("placeholder");
  const groups = () => byId("preset").children.filter(n => n.tagName === "optgroup").map(g => [g.getAttribute("label"), g.children.map(o => o.value)]);
  result.groupsClaude = groups();
  byId("agent").value = "codex"; byId("agent").fire("change");
  result.groupsCodex = groups();
  byId("preset").value = "tor"; byId("preset").fire("change"); await settle();
  result.torChoices = byId("preset-value-tor").children.map(o => o.value);
  byId("preset-value-tor").value = "anon";
  byId("options").value = "--mode high"; byId("workspace").value = "/srv/w";
  buttonIn(main, "Start in a terminal").fire("click"); await settle();
  result.notReady = [vm.runInContext("terminalsOpened.length", context), byId("start-status").textContent];
  checkAnswer = { ok: true, output: "tor: ready" };
  buttonIn(main, "Start in a terminal").fire("click"); await settle();
  result.checked = posts().filter(p => p[1].endsWith("/check")).map(p => [p[1], p[2]]);
  result.started = vm.runInContext("terminalsOpened.map(p => [p.host, p.agent, JSON.parse(p.options)])", context);
  // --ask in words; "Always allow everything" explained below it, passed before the options (theirs would win)
  result.askLabels = byId("start-ask").children.map(o => o.textContent);
  byId("start-ask").value = "allow"; byId("start-ask").fire("change");
  result.askHint = byId("start-ask-hint").textContent;
  buttonIn(main, "Start in a terminal").fire("click"); await settle();
  result.startedAllow = vm.runInContext("JSON.parse(terminalsOpened[terminalsOpened.length - 1].options)", context);
  byId("start-ask").value = "on"; byId("start-ask").fire("change");
  byId("preset").value = "software-analysis"; byId("preset").fire("change"); await settle();
  result.mcp = main.all().filter(n => n.tagName === "li").map(n => [n.className, n.textContent]);
  result.samples = Boolean(byId("preset-value-samples"));
  byId("preset").value = "ollama"; byId("preset").fire("change"); await settle();
  result.ollama = [byId("preset-value-llm").value, byId("start-model").disabled];
  byId("preset").value = ""; byId("preset").fire("change"); await settle();
  byId("start-model").value = "gpu"; byId("start-model").fire("change");
  result.onlyWithServer = [ticked(byId("start-only-server")), byId("start-only-server").disabled];
  calls.length = 0;
  byId("start-host").value = "local"; byId("start-host").fire("change"); await settle();
  result.otherHost = [main.all().find(n => n.tagName === "h2" && n.textContent.startsWith("New start")).textContent,
    [...new Set(calls.map(c => c.path.split("/")[3]))]];
  // 2. a start's card opens right below its row, its heading focused
  const rowOf = (name) => body.all().find(n => n.attributes["data-name"] === name);
  buttonIn(rowOf("web"), "History").fire("click"); await settle();
  const tbody = rowOf("web").parent;
  const at = tbody.children.indexOf(rowOf("web"));
  result.card = [tbody.children[at + 1].className, tbody.children[at + 1].textContent.startsWith("History of web on ct1"), globalThis.focused && globalThis.focused.tagName];
  result.rowLabels = rowOf("web").all().filter(n => n.tagName === "button").map(b => b.getAttribute("aria-label"));
  buttonIn(tbody.children[at + 1], "Close").fire("click");
  result.closed = tbody.children.some(r => r.className === "card-row");
  // 3. LLM and VPN rows: the row's host, named for screen readers; Remove says remove
  reset();
  answer = (method, path) => (path.endsWith("/llm") && method === "GET" ? [{ name: "gw", kind: "vllm", url: "https://gw.example.org" }] : path.endsWith("/vpn") && method === "GET" ? [{ profile: "anon", type: "tor" }] : { ok: true, output: "fine" });
  vm.runInContext('state.page = "llm"; state.host = "ct1";', context);
  await vm.runInContext("pages.llm(__main)", context); await settle();
  vm.runInContext('state.host = "local";', context);  // the header's host changed, this page not drawn anew
  for (const label of ["Check", "Models", "Show"]) { buttonIn(main, label).fire("click"); await settle(); }
  result.llmPaths = calls.filter(c => c.path.includes("/llm/gw")).map(c => c.path);
  result.llmLabels = main.all().filter(n => n.tagName === "button" && (n.getAttribute("aria-label") || "").includes("gw")).map(b => b.getAttribute("aria-label"));
  buttonIn(main, "Remove").fire("click");
  result.llmRemove = confirmText(main) + "|" + main.all().filter(n => n.tagName === "button").map(b => b.textContent).join(",");
  reset();
  vm.runInContext('state.page = "vpn"; state.host = "ct1";', context);
  await vm.runInContext("pages.vpn(__main)", context); await settle();
  vm.runInContext('state.host = "local";', context);
  buttonIn(main, "Check").fire("click"); await settle();
  result.vpnPaths = calls.filter(c => c.method === "POST").map(c => c.path);
  // a replacement is asked first, naming it
  byId("vpn-name").value = "anon"; byId("vpn-kind").value = "tor"; byId("vpn-kind").fire("change"); byId("vpn-force").checked = true;
  calls.length = 0;
  buttonIn(main, "Add profile").fire("click");
  result.vpnForce = [confirmText(main), posts().length];
  // 4. the one live region: a notice has no role; an error is said there; a known code in the page's words
  result.notice = vm.runInContext('(() => { const n = notice("it failed", "error"); return [n.getAttribute("role") || null, document.getElementById("live").textContent]; })()', context);
  result.codes = vm.runInContext('(() => { const e = new ApiError(404, "no such host", null, "no-host", { host: "ct9" }); setLanguage("de"); const de = errorNotice(e).textContent; setLanguage("en"); return [errorNotice(e).textContent, de, errorText(new ApiError(500, "boom")), errorText(new ApiError(400, "x", null, "unknown-code"))]; })()', context);
  // 5. a slow page never draws over the page shown since
  reset();
  let release = null;
  answer = (method, path) => (path.endsWith("/doctor") ? new Promise(resolve => { release = () => resolve([]); }) : path.endsWith("/llm") ? [] : {});
  vm.runInContext('state.host = "ct1"; show("doctor"); show("llm");', context); await settle();
  release(); await settle();
  result.guard = main.children.filter(n => n.tagName === "h1").map(n => n.textContent);
  // 6. teams: listed, shown below their row, posted to, stopped after a question, started in a terminal
  reset();
  answer = (method, path, sent) => {
    if (path.endsWith("/teams")) return [{ name: "review", members: ["claude", "codex"], workspace: "/srv/p" }];
    if (path.endsWith("/teams/review") && method === "GET") return { name: "review", members: ["claude", "codex"], lead: "claude", workspace: "/srv/p",
      states: { claude: "running", codex: "stopped" }, board: { tasks: [{ id: 1, from: "claude", to: "codex", state: "open", task: "write the tests" }] } };
    return { output: "sandbox-ai team: done" };
  };
  vm.runInContext('state.page = "teams"; state.host = "ct1";', context);
  await vm.runInContext("pages.teams(__main)", context); await settle();
  const teamRow = main.all().find(n => n.attributes["data-team"] === "review");
  buttonIn(teamRow, "Show").fire("click"); await settle();
  const teamBody = teamRow.parent, teamAt = teamBody.children.indexOf(teamRow);
  const teamCard = byId("team-card");
  result.teamCard = [teamBody.children[teamAt + 1].children[0].children[0] === teamCard, teamCard.textContent.includes("write the tests"),
    teamCard.all().filter(n => n.tagName === "button").map(b => b.getAttribute("aria-label") || b.textContent).filter(x => x.startsWith("Attach"))];
  byId("team-post-agent").value = "codex"; byId("team-post-task").value = "  review the docs  ";
  buttonIn(teamCard, "Post").fire("click"); await settle();
  buttonIn(teamRow, "Stop…").fire("click");
  result.teamStop = [confirmText(teamRow), posts().filter(p => p[1].endsWith("/stop")).length];
  buttonIn(teamRow, "Yes, stop it").fire("click"); await settle();
  result.teamPosts = posts();
  byId("team-name").value = "duo"; byId("team-lead").value = "opencode"; byId("team-agent-codex").checked = true;
  byId("team-workspace").value = "/srv/x"; byId("team-options").value = "--mode high";
  buttonIn(main, "Start the team in a terminal").fire("click");
  await settle();  // (what its members' starts lack is asked first: POST .../fix-plan - nothing here)
  result.teamStart = vm.runInContext("terminalsOpened.slice()", context);
  // 7. images: the variants in the build list (their "target"), a host file asked first, a removal asked first
  reset();
  answer = (method, path) => (path.endsWith("/images") ? [{ agent: "claude", target: "claude", variant: false, extended: true, status: "current" },
    { agent: "codex", target: "data", variant: true, extended: true, status: "not-built" }] : path.endsWith("/extend") ? { changes: ["added file /usr/local/bin/t"], findings: [] } : { output: "removed" });
  vm.runInContext('state.page = "images"; state.host = "ct1";', context);
  await vm.runInContext("pages.images(__main)", context); await settle();
  result.buildTargets = byId("build-target").children.map(o => o.value);
  byId("image-target").value = "data"; byId("image-add-files").value = "/home/u/t.sh:/usr/local/bin/t:0755"; byId("image-add-apt").value = "jq";
  buttonIn(main, "Save the changes…").fire("click");
  result.imageAsk = [confirmText(main), posts().length];
  byId("image-target").value = "claude";  // changed while asked: the question's image is the one changed
  buttonIn(main, "Yes, add them").fire("click"); await settle();
  const dataRow = main.all().find(n => n.tagName === "tr" && n.children[0] && n.children[0].textContent === "data");
  buttonIn(dataRow, "Remove…").fire("click");
  result.imageRemoveAsk = confirmText(dataRow);
  buttonIn(dataRow, "Yes, remove it").fire("click"); await settle();
  result.imagePosts = posts();
  // 8. the privacy check: a refused repository is "not checked", never clean; the all-clear only for all checked
  result.privacy = vm.runInContext(`[privacyResult([{ repository: "/a", checked: false, refused: "no rules", findings: [] }, { repository: "/b", checked: true, scanned: 3, findings: [] }], "ct1"),
    privacyResult([{ repository: "/b", checked: true, scanned: 3, findings: [] }], "ct1"), privacyResult([], "ct1")].map(nodes => nodes.filter(n => (n.className || "").includes("notice")).map(n => n.textContent))`, context);
  // 9. bound values: Stop and wait, a preset directory
  reset();
  answer = () => ({ output: "ok" });
  vm.runInContext('moreCard(__main, { name: "web", host: "ct1", state: "running", keep: true })', context);
  byId("more-wait").value = "45";
  buttonIn(main, "Stop and wait…").fire("click");
  byId("more-wait").value = "99";
  buttonIn(main, "Yes, stop it").fire("click"); await settle();
  const stopped = posts();
  reset();
  answer = (method, path) => (path.endsWith("/preset-dirs") ? { dirs: [] } : path.endsWith("/presets") ? [] : { output: "ok" });
  vm.runInContext('state.page = "presets";', context);
  await vm.runInContext("pages.presets(__main)", context); await settle();
  byId("preset-dir").value = "/srv/a";
  buttonIn(main, "Add…").fire("click");
  byId("preset-dir").value = "/srv/b";
  buttonIn(main, "Yes, add it").fire("click"); await settle();
  result.bound = [...stopped, ...posts()];
  // 10. kits: a marketplace added, asked first; an LLM server replaced, asked first
  reset();
  answer = (method, path) => (path.endsWith("/kits") && method === "GET" ? { kits: [{ name: "mine", kind: "user", agents: {} }] } : { output: "ok" });
  vm.runInContext('state.page = "kits";', context);
  await vm.runInContext("pages.kits(__main)", context); await settle();
  byId("kit-target").value = "mine";  // a browser's select: its first option
  byId("kit-market-name").value = "mp"; byId("kit-market-source").value = "owner/repo";
  result.marketAgentChoice = Boolean(byId("kit-market-agent"));  // review 6 N2: Claude only
  buttonIn(main, "Add marketplace").fire("click");
  result.marketAsk = confirmText(main);
  buttonIn(main, "Yes, add it").fire("click"); await settle();
  result.market = posts();
  reset();
  answer = (method, path) => (path.endsWith("/llm") && method === "GET" ? [] : { output: "ok" });
  vm.runInContext('state.page = "llm";', context);
  await vm.runInContext("pages.llm(__main)", context); await settle();
  for (const id of ["llm-model", "llm-key-secret", "llm-headers", "llm-ca", "llm-vpn"]) byId(id).value = "";
  byId("llm-name").value = "gw"; byId("llm-kind").value = "vllm"; byId("llm-url").value = "https://gw.example.org"; byId("llm-replace").checked = true;
  buttonIn(main, "Add").fire("click");
  result.llmReplace = [confirmText(main), posts().length];
  buttonIn(main, "Yes, replace it").fire("click"); await settle();
  result.llmReplacePost = posts().map(p => [p[2].replace, p[2].confirm]);
  // 10b. a start's teams (list --json "teams"): named below it, with the other members listed
  result.teams = vm.runInContext(`[...startTree([{ name: "review-claude", host: "ct1", kind: "session", teams: ["review"] },
    { name: "review-codex", host: "ct1", kind: "session", teams: ["review"] }, { name: "solo", host: "ct1", kind: "session", teams: [] }]).notes.values()]`, context);
  // 11. an install whose answer was cut off: an older install's result is never shown as this one's
  answer = () => ({ running: false, last: { result: { name: "ct1", after: "0.1.70" }, ago: 3600, error: null } });
  vm.runInContext("setTimeout = (f) => { f(); return 0; }", context);
  const status = new Node("div"); context.__status = status;
  result.waited = [await vm.runInContext('waitForInstall("ct1", __status, new Error("cut off"), Date.now())', context), status.textContent.includes("knows of no install")];
  answer = () => ({ running: false, last: { result: { name: "ct1", after: "0.1.80" }, ago: 1, error: null } });
  result.waitedOurs = await vm.runInContext('waitForInstall("ct1", __status, new Error("cut off"), Date.now() - 60000)', context);
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_round_four_of_the_page(tmp_path):
    """In node: the structured start form (its own host, presets by category for the agent, a field per value with
    that host's profiles, the MCP servers there, presets check before Start, -mm for the model, "only this server"
    off for the cloud and on by default); cards below their row with the focus on them; LLM and VPN rows asking
    their own host, named for screen readers; one live region; error codes in the page's words; a slow page never
    drawing over a newer one; teams; images; the privacy check's all-clear; values bound to their question."""
    result = run_driver(tmp_path, ROUND4_DRIVER, "round4")
    assert result["formHosts"] == ["local", "ct1"]
    assert result["only"] == [True, True], "on by default (as the app's wizard), off while the cloud is chosen"
    assert result["example"] == "--mode high\n--allow-pypi\n-mm sonnet"
    assert result["groupsClaude"] == [["Local models", ["ollama"]], ["Analysis", ["software-analysis"]], ["Privacy", ["tor"]],
                                      ["Fun", ["sand-chess"]]]
    assert result["groupsCodex"] == [["Local models", ["ollama"]], ["Analysis", ["software-analysis"]], ["Privacy", ["tor"]]]
    assert result["torChoices"][:2] == ["", "anon"] and "home" not in result["torChoices"], "a Tor value: Tor profiles only"
    opened, text = result["notReady"]
    assert opened == 0 and "is not ready on ct1." in text and "Install what it needs and start" in text and "no VPN profile anon" in text
    assert result["checked"] == [["/api/hosts/ct1/presets/tor/check", {"values": {"tor": "anon"}, "agent": "codex"}]] * 2
    assert result["started"] == [["ct1", "codex", ["--preset", "tor", "--preset-value", "tor=anon", "--mode", "high"]]]
    assert result["askLabels"] == ["Ask me (default)", "Refuse without asking", "⚠ Always allow everything"]
    assert result["askHint"].startswith("⚠ Nothing is asked: every question is allowed at once")
    assert result["startedAllow"] == ["--preset", "tor", "--preset-value", "tor=anon", "--ask", "allow", "--mode", "high"]
    assert result["mcp"] == [["status-ok", "hub:capa added on ct1"],
                             ["status-warn", "hub:yara not added on ct1 yetAdd it here"]]
    assert result["samples"] and result["ollama"] == ["ollama", True], "the preset names the LLM server: no model"
    assert result["onlyWithServer"] == [True, False]
    heading, asked = result["otherHost"]
    assert heading == "New start on local" and asked == ["local"], "the form asks the host it names"
    row, below, focused = result["card"]
    assert row == "card-row" and below and focused == "h2", "the card right below its start, its heading focused"
    assert "History web on ct1" in result["rowLabels"] and "Stop web on ct1" in result["rowLabels"]
    assert result["closed"] is False
    assert result["llmPaths"] == ["/api/hosts/ct1/llm/gw/check", "/api/hosts/ct1/llm/gw/models", "/api/hosts/ct1/llm/gw"]
    assert {"Check gw on ct1", "Models gw on ct1", "Show gw on ct1", "Remove gw on ct1"} <= set(result["llmLabels"])
    assert result["llmRemove"].startswith("Remove the LLM server gw on ct1?") and "Yes, remove it" in result["llmRemove"]
    assert "forget" not in result["llmRemove"]
    assert result["vpnPaths"] == ["/api/hosts/ct1/vpn/anon/check"]
    ask, before = result["vpnForce"]
    assert "Replace the VPN profile anon on ct1?" in ask and before == 0
    assert result["notice"] == [None, "it failed"]
    english, german, plain, unknown = result["codes"]
    # (r9: with the button to the page Hosts right there)
    assert english == "There is no host ct9 (any more): choose another one, or add it on the page Hosts.no such hostOpen Hosts"
    assert german.startswith("Den Host ct9 gibt es (nicht mehr)") and german.endswith("no such hostHosts öffnen")
    assert plain == "boom" and unknown == "x"
    assert result["guard"] == ["LLM servers on ct1"], "the doctor's late answer drew nothing"
    in_slot, board, attach = result["teamCard"]
    assert in_slot and board and attach == ["Attach review-claude on ct1"]
    ask, before = result["teamStop"]
    assert "Stop the team review on ct1?" in ask and "review-claude, review-codex" in ask and before == 0
    assert result["teamPosts"] == [["POST", "/api/hosts/ct1/teams/review/post", {"agent": "codex", "task": "review the docs"}],
                                   ["POST", "/api/hosts/ct1/teams/review/stop", {"confirm": True}]]
    assert result["teamStart"] == [{"kind": "team-start", "host": "ct1", "team": "duo", "agents": "opencode,codex",
                                    "workspace": "/srv/x", "options": '["--mode","high"]'}]
    assert result["buildTargets"] == ["claude", "codex", "opencode", "opencode2", "hermes", "dsh", "qwen", "goose", "openhands", "nanobot", "letta", "pi", "omp", "vibe", "zcode", "all", "team", "cairn", "artex", "vpn", "tor", "browser", "torbrowser", "data"]
    ask, before = result["imageAsk"]
    assert ask.startswith("Build /home/u/t.sh of ct1 into data?") and before == 0
    assert "Remove the variant data on ct1" in result["imageRemoveAsk"]
    assert result["imagePosts"] == [
        ["POST", "/api/hosts/ct1/images/data/extend", {"add_apt": ["jq"], "add_files": [
            {"source": "/home/u/t.sh", "target": "/usr/local/bin/t", "mode": "0755"}], "confirm": True}],
        ["POST", "/api/hosts/ct1/images/data/remove", {"keep_image": False, "confirm": True}]]
    refused, clean, empty = result["privacy"]
    assert refused == ["/a: not checked: no rules"], "no all-clear while one was refused"
    assert clean == ["Nothing that should stay private."] and empty == ["Nothing was checked on ct1: there is no all-clear."]
    assert result["bound"] == [["POST", "/api/hosts/ct1/starts/web/stop", {"wait": 45, "confirm": True}],
                               ["POST", "/api/hosts/ct1/preset-dirs", {"directory": "/srv/a", "confirm": True}]]
    assert result["marketAsk"].startswith("Add mp to the kit mine on ct1?")
    assert result["market"] == [["POST", "/api/hosts/ct1/kits/mine/add-marketplace",
                                 {"marketplace": "mp", "source": "owner/repo", "create": False, "confirm": True}]]
    assert result["marketAgentChoice"] is False, "review 6 N2: a kit's marketplaces are Claude's: no agent to choose"
    ask, before = result["llmReplace"]
    assert "Replace the LLM server gw on ct1?" in ask and before == 0 and result["llmReplacePost"] == [[True, True]]
    assert result["waited"] == [None, True] and result["waitedOurs"] == {"name": "ct1", "after": "0.1.80"}
    assert result["teams"] == [["Team review: review-codex"], ["Team review: review-claude"]], "list --json's teams"


SECRET_FIELDS_DRIVER = FAKE_DOM + r"""
// a working localStorage (the stand-in's keeps nothing), and one that throws (blocked site data)
const store = {};
context.localStorage.getItem = (k) => (k in store ? store[k] : null);
context.localStorage.setItem = (k, v) => { store[k] = String(v); };
const secretInputs = (root) => root.all().filter(n => n.tagName === "input" && (n.attributes.type === "password" || "data-secret-value" in n.attributes));
const look = (input) => {
  const toggle = input.parent && input.parent.children.find(n => n.tagName === "button" && (n.className || "").includes("secret-toggle"));
  return { id: input.id, type: input.attributes.type, autocomplete: input.attributes.autocomplete, spellcheck: input.attributes.spellcheck,
    value: input.value || "", toggle: toggle ? [toggle.textContent, toggle.attributes.type, toggle.attributes["aria-pressed"], toggle.attributes.title, toggle.attributes["aria-controls"]] : null };
};
const press = (input) => input.parent.children.find(n => (n.className || "").includes("secret-toggle")).fire("click");
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c" }; state.host = "ct1"; state.hosts = [{ name: "local", kind: "local" }, { name: "ct1", kind: "ssh", ssh: "root@ct1", port: 22 }];', context);
  // every page of the page, each drawn from an empty answer: every secret field there has its toggle, shown at first
  answer = (method, path) => (path.endsWith("/secrets") ? [{ name: "GITEA_TOKEN", store: "file" }] : []);
  result.pages = {};
  for (const name of vm.runInContext("Object.keys(pages)", context)) {
    const page = new Node("main"); body.append(page); context.__page = page;
    vm.runInContext(`state.page = ${JSON.stringify(name)};`, context);
    try { await vm.runInContext(`pages[${JSON.stringify(name)}](__page)`, context); await settle(); } catch (e) { /* a page that wants more: its fields are not drawn */ }
    const found = secretInputs(page).map(look);
    if (found.length) result.pages[name] = found;
    page.remove();
  }
  result.drawnPages = vm.runInContext("Object.keys(pages).length", context);
  // the Secrets page: shown while typed; a press hides it (and is remembered for every such field); drawn again: hidden
  const secrets = new Node("main"); body.append(secrets); context.__page = secrets;
  vm.runInContext('state.page = "secrets";', context);
  calls.length = 0;
  await vm.runInContext("pages.secrets(__page)", context); await settle();
  let value = secretInputs(secrets)[0];
  value.value = "s3cr3t";
  press(value);
  result.pressed = [look(value), store["sandbox-ai-show-secret-values"]];
  secrets.remove();
  const again = new Node("main"); body.append(again); context.__page = again;
  await vm.runInContext("pages.secrets(__page)", context); await settle();
  value = secretInputs(again)[0];
  result.remembered = look(value);
  press(value);
  result.pressedAgain = [look(value), store["sandbox-ai-show-secret-values"]];
  result.requests = calls.map(c => [c.method, c.path]);
  again.remove();
  // the web login: hidden at first whatever the secret fields remember, its choice not remembered, no submit
  store["sandbox-ai-show-secret-values"] = "1";
  const login = vm.runInContext("loginView()", context); body.append(login);
  const password = secretInputs(login)[0];
  result.login = [look(password)];
  press(password);
  result.login.push(look(password), store["sandbox-ai-show-secret-values"]);
  press(password);
  result.login.push(look(password).type, store["sandbox-ai-show-secret-values"]);
  login.remove();
  // a browser that keeps nothing: shown, as the default
  context.localStorage.getItem = () => { throw new Error("blocked"); };
  context.localStorage.setItem = () => { throw new Error("blocked"); };
  const blocked = new Node("main"); body.append(blocked); context.__page = blocked;
  await vm.runInContext("pages.secrets(__page)", context); await settle();
  value = secretInputs(blocked)[0];
  result.blocked = [look(value).type];
  press(value);
  result.blocked.push(look(value).type);
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_every_secret_value_field_has_show_value_shown_by_default(tmp_path):
    """In node: every field the page builds where a secret's value (or the login's password) is typed has "Show
    value" beside it (a toggle button with aria-pressed). A secret's value is shown while it is typed (type text,
    no autofill, no spell check) unless this browser chose otherwise for all such fields; the web login's password
    starts hidden and its choice is not remembered. A value already stored is never read back into the field."""
    source = (WEB / "app.js").read_text()
    # the only way the page makes a password field is secretInput (which sets the type itself)
    assert 'type: "password"' not in source and "type: 'password'" not in source
    assert source.count('setAttribute("type", shown ? "text" : "password")') == 1
    result = run_driver(tmp_path, SECRET_FIELDS_DRIVER, "secret_fields")
    assert result["drawnPages"] >= 15
    shown = ["Show value", "button", "true", "Hide value"]
    # every page drawn: the values typed in the page are a secret's (page Secrets) and a Git or publish login's
    # token (page Logins, stored as a secret first) and an LLM server's key (stored as its secret first, review 5
    # L4); the VPN page names a stored secret, never its value
    field = lambda ident: {"id": ident, "type": "text", "autocomplete": "off", "spellcheck": "false", "value": "",
                           "toggle": shown + [ident]}
    # (and Claude's setup token on the agents' logins: login claude --setup-token)
    assert result["pages"] == {"secrets": [field("secret-value")],
                               "logins": [field("setup-token-value"), field("git-token"), field("publish-token")],
                               "llm": [field("llm-key-value")]}
    hidden = ["Show value", "button", "false", "Show value", "secret-value"]
    look, kept = result["pressed"]
    assert look["type"] == "password" and look["autocomplete"] == "new-password" and look["toggle"] == hidden
    assert look["value"] == "s3cr3t" and kept == "0", "hiding keeps what was typed; the choice is remembered"
    assert result["remembered"]["type"] == "password" and result["remembered"]["toggle"] == hidden
    assert result["remembered"]["value"] == ""
    look, kept = result["pressedAgain"]
    assert look["type"] == "text" and look["toggle"] == shown + ["secret-value"] and kept == "1"
    # (and what protects them: GET /vault, `secrets status` there)
    assert all(method == "GET" and path in ("/api/hosts/ct1/secrets", "/api/hosts/ct1/vault")
               for method, path in result["requests"]), "only the names are asked for, never a value"
    first, pressed, kept, back, kept_after = result["login"]
    assert first["id"] == "password" and first["type"] == "password" and first["autocomplete"] == "current-password"
    assert first["toggle"] == ["Show value", "button", "false", "Show value", "password"]
    assert pressed["type"] == "text" and pressed["toggle"][2] == "true" and kept == "1" and back == "password"
    assert kept_after == "1", "the login's toggle is not remembered for the secret fields"
    assert result["blocked"] == ["text", "password"], "no storage: shown by default, the toggle still works"


LOGS_DRIVER = FAKE_DOM + r"""
const byId = (id) => document.getElementById(id);
const posts = () => calls.filter(c => c.method !== "GET").map(c => [c.path, JSON.parse(c.body)]);
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c" }; state.host = "ct1"; state.page = "logs"; state.hosts = [{ name: "ct1", kind: "ssh", ssh: "root@ct1", port: 22 }];', context);
  let starts = [{ name: "mcp-files", kind: "mcp", state: "running", workspace: "/srv/m" }, { name: "web", kind: "session", state: "stopped", workspace: "/srv/web", directory: "/d" },
    { name: "plain", kind: "run", state: "running", workspace: "/srv/plain", directory: null }];
  answer = (method, path) => {
    if (path.endsWith("/starts")) return starts;
    if (path.endsWith("/logs")) return { __status: 502, __error: "sandbox-ai logs on ct1: exit status 1: sandbox-ai logs: no log directory /root/.local/state/sandbox-ai/logs/web-0123; start the agent with --log-dir" };
    if (path.endsWith("/activity")) return { events: [{ time: "2026-11-09T10:00:00Z", run: "r1", kind: "tool", summary: "ls" }] };
    return {};
  };
  // Logs: the first start's project, never the service's directory; "no logs yet" below the form
  await vm.runInContext("pages.logs(__main)", context); await settle();
  result.logs = [posts(), Boolean(byId("logs-directory")), byId("logs-start").children.map(o => o.value), main.textContent.includes("No logs yet for /srv/web on ct1"),
    main.all().some(n => n.tagName === "h2" && n.textContent === "Privacy check of repositories")];
  calls.length = 0; main.children = [];
  vm.runInContext('state.logsOf = null', context);
  starts = [];
  await vm.runInContext("pages.logs(__main)", context); await settle();
  result.logsNone = [posts(), main.textContent.includes("Choose a start's project, a log folder or a project folder on ct1.")];
  // Activity: the first running start (a run by its name, a session by --session), a project path instead
  calls.length = 0; main.children = [];
  starts = [{ name: "web", kind: "session", state: "stopped", workspace: "/srv/web", directory: "/d" }, { name: "plain", kind: "run", state: "running", workspace: "/srv/plain", directory: null }];
  vm.runInContext('state.page = "activity"', context);
  await vm.runInContext("pages.activity(__main)", context); await settle();
  result.activityFirst = posts();
  byId("activity-start").value = "web";
  calls.length = 0; button(main, "Show").fire("click"); await settle();
  result.activitySession = posts();
  byId("activity-where").value = "project"; byId("activity-path").value = "/srv/p";
  calls.length = 0; button(main, "Show").fire("click"); await settle();
  result.activityProject = posts();
  calls.length = 0; main.children = []; starts = [];
  await vm.runInContext("pages.activity(__main)", context); await settle();
  result.activityNone = [posts(), main.textContent.includes("Choose a start, or a project, log folder or sandbox HOME on ct1.")];
  // Projects on an older host (review 5 W2): the page stays, the list's place says to update it
  calls.length = 0; main.children = [];
  answer = (method, path) => (path.endsWith("/projects") ? { __status: 409, __error: "sandbox-ai 0.1.77 on ct1 does not know wizard trust --list",
    __code: "host-too-old", __params: { host: "ct1", version: "0.1.77", what: "wizard trust --list, --show and --digest" } } : path.endsWith("/mcp") ? [] : {});
  vm.runInContext('state.page = "projects"', context);
  await vm.runInContext("pages.projects(__main)", context); await settle();
  result.projects = [Boolean(byId("project-path")), main.textContent.includes("sandbox-ai 0.1.77 on ct1 does not know wizard trust --list, --show and --digest yet.") && main.textContent.includes("Update ct1 now")];
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_logs_and_activity_never_read_the_services_own_directory(tmp_path):
    """Review 5 W3: the Logs page read the web service's own directory by default and replaced the whole page with
    the error when it had no logs. Now Logs and Activity read a start of that host (its project, its session or
    run), or ask for one; the form comes first, "no logs yet" is said below it."""
    result = run_driver(tmp_path, LOGS_DRIVER, "logs")
    sent, form, choices, said, privacy = result["logs"]
    assert sent == [["/api/hosts/ct1/logs", {"directory": "", "project": "/srv/web"}]]
    assert form and choices == ["", "/srv/web", "/srv/plain"] and said and privacy, "the page stays, the MCP server's not offered"
    assert result["logsNone"] == [[], True]
    base = {"tail": 100, "kinds": [], "grep": "", "since": ""}
    assert result["activityFirst"] == [["/api/hosts/ct1/activity", {**base, "run": "plain"}]], "the running one, by its name"
    assert result["activitySession"] == [["/api/hosts/ct1/activity", {**base, "session": "web"}]]
    assert result["activityProject"] == [["/api/hosts/ct1/activity", {**base, "project": "/srv/p"}]]
    assert result["activityNone"] == [[], True]
    assert result["projects"] == [True, True], "an older host's Projects page: the form, and what to do"


MORE_DRIVER = FAKE_DOM + r"""
const confirmText = (node) => { const c = node.all().find(n => n.className === "confirm"); return c ? c.textContent : null; };
const posts = () => calls.filter(c => c.method !== "GET").map(c => [c.path, JSON.parse(c.body)]);
const gets = () => calls.filter(c => c.method === "GET").map(c => c.path);
const byId = (id) => document.getElementById(id);
const reset = () => { calls.length = 0; main.children = []; };
const fields = () => { for (const id of ["more-workspaces", "more-mounts", "more-mcp"]) if (byId(id)) byId(id).value = ""; };  // a browser's are ""
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c" }; state.host = "ct1"; state.page = "logs"; state.hosts = [{ name: "ct1", kind: "ssh", ssh: "root@ct1", port: 22 }];', context);
  let review = { name: "kept", id: "kept-1", state: "stopped", pending: true, review: { since: "2026-11-01", complete: true, changes: [{ change: "changed", path: ".bashrc" }] } };
  answer = (method, path) => (path.endsWith("/review") ? review : path.endsWith("/history") ? [{ time: "t", event: "start", run: "r1" }] : { output: "ok" });
  // (1) paused, kept: the restart is offered and ticked; what is added goes with it
  vm.runInContext('moreCard(__main, { name: "web", id: "web-1", host: "ct1", state: "paused", keep: true })', context);
  fields();
  result.pausedForm = [Boolean(byId("more-restart")), "checked" in byId("more-restart").attributes, Boolean(button(main, "Restart with these…")), Boolean(button(main, "Stop and wait…"))];
  byId("more-workspaces").value = "/srv/lib";
  byId("more-restart").checked = false;
  button(main, "Restart with these…").fire("click");
  result.noRestart = [byId("more-card").textContent.includes("Tick “Restart it now”"), posts().length, confirmText(main)];
  byId("more-restart").checked = true;
  button(main, "Restart with these…").fire("click");
  button(main, "Yes, resume it").fire("click"); await settle();
  result.pausedPost = posts();
  // (2) stopped, kept: asked, then its HOME reviewed as Resume does; the resume only after "Resume anyway"
  reset();
  vm.runInContext('moreCard(__main, { name: "kept", id: "kept-1", host: "ct1", state: "stopped", keep: true })', context);
  fields();
  result.stoppedForm = [Boolean(byId("more-restart")), Boolean(button(main, "Resume with these…")), Boolean(button(main, "Stop and wait…"))];
  byId("more-mcp").value = "files";
  button(main, "Resume with these…").fire("click");
  button(main, "Yes, resume it").fire("click"); await settle();
  result.reviewed = [gets(), posts().length, Boolean(byId("review-card")) && byId("review-card").textContent.includes(".bashrc")];
  button(byId("review-card"), "Resume anyway").fire("click"); await settle();
  result.stoppedPost = posts();
  result.closed = [Boolean(byId("more-card")), Boolean(byId("review-card"))];
  // nothing changed in its HOME: resumed at once
  reset();
  review = { name: "kept", id: "kept-1", state: "stopped", pending: true, review: { since: "x", complete: true, changes: [] } };
  vm.runInContext('moreCard(__main, { name: "kept", id: "kept-1", host: "ct1", state: "stopped", keep: true })', context);
  fields(); byId("more-workspaces").value = "/srv/lib";
  button(main, "Resume with these…").fire("click");
  button(main, "Yes, resume it").fire("click"); await settle();
  result.cleanPost = posts();
  // (3) a run without a kept start: only the longer stop; no More for it once stopped
  reset();
  vm.runInContext('moreCard(__main, { name: "plain", id: "run-1", host: "ct1", state: "running", keep: false, kind: "run" })', context);
  result.plain = [Boolean(button(main, "Restart with these…")), Boolean(byId("more-workspaces")), Boolean(button(main, "Stop and wait…")), byId("more-card").textContent.includes("keeps nothing to start again with")];
  result.rows = vm.runInContext(`[{ state: "running", keep: false }, { state: "paused", keep: true }, { state: "stopped", keep: true }, { state: "stopped", keep: false }]
    .map(x => Boolean(startRow(Object.assign({ name: "x", host: "ct1", kind: "session" }, x), [], __main, false).all().find(n => n.tagName === "button" && n.textContent === "More…")))`, context);
  // (4) More follows a rename and is switched off once the state is another
  reset();
  vm.runInContext('moreCard(__main, { name: "web", id: "web-1", host: "ct1", state: "running", keep: true })', context);
  vm.runInContext('retireCards([{ name: "web2", id: "web-1", host: "ct1", state: "running" }], () => false)', context);
  result.renamed = byId("more-card").children.find(n => n.tagName === "h2").textContent;
  button(main, "Stop and wait…").fire("click");
  button(main, "Yes, stop it").fire("click"); await settle();
  result.renamedPost = posts().map(p => p[0]);
  reset();
  vm.runInContext('moreCard(__main, { name: "web", id: "web-1", host: "ct1", state: "running", keep: true })', context);
  vm.runInContext('retireCards([{ name: "web", id: "web-1", host: "ct1", state: "paused" }], () => false)', context);
  result.retired = [byId("more-card").textContent.includes("web on ct1 is paused now"), button(main, "Restart with these…").disabled];
  // History: read again under the new name; a state change keeps it, gone switches it off
  reset();
  await vm.runInContext('historyCard(__main, { name: "web", id: "web-1", host: "ct1", state: "running" })', context);
  vm.runInContext('retireCards([{ name: "web3", id: "web-1", host: "ct1", state: "stopped" }], () => false)', context); await settle();
  result.history = [gets(), byId("history-card").children.find(n => n.tagName === "h2").textContent, byId("history-card").textContent.includes("nothing here changes it")];
  vm.runInContext('retireCards([], () => false)', context);
  result.historyGone = byId("history-card").textContent.includes("web3 on ct1 is gone");
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_more_resumes_a_paused_start_with_a_restart_and_reviews_a_stopped_ones_home(tmp_path):
    """Review 5 M5/W4, M6, M8: More… on a paused start offers and sends the restart (the CLI adds nothing to a
    paused start without one); on a stopped start the kept HOME is reviewed first, as Resume does; a run without a
    kept start gets only the longer stop; the More and History cards follow a rename, More is switched off when
    the state changes, History when the start is gone."""
    result = run_driver(tmp_path, MORE_DRIVER, "more")
    assert result["pausedForm"] == [True, True, True, True]
    shown, before, asked = result["noRestart"]
    assert shown and before == 0 and asked is None, "added without the restart: said in the card, nothing asked or sent"
    more = {"workspaces": ["/srv/lib"], "mcp": [], "mounts": [], "restart": True}
    assert result["pausedPost"] == [  # (what the restart lacks there is asked first: audit 4 F11, test_web_resume_fix_plan)
        ["/api/hosts/ct1/starts/web/fix-plan", more],
        ["/api/hosts/ct1/starts/web/resume", {**more, "confirm": True}]]
    assert result["stoppedForm"] == [False, True, False]
    reviewed, before, card = result["reviewed"]
    assert reviewed == ["/api/hosts/ct1/starts/kept/review"] and before == 0 and card, "the review first, nothing resumed"
    more = {"workspaces": [], "mcp": ["files"], "mounts": []}
    assert result["stoppedPost"] == [["/api/hosts/ct1/starts/kept/fix-plan", more],
                                     ["/api/hosts/ct1/starts/kept/resume", {**more, "confirm": True}]]
    assert result["closed"] == [False, False]
    more = {"workspaces": ["/srv/lib"], "mcp": [], "mounts": []}
    assert result["cleanPost"] == [["/api/hosts/ct1/starts/kept/fix-plan", more],
                                   ["/api/hosts/ct1/starts/kept/resume", {**more, "confirm": True}]]
    assert result["plain"] == [False, False, True, True]
    assert result["rows"] == [True, True, True, False]
    assert result["renamed"] == "More for web2 on ct1"
    assert result["renamedPost"] == ["/api/hosts/ct1/starts/web2/stop"]
    assert result["retired"] == [True, True]
    history, heading, retired = result["history"]
    assert history == ["/api/hosts/ct1/starts/web/history", "/api/hosts/ct1/starts/web3/history"]
    assert heading == "History of web3 on ct1" and not retired
    assert result["historyGone"]


LOGIN_TOKENS_DRIVER = FAKE_DOM + r"""
const byId = (id) => document.getElementById(id);
const confirmText = (node) => { const c = node.all().find(n => n.className === "confirm"); return c ? c.textContent : null; };
const posts = () => calls.filter(c => c.method !== "GET").map(c => [c.path, JSON.parse(c.body)]);
const formOf = (id) => { let n = byId(id); while (n && n.className !== "form") n = n.parent; return n; };
const fire = (id, type, value) => { const n = byId(id); if (value !== undefined) n.value = value; n.fire(type); };
const toggleOf = (id) => byId(id).parent.children.find(n => (n.className || "").includes("secret-toggle"));
context.URL = URL;  // the browser's, for the suggested name of a Git server's token
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c" }; state.host = "ct1"; state.page = "logins"; state.hosts = [{ name: "local", kind: "local" }, { name: "ct1", kind: "ssh", ssh: "root@ct1", port: 22 }];', context);
  let secretAnswer = () => ({ output: "kept" }), checkAnswer = () => ({ ok: true }), addAnswer = () => ({ output: "added" });
  answer = (method, path, sent) => {
    if (method === "GET") return path.endsWith("/secrets") ? [{ name: "GITEA_TOKEN", store: "file" }, { name: "PYPI_TOKEN", store: "file" }] : path.endsWith("/identities") ? {} : [];
    if (path.includes("/secrets/")) return secretAnswer(path, sent, method);
    return JSON.parse(sent).check_only ? checkAnswer(path, sent) : addAnswer(path, sent);
  };
  vm.runInContext("show('logins')", context); await settle();
  const TOKEN = "glpat-" + "x".repeat(300);
  // Git: "Enter the token" at first, the name suggested from the server, the token shown while typed, no length limit
  result.gitStart = [byId("git-source").value, byId("git-secret").value, byId("git-token").attributes.type,
    toggleOf("git-token").attributes["aria-pressed"], "maxlength" in byId("git-token").attributes, byId("git-stored").hidden, byId("git-token").parent.hidden];
  fire("git-url", "input", "https://git.example.org:3000");
  result.gitSuggested = byId("git-secret").value;
  const typed = byId("git-token"); typed.value = TOKEN; fire("git-user", "input", "");
  const gitForm = () => formOf("git-url");  // drawn anew after each login added (show("logins"))
  button(gitForm(), "Add…").fire("click"); await settle();
  result.gitAsk = [confirmText(gitForm()), posts()];
  button(gitForm(), "Yes, add it").fire("click"); await settle();
  result.gitPosts = posts(); result.gitCleared = [typed.value, byId("git-token") !== typed && !byId("git-token").value];
  // an edited name stays when the server changes; a pasted token as the name is refused here
  calls.length = 0;
  byId("git-user").value = "";
  fire("git-secret", "input", "MY_GIT");
  fire("git-url", "input", "https://gitlab.example.com");
  result.gitEdited = byId("git-secret").value;
  fire("git-secret", "input", "glpat-the-token");
  byId("git-token").value = TOKEN;
  button(gitForm(), "Add…").fire("click"); await settle();
  // (0.2.91: why, and its nearest valid name asked - Cancel keeps everything as typed)
  result.badName = [posts().length, confirmText(gitForm()) || ""];
  button(gitForm(), "Cancel").fire("click"); await settle();
  // a secret of that name came meanwhile: the service's refusal is asked about, Yes stores it confirmed
  let first = true;
  secretAnswer = () => { if (first) { first = false; return { __status: 400, __error: 'NEW_GIT: a secret of that name exists: its value is replaced: send {"confirm": true}', __confirm: "secret-replace" }; } return { output: "kept" }; };
  fire("git-secret", "input", "NEW_GIT");
  byId("git-token").value = "tok-2";
  button(gitForm(), "Add…").fire("click"); await settle();
  button(gitForm(), "Yes, add it").fire("click"); await settle();
  result.reasked = confirmText(gitForm());
  button(gitForm(), "Yes, do it").fire("click"); await settle();
  result.reaskedPosts = posts();
  // publish: the usual name of each kind; an existing one is asked about before it is replaced
  calls.length = 0; secretAnswer = () => ({ output: "kept" });
  result.kinds = {};
  for (const kind of ["npm", "pypi", "testpypi", "crates", "gitlab", "github"]) { fire("publish-kind", "change", kind); result.kinds[kind] = byId("publish-secret").value; }
  fire("publish-kind", "change", "pypi");
  byId("publish-token").value = "pypi-the-token"; byId("publish-url").value = "";
  const publishForm = () => formOf("publish-kind");
  button(publishForm(), "Add").fire("click");
  result.publishAsk = [confirmText(publishForm()), posts().length];
  button(publishForm(), "Yes, replace it").fire("click"); await settle();
  result.publishPosts = posts();
  // "Use a stored secret": the host's names, nothing stored, the login names the one chosen
  calls.length = 0;
  fire("publish-source", "change", "stored");
  result.storedShown = [byId("publish-token").parent.hidden, byId("publish-secret").hidden, byId("publish-stored").hidden,
    byId("publish-stored").children.map(o => o.value)];
  byId("publish-stored").value = "GITEA_TOKEN"; byId("publish-url").value = "";
  fire("publish-kind", "change", "gitlab");
  button(publishForm(), "Add").fire("click"); await settle();
  result.storedPosts = posts();
  result.hint = byId("git-secret-hint").textContent;
  // review 5 M4: a server sandbox-ai refuses is said before anything is stored, the form kept as typed
  calls.length = 0; secretAnswer = () => ({ output: "kept" });
  checkAnswer = () => ({ __status: 400, __error: "the Git server: plain http would send the token unencrypted; use https: 'http://git.lan'" });
  fire("git-url", "input", "http://git.lan"); fire("git-secret", "input", "LAN_TOKEN"); byId("git-token").value = "tok-3"; byId("git-user").value = "";
  button(gitForm(), "Add…").fire("click"); await settle();
  result.refusedUrl = [posts(), confirmText(gitForm()), gitForm().textContent.includes("plain http would send the token unencrypted"),
    byId("git-url").value, byId("git-secret").value, byId("git-token").value];
  // the add refused after all (the host's own check): the secret stored for it under a new name goes again
  calls.length = 0; checkAnswer = () => ({ ok: true });
  addAnswer = () => ({ __status: 502, __error: "sandbox-ai git-logins on ct1: exit status 1: refused" });
  fire("git-url", "input", "https://git.lan");
  button(gitForm(), "Add…").fire("click"); await settle();
  button(gitForm(), "Yes, add it").fire("click"); await settle();
  result.orphan = [calls.filter(c => c.method !== "GET").map(c => [c.method, c.path, JSON.parse(c.body)]), gitForm().textContent.includes("The secret LAN_TOKEN stored for it was removed again."),
    gitForm().textContent.includes("refused")];
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_a_login_token_is_typed_and_stored_as_a_secret_first(tmp_path):
    """In node: a Git or publish login takes the token itself ("Enter the token", shown while typed, no length
    limit) under a suggested secret name (GIT_TOKEN_<HOST>, PYPI_TOKEN...) that can be changed and is checked; the
    page stores it with POST /secrets/NAME (secrets set NAME, the token on standard input) and only then adds the
    login naming it; a secret that exists is asked about first. Or a stored secret of that host is chosen. The token
    goes in no other request. Review 5 M4: the login is checked first (check_only: its server as sandbox-ai checks
    it), so nothing is stored for one that is refused; the form keeps what was typed; a secret stored for a login
    the host refuses after all is removed again."""
    result = run_driver(tmp_path, LOGIN_TOKENS_DRIVER, "login_tokens")
    assert result["gitStart"] == ["token", "GIT_TOKEN", "text", "true", False, True, False]
    assert result["gitSuggested"] == "GIT_TOKEN_GIT_EXAMPLE_ORG"
    ask, before = result["gitAsk"]
    assert "the Git login of the secret GIT_TOKEN_GIT_EXAMPLE_ORG?" in ask
    check = ["/api/hosts/ct1/git-logins", {"url": "https://git.example.org:3000", "secret": "GIT_TOKEN_GIT_EXAMPLE_ORG", "user": "",
                                           "check_only": True}]
    assert before == [check], "checked first, nothing stored before the question"
    assert "The token is stored first as the secret GIT_TOKEN_GIT_EXAMPLE_ORG on ct1, for good." in ask
    token = "glpat-" + "x" * 300
    assert result["gitPosts"] == [check,
        ["/api/hosts/ct1/secrets/GIT_TOKEN_GIT_EXAMPLE_ORG", {"secret": token}],
        ["/api/hosts/ct1/git-logins", {"url": "https://git.example.org:3000", "secret": "GIT_TOKEN_GIT_EXAMPLE_ORG",
                                       "user": "", "confirm": True}]]
    assert result["gitCleared"] == ["", True], "the token is gone from the page once stored, the page drawn anew"
    assert result["gitEdited"] == "MY_GIT", "a name the user chose is not overwritten"
    assert result["badName"][0] == 0, "a token pasted as the name: nothing is sent before the question"
    assert "glpat-the-token is not a valid secret name" in result["badName"][1]
    assert "Use glpat_the_token instead?" in result["badName"][1]
    assert result["reasked"].startswith("The service asks first: NEW_GIT: a secret of that name exists")
    assert result["reaskedPosts"] == [
        ["/api/hosts/ct1/git-logins", {"url": "https://gitlab.example.com", "secret": "NEW_GIT", "user": "", "check_only": True}],
        ["/api/hosts/ct1/secrets/NEW_GIT", {"secret": "tok-2"}], ["/api/hosts/ct1/secrets/NEW_GIT", {"secret": "tok-2", "confirm": True}],
        ["/api/hosts/ct1/git-logins", {"url": "https://gitlab.example.com", "secret": "NEW_GIT", "user": "", "confirm": True}]]
    assert result["kinds"] == {"npm": "NPM_TOKEN", "pypi": "PYPI_TOKEN", "testpypi": "TESTPYPI_TOKEN", "crates": "CARGO_TOKEN",
                               "gitlab": "GITLAB_TOKEN", "github": "GITHUB_TOKEN"}
    ask, before = result["publishAsk"]
    assert ask.startswith("Replace the value of PYPI_TOKEN on ct1?") and before == 0
    assert result["publishPosts"] == [["/api/hosts/ct1/publish-logins", {"kind": "pypi", "secret": "PYPI_TOKEN", "url": "", "check_only": True}],
                                      ["/api/hosts/ct1/secrets/PYPI_TOKEN", {"secret": "pypi-the-token", "confirm": True}],
                                      ["/api/hosts/ct1/publish-logins", {"kind": "pypi", "secret": "PYPI_TOKEN", "url": ""}]]
    assert result["storedShown"] == [True, True, False, ["GITEA_TOKEN", "PYPI_TOKEN"]]
    assert result["storedPosts"] == [["/api/hosts/ct1/publish-logins", {"kind": "gitlab", "secret": "GITEA_TOKEN", "url": "", "check_only": True}],
                                     ["/api/hosts/ct1/publish-logins", {"kind": "gitlab", "secret": "GITEA_TOKEN", "url": ""}]]
    assert "A secret's name is what the token is stored under" in result["hint"]
    sent, asked, said, *kept = result["refusedUrl"]
    assert sent == [["/api/hosts/ct1/git-logins", {"url": "http://git.lan", "secret": "LAN_TOKEN", "user": "", "check_only": True}]]
    assert asked is None and said and kept == ["http://git.lan", "LAN_TOKEN", "tok-3"], "nothing stored, nothing asked, all kept"
    sent, removed, said = result["orphan"]
    assert [c[:2] for c in sent] == [["POST", "/api/hosts/ct1/git-logins"], ["POST", "/api/hosts/ct1/secrets/LAN_TOKEN"],
                                     ["POST", "/api/hosts/ct1/git-logins"], ["DELETE", "/api/hosts/ct1/secrets/LAN_TOKEN"]]
    assert sent[-1][2] == {"confirm": True} and removed and said


LLM_PAGE_DRIVER = FAKE_DOM + r"""
const byId = (id) => document.getElementById(id);
const confirmText = (node) => { const c = node.all().find(n => n.className === "confirm"); return c ? c.textContent : null; };
const posts = () => calls.filter(c => c.method !== "GET").map(c => [c.path, JSON.parse(c.body)]);
const paths = () => calls.map(c => `${c.method} ${c.path}`);
const rowOf = (name) => main.all().find(n => n.tagName === "tr" && n.children[0] && n.children[0].textContent === name);
const rowButtonIn = (row, text) => row.all().find(n => n.tagName === "button" && n.textContent === text);
const LONG = "a-model-with-a-name-far-longer-than-the-table-shows-q8";
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c" }; state.host = "ct1"; state.page = "llm"; state.hosts = [{ name: "local", kind: "local" }, { name: "ct1", kind: "ssh", ssh: "root@ct1", port: 22 }];', context);
  let addAnswer = () => ({ output: "ok" }), secretAnswer = () => ({ output: "kept" });
  let testAnswer = () => [{ name: "m2", loaded: false }, { name: "m1", loaded: true, size: 4294967296 }];
  const shows = {
    gw: { name: "gw", kind: "vllm", url: "https://gw.example.org", model: "qwen3", api_key_secret: "GW_KEY", headers: { "X-Org": "ORG_KEY" },
          ca: null, vpn: "home", anthropic: true, insecure_http: false, models: ["qwen3", "zeta"], checked: null },
    lan: { name: "lan", kind: "openai-compatible", url: "https://lan.example.org", model: null, api_key_secret: null, headers: {}, ca: "lan.pem",
           vpn: null, anthropic: false, insecure_http: false, models: [], checked: null },
  };
  answer = (method, path) => {
    if (method === "GET" && path.endsWith("/llm")) return [{ name: "gw", kind: "vllm", url: "https://gw.example.org", model: "qwen3" }, { name: "lan", kind: "openai-compatible", url: "https://lan.example.org" }];
    if (path.endsWith("/llm/lan/models")) return [{ name: "only", loaded: null }];
    if (path.endsWith("/llm/gw/models")) return [{ name: "zeta", loaded: false, size: 4294967296, type: "llm", arch: "qwen2", parameters: "7B", quantization: "Q4_K_M", context: 32768 },
      { name: LONG, loaded: false }, { name: "qwen3", loaded: true, size: 8589934592 }];
    if (path.endsWith("/llm-models")) return testAnswer();
    if (path.includes("/secrets/")) return secretAnswer(method, path);
    if (method === "GET") { const name = path.split("/").pop(); return shows[name] || { __status: 404, __error: "no such server" }; }
    if (path.endsWith("/check")) return { ok: true, output: "fine" };
    return addAnswer();
  };
  await vm.runInContext("pages.llm(__main)", context); await settle();
  // (1) the models: only the columns with values, loaded first then by name, a long name cut, a filter
  rowButtonIn(rowOf("gw"), "Models").fire("click"); await settle();
  const modelTable = main.all().find(n => n.tagName === "table" && n.textContent.includes("Models of gw"));
  result.columns = modelTable.all().filter(n => n.tagName === "th").map(n => n.textContent);
  const modelRows = modelTable.all().filter(n => n.tagName === "tr" && n.attributes["data-model"]);
  result.order = modelRows.map(r => r.attributes["data-model"]);
  result.cells = modelRows.map(r => r.children.slice(0, -1).map(c => c.textContent));
  result.sizes = vm.runInContext("[readableSize(8589934592), readableSize(4294967296)]", context);
  result.cut = [modelRows[1].children[0].textContent.length, modelRows[1].children[0].attributes.title];
  const filter = byId("llm-models-filter");
  filter.value = "ZE"; filter.fire("input");
  result.filtered = [modelRows.filter(r => !r.hidden).map(r => r.attributes["data-model"]), main.textContent.includes("1 of 3 models")];
  filter.value = ""; filter.fire("input");
  result.defaultMarked = modelRows[0].textContent.includes("the default") && !rowButtonIn(modelRows[0], "Use as default");
  // "Copy NAME:MODEL": the browser does not allow the clipboard here, so the reference is shown in its place
  rowButtonIn(modelRows[2], "Copy gw:zeta").fire("click"); await settle();
  result.copied = modelRows[2].all().some(n => n.tagName === "code" && n.textContent === "gw:zeta");
  // "Use as default": llm show's fields again, the model changed, --replace asked first
  calls.length = 0;
  rowButtonIn(modelRows[2], "Use as default").fire("click"); await settle();
  result.useAsk = [confirmText(modelRows[2]), posts().length];
  rowButtonIn(modelRows[2], "Yes, use it").fire("click"); await settle();
  result.usePosts = posts();
  // (2) Edit…: the form from llm show, saved with --replace (asked)
  calls.length = 0;
  rowButtonIn(rowOf("gw"), "Edit…").fire("click"); await settle();
  result.edit = [byId("llm-name").value, byId("llm-kind").value, byId("llm-url").value, byId("llm-model").value, byId("llm-key-secret").value,
    byId("llm-headers").value, byId("llm-vpn").value, byId("llm-anthropic").checked, byId("llm-replace").checked, byId("llm-form-title").textContent,
    byId("llm-model-pick").children.map(o => o.value), byId("llm-model-pick").hidden];
  byId("llm-model-pick").value = "zeta"; byId("llm-model-pick").fire("change");
  result.picked = byId("llm-model").value;
  rowButtonIn(main, "Save").fire("click");
  result.editAsk = [confirmText(main), posts().length];
  rowButtonIn(main, "Yes, replace it").fire("click"); await settle();
  result.editPosts = posts();
  // a server with a CA of its own: Edit… says it is kept (llm add --replace keeps it), and nothing asks about it
  calls.length = 0;
  rowButtonIn(rowOf("lan"), "Edit…").fire("click"); await settle();
  result.caNote = byId("llm-ca-note").textContent;
  rowButtonIn(main, "Test connection").fire("click"); await settle();  // its own CA goes with the test, by name
  result.caTest = posts().filter(p => p[0].endsWith("/llm-models"));
  calls.length = 0;
  rowButtonIn(main, "Save").fire("click");
  result.caAsk = confirmText(main);
  rowButtonIn(main, "Cancel").fire("click");
  // "Use as default" on it: nothing about a CA, and what is sent names no CA either (the host keeps the stored one)
  calls.length = 0;
  rowButtonIn(rowOf("lan"), "Models").fire("click"); await settle();
  const lanRow = main.all().find(n => n.attributes["data-model"] === "only");
  rowButtonIn(lanRow, "Use as default").fire("click"); await settle();
  result.caUseAsk = confirmText(lanRow);
  rowButtonIn(lanRow, "Yes, use it").fire("click"); await settle();
  result.caUsePosts = posts();
  rowButtonIn(main, "Stop editing").fire("click");
  result.stopped = [byId("llm-name").value, byId("llm-form-title").textContent, rowButtonIn(main, "Add") ? "Add" : null];
  // (4) the name checked while typed: the offending character named, a fixed name offered
  const typeName = (value) => { byId("llm-name").value = value; byId("llm-name").fire("input"); return byId("llm-name-problem").textContent; };
  result.names = [typeName("my server"), typeName("-x"), typeName("x".repeat(33)), typeName("lm.studio"), typeName("ok_name-1")];
  typeName("my server");
  rowButtonIn(byId("llm-name-problem"), "Use my-server").fire("click");
  result.fixed = [byId("llm-name").value, byId("llm-name-problem").textContent, byId("llm-name").attributes["aria-invalid"] || null];
  // a refused name or a refusal of the CLI: nothing sent / its message inline, every field kept
  calls.length = 0;
  typeName("bad.name"); byId("llm-url").value = "http://192.168.1.9:11434"; byId("llm-kind").value = "ollama";
  for (const id of ["llm-model", "llm-key-secret", "llm-headers", "llm-ca", "llm-vpn"]) byId(id).value = "";
  rowButtonIn(main, "Add").fire("click"); await settle();
  result.badName = [posts().length, byId("llm-url").value, byId("llm-name").value];
  typeName("new1");
  addAnswer = () => ({ __status: 400, __error: "sandbox-ai llm: plain http to 192.168.1.9 needs a local address" });
  rowButtonIn(main, "Add").fire("click"); await settle();
  result.refused = [main.textContent.includes("plain http to 192.168.1.9 needs a local address"), byId("llm-name").value, byId("llm-url").value, byId("llm-kind").value];
  // (3) Test connection: the models of that URL (wizard models --kind --url --json), nothing saved, the form kept
  addAnswer = () => ({ output: "ok" });
  calls.length = 0;
  rowButtonIn(main, "Test connection").fire("click"); await settle();
  result.testCalls = paths();
  result.testPost = posts()[0];
  result.tested = [byId("llm-test-result").textContent, byId("llm-model-pick").children.map(o => o.value), byId("llm-model-pick").hidden,
    byId("llm-form-title").textContent, byId("llm-url").value, byId("llm-name").value];
  // a key and a CA go with the test (named, read on that host); a header secret or a VPN profile cannot, and it says so
  calls.length = 0;
  byId("llm-key-secret").value = "GW_KEY"; byId("llm-ca").value = "/home/you/ca.pem";
  rowButtonIn(main, "Test connection").fire("click"); await settle();
  result.keyed = [posts()[0], byId("llm-test-result").textContent.includes("does not go through a VPN profile")];
  byId("llm-vpn").value = "home";
  rowButtonIn(main, "Test connection").fire("click"); await settle();
  result.partly = byId("llm-test-result").textContent.includes("The test sends no header secret and does not go through a VPN profile");
  byId("llm-key-secret").value = "sk-the-key-itself";
  calls.length = 0;
  rowButtonIn(main, "Test connection").fire("click"); await settle();
  result.keyPasted = [calls.length, main.textContent.includes("A secret's name")];
  byId("llm-key-secret").value = ""; byId("llm-ca").value = ""; byId("llm-vpn").value = "";
  // a test without a URL asks for one; a server that does not answer says so inline, the form kept
  calls.length = 0;
  byId("llm-url").value = "";
  rowButtonIn(main, "Test connection").fire("click"); await settle();
  result.noUrl = [calls.length, main.textContent.includes("Which URL?")];
  byId("llm-url").value = "http://192.168.1.9:11434";
  testAnswer = () => ({ __status: 502, __error: "sandbox-ai wizard on ct1: exit status 1: Cannot reach ollama at 192.168.1.9:11434" });
  rowButtonIn(main, "Test connection").fire("click"); await settle();
  result.testFailed = [byId("llm-test-result").textContent.includes("Cannot reach ollama at 192.168.1.9:11434"),
    byId("llm-url").value, byId("llm-model-pick").hidden, posts().filter(p => p[0].endsWith("/llm")).length];
  testAnswer = () => [];
  rowButtonIn(main, "Test connection").fire("click"); await settle();
  result.testEmpty = byId("llm-test-result").textContent.includes("lists no model");
  // review 5 L4: the key typed here, stored as the secret named before the server is added
  const fresh = () => { rowButtonIn(main, "Stop editing") && rowButtonIn(main, "Stop editing").fire("click");
    for (const id of ["llm-model", "llm-headers", "llm-ca", "llm-vpn"]) byId(id).value = "";
    byId("llm-name").value = "keyed"; byId("llm-name").fire("input"); byId("llm-kind").value = "vllm"; byId("llm-url").value = "https://k.example.org";
    byId("llm-key-secret").value = "K_KEY"; byId("llm-key-value").value = "sk-typed"; byId("llm-replace").checked = false; byId("llm-insecure").checked = false; };
  fresh(); calls.length = 0; addAnswer = () => ({ output: "ok" });
  rowButtonIn(main, "Add").fire("click"); await settle();
  result.keyStored = calls.filter(c => c.method !== "GET").map(c => [c.method, c.path, JSON.parse(c.body)]);
  fresh(); calls.length = 0; addAnswer = () => ({ __status: 502, __error: "sandbox-ai llm on ct1: exit status 1: refused" });
  rowButtonIn(main, "Add").fire("click"); await settle();
  result.keyRemoved = [calls.filter(c => c.method !== "GET").map(c => [c.method, c.path]), main.textContent.includes("The secret K_KEY stored for it was removed again.")];
  fresh(); calls.length = 0; addAnswer = () => ({ output: "ok" });
  let once = true;
  secretAnswer = () => { if (once) { once = false; return { __status: 400, __error: 'K_KEY: a secret of that name exists: its value is replaced: send {"confirm": true}', __confirm: "secret-replace" }; } return { output: "kept" }; };
  rowButtonIn(main, "Add").fire("click"); await settle();
  rowButtonIn(main, "Yes, do it").fire("click"); await settle();
  result.keyReplaced = calls.filter(c => c.method !== "GET").map(c => [c.method, c.path, JSON.parse(c.body)]);
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_llm_page_models_edit_test_and_names(tmp_path):
    """In node: the models of a server as a table (only the columns with values, loaded first then by name, long
    names cut with the whole one in a title, a filter), "Use as default" (llm show's fields saved again with the
    model, --replace asked first) and "Copy NAME:MODEL"; Edit… fills the form from llm show and saves with --replace;
    Test connection saves first (asked) and lists the models and checks, filling the default-model select; the
    Test connection lists the models of that URL without saving anything (wizard models --kind --url --json), and
    fills the default-model select; the name is checked while typed (the offending character, a fixed name); on any
    error every field stays."""
    result = run_driver(tmp_path, LLM_PAGE_DRIVER, "llm_page")
    assert result["columns"] == ["Name", "Loaded", "Type", "Params", "Quant", "Context", "Size", ""]
    long = "a-model-with-a-name-far-longer-than-the-table-shows-q8"
    assert result["order"] == ["qwen3", long, "zeta"], "loaded first, then by name"
    eight, four = result["sizes"]
    assert result["cells"][0] == ["qwen3", "yes", "", "", "", "", eight]
    assert result["cells"][2] == ["zeta", "no", "llm · qwen2", "7B", "Q4_K_M", "32k", four]
    assert result["cut"] == [48, long]
    assert result["filtered"] == [["zeta"], True]
    assert result["defaultMarked"], "the server's default model is named, without Use as default"
    assert result["copied"]
    ask, before = result["useAsk"]
    assert ask.startswith("Make zeta the default model of gw on ct1?") and before == 0
    assert result["usePosts"] == [["/api/hosts/ct1/llm", {"name": "gw", "kind": "vllm", "url": "https://gw.example.org", "model": "zeta",
                                   "api_key_secret": "GW_KEY", "header_secrets": [{"header": "X-Org", "secret": "ORG_KEY"}],
                                   "vpn": "home", "anthropic": True, "replace": True, "confirm": True}]]
    assert result["edit"] == ["gw", "vllm", "https://gw.example.org", "qwen3", "GW_KEY", "X-Org=ORG_KEY", "home", True, True,
                              "Change the server gw", ["", "qwen3", "zeta"], False]
    assert result["picked"] == "zeta"
    ask, before = result["editAsk"]
    assert "Replace the LLM server gw on ct1?" in ask and before == 0
    assert result["editPosts"] == [["/api/hosts/ct1/llm", {"name": "gw", "kind": "vllm", "url": "https://gw.example.org", "model": "zeta",
                                    "api_key_secret": "GW_KEY", "header_secrets": [{"header": "X-Org", "secret": "ORG_KEY"}],
                                    "vpn": "home", "anthropic": True, "translate": "auto", "replace": True, "confirm": True}]]
    assert "It has a CA certificate of its own (lan.pem), which is kept" in result["caNote"]
    assert result["caTest"] == [["/api/hosts/ct1/llm-models", {"status": True, "kind": "openai-compatible",
                                 "url": "https://lan.example.org", "ca_of": "lan"}]], \
        "review 5 M7: the CA it keeps goes with the test"
    assert "CA" not in result["caAsk"] and "Replace the LLM server lan on ct1?" in result["caAsk"]
    assert "CA" not in result["caUseAsk"] and result["caUseAsk"].startswith("Make only the default model of lan on ct1?")
    assert result["caUsePosts"] == [["/api/hosts/ct1/llm", {"name": "lan", "kind": "openai-compatible",
                                     "url": "https://lan.example.org", "model": "only", "replace": True, "confirm": True}]], \
        "no ca in what is sent: llm add --replace keeps the one the host stored"
    assert result["stopped"] == ["", "Add a server", "Add"]
    space, dash, long_name, dot, fine = result["names"]
    assert "a space cannot be in an LLM server's name" in space and "Use my-server" in space
    assert "starts with a letter or a digit, not “-”" in dash and "Use x" in dash
    assert "at most 32 characters" in long_name and f"Use {'x' * 32}" in long_name
    assert "“.” cannot be in an LLM server's name" in dot and "Use lm-studio" in dot
    assert fine == ""
    assert result["fixed"] == ["my-server", "", None]
    assert result["badName"] == [0, "http://192.168.1.9:11434", "bad.name"], "nothing sent, nothing lost"
    assert result["refused"] == [True, "new1", "http://192.168.1.9:11434", "ollama"], "the CLI's message inline, the form kept"
    assert result["testCalls"] == ["POST /api/hosts/ct1/llm-models"], "nothing is saved to test"
    assert result["testPost"] == ["/api/hosts/ct1/llm-models", {"status": True, "kind": "ollama",
                                                                 "url": "http://192.168.1.9:11434"}]
    text, picks, hidden, title, kept, named = result["tested"]
    assert "http://192.168.1.9:11434 answers: 2 model(s) listed." in text and "m1" in text and "m2" in text
    assert picks == ["", "m1", "m2"] and not hidden, "loaded first, as the default-model list"
    assert title == "Add a server" and kept == "http://192.168.1.9:11434" and named == "new1", "the form as it was"
    sent, no_note = result["keyed"]
    assert sent == ["/api/hosts/ct1/llm-models", {"status": True, "kind": "ollama", "url": "http://192.168.1.9:11434",
                                                   "ca": "/home/you/ca.pem", "api_key_secret": "GW_KEY"}]
    assert not no_note, "a key and a CA do go with the test: nothing to warn about"
    assert result["partly"], "a VPN profile does not"
    assert result["keyPasted"] == [0, True], "a pasted key as the secret's name: nothing sent"
    assert result["noUrl"] == [0, True]
    assert result["testFailed"] == [True, "http://192.168.1.9:11434", True, 0], "what it said inline, nothing saved"
    assert result["testEmpty"]
    server = {"name": "keyed", "kind": "vllm", "url": "https://k.example.org", "model": "", "api_key_secret": "K_KEY"}
    assert result["keyStored"] == [["POST", "/api/hosts/ct1/secrets/K_KEY", {"secret": "sk-typed"}],
                                   ["POST", "/api/hosts/ct1/llm", server]], "the key first, then the server"
    assert result["keyRemoved"] == [[["POST", "/api/hosts/ct1/secrets/K_KEY"], ["POST", "/api/hosts/ct1/llm"],
                                     ["DELETE", "/api/hosts/ct1/secrets/K_KEY"]], True]
    assert result["keyReplaced"] == [["POST", "/api/hosts/ct1/secrets/K_KEY", {"secret": "sk-typed"}],
                                     ["POST", "/api/hosts/ct1/secrets/K_KEY", {"secret": "sk-typed", "confirm": True}],
                                     ["POST", "/api/hosts/ct1/llm", server]], "a replaced secret is asked, and kept"


LLM_STATUS_DRIVER = FAKE_DOM + r"""
const byId = (id) => body.all().find(n => n.id === id);
const buttonIn = (node, text) => node.all().find(n => n.tagName === "button" && n.textContent === text);
const MANY = Array.from({ length: 120 }, (_, i) => `model-${String(i).padStart(3, "0")}`);
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "ct1"; state.page = "llm"; state.hosts = [{ name: "local", kind: "local" }, { name: "ct1", kind: "ssh", ssh: "root@ct1", port: 22 }];', context);
  const status = [{ name: "box", kind: "ollama", reachable: true, read_at: "2026-11-09T12:00:00Z", models: 12,
    loaded: [{ name: "qwen2.5-coder:7b", size: 4683087332, memory_bytes: 6000000000, vram_bytes: 5000000000, ram_bytes: 1000000000, context: 8192, expires_at: "2026-11-09T12:05:00Z" }],
    usage: { vram_bytes: 5000000000, ram_bytes: 1000000000 }, not_reported: ["kv_cache", "requests", "totals"] },
    { name: "gpu", kind: "vllm", reachable: true, read_at: "2026-11-09T12:00:01Z", models: 1, loaded: [{ name: "Qwen/Qwen3-Coder-30B", context: 65536 }],
      usage: { kv_cache_percent: 12.5, requests_running: 2, requests_waiting: 1 }, not_reported: ["memory", "totals"] },
    { name: "cpp", kind: "llamacpp", reachable: false, error: "timed out", models: null, loaded: null, usage: {}, not_reported: ["loaded", "memory", "kv_cache", "requests", "totals"] }];
  let modelsAnswer = (sent) => ({ models: [{ name: "m1", loaded: true, size: 4683087332 }], status: status[0] });
  answer = (method, path, sent) => {
    if (method === "GET" && path.endsWith("/llm")) return [{ name: "box", kind: "ollama", url: "http://192.168.1.9:11434" }, { name: "gpu", kind: "vllm", url: "http://100.64.0.7:8000" }, { name: "cpp", kind: "llamacpp", url: "http://10.0.0.5:8080" }];
    if (path.endsWith("/llm-status")) return status;
    if (path.endsWith("/llm/box/status")) return [status[0]];
    if (path.endsWith("/llm-models")) return modelsAnswer(JSON.parse(sent));
    if (path.endsWith("/llm/gpu/models")) return MANY.map((name, i) => ({ name, size: 1000000000 + i, loaded: i === 7 }));
    if (path.endsWith("/starts") || path.endsWith("/presets") || path.endsWith("/vpn") || path.endsWith("/mcp") || path.endsWith("/secrets")) return [];
    return { output: "ok" };
  };
  await vm.runInContext("pages.llm(__main)", context); await settle();
  const box = byId("llm-status");
  result.lines = box.children.map(n => n.textContent);
  result.titles = box.children.map(n => n.attributes.title || "");
  result.background = calls.filter(c => c.path.endsWith("/llm-status")).map(c => c.headers["X-Background"]);
  // Test connection: the models and what the server has loaded and uses now
  calls.length = 0;
  for (const id of ["llm-key-secret", "llm-key-value", "llm-headers", "llm-ca", "llm-vpn", "llm-name", "llm-model"]) byId(id).value = "";
  byId("llm-kind").value = "ollama"; byId("llm-url").value = "http://192.168.1.9:11434";
  buttonIn(main, "Test connection").fire("click"); await settle();
  result.testSent = calls.filter(c => c.path.endsWith("/llm-models")).map(c => JSON.parse(c.body));
  result.testNow = (byId("llm-test-status") || { textContent: null }).textContent;
  // a host whose sandbox-ai does not know --status yet: asked again without it, the models shown
  calls.length = 0;
  modelsAnswer = (sent) => (sent.status ? { __status: 409, __error: "too old", __code: "host-too-old", __params: { host: "ct1", version: "0.1.78", what: "wizard models --status" } }
    : [{ name: "m1", loaded: true }]);
  buttonIn(main, "Test connection").fire("click"); await settle();
  result.olderSent = calls.filter(c => c.path.endsWith("/llm-models")).map(c => JSON.parse(c.body).status || false);
  result.olderText = byId("llm-test-result").textContent;
  result.olderNow = byId("llm-test-status") ? "shown" : "none";
  // a start with --llm: its row says so and LLM status opens a card with that server's status
  const row = vm.runInContext('startRow({ host: "ct1", name: "api", agent: "codex", kind: "session", state: "running", keep: true, workspace: "/srv/w", mcp: [], llm: "box:qwen2.5-coder:7b", directory: "/x" }, [], __main, [])', context);
  main.append(row);
  result.rowNote = row.textContent.includes("LLM: box:qwen2.5-coder:7b");
  calls.length = 0;
  buttonIn(row, "LLM status").fire("click"); await settle();
  const card = byId("llm-status-card");
  result.card = [card.children[0].textContent, card.textContent.includes("loaded: qwen2.5-coder:7b (6.0 GB in memory: VRAM 5.0 GB, RAM 1.0 GB; context 8192)"),
    calls.map(c => [c.path, c.headers["X-Background"] || null])];
  const plain = vm.runInContext('startRow({ host: "ct1", name: "web", agent: "codex", kind: "session", state: "running", keep: true, workspace: "/srv/w", mcp: [], llm: "--evil", directory: "/x" }, [], __main, [])', context);
  result.noButton = !buttonIn(plain, "LLM status") && !plain.textContent.includes("LLM:");
  // the model of a new start: every model of a server (120), with its size, and a filter
  vm.runInContext('state.page = "starts"; state.startsHost = "ct1";', context);
  clear_ = vm.runInContext("clear", context); clear_(main);
  await vm.runInContext("pages.starts(__main)", context); await settle();
  byId("agent").value = "codex"; byId("agent").fire("change"); await settle();
  const select = byId("start-model");
  const options = select.children.filter(o => o.value.startsWith("gpu:"));
  result.many = [options.length, options[7].textContent, byId("start-model-filter").hidden];
  byId("start-model-filter").value = "MODEL-11"; byId("start-model-filter").fire("input");
  result.filtered = select.children.filter(o => o.value.startsWith("gpu:") && !o.hidden).map(o => o.value);
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_llm_status_on_the_llm_page_the_test_and_a_start(tmp_path):
    """In node: the LLM page has a line per server with what it has loaded (sizes, VRAM/RAM) and uses now (KV cache,
    requests), read as a poll of the page's own; Test connection asks with --status and shows it, and a host too old
    for it is asked again without; a start with --llm says so and LLM status opens a card with that server's status;
    the model of a new start offers every model (120), with sizes, and a filter."""
    result = run_driver(tmp_path, LLM_STATUS_DRIVER, "llm_status")
    assert result["lines"] == [
        "box: loaded: qwen2.5-coder:7b (6.0 GB in memory: VRAM 5.0 GB, RAM 1.0 GB; context 8192) · VRAM 5.0 GB · "
        "RAM 1.0 GB · not reported: KV cache, requests",
        "gpu: loaded: Qwen/Qwen3-Coder-30B (context 65536) · KV cache 12.5 % · requests: 2 running, 1 waiting · "
        "not reported: VRAM/RAM use",
        "cpp: not reachable: timed out"]
    assert "unloaded at 2026-11-09T12:05:00Z" in result["titles"][0] and "read at 12:00:00 (UTC)" in result["titles"][0]
    assert "Not reported by its API: VRAM/RAM use, the host's total RAM/VRAM" in result["titles"][1]
    assert result["background"] == ["1"], "a poll of the page's own, not the user's activity"
    assert result["testSent"] == [{"status": True, "kind": "ollama", "url": "http://192.168.1.9:11434"}]
    assert result["testNow"].startswith("Now: loaded: qwen2.5-coder:7b (6.0 GB in memory")
    assert result["olderSent"] == [True, False] and "1 model(s) listed" in result["olderText"]
    assert result["olderNow"] == "none"
    assert result["rowNote"]
    title, shown, asked = result["card"]
    assert title == "LLM server box:qwen2.5-coder:7b of api on ct1" and shown
    assert asked == [["/api/hosts/ct1/llm/box/status", "1"]]
    assert result["noButton"], "what is not --llm NAME[:MODEL] is not offered"
    count, label, hidden = result["many"]
    assert count == 120 and label == "gpu:model-007  (loaded, 1.0 GB)" and hidden is False
    assert result["filtered"] == ["gpu:model-110", "gpu:model-111", "gpu:model-112", "gpu:model-113",
                                  "gpu:model-114", "gpu:model-115", "gpu:model-116", "gpu:model-117",
                                  "gpu:model-118", "gpu:model-119"]


def test_name_style_is_a_default_that_lowers_nothing(logged_in):
    """How starts without --name are named (codename or project, agent_sandbox.NAME_STYLES): set and unset without a
    question and without reading the host's defaults first; any other value is refused before it reaches a host."""
    assert w.NAME_STYLES == w.module("agent_sandbox").NAME_STYLES
    status, out = logged_in("POST", "/api/hosts/ct1/defaults", {"key": "name_style", "value": "project"})
    assert status == 200, out
    assert logged_in.runner.calls == [("ct1", ["defaults", "set", "name_style", '"project"'])]
    status, out = logged_in("POST", "/api/hosts/ct1/defaults", {"key": "name_style", "value": "monkey"})
    assert status == 400 and "name_style is codename or project" in out["error"]
    status, out = logged_in("POST", "/api/hosts/ct1/defaults", {"key": "name_style", "value": None})
    assert status == 200 and logged_in.runner.calls[-1] == ("ct1", ["defaults", "unset", "name_style"])
    assert len(logged_in.runner.calls) == 2
    assert any(test(["defaults", "set", "name_style", '"project"']) for _, _, test in w.NEWER), "an older host says so"
    script = (WEB / "app.js").read_text()
    assert '["name_style", N_(' in script and 't("empty: a codename like brisk-otter-lantern")' in script



def test_agent_intro_is_a_default_that_lowers_nothing(logged_in):
    """Whether a start tells its agent what its sandbox has (/sandbox/session/INTRO.md, todos.txt board 6): true or
    false, set and unset without a question (it opens and closes nothing); anything else refused before a host."""
    status, out = logged_in("POST", "/api/hosts/ct1/defaults", {"key": "agent_intro", "value": False})
    assert status == 200, out
    assert logged_in.runner.calls == [("ct1", ["defaults", "set", "agent_intro", "false"])]
    status, out = logged_in("POST", "/api/hosts/ct1/defaults", {"key": "agent_intro", "value": "no"})
    assert status == 400 and "agent_intro is true or false" in out["error"]
    status, out = logged_in("POST", "/api/hosts/ct1/defaults", {"key": "agent_intro", "value": None})
    assert status == 200 and logged_in.runner.calls[-1] == ("ct1", ["defaults", "unset", "agent_intro"])
    assert any(test(["defaults", "set", "agent_intro", "false"]) for _, _, test in w.NEWER), "an older host says so"


def test_redact_activity_is_a_default_that_lowers_nothing(logged_in):
    """Whether the records of a start are redacted (user 2026-12-10; off by default): true, or unset, without a question
    (redacting protects; the default shows what the agent sent); anything else is refused before a host; an older host
    is told to update."""
    status, out = logged_in("POST", "/api/hosts/ct1/defaults", {"key": "redact_activity", "value": True})
    assert status == 200, out
    assert logged_in.runner.calls == [("ct1", ["defaults", "set", "redact_activity", "true"])]
    status, out = logged_in("POST", "/api/hosts/ct1/defaults", {"key": "redact_activity", "value": "yes"})
    assert status == 400 and "redact_activity is true or false" in out["error"]
    status, out = logged_in("POST", "/api/hosts/ct1/defaults", {"key": "redact_activity", "value": None})
    assert status == 200 and logged_in.runner.calls[-1] == ("ct1", ["defaults", "unset", "redact_activity"])
    assert any(test(["defaults", "set", "redact_activity", "true"]) for _, _, test in w.NEWER), "an older host says so"
    assert "redact_activity" in w.DEFAULT_KEYS and w.REDACT_ACTIVITY_SINCE == (0, 2, 76)
    script = (WEB / "app.js").read_text()
    assert 'save("redact_activity", on ? true : null)' in script and 'id: "redact-activity"' in script


REDACT_DRIVER = FAKE_DOM + r"""
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c" }; state.host = "ct1";', context);
  answer = (method, path) => (method === "GET" && path.endsWith("/defaults") ? { values: { redact_activity: true }, canary_categories: [] } : { output: "ok" });
  vm.runInContext('state.page = "settings";', context);
  await vm.runInContext("pages.settings(__main)", context); await settle();
  const box = document.getElementById("redact-activity");
  calls.length = 0;
  box.checked = false; box.fire("change"); await settle();
  box.checked = true; box.fire("change"); await settle();
  result.saved = calls.filter(c => c.method === "POST").map(c => JSON.parse(c.body));
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_web_settings_switch_saves_redact_activity(tmp_path):
    """Defaults: Redact the activity records saves the host's setting (true, or unset), without a question."""
    result = run_driver(tmp_path, REDACT_DRIVER, "redact")
    assert result["saved"] == [{"key": "redact_activity", "value": None}, {"key": "redact_activity", "value": True}]


def test_usage_limits_is_a_default_that_lowers_nothing_and_is_checked_before_a_host(logged_in):
    """The limits an account or key has left (0.2.77): the object is checked by the launcher's own check before it reaches a
    host, saved without a question (it reads and asks, it opens nothing), and an older host is told to update."""
    value = {"warn": 90, "poll": ["orr"], "subscription": {"claude": True}}
    status, out = logged_in("POST", "/api/hosts/ct1/defaults", {"key": "usage_limits", "value": value})
    assert status == 200, out
    assert logged_in.runner.calls == [("ct1", ["defaults", "set", "usage_limits", json.dumps(value)])]
    for bad in ({"warn": 500}, {"nothing": 1}, "yes", {"subscription": {"gemini": True}}, {"poll": [1]}):
        status, out = logged_in("POST", "/api/hosts/ct1/defaults", {"key": "usage_limits", "value": bad})
        assert status == 400 and "usage_limits" in out["error"], bad
    status, out = logged_in("POST", "/api/hosts/ct1/defaults", {"key": "usage_limits", "value": None})
    assert status == 200 and logged_in.runner.calls[-1] == ("ct1", ["defaults", "unset", "usage_limits"])
    assert any(test(["defaults", "set", "usage_limits", "{}"]) for _, _, test in w.NEWER) and w.USAGE_LIMITS_SINCE == (0, 2, 77)
    # ("show": the share used instead of what is left, 0.2.83: an older host refuses the key, so it is told to update)
    status, out = logged_in("POST", "/api/hosts/ct1/defaults", {"key": "usage_limits", "value": {"show": "used"}})
    assert status == 200 and logged_in.runner.calls[-1] == ("ct1", ["defaults", "set", "usage_limits", '{"show": "used"}'])
    assert [since for since, _, test in w.NEWER if test(["defaults", "set", "usage_limits", '{"show": "used"}'])][0] == (0, 2, 83)
    status, out = logged_in("POST", "/api/hosts/ct1/defaults", {"key": "usage_limits", "value": {"show": "both"}})
    assert status == 400 and "show is" in out["error"]


USAGE_DRIVER = FAKE_DOM + r"""
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c" }; state.host = "ct1";', context);
  answer = (method, path) => (method === "GET" && path.endsWith("/defaults") ? { values: { usage_limits: { warn: 90, poll: ["orr"] } }, canary_categories: [] } : { output: "ok" });
  vm.runInContext('state.page = "settings";', context);
  await vm.runInContext("pages.settings(__main)", context); await settle();
  result.shown = [String(document.getElementById("usage-limits-warn").value), document.getElementById("usage-limits-poll").value];
  calls.length = 0;
  const claude = document.getElementById("usage-limits-claude"), passive = document.getElementById("usage-limits-passive");
  claude.checked = true; claude.fire("change"); await settle();
  passive.checked = false; passive.fire("change"); await settle();
  const warn = document.getElementById("usage-limits-warn");
  warn.value = "80"; warn.fire("change"); await settle();
  warn.value = "500"; warn.fire("change"); await settle();  // (out of range: not sent)
  const used = document.getElementById("usage-limits-used");
  result.used = !!used.checked;
  used.checked = true; used.fire("change"); await settle();
  result.saved = calls.filter(c => c.method === "POST").map(c => JSON.parse(c.body));
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_web_settings_card_saves_usage_limits_as_what_differs_from_the_defaults(tmp_path):
    result = run_driver(tmp_path, USAGE_DRIVER, "usage")
    assert result["shown"] == ["90", "orr"]
    assert result["saved"] == [
        {"key": "usage_limits", "value": {"warn": 90, "poll": ["orr"], "subscription": {"claude": True, "codex": False}}},
        {"key": "usage_limits", "value": {"passive": False, "warn": 90, "poll": ["orr"],
                                          "subscription": {"claude": True, "codex": False}}},
        {"key": "usage_limits", "value": {"passive": False, "poll": ["orr"],
                                          "subscription": {"claude": True, "codex": False}}},
        {"key": "usage_limits", "value": {"passive": False, "show": "used", "poll": ["orr"],
                                          "subscription": {"claude": True, "codex": False}}}]
    assert result["used"] is False  # (what is left: the default)


def test_your_privacy_rules_folder_is_a_default_an_older_host_says_it_does_not_know(logged_in):
    """privacy_rules: set as the path given (that host checks every rule file); removing it is asked first (see the
    lowering cases); a host older than 0.2.21 is told to update, as is privacy-check --text."""
    status, out = logged_in("POST", "/api/hosts/ct1/defaults", {"key": "privacy_rules", "value": "/home/u/not-public"})
    assert status == 200, out
    assert logged_in.runner.calls[-1] == ("ct1", ["defaults", "set", "privacy_rules", '"/home/u/not-public"'])
    status, out = logged_in("POST", "/api/hosts/ct1/defaults", {"key": "privacy_rules", "value": 7})
    assert status == 400 and "privacy_rules is the absolute path" in out["error"]
    gate = [entry for entry in w.NEWER if entry[2](["defaults", "set", "privacy_rules", '"/x"'])]
    assert gate and gate[0][0] == (0, 2, 21)
    assert any(test(["privacy-check", "--text", "-"]) for _, _, test in w.NEWER)
    assert not any(test(["privacy-check", "/work"]) for since, _, test in w.NEWER if since == (0, 2, 21))

# -- the names of a host's secrets and VPN profiles offered where a field takes one (offerNames: a <datalist>) --

NAMES_DRIVER = FAKE_DOM + r"""
const byId = (id) => document.getElementById(id);
const offered = (id) => { const input = byId(id); const list = input && byId(input.getAttribute("list"));
  return list ? [list.id, list.children.map(o => o.value)] : null; };
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c" }; state.hosts = [{ name: "local", kind: "local" }, { name: "ct1", kind: "ssh", ssh: "root@ct1", port: 22 }];', context);
  const lists = {
    local: { secrets: [{ name: "VPN_HOME", store: "keyring" }, { name: "TS_KEY", store: "file" }, { name: "bad name", store: "file" }],
             vpn: [{ profile: "home", type: "wireguard" }, { profile: "tor", type: "tor" }] },
    // an older host: no vpn list --json (the request fails), its secrets all the same
    ct1: { secrets: [{ name: "REMOTE_KEY", store: "file" }], vpn: new Error("sandbox-ai vpn list: unknown option --json") },
  };
  answer = (method, path, sent) => {
    const m = /^\/api\/hosts\/([^/]+)\/(secrets|vpn)$/.exec(path);
    if (method === "GET" && m) return lists[m[1]][m[2]];
    if (method === "GET") return [];
    return { output: "ok" };
  };
  vm.runInContext('state.host = "local"; state.page = "vpn";', context);
  await vm.runInContext("pages.vpn(__main)", context); await settle();
  result.vpnLocal = [offered("vpn-secret"), offered("vpn-bridge-secret"), byId("vpn-secret").getAttribute("autocomplete")];
  // a name the host lacks is typed and sent as it is (the human decides)
  calls.length = 0;
  byId("vpn-name").value = "work"; byId("vpn-kind").value = "openvpn"; byId("vpn-kind").fire("change");
  byId("vpn-file").value = "/etc/work.ovpn"; byId("vpn-secret").value = "NEW_ONE";
  main.all().find(n => n.tagName === "button" && n.textContent === "Add profile").fire("click"); await settle();
  result.typed = calls.filter(c => c.method === "POST").map(c => [c.path, JSON.parse(c.body)]);
  // the LLM page of another host: its secrets for the key, no VPN profiles (it cannot list them): typed in
  calls.length = 0;
  vm.runInContext('state.host = "ct1"; state.page = "llm";', context);
  await vm.runInContext("pages.llm(__main)", context); await settle();
  result.llmRemote = [offered("llm-key-secret"), offered("llm-vpn")];
  // MCP servers of this machine: its VPN profiles for mcp add --vpn
  vm.runInContext('state.host = "local"; state.page = "mcp";', context);
  await vm.runInContext("pages.mcp(__main)", context); await settle();
  result.mcpLocal = offered("mcp-add-vpn");
  // the list is read again when a page draws such a field (a profile added meanwhile shows)
  lists.local.vpn.push({ profile: "added", type: "tailscale" });
  vm.runInContext('state.page = "vpn";', context);
  await vm.runInContext("pages.vpn(__main)", context); await settle();
  await vm.runInContext("pages.mcp(__main)", context); await settle();
  result.mcpAgain = offered("mcp-add-vpn");
  result.asked = calls.filter(c => /\/(secrets|vpn)/.test(c.path)).map(c => [c.method, c.path]);
  result.datalists = body.all().filter(n => n.tagName === "datalist").map(n => n.id).sort();
  console.log(JSON.stringify(result));
})().catch((e) => { console.error(e && e.stack || e); process.exit(1); });
"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_fields_for_a_secrets_or_vpn_profiles_name_offer_the_hosts_names(tmp_path):
    """Where a page takes the NAME of a secret or of a VPN profile, the host's names are offered (a datalist filled
    from GET /secrets, names only, and GET /vpn), one list per kind and host; a name it lacks is typed and sent as it
    is; a host that cannot list them leaves the field typed in; the list is read again when a page draws a field."""
    result = run_driver(tmp_path, NAMES_DRIVER, "names")
    assert result["vpnLocal"] == [["names-secret-local", ["TS_KEY", "VPN_HOME"]],
                                  ["names-secret-local", ["TS_KEY", "VPN_HOME"]], "off"], "valid names only, sorted"
    assert result["typed"] == [["/api/hosts/local/vpn", {"name": "work", "kind": "openvpn", "file": "/etc/work.ovpn",
                                                          "secret": "NEW_ONE"}]]
    assert result["llmRemote"] == [["names-secret-ct1", ["REMOTE_KEY"]], ["names-vpn-ct1", []]], \
        "that host's names, never this machine's; none it cannot list"
    assert result["mcpLocal"] == ["names-vpn-local", ["home", "tor"]]
    assert result["mcpAgain"] == ["names-vpn-local", ["added", "home", "tor"]]
    assert all(method == "GET" and re.fullmatch(r"/api/hosts/(local|ct1)/(secrets|vpn)", path)
               for method, path in result["asked"]), "names only: no secret is ever asked for by its name"
    assert result["datalists"] == ["names-secret-ct1", "names-secret-local", "names-vpn-ct1", "names-vpn-local"]
