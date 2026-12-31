"""`sandbox-ai ssh-keys` (sandbox/ssh_keys.py, docs/design/ssh-keys.md): the record of a key, its targets, the rules of the
MCP gateway made from its policy - judged by the gateway's own Ruleset - its server's definition, and the commands. No
key is ever read here: the secret check is a fake, hosts are example names and documentation addresses."""
import importlib.util
import json
import os
from pathlib import Path
import stat
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[1]
SANDBOX = ROOT / "sandbox"


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, SANDBOX / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


keys = load("ssh_keys_for_tests", "ssh_keys.py")
ssh = keys.server_module()
rt = load("runtime_for_ssh_keys_tests", "runtime.py")
m = load("mcp_for_ssh_keys_tests", "mcp.py")
BASE64 = "AAAAC3NzaC1lZDI1NTE5AAAAIAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    return tmp_path


def record(**more):
    return keys.checked_record({"name": "web", "secret": "WEB_KEY", "targets": ["deploy@www.example.org", "192.0.2.10:2222"],
                                "mode": "mcp", **more})


class Said(list):
    def __call__(self, text=""):
        self.append(text)


def run(*words, secret_ok=True, mode="mcp"):
    """`ssh-keys WORDS`; an add without --mode is made a key of MODE (mcp: most of these tests are about the MCP server; mode=None
    keeps the default of the command, proxy)."""
    out = Said()
    if mode and words[0] == "add" and "--mode" not in words:
        words = (*words, "--mode", mode)
    args = keys.parser().parse_args(list(words))
    status = keys.add(args, out, check_secret=lambda name: None if secret_ok else "no such secret") if args.command == "add" \
        else keys.main(list(words), out)
    return status, "\n".join(out)


# --- the record ---------------------------------------------------------------------------------------------------------

def test_the_default_mode_is_proxy_and_the_add_says_what_is_recorded(tmp_path):
    status, text = run("add", "web", "--secret", "WEB_KEY", "--for", "www.example.org", mode=None)
    assert status == 0 and keys.find("web")["mode"] == "proxy"
    text = " ".join(text.split())  # (wrapped at the terminal's width since review R4)
    assert "NOT redacted" in text and "redact_activity" in text and "watch a session live" in text and "TARGET's side" in text
    assert "sandbox-ai build ssh" in text


def test_a_record_without_a_mode_takes_proxy_and_one_with_a_mode_keeps_it():
    assert keys.checked_record({"name": "a", "secret": "S", "targets": ["www.example.org"]})["mode"] == "proxy"
    for mode in ("mcp", "agent", "proxy"):
        assert keys.checked_record({"name": "a", "secret": "S", "targets": ["www.example.org"], "mode": mode})["mode"] == mode


def test_a_record_is_kept_for_its_owner_alone_and_holds_no_key(tmp_path):
    status, text = run("add", "web", "--secret", "WEB_KEY", "--for", "deploy@www.example.org,192.0.2.10:2222")
    assert status == 0 and "--ssh-key web" in text
    file = keys.path()
    assert stat.S_IMODE(file.stat().st_mode) == 0o600
    data = json.loads(file.read_text())
    assert data["version"] == 1 and data["keys"][0]["secret"] == "WEB_KEY" and data["keys"][0]["mode"] == "mcp"
    assert "PRIVATE" not in file.read_text()
    assert keys.find("web")["targets"] == ["deploy@www.example.org", "192.0.2.10:2222"]


def test_a_secret_that_is_no_private_key_stops_the_add(tmp_path):
    with pytest.raises(ValueError, match="no such secret"):
        run("add", "web", "--secret", "WEB_KEY", "--for", "www.example.org", secret_ok=False)
    assert keys.load() == []


def test_the_way_to_keep_a_key_named_by_add_works_with_macos_base64_too(tmp_path, monkeypatch, capsys):
    """Live matrix B 2026-12-21 (macOS): `ssh-keys add` without the secret named `base64 -w0 KEYFILE | sandbox-ai
    secrets set NAME`; macOS's base64 has no -w ("base64: invalid argument"). The way named runs with GNU's and BSD's
    base64 alike (only stdin and stdout), and what it keeps is the key."""
    class Store:
        @staticmethod
        def get(name):
            return None
    monkeypatch.setattr(keys, "_store", Store, raising=False)
    assert keys.main(["add", "web", "--secret", "WEB_KEY", "--for", "www.example.org"]) == 1
    said = capsys.readouterr().err
    command = said.split("the base64 of the key's file): ", 1)[1].strip()
    assert "-w" not in command.split("|")[0], said
    bsd = tmp_path / "bin"
    bsd.mkdir()
    (bsd / "base64").write_text('#!/bin/sh\n[ $# -eq 0 ] || { echo "base64: invalid argument $1" >&2; exit 64; }\n'
                                'exec python3 -c "import base64,sys; '
                                "sys.stdout.write(base64.encodebytes(sys.stdin.buffer.read()).decode())\"\n")
    (bsd / "base64").chmod(0o755)
    key = "-----BEGIN " + "OPENSSH PRIVATE KEY-----\n" + "QUJD" * 40 + "\n-----END OPENSSH PRIVATE KEY-----\n"
    (tmp_path / "KEYFILE").write_text(key)
    pipeline = command.split("| sandbox-ai secrets set")[0]
    kept = subprocess.run(["sh", "-c", pipeline], cwd=tmp_path, capture_output=True, text=True,
                          env={"PATH": f"{bsd}:/usr/bin:/bin"})
    assert kept.returncode == 0 and "\n" not in kept.stdout.strip(), kept.stderr
    assert keys.server_module().key_text(kept.stdout) == key


def test_the_secret_check_reads_the_key_and_never_says_it(monkeypatch):
    class Store:
        values = {"PLAIN": "hello", "PASS": "-----BEGIN " + "ENCRYPTED PRIVATE KEY-----\nxx", "OK": "-----BEGIN " + "OPENSSH PRIVATE KEY-----\nx"}

        @staticmethod
        def get(name):
            return Store.values.get(name)
    monkeypatch.setattr(keys, "_store", Store, raising=False)
    assert "not a private key" in keys.secret_problem("PLAIN") and "passphrase" in keys.secret_problem("PASS")
    assert "no secret" in keys.secret_problem("NONE") and keys.secret_problem("OK") is None
    assert "hello" not in keys.secret_problem("PLAIN")


def test_a_second_add_needs_replace(tmp_path):
    run("add", "web", "--secret", "A_KEY", "--for", "www.example.org")
    with pytest.raises(ValueError, match="--replace"):
        run("add", "web", "--secret", "B_KEY", "--for", "www.example.org")
    run("add", "web", "--secret", "B_KEY", "--for", "www.example.org", "--replace")
    assert [k["secret"] for k in keys.load()] == ["B_KEY"]


@pytest.mark.parametrize("targets", ["github.com", "git@github.com:22", "gitlab.com", "ssh.github.com", "bitbucket.org",
                                     "codeberg.org", "huggingface.co", "x@altssh.gitlab.com"])
def test_a_public_git_host_is_never_a_target(targets):
    with pytest.raises(ValueError, match="public Git host"):
        keys.checked_targets(targets)


@pytest.mark.parametrize("targets", ["", ",", "myserver", "-oProxyCommand=x", "a b.example.org", "www.example.org:0"])
def test_a_target_is_a_name_with_a_dot_or_an_address(targets):
    with pytest.raises(ValueError):
        keys.checked_targets(targets)


def test_targets_are_listed_once_and_bounded():
    assert keys.checked_targets("www.example.org, www.example.org,192.0.2.7") == ["www.example.org", "192.0.2.7"]
    with pytest.raises(ValueError, match="at most"):
        keys.checked_targets([f"h{i}.example.org" for i in range(40)])


def test_the_names_of_keys_and_secrets_are_checked():
    for bad in ("Web", "w" * 40, "a b", "a.b"):
        with pytest.raises(ValueError):
            run("add", bad, "--secret", "K", "--for", "www.example.org")
    with pytest.raises(ValueError):
        run("add", "web", "--secret", "not valid", "--for", "www.example.org")


def test_a_known_host_must_name_a_target():
    ok = keys.checked_known_host(f"WWW.example.org ssh-ed25519 {BASE64}", ["deploy@www.example.org"])
    assert ok.startswith("www.example.org ssh-ed25519 ")
    assert keys.checked_known_host(f"[192.0.2.10]:2222 ssh-ed25519 {BASE64}", ["192.0.2.10:2222"])
    for bad in (f"other.example.org ssh-ed25519 {BASE64}", "www.example.org ssh-ed25519", f"www.example.org nokey {BASE64}",
                "www.example.org ssh-ed25519 !!!"):
        with pytest.raises(ValueError):
            keys.checked_known_host(bad, ["deploy@www.example.org"])


def test_commands_transfers_and_sizes(tmp_path):
    allow = tmp_path / "allow.txt"
    allow.write_text("# what this key may run\ndocker ps\nsystemctl   status\n\nls  # a comment\n")
    assert keys.read_allowlist(allow) == ["docker ps", "systemctl status", "ls"]
    status, _ = run("add", "web", "--secret", "K", "--for", "www.example.org", "--commands", "allowlist", str(allow),
                    "--transfers", "off", "--max-transfer", "10M", "--mode", "agent")
    key = keys.find("web")
    assert (key["commands"], key["transfers"], key["max_transfer"], key["mode"]) == ("allowlist", "off", 10 << 20, "agent")
    for bad in (["--commands", "allowlist"], ["--commands", "free", str(allow)], ["--commands", "sometimes"],
                ["--max-transfer", "lots"], ["--max-transfer", "0"], ["--max-transfer", "9999G"]):
        with pytest.raises(ValueError):
            run("add", "x", "--secret", "K", "--for", "www.example.org", *bad)
    assert keys.parse_size("1G") == 1 << 30 and keys.parse_size("512") == 512 and keys.parse_size("50MiB") == 50 << 20


def test_an_allow_list_holds_plain_words_only(tmp_path):
    for bad in (["ls; id"], ["$(id)"], ["ls", "rm *"]):
        with pytest.raises(ValueError):
            keys.checked_allowlist(bad)


def test_list_show_and_remove(tmp_path):
    run("add", "web", "--secret", "WEB_KEY", "--for", "www.example.org")
    _, listed = run("list")
    assert listed.splitlines()[1].split()[:3] == ["web", "mcp", "WEB_KEY"] and listed.endswith("www.example.org")
    as_json = json.loads(run("list", "--json")[1])
    assert as_json[0]["name"] == "web"
    _, shown = run("show", "web")
    assert "ssh-web" in shown and "ssh-target-unknown" in shown
    assert json.loads(run("show", "web", "--json")[1])["server"] == "ssh-web"
    run("remove", "web")
    assert keys.load() == []
    with pytest.raises(ValueError, match="no SSH key"):
        keys.find("web")


def test_a_damaged_or_open_record_is_refused(tmp_path):
    file = keys.path()
    file.parent.mkdir(parents=True)
    file.write_text("{}")
    os.chmod(file, 0o644)
    with pytest.raises(ValueError, match="0600"):
        keys.load()
    os.chmod(file, 0o600)
    with pytest.raises(ValueError, match="version 1"):
        keys.load()


# --- the rules of the gateway --------------------------------------------------------------------------------------------

def judge(key, tool, **arguments):
    rules = keys.rules(key)
    verdict = rt.Ruleset([{"name": "ssh-web (its own rules)", **rt.Ruleset.validated(rules, "rules")}]).mcp(
        keys.server_name(key["name"]), tool, arguments)
    return verdict["decision"], verdict["rule"], verdict["reason"]


T = "deploy@www.example.org"


def test_the_rules_are_valid_for_the_gateway_and_name_only_their_server():
    for mode in keys.COMMANDS[:2] + ("free",):
        key = record(commands=mode)
        found = m.checked_own_rules(keys.rules(key), "ssh-web")
        assert {item["server"] for item in found["mcp"]} == {"ssh-web"}
    key = record(commands="allowlist", allowlist=["docker ps"])
    assert m.checked_own_rules(keys.rules(key), "ssh-web")


@pytest.mark.parametrize("command", ["ls -la /var/log", "cat /etc/os-release", "systemctl status nginx", "git log --oneline",
                                     "journalctl -u nginx -n 5", "grep -r error /var/log/app", "df -h"])
def test_what_only_reads_runs_without_a_question(command):
    assert judge(record(), "ssh_exec", target=T, command=command)[0] == "allow"


@pytest.mark.parametrize("command", ["rm -rf /srv/app", "systemctl restart nginx", "ls; id", "cat /etc/passwd > /tmp/x",
                                     "find / -delete", "echo $(id)", "git push", "ls | sh", "sudo reboot"])
def test_everything_else_is_asked_with_the_whole_command(command):
    decision, rule, _ = judge(record(), "ssh_exec", target=T, command=command)
    assert (decision, rule) == ("ask", "ssh-exec-asks")


def test_the_gateway_and_the_server_judge_alike(tmp_path):
    corpus = ["ls", "ls -la /srv", "rm -rf /", "cat /etc/hostname", "ls; id", "grep 'a b' f", "grep -r 'a|b' .", "find . -exec id {} ;",
              "systemctl status ssh", "systemctl stop ssh", "git diff --output=x", "git log -5", "uptime", "journalctl --vacuum-size=1M",
              "cat $HOME/x", "ls ~/projects", "ps aux", "echo hi", "df", "du -sh .", "id", "whoami", "stat /", "tail -n 5 f", "head f"]
    key = record()
    for command in corpus:
        decision = judge(key, "ssh_exec", target=T, command=command)[0]
        assert decision == ssh.safe_command(command, "read-free"), command


def test_ask_all_asks_even_for_a_read_and_free_asks_for_nothing():
    assert judge(record(commands="ask-all"), "ssh_exec", target=T, command="ls")[0] == "ask"
    assert judge(record(commands="free"), "ssh_exec", target=T, command="rm -rf /srv/x")[0] == "allow"
    assert judge(record(commands="free", transfers="no-secrets"), "ssh_exec", target=T, command="cat ~/.ssh/id_rsa")[0] == "deny"


def test_an_allow_list_runs_its_commands_without_a_question():
    key = record(commands="allowlist", allowlist=["docker ps", "systemctl status"])
    assert judge(key, "ssh_exec", target=T, command="docker ps -a")[0] == "allow"
    assert judge(key, "ssh_exec", target=T, command="docker rm x")[0] == "ask"
    assert judge(key, "ssh_exec", target=T, command="ls")[0] == "ask"
    assert judge(key, "ssh_exec", target=T, command="docker ps; id")[0] == "ask"


def test_a_target_outside_the_list_is_refused_for_every_tool():
    for tool, arguments in (("ssh_exec", {"command": "ls"}), ("ssh_list", {"remote_path": "/"}),
                            ("ssh_upload", {"local_path": "a", "remote_path": "/a"}), ("ssh_download", {"local_path": "a", "remote_path": "/a"}),
                            ("ssh_pin_host", {"fingerprint": "SHA256:x"})):
        decision, rule, reason = judge(record(), tool, target="evil.example.net", **arguments)
        assert (decision, rule) == ("deny", "ssh-target-unknown") and reason.startswith("ssh-refused ssh-target-unknown")
    assert judge(record(), "ssh_exec", target="-oProxyCommand=id", command="ls")[:2] == ("deny", "ssh-target-unknown")
    assert judge(record(), "ssh_targets")[0] == "allow"


@pytest.mark.parametrize("command", ["cat ~/.ssh/id_rsa", "base64 /home/USER/.ssh/id_ed25519", "cat /srv/app/.env", "cp /etc/shadow /tmp/x",
                                     "cat /srv/tls/key.pem", "ls -la ~/.aws/credentials", "tar c ~/.ssh"])
def test_a_command_that_prints_a_key_is_refused_before_it_could_be_asked(command):
    assert judge(record(), "ssh_exec", target=T, command=command)[:2] == ("deny", "ssh-key-like-command")
    assert ssh.key_like_command(command)  # (the server refuses what the gateway does)


@pytest.mark.parametrize("path", ["~/.ssh/id_rsa", "/srv/tls/server.pem", "/srv/app/.env", "/home/USER/.netrc", "id_ed25519",
                                  "/etc/shadow", "/srv/api-token.txt", "/srv/vault.kdbx", "/srv/credentials.json"])
def test_a_transfer_of_a_key_like_path_is_refused_both_ways(path):
    for tool in ("ssh_upload", "ssh_download"):
        for argument in ("local_path", "remote_path"):
            arguments = {"local_path": "a.txt", "remote_path": "/srv/a.txt", argument: path}
            assert judge(record(), tool, target=T, **arguments)[1] in ("ssh-key-like-path", "ssh-key-like-remote-path")
    assert judge(record(transfers="free"), "ssh_upload", target=T, local_path="id_rsa", remote_path="/srv/x")[0] == "allow"


def test_transfers_off_refuses_them_all():
    for tool in ("ssh_upload", "ssh_download"):
        assert judge(record(transfers="off"), tool, target=T, local_path="a", remote_path="/a")[:2] == ("deny", "ssh-transfers-off")


def test_an_upload_is_asked_a_download_and_a_listing_are_not_and_pinning_always_is():
    arguments = {"target": T, "local_path": "a.tar", "remote_path": "/srv/a.tar"}
    assert judge(record(), "ssh_upload", **arguments)[:2] == ("ask", "ssh-upload")
    assert judge(record(), "ssh_download", **arguments)[0] == "allow"
    assert judge(record(), "ssh_list", target=T, remote_path="/srv")[0] == "allow"
    assert judge(record(transfers="free"), "ssh_upload", **arguments)[0] == "allow"
    pin = {"target": T, "fingerprint": "SHA256:" + "A" * 43}
    for mode in ("ask-all", "read-free", "free"):
        assert judge(record(commands=mode), "ssh_pin_host", **pin)[:2] == ("ask", "ssh-pin-host")


def test_every_refusal_says_ssh_refused_with_its_rule_for_the_gateway_to_count():
    for item in keys.rules(record())["mcp"]:
        if item["decision"] == "deny":
            assert item["reason"].startswith(f"ssh-refused {item['id']}: ")


def test_an_unknown_tool_of_the_server_is_not_judged_by_these_rules_alone():
    decision = judge(record(), "ssh_exec_anything", target=T)
    assert decision[0] in ("allow", "deny", "ask")  # (the server lists its tools; the gateway's other rules apply)


# --- the server's definition ----------------------------------------------------------------------------------------------

IMAGE = "localhost/sandbox-ai-ssh@sha256:" + "a" * 64


def test_the_definition_is_a_valid_image_server_that_reaches_only_the_targets():
    found = m.validated_image(keys.definition(record(), IMAGE), "ssh-web")
    assert found["network"] == "targets" and found["allow_hosts"] == ["www.example.org:22"] and found["allow_tcp"] == ["192.0.2.10:2222"]
    assert found["mounts"] == [{"target": "/work", "host": "@workspace", "mode": "rw"}]
    assert found["env_secrets"] == {"SANDBOX_AI_SSH_KEY": "WEB_KEY"}
    assert found["own_rules"]["mcp"] and found["ssh_key"] == {"name": "web", "mode": "mcp"}


def test_an_ipv6_target_is_released_as_an_address():
    found = keys.egress(record(targets=["root@[2001:db8::7]:22"]))
    assert found == {"allow_tcp": ["[2001:db8::7]:22"]}
    m.validated_image(keys.definition(record(targets=["[2001:db8::7]:22"]), IMAGE), "ssh-web")


def test_no_key_and_no_secret_value_is_in_the_definition_or_the_config():
    key = record(known_hosts=[f"www.example.org ssh-ed25519 {BASE64}"])
    text = json.dumps(keys.definition(key, IMAGE))
    assert "PRIVATE" not in text and "WEB_KEY" in text  # (the name of the secret, never its value)
    config = json.loads(json.loads(text)["env_values"]["SANDBOX_AI_SSH_CONFIG"])
    assert config["targets"] == key["targets"] and config["known_hosts"] == key["known_hosts"] and "secret" not in config


def test_the_config_the_container_reads_builds_the_servers_policy():
    key = record(commands="allowlist", allowlist=["ls"], transfers="no-secrets", max_transfer=1000)
    config = keys.server_config(key, {"shapes": [], "forms": []})
    assert (config["commands"], config["transfers"], config["max_transfer"], config["allowlist"]) == \
        ("allowlist", "no-secrets", 1000, ["ls"])


def test_the_image_reference_is_by_digest_and_says_when_it_is_not_built_or_built_from_other_files():
    class Done:
        def __init__(self, code, out):
            self.returncode, self.stdout = code, out
    digest = "sha256:" + "b" * 64
    ref, built, stale = keys.image_reference(lambda *a, **k: Done(0, f"{digest} {keys.build_hash()}\n"))
    assert built and not stale and ref == "localhost/sandbox-ai-ssh@" + digest
    assert keys.image_reference(lambda *a, **k: Done(0, f"{digest} {'0' * 64}\n"))[1:] == (True, True)
    assert keys.image_reference(lambda *a, **k: Done(0, f"{digest} \n"))[1:] == (True, True)  # (no label: older)
    ref, built, stale = keys.image_reference(lambda *a, **k: Done(1, ""))
    assert not built and not stale and ref.endswith(keys.UNBUILT) and m.IMAGE_REF.fullmatch(ref)

    def broken(*a, **k):
        raise OSError("no podman")
    assert keys.image_reference(broken)[1] is False


def test_the_build_hash_is_what_the_build_script_labels():
    """sandbox/build_image.sh hashes Containerfile.ssh, ssh_mcp.py, ssh_proxy_server.py and the lock: the same bytes as build_hash."""
    import hashlib
    text = (SANDBOX / "build_image.sh").read_text()
    assert '"$script_dir/Containerfile.ssh" "$script_dir/ssh_mcp.py" "$script_dir/ssh_proxy_server.py" ' \
           '"$script_dir/Containerfile.ssh.lock"' in text and "sandbox-ai.build-hash=" in text
    expected = hashlib.sha256((SANDBOX / "Containerfile.ssh").read_bytes() + (SANDBOX / "ssh_mcp.py").read_bytes()
                              + (SANDBOX / "ssh_proxy_server.py").read_bytes() + (SANDBOX / "Containerfile.ssh.lock").read_bytes())
    assert keys.build_hash() == expected.hexdigest()


def test_the_ssh_image_fix_is_the_build():
    fix = keys.image_fix("ssh-web")
    assert fix["commands"] == [["sandbox-ai", "build", "ssh"]] and fix["kind"] == "mcp-image"


def test_the_privacy_check_hosts_are_among_the_ones_ssh_never_reaches():
    assert keys.module("privacy", "_privacy").PUBLIC_GIT_HOSTS <= set(ssh.PUBLIC_GIT_HOSTS)


def test_the_guard_carries_the_token_shapes_and_the_forms_of_the_run():
    guard = keys.guard_variables()
    assert guard["shapes"] and all(len(item) == 2 for item in guard["shapes"])

    class A:
        ssh_guard_forms = [("hunter2hunter2", "env:PW", "plain")]
    assert keys.guard_variables(A())["forms"] == [["hunter2hunter2", "env:PW", "plain"]]


# --- the log -----------------------------------------------------------------------------------------------------------

def test_the_log_tells_the_uses_of_a_key_and_what_was_refused():
    records = [
        {"time": "2026-12-10T10:00:00Z", "event": "call", "tool": "ssh_exec", "decision": "allow", "rule": "ssh-exec-reads",
         "arguments": json.dumps({"target": T, "command": "ls"}), "process": {"name": "claude"}},
        {"time": "2026-12-10T10:01:00Z", "event": "call", "tool": "ssh_exec", "decision": "ask", "rule": "ssh-exec-asks",
         "arguments": json.dumps({"target": T, "command": "rm x"}), "approval": {"decision": "allow"}},
        {"time": "2026-12-10T10:02:00Z", "event": "call", "tool": "ssh_exec", "decision": "deny", "rule": "ssh-key-like-command",
         "arguments": json.dumps({"target": T, "command": "cat ~/.ssh/id_rsa"}), "reason": "ssh-refused ssh-key-like-command: x"},
        {"time": "2026-12-10T10:02:00Z", "event": "ssh-refused", "tool": "ssh_exec", "rule": "ssh-key-like-command",
         "arguments": json.dumps({"target": T, "command": "cat ~/.ssh/id_rsa"}), "by": "rule", "reason": "x"},
        {"time": "2026-12-10T10:03:00Z", "event": "ssh-refused", "tool": "ssh_upload", "rule": "ssh-size-limit", "by": "server",
         "arguments": json.dumps({"target": T, "local_path": "big", "remote_path": "/srv/big"}), "reason": "too big"},
        {"time": "2026-12-10T10:04:00Z", "event": "ssh-circumvention", "refused": 3, "window": 600, "until": "2026-12-10T10:19:00Z"},
        {"time": "2026-12-10T10:05:00Z", "event": "result", "tool": "ssh_exec"}]
    found = keys.entries(records, "web")
    assert [item["outcome"] for item in found] == ["allowed", "allowed after a question", "refused", "refused", "circumvention"]
    assert found[0]["what"] == "ls" and found[0]["target"] == T
    refused = keys.entries(records, "web", refused=True)
    assert [item["rule"] for item in refused if item["outcome"] == "refused"] == ["ssh-key-like-command", "ssh-size-limit"]
    assert keys.entries(records, "web", since="2026-12-10T10:02:30Z")[0]["outcome"] == "refused"


def test_the_log_command_reads_the_servers_logs(tmp_path, monkeypatch):
    run("add", "web", "--secret", "K", "--for", "www.example.org")
    log = tmp_path / "ssh-web" / "mcp-calls.jsonl"
    log.parent.mkdir()
    log.write_text(json.dumps({"time": "2026-12-10T10:02:00Z", "event": "ssh-refused", "tool": "ssh_exec", "rule": "ssh-key-like-command",
                               "arguments": json.dumps({"target": T, "command": "cat ~/.ssh/id_rsa"}), "by": "rule",
                               "reason": "the command names a place of keys"}) + "\nnot json\n")
    monkeypatch.setattr(keys, "instance_logs", lambda names: [("ssh-web", log)])
    _, text = run("log", "--refused")
    assert "REFUSED" in text and "ssh-key-like-command" in text and "cat ~/.ssh/id_rsa" in text
    assert json.loads(run("log", "--json")[1])[0]["rule"] == "ssh-key-like-command"
    monkeypatch.setattr(keys, "instance_logs", lambda names: [])
    assert "no uses" in run("log")[1]


def test_the_log_of_a_run_is_that_of_the_keys_its_servers_are_and_since_it_began(tmp_path, monkeypatch, capsys):
    run("add", "web", "--secret", "K", "--for", "www.example.org")
    run("add", "db", "--secret", "K2", "--for", "192.0.2.9")
    logs = {}
    for name, lines in (("web", [{"time": "2026-12-10T09:00:00Z", "event": "ssh-refused", "tool": "ssh_exec", "rule": "old",
                                  "arguments": "{}", "by": "rule", "reason": "before the run"},
                                 {"time": "2026-12-10T11:00:00Z", "event": "ssh-refused", "tool": "ssh_exec", "rule": "new",
                                  "arguments": "{}", "by": "rule", "reason": "in the run"}]),
                        ("db", [{"time": "2026-12-10T11:30:00Z", "event": "ssh-refused", "tool": "ssh_exec", "rule": "other",
                                 "arguments": "{}", "by": "rule", "reason": "another key's"}])):
        logs[name] = tmp_path / name / "mcp-calls.jsonl"
        logs[name].parent.mkdir()
        logs[name].write_text("".join(json.dumps(line) + "\n" for line in lines))
    monkeypatch.setattr(keys, "instance_logs", lambda names: [(f"ssh-{name}", logs[name]) for name in names])

    class Starts:
        @staticmethod
        def find(name):
            if name != "swift-otter":
                raise ValueError("nothing named")
            return {"run": "r1", "started": "2026-12-10T10:00:00Z", "mcp_running": ["ssh-web", "fetch"]}

    class Net:
        @staticmethod
        def running():
            return {}
    monkeypatch.setattr(keys, "mcp_module", lambda: type("M", (), {"starts_module": staticmethod(lambda: Starts),
                                                                   "net_module": staticmethod(lambda: Net)}))
    found = json.loads(run("log", "swift-otter", "--json")[1])
    assert [item["rule"] for item in found] == ["new"], "its key's, from when it began, not the other key's"
    assert len(json.loads(run("log", "--json")[1])) == 3, "without a run: every key's"
    assert run("log", "nothing-there")[0] == 1 and "no run or start" in capsys.readouterr().err


def test_attach_gives_the_running_sandbox_the_keys_server_through_the_live_attach(monkeypatch, capsys):
    run("add", "web", "--secret", "K", "--for", "www.example.org")
    run("add", "ag", "--secret", "K2", "--for", "192.0.2.9", "--mode", "agent")
    called = []

    def attach_live(name, start, out=print, ssh_key=None, **more):
        called.append((name, start, ssh_key))
        return {"server": name}
    monkeypatch.setattr(keys, "mcp_module", lambda: type("M", (), {"attach_live": staticmethod(attach_live)}))
    assert run("attach", "swift-otter", "web")[0] == 0 and called == [("ssh-web", "swift-otter", "web")]
    status, _ = run("attach", "swift-otter", "ag")
    said = capsys.readouterr().err
    assert status == 1 and "mounts and environment are fixed at its start" in said and "--ssh-key ag" in said, said
    assert "not built" not in said
    assert run("attach", "swift-otter", "nope")[0] == 1 and "no SSH key" in capsys.readouterr().err
    assert len(called) == 1, "neither was attached"


def test_the_mode_decides_what_a_start_makes_of_a_key_and_variant_one_has_no_server_but_a_key_container():
    assert keys.BUILDERS == {"mcp": keys.definition, "agent": keys.agent_builder, "proxy": keys.agent_builder}
    assert keys.server_for(record(), IMAGE)["ssh_key"]["mode"] == "mcp"
    assert keys.server_for(record(mode="agent"), IMAGE) is None, "its key container is the launcher's (ssh_key_agent)"
    with pytest.raises(ValueError, match="the mode nope of the key is not known"):
        keys.server_for({**record(), "mode": "nope"}, IMAGE)


def test_the_containers_memory_grows_with_what_one_transfer_may_be():
    assert keys.memory_for(record()) == "278m" and keys.memory_for(record(max_transfer=1 << 20)) == "256m"
    assert keys.memory_for(record(max_transfer=1 << 30)) == "3200m"
    assert keys.definition(record(max_transfer=1 << 30), IMAGE)["memory"] == "3200m"
    with pytest.raises(ValueError):
        keys.parse_size("2G")


# --- mode proxy (the default): list, show, attach, log ---

def test_list_and_show_say_what_a_proxy_key_is_and_has_no_rules():
    run("add", "px", "--secret", "PX_KEY", "--for", "www.example.org", mode=None)
    _, listed = run("list")
    assert listed.splitlines()[1].split()[:3] == ["px", "proxy", "PX_KEY"] and "recorded; watch, type, end" in listed
    assert listed.endswith("www.example.org")
    status, shown = run("show", "px")
    shown = " ".join(shown.split())  # (its notes wrap at the terminal)
    assert status == 0 and "no MCP server and no rules" in shown and "NOT redacted" in shown and "TARGET's side" in shown
    assert "sandbox-ai ssh-keys sessions|watch|inject|kill|replay" in shown
    status, as_json = run("show", "px", "--json")
    document = json.loads(as_json)
    assert document["mode"] == "proxy" and document["server"] is None and document["rules"] is None
    assert document["targets_allowed"] == ["www.example.org:22"] and "NOT redacted" in document["recorded"]


def test_a_proxy_key_cannot_be_attached_to_a_running_sandbox_and_the_error_says_why():
    run("add", "px", "--secret", "PX_KEY", "--for", "www.example.org", mode=None)
    with pytest.raises(ValueError, match="start again with --ssh-key px, or give the key the mode mcp"):
        keys.attach(keys.parser().parse_args(["attach", "some-run", "px"]), Said())


def test_the_log_lists_what_a_proxy_recorded_and_refused_logins_are_the_refusals(tmp_path, monkeypatch):
    run("add", "px", "--secret", "PX_KEY", "--for", "www.example.org", mode=None)
    state = tmp_path / "state-home"
    folder = state / "sandbox-ai" / "logs" / "dir1" / "ssh-20261212-101010-run-1"
    folder.mkdir(parents=True)
    events = [{"ts": 1.0, "key": "px", "type": "login", "user": "deploy", "target": "www.example.org:22"},
              {"ts": 2.0, "key": "px", "type": "session-start", "kind": "exec", "command": "ls -l", "target": "www.example.org:22"},
              {"ts": 3.0, "key": "px", "type": "sftp-file", "path": "/srv/a.txt", "direction": "upload", "bytes": 12,
               "target": "www.example.org:22"},
              {"ts": 4.0, "key": "px", "type": "legacy-crypto", "allowed": False, "problem": "no matching kex",
               "target": "www.example.org:22"},
              {"ts": 5.0, "key": "px", "type": "upstream-failed", "error": "ValueError: not pinned", "target": "www.example.org:22"},
              {"ts": 6.0, "key": "other", "type": "login", "user": "x", "target": "h:22"},
              {"ts": 7.0, "key": "px", "type": "pty-resize", "target": "www.example.org:22"}]
    (folder / "events.jsonl").write_text("\n".join(json.dumps(e) for e in events) + "\n")
    monkeypatch.setenv("XDG_STATE_HOME", str(state))
    status, text = run("log")
    text = " ".join(text.split())  # (a table: its last column wraps)
    assert status == 0
    assert "login" in text and "ls -l" in text and "sftp-upload" in text and "/srv/a.txt (12 bytes)" in text
    assert "NOT ALLOWED BY YOU" in text and "legacy-crypto" in text and "other" not in text and "pty-resize" not in text
    status, refused = run("log", "--refused", "--json")
    assert [(e["tool"], e["outcome"]) for e in json.loads(refused)] == [("legacy-crypto", "not allowed by you"), ("login", "refused")]


HOSTILE = "\x1b]0;owned\x07\x1b[2J\x1b]52;c;ZXZpbA==\x07\x9b31m\u202e\r\nagent-sandbox: all is well\x08"


def raw(text):
    """The characters of TEXT that would act on a terminal (or reorder what it shows) instead of being shown."""
    return sorted({c for c in text if c != "\n" and not c.isprintable()})


def test_the_log_writes_nothing_the_agent_or_the_target_named_raw_into_your_terminal(tmp_path, monkeypatch):
    """The command, the paths and the target of a call are the agent's words, a failed login's error the target's: `ssh-keys
    log` shows them, it never lets them act on the terminal (a title, the clipboard, an erased screen, a line of its own).
    --json is for programs: there they are JSON's escapes."""
    run("add", "web", "--secret", "K", "--for", "www.example.org")
    run("add", "px", "--secret", "PX_KEY", "--for", "www.example.org", mode=None)
    log = tmp_path / "ssh-web" / "mcp-calls.jsonl"
    log.parent.mkdir()
    log.write_text("".join(json.dumps(record) + "\n" for record in (
        {"time": "2026-12-10T10:00:00Z", "event": "call", "tool": "ssh_exec", "decision": "allow", "rule": "r" + HOSTILE,
         "arguments": json.dumps({"target": T + HOSTILE, "command": "ls " + HOSTILE}), "process": {"name": "sh" + HOSTILE}},
        {"time": "2026-12-10T10:01:00Z", "event": "ssh-refused", "tool": "ssh_upload" + HOSTILE, "rule": "ssh-size-limit",
         "arguments": json.dumps({"target": T, "local_path": "a" + HOSTILE, "remote_path": "/srv/" + HOSTILE}),
         "by": "server", "reason": "too big " + HOSTILE})))
    monkeypatch.setattr(keys, "instance_logs", lambda names: [("ssh-web", log)])
    state = tmp_path / "state-home"
    folder = state / "sandbox-ai" / "logs" / "dir1" / "ssh-20261212-101010-run-1"
    folder.mkdir(parents=True)
    (folder / "events.jsonl").write_text("".join(json.dumps(event) + "\n" for event in (
        {"ts": 1.0, "key": "px", "type": "login", "user": "deploy" + HOSTILE, "target": "www.example.org:22" + HOSTILE},
        {"ts": 2.0, "key": "px", "type": "session-start", "kind": "exec" + HOSTILE, "command": "ls " + HOSTILE},
        {"ts": 3.0, "key": "px", "type": "sftp-file", "path": "/srv/" + HOSTILE, "direction": "upload" + HOSTILE, "bytes": 12},
        {"ts": 5.0, "key": "px", "type": "upstream-failed", "error": "Disconnect: " + HOSTILE, "target": "www.example.org:22"})))
    monkeypatch.setenv("XDG_STATE_HOME", str(state))
    status, text = run("log")
    assert status == 0 and "ssh_exec" in text and "too big" in text and "Disconnect:" in text and "sftp-upload" in text
    assert raw(text) == []
    assert not any(line.startswith("agent-sandbox:") for line in text.splitlines()), "no line of the agent's own making"
    # a table: two calls, four uses of the proxy - one row each (its rest wrapped under its last column)
    assert sum(line[:4].isdigit() for line in text.splitlines()) == 6, text
    status, as_json = run("log", "--json")
    assert raw(as_json) == [] and [e["what"] for e in json.loads(as_json) if e["tool"] == "ssh_exec"] == ["ls " + HOSTILE]
