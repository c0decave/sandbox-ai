"""A host's kept status (hosts-status.json, written by hosts list, the Hosts page, an update) is a cache: class review
round 2 B (R2B-2, R2B-5).

- R2B-5: a refresh that asked other hosts wrote back the whole file it had read before, over a status another
  process (an update of one host) kept meanwhile: the updated host showed its old version again.
- R2B-2: a status kept for days names a version the host no longer runs (update mode auto at night, its own
  update, pip): a gate that drops the answers of a restart, refuses a command or advises an update asks the host
  again when its kept status is older than STATUS_TTL - never from the stale entry alone.
"""
import importlib.util
import json
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load_hosts(name="hosts_for_kept_status"):
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / "hosts.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def h(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    (tmp_path / "home").mkdir()
    module = load_hosts()
    module.save({name: module.check(name, {"ssh": f"user@{name}"}) for name in ("h1", "h2")})
    return module


def status(version, checked=None):
    return {"version": version, "kind": "user", "path": None, "prefix": None, "available": None, "update": None,
            "error": None, "fixed": [], "checked": int(time.time()) if checked is None else checked}


def kept(h, name, version, age):
    entries = h.load_statuses()
    entries[name] = {**status(version, int(time.time() - age)), "ssh": f"user@{name}", "port": 22}
    h.save_statuses(entries)


# --- R2B-5: a refresh never writes back a status kept meanwhile ------------------------------------------------------

def test_a_refresh_keeps_a_status_kept_while_it_asked_other_hosts(h, monkeypatch):
    kept(h, "h1", "0.2.86", 30)  # fresh: the refresh below does not ask h1
    kept(h, "h2", "0.2.86", 3 * 86400)  # stale: asked
    asked, release = threading.Event(), threading.Event()
    versions = {"h1": "0.2.87", "h2": "0.2.86"}

    def host_status(name, path=None, runner=None, check=True):
        if name == "h2":
            asked.set()
            assert release.wait(10)
        return {"name": name, **status(versions[name])}
    monkeypatch.setattr(h, "host_status", host_status)
    assert h.statuses(["h1"], cached=True)["h1"]["version"] == "0.2.86", "the fixture's status is valid"
    refresh = threading.Thread(target=h.statuses, args=(["h1", "h2"],))
    refresh.start()
    assert asked.wait(10)
    h.keep_status("h1")  # the update of h1 ends meanwhile (its own process: sandbox-ai hosts update h1)
    assert h.load_statuses()["h1"]["version"] == "0.2.87"
    release.set()
    refresh.join(10)
    assert h.load_statuses()["h1"]["version"] == "0.2.87", "the refresh wrote back h1's earlier status"
    assert h.load_statuses()["h2"]["version"] == "0.2.86"


def test_a_refresh_keeps_a_status_another_process_kept_meanwhile(h, monkeypatch, tmp_path):
    """The same across processes: the lock is a file lock, not only this process's."""
    kept(h, "h1", "0.2.86", 30)
    kept(h, "h2", "0.2.86", 3 * 86400)
    asked, release = threading.Event(), threading.Event()

    def host_status(name, path=None, runner=None, check=True):
        begun = int(time.time())  # (host_status's "checked": when it began to ask)
        asked.set()
        assert release.wait(30)
        return {"name": name, **status("0.2.86", begun)}
    monkeypatch.setattr(h, "host_status", host_status)
    refresh = threading.Thread(target=h.statuses, args=(["h1", "h2"],))
    refresh.start()
    assert asked.wait(10)
    code = ("import importlib.util,sys,time;spec=importlib.util.spec_from_file_location('h',sys.argv[1]);"
            "m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);"
            "m.host_status=lambda n,p=None,r=None,check=True:{'name':n,'version':'0.2.87','kind':'user',"
            "'checked':int(time.time())};m.keep_status('h1')")
    subprocess.run([sys.executable, "-c", code, str(ROOT / "sandbox" / "hosts.py")], check=True, timeout=60)
    assert h.load_statuses()["h1"]["version"] == "0.2.87"
    release.set()
    refresh.join(30)
    assert h.load_statuses()["h1"]["version"] == "0.2.87"


def test_a_refresh_still_keeps_what_it_asked(h, monkeypatch):
    kept(h, "h1", "0.2.85", 3 * 86400)
    monkeypatch.setattr(h, "host_status", lambda name, path=None, runner=None, check=True:
                        {"name": name, **status("0.2.87")})
    assert h.statuses(["h1"])["h1"]["version"] == "0.2.87"
    assert h.load_statuses()["h1"]["version"] == "0.2.87"


# --- R2B-2: a stale kept version is asked again before it says "older" ---------------------------------------------

def asker(version, calls):
    def command(host, args, timeout):
        calls.append((host, args))
        return 0, f"sandbox-ai {version}\ninstalled: user\n", ""
    return command


def test_a_stale_older_kept_version_is_asked_again(h):
    kept(h, "h1", "0.2.86", 3 * 86400)
    calls = []
    version, key = h.verified_version("h1", (0, 2, 87), command=asker("0.2.87", calls))
    assert (version, key) == ("0.2.87", (0, 2, 87)) and calls == [("h1", ["version", "--verbose"])]
    assert h.known_version("h1") == ("0.2.87", (0, 2, 87)), "kept for the next gate"
    calls.clear()
    assert h.verified_version("h1", (0, 2, 87), command=asker("0.2.87", calls))[0] == "0.2.87" and not calls


def test_a_fresh_older_kept_version_is_taken_as_it_is(h):
    kept(h, "h1", "0.2.86", 30)
    calls = []
    assert h.verified_version("h1", (0, 2, 87), command=asker("0.2.87", calls)) == ("0.2.86", (0, 2, 86))
    assert not calls


def test_a_stale_kept_version_new_enough_is_not_asked(h):
    kept(h, "h1", "0.2.87", 3 * 86400)
    calls = []
    assert h.verified_version("h1", (0, 2, 87), command=asker("0.2.88", calls)) == ("0.2.87", (0, 2, 87))
    assert not calls


def test_a_host_that_does_not_answer_keeps_its_kept_version(h):
    kept(h, "h1", "0.2.86", 3 * 86400)
    assert h.verified_version("h1", (0, 2, 87), command=lambda host, args, timeout: (255, "", "unreachable")) == \
        ("0.2.86", (0, 2, 86))


def test_a_host_that_does_not_answer_is_asked_again_only_after_the_ttl(h):
    """Every gate of every web request asked an unreachable host again (an SSH timeout each): the attempt is kept."""
    kept(h, "h1", "0.2.86", 3 * 86400)
    calls = []

    def silent(host, args, timeout):
        calls.append(host)
        return 255, "", "unreachable"
    for _ in range(3):
        assert h.verified_version("h1", (0, 2, 87), command=silent) == ("0.2.86", (0, 2, 86))
    assert calls == ["h1"], "asked once per STATUS_TTL"
    entries = h.load_statuses()
    entries["h1"]["version_asked"] -= h.STATUS_TTL + 1
    h.save_statuses(entries)
    assert h.verified_version("h1", (0, 2, 87), command=asker("0.2.87", calls))[0] == "0.2.87"
    assert calls == ["h1", ("h1", ["version", "--verbose"])]


def test_asking_again_keeps_the_rest_of_the_status(h):
    entries = h.load_statuses()
    entries["h1"] = {**status("0.2.86", int(time.time() - 86400)), "available": "0.2.87", "update": True,
                     "ssh": "user@h1", "port": 22}
    h.save_statuses(entries)
    h.verified_version("h1", (0, 2, 87), command=asker("0.2.87", []))
    entry = h.load_statuses()["h1"]
    assert entry["version"] == "0.2.87" and entry["available"] == "0.2.87"
    assert entry["update"] is False, "no update offered for the version it now runs"
    assert entry["checked"] < time.time() - 3600, "the whole status (its update check) is still asked by hosts list"


def test_older_than_with_verify_asks_a_stale_status(h, monkeypatch):
    kept(h, "h1", "0.2.86", 3 * 86400)
    calls = []
    monkeypatch.setattr(h, "run", lambda name, args, timeout=120, path=None, **kw: (
        calls.append(args) or (0, "sandbox-ai 0.2.87\ninstalled: user\n", "")))
    assert h.older_than("h1", (0, 2, 87)) == "0.2.86"  # (a window's thread: never asked)
    assert not calls
    assert h.older_than("h1", (0, 2, 87), verify=True) is None and calls == [["version", "--verbose"]]


def test_update_from_here_never_downgrades_a_newer_host(h, monkeypatch):
    """R2B-2: an "update from here" advised from a stale status would install this machine's older copy."""
    monkeypatch.setattr(h, "module_version", lambda: "0.2.87")
    monkeypatch.setattr(h, "run_fixing", lambda name, args, **kw: (0, "sandbox-ai 0.2.90\ninstalled in: /home/u/.local/share/sandbox-ai/versions/0.2.90\n", "",
                                                                    [], []))
    monkeypatch.setattr(h, "install", lambda *a, **kw: pytest.fail("installed an older copy over a newer one"))
    result = h.update("h1", from_here=True)
    assert result["error"] and "0.2.90" in result["error"] and "0.2.87" in result["error"], result
    assert json.dumps(result)
