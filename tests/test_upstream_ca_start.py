"""--upstream-ca HOST=FILE at a start (the feature matrix's fixture `m`: a whole start through main()), and --decide
untrusted-certs@HOST: the option and its short form, the project file, your defaults' "upstream_ca", what the proxy is given
(proxy.json "upstream_ca": the certificates, never the file's path, a key in the file never read on), what the start refuses
(a bad HOST=FILE, no proxy, a file that is none), and the note of what an allow opens."""
import json
import os
from pathlib import Path
import shutil
import subprocess

import pytest

import test_feature_matrix as fm
from test_feature_matrix import m  # noqa: F401  (fixture)

s = fm.s
rt = s.RUNTIME
pytestmark = pytest.mark.skipif(not shutil.which("openssl"), reason="needs openssl")
KEY_BEGIN = "-----BEGIN " + "PRIVATE KEY-----"  # (a stand-in: not written out as one)


def ca_file(directory, name="ca.pem"):
    directory.mkdir(parents=True, exist_ok=True)
    subprocess.run(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes", "-keyout",
                    str(directory / "key"), "-out", str(directory / name), "-days", "3", "-subj", "/CN=Start test CA"],
                   check=True, capture_output=True)
    return directory / name


def defaults_file(content):
    path = Path(os.environ["HOME"]) / ".config/sandbox-ai/defaults.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"version": 1, **content}))
    path.chmod(0o600)
    return path


def test_a_start_without_a_ca_gives_the_proxy_none(m):
    assert "upstream_ca" not in m.run().proxy


def test_the_option_reaches_the_proxy_as_certificates_not_as_a_path(m, tmp_path):
    ca = ca_file(tmp_path / "pki")
    ca.write_text(ca.read_text() + f"{KEY_BEGIN}\nSECRET\n-----END PRIVATE KEY-----\n")
    run = m.run("--upstream-ca", f"Grid.Example.org={ca}", "-ux", f"*.corp.example={ca}")
    assert sorted(run.proxy["upstream_ca"]) == ["*.corp.example", "grid.example.org"]
    pem = run.proxy["upstream_ca"]["grid.example.org"]
    assert pem == rt.read_upstream_ca(ca) and "SECRET" not in pem and str(ca) not in json.dumps(run.proxy)
    assert "PRIVATE KEY" not in json.dumps(run.proxy["upstream_ca"])


def test_the_later_of_one_host_wins_and_your_defaults_are_the_base(m, tmp_path):
    one, two = ca_file(tmp_path / "one"), ca_file(tmp_path / "two")
    defaults_file({"upstream_ca": {"a.example.org": str(one), "b.example.org": str(one)}})
    run = m.run("--upstream-ca", f"b.example.org={two}")
    assert sorted(run.proxy["upstream_ca"]) == ["a.example.org", "b.example.org"]
    assert run.proxy["upstream_ca"]["a.example.org"] == rt.read_upstream_ca(one)
    assert run.proxy["upstream_ca"]["b.example.org"] == rt.read_upstream_ca(two)
    found, origins = s.upstream_ca_given(s.parse_args(["claude", "--no-config"]), {"upstream_ca": {"a.example.org": str(one)}})
    assert origins == {"a.example.org": "your defaults (upstream_ca)"}


def test_the_project_file_may_hold_it(m, tmp_path):
    ca = ca_file(tmp_path / "pki")
    run = m.run("--upstream-ca", f"grid.example.org={ca}", "--no-inspect", "other.example.org")
    assert "grid.example.org" in run.proxy["upstream_ca"] and run.proxy["no_inspect"] == ["other.example.org"]


def test_what_is_none_is_refused(m, tmp_path, capsys):
    ca = ca_file(tmp_path / "pki")
    for bad, why in (("grid.example.org", "HOST=FILE"), (f"={ca}", "expects a host name"), (f"bad host={ca}", "expects a host name"),
                     (f"grid.example.org={tmp_path / 'missing.pem'}", "is not a file")):
        with pytest.raises((SystemExit, ValueError)) as raised:
            m.run("--upstream-ca", bad)
        assert why in capsys.readouterr().err + str(raised.value), bad
    (tmp_path / "text.pem").write_text("nothing here\n")
    with pytest.raises((SystemExit, ValueError)):
        m.run("--upstream-ca", f"grid.example.org={tmp_path / 'text.pem'}")
    with pytest.raises((SystemExit, ValueError)):
        m.run("--no-proxy", "--upstream-ca", f"grid.example.org={ca}")


def test_the_defaults_key_is_checked(m, tmp_path):
    ca = ca_file(tmp_path / "pki")
    assert "upstream_ca" in s.DEFAULTS_KEYS
    for bad in ({"upstream_ca": "x"}, {"upstream_ca": {"grid.example.org": "relative.pem"}},
                {"upstream_ca": {"bad host": str(ca)}}, {"upstream_ca": {"grid.example.org": 3}}):
        defaults_file(bad)
        with pytest.raises((SystemExit, ValueError)):
            m.run()
    defaults_file({"upstream_ca": {"grid.example.org": str(ca)}})
    assert "grid.example.org" in m.run().proxy["upstream_ca"]


def test_the_decision_reaches_the_proxy_and_says_what_an_allow_opens(m):
    run = m.run("--decide", "untrusted-certs@grid-test.oti.run=allow", "--decide", "untrusted-certs=ask")
    assert run.proxy["decide"] == {"untrusted-certs@grid-test.oti.run": "allow", "untrusted-certs": "ask"}
    plan = m.plan("--decide", "untrusted-certs@grid-test.oti.run=allow")["decide"]
    assert plan["settings"] == {"untrusted-certs@grid-test.oti.run": "allow"}
    assert any("certificate of the session CA" in note and "untrusted-certs@grid-test.oti.run=allow" in note
               for note in plan["notes"])


def test_the_proxy_is_given_the_names_net_allow_holds_a_host_to(m):
    assert "github.com" in m.run().proxy["ssh"]["public_names"]


def test_the_ca_file_is_a_host_source_the_agent_must_not_write(m, tmp_path):
    """A CA file in a folder the agent can write would let it choose the CA its host's certificate is checked against (and a
    relative path in a project file would be read from wherever the launcher starts, often the workspace)."""
    ca = ca_file(tmp_path / "pki")
    defaults = ca_file(tmp_path / "defaults-pki", "d.pem")
    defaults_file({"upstream_ca": {"b.example.org": str(defaults)}})
    a = s.parse_args(["claude", "--no-config", "--upstream-ca", f"grid.example.org={ca}"])
    a.upstream_ca_default_doc = {"upstream_ca": {"b.example.org": str(defaults)}}
    listed = [(str(path), label) for path, label in s.host_sources(a) if label == "--upstream-ca"]
    assert sorted(listed) == sorted([(str(ca), "--upstream-ca"), (str(defaults), "--upstream-ca")])
    assert s.relative_paths(["--upstream-ca", "grid.example.org=ca.pem"]) == ["--upstream-ca grid.example.org=ca.pem"]
    assert s.relative_paths(["--upstream-ca=grid.example.org=ca.pem"]) == ["--upstream-ca grid.example.org=ca.pem"]
    assert s.relative_paths(["--upstream-ca", f"grid.example.org={ca}"]) == []
