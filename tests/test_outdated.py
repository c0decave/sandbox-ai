"""sandbox-ai outdated: what runs here and has an update (the user, 2026-11-25: "Bitte auch prüfen, ob MCP-Server, die
z.B. in alten Versionen bei uns laufen, auto-updated oder mit Nachfrage updated werden können, z.B. neue Version im
Katalog und Ähnliches").

Before: `mcp update` existed, but nothing looked by itself, a running instance kept its old image until it was
stopped, toolchains had no update at all and an agent image built from an older Containerfile of sandbox-ai was never
named. Now one view (sandbox-ai outdated, doctor, the app, the web, `hosts run HOST -- outdated`) and the modes
mcp_update_mode / toolchain_update_mode (off | notify | ask | auto). Fake catalogs throughout: a newer digest, a newer
toolchain version of a line, a bad signature (refused), the modes and the window, high/paranoid never auto.
"""
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import time

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from live_fakes import Host  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OLD = "sha256:" + "1" * 64
NEW = "sha256:" + "2" * 64


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


o = load("sandbox_outdated_test", "outdated.py")
m = o.load_module("mcp")
t = o.load_module("toolchains")
u = o.load_module("updates")

RADARE2 = {"id": "mcp:radare2", "name": "radare2", "title": "radare2 (r2mcp)", "kind": "oci",
           "image": "ghcr.io/c0decave/sandbox-ai-mcp-radare2", "digest": OLD, "network": "none"}
BINWALK = {"id": "mcp:binwalk", "name": "binwalk", "title": "binwalk", "kind": "oci",
           "image": "ghcr.io/c0decave/sandbox-ai-mcp-binwalk", "digest": OLD, "network": "none"}


@pytest.fixture(scope="module")
def key(tmp_path_factory):
    directory = tmp_path_factory.mktemp("outdated-key")
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "test", "-f", str(directory / "key")],
                   check=True)
    kind, value = (directory / "key.pub").read_text().split()[:2]
    k = m.release_keys()
    (directory / "signers").write_text(k.line(kind, value, k.MCP) + "\n")
    return directory


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch, key):
    for variable, folder in (("XDG_STATE_HOME", "state"), ("XDG_CONFIG_HOME", "cfg"), ("XDG_DATA_HOME", "data"),
                             ("XDG_CACHE_HOME", "cache")):
        monkeypatch.setenv(variable, str(tmp_path / folder))
    monkeypatch.delenv("SANDBOX_AI_UPDATE_NOW", raising=False)
    monkeypatch.delenv(t.LOCAL_CATALOGS_VARIABLE, raising=False)
    monkeypatch.setattr(m, "PROC", tmp_path / "proc")
    (tmp_path / "proc").mkdir()
    monkeypatch.setitem(m.release_keys().MCP, "signers", key / "signers")
    monkeypatch.setattr(o, "podman_there", lambda: False)  # (images: their own tests below)
    monkeypatch.setattr(m, "pull_image", lambda image, local, out: None)
    monkeypatch.setattr(t, "users_of", lambda sha256, runs=None, records=False: [])
    yield
    for directory, dirs, _ in os.walk(tmp_path):  # (unpacked trees are read-only)
        for name in dirs:
            child = os.path.join(directory, name)
            if not os.path.islink(child):
                os.chmod(child, 0o700)


def signed(path, key_file):
    k = m.release_keys()
    Path(str(path) + ".sig").write_bytes(k.sign(Path(path).read_bytes(), key_file, k.MCP))


def mcp_catalog(tmp_path, entries, key=None):
    path = tmp_path / "catalog.json"
    path.write_text(json.dumps({"schema": "axross-mcp-catalog", "version": 1, "entries": entries}))
    Path(str(path) + ".sig").unlink(missing_ok=True)
    if key is not None:
        signed(path, key / "key")
    return str(path)


def add_servers(tmp_path, key, *entries):
    source = mcp_catalog(tmp_path, list(entries), key)
    for entry in entries:
        m.add(entry["name"], catalogs=[("c", source)], pull=False, out=lambda line: None)
    return source


def defaults(**values):
    path = u.defaults_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"version": 1, **values}))


# --- toolchains: a catalog of their own (the same signing key) --------------------------------------------------------

def archive():
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:xz") as tar:
        data = b"#!/bin/sh\necho java\n"
        info = tarfile.TarInfo("bin/java")
        info.size, info.mode = len(data), 0o755
        tar.addfile(info, io.BytesIO(data))
    return buffer.getvalue()


def toolchain(tmp_path, name, version, extra=b""):
    data = archive() + extra  # (EXTRA: another SHA-256 - a rebuild - though xz ignores nothing after its end)
    path = tmp_path / f"tc-{name}-{version}.tar.xz"
    path.write_bytes(data)
    return {"name": name, "version": version, "arch": t.machine(), "url": str(path),
            "sha256": hashlib.sha256(data).hexdigest(), "size": len(data), "unpacked": 100, "title": name,
            "description": f"{name} for tests", "license": "MIT", "homepage": "https://example.org",
            "commands": {"java": "bin/java"}, "env": {}, "caches": {}, "hosts": [], "allow": [],
            "needs": {"glibc": None, "libraries": []}, "requires": [], "sources": []}


def tc_catalog(tmp_path, entries, key=None):
    path = tmp_path / "toolchains.json"
    path.write_text(json.dumps({"schema": t.SCHEMA, "version": 1, "toolchains": entries}))
    Path(str(path) + ".sig").unlink(missing_ok=True)
    if key is not None:
        signed(path, key / "key")
    return str(path)


def trusted(key):
    kind, value = (key / "key.pub").read_text().split()[:2]
    return [(kind, value)]


# --- MCP servers ------------------------------------------------------------------------------------------------------

def test_a_newer_signed_digest_is_listed_with_its_command(tmp_path, key):
    source = add_servers(tmp_path, key, RADARE2, BINWALK)
    assert o.collect()["items"] == []
    mcp_catalog(tmp_path, [{**RADARE2, "digest": NEW}, BINWALK], key)
    assert o.refresh(["mcp"]) == []  # (the catalog each server came from, read again: what it pins is kept)
    found = o.collect()
    assert [(i["kind"], i["name"], i["signed"], i["command"]) for i in found["items"]] == \
        [("mcp", "radare2", True, "sandbox-ai mcp update radare2")]
    assert "111111111111 -> 222222222222" in found["items"][0]["what"]
    assert found["read"] is not None and found["modes"] == {"mcp": "notify", "toolchain": "notify"}
    assert source in o.mcp_catalogs()


def test_a_bad_signature_is_never_offered(tmp_path, key):
    add_servers(tmp_path, key, RADARE2)
    path = Path(mcp_catalog(tmp_path, [{**RADARE2, "digest": NEW}], key))
    path.write_text(path.read_text().replace(NEW, "sha256:" + "3" * 64))  # changed after it was signed
    o.refresh(["mcp"])
    assert o.collect()["items"] == [], "an entry whose signature does not verify is forgotten, never offered"


def test_off_reads_and_says_nothing(tmp_path, key):
    add_servers(tmp_path, key, RADARE2)
    mcp_catalog(tmp_path, [{**RADARE2, "digest": NEW}], key)
    o.refresh(["mcp"])
    defaults(mcp_update_mode="off", toolchain_update_mode="off")
    told = []
    found = o.scheduled(interactive=False, out=lambda line: None, tell=lambda *a: told.append(a))
    assert found["items"] == [] and told == []


def test_notify_tells_each_new_version_once(tmp_path, key):
    add_servers(tmp_path, key, RADARE2)
    mcp_catalog(tmp_path, [{**RADARE2, "digest": NEW}], key)
    told = []
    found = o.scheduled(interactive=False, out=lambda line: None, tell=lambda *a: told.append(a))
    assert [i["name"] for i in found["told"]] == ["radare2"] and len(told) == 1
    assert "MCP server radare2" in told[0][1]
    again = o.scheduled(interactive=False, out=lambda line: None, tell=lambda *a: told.append(a))
    assert again["told"] == [] and len(told) == 1, "the same version is told once"
    assert m.definitions()["radare2"]["image"].endswith(OLD), "notify changes nothing"
    assert o.last_count()[0] == 1


def test_the_catalogs_are_read_at_most_every_six_hours(tmp_path, key, monkeypatch):
    add_servers(tmp_path, key, RADARE2)
    reads = []
    real = m.catalog_entries
    monkeypatch.setattr(m, "catalog_entries", lambda sources, fetch=None: reads.append(sources) or real(sources, fetch))
    at = 1_800_000_000
    o.scheduled(interactive=False, out=lambda line: None, tell=lambda *a: None, clock=lambda: at)
    o.scheduled(interactive=False, out=lambda line: None, tell=lambda *a: None, clock=lambda: at + 3600)
    assert len(reads) == 1
    o.scheduled(interactive=False, out=lambda line: None, tell=lambda *a: None, clock=lambda: at + 6 * 3600 + 1)
    assert len(reads) == 2


def test_ask_asks_on_a_terminal_and_takes_it_on_yes(tmp_path, key):
    add_servers(tmp_path, key, RADARE2)
    mcp_catalog(tmp_path, [{**RADARE2, "digest": NEW}], key)
    defaults(mcp_update_mode="ask")
    asked = []
    found = o.scheduled(interactive=True, ask=lambda q: asked.append(q) or False, out=lambda line: None,
                        tell=lambda *a: None)
    assert found["asked"] and "Update now: MCP server radare2?" in asked[0] and found["taken"] == []
    assert m.definitions()["radare2"]["image"].endswith(OLD)
    found = o.scheduled(interactive=True, ask=lambda q: True, out=lambda line: None, tell=lambda *a: None)
    assert found["taken"] == ["radare2"] and m.definitions()["radare2"]["image"].endswith(NEW)
    # without a terminal (cron, the timer) ask only tells
    mcp_catalog(tmp_path, [{**RADARE2, "digest": "sha256:" + "4" * 64}], key)
    o.refresh(["mcp"])
    found = o.scheduled(interactive=False, ask=lambda q: pytest.fail("asked without a terminal"),
                        out=lambda line: None, tell=lambda *a: None)
    assert not found["asked"] and found["count"] == 1


def in_window(window="03:00-05:00"):
    """An epoch time inside WINDOW today (local time)."""
    return time.mktime(time.strptime(time.strftime("%Y-%m-%d") + " " + window[:5], "%Y-%m-%d %H:%M")) + 60


def test_auto_takes_it_in_the_window_once_no_instance_runs(tmp_path, key, monkeypatch):
    add_servers(tmp_path, key, RADARE2)
    mcp_catalog(tmp_path, [{**RADARE2, "digest": NEW}], key)
    defaults(mcp_update_mode="auto", update_window="03:00-05:00")
    told = []
    outside = in_window("12:00-13:00")
    found = o.scheduled(interactive=False, out=lambda line: None, tell=lambda *a: told.append(a),
                        clock=lambda: outside)
    assert found["taken"] == [] and "in the update window 03:00-05:00" in found["waiting"][0]
    running = ["radare2"]
    monkeypatch.setattr(m, "instances", lambda name, include_stopped=False: list(running))
    found = o.scheduled(interactive=False, out=lambda line: None, tell=lambda *a: told.append(a),
                        clock=in_window)
    assert found["taken"] == [] and "runs (radare2); taken once it no longer does" in found["waiting"][0]
    assert m.definitions()["radare2"]["image"].endswith(OLD)
    running.clear()  # its last start ended
    found = o.scheduled(interactive=False, out=lambda line: None, tell=lambda *a: told.append(a),
                        clock=in_window)
    assert found["taken"] == ["radare2"] and m.definitions()["radare2"]["image"].endswith(NEW)
    assert told[-1][0] == "sandbox-ai updated what runs here" and "radare2" in told[-1][1]


@pytest.mark.parametrize("mode", ["high", "paranoid"])
def test_high_and_paranoid_never_take_anything_by_themselves(tmp_path, key, mode):
    add_servers(tmp_path, key, RADARE2)
    mcp_catalog(tmp_path, [{**RADARE2, "digest": NEW}], key)
    defaults(mcp_update_mode="auto", mode=mode)
    found = o.scheduled(interactive=False, out=lambda line: None, tell=lambda *a: None, clock=in_window)
    assert found["taken"] == [] and found["items"][0]["auto"] == \
        f"the security mode {mode} takes no update by itself"
    assert m.definitions()["radare2"]["image"].endswith(OLD)


def test_an_unsigned_server_is_never_taken_by_auto(tmp_path, key):
    source = mcp_catalog(tmp_path, [RADARE2])
    m.add("radare2", catalogs=[("c", source)], pull=False, out=lambda line: None, unsigned=True)
    mcp_catalog(tmp_path, [{**RADARE2, "digest": NEW}])
    defaults(mcp_update_mode="auto")
    found = o.scheduled(interactive=False, out=lambda line: None, tell=lambda *a: None, clock=in_window)
    item = found["items"][0]
    assert item["signed"] is False and item["command"] == "sandbox-ai mcp update radare2 --unsigned"
    assert "UNSIGNED" in item["what"] and "not signed" in item["auto"] and found["taken"] == []
    assert m.definitions()["radare2"]["image"].endswith(OLD)


# --- running instances: "runs an older image", restarted in place -----------------------------------------------------

def test_an_instance_of_the_old_image_is_listed_and_restarted(tmp_path, key, monkeypatch):
    add_servers(tmp_path, key, RADARE2)
    mcp_catalog(tmp_path, [{**RADARE2, "digest": NEW}], key)
    o.refresh(["mcp"])
    m.update_servers(["radare2"], yes=True, out=lambda line: None)
    old_image = f"{RADARE2['image']}@{OLD}"
    states = {"radare2": {"image": old_image, "pid": 1, "started_for": {"start": None, "run": None}}}
    monkeypatch.setattr(m, "instances", lambda name, include_stopped=False: list(states))
    monkeypatch.setattr(m, "load_state", lambda name: states.get(name, {}))
    listed = next(e for e in m.server_list() if e["name"] == "radare2")
    assert listed["older"] == [{"instance": "radare2", "runs": old_image,
                                "defined": f"{RADARE2['image']}@{NEW}"}]
    assert listed["instances"][0]["older"] is True
    assert "sandbox-ai mcp restart radare2" in m.older_text("radare2", listed["older"])
    found = o.collect()
    assert [(i["kind"], i["command"]) for i in found["items"]] == [("mcp-instance", "sandbox-ai mcp restart radare2")]
    stopped, started = [], []
    monkeypatch.setattr(m, "stop_locked", lambda instance, timeout=30, quiet=False: stopped.append(instance))

    def start(name, a, vpn, instance):
        started.append((name, instance, a.backend, vpn))
        states[instance] = {"image": m.definitions()[name]["image"]}
    monkeypatch.setattr(m, "ensure_running_locked", start)
    said = []
    result = m.restart_instances("radare2", out=said.append, only_older=True)
    assert result == {"restarted": ["radare2"], "not_restarted": []}
    assert stopped == ["radare2"] and started == [("radare2", "radare2", "podman", None)], \
        "the same instance name: the start's bound socket folder reaches it"
    assert any("its open MCP connections end now" in line and "/mcp, Reconnect" in line for line in said)
    assert m.older_instances("radare2") == []


def test_an_instance_on_a_borrowed_tunnel_is_left(tmp_path, key, monkeypatch):
    add_servers(tmp_path, key, RADARE2)
    monkeypatch.setattr(m, "instances", lambda name, include_stopped=False: ["radare2.aaaa"])
    monkeypatch.setattr(m, "load_state", lambda name: {"image": "x", "lent_by": "run-1"})
    monkeypatch.setattr(m, "stop_locked", lambda *a, **k: pytest.fail("stopped"))
    result = m.restart_instances("radare2", out=lambda line: None)
    assert result["restarted"] == [] and "borrows the tunnel of the run run-1" in result["not_restarted"][0]["why"]


def test_update_restart_and_stop_are_one_or_the_other(tmp_path, key):
    add_servers(tmp_path, key, RADARE2)
    with pytest.raises(ValueError, match="choose one"):
        m.update_servers(["radare2"], yes=True, stop_running=True, restart=True, out=lambda line: None)


def test_the_socket_folder_is_emptied_in_place(tmp_path):
    folder = tmp_path / "sock"
    (folder / "sub").mkdir(parents=True)
    (folder / "server.sock").write_text("old")
    (folder / "link").symlink_to(tmp_path)
    before = folder.stat().st_ino
    m.emptied(folder)
    assert folder.is_dir() and list(folder.iterdir()) == [] and folder.stat().st_ino == before
    assert tmp_path.is_dir(), "a link's target is never followed"


# --- toolchains -------------------------------------------------------------------------------------------------------

def test_lines_are_what_the_catalog_tells_apart():
    assert t.line_width(["21.0.13+9", "17.0.21+9", "11.0.33+10"]) == 1
    assert t.line_width(["3.14.10", "3.13.18", "3.12.16"]) == 2
    assert t.line_width(["26.13.0", "24.22.2", "22.23.4"]) == 1
    assert t.line_width(["0.17.1"], "0.17.0") == 2  # (one version: its patch level is the line)
    assert t.line_width(["17.0.22+1"], "17.0.20+8") == 2 and t.line_width(["0.17.1-2"], "0.17.1-1") == 2
    assert t.line_of("17.0.21+9", 1) == "17" and t.line_of("3.12.16", 2) == "3.12"


def test_a_newer_version_of_an_installed_line_and_never_another_line(tmp_path, key):
    entries = [toolchain(tmp_path, "jdk", "17.0.20+8"), toolchain(tmp_path, "jdk", "21.0.13+9")]
    source = tc_catalog(tmp_path, entries, key)
    t.add("jdk@17", source, keys=trusted(key), out=lambda line: None)
    t.add("jdk@21", source, keys=trusted(key), out=lambda line: None)
    newer = toolchain(tmp_path, "jdk", "17.0.21+9")
    tc_catalog(tmp_path, [newer, entries[1], toolchain(tmp_path, "jdk", "25.0.1+8")], key)
    t.read_catalog(source, keys=trusted(key))  # (outdated --refresh reads the default one: this is its cache)
    rows = t.update_plan(entries=t.cached_catalog(source)[0])
    assert [(r["version"], r["state"], r["to"], r["line"]) for r in rows] == \
        [("17.0.20+8", "newer", "17.0.21+9", "jdk@17"), ("21.0.13+9", "current", None, "jdk@21")], \
        "jdk 25 is another line: a choice, never taken by itself"


def test_toolchain_update_adds_beside_and_removes_the_old_once_unmounted(tmp_path, key, monkeypatch):
    old = toolchain(tmp_path, "jdk", "17.0.20+8")
    source = tc_catalog(tmp_path, [old, toolchain(tmp_path, "jdk", "21.0.13+9")], key)
    t.add("jdk@17", source, keys=trusted(key), out=lambda line: None)
    tc_catalog(tmp_path, [toolchain(tmp_path, "jdk", "17.0.21+9"), toolchain(tmp_path, "jdk", "21.0.13+9")], key)
    mounted = {old["sha256"]: ["brisk-otter"]}
    monkeypatch.setattr(t, "users_of", lambda sha256, runs=None, records=False: [  # (records: R05's remove)
        (name, {"name": name}, "start") if records else name for name in mounted.get(sha256, [])])
    said = []
    result = t.update(["jdk"], source, yes=True, keys=trusted(key), out=said.append, mode="medium")
    assert result["updated"] == ["jdk@17.0.21+9"] and result["removed"] == []
    assert sorted(t.installed()["jdk"]) == ["17.0.20+8", "17.0.21+9"]
    assert t.installed()["jdk"]["17.0.20+8"]["superseded_by"] == "17.0.21+9"
    assert any("stays while brisk-otter mounts it" in line for line in said)
    assert t.chosen(t.installed(), "jdk", "17")["version"] == "17.0.21+9", "a new start takes the new one"
    mounted.clear()  # the sandbox ended
    assert t.remove_superseded(out=lambda line: None) == ["jdk@17.0.20+8"]
    assert sorted(t.installed()["jdk"]) == ["17.0.21+9"]
    assert t.update_plan(entries=t.read_catalog(source, keys=trusted(key))[0])[0]["state"] == "current"


def test_a_rebuilt_toolchain_is_taken_in_place(tmp_path, key):
    source = tc_catalog(tmp_path, [toolchain(tmp_path, "zig", "0.17.1")], key)
    t.add("zig", source, keys=trusted(key), out=lambda line: None)
    rebuilt = toolchain(tmp_path, "zig", "0.17.1", extra=b"\0" * 8)
    tc_catalog(tmp_path, [rebuilt], key)
    rows = t.update_plan(entries=t.read_catalog(source, keys=trusted(key))[0])
    assert rows[0]["state"] == "rebuilt"


def test_a_toolchain_catalog_with_a_bad_signature_offers_nothing(tmp_path, key):
    source = tc_catalog(tmp_path, [toolchain(tmp_path, "jdk", "17.0.20+8")], key)
    t.add("jdk", source, keys=trusted(key), out=lambda line: None)
    path = Path(tc_catalog(tmp_path, [toolchain(tmp_path, "jdk", "17.0.21+9")], key))
    path.write_text(path.read_text().replace("17.0.21+9", "17.0.22+1"))  # changed after it was signed
    entries, signature, _ = t.read_catalog(source, keys=trusted(key))
    assert signature["state"] == "bad"
    assert t.update_plan(entries=entries)[0]["state"] == "refused"
    assert t.cached_catalog(source) == ([], None), "a catalog whose signature does not verify is forgotten"
    with pytest.raises(ValueError, match="does not verify"):
        t.check_signature(entries[0])


def test_outdated_lists_a_toolchain_and_auto_takes_it_in_the_window(tmp_path, key, monkeypatch):
    source = tc_catalog(tmp_path, [toolchain(tmp_path, "python", "3.12.15"), toolchain(tmp_path, "python", "3.13.18")],
                        key)
    monkeypatch.setattr(t, "default_catalog", lambda root=None, environ=None: source)
    real = t.read_catalog
    monkeypatch.setattr(t, "read_catalog", lambda src=None, fetch=None, keys=None: real(src, fetch, trusted(key)))
    t.add("python@3.12", source, out=lambda line: None)
    tc_catalog(tmp_path, [toolchain(tmp_path, "python", "3.12.16"), toolchain(tmp_path, "python", "3.13.18")], key)
    defaults(toolchain_update_mode="auto")
    found = o.scheduled(interactive=False, out=lambda line: None, tell=lambda *a: None, clock=in_window)
    assert [(i["kind"], i["what"], i["command"]) for i in found["items"]] == \
        [("toolchain", "3.12.15 -> 3.12.16", "sandbox-ai toolchain update python@3.12")]
    assert found["taken"][:1] == ["python@3.12.16"] and "removed python@3.12.15" in found["taken"]
    assert sorted(t.installed()["python"]) == ["3.12.16"]


# --- agent images and the Burp jar ------------------------------------------------------------------------------------

def test_an_image_built_from_another_containerfile_is_advised_a_rebuild(tmp_path, monkeypatch):
    images = o.load_module("images")
    own = images.build_hash("claude")
    assert own == images.build_hash("claude") and len(own) == 64
    changed = tmp_path / "copy"
    changed.mkdir()
    for name in ("Containerfile.claude", "telemetry_guard.py", "agent_cli_contract.py"):
        (changed / name).write_bytes((ROOT / "sandbox" / name).read_bytes())
    assert images.build_hash("claude", changed) == own
    (changed / "telemetry_guard.py").write_text("# changed\n")
    assert images.build_hash("claude", changed) != own, "a file it copies in counts"
    labels = {"claude": {images.BUILD_HASH_LABEL: "0" * 64}, "codex": {images.BUILD_HASH_LABEL:
                                                                         images.build_hash("codex")}, "qwen": {}}

    def podman(argv, **kwargs):
        name = argv[-1]
        agent = name.split("/")[-1].split("-sandbox")[0]
        if "inspect" in argv and agent in labels and name.endswith("-sandbox:latest"):
            return subprocess.CompletedProcess(argv, 0, json.dumps([{"Id": "f" * 64, "Labels": labels[agent]}]), "")
        return subprocess.CompletedProcess(argv, 1, "", "no such image")
    monkeypatch.setattr(o, "podman_there", lambda: True)
    found = o.collect(run=podman)
    assert [(i["kind"], i["name"], i["command"], i["auto"]) for i in found["items"]] == \
        [("image", "claude", "sandbox-ai build claude", "an image is built again when you say so, never by itself: sandbox-ai outdated --update")]
    rows = {row["target"]: row for row in images.images(run=podman)}
    assert rows["codex"]["build_hash"] == "current" and rows["qwen"]["build_hash"] is None  # (before 0.2.2: unknown)


def test_the_burp_jar_of_an_image_before_the_update_is_named(tmp_path, key, monkeypatch):
    burp = m.burp_module()
    jar = burp.data_folder() / "burp-mcp-all.jar"
    jar.parent.mkdir(parents=True)
    jar.write_bytes(b"jar")
    assert burp.written_from() is None  # (a jar written before 0.2.2: not known)
    jar.with_name(jar.name + ".json").write_text(json.dumps({"image": f"ghcr.io/x/burp@{OLD}", "sha256": "a" * 64}))
    definition = {"image": f"ghcr.io/x/burp@{NEW}", "endpoint": "http://127.0.0.1:9876/mcp", "network": "none",
                  "burp": {"mode": "host", "edition": None}, "source": "mcp:burp"}
    monkeypatch.setattr(m, "read_config", lambda: (None, {"burp": definition}))
    monkeypatch.setattr(m, "definitions", lambda *a, **k: {"burp": definition})
    monkeypatch.setattr(m, "newer_pin", lambda d, entry=None: None)
    monkeypatch.setattr(m, "older_instances", lambda name, d=None: [])
    items = o.mcp_items()
    assert [(i["kind"], i["command"]) for i in items] == [("burp", "sandbox-ai mcp burp extension --as burp")]


# --- settings, the command, the timer ---------------------------------------------------------------------------------

def test_the_modes_are_checked_where_defaults_are_read(tmp_path):
    launcher = load("agent_sandbox_outdated_test", "agent_sandbox.py")
    assert launcher.OUTDATED_MODES == o.MODES and launcher.OUTDATED_KEYS == tuple(o.KEYS.values())
    defaults_cmd = load("defaults_cmd_outdated_test", "defaults_cmd.py")
    path = u.defaults_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    for key_name in o.KEYS.values():
        with pytest.raises(ValueError, match=f"{key_name} is one of off, notify, ask, auto"):
            defaults_cmd.check({"version": 1, key_name: "sometimes"}, path)
        defaults_cmd.check({"version": 1, key_name: "auto"}, path)
    assert defaults_cmd.describe()["outdated_modes"] == list(o.MODES)


def test_the_update_timer_runs_the_check_along_unless_both_are_off(monkeypatch):
    ran = []
    monkeypatch.setattr(o, "scheduled", lambda **kwargs: ran.append(kwargs) or {})
    monkeypatch.setitem(sys.modules, "sandbox_ai_outdated_for_updates", o)
    u.outdated_along(out=lambda line: None)
    assert ran and ran[0]["interactive"] is False
    defaults(mcp_update_mode="off", toolchain_update_mode="off")
    u.outdated_along(out=lambda line: None)
    assert len(ran) == 1


def test_version_verbose_says_the_last_count_for_hosts_list(tmp_path):
    hosts = load("hosts_outdated_test", "hosts.py")
    info = hosts.installation("sandbox-ai 0.2.2\ninstalled in: /x\nupdate mode: notify\n"
                              "outdated: 3 (as of 2026-11-25T10:00:00Z; sandbox-ai outdated)\n")
    assert info["outdated"] == 3
    assert "outdated: 3" in hosts.status_text({"version": "0.2.2", **info})
    assert "outdated" not in hosts.status_text({"version": "0.2.2", **hosts.installation("sandbox-ai 0.2.2\n")})


# --- end to end through ./sandbox-ai ----------------------------------------------------------------------------------

def test_e2e_outdated_through_sandbox_ai(tmp_path):
    host = Host(tmp_path / "h")
    host.env["SANDBOX_AI_MCP_NO_IMAGE_CHECK"] = "1"
    (tmp_path / "registry.json").write_text(json.dumps([f"{RADARE2['image']}@{NEW}"]))
    host.env["FAKE_PODMAN_REGISTRY"] = str(tmp_path / "registry.json")
    path = tmp_path / "catalog.json"
    path.write_text(json.dumps({"schema": "axross-mcp-catalog", "version": 1, "entries": [RADARE2]}))
    done = host.run("mcp", "add", "radare2", "--catalog", str(path), "--no-pull", "--unsigned", timeout=120)
    assert done.returncode == 0, done.stderr
    listed = host.run("outdated", "--no-images", timeout=120)
    assert listed.returncode == 0 and "Nothing outdated" in listed.stdout, listed.stdout + listed.stderr
    path.write_text(json.dumps({"schema": "axross-mcp-catalog", "version": 1,
                                "entries": [{**RADARE2, "digest": NEW}]}))
    refreshed = host.run("outdated", "--refresh", "--no-images", "--json", timeout=120)
    assert refreshed.returncode == 0, refreshed.stderr
    found = json.loads(refreshed.stdout)
    assert [(i["kind"], i["name"], i["command"]) for i in found["items"]] == \
        [("mcp", "radare2", "sandbox-ai mcp update radare2 --unsigned")]
    text = host.run("outdated", "--no-images", timeout=120).stdout
    assert "1 outdated; as the catalogs were read" in text and "sandbox-ai mcp update radare2 --unsigned" in text
    assert "outdated: 1 (as of " in host.run("version", "--verbose", timeout=60).stdout
    # an image built by an older sandbox-ai (another build-hash) and one built now
    host.add_image("localhost/claude-sandbox:latest", labels={"sandbox-ai.build-hash": "0" * 64})
    built = host.run("build", "codex", timeout=300)
    assert built.returncode == 0, built.stderr
    images = json.loads(host.run("outdated", "--json", timeout=120).stdout)["items"]
    assert [(i["kind"], i["name"]) for i in images if i["kind"] == "image"] == [("image", "claude")]
    assert host.run("defaults", "set", "mcp_update_mode", "sometimes", timeout=60).returncode != 0
    assert host.run("defaults", "set", "mcp_update_mode", "auto", timeout=60).returncode == 0
    refused = host.run("outdated", "--update", "--no-images", timeout=120)
    assert refused.returncode != 0 and "give --yes" in refused.stderr, refused.stdout + refused.stderr
    taken = host.run("outdated", "--update", "--yes", "--no-images", timeout=300)
    assert taken.returncode == 0, taken.stdout + taken.stderr
    definition = json.loads((host.home / ".config/sandbox-ai/mcp.json").read_text())["radare2"]
    assert definition["image"] == f"{RADARE2['image']}@{NEW}"
    assert "Nothing outdated" in host.run("outdated", "--no-images", timeout=120).stdout


# --- doctor -----------------------------------------------------------------------------------------------------------

def test_doctor_says_a_rebuild_an_older_instance_and_a_newer_toolchain(tmp_path, key, monkeypatch):
    doctor = load("doctor_outdated_test", "doctor.py")
    images = o.load_module("images")
    with monkeypatch.context() as patched:
        patched.setattr(doctor.shutil, "which", lambda name: "/usr/bin/podman")
        patched.setattr(doctor, "podman_answers", lambda url=None: True)
        for labels, state in ((f"1.0.42|{'0' * 64}", "warn"), (f"1.0.42|{images.build_hash('claude')}", "ok"),
                              ("1.0.42|<no value>", "ok"), ("1.0.42", "ok")):
            patched.setattr(doctor, "run", lambda argv, labels=labels: (0, labels))
            found = doctor.check_image("claude")
            assert found[0] == state, (labels, found)
            if state == "warn":
                assert "another Containerfile" in found[2] and found[3] == "sandbox-ai build claude"
    older = [{"instance": "radare2", "runs": f"x@{OLD}", "defined": f"x@{NEW}"}]
    servers = [{"name": "radare2", "own": True, "kind": "image", "definition": {"source": "mcp:radare2"},
                "newer": None, "older": older}]
    state, _, detail, fix = doctor.check_mcp_images(servers)
    assert state == "warn" and "radare2" in detail and fix == "sandbox-ai mcp restart radare2"
    assert doctor.check_toolchains_outdated()[0] == "skip"
    source = tc_catalog(tmp_path, [toolchain(tmp_path, "jdk", "17.0.20+8"), toolchain(tmp_path, "jdk", "21.0.13+9")],
                        key)
    monkeypatch.setattr(t, "default_catalog", lambda root=None, environ=None: source)
    t.add("jdk@17", source, keys=trusted(key), out=lambda line: None)
    tc_catalog(tmp_path, [toolchain(tmp_path, "jdk", "17.0.21+9"), toolchain(tmp_path, "jdk", "21.0.13+9")], key)
    t.read_catalog(source, keys=trusted(key))
    # (doctor loads a toolchains.py of its own: the published catalog's cache entry is this one's)
    cache = json.loads(t.catalog_cache_file().read_text())
    t.catalog_cache_file().write_text(json.dumps({t.CATALOG: cache[source]}))
    state, _, detail, fix = doctor.check_toolchains_outdated()
    assert state == "warn" and "jdk 17.0.20+8 -> 17.0.21+9" in detail and fix == "sandbox-ai toolchain update jdk@17"


def test_e2e_toolchain_update_and_mcp_restart_through_sandbox_ai(tmp_path):
    host = Host(tmp_path / "h")
    folder = tmp_path / "catalog"
    folder.mkdir()
    source = tc_catalog(folder, [toolchain(folder, "jdk", "17.0.20+8"), toolchain(folder, "jdk", "21.0.13+9")])
    added = host.run("toolchain", "add", "jdk@17", "--catalog", source, "--unsigned", timeout=120)
    assert added.returncode == 0, added.stderr
    tc_catalog(folder, [toolchain(folder, "jdk", "17.0.21+9"), toolchain(folder, "jdk", "21.0.13+9")])
    refused = host.run("toolchain", "update", "--catalog", source, "--check", "--json", timeout=120)
    rows = json.loads(refused.stdout)["toolchains"]
    assert [(r["version"], r["state"]) for r in rows] == [("17.0.20+8", "refused")], "added unsigned: --unsigned"
    checked = host.run("toolchain", "update", "--catalog", source, "--unsigned", "--check", "--json", timeout=120)
    assert [(r["version"], r["state"], r["to"]) for r in json.loads(checked.stdout)["toolchains"]] == \
        [("17.0.20+8", "newer", "17.0.21+9")]
    no_terminal = host.run("toolchain", "update", "--catalog", source, "--unsigned", timeout=120)
    assert no_terminal.returncode != 0 and "give --yes" in no_terminal.stderr
    updated = host.run("toolchain", "update", "jdk@17", "--catalog", source, "--unsigned", "--yes", timeout=300)
    assert updated.returncode == 0, updated.stdout + updated.stderr
    assert "jdk 17.0.20+8 -> 17.0.21+9" in updated.stdout and "removed jdk 17.0.20+8" in updated.stdout
    listed = json.loads(host.run("toolchain", "list", "--json", timeout=60).stdout)
    assert [(r["name"], r["version"]) for r in listed] == [("jdk", "17.0.21+9")]
    path = tmp_path / "mcp.json"
    path.write_text(json.dumps({"schema": "axross-mcp-catalog", "version": 1, "entries": [RADARE2]}))
    host.env["SANDBOX_AI_MCP_NO_IMAGE_CHECK"] = "1"
    assert host.run("mcp", "add", "radare2", "--catalog", str(path), "--no-pull", "--unsigned",
                    timeout=120).returncode == 0
    restarted = host.run("mcp", "restart", "radare2", "--json", timeout=120)
    assert restarted.returncode == 0 and json.loads(restarted.stdout) == {"restarted": [], "not_restarted": []}
    assert "no instance of it runs" in restarted.stderr
    assert host.run("mcp", "restart", "nothere", timeout=60).returncode != 0
