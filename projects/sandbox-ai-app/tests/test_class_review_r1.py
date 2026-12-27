"""Class review round 1, group R1 (2026-12-21): a host is judged by its own data, never this machine's - its version
before an update is advised (R1-5), its version for --workspaces-as-given (R1-6, R1-7)."""
import os

import pytest

pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import backend, widgets  # noqa: E402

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


def hosts_at(sai, versions):
    """Hosts NAME: VERSION (None: added, its version never read) in an isolated list of hosts, each status kept as
    `hosts list` keeps it."""
    hosts = sai.module("hosts")
    hosts.save({name: hosts.check(name, {"ssh": f"admin@192.0.2.{10 + i}"}) for i, name in enumerate(versions)})
    for name, version in versions.items():
        if version:
            hosts.ask_version(name, command=lambda host, args, timeout, v=version: (0, f"sandbox-ai {v}\n", ""))
    return hosts


def bumped(version, step):
    major, minor, patch = (int(part) for part in version.split(".")[:3])
    return f"{major}.{minor}.{max(patch + step, 0)}" if patch + step >= 0 else f"{major}.{minor - 1}.99"


# -- R1-5: an update is advised only to a host that is older --


@needs_sai
def test_a_usage_refusal_advises_an_update_only_to_an_older_host(isolated, monkeypatch):
    """The user's pattern (2026-12-21): a host on this machine's version was told it is too old and to take this
    machine's copy. Its kept version decides (never asked here: pages call it on the window's thread); one whose
    version is not known is told to update, as before."""
    sai = backend.SandboxAI()
    here = sai.version().split()[0]
    hosts_at(sai, {"same": here, "older": bumped(here, -1), "newer": bumped(here, 1), "unread": None})
    asked = []
    monkeypatch.setattr(sai, "host_run", lambda name, *args, timeout=120, input=None: asked.append(name) or (
        255, "", "not asked"))
    refused = (2, "", "usage: sandbox-ai keep ...\nsandbox-ai keep: error: unrecognized arguments: --only\n")
    for name in ("older", "unread"):
        said = sai.too_old_text(name, refused, "keep")
        assert backend.too_old_said(said) == (name, True) and "needs a newer version" in said, (name, said)
    for name in ("same", "newer"):
        said = sai.too_old_text(name, refused, "keep")
        assert said and "needs a newer version" not in said, (name, said)
        # (never the host's update - a downgrade; a newer host's refusal says "Update this machine.": that update is
        # offered with it, too_old_texts)
        assert backend.too_old_said(said) == (None if name == "same" else ("local", False)), (name, said)
        assert "unrecognized arguments: --only" in said, said
    assert bumped(here, 1) in sai.too_old_text("newer", refused, "keep")
    assert sai.too_old_text("same", (1, "", "no such run"), "keep") is None
    assert not asked, "no SSH on the window's thread"


# -- R1-6, R1-7: --workspaces-as-given from the host's version, never this machine's --


@needs_sai
def test_the_options_read_from_a_hosts_help_never_tell_as_given(isolated, monkeypatch):
    """The option is hidden from --help: options read (even if a faked list had it) never stand for the version."""
    sai = backend.SandboxAI()
    hosts_at(sai, {"ct1": None})
    sai.__dict__["_launch_options"] = {("ct1", "claude", None): (0.0, {"--workspace", backend.AS_GIVEN})}
    assert not sai.host_knows_as_given("ct1", "claude")


@needs_sai
def test_the_fix_plan_of_a_host_takes_as_given_by_that_hosts_version(isolated, monkeypatch):
    sai = backend.SandboxAI()
    hosts_at(sai, {"old": "0.1.70", "ct1": sai.version().split()[0]})
    sent = []

    def host_run(name, *args, timeout=120, input=None):
        sent.append((name, args))
        return 0, '{"fixes": [], "questions": [], "mode": "high"}', ""
    monkeypatch.setattr(sai, "host_run", host_run)
    monkeypatch.setattr(sai, "knows_option", lambda option: True)  # (this machine's launcher: never asked for a host)
    sai.host_fix_plan("old", "claude", ["--workspace", "/srv/x"])
    assert backend.AS_GIVEN not in sent[-1][1], sent[-1]
    sai.host_fix_plan("ct1", "claude", ["--workspace", "/srv/x"])
    assert sent[-1][1][-2:] == (backend.AS_GIVEN, "--fix-plan"), sent[-1]


# -- R1-8: the Board's score judges another host's folders by their text, never this machine's disk and HOME --


@needs_sai
def test_the_score_of_a_board_on_another_host_never_reads_this_machines_disk(tmp_path, monkeypatch):
    """A workspace that is a link to this machine's HOME here is a folder of ct1 there: no "your HOME" (-30) for a
    board that starts on ct1; the same board here has it. The HOME of ct1 named as ~ is that host's."""
    from test_start_hosts import chosen
    from sandbox_ai_app import board as B
    from sandbox_ai_app.board_view import BoardPage
    from pathlib import Path
    pytest.importorskip("PySide6.QtWidgets")
    from PySide6 import QtWidgets
    QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    sai = backend.SandboxAI()
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    monkeypatch.setattr(sai, "hosts_supported", lambda: True)
    monkeypatch.setattr(sai, "host_entries", lambda: [{"name": "local", "kind": "local"},
                                                      {"name": "ct1", "kind": "ssh", "ssh": "a@192.0.2.1"}])
    monkeypatch.setattr(sai, "host_launch_options", lambda name, agent, fresh=False: set())
    monkeypatch.setattr(sai, "host_dry_run", lambda host, agent, argv: ({"on": host}, ""))
    monkeypatch.setattr(sai, "host_run", lambda host, *args, timeout=120, input=None: (255, "", "no route"))
    link = tmp_path / "proj"
    link.symlink_to(Path.home())
    page = BoardPage(sai, lambda *a, **k: None, lambda: {"board_grid": 20})
    page.add_node("workspace", path=str(link))
    page.refresh()
    assert any("your HOME" in badge.text for badge in page.board_findings[1])
    chosen(page.host_choice, "ct1")
    page.refresh()
    texts = [badge.text for badge in page.board_findings[1]]
    assert not any("your HOME" in text for text in texts), texts
    score_there = B.badges(page.board, host="ct1")[0]
    assert score_there > B.badges(page.board)[0]
    for node in page.board.of_kind("workspace"):
        page.board.remove(node.id)
    page.add_node("workspace", path="~")
    page.refresh()
    assert any("the HOME on ct1" in badge.text for badge in page.board_findings[1]), \
        [badge.text for badge in page.board_findings[1]]
