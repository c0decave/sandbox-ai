"""`sandbox-ai net allow RUN --no-inspect HOST` and `--upstream-ca HOST=FILE` on a running sandbox (no restart), and their
revokes: the CLI -> the supervisor's control socket -> the allow file the proxy reads anew -> the next connection. The
supervisor is a real control_server thread (tests/test_net.py), the proxy and the servers are real (tests/test_proxy.py)."""
import json
from pathlib import Path
import ssl
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_net import net, no_login_runtime, rt, run_net, sandbox  # noqa: E402,F401 - the net tests' harness
from test_upstream_certificates import Authority, get, make_proxy, untrusted_server, world  # noqa: E402,F401


KEY_BEGIN = "-----BEGIN " + "PRIVATE KEY-----"  # (a stand-in: not written out as one)


def tls_of(sandbox):
    if not sandbox["allow"].exists():
        return None  # (nothing was ever written: nothing changed)
    return json.loads(sandbox["allow"].read_text()).get("tls")


def test_no_inspect_given_and_taken_back_during_the_run(sandbox, capsys):
    status, lines = run_net(["allow", "--no-inspect", "Internal.Example", "--no-inspect", "*.corp.example"])
    assert status == 0, lines
    assert tls_of(sandbox) == {"no_inspect": ["internal.example", "*.corp.example"], "upstream_ca": {}}
    assert any("internal.example: its TLS passes unopened" in line for line in lines)
    status, lines = run_net(["show", "--json"])
    assert json.loads("\n".join(lines))["tls"]["no_inspect"] == ["internal.example", "*.corp.example"]
    status, lines = run_net(["revoke", "--no-inspect", "internal.example"])
    assert status == 0, lines
    assert tls_of(sandbox)["no_inspect"] == ["*.corp.example"]
    status, _ = run_net(["revoke", "--no-inspect", "never-given.example"])
    assert status == 1
    assert "was not given during this run" in capsys.readouterr().err
    run_net(["revoke", "--no-inspect", "*.corp.example"])
    assert tls_of(sandbox) is None  # nothing left: the allow file carries none


def test_no_inspect_takes_the_hosts_a_start_takes(sandbox, capsys):
    status, _ = run_net(["allow", "--no-inspect", "bad/host"])
    assert status == 1 and "expects a host name" in capsys.readouterr().err


def test_no_inspect_is_held_to_the_start_s_checks(sandbox, capsys):
    """A public Git host with the privacy check on, a host with a key, a host the rules name: refused, nothing changes."""
    config = {"push_check": True, "ssh": {"public_names": ["github.com"]}, "api_keys": [{"host": "api.keyed.example"}],
              "rules": [{"name": "--rules x", "defaults": {"http": "allow"}, "http": [
                  {"id": "r", "host": ["api.ruled.example"], "methods": ["GET"], "path": "/**", "decision": "allow"}]}]}
    rules = rt.RunRules(config, None, [])
    sandbox["network"].tls_check = lambda hosts: (_ for _ in ()).throw(ValueError(rules.no_inspect_refusal(hosts))) \
        if rules.no_inspect_refusal(hosts) else None
    for host, why in (("github.com", "pass unchecked"), ("*.github.com", "pass unchecked"),
                      ("api.keyed.example", "key or a Git login"), ("api.ruled.example", "HTTP rules")):
        status, _ = run_net(["allow", "--no-inspect", host])
        assert status == 1 and why in capsys.readouterr().err
    assert tls_of(sandbox) is None
    status, _ = run_net(["allow", "--no-inspect", "free.example"])
    assert status == 0 and tls_of(sandbox)["no_inspect"] == ["free.example"]
    assert rules.no_inspect_refusal(["free.example"]) is None
    config["push_check"] = False
    assert rt.RunRules(config, None, []).no_inspect_refusal(["github.com"]) is None  # (the privacy check off: as at the start)


def test_no_inspect_of_a_package_registry_is_said_not_refused(sandbox, capsys):
    """Review 3 of the package guard, B6: as the start says it of its own --no-inspect (package_guard_notes) - the
    human's to decide, so it is done, and the command says that the guard no longer sees that registry."""
    rules = rt.RunRules({"packages": {}}, None, [])
    sandbox["network"].tls_check = lambda hosts: None if rules.no_inspect_refusal(hosts) is None else 1 / 0
    sandbox["network"].tls_notes = rules.no_inspect_notes
    status, lines = run_net(["allow", "--no-inspect", "Registry.NPMJS.org", "--no-inspect", "free.example"])
    assert status == 0, lines
    assert tls_of(sandbox)["no_inspect"] == ["registry.npmjs.org", "free.example"]
    said = [line for line in lines if "package guard" in line]
    assert said == ["note: the package guard does not see downloads from registry.npmjs.org: its TLS passes unopened "
                    "(--no-inspect)"], lines
    # taking it back, and a host that is no registry, say nothing of the guard
    status, lines = run_net(["revoke", "--no-inspect", "registry.npmjs.org"])
    assert status == 0 and not any("package guard" in line for line in lines)
    status, lines = run_net(["allow", "--no-inspect", "other.example"])
    assert status == 0 and not any("package guard" in line for line in lines)
    # a run without the guard (--no-package-guard) has nothing to say
    sandbox["network"].tls_notes = rt.RunRules({}, None, []).no_inspect_notes
    status, lines = run_net(["allow", "--no-inspect", "pypi.org"])
    assert status == 0 and not any("package guard" in line for line in lines)


def test_the_run_s_own_copies_of_the_hosts_follow(sandbox):
    class Holder:
        no_inspect = ["from-start.example"]
    holder = Holder()
    sandbox["network"].tls_start, sandbox["network"].tls_watchers = ["from-start.example"], [holder]
    run_net(["allow", "--no-inspect", "later.example"])
    assert holder.no_inspect == ["from-start.example", "later.example"]
    run_net(["revoke", "--no-inspect", "later.example"])
    assert holder.no_inspect == ["from-start.example"]


def test_upstream_ca_during_the_run(sandbox, tmp_path, capsys):
    ca = Authority(tmp_path / "pki").private_ca()
    status, lines = run_net(["allow", "--upstream-ca", f"Grid.Example={ca}"])
    assert status == 0, lines
    tls = tls_of(sandbox)
    assert list(tls["upstream_ca"]) == ["grid.example"] and tls["upstream_ca"]["grid.example"] == rt.read_upstream_ca(ca)
    assert any("grid.example: its certificate is checked against" in line for line in lines)
    status, lines = run_net(["show"])
    assert any("CA of yours checked for: grid.example" in line for line in lines)
    status, lines = run_net(["revoke", "--upstream-ca", "grid.example"])
    assert status == 0 and tls_of(sandbox) is None
    for bad, why in ((f"nohost", "HOST=FILE"), (f"x.example={tmp_path / 'missing.pem'}", "is not a file"),
                     (f"x.example={tmp_path}", "is not a file")):
        status, _ = run_net(["allow", "--upstream-ca", bad])
        assert status == 1 and why in capsys.readouterr().err
    key_only = tmp_path / "key.pem"
    key_only.write_text(f"{KEY_BEGIN}\nAAAA\n-----END PRIVATE KEY-----\n")
    status, _ = run_net(["allow", "--upstream-ca", f"x.example={key_only}"])
    assert status == 1 and "holds no CA certificate" in capsys.readouterr().err  # (a key is never read on)
    assert tls_of(sandbox) is None


def test_only_the_certificates_of_a_file_are_kept(tmp_path):
    ca = Authority(tmp_path / "pki").private_ca()
    mixed = tmp_path / "mixed.pem"
    mixed.write_text("junk\n" + ca.read_text() + f"{KEY_BEGIN}\nSECRET\n-----END PRIVATE KEY-----\n")
    kept = rt.read_upstream_ca(mixed)
    assert "PRIVATE KEY" not in kept and "SECRET" not in kept and kept.count("BEGIN CERTIFICATE") == 1


def test_a_ca_given_during_the_run_verifies_the_next_connection_and_taking_it_back_ends_that(sandbox, world):
    """The whole way: net allow --upstream-ca -> the control socket -> the allow file -> the proxy's next TLS handshake."""
    port = untrusted_server(world, "private-ca")
    ca = world["authority"].directory / "ca.pem"
    sandbox["network"].base["loopback"] = [port]
    proxy = make_proxy(world, port, {"allow_file": str(sandbox["allow"])})
    try:
        with pytest.raises(ssl.SSLCertVerificationError):  # (the allow file has no CA yet: mirrored)
            get(proxy.port, world["ca"])
        status, lines = run_net(["allow", "--upstream-ca", f"example.test={ca}"])
        assert status == 0, lines
        assert get(proxy.port, world["ca"])[0].startswith(b"HTTP/1.1 200")  # verified for real: the session CA is shown
        status, lines = run_net(["revoke", "--upstream-ca", "example.test"])
        assert status == 0, lines
        with pytest.raises(ssl.SSLCertVerificationError):
            get(proxy.port, world["ca"])
    finally:
        proxy.close()


def test_keep_writes_the_options_into_the_project_file(sandbox, tmp_path, monkeypatch):
    """--keep: the later starts read them (the CA's path made absolute)."""
    args = net.parser().parse_args(["allow", "--no-inspect", "A.Example", "--upstream-ca", "b.example=ca.pem"])
    tokens = net.kept_options(args, [])
    assert tokens[:2] == ["--no-inspect", "a.example"] and tokens[2] == "--upstream-ca"
    assert tokens[3] == f"b.example={Path('ca.pem').resolve()}"


def test_show_keep_says_what_it_does_not_keep_of_the_tls_settings(sandbox):
    """`net show --keep` lists what a run was given for the project's file; the TLS settings are no kind of that list (the app and
    keep.py name the kinds): said in a note, with the command that keeps them."""
    run_net(["allow", "--no-inspect", "a.example.org"])
    record = {**json.loads((sandbox["run"] / "run.json").read_text()), "directory": str(sandbox["run"])}
    items, notes = net.run_items(record, net.ask(record["directory"], {"op": "show"}))
    assert not [item for item in items if "a.example.org" in str(item["value"])]
    assert any("a.example.org" in note and "net allow --no-inspect HOST --keep" in note for note in notes)
