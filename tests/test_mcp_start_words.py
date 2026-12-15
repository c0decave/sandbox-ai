"""The words of a server's /work (workspace, exchange, empty, default) with a mode, in every place that reads them.

Live 0.2.81: a start whose preset says `--mcp-mount exec:/work=workspace:rw` (the server writes the project) prepared
itself with `sandbox-ai mcp add exec --mount /work=workspace:rw`, which a sandbox-ai that did not know the word refused
("HOST must be an absolute folder of this machine"): four of 42 servers failed and the start stopped. A word of a
start is that start's own choice - applied at its start - and never what `mcp add` records as the server's default
(where it knows the word, the project would have been writable for every later start of the server).
"""
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


s = load("agent_sandbox_start_words_test", "agent_sandbox.py")
m = load("sandbox_mcp_start_words_test", "mcp.py")
sessions = load("sandbox_sessions_start_words_test", "sessions.py")
DIGEST = "sha256:" + "e" * 64
EXEC = {"id": "mcp:exec", "name": "exec", "title": "exec", "kind": "oci", "image": "ghcr.io/c0decave/mcp-exec",
        "digest": DIGEST, "network": "none",
        "mounts": [{"target": "/work", "required": True, "default": "exchange", "mode": "rw"},
                   {"target": "/out", "required": False, "default": "own", "mode": "rw"}]}


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    for variable, folder in (("XDG_STATE_HOME", "state"), ("XDG_CONFIG_HOME", "cfg"), ("XDG_DATA_HOME", "data"),
                             ("XDG_CACHE_HOME", "cache")):
        monkeypatch.setenv(variable, str(tmp_path / folder))
    monkeypatch.setattr(m, "PROC", tmp_path / "proc")
    (tmp_path / "proc").mkdir()
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    (tmp_path / "home").mkdir()


def catalog(tmp_path):
    path = tmp_path / "catalog.json"
    path.write_text(json.dumps({"schema": "axross-mcp-catalog", "version": 1, "entries": [EXEC]}))
    return str(path)


def mounts_of(name):
    return {mount["target"]: mount for mount in json.loads(m.config_file().read_text())[name]["mounts"]}


def add(tmp_path, capsys, *args):
    status = m.cli(["add", "exec", *args, "--catalog", catalog(tmp_path), "--no-pull", "--unsigned"])
    printed = capsys.readouterr()
    return status, printed.out + printed.err


# --- the CLI's own parsers agree: the project with a mode, the session's folders without one ------------------------

@pytest.mark.parametrize("word", ["workspace", "@workspace"])
@pytest.mark.parametrize("mode", ["rw", "ro", None])
def test_every_parser_takes_the_project_with_a_mode(tmp_path, capsys, word, mode):
    text = word + (f":{mode}" if mode else "")
    status, said = add(tmp_path, capsys, "--mount", f"/work={text}")  # mcp add
    assert status == 0, said
    assert mounts_of("exec")["/work"] == {"target": "/work", "host": "@workspace", "mode": mode or "ro"}
    assert m.cli(["set", "exec", "--mount", f"/work={text}"]) == 0  # mcp set
    assert mounts_of("exec")["/work"] == {"target": "/work", "host": "@workspace", "mode": mode or "ro"}
    assert m.parse_start_mount(f"exec:/work={text}") == ("exec", "/work", "@workspace", mode or "ro")  # --mcp-mount (no mode: read-only)
    assert m.parse_start_mount(f"*:/work={text}") == ("*", "/work", "@workspace", mode or "ro")


@pytest.mark.parametrize("word", ["exchange", "empty"])
def test_every_parser_refuses_a_mode_for_the_session_s_folders_alike(tmp_path, capsys, word):
    with pytest.raises(ValueError, match="takes no :ro or :rw"):
        add(tmp_path, capsys, "--mount", f"/work={word}:rw")
    with pytest.raises(ValueError, match="takes no :ro or :rw"):
        m.parse_start_mount(f"exec:/work={word}:rw")
    status, said = add(tmp_path, capsys, "--mount", f"/work={word}")
    assert status == 0, said
    assert m.cli(["set", "exec", "--mount", f"/work={word}"]) == 0
    assert mounts_of("exec")["/work"] == {"target": "/work", "host": "@" + word, "mode": "rw"}


def test_the_run_gets_the_project_writable_where_the_start_says_rw(tmp_path, capsys):
    """The mount the run gets (instance_for, as the start builds the server): exec writes the project, the folder of the
    start is the workspace itself."""
    status, said = add(tmp_path, capsys)
    assert status == 0, said
    folder = tmp_path / "project"
    folder.mkdir()
    a = s.parse_args(["codex", "--mcp", "exec", "--workspace", str(folder), "--mcp-mount", "*:/work=workspace",
                      "--mcp-mount", "exec:/work=workspace:rw"])
    a.workspaces = [str(folder.resolve())]
    a.run_id, a.start_id = "codex-run1", "sess"
    definition = m.start_definition("exec", a)[1]
    assert {mount["target"]: (mount["host"], mount["mode"]) for mount in definition["mounts"]}["/work"] == \
        (str(folder.resolve()), "rw")


# --- the preparation adds what `mcp add` takes, the start keeps its own words -------------------------------------------

def start_with(tmp_path, *mounts):
    folder = tmp_path / "project"
    folder.mkdir(exist_ok=True)
    a = s.parse_args(["codex", "--mcp", "exec", "--workspace", str(folder),
                      *[word for value in mounts for word in ("--mcp-mount", value)]])
    a.workspaces = [str(folder.resolve())]
    a.mode = "medium"
    return a


def fixes_of(a, tmp_path):
    entries = [("mcp", {**EXEC, "_signature": {"state": "good", "signer": "k"}})]
    return s.mcp_fixes(a, m, ["exec"], catalogs=lambda: (entries, []))


@pytest.mark.parametrize("word", ["workspace:rw", "workspace", "workspace:ro", "exchange", "empty"])
def test_the_start_s_fix_adds_the_server_without_the_start_s_word(tmp_path, capsys, word):
    (fix,) = fixes_of(start_with(tmp_path, f"exec:/work={word}"), tmp_path)
    assert fix["commands"] == [["sandbox-ai", "mcp", "add", "exec"]], fix["commands"]
    # what is added is the server's own default; the start applies its word at its start
    command = fix["commands"][0]
    status, said = add(tmp_path, capsys, *command[4:])
    assert status == 0, said
    assert mounts_of("exec")["/work"] == {"target": "/work", "host": "@exchange", "mode": "rw"}


def test_the_start_s_fix_still_hands_over_a_folder_of_this_machine(tmp_path, capsys):
    out = tmp_path / "extracted"
    (fix,) = fixes_of(start_with(tmp_path, "exec:/work=workspace:rw", f"exec:/out={out}:rw"), tmp_path)
    assert fix["commands"] == [["sandbox-ai", "mcp", "add", "exec", "--mount", f"/out={out}:rw"]]
    status, said = add(tmp_path, capsys, *fix["commands"][0][4:])
    assert status == 0, said
    assert mounts_of("exec")["/work"]["host"] == "@exchange" and mounts_of("exec")["/out"]["host"] == str(out)


def test_a_session_map_reads_no_folder_in_a_word():
    getters = sessions.path_getters()
    for text in ("workspace", "workspace:rw", "@workspace:ro", "exchange", "empty", "@empty", "default"):
        assert sessions.value_paths("--mcp-mount", f"exec:/work={text}", getters) == [], text
    assert sessions.value_paths("--mcp-mount", "exec:/work=/srv/w:rw", getters) == ["/srv/w"]
