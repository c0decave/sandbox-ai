"""Dead-end round R04 (0.2.90 gate): hosts, install, update, doctor - each refusal that left the human with a command
to type elsewhere, now offered and done in place (CLI on a terminal; the app and the web through the same
commands). A stand-in ssh (tests/test_hosts.py's remote fixture) plays the host."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from test_hosts import calls, h, remote  # noqa: F401 - the fixture is used by name

ROOT = Path(__file__).resolve().parents[1]


# --- hosts set: the address, the port, the key, the description and the command changed in place ------------------
# (before: only --update-sudo; the app's Edit said "To change the address, the port or the key: remove the host and
# add it again" - a dead end, while the web's Edit changed them all)

def test_hosts_set_changes_the_address_port_key_and_description(remote):
    lines = []
    assert h.cli(["add", "ct1", "user@ct1.lan", "--update-sudo"], lines.append) == 0
    key = Path(os.environ["HOME"]) / ".ssh" / "id_ct1"
    key.parent.mkdir(exist_ok=True)
    key.write_text("a key file\n")
    key.chmod(0o600)
    assert h.cli(["set", "ct1", "--ssh", "admin@ct1b.lan", "--port", "2222", "--identity", "~/.ssh/id_ct1",
                  "--description", "Proxmox 102"], lines.append) == 0
    entry = h.load()["ct1"]
    assert (entry["ssh"], entry["port"], entry["identity"], entry["description"]) == \
        ("admin@ct1b.lan", 2222, "~/.ssh/id_ct1", "Proxmox 102")
    assert entry["update_sudo"] is True, "what was not named stays"
    assert "admin@ct1b.lan" in lines[-1] and "2222" in lines[-1]
    # "" takes an optional setting out again
    assert h.cli(["set", "ct1", "--identity", "", "--description", "", "--update-sudo", "off"], lines.append) == 0
    entry = h.load()["ct1"]
    assert "identity" not in entry and not entry.get("description") and "update_sudo" not in entry
    # the new target is the one SSH reaches now
    h.run("ct1", ["--version"])
    argv = calls(remote)[-1]
    assert argv[argv.index("--") + 1] == "admin@ct1b.lan"


def test_hosts_set_refuses_a_bad_value_and_nothing_named(remote):
    assert h.cli(["add", "ct1", "user@ct1.lan"], print) == 0
    with pytest.raises(ValueError, match="ssh is"):
        h.cli(["set", "ct1", "--ssh=-oProxyCommand=x"], print)
    with pytest.raises(ValueError, match="name what to change"):
        h.cli(["set", "ct1"], print)
    assert h.load()["ct1"]["ssh"] == "user@ct1.lan"


def test_hosts_add_of_a_name_there_offers_the_change_on_a_terminal(remote, monkeypatch):
    """`hosts add ct1 ...` when ct1 is in the list: on a terminal asked whether to change it to what was typed
    (before: "host ct1 exists; remove it first")."""
    assert h.cli(["add", "ct1", "user@ct1.lan"], print) == 0
    fixes = h.FIXES()
    monkeypatch.setattr(fixes, "on_terminal", lambda: True)
    monkeypatch.setattr(fixes, "answer", lambda question, read=None: "y")
    lines = []
    assert h.cli(["add", "ct1", "root@ct1-new.lan", "--port", "2200"], lines.append) == 0
    entry = h.load()["ct1"]
    assert (entry["ssh"], entry["port"]) == ("root@ct1-new.lan", 2200)
    # declined: nothing changed, the refusal stands
    monkeypatch.setattr(fixes, "answer", lambda question, read=None: "n")
    with pytest.raises(ValueError, match="exists"):
        h.cli(["add", "ct1", "other@x.lan"], lines.append)
    assert h.load()["ct1"]["ssh"] == "root@ct1-new.lan"


# --- doctor: what a fix made possible is asked about right away ---------------------------------------------------

def doctor_module():
    spec = importlib.util.spec_from_file_location("doctor_for_r04", ROOT / "sandbox" / "doctor.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_doctor_asks_about_what_its_fix_made_possible(monkeypatch, capsys):
    """A Mac without Podman: the doctor installs it (asked), and then its machine is missing - asked about right away
    and made, not listed with "asks again when it runs again" (before: the human had to run the doctor again)."""
    d = doctor_module()
    f = d.fixes()
    rounds = iter([
        [("fail", "Podman", "podman: not found", "brew install podman")],
        [("ok", "Podman", "5.7", ""), ("fail", "podman machine", "none", "podman machine init; podman machine start")],
        [("ok", "Podman", "5.7", ""), ("ok", "podman machine", "running", "")]])
    monkeypatch.setattr(d, "checks", lambda backend, url: next(rounds))
    monkeypatch.setattr(f, "on_terminal", lambda: True)
    monkeypatch.setattr(d, "running_names", lambda: [])
    asked = []
    monkeypatch.setattr(d, "fixed", lambda plan, fix_all, asking, **kw: asked.append([i["id"] for i in plan]) or
                        [i["id"] for i in plan])
    monkeypatch.setattr(d.sys, "platform", "darwin")
    assert d.cli(["--plain", "--no-color"]) == 0
    assert asked == [["tool:podman,pasta"], ["host:podman-machine"]], asked
    out = capsys.readouterr().out
    assert "asks about each again when it runs again" not in out


def test_doctor_help_no_longer_says_a_package_is_never_installed():
    done = subprocess.run([str(ROOT / "sandbox-ai"), "doctor", "--help"], capture_output=True, text=True, timeout=60)
    assert "never installed" not in done.stdout and "asked about and done" in " ".join(done.stdout.split())


def test_the_podman_fix_on_a_mac_names_no_linux_package():
    """Homebrew has no passt (pasta is Podman's network helper on Linux; podman machine brings its own): the
    doctor's Podman fix on a Mac was `brew install podman passt`, which fails as a whole."""
    spec = importlib.util.spec_from_file_location("hostinit_for_r04", ROOT / "sandbox" / "hostinit.py")
    hostinit = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(hostinit)
    assert hostinit.install_command(["podman", "pasta"], ("brew", ["brew", "install"])) == ["brew", "install", "podman"]
    assert hostinit.install_command(["podman", "pasta"], ("apt", ["sudo", "apt", "install", "-y"])) == \
        ["sudo", "apt", "install", "-y", "podman", "passt"]
    assert hostinit.install_command(["pasta"], ("brew", ["brew", "install"])) == []


# --- update --install / --apply / --rollback of a system installation: sudo offered on a terminal ----------------

def updates_module():
    spec = importlib.util.spec_from_file_location("updates_for_r04", ROOT / "sandbox" / "updates.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("word", ["--install", "--rollback"])
def test_a_system_installation_s_update_asks_and_runs_it_with_sudo(tmp_path, monkeypatch, word):
    u = updates_module()
    prefix = tmp_path / "opt"
    tree = prefix / "lib/sandbox-ai/versions/0.2.89"
    (tree / "sandbox").mkdir(parents=True)
    (prefix / "bin").mkdir()
    (prefix / "bin/sandbox-ai").write_text("#!/bin/sh\n")
    info = {"kind": "system", "tree": str(tree), "data": str(prefix / "lib/sandbox-ai"), "prefix": str(prefix),
            "package": None}
    monkeypatch.setattr(u, "installation", lambda here=None: info)
    monkeypatch.setattr(u, "installs_by_hand", lambda info, access=None: False)
    monkeypatch.setattr(u, "rollback_target", lambda info: "0.2.88")
    monkeypatch.setattr(u, "kept_versions", lambda info: ("0.2.89", ["0.2.88"]))
    ran, said = [], []
    monkeypatch.setattr(u, "run_here", lambda command: ran.append(command) or 0)
    assert u.main([word], out=said.append, err=said.append, read=lambda q: "y", terminal=True) == 0
    assert ran == [["sudo", str(prefix / "bin/sandbox-ai"), "update", word]]
    # declined, or no terminal: the refusal with its line, nothing run
    ran.clear()
    assert u.main([word], out=said.append, err=said.append, read=lambda q: "", terminal=True) == 1
    assert u.main([word], out=said.append, err=said.append, read=lambda q: "y", terminal=False) == 1
    assert ran == [] and "only root changes" in said[-1]


# --- hosts uninstall: a host with several installations asks which one ---------------------------------------------

def test_hosts_uninstall_asks_which_installation_on_a_terminal(remote, monkeypatch):
    h.save({"ct1": h.check("ct1", {"ssh": "user@ct1"})})
    two = {"installations": [
        {"kind": "user", "version": "0.2.88", "path": "/home/alice/.local/share/sandbox-ai/versions/0.2.88",
         "data": "/home/alice/.local/share/sandbox-ai", "executable": "/home/alice/.local/bin/sandbox-ai"},
        {"kind": "system", "version": "0.2.80", "path": "/opt/sai/lib/sandbox-ai/versions/0.2.80",
         "data": "/opt/sai/lib/sandbox-ai", "executable": "/opt/sai/bin/sandbox-ai"}], "error": None, "uid": 1000}
    monkeypatch.setattr(h, "installations", lambda name, path=None, runner=None: two)
    seen = []
    monkeypatch.setattr(h, "uninstall", lambda name, **kw: seen.append(kw.get("installation_")) or {
        "name": name, "installation": {"kind": "user", "version": "0.2.88", "path": "/x"}, "error": None,
        "dry_run": kw.get("dry_run"), "plan": "the user's own installation", "removed": {"kind": "user"},
        "notes": [], "remaining": []})
    monkeypatch.setattr(h.FIXES(), "on_terminal", lambda: True)
    monkeypatch.setattr(h.FIXES(), "answer", lambda question, read=None: "1")
    monkeypatch.setattr(h.sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr("builtins.input", lambda prompt="": "y")
    lines = []
    assert h.cli(["uninstall", "ct1"], lines.append) == 0, lines
    assert seen == ["user", "user"], seen
    assert any("2 installations" in line for line in lines) and any("1) user 0.2.88" in line for line in lines)


# --- hosts ls: a sandbox-ai there too old to list its folders gets its update offered, then the listing -----------

def test_hosts_ls_of_a_host_too_old_offers_its_update_and_lists(remote, monkeypatch):
    h.save({"ct1": h.check("ct1", {"ssh": "user@ct1"})})
    home = remote["home"]
    (home / ".local/bin/sandbox-ai").write_text(f"""#!{sys.executable}
import json, os, sys
args = sys.argv[1:]
new = os.path.exists(os.path.join(os.environ["HOME"], "updated"))
if args[:2] == ["folder", "browse"] and new:
    print(json.dumps({{"path": "/home/alice", "home": "/home/alice", "parent": "/home", "entries": [
        {{"name": "src", "kind": "dir", "size": None}}], "more": False, "hidden": 0, "problem": None}}))
elif args[:1] == ["folder"]:
    print("sandbox-ai: error: argument command: invalid choice: 'folder'", file=sys.stderr)
    sys.exit(2)
else:
    print("{{}}")
""")
    offered = []

    def update_offered(name, message, again="run it again", **kw):
        offered.append(message)
        (home / "updated").write_text("1")
        return True
    monkeypatch.setattr(h, "update_offered", update_offered)
    lines = []
    assert h.cli(["ls", "ct1"], lines.append) == 0, lines
    assert offered and "too old to list its folders" in offered[0]
    assert any("src/" in line for line in lines), lines


# --- install.sh without Podman: on a terminal the doctor checks the host and offers it -----------------------------

def test_install_sh_without_podman_checks_the_host_on_a_terminal(tmp_path):
    """The end of install.sh said "Podman not found; install it ..., then build the images: sandbox-ai build all" -
    on a terminal now the installed doctor runs and asks about what is missing (here: each declined); without one
    the line as before."""
    import pty
    import select
    import time
    from test_install import environment, install
    if shutil_which("podman", "/usr/bin:/bin"):
        pytest.skip("Podman is installed on this machine")
    master, slave = pty.openpty()
    process = subprocess.Popen(["bash", str(ROOT / "install.sh"), "--user", "--from", str(ROOT), "--no-packages",
                                "--no-app-deps", "--no-app-terminal"], stdin=slave, stdout=subprocess.PIPE,
                               stderr=slave, env=environment(tmp_path), close_fds=True)
    os.close(slave)
    seen, deadline, quiet = b"", time.monotonic() + 300, time.monotonic()
    try:
        while time.monotonic() < deadline:
            ready, _, _ = select.select([master], [], [], 0.5)
            if ready:
                try:
                    chunk = os.read(master, 65536)
                except OSError:
                    chunk = b""
                if not chunk:
                    break
                seen += chunk
                quiet = time.monotonic()
            elif time.monotonic() - quiet > 3 and process.poll() is None:  # (it waits for an answer: declined)
                os.write(master, b"n\n")
                quiet = time.monotonic()
            if process.poll() is not None and not ready:
                break
        process.wait(timeout=60)
    finally:
        os.close(master)
        process.stdout.close()
    said = seen.decode("utf-8", "replace")
    (tmp_path / "said.txt").write_text(said)
    assert process.returncode == 0, said[-3000:]
    assert "checking this host (sandbox-ai doctor)" in said and "Podman" in said, said[-3000:]
    assert "then build the images: sandbox-ai build all" not in said
    # without a terminal: one line, nothing run
    (tmp_path / "plain").mkdir()
    result = install(tmp_path / "plain", "--from", str(ROOT), "--no-packages")
    assert result.returncode == 0 and "Podman not found; install it" in result.stderr
    assert "checking this host" not in result.stderr


def shutil_which(name, path):
    import shutil
    return shutil.which(name, path=path)


# --- hosts install local: this machine's own way offered (a checkout installed, an installation updated) ----------

def test_hosts_install_local_offers_this_machines_own_way(remote, monkeypatch):
    ran = []
    fixes = h.FIXES()
    monkeypatch.setattr(fixes, "on_terminal", lambda: True)
    monkeypatch.setattr(fixes, "answer", lambda question, read=None: "y")
    monkeypatch.setattr(fixes, "run_one", lambda command, terminal=False: (ran.append(command) or 0, []))
    assert h.cli(["install", "local"], print) == 0
    root = Path(h.__file__).resolve().parent.parent
    assert ran == [["bash", str(root / "install.sh"), "--from", str(root)]] if (root / ".git").exists() else \
        ran == [["sandbox-ai", "update"]], ran
    # without a terminal: the refusal as before
    monkeypatch.setattr(fixes, "on_terminal", lambda: False)
    with pytest.raises(ValueError, match="installs with install.sh itself"):
        h.cli(["install", "local"], print)


def test_install_now_of_a_checkout_asks_and_updates_it(tmp_path, monkeypatch):
    u = updates_module()
    info = {"kind": "checkout", "tree": str(tmp_path), "data": None, "prefix": None, "package": None}
    monkeypatch.setattr(u, "installation", lambda here=None: info)
    ran, said = [], []
    monkeypatch.setattr(u, "run_here", lambda command: ran.append(command) or 0)
    assert u.main(["--install"], out=said.append, err=said.append, read=lambda q: "", terminal=True) == 0
    assert ran and ran[0][-2:] == ["update", "--yes"] and ran[0][-3].endswith("main.py"), ran
    ran.clear()
    assert u.main(["--install"], out=said.append, err=said.append, read=lambda q: "n", terminal=True) == 1
    assert ran == []


def test_the_webs_add_of_a_name_in_the_list_offers_the_change():
    """The web's Add a host: "host ct1 exists" from the service is answered with the change (its Edit's API, asked
    first), as the CLI and the app do (remote parity)."""
    script = (ROOT / "sandbox/web/app.js").read_text()
    at = script.index("{host} is in the list already: change it to {ssh}?")
    near = script[at - 800:at + 600]
    assert "exists`" in near and "/api/hosts/${encodeURIComponent(body.name)}" in near and "confirm: true" in near
    for lang in ("lang/fi.js", "lang/pl.js", "i18n.js"):
        assert "{host} is in the list already: change it to {ssh}?" in (ROOT / "sandbox/web" / lang).read_text()
