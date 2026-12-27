"""Happy/sad/edge contracts of the functions the fixes of the package guard's bypass review added (review 3 of
2026-12-26, B1-B10; the manifest test of tests/test_agent_sandbox_contracts.py finds them in this file too). Same
module objects as there: `s` the launcher, `rt` the runtime with its parts. The behaviour through the proxy:
tests/test_package_guard_bypass.py."""
import base64
import hashlib
import json
import sys
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_agent_sandbox_contracts import rt, s, scenario  # noqa: E402,F401


# --- B1: which package an archive of GitHub is (runtime_21) -------------------------------------------------------------

def test_package_composer_name(scenario):
    if scenario == "happy":  # the file itself, normalised as Packagist names packages
        assert rt.package_composer_name(b'{"name": "Monolog/Monolog", "type": "library"}') == "monolog/monolog"
    elif scenario == "sad":  # no composer.json, or one that names no package
        for data in (b"", b"<html>", b"[]", b'{"type": "project"}', b'{"name": "no-vendor"}', b'{"name": 7}'):
            assert rt.package_composer_name(data) is None
    else:  # GitHub's JSON answer that holds the file in base64 (the file name there is no package's)
        wrapped = {"type": "file", "encoding": "base64", "name": "composer.json",
                   "content": base64.b64encode(b'{"name": "evil/pkg"}').decode()}
        assert rt.package_composer_name(json.dumps(wrapped).encode()) == "evil/pkg"
        assert rt.package_composer_name(json.dumps({**wrapped, "content": "%%%"}).encode()) is None


# --- B5, B6: one table of the registries' hosts, one text for a registry that passes unopened (runtime_21) -------------

def test_package_registry_hosts(scenario):
    if scenario == "happy":  # the registries with their other names, and the mirrors
        hosts = rt.package_registry_hosts()
        assert hosts["registry.npmjs.org"] == hosts["registry.npmjs.com"] == "npm"
        assert hosts["fastly-static.crates.io"] == "crates" and hosts["goproxy.io"] == "go"
        assert hosts["maven-central-eu.storage-download.googleapis.com"] == "maven"
    elif scenario == "sad":  # what is no registry of a run is left out
        assert rt.package_registry_hosts({"x.example": "cobol", 7: "npm"}) == rt.package_registry_hosts()
        assert rt.package_registry_hosts("nexus.example=npm") == rt.package_registry_hosts()
    else:  # a registry of your own, by its host; what the guard knows stays what it is
        hosts = rt.package_registry_hosts({"Nexus.Corp.example/repository/npm-all": "npm", "pypi.org": "npm"})
        assert hosts["nexus.corp.example"] == "npm" and hosts["pypi.org"] == "pypi"


def test_package_unseen_note(scenario):
    hosts = {"registry.npmjs.org": "npm", "files.pythonhosted.org": "pypi", "pypi.org": "pypi"}
    if scenario == "happy":
        assert rt.package_unseen_note(hosts, ["registry.npmjs.org"]) == \
            "the package guard does not see downloads from registry.npmjs.org: its TLS passes unopened (--no-inspect)"
    elif scenario == "sad":  # no registry among them: nothing to say
        assert rt.package_unseen_note(hosts, ["api.example.org"]) is None and rt.package_unseen_note(hosts, []) is None
    else:  # a wildcard names every registry below it, each once and in order; case does not matter
        assert "files.pythonhosted.org:" in rt.package_unseen_note(hosts, ["*.PythonHosted.org"])
        assert "from files.pythonhosted.org, pypi.org, registry.npmjs.org:" in \
            rt.package_unseen_note(hosts, ["*.org", "pypi.org"])


# --- B10: what the start found of the copy, for the proxy (launcher_06) ---------------------------------------------------

def test_package_guard_copy_state(scenario, tmp_path, monkeypatch):
    fake = types.SimpleNamespace(MANIFEST="osv-malicious.json", MANIFEST_LIMIT=1 << 20, mount_dir=lambda: tmp_path,
                                 status=lambda: {"problem": None})
    monkeypatch.setattr(s, "load_packages_module", lambda: fake)
    (tmp_path / "osv-malicious.json").write_bytes(b'{"format": 2}')
    digest = hashlib.sha256(b'{"format": 2}').hexdigest()
    if scenario == "happy":
        assert s.package_guard_copy_state() == {"copy": {"manifest_sha256": digest}}
    elif scenario == "sad":  # no copy on this machine: nothing to tell
        fake.mount_dir = lambda: None
        assert s.package_guard_copy_state() == {}
    else:  # a damaged copy: status's own words go along, printable and short
        fake.status = lambda: {"problem": "damaged: npm.list is not the list that was synced\x1b[31m" + "x" * 900}
        told = s.package_guard_copy_state()["copy"]
        assert told["manifest_sha256"] == digest and told["problem"].startswith("damaged: npm.list")
        assert "\x1b" not in told["problem"] and len(told["problem"]) <= 300
