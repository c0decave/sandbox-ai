"""`sandbox-ai mcp remove NAME` (dead-end round R01, 0.2.90): a server of your mcp.json taken out again - there was
no command for it (`mcp pull` and a start's fix plan named `sandbox-ai mcp remove`, which did not exist; the app and
the web interface had no Remove either): the only way was to edit mcp.json. Its running instances stop, the kept
starts that name it lose it from their options (their next start would fail on a server no longer defined), a remote
server's login is deleted. End to end through ./sandbox-ai with the fake Podman (tests/live_fakes.py)."""
import json
from pathlib import Path
import re
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import home_guard  # noqa: E402

home_guard.ensure()

import live_fakes as F  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
IMAGE = "ghcr.io/x/jadx@sha256:" + "d" * 64


@pytest.fixture
def host(tmp_path):
    found = F.Host(tmp_path / "h")
    path = found.home / ".config/sandbox-ai/mcp.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"jadx": {"image": IMAGE, "network": "none"},
                                "other": {"image": IMAGE, "network": "none"}}))
    return found


def defined(host):
    return json.loads((host.home / ".config/sandbox-ai/mcp.json").read_text())


def kept_start(host, key, options):
    """A kept start KEY (not running) whose saved options are OPTIONS."""
    directory = host.home / ".local/state/sandbox-ai/sessions" / key
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "session.json").write_text(json.dumps({
        "agent": "claude", "options": list(options), "agent_args": [], "backend": "podman",
        "workspace": str(host.workspace), "cwd": str(host.workspace), "created": "2026-12-01T10:00:00Z"}))
    return directory / "session.json"


def test_a_server_is_removed_with_its_one_line(host):
    done = host.run("mcp", "remove", "jadx", "--yes")
    assert done.returncode == 0, done.stderr
    assert "jadx" not in defined(host) and "other" in defined(host)
    assert [line for line in done.stdout.splitlines() if line.strip()] == ["sandbox-ai mcp: jadx removed"]
    listed = host.run("mcp", "list", "--json")
    assert [row["name"] for row in json.loads(listed.stdout) if row["name"] == "jadx"] == []


def test_the_kept_starts_that_name_it_lose_it_from_their_options(host):
    record = kept_start(host, "web", ["--mcp", "jadx", "--mcp", "other", "--backend", "podman"])
    done = host.run("mcp", "remove", "jadx", "--yes", "--json")
    assert done.returncode == 0, done.stderr
    result = json.loads(done.stdout)
    assert result["server"] == "jadx" and result["removed"] is True and result["detached"] == ["web"]
    assert json.loads(record.read_text())["options"] == ["--mcp", "other", "--backend", "podman"]


def test_without_a_terminal_and_without_yes_nothing_is_removed(host):
    done = host.run("mcp", "remove", "jadx")
    assert done.returncode == 1 and "jadx" in defined(host)
    assert "--yes" in done.stderr


@pytest.mark.parametrize("name, said", [("nosuch", "Unknown MCP server"), ("demo", "built in")])
def test_what_is_not_in_your_mcp_json_is_refused_with_why(host, name, said):
    done = host.run("mcp", "remove", name, "--yes")
    assert done.returncode == 1 and said in done.stderr
    assert set(defined(host)) == {"jadx", "other"}


def test_every_mcp_command_a_text_names_exists():
    """Every `sandbox-ai mcp WORD` the code, the app, the web page and the guide name is a command of mcp (`mcp
    remove` was named by mcp pull's refusal and a start's fix plan, and did not exist)."""
    sys.path.insert(0, str(ROOT / "sandbox"))
    import importlib.util
    spec = importlib.util.spec_from_file_location("mcp_for_remove_test", ROOT / "sandbox" / "mcp.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    commands = next(action.choices for action in module.parser()._actions if isinstance(
        getattr(action, "choices", None), dict))
    prose = {"and", "on", "there"}
    files = [*sorted((ROOT / "sandbox").glob("*.py")), ROOT / "sandbox/web/app.js",
             *sorted((ROOT / "projects/sandbox-ai-app/sandbox_ai_app").glob("*.py")),
             *sorted((ROOT / "docs/guide").glob("*.md"))]
    missing = {(path.name, word) for path in files
               for word in re.findall(r"sandbox-ai mcp ([a-z][a-z-]*)", path.read_text(errors="replace"))
               if word not in commands and word not in prose}
    assert not missing


WEB_DRIVER = r"""
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c" }; state.page = "mcp"; state.host = "ct1";', context);
  const servers = [
    { name: "jadx", status: "stopped", command: "x", serves: [], network: "none", definition: {}, catalog: "sandbox-ai-mcp" },
    { name: "demo", status: "stopped", command: "y", serves: [], network: "none", definition: {}, catalog: "built-in" }];
  answer = (method, path) => (method === "GET" ? servers : { server: "jadx", removed: true });
  await vm.runInContext("pages.mcp(__main)", context); await settle();
  const rowOf = (name) => main.all().find(n => n.tagName === "tr" && n.children[0] && n.children[0].textContent === name);
  result.demoButtons = rowOf("demo").all().filter(n => n.tagName === "button").map(n => n.textContent);
  calls.length = 0;
  button(rowOf("jadx"), "Remove…").fire("click"); await settle();
  result.before = calls.filter(c => c.method === "POST").length;
  button(main, "Yes, remove it").fire("click"); await settle();
  result.sent = calls.filter(c => c.method === "POST").map(c => [c.path, JSON.parse(c.body)]);
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


def test_the_web_page_removes_a_server_asked_first(tmp_path):
    import shutil
    if not shutil.which("node"):
        pytest.skip("needs node")
    import test_web as tw
    result = tw.run_driver(tmp_path, tw.FAKE_DOM + WEB_DRIVER, "mcp-remove")
    assert "Remove…" not in result["demoButtons"], "built in: in no mcp.json"
    assert result["before"] == 0, "asked in the page first"
    assert result["sent"] == [["/api/hosts/ct1/mcp/jadx/remove", {"confirm": True}]]
