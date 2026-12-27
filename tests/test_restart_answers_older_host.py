"""Coordinator 2026-12-21 (bug class B2, version skew): the web interface sends the answers of a restart's questions
(--again, --again-only, --no-again, --take-kept, --no-take-kept) with `agents add --restart`, `mode --restart` and
`mcp attach|start --restart` only where the host's sandbox-ai takes them. A host as old as 0.2.85 - known by its kept
version, or found out by its refusal ("unrecognized arguments") when its version is not known - still gets its
restart, without the words it does not know, and the answer says briefly that the host is older ("older")."""
import json

import pytest

import test_web as tw
from test_web import logged_in  # noqa: F401  (a fixture)

w = tw.w
NEW = ("--again", "--no-again", "--take-kept", "--no-take-kept")
OLD_AGAIN = {"mode", "mcp"}  # (0.2.55 and later take --again, --again-only, --no-again with these)


def known(monkeypatch, version):
    """Host ct1's kept status names VERSION (None: not known)."""
    hosts = w.module("hosts")
    key = hosts.version_key(version) if version else None
    monkeypatch.setattr(hosts, "known_version", lambda name, path=None: (version, key) if name == "ct1" else (None, None))


def as_0_2_85(monkeypatch, runner):
    """RUNNER answers as sandbox-ai 0.2.85's parsers do: --take-kept, --no-take-kept unknown to mode and mcp, every
    answer word unknown to agents (status 2, argparse's usage line)."""
    calls = runner.calls

    def run(self, host, args, timeout=120, input=None):
        calls.append((host, args))
        unknown = [a for a in args if a.startswith(NEW) and (args[0] not in OLD_AGAIN or "kept" in a)]
        if unknown:
            return 2, "", f"usage: sandbox-ai {args[0]} ...\nsandbox-ai: error: unrecognized arguments: {' '.join(unknown)}"
        if args[0] == "mode":
            return 0, json.dumps({"mode": "high", "applied": {"live": True, "restart": True}, "notes": []}), ""
        return 0, json.dumps({"ok": True, "attached": "restarted", "message": "done"}), ""
    monkeypatch.setattr(type(runner), "__call__", run)


REQUESTS = [  # (path, body, the words the command line gets on a new host)
    ("/api/hosts/ct1/mode/web", {"mode": "high", "restart": True, "again": True, "take_kept": True, "confirm": True},
     ["mode", "web", "high", "--yes", "--restart", "--again", "--take-kept", "--json"]),
    ("/api/hosts/ct1/mcp/demo/attach", {"start": "web", "restart": True, "again": False, "take_kept": False,
                                        "confirm": True},
     ["mcp", "attach", "demo", "web", "--json", "--restart", "--no-again", "--no-take-kept"]),
    ("/api/hosts/ct1/mcp/demo/start", {"for": "web", "restart": True, "again": True, "take_kept": True,
                                       "confirm": True},
     ["mcp", "start", "--for=web", "--json", "--restart", "--again", "--take-kept", "demo"]),
    ("/api/hosts/ct1/starts/web/agents", {"agent": "hermes", "restart": True, "again": True, "take_kept": True,
                                          "confirm": True},
     ["agents", "add", "--restart", "--again", "--take-kept", "--json", "--", "web", "hermes"]),
]


def old_form(args):
    """ARGS without what 0.2.85 does not take with that command."""
    return [a for a in args if not (a.startswith(NEW) and (args[0] not in OLD_AGAIN or "kept" in a))]


@pytest.mark.parametrize("path,body,words", REQUESTS, ids=["mode", "mcp-attach", "mcp-start", "agents-add"])
def test_a_host_known_to_be_older_gets_its_restart_without_the_answers_it_does_not_take(logged_in, monkeypatch, path,
                                                                                        body, words):
    known(monkeypatch, "0.2.85")
    as_0_2_85(monkeypatch, logged_in.runner)
    logged_in.runner.calls.clear()
    status, out = logged_in("POST", path, body)
    assert status == 200, out
    assert logged_in.runner.calls == [("ct1", old_form(words))], "sent once, in the form that host takes"
    assert "0.2.85" in out["older"] and "ct1" in out["older"], out


@pytest.mark.parametrize("path,body,words", REQUESTS, ids=["mode", "mcp-attach", "mcp-start", "agents-add"])
def test_a_host_of_unknown_version_that_refuses_the_answers_gets_its_restart_without_them(logged_in, monkeypatch,
                                                                                          path, body, words):
    known(monkeypatch, None)
    as_0_2_85(monkeypatch, logged_in.runner)
    logged_in.runner.calls.clear()
    status, out = logged_in("POST", path, body)
    assert status == 200, out
    sent = [args for _, args in logged_in.runner.calls]
    assert sent == [words, old_form(words)], "refused by its parser (nothing ran), then again without them"
    assert "ct1" in out["older"], out


@pytest.mark.parametrize("path,body,words", REQUESTS, ids=["mode", "mcp-attach", "mcp-start", "agents-add"])
def test_a_host_that_takes_them_gets_every_answer(logged_in, monkeypatch, path, body, words):
    known(monkeypatch, "0.2.89")
    logged_in.runner.calls.clear()
    status, out = logged_in("POST", path, body)
    assert status == 200, out
    assert logged_in.runner.calls == [("ct1", words)]
    assert "older" not in out


def test_another_refusal_is_said_as_before(logged_in, monkeypatch):
    """Only a refusal of the answer words is tried again: another failure of the restart is said, not retried."""
    known(monkeypatch, None)
    logged_in.runner.answers[("mode",)] = (1, "", "the start web does not run")
    logged_in.runner.calls.clear()
    status, out = logged_in("POST", *REQUESTS[0][:2])
    assert status != 200 and len(logged_in.runner.calls) == 1, out


def test_the_page_says_an_older_host():
    """The page shows the answer's "older" (a warning) after each of these restarts."""
    script = (tw.ROOT / "sandbox/web/app.js").read_text()
    assert script.count("olderSaid(r, host)") >= 3 and script.count("olderSaid(r, ") >= 4
    i18n = (tw.ROOT / "sandbox/web/i18n.js").read_text()
    assert '"{host} is older"' in i18n
    for lang in ("pl", "fi"):
        assert '"{host} is older"' in (tw.ROOT / f"sandbox/web/lang/{lang}.js").read_text(), lang


# --- R2B-2: a kept status days old is no proof the host is still older ---------------------------------------------

def kept_days_ago(monkeypatch, tmp_path, version, days=3):
    """Host ct1 is listed; its status, kept DAYS ago (a hosts list then), names VERSION."""
    import time
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    hosts = w.module("hosts")
    hosts.save({"ct1": hosts.check("ct1", {"ssh": "user@ct1"})})
    hosts.save_statuses({"ct1": {"name": "ct1", "version": version, "kind": "user", "path": None, "prefix": None,
                                 "available": None, "update": None, "error": None, "fixed": [],
                                 "checked": int(time.time() - days * 86400), "ssh": "user@ct1", "port": 22}})
    assert hosts.known_version("ct1")[0] == version


def runs(runner, version):
    runner.answers[("version", "--verbose")] = (0, f"sandbox-ai {version}\n", "")


@pytest.mark.parametrize("path,body,words", REQUESTS, ids=["mode", "mcp-attach", "mcp-start", "agents-add"])
def test_a_host_updated_since_its_kept_status_gets_every_answer(logged_in, monkeypatch, tmp_path, path, body, words):
    """Its update mode auto updated it at night: the kept 0.2.86 of three days ago is asked again, not believed."""
    kept_days_ago(monkeypatch, tmp_path, "0.2.86")
    runs(logged_in.runner, "0.2.89")
    logged_in.runner.calls.clear()
    status, out = logged_in("POST", path, body)
    assert status == 200, out
    assert logged_in.runner.calls == [("ct1", ["version", "--verbose"]), ("ct1", words)], logged_in.runner.calls
    assert "older" not in out, out
    assert w.module("hosts").known_version("ct1")[0] == "0.2.89", "kept for the next restart"
    logged_in.runner.calls.clear()
    status, out = logged_in("POST", path, body)
    assert logged_in.runner.calls == [("ct1", words)], "asked once, not at every restart"


def test_a_host_still_older_than_its_stale_status_said_gets_its_restart_without_them(logged_in, monkeypatch, tmp_path):
    kept_days_ago(monkeypatch, tmp_path, "0.2.85")
    runs(logged_in.runner, "0.2.85")
    as_0_2_85(monkeypatch, logged_in.runner)
    path, body, words = REQUESTS[0]
    logged_in.runner.calls.clear()
    status, out = logged_in("POST", path, body)
    assert status == 200, out
    assert ("ct1", old_form(words)) in logged_in.runner.calls and ("ct1", words) not in logged_in.runner.calls
    assert "0.2.85" in out["older"], out


def test_which_answers_a_host_takes_asks_a_stale_older_status_again(logged_in, monkeypatch, tmp_path):
    kept_days_ago(monkeypatch, tmp_path, "0.2.86")
    runs(logged_in.runner, "0.2.89")
    status, out = logged_in("GET", "/api/hosts/ct1/restart-answers")
    assert status == 200, out
    assert all(all(kinds.values()) for kinds in out.values()), out
