"""License terms of a catalog server (CodeQL: GitHub's CodeQL Terms, no redistribution, so no image is published and
it is built on your machine only): nothing is built or added before you accepted them - once, per user, not per start
(~/.config/sandbox-ai/mcp-terms.json). The mechanism is generic (the catalog entry's "terms"); CodeQL is the case.

The words of the unit part are mcp_terms.py's; the end-to-end part is ./sandbox-ai with Podman faked, as
test_mcp_build.py (the same host, the same catalog checkout, a codeql entry with terms in it)."""
import json
import os
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_mcp_build as TB  # noqa: E402
from test_mcp_build import BuildHost, git_catalog, load, on_terminal, server_files  # noqa: E402

terms_module = load("sandbox_mcp_terms_test", "mcp_terms.py")
T = terms_module

TERMS = {"build_only": True, "name": "GitHub CodeQL Terms and Conditions",
         "url": "https://github.com/github/codeql-cli-binaries/blob/main/LICENSE.md",
         "file": "servers/codeql/LICENSES/GitHub-CodeQL-Terms-and-Conditions.txt",
         "summary": "CodeQL may be used only for academic research, demonstrations and the analysis of open source "
                    "code; any other code needs a paid GitHub Advanced Security licence. Never share the build.",
         "accept_env": "CODEQL_TERMS_ACCEPTED", "accept_value": "1"}
CODEQL = {"id": "mcp:codeql", "name": "codeql", "title": "CodeQL (GitHub): build it yourself", "kind": "oci",
          "image": "ghcr.io/c0decave/sandbox-ai-mcp-codeql", "tag": "latest", "network": "none",
          "env": [{"name": "CODEQL_TERMS_ACCEPTED", "description": "say 1", "secret": False, "required": True}],
          "mounts": [{"target": "/work", "description": "the project", "required": True}],
          "repository": "https://github.com/c0decave/sandbox-ai-mcp/tree/main/servers/codeql", "terms": TERMS}


@pytest.fixture(autouse=True)
def config(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))


# --- the terms of an entry ----------------------------------------------------------------------------------------

def test_an_entry_without_terms_has_none_and_malformed_terms_are_refused_not_ignored():
    assert T.checked({"name": "time"}) is None
    found = T.checked(CODEQL)
    assert found["build_only"] is True and found["accept_env"] == "CODEQL_TERMS_ACCEPTED"
    assert len(found["summary_sha256"]) == 64
    for broken in ({"terms": "yes"}, {"terms": {**TERMS, "url": "http://insecure.example/x"}},
                   {"terms": {**TERMS, "summary": ""}}, {"terms": {**TERMS, "accept_env": "lower case"}},
                   {"terms": {**TERMS, "accept_value": "a b"}}, {"terms": {k: v for k, v in TERMS.items() if k != "name"}}):
        with pytest.raises(ValueError, match="terms"):
            T.checked({"name": "x", **broken})


def test_the_words_of_an_unsigned_catalog_are_one_printable_bounded_line():
    found = T.checked({"name": "x", "terms": {**TERMS, "summary": "a\nb\x1b[31m " + "z" * 5000}})
    assert "\n" not in found["summary"] and "\x1b" not in found["summary"] and len(found["summary"]) == 1500


def test_acceptance_is_kept_once_per_user_in_one_file_with_the_words_it_was_given_for():
    terms = T.checked(CODEQL)
    assert T.accepted(terms) is None and T.read() == {}
    T.record(terms, "codeql", "--accept-terms", now="2026-11-30T10:00:00Z")
    path = T.terms_file()
    assert path.name == "mcp-terms.json" and path.parent.name == "sandbox-ai"
    assert oct(path.stat().st_mode & 0o777) == "0o600"
    kept = T.accepted(terms)
    assert kept["servers"] == ["codeql"] and kept["accepted_at"] == "2026-11-30T10:00:00Z"
    T.record(terms, "codeql2", "asked")
    assert T.accepted(terms)["servers"] == ["codeql", "codeql2"] and T.accepted(terms)["how"] == "asked"
    # a catalog that changes the words asks again - what you accepted is what you saw
    changed = T.checked({**CODEQL, "terms": {**TERMS, "summary": TERMS["summary"] + " And more."}})
    assert T.accepted(changed) is None
    # (and what was kept is not touched by reading it for other words)
    assert T.accepted(terms) is not None


def test_a_file_that_cannot_be_kept_says_so_and_holds_for_the_command(tmp_path, monkeypatch):
    terms = T.checked(CODEQL)
    blocked = tmp_path / "blocked"
    blocked.write_text("a file where the config folder should be")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(blocked))
    said = []
    assert T.gate(terms, "codeql", accept=True, out=said.append) == "--accept-terms"
    assert any("could not be kept" in line and "asked again next time" in line for line in said)
    assert T.accepted(terms) is None


def test_the_gate_takes_a_flag_the_variable_a_yes_or_an_earlier_acceptance_and_nothing_else():
    terms = T.checked(CODEQL)
    said = []
    with pytest.raises(ValueError) as refused:
        T.gate(terms, "codeql", out=said.append)
    text = str(refused.value)
    for must in ("--accept-terms", "CODEQL_TERMS_ACCEPTED=1", T.terms_file().name, TERMS["url"], "terminal"):
        assert must in text, must
    assert T.accepted(terms) is None
    # a variable with another value is no acceptance
    with pytest.raises(ValueError):
        T.gate(terms, "codeql", env=["CODEQL_TERMS_ACCEPTED=0"])
    asked = []
    with pytest.raises(ValueError):
        T.gate(terms, "codeql", confirm=lambda words: asked.append(words) and False)
    assert TERMS["summary"] in asked[0] and TERMS["url"] in asked[0] and T.accepted(terms) is None
    assert T.gate(terms, "codeql", confirm=lambda words: True) == "asked" and T.accepted(terms)
    assert T.gate(terms, "codeql") == "earlier"  # (kept: not asked again, whatever the flags)
    T.terms_file().unlink()
    assert T.gate(terms, "codeql", env=["CODEQL_TERMS_ACCEPTED=1"]) == "--env"
    T.terms_file().unlink()
    assert T.gate(terms, "codeql", accept=True) == "--accept-terms"


def test_the_server_is_given_the_variable_its_terms_name_and_nothing_else_of_that_name():
    terms = T.checked(CODEQL)
    assert T.with_accept(["A=1"], terms) == ["A=1", "CODEQL_TERMS_ACCEPTED=1"]
    assert T.with_accept(["CODEQL_TERMS_ACCEPTED=0", "CODEQL_TERMS_ACCEPTED@SECRET", "B"], terms) == \
        ["B", "CODEQL_TERMS_ACCEPTED=1"]


def test_what_a_listing_says_of_the_terms():
    public = T.public(T.checked(CODEQL))
    assert public["accepted"] is False and public["url"] == TERMS["url"] and public["build_only"] is True
    assert public["kept_in"].endswith("sandbox-ai/mcp-terms.json") and public["summary"] == TERMS["summary"]
    T.record(T.checked(CODEQL), "codeql", "asked")
    assert T.public(T.checked(CODEQL))["accepted"] is True
    assert T.public(None) is None


def test_no_terminal_is_no_yes(monkeypatch):
    monkeypatch.setattr(sys.stdin, "isatty", lambda: False, raising=False)
    assert T.terminal_question("the terms") is False


# --- end to end: mcp add --build through ./sandbox-ai ------------------------------------------------------------------

@pytest.fixture
def host(tmp_path):
    made = BuildHost(tmp_path / "h")
    files = {**server_files(), **server_files("codeql", ("terms", "create_database"))}
    made.commit = git_catalog(made.catalogs / "sandbox-ai-mcp", [TB.JADX, CODEQL], files)
    (made.catalogs / "axross-mcp-hub").mkdir()
    (made.catalogs / "axross-mcp-hub" / "catalog.json").write_bytes(TB.catalog_bytes())
    made.catalog = str(made.catalogs / "sandbox-ai-mcp" / "catalog.json")
    made.env["SANDBOX_AI_LOCAL_CATALOGS"] = str(made.catalogs)
    made.accepted_file = made.home / ".config/sandbox-ai/mcp-terms.json"
    return made


def add(host, *extra, plan=False):
    return host.run("mcp", "add", "codeql", "--build", "--unsigned", "--catalog", host.catalog, "--mount",
                    f"/work={host.apps}", *extra)


def plan_of(host):
    done = host.run("mcp", "add", "codeql", "--build-plan", "--unsigned", "--catalog", host.catalog, "--mount",
                    f"/work={host.apps}")
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def test_the_plan_carries_the_terms_and_whether_they_are_accepted_and_builds_nothing(host):
    plan = plan_of(host)
    assert plan["terms"]["accepted"] is False and plan["terms"]["url"] == TERMS["url"]
    assert plan["terms"]["summary"] == TERMS["summary"] and plan["terms"]["accept_env"] == "CODEQL_TERMS_ACCEPTED"
    assert plan["terms"]["kept_in"] == str(host.accepted_file)
    assert host.build_calls() == [] and not host.accepted_file.exists()


def test_the_catalog_listing_says_the_terms_for_the_pages(host):
    listed = json.loads(host.run("mcp", "catalog", "--json", "--catalog", host.catalog).stdout)["entries"]
    (row,) = [row for row in listed if row["name"] == "codeql"]
    assert row["published"] is False and row["terms"]["name"] == TERMS["name"] and row["terms"]["accepted"] is False
    assert [row["terms"] for row in listed if row["name"] == "jadx"] == [None]


def test_without_acceptance_the_cli_refuses_naming_the_flag_and_the_variable_and_builds_nothing(host):
    done = add(host, "--yes")
    text = " ".join(done.stderr.split())
    assert done.returncode == 1 and "its license terms are not accepted" in text
    assert "--accept-terms" in text and "--env CODEQL_TERMS_ACCEPTED=1" in text and TERMS["url"] in text
    assert "codeql" not in host.definitions() and host.build_calls() == [] and not host.accepted_file.exists()


def test_accept_terms_builds_adds_the_variable_and_keeps_the_acceptance_for_the_user(host):
    plan = plan_of(host)
    done = add(host, "--yes", "--accept-terms", "--commit", plan["commit"], "--source-sha256", plan["archive_sha256"])
    assert done.returncode == 0, done.stderr
    assert "your acceptance of the GitHub CodeQL Terms and Conditions is kept in" in done.stdout + done.stderr
    definition = host.definitions()["codeql"]
    assert definition["env_values"] == {"CODEQL_TERMS_ACCEPTED": "1"}, definition
    kept = json.loads(host.accepted_file.read_text())["accepted"][TERMS["url"]]
    assert kept["servers"] == ["codeql"] and kept["how"] == "--accept-terms"
    assert oct(host.accepted_file.stat().st_mode & 0o777) == "0o600"
    # once per user, not per start and not per server: another one of these terms builds without a word of it
    assert plan_of(host)["terms"]["accepted"] is True
    done = add(host, "--yes", "--as", "codeql-two", "--commit", plan["commit"], "--source-sha256",
               plan["archive_sha256"])
    assert done.returncode == 0, done.stderr
    assert "codeql-two" in host.definitions()
    assert json.loads(host.accepted_file.read_text())["accepted"][TERMS["url"]]["servers"] == ["codeql"]  # (kept)


def test_the_servers_own_variable_given_by_you_is_the_same_acceptance(host):
    plan = plan_of(host)
    done = add(host, "--yes", "--env", "CODEQL_TERMS_ACCEPTED=1", "--commit", plan["commit"], "--source-sha256",
               plan["archive_sha256"])
    assert done.returncode == 0, done.stderr
    assert json.loads(host.accepted_file.read_text())["accepted"][TERMS["url"]]["how"] == "--env"


def test_on_a_terminal_the_terms_are_shown_and_asked_no_is_the_answer_that_builds_nothing(host):
    plan = plan_of(host)
    argv = ("mcp", "add", "codeql", "--build", "--unsigned", "--catalog", host.catalog, "--mount",
            f"/work={host.apps}", "--yes", "--commit", plan["commit"], "--source-sha256", plan["archive_sha256"])
    import pty
    import select
    import subprocess
    import time

    def ask(answer):
        controller, terminal = pty.openpty()
        process = subprocess.Popen(host.command(*argv), cwd=host.workspace, env=host.env, stdin=terminal,
                                   stdout=terminal, stderr=terminal, close_fds=True)
        os.close(terminal)
        said, sent, deadline = b"", False, time.monotonic() + 120
        while time.monotonic() < deadline:
            ready, _, _ = select.select([controller], [], [], 0.2)
            if ready:
                try:
                    more = os.read(controller, 65536)
                except OSError:
                    break
                if not more:
                    break
                said += more
                if not sent and b"accept these terms? [y/N]" in said:
                    os.write(controller, answer + b"\n")
                    sent = True
            elif process.poll() is not None:
                break
        process.wait(timeout=60)
        os.close(controller)
        return process.returncode, " ".join(said.decode(errors="replace").split())
    status, said = ask(b"n")
    assert status == 1 and TERMS["summary"] in said and TERMS["url"] in said and "not accepted" in said
    assert host.build_calls() == [] and not host.accepted_file.exists()
    status, said = ask(b"y")
    assert status == 0, said
    assert "codeql" in host.definitions() and json.loads(host.accepted_file.read_text())["accepted"][TERMS["url"]]["how"] == "asked"


def test_a_start_that_offers_the_build_on_a_terminal_shows_the_terms_before_it_builds(host, monkeypatch):
    """mcp_build_offers (a start names a server nobody built yet): the terms are the first question, a no builds nothing."""
    s = load("agent_sandbox_mcp_terms_test", "agent_sandbox.py")
    mcp = s.load_mcp_module()
    entry = {**CODEQL, "_catalog": "/x/catalog.json", "_signature": {"state": "good", "signer": "SHA256:k"}}
    monkeypatch.setattr(mcp, "catalog_entries", lambda sources=None, fetch=None: ([("mcp", entry)], []))
    seen = []

    def build_and_add(name, options, **kwargs):
        seen.append(kwargs)
        if not kwargs["confirm_terms"]("the terms of codeql"):
            raise ValueError("codeql is not added: its license terms are not accepted.")
        return {}
    monkeypatch.setattr(mcp.build_module(), "build_and_add", build_and_add)
    from types import SimpleNamespace
    a = SimpleNamespace(dry_run=False, podman_url=None, mcp_mount=[], mode="medium", project_document=None)
    monkeypatch.setattr(s.MODES, "widening", lambda l, a, mode: [])
    asked = []
    added, hints = s.mcp_build_offers(a, mcp, ["codeql"], ask=lambda text: asked.append(text) or False)
    assert added == [] and any("terms" in text for text in asked) and "not accepted" in hints[0]
    asked.clear()
    assert s.mcp_build_offers(a, mcp, ["codeql"], ask=lambda text: asked.append(text) or True) == (["codeql"], [])


def test_the_fix_for_a_missing_codeql_is_a_license_question_of_its_own_never_taken_by_fix_all(host, monkeypatch):
    """fixes.py: a fix with terms is asked alone (No first), its command carries --accept-terms, high and paranoid
    never offer it; once accepted it is the plain build."""
    s = load("agent_sandbox_mcp_terms_fix_test", "agent_sandbox.py")
    mcp = s.load_mcp_module()
    entry = {**CODEQL, "_catalog": "/x/catalog.json", "_signature": {"state": "good", "signer": "SHA256:k"}}
    monkeypatch.setattr(mcp, "catalog_entries", lambda sources=None, fetch=None: ([("mcp", entry)], []))
    from types import SimpleNamespace
    a = SimpleNamespace(dry_run=False, podman_url=None, mcp_mount=[], mode="medium", project_document=None)
    monkeypatch.setattr(s.MODES, "widening", lambda l, a, mode: [])
    (fix,) = s.mcp_fixes(a, mcp, ["codeql"])
    assert fix["terms"] and fix["choice"] == "license:mcp:codeql" and "--accept-terms" in fix["commands"][0]
    assert TERMS["url"] in fix["security"] and TERMS["summary"] in fix["security"]
    assert "--build" in fix["commands"][0]
    judged = s.FIXES.judge([fix], "high")
    assert judged[0]["verdict"] == "refused"
    mcp.terms_module().record(mcp.terms_module().checked(entry), "codeql", "asked")
    (plain,) = s.mcp_fixes(a, mcp, ["codeql"])
    assert not plain["terms"] and not plain["choice"] and "--accept-terms" not in plain["commands"][0]
