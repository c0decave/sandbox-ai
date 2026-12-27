"""Class review round 2, group B (2026-12-21), R2B-2: a host's version was judged from a status kept for days. An
updated host (its update mode auto, its own update, pip) was called older: its restarts went without the answers of
their questions. A kept status that says older and is older than STATUS_TTL is asked again in a worker first."""
import os
import time

import pytest

pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import backend, stop_keep, widgets  # noqa: E402

needs_sai = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                               reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")


@pytest.fixture
def isolated(tmp_path, monkeypatch):
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "runtime"),
                      ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache")):
        monkeypatch.setenv(name, str(tmp_path / sub))
    (tmp_path / "runtime").mkdir()
    monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    return tmp_path


def kept(sai, version, age):
    """Host h1, its status kept AGE seconds ago (a hosts list then) with VERSION."""
    hosts = sai.module("hosts")
    hosts.save({"h1": hosts.check("h1", {"ssh": "admin@192.0.2.10"})})
    hosts.save_statuses({"h1": {"name": "h1", "version": version, "kind": "user", "path": None, "prefix": None,
                                "available": None, "update": None, "error": None, "fixed": [],
                                "checked": int(time.time() - age), "ssh": "admin@192.0.2.10", "port": 22}})


def host_runs(sai, monkeypatch, version):
    asked = []
    monkeypatch.setattr(sai, "host_run", lambda name, *args, timeout=120, input=None: asked.append((name, args)) or (
        0, f"sandbox-ai {version}\n", ""))
    return asked


@needs_sai
def test_a_stale_older_status_is_asked_again_in_the_worker(isolated, monkeypatch):
    sai = backend.SandboxAI()
    kept(sai, "0.2.86", 3 * 86400)
    asked = host_runs(sai, monkeypatch, "0.2.89")
    assert sai.restart_answers("h1", "mode") == ({"again"}, "0.2.86")  # (the window's thread: no SSH)
    assert not asked
    assert sai.restart_answers_checked("h1", "mode") == ({"again", "kept"}, "0.2.89")
    assert asked == [("h1", ("version", "--verbose"))]
    assert sai.restart_answers("h1", "mode") == ({"again", "kept"}, "0.2.89"), "kept for the next restart"


@needs_sai
def test_a_fresh_older_status_is_believed(isolated, monkeypatch):
    sai = backend.SandboxAI()
    kept(sai, "0.2.86", 30)
    asked = host_runs(sai, monkeypatch, "0.2.87")
    assert sai.restart_answers_checked("h1", "mode") == ({"again"}, "0.2.86") and not asked


def sync_runner(function, *args, done, **kw):
    try:
        found, error = function(*args), None
    except Exception as exc:  # noqa: BLE001 - as widgets.background hands it on
        found, error = None, exc
    done(found, error)


@needs_sai
@pytest.mark.parametrize("now", ["0.2.89", "0.2.86"])
def test_a_restart_asks_the_answers_an_updated_host_takes(isolated, monkeypatch, now):
    """again_before (mode --restart): the stale 0.2.86 asked again in the background; a host that now runs 0.2.89
    (RESTART_ANSWERS_SINCE, moved there in 4f940cf29) is asked about what you kept (--take-kept) and not called
    older; one still on 0.2.86 is, as before."""
    sai = backend.SandboxAI()
    kept(sai, "0.2.86", 3 * 86400)
    asked = host_runs(sai, monkeypatch, now)
    older, after, words = [], [], []
    monkeypatch.setattr(stop_keep, "older_said", lambda page, host, version: older.append(version))
    monkeypatch.setattr(stop_keep, "kept_after", lambda page, sai_, host, name, w, then, **kw: after.append(name) or
                        then(w))
    monkeypatch.setattr(stop_keep, "with_again", lambda page, sai_, targets, then, **kw: then({}))
    stop_keep.again_before(None, sai, "h1", "web", words.append, kept=True, command="mode", runner=sync_runner)
    assert asked == [("h1", ("version", "--verbose"))]
    assert words == [[]]
    if now == "0.2.89":
        assert not older and after == ["web"]
    else:
        assert older == ["0.2.86"] and not after
