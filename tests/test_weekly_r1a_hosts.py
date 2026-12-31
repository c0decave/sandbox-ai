"""Weekly bug-class review 2026-12-27, R1-A (class B2, version skew, x launcher/CLI): whether a host's sandbox-ai is
too old for a command is its version's to say, never the words of its refusal alone. Before, every command that asks
a host read "invalid choice" / "unrecognized arguments" as "older": a host of the same or a newer version that
refused a typo was offered its update (which cannot help), and main's "unknown command 'toolchain'" of a host before
toolchains was never recognised (no update offered, its raw line shown). One recogniser now, hosts.too_old_there."""
import importlib.util
from pathlib import Path
import re
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name):
    spec = importlib.util.spec_from_file_location(f"{name}_for_weekly_r1a", ROOT / "sandbox" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def h(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    hosts = load("hosts")
    hosts.save({"ct1": hosts.check("ct1", {"ssh": "user@ct1", "port": 22})})
    return hosts


HERE = None


def host_of(h, monkeypatch, version, said):
    """Host ct1 whose sandbox-ai is VERSION ("same": this one's) and answers every command but `version --verbose`
    with SAID (exit status 2). The commands it was asked: the list returned."""
    version = h.module_version() if version == "same" else version
    asked = []

    def run(name, args, **kwargs):
        asked.append(list(args))
        if args[:2] == ["version", "--verbose"]:
            return 0, f"sandbox-ai {version}\ninstalled in: /home/u/.local/share/sandbox-ai/versions/{version}\n", ""
        return 2, "", said
    monkeypatch.setattr(h, "run", run)
    return asked


UNKNOWN = "sandbox-ai: unknown command 'toolchain' (did you mean tools?); see sandbox-ai --help\n"
TYPO = ("usage: sandbox-ai packages [-h] {list,check} ...\nsandbox-ai packages: error: argument command: invalid "
        "choice: 'lst' (choose from 'list', 'check')\n")


def test_an_older_hosts_unknown_command_is_too_old_and_its_update_offered(h, monkeypatch):
    host_of(h, monkeypatch, "0.2.70", UNKNOWN)
    offered = []
    monkeypatch.setattr(h, "update_offered", lambda name, message, **k: offered.append((name, message)) or False)
    status, _, err = h.run_updated("ct1", ["toolchain", "list", "--json"])
    assert status == 2 and offered and offered[0][0] == "ct1", offered
    assert h.too_old_there("ct1", 2, "", UNKNOWN) is True


def test_a_host_of_this_version_that_refused_a_typo_is_not_too_old(h, monkeypatch):
    asked = host_of(h, monkeypatch, "same", TYPO)
    offered = []
    monkeypatch.setattr(h, "update_offered", lambda name, message, **k: offered.append(name) or True)
    h.run_updated("ct1", ["packages", "lst"])
    assert offered == [], "a host as new as this one was offered an update for a typo"
    assert ["version", "--verbose"] in asked  # (its version asked, not its words believed)
    newer = host_of(h, monkeypatch, "9.0.0", TYPO)
    assert h.too_old_there("ct1", 2, "", TYPO) is False and newer


def test_a_kept_older_version_is_asked_again_before_it_is_believed(h, monkeypatch):
    """A host updated since its last status: its kept version says older, the host says this one's - not too old."""
    host_of(h, monkeypatch, "same", TYPO)
    with h.status_lock():
        h.save_statuses({"ct1": {"name": "ct1", "version": "0.1.50", "ssh": "user@ct1", "port": 22,
                                 "checked": 1, "available": None, "update": None, "error": None, "fixed": []}})
    assert h.too_old_there("ct1", 2, "", TYPO) is False


@pytest.mark.parametrize("version, said, offered_too", [("0.2.70", UNKNOWN, True), ("same", TYPO, False)])
def test_hosts_run_judges_by_the_hosts_version(h, monkeypatch, version, said, offered_too):
    """`hosts run ct1 -- toolchain list` on a host before toolchains: main's "unknown command" (not argparse's) went
    unread - its raw line, no update. A typo on a host as new as this one: no update offered."""
    host_of(h, monkeypatch, version, said)
    runs, offered = [], []
    monkeypatch.setattr(h.subprocess, "run", lambda command, **k: runs.append(command) or SimpleNamespace(
        returncode=2, stdout="", stderr=""))
    monkeypatch.setattr(h, "update_offered", lambda name, message, **k: offered.append(name) or False)
    words = ["toolchain", "list"] if said is UNKNOWN else ["packages", "lst"]
    h.cli(["run", "ct1", "--", *words], out=lambda line: None)
    assert bool(offered) is offered_too, offered


def test_outdated_on_an_older_host_offers_its_update_and_not_on_one_as_new(h, monkeypatch):
    outdated = load("outdated")
    monkeypatch.setattr(outdated, "load_module", lambda name: h if name == "hosts" else load(name))
    for version, offered_too in (("0.2.70", True), ("same", False)):
        host_of(h, monkeypatch, version, "sandbox-ai outdated: error: unrecognized arguments: --only=image\n")
        monkeypatch.setattr(h, "run_lines", lambda name, args, say, timeout=None: h.run(name, args))
        offered = []
        monkeypatch.setattr(h, "update_offered", lambda name, message, **k: offered.append(name) or False)
        outdated.on_host("ct1", ["outdated", "--json", "--only=image"], lambda line: None)
        assert bool(offered) is offered_too, (version, offered)


# The files that may hold the words themselves: the one recogniser (hosts_02: TOO_OLD_SAID, too_old_there), main (it
# says them); once each: the update path of a host itself (hosts_01: "invalid choice: 'update'" picks the other way
# to update - from this machine's copy - which works for any version: no update advised wrongly), argv's comment in
# hosts.py. The web interface's own sites are the web review's (R3-A).
WORDS = re.compile(r"invalid choice|unrecognized arguments|unknown command")
WHOLE = {"hosts_02_install_cli.py", "main.py", "helpstyle.py"}  # (helpstyle: says the words, argparse's refusal)
ONCE = {"hosts_01_installations_status.py": 1, "hosts.py": 1,
        # (say them, read nothing: net allow's docstring of argparse's refusal - cli review R5; a command's own
        # "unrecognized arguments" with its usage line - cli review R3)
        "net_03_relay_parser_keep_main.py": 1, "starts_02_packs_list_commands.py": 1}


def test_no_command_reads_too_old_from_the_words_alone():
    found = {}
    for path in sorted((ROOT / "sandbox").glob("*.py")):
        if path.name.startswith("webui") or path.name in WHOLE:
            continue
        hits = [f"{path.name}:{number}: {line.strip()}" for number, line in enumerate(path.read_text().splitlines(), 1)
                if WORDS.search(line) and not line.strip().startswith("#")]
        if len(hits) > ONCE.get(path.name, 0):
            found[path.name] = hits
    assert not found, "\n".join(line for hits in found.values() for line in hits)


# --- B1: under sudo, every command that makes images goes to the user's own store (not only build/outdated/update) --

def test_every_command_that_makes_images_counts_under_sudo():
    """`sudo sandbox-ai mcp add|update|pull|import|image-load`, `images recipe|new|extend|pull|build-image|derive` and
    `toolchain add|update` pulled, built or unpacked into root's store (root's HOME) - which no sandbox of the user's
    looks in; only build, outdated and update --all ran as SUDO_USER (B1.24, 2026-12-26)."""
    au = load("allusers")
    for command, words in (("mcp", ["add", "fetch"]), ("mcp", ["update", "fetch"]), ("mcp", ["pull", "fetch"]),
                           ("mcp", ["import", "-"]), ("mcp", ["image-load", "ref"]),
                           ("images", ["recipe", "gcc", "--from", "claude"]),
                           ("images", ["new", "x", "--from", "claude"]),
                           ("images", ["extend", "claude"]), ("images", ["pull", "docker.io/library/alpine"]),
                           ("images", ["build-image", "x", "Containerfile"]), ("images", ["derive", "x", "y"]),
                           ("toolchain", ["add", "go"]), ("toolchain", ["update"])):
        assert au.builds_images(command, words), (command, words)
    for command, words in (("mcp", ["list"]), ("mcp", ["add", "--help"]), ("images", ["list"]),
                           ("toolchain", ["list"]), ("images", ["pull", "--podman-url", "unix:///x", "r"])):
        assert not au.builds_images(command, words), (command, words)


@pytest.mark.skipif(__import__("os").geteuid() != 0, reason="sudo's case is root's: ./sandbox-ai must run as root")
@pytest.mark.parametrize("words", [["mcp", "pull", "fetch"], ["images", "pull", "docker.io/library/alpine:3"],
                                   ["toolchain", "add", "go", "--yes"]])
def test_e2e_no_image_or_toolchain_goes_into_roots_store_under_sudo(tmp_path, words):
    import os
    import sys
    sys.path.insert(0, str(ROOT / "tests"))
    from live_fakes import Host
    from test_sudo_user_images import sudo_env
    au = load("allusers")
    host = Host(tmp_path / "h")
    if au.copy_problem(au.HERE, 0, os.path.realpath(sys.executable)) is None:
        pytest.skip("this checkout could be root's own copy here: it would run as alice")
    done = host.run(*words, env=sudo_env(host, tmp_path), timeout=300)
    assert done.returncode == 1, done.stdout + done.stderr
    assert f"sandbox-ai {words[0]}: error: nothing built: the images are alice's" in done.stderr, done.stderr
    assert not [call for call in host.calls() if call[:1] in (["pull"], ["build"], ["load"])], host.calls()


def test_under_sudo_an_mcp_add_runs_as_the_user_in_the_folder_it_was_given(tmp_path, monkeypatch):
    """In process (as tests/test_sudo_user_images.py): `sudo sandbox-ai mcp add fetch` runs as alice, in the folder
    sudo was run in (a relative --mount or --file is the one meant), not in root's store."""
    import os
    import sys
    au = load("allusers")
    home = tmp_path / "home" / "alice"
    home.mkdir(parents=True)
    passwd = tmp_path / "passwd"
    passwd.write_text(f"alice:x:1000:1000:alice:{home}:/bin/sh\nroot:x:0:0:root:/root:/bin/sh\n")
    monkeypatch.setenv(au.PASSWD_ENV, str(passwd))
    monkeypatch.setenv("SUDO_USER", "alice")
    monkeypatch.delenv(au.EUID_ENV, raising=False)
    monkeypatch.setattr(au.os, "geteuid", lambda: 0)
    monkeypatch.setattr(au, "own_copy", lambda: (sys.executable, str(au.HERE / "main.py")))
    monkeypatch.setattr(au, "open_home", lambda user: os.open(str(home), os.O_RDONLY))
    monkeypatch.chdir(tmp_path)
    calls, said = [], []
    status = au.for_sudo_user("mcp", ["add", "fetch"], said.append, terminal=True, read=lambda p: "y",
                              runner=lambda *a, **kw: calls.append((a, kw)) or 0)
    assert status == 0 and len(calls) == 1, (status, calls)
    assert calls[0][0] == ("alice", "mcp", ["add", "fetch"]), "as the user, the words as given (no --yes added)"
    assert calls[0][1]["folder"] == str(tmp_path)
    assert any("as alice (sudo)" in line for line in said), said
    assert au.for_sudo_user("mcp", ["list"], said.append, terminal=False, runner=None) is None, "a list is root's"
