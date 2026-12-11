"""Review 3 of the test actions (2026-12-10): the administrator's policy and the live commands. forbid_decide holds back
loosening and never tightening; a policy that cannot be read fails closed for loosening only (a stricter value is always
the human's), and what the app is told to grey out is exactly what the command refuses."""
import json
import os
import stat

import pytest

from test_decide_approvals import ap, command, net, rt, sandbox  # noqa: F401  (fixtures)

RUN = "codex-1234abcd"


@pytest.fixture
def policy(tmp_path, monkeypatch):
    """A policy file the launcher reads (root's, 0644), written by the test: policy(forbid_decide=[...])."""
    path = tmp_path / "policy-dir" / "policy.json"
    path.parent.mkdir()
    path.parent.chmod(0o755)
    monkeypatch.setattr(ap, "POLICY_FILE", str(path))
    # (the launcher trusts a policy root owns only: the file and its folder report root as their owner, whoever runs
    # the tests - CI runs them as a normal user; the modes stay the real ones)
    real_lstat, real_stat = os.lstat, os.stat

    def as_root(function):
        def call(target, *args, **kwargs):
            info = function(target, *args, **kwargs)
            if isinstance(target, (str, os.PathLike)) and os.fspath(target) in (str(path), str(path.parent)):
                values = list(info)
                values[stat.ST_UID] = 0
                return os.stat_result(values)
            return info
        return call
    monkeypatch.setattr(os, "lstat", as_root(real_lstat))
    monkeypatch.setattr(os, "stat", as_root(real_stat))

    def write(**keys):
        path.write_text(json.dumps({"version": 1, **keys}))
        path.chmod(0o644)
        return path
    write.path = path
    return write


def broken(policy):
    policy(forbid_decide=["sqli"])
    policy.path.chmod(0o666)  # (writable by others: the launcher refuses such a policy: fail closed)


def test_the_policy_forbids_loosening_by_the_command_and_a_stricter_value_stays_the_humans(sandbox, policy):
    policy(forbid_decide=["sqli", "destructive-sql", "exfil"])
    for word in ("sqli@app.example.org=allow", "sqli=report", "destructive-sql=ask", "destructive-sql=block+allow=drop",
                 "exfil@w.example.org=allow-oob", "test-actions=sqli", "test-actions@app.example.org=all"):
        status, out, err = command("kinds", RUN, word)
        assert status == 1 and "the administrator's policy forbids loosening" in err and "(forbid_decide)" in err, (word, err)
    assert rt.read_decisions(sandbox.proxy_run) in (None, {})
    for word in ("sqli@app.example.org=block", "destructive-sql=block", "exfil=deny", "xss=allow", "test-actions=none",
                 "test-actions=xss"):
        status, out, err = command("kinds", RUN, word)
        assert status == 0, (word, err)


def test_a_policy_that_cannot_be_read_holds_back_loosening_and_never_tightening(sandbox, policy):
    broken(policy)
    for word in ("sqli@app.example.org=allow", "xss=report", "destructive-http=ask", "test-actions=all", "relays=allow",
                 "embedded-urls@app.example.org=report"):
        status, out, err = command("kinds", RUN, word)
        assert status == 1 and "policy cannot be read" in err, (word, err)
    assert rt.read_decisions(sandbox.proxy_run) in (None, {})
    for word in ("sqli@app.example.org=block", "destructive-sql=block", "destructive-http=default", "exfil=deny",
                 "relays@r.example.org=deny", "proxy-requests=deny", "test-actions=none"):
        status, out, err = command("kinds", RUN, word)
        assert status == 0, (word, err)


def test_what_the_app_is_told_to_grey_out_is_what_the_command_refuses(sandbox, policy):
    policy(forbid_decide=["sqli", "test-actions"], max_approval_scope="run")
    status, out, err = command("kinds", RUN, "--json")
    assert status == 0, err
    shown = json.loads(out)
    assert shown["forbidden"] == ["sqli", "test-actions"] and shown["max_scope"] == "run"
    broken(policy)
    status, out, err = command("kinds", RUN, "--json")
    assert status == 0, err
    shown = json.loads(out)
    # (unreadable: every kind that can be forbidden is held back for loosening, and answers hold once only)
    assert set(shown["forbidden"]) == set(ap.FORBID_ALL) and shown["max_scope"] == "once" and shown["policy_unreadable"]


def test_what_kinds_keep_writes_is_what_the_next_start_reads(tmp_path, monkeypatch):
    """--keep writes `--decide KEY=VALUE` through the checked path (the trusted project file, one lock); a later start reads
    exactly those decisions - attack values with their rules, test-actions, a lab target's single-label and IPv6 names."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    launcher = net.launcher()
    app = tmp_path / "app"
    app.mkdir()
    path = app / ".sandbox-ai.json"
    path.write_text(json.dumps({"version": 1, "agent": "codex", "options": ["--allow-pypi"]}))
    launcher.trust_config(path)
    record = {"workspace": str(app), "agent": "codex", "run": RUN}
    pairs = [("sqli@juice-shop", "allow+except=destructive-sql"), ("destructive-sql@my_app", "block+allow=update-with-where"),
             ("command-injection@2001:db8::1", "allow+except=destructive-commands"), ("test-actions@app.example.org", "all"),
             ("destructive-http@192.0.2.5", "ask+allow=put,patch"), ("exfil", "allow-oob"), ("proxy-requests@192.0.2.5", "allow")]
    ap.keep_decisions(record, pairs, lambda text: None)
    options = json.loads(path.read_text())["options"]
    assert options[0] == "--allow-pypi" and options[1:] == [word for key, value in pairs for word in ("--decide", f"{key}={value}")]
    started = launcher.parse_args(["codex", *options])
    assert launcher.decide_given(started)[0] == dict(pairs)
    # a stricter value kept later replaces the looser one (a start takes the last of a key)
    ap.keep_decisions(record, [("sqli@juice-shop", "block")], lambda text: None)
    assert launcher.decide_given(launcher.parse_args(["codex", *json.loads(path.read_text())["options"]]))[0][
        "sqli@juice-shop"] == "block"


def test_the_keep_flag_is_refused_before_anything_changes_when_the_policy_forbids(sandbox, policy):
    policy(forbid_decide=["sqli"])
    status, out, err = command("kinds", RUN, "sqli@app.example.org=allow", "xss@app.example.org=allow", "--keep")
    assert status == 1 and "forbids loosening sqli" in err
    assert rt.read_decisions(sandbox.proxy_run) in (None, {})  # (not even the xss that was fine)
