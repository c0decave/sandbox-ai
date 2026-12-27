"""A session's kits go along with a copy or move (review 2 of the session copy/move, 2026-12-25: the host got an
empty kit of that name - "make it, empty" -, the session's skills stayed behind). `sandbox-ai kits pack NAME --json`
says a kit of yours as data, `sandbox-ai kits receive --json` keeps one given on standard input (checked as data: only
paths inside its folder; a kit of that name there with other content is never replaced); a copy or move packs each kit
its start names where the session is (this machine, or the source host of a relay) and gives it to the target before
its check there."""
import base64
import io
import importlib.util
import json
import os
from pathlib import Path
import sys

import pytest

from test_session_state import isolated, m, make_session, members, put, st  # noqa: F401

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def kitctl(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    spec = importlib.util.spec_from_file_location("sandbox_kitctl_transfer_test", ROOT / "sandbox/kitctl.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def kit(tmp_path, name="mykit"):
    root = tmp_path / "data" / "sandbox-ai" / "kits" / name
    put(root, "claude/skills/deploy/SKILL.md", "---\nname: deploy\ndescription: how we deploy\n---\nsteps\n")
    put(root, "claude/skills/deploy/run.sh", "#!/bin/sh\necho hi\n").chmod(0o755)
    (root / "codex" / "skills").mkdir(parents=True)
    return root


def call(kitctl, argv, stdin=None, monkeypatch=None):
    said, errors = [], []
    if stdin is not None:
        monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(stdin.encode())))
    status = kitctl.main(argv, out=said.append, err=errors.append)
    return status, "\n".join(said), "\n".join(errors)


def test_pack_says_a_kit_as_data_and_receive_keeps_it(tmp_path, kitctl, monkeypatch):
    root = kit(tmp_path)
    status, packed, _ = call(kitctl, ["pack", "mykit", "--json"])
    bundle = json.loads(packed)
    assert status == 0 and bundle["name"] == "mykit" and bundle["agents"] == ["claude", "codex"]
    assert {item["path"]: item["mode"] for item in bundle["files"]} == {
        "claude/skills/deploy/SKILL.md": 0o644, "claude/skills/deploy/run.sh": 0o755}
    os.rename(root, root.with_name("moved-away"))  # (the other machine: no kit of that name)
    status, said, errors = call(kitctl, ["receive", "--json"], packed, monkeypatch)
    assert status == 0 and json.loads(said) == {"name": "mykit", "status": "written", "files": 2}, errors
    assert (root / "claude/skills/deploy/SKILL.md").read_text().endswith("steps\n")
    assert os.access(root / "claude/skills/deploy/run.sh", os.X_OK)
    assert (root / "codex").is_dir(), "an agent's folder without files is made too: the start looks for it"
    # once more: the same kit is there - nothing written; another one of that name is never replaced
    assert json.loads(call(kitctl, ["receive", "--json"], packed, monkeypatch)[1])["status"] == "same"
    put(root, "claude/skills/deploy/SKILL.md", "---\nname: deploy\ndescription: theirs\n---\n")
    assert json.loads(call(kitctl, ["receive", "--json"], packed, monkeypatch)[1])["status"] == "differs"
    assert "theirs" in (root / "claude/skills/deploy/SKILL.md").read_text()


def test_pack_of_a_built_in_kit_or_none_says_so(tmp_path, kitctl):
    builtin = kitctl.names_in(kitctl.builtin_kits_root())
    if builtin:
        status, packed, _ = call(kitctl, ["pack", builtin[0], "--json"])
        assert status == 0 and json.loads(packed) == {"name": builtin[0], "builtin": True}
    status, _, errors = call(kitctl, ["pack", "nokit", "--json"])
    assert status == 1 and "no kit nokit" in errors


@pytest.mark.parametrize("bundle, said", [
    ({"name": "../x", "files": []}, "kit name"),
    ({"name": "k", "files": [{"path": "../../evil", "data": "eA==", "mode": 420}]}, "no path inside"),
    ({"name": "k", "files": [{"path": "/abs", "data": "eA==", "mode": 420}]}, "no path inside"),
    ({"name": "k", "files": [{"path": "claude/a", "data": "!!", "mode": 420}]}, "base64"),
    ({"name": "k", "files": "x"}, "not a list"),
    ({"name": "k", "files": [], "agents": ["../up"]}, "agent"),
    ({"name": "default", "files": []}, "default"),
    ([], "kit"),
])
def test_receive_checks_what_it_is_given(tmp_path, kitctl, monkeypatch, bundle, said):
    status, _, errors = call(kitctl, ["receive", "--json"], json.dumps({"schema": "sandbox-ai-kit", **bundle}
                                                                       if isinstance(bundle, dict) else bundle),
                             monkeypatch)
    assert status == 1 and said in errors, errors
    kits_dir = tmp_path / "data" / "sandbox-ai" / "kits"
    assert not kits_dir.exists() or os.listdir(kits_dir) == []
    assert not (tmp_path / "evil").exists()


class KitHost:
    """Two machines for a copy: what `kits pack` says where the session is, what the target does with `kits receive`."""

    def __init__(self, packed, received='{"name": "mykit", "status": "written", "files": 2}', receive_status=0):
        self.packed, self.received, self.receive_status, self.calls = packed, received, receive_status, []

    def run(self, host, args, input=None, timeout=120):
        self.calls.append((host, list(args), input))
        if args[:2] == ["kits", "pack"]:
            return self.packed
        if args[:2] == ["kits", "receive"]:
            return self.receive_status, self.received, "" if self.receive_status == 0 else \
                "sandbox-ai kits: argument command: invalid choice: 'receive'"
        if args == ["session", "import", "--help"]:
            return 0, "usage", ""
        return 0, "", ""

    def run_stream(self, host, args, writer, timeout=7200, idle=600, on_event=None):
        self.calls.append((host, list(args), None))
        writer(io.BytesIO())
        return 0, '{"asked": [], "warnings": []}', ""


def bundle_text():
    return json.dumps({"schema": "sandbox-ai-kit", "name": "mykit", "agents": ["claude"], "files": [
        {"path": "claude/skills/deploy/SKILL.md", "mode": 0o644, "data": base64.b64encode(b"x").decode()}]})


def test_a_copy_gives_the_target_the_kits_its_start_names_before_the_check(tmp_path, st):
    make_session(tmp_path, options=["--kit", "mykit", "--kit=other"])
    host, lines = KitHost((0, bundle_text(), "")), []
    assert st.transfer(m, "work", "ct1", run=host.run, run_stream=host.run_stream, out=lines.append) == 0
    order = [(where, " ".join(args[:3])) for where, args, _ in host.calls]
    packed = [index for index, item in enumerate(order) if item == ("local", "kits pack mykit")]
    received = [index for index, item in enumerate(order) if item == ("ct1", "kits receive --json")]
    checks = [index for index, (where, args, _) in enumerate(host.calls) if "--check" in args]
    assert packed and received and packed[0] < received[0] < checks[0], order
    assert ("local", "kits pack other") in order
    assert json.loads(host.calls[received[0]][2])["name"] == "mykit", "the kit itself is its standard input"
    assert any("the kit mykit was copied to ct1" in line for line in lines), lines


def test_a_kit_the_target_has_otherwise_is_kept_there_and_said(tmp_path, st):
    make_session(tmp_path, options=["--kit", "mykit"])
    host, lines = KitHost((0, bundle_text(), ""), '{"name": "mykit", "status": "differs", "files": 0}'), []
    assert st.transfer(m, "work", "ct1", run=host.run, run_stream=host.run_stream, out=lines.append) == 0
    assert any("ct1 has a kit mykit of its own" in line and "warning" in line for line in lines), lines


def test_a_built_in_kit_and_an_older_host_send_nothing_and_end_nothing(tmp_path, st):
    make_session(tmp_path, options=["--kit", "mykit"])
    host, lines = KitHost((0, '{"name": "mykit", "builtin": true}', "")), []
    assert st.transfer(m, "work", "ct1", run=host.run, run_stream=host.run_stream, out=lines.append) == 0
    assert not [call for call in host.calls if call[1][:2] == ["kits", "receive"]]
    old, lines = KitHost((0, bundle_text(), ""), "", receive_status=2), []
    assert st.transfer(m, "work", "ct1", run=old.run, run_stream=old.run_stream, out=lines.append) == 0
    assert any("the kit mykit could not be copied to ct1" in line and "hosts update ct1" in line for line in lines)


def test_the_config_only_copy_gives_the_kit_too(tmp_path, st):
    make_session(tmp_path, options=["--kit", "mykit"])
    host, lines = KitHost((0, bundle_text(), "")), []
    m.copy_to_host("work", "ct1", run=host.run, out=lines.append, start=False)
    order = [(where, " ".join(args[:3])) for where, args, _ in host.calls]
    dry = [index for index, (where, args, _) in enumerate(host.calls) if "--dry-run" in args]
    assert ("ct1", "kits receive --json") in order and order.index(("ct1", "kits receive --json")) < dry[0], order


def test_a_relay_packs_the_kit_on_the_source_host(tmp_path, st, monkeypatch):
    hosts = m.hosts()
    monkeypatch.setattr(hosts, "load", lambda path=None: {"src": {}, "dst": {}})
    host, lines = KitHost((0, bundle_text(), "")), []
    plan = {"agent": "claude", "options": ["--workspace", "/w", "--kit", "mykit"], "folders": [], "homes": []}
    real = host.run

    def run(where, args, input=None, timeout=120):
        if args[:2] == ["session", "plan"]:
            host.calls.append((where, list(args), input))
            return 0, json.dumps(plan), ""
        if args[:2] == ["session", "status"]:
            return 1, "", "No session named work"
        return real(where, args, input=input, timeout=timeout)

    class Ended:
        returncode, pid = 0, 0

        def __init__(self):
            self.stdout, self.stderr = io.BytesIO(), io.BytesIO()

        def poll(self):
            return 0

        def communicate(self, timeout=None):
            return b'{"asked": [], "warnings": []}', b""

        def wait(self, timeout=None):
            return 0
    monkeypatch.setattr(m, "secrets_lacking", lambda *a, **k: [])
    monkeypatch.setattr(m, "lacking_there", lambda *a, **k: False)
    assert st.relay(m, "src", "work", "dst", run=run, popen=lambda *a, **k: Ended(), argv=lambda host, words: words,
                    out=lines.append) == 0
    order = [(where, " ".join(args[:3])) for where, args, _ in host.calls]
    assert ("src", "kits pack mykit") in order and ("dst", "kits receive --json") in order, order
    assert any("the kit mykit was copied to dst" in line for line in lines), lines
