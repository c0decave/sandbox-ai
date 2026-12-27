"""Split out of test_agent_sandbox_contracts.py: test_agent_sandbox_contracts_13_start_lacks_offered."""
import argparse  # noqa: F401
import base64  # noqa: F401
import gzip  # noqa: F401
import importlib.util  # noqa: F401
import io  # noqa: F401
import json  # noqa: F401
import os  # noqa: F401
import pytest  # noqa: F401
import re  # noqa: F401
import shlex  # noqa: F401
import shutil  # noqa: F401
import stat  # noqa: F401
import subprocess  # noqa: F401
import sys  # noqa: F401
import tempfile  # noqa: F401
import threading  # noqa: F401
import time  # noqa: F401
import types  # noqa: F401
import zlib  # noqa: F401
from pathlib import Path  # noqa: F401
from types import SimpleNamespace  # noqa: F401
from test_agent_sandbox_contracts import (  # noqa: F401
    ROOT, isolated_host, one_claude_account, rt, s, scenario,
)
from test_agent_sandbox_contracts_09_macos_support_stages import (  # noqa: F401
    cut_view,
)


# --- what a start lacks: offered, not only refused (fixes.py; tests/test_fixes.py, test_fixes_e2e.py have the rest) ---

def test_load_fixes(scenario):
    fixes = s.load_fixes()
    if scenario == "happy":
        assert fixes.QUESTIONS == ("all", "each") and issubclass(fixes.Missing, ValueError)
    elif scenario == "sad":
        with pytest.raises(ValueError, match="Refused"):
            fixes.resolve("Refused", [fixes.fix("llm", "x", "the LLM server x is not added", "add it",
                                                manual="its address is yours to name")], terminal=False)
    else:  # the launcher's own copy is what its refusals are made of
        assert isinstance(s.FIXES.Missing("x", []), ValueError) and s.FIXES.fix("image", "a", "m", "t")["id"] == "image:a"


def test_missing_error(scenario):
    item = s.FIXES.fix("toolchain", "go", "the toolchain go is not in the store", "add it",
                       [["sandbox-ai", "toolchain", "add", "go"]])
    if scenario == "happy":
        error = s.missing_error("Refused: no go", [item])
        assert isinstance(error, s.FIXES.Missing) and str(error) == "Refused: no go" and error.fixes == [item]
    elif scenario == "sad":
        error = s.missing_error("Refused: something else", [])
        assert type(error) is ValueError and not getattr(error, "fixes", None)
    else:  # the fixes are copies: what a caller changes later is not the refusal's
        error = s.missing_error("x", [item])
        item["verdict"] = "refused"
        assert error.fixes[0]["verdict"] == "offered"


def test_policy_refuses_registry(scenario):
    a = argparse.Namespace(agent="claude", policy={})
    if scenario == "happy":  # no policy: every registry is taken
        assert not s.policy_refuses_registry(a, "host", "proxy.golang.org")
        assert not s.policy_refuses_registry(a, "preset", "github")
    elif scenario == "sad":  # outside the ceiling, or a forbidden option: refused
        a.policy = {"allow_within": ["10.0.0.0/8"], "allow_hosts": ["pypi.org"]}
        assert s.policy_refuses_registry(a, "host", "proxy.golang.org")
        assert s.policy_refuses_registry(a, "preset", "github")
        assert not s.policy_refuses_registry(a, "host", "pypi.org")
        a.policy = {"forbid": ["--allow-host=proxy.golang.org", "--allow-github"]}
        assert s.policy_refuses_registry(a, "host", "proxy.golang.org")
        assert not s.policy_refuses_registry(a, "host", "sum.golang.org")
        assert s.policy_refuses_registry(a, "preset", "github") and not s.policy_refuses_registry(a, "preset", "pypi")
    else:  # every host when --allow-host itself is forbidden; a wildcard inside the ceiling's own
        a.policy = {"forbid": ["--allow-host"]}
        assert s.policy_refuses_registry(a, "host", "sum.golang.org")
        a.policy = {"allow_within": ["10.0.0.0/8"], "allow_hosts": ["*.corp.example"]}
        assert not s.policy_refuses_registry(a, "host", "*.corp.example")
        assert not s.policy_refuses_registry(a, "host", "repo.corp.example")


def test_toolchain_fix(scenario):
    if scenario == "happy":
        item = s.toolchain_fix("go")
        assert item["id"] == "toolchain:go" and item["commands"] == [["sandbox-ai", "toolchain", "add", "go"]]
        assert item["verdict"] == "offered" and not item["unsigned"]
    elif scenario == "sad":  # never anything but the signed catalog's add: no --unsigned, no --catalog
        assert "--unsigned" not in s.toolchain_fix("go")["commands"][0]
    else:  # one the catalog has not for this machine: said, no add offered (audit 3 G17, audit 5 F3)
        assert s.toolchain_fix("jdk@21.0.9")["commands"] == [["sandbox-ai", "toolchain", "add", "jdk@21.0.9"]]
        item = s.toolchain_fix("pyside6", "the catalog has pyside6 for x86_64, not for this machine (aarch64)")
        assert item["verdict"] == "refused" and item["commands"] == [] and "not for this machine (aarch64)" in item["why"]


def test_check_mcp_name(scenario):
    if scenario == "happy":
        assert s.check_mcp_name("calculator") is None and s.check_mcp_name("web-search_2") is None
    elif scenario == "sad":
        for bad in ("", "a b", "x" * 33, "../x"):
            with pytest.raises(ValueError, match="1-32 letters"):
                s.check_mcp_name(bad)
    else:  # a catalog's id: the name a start takes, and its add
        with pytest.raises(ValueError, match=r"--mcp calculator \(added with: sandbox-ai mcp add mcp:calculator\)"):
            s.check_mcp_name("mcp:calculator")


def test_internal_start(scenario):
    if scenario == "happy":
        assert not s.internal_start(SimpleNamespace(tmux_socket_dir=None, mcp_socket_dir=None, helper_of=None))
    elif scenario == "sad":
        assert s.internal_start(SimpleNamespace(tmux_socket_dir="/x", mcp_socket_dir=None, helper_of=None))
        assert s.internal_start(SimpleNamespace(tmux_socket_dir=None, mcp_socket_dir="/x", helper_of=None))
    else:
        assert s.internal_start(SimpleNamespace(helper_of="lead")) and not s.internal_start(SimpleNamespace())


def test_fixes_first(scenario, monkeypatch):
    monkeypatch.delenv("SANDBOX_AI_NO_AUTO_BUILD", raising=False)
    a = SimpleNamespace(dry_run=False, fix=False, fix_only=[], fix_plan=False)
    if scenario == "happy":
        monkeypatch.setattr(s.FIXES, "on_terminal", lambda: True)
        assert s.fixes_first(a)  # on a terminal the start asks before it builds
        monkeypatch.setattr(s.FIXES, "on_terminal", lambda: False)
        assert s.fixes_first(SimpleNamespace(**{**vars(a), "fix": True}))
        assert s.fixes_first(SimpleNamespace(**{**vars(a), "fix_only": ["image:claude"]}))
    elif scenario == "sad":
        monkeypatch.setattr(s.FIXES, "on_terminal", lambda: False)
        assert not s.fixes_first(a)  # a script without --fix: its own image is built by the start, as before
        monkeypatch.setattr(s.FIXES, "on_terminal", lambda: True)
        assert not s.fixes_first(SimpleNamespace(**{**vars(a), "tmux_socket_dir": "/x"}))  # a session's supervisor
    else:
        monkeypatch.setattr(s.FIXES, "on_terminal", lambda: True)
        assert not s.fixes_first(SimpleNamespace(**{**vars(a), "dry_run": True}))  # a dry run asks nothing
        assert s.fixes_first(SimpleNamespace(**{**vars(a), "dry_run": True, "fix_plan": True}))
        monkeypatch.setenv("SANDBOX_AI_NO_AUTO_BUILD", "1")
        assert not s.fixes_first(a)


def test_image_fix_item(scenario, tmp_path):
    if scenario == "happy":
        a = s.parse_args(["claude", "--workspace", str(tmp_path)])
        item = s.image_fix_item(a, "claude", a.image)
        assert item["id"] == "image:claude" and item["commands"] == [["sandbox-ai", "build", "claude"]]
        assert item["verdict"] == "offered" and item["duration"] == "~5 min" and not item["unsigned"]
    elif scenario == "sad":  # an image nobody reviewed: pulled only when offered, named unsigned and security-relevant
        a = s.parse_args(["claude", "--workspace", str(tmp_path), "--image", "example.org/x:1"])
        item = s.image_fix_item(a, "claude", a.image)
        assert item["commands"] == [["podman", "pull", "example.org/x:1"]] and item["unsigned"] and item["security"]
        assert s.FIXES.judge([item], "high")[0]["verdict"] == "refused"
    else:
        a = s.parse_args(["claude", "--workspace", str(tmp_path), "--image", "localhost/mine:latest"])
        assert s.image_fix_item(a, "claude", a.image)["verdict"] == "manual"  # yours to build
        a = s.parse_args(["claude", "--workspace", str(tmp_path), "--podman-url", "unix:///run/x.sock"])
        assert s.image_fix_item(a, "claude", a.image)["verdict"] == "manual"  # built where that Podman runs


def _terms_module():
    """mcp_terms.py as it is (the license terms of a catalog entry), for the stand-in of mcp.py."""
    spec = importlib.util.spec_from_file_location("sandbox_mcp_terms_contracts", ROOT / "sandbox" / "mcp_terms.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _catalog_mcp(entries, pending=()):
    """mcp.py stood in for: its catalogs' ENTRIES ([(prefix, entry)]), PENDING the names without a signed image."""
    class Builder:
        @staticmethod
        def pending_entry(found, name):
            return next(((p, e) for p, e in found if e["name"] == name), None) if name in pending else None

    def definition(entry, mounts=(), env=()):
        if entry.get("refused"):  # (what `mcp add` would refuse of it)
            raise ValueError(f"{entry['name']}: {entry['refused']}")
        given = dict(value.split("=", 1) for value in mounts)
        # (as mcp.py since 0.1.21x: a folder that is not given gets its default - /work the start's workspace)
        return {"mounts": [{"target": m["target"], "host": given.get(m["target"], "@workspace")}
                           for m in entry.get("mounts", [])], "env": list(env)}
    return SimpleNamespace(catalog_entries=lambda: (entries, []), build_module=lambda: Builder,
                           start_mounts=lambda a: {}, catalog_label=lambda where: "the catalog",
                           terms_module=lambda: _terms_module(), definition_from_entry=definition,
                           folders_text=lambda name, planned: "; ".join(
                               f"{m['target']}: " + ("the start's workspace" if m["host"] == "@workspace" else m["host"])
                               for m in planned["mounts"]))


def test_mcp_fixes(scenario, monkeypatch, tmp_path):
    monkeypatch.setattr(s, "mcp_mode_refusal", lambda a, name, definition: None)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))  # (where an acceptance of license terms is kept)
    a = SimpleNamespace(podman_url=None, mcp_mount=[], mode="medium")
    signed, unsigned = {"state": "good"}, {"state": "none"}
    if scenario == "happy":
        mcp = _catalog_mcp([("mcp", {"name": "time", "digest": "sha256:x", "network": "none", "_signature": signed}),
                            ("mcp", {"name": "jadx", "network": "none", "_signature": signed})], pending=("jadx",))
        time_fix, jadx = s.mcp_fixes(a, mcp, ["time", "jadx"])
        assert time_fix["commands"] == [["sandbox-ai", "mcp", "add", "time"]] and not time_fix["unsigned"]
        assert time_fix["verdict"] == "offered" and "signed catalog" in time_fix["title"]
        assert jadx["commands"] == [["sandbox-ai", "mcp", "add", "jadx", "--build", "--yes"]]
        assert jadx["unsigned"] and jadx["security"] and s.FIXES.judge([jadx], "high")[0]["verdict"] == "refused"
        # an entry whose license has terms (CodeQL): a license question of its own until they are accepted - once
        terms = {"build_only": True, "name": "Some Terms", "url": "https://example.org/terms", "summary": "Open source only.",
                 "accept_env": "SOME_TERMS_ACCEPTED", "accept_value": "1"}
        entry = {"name": "codeql", "network": "none", "_signature": signed, "terms": terms,
                 "env": [{"name": "SOME_TERMS_ACCEPTED", "required": True}]}
        mcp = _catalog_mcp([("mcp", entry)], pending=("codeql",))
        (asked_fix,) = s.mcp_fixes(a, mcp, ["codeql"])
        assert asked_fix["terms"] and asked_fix["choice"] == "license:mcp:codeql"
        assert asked_fix["commands"] == [["sandbox-ai", "mcp", "add", "codeql", "--build", "--yes", "--accept-terms"]]
        assert "https://example.org/terms" in asked_fix["security"] and "Open source only." in asked_fix["security"]
        mcp.terms_module().record(mcp.terms_module().checked(entry), "codeql", "asked")
        (kept_fix,) = s.mcp_fixes(a, mcp, ["codeql"])
        assert not kept_fix["terms"] and kept_fix["commands"] == [["sandbox-ai", "mcp", "add", "codeql", "--build",
                                                                   "--yes"]]
    elif scenario == "sad":
        mcp = _catalog_mcp([("mcp", {"name": "two", "_signature": signed}), ("hub", {"name": "two", "_signature": signed}),
                            ("mcp", {"name": "bad", "digest": "sha256:x", "_signature": {"state": "bad"}})])
        nowhere, two_mcp, two_hub, bad = s.mcp_fixes(a, mcp, ["nowhere", "two", "bad"])
        assert [item["verdict"] for item in (nowhere, bad)] == ["manual"] * 2
        assert "no catalog lists it" in nowhere["why"] and "does not verify" in bad["why"]
        assert not any(item["commands"] for item in (nowhere, bad))
        # in two catalogs: one question, each catalog's add an answer of it (audit 5 F11: no "choose one" line)
        assert [item["commands"] for item in (two_mcp, two_hub)] == [[["sandbox-ai", "mcp", "add", "mcp:two"]],
                                                                     [["sandbox-ai", "mcp", "add", "hub:two"]]]
        assert two_mcp["choice"] == two_hub["choice"] == "catalog:mcp:two"
        assert [two_mcp["id"], two_hub["id"]] == ["mcp:mcp:two", "mcp:hub:two"]
        assert [item["verdict"] for item in (two_mcp, two_hub)] == ["offered"] * 2
        mcp.catalog_entries = lambda: (_ for _ in ()).throw(OSError("unreadable"))
        assert s.mcp_fixes(a, mcp, ["time"]) == []  # the catalogs cannot be read: the refusal stands as it is
    else:
        entry = {"name": "files", "digest": "sha256:x", "network": "full", "_signature": unsigned,
                 "mounts": [{"target": "/work", "required": True}],
                 "env": [{"name": "TOKEN", "required": True}, {"name": "DEBUG"}]}
        mcp = _catalog_mcp([("own", entry)])
        # a folder the start does not give is the server's default (said), a variable it requires is declared
        (item,) = s.mcp_fixes(a, mcp, ["files"])
        assert item["verdict"] == "offered" and item["unsigned"] and item["commands"] == [
            ["sandbox-ai", "mcp", "add", "files", "--unsigned", "--env", "TOKEN"]]
        assert "its folders - /work: the start's workspace" in item["title"]
        assert "its variable TOKEN from your environment or the secret of that name" in item["title"]
        # what `mcp add` would refuse of it is shown with why, never tried
        mcp = _catalog_mcp([("own", {**entry, "refused": "its catalog entry has no hosts to keep it to"})])
        (item,) = s.mcp_fixes(a, mcp, ["files"])
        assert item["verdict"] == "manual" and "no hosts to keep it to" in item["why"]
        mcp = _catalog_mcp([("own", entry)])
        monkeypatch.setattr(s, "mcp_mode_refusal", lambda a, name, definition: "the security mode paranoid refuses it")
        assert s.mcp_fixes(a, mcp, ["files"])[0]["verdict"] == "refused"
        assert s.mcp_fixes(SimpleNamespace(podman_url="unix:///x", mcp_mount=[], mode="medium"), mcp, ["files"]) == []


def test_check_kits_there(scenario, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    if scenario == "happy":
        (tmp_path / "data/sandbox-ai/kits/house/claude").mkdir(parents=True)
        assert s.check_kits_there(s.parse_args(["claude", "--kit", "house"])) is None
        assert s.check_kits_there(s.parse_args(["claude"])) is None
    elif scenario == "sad":
        with pytest.raises(s.FIXES.Missing, match="--kit nosuch: .* does not exist") as refused:
            s.check_kits_there(s.parse_args(["claude", "--kit", "nosuch"]))
        (item,) = refused.value.fixes
        assert item["id"] == "kit:nosuch" and item["commands"] == [["sandbox-ai", "kits", "new", "nosuch", "--agent",
                                                                    "claude"]]
    else:  # a kit of another agent only is missing for this one; each missing kit has its fix
        (tmp_path / "data/sandbox-ai/kits/house/codex").mkdir(parents=True)
        with pytest.raises(s.FIXES.Missing) as refused:
            s.check_kits_there(s.parse_args(["claude", "--kit", "house", "--kit", "other"]))
        assert [item["id"] for item in refused.value.fixes] == ["kit:house", "kit:other"]


def test_plugin_fix(scenario, monkeypatch):
    a = SimpleNamespace(agent="claude")
    if scenario == "happy":
        monkeypatch.setattr(s, "kit_plan", lambda a: {"plugins": {"missing": ["one@market", "two@market"]}})
        item = s.plugin_fix(a)
        assert item["commands"][0][:3] == ["sandbox-ai", "plugins", "claude"] and item["terminal"]
        assert item["needed"] is False and "one@market, two@market" in item["missing"]
    elif scenario == "sad":
        monkeypatch.setattr(s, "kit_plan", lambda a: {"plugins": {"missing": []}})
        assert s.plugin_fix(a) is None
    else:  # no kits at all, or an agent whose plugins are npm packages (nothing to install first)
        monkeypatch.setattr(s, "kit_plan", lambda a: None)
        assert s.plugin_fix(a) is None
        monkeypatch.setattr(s, "kit_plan", lambda a: {"plugins": {"npm": ["x"]}})
        assert s.plugin_fix(a) is None


def test_hook_fixes(scenario, tmp_path, monkeypatch):
    """The kits' hooks that are not approved are part of the start's plan (not needed: the start goes on, they do not
    run): `kits trust-hooks KIT --agent AGENT` in this terminal, which shows them and asks."""
    kits = s.load_kits_module()
    monkeypatch.setattr(s, "load_kits_module", lambda: kits)
    a = SimpleNamespace(agent="claude", probe=False, mcp_socket_dir=None)
    folder = tmp_path / "kits" / "mine" / "claude" / "hooks"
    monkeypatch.setattr(kits, "sources", lambda a: [("kit mine", tmp_path / "kits" / "mine" / "claude")])
    monkeypatch.setattr(kits, "kit_hook_sources", lambda agent, sources: [("kit mine", folder)])
    monkeypatch.setattr(kits, "trust_records", lambda path=None: [])
    read = {"errors": [], "hooks": ["PreToolUse: check.sh", "Stop: bye.sh"], "sha256": "ab" * 32}
    monkeypatch.setattr(kits, "read_hooks", lambda agent, directory: dict(read))
    if scenario == "happy":
        monkeypatch.setattr(kits, "hooks_trusted", lambda agent, sha, kit, records=None: False)
        (item,) = s.hook_fixes(a)
        assert item["commands"] == [["sandbox-ai", "kits", "trust-hooks", "mine", "--agent", "claude"]]
        assert item["terminal"] and item["needed"] is False and item["id"] == "kit-hooks:mine"
        assert "2 hook(s) for claude not approved" in item["missing"]
    elif scenario == "sad":  # approved, unreadable (the note says why) or none: nothing to offer
        monkeypatch.setattr(kits, "hooks_trusted", lambda agent, sha, kit, records=None: True)
        assert s.hook_fixes(a) == []
        monkeypatch.setattr(kits, "hooks_trusted", lambda agent, sha, kit, records=None: False)
        read["errors"] = ["hooks.json: not JSON"]
        assert s.hook_fixes(a) == []
        read["errors"], read["hooks"] = [], []
        assert s.hook_fixes(a) == []
    else:  # a probe takes no kits
        a.probe = True
        assert s.hook_fixes(a) == []


def test_login_problem(scenario, tmp_path, monkeypatch):
    monkeypatch.setattr(s, "login_state", lambda agent: ("host", "missing"))
    if scenario == "happy":
        assert s.login_problem(s.parse_args(["codex", "--workspace", str(tmp_path)])) == ("host", "missing")
    elif scenario == "sad":  # the start signs in another way, or is no agent's start: nothing to say
        assert s.login_problem(s.parse_args(["codex", "--workspace", str(tmp_path), "--no-auth"])) == (None, None)
        assert s.login_problem(s.parse_args(["codex", "--workspace", str(tmp_path), "--probe"])) == (None, None)
    else:  # a HOME of its own that holds a login keeps it
        home = tmp_path / "home"
        (home / ".codex").mkdir(parents=True)
        (home / ".codex/auth.json").write_text("{}")
        a = s.parse_args(["codex", "--workspace", str(tmp_path / "w"), "--state-dir", str(home)])
        assert s.login_problem(a) == (None, None)


def test_login_fix(scenario, tmp_path, monkeypatch):
    monkeypatch.setattr(s, "login_state", lambda agent: ("host", "missing"))
    if scenario == "happy":
        item = s.login_fix(s.parse_args(["codex", "--workspace", str(tmp_path)]))
        assert item["id"] == "login:codex" and item["commands"] == [["sandbox-ai", "login", "codex", "--backend",
                                                                     "podman"]]
        assert item["terminal"] and item["needed"] is False and "the host has no codex login" == item["missing"]
    elif scenario == "sad":
        monkeypatch.setattr(s, "login_state", lambda agent: ("store", None))
        assert s.login_fix(s.parse_args(["codex", "--workspace", str(tmp_path)])) is None
    else:  # its model comes another way (a key, a server of yours), or it runs without a terminal of its own
        for options in (["--env", "OPENAI_API_KEY"], ["--offline"], ["--", "exec", "do it"]):
            assert s.login_fix(s.parse_args(["codex", "--workspace", str(tmp_path), *options])) is None, options
        monkeypatch.setattr(s, "login_state", lambda agent: ("store", "expired"))
        assert "an expired claude login" in s.login_fix(s.parse_args(["claude", "--workspace", str(tmp_path)]))["missing"]


def test_added_login_problems(scenario, tmp_path, monkeypatch):
    """The logins of the agents a start adds (--with, --helper) that the host lacks."""
    monkeypatch.setattr(s, "login_state", lambda agent: ("host", "missing"))
    if scenario == "happy":
        a = s.parse_args(["claude", "--workspace", str(tmp_path), "--with", "codex", "--helper", "qwen"])
        assert s.added_login_problems(a) == [("codex", "--with", "host", "missing"),
                                             ("qwen", "--helper", "host", "missing")]
    elif scenario == "sad":
        monkeypatch.setattr(s, "login_state", lambda agent: ("store", None))
        assert s.added_login_problems(s.parse_args(["claude", "--workspace", str(tmp_path), "--with", "codex"])) == []
    else:  # its model comes another way, or it has no login of its own
        for options in (["--with", "codex", "--offline"], ["--with", "codex", "--no-auth"], ["--with", "goose"],
                        ["--helper", "claude"]):
            assert s.added_login_problems(s.parse_args(["claude", "--workspace", str(tmp_path), *options])) == []


def test_added_login_fixes(scenario, tmp_path, monkeypatch):
    monkeypatch.setattr(s, "login_state", lambda agent: ("store", "missing" if scenario != "edge" else "expired"))
    if scenario == "sad":
        assert s.added_login_fixes(s.parse_args(["claude", "--workspace", str(tmp_path)])) == []
        return
    (item,) = s.added_login_fixes(s.parse_args(["claude", "--workspace", str(tmp_path), "--with", "codex"]))
    assert item["id"] == "login:codex" and item["needed"] is False and item["terminal"]
    assert item["missing"] == ("sandbox-ai's login store has " + ("no" if scenario == "happy" else "an expired")
                               + " codex login (--with codex)")


def test_models_note(scenario, tmp_path, capsys, monkeypatch):
    """Where each agent's model runs, said at a start with --llm and several agents."""
    a = s.parse_args(["claude", "--workspace", str(tmp_path), "--with", "codex"])
    monkeypatch.setattr(s, "agents_models", lambda _a: [{"agent": "claude", "kind": "lead", "where": "x"},
                                                        {"agent": "codex", "kind": "companion", "where": "y"}])
    if scenario == "happy":
        a.llm = "loc"
        s.models_note(a)
        assert "where each agent's model runs: claude (lead) x; codex (companion) y" in capsys.readouterr().err
    elif scenario == "sad":
        s.models_note(a)  # (no --llm: nothing to say)
        assert capsys.readouterr().err == ""
    else:
        a.llm, a.dry_run = "loc", True
        s.models_note(a)  # (a dry run says it in its plan)
        assert capsys.readouterr().err == ""


def test_refusal_ahead(scenario, tmp_path):
    """A refusal no fix lifts, for a start whose refusal carried fixes: said before them."""
    if scenario == "happy":
        assert s.refusal_ahead(s.parse_args(["claude", "--workspace", str(tmp_path), "--with", "codex"])) is None
    elif scenario == "sad":
        a = s.parse_args(["opencode", "--workspace", str(tmp_path), "--with", "opencode2"])
        assert "one of them per sandbox" in str(s.refusal_ahead(a))
    else:
        a = s.parse_args(["claude", "--workspace", str(tmp_path), "--helper", "goose"])
        assert "Goose has no login" in str(s.refusal_ahead(a))


def test_git_login_fixes(scenario, monkeypatch):
    a = SimpleNamespace()
    notes = {"happy": ["git-logins: https://github.com left out: the secret GITHUB_me_TOKEN is no access token - it "
                       "holds a character an access token never has (one line of letters, digits and _.~+/=-) (enter "
                       "it again: sandbox-ai secrets set GITHUB_me_TOKEN - a line break or a blank pasted with it is "
                       "the usual cause)"],
             "sad": ["git-logins: https://github.com: its login is used"],
             "edge": ["identity work: https://git.example left out: no secret WORK_TOKEN (sandbox-ai secrets set "
                      "WORK_TOKEN)"]}[scenario]
    monkeypatch.setattr(s, "registry_git_tokens", lambda a: ([], notes))
    found = s.git_login_fixes(a)
    if scenario == "happy":
        (item,) = found
        assert item["id"] == "secret:GITHUB_me_TOKEN" and item["commands"] == [["sandbox-ai", "secrets", "set",
                                                                                "GITHUB_me_TOKEN"]]
        assert item["terminal"] and item["needed"] is False and "a line break" in item["title"]
        assert "it holds a character an access token never has" in item["missing"]
    elif scenario == "sad":
        assert found == []
    else:
        assert found[0]["id"] == "secret:WORK_TOKEN" and "there is no secret WORK_TOKEN" in found[0]["missing"]


def test_optional_fixes(scenario, monkeypatch):
    login = s.FIXES.fix("login", "claude", "no login", "log in", [["sandbox-ai", "login", "claude"]], needed=False)
    monkeypatch.setattr(s, "git_login_fixes", lambda a: [])
    monkeypatch.setattr(s, "plugin_fix", lambda a: None)
    monkeypatch.setattr(s, "login_fix", lambda a: login)
    if scenario == "happy":
        assert s.optional_fixes(SimpleNamespace()) == [login]
    elif scenario == "sad":
        monkeypatch.setattr(s, "login_fix", lambda a: None)
        assert s.optional_fixes(SimpleNamespace()) == []
    else:  # a check that fails is no reason for a start to stop: the others are still said
        monkeypatch.setattr(s, "plugin_fix", lambda a: (_ for _ in ()).throw(OSError("unreadable")))
        assert s.optional_fixes(SimpleNamespace()) == [login]


def test_missing_ahead(scenario, tmp_path, monkeypatch):
    for name in ("XDG_DATA_HOME", "XDG_CONFIG_HOME", "XDG_STATE_HOME"):
        monkeypatch.setenv(name, str(tmp_path / name))
    monkeypatch.setattr(s, "optional_fixes", lambda a: [])
    monkeypatch.setattr(s, "check_mcp_names", lambda a: None)
    if scenario == "happy":  # everything the checks after the first refusal would have refused too, in one list
        a = s.parse_args(["claude", "--workspace", str(tmp_path), "--toolchain", "go", "--identity", "work",
                          "--kit", "house"])
        a.mode = "medium"
        assert sorted(item["id"] for item in s.missing_ahead(a)) == ["identity:work", "kit:house", "toolchain:go"]
        assert a.fix_collect is True  # (no image is built on the way)
    elif scenario == "sad":
        a = s.parse_args(["claude", "--workspace", str(tmp_path)])
        a.mode = "medium"
        assert s.missing_ahead(a) == []
    else:  # what the refusal that stopped the start named already is not listed twice
        a = s.parse_args(["claude", "--workspace", str(tmp_path), "--toolchain", "go", "--identity", "work"])
        a.mode = "medium"
        assert [item["id"] for item in s.missing_ahead(a, {"toolchain:go"})] == ["identity:work"]


def test_start_fixes(scenario, monkeypatch):
    image = s.FIXES.fix("image", "claude", "no image", "build it", [["sandbox-ai", "build", "claude"]])
    login = s.FIXES.fix("login", "claude", "no login", "log in", [["sandbox-ai", "login", "claude"]], needed=False)
    go = s.toolchain_fix("go")
    if scenario == "happy":  # in the order they are done: an image before a login in it
        monkeypatch.setattr(s, "missing_ahead", lambda a, known=(), checked=None: [login, image])
        assert [item["kind"] for item in s.start_fixes(SimpleNamespace(), [go])] == ["image", "toolchain", "login"]
    elif scenario == "sad":
        monkeypatch.setattr(s, "missing_ahead", lambda a, known=(), checked=None: [])
        assert s.start_fixes(SimpleNamespace(), [go]) == [go]
    else:  # each once: the refusal's own before what looking ahead found of it
        monkeypatch.setattr(s, "missing_ahead", lambda a, known=(), checked=None: [dict(go, title="another")])
        assert s.start_fixes(SimpleNamespace(), [go]) == [go]


def test_launch_once(scenario, tmp_path, monkeypatch, capsys):
    for name in ("XDG_DATA_HOME", "XDG_CONFIG_HOME", "XDG_STATE_HOME"):
        monkeypatch.setenv(name, str(tmp_path / name))
    if scenario == "happy":
        state = {}
        assert s.launch_once(["codex", "--workspace", str(tmp_path / "w"), "--dry-run"], state=state) == 0
        assert json.loads(capsys.readouterr().out)["agent"] == "codex" and state["a"].agent == "codex"
    elif scenario == "sad":  # a refusal that carries what fixes it: launch() makes its plan of it
        state = {}
        with pytest.raises(s.FIXES.Missing) as refused:
            s.launch_once(["codex", "--workspace", str(tmp_path / "w"), "--identity", "work", "--dry-run"], state=state)
        assert [item["id"] for item in refused.value.fixes] == ["identity:work"] and state["a"].identity == "work"
    else:  # --fix-plan: the checks of a dry run, then the plan as JSON (here: nothing the start needs is missing)
        monkeypatch.setattr(s, "optional_fixes", lambda a: [])
        assert s.launch_once(["codex", "--workspace", str(tmp_path / "w"), "--fix-plan"]) == 0
        assert json.loads(capsys.readouterr().out) == {"fixes": [], "questions": "all", "mode": "medium"}


def test_a_session_keeps_none_of_this_start_s_fix_options(tmp_path, monkeypatch):
    """--fix is this start's: what a session keeps for its supervisor and its later runs (resume, the app's restart)
    has no --fix, --fix-only or --fix-plan - a later run fixes nothing unasked."""
    for name in ("XDG_DATA_HOME", "XDG_CONFIG_HOME", "XDG_STATE_HOME"):
        monkeypatch.setenv(name, str(tmp_path / name))
    kept = []
    real = s.load_sessions_module()
    monkeypatch.setattr(real, "start", lambda a, argv: kept.append(list(argv)) or 0)
    monkeypatch.setattr(s, "load_sessions_module", lambda: real)
    monkeypatch.setattr(s, "check_login", lambda a: None)
    monkeypatch.setattr(s.shutil, "which", lambda name, *args, **kwargs: f"/usr/bin/{name}")
    argv = ["codex", "--workspace", str(tmp_path / "w"), "--session", "keeper", "--fix", "--fix-only", "kit:x",
            "--offline"]
    assert s.launch(argv) == 0
    assert kept and not any(word.startswith("--fix") or word == "kit:x" for word in kept[0]), kept
    assert "--offline" in kept[0] and "--session" in kept[0]


def test_check_enable_agents(scenario, tmp_path):
    if scenario == "happy":  # the agent is of this start (its lead, or --with): its own check decides
        assert s.check_enable_agents(s.parse_args(["hermes", "--workspace", str(tmp_path), "--hermes-enable", "web"])) is None
        assert s.check_enable_agents(s.parse_args(["claude", "--workspace", str(tmp_path)])) is None
    elif scenario == "sad":  # refused as before, now with the two ways to go on (a choice: never taken by --fix)
        a = s.parse_args(["claude", "--workspace", str(tmp_path), "--hermes-enable", "web"])
        with pytest.raises(s.FIXES.Missing, match="--hermes-enable is for Hermes") as refused:
            s.check_enable_agents(a)
        add, without = refused.value.fixes
        assert add["options"] == {"add": ["--with", "hermes"], "remove": []} and add["security"]
        assert without["options"] == {"add": [], "remove": ["--hermes-enable"]}
        assert add["choice"] == without["choice"] == "hermes-enable" and add["commands"] == []
    else:
        a = s.parse_args(["claude", "--workspace", str(tmp_path), "--with", "hermes", "--hermes-enable", "web"])
        assert s.check_enable_agents(a) is None


# --- helpful, not blocking: round 2 (docs/HELPFUL_FIXES.md) ---------------------------------------------------------

def test_bwrap_agent_fixes(scenario, monkeypatch):
    which = {"happy": {"podman": "/usr/bin/podman"}, "sad": {}, "edge": {"podman": "/usr/bin/podman"}}[scenario]
    monkeypatch.setattr(s.shutil, "which", lambda name: which.get(name))
    found = s.bwrap_agent_fixes(SimpleNamespace(probe=False), "claude" if scenario != "edge" else "/opt/x/goose")
    if scenario == "happy":  # Podman instead, or the agent installed here: one way of two, chosen
        assert [item["kind"] for item in found] == ["option", "tool"] and found[0]["choice"] == found[1]["choice"]
        assert found[1]["commands"] == [["npm", "install", "-g", "@anthropic-ai/claude-code"]]
    elif scenario == "sad":  # no Podman here: only the agent installed, yours to do
        (item,) = found
        assert item["verdict"] == "manual" and item["choice"] == ""
    else:  # an agent without an npm package sandbox-ai knows: its own installer, no command
        assert found[1]["commands"] == [] and "goose's documentation" in found[1]["why"]


def test_fix_questions_default(scenario, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    path = tmp_path / "sandbox-ai" / "defaults.json"
    path.parent.mkdir(parents=True)
    if scenario == "happy":
        path.write_text(json.dumps({"version": 1, "fix_questions": "each"}))
        assert s.fix_questions_default() == "each"
    elif scenario == "sad":  # no file: one question for all
        assert s.fix_questions_default() == "all"
    else:  # a value it does not know, or a damaged file: the default
        path.write_text("{not json")
        assert s.fix_questions_default() == "all"


def test_offer_fixes(scenario, monkeypatch):
    error = ValueError("the toolchain go is not in the store")
    error.fixes = [s.toolchain_fix("go")]
    monkeypatch.setattr(s, "fix_questions_default", lambda: "all")
    if scenario == "happy":  # asked on a terminal, done, the ids returned (the action is tried again)
        ran = []
        monkeypatch.setattr(s.FIXES, "resolve", lambda *a, **k: ran.append(k) or ["toolchain:go"])
        assert s.offer_fixes(error, about="toolchain attach go") == ["toolchain:go"] and ran[0]["flag"] is None
    elif scenario == "sad":  # no terminal: refused with the commands, no --fix to name
        with pytest.raises(ValueError) as refused:
            s.offer_fixes(error, terminal=False, again="attach it again")
        assert "  sandbox-ai toolchain add go" in str(refused.value) and "--fix" not in str(refused.value)
    else:  # a strict mode is never offered what it refuses
        error.fixes = [s.FIXES.fix("mcp", "x", "not added", "build it", [["sandbox-ai", "mcp", "add", "x", "--build"]],
                                   unsigned=True)]
        with pytest.raises(ValueError) as refused:
            s.offer_fixes(error, mode="paranoid", terminal=True, read=lambda _p: pytest.fail("asked"))
        assert "not offered in the security mode paranoid" in str(refused.value)


def test_live_refusal(scenario):
    if scenario == "happy":  # what makes what it lacks: its fixes as the plan says them, the message without copy lines
        error = ValueError("the toolchain go is not in the store")
        error.fixes = [s.toolchain_fix("go")]
        data = s.live_refusal(error, mode="medium")
        assert data["ok"] is False and data["code"] == "fixes" and data["refused"] == data["error"]
        assert data["fixes"][0]["id"] == "toolchain:go" and data["fixes"][0]["command"] == "sandbox-ai toolchain add go"
        assert data["restart"] is None and data["resume"] is None
    elif scenario == "sad":  # nothing makes it: refused; a strict mode's judgement is in the fixes
        assert s.live_refusal(ValueError("no such run"))["code"] == "refused"
        error = ValueError("x")
        error.fixes = [s.FIXES.fix("mcp", "x", "not added", "build it", [["sandbox-ai", "mcp", "add", "x"]],
                                   unsigned=True)]
        assert s.live_refusal(error, mode="paranoid")["fixes"][0]["verdict"] == "refused"
    else:  # mcp.NotLive's reasons: paused (resumed first), too-old (only a restart: the caller's words)
        paused = ValueError("s1 is paused: resume it first")
        paused.reason, paused.resume = "paused", "s1"
        assert s.live_refusal(paused)["code"] == "paused" and s.live_refusal(paused)["resume"] == "s1"
        old = ValueError("started by an older sandbox-ai")
        old.reason = "too-old"
        data = s.live_refusal(old, restart=["resume", "s1", "--restart", "--mcp", "x"])
        assert data["code"] == "restart" and data["restart"] == ["resume", "s1", "--restart", "--mcp", "x"]
        assert s.live_refusal(ValueError("other"), restart=["resume", "s1", "--restart"])["code"] == "refused"


def test_live_refused(scenario):
    said = []
    if scenario == "happy":
        assert s.live_refused(ValueError("no"), out=said.append) == 1
        assert json.loads(said[0])["code"] == "refused"
    elif scenario == "sad":  # one line, whatever the message holds (the app reads the last lines of stdout)
        s.live_refused(ValueError("a\nb"), out=said.append)
        assert "\n" not in said[0] and json.loads(said[0])["refused"]
    else:  # the refusal offer_fixes made of a declined offer still carries the fixes and the first message
        error = ValueError("the toolchain go is not in the store")
        error.fixes = [s.toolchain_fix("go")]
        with pytest.raises(ValueError) as refused:
            s.offer_fixes(error, terminal=False, again="attach it again")
        assert "copy these lines" in str(refused.value)
        s.live_refused(refused.value, out=said.append)
        data = json.loads(said[0])
        assert data["refused"] == "the toolchain go is not in the store" and data["fixes"][0]["id"] == "toolchain:go"


def test_publish_login_fix(scenario, monkeypatch):
    kept = {"happy": None, "sad": "tok", "edge": None}[scenario]
    monkeypatch.setattr(s, "load_secret_store_module", lambda: SimpleNamespace(get=lambda name: kept))
    monkeypatch.setattr(s, "identity_of", lambda a: ("work", {}) if scenario == "edge" else (None, None))
    item = s.publish_login_fix(SimpleNamespace(), "npm")
    if scenario == "happy":  # the token asked for on the terminal, then the login
        assert item["commands"] == [["sandbox-ai", "secrets", "set", "NPM_TOKEN"],
                                    ["sandbox-ai", "publish-logins", "add", "npm", "--secret", "NPM_TOKEN"]]
        assert item["terminal"] and "publish to npm as you" in item["security"]
    elif scenario == "sad":  # kept already: only the login, nothing typed
        assert item["commands"] == [["sandbox-ai", "publish-logins", "add", "npm", "--secret", "NPM_TOKEN"]]
        assert item["terminal"] is False
    else:  # with --identity: the identity's own login
        assert item["commands"][-1] == ["sandbox-ai", "identities", "publish", "work", "npm", "--secret", "NPM_TOKEN"]


def test_llm_fix(scenario, monkeypatch):
    unreachable = s.FIXES.fix("llm", "lm", "did not answer", "start it", [["sandbox-ai", "llm", "check", "lm"]],
                              needed=False, manual="yours")
    monkeypatch.setattr(s, "load_llm_module", lambda: SimpleNamespace(unreachable_fix=lambda a: unreachable))
    if scenario == "happy":
        assert s.llm_fix(SimpleNamespace(llm="lm", dry_run=False)) is unreachable
    elif scenario == "sad":  # a dry run asks no server
        assert s.llm_fix(SimpleNamespace(llm="lm", dry_run=True)) is None
    else:  # no --llm
        assert s.llm_fix(SimpleNamespace(llm=None, dry_run=False)) is None


def test_udev_fix(scenario, monkeypatch):
    rule = 'SUBSYSTEM=="tty", ATTRS{idVendor}=="0403", ATTRS{idProduct}=="6001", TAG+="uaccess"'
    monkeypatch.setattr(s, "udev_hint", lambda path: rule if scenario != "sad" else None)
    item = s.udev_fix("/dev/ttyUSB0")
    if scenario == "happy":  # root's commands, shown, never run; the start goes on without them
        assert item["verdict"] == "manual" and item["needed"] is False and item["kind"] == "device"
        assert item["commands"][0] == ["sudo", "sh", "-c", f"echo {shlex.quote(rule)} >> {s.UDEV_RULES}"]
    elif scenario == "sad":  # no USB IDs: no rule to name
        assert item is None
    else:  # the rule's quotes survive the shell
        done = subprocess.run(["sh", "-c", item["commands"][0][3].replace(s.UDEV_RULES, "/dev/stdout")
                               .replace(">>", ">")], capture_output=True, text=True, timeout=10)
        assert done.stdout.strip() == rule


def test_device_fixes(scenario, monkeypatch):
    monkeypatch.setattr(s, "devices", lambda a: [("/dev/ttyUSB0", "char")] if scenario != "edge" else
                        [("/dev/bus/usb", "dir"), ("nvidia.com/gpu=all", "cdi")])
    monkeypatch.setattr(s, "device_access", lambda path: scenario == "sad")
    monkeypatch.setattr(s, "udev_fix", lambda path: s.FIXES.fix("device", path, "x", "y", needed=False, manual="z"))
    found = s.device_fixes(SimpleNamespace())
    if scenario == "happy":
        assert [item["name"] for item in found] == ["/dev/ttyUSB0"]
    else:  # one the user can open, a folder or a GPU: nothing to fix
        assert found == []


def test_late_fixes(scenario, monkeypatch):
    store = {"happy": {}, "sad": {"FOO": "v"}, "edge": {}}[scenario]
    monkeypatch.setattr(s, "load_secret_store_module",
                        lambda: SimpleNamespace(get=lambda name, ask=True: store.get(name)))
    # the host's tools: all there (a runner as a user without Podman would add the tools' fix; tested on its own)
    monkeypatch.setattr(s, "lacking_tools", lambda a: [])
    a = SimpleNamespace(services=[], probe=False, secret_env=["FOO"] if scenario != "edge" else ["BAR=FOO", "FOO"])
    found = s.late_fixes(a)
    if scenario == "happy":  # a --secret-env secret that is not kept: asked for before the session's supervisor
        assert [item["id"] for item in found] == ["secret:FOO"] and found[0]["terminal"]
    elif scenario == "sad":
        assert found == []
    else:  # one secret named twice: one fix
        assert [item["id"] for item in found] == ["secret:FOO"]


# -- what a start may reach, and why (reach: run.json "reach", net show; todos 2026-11-24) --

def test_opened_now(scenario):
    argv = {"happy": ["-A", "a.example"], "sad": [], "edge": ["--allow-github", "-P", "3000", "-t", "192.0.2.1:22"]}
    a = s.parse_args(["claude", *argv[scenario]])
    hosts, tcp, ports, presets = s.opened_now(a)
    assert hosts == set(a.allow_host) and tcp == set(a.allow_tcp) and ports == set(a.allow_host_port)
    assert presets == ({"github"} if scenario == "edge" else set())
    hosts.add("changed.example")
    assert "changed.example" not in a.allow_host, "a copy: what is noted later is compared with it"


def test_note_opened(scenario):
    a = s.parse_args(["claude"])
    a.implied_allows = {}
    before = s.opened_now(a)
    if scenario == "happy":
        a.allow_host.append("git.example.net")
        a.presets.append("github")
        s.note_opened(a, "git-login", before)
        assert a.implied_allows == {"host:git.example.net": "git-login", "preset:github": "git-login"}
    elif scenario == "sad":
        assert s.note_opened(a, "llm", before) == before and a.implied_allows == {}
    else:  # the first source that opened it keeps it
        a.allow_tcp.append("192.0.2.4:443")
        after = s.note_opened(a, "llm", before)
        s.note_opened(a, "feature", before)
        assert a.implied_allows == {"tcp:192.0.2.4:443": "llm"} and "192.0.2.4:443" in after[1]


def test_option_values(scenario):
    names = {"--allow-host": "lower", "--dns": None, "--allow-tcp": ""}
    if scenario == "happy":
        assert s.option_values(["--allow-host", "A.example, b.example", "--dns", "--allow-tcp=192.0.2.1:22"],
                               names) == {"--allow-host": ["a.example", "b.example"], "--dns": [True],
                                          "--allow-tcp": ["192.0.2.1:22"]}
    elif scenario == "sad":
        assert s.option_values(["--allow-host"], names) == {} and s.option_values(None, names) == {}
    else:  # what follows "--" is the agent's, never an option of the start
        assert s.option_values(["--other", "x", "--", "--allow-host", "x.example"], names) == {}


def test_given_by(scenario):
    tokens = {"happy": ["--allow-domain", "example.org", "--allow-pypi", "--profile", "dns"],
              "sad": ["--allow-domain", "co.uk"], "edge": ["--allow-shared-wildcard", "*.blob.core.windows.net",
                                                             "--frontier", "--egress-all-allow", "--offline"]}[scenario]
    found = s.given_by(tokens)
    if scenario == "happy":
        assert found["hosts"] == {"example.org", "*.example.org"} and found["presets"] == {"pypi"}
        assert found["profiles"] == {"dns"} and not found["dns"]
    elif scenario == "sad":
        assert found["hosts"] == set(), "a domain refused at the start is no allowance"
    else:
        assert found["hosts"] == {"*.blob.core.windows.net"} and found["frontier"] and found["egress"] \
            and found["offline"]


def test_reach(scenario, tmp_path):
    argv = {"happy": ["claude", "-A", "a.example"], "sad": ["claude", "--offline"],
            "edge": ["codex", "--no-provider-defaults", "--allow-host", "*.example.org", "--nameserver", "192.0.2.53"]}
    a = s.parse_args([*argv[scenario], "--workspace", str(tmp_path)])
    a.start_tokens = list(argv[scenario])
    found = s.reach(a)
    if scenario == "happy":
        assert found[0]["source"] == "provider" and {"kind": "https", "what": "a.example", "source": "option"} in found
    elif scenario == "sad":
        assert found == [{"kind": "nothing", "what": "--offline", "source": "option"}]
    else:
        assert [e["kind"] for e in found] == ["wildcard", "dns"] and found[1]["what"] == "192.0.2.53"


def test_reach_source_text(scenario):
    entry = {"happy": {"source": "provider", "detail": "claude"}, "sad": {"source": "unknown-kind"},
             "edge": {"source": "project", "detail": "/p/.sandbox-ai.json"}}[scenario]
    assert s.reach_source_text(entry) == {"happy": "the agent's provider (claude)", "sad": "unknown-kind",
                                          "edge": "the project file (/p/.sandbox-ai.json)"}[scenario]


def test_recorded_reach(scenario, monkeypatch, tmp_path):
    a = s.parse_args(["claude", "--workspace", str(tmp_path)])
    if scenario == "sad":
        monkeypatch.setattr(s, "reach", lambda _a: 1 / 0)
        assert s.recorded_reach(a) == [], "an explanation never stops a start"
    elif scenario == "happy":
        assert s.recorded_reach(a) == s.reach(a) != []
    else:
        a.offline = True
        assert s.recorded_reach(a) == [{"kind": "nothing", "what": "--offline", "source": "option"}]


# --- the security mode changed during the run (sandbox-ai mode): the firewall's mode chain and its base -------------

MODE_START = {"all": False, "nets": ["203.0.113.0/24"], "https": ["192.0.2.10/32", "198.51.100.7/32"],
              "tcp": [["10.0.0.5", 5432]], "dns": ["192.0.2.53"], "loopback": [8080],
              "passes": ["ct status dnat ip daddr 127.0.0.1 tcp dport 3128"], "log": False}


def test_firewall_passes(scenario):
    if scenario == "happy":
        passes = s.firewall_passes({"port": 3128}, "meta mark 0x77", "192.0.2.1")
        rules = s.firewall_rules([], [], proxy={"port": 3128, "loopback": []}, vpn_mark="meta mark 0x77",
                                 machine_host="192.0.2.1")
        assert len(passes) == 7 and all(f"  {rule} accept" in rules for rule in passes)  # (2: the UDP relay)
        assert all(rt.MODE_PASS.fullmatch(rule) for rule in passes)  # the supervisor repeats each in its mode chain
    elif scenario == "sad":
        with pytest.raises(ValueError):
            s.firewall_passes(machine_host="not-an-address")
    else:  # no proxy, no VPN: neighbour discovery alone
        assert s.firewall_passes() == [
            "ip6 hoplimit 255 icmpv6 type { nd-router-solicit, nd-neighbor-solicit, nd-neighbor-advert }"]


def test_start_mode_base(scenario):
    a = s.parse_args(["claude", "--allow", "203.0.113.0/24", "--allow-tcp", "10.0.0.5:5432"])
    hosts = {"api.anthropic.com": ["192.0.2.10"]}
    if scenario == "happy":
        base = s.start_mode_base(a, hosts, True)
        assert base["nets"] == ["203.0.113.0/24"] and "192.0.2.10/32" in base["https"]
        assert base["tcp"] == [["10.0.0.5", 5432]] and base["all"] is False
        a.log_dir = None  # (no log directory: the firewall keeps no denied sets, and the mode chain adds to none)
        assert base["log"] is bool(s.parse_args(["claude"]).log_dir) and s.start_mode_base(a, hosts, True)["log"] is False
        assert rt.mode_base(base)["passes"] == base["passes"]  # as the supervisor takes it
    elif scenario == "sad":  # without the connection proxy, for a probe: the mode changes with a restart only
        assert s.start_mode_base(a, hosts, False) is None
        a.probe = True
        assert s.start_mode_base(a, hosts, True) is None
    else:  # a VPN's match the mode chain cannot repeat: no base
        a.vpn_mark = "meta mark 0x77; accept"
        assert s.start_mode_base(a, hosts, True) is None


def test_mode_base(scenario):
    if scenario == "happy":
        base = rt.mode_base({**MODE_START, "nets": ["203.0.113.7/24"], "tcp": [["10.0.0.5", 5432], ["10.0.0.5", 5432]]})
        assert base["nets"] == ["203.0.113.0/24"] and base["tcp"] == [["10.0.0.5", 5432]]
        assert base["passes"] == MODE_START["passes"] and base["log"] is False
    elif scenario == "sad":
        for bad in (None, {"tcp": [["10.0.0.5", 0]]}, {"passes": ["accept; flush ruleset"]}, {"nets": "all"}):
            with pytest.raises(ValueError):
                rt.mode_base(bad)
    else:
        assert rt.mode_base({}) == {"all": False, "nets": [], "https": [], "tcp": [], "dns": [], "loopback": [],
                                    "passes": [], "log": False}


def test_mode_base_within(scenario):
    start = rt.mode_base(MODE_START)
    if scenario == "happy":
        kept = rt.mode_base_within({"https": ["192.0.2.10/32"], "passes": ["meta mark 0x1"]}, start)
        assert kept["https"] == ["192.0.2.10/32"] and kept["nets"] == [] and kept["passes"] == start["passes"]
    elif scenario == "sad":  # anything the start did not open: a laxer mode's network comes as an allow request
        for more in ({"all": True}, {"https": ["198.51.100.8/32"]}, {"nets": ["0.0.0.0/0"]}, {"dns": ["1.1.1.1"]},
                     {"loopback": [9090]}, {"tcp": [["10.0.0.5", 22]]}):
            with pytest.raises(ValueError):
                rt.mode_base_within(more, start)
    else:  # a start with every destination open can be narrowed to anything
        everything = rt.mode_base({"all": True})
        assert rt.mode_base_within({"https": ["192.0.2.10/32"]}, everything)["all"] is False
        assert rt.mode_base_within({"all": True}, everything)["all"] is True


def test_mode_rules(scenario):
    start, state = rt.mode_base(MODE_START), {"nets": set(), "https": {"203.0.113.77/32"}, "tcp": set(), "dns": set()}
    chain = "add rule inet agent_sandbox mode "
    if scenario == "happy":
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import nft_sim
        script = rt.mode_rules(rt.mode_base_within({"https": ["192.0.2.10/32"]}, start), state, start)
        lines = [line for line in script.splitlines() if line.startswith(("flush chain", "add rule"))]
        pass_for = chain + "ct status dnat ip daddr 127.0.0.1 tcp dport 3128 ct original ip daddr @mode_https4 " \
            "meta l4proto tcp ct original proto-dst 443 return"
        assert lines[0] == "flush chain inet agent_sandbox mode" and lines[-1] == chain + "drop"
        # (the redirect to the proxy returns only for what the mode leaves, by the destination meant: the sets' own)
        assert pass_for in lines
        assert lines.index(pass_for) < lines.index(chain + "ip daddr @mode_https4 tcp dport 443 return") < len(lines) - 1
        # the lists are in the mode's sets (0.2.83): what the base leaves and what the run allowed now, together
        assert nft_sim.elements(script, "mode_https4") == ["192.0.2.10", "203.0.113.77"]
        assert not nft_sim.elements(script, "mode_nets4")
    elif scenario == "sad":
        with pytest.raises(ValueError):
            rt.mode_rules(rt.mode_base_within({}, start), {"nets": {"nope"}, "https": set(), "tcp": set()}, start)
    else:  # as the run started (or every destination): an empty chain
        def empty(script):  # (its sets emptied, nothing in them)
            lines = script.splitlines()
            return lines[0] == "flush chain inet agent_sandbox mode" and all(
                line.startswith("flush set inet agent_sandbox mode_") for line in lines[1:])
        assert empty(rt.mode_rules(None, state, start))
        everything = rt.mode_base({"all": True})
        assert empty(rt.mode_rules(rt.mode_base_within({"all": True}, everything), state, everything))


# --- the allow-lists in nft sets (0.2.83: no call to nft grows with them; tests/test_nft_batch_size.py holds the sizes) ---


def test_set_name(scenario):
    if scenario == "happy":
        assert rt.set_name("start", "nets", 4) == "start_nets4" and rt.set_name("cut_api", "tcp", 6) == "cut_api_tcp6"
    elif scenario == "sad":  # every set of the layout has its own name, and one nft takes as an identifier
        names = [rt.set_name(prefix, kind, v) for prefix, kinds in rt.SET_LAYOUT for kind in kinds for v in (4, 6)]
        assert len(names) == len(set(names)) and all(re.fullmatch(r"[a-z][a-z0-9_]{0,31}", name) for name in names)
    else:  # the name says the family: the two never share a set
        assert rt.set_name("run", "stub", 4) != rt.set_name("run", "stub", 6)


def test_set_kinds(scenario):
    if scenario == "happy":
        assert rt.set_kinds("start") == ("nets", "https", "tcp", "dns", "udp")
    elif scenario == "sad":
        with pytest.raises(KeyError):
            rt.set_kinds("no such group")
    else:  # what the human denied: pairs only
        assert rt.set_kinds("refused") == ("tcp",)


def test_set_declarations(scenario):
    lines = rt.set_declarations()
    if scenario == "happy":
        assert len(lines) == 2 * sum(len(kinds) for _, kinds in rt.SET_LAYOUT)
        assert " set run_tcp4 { type ipv4_addr . inet_proto . inet_service; }" in lines
    elif scenario == "sad":  # one declaration for each set
        assert len({line.split()[1] for line in lines}) == len(lines)
    else:  # networks may overlap each other's addresses as intervals; an address list needs no flag
        assert " set start_nets6 { type ipv6_addr; flags interval; }" in lines
        assert " set start_dns4 { type ipv4_addr; }" in lines


def test_set_elements(scenario):
    if scenario == "happy":
        assert rt.set_elements("https", 4, ["192.0.2.10", "198.51.100.0/24", "2001:db8::1"]) == ["192.0.2.10", "198.51.100.0/24"]
        assert rt.set_elements("tcp", 6, [("2001:db8::1", 22), ["192.0.2.1", 22], ("2001:db8::1", 22)]) == ["2001:db8::1 . 6 . 22"]
        assert rt.set_elements("dns", 4, ["9.9.9.9", "9.9.9.9", "2001:db8::53"]) == ["9.9.9.9"]
    elif scenario == "sad":
        with pytest.raises(ValueError):
            rt.set_elements("nets", 4, ["192.0.2.1; flush ruleset"])
        with pytest.raises(ValueError):
            rt.set_elements("tcp", 4, [("not an address", 22)])
    else:  # a network holding another keeps itself alone (an interval set refuses overlaps); 0.0.0.0/0 as its halves
        assert rt.set_elements("nets", 4, ["192.0.2.0/25", "192.0.2.0/24", "192.0.2.9"]) == ["192.0.2.0/24"]
        assert rt.set_elements("nets", 4, ["0.0.0.0/0", "10.0.0.0/8"]) == ["0.0.0.0/1", "128.0.0.0/1"]
        assert rt.set_elements("nets", 4, ["192.0.2.0", "192.0.2.1"]) == ["192.0.2.0", "192.0.2.1"]  # (neighbours stay)


def test_allow_elements(scenario):
    if scenario == "happy":
        found = rt.allow_elements("run", nets=["192.0.2.0/24"], tcp=[("2001:db8::9", 5432)], dns=["9.9.9.9"], stub=["9.9.9.9"])
        assert found["run_nets4"] == ["192.0.2.0/24"] and found["run_tcp6"] == ["2001:db8::9 . 6 . 5432"]
        assert found["run_stub4"] == ["9.9.9.9"] and "run_dns4" not in found  # (a kind the group has not is no set)
    elif scenario == "sad":
        with pytest.raises(KeyError):
            rt.allow_elements("no such group")
    else:  # every set of the group is named, empty without a list
        assert rt.allow_elements("start") == {f"start_{kind}{v}": [] for kind in rt.set_kinds("start") for v in (4, 6)}


def test_set_rules(scenario):
    if scenario == "happy":
        assert rt.set_rules("start", "accept")[:3] == [
            "ip daddr @start_nets4 accept", "ip6 daddr @start_nets6 accept", "ip daddr @start_https4 tcp dport 443 accept"]
        assert "meta nfproto ipv6 ip6 daddr . meta l4proto . th dport @start_tcp6 accept" in rt.set_rules("start", "accept")
    elif scenario == "sad":
        with pytest.raises(KeyError):
            rt.set_rules("no such group", "accept")
    else:  # one rule for each set (two for nameservers: UDP and TCP), the stub's only with its mark, UDP
        assert len(rt.set_rules("start", "accept")) == 2 + 2 + 2 + 4 + 2  # (+ 2: the UDP relay's pairs)
        assert f"meta mark {rt.DNS_STUB_MARK:#x} ip6 daddr @run_stub6 udp dport 53 accept" in rt.set_rules("run", "accept")
        # the UDP pairs: the relay's own datagrams alone (the agent's are redirected to it)
        assert rt.set_rules("run", "accept")[-1] == (f"meta skuid {rt.PROXY_UID} meta nfproto ipv6 ip6 daddr . meta "
                                                     "l4proto . th dport @run_udp6 accept")


def test_original_matches(scenario):
    if scenario == "happy":
        assert rt.original_matches([("gate", False)], 4) == [
            "ct original ip daddr @gate_nets4", "ct original ip daddr @gate_https4 meta l4proto tcp ct original proto-dst 443",
            "meta nfproto ipv4 meta l4proto tcp ct original ip daddr . meta l4proto . ct original proto-dst @gate_tcp4"]
    elif scenario == "sad":
        with pytest.raises(KeyError):
            rt.original_matches([("no such group", False)])
    else:  # nameservers' TCP port 53 where asked for; the DNS stub's questions are never a connection of the agent's
        assert rt.original_matches([("mode", True)], 6)[-1] == \
            "ct original ip6 daddr @mode_dns6 meta l4proto tcp ct original proto-dst 53"
        assert not any("stub" in match or "dns" in match for match in rt.original_matches([("run", True), ("mode", False)]))


def test_element_op(scenario):
    if scenario == "happy":
        assert rt.element_op("add", "run_nets4", ["192.0.2.0/24", "198.51.100.0/24"]) == (
            "add element inet agent_sandbox run_nets4 { 192.0.2.0/24, 198.51.100.0/24 }", 2,
            ("add", "run_nets4", ("192.0.2.0/24", "198.51.100.0/24")))
    elif scenario == "sad":  # the effect does not follow a list changed afterwards
        chunk = ["192.0.2.1"]
        effect = rt.element_op("delete", "run_stub4", chunk)[2]
        chunk.append("192.0.2.2")
        assert effect == ("delete", "run_stub4", ("192.0.2.1",))
    else:
        assert rt.element_op("add", "run_tcp4", ["192.0.2.1 . 6 . 22"])[1] == 1


def test_element_ops(scenario):
    if scenario == "happy":
        ops = rt.element_ops("add", {"run_nets4": ["192.0.2.0/24"], "run_nets6": ["2001:db8::/32"]})
        assert [op[0] for op in ops] == ["add element inet agent_sandbox run_nets4 { 192.0.2.0/24 }",
                                         "add element inet agent_sandbox run_nets6 { 2001:db8::/32 }"]
    elif scenario == "sad":  # a set without elements has no command
        assert rt.element_ops("add", {"run_nets4": [], "run_nets6": []}) == [] and rt.element_ops("delete", {}) == []
    else:  # at most ELEMENTS_PER_CALL in one
        values = [f"192.0.2.{i}" for i in range(rt.ELEMENTS_PER_CALL + 1)]
        assert [op[1] for op in rt.element_ops("add", {"run_stub4": values})] == [rt.ELEMENTS_PER_CALL, 1]


def test_pack_calls(scenario):
    def op(text, weight=0):
        return (text, weight, None)
    if scenario == "happy":
        assert rt.pack_calls([op("a", 1), op("b", 2)]) == [[op("a", 1), op("b", 2)]]
    elif scenario == "sad":
        assert rt.pack_calls([]) == []
    else:  # a call is full by elements or by bytes, in order; an op bigger than a call is alone and whole
        full = rt.ELEMENTS_PER_CALL
        assert rt.pack_calls([op("a", full), op("b", 1)]) == [[op("a", full)], [op("b", 1)]]
        big = op("x" * (rt.CALL_BYTES + 5))
        assert rt.pack_calls([op("a"), big, op("b")]) == [[op("a")], [big], [op("b")]]


def test_call_text(scenario):
    if scenario == "happy":
        assert rt.call_text([("one", 1, None), ("two", 0, None)]) == "one\ntwo\n"
    elif scenario == "sad":
        assert rt.call_text([]) == ""
    else:  # a rule text that ends in a newline already: a blank line, which nft takes
        assert rt.call_text([("flush\n", 0, None)]) == "flush\n\n"


def test_firewall_text(scenario):
    base = "table inet agent_sandbox {\n}\n"
    if scenario == "happy":  # short: one call, the base and its elements
        text = rt.firewall_text(base, {"start_https4": ["192.0.2.1"]})
        assert text.splitlines()[-1] == "add element inet agent_sandbox start_https4 { 192.0.2.1 }"
        assert text.startswith(base) and len(rt.firewall_calls(text)) == 1
        assert rt.CALL_MARK not in text
    elif scenario == "sad":  # nothing to add: the table alone
        assert [call.strip() for call in rt.firewall_calls(rt.firewall_text(base, {}))] == [base.strip()]
    else:  # long: calls of at most ELEMENTS_PER_CALL, the table first, a comment between them
        text = rt.firewall_text(base, {"start_https4": [f"192.0.2.{i}" for i in range(200)] + [f"198.51.100.{i}" for i in range(200)]})
        assert text.count(rt.CALL_MARK + "\n") == 1 and rt.firewall_calls(text)[0].startswith(base)


def test_firewall_calls(scenario):
    mark = rt.CALL_MARK + "\n"
    if scenario == "happy":
        assert rt.firewall_calls(f"one\n{mark}two\n") == ["one\n", "two\n"]
    elif scenario == "sad":
        assert rt.firewall_calls("") == [] and rt.firewall_calls(mark + "\n  \n" + mark) == []
    else:  # a file without the mark (written before 0.2.83, or by hand) is one call
        assert rt.firewall_calls("table inet agent_sandbox {\n}\n") == ["table inet agent_sandbox {\n}\n"]


def test_replace_script(scenario):
    if scenario == "happy":
        assert rt.replace_script(["flush chain inet agent_sandbox runtime"], {"run_nets4": ["192.0.2.0/24"]}) == (
            "flush chain inet agent_sandbox runtime\nflush set inet agent_sandbox run_nets4\n"
            "add element inet agent_sandbox run_nets4 { 192.0.2.0/24 }\n")
    elif scenario == "sad":
        assert rt.replace_script([], {}) == "\n"
    else:  # every set is flushed first, also one that stays empty
        script = rt.replace_script([], {"run_nets4": [], "run_nets6": ["2001:db8::/32"]}).splitlines()
        assert script == ["flush set inet agent_sandbox run_nets4", "flush set inet agent_sandbox run_nets6",
                          "add element inet agent_sandbox run_nets6 { 2001:db8::/32 }"]


def test_commit_plan(scenario):
    chain = ["flush chain inet agent_sandbox runtime"]
    if scenario == "happy":  # only what differs: one call that takes the old and adds the new
        plan = rt.commit_plan([(chain, {"run_nets4": ["192.0.2.0/24"]}, True, True)],
                              {"run_nets4": frozenset(["198.51.100.0/24"])})
        assert len(plan) == 1 and plan[0][1] == [("delete", "run_nets4", ("198.51.100.0/24",)),
                                                 ("add", "run_nets4", ("192.0.2.0/24",))]
        assert plan[0][0].index("delete element") < plan[0][0].index("flush chain") < plan[0][0].index("add element")
    elif scenario == "sad":  # nothing changed: the rules alone, no element
        plan = rt.commit_plan([(chain, {"run_nets4": ["192.0.2.0/24"]}, True, True)], {"run_nets4": frozenset(["192.0.2.0/24"])})
        assert [effects for _, effects in plan] == [[]] and "element" not in plan[0][0]
    else:  # what refuses is added first and taken back last: never more let through than the old or the new state
        refused = ["flush chain inet agent_sandbox refused", "add rule inet agent_sandbox refused meta nfproto ipv4 meta "
                   "l4proto tcp ct original ip daddr . meta l4proto . ct original proto-dst @refused_tcp4 reject with tcp reset"]
        plan = rt.commit_plan([(refused, {"refused_tcp4": ["192.0.2.9 . 6 . 22"]}, True, True),
                               (chain, {"run_nets4": []}, True, True)],
                              {"refused_tcp4": frozenset(["192.0.2.8 . 6 . 22"]), "run_nets4": frozenset(["192.0.2.0/24"])})
        verbs = [effect[:2] for _, effects in plan for effect in effects]
        assert verbs == [("add", "refused_tcp4"), ("delete", "run_nets4"), ("delete", "refused_tcp4")]


def test_runtime_parts(scenario):
    if scenario == "happy":
        rules, sets = rt.runtime_parts({"nets": {"192.0.2.0/24"}, "https": set(), "tcp": set(), "dns": {"9.9.9.9"}})
        assert rules[0] == "flush chain inet agent_sandbox runtime" and sets["run_nets4"] == ["192.0.2.0/24"]
        assert sets["run_stub4"] == ["9.9.9.9"]
    elif scenario == "sad":
        with pytest.raises(ValueError):
            rt.runtime_parts({"nets": {"x"}, "https": set(), "tcp": set()})
    else:  # no "dns" in the state: the stub's sets empty
        assert rt.runtime_parts({"nets": set(), "https": set(), "tcp": set()})[1]["run_stub4"] == []


def test_gate_parts(scenario):
    if scenario == "happy":
        rules, sets = rt.gate_parts({"https": ["192.0.2.10/32"]}, [7000], [("192.0.2.66", 443)])
        assert rules[0] == "flush chain inet agent_sandbox gate" and "flush chain inet agent_sandbox refused" in rules
        assert sets["gate_https4"] == ["192.0.2.10"] and sets["refused_tcp4"] == ["192.0.2.66 . 6 . 443"]
    elif scenario == "sad":
        with pytest.raises(ValueError):
            rt.gate_parts({}, [], [("192.0.2.1; accept", 80)])
    else:  # every destination: dialed first (an allowed name's HTTPS at once); its sets are kept as they are
        rules, sets = rt.gate_parts({"all": True, "nets": ["192.0.2.0/24"]})
        assert "add rule inet agent_sandbox gate jump probe" in rules and sets["gate_nets4"] == ["192.0.2.0/24"]
        assert "add rule inet agent_sandbox gate accept" in rt.gate_parts({"all": True}, probe=False)[0]


def test_mode_parts(scenario):
    start, state = rt.mode_base(MODE_START), {"nets": set(), "https": {"203.0.113.77/32"}, "tcp": set(), "dns": set()}
    if scenario == "happy":
        rules, sets = rt.mode_parts(rt.mode_base_within({"https": ["192.0.2.10/32"]}, start), state, start)
        assert rules[0] == "flush chain inet agent_sandbox mode" and rules[-1].endswith(" drop")
        assert sets["mode_https4"] == ["192.0.2.10", "203.0.113.77"]
    elif scenario == "sad":
        with pytest.raises(ValueError):
            rt.mode_parts(rt.mode_base_within({}, start), {"nets": {"nope"}, "https": set(), "tcp": set()}, start)
    else:  # a mode that takes nothing away: the chain empty, every set empty
        rules, sets = rt.mode_parts(None, state, start)
        assert rules == ["flush chain inet agent_sandbox mode"] and not any(sets.values())


def test_cut_parts(scenario):
    if scenario == "happy":
        rules, sets = rt.cut_parts(cut_view("api"))
        assert rules[0] == "flush chain inet agent_sandbox cut" and sets["cut_api_https4"] == ["192.0.2.10"]
    elif scenario == "sad":
        with pytest.raises(ValueError):
            rt.cut_parts({"mode": "everything"})
    else:  # lifted: the chains emptied, the sets empty
        rules, sets = rt.cut_parts(None)
        assert not any("jump" in rule for rule in rules) and not any(sets.values())


def test_cut_sets(scenario):
    if scenario == "happy":
        sets = rt.cut_sets(cut_view("api"))
        assert sets["cut_api_tcp4"] == ["10.0.0.5 . 6 . 11434"] and sets["cut_bypass_tcp4"] == []
    elif scenario == "sad":  # no kill switch: every set of it, empty
        assert rt.cut_sets(None) == {f"cut_{group}_{kind}{v}": [] for group, kinds in (("api", ("https", "tcp")), ("bypass", ("tcp",)))
                                      for kind in kinds for v in (4, 6)}
    else:  # the model API's addresses only while "api" holds
        assert not any(rt.cut_sets(cut_view("all")).values())


def test_load_firewall(scenario, monkeypatch):
    calls = []

    def run(command, **kwargs):
        calls.append((command, kwargs.get("input")))
        if scenario != "happy" and command[:2] == ["nft", "-f"] and len([c for c in calls if c[0][:2] == ["nft", "-f"]]) == \
                (1 if scenario == "edge" else 2):
            raise subprocess.CalledProcessError(1, command)
        return subprocess.CompletedProcess(command, 0)
    monkeypatch.setattr(subprocess, "run", run)
    text = f"first\n{rt.CALL_MARK}\nsecond\n"
    if scenario == "happy":
        rt.load_firewall(text)
        assert calls == [(["nft", "-f", "-"], "first\n"), (["nft", "-f", "-"], "second\n")]
    elif scenario == "sad":  # a later call fails: the table of the calls before it is deleted - nothing stays loaded
        with pytest.raises(subprocess.CalledProcessError):
            rt.load_firewall(text)
        assert calls[-1][0] == ["nft", "delete", "table", "inet", "agent_sandbox"]
    else:  # the first fails: nothing was loaded, nothing to delete, no second call
        with pytest.raises(subprocess.CalledProcessError):
            rt.load_firewall(text)
        assert [c[0][1] for c in calls] == ["-f"]


# --- the agent's intro (intro.py): /sandbox/session/INTRO.md and the line that names it -----------------------------
# (The suite's starts go without it - conftest.py's SANDBOX_AI_INTRO=0 -: each contract here says which start it means.)


def a_users(monkeypatch, *argv):
    """The start ARGV as a user's: no SANDBOX_AI_INTRO in the environment (the intro is on unless an option says no)."""
    monkeypatch.delenv(s.INTRO_VARIABLE, raising=False)
    return s.parse_args(list(argv))


def test_load_intro_module(scenario):
    intro = s.load_intro_module()
    if scenario == "happy":
        assert intro.PATH == "/sandbox/session/INTRO.md" and intro.PATH in intro.LINE and "\n" not in intro.LINE
    elif scenario == "sad":  # a run without an intro: nothing written, never an exception
        assert intro.refresh({}) is False and intro.refresh({"directory": "/nonexistent"}) is False
    else:
        assert s.load_intro_module() is intro  # loaded once


def test_intro_on(scenario, monkeypatch):
    if scenario == "happy":  # a user's start tells its agent; --intro also where the environment says no
        assert s.intro_on(a_users(monkeypatch, "claude"))
        monkeypatch.setenv(s.INTRO_VARIABLE, "0")
        assert s.intro_on(s.parse_args(["codex", "--intro"]))
    elif scenario == "sad":  # --no-intro, the environment's 0, a probe, a program of your own
        assert not s.intro_on(a_users(monkeypatch, "claude", "--no-intro"))
        assert not s.intro_on(a_users(monkeypatch, "claude", "--probe"))
        assert not s.intro_on(a_users(monkeypatch, "claude", "--binary", "/bin/sh"))
        monkeypatch.setenv(s.INTRO_VARIABLE, "0")
        assert not s.intro_on(s.parse_args(["claude"]))
    else:  # your default (agent_intro false) under --intro and under the environment's 1
        a = a_users(monkeypatch, "claude")
        a.intro_default = False
        assert not s.intro_on(a)
        again = s.parse_args(["claude", "--intro"])
        again.intro_default = False
        assert s.intro_on(again)
        monkeypatch.setenv(s.INTRO_VARIABLE, "1")
        assert s.intro_on(a)


def fake_vpn_note():
    return types.SimpleNamespace(agent_note=lambda a: "through Tor\n", NOTE_FILE="network.md",
                                 NOTE_PATH="/sandbox/session/network.md")


def test_start_note(scenario, monkeypatch):
    monkeypatch.setattr(s, "load_vpn_module", fake_vpn_note)
    line = s.load_intro_module().LINE
    if scenario == "happy":
        assert s.start_note(a_users(monkeypatch, "claude")) == line
    elif scenario == "sad":
        assert s.start_note(a_users(monkeypatch, "claude", "--no-intro")) is None
    else:  # behind a VPN or Tor: the network note first, the line after it
        a = a_users(monkeypatch, "claude", "--vpn", "anon")
        a.vpn_profile = {"name": "anon", "type": "tor"}
        assert s.start_note(a) == "through Tor\n\n" + line


def test_note_path(scenario, monkeypatch):
    monkeypatch.setattr(s, "load_vpn_module", fake_vpn_note)
    if scenario == "happy":  # a harness that takes a file reads the notes joined
        assert s.note_path(a_users(monkeypatch, "letta")) == s.load_intro_module().NOTE_PATH
    elif scenario == "sad":
        assert s.note_path(a_users(monkeypatch, "letta", "--no-intro")) is None
    else:  # without the intro, behind Tor: the network note's own file
        a = a_users(monkeypatch, "opencode", "--vpn", "anon", "--no-intro")
        a.vpn_profile = {"name": "anon", "type": "tor"}
        assert s.note_path(a) == "/sandbox/session/network.md"


def test_note_place(scenario, monkeypatch):
    if scenario == "happy":
        assert s.note_place(a_users(monkeypatch, "claude")) == s.NOTE_PLACES["claude"]
    elif scenario == "sad":  # no note at all: the place as the table has it
        assert s.note_place(a_users(monkeypatch, "opencode", "--no-intro")) == s.NOTE_PLACES["opencode"]
    else:  # OpenCode with the intro: the file it is given, not network.md
        place = s.note_place(a_users(monkeypatch, "opencode"))
        assert s.load_intro_module().NOTE_PATH in place and "network.md" not in place


def test_intro_plan(scenario, monkeypatch, tmp_path):
    if scenario == "happy":
        plan = s.intro_plan(a_users(monkeypatch, "claude", "--workspace", str(tmp_path)))
        assert plan["file"] == "/sandbox/session/INTRO.md" and plan["agent_reads_it"] == s.NOTE_PLACES["claude"]
        assert "- `/work` - the project (you start here), read-write" in plan["text"]
        assert str(tmp_path) not in plan["text"], "sandbox paths only"
    elif scenario == "sad":
        assert s.intro_plan(a_users(monkeypatch, "claude", "--no-intro")) is None
    else:  # a mount with its mode
        data = tmp_path / "data"
        data.mkdir()
        plan = s.intro_plan(a_users(monkeypatch, "codex", "--workspace", str(tmp_path / "w"), "--mount",
                                    f"{data}:/mnt/data:ro"))
        assert "- `/mnt/data` - an extra folder or file, read-only" in plan["text"]


def test_codex_own_instructions(scenario, tmp_path):
    home = tmp_path / "home"
    (home / ".codex").mkdir(parents=True)
    parser = s.load_privacy_module()._toml_module()
    if scenario == "happy":
        (home / ".codex/config.toml").write_text('developer_instructions = "Answer in German."\n')
        assert s.codex_own_instructions(home) == ("Answer in German." if parser is not None else None)
    elif scenario == "sad":  # none there, a file that is no TOML, no file: the note alone
        (home / ".codex/config.toml").write_text('model = "x"\n')
        assert s.codex_own_instructions(home) is None
        (home / ".codex/config.toml").write_text("not = [valid")
        assert s.codex_own_instructions(home) is None
        assert s.codex_own_instructions(tmp_path / "nowhere") is None
    else:  # not a text, or an empty one
        (home / ".codex/config.toml").write_text('developer_instructions = ["a"]\n')
        assert s.codex_own_instructions(home) is None
        (home / ".codex/config.toml").write_text('developer_instructions = "  "\n')
        assert s.codex_own_instructions(home) is None


# --- a companion added while the sandbox runs (agents_live.py) -------------------------------------------------------

def live_record(**changes):
    return {"backend": "podman", "image_agents": ["claude", "codex", "opencode"], "rule_hooks": False, **changes}


def test_live_companion_refusal(scenario):
    a = s.parse_args(["claude", "--with", "codex"])
    if scenario == "happy":
        assert s.live_companion_refusal(a, "codex", live_record()) is None
    elif scenario == "sad":  # a managed configuration, another image, another backend, rule hooks, an older run
        assert "read-only configuration" in s.live_companion_refusal(s.parse_args(["claude", "--with", "hermes"]),
                                                                      "hermes", live_record())
        assert "not Codex" in s.live_companion_refusal(a, "codex", live_record(image_agents=["claude"]))
        assert "Podman" in s.live_companion_refusal(a, "codex", live_record(backend="bwrap"))
        assert "rules hold" in s.live_companion_refusal(a, "codex", live_record(rule_hooks=True))
    else:
        assert "older sandbox-ai" in s.live_companion_refusal(a, "codex", live_record(image_agents=None))


def test_live_companion_environment(scenario):
    if scenario == "happy":
        env = s.live_companion_environment(s.parse_args(["claude", "--with", "codex"]), "codex")
        assert all(env[k] == v for k, v in s.TELEMETRY_ENV["codex"]["off"].items())
        assert env["SANDBOX_AI_COMPANIONS"] == "codex"
    elif scenario == "sad":  # nothing of the lead's own arguments, no danger switch unasked (IS_SANDBOX is none:
        # it only lets Claude take its bypass mode as root, claude_root_bypass; OpenCode's allow-all is one)
        env = s.live_companion_environment(s.parse_args(["codex", "--with", "opencode"]), "opencode")
        assert "OPENCODE_PERMISSION" not in env
    else:  # OpenCode: its configuration layer with telemetry off; skip-permissions its own switch
        env = s.live_companion_environment(s.parse_args(["claude", "--with", "opencode",
                                                         "--dangerously-skip-permissions"]), "opencode")
        assert json.loads(env["OPENCODE_CONFIG_CONTENT"]) == s.OPENCODE_TELEMETRY_CONFIG
        assert env["OPENCODE_PERMISSION"] == '{"*":"allow"}'


def test_prepare_live_companion_home(scenario, tmp_path, monkeypatch):
    home, source = tmp_path / "home", tmp_path / "auth.json"
    home.mkdir()
    source.write_text("{}")
    monkeypatch.setattr(s, "auth_sources", lambda agent: [(source, s.AUTH_TARGETS[agent])])
    if scenario == "happy":  # its defaults, never a login copied in (only a start writes a refreshed one back)
        assert s.prepare_live_companion_home(s.parse_args(["claude", "--with", "codex"]), "codex", home) == "missing"
        assert not (home / ".codex/auth.json").exists()
        assert 'sandbox_mode = "danger-full-access"' in (home / ".codex/config.toml").read_text()
    elif scenario == "sad":
        assert s.prepare_live_companion_home(s.parse_args(["claude", "--with", "codex", "--no-auth"]), "codex",
                                             home) == "none"
    else:  # one of its own in the HOME is kept
        (home / ".codex").mkdir()
        (home / ".codex/auth.json").write_text('{"own": 1}')
        assert s.prepare_live_companion_home(s.parse_args(["claude", "--with", "codex"]), "codex", home) == "kept"
        assert json.loads((home / ".codex/auth.json").read_text()) == {"own": 1}


def test_live_companion_prelude(scenario):
    if scenario == "happy":
        lines = s.live_companion_prelude(s.parse_args(["claude", "--with", "codex"]), "codex")
        assert "if codex -c " in lines[0] and "login --device-auth" in lines[0] and '"$0"' not in lines[0]
    elif scenario == "sad":
        assert s.live_companion_prelude(s.parse_args(["claude", "--with", "codex", "--no-auth"]), "codex") == []
    else:
        assert s.live_companion_prelude(s.parse_args(["codex", "--with", "claude"]), "claude") == []


# --- MCP revisions 2025-11-25 and 2026-07-28 (docs/design/mcp-protocol-2026.md; tests/test_mcp_protocol_revisions.py,
# tests/test_mcp_requests_remembered.py) ----------------------------------------------------------------------------

def test_mcp_modern(scenario):
    meta = {"io.modelcontextprotocol/protocolVersion": "2026-07-28"}
    if scenario == "happy":  # the version in params._meta
        assert rt.mcp_modern({"method": "tools/list", "params": {"_meta": meta}})
    elif scenario == "sad":  # a handshake-era request, an older version
        assert not rt.mcp_modern({"method": "tools/list", "params": {}})
        assert not rt.mcp_modern({"params": {"_meta": {"io.modelcontextprotocol/protocolVersion": "2025-11-25"}}})
    else:  # no params object, a version that is no string
        assert not rt.mcp_modern({"params": []}) and not rt.mcp_modern({"params": {"_meta": {
            "io.modelcontextprotocol/protocolVersion": 2026}}}) and not rt.mcp_modern(None)


def test_server_request_reason(scenario):
    if scenario == "happy":  # a URL elicitation names its host
        text = rt.server_request_reason("bank", "elicitation/create", {"mode": "url", "url": "https://login.example/"})
        assert "login.example" in text and "browser" in text
    elif scenario == "sad":  # an unknown method: said as it is
        assert rt.server_request_reason("bank", "x/y", {}).endswith("asks the agent's side: x/y")
    else:  # sampling with every server's context, odd params
        text = rt.server_request_reason("bank", "sampling/createMessage", {"messages": [{}], "includeContext":
                                                                           "allServers", "maxTokens": 5})
        assert "every server" in text and "5 tokens" in text
        assert rt.server_request_reason("bank", "roots/list", None).startswith("the MCP server bank asks")


def test_plain_url_host(scenario):
    if scenario == "happy":
        assert rt.plain_url_host("https://Login.Example./a?b=c") == "login.example"
    elif scenario == "sad":  # parsers read these differently, or they are no web page
        for url in ("https://a.example\\@b.example/", "https://a@b.example/", "javascript:x", "https://a .example/"):
            assert rt.plain_url_host(url) is None, url
    else:
        assert rt.plain_url_host(None) is None and rt.plain_url_host("https://" + "a" * 5000) is None


def test_server_request_entry(scenario):
    if scenario == "happy":
        assert rt.server_request_entry("bank", "elicitation/create", {"mode": "url", "url": "https://l.example/"}) \
            == "mcp:bank:elicitation/create@l.example"
    elif scenario == "sad":  # a method that is no server request, a URL not named exactly
        assert rt.server_request_entry("bank", "tools/call", {}) is None
        assert rt.server_request_entry("bank", "elicitation/create", {"mode": "url", "url": "https://a@b/"}) is None
    else:  # sampling and roots: the kind only; a server name that is no name
        assert rt.server_request_entry("bank", "roots/list", None) == "mcp:bank:roots/list"
        assert rt.server_request_entry("-bad name", "roots/list", {}) is None


def test_server_own_rules(scenario, monkeypatch):
    rules = {"version": 1, "mcp": [{"id": "x-command", "server": "x64dbg", "tool": "ExecuteDebuggerCommand",
                                    "decision": "ask"}],
             "untrusted": [{"id": "x-results", "server": "x64dbg", "tool": "*"}]}
    servers = {"dbg": {"image": "x@sha256:" + "a" * 64, "own_rules": rules}, "plain": {"image": "y"}}
    fake = SimpleNamespace(start_servers=lambda a: servers,
                           endpoints_module=lambda: SimpleNamespace(rules_for=lambda r, name: {
                               **r, "mcp": [{**i, "server": name} for i in r["mcp"]]}))
    monkeypatch.setattr(s, "load_mcp_module", lambda: fake)
    if scenario == "happy":  # a server's own rules, naming it as it is named here
        found = s.server_own_rules(SimpleNamespace(mcp=["dbg", "plain"]))
        assert [name for name, _ in found] == ["dbg"] and found[0][1]["mcp"][0]["server"] == "dbg"
    elif scenario == "sad":  # a server without own rules, an unknown one
        assert s.server_own_rules(SimpleNamespace(mcp=["plain", "gone"])) == []
    else:  # no MCP servers at all: the MCP module is not even loaded
        monkeypatch.setattr(s, "load_mcp_module", lambda: pytest.fail("loaded"))
        assert s.server_own_rules(SimpleNamespace()) == [] and s.server_own_rules(SimpleNamespace(mcp=[])) == []


def test_keep_at_stop_default(scenario, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    path = tmp_path / "sandbox-ai" / "defaults.json"
    path.parent.mkdir(parents=True)
    if scenario == "happy":
        path.write_text(json.dumps({"version": 1, "keep_at_stop": "save"}))
        assert s.keep_at_stop_default() == "save"
    elif scenario == "sad":  # no file: ask
        assert s.keep_at_stop_default() == "ask"
    else:  # a value it does not know, or a damaged file: ask (never save unasked by mistake)
        path.write_text(json.dumps({"version": 1, "keep_at_stop": "always"}))
        assert s.keep_at_stop_default() == "ask"
        path.write_text("{not json")
        assert s.keep_at_stop_default() == "ask"


def test_again_at_resume_default(scenario, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    path = tmp_path / "sandbox-ai" / "defaults.json"
    path.parent.mkdir(parents=True)
    if scenario == "happy":
        path.write_text(json.dumps({"version": 1, "again_at_resume": "yes"}))
        assert s.again_at_resume_default() == "yes"
    elif scenario == "sad":  # no file: ask
        assert s.again_at_resume_default() == "ask"
    else:  # a value it does not know, or a damaged file: ask (never released again unasked by mistake)
        path.write_text(json.dumps({"version": 1, "again_at_resume": "always"}))
        assert s.again_at_resume_default() == "ask"
        path.write_text("{not json")
        assert s.again_at_resume_default() == "ask"


def test_load_keep_module(scenario, monkeypatch):
    keep = s.load_keep_module()
    if scenario == "happy":  # its net uses this launcher (RunningLauncher: its names, as patched): none loaded twice
        launcher = keep.module("net").launcher()
        assert launcher.load_keep_module is s.load_keep_module and launcher.__version__ == s.__version__
        monkeypatch.setattr(s, "KEEP_AT_STOP", "patched")
        assert launcher.KEEP_AT_STOP == "patched"
    elif scenario == "sad":  # a fresh module each time: no state left from another run's question
        assert s.load_keep_module() is not keep
    else:
        assert keep.SETTINGS == s.KEEP_AT_STOP


def test_keep_at_end(scenario, tmp_path, monkeypatch):
    asked, remembered = [], []
    monkeypatch.setattr(s, "load_keep_module", lambda: SimpleNamespace(
        at_end=lambda d: asked.append(d) or "done", remember_at_end=lambda d: remembered.append(d) or []))
    a = SimpleNamespace(tmux_socket_dir=None, mcp_socket_dir=None, probe=False, control_dir=tmp_path)
    monkeypatch.setattr(sys, "stdin", SimpleNamespace(isatty=lambda: True))
    monkeypatch.setattr(sys, "stdout", SimpleNamespace(isatty=lambda: True, write=lambda t: None, flush=lambda: None))
    if scenario == "happy":  # a terminal start that ran: asked there
        assert s.keep_at_end(a, 0) == "done" and asked == [tmp_path]
    elif scenario == "sad":  # a session (tmux's terminal), an MCP server, a probe, a start that did not run: never
        for other in (dict(tmux_socket_dir="/t"), dict(mcp_socket_dir="/m"), dict(probe=True)):
            assert s.keep_at_end(SimpleNamespace(**{**vars(a), **other}), 0) is None
        # User 2026-12-01 (new network approvals lost at a restart): a session whose agent ended by itself was asked
        # nothing and kept nothing - what its run released for the run is kept for its next resume, asked there.
        assert remembered == [tmp_path], "a session only, no question and no terminal needed"
        remembered.clear()
        # Review 2026-12-21 R2-1: an abnormal end (no exit status: an exception, a signal) asks nothing but keeps
        # what the run released, as a session's end does (a start that did not run released nothing to keep).
        assert s.keep_at_end(a, None) is None and asked == [] and remembered == [tmp_path]
        monkeypatch.setattr(sys, "stdin", SimpleNamespace(isatty=lambda: False))
        remembered.clear()
        assert s.keep_at_end(SimpleNamespace(**{**vars(a), "tmux_socket_dir": "/t"}), 0) is None
        assert remembered == [tmp_path]
        assert s.keep_at_end(SimpleNamespace(**{**vars(a), "tmux_socket_dir": "/t"}), None) is None
        assert remembered == [tmp_path] * 2, "an abnormal end of a session: kept too"
        remembered.clear()
        assert s.keep_at_end(a, 0) is None and asked == [] and remembered == [tmp_path], \
            "a terminal start with no terminal to ask on: kept for its resume, nothing asked"
    else:  # Ctrl-C at the question: nothing saved, the end of the run goes on
        def interrupted(directory):
            raise KeyboardInterrupt
        monkeypatch.setattr(s, "load_keep_module", lambda: SimpleNamespace(at_end=interrupted))
        assert s.keep_at_end(a, 0) is None


# --- the publish check (runtime.publish_request): what the agent publishes through an API ---------------------------

class FakeTextChecker:
    """A stand-in for runtime.TextChecker: CHECKED hosts, FOUND findings, or FAILS."""

    def __init__(self, checked=True, found=(), fails=None):
        self.checked_, self.found, self.fails, self.asked = checked, list(found), fails, []

    def checked(self, host):
        if self.fails:
            raise ValueError(self.fails)
        return self.checked_

    def ask(self, request):
        self.asked.append(request)
        if self.fails:
            raise ValueError(self.fails)
        return {"checked": True, "findings": self.found}


def publish_server(checker, asker=None, decisions=None):
    server = SimpleNamespace(text_checker=checker, asked=[], logged=[], asker=asker)
    server.log = server.logged.append
    server.asked_by = lambda record: {}
    # (--decide, ProxyServer's: the decision and the setting that holds it; pushes@HOST for a write to HOST)
    server.decision_scope = lambda category, host=None, claimed=False: rt.decide_scope(decisions or {}, category, host,
                                                                                         claimed)
    server.decision_for = lambda category, host=None, claimed=False: server.decision_scope(category, host, claimed)[1]

    def http_ask(verdict, method, url, host, path, body, asked_by=None, exact=None, more=None):
        server.asked.append({**verdict, **(more or {})})
        return asker() if asker else {"decision": "deny", "scope": "once", "reason": "answered"}
    server.http_ask = http_ask
    return server


BLOCK_FINDING = {"label": "body", "line": 2, "id": "codename", "severity": "block", "reason": "an invented codename",
                 "shown": "the orca-7 build"}
WARN_FINDING = {"label": "title", "line": 1, "id": "ticket", "severity": "warn", "reason": "an invented ticket",
                "shown": "TCK-4242"}


def test_publish_kind(scenario):
    if scenario == "happy":
        assert rt.publish_kind("api.github.com", "POST", "/repos/a/b/issues") == ("issue", True)
        assert rt.publish_kind("api.github.com", "POST", "/repos/a/b/issues/3/comments") == ("comment", True)
        assert rt.publish_kind("gitlab.example.org", "PUT", "/api/v4/projects/a/b/repository/files/x.md") == \
            ("file", True)
        assert rt.publish_kind("registry.npmjs.org", "PUT", "/toolkit") == ("package", True)
        assert rt.publish_kind("upload.pypi.org", "POST", "/legacy/") == ("package", True)
    elif scenario == "sad":
        assert rt.publish_kind("api.github.com", "GET", "/repos/a/b/issues") == (None, False)
        assert rt.publish_kind("api.github.com", "DELETE", "/repos/a/b/issues/1") == ("write", False)  # its body
        assert rt.publish_kind("api.github.com", "OPTIONS", "/repos/a/b/issues") == (None, False)
        assert rt.publish_kind("paste.example", "POST", "/api/paste") == ("write", False)
    else:  # /legacy is PyPI's only; GitHub Enterprise's REST below /api/v3
        assert rt.publish_kind("other.example", "POST", "/legacy") == ("write", False)
        assert rt.publish_kind("ghe.example", "PATCH", "/api/v3/repos/a/b/pulls/2") == ("pull request", True)
        assert rt.publish_kind("API.GitHub.com.", "post", "/gists") == ("gist", True)


def test_publish_decoded(scenario):
    if scenario == "happy":
        assert rt.publish_decoded(gzip.compress(b"text"), [["Content-Encoding", "gzip"]]) == b"text"
        assert rt.publish_decoded(b"plain", []) == b"plain"
    elif scenario == "sad":
        with pytest.raises(ValueError, match="br-encoded"):
            rt.publish_decoded(b"x", [["Content-Encoding", "br"]])
        with pytest.raises(ValueError, match="does not unpack"):
            rt.publish_decoded(b"not gzip", [["Content-Encoding", "gzip"]])
    else:
        assert rt.publish_decoded(b"x", [["Content-Encoding", "identity"]]) == b"x"
        compressed = zlib.compress(b"deflated")
        assert rt.publish_decoded(compressed, [["Content-Encoding", "deflate"]]) == b"deflated"


def test_publish_header(scenario):
    if scenario == "happy":
        assert rt.publish_header([["Content-Type", "text/plain"]], "content-type") == "text/plain"
        assert rt.publish_header([["content-type", "a"], ["Content-Type", " A"]], "content-type") == " A"  # (the same)
    elif scenario == "sad":
        with pytest.raises(ValueError, match="content-type twice"):
            rt.publish_header([["Content-Type", "application/json"], ["Content-Type", "application/octet-stream"]],
                              "content-type")
    else:
        assert rt.publish_header([], "content-type") is None
        assert rt.publish_header([["Content-Type", "x"]], "content-encoding") is None


def test_publish_asset(scenario):
    if scenario == "happy":
        assert rt.publish_asset("release", "/repos/a/b/releases/1/assets") == "release"
        assert rt.publish_asset("release", "/api/v1/repos/a/b/releases/1/assets/") == "release"
    elif scenario == "sad":
        assert rt.publish_asset("release", "/repos/a/b/releases/1") is None
        assert rt.publish_asset("issue", "/repos/a/b/issues/assets") is None
    else:
        assert rt.publish_asset(None, None) is None and rt.publish_asset("release", "") is None
        assert rt.publish_asset("release", "/2.0/repositories/w/r/downloads") == "release"


def test_publish_binary(scenario):
    octet = [["Content-Type", "application/octet-stream"]]
    if scenario == "happy":
        assert rt.publish_binary(b"\x7fELF\x02\x01\x01\x00" + bytes(256), octet) is True
        assert rt.publish_binary(b"PK\x03\x04\x00\x00zip", []) is True
    elif scenario == "sad":
        assert rt.publish_binary(b"plain text " * 100, octet) is False
        assert rt.publish_binary(bytes(256), [["Content-Type", "application/json"]]) is False
        assert rt.publish_binary(bytes(256), [*octet, ["Content-Encoding", "gzip"]]) is False
        assert rt.publish_binary(bytes(256), [*octet, ["Content-Type", "application/json"]]) is False  # named twice
    else:
        assert rt.publish_binary(b"", octet) is False
        assert rt.publish_binary(bytes(256), octet, "/api/v1/crates/new") is False  # a crate: its metadata is read
        assert rt.publish_binary(b"\xff" * 100 + b"text " * 4000, octet) is False  # a junk start before text


def test_publish_text_type(scenario):
    if scenario == "happy":
        assert rt.publish_text_type("application/json") is True
        assert rt.publish_text_type("text/plain; charset=utf-8") is True
        assert rt.publish_text_type("image/svg+xml") is True
    elif scenario == "sad":
        assert rt.publish_text_type("application/octet-stream") is False
        assert rt.publish_text_type("application/vnd.openxmlformats-officedocument.x") is False
        assert rt.publish_text_type("application/x-www-form-urlencoded", "release") is False
    else:
        assert rt.publish_text_type(None) is False and rt.publish_text_type("") is False
        assert rt.publish_text_type("application/x-www-form-urlencoded") is True
        assert rt.publish_text_type("multipart/form-data; boundary=x", "release") is True


def test_publish_text_of(scenario):
    if scenario == "happy":
        assert rt.publish_text_of("Grüße\n".encode()) == "Grüße\n"
    elif scenario == "sad":
        assert rt.publish_text_of(b"PK\x03\x04\x00\x00binary") is None
        assert rt.publish_text_of(bytes(range(128, 256)) * 4) is None
    else:
        assert rt.publish_text_of(b"") == ""


def test_publish_texts(scenario):
    json_type = [["Content-Type", "application/json"]]
    if scenario == "happy":
        pieces = rt.publish_texts(json.dumps({"title": "t", "body": "b\nc", "labels": ["l1"]}).encode(), json_type)
        assert [(p["label"], p["text"]) for p in pieces] == [("title", "t"), ("body", "b\nc"), ("labels[0]", "l1")]
        form = rt.publish_texts(b"a=1&note=hi+there", [["Content-Type", "application/x-www-form-urlencoded"]])
        assert [(p["label"], p["text"]) for p in form] == [("a", "1"), ("note", "hi there")]
    elif scenario == "sad":
        with pytest.raises(ValueError, match="JSON body does not read"):
            rt.publish_texts(b"{broken", json_type)
        with pytest.raises(ValueError, match="names no boundary"):
            rt.publish_texts(b"--x", [["Content-Type", "multipart/form-data"]])
        with pytest.raises(ValueError, match="nested deeper"):
            rt.publish_texts(b"[" * 70 + b"]" * 70, json_type)
    else:  # base64 file contents decoded with their path; \u escapes in a GraphQL literal undone
        content = base64.b64encode(b"line one\nline two\n").decode()
        pieces = rt.publish_texts(json.dumps({"content": content}).encode(), json_type, "/repos/a/b/contents/d/x.md")
        assert {"label": "content (base64)", "path": "d/x.md", "text": "line one\nline two\n"} in pieces
        query = json.dumps({"query": 'mutation { x(t: "\\u006fk") }'}).encode()
        assert any(p["text"] == 'mutation { x(t: "ok") }' for p in rt.publish_texts(query, json_type))
        assert rt.publish_texts(b"\x00\x01binary", [["Content-Type", "application/zip"]]) == []


def test_publish_label(scenario):
    if scenario == "happy":
        assert rt.publish_label({"line": 3, "label": "body"}) == "line 3 of body"
    elif scenario == "sad":
        assert rt.publish_label({}) == "line 0 of the text"
    else:  # the label is the agent's: escaped
        assert rt.publish_label({"line": 1, "label": "a\nb"}) == "line 1 of a%0Ab"


def test_publish_lines(scenario):
    if scenario == "happy":
        assert rt.publish_lines([BLOCK_FINDING]) == ["  line 2 of body: [codename] block: an invented codename"]
    elif scenario == "sad":
        assert rt.publish_lines([]) == []
    else:  # never the matched line; past PUBLISH_SHOWN only counted
        lines = rt.publish_lines([BLOCK_FINDING] * (rt.PUBLISH_SHOWN + 2))
        assert lines[-1] == "  ... and 2 more" and not any("orca" in line for line in lines)


def test_publish_reason(scenario):
    if scenario == "happy":
        text = rt.publish_reason("issue", "api.github.com", [BLOCK_FINDING], True)
        assert text.startswith("privacy: this issue to api.github.com was not sent: it holds what must stay private:")
        assert "sandbox-ai-privacy-check FILE checks a text first." in text and "orca-7" not in text
    elif scenario == "sad":
        text = rt.publish_reason("comment", "gitlab.com", [WARN_FINDING], False)
        assert text == ("privacy: this comment to gitlab.com holds what may be private:\n"
                        "  line 1 of title: [ticket] warn: an invented ticket")
    else:
        assert "this write to h was not sent" in rt.publish_reason("write", "h", [], True)


def test_publish_record(scenario):
    if scenario == "happy":
        assert rt.publish_record("h", "issue", "deny", [BLOCK_FINDING]) == {
            "host": "h", "kind": "issue", "decision": "deny",
            "findings": [{"where": "line 2 of body", "id": "codename", "severity": "block"}]}
    elif scenario == "sad":
        assert rt.publish_record("h", "file", "allow", [], unchecked="too large")["unchecked"] == "too large"
    else:  # never the matched text; the rest counted
        record = rt.publish_record("h", "issue", "report", [WARN_FINDING] * (rt.PUBLISH_SHOWN + 3))
        assert record["more"] == 3 and "TCK" not in json.dumps(record)


def test_publish_request(scenario):
    body = [(b"{}", b'{"body": "x"}')]
    headers = [["Host", "api.github.com"], ["Content-Type", "application/json"]]

    def through(server, method="POST", path="/repos/a/b/issues", parts=body, provider=False, entry=None):
        entry = {} if entry is None else entry
        return list(rt.publish_request(server, path, headers, iter(parts), entry, {"connection": 1}, "api.github.com",
                                       method, "api.github.com", path, "https://api.github.com" + path, provider)), entry
    if scenario == "happy":  # clean: the parts pass unchanged; a warning without asking is recorded
        assert through(publish_server(FakeTextChecker()))[0] == body
        parts, entry = through(publish_server(FakeTextChecker(found=[WARN_FINDING])))
        assert parts == body and entry["privacy"]["decision"] == "report"
    elif scenario == "sad":  # blocked; asked and refused; a checker that fails refuses
        with pytest.raises(rt.PublishRefused, match="this issue to api.github.com was not sent"):
            through(publish_server(FakeTextChecker(found=[BLOCK_FINDING, WARN_FINDING])))
        server = publish_server(FakeTextChecker(found=[WARN_FINDING]), asker=lambda: {"decision": "deny",
                                                                                      "reason": "answered"})
        with pytest.raises(rt.PublishRefused, match=r"not approved \(answered\): privacy: this issue"):
            through(server)
        assert server.asked[0]["privacy"]["found"][0]["line"] == "TCK-4242"
        with pytest.raises(rt.PublishRefused, match="cannot be checked \\(gone\\), so it is refused"):
            through(publish_server(FakeTextChecker(fails="gone")))
    else:  # the provider, reads, unchecked hosts and pushes are never held; unreadable to an endpoint is refused
        # --decide pushes: a warning is passed or refused without a question, recorded; a blocking finding never is
        parts, entry = through(publish_server(FakeTextChecker(found=[WARN_FINDING]), decisions={"pushes": "allow"}))
        assert parts == body and entry["approval"]["decision"] == "allow" and entry["privacy"]["approved"] is True
        server = publish_server(FakeTextChecker(found=[WARN_FINDING]), decisions={"pushes": "deny"})
        with pytest.raises(rt.PublishRefused, match="refused without a question"):
            through(server)
        assert server.asked == []
        with pytest.raises(rt.PublishRefused, match="was not sent"):
            through(publish_server(FakeTextChecker(found=[BLOCK_FINDING]), decisions={"pushes": "allow"}))
        checker = FakeTextChecker(found=[BLOCK_FINDING])
        assert through(publish_server(checker), provider=True)[0] == body
        assert through(publish_server(checker), method="GET")[0] == body
        assert through(publish_server(checker), entry={"push": {}})[0] == body
        assert through(publish_server(FakeTextChecker(checked=False, found=[BLOCK_FINDING])))[0] == body
        assert checker.asked == []
        with pytest.raises(rt.PublishRefused, match="cannot be checked \\(its JSON body does not read"):
            through(publish_server(FakeTextChecker()), parts=[(b"{", b"{")])
        parts, entry = through(publish_server(FakeTextChecker()), path="/markdown", parts=[(b"{", b"{")])
        assert parts == [(b"{", b"{")] and entry["privacy"]["unchecked"].startswith("its JSON body")
        # a name nobody proved is judged by its address (ProxyServer.proven_origin, review 0.2.80 a): the name's own
        # decision does not cover it, the address's does - the Host header is compared with NAMED, the connection's name
        for decided, key in (({"pushes@github.com": "allow", "pushes": "deny"}, "pushes"),
                             ({"pushes@192.0.2.9": "allow", "pushes": "deny"}, "pushes@192.0.2.9")):
            server, entry = publish_server(FakeTextChecker(found=[WARN_FINDING]), decisions=decided), {}
            def sent():
                return list(rt.publish_request(server, "/repos/a/b/issues", headers, iter(body), entry, {"connection": 1},
                                               "192.0.2.9:443", "POST", "api.github.com", "/repos/a/b/issues",
                                               "https://api.github.com/repos/a/b/issues", False, "api.github.com"))
            if key == "pushes":
                with pytest.raises(rt.PublishRefused, match="--decide pushes=deny"):
                    sent()
            else:
                assert sent() == body and entry["approval"]["decide"] == key


def test_publish_refusal(scenario):
    sent = []
    client = SimpleNamespace(send=lambda data: sent.append(bytes(data)) or len(data))
    server = publish_server(FakeTextChecker())
    record = rt.publish_record("api.github.com", "issue", "deny", [BLOCK_FINDING])
    if scenario == "happy":
        rt.publish_refusal(server, client, rt.PublishRefused("privacy: refused", record), {"url": "u"}, [])
        assert sent[0].startswith(b"HTTP/1.1 403 Forbidden") and b'"message": "sandbox-ai: privacy: refused"' in sent[0]
        assert server.logged[0]["event"] == "denied" and server.logged[0]["privacy"] == record
    elif scenario == "sad":  # a refusal without a record still says the ruleset
        rt.publish_refusal(server, client, rt.PublishRefused("x"), {}, [])
        assert server.logged[0]["ruleset"] == rt.PUBLISH_RULESET and server.logged[0]["decision"] == "deny"
    else:  # GraphQL's clients read "errors"
        rt.publish_refusal(server, client, rt.PublishRefused("y", record), {}, [])
        body = json.loads(sent[0].split(b"\r\n\r\n", 1)[1])
        assert body["errors"] == [{"message": "sandbox-ai: y"}]


# --- every write, the answers' scopes and the throttle (privacy_writes, 2026-11-27) ----------------------------------

def test_privacy_entry(scenario):
    if scenario == "happy":
        assert rt.privacy_entry("ticket", "api.github.com") == "privacy:ticket@api.github.com"
    elif scenario == "sad":  # a rule id that is no plain name, a host that is none: nothing to remember
        assert rt.privacy_entry("two words", "a.example") is None and rt.privacy_entry("x", "") is None
    else:  # the host as the proxy names it: lower case, no final dot; an address too
        assert rt.privacy_entry("R-1", "A.Example.") == "privacy:R-1@a.example"
        assert rt.privacy_entry("R-1", "192.0.2.7") == "privacy:R-1@192.0.2.7"


def test_push_repository(scenario):
    if scenario == "happy":  # no login, host in lower case, no .git or slash
        assert rt.push_repository("https://me:pw@GIT.Example.org/team/app.git/") == "https://git.example.org/team/app"
    elif scenario == "sad":  # none named exactly: a query, a dot segment, a backslash, no path, not a string
        for url in ("https://h.example/a?b", "https://h.example/a/../b", "https://h.example\\@x.example/a",
                    "https://h.example", None):
            assert rt.push_repository(url) is None, url
    else:  # the scheme's own port is left out, another port and another path case count
        assert rt.push_repository("https://h.example:443/A/b") == "https://h.example/A/b"
        assert rt.push_repository("https://h.example:8443/A/b") == "https://h.example:8443/A/b"
        assert rt.push_repository("https://h.example/a/b") != rt.push_repository("https://h.example/A/b")


def test_push_entry(scenario):
    if scenario == "happy":
        assert rt.push_entry("password-in-url", "https://h.example/a/b.git") == "push:password-in-url@https://h.example/a/b"
    elif scenario == "sad":  # a rule that is no plain name, a URL that names no repository
        assert rt.push_entry("two words", "https://h.example/a") is None and rt.push_entry("x", "https://h.example") is None
        assert rt.push_entry(None, "https://h.example/a") is None
    else:
        assert rt.PUSH_ENTRY.fullmatch(rt.push_entry("R-1/a.b:c", "http://127.0.0.1:8080/a"))


def test_push_details(scenario):
    url = "https://h.example/a/b.git"
    if scenario == "happy":
        assert rt.push_details(url, {"rules": ["hidden-unicode", "password-in-url"]}) == {"push": {
            "repository": "https://h.example/a/b", "ids": ["hidden-unicode", "password-in-url"],
            "remember": ["push:hidden-unicode@https://h.example/a/b", "push:password-in-url@https://h.example/a/b"]}}
    elif scenario == "sad":  # no rule named: nothing; a rule that is no name: shown, not remembered; a canary: none
        assert rt.push_details(url, {}) == {} and rt.push_details(url, {"rules": "x"}) == {}
        assert "remember" not in rt.push_details(url, {"rules": ["a b"]})["push"]
        assert "remember" not in rt.push_details(url, {"rules": ["x"], "canary": ["c"]})["push"]
    else:
        assert rt.push_details(url, {"rules": ["x", "x", 7, ""]})["push"]["ids"] == ["x"]
        assert "remember" not in rt.push_details("https://h.example/a?b", {"rules": ["x"]})["push"]


def test_utc_stamp(scenario):
    if scenario == "happy":
        assert rt.utc_stamp(0) == "1970-01-01T00:00:00Z"
    elif scenario == "sad":
        with pytest.raises((TypeError, ValueError)):
            rt.utc_stamp("now")
    else:
        assert rt.utc_stamp(1_800_000_000.9) == "2027-01-15T08:00:00Z"


def test_privacy_throttle(scenario, tmp_path):
    server = SimpleNamespace(logged=[], run_dir=tmp_path)
    server.log = server.logged.append
    if scenario == "happy":  # made once, with the server's run directory
        throttle = rt.privacy_throttle(server)
        assert rt.privacy_throttle(server) is throttle and throttle.run_dir == tmp_path
    elif scenario == "sad":  # a server without a run directory: no state file, the pause holds all the same
        bare = SimpleNamespace(logged=[])
        bare.log = bare.logged.append
        throttle = rt.privacy_throttle(bare)
        clock = [1000.0]
        throttle.clock = lambda: clock[0]
        assert [throttle.refused("h", "issue") for _ in range(3)][-1] == 1000.0 + rt.PRIVACY_PAUSE
        assert throttle.paused() == 1000.0 + rt.PRIVACY_PAUSE and bare.logged[0]["event"] == "privacy-pause"
    else:  # a pause ends by itself, and counts begin anew
        throttle = rt.privacy_throttle(server)
        clock = [1000.0]
        throttle.clock = lambda: clock[0]
        for _ in range(3):
            throttle.refused("h", "issue")
        clock[0] += rt.PRIVACY_PAUSE
        assert throttle.paused() is None and server.logged[-1] == {"event": "privacy-resume", "by": "its end"}
        assert throttle.refused("h", "issue") is None


def test_privacy_pause_state(scenario, tmp_path):
    if scenario == "happy":
        later = rt.utc_stamp(time.time() + 60)
        (tmp_path / rt.PRIVACY_PAUSE_FILE).write_text(json.dumps({"paused": True, "until": later, "pauses": 1}))
        assert rt.privacy_pause_state(tmp_path) == {"until": later, "pauses": 1}
    elif scenario == "sad":  # none, damaged, ended
        assert rt.privacy_pause_state(tmp_path) is None
        (tmp_path / rt.PRIVACY_PAUSE_FILE).write_text("{")
        assert rt.privacy_pause_state(tmp_path) is None
        (tmp_path / rt.PRIVACY_PAUSE_FILE).write_text(json.dumps({"paused": True, "until": "2000-01-01T00:00:00Z"}))
        assert rt.privacy_pause_state(tmp_path) is None
    else:  # lifted, or a time in another shape
        (tmp_path / rt.PRIVACY_PAUSE_FILE).write_text(json.dumps({"paused": False}))
        assert rt.privacy_pause_state(tmp_path) is None
        (tmp_path / rt.PRIVACY_PAUSE_FILE).write_text(json.dumps({"paused": True, "until": "tomorrow"}))
        assert rt.privacy_pause_state(tmp_path) is None


def test_resume_writes(scenario, tmp_path):
    if scenario == "happy":
        assert rt.resume_writes(tmp_path, clock=lambda: 1234.5) == {"was": None}
        assert json.loads((tmp_path / rt.PRIVACY_RESUME_FILE).read_text()) == {"time": 1234.5}
    elif scenario == "sad":
        with pytest.raises(ValueError, match="without the connection proxy"):
            rt.resume_writes(tmp_path / "gone")
    else:  # it says the pause it lifted
        later = rt.utc_stamp(time.time() + 60)
        (tmp_path / rt.PRIVACY_PAUSE_FILE).write_text(json.dumps({"paused": True, "until": later, "pauses": 2}))
        assert rt.resume_writes(tmp_path)["was"] == {"until": later, "pauses": 2}


def test_privacy_writes(scenario, tmp_path):
    if scenario == "happy":
        assert s.privacy_writes(s.parse_args(["claude", "--privacy-writes", "publish"])) == "publish"
    elif scenario == "sad":  # not chosen, or an unknown value: every
        assert s.privacy_writes(s.parse_args(["claude"])) == "every"
        assert s.privacy_writes(SimpleNamespace(privacy_writes="sometimes")) == "every"
    else:  # the strict modes refuse publish and hold every
        a = s.parse_args(["claude", "--privacy-writes", "publish"])
        refused = [why for check, why in [(c[1], c[2]) for c in s.MODES.RULES if "high" in c[0]]
                   if check(a, s.launcher_namespace())]
        assert any("publishing endpoint" in why for why in refused)


# --- the agent's pre-check of a text (sandbox-ai-privacy-check) --------------------------------------------------

def test_write_privacy_helper(scenario, tmp_path):
    directory = tmp_path / "bin"
    if scenario == "sad":
        directory.write_text("in the way")
        with pytest.raises(OSError):
            s.write_privacy_helper(directory)
        return
    path = s.write_privacy_helper(directory)
    if scenario == "happy":
        assert path == directory / "sandbox-ai-privacy-check"
        assert path.read_text() == '#!/bin/sh\nexec python3 -I /sandbox/agent_helpers.py --internal-privacy-check "$@"\n'
    else:  # again: unchanged, executable
        s.write_privacy_helper(directory)
        assert stat.S_IMODE(path.stat().st_mode) == 0o755 and len(list(directory.iterdir())) == 1


def test_precheck_listener(scenario):
    base = Path(tempfile.mkdtemp(prefix="pl-", dir="/tmp"))
    try:
        if scenario == "happy":
            listener = rt.precheck_listener(base / "privacy" / "check.sock")
            assert listener is not None
            assert stat.S_IMODE(os.stat(base / "privacy").st_mode) == 0o755
            assert stat.S_IMODE(os.stat(base / "privacy" / "check.sock").st_mode) == 0o666
            listener.close()
        elif scenario == "sad":  # its folder is a link someone put there: never taken over
            (base / "elsewhere").mkdir()
            (base / "privacy").symlink_to(base / "elsewhere")
            assert rt.precheck_listener(base / "privacy" / "check.sock") is None
        else:  # a folder that cannot be made: no socket, no failure
            (base / "file").write_text("x")
            assert rt.precheck_listener(base / "file" / "privacy" / "check.sock") is None
    finally:
        shutil.rmtree(base, ignore_errors=True)


def test_privacy_precheck(scenario, tmp_path):
    out, err = io.StringIO(), io.StringIO()
    if scenario == "happy":  # the answer printed per finding, the exit code by the worst
        base = Path(tempfile.mkdtemp(prefix="pp-", dir="/tmp"))
        listener = rt.listen_unix(str(base / "c.sock"))

        def answer():
            connection, _ = listener.accept()
            while connection.recv(65536):
                pass
            connection.sendall(json.dumps({"ok": True, "findings": [
                {"line": 2, "id": "codename", "severity": "block", "reason": "an invented codename"}]}).encode() + b"\n")
            connection.close()
        threading.Thread(target=answer, daemon=True).start()
        try:
            status = rt.privacy_precheck(["-"], socket_path=base / "c.sock", out=out, err=err,
                                         stdin=io.BytesIO(b"a\nb\n"))
        finally:
            listener.close()
            shutil.rmtree(base, ignore_errors=True)
        assert status == 1 and out.getvalue() == "2: [codename] block: an invented codename\n"
    elif scenario == "sad":  # no socket: said, nothing checked
        assert rt.privacy_precheck(["-"], socket_path=tmp_path / "x.sock", out=out, err=err,
                                   stdin=io.BytesIO(b"t")) == 2
        assert err.getvalue() == rt.PRECHECK_UNAVAILABLE + "\n"
    else:  # too large, two files, a file that is not there: refused before anything is sent
        assert rt.privacy_precheck(["-"], socket_path=tmp_path / "x.sock", out=out, err=err,
                                   stdin=io.BytesIO(b"x" * (rt.PRECHECK_LIMIT + 1))) == 2
        assert "larger than 64 KiB" in err.getvalue()
        assert rt.privacy_precheck(["a", "b"], out=out, err=err) == 2
        assert rt.privacy_precheck([str(tmp_path / "gone")], out=out, err=err) == 2
        assert rt.privacy_precheck(["--help"], out=out, err=err) == 0 and "usage:" in out.getvalue()


def test_written_anew(scenario, tmp_path):
    """A file the supervisor writes anew is read again on every change, also one within one tick of a coarse clock
    (the same mtime): its inode and size count, and it is read again while it is young (RACY_NS)."""
    path = tmp_path / "allow.json"
    path.write_text("{}")
    first = s.RUNTIME.written_anew(path, None)
    if scenario == "happy":
        old = (*first[:4], first[3] + s.RUNTIME.RACY_NS)  # read long after it was written
        assert s.RUNTIME.written_anew(path, old) is None, "unchanged and settled: not read again"
        stat = path.stat()
        temporary = tmp_path / ".allow.json.new"
        temporary.write_text('{"tcp": []}')
        os.replace(temporary, path)
        os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns))  # the same mtime: a coarse clock
        assert s.RUNTIME.written_anew(path, old) is not None
    elif scenario == "sad":
        path.unlink()
        with pytest.raises(FileNotFoundError):
            s.RUNTIME.written_anew(path, first)
    else:  # read just after it was written: read again next time, the content may have changed within the tick
        assert s.RUNTIME.written_anew(path, first) is not None


def test_publish_plain_headers(scenario):
    if scenario == "happy":
        assert rt.publish_plain_headers([["Content-Type", "application/json"], ["Content-Encoding", "gzip"]])
    elif scenario == "sad":
        assert not rt.publish_plain_headers([["Content-Type", "a/b"], ["Content-Type", "c/d"]])
    else:
        assert rt.publish_plain_headers([])


def test_unread_write(scenario):
    """A publishing write the check cannot read: decided for the run, refused without anyone to ask, else asked."""
    class Server:
        asker = object()
        def __init__(self, setting, decision="allow"):
            self.setting, self.decision = setting, decision
        def decision_scope(self, category, host, claimed):
            return f"{category}@{host}", self.setting
        def asked_by(self, record):
            return None
        def http_ask(self, *args, **kwargs):
            return {"decision": self.decision}
    request = ("pypi.org:443", [["Host", "upload.pypi.org"]], "POST", "https://upload.pypi.org/", "upload.pypi.org",
               "/", "upload.pypi.org", [b"part"])
    if scenario == "happy":
        entry = {}
        assert rt.unread_write(Server("ask"), entry, {}, b"rest", "upload.pypi.org", "package", "zstd", request) == b"rest"
        assert entry["decision"] == "ask" and entry["privacy"]["approved"]
    elif scenario == "sad":
        with pytest.raises(rt.PublishRefused):
            rt.unread_write(Server("ask", "deny"), {}, {}, b"rest", "upload.pypi.org", "package", "zstd", request)
        server = Server("ask")
        server.asker = None
        with pytest.raises(rt.PublishRefused, match="refused"):
            rt.unread_write(server, {}, {}, b"rest", "upload.pypi.org", "package", "zstd", request)
    else:
        entry = {}
        assert rt.unread_write(Server("allow"), entry, {}, b"rest", "upload.pypi.org", "package", "zstd",
                               request) == b"rest"
        assert "decision" not in entry and entry["rule"] == "unchecked"
        with pytest.raises(rt.PublishRefused, match="without a question"):
            rt.unread_write(Server("deny"), {}, {}, b"rest", "upload.pypi.org", "package", "zstd", request)


def test_child_stopped(scenario):
    """A child stopped by a signal (state T) is thawed after a forwarded signal; a running one and one without /proc
    (macOS, a PID that is gone) never (class review R2C-1)."""
    import signal as signals
    import subprocess as processes
    import sys as system
    import time
    if scenario == "happy":
        child = processes.Popen([system.executable, "-c", "import time; time.sleep(30)"])
        try:
            child.send_signal(signals.SIGSTOP)
            deadline = time.monotonic() + 5
            while not rt.child_stopped(child.pid) and time.monotonic() < deadline:
                time.sleep(0.02)
            assert rt.child_stopped(child.pid)
        finally:
            child.kill()
            child.wait()
    elif scenario == "sad":
        child = processes.Popen([system.executable, "-c", "import time; time.sleep(30)"])
        try:
            assert not rt.child_stopped(child.pid)
        finally:
            child.kill()
            child.wait()
    else:
        assert not rt.child_stopped(2 ** 22 + 7)  # no such PID (and so no /proc entry): never thawed
