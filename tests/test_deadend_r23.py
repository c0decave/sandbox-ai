"""Dead-end round R23 (0.2.90 gate, third pass over hosts, install, update, doctor, uninstall): what refused or
failed there and left the human with nothing to press - now offered and done in place (CLI, app, web, a host)."""
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

NO_BUS = "Failed to connect to bus: No medium found"


def cli_host(tmp_path, path="/usr/bin:/bin"):
    """A user of this machine without a systemd user session (an SSH login without linger, a container): systemctl
    --user says NO_BUS; no sudo, no terminal."""
    home, bin_dir = tmp_path / "home", tmp_path / "bin"
    home.mkdir()
    bin_dir.mkdir()
    (bin_dir / "systemctl").write_text(f'#!/bin/sh\necho "{NO_BUS}" >&2\nexit 1\n')
    (bin_dir / "systemctl").chmod(0o755)
    env = {"PATH": f"{bin_dir}:{path}" if path else str(bin_dir), "HOME": str(home), "XDG_CONFIG_HOME": str(tmp_path / "config"),
           "XDG_STATE_HOME": str(tmp_path / "state"), "XDG_DATA_HOME": str(tmp_path / "data"),
           "XDG_CACHE_HOME": str(tmp_path / "cache"), "LANG": "C.UTF-8", "SANDBOX_AI_NO_AUTO_BUILD": "1"}

    def run(*args):
        return subprocess.run([sys.executable, "-I", str(ROOT / "sandbox" / "main.py"), *args], capture_output=True,
                              text=True, env=env, timeout=120, stdin=subprocess.DEVNULL)
    return run, tmp_path


# --- F1: the update mode set, its timer not made (no systemd user session): said as "Saved." in app and web ---------

def test_update_mode_without_a_user_session_fails_with_the_linger_fix_on_lines_of_its_own(tmp_path):
    run, base = cli_host(tmp_path)
    done = run("update", "mode", "notify", "--json")
    assert done.returncode == 1, (done.stdout, done.stderr)
    said = done.stderr
    assert "its timer is not" in said and NO_BUS in said
    assert "\nWhat fixes it (copy these lines), then turn it on again:\n  sudo loginctl enable-linger " in said, said
    assert "?What fixes it" not in said and "?  sudo" not in said, "the block's lines are kept, never ?-joined"
    defaults = json.loads((base / "config" / "sandbox-ai" / "defaults.json").read_text())
    assert defaults["update_mode"] == "notify", "the mode chosen is kept: only the timer waits for the fix"


def test_update_mode_without_systemctl_at_all_stays_a_note(tmp_path):
    run, base = cli_host(tmp_path, path="")  # (no systemctl on PATH: a machine without systemd)
    (base / "bin" / "systemctl").unlink()
    done = run("update", "mode", "notify", "--json")
    assert done.returncode == 0, done.stderr
    assert any("no timer" in line for line in json.loads(done.stdout)["said"]), "nothing to fix here: a note"


def test_the_web_offers_the_linger_fix_of_an_update_mode_and_sets_it_again(tmp_path):
    from test_web import w
    run, _ = cli_host(tmp_path)
    done = run("update", "mode", "notify", "--json")
    code, params = w.failure_code(["update", "mode", "notify", "--json"], done.returncode, done.stderr, host="local")
    assert code == "fix-there", (code, params, done.stderr)
    assert params["commands"].startswith("sudo loginctl enable-linger ")


def load(name):
    import importlib.util
    spec = importlib.util.spec_from_file_location(f"{name}_for_r23", ROOT / "sandbox" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


LINGER_SAID = ("sandbox-ai update mode: update mode notify is set, but its timer is not: systemctl --user "
               "daemon-reload: " + NO_BUS + " - no systemd session of your user runs here: the timer needs one\n"
               "What fixes it (copy these lines), then turn it on again:\n  on nas: sudo loginctl enable-linger u\n")


@pytest.mark.parametrize("answer", [0, None])
def test_hosts_update_mode_whose_timer_waits_for_linger_offers_the_mode_again_on_a_terminal_there(
        tmp_path, monkeypatch, answer):
    """`hosts update nas --mode notify` said the host's refusal as one line with "copy these lines" in it: on a
    terminal the mode is set again there now, in this terminal - the host asks for the linger fix itself (sudo asks
    for the password there) and makes the timer; then its state is read again."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    h = load("hosts")
    h.save({"nas": h.check("nas", {"ssh": "u@nas", "port": 22})})
    made = {"timer": False}
    asked = []

    def run(name, args, **kwargs):
        assert args[:3] == ["update", "mode", "notify"] and "--json" in args
        if not made["timer"]:
            return 1, "", LINGER_SAID
        return 0, json.dumps({"mode": "notify", "timer": {"installed": True}}), ""
    monkeypatch.setattr(h, "run", run)

    class Fixes:
        @staticmethod
        def on_terminal():
            return True

        @staticmethod
        def next_offered(what, command, **kwargs):
            asked.append((what, command))
            if answer == 0:
                made["timer"] = True
            return answer
    monkeypatch.setattr(h, "FIXES", lambda: Fixes)
    said = []
    status = h.cli(["update", "nas", "--mode", "notify"], out=said.append)
    assert asked and asked[0][1] == ["sandbox-ai", "hosts", "run", "nas", "--", "update", "mode", "notify"], asked
    if answer == 0:
        assert status == 0 and said == ["nas: update mode notify, timer made"], said
    else:  # declined: the refusal stands, error status
        assert status == 1 and "its timer is not" in said[0], said


# --- F4: sandbox-ai.app started from its disk image: "drag it into Applications, start it from there and update" ---

def app_at(folder, version="1.0.0"):
    """A sandbox-ai.app at FOLDER (its tree, its command line)."""
    tree = folder / "Contents" / "Resources" / "sandbox-ai"
    (tree / "sandbox").mkdir(parents=True)
    (tree / "sandbox" / "agent_sandbox.py").write_text(f'"""x"""\n__version__ = "{version}"\n')
    (tree / "PACKAGING").write_text("macos-app\n")
    (folder / "Contents" / "MacOS").mkdir(parents=True)
    (folder / "Contents" / "MacOS" / "sandbox-ai").write_text("#!/bin/sh\nexit 0\n")
    (folder / "Contents" / "MacOS" / "sandbox-ai").chmod(0o755)
    return tree


@pytest.mark.parametrize("there", ["nothing", "older-app", "something-else", "not-writable"])
def test_an_app_on_its_disk_image_is_copied_into_applications_and_updated_there(tmp_path, monkeypatch, there):
    U = load("updates")
    pu = U.packages()
    moved = tmp_path / "private/var/folders/x/AppTranslocation/ABC/d/sandbox-ai.app"
    tree = app_at(moved)
    info = {"kind": "package", "package": "macos-app", "tree": str(tree), "data": None, "prefix": None}
    applications = tmp_path / "Applications"
    applications.mkdir()
    monkeypatch.setattr(pu, "APPLICATIONS", applications)
    home = tmp_path / "home"
    home.mkdir()
    place = applications / "sandbox-ai.app"
    if there == "older-app":
        app_at(place, "0.9.0")
    elif there == "something-else":
        (place / "Contents").mkdir(parents=True)  # (not a sandbox-ai.app: never touched; ~/Applications then)
    elif there == "not-writable":
        applications.chmod(0o555)
    path, why = pu.target(info, {"HOME": str(home)})
    assert path is None and pu.DISK_IMAGE_SAID in why, "it cannot replace itself where it runs"
    ran, asked = [], []
    status = U.into_applications_offered(info, ["--version", "1.1.0"], read=lambda q: asked.append(q) or "",
                                         terminal=True, run=lambda words: ran.append(words) or 0,
                                         environ={"HOME": str(home)}, out=lambda line: None)
    applications.chmod(0o755)
    want = place if there in ("nothing", "older-app") else home / "Applications" / "sandbox-ai.app"
    assert status == 0 and len(asked) == 1 and str(want.parent) in asked[0], (asked, ran)
    assert ran == [[str(want / "Contents" / "MacOS" / "sandbox-ai"), "update", "--version", "1.1.0"]]
    assert (want / "Contents" / "Resources" / "sandbox-ai" / "sandbox" / "agent_sandbox.py").is_file()
    if there == "older-app":
        assert '"0.9.0"' in (want / "Contents/Resources/sandbox-ai/sandbox/agent_sandbox.py").read_text(), \
            "the sandbox-ai.app there is updated by its own update, not copied over"
    if there == "something-else":
        assert not (place / "Contents" / "MacOS").exists(), "another thing of that name is never touched"
    assert moved.is_dir(), "the app on the disk image stays as it is"
    # declined, or no terminal: nothing copied, nothing run
    ran.clear()
    for kwargs in ({"terminal": True, "read": lambda q: "n"}, {"terminal": False}):
        assert U.into_applications_offered(info, [], run=lambda words: ran.append(words) or 0,
                                           environ={"HOME": str(tmp_path / "other")}, **kwargs) is None
    assert ran == []


def test_package_main_of_an_app_on_its_disk_image_offers_the_copy(tmp_path, monkeypatch):
    U = load("updates")
    info = {"kind": "package", "package": "macos-app", "tree": "/Volumes/sandbox-ai/sandbox-ai.app/Contents/"
            "Resources/sandbox-ai", "data": None, "prefix": None}
    monkeypatch.setattr(U, "installation", lambda: info)
    offered = []
    monkeypatch.setattr(U, "into_applications_offered", lambda info_, argv, **k: offered.append(argv) or 0)
    said = []
    assert U.package_main([], out=said.append, err=said.append) == 0
    assert offered == [[]] and U.packages().DISK_IMAGE_SAID in said[0], said


# --- F5: update --apply of a git checkout named `sandbox-ai update` to type (--install asked, --apply did not) -------

@pytest.mark.parametrize("words", [["--apply"], ["--install"]])
def test_apply_or_install_of_a_checkout_offers_its_own_update(tmp_path, monkeypatch, words):
    U = load("updates")
    info = {"kind": "checkout", "tree": str(ROOT), "data": None, "prefix": None, "package": None}
    monkeypatch.setattr(U, "installation", lambda here=None: info)
    ran, asked = [], []
    monkeypatch.setattr(U, "run_here", lambda command: ran.append(command) or 0)
    said = []
    status = U.main(words, out=said.append, err=said.append, read=lambda q: asked.append(q) or "y", terminal=True)
    assert status == 0 and len(asked) == 1 and "git pull --ff-only" in asked[0], (said, asked)
    assert ran and ran[0][-2:] == ["update", "--yes"]
    ran.clear()
    assert U.main(words, out=said.append, err=said.append, read=lambda q: "n", terminal=True) == 1 and ran == []


# --- F7: hosts install --download on a host that cannot reach the release server -----------------------------------

@pytest.mark.parametrize("yes", [True, False])
def test_hosts_install_download_without_the_release_server_offers_this_machines_copy(tmp_path, monkeypatch, yes):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    h = load("hosts")
    h.save({"nas": h.check("nas", {"ssh": "u@nas", "port": 22})})
    calls, asked = [], []

    def install(name, mode, prefix, sudo, source, release, **kwargs):
        calls.append(source)
        if source == "download":
            return {"name": name, "error": "install.sh on nas ended with exit status 1: install.sh: cannot reach "
                                           "api.github.com: [Errno 111] Connection refused", "notes": []}
        return {"name": name, "installed": "0.2.90", "mode": "user", "error": None, "notes": []}
    monkeypatch.setattr(h, "install", install)
    monkeypatch.setattr(h, "install_lines", lambda result: [result.get("error") or "nas: installed"])

    class Fixes:
        YES = ("", "y", "yes", "j", "ja")

        @staticmethod
        def on_terminal():
            return True

        @staticmethod
        def answer(question, read=None):
            asked.append(question)
            return "y" if yes else "n"
    monkeypatch.setattr(h, "FIXES", lambda: Fixes)
    said = []
    status = h.cli(["install", "nas", "--user", "--download"], out=said.append)
    assert len(asked) == 1 and "--from-here" in asked[0], asked
    assert calls == (["download", "here"] if yes else ["download"])
    assert status == (0 if yes else 1) and said[-1] == ("nas: installed" if yes else said[0]), said


# --- F8: a .pyz, AppImage or pip installation in a folder you cannot write: "run the update ... sudo -H ..." --------

def test_a_package_in_a_folder_you_cannot_write_offers_its_update_as_root(tmp_path, monkeypatch):
    U = load("updates")
    pu = U.packages()
    folder = tmp_path / "opt"
    folder.mkdir()
    pyz = folder / "sandbox-ai.pyz"
    pyz.write_text("zip")
    info = {"kind": "package", "package": "pyz", "tree": str(tmp_path / "tree"), "data": None, "prefix": None}
    monkeypatch.setenv("SANDBOX_AI_PACKAGE", str(pyz))
    monkeypatch.setattr(U, "installation", lambda here=None: info)
    monkeypatch.setattr(pu, "writable", lambda path, access=None: Path(path) != folder)
    path, why = pu.target(info)
    assert path is None and pu.OWNER_SAID in why
    ran, asked = [], []
    monkeypatch.setattr(U, "run_here", lambda command: ran.append(command) or 0)
    monkeypatch.setattr(U, "asked", lambda question, read=None, terminal=None: asked.append(question) or True)
    said = []
    assert U.package_main(["--version", "1.2.3"], out=said.append, err=said.append) == 0, said
    assert ran == [["sudo", "-H", str(pyz), "update", "--version", "1.2.3"]], ran
    assert "[y/N]" in asked[0], "root's: an explicit yes"
    ran.clear()
    monkeypatch.setattr(U, "asked", lambda question, read=None, terminal=None: False)
    assert U.package_main([], out=said.append, err=said.append) == 1 and ran == []


# --- Live bug 2026-12-29: Update what runs there… closed mid-run ended it (the web terminal's SIGHUP, the app's
# --- window, a terminal), and a second Update all started a parallel run ------------------------------------------

def gated_host(tmp_path):
    """A host (live_fakes.Host) with an outdated claude image whose build waits for the file GATE."""
    import time
    from live_fakes import Host
    host = Host(tmp_path / "h")
    host.add_image("localhost/claude-sandbox:latest", labels={"sandbox-ai.build-hash": "0" * 64})
    gate, wrapper = tmp_path / "gate", tmp_path / "gated-bin"
    wrapper.mkdir()
    (wrapper / "podman").write_text(f'#!/bin/sh\nfor word in "$@"; do [ "$word" = build ] && '
                                    f'while [ ! -e "{gate}" ]; do sleep 0.1; done; done\nexec "{host.bin}/podman" "$@"\n')
    (wrapper / "podman").chmod(0o755)
    host.env["PATH"] = f"{wrapper}:{host.env['PATH']}"

    def until(test, seconds=60):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if test():
                return True
            time.sleep(0.2)
        return False
    return host, gate, until


def test_e2e_an_update_whose_follower_is_closed_goes_on_and_a_second_one_follows_it(tmp_path):
    import signal
    import time
    host, gate, until = gated_host(tmp_path)
    run_file = host.home / ".local/state/sandbox-ai/outdated-run.json"
    first = host.popen("outdated", "--update", "--yes", "--background", "--json", start_new_session=True)
    assert until(lambda: run_file.exists() and "building claude" in run_file.read_text()), \
        "the update in the background began the build"
    os.killpg(first.pid, signal.SIGHUP)  # (the web page's terminal closed, the app's window, an ssh that dropped)
    first.communicate(timeout=30)
    listed = json.loads(host.run("outdated", "--json", timeout=120).stdout)
    assert listed["running"] and "image 1 of 1: building claude" in listed["running"]["line"], \
        "closing the follower never ended the update: the list names it, with what it does now"
    verbose = host.run("version", "--verbose", timeout=120).stdout
    assert "updating: image 1 of 1: building claude (sandbox-ai outdated --follow)" in verbose, verbose
    assert load("hosts").installation(verbose)["updating"] == "image 1 of 1: building claude", \
        "the Hosts page's row (app and web) reads it from its status"
    second = host.popen("outdated", "--update", "--yes", "--json")  # (a second Update all while it runs)
    time.sleep(2)  # (it is following now: its lines come as the update says them)
    gate.write_text("")
    out, err = second.communicate(timeout=300)
    assert second.returncode == 0, out + err
    assert "an update runs here already" in err and "following it, no second one" in err, err
    assert "image 1 of 1: claude built" in err, "the one that follows sees what the update says"
    result = json.loads(out)
    assert [(row["name"], row["status"]) for row in result["done"]["images"]] == [("claude", "updated")], result
    assert result["items"] == [] and result["running"] is None
    assert len([call for call in host.builds() if "build" in call]) == 1, "never a second build beside it"
    followed = host.run("outdated", "--follow", "--json", timeout=120)
    assert followed.returncode == 0 and "no update runs here now" in followed.stderr, followed.stderr


def test_follow_shows_the_update_another_process_runs_and_its_result(tmp_path, monkeypatch):
    import threading
    import time
    o = load("outdated")
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setattr(o, "FOLLOW_EVERY", 0.05)
    run = o.UpdateRun(["image"], out=lambda text: None)
    assert run.got
    run.say("sandbox-ai outdated: image 3 of 14: building codex (sandbox-ai build codex)")
    assert o.running_update()["line"].endswith("image 3 of 14: building codex (sandbox-ai build codex)")
    assert not o.UpdateRun(["image"]).got, "one at a time"

    def ending():
        time.sleep(0.3)
        run.say("sandbox-ai outdated: image 3 of 14: codex built")
        run.end({"images": [{"name": "codex", "status": "updated", "detail": ""}], "running": [], "restarted": [],
                 "errors": []})
    threading.Thread(target=ending).start()
    said = []
    done = o.follow(said.append, told=False)
    assert said[-1] == "sandbox-ai outdated: image 3 of 14: codex built" and said[0].endswith("building codex "
                                                                                              "(sandbox-ai build codex)")
    assert done["images"][0]["name"] == "codex" and o.running_update() is None


def test_stop_ends_the_update_in_the_background_with_its_builds(tmp_path):
    host, gate, until = gated_host(tmp_path)
    run_file = host.home / ".local/state/sandbox-ai/outdated-run.json"
    follower = host.popen("outdated", "--update", "--yes", "--background", "--json")
    assert until(lambda: run_file.exists() and "building claude" in run_file.read_text())
    pid = json.loads(run_file.read_text())["pid"]
    stop = host.run("outdated", "--stop", "--json", timeout=60)
    assert stop.returncode == 0 and json.loads(stop.stdout) == {"stopped": True}, stop.stderr
    out, err = follower.communicate(timeout=60)
    assert follower.returncode == 1 and "ended with" in err, err  # (the follower says it ended without its result)
    assert until(lambda: not Path(f"/proc/{pid}").exists() or "zombie" in Path(f"/proc/{pid}/status").read_text()
                 .lower(), 10)
    assert json.loads(host.run("outdated", "--json", timeout=120).stdout)["running"] is None
    none = host.run("outdated", "--stop", timeout=60)
    assert none.returncode == 0 and "no update runs here now" in none.stderr + none.stdout


@pytest.mark.parametrize("version, background", [("0.2.91", True), ("0.2.90", False), (None, False)])
def test_the_web_terminal_runs_update_all_in_the_background_where_the_host_knows_it(monkeypatch, version, background):
    from test_web import w
    hosts = w.module("hosts")
    key = tuple(int(p) for p in version.split(".")) if version else None
    monkeypatch.setattr(hosts, "known_version", lambda name, path=None: (version, key) if version else (None, None))
    monkeypatch.setattr(hosts, "older_than", lambda host, since: version if key and key < since else None,
                        raising=False)
    monkeypatch.setattr(hosts, "status_age", lambda host: None, raising=False)
    monkeypatch.setattr(hosts, "load", lambda *a, **k: {"ct1": {"ssh": "u@host", "port": 22}})
    assert w.tool_command("outdated-update", {"host": "ct1"})[-1:] == (["--background"] if background else ["--yes"])
    assert w.tool_command("outdated-update", {"host": "local"})[-1] == "--background", "this machine's knows it"
    assert w.tool_command("outdated-follow", {"host": "local"}) == ["outdated", "--follow"]
    older = w.newer_needed("ct1", ["outdated", "--follow"])
    assert (older is None) == (background or version is None), older


NODE = pytest.mark.skipif(not __import__("shutil").which("node"), reason="needs node")

RUNNING_DRIVER = r"""
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "ct1"; state.page = "doctor"; state.hosts = [{ name: "local", kind: "local" }, { name: "ct1", kind: "ssh", ssh: "u@host" }];', context);
  const opened = [];
  context.__opened = opened;
  vm.runInContext('openTerminal = (params, title) => { globalThis.__opened.push(params); };', context);
  answer = (method, path) => path.endsWith("/outdated") ? { items: [{ kind: "image", name: "codex", what: "x", command: "sandbox-ai build codex" }], modes: {}, running: { line: "sandbox-ai outdated: image 3 of 14: building codex (sandbox-ai build codex)", text: "image 3 of 14: building codex", started: 1 } } : {};
  const main = document.createElement("main");
  context.__m = main;
  await vm.runInContext('outdatedSection(__m, "ct1", () => true)', context);
  await settle();
  result.text = main.textContent;
  const button = (texts) => main.all().find(n => n.tagName === "button" && texts.includes(n.textContent));
  button(["Update all…"]).fire("click"); await settle();
  result.afterAll = opened.slice();
  button(["Show its progress"]).fire("click"); await settle();
  result.opened = opened.slice();
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@NODE
def test_the_web_list_of_a_host_shows_the_update_that_runs_there_and_follows_it(tmp_path):
    from test_web import FAKE_DOM, run_driver
    result = run_driver(tmp_path, FAKE_DOM + RUNNING_DRIVER, "outdated-running")
    assert "Updating… image 3 of 14: building codex" in result["text"], result
    assert result["afterAll"] == [{"host": "ct1", "kind": "outdated-follow"}], "Update all follows it: no second run"
    assert result["opened"][-1] == {"host": "ct1", "kind": "outdated-follow"}


def test_an_ended_update_is_not_running_while_another_process_looks_at_the_lock(tmp_path, monkeypatch):
    """CI #261: the update in the background ended (its run says so) and, reading the list once more, held the lock
    for its own look (running_update takes it to see whether it is free) - a follower looking just then named the
    ended update as running in its answer. An ended run is never running; one that runs is, as before."""
    o = load("outdated")
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    run = o.UpdateRun(["image"], out=lambda text: None)
    assert run.got
    run.say("sandbox-ai outdated: image 1 of 1: building claude (sandbox-ai build claude)")
    assert o.running_update()["line"].startswith("sandbox-ai outdated: image 1 of 1: building claude")
    run.end({"images": [], "running": [], "restarted": [], "errors": []})
    look = o.run_lock()  # (another process's look at the lock, just then)
    assert look.got
    try:
        assert o.running_update() is None, "an ended update is not running"
    finally:
        look.release()
    assert o.running_update() is None
