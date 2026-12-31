"""The folder an MCP server works on: exchange (the default), empty, workspace, or a folder of yours - never recursive.

Security report M1 (2026-12-13): an MCP server (axross) had been given the host's / as its /work (a human's choice, long
ago); sandbox-ai only warned in the launcher's log and mounted it recursively - /proc and every file system below it, the
human's home on another disk included. Two others had /work=/tmp, which holds the SSH control sockets. The user's
decision: "we use a and b and this has to be choosen by start of mcp server, default is b with the warning of diskspace
usage" - b: the exchange folder (an empty folder of the session, the server's /work, the agent's /mcp/SERVER), a: the
empty folder only the server sees; the project and a folder of yours only where chosen.
"""
import importlib.util
import json
import os
from pathlib import Path
import re
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


s = load("agent_sandbox_exchange_test", "agent_sandbox.py")
m = load("sandbox_mcp_exchange_test", "mcp.py")
x = load("sandbox_mcp_exchange_helpers_test", "mcp_exchange.py")
rootfs = load("sandbox_mcp_rootfs_exchange_test", "mcp_rootfs.py")
DIGEST = "sha256:" + "c" * 64
BINWALK = {"id": "hub:binwalk", "name": "binwalk", "title": "binwalk", "kind": "oci",
           "image": "ghcr.io/c0decave/axross-mcp-binwalk", "digest": DIGEST, "network": "none",
           "mounts": [{"target": "/work", "required": True, "description": "The folder with the firmware images"},
                      {"target": "/out", "description": "A folder for extracted files (tick writable)"}]}


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    for variable, folder in (("XDG_STATE_HOME", "state"), ("XDG_CONFIG_HOME", "cfg"), ("XDG_DATA_HOME", "data"),
                             ("XDG_CACHE_HOME", "cache")):
        monkeypatch.setenv(variable, str(tmp_path / folder))
    monkeypatch.setattr(m, "PROC", tmp_path / "proc")
    (tmp_path / "proc").mkdir()
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    (tmp_path / "home").mkdir()


def definition(host="@exchange", mode="rw", target="/work"):
    return {"image": f"ghcr.io/a/radare2@{DIGEST}", "network": "none", "mounts": [{"target": target, "host": host,
                                                                                    "mode": mode}]}


def write_config(document, settled=True):
    config = m.config_file()
    config.parent.mkdir(parents=True, exist_ok=True)
    config.write_text(json.dumps(document))
    if settled:
        m.exchange_marker().write_text("settled")


def start(tmp_path, *more, key=None, run="codex-run1", workspace="project"):
    folder = tmp_path / workspace
    folder.mkdir(exist_ok=True)
    a = s.parse_args(["codex", "--mcp", "r2", "--workspace", str(folder), *more])
    a.workspaces = [str(folder.resolve())]
    a.run_id = run
    if key:
        a.start_id = key
    return a


def catalog(tmp_path, entries):
    path = tmp_path / "catalog.json"
    path.write_text(json.dumps({"schema": "axross-mcp-catalog", "version": 1, "entries": entries}))
    return str(path)


def add(tmp_path, capsys, *args):
    status = m.cli(["add", *args, "--catalog", catalog(tmp_path, [BINWALK]), "--no-pull", "--unsigned"])
    printed = capsys.readouterr()
    return status, printed.out + printed.err


def mounts_of(name):
    return {mount["target"]: mount for mount in json.loads(m.config_file().read_text())[name]["mounts"]}


# --- the words ---------------------------------------------------------------------------------------------------

def test_a_start_chooses_the_folder_by_a_word():
    assert m.parse_start_mount("r2:/work=exchange") == ("r2", "/work", "@exchange", None)
    assert m.parse_start_mount("r2:/work=@empty") == ("r2", "/work", "@empty", None)
    assert m.parse_start_mount("r2:/work=workspace") == ("r2", "/work", "@workspace", "ro")  # (no mode: read-only)
    assert m.parse_start_mount("r2:/work=workspace:rw") == ("r2", "/work", "@workspace", "rw")
    assert m.parse_start_mount("r2:/work=default") == ("r2", "/work", None, None)


def test_the_session_s_folders_are_writable_and_for_work_only():
    for value, text in (("r2:/work=exchange:ro", "takes no :ro or :rw"), ("r2:/work=empty:rw", "takes no :ro or :rw"),
                        ("r2:/data=exchange", "for /work only"), ("r2:/out=empty", "for /work only")):
        with pytest.raises(ValueError, match=text):
            m.parse_start_mount(value)


def test_add_defaults_to_the_exchange_folder_and_says_so(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("SANDBOX_AI_NOTES", "1")  # (what the folders mean: a note of an add that works, debug mode)
    status, said = add(tmp_path, capsys, "binwalk")
    assert status == 0, said
    assert mounts_of("binwalk")["/work"] == {"target": "/work", "host": "@exchange", "mode": "rw"}
    said = " ".join(said.split())
    assert "/mcp/binwalk" in said and "copies take space on the host's disk" in said, said


def test_add_and_set_take_each_word(tmp_path, capsys):
    for word, host, mode in (("empty", "@empty", "rw"), ("exchange", "@exchange", "rw"), ("workspace", "@workspace", "ro")):
        status, said = add(tmp_path, capsys, "binwalk", "--as", f"b-{word}", "--mount", f"/work={word}")
        assert status == 0, said
        assert mounts_of(f"b-{word}")["/work"] == {"target": "/work", "host": host, "mode": mode}
    assert m.cli(["set", "b-empty", "--mount", "/work=workspace:rw"]) == 0
    assert mounts_of("b-empty")["/work"] == {"target": "/work", "host": "@workspace", "mode": "rw"}
    assert m.cli(["set", "b-empty", "--mount", "/work=exchange"]) == 0
    assert mounts_of("b-empty")["/work"] == {"target": "/work", "host": "@exchange", "mode": "rw"}
    capsys.readouterr()
    with pytest.raises(ValueError, match="takes no :ro or :rw"):
        m.cli(["set", "b-empty", "--mount", "/work=exchange:rw"])
    with pytest.raises(ValueError, match="for /work only"):
        m.cli(["set", "b-empty", "--mount", "/out=exchange"])


def test_default_with_a_mode_is_still_the_exchange_folder(tmp_path, capsys):
    """Forms made before the exchange folder send /work=default:ro: the mode means nothing for it (always writable)."""
    status, said = add(tmp_path, capsys, "binwalk", "--mount", "/work=default:ro")
    assert status == 0, said
    assert mounts_of("binwalk")["/work"] == {"target": "/work", "host": "@exchange", "mode": "rw"}


def test_the_catalog_says_exchange_is_the_default(tmp_path):
    entry = {**BINWALK, "_signature": {"state": "unsigned"}}
    mounts = {mount["target"]: mount for mount in m.catalog_json("hub", entry)["mounts"]}
    assert (mounts["/work"]["default"], mounts["/work"]["mode"]) == ("exchange", "rw")
    assert mounts["/out"]["default"] == "own"


# --- where the folders are, per session --------------------------------------------------------------------------

def test_the_exchange_folder_of_a_kept_session_is_in_its_directory(tmp_path):
    write_config({"r2": definition()})
    a = start(tmp_path, key="sess-one")
    chosen = m.start_folders(a, "r2", m.definitions()["r2"])["/work"]
    sessions = s.load_sessions_module()
    assert chosen == {"host": str(sessions.session_dir("sess-one") / "mcp-folders" / "exchange" / "r2"),
                      "mode": "rw", "folder": "exchange"}
    assert m.start_folders(a, "r2", {**definition("@empty")}, None)["/work"]["host"] == \
        str(sessions.session_dir("sess-one") / "mcp-folders" / "empty" / "r2")


def test_the_folder_of_a_start_without_a_session_is_its_run_s(tmp_path):
    write_config({"r2": definition()})
    a = start(tmp_path, run="codex-abc")
    chosen = m.start_folders(a, "r2", m.definitions()["r2"])["/work"]["host"]
    assert chosen == str(tmp_path / "state" / "sandbox-ai" / "exchange" / "codex-abc" / "exchange" / "r2")


def test_a_session_never_shares_its_server_with_another(tmp_path):
    """Per session: two sessions reach two instances (their folders differ), a resume of one reaches its own again."""
    write_config({"r2": definition()})
    one, two = start(tmp_path, key="one", run="run-a"), start(tmp_path, key="two", run="run-b")
    again = start(tmp_path, key="one", run="run-c")
    i1, i2, i3 = m.instance_of(one, "r2"), m.instance_of(two, "r2"), m.instance_of(again, "r2")
    assert i1 != "r2" and i2 != "r2" and i1 != i2 and i1 == i3
    folders = {m.start_definition("r2", a)[1]["mounts"][0]["host"] for a in (one, two)}
    assert len(folders) == 2


def test_without_a_session_it_is_refused_never_run_unbound(tmp_path):
    write_config({"r2": definition()})
    with pytest.raises(ValueError, match="works on a folder of the session that uses it") as caught:
        m.cli(["start", "r2"])
    assert "--for START" in str(caught.value)
    with pytest.raises(ValueError, match="start's workspace or a folder of its session"):
        m.image_command(m.server_network("r2", m.definitions()["r2"]))


def test_a_folder_of_yours_is_yours_and_the_project_only_where_chosen(tmp_path):
    write_config({"r2": definition("@workspace", "ro")})
    elsewhere = tmp_path / "samples"
    elsewhere.mkdir()
    a = start(tmp_path, "--mcp-mount", f"r2:/work={elsewhere}")
    assert m.start_definition("r2", a)[1]["mounts"] == [{"target": "/work", "host": str(elsewhere), "mode": "ro"}]
    b = start(tmp_path, "--mcp-mount", "r2:/work=exchange", key="sess")
    got = m.start_definition("r2", b)[1]["mounts"][0]
    assert got["mode"] == "rw" and got["host"].endswith("/mcp-folders/exchange/r2"), "the exchange is writable"
    c = start(tmp_path)
    assert m.start_definition("r2", c)[1]["mounts"] == [{"target": "/work", "host": str(tmp_path / "project"),
                                                           "mode": "ro"}]


def test_a_workspace_server_keeps_its_other_folders_per_workspace_as_before(tmp_path):
    """The default is the exchange folder now, but /out (its own folder) stays per workspace as security review
    2026-11-22 made it: one project's extracted files never reach another project's agent."""
    write_config({"r2": {**definition(), "mounts": [
        {"target": "/work", "host": "@exchange", "mode": "rw"},
        {"target": "/out", "host": str(m.own_folder("r2", "/out")), "mode": "rw"}]}})
    a, b = start(tmp_path, workspace="one"), start(tmp_path, workspace="two")
    outs = {m.start_folders(x_, "r2", m.definitions()["r2"])["/out"]["host"] for x_ in (a, b)}
    assert len(outs) == 2 and all(".workspaces" in out for out in outs)


# --- never recursive ---------------------------------------------------------------------------------------------

def test_podman_binds_every_mcp_folder_non_recursively(tmp_path):
    """Podman's -v is rbind unless `bind` is said: /proc, /sys, /dev and other disks below a folder came along."""
    folder, out = tmp_path / "samples", tmp_path / "out"
    folder.mkdir()
    out.mkdir()
    write_config({"r2": {**definition(str(folder), "ro"), "mounts": [
        {"target": "/work", "host": str(folder), "mode": "ro"}, {"target": "/out", "host": str(out), "mode": "rw"}]}})
    command = m.image_command(m.server_network("r2", m.definitions()["r2"]))
    volumes = [word for word in command if word.startswith("--volume=") and ":/work" in word or ":/out" in word]
    assert len(volumes) == 2 and all(v.endswith(",bind") for v in volumes), volumes
    assert not any("rbind" in word for word in command), command


def test_bubblewrap_covers_what_is_mounted_below_a_folder(tmp_path):
    """Bubblewrap's bind has no non-recursive form: each file system below the folder is covered with an empty tmpfs."""
    folder = tmp_path / "root"
    folder.mkdir()
    table = tmp_path / "mountinfo"
    table.write_text("\n".join([
        f"30 1 0:5 / {folder} rw - ext4 /dev/sda rw", f"31 30 0:6 / {folder}/proc rw - proc proc rw",
        f"32 30 0:7 / {folder}/home/me rw - ext4 /dev/sdb rw", f"33 30 0:8 / {folder}/sys rw - sysfs sysfs rw",
        "34 1 0:9 / /elsewhere rw - ext4 /dev/sdc rw", f"35 30 0:10 / {folder}/with\\040space rw - tmpfs x rw"]))
    assert rootfs.submount_masks(str(folder), "/work", str(table)) == [
        "/work/proc", "/work/sys", "/work/with space", "/work/home/me"]
    assert rootfs.submount_masks(str(folder), "/work", str(tmp_path / "nothing")) == []
    definition_ = {"rootfs": {"path": "/r", "user": 1}, "mounts": [{"target": "/work", "host": str(folder), "mode": "rw"}],
                   "network": "none"}
    args = rootfs.bwrap_args(definition_)
    at = args.index("--bind")
    assert args[at:at + 3] == ["--bind", str(folder.resolve()), "/work"]



def test_bubblewrap_covers_below_the_root_and_a_mounted_file_and_not_the_folder_itself(tmp_path):
    """Review 0.2.80 (e): with / as the folder (never refused) the table's own / counted as "below it" and /work itself
    was covered - the server saw an empty folder; a single file mounted below the folder got a tmpfs, which Bubblewrap
    cannot put on a file (the server did not start); what lies below a covered file system needs no cover of its own."""
    table = tmp_path / "mountinfo"
    table.write_text("\n".join([
        "1 0 0:1 / / rw - ext4 /dev/sda rw", "2 1 0:2 / /proc rw - proc proc rw",
        "3 2 0:3 / /proc/sys/fs/binfmt_misc rw - binfmt_misc b rw", "4 1 0:4 / /home rw - ext4 /dev/sdb rw"]))
    assert rootfs.submount_masks("/", "/work", str(table)) == ["/work/home", "/work/proc"]
    folder = tmp_path / "tree"
    (folder / "disk").mkdir(parents=True)
    (folder / "file").write_text("mounted")
    (folder / "closed" / "disk").mkdir(parents=True)
    table.write_text("\n".join([
        f"1 0 0:1 / {folder}/disk rw - ext4 /dev/sda rw", f"2 0 0:2 /x {folder}/file rw - tmpfs t rw",
        f"3 0 0:3 / {folder}/closed/disk rw - ext4 /dev/sdb rw", f"4 0 0:4 / {folder}/gone rw - ext4 /dev/sdc rw"]))
    (folder / "closed").chmod(0)
    try:
        definition_ = {"rootfs": {"path": "/r", "user": 1}, "network": "none",
                       "mounts": [{"target": "/work", "host": str(folder), "mode": "ro"}]}
        args = rootfs.bwrap_args(definition_, mountinfo=str(table))
    finally:
        (folder / "closed").chmod(0o700)
    at = args.index("/work")
    covers = args[at + 1:]
    assert covers[:2] == ["--tmpfs", "/work/disk"] and ["--ro-bind", "/dev/null", "/work/file"] == covers[2:5]
    assert covers[5:7] == ["--tmpfs", "/work/gone"]  # (not there to look at: covered as a folder)
    if os.geteuid() != 0:  # (a mount point you cannot reach, the server cannot either: no cover Bubblewrap would fail on)
        assert "/work/closed/disk" not in args


# --- making them, saying what they cost --------------------------------------------------------------------------

def test_the_folder_is_made_0700_empty_and_its_cost_said(tmp_path, monkeypatch):
    # The free space the note names is this test's own (plenty), not the disk the tests happen to run on: a nearly full
    # one said "only ... are free" and the test failed on that machine alone.
    monkeypatch.setattr(m.exchange_module(), "free_bytes", lambda path: 64 << 30)
    write_config({"r2": definition()})
    a = start(tmp_path, key="sess")
    mounts = m.start_folders(a, "r2", m.definitions()["r2"])
    said = []
    m.make_workspace_folders("r2", a, mounts, say=lambda text, loud: said.append((text, loud)))
    folder = Path(mounts["/work"]["host"])
    assert folder.is_dir() and folder.stat().st_mode & 0o777 == 0o700 and list(folder.iterdir()) == []
    assert len(said) == 1 and "/mcp/r2" in said[0][0] and "copies take space on the host's disk" in said[0][0]
    assert "are free there" in said[0][0]


def test_an_empty_folder_is_made_but_not_announced_as_an_exchange(tmp_path):
    write_config({"r2": definition("@empty")})
    a = start(tmp_path, key="sess")
    mounts = m.start_folders(a, "r2", m.definitions()["r2"])
    said = []
    m.make_workspace_folders("r2", a, mounts, say=lambda text, loud: said.append(text))
    assert Path(mounts["/work"]["host"]).is_dir() and said == []


def test_a_low_disk_is_said_louder_and_never_refused():
    text, loud = x.disk_note("r2", "/s/exchange/r2", 500 << 20)
    assert loud and "only 500 MiB are free" in text and "/mcp/r2" in text
    text, loud = x.disk_note("r2", "/s/exchange/r2", 80 << 30)
    assert not loud and "80 GiB are free there" in text
    text, loud = x.disk_note("r2", "/s/exchange/r2", None)
    assert not loud and "could not be read" in text
    assert x.size_text(1536 << 20) == "1.5 GiB" and x.size_text(12 << 10) == "12 KiB" and x.size_text(0) == "0 B"


def test_the_start_warns_where_the_disk_is_low(tmp_path, monkeypatch, capsys):
    write_config({"r2": definition()})
    a = start(tmp_path, key="sess")
    mounts = m.start_folders(a, "r2", m.definitions()["r2"])
    monkeypatch.setattr(m.exchange_module(), "free_bytes", lambda path: 100 << 20)
    m.make_workspace_folders("r2", a, mounts)
    err = capsys.readouterr().err
    assert "warning" in err and "only 100 MiB are free" in err


def test_a_link_where_the_folder_goes_is_refused(tmp_path):
    """The agent writes in /mcp (the folder above): a link it put there would be followed by the server's mount."""
    write_config({"r2": definition()})
    a = start(tmp_path, key="sess")
    mounts = m.start_folders(a, "r2", m.definitions()["r2"])
    folder = Path(mounts["/work"]["host"])
    folder.parent.mkdir(parents=True)
    target = tmp_path / "somewhere"
    target.mkdir()
    folder.symlink_to(target)
    with pytest.raises(ValueError, match="is a link or no folder"):
        m.make_workspace_folders("r2", a, mounts, say=lambda *args: None)


def test_the_folders_of_a_run_go_with_it_and_a_killed_run_s_are_swept(tmp_path):
    write_config({"r2": definition()})
    a = start(tmp_path, run="codex-gone")
    mounts = m.start_folders(a, "r2", m.definitions()["r2"])
    m.make_workspace_folders("r2", a, mounts, say=lambda *args: None)
    (Path(mounts["/work"]["host"]) / "copy.bin").write_bytes(b"x" * 10)
    base = m.exchange_base(a)
    assert base.is_dir() and m.remove_exchange(a) == base and not base.exists()
    # a kept start's folders are in its session directory: they go with the session, never at the end of a run
    kept = start(tmp_path, key="sess")
    assert m.remove_exchange(kept) is None
    # a killed start's: older than an hour and no live run
    for name in ("codex-old", "codex-live", "codex-new"):
        (tmp_path / "state" / "sandbox-ai" / "exchange" / name / "exchange").mkdir(parents=True)
    root = tmp_path / "state" / "sandbox-ai" / "exchange"
    for name in ("codex-old", "codex-live"):
        os.utime(root / name, (1, 1))
    assert m.sweep_exchange(live={"codex-live"}) == ["codex-old"]
    assert sorted(path.name for path in root.iterdir()) == ["codex-live", "codex-new"]


def test_emptying_the_folder_keeps_it_and_never_follows_a_link(tmp_path):
    folder = tmp_path / "ex"
    (folder / "sub").mkdir(parents=True)
    (folder / "sub" / "a").write_text("a")
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "keep").write_text("k")
    (folder / "link").symlink_to(outside)
    (folder / "sub").chmod(0o500)
    assert x.empty_folder(folder) == 2
    assert folder.is_dir() and list(folder.iterdir()) == [] and (outside / "keep").exists()
    assert x.folder_size(folder) == (0, True)
    with pytest.raises(ValueError):
        x.empty_folder(tmp_path / "nothing")


def test_emptying_never_leaves_the_folder_when_a_name_becomes_a_link_meanwhile(tmp_path, monkeypatch):
    """Review 0.2.80 (e): the agent (and the server) write in the folder while you empty it. A folder in it that is
    swapped for a link to a folder of yours between the look at its kind and the listing was listed through the link:
    your files were removed (path names; rm -r's old race). Every step is taken from the open folder now, no link
    followed."""
    folder, outside = tmp_path / "ex", tmp_path / "outside"
    (folder / "sub").mkdir(parents=True)
    (folder / "sub" / "a").write_text("a")
    (outside / "deep").mkdir(parents=True)
    (outside / "keep").write_text("k")
    (outside / "deep" / "keep").write_text("k")
    swapped = []

    def swap():
        if not swapped:
            swapped.append(True)
            (folder / "sub").rename(folder / ".kept")
            (folder / "sub").symlink_to(outside)

    chmod, opened = Path.chmod, x.os.open
    monkeypatch.setattr(Path, "chmod", lambda self, *args, **kw: (swap(), chmod(self, *args, **kw))[1])
    monkeypatch.setattr(x.os, "open", lambda *args, **kw: (swap(), opened(*args, **kw))[1])
    x.empty_folder(folder)
    assert swapped and (outside / "keep").read_text() == "k" and (outside / "deep" / "keep").read_text() == "k"
    assert list(folder.iterdir()) == []


def test_emptying_a_folder_whose_own_name_became_a_link_is_refused(tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "keep").write_text("k")
    (tmp_path / "ex").symlink_to(outside)
    with pytest.raises(ValueError, match="no folder of the exchange"):
        x.empty_folder(tmp_path / "ex")
    with pytest.raises(ValueError, match="no folder of the exchange"):
        x.empty_folder(tmp_path / "ex" / "keep")
    assert (outside / "keep").exists()


def test_a_tree_deeper_than_a_path_can_name_is_removed(tmp_path):
    """The agent makes folders as deep as it likes (each step a short name): a path of them is longer than the kernel
    takes and deeper than Python recurses - the end of the run and `mcp exchange --empty` ended with an error and the
    folder stayed on the disk."""
    folder = tmp_path / "ex"
    folder.mkdir()
    (folder / "file").write_text("x")
    at = os.open(folder, os.O_RDONLY)
    try:
        for _ in range(1500):
            os.mkdir("d" * 20, dir_fd=at)
            below = os.open("d" * 20, os.O_RDONLY, dir_fd=at)
            os.close(at)
            at = below
        os.close(os.open("leaf", os.O_WRONLY | os.O_CREAT, 0o600, dir_fd=at))
    finally:
        os.close(at)
    assert x.empty_folder(folder) == 2 and list(folder.iterdir()) == []
    run = tmp_path / "run"
    (run / "exchange" / "r2").mkdir(parents=True)
    at = os.open(run / "exchange" / "r2", os.O_RDONLY)
    try:
        for _ in range(1200):
            os.mkdir("e" * 30, dir_fd=at)
            below = os.open("e" * 30, os.O_RDONLY, dir_fd=at)
            os.close(at)
            at = below
    finally:
        os.close(at)
    x.remove_tree(run)
    assert not run.exists()


def test_what_a_program_made_unreadable_is_removed_and_a_link_s_target_keeps_its_mode(tmp_path):
    folder, outside = tmp_path / "ex", tmp_path / "outside"
    (folder / "locked" / "in").mkdir(parents=True)
    (folder / "locked" / "in" / "f").write_text("f")
    outside.mkdir(mode=0o750)
    (folder / "link").symlink_to(outside)
    (folder / "fifo").symlink_to("/nonexistent/dangling")
    (folder / "locked" / "in").chmod(0)
    (folder / "locked").chmod(0)
    assert x.empty_folder(folder) == 3 and list(folder.iterdir()) == []
    assert outside.stat().st_mode & 0o777 == 0o750


def test_the_size_of_a_folder_is_bounded(tmp_path):
    for index in range(30):
        (tmp_path / f"f{index}").write_bytes(b"x" * 5000)
    size, complete = x.folder_size(tmp_path)
    assert complete and size >= 30 * 5000
    assert x.folder_size(tmp_path, limit=5)[1] is False


# --- the checks: the session's folders say nothing, a folder of yours says what it is ----------------------------

def test_the_session_s_folders_are_no_risk_you_chose(tmp_path):
    write_config({"r2": definition()})
    a = start(tmp_path, key="sess")
    said = []
    mounted = m.start_definition("r2", a)[1]
    assert m.is_session_folder(mounted["mounts"][0]["host"])
    m.check_image_mounts("r2", mounted, remember=False, warn=said.append)
    assert said == []
    run = start(tmp_path, run="codex-r")
    host = m.start_definition("r2", run)[1]["mounts"][0]["host"]
    assert m.is_session_folder(host)
    assert not m.is_session_folder(str(tmp_path / "state" / "sandbox-ai" / "sessions" / "x" / "mcp-folders"
                                       / "exchange" / "r2" / "deeper"))
    assert not m.is_session_folder(str(tmp_path / "other" / "exchange" / "codex-r" / "exchange" / "r2"))


def test_a_risky_folder_of_yours_is_given_and_said_where_the_start_shows_notes(tmp_path):
    """The human decides ("/" included, never refused); what the start prints and the app and the web show are its
    notes - the launcher's log alone was seen by nobody."""
    write_config({"r2": definition("/", "ro")})
    a = start(tmp_path)
    problems, instances, notes = m.start_problems(a, ["r2"], present=lambda image: True)
    assert not any("refus" in problem for problem in problems), problems
    assert any(note.startswith("warning: ") and "MCP server r2: mount /work" in note for note in notes), notes


def test_a_migrated_definition_is_the_exchange_folder_and_said_once(tmp_path):
    """The old default of /work (@workspace, never chosen) becomes the exchange folder at the first start after the
    update; the same mount chosen afterwards stays."""
    write_config({"old": definition("@workspace", "ro"), "own": {**definition("/srv/data", "ro")}}, settled=False)
    assert m.definitions()["old"]["mounts"] == [{"target": "/work", "host": "@exchange", "mode": "rw"}]
    assert json.loads(m.config_file().read_text())["old"]["mounts"][0]["host"] == "@workspace", "read only: not rewritten"
    a = start(tmp_path)
    a.mcp = ["old"]
    _, _, notes = m.start_problems(a, ["old"], servers=m.definitions(), present=lambda image: True)
    assert any("MCP server old now works on an exchange folder" in note and "--mcp-mount old:/work=workspace" in note
               for note in notes), notes
    assert json.loads(m.config_file().read_text())["old"]["mounts"] == [
        {"target": "/work", "host": "@exchange", "mode": "rw"}]
    assert json.loads(m.config_file().read_text())["own"]["mounts"][0]["host"] == "/srv/data"
    assert m.exchange_marker().exists()
    _, _, again = m.start_problems(a, ["old"], servers=m.definitions(), present=lambda image: True)
    assert not any("now works on an exchange folder" in note for note in again), "said once"
    m.write_definition("kept", definition("@workspace", "ro"))  # chosen now: stays as chosen
    assert m.definitions()["kept"]["mounts"][0]["host"] == "@workspace"


def test_a_write_settles_the_old_defaults_first(tmp_path):
    write_config({"old": definition("@workspace", "ro")}, settled=False)
    m.write_definition("new", definition())
    document = json.loads(m.config_file().read_text())
    assert document["old"]["mounts"][0]["host"] == "@exchange" and m.exchange_marker().exists()


# --- the agent's sandbox -----------------------------------------------------------------------------------------

def test_the_agent_has_the_exchange_folders_at_mcp_in_both_sandboxes(tmp_path, monkeypatch):
    """/mcp is a read-only folder of mount points and each server's folder is bound onto its own (review 0.2.80 F:
    tests/test_exchange_mounts.py)."""
    write_config({"r2": definition()})
    monkeypatch.setattr(s, "load_mcp_module", lambda: m)
    session, home = tmp_path / "session", tmp_path / "home2"
    session.mkdir()
    home.mkdir()
    a = start(tmp_path, key="sess")
    base = m.exchange_base(a)
    (base / "exchange" / "r2").mkdir(parents=True)  # (made by the server's own start, before the agent's)
    found = s.exchange_mounts(a, session)
    assert found == [(base / "points", "/mcp", "ro"), (base / "exchange" / "r2", "/mcp/r2", "rw")]
    assert (base / "exchange").is_dir() and (base / "points" / "r2").is_dir()
    _, run = s.pod_commands(a, "pod", session, home)
    assert f"type=bind,src={base / 'points'},dst=/mcp,ro,nodev,nosuid" in " ".join(run)
    assert f"type=bind,src={base / 'exchange' / 'r2'},dst=/mcp/r2,rw,nodev,nosuid" in " ".join(run)
    a.backend = "bwrap"
    command = s.bwrap_command(a, session, home)
    at = command.index("/mcp")
    assert command[at - 2:at + 1] == ["--ro-bind", str(base / "points"), "/mcp"]
    at = command.index("/mcp/r2")
    assert command[at - 2:at + 1] == ["--bind", str(base / "exchange" / "r2"), "/mcp/r2"]


def test_the_agent_cannot_put_a_link_where_its_server_s_folder_is(tmp_path, monkeypatch):
    """Review 0.2.80 (e): the agent writes in /mcp, the folder that holds each server's exchange folder, and a server's
    container is started for each connection with that folder's path. The bridge refuses a connection whose folder is
    a link or another folder (runtime.mounts_changed), but it looks when the connection comes and Podman mounts some
    hundred milliseconds later: the agent opens a connection, then `mv /mcp/r2 /mcp/x; ln -s / /mcp/r2` - and that
    server's /work was the host's / (writable), which the agent read and wrote through the server's tools. Each folder
    of the start's servers is a mount of its own in the agent's sandbox, on /mcp/SERVER: the kernel renames and removes
    no mount point (EBUSY), so the name stays the folder sandbox-ai made."""
    write_config({"r2": definition(), "blank": definition("@empty"), "proj": definition("@workspace"),
                  "later": definition()})
    monkeypatch.setattr(s, "load_mcp_module", lambda: m)
    session, home = tmp_path / "session", tmp_path / "home2"
    session.mkdir()
    home.mkdir()
    a = start(tmp_path, "--mcp", "blank", "--mcp", "proj", key="sess")
    base = m.exchange_base(a)
    assert m.start_exchange_folders(a) == {"r2": base / "exchange" / "r2"}
    found = s.exchange_mounts(a, session)
    assert found == [(base / "points", "/mcp", "ro"), (base / "exchange" / "r2", "/mcp/r2", "rw")]
    folder = base / "exchange" / "r2"
    assert folder.is_dir() and folder.stat().st_mode & 0o777 == 0o700
    _, run = s.pod_commands(a, "pod", session, home)
    words = " ".join(run)
    assert f"type=bind,src={folder},dst=/mcp/r2,rw,nodev,nosuid" in words
    assert words.index("dst=/mcp,ro") < words.index("dst=/mcp/r2,rw")
    a.backend = "bwrap"
    command = s.bwrap_command(a, session, home)
    at = command.index("/mcp/r2")
    assert command[at - 2:at + 1] == ["--bind", str(folder), "/mcp/r2"] and command.index("/mcp") < at
    # a folder a start gives by a word counts as the definition's does; one taken away is no mount
    other = start(tmp_path, "--mcp", "proj", "--mcp-mount", "proj:/work=exchange", "--mcp-mount", "r2:/work=empty",
                  key="sess2")
    assert m.start_exchange_folders(other) == {"proj": m.exchange_base(other) / "exchange" / "proj"}
    # a link the agent of an earlier run left where a folder goes: no mount of it (the server's start refuses it)
    third = start(tmp_path, key="sess3")
    (m.exchange_base(third) / "exchange").mkdir(parents=True)
    (m.exchange_base(third) / "exchange" / "r2").symlink_to(tmp_path)
    assert s.exchange_mounts(third, session) == [(m.exchange_base(third) / "points", "/mcp", "ro")]
    # a dry run names them and makes none
    dry = start(tmp_path, key="sess4")
    dry.dry_run = True
    assert [dest for _, dest, _ in s.exchange_mounts(dry, session)] == ["/mcp", "/mcp/r2"]
    assert not m.exchange_base(dry).exists()


def test_only_the_session_s_servers_folder_is_the_agent_s_not_the_empty_one(tmp_path, monkeypatch):
    write_config({"r2": definition("@empty")})
    monkeypatch.setattr(s, "load_mcp_module", lambda: m)
    session = tmp_path / "session"
    session.mkdir()
    a = start(tmp_path, key="sess")
    mounts = m.start_folders(a, "r2", m.definitions()["r2"])
    host = Path(mounts["/work"]["host"])
    assert all(src not in host.parents and host != src for src, _, _ in s.exchange_mounts(a, session))
    assert "empty" in host.parts


def test_nothing_is_mounted_for_a_probe_an_mcp_server_s_own_start_or_a_dry_run(tmp_path, monkeypatch):
    monkeypatch.setattr(s, "load_mcp_module", lambda: m)
    session = tmp_path / "session"
    session.mkdir()
    a = start(tmp_path, key="sess")
    a.probe = True
    assert s.exchange_mounts(a, session) == []
    a.probe, a.mcp_socket_dir = False, tmp_path / "sock"
    assert s.exchange_mounts(a, session) == []
    a.mcp_socket_dir, a.dry_run = None, True
    folder = m.exchange_base(a) / "points"
    assert s.exchange_mounts(a, session) == [(folder, "/mcp", "ro")] and not folder.exists()


def test_the_agent_is_told_where_the_exchange_folder_is(tmp_path, monkeypatch):
    intro = load("sandbox_intro_exchange_test", "intro.py")
    write_config({"r2": definition()})
    a = start(tmp_path, key="sess")
    state = intro.resources(a, s.launcher_namespace())
    text = intro.text(state)
    assert "its `/work` is your exchange folder `/mcp/r2`: copy there what it shall work on" in text, text
    assert str(tmp_path) not in text


# --- the CLI: attach and change take the same words ----------------------------------------------------------------

def test_attach_takes_the_words_with_live_only(tmp_path, capsys):
    with pytest.raises(ValueError, match="--mount goes with --live"):
        m.cli(["attach", "r2", "somestart", "--mount", "/work=empty"])
    seen = {}

    def fake_attach(name, start_, helper=None, out=print, extra=(), ssh_key=None):
        seen.update(name=name, extra=list(extra))
        return {"attached": "live"}
    saved = m.attach_live
    m.attach_live = fake_attach
    try:
        assert m.cli(["attach", "r2", "somestart", "--live", "--mount", "/work=empty", "--json"]) == 0
    finally:
        m.attach_live = saved
    assert seen == {"name": "r2", "extra": ["--mcp-mount", "r2:/work=empty"]}
    capsys.readouterr()


def test_change_words_keep_the_session_words(tmp_path):
    change = load("sandbox_mcp_change_exchange_test", "mcp_change.py")
    assert change.words("r2", None, ["/work=empty"]) == ["--mcp-mount", "r2:/work=empty"]
    write_config({"r2": definition()})
    a = start(tmp_path, "--mcp-mount", "r2:/work=empty", key="sess")
    assert change.effective_words(a, "r2") == ["--mcp-mount", "r2:/work=@empty"]
    assert m.parse_start_mount("r2:/work=@empty")[2] == "@empty"


# --- the presets: the ones whose servers shall see the project say so --------------------------------------------

PRESETS = ROOT / "sandbox" / "presets"
# preset: the servers that work on the project (the old default of /work) - each is given it, read-only, by the preset
PROJECT_SERVERS = {"code-audit": ["gitleaks", "bandit", "semgrep"], "hardware-analysis": ["binwalk"],
                   "go": ["{lsp}"], "python": ["{lsp}"]}


def preset_mounts(name):
    options = json.loads((PRESETS / f"{name}.json").read_text())["options"]
    return [options[i + 1] for i, word in enumerate(options[:-1]) if word == "--mcp-mount"]


@pytest.mark.parametrize("preset", sorted(PROJECT_SERVERS))
def test_a_preset_whose_servers_work_on_the_project_gives_it_to_them_explicitly(preset):
    mounts = preset_mounts(preset)
    for server in PROJECT_SERVERS[preset]:  # (each by name, or all of them at once: *:/work=workspace)
        assert f"{server}:/work=workspace:ro" in mounts or "*:/work=workspace:ro" in mounts, (preset, server, mounts)


def test_every_mcp_mount_of_every_preset_is_a_word_or_a_folder_never_a_marker_or_the_root():
    seen = 0
    for path in sorted(PRESETS.glob("*.json")):
        if path.name.endswith(".rules.json"):
            continue
        for value in preset_mounts(path.stem.removesuffix(".json")):
            seen += 1
            name, _, rest = value.partition(":")
            rest = re.sub(r":\{\w*mode\}", ":rw", rest)
            rest = re.sub(r"\{(\w+)\}", r"/srv/\1", rest).replace("FOLDER", "/srv/folder")
            _, target, host, _ = m.parse_start_mount(f"{name.strip('{}')}:{rest}")
            assert host is None or host in m.FOLDER_MARKERS or os.path.isabs(host) or host.startswith("~"), value
            assert host not in ("/", os.path.expanduser("~")), value
    assert seen >= 20


def test_a_server_the_preset_does_not_name_for_the_project_gets_the_exchange_folder(tmp_path):
    """A preset that says nothing of /work: the exchange folder (the default), never the project."""
    write_config({"r2": definition("@exchange")})
    a = start(tmp_path, key="s")
    assert m.start_definition("r2", a)[1]["mounts"][0]["host"].endswith("/mcp-folders/exchange/r2")


# --- mcp exchange: where the folders are, how big, emptied ----------------------------------------------------------

def make_folders(tmp_path, key="sess", run=None):
    write_config({"r2": definition()})
    a = start(tmp_path, key=key, run=run or "run-" + key)
    mounts = m.start_folders(a, "r2", m.definitions()["r2"])
    m.make_workspace_folders("r2", a, mounts, say=lambda *args: None)
    return a, Path(mounts["/work"]["host"])


def test_mcp_exchange_lists_the_folders_with_their_sizes(tmp_path, capsys):
    s_ = s.load_sessions_module()
    root = s_.session_dir("sess")
    root.mkdir(parents=True)
    (root / "session.json").write_text(json.dumps({"agent": "codex", "name": "work-a"}))
    a, folder = make_folders(tmp_path)
    (folder / "copy.bin").write_bytes(b"x" * 20000)
    assert m.cli(["exchange", "--json"]) == 0
    rows = json.loads(capsys.readouterr().out)["folders"]
    assert [(r["start"], r["server"], r["kind"], r["agent"]) for r in rows] == [("work-a", "r2", "exchange", "/mcp/r2")]
    assert rows[0]["path"] == str(folder) and rows[0]["bytes"] >= 20000 and rows[0]["complete"] and rows[0]["free"]
    assert m.cli(["exchange", "work-a"]) == 0
    text = capsys.readouterr().out
    assert "work-a: r2 exchange" in text and "the agent's /mcp/r2" in text and "free on its disk" in text
    with pytest.raises(ValueError, match="No start called"):
        m.cli(["exchange", "nobody"])


def test_mcp_exchange_empties_one_folder_and_keeps_it(tmp_path, capsys):
    s_ = s.load_sessions_module()
    root = s_.session_dir("sess")
    root.mkdir(parents=True)
    (root / "session.json").write_text(json.dumps({"agent": "codex", "name": "work-a"}))
    a, folder = make_folders(tmp_path)
    (folder / "a").write_text("a")
    (folder / "d").mkdir()
    (folder / "d" / "b").write_text("b")
    with pytest.raises(ValueError, match="takes the start and the server"):
        m.cli(["exchange", "--empty"])
    with pytest.raises(ValueError, match="has no folder of nobody"):
        m.cli(["exchange", "work-a", "nobody", "--empty"])
    assert m.cli(["exchange", "work-a", "r2", "--empty"]) == 0
    assert "is empty now (2 entries removed)" in capsys.readouterr().out
    assert folder.is_dir() and list(folder.iterdir()) == []


def test_mcp_exchange_knows_a_run_s_folders_too(tmp_path, capsys):
    a, folder = make_folders(tmp_path, key=None, run="codex-r1")
    assert m.cli(["exchange", "--json"]) == 0
    rows = json.loads(capsys.readouterr().out)["folders"]
    assert [(r["start"], r["kind"]) for r in rows] == [("codex-r1", "exchange")]
    assert m.cli(["exchange", "codex-r1", "--json"]) == 0 and json.loads(capsys.readouterr().out)["folders"]


# --- a folder of yours: its risks where the human sees them -------------------------------------------------------

def test_mcp_show_and_list_carry_the_risks_of_a_folder_of_yours(tmp_path, capsys):
    """The report's axross had `/` as its /work and the launcher's log was the only place that said so."""
    write_config({"axross": definition("/", "ro"), "fine": definition("@exchange"),
                  "mine": {**definition(), "mounts": [{"target": "/work", "host": str(m.own_folder("mine", "/work")),
                                                       "mode": "rw"}]}})
    rows = {row["name"]: row for row in m.server_list()}
    assert any("MCP server axross: mount /work" in text for text in rows["axross"]["folder_warnings"]), rows["axross"]
    assert rows["fine"]["folder_warnings"] == [] and rows["mine"]["folder_warnings"] == []
    assert m.cli(["show", "axross"]) == 0
    assert "warning MCP server axross: mount /work" in " ".join(capsys.readouterr().out.split())  # (fields aligned)


def test_mcp_check_gives_a_default_server_the_folders_of_a_run_of_its_own_and_removes_them(tmp_path, monkeypatch):
    """`mcp check` / `mcp selftest` start each server as a start would: its /work (the exchange folder) is one of a
    check-XXXX run, there while it runs, gone after."""
    write_config({"r2": definition()})
    seen = []
    monkeypatch.setattr(m, "start_problems", lambda a, names, servers, fixes=None: ([], {}, []))

    def ensure(name, a, vpn=None):
        folder = m.session_folder(a, name, "exchange")
        folder.mkdir(parents=True)
        seen.append(folder)
        return "ran"
    monkeypatch.setattr(m, "ensure_running", ensure)
    row = m.check_server("r2", m.definitions(), shake=lambda sock, timeout, **kw: (["open_file"], None))
    assert row["result"] == "ok" and len(seen) == 1
    assert "/exchange/check-" in str(seen[0]) and not seen[0].exists() and not seen[0].parent.parent.exists()


def test_the_list_of_a_session_s_folders_is_bounded_whatever_the_agent_makes_in_mcp(tmp_path, capsys):
    """Review 0.2.80 (e): the agent makes folders in /mcp as it likes, and each one was a row of `mcp exchange --json`
    with its size counted - a hundred thousand of them were megabytes of JSON for the app's page of the session."""
    base = tmp_path / "state" / "sandbox-ai" / "exchange" / "codex-many" / "exchange"
    base.mkdir(parents=True)
    for index in range(m.EXCHANGE_SHOWN + 50):
        (base / f"made{index:04d}").mkdir()
    (base / "r2").mkdir()
    rows = m.exchange_rows("codex-many")
    assert len(rows) == m.EXCHANGE_SHOWN
    assert m.exchange_rows("codex-many", "r2")[0]["server"] == "r2", "one asked for by its name is found all the same"
    assert m.cli(["exchange", "codex-many"]) == 0
    assert f"only the first {m.EXCHANGE_SHOWN}" in capsys.readouterr().out
