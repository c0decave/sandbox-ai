"""`sandbox-ai folder browse [PATH]` and `sandbox-ai hosts ls HOST [PATH]` (0.2.90, user 2026-12-28: "Ordner
hinzufügen -> anderer Host -> warum gibt es da keinen Dateibrowser für den Remote-Host?"): the folders - and files,
with --files - of a folder of this machine or of a host, for a chooser of a path on that host (the web's, the app's
for a host it reaches only through sandbox-ai). HOME by default; hidden entries only with --hidden; links named with
their target, never followed; a folder that is not readable said in "problem"; a path that is not there yet listed
at the nearest folder that is; bounded."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("folders_browse_under_test", ROOT / "sandbox" / "folders.py")
F = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(F)


@pytest.fixture
def home(tmp_path, monkeypatch):
    home = tmp_path / "home"
    (home / "src" / "app").mkdir(parents=True)
    (home / ".config").mkdir()
    (home / "notes.txt").write_text("hi\n")
    (home / ".hidden-file").write_text("x")
    os.symlink(home / "src", home / "code")
    os.symlink(tmp_path / "nowhere", home / "dangling")
    locked = home / "locked"
    locked.mkdir()
    locked.chmod(0)
    monkeypatch.setenv("HOME", str(home))
    yield home
    locked.chmod(0o700)


def names(found):
    return [(entry["name"], entry["kind"]) for entry in found["entries"]]


def test_home_by_default_folders_only_hidden_left_out(home):
    found = F.browse("")
    assert found["path"] == str(home) and found["home"] == str(home) and found["parent"] == str(home.parent)
    assert names(found) == [("locked", "dir"), ("src", "dir"), ("code", "link"), ("dangling", "link")]
    assert found["hidden"] == 1 and found["more"] is False and found["problem"] is None
    link = next(entry for entry in found["entries"] if entry["name"] == "code")
    assert link["target"] == str(home / "src") and link["to_dir"] is True, "a link is named, its target said"
    assert next(e for e in found["entries"] if e["name"] == "dangling")["to_dir"] is False


def test_files_and_hidden_when_asked(home):
    found = F.browse(str(home), files=True, hidden=True)
    assert names(found) == [(".config", "dir"), ("locked", "dir"), ("src", "dir"), (".hidden-file", "file"),
                            ("code", "link"), ("dangling", "link"), ("notes.txt", "file")] or \
        sorted(names(found)) == sorted([(".config", "dir"), ("locked", "dir"), ("src", "dir"), (".hidden-file", "file"),
                                        ("code", "link"), ("dangling", "link"), ("notes.txt", "file")])
    assert next(e for e in found["entries"] if e["name"] == "notes.txt")["size"] == 3
    assert found["hidden"] == 0


@pytest.mark.skipif(os.geteuid() == 0, reason="root reads every folder")
def test_a_folder_that_cannot_be_read_says_why(home):
    found = F.browse(str(home / "locked"))
    assert found["path"] == str(home / "locked") and found["entries"] == []
    assert "ermission" in found["problem"], found


def test_a_path_not_there_yet_is_listed_where_it_would_be_made(home):
    found = F.browse(str(home / "src" / "new" / "deeper"))
    assert found["path"] == str(home / "src") and found["missing"] == str(home / "src" / "new" / "deeper")
    assert names(found) == [("app", "dir")]
    found = F.browse(str(home / "notes.txt"), files=True)
    assert found["path"] == str(home) and found["selected"] == "notes.txt", "a file: its folder, the file chosen"


def test_tilde_and_bad_paths(home):
    assert F.browse("~/src")["path"] == str(home / "src")
    for bad in ("relative/path", "/x\n/y", "-rf"):
        with pytest.raises(ValueError):
            F.browse(bad)


def test_bounded(home, monkeypatch):
    many = home / "many"
    many.mkdir()
    for number in range(30):
        (many / f"d{number:02}").mkdir()
    monkeypatch.setattr(F, "BROWSE_LIMIT", 10)
    found = F.browse(str(many))
    assert len(found["entries"]) == 10 and found["more"] is True


def test_cli_json_and_text(home, capsys):
    assert F.main(["browse", "--json", "--", str(home / "src")]) == 0
    found = json.loads(capsys.readouterr().out)
    assert found["path"] == str(home / "src") and names(found) == [("app", "dir")]
    assert F.main(["browse", "--files", str(home)]) == 0
    out = capsys.readouterr().out
    assert "notes.txt" in out and "code -> " in out and ".hidden-file" not in out


def run_cli(*words, env=None):
    return subprocess.run([str(ROOT / "sandbox-ai"), *words], capture_output=True, text=True,
                          env=env, timeout=120)


def test_through_the_command_line(home, tmp_path):
    env = dict(os.environ, HOME=str(home), XDG_CONFIG_HOME=str(tmp_path / "config"),
               XDG_STATE_HOME=str(tmp_path / "state"), XDG_DATA_HOME=str(tmp_path / "data"))
    done = run_cli("folder", "browse", "--json", str(home), env=env)
    assert done.returncode == 0, done.stderr
    assert json.loads(done.stdout)["path"] == str(home)
    done = run_cli("hosts", "ls", "local", str(home / "src"), "--json", env=env)
    assert done.returncode == 0, done.stderr
    assert [e["name"] for e in json.loads(done.stdout)["entries"]] == ["app"]


# -- hosts ls: a host's folders, listed there by its own sandbox-ai (over the hosts' SSH layer) --

HSPEC = importlib.util.spec_from_file_location("hosts_ls_under_test", ROOT / "sandbox" / "hosts.py")
H = importlib.util.module_from_spec(HSPEC)
HSPEC.loader.exec_module(H)


@pytest.fixture
def box(monkeypatch, tmp_path, home):
    """A host whose login shell is this machine's sh and whose sandbox-ai is this repository's."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setattr(H, "load", lambda *a: {"box": {"ssh": "tester@192.0.2.10", "port": 22,
                                                        "command": str(ROOT / "sandbox-ai")}})
    monkeypatch.setattr(H, "ssh_base", lambda entry, tty=False, **kwargs: ["sh", "-c"])
    return home


def test_hosts_ls_lists_there(box, capsys):
    assert H.cli(["ls", "box", str(box), "--json", "--files"], out=print) == 0
    found = json.loads(capsys.readouterr().out)
    assert found["host"] == "box" and found["path"] == str(box)
    assert ("notes.txt", "file") in names(found) and ("code", "link") in names(found)
    assert H.cli(["ls", "box", "--json"], out=print) == 0
    assert json.loads(capsys.readouterr().out)["path"] == str(box), "the host user's HOME by default"


def test_hosts_ls_older_host_falls_back_to_its_folder_listing(box, monkeypatch, capsys):
    """A host whose sandbox-ai has no `folder browse` (before 0.2.90): its folders as `session import --place` lists
    them (0.2.86 on) - folders only, said as such."""
    calls = []

    def run(name, args, **kwargs):
        calls.append(args)
        if args[:2] == ["folder", "browse"]:
            return 2, "", "sandbox-ai folder: error: argument command: invalid choice: 'browse'"
        assert args[:3] == ["session", "import", "-"]
        request = json.loads(kwargs["input"])
        assert request["list"] == str(box)
        return 0, json.dumps({"listing": {"path": str(box), "parent": "/", "folders": ["src", "locked"],
                                          "more": False, "problem": None}}), ""
    monkeypatch.setattr(H, "run_reached", run)
    assert H.cli(["ls", "box", str(box), "--json"], out=print) == 0
    found = json.loads(capsys.readouterr().out)
    assert names(found) == [("src", "dir"), ("locked", "dir")] and found["older"] is True


def test_hosts_ls_unreachable_says_its_fix(box, monkeypatch, capsys):
    monkeypatch.setattr(H, "run_reached", lambda name, args, **kw: (255, "", "ssh: connect to host 192.0.2.10 port "
                                                                             "22: Connection refused"))
    assert H.cli(["ls", "box", "/srv", "--json"], out=print) == 1
    err = capsys.readouterr().err
    assert "box" in err and "hosts test box" in err, err


def test_permission_denied_is_said_also_as_root(home, monkeypatch):
    real = os.scandir

    def scandir(path):
        if str(path).endswith("locked"):
            raise PermissionError(13, "Permission denied")
        return real(path)
    monkeypatch.setattr(F.os, "scandir", scandir)
    found = F.browse(str(home / "locked"))
    assert found["entries"] == [] and found["problem"] == "Permission denied" and found["path"] == str(home / "locked")
