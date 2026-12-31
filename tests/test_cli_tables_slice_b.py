"""Clean CLI output of slice B (user 2026-12-30: "alles an output sauber tabelarisch formatieren human readable"):
agents, approvals, artex, board, bridge, cairn, canaries, checkpoint, defaults, demo-device, devices, folder,
git-logins, hosts, identities, images, kits, models, plugins.

Each listing goes through its command's own main() (cli() for defaults and hosts) with what it reads put in place
(a fake XDG home, or the one function that asks Podman or a running start replaced), once with colour forced on and
once off, at a terminal of 100 columns (textout's own default; a table wraps its last column, its other columns
stay whole). A listing of several items is a table: a header row, its columns aligned; the
state words are coloured only with colour on (textout.STATES: one colour a word); no line is wider than the terminal;
no raw None/True/False, dict or list is shown; without colour not one escape sequence."""
import importlib.util
import json
import os
from pathlib import Path
import re
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
WIDTH = 100
ESC = re.compile(r"\x1b\[[0-9;]*m")


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    for key, sub in (("HOME", "home"), ("XDG_CONFIG_HOME", "home/.config"), ("XDG_STATE_HOME", "home/.local/state"),
                     ("XDG_DATA_HOME", "home/.local/share"), ("XDG_CACHE_HOME", "home/.cache")):
        (tmp_path / sub).mkdir(parents=True, exist_ok=True)
        monkeypatch.setenv(key, str(tmp_path / sub))
    monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")
    monkeypatch.setenv("COLUMNS", str(WIDTH))
    monkeypatch.setenv("SANDBOX_AI_NO_AUTO_BUILD", "1")
    return tmp_path


def rendered(call, colour, monkeypatch, capsys):
    """The lines CALL(out) printed (through OUT, or standard output), with colour forced on or off."""
    monkeypatch.delenv("NO_COLOR" if colour else "FORCE_COLOR", raising=False)
    monkeypatch.setenv("FORCE_COLOR" if colour else "NO_COLOR", "1")
    lines = []
    call(lines.append)
    printed = capsys.readouterr().out
    return [part for line in lines for part in str(line).split("\n")] + (printed.splitlines() if printed else [])


def clean(lines, colour, header=None, states=()):
    """The checks every listing meets; HEADER: the words of its header row (it is there, bold with colour);
    STATES: state words that are coloured (with colour) in the rows."""
    text = "\n".join(lines)
    plain = [ESC.sub("", line) for line in lines]
    assert not colour or "\x1b[" in text, "colour forced on: some colour"
    assert colour or "\x1b" not in text, "colour off: not one escape sequence"
    too_wide = [line for line in plain if len(line) > WIDTH]
    assert not too_wide, too_wide
    assert not re.search(r"\b(None|True|False)\b|\{'|\['|b'", "\n".join(plain)), plain
    assert "Traceback" not in text
    if header:
        found = [index for index, line in enumerate(plain) if line.split() == header]
        assert found, (header, plain)
        if colour:
            assert lines[found[0]].lstrip().startswith("\x1b[1m"), "the header row in bold"
    for word in states:
        assert any(re.search(rf"\x1b\[[0-9;]+m{re.escape(word)}\x1b\[0m", line) for line in lines) == colour, word
    return plain


def columns_line_up(plain, header):
    """Each row's second column starts where the header's does (an aligned table, not padding by hand)."""
    head = next(line for line in plain if line.split()[:len(header)] == header)
    at = head.index(header[1])
    rows = plain[plain.index(head) + 1:]
    assert rows and all(len(row) > at and row[at - 2:at] == "  " and row[at] != " " for row in rows[:2]), (head, rows)


COLOURS = [pytest.param(True, id="colour"), pytest.param(False, id="no-colour")]


# --- git-logins, identities ---------------------------------------------------------------------------------------

@pytest.mark.parametrize("colour", COLOURS)
def test_git_logins_list_and_check_are_tables(colour, monkeypatch, capsys):
    g = load("git_logins_slice_b", "git_logins.py")
    for url, user, secret in (("https://git.example.org", "alice", "GITEA"), ("https://github.com", "bob", "GH")):
        g.main(["add", url, "--secret", secret, "--user", user], out=lambda line: None)
    plain = clean(rendered(lambda out: g.main(["list"], out=out), colour, monkeypatch, capsys), colour,
                  ["SERVER", "USER", "SECRET"])
    columns_line_up(plain, ["SERVER", "USER", "SECRET"])
    g.launcher().load_secret_store_module().store().set("GH", "gitea_0123456789abcdef")
    lines = rendered(lambda out: g.main(["check"], out=out), colour, monkeypatch, capsys)
    plain = clean(lines, colour, ["SERVER", "SECRET", "STATE"], states=("ok", "missing"))
    assert re.search(r"^https://git\.example\.org +GITEA +missing$", "\n".join(plain), re.M), plain
    assert plain[-1] == "keep GITEA: sandbox-ai secrets set GITEA", plain
    assert not any(line.startswith(" ") for line in plain), "it fits: nothing wrapped at 100 columns"


@pytest.mark.parametrize("colour", COLOURS)
def test_identities_list_show_and_check_are_tables(colour, monkeypatch, capsys):
    ids = load("identities_slice_b", "identities.py")
    quiet = []
    ids.main(["add", "work", "--name", "Ada L", "--email", "a@example.org"], out=quiet.append)
    ids.main(["login", "work", "https://github.com", "--secret", "GH", "--user", "ada"], out=quiet.append)
    ids.main(["add", "home", "--name", "Ada", "--email", "b@example.org", "--description", "own projects"],
             out=quiet.append)
    plain = clean(rendered(lambda out: ids.main(["list"], out=out), colour, monkeypatch, capsys), colour,
                  ["NAME", "COMMIT", "NAME", "ADDRESS", "LOGINS", "DESCRIPTION"])
    assert re.search(r"^work +Ada L +a@example\.org +1 git$", "\n".join(plain), re.M), plain
    clean(rendered(lambda out: ids.main(["show", "work"], out=out), colour, monkeypatch, capsys), colour,
          ["LOGIN", "SERVER", "USER", "SECRET"])
    plain = clean(rendered(lambda out: ids.main(["check"], out=out), colour, monkeypatch, capsys), colour,
                  ["IDENTITY", "LOGIN", "SECRET", "STATE"], states=("missing",))
    assert web_offered(plain) == ["GH"], plain


def web_offered(lines):
    """The secrets the web page's saidOffer (web/app.js) offers to keep for a check's report LINES."""
    said = "\n".join(lines)
    names = re.findall(r"sandbox-ai secrets set ([A-Za-z_][A-Za-z0-9_]{0,63})\b", said)
    names += re.findall(r"\bthe secret ([A-Za-z_][A-Za-z0-9_]{0,63}) is missing\b", said)
    return list(dict.fromkeys(names))


def test_the_web_still_offers_the_missing_secrets_of_a_check(monkeypatch):
    """Regression: the web page offers to keep a missing secret by the words of the check's report (saidOffer);
    the tables name each missing one (and no placeholder like NAME)."""
    app = (ROOT / "sandbox" / "web" / "app.js").read_text()
    assert "sandbox-ai secrets set ([A-Za-z_][A-Za-z0-9_]{0,63})\\b" in app, "saidOffer's pattern moved"
    monkeypatch.setenv("NO_COLOR", "1")
    g = load("git_logins_slice_b3", "git_logins.py")
    ids = load("identities_slice_b3", "identities.py")
    quiet = []
    g.main(["add", "https://git.example.org", "--secret", "GITEA", "--user", "alice"], out=quiet.append)
    ids.main(["add", "work", "--name", "Ada", "--email", "a@example.org"], out=quiet.append)
    ids.main(["login", "work", "https://github.com", "--secret", "GH", "--user", "ada"], out=quiet.append)
    long = "https://" + "a-very-long-name." * 4 + "example.org"  # (a narrow terminal, a long server: no wrap)
    g.main(["add", long, "--secret", "LONG_SECRET_OF_A_GROUP", "--user", "alice"], out=quiet.append)
    ids.main(["login", "work", long, "--secret", "LONG_SECRET_OF_A_GROUP", "--user", "ada"], out=quiet.append)
    monkeypatch.setenv("COLUMNS", "60")
    for main, want in ((g.main, ["GITEA", "LONG_SECRET_OF_A_GROUP"]), (ids.main, ["GH", "LONG_SECRET_OF_A_GROUP"])):
        lines = []
        assert main(["check"], out=lines.append) == 1
        assert web_offered(lines) == want, lines


def test_an_empty_check_says_so(capsys):
    g = load("git_logins_slice_b2", "git_logins.py")
    ids = load("identities_slice_b2", "identities.py")
    lines = []
    assert g.main(["check"], out=lines.append) == 0 and ids.main(["check"], out=lines.append) == 0
    assert [ESC.sub("", line) for line in lines] == ["no Git logins (sandbox-ai git-logins add URL --secret NAME)",
                                                    "no logins to check"]


# --- agents, artex, board, bridge -----------------------------------------------------------------------------

@pytest.mark.parametrize("colour", COLOURS)
def test_agents_list_is_a_table(colour, monkeypatch, capsys):
    al = load("agents_live_slice_b", "agents_live.py")
    result = {"start": "web", "state": "running", "agents": [
        {"agent": "claude", "kind": "lead", "how": "start", "state": "running"},
        {"agent": "codex", "kind": "companion", "how": "live", "state": "stopped",
         "terminal": ["agents", "attach", "web", "codex"]}],
        "can": {"companion_live": ["qwen"], "companion_restart": []}}
    monkeypatch.setattr(al, "list_agents", lambda start: result)
    plain = clean(rendered(lambda out: al.main(["list", "web"], out=out), colour, monkeypatch, capsys), colour,
                  ["AGENT", "KIND", "HOW", "STATE", "TERMINAL"], states=("running", "stopped"))
    columns_line_up(plain, ["AGENT", "KIND", "HOW", "STATE", "TERMINAL"])
    assert re.search(r"^  can join while it runs  qwen$", "\n".join(plain), re.M), plain


@pytest.mark.parametrize("colour", COLOURS)
def test_artex_data_list_is_a_table(colour, monkeypatch, capsys):
    artex = load("artex_slice_b", "artex.py")
    monkeypatch.setattr(artex, "data_volumes", lambda l, run=None, sizes=False: [
        {"volume": "sandbox-ai-svc-lab_artex-0", "bytes": 3000, "state": "in use", "session": "lab", "deleted": None},
        {"volume": "sandbox-ai-svc-old_artex-0", "bytes": None, "state": "kept", "session": "old",
         "deleted": "2026-12-01T10:00:00Z"}])
    plain = clean(rendered(lambda out: artex.data_command(SimpleNamespace(action="list", json=False), out, l=object()),
                           colour, monkeypatch, capsys), colour, ["VOLUME", "SIZE", "STATE", "SESSION"],
                  states=("in use", "kept"))
    assert re.search(r"^sandbox-ai-svc-lab_artex-0 +2\.9 KiB +in use +lab$", "\n".join(plain), re.M), plain
    assert re.search(r" +- +kept +old \(deleted 2026-12-01 10:00\)$", "\n".join(plain), re.M), plain


@pytest.mark.parametrize("colour", COLOURS)
def test_board_list_is_a_table(colour, home, monkeypatch, capsys):
    board = load("board_slice_b", "board_bundle.py")
    folder = home / "boards"
    folder.mkdir()
    (folder / "review.json").write_text("{}")
    monkeypatch.setattr(board, "boards_dir", lambda: folder)
    monkeypatch.setattr(board, "read_private_file", lambda path, limit: b"{}")
    monkeypatch.setattr(board, "read_board_file", lambda text: {"agent": "claude", "imported": {
        "from": {"kind": "session", "name": "web"}, "at": "2026-12-30T14:05:09Z"}})
    plain = clean(rendered(lambda out: board.list_main(SimpleNamespace(json=False), out), colour, monkeypatch, capsys),
                  colour, ["NAME", "AGENT", "FROM", "IMPORTED"])
    assert re.search(r"^review +claude +session web +2026-12-30 14:05$", "\n".join(plain), re.M), plain


@pytest.mark.parametrize("colour", COLOURS)
def test_bridge_list_is_a_table(colour, monkeypatch, capsys):
    b = load("bridge_slice_b", "bridge.py")
    rows = [{"id": "0badf00d", "state": "active", "a": "alpha", "b": "beta", "a_to_b": "message,watch",
             "b_to_a": "-", "orphaned": False, "until": "2026-12-31T10:00:00Z"},
            {"id": "1badf00d", "state": "revoked", "a": "alpha", "b": "gamma", "a_to_b": "ask", "orphaned": False,
             "reason": "revoked by you"}]
    monkeypatch.setattr(b, "listing", lambda include_all=False: rows)
    monkeypatch.setattr(b, "all_ids", lambda: [])
    plain = clean(rendered(lambda out: b.main(["list", "--all"], out=out), colour, monkeypatch, capsys), colour,
                  ["ID", "STATE", "SESSIONS", "GRANT", "NOTE"], states=("active", "revoked"))
    assert re.search(r"^0badf00d +active +alpha -> beta +message,watch +until 2026-12-31T10:00:00Z$",
                     "\n".join(plain), re.M), plain


# --- cairn, canaries, checkpoint, defaults, demo-device ------------------------------------------------------------

@pytest.mark.parametrize("colour", COLOURS)
def test_cairn_workers_is_a_table(colour, monkeypatch, capsys):
    workers = load("cairn_workers_slice_b", "cairn_workers.py")
    plain = clean(rendered(lambda out: workers.main(["workers"], out=out), colour, monkeypatch, capsys), colour,
                  states=("partly working", "no data yet"))
    assert plain[0].split()[:3] == ["AGENT", "HARNESS", "STATE"], plain
    assert re.search(r"^claude +Claude Code +~ partly working", "\n".join(plain), re.M)


@pytest.mark.parametrize("colour", COLOURS)
def test_canaries_list_is_a_grid(colour, monkeypatch, capsys):
    c = load("canary_slice_b", "canary.py")
    runs = c.state_root() / "runs"
    runs.mkdir(parents=True)
    (runs / "codex-1.json").write_text(json.dumps({"run": "codex-1", "status": "ended", "started": "2026-12-30T08:00:00Z",
                                                   "canaries": [{"id": "aws"}, {"id": "ssh"}]}))
    plain = clean(rendered(lambda out: c.list_runs(out), colour, monkeypatch, capsys), colour,
                  ["RUN", "STARTED", "STATUS", "CANARIES", "EVENTS", "ALERTS"], states=("ended",))
    assert re.search(r"^codex-1 +2026-12-30 08:00 +ended +2 +0 +0$", "\n".join(plain), re.M), plain
    head, row = plain[0], plain[1]
    assert row[:head.index("CANARIES") + len("CANARIES")].endswith(" 2"), "counts aligned to the right"


@pytest.mark.parametrize("colour", COLOURS)
def test_checkpoint_list_and_show_are_tables(colour, home, monkeypatch, capsys):
    cp = load("checkpoints_slice_b", "checkpoints.py")
    meta = {"id": "20261230-140500-abcdef", "created": "2026-12-30T14:05:00Z", "kind": "start", "label": None,
            "name": "web", "run": "claude-1", "agent": "claude", "project": str(home / "home" / "app"),
            "files": 1234, "bytes": 5 << 20, "new_bytes": 1 << 20, "seconds": 1.5,
            "roots": [{"host": str(home / "home" / "app"), "sandbox": "/work", "files": 1234, "dirs": 50,
                       "links": 0, "excluded": 3}]}
    monkeypatch.setattr(cp, "listing", lambda run=None, project=None: [meta])
    plain = clean(rendered(lambda out: cp.main(["list"], out=out), colour, monkeypatch, capsys), colour,
                  ["ID", "CREATED", "KIND", "START", "FILES", "SIZE", "WHAT"])
    assert re.search(r"^20261230-140500-abcdef +2026-12-30 14:05 +start +web +1234 +5\.0 MiB +/work$",
                     "\n".join(plain), re.M), plain
    monkeypatch.setattr(cp, "find", lambda ident: (None, meta))
    plain = clean(rendered(lambda out: cp.main(["show", meta["id"]], out=out), colour, monkeypatch, capsys), colour,
                  ["IN", "THE", "SANDBOX", "FILES", "FOLDERS", "LINKS", "EXCLUDED", "ON", "THE", "HOST"])
    assert re.search(r"^  project +~/app$", "\n".join(plain), re.M), "your HOME as ~"


@pytest.mark.parametrize("colour", COLOURS)
def test_defaults_show_is_a_table(colour, monkeypatch, capsys):
    d = load("defaults_slice_b", "defaults_cmd.py")
    d.cli(["set", "mode", "high"], out=lambda line: None)
    plain = clean(rendered(lambda out: d.cli(["show"], out=out), colour, monkeypatch, capsys), colour,
                  ["KEY", "FROM", "VALUE"])
    assert plain[0] == "~/.config/sandbox-ai/defaults.json", "the file, HOME as ~"
    text = "\n".join(plain)
    assert re.search(r"^  mode +yours +high$", text, re.M) and re.search(r"^  agent_intro +default +true$", text, re.M)
    assert re.search(r"^  canaries +default +credentials, home$", text, re.M), "a list as its items, not JSON"
    assert '"' not in text, "no JSON quotes around a word"


@pytest.mark.parametrize("colour", COLOURS)
def test_demo_device_status_colours_its_state(colour, monkeypatch, capsys):
    dd = load("demo_device_slice_b", "demo_device.py")
    monkeypatch.setattr(dd, "running", lambda: {"port": 4000, "pid": 4242})
    lines = rendered(lambda out: dd.main(["status"], out=out), colour, monkeypatch, capsys)
    clean(lines, colour, states=("running",))
    assert ESC.sub("", lines[0]) == "running on 127.0.0.1:4000 (PID 4242)"


# --- devices, folder, hosts ----------------------------------------------------------------------------------------

@pytest.mark.parametrize("colour", COLOURS)
def test_devices_list_and_scan_are_tables(colour, monkeypatch, capsys):
    dv = load("devices_slice_b", "devices.py")
    entries = [{"id": 1, "state": "attached", "replugs": 0, "nodes": ["/dev/ttyACM0"], "value": "usb:2e8a:000a",
                "source": "added", "rule": "pico", "ruleset": "r1",
                "device": {"usb": "2e8a:000a", "product": "Pico", "serial": "E66...B2"}}]
    plain = clean(rendered(lambda out: [out(line) for line in dv.list_lines({"run": "codex-1"}, entries)], colour,
                           monkeypatch, capsys), colour, ["ID", "STATE", "GIVEN", "RULE", "DEVICE"],
                  states=("attached",))
    assert re.search(r"^1 +attached +usb:2e8a:000a \(added\) +pico \(r1\) +2e8a:000a 'Pico' serial E66\.\.\.B2 at",
                     "\n".join(plain), re.M), plain
    found = {"devices": [{"kind": "usb", "value": "usb:2e8a:000a", "label": "Pico (usb:2e8a:000a) - /dev/ttyACM0",
                          "refused": None, "note": None},
                         {"kind": "input", "value": "/dev/input/event3", "label": "Keyboard - event3",
                          "refused": "an input device", "note": None}], "notes": []}
    plain = clean(rendered(lambda out: [out(line) for line in dv.scan_lines(found)], colour, monkeypatch, capsys),
                  colour, ["GIVE", "AS", "DEVICE"])
    assert plain[0] == "USB devices" and "Input devices" in plain


@pytest.mark.parametrize("colour", COLOURS)
def test_folder_browse_is_a_grid(colour, home, monkeypatch, capsys):
    F = load("folders_slice_b", "folders.py")
    folder = home / "home" / "src"
    (folder / "app").mkdir(parents=True)
    (folder / "notes.txt").write_text("x" * 3000)
    plain = clean(rendered(lambda out: F.browse_command(SimpleNamespace(path=str(folder), files=True, hidden=False,
                                                                        json=False), out), colour, monkeypatch, capsys),
                  colour, ["KIND", "SIZE", "NAME"])
    assert plain[0] == "~/src" and re.search(r"^  file +2\.9 KiB +notes\.txt$", "\n".join(plain), re.M), plain
    assert re.search(r"^  dir +app/$", "\n".join(plain), re.M)


@pytest.mark.parametrize("colour", COLOURS)
def test_hosts_list_is_a_table(colour, monkeypatch, capsys):
    h = load("hosts_slice_b", "hosts.py")
    plain = clean(rendered(lambda out: h.cli(["list", "--cached"], out), colour, monkeypatch, capsys), colour,
                  ["NAME", "REACHED", "SANDBOX-AI", "DESCRIPTION"])
    assert re.search(r"^local +this machine +\S+ +this machine$", "\n".join(plain), re.M), plain


@pytest.mark.parametrize("colour", COLOURS)
def test_hosts_test_shows_the_doctors_findings_as_a_table_in_doctors_words(colour, monkeypatch, capsys):
    h = load("hosts_slice_b2", "hosts.py")
    result = {"fixed": [], "warnings": [], "ssh": True, "version": "sandbox-ai 0.2.90", "error": None,
              "doctor": [{"status": "ok", "check": "Podman", "detail": "5.4"},
                         {"status": "warn", "check": "Login claude", "detail": "not logged in"},
                         {"status": "fail", "check": "Disk", "detail": "99% full"}]}
    plain = clean(rendered(lambda out: h.test_said("ct1", result, out), colour, monkeypatch, capsys), colour,
                  ["DOCTOR", "CHECK", "DETAIL"], states=("WARN", "FAIL"))
    text = "\n".join(plain)
    assert re.search(r"^  WARN +Login claude +not logged in$", text, re.M), plain
    assert re.search(r"^  FAIL +Disk +99% full$", text, re.M) and "Podman" not in text, "only what is not ok"


# --- images, kits, models, plugins, approvals ----------------------------------------------------------------------

@pytest.mark.parametrize("colour", COLOURS)
def test_images_listing_packages_and_history_are_tables(colour, monkeypatch, capsys):
    im = load("images_slice_b", "images.py")
    monkeypatch.setattr(im, "images", lambda podman=None, run=None: [
        {"agent": "claude", "target": "claude", "variant": False, "image": "localhost/claude-sandbox:latest",
         "present": True, "created": "2026-11-03T10:00:00", "size": 2_100_000_000, "agent_version": "2.9.1",
         "extended": False, "status": "current"},
        {"agent": "codex", "target": "codex", "variant": False, "present": False, "status": "not-built",
         "extended": False}])
    plain = clean(rendered(lambda out: im.main([], out=out), colour, monkeypatch, capsys), colour,
                  ["NAME", "AGENT", "CREATED", "SIZE", "EXTENSION"], states=("not built",))
    text = "\n".join(plain)
    assert re.search(r"^claude +2\.9\.1 +2026-11-03 10:00 +2\.0 GiB +no extension$", text, re.M), plain
    assert re.search(r"^codex +- +- +- +not built \(sandbox-ai build codex\)$", text, re.M), plain
    monkeypatch.setattr(im, "packages", lambda agent, podman=None, run=None: [("deb", "git", "1:2.47"),
                                                                              ("npm", "@openai/codex", "1.0")])
    clean(rendered(lambda out: im.main(["packages", "codex"], out=out), colour, monkeypatch, capsys), colour,
          ["KIND", "NAME", "VERSION"])
    monkeypatch.setattr(im, "history", lambda target=None: [
        {"time": "2026-12-30T14:05:00Z", "action": "extend", "target": "claude", "changes": ["+apt jq"]}])
    plain = clean(rendered(lambda out: im.main(["history"], out=out), colour, monkeypatch, capsys), colour,
                  ["TIME", "ACTION", "TARGET", "CHANGES"])
    assert re.search(r"^2026-12-30 14:05 +extend +claude +\+apt jq$", "\n".join(plain), re.M), plain
    monkeypatch.setattr(im, "history", lambda target=None: [])
    lines = rendered(lambda out: im.main(["history"], out=out), colour, monkeypatch, capsys)
    assert [ESC.sub("", line) for line in lines] == ["no changes or builds of extensions yet"], "never nothing at all"


@pytest.mark.parametrize("colour", COLOURS)
def test_images_templates_is_a_table(colour, monkeypatch, capsys):
    sv = load("services_slice_b", "services.py")
    clean(rendered(lambda out: sv.main(["templates"], out=out), colour, monkeypatch, capsys), colour,
          ["TEMPLATE", "WHAT", "IT", "IS"])


@pytest.mark.parametrize("colour", COLOURS)
def test_kits_list_groups_equal_agents_and_fits_the_terminal(colour, monkeypatch, capsys):
    kc = load("kitctl_slice_b", "kitctl.py")
    plain = clean(rendered(lambda out: kc.main(["list"], out=out), colour, monkeypatch, capsys), colour,
                  ["AGENT", "BRINGS"])
    text = "\n".join(plain)
    assert re.search(r"^  every agent +skills: sandbox-ai$", text, re.M), "the built-in skill: one row, not fifteen"
    assert plain[0].startswith("kits of yours") and "~/.local/share/sandbox-ai/kits" in plain[0]


@pytest.mark.parametrize("colour", COLOURS)
def test_models_are_a_table_per_provider(colour, monkeypatch, capsys):
    cm = load("cloud_models_slice_b", "cloud_models.py")
    plain = clean(rendered(lambda out: cm.main(["--agent", "claude"], out=out), colour, monkeypatch, capsys), colour,
                  ["MODEL", "NAME", "CONTEXT", "EFFORT"])
    assert re.search(r"^    claude-opus-4-6 +Claude Opus 4\.6 +200k +low, medium, high, max \(default high\)$",
                     "\n".join(plain), re.M), plain


@pytest.mark.parametrize("columns", [80, 100])
def test_every_agents_models_fit_the_terminal(columns, monkeypatch, capsys):
    """Regression: long names (aliases) and long model ids (OpenRouter) made rows of 87-133 columns at 80; the
    agent's effort line was one unwrapped heading."""
    cm = load("cloud_models_slice_b2", "cloud_models.py")
    monkeypatch.setenv("COLUMNS", str(columns))
    lines = rendered(lambda out: cm.main([], out=out), False, monkeypatch, capsys)
    assert len(lines) > 100 and not [line for line in lines if len(line) > columns], columns
    assert any(line.split() == ["MODEL", "CONTEXT", "EFFORT", "NAME"] for line in lines) or columns > 80


@pytest.mark.parametrize("colour", COLOURS)
def test_plugins_status_is_a_table(colour, monkeypatch, capsys):
    plugins = load("plugins_slice_b", "plugins.py")
    plain = clean(rendered(lambda out: plugins.listed_status(out, []), colour, monkeypatch, capsys), colour,
                  ["AGENT", "FROM", "PLUGINS"])
    assert re.search(r"^codex +the kits \(the same store\) +", "\n".join(plain), re.M), plain


@pytest.mark.parametrize("colour", COLOURS)
def test_approvals_remembered_and_kinds(colour, home, monkeypatch, capsys):
    ap = load("approvals_slice_b", "approvals.py")
    project = str(home / "home" / "app")
    monkeypatch.setattr(ap, "remembered", lambda: {project: {"hosts": ["pypi.org"], "blocked_tcp": ["192.0.2.9:5432"],
                                                             "details": {}}})
    plain = clean(rendered(lambda out: ap.main(["remembered"], out=out), colour, monkeypatch, capsys), colour,
                  ["ACTION", "ENTRY", "WHAT", "IT", "IS,", "WHERE", "IT", "CAME", "FROM"], states=("allow", "block"))
    assert plain[0] == "~/app" and re.search(r"^  block +192\.0\.2\.9:5432 +address", "\n".join(plain), re.M), plain
