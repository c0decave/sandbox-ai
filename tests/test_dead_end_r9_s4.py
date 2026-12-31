"""Dead-end round 9, slice 4 (the CLI of hosts, remote, SSH, updates, install, doctor, outdated, images, build, gc,
uninstall): where these commands met a next step sandbox-ai can do, they named a command to copy. Each is offered and
done right there now (asked once on a terminal; for programs a flag or the fix in the JSON) - tested through the
commands' own entry points, and a scan per pattern so that a new site of it fails."""
import ast
import importlib.util
import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


d = load("sandbox_ai_doctor_r9s4", "doctor.py")


# -- doctor: podman machine (macOS) ------------------------------------------------------------------------------------

STOPPED = ("fail", "podman machine", "podman-machine-default is stopped", "podman machine start podman-machine-default")
ROOTFUL = ("fail", "podman machine", "m1 is rootful",
           "sandbox-ai needs rootless Podman: podman machine stop m1; podman machine set --rootful=false m1")
NONE = ("fail", "podman machine", "none", "podman machine init --rootful=false && podman machine start")
SHARES = ("fail", "podman machine", "m1, rootless, 4 CPUs, 8 GiB; not shared: /Volumes/x",
          "add a volume: podman machine stop; podman machine set -v /Users:/Users (or init with -v)")


def test_doctor_carries_the_machines_commands_as_its_fix(monkeypatch):
    """The web's doctor had them (webui machine_fix); `sandbox-ai doctor` on the Mac named them to copy."""
    monkeypatch.setattr(d, "running_names", lambda: ["work"])
    assert d.fix_of(*STOPPED)["commands"] == [["podman", "machine", "start", "podman-machine-default"]]
    rootful = d.fix_of(*ROOTFUL)
    assert rootful["commands"] == [["podman", "machine", "stop", "m1"],
                                   ["podman", "machine", "set", "--rootful=false", "m1"],
                                   ["podman", "machine", "start", "m1"]], rootful
    assert "every sandbox on this Mac ends" in rootful["security"] and "work" in rootful["security"]
    assert d.fix_of(*NONE)["commands"] == [["podman", "machine", "init", "--rootful=false"],
                                           ["podman", "machine", "start"]]
    assert all(d.fix_of(*check)["verdict"] == "offered" and not d.fix_of(*check)["needed"]
               for check in (STOPPED, ROOTFUL, NONE))
    assert d.fix_of(*SHARES) is None, "a share named only as an example is no fix"


def test_doctor_on_a_terminal_asks_and_starts_the_machine(monkeypatch):
    ran = []
    d.fixed(d.fix_plan([STOPPED]), False, True, read=lambda prompt: "y",
            run_command=lambda command, terminal=False: ran.append(list(command)) or (0, ""))
    assert ran == [["podman", "machine", "start", "podman-machine-default"]], ran


def test_doctor_json_has_the_machines_fix(monkeypatch, capsys):
    monkeypatch.setattr(d, "checks", lambda backend, podman_url=None: [STOPPED])
    d.cli(["--json"])
    out = json.loads(capsys.readouterr().out)
    assert out[0]["fix"]["commands"] == [["podman", "machine", "start", "podman-machine-default"]]


# -- images: derive, packages, search, build's layers -----------------------------------------------------------------

im = load("sandbox_ai_images_r9s4", "images.py")
DIGEST = "sha256:" + "a" * 64


@pytest.fixture
def images_home(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    (tmp_path / "state" / "sandbox-ai").mkdir(parents=True)
    (tmp_path / "state" / "sandbox-ai" / "exposed.json").write_text("[]")
    monkeypatch.setattr(im, "user_bus", lambda uid=None: True)
    return tmp_path


def record_image(home, name, release):
    path = home / "config" / "sandbox-ai" / "user-images.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    found = json.loads(path.read_text())["images"] if path.exists() else {}
    found[name] = {"kind": "pulled", "ref": f"{name}:latest", "image": f"docker.io/library/{name}@{DIGEST}",
                   "digest": DIGEST, "reviewed": False, "id": "b" * 64, "os": release, "ports": [],
                   "config_user": "", "platform": "linux/amd64"}
    path.write_text(json.dumps({"version": 1, "images": found}))


class Offers:
    """fixes.next_offered stood in for: what was offered; the answers (exit statuses, None = declined)."""

    def __init__(self, answers=(), terminal=True):
        self.answers, self.offered, self.terminal = list(answers), [], terminal
        self.YES = ("", "y", "yes")

    def next_offered(self, what, command, **_):
        self.offered.append((what, list(command)))
        return self.answers.pop(0) if self.answers else None

    def on_terminal(self):
        return self.terminal


def test_images_derive_offers_the_start_with_the_new_image(images_home, monkeypatch):
    """`images derive` said "start it as a service: sandbox-ai claude --service NAME" - the same lines to copy the
    user named for `images recipe` (2026-12-26). Asked once on a terminal and started."""
    record_image(images_home, "redis", {"ID": "alpine", "VERSION_ID": "3.21.0"})
    monkeypatch.setattr(im.services_module(), "build", lambda name, *a, **k: (name, {}))
    offers = Offers([0])
    monkeypatch.setattr(im, "fixes_module", lambda: offers)
    assert im.main(["derive", "redis-tools", "--from", "redis", "--add-os", "curl"], out=lambda line: None) == 0
    assert offers.offered == [("start claude with it as a service",
                               ["sandbox-ai", "claude", "--service", "redis-tools"])]
    offers = Offers([None])
    monkeypatch.setattr(im, "fixes_module", lambda: offers)
    assert im.main(["derive", "redis-2", "--from", "redis", "--add-os", "curl", "--json"], out=lambda line: None) == 0
    assert offers.offered == [], "a program is never asked"


def missing_image(argv, **kwargs):
    import subprocess
    if argv[1:3] == ["image", "inspect"]:
        return subprocess.CompletedProcess(argv, 125, "", "image not known")
    return subprocess.CompletedProcess(argv, 125, "", "Error: localhost/qwen-sandbox:latest: image not known")


def test_images_packages_and_search_of_an_image_not_built_offer_its_build(images_home, monkeypatch):
    """`images packages qwen` / `images search qwen jq` of an image not built said "(sandbox-ai build qwen)": the
    build is asked once on a terminal, done, and the command runs again."""
    for refuse in (lambda: im.packages("qwen", None, missing_image), lambda: im.search_image("qwen", None,
                                                                                            missing_image)):
        with pytest.raises(ValueError) as refused:
            refuse()
        assert getattr(refused.value, "makes", None) == {"title": "build it",
                                                         "command": ["sandbox-ai", "build", "qwen"]}
    record_image(images_home, "redis", {"ID": "alpine", "VERSION_ID": "3.21.0"})
    with pytest.raises(ValueError) as refused:
        im.search_image("redis", None, missing_image)
    assert refused.value.makes["command"] == ["sandbox-ai", "images", "pull", f"docker.io/library/redis@{DIGEST}",
                                              "--as", "redis", "--replace"], refused.value.makes


def test_images_main_runs_what_a_refusal_makes_then_itself_again(images_home, monkeypatch):
    calls = []
    offers = Offers()
    offers.answer = lambda question, read=None: calls.append(question) or "y"
    offers.run_one = lambda command, terminal=False: calls.append(list(command)) or (0, "")
    monkeypatch.setattr(im, "fixes_module", lambda: offers)
    assert im.main(["packages", "qwen"], out=lambda line: None, run=missing_image) == 1
    assert ["sandbox-ai", "build", "qwen"] in calls, calls


def test_build_of_an_agent_offers_its_variant_on_your_image(images_home, monkeypatch):
    """`sandbox-ai build claude` (its layers with the variants) skipped a variant on a base image of yours with
    "mine is built on your image deb: sandbox-ai build mine builds it": asked once on a terminal and built."""
    import subprocess
    record_image(images_home, "deb", {"ID": "debian", "VERSION_CODENAME": "bookworm"})
    monkeypatch.setattr(im.services_module(), "record", lambda name: {"os": {"ID": "debian", "VERSION_CODENAME":
                                                                             "bookworm"}, "image": "x@" + DIGEST})
    im.new_variant("mine", "claude", False, None)
    folder = im.variant_dir("mine", "claude")
    document = json.loads((folder / "image.json").read_text())
    (folder / "image.json").write_text(json.dumps({**document, "base": "deb"}))
    monkeypatch.setattr(im, "inspect", lambda image, url=None, run=None: {"Id": "sha256:" + "c" * 64})

    def run(argv, **kwargs):
        return subprocess.CompletedProcess(argv, 0, "", "")
    offers = Offers([0])
    monkeypatch.setattr(im, "fixes_module", lambda: offers)
    said = []
    assert im.build_layers("claude", True, None, run, said.append) == 0
    assert offers.offered == [("build mine@claude", ["sandbox-ai", "build", "mine@claude"])], (offers.offered, said)
    offers = Offers([5])
    monkeypatch.setattr(im, "fixes_module", lambda: offers)
    assert im.build_layers("claude", True, None, run, said.append) == 1, "its failed build counts"


# -- hosts: update another way, update mode, test's doctor, list, ARTEX's console, uninstall local -------------------

h = load("sandbox_ai_hosts_r9s4", "hosts.py")


@pytest.fixture
def hosts_file(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    (tmp_path / "config" / "sandbox-ai").mkdir(parents=True)
    (tmp_path / "config" / "sandbox-ai" / "hosts.json").write_text(json.dumps(
        {"version": 1, "hosts": {"ct1": {"ssh": "user@ct1", "port": 22, "description": ""}}}))
    monkeypatch.setattr(h, "shared_to_new_host", lambda *a, **k: None)
    return tmp_path


def asked_with(monkeypatch, answers, terminal=True):
    """The questions asked (FIXES().answer), answered in turn from ANSWERS."""
    f, asked = h.FIXES(), []
    answers = list(answers)
    monkeypatch.setattr(f, "on_terminal", lambda: terminal)
    monkeypatch.setattr(f, "answer", lambda question, read=None: asked.append(question) or (answers.pop(0) if answers
                                                                                            else "n"))
    monkeypatch.setattr(h.sys.stdin, "isatty", lambda: terminal, raising=False)
    return asked


@pytest.mark.parametrize("failed, way", [
    ({"needs_sudo": True, "error": "the installation in /usr/local/lib/sandbox-ai on ct1 belongs to root: update it "
                                   "with --sudo (or for good: sandbox-ai hosts set ct1 --update-sudo on)"},
     {"sudo": True}),
    ({"error": "install.sh: no published release; this machine's copy can update it (--from-here)",
      "fix": "from-here"}, {"fix": True}),  # (update_fix_offered, r8: the same question)
])
def test_hosts_update_offers_the_other_way_and_takes_it(hosts_file, monkeypatch, failed, way):
    """The web had buttons for both (Update with sudo, this machine's copy); `hosts update` named the line only."""
    monkeypatch.setattr(h, "update_many", lambda names, *a, **k: [{"name": "ct1", "after": None, "before": "0.2.80",
                                                                    "changed": False, **failed}])
    taken = []
    monkeypatch.setattr(h, "update", lambda name, version=None, sudo=None, **k: taken.append(
        {"sudo": sudo, **k}) or {"name": name, "error": None, "after": "0.2.88", "before": "0.2.80", "changed": True})
    monkeypatch.setattr(h, "reached_again", lambda *a, **k: False)
    asked = asked_with(monkeypatch, ["y"])
    lines = []
    assert h.cli(["update", "ct1"], lines.append) == 0, lines
    assert len(asked) == 1 and "ct1" in asked[0], asked
    assert taken and all(taken[0].get(key) == value for key, value in way.items()), taken
    assert any("1 updated" in line for line in lines), lines
    del taken[:]
    asked_with(monkeypatch, ["n"])
    assert h.cli(["update", "ct1"], lines.append) == 1 and taken == []
    asked_with(monkeypatch, [], terminal=False)
    assert h.cli(["update", "ct1"], lines.append) == 1 and taken == []


def test_hosts_update_mode_of_an_old_host_offers_its_update_first(hosts_file, monkeypatch):
    calls = []
    old = {"name": "ct1", "mode": None, "status": None, "error": "ct1: the sandbox-ai there has no update mode yet "
                                                                 "(0.1.122 or later): update it first (sandbox-ai hosts "
                                                                 "update ct1)"}
    monkeypatch.setattr(h, "update_mode", lambda name, mode, at=None: calls.append(mode) or (
        old if len(calls) == 1 else {"name": name, "mode": mode, "error": None, "status": {}}))
    monkeypatch.setattr(h, "update_offered", lambda name, message, **k: calls.append(("offered", name)) or True)
    lines = []
    assert h.cli(["update", "ct1", "--mode", "notify"], lines.append) == 0, lines
    assert calls == ["notify", ("offered", "ct1"), "notify"], calls


DOCTOR = [{"status": "warn", "check": "Image claude", "detail": "missing", "fix": {"verdict": "offered",
                                                                                   "commands": [["sandbox-ai", "build",
                                                                                                 "claude"]]}}]


def test_hosts_test_offers_to_fix_what_the_hosts_doctor_found(hosts_file, monkeypatch):
    """`hosts test ct1` listed its doctor's warnings (WARN Image claude: missing) with nothing to do about them: its
    doctor is offered there (it asks about each), in this terminal."""
    found = {"ssh": True, "version": "sandbox-ai 0.2.88", "error": None, "fixed": [], "warnings": [],
             "doctor": DOCTOR, "problem": None}
    monkeypatch.setattr(h, "tested", lambda name, out, **k: dict(found))
    f = h.FIXES()
    offered = []
    monkeypatch.setattr(f, "next_offered", lambda what, command, **k: offered.append(list(command)) or 0)
    monkeypatch.setattr(f, "on_terminal", lambda: True)
    assert h.cli(["test", "ct1"], lambda line: None) == 0
    assert offered == [["sandbox-ai", "hosts", "run", "ct1", "--", "doctor"]], offered
    del offered[:]
    h.cli(["test", "ct1", "--json"], lambda line: None)
    assert offered == [], "a program gets the fixes in the JSON"
    monkeypatch.setattr(h, "tested", lambda name, out, **k: {**found, "doctor": []})
    h.cli(["test", "ct1"], lambda line: None)
    assert offered == []


def test_hosts_list_fixes_a_host_whose_key_was_refused(hosts_file, monkeypatch):
    """`hosts list` said "... - sandbox-ai hosts test ct1 fixes it (key)": on a terminal that test runs right here
    (it asks once, then does it); a host that is only unreachable is not asked about."""
    monkeypatch.setattr(h, "entries", lambda: [{"name": "ct1", "kind": "ssh", "ssh": "user@ct1", "port": 22,
                                                "description": ""},
                                               {"name": "ct2", "kind": "ssh", "ssh": "user@ct2", "port": 22,
                                                "description": ""}])
    monkeypatch.setattr(h, "statuses", lambda names, **k: {
        "ct1": {"version": None, "error": "user@ct1: Permission denied (publickey)", "problem": "key-refused"},
        "ct2": {"version": None, "error": "ssh: connect to host ct2 port 22: Connection refused",
                "problem": "unreachable"}})
    monkeypatch.setattr(h, "shares_pending", lambda *a, **k: None)
    ran = []
    monkeypatch.setattr(h, "tested", lambda name, out, **k: ran.append(name) or {
        "ssh": True, "version": "sandbox-ai 0.2.88", "error": None, "fixed": [], "warnings": [], "doctor": []})
    monkeypatch.setattr(h.FIXES(), "on_terminal", lambda: True)
    lines = []
    assert h.cli(["list"], lines.append) == 0
    assert ran == ["ct1"], (ran, lines)
    del ran[:]
    h.cli(["list", "--json"], lines.append)
    monkeypatch.setattr(h.FIXES(), "on_terminal", lambda: False)
    h.cli(["list"], lines.append)
    assert ran == [], "a program, or nobody to ask: the line"


def test_hosts_run_artex_console_offers_its_tunnel(hosts_file, monkeypatch):
    """`hosts run ct1 -- artex console RUN` said the console is on ct1's 127.0.0.1 and named the ssh -L line or
    --artex-tunnel to copy (ARTEX, the customer's project): on a terminal the tunnel is asked once and opened."""
    import subprocess
    monkeypatch.setattr(h.subprocess, "run", lambda command, **k: subprocess.CompletedProcess(
        command, 0, "ARTEX console: http://127.0.0.1:8790 (password: in ~/.local/state/...)\n"))
    opened = []
    monkeypatch.setattr(h, "artex_console_tunnel", lambda name, port: opened.append((name, port)) or 0)
    asked = asked_with(monkeypatch, ["y"])
    assert h.cli(["run", "ct1", "--", "artex", "console", "r1"], lambda line: None) == 0
    assert opened == [("ct1", 8790)] and len(asked) == 1, (opened, asked)
    asked_with(monkeypatch, ["n"])
    h.cli(["run", "ct1", "--", "artex", "console", "r1"], lambda line: None)
    asked_with(monkeypatch, [], terminal=False)
    h.cli(["run", "ct1", "--", "artex", "console", "r1"], lambda line: None)
    assert opened == [("ct1", 8790)], "declined, or nobody to ask: the line only"


def test_hosts_uninstall_local_is_this_machines_uninstall(hosts_file, monkeypatch):
    """`hosts uninstall local` refused with "remove it in a terminal here with sandbox-ai uninstall" - in that
    terminal: it is that uninstall now (its table, its question), with the same options."""
    ran = []
    monkeypatch.setattr(h.subprocess, "call", lambda command, **k: ran.append(list(command)) or 0)
    assert h.cli(["uninstall", "local", "--purge", "--yes"], lambda line: None) == 0
    assert ran and ran[0][ran[0].index("uninstall"):] == ["uninstall", "--yes", "--purge"], ran
    with pytest.raises(ValueError):
        h.cli(["uninstall", "local", "--json"], lambda line: None)


# -- update: in use, nothing downloaded ------------------------------------------------------------------------------

U = load("sandbox_ai_updates_r9s4", "updates.py")


def test_update_in_use_asks_to_go_on_while_they_run(monkeypatch):
    """`update --apply` (and --install, --rollback, a package's update) refused "not now, this installation is in use:
    ... (stop them first, or --while-running ...)": on a terminal asked once, then done with --while-running."""
    tries = []

    def apply(while_running=False, out=print, **k):
        tries.append(while_running)
        if not while_running:
            raise U.Busy(["sandbox claude-1 runs"])
        return "0.2.87", "0.2.88"
    monkeypatch.setattr(U, "apply", apply)
    monkeypatch.setattr(U, "notes_link", lambda *a: "notes")
    asked = []
    said, errors = [], []
    assert U.main(["--apply"], said.append, errors.append, read=lambda q: asked.append(q) or "y", terminal=True) == 0
    assert tries == [False, True] and len(asked) == 1 and "claude-1" in asked[0], (tries, asked)
    assert any("installed 0.2.88" in line for line in said)
    del tries[:]
    assert U.main(["--apply"], said.append, errors.append, read=lambda q: "n", terminal=True) == U.BUSY_STATUS
    assert U.main(["--apply"], said.append, errors.append, terminal=False) == U.BUSY_STATUS
    assert tries == [False, False]


def test_update_apply_with_nothing_downloaded_offers_the_install(monkeypatch):
    """`update --apply` with nothing downloaded said "... sandbox-ai update installs the newest now": asked once,
    then that install."""
    monkeypatch.setattr(U, "apply", lambda **k: (_ for _ in ()).throw(ValueError(
        "nothing is downloaded (update mode download or auto fetches a new release; sandbox-ai update installs the "
        "newest now)")))
    installed = []
    monkeypatch.setattr(U, "install_now", lambda while_running=False, out=print, **k: installed.append(1) or
                        ("0.2.87", "0.2.88"))
    monkeypatch.setattr(U, "notes_link", lambda *a: "notes")
    said, errors = [], []
    assert U.main(["--apply"], said.append, errors.append, read=lambda q: "y", terminal=True) == 0
    assert installed == [1]
    assert U.main(["--apply"], said.append, errors.append, read=lambda q: "n", terminal=True) == 1
    assert U.main(["--apply"], said.append, errors.append, terminal=False) == 1
    assert installed == [1]


# -- outdated: the starts still on the image from before ---------------------------------------------------------------

o = load("sandbox_ai_outdated_r9s4", "outdated.py")


class Machine:
    def __init__(self, old):
        self.old, self.built, self.restarted = list(old), [], []

    def build(self, args):
        self.built.append(list(args))
        return 0

    def old_sessions(self):
        return self.old

    def restart(self, name):
        self.restarted.append(name)
        return 0, ""


def rebuild(name):
    return o.item("image", name, o.IMAGE_WHY["rebuild"], f"sandbox-ai build {name}", f"image:{name}:rebuild:abc",
                  status="rebuild", code="image-rebuild", build=[name])


OLD = [{"name": "web", "kind": "session", "images": ["localhost/claude-sandbox"], "restartable": True},
       {"name": "term", "kind": "run", "images": ["localhost/claude-sandbox"], "restartable": False}]


def test_outdated_update_restarts_the_sessions_on_the_image_from_before(isolated_state):
    """`outdated --update` named them with "(sandbox-ai resume NAME --restart)": asked once (as update --all asks),
    restarted with --restart, named only when declined or nobody can be asked."""
    machine, asked = Machine(OLD), []
    done = o.apply([rebuild("claude")], yes=False, ask=lambda text: asked.append(text) or True,
                   out=lambda text: None, machine=machine)
    assert machine.restarted == ["web"] and len(asked) == 2 and "web" in asked[1], (machine.restarted, asked)
    assert done["restarted"] == ["web"] and [entry["name"] for entry in done["running"]] == ["term"]
    machine = Machine(OLD)
    o.apply([rebuild("claude")], yes=True, restart=True, out=lambda text: None, machine=machine)
    assert machine.restarted == ["web"], "--restart: without asking"
    machine, said = Machine(OLD), []
    done = o.apply([rebuild("claude")], yes=True, out=said.append, machine=machine)
    assert machine.restarted == [] and any("resume NAME --restart" in line for line in said)
    machine = Machine(OLD)
    o.apply([rebuild("claude")], yes=False, ask=lambda text: "Restart" not in text, out=lambda text: None,
            machine=machine)
    assert machine.restarted == [], "declined"


@pytest.fixture
def isolated_state(tmp_path, monkeypatch):
    for variable, folder in (("XDG_STATE_HOME", "state"), ("XDG_CONFIG_HOME", "cfg"), ("XDG_DATA_HOME", "data"),
                             ("XDG_CACHE_HOME", "cache")):
        monkeypatch.setenv(variable, str(tmp_path / folder))


# -- uninstall: what runs, root's installation, a pip copy or a package ------------------------------------------------

u = load("sandbox_ai_uninstall_r9s4", "uninstall.py")


@pytest.fixture
def copy_here(tmp_path, monkeypatch):
    home = tmp_path / "home"
    for key, folder in (("HOME", ""), ("XDG_STATE_HOME", "state"), ("XDG_DATA_HOME", "data"),
                        ("XDG_CONFIG_HOME", "config"), ("XDG_CACHE_HOME", "cache"), ("XDG_RUNTIME_DIR", "run")):
        monkeypatch.setenv(key, str(home / folder))
    (home / "state/sandbox-ai").mkdir(parents=True)
    monkeypatch.setattr(u, "copy_kind", lambda *a, **k: {"kind": "user", "data": str(home / "data/sandbox-ai"),
                                                         "prefix": None, "how": None, "refused": None})
    monkeypatch.setattr(u, "installer_targets", lambda copy: [("link", str(home / "bin/sandbox-ai"))])
    ran = []
    monkeypatch.setattr(u, "run_installer", lambda copy: ran.append("installer") or 0)
    monkeypatch.setattr(u, "podman_objects", lambda run=None: None)
    monkeypatch.setattr(u, "keyring_entries", lambda: (None, []))
    monkeypatch.setattr(u, "running_starts", lambda: [])
    monkeypatch.setattr(u, "host_names", lambda: [])
    log = u.launch_log()
    monkeypatch.setattr(log, "_write", log._write)
    return home, ran


def test_uninstall_asks_to_stop_what_runs_and_goes_on(copy_here, monkeypatch):
    """"these run: web; stop them first (sandbox-ai stop --all, ...), or add --stop-running": on a terminal asked
    once, they are stopped first and the uninstall goes on (its own question after the table)."""
    home, ran = copy_here
    monkeypatch.setattr(u, "running_starts", lambda: [{"name": "web", "kind": "session", "state": "running"}])
    stopped, asked = [], []
    monkeypatch.setattr(u, "stop_running", lambda entries, out: stopped.append([e["name"] for e in entries]) or [])
    assert u.main([], out=lambda line: None, isatty=lambda: True,
                  ask=lambda text: asked.append(text) or "y") == 0
    assert stopped == [["web"]] and ran == ["installer"] and "web" in asked[0] and len(asked) == 2, asked
    stopped.clear(), ran.clear()
    assert u.main([], out=lambda line: None, isatty=lambda: True, ask=lambda text: "n") == 1
    assert stopped == [] and ran == []
    assert u.main(["--yes"], out=lambda line: None, isatty=lambda: True, ask=lambda text: "y") == 1, \
        "--yes (a script): --stop-running is its flag"


def test_uninstall_of_roots_installation_offers_sudo(copy_here, monkeypatch):
    """"uninstall it as root: sudo sandbox-ai uninstall": on a terminal asked once and run with sudo - the
    installation's own command, the same options."""
    monkeypatch.setattr(u, "copy_kind", lambda *a, **k: {
        "kind": "system", "data": "/usr/local/lib/sandbox-ai", "prefix": "/usr/local", "how": None,
        "refused": "this is a system installation (/usr/local/lib/sandbox-ai): uninstall it as root: sudo "
                   "sandbox-ai uninstall"})
    ran = []
    monkeypatch.setattr(u.subprocess, "call", lambda command, **k: ran.append(list(command)) or 0)
    assert u.main(["--stop-running"], out=lambda line: None, isatty=lambda: True, ask=lambda text: "y") == 0
    assert ran == [["sudo", "/usr/local/bin/sandbox-ai", "uninstall", "--stop-running"]], ran
    ran.clear()
    assert u.main([], out=lambda line: None, isatty=lambda: True, ask=lambda text: "n") == 1
    assert u.main([], out=lambda line: None, isatty=lambda: False) == 1
    assert u.main(["--purge"], out=lambda line: None, isatty=lambda: True, ask=lambda text: "y") == 1, \
        "as root --purge would remove root's data, not yours"
    assert ran == []


def test_uninstall_of_a_pip_copy_offers_its_removal(copy_here, monkeypatch, tmp_path):
    """"installed with pip: python -m pip uninstall sandbox-ai-app" (and the .pyz's rm): offered, No first."""
    command = [str(tmp_path / "venv/bin/python"), "-m", "pip", "uninstall", "-y", "sandbox-ai-app"]
    monkeypatch.setattr(u, "copy_kind", lambda *a, **k: {"kind": "pip", "data": None, "prefix": None,
                                                         "how": "installed with pip: ...", "refused": None,
                                                         "remove": command})
    ran = []
    monkeypatch.setattr(u.subprocess, "call", lambda argv, **k: ran.append(list(argv)) or 0)
    assert u.main([], out=lambda line: None, isatty=lambda: True, ask=lambda text: "y") == 0
    assert ran == [command]
    ran.clear()
    assert u.main([], out=lambda line: None, isatty=lambda: True, ask=lambda text: "") == 1, "No first"
    assert u.main([], out=lambda line: None, isatty=lambda: False) == 1
    assert ran == []


def test_copy_kind_carries_the_removal_of_a_pip_copy_and_a_pyz(tmp_path):
    here = tmp_path / "site-packages" / "sandbox_ai"
    here.mkdir(parents=True)
    (tmp_path / "venv/bin").mkdir(parents=True)
    (tmp_path / "venv/bin/python").write_text("")
    copy = u.copy_kind(here, euid=1000, prefix=str(tmp_path / "venv"), environ={})
    assert copy["kind"] == "pip" and copy["remove"] == [str(tmp_path / "venv/bin/python"), "-m", "pip", "uninstall",
                                                        "-y", "sandbox-ai-app"], copy
    tree = tmp_path / "pyz"
    (tree / "sandbox").mkdir(parents=True)
    (tree / "PACKAGING").write_text("pyz\n")
    program = tmp_path / "sandbox-ai.pyz"
    program.write_text("")
    copy = u.copy_kind(tree / "sandbox", euid=1000, environ={"SANDBOX_AI_PACKAGE": str(program), "PATH": ""})
    assert copy["kind"] == "package" and copy["remove"] == ["rm", "--", str(program)], copy


# -- install: a license that waits for you ---------------------------------------------------------------------------

I = load("sandbox_ai_install_r9s4", "install.py")
LICENSED = {"entries": [{"entry": "mcp:licensed", "prefix": "mcp", "name": "licensed", "title": "Licensed",
                         "published": True, "signature": "good", "env": [], "rootfs_size": 10_000_000,
                         "terms": {"build_only": False, "name": "Some Terms", "url": "https://example.test/terms",
                                   "accepted": False}}], "problems": []}


def install_run(argv, **kwargs):
    import sys
    from types import SimpleNamespace
    words = argv[3:] if argv[:2] == [sys.executable, "-I"] else argv
    answers = {("mcp", "catalog", "--json"): LICENSED, ("mcp", "list", "--json"): [],
               ("toolchain", "catalog", "--json"): {"toolchains": []}, ("presets", "list", "--json"): [],
               ("packages", "status", "--json"): {"present": True, "problem": None},
               ("podman", "images", "--format", "json"): []}
    found = answers.get(tuple(words))
    return SimpleNamespace(returncode=0 if found is not None else 1, stdout=json.dumps(found), stderr="")


def test_install_asks_for_a_license_on_a_terminal_and_installs_it(monkeypatch, tmp_path):
    """`install mcp:licensed` skipped it with "under Some Terms (...), which you accept yourself: sandbox-ai install
    --accept-license licensed": on a terminal the license is asked (No first) - accepted, it is installed with the
    command's own flag; never for a program."""
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setattr(I.shutil, "which", lambda name: "/usr/bin/podman" if name == "podman" else None)
    called, asked = [], []
    call = lambda argv: called.append(list(argv)) or 0  # noqa: E731
    assert I.main(["mcp:licensed"], out=lambda line: None, run=install_run, call=call,
                  read=lambda q: asked.append(q) or "y", terminal=True) == 0
    assert len(asked) == 1 and "Some Terms" in asked[0] and "https://example.test/terms" in asked[0], asked
    assert called and called[0][-4:] == ["mcp", "add", "licensed", "--accept-terms"], called
    called.clear()
    I.main(["mcp:licensed"], out=lambda line: None, run=install_run, call=call, read=lambda q: "", terminal=True)
    I.main(["mcp:licensed"], out=lambda line: None, run=install_run, call=call, terminal=False)
    assert called == [], "No first; nobody to ask: skipped as before"


# -- remote folders: the SMB password's secret ------------------------------------------------------------------------

def test_a_remote_folders_missing_secret_is_offered_at_the_start():
    """--remote-folder smb://...?secret=NAS said "the secret NAS is not set (sandbox-ai secrets set NAS)", which the
    start's fix plan did not recognise: worded as the others, it is kept right there (typed in this terminal)."""
    remotefs = load("sandbox_ai_remotefs_r9s4", "remotefs.py")
    fixes = load("sandbox_ai_fixes_r9s4", "fixes.py")
    spec = {"source": "smb://nas/share", "query": {"secret": "NAS_PASSWORD"}}
    with pytest.raises(ValueError) as refused:
        remotefs.smb_credentials("/nowhere", spec, secret=lambda name: None)
    found = fixes.recognised(str(refused.value))
    assert [item["name"] for item in found] == ["NAS_PASSWORD"], (str(refused.value), found)


# -- ssh-keys add: the SSH image a key of mode proxy needs -------------------------------------------------------------

def test_ssh_keys_add_of_a_proxy_key_offers_the_ssh_image(tmp_path, monkeypatch):
    """`ssh-keys add` (mode proxy) ended with "Needs Podman ... and the SSH image: sandbox-ai build ssh" - also when it
    was not there: asked once on a terminal and built; nothing asked when it is there."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    keys = load("sandbox_ai_ssh_keys_r9s4", "ssh_keys.py")
    fixes = keys.module("fixes", "_fixes")
    offered = []
    monkeypatch.setattr(fixes, "next_offered", lambda what, command, **k: offered.append(list(command)) or 0)
    for built, wanted in ((False, [["sandbox-ai", "build", "ssh"]]), (True, [])):
        offered.clear()
        monkeypatch.setattr(keys, "image_reference", lambda run=None, built=built: ("x", built, False))
        args = keys.parser().parse_args(["add", f"web{int(built)}", "--secret", "WEB_KEY", "--for", "www.example.org"])
        assert keys.add(args, lambda text="": None, check_secret=lambda name: None, terminal=True) == 0
        assert offered == wanted, (built, offered)


def test_hosts_install_on_a_host_without_bash_installs_it_there_first(hosts_file, monkeypatch):
    """`hosts install ct1` on a minimal host (an Alpine LXC) said "ct1 lacks bash, python3: install them there first":
    their packages are named by the host's own package manager, asked once here, installed there (as root: sudo asks
    there for its password), then the installation goes on."""
    import subprocess
    tries, shells = [], []

    def install(name, *a, **k):
        tries.append(name)
        return {"name": name, "error": "ct1 lacks bash, python3: install them there first" if len(tries) == 1 else
                None, "missing": ["bash", "python3"] if len(tries) == 1 else [], "after": "sandbox-ai 0.2.88",
                "before": None, "changed": True, "mode": "user", "prefix": None, "sudo": False, "root": False,
                "source": "here", "planned": False, "needs_password": False, "output": "", "notes": []}
    monkeypatch.setattr(h, "install", install)

    def remote_shell(entry, script, input=None, timeout=60, runner=None, tty=False):
        shells.append((script, tty))
        if "os-release" in script:
            return 0, b'ID=alpine\nVERSION_ID=3.21.0\nuid=1000\n', ""
        return 0, b"", ""
    monkeypatch.setattr(h, "remote_shell", remote_shell)
    asked = asked_with(monkeypatch, ["y"])
    assert h.cli(["install", "ct1"], lambda line: None) == 0
    assert tries == ["ct1", "ct1"] and len(asked) == 1 and "apk add bash python3" in asked[0], (tries, asked)
    assert shells[-1] == ("sudo apk add bash python3", True), shells
    tries.clear()
    asked_with(monkeypatch, ["n"])
    assert h.cli(["install", "ct1"], lambda line: None) == 1 and tries == ["ct1"]


def test_hosts_install_on_a_mac_without_python3_takes_brew(hosts_file, monkeypatch):
    """A Mac host has no /etc/os-release: its tools come from Homebrew (as the SSH user, no sudo; brew's own folders
    on PATH, which a non-login shell over SSH lacks - seen live) - remote parity with a Linux host."""
    tries, shells = [], []

    def install(name, *a, **k):
        tries.append(name)
        return {"name": name, "error": "ct1 lacks python3: install them there first" if len(tries) == 1 else None,
                "missing": ["python3"] if len(tries) == 1 else [], "after": "sandbox-ai 0.2.88", "before": None,
                "changed": True, "mode": "user", "prefix": None, "sudo": False, "root": False, "source": "here",
                "planned": False, "needs_password": False, "output": "", "notes": []}
    monkeypatch.setattr(h, "install", install)

    def remote_shell(entry, script, input=None, timeout=60, runner=None, tty=False):
        shells.append((script, tty))
        if "os-release" in script:
            return 0, b"uname=Darwin\nuid=501\n", ""
        return 0, b"", ""
    monkeypatch.setattr(h, "remote_shell", remote_shell)
    asked = asked_with(monkeypatch, ["y"])
    assert h.cli(["install", "ct1"], lambda line: None) == 0
    assert tries == ["ct1", "ct1"] and len(asked) == 1 and "brew install python3" in asked[0], (tries, asked)
    assert shells[-1][1] and shells[-1][0].endswith("brew install python3") and "/opt/homebrew/bin" in shells[-1][0]
    assert "sudo" not in shells[-1][0], shells


def test_doctor_offers_the_trust_of_a_project_file_below_a_folder_in_capitals(tmp_path):
    """"sandbox-ai wizard trust /work/AI/LLM/x/.sandbox-ai.json" carried no fix: a word in capitals (AI, LLM) read
    as a placeholder (NAME, DIR). The project file's trust is offered whatever its path."""
    path = "/work/AI/LLMS/proj/.sandbox-ai.json"
    found = d.fix_of("warn", "Project configuration", f"{path} not trusted", f"sandbox-ai wizard trust {path}")
    assert found is not None and found["commands"] == [["sandbox-ai", "wizard", "trust", path]], found


def test_outdated_offers_to_read_catalogs_never_read(isolated_state, monkeypatch):
    """"the catalogs were not read yet - sandbox-ai outdated --refresh reads them": asked once on a terminal, read."""
    monkeypatch.setattr(o, "collect", lambda with_images=True, **k: {"items": [], "count": 0, "read": None,
                                                                     "read_problems": [], "modes": {"mcp": "notify",
                                                                                                    "toolchain": "notify"},
                                                                     "set": {}, "window": "03:00-05:00",
                                                                     "security_mode": "medium"})
    refreshed = []
    monkeypatch.setattr(o, "refresh", lambda keys, *a, **k: refreshed.append(keys) or [])
    monkeypatch.setattr(o.sys.stdin, "isatty", lambda: True, raising=False)
    monkeypatch.setattr(o.sys.stdout, "isatty", lambda: True, raising=False)
    monkeypatch.setattr("builtins.input", lambda prompt="": "y")
    assert o.main([], out=lambda line: None) == 0
    assert refreshed == [list(o.KEYS)], refreshed


# -- scans: a new site of a pattern fixed here fails ------------------------------------------------------------------

def functions_with(file, pattern):
    """{function name: its source} of FILE's functions with a string literal (or an f-string's text) matching
    PATTERN."""
    source = (ROOT / "sandbox" / file).read_text()
    tree = ast.parse(source)
    found = {}
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for inner in ast.walk(node):
            text = inner.value if isinstance(inner, ast.Constant) and isinstance(inner.value, str) else \
                "".join(v.value for v in inner.values if isinstance(v, ast.Constant)) \
                if isinstance(inner, ast.JoinedStr) else None
            if text and re.search(pattern, text) and not (isinstance(inner, ast.Constant) and inner is
                                                           (node.body[0].value if node.body and isinstance(
                                                               node.body[0], ast.Expr) else None)):
                found[node.name] = ast.get_source_segment(source, node)
                break
    return found


# (file, what a line to copy looks like, the calls that do it there instead, functions that only describe it)
SCANS = [
    ("images.py", r"start (?:it )?(?:with|as a service): sandbox-ai|: +builds it$",
     ("next_offered", "built_and_started"), {}),
    ("images.py", r"\(sandbox-ai build |is not built", ("made_by",),
     {}),
    ("outdated.py", r"resume NAME --restart", (".restart(",), {}),
    ("updates.py", r"--while-running: they go on", ("in_use_asked",), {}),
    ("updates.py", r"sandbox-ai update installs the newest now", ("asked(",),
     {"apply": "raised: run_words asks and installs"}),
    ("install.py", r"which you accept yourself", ("licenses_asked", "read(question)"),
     {"license_why": "the reason; main asks about it (licenses_asked)"}),
    ("uninstall.py", r"stop them first", ("answer_of",), {}),
    ("uninstall.py", r"uninstall it as root", ("subprocess.call",), {"copy_kind": "the refusal main offers sudo for"}),
    ("uninstall.py", r"uninstall sandbox-ai-app|: rm ", ("remove",), {"package_how": "copy_kind carries its removal"}),
    ("hosts_02_install_cli.py", r"install them there first", ("TOOL_PACKAGES",), {}),
    # (mode_again reads a host's "What fixes it (copy these lines)" and offers it there: next_offered, R23)
    ("hosts_02_install_cli.py", r"fixes it \(|checks it again", ("listed_fixed", "reached_again", "tested(",
                                                                 "next_offered("),
     {"unreachable_line": "the line; hosts list tests the host right after it (listed_fixed)"}),
    ("hosts_02_install_cli.py", r"--artex-tunnel -- artex console RUN\)", ("artex_console_tunnel",),
     {"artex_console_hint": "the line; the console's run asks for the tunnel right after it"}),
    ("ssh_keys.py", r"the SSH image: sandbox-ai build ssh", ("next_offered",), {}),
]


@pytest.mark.parametrize("file, pattern, calls, described", SCANS)
def test_scan_every_line_to_copy_of_a_fixed_pattern_is_done_where_it_is_said(file, pattern, calls, described):
    found = functions_with(file, pattern)
    assert found, f"{file}: the pattern {pattern!r} is gone - update the scan"
    for name, source in found.items():
        if name in described:
            continue
        assert any(call in source for call in calls), f"{file}: {name}() names {pattern!r} to copy, does none of {calls}"


SLICE = ("doctor.py", "images.py", "hosts.py", "hosts_01_installations_status.py", "hosts_02_install_cli.py",
         "updates.py", "update_all.py", "outdated.py", "install.py", "install_plan.py", "uninstall.py", "remotefs.py",
         "ssh_keys.py", "ssh_proxy.py", "ssh_key_agent.py", "package_update.py", "ssh_mcp.py")
# Where "sandbox-ai secrets set NAME" is said but not as a start's refusal (its own mechanism, or a help text).
SECRET_SAID = {("doctor.py", "check_mcp_endpoints"): "the doctor's hint: its fix (hint_fix)",
               ("hosts_02_install_cli.py", "secrets_note"): "off a terminal; on one secrets_brought offers each",
               ("ssh_keys.py", "secret_problem"): "ssh-keys add asks for the key's file on a terminal (ask_values)",
               ("ssh_mcp.py", "key_text"): "what a key's secret holds (its form)"}


def test_scan_a_secret_a_refusal_names_is_the_starts_fix():
    """Every refusal of these files that names `sandbox-ai secrets set NAME` is worded so that the start's fix plan
    keeps it (fixes.recognised) - remotefs' SMB password was not."""
    fixes = load("sandbox_ai_fixes_scan_r9s4", "fixes.py")
    for file in SLICE:
        source = (ROOT / "sandbox" / file).read_text()
        tree = ast.parse(source)
        for node in ast.walk(tree):
            if not isinstance(node, ast.FunctionDef):
                continue
            for inner in ast.walk(node):
                if not isinstance(inner, ast.JoinedStr):
                    continue
                text = "".join(v.value if isinstance(v, ast.Constant) else "SECRET1" for v in inner.values)
                if "sandbox-ai secrets set SECRET1" not in text or (file, node.name) in SECRET_SAID:
                    continue
                assert [item["name"] for item in fixes.recognised(text)] == ["SECRET1"], (file, node.name, text)


def test_scan_every_failed_machine_check_but_a_share_has_its_fix(monkeypatch):
    """Each way check_machine fails (none, unusable, stopped, rootful) carries its fix; a share it names only as an
    example does not."""
    monkeypatch.setattr(d, "running_names", lambda: [])
    base = {"Name": "m1", "State": "running", "Rootful": False, "Mounts": [{"Source": "/Users"}],
            "Resources": {"CPUs": 4, "Memory": 12288}}
    for runner in (lambda cmd, timeout=30: (125, ""), lambda cmd, timeout=30: (0, "[]"),
                   lambda cmd, timeout=30: (0, json.dumps([{**base, "State": "stopped"}])),
                   lambda cmd, timeout=30: (0, json.dumps([{**base, "Rootful": True}]))):
        check = d.check_machine(runner, home="/Users/ada", tmpdir="/Users/ada/tmp")
        assert check[0] == "fail" and d.fix_of(*check) is not None, check
