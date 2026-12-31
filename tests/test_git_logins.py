"""sandbox-ai git-logins: the list of the proxy's Git logins (servers, users, secret names; never a token)."""
import importlib.util
import json
import os
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("sandbox_ai_git_logins_test", ROOT / "sandbox/git_logins.py")
g = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(g)
TOKEN = "gitea_0123456789abcdef"


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")
    return tmp_path


def run(*argv):
    lines = []
    return g.main(list(argv), out=lines.append), "\n".join(lines)


def test_add_list_check_and_remove(capsys):
    status, text = run("add", "http://localhost:3080/", "--secret", "GITEA", "--user", "alice")
    assert status == 0 and "http://localhost:3080: login alice with the secret GITEA" in text
    assert "sandbox-ai secrets set GITEA" in text  # not kept yet: said
    assert g.path().stat().st_mode & 0o777 == 0o600
    assert run("check")[0] == 1 and "sandbox-ai secrets set GITEA" in run("check")[1]
    assert run("check")[1].splitlines()[1].split()[:3] == ["http://localhost:3080", "GITEA", "missing"]
    g.launcher().load_secret_store_module().store().set("GITEA", TOKEN)
    assert run("check") == (0, "SERVER                 SECRET  STATE\nhttp://localhost:3080  GITEA   ok")
    pairs, notes = g.credentials()
    assert [(c["url"], c["user"], c["loopback"], t) for c, t in pairs] == [("http://localhost:3080", "alice", True, TOKEN)]
    assert notes == [] and TOKEN not in g.path().read_text()  # the list holds the secret's name only
    # The same server again replaces its login; list shows it once.
    run("add", "http://localhost:3080", "--secret", "GITEA2")
    status, text = run("list", "--json")
    assert [e["secret"] for e in json.loads(text)] == ["GITEA2"]
    assert run("remove", "http://localhost:3080")[0] == 0 and run("list")[1].startswith("no Git logins")
    assert run("remove", "http://localhost:3080")[0] == 1
    assert "no login for http://localhost:3080" in capsys.readouterr().err


def test_refusals(capsys, home):
    for argv, text in ((["add", "http://git.example.org", "--secret", "X"], "plain http would send the token"),
                       (["add", "https://git.example.org/path", "--secret", "X"], "without a path"),
                       # (why, and its nearest valid name - asked on a terminal: dead-end round R25)
                       (["add", "https://git.example.org", "--secret", "bad name"], "use bad_name instead"),
                       (["add", "https://git.example.org", "--secret", "X", "--user", "a b"], "--user is letters")):
        assert run(*argv)[0] == 1, argv
        assert text in capsys.readouterr().err, argv
    g.path().parent.mkdir(parents=True, exist_ok=True)
    g.path().write_text("{}")
    g.path().chmod(0o644)
    assert run("list")[0] == 1 and "mode 0600" in capsys.readouterr().err  # others could read or change it
    g.path().chmod(0o600)
    assert run("list")[0] == 1 and "version 1" in capsys.readouterr().err
    g.path().unlink()
    os.symlink(home / "elsewhere.json", g.path())
    assert run("list")[0] == 1 and "regular file" in capsys.readouterr().err


def test_a_start_option_skips_its_server_and_a_missing_secret_is_named():
    g.save([{"url": "https://github.com", "user": "x-access-token", "secret": "GH"},
            {"url": "http://localhost:3080", "user": "ch", "secret": "NOT_KEPT"}])
    g.launcher().load_secret_store_module().store().set("GH", "ghp_" + "a" * 36)
    pairs, notes = g.credentials(skip={"https://github.com"})
    assert pairs == [] and notes == ["git-logins: http://localhost:3080 left out: no secret NOT_KEPT "
                                     "(sandbox-ai secrets set NOT_KEPT)"]
    assert [c["url"] for c, _ in g.credentials()[0]] == ["https://github.com"]


def test_a_token_kept_with_a_line_end_is_used_and_a_value_that_is_no_token_says_why():
    """User 2026-11-19: "the secret GITHUB_c0decave_TOKEN is kept in a plain file" and right after "left out: no
    usable secret GITHUB_c0decave_TOKEN" - the secret was there, its value was no token. A line end or blanks around
    it are taken off (never part of a token); anything else wrong is said by what it is, never the value."""
    store = g.launcher().load_secret_store_module().store()
    g.save([{"url": "https://github.com", "user": "x-access-token", "secret": "GH"}])
    token = "ghp_" + "a" * 36
    store.set("GH", token + "\n")
    pairs, notes = g.credentials()
    assert notes == [] and pairs[0][1] == token
    for value, said in ((f"me:{token}", "USER:TOKEN"), (f"{token}\nsecond", "more than one line"),
                        ("ghp_ aaaaaaaa", "a space"), ("short", "5 characters"), ("ghp_aaaa$aaaa", "never has")):
        store.set("GH", value)
        pairs, notes = g.credentials()
        assert pairs == [] and len(notes) == 1, value
        assert "is no access token" in notes[0] and said in notes[0], notes[0]
        assert value not in notes[0] and token not in notes[0], "the value is never said"


def test_check_says_a_secret_that_is_no_access_token_never_its_value():
    """2026-11-30 review: check said "ok" for a secret that holds a whole credential URL, which a start then leaves
    out (credentials(): "no access token") - the app's Check and its state column went on saying ready."""
    url = "https://25455192:" + TOKEN + "@github.com"
    run("add", "http://localhost:3080", "--secret", "GITEA")
    g.launcher().load_secret_store_module().store().set("GITEA", url + "\n")
    status, text = run("check")
    assert status == 1 and "GITEA   invalid  no access token" in text and "URL" in text
    assert TOKEN not in text and "ok" not in text.replace("token", "")
    g.launcher().load_secret_store_module().store().set("GITEA", TOKEN + "\n")  # (a line end around it is no fault)
    assert run("check") == (0, "SERVER                 SECRET  STATE\nhttp://localhost:3080  GITEA   ok")
