"""sandbox-ai session parts: what a running start's sandbox has now, part by part - its start's options (run.json
start_options; a value of --env/--mcp-env never), what was added while it runs, what was taken out again not - against
test_net's supervisor (the fixtures of test_keep), and the verdicts the Board's three states are made of."""
import importlib.util
import json
from pathlib import Path

import pytest

from test_keep import given_everything, keep, rewrite, run  # noqa: F401  (fixtures)
from test_net import fake_resolver, net, no_login_runtime, sandbox  # noqa: F401

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def parts(keep):  # noqa: F811
    spec = importlib.util.spec_from_file_location("parts_test", ROOT / "sandbox/session_parts.py")
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    loaded._modules["keep"] = keep
    return loaded


def options_of(data):
    return {tuple(part["option"]): part["how"] for part in data["parts"]}


def test_the_starts_options_and_what_was_added_are_listed_each_with_how(parts, run):  # noqa: F811
    given_everything(run)
    rewrite(run, start_options=["--mcp", "github", "--toolchain=rust", "--gui", "--vpn", "work",
                                "--workspace", str(run["app"]), "--browser=chromium", "--mcp", "detached"])
    data = parts.read("codex-1234abcd")
    found = options_of(data)
    assert found[("--mcp", "github")] == "start" and found[("--toolchain", "rust")] == "start"
    assert found[("--gui",)] == "start" and found[("--vpn", "work")] == "start"
    assert found[("--workspace", str(run["app"]))] == "start"
    # added while it runs: each as the start option it is
    for option in (("--mcp", "fetch"), ("--helper", "qwen"), ("--with", "opencode"), ("--toolchain", "go"),
                   ("--kit", "egm"), ("--device", "/dev/ttyUSB0"), ("--allow-host", "pypi.org"),
                   ("--workspace", str(run["app"].parent / "lib"))):
        assert found.get(option) == "added", option
    # taken out again while it runs: the start's browser stopped (no record), a server detached
    assert ("--browser", "chromium") not in found and ("--mcp", "detached") not in found
    assert data["notes"] == [] or all("start options" not in note for note in data["notes"])
    assert data["verdicts"]["--gui"] == {"verdict": "restart", "why": parts.RESTART["--gui"]}
    assert data["verdicts"]["--toolchain"] == {"verdict": "live", "command": "toolchain attach"}
    assert "fixture-secret" not in json.dumps(data)


def test_an_older_run_without_start_options_reads_its_sessions_and_says_so(parts, run, keep, monkeypatch):  # noqa: F811
    monkeypatch.setattr(keep, "session_options", lambda entry: ["--gui", "--toolchain", "rust"])
    data = parts.read("codex-1234abcd")
    assert options_of(data)[("--gui",)] == "start"
    assert any("recorded no start options" in note for note in data["notes"])
    assert data["options"] == ["--gui", "--toolchain", "rust"]


def test_the_launcher_records_its_options_without_a_value_of_env(parts):
    launcher = net.launcher()
    recorded = launcher.recorded_options(["claude", "--gui", "--mcp-env", "gh:TOKEN=s3cret-value", "--env=HOME_X",
                                          "-w", "/src", "--", "--agent-arg"])
    assert recorded == ["--gui", "--mcp-env", "gh:TOKEN", "--env", "HOME_X", "--workspace", "/src"]
    assert "s3cret-value" not in json.dumps(recorded) and "--agent-arg" not in recorded


def test_every_verdict_is_one_of_the_inventory_and_names_a_reason_or_a_command(parts):
    inventory = (ROOT / "docs/design/runtime-components.md").read_text()
    actions = net.launcher().option_actions()
    for option, verdict in parts.verdicts().items():
        assert option in actions, option
        assert f"`{option}" in inventory, option  # (rated there, with why)
        assert verdict.get("command") or verdict.get("why")
    assert not set(parts.LIVE) & set(parts.RESTART)


def test_the_command_says_it_in_words_and_as_json(parts, run, capsys):  # noqa: F811
    rewrite(run, start_options=["--gui"])
    out = []
    assert parts.run(type("A", (), {"name": "codex-1234abcd", "json": False})(), out=out.append) == 0
    assert any("--gui" in line and "a restart" in line for line in out)
    out.clear()
    assert parts.run(type("A", (), {"name": "codex-1234abcd", "json": True})(), out=out.append) == 0
    assert set(json.loads("\n".join(out))) == {"start", "run", "state", "agent", "backend", "started", "parts",
                                               "removed", "components", "options", "verdicts", "notes"}


def test_review24_a_helper_of_the_start_is_its_helper_not_an_mcp_server_added_since(parts, run):  # noqa: F811
    """Review 24h: a start with --helper qwen reaches the helper's server (run.json mcp_servers: helper-qwen-HASH);
    session parts listed it once more as `--mcp helper-qwen-HASH` "added" - and the Board offered "Remove now" for the
    start's own helper. A helper is its --helper, at the start or added since, and never a second part."""
    rewrite(run, start_options=["--helper", "qwen", "--mcp", "github"],
            mcp_servers=["github", "helper-qwen-1a2b3c4d"])
    found = options_of(parts.read("codex-1234abcd"))
    assert found.get(("--helper", "qwen")) == "start" and found.get(("--mcp", "github")) == "start"
    assert ("--mcp", "helper-qwen-1a2b3c4d") not in found, found
    # and one added while it runs: once, as its --helper
    rewrite(run, start_options=["--mcp", "github"], mcp_servers=["github", "helper-qwen-1a2b3c4d"],
            mcp_added=[{"name": "helper-qwen-1a2b3c4d", "helper": "qwen"}])
    found = options_of(parts.read("codex-1234abcd"))
    assert found.get(("--helper", "qwen")) == "added" and ("--mcp", "helper-qwen-1a2b3c4d") not in found, found


def test_review24_the_folder_it_was_started_in_is_a_part_of_its_start_not_added(parts, run):  # noqa: F811
    """Review 24h: a start's main workspace is on no command line (the folder it was started in): with start_options
    without --workspace (every plain `sandbox-ai claude`), session parts said it was "added" while it runs."""
    rewrite(run, start_options=["--gui"])
    found = options_of(parts.read("codex-1234abcd"))
    workspace = run["record"]["workspace"]
    assert found.get(("--workspace", workspace.rstrip("/"))) == "start", found
