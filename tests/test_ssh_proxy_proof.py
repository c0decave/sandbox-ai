"""The SSH proxy as a user meets it, the parts the other files did not prove end to end (check 2026-12-17, "tls proxy + ssh mitm
proxy sauber pruefen"): a target whose host key CHANGED from the pinned one is refused without a question (never re-pinned on
the human's say-so: no question at all), real `git clone` and `git push` over ssh, the agent's own SSH agent and X11 never
reach the target, and a unix-socket listener (-R /path) is refused and recorded. Real OpenSSH clients and git, the real proxy
program (sandbox/ssh_proxy_server.py) to the asyncssh test upstream (tests/ssh_proxy_rig.py); they skip where asyncssh is not
installed (it is the proxy image's library: pip install --require-hashes -r sandbox/Containerfile.ssh.lock)."""
import os
import shutil
import subprocess

import pytest

from ssh_proxy_rig import Rig, available, keygen

pytestmark = pytest.mark.skipif(not available() or not shutil.which("git"),
                                reason="needs asyncssh, git and the OpenSSH clients (ssh, scp, sftp, ssh-keygen)")


@pytest.fixture
def rig():
    found = Rig().start()
    yield found
    found.stop()


def test_a_host_key_that_changed_from_the_pinned_one_is_refused_and_nobody_is_asked(tmp_path):
    folder = tmp_path / "ap"
    folder.mkdir()
    found = Rig(approvals=folder)
    other = keygen(str(found.dir / "keys" / "other_host"))
    kind, key = open(other + ".pub").read().split()[:2]
    found.config["targets"][0]["known_hosts"] = [f"127.0.0.1 {kind} {key}"]  # (the pin is another key than the target's)
    found.start()
    try:
        done = found.ssh("target", "touch ran-despite-the-changed-key")
        events = found.events()
    finally:
        questions = list(folder.glob("*.json"))
        jail_has = (found.jail / "ran-despite-the-changed-key").exists()
        found.stop()
    assert done.returncode != 0 and not jail_has
    failed = [e for e in events if e["type"] == "upstream-failed"]
    assert failed and "HostKeyNotVerifiable" in failed[0]["error"], events
    assert [e for e in events if e["type"] == "upstream-ok"] == []
    assert questions == []  # (a changed key is no question: the pin decides)


def git_env(rig, home):
    return {"PATH": os.environ["PATH"], "HOME": str(home), "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_SSH_COMMAND": f"ssh -F {rig.dir / 'client' / 'config'}", "GIT_TERMINAL_PROMPT": "0",
            "SANDBOX_AI_TEST_REAL_SSH": "1"}


def git(*args, cwd, env):
    done = subprocess.run(["git", *args], cwd=cwd, env=env, capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    return done.stdout


def test_git_clone_and_push_over_ssh_go_through_the_proxy_and_are_recorded(rig, tmp_path):
    env = git_env(rig, tmp_path)
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(rig.jail / "repo.git")], check=True)
    seed = tmp_path / "seed"
    seed.mkdir()
    git("init", "-q", "-b", "main", cwd=seed, env=env)
    (seed / "README.md").write_text("first\n")
    git("add", ".", cwd=seed, env=env)
    git("-c", "user.name=T", "-c", "user.email=t@example.org", "commit", "-q", "-m", "first", cwd=seed, env=env)
    git("push", "-q", str(rig.jail / "repo.git"), "main", cwd=seed, env=env)

    git("clone", "-q", "target:repo.git", str(tmp_path / "clone"), cwd=tmp_path, env=env)
    assert (tmp_path / "clone" / "README.md").read_text() == "first\n"
    (tmp_path / "clone" / "second.txt").write_text("second\n")
    git("add", ".", cwd=tmp_path / "clone", env=env)
    git("-c", "user.name=T", "-c", "user.email=t@example.org", "commit", "-q", "-m", "second", cwd=tmp_path / "clone", env=env)
    git("push", "-q", "origin", "main", cwd=tmp_path / "clone", env=env)
    log = git("--git-dir", str(rig.jail / "repo.git"), "log", "--format=%s", "main", cwd=tmp_path, env=env)
    assert log.split() == ["second", "first"]
    commands = [e.get("command") or "" for e in rig.of("session-start")]
    assert any(c.startswith("git-upload-pack") and "repo.git" in c for c in commands), commands
    assert any(c.startswith("git-receive-pack") and "repo.git" in c for c in commands), commands


def test_the_agents_own_ssh_agent_and_x11_never_reach_the_target(rig, tmp_path):
    socket_path = tmp_path / "agent.sock"
    agent = subprocess.Popen(["ssh-agent", "-D", "-a", str(socket_path)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        key = keygen(str(tmp_path / "agent_key"))
        env = {**os.environ, "SSH_AUTH_SOCK": str(socket_path), "DISPLAY": ":0", "SANDBOX_AI_TEST_REAL_SSH": "1"}
        for _ in range(100):
            if socket_path.exists():
                break
            subprocess.run(["sleep", "0.05"])
        subprocess.run(["ssh-add", "-q", key], env=env, check=True, capture_output=True)
        done = subprocess.run(["ssh", *rig.cfg, "-A", "-o", "ForwardAgent=yes", "-X", "-o", "ForwardX11=yes", "target",
                               'echo "agent=[$SSH_AUTH_SOCK] display=[$DISPLAY]"'],
                              env=env, capture_output=True, text=True, timeout=60)
    finally:
        agent.terminate()
        agent.wait(timeout=10)
    assert done.returncode == 0, done.stderr
    assert "agent=[]" in done.stdout and "display=[localhost:" not in done.stdout  # (DISPLAY: the test upstream's own)
    assert "X11 forwarding request failed" in done.stderr


def test_a_unix_socket_listener_on_the_target_is_refused_and_recorded(rig, tmp_path):
    done = subprocess.run(["ssh", *rig.cfg, "-N", "-o", "ExitOnForwardFailure=yes", "-R",
                           f"{rig.jail}/listen.sock:127.0.0.1:9", "target"],
                          capture_output=True, text=True, timeout=60, env={**os.environ, "SANDBOX_AI_TEST_REAL_SSH": "1"})
    assert done.returncode != 0 and "forward" in done.stderr.lower()
    refused = [e for e in rig.of("refused") if e.get("what") == "streamlocal-forward"]
    assert refused and refused[0]["listen"].endswith("listen.sock")
    assert not (rig.jail / "listen.sock").exists()
