"""The SSH MCP server (sandbox/ssh_mcp.py, `sandbox-ai ssh-keys`, docs/design/ssh-keys.md): its policy and its tools.
Nothing here starts ssh or a container: the server's Runner is a fake that records the argv it was given. Hosts are
example names and documentation addresses (192.0.2.0/24), paths /home/USER."""
import base64
import importlib.util
import json
import os
from pathlib import Path
import re
import stat

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("ssh_mcp_for_tests", ROOT / "sandbox" / "ssh_mcp.py")
ssh = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ssh)

KEY = bytes(range(32, 64))  # (any 32 bytes: a host key's blob here)
HOSTKEY = base64.b64encode(b"\0\0\0\x0bssh-ed25519\0\0\0\x20" + KEY).decode()
OTHER = base64.b64encode(b"\0\0\0\x0bssh-ed25519\0\0\0\x20" + bytes(32)).decode()
PRINT = ssh.fingerprint(HOSTKEY)
HEAD = "-----BEGIN "  # (a key's first line is put together: no file of this repository holds one whole)
BEGIN = HEAD.encode()


class Fake(ssh.Runner):
    def __init__(self, answers=None):
        self.calls, self.saved, self.answers = [], [], answers or []

    def run(self, argv, stdin=None, timeout=60, limit=0, env=None):
        self.calls.append({"argv": argv, "stdin": stdin, "timeout": timeout})
        if argv[0] == "ssh-keyscan":
            return ssh.Result(0, f"example.org ssh-ed25519 {HOSTKEY}\n".encode())
        return self.answers.pop(0) if self.answers else ssh.Result(0, b"ok\n")

    def save(self, argv, path, limit, timeout=60):
        self.saved.append({"argv": argv, "path": path, "limit": limit})
        data = self.answers.pop(0) if self.answers else b"data"
        if isinstance(data, ssh.Result):
            return data
        Path(path).write_bytes(data[:limit])
        return ssh.Result(0, b"", b"", len(data) > limit)


def server(tmp_path, runner=None, pinned=True, **config):
    work = tmp_path / "work"
    work.mkdir(exist_ok=True)
    base = {"key": "web", "targets": ["deploy@example.org", "192.0.2.10:2222"],
            "known_hosts": [f"example.org ssh-ed25519 {HOSTKEY}"] if pinned else [], **config}
    return ssh.Server(base, tmp_path / "key", tmp_path / "state", runner or Fake(), work=str(work))


def text(result):
    return result["content"][0]["text"]


# --- targets -------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("target, parts", [("example.org", (None, "example.org", 22)),
                                           ("deploy@Example.org:2222", ("deploy", "example.org", 2222)),
                                           ("192.0.2.7:22", (None, "192.0.2.7", 22)),
                                           ("root@[2001:db8::1]:2200", ("root", "2001:db8::1", 2200))])
def test_a_target_has_user_host_and_port(target, parts):
    assert ssh.target_parts(target) == parts


@pytest.mark.parametrize("bad", ["", "-oProxyCommand=x", "host name", "example.org:0", "example.org:99999", "a@b@c",
                                 "example.org:x", "ex;ample.org", "$(id)@example.org"])
def test_a_target_is_never_an_option_or_a_shell_word(bad):
    with pytest.raises(ValueError):
        ssh.target_parts(bad)


@pytest.mark.parametrize("host", ["github.com", "GitHub.com", "ssh.github.com", "gist.github.com", "gitlab.com",
                                  "bitbucket.org", "codeberg.org", "altssh.gitlab.com"])
def test_public_git_hosts_are_never_targets(host, tmp_path):
    assert ssh.public_git_host(host)
    with pytest.raises(ValueError, match="public Git host"):
        server(tmp_path, targets=[f"git@{host}"])


def test_a_host_that_only_ends_alike_is_no_public_git_host():
    assert ssh.public_git_host("notgithub.com") is None and ssh.public_git_host("github.com.example.org") is None


# --- what is read freely --------------------------------------------------------------------------------------------

@pytest.mark.parametrize("command", ["ls", "ls -la /var/log", "cat /etc/os-release", "head -n 20 /var/log/syslog",
                                     "tail -n 100 /var/log/app.log", "grep -r error /var/log/app", "grep 'two words' a.txt",
                                     "find /var/log -name app.log", "stat /etc/hostname", "df -h", "du -sh /srv", "ps aux",
                                     "uptime", "uname -a", "id", "whoami", "systemctl status nginx", "journalctl -u nginx -n 50",
                                     "git log --oneline -5", "git status", "git diff HEAD~1"])
def test_reading_commands_run_without_a_question(command):
    assert ssh.safe_command(command) == "allow"


@pytest.mark.parametrize("command", [
    "ls; rm -rf /", "ls && id", "ls | sh", "ls > /etc/x", "ls < /etc/passwd", "cat `id`", "cat $(id)", "cat ${HOME}/x",
    "ls\nid", "cat $HOME/.profile", "ls *", "ls ?", "ls [a]", "echo hi", "rm -rf /", "systemctl restart nginx",
    "systemctl stop nginx", "git push", "git commit -m x", "git -c core.pager=sh log", "git log --output=/tmp/x",
    "find / -exec id {} ;", "find / -delete", "find / -fprint /tmp/x", "journalctl --vacuum-size=1M", "journalctl --rotate",
    "grep -r 'a|b' /", "cat 'x;y'", "cat \"$x\"", "ls #x", "ls \\x", "sudo ls", "docker ps", "", "  ",
    "ls {a,b}", "git diff --ext-diff", "systemctl status nginx; id"])
def test_everything_else_is_asked(command):
    assert ssh.safe_command(command) == "ask"


def test_the_modes_of_commands():
    assert ssh.safe_command("ls", "ask-all") == "ask"
    assert ssh.safe_command("rm -rf /", "free") == "allow"
    assert ssh.safe_command("docker ps -a", "allowlist", ["docker ps"]) == "allow"
    assert ssh.safe_command("docker rm x", "allowlist", ["docker ps"]) == "ask"
    assert ssh.safe_command("docker ps; id", "allowlist", ["docker ps"]) == "ask"
    assert ssh.safe_command("ls", "allowlist", []) == "ask"


def test_the_read_free_pattern_is_one_regular_expression_the_gateway_can_use():
    assert re.fullmatch(ssh.READ_FREE, "ls -la /tmp") and not re.fullmatch(ssh.READ_FREE, "ls; id")


# --- keys and credentials -------------------------------------------------------------------------------------------

@pytest.mark.parametrize("path", ["~/.ssh/id_rsa", "/home/USER/.ssh/authorized_keys", "/home/USER/.ssh", "id_ed25519",
                                  "/srv/tls/server.pem", "cert.KEY", "/srv/x/store.p12", "/srv/app/.env", "/srv/app/.env.production",
                                  "/home/USER/.netrc", "/home/USER/.git-credentials", "/srv/vault.kdbx", "/srv/credentials.json",
                                  "/srv/api-token.txt", "/etc/shadow", "/home/USER/.aws/credentials", "/home/USER/.kube/config",
                                  "/home/USER/.config/gcloud/credentials.db", "/home/USER/.docker/config.json",
                                  "/home/USER/x/../.ssh/id_rsa", "/home/USER/.gnupg/secring.gpg", "~/.npmrc", "/srv/id_anything"])
def test_a_transfer_of_a_key_like_path_is_refused(path):
    assert ssh.key_like_path(path)


@pytest.mark.parametrize("path", ["/srv/app/index.html", "/var/log/syslog", "README.md", "/srv/tokens-are-not/here.txt",
                                  "/home/USER/project/main.py", "/srv/monkey.txt", "/srv/environment.md", "/srv/keyboard.txt"])
def test_an_ordinary_path_is_no_key(path):
    assert ssh.key_like_path(path) is None


@pytest.mark.parametrize("command", ["cat ~/.ssh/id_rsa", "base64 /home/USER/.ssh/id_ed25519", "cat /home/USER/.ssh/*",
                                     "tar c ~/.ssh", "cat /srv/app/.env", "cp /etc/shadow /tmp/x", "cat /srv/tls/key.pem",
                                     "grep x '/srv/api-token.txt'", "cat ./credentials.json", "cat ~/.aws/credentials",
                                     "head /home/USER/.git-credentials", "cat '/home/USER/.s''sh/id_rsa'"])
def test_a_command_that_prints_such_a_file_is_refused(command):
    assert ssh.key_like_command(command)


@pytest.mark.parametrize("command", ["grep token /var/log/app.log", "ls /srv", "systemctl status ssh", "ps aux | grep sshd",
                                     "cat /var/log/auth.log", "grep credentials README"])
def test_a_word_that_is_no_path_is_no_key(command):
    assert ssh.key_like_command(command) is None


def test_the_secret_guard_of_an_upload_finds_a_private_key_and_a_secret_of_the_run():
    assert ssh.guard_findings(b"x\n" + BEGIN + b"OPENSSH PRIVATE KEY-----\nabc", None)
    assert ssh.guard_findings(b"token=ghp_" + b"abcdefghij" * 3 + b"abcdef", {"shapes": [["github-token", "ghp_[A-Za-z0-9]{36}"]]})
    assert ssh.guard_findings(b"a hunter2hunter2 b", {"forms": [["hunter2hunter2", "env:PW", "plain"]]})
    assert ssh.guard_findings(b"nothing to see", {"forms": [["hunter2hunter2", "env:PW", "plain"]]}) == []


# --- the ssh client -------------------------------------------------------------------------------------------------

def test_the_ssh_argv_has_no_forwarding_no_proxy_no_agent_and_no_configuration(tmp_path):
    argv = ssh.ssh_argv("deploy@example.org:2222", "/tmp/k/key", "/tmp/k/known", "ls -la")
    joined = " ".join(argv)
    assert argv[0] == "ssh" and argv[1:3] == ["-F", "/dev/null"] and "-T" in argv
    assert argv[argv.index("-i") + 1] == "/tmp/k/key" and argv[argv.index("-p") + 1] == "2222"
    assert argv[argv.index("-l") + 1] == "deploy"
    for forbidden in ("-A", "-L", "-R", "-D", "-W", "-J", "-X", "-Y", "-w"):
        assert forbidden not in argv
    for option in ("StrictHostKeyChecking=yes", "ClearAllForwardings=yes", "ForwardAgent=no", "IdentityAgent=none",
                   "ProxyCommand=none", "ProxyJump=none", "BatchMode=yes", "IdentitiesOnly=yes", "PasswordAuthentication=no",
                   "ControlMaster=no", "PermitLocalCommand=no", "UserKnownHostsFile=/tmp/k/known", "GlobalKnownHostsFile=/dev/null"):
        assert option in joined, option
    assert argv[-3:] == ["--", "example.org", "ls -la"]  # the host after --: nothing in it is an option


def test_a_host_that_looks_like_an_option_never_reaches_ssh():
    with pytest.raises(ValueError):
        ssh.ssh_argv("-oProxyCommand=id", "k", "h", "x")


# --- the tools ------------------------------------------------------------------------------------------------------

def test_exec_runs_the_command_through_ssh_and_returns_status_and_output(tmp_path):
    run = Fake([ssh.Result(3, b"out\n", b"err\n")])
    result = server(tmp_path, run).call("ssh_exec", {"target": "deploy@example.org", "command": "ls -la /srv"})
    assert run.calls[0]["argv"][-3:] == ["--", "example.org", "ls -la /srv"]
    assert result["isError"] and "exit status: 3" in text(result) and "out" in text(result) and "err" in text(result)
    assert result["structuredContent"]["exit_status"] == 3


def test_a_target_that_is_not_listed_is_refused_by_name(tmp_path):
    run = Fake()
    result = server(tmp_path, run).call("ssh_exec", {"target": "example.net", "command": "id"})
    assert text(result).startswith(ssh.REFUSED + " ssh-target-unknown") and run.calls == []
    result = server(tmp_path, run).call("ssh_exec", {"target": "-oProxyCommand=id", "command": "id"})
    assert "ssh-target-unknown" in text(result) and run.calls == []


def test_a_command_that_prints_a_key_is_refused_and_never_sent(tmp_path):
    run = Fake()
    result = server(tmp_path, run).call("ssh_exec", {"target": "deploy@example.org", "command": "cat ~/.ssh/id_rsa"})
    assert text(result).startswith(ssh.REFUSED + " ssh-key-like-command") and run.calls == []
    assert result["structuredContent"] == {"refused": "ssh-key-like-command"}


def test_transfers_free_lifts_the_key_checks_only_there(tmp_path):
    run = Fake()
    result = server(tmp_path, run, transfers="free").call("ssh_exec", {"target": "deploy@example.org", "command": "cat ~/.ssh/id_rsa"})
    assert not result["isError"] and run.calls


def test_a_host_whose_key_is_not_pinned_is_not_reached(tmp_path):
    run = Fake()
    result = server(tmp_path, run, pinned=False).call("ssh_exec", {"target": "deploy@example.org", "command": "id"})
    assert result["isError"] and "not pinned" in text(result) and not any(c["argv"][0] == "ssh" for c in run.calls)


def test_targets_show_the_fingerprints_of_a_key_that_is_not_pinned(tmp_path):
    result = server(tmp_path, Fake(), pinned=False).call("ssh_targets", {})
    assert PRINT in text(result) and "NOT pinned" in text(result)
    rows = {row["target"]: row for row in result["structuredContent"]["targets"]}
    assert rows["deploy@example.org"]["pinned"] is False and rows["deploy@example.org"]["offered"][0]["fingerprint"] == PRINT


def test_pinning_needs_the_fingerprint_the_target_really_offers(tmp_path):
    run = Fake()
    one = server(tmp_path, run, pinned=False)
    wrong = one.call("ssh_pin_host", {"target": "deploy@example.org", "fingerprint": ssh.fingerprint(OTHER)})
    assert "ssh-hostkey-mismatch" in text(wrong) and not one.is_pinned("deploy@example.org")
    bad = one.call("ssh_pin_host", {"target": "deploy@example.org", "fingerprint": "md5:aa"})
    assert bad["isError"] and not one.is_pinned("deploy@example.org")
    good = one.call("ssh_pin_host", {"target": "deploy@example.org", "fingerprint": PRINT})
    assert not good["isError"] and one.is_pinned("deploy@example.org")
    assert one.call("ssh_exec", {"target": "deploy@example.org", "command": "id"})["isError"] is False


def test_a_known_host_of_a_name_pins_its_other_ports_too(tmp_path):
    one = server(tmp_path, targets=["example.org:2222"], known_hosts=[f"example.org ssh-ed25519 {HOSTKEY}"])
    assert one.is_pinned("example.org:2222")


def test_list_quotes_the_path(tmp_path):
    run = Fake()
    server(tmp_path, run).call("ssh_list", {"target": "deploy@example.org", "remote_path": "/srv/my dir; id"})
    assert run.calls[0]["argv"][-1] == "ls -la -- '/srv/my dir; id'"
    server(tmp_path, run).call("ssh_list", {"target": "deploy@example.org", "remote_path": "~/logs"})
    assert run.calls[1]["argv"][-1] == "ls -la -- ~/logs"


def test_upload_sends_a_file_of_the_workspace_and_nothing_else(tmp_path):
    run = Fake()
    one = server(tmp_path, run)
    (tmp_path / "work" / "app.tar").write_bytes(b"payload")
    result = one.call("ssh_upload", {"target": "deploy@example.org", "local_path": "app.tar", "remote_path": "/srv/app.tar"})
    assert not result["isError"] and run.calls[0]["stdin"] == b"payload"
    assert run.calls[0]["argv"][-1] == "cat > /srv/app.tar.sandbox-ai-part && mv -f -- /srv/app.tar.sandbox-ai-part /srv/app.tar"
    for path in ("/etc/passwd", "../outside", "/home/USER/.bashrc"):
        refused = one.call("ssh_upload", {"target": "deploy@example.org", "local_path": path, "remote_path": "/srv/x"})
        assert "ssh-path-outside-workspace" in text(refused), path


def test_upload_refuses_keys_big_files_and_secrets(tmp_path):
    run = Fake()
    one = server(tmp_path, run, max_transfer=40, guard={"forms": [["hunter2hunter2", "env:PW", "plain"]]})
    work = tmp_path / "work"
    (work / "id_rsa").write_bytes(b"x")
    (work / "big.bin").write_bytes(b"x" * 41)
    (work / "notes.txt").write_bytes(b"a hunter2hunter2")
    (work / "pk.txt").write_bytes(BEGIN + b"OPENSSH PRIVATE KEY-----")
    (work / "ok.txt").write_bytes(b"fine")
    base = {"target": "deploy@example.org", "remote_path": "/srv/x"}
    assert "ssh-key-like-path" in text(one.call("ssh_upload", {**base, "local_path": "id_rsa"}))
    assert "ssh-key-like-path" in text(one.call("ssh_upload", {**base, "local_path": "ok.txt", "remote_path": "~/.ssh/authorized_keys"}))
    assert "ssh-size-limit" in text(one.call("ssh_upload", {**base, "local_path": "big.bin"}))
    assert "ssh-secret-in-upload" in text(one.call("ssh_upload", {**base, "local_path": "notes.txt", "remote_path": "/srv/n"}))
    assert "ssh-secret-in-upload" in text(one.call("ssh_upload", {**base, "local_path": "pk.txt", "remote_path": "/srv/n"}))
    assert run.calls == []


def test_a_symlink_out_of_the_workspace_is_no_way_out(tmp_path):
    run = Fake()
    one = server(tmp_path, run)
    (tmp_path / "secret.txt").write_text("x")
    os.symlink(tmp_path / "secret.txt", tmp_path / "work" / "link.txt")
    result = one.call("ssh_upload", {"target": "deploy@example.org", "local_path": "link.txt", "remote_path": "/srv/x"})
    assert "ssh-path-outside-workspace" in text(result) and run.calls == []


def test_a_name_swapped_for_a_link_between_the_check_and_the_open_is_no_way_to_the_key(tmp_path, monkeypatch):
    """The workspace is the agent's too: it may put a link to the key's file where the check saw a plain file. Opened without
    following a link and looked at where the descriptor really points, such a file is never read, never overwritten."""
    run = Fake()
    one = server(tmp_path, run)
    key = tmp_path / "key-file"
    key.write_text("the key")
    work = tmp_path / "work"
    link = work / "late.txt"
    os.symlink(key, link)
    monkeypatch.setattr(one, "local_file", lambda path, must_exist: str(link))  # (what the check let through, then swapped)
    result = one.call("ssh_upload", {"target": "deploy@example.org", "local_path": "late.txt", "remote_path": "/srv/x"})
    assert result["isError"] and run.calls == [], "a link is not followed"
    outside = tmp_path / "outside.txt"
    outside.write_text("not in the workspace")
    monkeypatch.setattr(one, "local_file", lambda path, must_exist: str(outside))  # (a plain file elsewhere: let through)
    refused = one.call("ssh_upload", {"target": "deploy@example.org", "local_path": "x.txt", "remote_path": "/srv/x"})
    assert "ssh-path-outside-workspace" in text(refused) and run.calls == []


def test_a_download_never_writes_through_a_link_that_took_the_place_of_its_folder_or_its_file(tmp_path, monkeypatch):
    run = Fake([b"payload", b"payload"])
    one = server(tmp_path, run)
    key = tmp_path / "key-file"
    key.write_text("the key")
    work = tmp_path / "work"
    (work / "d").mkdir()
    # the folder swapped for a link to a folder outside, after the check
    (tmp_path / "elsewhere").mkdir()
    shutil_rmtree = __import__("shutil").rmtree
    shutil_rmtree(work / "d")
    os.symlink(tmp_path / "elsewhere", work / "d")
    monkeypatch.setattr(one, "local_file", lambda path, must_exist: str(work / "d" / "got.txt"))
    result = one.call("ssh_download", {"target": "deploy@example.org", "remote_path": "/srv/a", "local_path": "d/got.txt"})
    assert "ssh-path-outside-workspace" in text(result) or result["isError"]
    assert list((tmp_path / "elsewhere").iterdir()) == [] and key.read_text() == "the key"
    # a name that is a link (to the key): the part is renamed over the name, never written through it
    os.unlink(work / "d")
    (work / "d").mkdir()
    os.symlink(key, work / "d" / "got.txt")
    result = one.call("ssh_download", {"target": "deploy@example.org", "remote_path": "/srv/a", "local_path": "d/got.txt"})
    assert result["isError"] and key.read_text() == "the key"


def test_the_runner_saves_into_a_file_never_through_a_link(tmp_path):
    target = tmp_path / "target"
    target.write_text("kept")
    link = tmp_path / "part"
    os.symlink(target, link)
    with pytest.raises(OSError):
        ssh.Runner().save(["true"], str(link), 100)
    assert target.read_text() == "kept"


def test_transfers_off_refuses_both_ways(tmp_path):
    one = server(tmp_path, transfers="off")
    (tmp_path / "work" / "a").write_text("x")
    assert "ssh-transfers-off" in text(one.call("ssh_upload", {"target": "deploy@example.org", "local_path": "a", "remote_path": "/srv/a"}))
    assert "ssh-transfers-off" in text(one.call("ssh_download", {"target": "deploy@example.org", "remote_path": "/srv/a", "local_path": "a"}))


def test_download_lands_in_the_workspace_whole_or_not_at_all(tmp_path):
    run = Fake([b"hello"])
    one = server(tmp_path, run)
    result = one.call("ssh_download", {"target": "deploy@example.org", "remote_path": "/var/log/app.log", "local_path": "logs/app.log"})
    assert not result["isError"] and (tmp_path / "work" / "logs" / "app.log").read_bytes() == b"hello"
    assert run.saved[0]["argv"][-1] == "cat -- /var/log/app.log" and run.saved[0]["limit"] == ssh.DEFAULT_MAX_TRANSFER
    assert not list((tmp_path / "work" / "logs").glob("*.sandbox-ai-part"))


def test_a_download_over_the_limit_is_cut_and_nothing_is_kept(tmp_path):
    run = Fake([b"x" * 50])
    one = server(tmp_path, run, max_transfer=10)
    result = one.call("ssh_download", {"target": "deploy@example.org", "remote_path": "/srv/big", "local_path": "big"})
    assert "ssh-size-limit" in text(result)
    assert list((tmp_path / "work").iterdir()) == []


def test_a_download_never_leaves_the_workspace_or_takes_a_key(tmp_path):
    run = Fake()
    one = server(tmp_path, run)
    base = {"target": "deploy@example.org"}
    assert "ssh-path-outside-workspace" in text(one.call("ssh_download", {**base, "remote_path": "/srv/a", "local_path": "/home/USER/.bashrc"}))
    assert "ssh-key-like-path" in text(one.call("ssh_download", {**base, "remote_path": "/home/USER/.ssh/id_rsa", "local_path": "k"}))
    assert "ssh-key-like-path" in text(one.call("ssh_download", {**base, "remote_path": "/srv/a", "local_path": "x/id_ed25519"}))
    assert run.saved == []


def test_unknown_tools_and_bad_arguments(tmp_path):
    one = server(tmp_path)
    with pytest.raises(ValueError):
        one.call("ssh_forward", {})
    assert one.call("ssh_exec", {"target": "deploy@example.org", "command": ""})["isError"]
    assert one.call("ssh_exec", {"target": "deploy@example.org", "command": "id", "timeout": 9999})["isError"]
    assert one.call("ssh_exec", {"target": "deploy@example.org", "command": "id", "timeout": True})["isError"]


# --- the key in memory -----------------------------------------------------------------------------------------------

PRIVATE = HEAD + "OPENSSH PRIVATE KEY-----\nb3BlbnNzaC1rZXk=\n-----END OPENSSH PRIVATE KEY-----"


def test_the_key_goes_into_a_file_of_mode_0400_and_out_of_the_environment(tmp_path):
    environ = {ssh.KEY_ENV: PRIVATE, "OTHER": "1"}
    path = ssh.take_key(environ, tmp_path / "k")
    assert ssh.KEY_ENV not in environ and environ["OTHER"] == "1"
    assert stat.S_IMODE(path.stat().st_mode) == 0o400 and stat.S_IMODE(path.parent.stat().st_mode) == 0o700
    assert path.read_text() == PRIVATE + "\n"


def test_a_key_kept_as_one_line_is_the_base64_of_its_file_or_its_text_with_backslash_n(tmp_path):
    """A secret is one line (sandbox-ai secrets): the key's file as base64, or its text with the line breaks as \\n."""
    for value in (base64.b64encode(PRIVATE.encode()).decode(), PRIVATE.replace("\n", "\\n"), PRIVATE, f"  {PRIVATE}\n"):
        environ = {ssh.KEY_ENV: value}
        path = ssh.take_key(environ, tmp_path / f"k{abs(hash(value))}")
        assert path.read_text() == PRIVATE + "\n" and stat.S_IMODE(path.stat().st_mode) == 0o400
    assert ssh.key_text(base64.b64encode((PRIVATE + "\n").encode()).decode()) == PRIVATE + "\n"


@pytest.mark.parametrize("value", [None, "", "not a key", base64.b64encode(b"just text").decode(), "###", HEAD + "ENCRYPTED PRIVATE KEY-----\nxx\n-----END ENCRYPTED PRIVATE KEY-----"])
def test_what_is_no_usable_key_is_refused(tmp_path, value):
    with pytest.raises(ValueError):
        ssh.take_key({ssh.KEY_ENV: value} if value is not None else {}, tmp_path / "k")


def test_the_key_never_appears_in_a_tools_text_or_argv(tmp_path):
    run = Fake()
    one = server(tmp_path, run)
    one.call("ssh_exec", {"target": "deploy@example.org", "command": "ls"})
    assert "b3BlbnNzaC1rZXk" not in json.dumps(run.calls)
    assert str(tmp_path / "key") in run.calls[0]["argv"]  # (its place, never its content)


# --- MCP ------------------------------------------------------------------------------------------------------------

def rpc(method, params=None, ident=1):
    return {"jsonrpc": "2.0", "id": ident, "method": method, **({"params": params} if params is not None else {})}


def test_the_tools_the_agent_sees(tmp_path):
    answer = ssh.handle(server(tmp_path), rpc("tools/list"))["result"]["tools"]
    assert [tool["name"] for tool in answer] == ["ssh_targets", "ssh_pin_host", "ssh_exec", "ssh_list", "ssh_upload", "ssh_download"]
    assert "ssh_targets lists it" in answer[2]["inputSchema"]["properties"]["target"]["description"]
    other = ssh.Server({"targets": ["root@192.0.2.99"]}, tmp_path / "key2", tmp_path / "state2")
    assert ssh.handle(other, rpc("tools/list"))["result"]["tools"] == answer, "a key's targets are no part of the definitions"


def test_a_call_over_mcp_answers_a_refusal_as_an_error_result(tmp_path):
    reply = ssh.handle(server(tmp_path), rpc("tools/call", {"name": "ssh_exec", "arguments": {"target": "evil.example", "command": "id"}}))
    assert reply["result"]["isError"] and reply["result"]["content"][0]["text"].startswith(ssh.REFUSED)
    unknown = ssh.handle(server(tmp_path), rpc("tools/call", {"name": "nope", "arguments": {}}))
    assert unknown["result"]["isError"]


def test_a_start_without_a_key_ends_with_a_reason(capsys):
    assert ssh.main({ssh.CONFIG_ENV: json.dumps({"targets": ["example.org"]})}) == 2
    assert "private key" in capsys.readouterr().err


PEM = (HEAD + "OPENSSH PRIVATE KEY-----\nAAAA\n-----END OPENSSH PRIVATE KEY-----\n").encode()


# --- review 2026-12-11 (final A): a key of the TARGET must not reach the agent by a read that names no key file --------

def test_a_recursive_grep_that_finds_a_key_of_the_target_is_refused_by_what_it_prints(tmp_path):
    # `grep -r "" /home/USER` runs at once (a recursive grep of logs is what it is for) and prints every file below the
    # folder - the target's own private keys among them - without one word of it naming a key: the output is judged.
    assert ssh.safe_command("grep -r '' /home/USER") == "allow"
    run = Fake([ssh.Result(0, b"/home/USER/.ssh/k:" + PEM, b"")])
    result = server(tmp_path, run).call("ssh_exec", {"target": "deploy@example.org", "command": "grep -r '' /home/USER"})
    assert text(result).startswith(ssh.REFUSED + " ssh-key-in-output") and "AAAA" not in json.dumps(result)


@pytest.mark.parametrize("command", ["cat /etc/ssh/ssh_host_ed25519_key", "cat /etc/ssh/ssh_host_rsa_key",
                                     "head -n 99 /etc/ssh/ssh_host_ecdsa_key", "cat ./ssh_host_dsa_key"])
def test_the_private_host_keys_of_a_target_are_keys_too(command):
    assert ssh.key_like_command(command)
    assert ssh.key_like_path(command.split()[-1])
    assert re.search(ssh.KEY_LIKE_COMMAND, command, re.I)  # (the gateway's rule is made of this very text)


def test_the_public_host_keys_of_a_target_are_no_secret():
    assert ssh.key_like_command("cat /etc/ssh/ssh_host_ed25519_key.pub") is None
    assert ssh.key_like_path("/etc/ssh/ssh_host_rsa_key.pub") is None


def test_a_private_key_in_the_output_of_a_command_is_never_given_to_the_agent(tmp_path):
    run = Fake([ssh.Result(0, b"hello\n" + PEM, b"")])
    result = server(tmp_path, run).call("ssh_exec", {"target": "deploy@example.org", "command": "tar xOf /srv/backup.tar"})
    assert result["isError"] and text(result).startswith(ssh.REFUSED + " ssh-key-in-output")
    assert "AAAA" not in json.dumps(result) and "PRIVATE KEY" not in text(result)


def test_a_private_key_in_stderr_is_never_given_to_the_agent_either(tmp_path):
    run = Fake([ssh.Result(1, b"", PEM)])
    result = server(tmp_path, run).call("ssh_exec", {"target": "deploy@example.org", "command": "ls /nowhere"})
    assert text(result).startswith(ssh.REFUSED + " ssh-key-in-output") and "AAAA" not in json.dumps(result)


def test_a_listing_is_judged_as_an_exec_is(tmp_path):
    run = Fake([ssh.Result(0, PEM, b"")])
    result = server(tmp_path, run).call("ssh_list", {"target": "deploy@example.org", "remote_path": "/srv"})
    assert text(result).startswith(ssh.REFUSED + " ssh-key-in-output")


def test_a_key_in_the_output_is_kept_where_the_key_policy_is_free(tmp_path):
    run = Fake([ssh.Result(0, PEM, b"")])
    result = server(tmp_path, run, transfers="free").call("ssh_exec", {"target": "deploy@example.org", "command": "cat k"})
    assert not result["isError"] and "PRIVATE KEY" in text(result)


def test_a_download_that_holds_a_private_key_is_removed_and_refused(tmp_path):
    run = Fake([b"first line\n" + PEM])
    srv = server(tmp_path, run)
    result = srv.call("ssh_download", {"target": "deploy@example.org", "remote_path": "/srv/backup.txt",
                                       "local_path": "got/backup.txt"})
    assert result["isError"] and text(result).startswith(ssh.REFUSED + " ssh-key-in-download")
    assert not (tmp_path / "work" / "got" / "backup.txt").exists()
    assert not list((tmp_path / "work" / "got").glob("*"))  # (no partial file is left)


def test_a_private_key_across_two_reads_of_a_download_is_found(tmp_path):
    run = Fake([b"x" * ((1 << 20) - 10) + PEM])
    result = server(tmp_path, run).call("ssh_download", {"target": "deploy@example.org", "remote_path": "/srv/big",
                                                         "local_path": "big"})
    assert text(result).startswith(ssh.REFUSED + " ssh-key-in-download") and not (tmp_path / "work" / "big").exists()
