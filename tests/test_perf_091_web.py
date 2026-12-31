"""Performance and RAM rounds of 0.2.91, the web interface (measured with 56 starts under an isolated HOME: every
poll of an idle page is one `sandbox-ai` command). Structural guards, no clock: which file the service's commands
for this machine run (the cached-bytecode stub), that the page's first /api/me loads no launcher, that a tab in the
background lists no starts (and lists them at once when shown again), that a followed log without new lines is not
drawn anew."""
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
SANDBOX = ROOT / "sandbox"
sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_web import FAKE_DOM, HEADERS, add_user, home, login, service, w  # noqa: E402,F401 - home: autouse there

NODE = pytest.mark.skipif(not shutil.which("node"), reason="needs node")


def load(name, file, folder=SANDBOX):
    spec = importlib.util.spec_from_file_location(name, folder / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(autouse=True)
def isolated(home):  # (test_web's home: its own XDG folders and HOME, quick scrypt)
    return home


# -- the commands for this machine run from cached bytecode (launcher/main.py) ----------------------------------------

def test_this_machines_commands_run_the_cached_bytecode_stub():
    hosts = load("hosts_for_perf_091_web", "hosts.py")
    argv = hosts.argv(hosts.LOCAL, ["list", "--json"])
    assert argv == [sys.executable, "-I", str(SANDBOX / "launcher" / "main.py"), "list", "--json"]
    assert hosts.argv(hosts.LOCAL, ["list"], sudo="batch")[:5] == ["sudo", "-n", "--", sys.executable, "-I"]


def test_a_copy_without_the_stub_runs_main_py(tmp_path):
    copy = tmp_path / "copy" / "sandbox"
    copy.mkdir(parents=True)
    for source in SANDBOX.glob("*.py"):  # (the modules only: no launcher/ beside them)
        shutil.copy(source, copy / source.name)
    hosts = load("hosts_copy_for_perf_091_web", "hosts.py", copy)
    assert hosts.argv(hosts.LOCAL, ["list"])[2] == str(copy / "main.py")


def test_the_stub_answers_as_main_py_does(tmp_path):
    hosts = load("hosts_for_perf_091_web_run", "hosts.py")
    for words in (["--version"], ["no-such-command-at-all"]):
        stub = subprocess.run(hosts.argv(hosts.LOCAL, words), capture_output=True, text=True, timeout=120,
                              cwd=tmp_path, stdin=subprocess.DEVNULL)
        script = subprocess.run([sys.executable, "-I", str(SANDBOX / "main.py"), *words], capture_output=True,
                                text=True, timeout=120, cwd=tmp_path, stdin=subprocess.DEVNULL)
        assert (stub.returncode, stub.stdout, stub.stderr) == (script.returncode, script.stdout, script.stderr)


# -- /api/me: the version without the launcher (12 MiB, 70 ms) --------------------------------------------------------

def test_the_version_of_api_me_loads_no_launcher():
    w.Service.version.cache_clear()
    loaded = dict(w._modules)
    w._modules.pop("agent_sandbox", None)
    try:
        secret = add_user()
        svc = service()
        status, headers, body = login(svc, secret)
        assert status == 200
        cookie = headers["Set-Cookie"].split(";")[0]
        status, _, me = svc.handle("GET", "/api/me", {**HEADERS, "Cookie": cookie}, b"", "192.0.2.1")
        assert status == 200
        assert "agent_sandbox" not in w._modules, "the launcher (12 MiB) was loaded for its version"
        launcher = load("agent_sandbox_for_perf_091_web", "agent_sandbox.py")
        assert json.loads(me)["version"] == launcher.__version__
    finally:
        w._modules.update(loaded)
        w.Service.version.cache_clear()


def test_a_loaded_launcher_gives_its_own_version():
    w.Service.version.cache_clear()
    keep = w._modules.get("agent_sandbox")
    w._modules["agent_sandbox"] = type("Launcher", (), {"__version__": "9.9.9"})
    try:
        assert w.Service.version() == "9.9.9"
    finally:
        if keep is None:
            w._modules.pop("agent_sandbox", None)
        else:
            w._modules["agent_sandbox"] = keep
        w.Service.version.cache_clear()


# -- the page: a background tab lists no starts; a followed log without new lines stays as it is ----------------------

def run_node(tmp_path, source, name):
    driver = tmp_path / f"{name}.js"
    driver.write_text(FAKE_DOM + source)
    done = subprocess.run(["node", str(driver), str(SANDBOX / "web" / "app.js")], capture_output=True, text=True,
                          timeout=60)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


HIDDEN_DRIVER = r"""
(async () => {
  const result = {};
  answer = (method, path) => path === "/api/approvals" ? { questions: [], errors: {}, age: {} } : [];
  vm.runInContext('state.me = { user: "admin", csrf: "c" }; state.host = "local"; var __lists = []; ' +
    'refreshStarts = () => __lists.push("starts"); refreshTerminalStarts = () => __lists.push("terminals"); ' +
    'pollSafeguards = async () => {};', context);
  for (const page of ["starts", "terminals"]) {
    vm.runInContext(`state.page = "${page}"`, context);
    document.hidden = true;
    const before = calls.length;
    await vm.runInContext("poll()", context); await settle();
    result[page + "_hidden"] = { lists: vm.runInContext("__lists.splice(0)", context), asked: calls.slice(before).map(c => c.path) };
    document.hidden = false;
    for (const f of document.listeners.visibilitychange || []) f({});
    await settle();
    result[page + "_shown_again"] = vm.runInContext("__lists.splice(0)", context);
    await vm.runInContext("poll()", context); await settle();
    result[page + "_shown"] = vm.runInContext("__lists.splice(0)", context);
  }
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@NODE
def test_a_background_tab_lists_no_starts_and_lists_them_when_shown_again(tmp_path):
    seen = run_node(tmp_path, HIDDEN_DRIVER, "hidden")
    for page in ("starts", "terminals"):
        assert seen[f"{page}_hidden"] == {"lists": [], "asked": ["/api/approvals"]}, seen  # (approvals go on)
        assert seen[f"{page}_shown_again"] == [page], seen
        assert seen[f"{page}_shown"] == [page], seen


LOG_DRIVER = r"""
(async () => {
  const result = {};
  let since = [];
  answer = (method, path) => path.includes("/since/") ? { lines: since, end: 200 + since.length }
    : { lines: Array.from({ length: 200 }, (_, i) => `line ${i}`), end: 200, path: "/x/supervisor.log" };
  vm.runInContext('state.me = { user: "admin", csrf: "c" }; state.host = "local"; state.page = "starts";', context);
  const card = vm.runInContext('logsCard(__main, { name: "web", host: "local", kind: "session", state: "running" })', context);
  const log = card.all().find(n => n.tagName === "button" && n.attributes["data-log"] === "supervisor");
  log.fire("click"); await settle();
  const view = card.all().find(n => n.tagName === "pre");
  const follow = card.all().find(n => n.id === "logs-follow");
  const drawn = view.children[0];
  follow.checked = true;
  result.first = view.textContent.split("\n").length;
  follow.fire("change"); await settle();  // (a follow's read: nothing new)
  result.kept = view.children[0] === drawn;
  since = ["line 200"];
  follow.fire("change"); await settle();  // (one new line)
  result.grown = view.textContent.split("\n").length;
  result.asked = calls.filter(c => c.path.includes("/logs/")).map(c => c.path);
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@NODE
def test_a_followed_log_without_new_lines_is_not_drawn_anew(tmp_path):
    seen = run_node(tmp_path, LOG_DRIVER, "logs")
    assert seen["first"] == 200 and seen["grown"] == 201, seen
    assert seen["kept"], "20000 lines drawn anew every 5 s without a new one (250 ms in Chromium)"
    assert len(seen["asked"]) == 3 and seen["asked"][1].endswith("/since/200"), seen
