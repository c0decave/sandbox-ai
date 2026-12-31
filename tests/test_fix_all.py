"""Everything a start lacks, at once, and defaults that work (user, 2026-11-29: "wenn was fehlt oder verkehrt ist wird
oft nur z.b. ein mcp angezeigt, bis das problem behoben ist, dann der zweite..."; "alle MCP server müssen PER DEFAULT
funktionieren").

The real ./sandbox-ai as a user runs it, with only Podman, tmux and npm faked (tests/live_fakes.py):

- a --mount whose folder is not there is a fix of the plan (made, empty) - not only a refusal;
- an MCP server the workspace's project file defines, named by a start that reads no project file (--no-config), is a
  fix too: the start without --no-config (the file trusted first where it is not) - a choice of yours, never --fix's;
- the plan holds everything the start lacks, whichever refusal came first;
- an MCP server's own folder is not said to be "sandbox-ai's own folder" where your HOME is reached through a link;
- an MCP server whose /work is the start's workspace by default never gets a shared folder so (the temporary
  directory, your HOME, the root directory): a folder of its own for that workspace instead, said.
"""
import importlib.util
import json
import os
import re
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import home_guard  # noqa: E402

home_guard.ensure()

import live_fakes as F  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
CLAUDE = "localhost/claude-sandbox:latest"
CODEX = "localhost/codex-sandbox:latest"
DIGEST = "sha256:" + "b" * 64
BINWALK = {"id": "hub:binwalk", "name": "binwalk", "title": "binwalk", "kind": "oci",
           "image": "ghcr.io/c0decave/axross-mcp-binwalk", "digest": DIGEST, "network": "none",
           "mounts": [{"target": "/work", "required": True,
                       "description": "The folder with the firmware images (read-only is enough)"},
                      {"target": "/out", "description": "A folder for extracted files (tick writable)"}]}
CFR = {"id": "mcp:cfr", "name": "cfr", "title": "cfr", "kind": "oci", "image": "ghcr.io/c0decave/sandbox-ai-mcp-cfr",
       "digest": DIGEST, "network": "none",
       "mounts": [{"target": "/work", "required": True, "description": "The folder with the JARs, read-only"}]}
BINWALK_IMAGE = f"ghcr.io/c0decave/axross-mcp-binwalk@{DIGEST}"
CFR_IMAGE = f"ghcr.io/c0decave/sandbox-ai-mcp-cfr@{DIGEST}"


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def host(tmp_path):
    return F.Host(tmp_path / "h")


def catalog(tmp_path, entries):
    path = tmp_path / "catalog.json"
    path.write_text(json.dumps({"schema": "axross-mcp-catalog", "version": 1, "entries": entries}))
    return str(path)


def add(host, tmp_path, entry, *more):
    added = host.run("mcp", "add", entry["name"], "--catalog", catalog(tmp_path, [BINWALK, CFR]), "--no-pull",
                     "--unsigned", *more)
    assert added.returncode == 0, added.stderr


def flat(text):
    return " ".join(text.split())


def plan_of(host, *args, **kw):
    done = host.run(*args, "--fix-plan", **kw)
    assert done.returncode == 0, done.stderr
    return {item["id"]: item for item in json.loads(done.stdout)["fixes"]}


# --- a --mount whose folder is not there --------------------------------------------------------------------------

def test_a_mount_whose_folder_is_not_there_is_a_fix_of_the_plan(host):
    host.add_image(CLAUDE)
    missing = host.directory / "apk"
    plan = plan_of(host, "claude", "--mount", f"{missing}:/mnt/apks:ro")
    item = plan[f"folder:{missing}"]
    assert item["verdict"] == "offered" and item["needed"] and not item["unsigned"] and not item["terminal"]
    assert item["commands"] == [["sandbox-ai", "folder", "create", "--", str(missing)]]
    assert item["missing"] == f"the folder {missing} of --mount {missing}:/mnt/apks:ro is not there"
    assert not missing.exists(), "a plan makes nothing"


def test_fix_makes_the_folder_empty_and_the_start_goes_on(host):
    host.add_image(CLAUDE)
    missing = host.directory / "deep" / "apk"
    done = host.run("claude", "--mount", f"{missing}:/mnt/apks:ro", "--fix")
    assert missing.is_dir() and list(missing.iterdir()) == [], done.stderr[-1500:]
    assert missing.stat().st_mode & 0o777 == 0o700
    assert host.stopped_at() is not None, done.stderr[-1500:]  # (the start went on: as far as its pod)
    assert "what the start lacked is there now: it goes on" in done.stderr


def test_without_fix_the_refusal_is_as_before_and_ends_with_the_command(host):
    host.add_image(CLAUDE)
    missing = host.directory / "apk"
    done = host.run("claude", "--mount", f"{missing}:/mnt/apks:ro")
    text = flat(done.stderr)
    assert done.returncode != 0 and not missing.exists()
    assert f"Mount source unavailable: --mount {missing}:/mnt/apks:ro: {missing} is not there" in text
    assert f"sandbox-ai folder create -- {missing}" in text
    assert "Or start again with --fix: sandbox-ai does it first, without asking." in text


def test_folder_create_says_in_words_what_is_in_the_way(host):
    file = host.directory / "a-file"
    file.write_text("x")
    done = host.run("folder", "create", "--", str(file / "below"))
    assert done.returncode != 0 and "is a file" in flat(done.stderr), done.stderr
    relative = host.run("folder", "create", "--", "relative/path")
    assert relative.returncode != 0 and "absolute" in relative.stderr
    there = host.directory / "there"
    there.mkdir(mode=0o755)
    assert host.run("folder", "create", "--", str(there)).returncode == 0  # (there already: left as it is)
    assert there.stat().st_mode & 0o777 == 0o755
    # a link that leads nowhere on the way: nothing is made behind it
    (host.directory / "link").symlink_to(host.directory / "nowhere")
    done = host.run("folder", "create", "--", str(host.directory / "link" / "made"))
    assert done.returncode != 0 and "symbolic link" in done.stderr, done.stderr
    assert not (host.directory / "nowhere").exists()
    # a link an agent may have planted in a workspace of an earlier start is not followed either
    host.add_image(CLAUDE)
    host.run("claude")  # (a start: its workspace is a tree a sandbox can write from now on)
    outside = host.directory / "outside"
    outside.mkdir()
    (host.workspace / "planted").symlink_to(outside)
    done = host.run("folder", "create", "--", str(host.workspace / "planted" / "made"))
    assert done.returncode != 0 and "symlink" in done.stderr and not (outside / "made").exists(), done.stderr
    # several at once; a risk a start would say is noted (said with --debug), and the folder is made all the same
    one, two = host.directory / "a" / "one", host.home / ".config" / "sandbox-ai" / "two"
    done = host.run("--debug", "folder", "create", str(one), str(two))
    assert done.returncode == 0 and one.is_dir() and two.is_dir(), done.stderr
    assert "sandbox-ai's own folder" in done.stderr


# --- everything at once -------------------------------------------------------------------------------------------

def test_the_plan_holds_everything_whichever_refusal_came_first(host, tmp_path):
    """The start lacks its image, a mount's folder, an identity, an MCP server and a service's image: one plan
    names all five, and --fix makes them and starts."""
    missing = host.directory / "apk"
    host.env["SANDBOX_AI_LOCAL_CATALOGS"] = str(tmp_path / "none")
    options = ("claude", "--mount", f"{missing}:/mnt/apks:ro", "--identity", "work", "--mcp", "nowhere",
               "--service", "adb:port=5038,env=ADB_PORT=5038")
    plan = plan_of(host, *options)
    assert {f"folder:{missing}", "identity:work", "mcp:nowhere", "service:adb"} <= set(plan), sorted(plan)
    assert any(ident.startswith("image:") for ident in plan), sorted(plan)
    # (the same plan when the folder's refusal is not the first one: the options in another order)
    again = plan_of(host, "claude", "--identity", "work", "--mcp", "nowhere", "--service",
                    "adb:port=5038,env=ADB_PORT=5038", "--mount", f"{missing}:/mnt/apks:ro")
    assert set(again) == set(plan)
    # a refusal names them all, with every command to copy
    refused = host.run(*options)
    text = flat(refused.stderr)
    assert refused.returncode != 0
    for command in (f"sandbox-ai folder create -- {missing}", "sandbox-ai build claude",
                    "sandbox-ai images build-image adb --builtin adb", "sandbox-ai identities add"):
        assert command in text, (command, refused.stderr)


def test_a_source_that_reads_like_a_file_is_shown_never_made(host):
    host.add_image(CLAUDE)
    for name, dest in (("data.json", "/mnt/data.json"), (".npmrc", "/mnt/npmrc"), ("cfg", "/mnt/cfg.toml")):
        source = host.directory / name
        plan = plan_of(host, "claude", "--mount", f"{source}:{dest}:ro")
        item = plan[f"folder:{source}"]
        assert item["verdict"] == "manual" and "which of the two it is, is yours to say" in item["why"], item
        done = host.run("claude", "--mount", f"{source}:{dest}:ro", "--fix")
        assert done.returncode != 0 and not source.exists(), done.stderr[-800:]


def test_two_mounts_whose_folders_are_not_there_are_two_fixes(host):
    host.add_image(CLAUDE)
    one, two = host.directory / "one", host.directory / "two"
    plan = plan_of(host, "claude", "--mount", f"{one}:/mnt/one:ro", "--mount", f"{two}:/mnt/two:rw")
    assert {f"folder:{one}", f"folder:{two}"} <= set(plan)
    done = host.run("claude", "--mount", f"{one}:/mnt/one:ro", "--mount", f"{two}:/mnt/two:rw", "--fix")
    assert one.is_dir() and two.is_dir() and host.stopped_at() is not None, done.stderr[-1500:]


# --- an MCP server of a project file the start does not read -------------------------------------------------------

PROJECT = {"version": 1, "agent": "claude", "mcp_servers": {
    "search": {"command": ["python3", "-c", "pass"], "description": "the project's search"}}}


def project(host, trusted):
    file = host.workspace / ".sandbox-ai.json"
    file.write_text(json.dumps(PROJECT, indent=2) + "\n")
    if trusted:
        done = host.run("wizard", "trust", str(file), "--yes")
        assert done.returncode == 0, done.stdout + done.stderr
    return file


def test_a_server_of_the_unread_project_file_is_a_choice_to_start_with_the_file(host):
    host.add_image(CLAUDE)
    file = project(host, trusted=True)
    plan = plan_of(host, "claude", "--no-config", "--mcp", "search")
    item = plan[f"project:{file}"]
    assert item["verdict"] == "offered" and item["choice"], item
    assert item["options"] == {"add": [], "remove": [], "flags": ["--no-config"]} and item["commands"] == []
    assert "--no-config" not in item["start"] and "--mcp search" in item["start"]
    assert "search" in item["missing"] and str(file) in item["missing"]
    assert "mcp:search" not in plan, "the project's own server is not looked for in a catalog"
    # --fix never takes a choice; named, it is taken and the start goes on reading the file
    refused = host.run("claude", "--no-config", "--mcp", "search", "--fix")
    assert refused.returncode != 0 and "Unknown MCP server: search" in refused.stderr
    assert "Start it this way instead:" in refused.stderr
    done = host.run("claude", "--no-config", "--mcp", "search", "--fix-only", f"project:{file}")
    assert "going on as: sandbox-ai claude --mcp search" in done.stderr, done.stderr[-2000:]
    assert "Unknown MCP server" not in done.stderr.split("going on as:")[1]


def test_an_untrusted_project_file_is_trusted_first_on_a_terminal_only(host):
    host.add_image(CLAUDE)
    file = project(host, trusted=False)
    item = plan_of(host, "claude", "--no-config", "--mcp", "search")[f"project:{file}"]
    assert item["commands"] == [["sandbox-ai", "wizard", "trust", str(file)]] and item["terminal"]
    assert item["options"]["flags"] == ["--no-config"] and item["choice"] and item["security"]
    refused = host.run("claude", "--no-config", "--mcp", "search")
    assert f"  sandbox-ai wizard trust {file} && sandbox-ai claude --mcp search" in refused.stderr, refused.stderr
    # without a terminal nothing is trusted, by --fix-only neither
    done = host.run("claude", "--no-config", "--mcp", "search", "--fix-only", f"project:{file}")
    assert done.returncode != 0
    assert host.run("wizard", "trust", "--list").stdout.count(str(file)) == 0


def test_on_a_terminal_the_file_is_shown_trusted_after_a_yes_and_the_start_goes_on_reading_it(host):
    """Everything in one list - the --mount's folder with it -, the project file as the way only you choose (No its
    default): shown by its own command, trusted after your yes, and the start goes on without --no-config."""
    from test_fixes_e2e import on_terminal
    host.add_image(CLAUDE, CODEX)
    file = project(host, trusted=False)
    apk = host.directory / "apk"
    status, said = on_terminal(host, "claude", "--no-config", "--mcp", "search", "--mount", f"{apk}:/mnt/apks:ro",
                               answers=[("[Y]es, all / [c]hoose / [n]o:", ""), ("[y/N]", "y"),
                                        ("Trust this configuration", "y")])
    host.run("mcp", "stop", "search")
    text = flat(said)
    assert f"the folder {apk} of --mount {apk}:/mnt/apks:ro is not there" in text
    assert f"the MCP server search is defined by the project file {file}, which this start does not read" in text
    assert "-> if you want it so: look at the project file and trust it" in text
    assert f"{file} takes effect as:" in text and "Trusted." in text
    assert f"going on as: sandbox-ai claude --mcp search --mount {apk}:/mnt/apks:ro" in text, said[-2500:]
    assert apk.is_dir() and str(file) in host.run("wizard", "trust", "--list").stdout
    assert "Unknown MCP server" not in text.split("going on as:")[1]


# --- an MCP server's own folder behind a HOME that is a link --------------------------------------------------------

def linked_home(host):
    """HOST's HOME reached through a symbolic link, as a HOME that lies on another disk is;
    the XDG folders named through it."""
    link = host.directory / "home-link"
    link.symlink_to(host.home)
    host.env.update(HOME=str(link), XDG_CONFIG_HOME=str(link / ".config"), XDG_DATA_HOME=str(link / ".local/share"),
                    XDG_STATE_HOME=str(link / ".local/state"), XDG_CACHE_HOME=str(link / ".cache"))
    return link


def test_its_own_folder_is_not_sandbox_ais_own_folder_where_home_is_behind_a_link(host, tmp_path):
    linked_home(host)
    add(host, tmp_path, BINWALK)
    host.add_image(BINWALK_IMAGE, CODEX)
    run = host.run("codex", "--mcp", "binwalk", "--dry-run")
    assert run.returncode == 0, run.stderr
    assert "sandbox-ai's own folder" not in run.stderr, run.stderr
    # ... and not at a real start, which makes the folder
    run = host.run("codex", "--mcp", "binwalk")
    host.run("mcp", "stop", "binwalk")
    assert "sandbox-ai's own folder" not in run.stderr, run.stderr


def test_behind_that_link_a_folder_of_sandbox_ais_own_is_still_said(host, tmp_path):
    """The exemption is for exactly the server's own folder as sandbox-ai makes it: a folder you chose in sandbox-ai's
    data, another server's folder, and a link planted in its place are said as before."""
    link = linked_home(host)
    add(host, tmp_path, BINWALK)
    host.add_image(BINWALK_IMAGE, CODEX)
    host.run("codex", "--mcp", "binwalk")  # (a start makes the folder; the fake Podman stops it at its pod)
    host.run("mcp", "stop", "binwalk")
    (made,) = (host.home / ".local/share/sandbox-ai/mcp-folders/binwalk/.workspaces").glob("*/out")
    elsewhere = host.home / ".local/share/sandbox-ai/approvals-like"
    elsewhere.mkdir()
    made.rmdir()
    made.symlink_to(elsewhere)
    run = host.run("codex", "--mcp", "binwalk", "--dry-run")
    assert "sandbox-ai's own folder" in run.stderr or run.returncode != 0, run.stderr
    made.unlink()
    for chosen in (link / ".local/share/sandbox-ai/chosen", link / ".local/share/sandbox-ai/mcp-folders/other/out",
                   link / ".local/share/sandbox-ai/mcp-folders", link / ".config/sandbox-ai"):
        chosen.mkdir(parents=True, exist_ok=True)
        assert host.run("mcp", "set", "binwalk", "--mount", f"/out={chosen}:rw").returncode == 0
        run = host.run("codex", "--mcp", "binwalk", "--dry-run")
        assert "sandbox-ai's own folder" in run.stderr, (chosen, run.stderr)


def test_the_exemption_is_exactly_the_folder_as_made(tmp_path, monkeypatch):
    """Unit: mcp.managed_folder names the server's own folders by the data directory as it resolves and the parts
    sandbox-ai makes below it - nothing else of sandbox-ai's data."""
    m = load("sandbox_mcp_fix_all_test", "mcp.py")
    real = tmp_path / "ext" / "home"
    real.mkdir(parents=True)
    (tmp_path / "home").symlink_to(real)
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "home" / ".local/share"))
    data = real / ".local/share/sandbox-ai"
    key = m.workspace_key("/p")
    assert m.managed_folder("smali", "/out", str(m.own_folder("smali", "/out"))) == data / "mcp-folders/smali/out"
    assert m.managed_folder("smali", "/out", str(m.workspace_folder("smali", "/out", "/p"))) == \
        data / "mcp-folders/smali/.workspaces" / key / "out"
    # (given by its resolved spelling too: a definition written when HOME was named so)
    assert m.managed_folder("smali", "/out", str(data / "mcp-folders/smali/out")) == data / "mcp-folders/smali/out"
    for other in (data, data / "mcp-folders", data / "mcp-folders/smali", data / "mcp-folders/jadx/out",
                  data / "mcp-folders/smali/work", data / "mcp-folders/smali/.workspaces" / key,
                  data / "mcp-folders/smali/.workspaces/nokey/out", data / "auth", tmp_path / "elsewhere/out"):
        assert m.managed_folder("smali", "/out", str(other)) is None, other
    assert m.managed_folder("smali", "/out", m.WORKSPACE_HOST) is None


# --- /work by default: the start's workspace, never a shared folder ------------------------------------------------

def own_work(host, said):
    """The folder of cfr's own the start's note names for its /work."""
    (found,) = set(re.findall(r"it gets a folder of its own instead \((\S+): put there", said))
    assert Path(found).parent.parent == host.home / ".local/share/sandbox-ai/mcp-folders/cfr/.workspaces"
    assert Path(found).name == "work"
    return found


@pytest.mark.parametrize("shared", ["tmp", "home"])
def test_a_shared_workspace_is_never_an_mcp_servers_work_by_default(host, tmp_path, shared):
    """Der Launcher: "MCP server cfr: mount /work /tmp is or holds /tmp/sandbox-ai-1000" - cfr's /work was the start's
    workspace, and that start's was the temporary directory."""
    add(host, tmp_path, CFR, "--mount", "/work=workspace")  # (the project: the default is the exchange folder now)
    host.add_image(CFR_IMAGE, CODEX)
    temporary = host.directory / "tmp"
    temporary.mkdir()
    (temporary / "sandbox-ai-1000").mkdir()
    host.env["TMPDIR"] = str(temporary)
    workspace = temporary if shared == "tmp" else host.home
    run = host.run("codex", "--workspace", str(workspace), "--mcp", "cfr", "--dry-run")
    assert run.returncode == 0, run.stderr
    said = flat(run.stderr)
    assert f"MCP server cfr: mount /work {workspace}" not in said, run.stderr
    assert "MCP server cfr: its /work is the start's workspace by default" in said, run.stderr
    own = own_work(host, said)
    assert "--mcp-mount cfr:/work=FOLDER" in said
    assert "sandbox-ai's own folder" not in "".join(line for line in run.stderr.splitlines() if "MCP server" in line)
    # a real start makes that folder and mounts it - never the shared one
    run = host.run("codex", "--workspace", str(workspace), "--mcp", "cfr")
    host.run("mcp", "stop", "cfr")
    assert Path(own).is_dir(), run.stderr[-2000:]
    assert f"/work={own}:ro) started" in run.stderr, run.stderr[-2000:]
    assert f"/work={workspace}:ro" not in run.stderr


def test_a_folder_given_to_it_is_mounted_whatever_it_is_and_a_project_keeps_its_workspace(host, tmp_path):
    add(host, tmp_path, CFR, "--mount", "/work=workspace")
    host.add_image(CFR_IMAGE, CODEX)
    temporary = host.directory / "tmp"
    temporary.mkdir()
    host.env["TMPDIR"] = str(temporary)
    # yours to choose: given, with the launcher's warning of that folder
    run = host.run("codex", "--workspace", str(temporary), "--mcp", "cfr", "--mcp-mount", f"cfr:/work={temporary}:ro",
                   "--dry-run")
    assert run.returncode == 0, run.stderr
    (entry,) = [entry for entry in json.loads(run.stdout)["mcp"] if entry["name"] == "cfr"]
    assert entry["own_mounts"] == [{"target": "/work", "host": str(temporary), "mode": "ro"}]
    assert "by default" not in run.stderr
    # a project's folder is its /work as before
    run = host.run("codex", "--mcp", "cfr")
    host.run("mcp", "stop", "cfr")
    assert "by default" not in run.stderr
    assert f"/work={host.workspace}:ro) started" in run.stderr, run.stderr[-2000:]


# --- a preset's folders: defaults that work -----------------------------------------------------------------------

def test_android_debugging_s_folders_have_defaults_that_the_start_makes(tmp_path, monkeypatch):
    """The user typed /work/apk for the preset's APKs (a path of the sandbox; the host had none): "warum haben wir
    für sowas nicht funktionierende default werte???". Its two folders have defaults now - folders of yours below
    ~/sandbox-ai/android-debugging - and nothing is left to fill in."""
    P = load("sandbox_presets_fix_all_test", "presets.py")
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    apks, out = (tmp_path / "home/sandbox-ai/android-debugging" / name for name in ("apks", "out"))
    preset = P.load("android-debugging")
    assert preset["values"]["apks"]["default"] == "~/sandbox-ai/android-debugging/apks"
    assert preset["values"]["apks"]["create"] is True and preset["values"]["out"]["create"] is True
    values, lacking = P.checked_values(preset, {})
    assert values["apks"] == str(apks) and values["out"] == str(out) and lacking == [], lacking
    argv = P.apply(["claude", "--preset", "android-debugging"])
    assert f"{apks}:/mnt/apks:ro" in argv and f"{out}:/mnt/out:rw" in argv and f"jadx:/work={apks}:ro" in argv
    assert not apks.exists(), "the start that mounts it makes it (the launcher), not the reading of a preset"


def test_a_mount_of_sandbox_ais_own_folder_in_your_home_is_made_by_the_start(host):
    """~/sandbox-ai/PRESET/NAME (a preset's default folder): made, empty, by the start that names it - a dry run and
    a plan make nothing and take it as there; any other folder is offered, never made unasked."""
    host.add_image(CLAUDE)
    data = host.home / "sandbox-ai" / "android-debugging" / "apks"
    mount = f"{data}:/mnt/apks:ro"
    checked = host.run("claude", "--mount", mount, "--dry-run")
    assert checked.returncode == 0 and not data.exists(), checked.stderr
    assert not any(ident.startswith("folder:") for ident in plan_of(host, "claude", "--mount", mount))
    assert not data.exists(), "a plan makes nothing"
    done = host.run("claude", "--mount", mount)
    assert data.is_dir() and data.stat().st_mode & 0o777 == 0o700 and list(data.iterdir()) == []
    assert f"agent-sandbox: made {data} (it was not there" in done.stderr and host.stopped_at() is not None
    # given as ~/..., as a preset's default is
    again = host.run("claude", "--mount", "~/sandbox-ai/android-debugging/out:/mnt/out:rw")
    assert (host.home / "sandbox-ai/android-debugging/out").is_dir(), again.stderr[-800:]
    # an MCP server's folder there is made the same way, read-only or not (a preset gives its servers that folder)
    served = host.home / "sandbox-ai" / "android-debugging" / "served"
    add(host, host.directory, CFR)
    host.add_image(CFR_IMAGE)
    checked = host.run("claude", "--mcp", "cfr", "--mcp-mount", f"cfr:/work={served}:ro", "--dry-run")
    assert checked.returncode == 0 and not served.exists(), checked.stderr
    done = host.run("claude", "--mcp", "cfr", "--mcp-mount", f"cfr:/work={served}:ro")
    host.run("mcp", "stop", "cfr")
    assert served.is_dir(), done.stderr[-1500:]
    elsewhere = host.directory / "elsewhere"
    refused = host.run("claude", "--mcp", "cfr", "--mcp-mount", f"cfr:/work={elsewhere}:ro", "--dry-run")
    assert refused.returncode != 0 and "a read-only folder must be there" in refused.stderr
    # never through a link to elsewhere, never deeper than a preset's folder, never another folder of your HOME
    outside = host.directory / "outside"
    outside.mkdir()
    (host.home / "sandbox-ai" / "link").symlink_to(outside)
    for source in (host.home / "sandbox-ai/link/made", host.home / "sandbox-ai/a/b/c/d/e", host.home / "other/apks",
                   host.home / "sandbox-ai/.hidden/x"):
        refused = host.run("claude", "--mount", f"{source}:/mnt/x:ro")
        assert refused.returncode != 0 and "Mount source unavailable" in refused.stderr, (source, refused.stderr)
        assert not source.exists() and not (outside / "made").exists()


def test_create_is_only_for_a_folder_below_sandbox_ais_folder_in_your_home():
    P = load("sandbox_presets_fix_all_check", "presets.py")
    base = {"format": "sandbox-ai preset", "version": 1, "id": "x", "title": "x", "description": "x",
            "category": "simple", "options": ["--mount", "{data}:/mnt/data:ro"]}

    def found(spec):
        return [line for line in P.problems({**base, "values": {"data": spec}}) if "create" in line]
    assert found({"label": "d", "kind": "folder", "default": "~/sandbox-ai/x/data", "create": True}) == []
    for spec in ({"label": "d", "kind": "folder", "default": "~/.ssh", "create": True},
                 {"label": "d", "kind": "folder", "default": "~/sandbox-ai/../.ssh", "create": True},
                 {"label": "d", "kind": "folder", "default": "/tmp/x", "create": True},
                 {"label": "d", "kind": "folder", "create": True},
                 {"label": "d", "kind": "text", "default": "~/sandbox-ai/x", "create": True},
                 {"label": "d", "kind": "folder", "default": "~/sandbox-ai/x/data", "create": "yes"}):
        assert found(spec), spec


# --- an MCP server's read-only folder (--mcp-mount NAME:TARGET=HOST:ro) that is not there --------------------------

def test_an_mcp_servers_read_only_folder_that_is_not_there_is_a_fix_of_the_plan(host, tmp_path):
    """User 2026-12-09 (android-debugging): `MCP server jadx: --mount /work=/home/USER/apks:ro: the folder
    ... is not there; a read-only folder must be there` stopped the start, while the same folder as the sandbox's
    --mount is a fix the start offers (made, empty). A preset must start out of the box: the server's read-only folder
    is offered and made the same way."""
    host.add_image(CLAUDE)
    add(host, tmp_path, CFR)
    missing = host.directory / "apk-analysis"
    plan = plan_of(host, "claude", "--mcp", "cfr", "--mcp-mount", f"cfr:/work={missing}:ro")
    item = plan[f"folder:{missing}"]
    assert item["verdict"] == "offered" and item["commands"] == [["sandbox-ai", "folder", "create", "--", str(missing)]]
    assert item["missing"] == f"the folder {missing} of --mcp-mount cfr:/work={missing}:ro is not there"
    assert not missing.exists(), "a plan makes nothing"
    done = host.run("claude", "--mcp", "cfr", "--mcp-mount", f"cfr:/work={missing}:ro", "--fix")
    assert missing.is_dir() and list(missing.iterdir()) == [], done.stderr[-1500:]
