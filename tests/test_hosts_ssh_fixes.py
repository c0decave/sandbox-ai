"""What ssh says when a host's command fails, and the fixes from here (sandbox/hosts.py; direct-fix audit 5 F8-F10):
a changed host key (reviewed with both fingerprints, trusted for that host only, in sandbox-ai's own known_hosts), a
key the host refuses (ssh-add with its passphrase, or the key put there with the password, both asked once and kept
nowhere) and a host without sandbox-ai - each said short and clean: no carriage returns, never cut mid-word, no
`ssh-keygen -R` to copy, no authorized_keys hint where it does not fit. A stand-in ssh plays the host; ssh-keygen,
ssh-agent and ssh-add are the real ones."""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("hosts_for_ssh_fixes", ROOT / "sandbox" / "hosts.py")
h = importlib.util.module_from_spec(spec)
spec.loader.exec_module(h)

needs_openssh = pytest.mark.skipif(not all(shutil.which(n) for n in ("ssh-keygen", "ssh-agent", "ssh-add")),
                                   reason="needs ssh-keygen, ssh-agent and ssh-add")

# What OpenSSH 9 says for a changed host key (as seen live, 2026-12-25: \r\n line ends, one bare \n).
CHANGED = (
    "@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@\r\n"
    "@    WARNING: REMOTE HOST IDENTIFICATION HAS CHANGED!     @\r\n"
    "@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@\r\n"
    "IT IS POSSIBLE THAT SOMEONE IS DOING SOMETHING NASTY!\r\n"
    "Someone could be eavesdropping on you right now (man-in-the-middle attack)!\r\n"
    "It is also possible that a host key has just been changed.\r\n"
    "The fingerprint for the ED25519 key sent by the remote host is\n"
    "SHA256:0ZoEizekCeHiav3w1PInwnlZu0FSRCTFBikDpkVvZD8.\r\n"
    "Please contact your system administrator.\r\n"
    "Add correct host key in /home/u/.config/sandbox-ai/known_hosts to get rid of this message.\r\n"
    "Offending ED25519 key in /home/u/.config/sandbox-ai/known_hosts:1\r\n"
    "  remove with:\r\n"
    '  ssh-keygen -f "/home/u/.config/sandbox-ai/known_hosts" -R "[127.0.0.1]:2222"\r\n'
    "Host key for [127.0.0.1]:2222 has changed and you have requested strict checking.\r\n"
    "Host key verification failed.\r\n")
REFUSED = "user@127.0.0.1: Permission denied (publickey,password,keyboard-interactive).\r\n"


def test_a_changed_host_key_is_said_clean_with_its_new_fingerprint():
    problem, text = h.ssh_failure("mac", 255, "", CHANGED)
    assert problem == "host-key-changed"
    assert "SHA256:0ZoEizekCeHiav3w1PInwnlZu0FSRCTFBikDpkVvZD8" in text and "attack" in text and "mac" in text
    for wrong in ("\r", "\\x0d", "ssh-keygen", "authorized_keys", "@@@", "remove with"):
        assert wrong not in text, wrong
    assert h.failure(255, "", CHANGED, name="mac") == text


def test_a_refused_key_and_a_missing_sandbox_ai_are_named():
    problem, text = h.ssh_failure("mac", 255, "", REFUSED)
    assert problem == "key-refused" and "\r" not in text and "Permission denied (publickey" in text
    problem, text = h.ssh_failure("mac", 127, "", "/bin/sh: 1: exec: sandbox-ai: not found\n")
    assert problem == "not-installed" and text.startswith("sandbox-ai is not installed on mac")
    problem, _ = h.ssh_failure("mac", 126, "", "/bin/sh: /opt/x/sandbox-ai: No such file or directory\n")  # (macOS)
    assert problem == "not-installed"
    # another failure: as before, with the SSH hint for 255 only
    problem, text = h.ssh_failure("gone", 255, "", "ssh: connect to host gone port 22: Connection refused\r\n")
    assert problem is None and text.endswith(h.SSH_HINT) and "\r" not in text
    assert h.ssh_problem(1, "Permission denied (publickey)") is None, "only ssh's own status counts"


def test_a_long_error_is_never_cut_mid_word():
    said = " ".join(f"word{n:04d}" for n in range(300))
    _, text = h.ssh_failure("ct1", 1, "", said)
    assert len(text) <= 500 and text.startswith("…word") and text.endswith("word0299")
    assert h.tail_words("short", 500) == "short"


def fake_host(tmp_path, monkeypatch, key_file, status=255, said=REFUSED):
    """A stand-in ssh: learns the key of KEY_FILE (.pub) into the UserKnownHostsFile it is given (as accept-new does
    before any login), records its arguments, ends with STATUS and SAID."""
    bin_dir = tmp_path / "fake-bin"
    bin_dir.mkdir(exist_ok=True)
    log = tmp_path / "ssh.log"
    (bin_dir / "ssh").write_text(f"""#!{sys.executable}
import json, re, sys
args = sys.argv[1:]
open({str(log)!r}, "a").write(json.dumps(args) + "\\n")
if "-G" in args:
    sys.exit(0)
known = next(a.split("=", 1)[1] for a in args if a.startswith("UserKnownHostsFile="))
first = re.findall(r'"([^"]+)"', known)[0]
kind, key = open({str(key_file)!r} + ".pub").read().split()[:2]
open(first, "a").write("[127.0.0.1]:2222 " + kind + " " + key + "\\n")
sys.stderr.write({said!r})
sys.exit({status})
""")
    (bin_dir / "ssh").chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    return log


@pytest.fixture
def config(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    (tmp_path / "home/.ssh").mkdir(parents=True)
    monkeypatch.setattr(h, "ssh_home", lambda: tmp_path / "home")  # (never the real ~/.ssh/known_hosts)
    h.save({"mac": h.check("mac", {"ssh": "user@127.0.0.1", "port": 2222})})
    return tmp_path


def keygen(path, passphrase=""):
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", passphrase, "-C", "test", "-f", str(path)],
                   check=True)
    return path


def fingerprint(path):
    return subprocess.run(["ssh-keygen", "-l", "-E", "sha256", "-f", f"{path}.pub"], capture_output=True,
                          text=True, check=True).stdout.split()[1]


@needs_openssh
def test_review_shows_old_and_new_and_trust_replaces_it_for_that_host_only(config, monkeypatch):
    old, new, other = keygen(config / "old"), keygen(config / "new"), keygen(config / "other")
    known = h.known_hosts_file()
    known.parent.mkdir(parents=True, exist_ok=True)
    kind, key = (config / "old.pub").read_text().split()[:2]
    kind2, key2 = (config / "other.pub").read_text().split()[:2]
    known.write_text(f"[127.0.0.1]:2222 {kind} {key}\nct9 {kind2} {key2}\n")
    users = config / "home/.ssh/known_hosts"
    users.write_text(f"[127.0.0.1]:2222 {kind} {key}\n")
    before_users = users.read_bytes()
    log = fake_host(config, monkeypatch, new)

    review = h.review_host_key("mac")
    assert review["host"] == "[127.0.0.1]:2222" and not review["known"]
    assert [k["fingerprint"] for k in review["new"]] == [fingerprint(new)]
    assert {(k["fingerprint"], k["mine"]) for k in review["old"]} == {(fingerprint(old), True),
                                                                       (fingerprint(old), False)}
    probe = json.loads(log.read_text().splitlines()[-1])
    assert "PubkeyAuthentication=no" in probe and "BatchMode=yes" in probe, "nothing logs in to read the key"
    assert not any(str(known) in a for a in probe), "never into sandbox-ai's known_hosts while reading"

    with pytest.raises(ValueError, match="another key now"):
        h.trust_host_key("mac", ["SHA256:somethingelse"])
    assert key in known.read_text(), "a key that is not the one the human saw: nothing trusted"

    result = h.trust_host_key("mac", [k["fingerprint"] for k in review["new"]])
    assert result["trusted"] == [fingerprint(new)]
    text = known.read_text()
    new_key = (config / "new.pub").read_text().split()[1]
    assert key not in text and new_key in text and key2 in text, "the old key gone, the new one in, others kept"
    assert users.read_bytes() == before_users, "your own known_hosts is never written"
    assert not Path(f"{known}.old").exists()
    assert oct(known.stat().st_mode & 0o777) == "0o600"
    assert h.review_host_key("mac")["known"], "trusted now"


@needs_openssh
def test_test_says_a_changed_host_key_as_its_problem(config, monkeypatch):
    fake_host(config, monkeypatch, keygen(config / "new"), said=CHANGED)
    result = h.test("mac")
    assert result["problem"] == "host-key-changed" and not result["ssh"]
    assert "\r" not in result["error"] and "authorized_keys" not in result["error"]


def test_askpass_answers_once(tmp_path):
    with h.askpass("s3cret pass", {"PATH": os.environ["PATH"]}) as env:
        helper = env["SSH_ASKPASS"]
        assert env["SSH_ASKPASS_REQUIRE"] == "force" and "s3cret" not in Path(helper).read_text()
        first = subprocess.run([helper, "Password:"], env=env, capture_output=True, text=True)
        second = subprocess.run([helper, "Password:"], env=env, capture_output=True, text=True)
    assert first.stdout == "s3cret pass\n" and second.returncode != 0 and second.stdout == ""
    assert not Path(helper).exists(), "the helper is gone afterwards"


@needs_openssh
def test_a_locked_key_is_found_and_added_to_an_agent_with_its_passphrase(config, monkeypatch):
    key = keygen(config / "home/.ssh/id_test", "right horse")
    h.save({"mac": h.check("mac", {"ssh": "user@127.0.0.1", "port": 2222, "identity": str(key)})})
    environ = {"PATH": os.environ["PATH"], "HOME": str(config / "home")}
    state = h.key_state("mac", environ=environ)
    assert state == {"identity": str(key), "locked": True, "public": True}
    try:
        with pytest.raises(ValueError, match="passphrase"):
            h.add_to_agent(key, "wrong", environ=environ)
        assert environ.get("SSH_AUTH_SOCK"), "an agent was started for this process"
        assert h.add_to_agent(key, "right horse", environ=environ)
        assert h.key_state("mac", environ=environ)["locked"] is False, "the agent holds it now"
    finally:
        if environ.get("SSH_AGENT_PID"):
            os.kill(int(environ["SSH_AGENT_PID"]), signal.SIGTERM)


@needs_openssh
def test_install_key_puts_the_public_key_there_once_with_the_password(config, monkeypatch):
    key = keygen(config / "home/.ssh/id_ed25519")
    h.save({"mac": h.check("mac", {"ssh": "user@127.0.0.1", "port": 2222, "identity": str(key)})})
    remote = config / "remote-home"
    remote.mkdir()
    bin_dir = config / "fake-bin"
    bin_dir.mkdir()
    log = config / "ssh.log"
    # The stand-in host: asks the password through SSH_ASKPASS (as ssh does without a terminal) and runs the
    # command with sh in its own HOME when it is "pw".
    (bin_dir / "ssh").write_text(f"""#!{sys.executable}
import json, os, subprocess, sys
args = sys.argv[1:]
open({str(log)!r}, "a").write(json.dumps(args) + "\\n")
given = subprocess.run([os.environ["SSH_ASKPASS"], "Password:"], capture_output=True, text=True).stdout.strip()
if given != "pw":
    sys.stderr.write("user@127.0.0.1: Permission denied (publickey,password).\\r\\n")
    sys.exit(255)
sys.exit(subprocess.run(["sh", "-c", args[-1]], env={{"HOME": {str(remote)!r}, "PATH": "/usr/bin:/bin"}}).returncode)
""")
    (bin_dir / "ssh").chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    with pytest.raises(ValueError, match="wrong password"):
        h.install_key("mac", "nope")
    assert h.install_key("mac", "pw") == str(key)
    assert h.install_key("mac", "pw") == str(key)
    lines = (remote / ".ssh/authorized_keys").read_text().splitlines()
    assert lines == [(config / "home/.ssh/id_ed25519.pub").read_text().strip()], "once"
    args = json.loads(log.read_text().splitlines()[-1])
    assert "BatchMode=no" in args and "PubkeyAuthentication=no" in args and "pw" not in " ".join(args)


@needs_openssh
def test_install_key_makes_a_key_when_there_is_none(config, monkeypatch):
    remote = config / "remote-home"
    remote.mkdir()
    bin_dir = config / "fake-bin"
    bin_dir.mkdir()
    (bin_dir / "ssh").write_text(f"""#!{sys.executable}
import os, subprocess, sys
args = sys.argv[1:]
if "-G" in args:  # (no IdentityFile of its own: the defaults, none of which exists)
    print("identityfile ~/.ssh/id_rsa\\nidentityfile ~/.ssh/id_ed25519")
    sys.exit(0)
assert subprocess.run([os.environ["SSH_ASKPASS"], "Password:"], capture_output=True, text=True).stdout.strip() == "pw"
sys.exit(subprocess.run(["sh", "-c", args[-1]], env={{"HOME": {str(remote)!r}, "PATH": "/usr/bin:/bin"}}).returncode)
""")
    (bin_dir / "ssh").chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    assert h.key_state("mac")["identity"] is None
    with pytest.raises(ValueError, match="no SSH key here"):
        h.install_key("mac", "pw")
    made = config / "home/.ssh/id_ed25519"
    assert h.install_key("mac", "pw", create=True) == str(made)
    assert made.is_file() and (remote / ".ssh/authorized_keys").read_text().strip() == \
        (config / "home/.ssh/id_ed25519.pub").read_text().strip()
