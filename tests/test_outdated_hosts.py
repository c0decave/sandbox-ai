"""sandbox-ai outdated on other hosts (user 2026-12-26: "der updated outdated und update all sollte auch in der app
sinvoll zu haben sein und auch fuer remote hosts"): `outdated --hosts HOST[,HOST|all]` lists what runs there and has
an update, `outdated --update --hosts ...` takes it there - each by `hosts run`, what the host says (image i of n)
passed on as it comes, its result in --json under "hosts". `--only image` (the Images page's Rebuild outdated) takes
only the images. A host whose sandbox-ai is too old for these options gets its update offered first
(hosts.update_offered), then the command runs again.

Through the real ./sandbox-ai with Podman and ssh faked (live_fakes.py: route_ssh runs the other host's sandbox-ai as
that user)."""
import importlib.util
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from live_fakes import Host  # noqa: E402
from test_image_refresh_e2e import OLD, built, quiet  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def two_hosts(tmp_path):
    here, there = Host(tmp_path / "here"), Host(tmp_path / "there")
    quiet(here)
    quiet(there)
    here.route_ssh("user@192.0.2.9", there)
    assert here.run("hosts", "add", "ct1", "user@192.0.2.9").returncode == 0
    return here, there


def test_e2e_outdated_lists_and_updates_what_runs_on_another_host(tmp_path):
    here, there = two_hosts(tmp_path)
    there.add_image("localhost/codex-sandbox:latest", labels=OLD)
    listed = here.run("outdated", "--json", "--hosts", "ct1", timeout=600)
    data = json.loads(listed.stdout)
    (host,) = data["hosts"]
    assert host["name"] == "ct1" and host["error"] is None, (host, listed.stderr[-2000:])
    assert [i["name"] for i in host["result"]["items"] if i["kind"] == "image"] == ["codex"], host
    text = here.run("outdated", "--hosts", "ct1", timeout=600)
    assert "on ct1:" in text.stdout and "codex" in text.stdout, text.stdout
    taken = here.run("outdated", "--update", "--yes", "--json", "--hosts", "ct1", timeout=900)
    result = json.loads(taken.stdout)
    (host,) = result["hosts"]
    assert {row["name"]: row["status"] for row in host["result"]["done"]["images"]} == {"codex": "updated"}, \
        taken.stderr[-3000:]
    assert "ct1: sandbox-ai outdated: image 1 of 1: building codex" in taken.stderr, taken.stderr[-3000:]
    assert built(there, "localhost/codex-sandbox:latest") and not here.builds(), "built there, nothing here"


def test_e2e_only_images_leaves_the_rest(tmp_path):
    host = Host(tmp_path / "h")
    quiet(host)
    host.add_image("localhost/codex-sandbox:latest", labels=OLD)
    listed = json.loads(host.run("outdated", "--json", "--only", "image", timeout=300).stdout)
    assert {i["kind"] for i in listed["items"]} == {"image"}, listed["items"]
    bad = host.run("outdated", "--only", "everything", timeout=120)
    assert bad.returncode == 2 and "--only" in bad.stderr, bad.stderr


def test_a_host_too_old_for_the_options_is_updated_first_then_asked_again(monkeypatch):
    o = load("sandbox_outdated_hosts_test", "outdated.py")
    calls, offered = [], []
    answers = [(2, "", "sandbox-ai outdated: error: unrecognized arguments: --only image\n"),
               (0, json.dumps({"items": [], "count": 0}), "")]

    def run_lines(name, args, on_line, timeout=0):
        calls.append((name, list(args)))
        return answers.pop(0)
    hosts = o.load_module("hosts")
    monkeypatch.setattr(hosts, "run_lines", run_lines)
    monkeypatch.setattr(hosts, "update_offered", lambda name, message, **k: offered.append((name, message)) or True)
    row = o.on_host("ct1", ["outdated", "--json", "--only", "image"], say=lambda text: None)
    assert offered and offered[0][0] == "ct1" and "unrecognized arguments" in offered[0][1]
    assert len(calls) == 2 and calls[0] == calls[1], "the same command again after the update"
    assert row == {"name": "ct1", "result": {"items": [], "count": 0}, "error": None}


def test_a_host_that_declines_or_cannot_answer_is_its_error_not_a_crash(monkeypatch):
    o = load("sandbox_outdated_hosts_test2", "outdated.py")
    hosts = o.load_module("hosts")
    monkeypatch.setattr(hosts, "run_lines", lambda name, args, on_line, timeout=0: (255, "", "ssh: no route to host\n"))
    monkeypatch.setattr(hosts, "update_offered", lambda *a, **k: False)
    row = o.on_host("ct1", ["outdated", "--json"], say=lambda text: None)
    assert row["result"] is None and "no route to host" in row["error"], row


def test_hosts_names_are_checked_before_anything_is_asked(tmp_path, monkeypatch):
    o = load("sandbox_outdated_hosts_test3", "outdated.py")
    monkeypatch.setattr(o.load_module("hosts"), "load", lambda *a, **k: {"ct1": {}, "mac": {}})
    assert o.host_names("all") == ["ct1", "mac"] and o.host_names("mac") == ["mac"]
    with pytest.raises(ValueError, match="no host nope"):
        o.host_names("ct1,nope")
