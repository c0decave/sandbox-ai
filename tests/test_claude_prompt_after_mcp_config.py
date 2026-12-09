"""User 2026-12-09 (android-debugging from the Board): Claude Code said `MCP config file not found: /work/The APKs are in
/mnt/apks ...` - the preset's task, the agent's first argument, came right after the launcher's `--mcp-config JSON`,
whose values Claude Code reads until the next option: the task was taken as a second MCP config. The launcher's
--mcp-config goes after the agent's own arguments (before a `--` of theirs), where it can take nothing else."""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("launcher_prompt_mcp", ROOT / "sandbox/agent_sandbox.py")
s = importlib.util.module_from_spec(spec)
spec.loader.exec_module(s)


def command(monkeypatch, *argv):
    a = s.parse_args(["claude", *argv])
    monkeypatch.setattr(s, "stdio_mcp_names", lambda _a: ["jadx"])
    monkeypatch.setattr(s, "mcp_tool_timeouts", lambda _a: {"jadx": 600})
    return s.agent_command(a, "claude")


def test_a_task_is_never_taken_as_a_value_of_mcp_config(monkeypatch):
    task = "The APKs are in /mnt/apks (read-only)"
    argv = command(monkeypatch, "--", task)
    at = argv.index("--mcp-config")
    assert argv.index(task) < at, argv[:6]
    assert at + 2 == len(argv) or argv[at + 2].startswith("-"), "nothing of the agent's own after its value"


def test_a_double_dash_of_the_agents_own_arguments_keeps_mcp_config_before_it(monkeypatch):
    argv = command(monkeypatch, "--", "-p", "--", "--a task that looks like an option")
    assert argv.index("--mcp-config") < len(argv) - 1 - argv[::-1].index("--")
    assert argv[-1] == "--a task that looks like an option"


def qwen_command(monkeypatch, *argv):
    a = s.parse_args(["qwen", *argv])
    monkeypatch.setattr(s, "stdio_mcp_names", lambda _a: ["jadx"])
    monkeypatch.setattr(s, "mcp_tool_timeouts", lambda _a: {"jadx": 600})
    return s.agent_command(a, "qwen")


def test_qwens_mcp_config_takes_no_task_either(monkeypatch):
    """Qwen Code is a gemini-cli fork whose --mcp-config is a list option like Claude Code's: a positional task right
    after it would be one more config. It goes after the agent's own arguments, before a `--` of theirs."""
    task = "The APKs are in /mnt/apks (read-only)"
    argv = qwen_command(monkeypatch, "--", task)
    at = argv.index("--mcp-config")
    assert argv.index(task) < at, argv
    assert at + 2 == len(argv) or argv[at + 2].startswith("-")
    argv = qwen_command(monkeypatch, "--", "-p", "--", "--a task that looks like an option")
    assert argv.index("--mcp-config") < argv.index("--")
