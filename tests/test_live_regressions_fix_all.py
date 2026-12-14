"""What the user ran into on 2026-11-29 (the app's Board on Arch Linux, the preset android-debugging), end to end: the
real ./sandbox-ai entry point as a subprocess, with only Podman, tmux and npm faked (live_fakes.py). One test per
report, its error line quoted. "wenn was fehlt oder verkehrt ist wird oft nur z.b. ein mcp angezeigt, bis das problem
behoben ist, dann der zweite..." - "alle MCP server müssen PER DEFAULT funktionieren".

(Paths of the user's machine are shortened to "…": the lines are quoted for what they say, not for where.)
"""
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import home_guard  # noqa: E402

home_guard.ensure()

from live_fakes import Host  # noqa: E402
from test_fix_all import (  # noqa: E402
    BINWALK, BINWALK_IMAGE, CFR, CFR_IMAGE, CLAUDE, CODEX, DIGEST, add, flat, linked_home, plan_of, project)

FRIDA = {"id": "c0:frida", "name": "frida", "title": "frida", "kind": "oci",
         "image": "ghcr.io/c0decave/sandbox-ai-mcp-frida", "digest": DIGEST, "network": "none",
         "mounts": [{"target": "/work", "required": True, "description": "The APKs, read-only"},
                    {"target": "/out", "description": "A folder for what it writes (tick writable)"}]}


@pytest.fixture
def host(tmp_path):
    return Host(tmp_path / "h")


def catalogs(host, *entries):
    """A catalog of this host's own (not signed: a local one) that a start reads without the network."""
    folder = host.directory / "catalogs" / "c0"
    folder.mkdir(parents=True)
    (folder / "catalog.json").write_text(json.dumps({"schema": "axross-mcp-catalog", "version": 1,
                                                     "entries": list(entries)}))
    host.env["SANDBOX_AI_LOCAL_CATALOGS"] = str(host.directory / "catalogs")


def test_mount_source_unavailable_is_a_folder_the_start_offers_to_make(host):
    """User: 'Der Launcher lehnt ab: agent-sandbox: Mount source unavailable: --mount /work/apk:/mnt/apks:ro:
    /work/apk is not there (a kept start whose folder is gone starts without it: sandbox-ai resume NAME --drop-option
    --mount) <--- warum wird das nicht zur laufzeit erstellt???'. The folder is a fix of the start's plan: listed
    with its command, made (empty, 0700) by --fix or after a yes, and the start goes on; the dry run the app's Board
    reads carries the fix, so the Board says what is not there yet and offers it."""
    host.add_image(CLAUDE)
    apk = host.directory / "work" / "apk"
    mount = f"{apk}:/mnt/apks:ro"
    refused = host.run("claude", "--mount", mount)
    assert f"Mount source unavailable: --mount {mount}: {apk} is not there" in refused.stderr
    assert f"sandbox-ai folder create -- {apk}" in refused.stderr and refused.returncode != 0
    checked = host.run("claude", "--mount", mount, "--dry-run")
    said = json.loads(checked.stdout.strip().splitlines()[-1])
    assert said["refused"].startswith("Mount source unavailable") and \
        [item["id"] for item in said["fixes"]] == [f"folder:{apk}"] and not apk.exists()
    done = host.run("claude", "--mount", mount, "--fix")
    assert apk.is_dir() and host.stopped_at() is not None, done.stderr[-1500:]


def test_cfr_s_work_is_never_the_temporary_directory_by_default(host, tmp_path):
    """User: 'wtf...Der Launcher lehnt ab: agent-sandbox: warning: MCP server cfr: mount /work /tmp is or holds
    /tmp/sandbox-ai-1000, sandbox-ai's SSH connections: the agent can connect to a socket there and reach what runs
    as you' and 'MCP server cfr: mount /work /tmp holds the socket /tmp/.X11-unix/X0'. cfr's /work is the start's
    workspace by default, and that start's was /tmp: a default never gives a server a folder your other programs
    share - it gets a folder of its own for that workspace, said with where it is."""
    add(host, tmp_path, CFR)
    host.add_image(CFR_IMAGE, CODEX)
    temporary = host.directory / "tmp"
    (temporary / "sandbox-ai-1000").mkdir(parents=True)
    host.env["TMPDIR"] = str(temporary)
    run = host.run("codex", "--workspace", str(temporary), "--mcp", "cfr", "--dry-run")
    assert run.returncode == 0, run.stderr
    said = flat(run.stderr)
    assert f"MCP server cfr: mount /work {temporary}" not in said, run.stderr
    # 0.2.80 (user: exchange is the default /work of a server): cfr's /work is an exchange folder of the session, never
    # the start's workspace - so never the temporary directory, and nothing about its /work is to be said.
    assert "MCP server cfr: mount /work" not in said and "MCP server cfr: its /work" not in said, run.stderr


def test_smali_s_own_out_is_not_called_sandbox_ais_own_folder_behind_a_linked_home(host, tmp_path):
    """User: 'agent-sandbox: warning: MCP server smali: mount /out
    …/.local/share/sandbox-ai/mcp-folders/smali/.workspaces/53ea0fa808718b0e/out lies in …/.local/share/sandbox-ai,
    sandbox-ai's own folder: the agent can change sandbox-ai itself - its approvals, network rules and policy, the
    trust store, its own run's records'. The folder is the one sandbox-ai made for that server and workspace (0700,
    never through a link; nothing sandbox-ai reads is in it); the user's HOME is reached through a link, and the
    exemption compared the path as named with the path as resolved. A folder of sandbox-ai's own that you choose
    is still said."""
    link = linked_home(host)
    add(host, tmp_path, BINWALK)  # (as smali: /work the start's workspace, /out a folder of its own)
    host.add_image(BINWALK_IMAGE, CODEX)
    run = host.run("codex", "--mcp", "binwalk", "--dry-run")
    assert run.returncode == 0 and "sandbox-ai's own folder" not in run.stderr, run.stderr
    chosen = link / ".local/share/sandbox-ai/approvals"
    chosen.mkdir(parents=True)
    assert host.run("mcp", "set", "binwalk", "--mount", f"/out={chosen}:rw").returncode == 0
    assert "sandbox-ai's own folder" in host.run("codex", "--mcp", "binwalk", "--dry-run").stderr


def test_unknown_mcp_server_frida_and_everything_else_missing_is_one_plan(host):
    """User: 'agent-sandbox: Unknown MCP server: frida; defined: axross, cfr, demo, duckduckgo, ...; add a server with
    sandbox-ai mcp add (sandbox-ai mcp catalog lists the catalogs' servers), or start without it' - shown alone,
    and the next refusal only once it was solved: 'wenn was fehlt oder verkehrt ist wird oft nur z.b. ein mcp
    angezeigt, bis das problem behoben ist, dann der zweite...'. One plan names the server (added from its catalog,
    with its default folders), the --mount's folder and the service's image - whichever is refused first."""
    catalogs(host, FRIDA)
    host.add_image(CLAUDE)
    apk = host.directory / "apk"
    options = ("claude", "--mcp", "frida", "--mount", f"{apk}:/mnt/apks:ro", "--service",
               "service:image=adb,port=5038")
    plan = plan_of(host, *options)
    assert {"mcp:frida", f"folder:{apk}", "service:adb"} <= set(plan), sorted(plan)
    frida = plan["mcp:frida"]
    assert frida["verdict"] == "offered" and frida["commands"][0][:4] == ["sandbox-ai", "mcp", "add", "frida"]
    assert "/work: an exchange folder of the session" in frida["title"] and "/out: its own folder" in frida["title"]
    refused = host.run(*options)
    text = flat(refused.stderr)
    assert refused.returncode != 0 and "Everything that is missing:" in text
    for lacking in ("the MCP server frida is not added on this host", f"the folder {apk} of --mount",
                    "the service image adb (sandbox-ai's own Containerfile) is not built on this host"):
        assert lacking in text, (lacking, refused.stderr)
    for command in ("sandbox-ai mcp add frida", f"sandbox-ai folder create -- {apk}",
                    "sandbox-ai images build-image adb --builtin adb"):
        assert command in text, (command, refused.stderr)


def test_unknown_mcp_server_search_fetch_of_the_unread_project_file_is_offered(host):
    """User: 'Der Launcher lehnt ab: agent-sandbox: Unknown MCP server: search, fetch; defined: axross, cfr, ... .
    …/qwen-next-test/.sandbox-ai.json defines search, fetch, but this start reads no project file there (it is
    started with --no-config): start it without --no-config once that file is trusted (sandbox-ai wizard trust
    FILE)'. The start without --no-config is a fix of the plan (a choice of yours: never --fix's), and the refusal
    ends with that whole command line."""
    host.add_image(CLAUDE)
    file = project(host, trusted=True)
    refused = host.run("claude", "--no-config", "--mcp", "search")
    assert "Unknown MCP server: search" in refused.stderr and "this start reads no project file there" in \
        flat(refused.stderr)
    assert "Start it this way instead:\n  sandbox-ai claude --mcp search" in refused.stderr, refused.stderr
    item = plan_of(host, "claude", "--no-config", "--mcp", "search")[f"project:{file}"]
    assert item["verdict"] == "offered" and item["options"]["flags"] == ["--no-config"] and item["choice"]
    done = host.run("claude", "--no-config", "--mcp", "search", "--fix-only", f"project:{file}")
    assert "going on as: sandbox-ai claude --mcp search" in done.stderr, done.stderr[-1500:]


def test_service_image_adb_is_offered_by_the_plan_and_carried_by_the_dry_run(host):
    """User: 'Der Launcher lehnt ab: agent-sandbox: --service service: no image adb of yours; it is one of
    sandbox-ai's own Containerfiles, built once with: sandbox-ai images build-image adb --builtin adb (the app's
    start builds it when needed, after asking), or give image=NAME of one of yours; your images: none yet; see
    sandbox-ai images list'. The refusal the app's Board reads (a dry run) carries the fix - the Board says "Not
    there yet ..." and Start offers it instead of only showing the refusal -, and --fix builds it and starts."""
    host.add_image(CLAUDE)
    options = ("claude", "--service", "service:image=adb,port=5038")
    checked = host.run(*options, "--dry-run")
    assert "--service service: no image adb of yours; it is one of sandbox-ai's own Containerfiles" in checked.stderr
    said = json.loads(checked.stdout.strip().splitlines()[-1])
    (fix,) = said["fixes"]
    assert fix["id"] == "service:adb" and fix["verdict"] == "offered" and fix["needed"]
    assert fix["commands"] == [["sandbox-ai", "images", "build-image", "adb", "--builtin", "adb"]]
    assert plan_of(host, *options)["service:adb"]["verdict"] == "offered"
