"""Review 0.2.92, area hosts, round 2 (docs/reviews/092/hosts-r2.md): what was found and fixed."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_image_refresh import DAY, Machine, home, ir, row, run, used  # noqa: E402,F401 - the fake machine
from test_release_script import world  # noqa: E402,F401 - release.py's fake outside world

ROOT = Path(__file__).resolve().parents[1]


def main_module():
    spec = importlib.util.spec_from_file_location("sandbox_ai_main_hosts_r2", ROOT / "sandbox" / "main.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# F1: `--fix` (the answer given ahead, for scripts and `hosts run HOST -- ...` without a terminal) of a command whose
# start is HOST:NAME was taken here (fix_answer: SANDBOX_AI_FIX=1 in this process) and the command run there without
# it - ssh carries no variable of it: `sandbox-ai resume nas:web --fix` asked nothing here and refused there.

def fake_ssh(tmp_path):
    home = tmp_path / "home"
    (home / ".config/sandbox-ai").mkdir(parents=True)
    (home / ".config/sandbox-ai/hosts.json").write_text(json.dumps({"version": 1, "hosts": {"nas": {"ssh": "u@host"}}}))
    bin_dir, log = tmp_path / "bin", tmp_path / "ssh.log"
    bin_dir.mkdir()
    (bin_dir / "ssh").write_text(f"#!{sys.executable}\nimport sys\nopen({str(log)!r}, 'a').write(' '.join(sys.argv[1:]) "
                                 "+ '\\n')\nprint('{\"done\": true}') if '-O' not in sys.argv else None\n")
    (bin_dir / "ssh").chmod(0o755)
    env = {key: value for key, value in os.environ.items() if not key.startswith(("SANDBOX_AI", "XDG_", "CODEX"))}
    env.update(HOME=str(home), PATH=f"{bin_dir}:{env.get('PATH', '/usr/bin:/bin')}", SANDBOX_AI_UPDATE_MODE="off",
               SANDBOX_AI_NO_AUTO_BUILD="1")
    return env, log


@pytest.mark.parametrize("argv, asked", [
    (["mcp", "attach", "demo", "nas:web", "--fix"], "mcp attach demo web --fix"),
    (["kits", "attach", "nas:web", "default", "--fix"], "kits attach web default --fix"),
    (["resume", "nas:web", "--fix"], "resume web --fix"),
    (["mode", "nas:web", "open", "--fix"], "mode web open --fix"),
    (["attach", "nas:web", "--fix", "--", "-x"], "attach web --fix -- -x"),
])
def test_e2e_fix_of_a_hosts_start_reaches_that_host(tmp_path, argv, asked):
    env, log = fake_ssh(tmp_path)
    done = subprocess.run([str(ROOT / "sandbox-ai"), *argv], env=env, capture_output=True, text=True, timeout=120,
                          stdin=subprocess.DEVNULL)
    sent = log.read_text() if log.exists() else ""
    assert asked in sent, (argv, done.stdout, done.stderr, sent)


def test_a_fix_not_given_is_never_added_for_the_host():
    main = main_module()
    assert main.fix_for_host(["attach", "demo", "web"], False) == ["attach", "demo", "web"]
    assert main.fix_for_host(["attach", "demo", "web"], True) == ["attach", "demo", "web", "--fix"]
    assert main.fix_for_host(["web", "--", "a"], True) == ["web", "--fix", "--", "a"]


# F2: a second background rebuild while the first one's new image had not started yet moved IMAGE:previous from the
# image last known to run onto the new one, and when that build failed it untagged that too: the image the user ran
# on before was left without a name, queued as "replaced" and removed in the same run - nothing had replaced it, and
# "podman tag IMAGE:previous IMAGE:latest puts it back" (said by the first rebuild) had nothing to put back.

def test_a_failed_second_rebuild_keeps_the_image_before_as_previous(home):
    machine = Machine([row("claude")], [used("claude", "a")])
    run(machine, 1000.0)
    assert machine.tags == {"localhost/claude-sandbox:previous": "aaaaaaaaaaaa"}
    machine.rows[0].update(status="rebuild", wanted_build_hash="9" * 64)  # (outdated again; cccc never started)
    machine.build_status = 1
    run(machine, 1000.0 + 2 * DAY)
    assert machine.removed == [], machine.podman_calls
    assert machine.tags == {"localhost/claude-sandbox:previous": "aaaaaaaaaaaa"}
    assert ir.load_state()["previous"] == {"localhost/claude-sandbox:latest": {"id": "aaaaaaaaaaaa",
                                                                                "new": "cccccccccccc"}}
    assert "aaaaaaaaaaaa" not in (ir.load_state().get("replaced") or [])
    machine.containers = ["c" * 12]  # (the new one starts at last: the one before goes, as always)
    run(machine, 1000.0 + 2 * DAY + 3 * 3600)
    assert machine.tags == {} and machine.removed == ["aaaaaaaaaaaa"]


# F3: `hosts run nas -- claude --fix -- -p hi`: argparse takes the "--" after NAME away, so fix_option read the words
# up to the command's own "--" as hosts run's options and took the start's --fix as the connection's (live: the host
# ran `claude -- -p hi`). Only hosts run's own leading options count now.

def hosts_cli():
    spec = importlib.util.spec_from_file_location("sandbox_hosts_02_hosts_r2", ROOT / "sandbox" / "hosts.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("words, found", [
    (["claude", "--fix", "--", "-p", "hi"], (False, ["claude", "--fix", "--", "-p", "hi"])),
    (["attach", "web", "--fix", "--", "-x"], (False, ["attach", "web", "--fix", "--", "-x"])),
    (["--fix", "--", "resume", "web"], (True, ["--", "resume", "web"])),
    (["--llm-tunnel", "no", "--fix", "--", "claude"], (True, ["--llm-tunnel", "no", "--", "claude"])),
    (["--send-file=/home/alice/a", "--fix", "--", "x"], (True, ["--send-file=/home/alice/a", "--", "x"])),
    (["--web-tunnel", "--fix"], (False, ["--web-tunnel", "--fix"])),
])
def test_hosts_run_takes_only_its_own_leading_fix(words, found):
    assert hosts_cli().fix_option(words) == found


# F4: release.py's github-push took a privacy check that reported on no repository ([] or {} - a privacy_check of
# the config that checked nothing, an answer of another shape) as clean and pushed the snapshot to GitHub unchecked;
# a report that is no list of objects ended in a traceback. Exactly one report of the snapshot's repository counts.

@pytest.mark.parametrize("answer", ["[]", "{}", '{"checked": true}', '["clean"]', "[{}, {}]"])
def test_a_privacy_check_that_checked_nothing_pushes_nothing(world, capsys, answer):
    import test_release_script as trs
    calls = []

    def privacy(args):
        calls.append(args)
        return trs.release.Result(0, answer, "")
    world.privacy = privacy
    before = trs.ref(world.github_repo(), "refs/heads/main")
    assert trs.drive(world) == 2, trs.output(capsys)
    assert calls and "privacy check" in trs.output(capsys)
    assert trs.ref(world.github_repo(), "refs/heads/main") == before
