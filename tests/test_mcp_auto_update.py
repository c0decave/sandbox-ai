"""The start updates its MCP servers by itself (the user, 2026-12-03): a server added from a signed catalog entry whose
catalog now pins a newer image gets it before the start's check - as `mcp update NAME --yes` takes it, everything else
of its definition kept - and the start says it in one line. A pull that fails never fails the start (the old hint, with
why); nothing unsigned, built here, of your own or of a project is updated; a running instance serves on."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from live_fakes import Host  # noqa: E402
from test_mcp_update import (DDG, NEW, OLD, RADARE2, added, catalog, isolated, m, mcp_key, s)  # noqa: E402,F401

IMAGE = RADARE2["image"]


def newer_catalog(tmp_path, mcp_key, *entries):
    source = str(tmp_path / "catalog.json")  # (the one the entries were added from)
    catalog(tmp_path, [{**entry, "digest": NEW} for entry in entries], mcp_key / "key")
    m.catalog_entries([("c", source)])  # (read again: what the start's hint knows)
    return source


def collect():
    said, pulled = [], []
    return said, pulled


def test_a_signed_server_is_updated_before_the_start_and_says_it(tmp_path, mcp_key, monkeypatch):
    workspace = tmp_path / "samples"
    workspace.mkdir()
    added(tmp_path, mcp_key, RADARE2, mounts=[f"/work={workspace}:ro"], memory="1g", env=())
    before = m.definitions()["radare2"]
    newer_catalog(tmp_path, mcp_key, RADARE2)
    said, pulled = collect()
    monkeypatch.setattr(m, "pull_image", lambda image, local, out: pulled.append(image))
    done = m.auto_update(["radare2"], say=said.append, out=lambda line: None)
    assert done == ["radare2"] and pulled == [f"{IMAGE}@{NEW}"]
    after = m.definitions()["radare2"]
    assert after["image"] == f"{IMAGE}@{NEW}"
    assert {k: v for k, v in after.items() if k != "image"} == {k: v for k, v in before.items() if k != "image"}
    assert len(said) == 1 and "radare2" in said[0] and "image 111111111111 -> 222222222222" in said[0], said
    assert "mcp_auto_update false" in said[0]
    assert m.newer_pin(after) is None, "the hint is gone"
    # a second start finds nothing to do
    assert m.auto_update(["radare2"], say=said.append, out=lambda line: None) == [] and len(said) == 1


def test_a_failed_pull_leaves_the_server_and_says_the_old_hint_with_why(tmp_path, mcp_key, monkeypatch):
    added(tmp_path, mcp_key, RADARE2)
    newer_catalog(tmp_path, mcp_key, RADARE2)

    def refuse(image, local, out):
        raise subprocess.CalledProcessError(125, ["podman", "pull", image])
    monkeypatch.setattr(m, "pull_image", refuse)
    said = []
    assert m.auto_update(["radare2"], say=said.append, out=lambda line: None) == []
    assert m.definitions()["radare2"]["image"].endswith(OLD), "the definition is written only after the pull"
    assert len(said) == 1 and "its signed catalog pins a newer image 111111111111 -> 222222222222" in said[0]
    assert "sandbox-ai mcp update radare2" in said[0] and "not updated now" in said[0] and "125" in said[0], said


def test_a_catalog_that_cannot_be_read_is_said_not_raised(tmp_path, mcp_key, monkeypatch):
    added(tmp_path, mcp_key, RADARE2)
    newer_catalog(tmp_path, mcp_key, RADARE2)
    monkeypatch.setattr(m, "catalog_entries", lambda *a, **k: (_ for _ in ()).throw(OSError("no network")))
    said = []
    assert m.auto_update(["radare2"], say=said.append, out=lambda line: None) == []
    assert "not updated now: no network" in said[0] and m.definitions()["radare2"]["image"].endswith(OLD)


def test_a_signature_that_does_not_verify_updates_nothing(tmp_path, mcp_key, monkeypatch):
    source = added(tmp_path, mcp_key, RADARE2)
    catalog(tmp_path, [{**RADARE2, "digest": NEW}], mcp_key / "key")
    m.catalog_entries([("c", source)])
    path = Path(source)
    path.write_text(path.read_text().replace(NEW, "sha256:" + "3" * 64))  # (changed after it was signed)
    monkeypatch.setattr(m, "pull_image", lambda *a, **k: pytest.fail("pulled an image of a bad signature"))
    said = []
    assert m.auto_update(["radare2"], say=said.append, out=lambda line: None) == []
    assert m.definitions()["radare2"]["image"].endswith(OLD)
    assert "not updated now" in said[0] and "signature" in said[0], said


def test_an_unsigned_server_one_built_here_and_your_own_are_never_updated(tmp_path, mcp_key, monkeypatch):
    monkeypatch.setattr(m, "pull_image", lambda *a, **k: pytest.fail("pulled"))
    path = tmp_path / "plain.json"
    path.write_text(json.dumps({"schema": "axross-mcp-catalog", "version": 1, "entries": [DDG]}))
    m.add("duckduckgo", catalogs=[("c", str(path))], pull=False, out=lambda line: None, unsigned=True)
    path.write_text(json.dumps({"schema": "axross-mcp-catalog", "version": 1, "entries": [{**DDG, "digest": NEW}]}))
    m.catalog_entries([("c", str(path))])
    assert m.definitions()["duckduckgo"].get("signed_by") is None and m.newer_pin(m.definitions()["duckduckgo"])
    said = []
    assert m.auto_update(["duckduckgo"], say=said.append, out=lambda line: None) == [] and said == []
    assert not m.auto_updatable({"image": "x/y@" + OLD, "source": "mcp:x", "signed_by": "k", "built": {"commit": "c"}})
    assert not m.auto_updatable({"image": "x/y@" + OLD})  # (no catalog entry: your own definition)
    assert not m.auto_updatable(None) and m.auto_updatable({"image": "x/y@" + OLD, "source": "mcp:x", "signed_by": "k"})
    assert m.auto_update(["nope", "radare2"], say=said.append, out=lambda line: None) == [] and said == []


def test_a_running_instance_serves_on_and_the_start_says_so(tmp_path, mcp_key, monkeypatch):
    added(tmp_path, mcp_key, RADARE2)
    newer_catalog(tmp_path, mcp_key, RADARE2)
    monkeypatch.setattr(m, "pull_image", lambda *a, **k: None)
    monkeypatch.setattr(m, "instances", lambda name, include_stopped=False: [name, f"{name}.abc123"])
    stopped = []
    monkeypatch.setattr(m, "stop", stopped.append)
    said = []
    assert m.auto_update(["radare2"], say=said.append, out=lambda line: None) == ["radare2"]
    assert "radare2, radare2.abc123 run for other starts with the old one until restarted" in said[0], said
    assert "this start gets an instance of its own" in said[0] and stopped == [], "nothing is stopped"


# --- the launcher's side: the switch, the policy, the dry run -----------------------------------------------------------

def start(tmp_path, *more):
    workspace = tmp_path / "project"
    workspace.mkdir(exist_ok=True)
    return s.parse_args(["codex", "--mcp", "radare2", "--workspace", str(workspace), *more])


def test_mcp_auto_update_on(scenario=None):
    a = s.parse_args(["codex"])
    assert s.mcp_auto_update_on(a) is True, "on by default"
    a.mcp_auto_update_default = False
    assert s.mcp_auto_update_on(a) is False, "your defaults turn it off"
    a.mcp_auto_update_default, a.policy_mcp_auto_update = True, False
    assert s.mcp_auto_update_on(a) is False, "the administrator's policy turns it off, whatever your defaults say"
    a.policy_mcp_auto_update, a.dry_run = None, True
    assert s.mcp_auto_update_on(a) is False, "a dry run pulls and writes nothing"


def test_the_start_updates_and_says_one_line(tmp_path, mcp_key, monkeypatch, capsys):
    added(tmp_path, mcp_key, RADARE2)
    newer_catalog(tmp_path, mcp_key, RADARE2)
    monkeypatch.setattr(s, "load_mcp_module", lambda: m)
    pulled = []
    monkeypatch.setattr(m, "pull_image", lambda image, local, out: pulled.append(image))
    a = start(tmp_path)
    assert s.mcp_auto_update(a, ["radare2"]) == ["radare2"] and pulled == [f"{IMAGE}@{NEW}"]
    err = capsys.readouterr().err
    assert err.count("agent-sandbox: MCP server radare2: updated at the start") == 1, err
    assert m.definitions()["radare2"]["image"].endswith(NEW)


@pytest.mark.parametrize("how", ["defaults", "policy", "dry-run"])
def test_the_switches_keep_the_old_behaviour_and_hint(tmp_path, mcp_key, monkeypatch, how):
    added(tmp_path, mcp_key, RADARE2)
    newer_catalog(tmp_path, mcp_key, RADARE2)
    monkeypatch.setattr(s, "load_mcp_module", lambda: m)
    monkeypatch.setattr(m, "pull_image", lambda *a, **k: pytest.fail("pulled"))
    a = start(tmp_path)
    if how == "defaults":
        a.mcp_auto_update_default = False
    elif how == "policy":
        s.check_policy(a, {"version": 1, "mcp_auto_update": False})
    else:
        a.dry_run = True
    assert s.mcp_auto_update(a, ["radare2"]) == []
    assert m.definitions()["radare2"]["image"].endswith(OLD)
    assert any("sandbox-ai mcp update radare2" in note for note in s.mcp_update_notes(a)), "the hint stays"


def test_a_project_files_server_and_a_helper_are_left_to_their_own(tmp_path, mcp_key, monkeypatch):
    added(tmp_path, mcp_key, RADARE2)
    newer_catalog(tmp_path, mcp_key, RADARE2)
    monkeypatch.setattr(s, "load_mcp_module", lambda: m)
    monkeypatch.setattr(m, "pull_image", lambda *a, **k: pytest.fail("pulled"))
    a = start(tmp_path)
    a.project_document = {"mcp_servers": {"radare2": {"command": ["x"]}}}
    assert s.mcp_auto_update(a, ["radare2"]) == []
    a.project_document, a.helper_definitions = None, {"radare2": {}}
    assert s.mcp_auto_update(a, ["radare2"]) == []


def test_a_failure_of_the_module_never_stops_the_start(tmp_path, monkeypatch):
    class Broken:
        def auto_update(self, *a, **k):
            raise RuntimeError("boom")
    monkeypatch.setattr(s, "load_mcp_module", lambda: Broken())
    assert s.mcp_auto_update(start(tmp_path), ["radare2"]) == []


def test_the_setting_and_the_policy_key_are_checked(tmp_path, monkeypatch):
    assert "mcp_auto_update" in s.DEFAULTS_KEYS and "mcp_auto_update" in s.POLICY_KEYS
    path = s.defaults_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"version": 1, "mcp_auto_update": False}))
    assert s.load_user_defaults(start(tmp_path))["mcp_auto_update"] is False
    path.write_text(json.dumps({"version": 1, "mcp_auto_update": "no"}))
    with pytest.raises(ValueError, match="mcp_auto_update is true or false"):
        s.load_user_defaults(start(tmp_path))
    policy = tmp_path / "policy.json"
    policy.write_text(json.dumps({"version": 1, "mcp_auto_update": "off"}))
    monkeypatch.setattr(s.os, "lstat", lambda p, real=s.os.lstat: real(p))  # (the file is not root's: see below)
    with pytest.raises(ValueError, match="Policy .*(mcp_auto_update is true or false|owned by root)"):
        s.load_policy(policy)


# --- end to end through ./sandbox-ai ------------------------------------------------------------------------------------

def test_e2e_the_setting_through_sandbox_ai_defaults(tmp_path):
    host = Host(tmp_path / "h")
    assert host.run("defaults", "set", "mcp_auto_update", "false", timeout=60).returncode == 0
    assert json.loads((host.home / ".config/sandbox-ai/defaults.json").read_text())["mcp_auto_update"] is False
    refused = host.run("defaults", "set", "mcp_auto_update", "sometimes", timeout=60)
    assert refused.returncode != 0 and "mcp_auto_update is true or false" in refused.stderr
    assert host.run("defaults", "unset", "mcp_auto_update", timeout=60).returncode == 0


def test_e2e_an_unsigned_server_keeps_its_old_hint_at_a_start(tmp_path):
    """Through the real entry: a server added unsigned is never updated by a start (a dry run changes nothing
    either); its definition keeps the image it had and `mcp list` still names the update."""
    host = Host(tmp_path / "h")
    path = tmp_path / "catalog.json"
    path.write_text(json.dumps({"schema": "axross-mcp-catalog", "version": 1, "entries": [RADARE2]}))
    added_ = host.run("mcp", "add", "radare2", "--catalog", str(path), "--no-pull", "--unsigned", timeout=120)
    assert added_.returncode == 0, added_.stderr
    path.write_text(json.dumps({"schema": "axross-mcp-catalog", "version": 1,
                                "entries": [{**RADARE2, "digest": NEW}]}))
    assert host.run("mcp", "catalog", "--catalog", str(path), timeout=120).returncode == 0
    done = host.run("claude", "--mcp", "radare2", "--dry-run", timeout=120)
    assert "updated at the start" not in done.stderr
    listed = " ".join(host.run("mcp", "list", timeout=60).stdout.split())
    assert "111111111111 -> 222222222222" in listed, listed
