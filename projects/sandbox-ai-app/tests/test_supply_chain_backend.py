"""SandboxAI.supply_chain_check: `sandbox-ai supply-chain check DIR --json` on this machine or a host (host_run, here a
stand-in that answers like the command), its JSON checked and bounded, an older sandbox-ai told as an update. The real
command is not needed: the answers below are its documented format."""
import copy
import json

import pytest

from sandbox_ai_app import backend

SAMPLE = {
    "version": 1, "directory": "/srv/app", "checked": "2026-12-05T10:00:00Z", "online": False,
    "files": ["package-lock.json", "requirements.txt", ".github/workflows/ci.yml"],
    "packages": {"npm": 120, "pypi": 4},
    "findings": [
        {"id": "npm-install-script-esbuild", "severity": "note", "kind": "install-script", "ecosystem": "npm",
         "package": "esbuild", "version": "0.19.0", "file": "package-lock.json", "line": 812,
         "why": "runs a script at install", "fix": "npm ci --ignore-scripts"},
        {"id": "pypi-unpinned-requests", "severity": "warn", "kind": "unpinned", "ecosystem": "pypi",
         "package": "requests", "version": "", "file": "requirements.txt", "line": 3,
         "why": "no version is pinned", "fix": "requests==2.32.3"},
        {"id": "npm-malicious-evil", "severity": "block", "kind": "malicious", "ecosystem": "npm",
         "package": "evil-pkg", "version": "1.0.0", "file": "package-lock.json", "line": 40,
         "why": "on the list of malicious packages", "fix": "remove it"},
        {"id": "SC004", "severity": "warn", "kind": "ci-pipe-to-shell", "ecosystem": "github-actions",
         "package": "", "version": "", "file": ".github/workflows/ci.yml", "line": 12,
         "why": "curl | sh in a step", "fix": "download, check, run"},
        {"id": "SC005", "severity": "note", "kind": "no-lockfile", "ecosystem": "",
         "package": "", "version": None, "file": "", "line": None, "why": "no lockfile", "fix": "npm install"}],
    "summary": {"block": 1, "warn": 2, "note": 2}, "notes": ["offline: no registry was asked"]}


class Runs:
    """host_run of a SandboxAI: records (host, argv, timeout) and answers (status, out, err)."""

    def __init__(self, status=0, out=None, err=""):
        self.answer = (status, json.dumps(SAMPLE) if out is None else out, err)
        self.calls = []

    def __call__(self, host, *args, timeout=120, input=None):
        self.calls.append((host, args, timeout))
        return self.answer


@pytest.fixture
def sai(monkeypatch):
    sai = backend.SandboxAI()
    runs = Runs()
    monkeypatch.setattr(sai, "host_run", runs)
    sai.runs = runs
    return sai


def test_the_check_runs_offline_here_and_gives_the_findings_worst_first(sai):
    found = sai.supply_chain_check("/srv/app")
    assert sai.runs.calls[0][:2] == ("local", ("supply-chain", "check", "/srv/app", "--json", "--fail-on", "never"))
    assert "--online" not in sai.runs.calls[0][1]
    assert [f["severity"] for f in found["findings"]] == ["block", "warn", "warn", "note", "note"]
    assert found["findings"][0]["package"] == "evil-pkg" and found["findings"][0]["line"] == 40
    assert found["summary"] == {"block": 1, "warn": 2, "note": 2} and found["online"] is False
    assert found["packages"] == {"npm": 120, "pypi": 4} and found["files"][0] == "package-lock.json"
    assert found["notes"] == ["offline: no registry was asked"] and found["truncated"] is False
    assert found["findings"][-1]["line"] is None


def test_online_and_a_host_are_passed_on(sai):
    sai.supply_chain_check("/srv/app", online=True, host="ct1")
    host, args, timeout = sai.runs.calls[0]
    assert host == "ct1" and args[-1] == "--online" and timeout > 180


def test_a_finding_at_the_fail_level_still_has_its_answer(sai):
    sai.runs.answer = (1, json.dumps(SAMPLE), "")
    assert sai.supply_chain_check("/srv/app")["summary"]["block"] == 1


def test_an_older_sandbox_ai_is_told_as_an_update(sai):
    sai.runs.answer = (2, "", "sandbox-ai: error: argument command: invalid choice: 'supply-chain' (choose from ...)")
    with pytest.raises(backend.SupplyChainUnavailable) as caught:
        sai.supply_chain_check("/srv/app")
    assert "0.2.71" in str(caught.value) and isinstance(caught.value, ValueError)


def test_an_error_is_its_last_line(sai):
    sai.runs.answer = (2, "", "supply-chain: not a folder: /nope\nmore")
    with pytest.raises(ValueError, match="more"):
        sai.supply_chain_check("/nope")
    sai.runs.answer = (255, "", "")
    with pytest.raises(ValueError, match="255"):
        sai.supply_chain_check("/srv/app")


def test_a_project_is_an_absolute_line(sai):
    for bad in ("", "relative/dir", "-x", "/a\nb", None, 5):
        with pytest.raises(ValueError):
            sai.supply_chain_check(bad)
    assert sai.runs.calls == []


@pytest.mark.parametrize("text", ["", "not json", "[]", "{}", json.dumps({**SAMPLE, "findings": "no"}),
                                  json.dumps({**SAMPLE, "version": 2}), json.dumps({**SAMPLE, "version": True}),
                                  json.dumps({**SAMPLE, "version": None})])
def test_an_answer_that_is_not_the_format_is_refused(text):
    with pytest.raises(ValueError):
        backend.parse_supply_chain(text)


def test_the_answer_is_checked_field_by_field():
    odd = copy.deepcopy(SAMPLE)
    odd["findings"] = ["x", 5, None, {"severity": "catastrophic", "package": ["a"], "line": True, "why": 7},
                       {"severity": "block", "package": "p" * 5000, "line": -4, "fix": "f" * 5000, "file": {"a": 1}},
                       {"severity": "warn", "line": 3.5}]
    odd["summary"] = {"block": "many", "warn": True, "note": -1}
    odd["files"] = ["a", 5, None]
    odd["packages"] = {"npm": "x", "pypi": 4, "go": True, "crates": -1}
    odd["notes"] = ["n", {"x": 1}, 3]
    found = backend.parse_supply_chain(json.dumps(odd))
    assert [f["severity"] for f in found["findings"]] == ["block", "warn", "note"], "unknown severity: a note"
    assert all(set(f) == {"id", "severity", "kind", "ecosystem", "package", "version", "file", "line", "why", "fix"}
               for f in found["findings"])
    assert len(found["findings"][0]["package"]) == 300 and len(found["findings"][0]["fix"]) == 2000
    assert found["findings"][0]["line"] is None and found["findings"][0]["file"] == ""
    assert found["findings"][1]["line"] is None, "a fraction is no line"
    assert found["findings"][2]["package"] == "" and found["findings"][2]["why"] == "7"
    assert found["summary"] == {"block": 1, "warn": 1, "note": 1}, "the counts it does not give properly: counted"
    assert found["files"] == ["a"] and found["packages"] == {"pypi": 4} and found["notes"] == ["n"]


def test_the_findings_listed_are_bounded():
    many = copy.deepcopy(SAMPLE)
    many["findings"] = [{"severity": "note", "package": f"p{n}"} for n in range(backend.SUPPLY_CHAIN_FINDINGS + 50)]
    found = backend.parse_supply_chain(json.dumps(many))
    assert len(found["findings"]) == backend.SUPPLY_CHAIN_FINDINGS and found["truncated"] is True
    assert backend.parse_supply_chain(json.dumps(SAMPLE))["truncated"] is False


def test_the_online_question_is_in_both_tables_with_one_reason():
    assert "supply-chain-online" in backend.NEEDS_CONFIRM
    assert backend.needs_confirm("supply-chain-online", {}) and "osv.dev" in backend.NEEDS_CONFIRM["supply-chain-online"]
