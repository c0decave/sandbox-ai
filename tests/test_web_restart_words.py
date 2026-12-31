"""The restart a host names as words (live_refusal's "restart") and the page's request for it (live round 7, H1, H2:
"Restart with it" sent what the service refused; an MCP server for a running start on macOS ended in a line to copy).
Each chain runs through the real ends: the launcher's own refusal (its main with --json), the service's real route,
the page's own JavaScript (restartRequest, the card's buttons), and the service's route again with exactly the body
the page built - what the host is then asked to run is the restart the launcher named."""
import ast
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

import pytest

from test_mcp import isolated, live, m, mcp_key, trusted_mcp_key  # noqa: F401 (the launcher's side: a running start)
from test_web import FAKE_DOM, FAST, FakeRunner, logged_in, run_driver, w  # noqa: F401

ROOT = Path(__file__).resolve().parents[1]
SANDBOX = ROOT / "sandbox"
NODE = pytest.mark.skipif(not shutil.which("node"), reason="needs node")
APP = (SANDBOX / "web" / "app.js").read_text()


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setattr(w, "SCRYPT", FAST)
    return tmp_path


def page_request(tmp_path, words, host="ct1"):
    """What the page sends for the restart WORDS: restartRequest's {name, path, body}, from app.js itself."""
    driver = FAKE_DOM + ("\nconsole.log(JSON.stringify(vm.runInContext('restartRequest(%s, %s)', context)));\n"
                         % (json.dumps(json.dumps(host))[1:-1], json.dumps(json.dumps(words))[1:-1].replace("'", "\\'")))
    return run_driver(tmp_path, driver, "restart-request")


def host_argv(logged_in, request):
    """The service's real route given the page's REQUEST: (status, answer, what the host was asked to run)."""
    before = len(logged_in.runner.calls)
    status, out = logged_in("POST", request["path"], request["body"])
    ran = [args for _, args in logged_in.runner.calls[before:] if args[:1] in (["resume"], ["mcp"])
           and "--restart" in args]
    return status, out, ran


def plan_argv(logged_in, request):
    """The fix plan the page reads before that resume (fixBeforeResume: the same body without its answers, POST
    .../fix-plan), through the service's real route: what the host was asked, as words."""
    assert "for (const key of [\"confirm\", \"again\", \"take_kept\"]) delete asked[key];" in APP
    logged_in.runner.answers[("resume",)] = (0, json.dumps({"fixes": []}), "")
    try:
        body = {key: value for key, value in request["body"].items() if key not in ("confirm", "again", "take_kept")}
        status, out = logged_in("POST", request["path"][:-len("/resume")] + "/fix-plan", body)
    finally:
        del logged_in.runner.answers[("resume",)]
    assert status == 200, f"the service refused the page's fix plan for {request}: {out}"
    return as_words([word for word in logged_in.runner.calls[-1][1]])


def as_words(argv):
    """The host's ARGV as the launcher's restart words: --OPTION=VALUE split, the answers' --json left out, the name
    where the launcher has it."""
    flat = []
    for word in argv:
        flat += word.split("=", 1) if word.startswith("--") and "=" in word else [word]
    flat = [word for word in flat if word != "--json"]
    plan = [word for word in flat if word == "--fix-plan"]
    flat = [word for word in flat if word != "--fix-plan"]
    if flat[0] == "resume":  # (resume --restart OPTIONS NAME there; resume NAME --restart OPTIONS as words)
        return ["resume", flat[-1], *flat[1:-1], *plan]
    return flat


# --- the launcher's own words, each through the page and the service -------------------------------------------------

def launcher_words():
    """Every form of restart words the launcher's own builders give (the modules' real functions)."""
    load = w.module
    browser, change, secret_env = load("browser_live"), load("mcp_change"), load("secret_env_live")
    agents, tor = load("agents_live"), "torbrowser"
    found = {
        "browser": browser.restart_words("web", browser.words("chromium", "both", "kept")),
        "tor browser": browser.restart_words("web", ["--vpn", "tor", *browser.words(tor, "agent", None, "safest")]),
        "browser on podman": browser.restart_words("web", ["--backend", "podman", *browser.words("firefox")]),
        "mcp limits and mounts": change.restart_words("web", change.words("demo", "memory=2g", ["/work=exchange"])),
        "variable": secret_env.restart_words({"name": "web"}, "TOKEN=gh-token"),
        "companion": agents.agent_words(ValueError("x"), {"name": "web", "state": "running"}, "codex")[2],
        "helper": agents.agent_words(ValueError("x"), {"name": "web", "state": "running"}, "codex", way="helper")[2],
        "folder": ["resume", "web", "--restart", "--workspace", "/srv/other project"],
        "read-only folder": ["resume", "web", "--restart", "--workspace", "/srv/other project",
                             "--workspace-read-only", "/srv/other project"],
        "kit": ["resume", "web", "--restart", "--kit", "demo"],
        "server": ["resume", "web", "--restart", "--mcp", "demo"],
        "macOS server": ["mcp", "attach", "demo", "web", "--restart"],
        "macOS helper": ["resume", "web", "--restart", "--helper", "claude"],
        "plain": ["resume", "web", "--restart"],
        "without an agent": ["resume", "web", "--restart", "--drop-option", "with=codex"],
        # (login give --setup-token to a start whose proxy cannot give it: its restart with the token - a flag)
        "setup token": ["resume", "web", "--restart", "--auth-setup-token"],
    }
    return {key: [str(word) for word in words] for key, words in found.items() if words}


@NODE
def test_every_restart_the_launcher_names_is_done_by_the_page_and_taken_by_the_service(logged_in, tmp_path):
    for what, words in launcher_words().items():
        request = page_request(tmp_path, words)
        assert request, f"{what}: the page has no request for {words}"
        status, out, ran = host_argv(logged_in, request)
        assert status == 200, f"{what}: the service refused what the page sends for {words}: {out}"
        assert [as_words(argv) for argv in ran] == [words], (what, ran)
        if request["path"].endswith("/resume"):  # (what it lacks is read first, with the same body: fixBeforeResume)
            assert plan_argv(logged_in, request) == [*words, "--fix-plan"], what


# --- nothing the launcher names is unknown to the service: read from the sources ------------------------------------

BUILDERS = {"browser_live.py": "words", "mcp_change.py": "words"}  # (the functions whose options a restart takes)
WEB_OWN = {"webui_01_users_pages_checks.py", "webui_02_api_changes_secrets_llm.py",
           "webui_03_api_settings_presets_images.py", "webui_04_api_starts_agents.py",
           "webui_05_server_handler_cli.py", "update_all.py"}  # (the service's own argv, a restart of every start)


def named_options():
    """{option: where} of every option in a list the launcher's sources build as restart words (["resume", NAME,
    "--restart", "--option", ...]), and of the option builders those lists splice in (BUILDERS)."""
    found = {}
    for path in sorted(SANDBOX.glob("*.py")):
        if path.name in WEB_OWN:
            continue
        tree = ast.parse(path.read_text())
        for node in ast.walk(tree):
            if isinstance(node, ast.List):
                words = [e.value if isinstance(e, ast.Constant) else None for e in node.elts]
                if words[:1] == ["resume"] and "--restart" in words:
                    after = node.elts[words.index("--restart") + 1:]
                    for element in after:
                        for inner in ast.walk(element):
                            if isinstance(inner, ast.Constant) and isinstance(inner.value, str) \
                                    and re.fullmatch(r"--[a-z][a-z-]+", inner.value):
                                found.setdefault(inner.value, f"{path.name}:{node.lineno}")
            if isinstance(node, ast.FunctionDef) and BUILDERS.get(path.name) == node.name:
                for inner in ast.walk(node):
                    if isinstance(inner, ast.Constant) and isinstance(inner.value, str) \
                            and re.fullmatch(r"--[a-z][a-z-]+", inner.value):
                        found.setdefault(inner.value, f"{path.name}:{inner.lineno}")
    return found


def test_every_option_the_launchers_restart_words_name_is_one_the_service_takes():
    named = named_options()
    assert {"--workspace", "--mcp", "--browser", "--helper", "--with", "--kit", "--secret-env"} <= set(named), named
    # (--mode: the words of a refusal's text only - mode_way_out - never a "restart" of live_refusal)
    unknown = {option: where for option, where in named.items() if option not in w.RESTART_WITH and option != "--mode"}
    assert not unknown, f"restart words the service's restart_with refuses (webui RESTART_WITH): {unknown}"


def test_every_restart_with_of_the_page_is_one_the_service_takes():
    """Each restart_with the page builds: the pairs of restartRequest (the launcher's words), or options named right
    there - every one of them in the service's RESTART_WITH."""
    code = "\n".join(line for line in APP.splitlines() if not line.lstrip().startswith("//"))
    sent = re.findall(r"restart_with: ([^}]+?)(?:,| })", code)
    assert len(sent) >= 4, sent
    give = re.search(r"const GIVE_OPTIONS = \{([^}]+)\}", APP)
    options = set(re.findall(r'"(--[a-z-]+)"', give[1]))
    for text in sent:
        literal = re.findall(r'\[\["(--[a-z-]+)"', text)
        assert literal or text.strip() in ("pairs", "[[GIVE_OPTIONS[kind]", "[[GIVE_OPTIONS[kind], what]]"), text
        options |= set(literal)
    assert options and options <= set(w.RESTART_WITH), options - set(w.RESTART_WITH)
    # (one place turns restart words into a request: no card splits them on its own again)
    assert APP.count("r.restart.slice(") == 0 and APP.count("restartRequest(host, ") >= 2


# --- the two chains of the live round, end to end --------------------------------------------------------------------

def card_driver(answers, steps):
    """The start's card of the page (resourcesCard) with the service's ANSWERS ({"METHOD path": answer}), STEPS run
    in it; prints {"posts": [[path, body]], "text": the page's text, "buttons": [...]}."""
    return FAKE_DOM + r"""
const posts = () => calls.filter(c => c.method !== "GET").map(c => [c.path, JSON.parse(c.body)]);
const ANSWERS = %s;
(async () => {
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "ct1"; state.page = "logs"; state.hosts = [{ name: "ct1", kind: "ssh", ssh: "root@ct1", port: 22 }];', context);
  answer = (method, path) => {
    const key = `${method} ${path}`;
    if (Object.prototype.hasOwnProperty.call(ANSWERS, key)) return ANSWERS[key];
    if (path === "/api/hosts/ct1/starts") return [{ name: "web", id: "web-1", kind: "session", state: "running", directory: "/d" }];
    if (path === "/api/hosts/ct1/mcp") return [{ name: "demo" }];
    if (method === "GET") return path.includes("/limits/") ? {} : [];
    return { output: "done" };
  };
  vm.runInContext('resourcesCard(__main, { name: "web", id: "web-1", host: "ct1", state: "running", kind: "session", directory: "/d", keep: true })', context);
  await settle();
  const card = document.getElementById("resources-card");
  const click = async (text) => { const b = body.all().find(n => n.tagName === "button" && n.textContent === text && !n.hidden); if (!b) throw new Error(`no button ${text}: ` + body.all().filter(n => n.tagName === "button").map(n => n.textContent).join(" | ")); b.fire("click"); await settle(); };
  %s
  console.log(JSON.stringify({ posts: posts(), lists: calls.filter(c => c.method === "GET" && /\/workspaces\/web$/.test(c.path)).length, text: body.textContent, buttons: body.all().filter(n => n.tagName === "button" && !n.hidden).map(n => n.textContent) }));
})().catch(e => { console.error(e.stack); process.exit(1); });
""" % (json.dumps(answers), steps)


def as_fetch(status, out):
    """The service's answer (STATUS, OUT) as the page's fetch gets it (the driver's fake of it)."""
    if status == 200:
        return out
    return {"__status": status, "__error": out.get("error"), "__code": out.get("code"), "__params": out.get("params"),
            "__confirm": out.get("confirm")}


def mac_folder_refusal(tmp_path, monkeypatch, capsys, logged_in, read_only):
    """The launcher's own refusal of `workspace add web FOLDER [--ro] --json` on a podman machine run, given to the
    service's FakeRunner as that host's answer: (folder, the refusal as JSON)."""
    ws = w.module("workspaces")
    launcher, net = ws.module("agent_sandbox"), ws.module("net")
    folder = tmp_path / "other project"
    folder.mkdir(exist_ok=True)
    record = {"run": "web", "backend": "podman", "session": "web", "directory": str(tmp_path / "run"),
              "workspace_checks": {"workspaces": [], "trees": [], "held": []}}
    monkeypatch.setattr(launcher, "machine_record", lambda r: True)
    monkeypatch.setattr(launcher, "check_planted", lambda *a, **k: None)
    monkeypatch.setattr(net, "running", lambda: [record])
    monkeypatch.setattr(net, "choose", lambda runs, run, command=None: record)
    monkeypatch.setattr(ws, "session_of", lambda r: "web")
    lines = []
    assert ws.main(["add", "web", str(folder), *(["--ro"] if read_only else []), "--json"], out=lines.append) == 1
    said = capsys.readouterr().err
    logged_in.runner.answers[("workspace", "add")] = (1, lines[-1] + "\n", said)
    return folder, json.loads(lines[-1])


@pytest.mark.parametrize("read_only", [True, False])
def test_the_launchers_restart_of_a_folder_keeps_it_read_only(logged_in, tmp_path, monkeypatch, capsys, read_only):
    """r8 C8-1: `workspace add RUN DIR --ro` that only a restart takes named a restart with DIR writable."""
    folder, refusal = mac_folder_refusal(tmp_path, monkeypatch, capsys, logged_in, read_only)
    assert refusal["code"] == "restart", refusal
    assert refusal["restart"] == ["resume", "web", "--restart", "--workspace", str(folder),
                                  *(["--workspace-read-only", str(folder)] if read_only else [])], refusal


def test_the_launcher_mounts_a_folder_named_read_only_so(tmp_path):
    """--workspace-read-only DIR (what a restart of `workspace add --ro` names): that folder read-only, the others
    as they were; one that names no workspace of the start changes nothing."""
    launcher = w.module("workspaces").module("agent_sandbox")
    first, second, third = (tmp_path / name for name in ("a", "b", "c"))
    a = launcher.parse_args(["claude", "--workspace", str(first), "--workspace", str(second), "--workspace",
                             str(third), "--workspace-read-only", str(second), "--workspace-read-only",
                             str(tmp_path / "gone")])
    assert [launcher.workspace_mode(a, index) for index in range(3)] == ["rw", "ro", "rw"]
    # (live on the Mac, r8: the agent's intro and the --dry-run plan said "read-write" for it - they say its mode)
    for folder in (first, second, third):
        folder.mkdir()
    assert [f["mode"] for f in launcher.load_intro_module().resources(a, launcher)["folders"][:3]] == ["rw", "ro", "rw"]
    env = {**os.environ, **{name: str(tmp_path / name.lower()) for name in ("XDG_STATE_HOME", "XDG_CONFIG_HOME",
                                                                            "XDG_CACHE_HOME")}}
    done = subprocess.run([sys.executable, str(ROOT / "sandbox" / "agent_sandbox.py"), "claude", "--dry-run",
                           "--no-config", "--workspace", str(first), "--workspace", str(second), "--workspace",
                           str(third), "--workspace-read-only", str(second)], capture_output=True, text=True, env=env,
                          timeout=120)
    plan = json.loads(done.stdout[done.stdout.index("{"):]) if "{" in done.stdout else done.stderr
    assert [entry["mode"] for entry in plan["workspaces"]] == ["rw", "ro", "rw"], plan


@NODE
@pytest.mark.parametrize("read_only", [True, False])
def test_e2e_a_folder_a_mac_cannot_take_live_is_given_by_the_pages_restart(logged_in, tmp_path, monkeypatch, capsys,
                                                                            read_only):
    """H1, live: Sessions -> Add workspace -> "Restart with it" -> "Yes, restart it" ended in "restart_with takes
    --browser, ...". The launcher's own refusal (workspace add --json on a podman machine run), the service's answer
    to it, the page's buttons, and the service again with the body the page built."""
    folder, _ = mac_folder_refusal(tmp_path, monkeypatch, capsys, logged_in, read_only)
    sent = {"path": str(folder), "read_only": read_only, **({} if read_only else {"confirm": True})}
    status, refusal = logged_in("POST", "/api/hosts/ct1/workspaces/web", sent)
    assert status == 200 and refusal["code"] == "restart", refusal

    result = run_driver(tmp_path, card_driver({"POST /api/hosts/ct1/workspaces/web": as_fetch(status, refusal)}, """
  document.getElementById("ws-dir").value = %s; document.getElementById("ws-name").value = ""; document.getElementById("ws-ro").checked = %s;
  await click("Add workspace"); if (!%s) await click("Yes, writable"); await click("Restart with it"); await click("Yes, restart it");
""" % (json.dumps(str(folder)), json.dumps(read_only), json.dumps(read_only))), "folder-restart")
    assert result["posts"][0] == ["/api/hosts/ct1/workspaces/web", sent], result["posts"]
    path, body = result["posts"][-1]
    assert path == "/api/hosts/ct1/starts/web/resume" and len(result["posts"]) == 3, result["posts"]
    # (what the restart lacks there is read first, with the same words: it was refused too, and swallowed)
    assert result["posts"][1] == ["/api/hosts/ct1/starts/web/fix-plan",
                                  {key: value for key, value in body.items() if key != "confirm"}], result["posts"]
    ro = ["--workspace-read-only", str(folder)] if read_only else []
    assert plan_argv(logged_in, {"path": path, "body": body}) == [
        "resume", "web", "--restart", "--workspace", str(folder), *ro, "--fix-plan"]
    assert "sandbox-ai resume" not in result["text"], "no line to copy"
    status, out, ran = host_argv(logged_in, {"path": path, "body": body})
    assert status == 200, f"the service refused the page's own restart: {out}"
    assert ran == [["resume", "--restart", f"--workspace={folder}",
                    *([f"--workspace-read-only={folder}"] if read_only else []), "web"]], ran
    # (live on the Mac, after the fix: the restart worked and the refusal's notice stayed, its button ready to
    # restart the session once more - the answered refusal goes, and the card's list is read again)
    assert "was started again" in result["text"] and "Could not add" not in result["text"], result["text"][-600:]
    assert "Restart with it" not in result["buttons"], result["buttons"]
    assert result["lists"] >= 2, result
    # (a writable folder: said in the question, and the service asks for it; a read-only one stays read-only - r8
    # C8-1/W8-1: "Restart with it" mounted it writable - and the question says so)
    asked = "The agent can then read {folder}, not change it." if read_only else "The agent can then change {folder}."
    assert asked in APP
    status, out = logged_in("POST", path, {key: value for key, value in body.items() if key != "confirm"})
    assert status == 400 and out["confirm"] in ("start-restart", "workspace-writable"), out
    asked_for = []
    real = w.confirmed
    monkeypatch.setattr(w, "confirmed", lambda body, action, *a, **k: (asked_for.append(action), real(body, action, *a, **k)))
    status, out = logged_in("POST", path, body)
    assert status == 200, out
    assert ("workspace-writable" in asked_for) is not read_only, asked_for


@NODE
def test_e2e_an_mcp_server_a_mac_cannot_take_live_is_given_by_the_pages_restart(live, logged_in, tmp_path,
                                                                                 monkeypatch, capsys):
    """H2, live: Sessions -> MCP -> Add now... ended in "restart it with the server (sandbox-ai mcp attach demo NAME
    --restart)" and Try again. The launcher's own refusal (mcp attach --live --json on a podman machine run), the
    service's answer (restart-needed), the page's "Restart with it", and the service with what the page sends."""
    live.make("web")
    monkeypatch.setattr(m.launcher(), "machine_record", lambda record: True)
    assert m.cli(["attach", "demo", "web", "--live", "--json"]) == 1
    printed = capsys.readouterr()
    refusal = json.loads(printed.out.strip().splitlines()[-1])
    assert refusal["code"] == "restart" and refusal["restart"] == ["mcp", "attach", "demo", "web", "--restart"], refusal
    logged_in.runner.answers[("mcp", "attach", "demo", "web", "--live")] = (1, printed.out, printed.err)
    sent = {"server": "demo", "confirm": True}
    status, out = logged_in("POST", "/api/hosts/ct1/starts/web/mcp-live", sent)
    assert status == 409 and out["code"] == "restart-needed", out
    assert out["params"]["host"] == "ct1" and out["params"]["name"] == "web", out
    assert "sandbox-ai " not in out["error"] and "macOS" in out["error"], out

    result = run_driver(tmp_path, card_driver({"POST /api/hosts/ct1/starts/web/mcp-live": as_fetch(status, out)}, """
  await click("Add now…"); await click("Yes, add it now");
  const offered = body.all().filter(n => n.tagName === "button" && !n.hidden).map(n => n.textContent);
  if (offered.includes("Try again")) throw new Error("Try again is no way on: " + offered.join(" | "));
  await click("Restart with it"); await click("Yes, restart it");
"""), "mcp-restart")
    assert result["posts"][0] == ["/api/hosts/ct1/starts/web/mcp-live", sent], result["posts"]
    path, body = result["posts"][-1]
    assert len(result["posts"]) == 2 and path == "/api/hosts/ct1/mcp/demo/attach", result["posts"]
    assert "sandbox-ai mcp attach" not in result["text"], "no line to copy"
    assert "web on ct1 was started again." in result["text"], result["text"][-600:]
    # (live on the Mac: the restart worked, and "Error: Could not add demo" stayed with nothing under it - the
    # question's row had taken the line that said it worked. The answered refusal goes.)
    assert "Could not add demo" not in result["text"] and "Restart with it" not in result["buttons"], result["text"][-600:]
    del logged_in.runner.answers[("mcp", "attach", "demo", "web", "--live")]
    status, out, ran = host_argv(logged_in, {"path": path, "body": body})
    assert status == 200, f"the service refused the page's own restart: {out}"
    assert [as_words(argv) for argv in ran] == [refusal["restart"]], ran


def test_a_helper_a_mac_cannot_take_live_names_the_restart_with_it(logged_in):
    """(the helper's form: resume NAME --restart --helper AGENT - the page's resume with it)"""
    refused = {"ok": False, "code": "restart", "resume": None,
               "error": "on macOS a running start cannot take an MCP server (podman machine's VM takes no socket "
                        "handed over): restart it with the server (sandbox-ai resume web --restart --helper claude)",
               "restart": ["resume", "web", "--restart", "--helper", "claude"]}
    logged_in.runner.answers[("mcp", "attach")] = (1, json.dumps(refused) + "\n", "sandbox-ai mcp: ...\n")
    status, out = logged_in("POST", "/api/hosts/ct1/starts/web/mcp-live", {"helper": "claude", "confirm": True})
    assert status == 409 and out["code"] == "restart-needed", out
    assert json.loads(out["params"]["restart"]) == refused["restart"] and out["params"]["name"] == "web", out


def test_another_live_refusal_stays_a_refusal(logged_in):
    refused = {"ok": False, "code": "refused", "error": "no MCP server named demo", "restart": None, "resume": None}
    logged_in.runner.answers[("mcp", "attach")] = (1, json.dumps(refused) + "\n", "")
    status, out = logged_in("POST", "/api/hosts/ct1/starts/web/mcp-live", {"server": "demo", "confirm": True})
    assert status >= 400 and out.get("code") != "restart-needed" and "no MCP server named demo" in out["error"], out


@pytest.mark.parametrize("pairs", [
    [["--workspace", "relative/path"]], [["--workspace", "/srv/../etc"]], [["--mcp", "-x"]], [["--mcp", "a b"]],
    [["--helper", "nobody"]], [["--with", "--privileged"]], [["--kit", "../x"]], [["--mount", "/:/x:rw"]],
    [["--privileged", "1"]], [["--workspace"]], "--workspace=/srv",
])
def test_a_restart_takes_only_checked_values(logged_in, pairs):
    status, out = logged_in("POST", "/api/hosts/ct1/starts/web/resume",
                            {"restart": True, "confirm": True, "restart_with": pairs})
    assert status == 400, out
    assert not [args for _, args in logged_in.runner.calls if args[:1] == ["resume"]]


@NODE
def test_the_folder_chosen_for_a_live_mcp_server_goes_with_its_restart(live, logged_in, tmp_path, monkeypatch, capsys):
    """r8 C8-12/W8-2: on macOS the restart words were `mcp attach demo web --restart` - the /work folder chosen for the
    server (--mount, the page's "folder") was dropped, and the restarted start attached it without."""
    live.make("web")
    monkeypatch.setattr(m.launcher(), "machine_record", lambda record: True)
    assert m.cli(["attach", "demo", "web", "--live", "--mount", "/work=empty", "--json"]) == 1
    printed = capsys.readouterr()
    refusal = json.loads(printed.out.strip().splitlines()[-1])
    assert refusal["restart"] == ["resume", "web", "--restart", "--mcp", "demo", "--mcp-mount", "demo:/work=empty"], \
        refusal
    request = page_request(tmp_path, refusal["restart"])
    status, out, ran = host_argv(logged_in, request)
    assert status == 200, out
    assert [as_words(argv) for argv in ran] == [refusal["restart"]], ran
