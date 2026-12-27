"""Every command and subcommand of sandbox-ai, run as a script runs it - no terminal, standard input closed, --json,
an unknown name, a name of 5000 characters - ends in a sentence, never in a traceback (weekly review 2026-12-27,
R2-B, B18: "tracebacks without a terminal": web user add/reset, vpn --mullvad, browser status's NameError were found
one by one).

Through ./sandbox-ai in a HOME of its own (nothing of this machine's state is read or changed; no Podman, no host,
the network through a proxy address that refuses: a command that would fetch fails at once). The commands come from
main.PYTHON_COMMANDS and each one's own --help (its "Commands:"): a new one is in the sweep by itself. Left out: the
agents' starts (a start is its own suite), install, uninstall, update and web (they install, remove or serve)."""
import ast
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
NOT_SWEPT = {"install", "uninstall", "update", "web", "bridge-stub", "__complete"}


def python_commands():
    tree = ast.parse((ROOT / "sandbox" / "main.py").read_text())
    node = next(n for n in tree.body if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") ==
                "PYTHON_COMMANDS")
    return {key.value: [value.value for value in item.elts] for key, item in zip(node.value.keys, node.value.values)}


def environment(tmp_path):
    home = tmp_path / "home"
    runtime = tmp_path / "run"
    for path in (home, runtime, tmp_path / "tmp"):
        path.mkdir(mode=0o700, parents=True, exist_ok=True)
    dead = "http://127.0.0.1:9"  # (the discard port: nothing answers, a fetch fails at once)
    return {"HOME": str(home), "XDG_CONFIG_HOME": str(home / ".config"), "XDG_STATE_HOME": str(home / ".local/state"),
            "XDG_DATA_HOME": str(home / ".local/share"), "XDG_CACHE_HOME": str(home / ".cache"),
            "XDG_RUNTIME_DIR": str(runtime), "TMPDIR": str(tmp_path / "tmp"), "PATH": "/usr/bin:/bin",
            "LC_ALL": "C.UTF-8", "TERM": "dumb", "HTTPS_PROXY": dead, "HTTP_PROXY": dead, "ALL_PROXY": dead,
            "https_proxy": dead, "http_proxy": dead, "all_proxy": dead, "NO_PROXY": "", "no_proxy": ""}


def run(env, cwd, words, timeout=60):
    try:
        done = subprocess.run([str(ROOT / "sandbox-ai"), *words], stdin=subprocess.DEVNULL, capture_output=True,
                              text=True, env=env, cwd=cwd, timeout=timeout)
    except subprocess.TimeoutExpired:
        return words, "timeout", ""
    return words, done.returncode, done.stdout + done.stderr


def test_no_command_ends_in_a_traceback_without_a_terminal(tmp_path):
    env = environment(tmp_path)
    commands = [name for name, target in python_commands().items()
                if name not in NOT_SWEPT and target[0] != "agent_sandbox.py"]
    assert len(commands) > 60, commands
    with ThreadPoolExecutor(4) as pool:
        helps = list(pool.map(lambda name: run(env, tmp_path, [name, "--help"]), commands))
    cases = []
    for (words, _, text) in helps:
        listed = re.search(r"\nCommands:\n((?:  \S.*\n|\s{4,}.*\n)+)", text)
        subs = re.findall(r"^  ([a-z][\w-]*)", listed.group(1), re.M) if listed else []
        for head in [words[:1]] + [[words[0], sub] for sub in subs]:
            cases += [head + ["--json"], head + ["x", "--json"], head + ["x" * 5000]]
    assert len(cases) > 450, len(cases)
    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(lambda words: run(env, tmp_path, words), cases))
    broken = [f"sandbox-ai {' '.join(words)} -> {status}: {text[-600:]}" for words, status, text in results
              if "Traceback" in text or status == "timeout" or (isinstance(status, int) and status < 0)]
    assert not broken, "\n\n".join(broken)


def test_a_name_too_long_for_the_file_system_is_a_sentence(tmp_path):
    """The sweep with a 5000-character name (RAN, R2-B): logs, privacy-check, ssh-keys sessions and supply-chain check
    ended in "OSError: [Errno 36] File name too long" from pathlib's is_dir/is_file (which raise it up to Python
    3.13). One sentence for every command (main.full_said), the name cut."""
    env = environment(tmp_path)
    long = "x" * 5000
    for words in (["logs", long], ["privacy-check", long], ["ssh-keys", "sessions", long],
                  ["supply-chain", "check", long]):
        _, status, text = run(env, tmp_path, words)
        assert status not in (0, "timeout") and "Traceback" not in text, text[-800:]
        assert "too long" in text and long not in text and len(text) < 1000, text[-800:]
