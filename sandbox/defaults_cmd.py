#!/usr/bin/env python3
"""sandbox-ai defaults: your defaults for every start (~/.config/sandbox-ai/defaults.json), without editing it.

  sandbox-ai defaults [show [--json]]     every key: what the file sets, else sandbox-ai's own value (default)
  sandbox-ai defaults set KEY VALUE       VALUE as JSON (strict, ["credentials","home"], false, 90) or plain text
  sandbox-ai defaults unset KEY           back to sandbox-ai's own default

The keys are the launcher's: telemetry (off, strict: telemetry is always off; the former on is refused here and
ignored where an old file still has it), mode (open ... paranoid), canaries (false or a list of
categories), keep_days, subnet, subnet6, preset_dirs (extra preset directories; `sandbox-ai presets dirs add DIR`
checks where each lies), safeguard_mute (kinds of safeguard warnings never announced: `sandbox-ai safeguards kinds`),
name_style (codename: new starts are named like brisk-otter-lantern, the default; project: AGENT-PROJECT-xxxx),
desktop_notifications (all, the default: the launchers' desktop notifications - questions, safeguards, limits,
alarms - while neither the app nor the web interface watches; alarms: only a canary's alarm; none: nothing),
loop_guard (the loop guard's layers for starts with --llm, an object such as {"warn": 4, "steps": 60,
"instructions": false}; `sandbox-ai llm set NAME --loop-guard` changes one server's), llm_traffic (what the LLM
traffic log records: llm, the default - the --llm server's requests -, all - the cloud provider's too -, off;
`sandbox-ai llm traffic`), llm_traffic_limit (MiB of one request's record, 1 to 64, default 4), log_days (the logs
older than that many days are removed by sandbox-ai gc and its daily pass; default 30, 0: never), file_reads (how
files.jsonl keeps reads: folders, the default - summed per folder and 30 s -, files - each file -, off),
connection_bodies (all, the default: a binary answer is logged up to response_body_limit as a text one is, images,
video and audio apart (response_media); text: only by its size, digest and first bytes),
response_body_limit (KiB of an answer's body the connection log keeps for each request - the Connections page's
Response pane, `sandbox-ai logs --connections --response` -, 1 to 65536, default 512; a longer body is cut and
says so, its size kept), response_media (true: images, video and audio answers are stored in the connection log
too; false, the default: only their type, size and SHA-256), tls_debug (true: the connection log's records carry
the TLS proxy's debug record - what it negotiated with the server and the agent, the certificate chain, its
decisions, what it changed, timings, its own answers; `sandbox-ai logs --connections --proxy`; false, the
default; it applies from the next start), tcp_capture_limit (KiB of each direction of a connection that is no HTTP -
databases, mail, LDAP, SMB, raw TCP - the proxy keeps in the run's capture file, 0 to 65536, default 256; 0: none;
from the next start),
pcap_limit (MiB of one run's captures of a pcap service - --service pcap: tcpdump beside the agent -, in 10 files, the
oldest overwritten; 1 to 1048576, default 100; from the next start of the service),
redact_activity (true: the records of a start - the connection log, the LLM traffic log, the MCP calls, the processes,
the Activity timeline - are redacted: token shapes, values under key names such as api_key, session_id or signature,
login headers, the credentials the proxy adds, the secrets of the start and the canary tokens; false, the default:
nothing is masked in any of them - exactly what the agent sent and received, the Authorization and Cookie headers and
any token in a body included, so the logs then hold credentials in clear text; they are your own files on this
computer, never reachable from inside a sandbox (questions, safeguard warnings and what the agent is told stay
redacted either way); changed, it applies from the next start - records
already written stay as they were; --redact-activity and --no-redact-activity win; the one exception: the recordings of
an SSH proxy - a key of mode proxy, sandbox-ai ssh-keys - are never redacted, with it on too),
hide_secrets (true: files that look like logins or keys - ~/.git-credentials, an agent's login, a private key - are
left out of the file views: sandbox-ai session files and memory, the app's and the web interface's; false, the
default: they are listed and marked, their text shown only when asked),
ask_timeout (seconds a request waits for the answer to its question, 5 to 3600, default 60; unanswered by then, the
question stays open and its answer counts for the next try; --ask-timeout wins),
package_min_age_days (the package guard asks before a download of a package version younger than that many days, 0 to
3650, default 14; 0: no age check; rulesets and the modes high and paranoid can only lengthen it; `sandbox-ai
packages`),
decide (one decision for every question of a kind instead of one answer each, an object such as {"young-packages":
"allow", "pushes": "deny"}: young-packages, new-packages and pushes take ask - the default, you are asked -, allow -
passes without a question - or deny - refused without one, each recorded; a known malicious package is never covered;
every start's --decide comes after it; pushes@HOST, such as "pushes@github.com": "allow", decides the pushes and
publishing writes to that host and the names below it and wins over pushes for them - always allowed there without a
question, in every project; set it as JSON: sandbox-ai defaults set decide '{"pushes": "deny"}'),
upstream_ca (the CA files of servers whose certificate the system does not trust, an object {HOST: FILE} such as
{"lab.example.test": "/home/me/ca.pem"}: every start verifies HOST (or *.DOMAIN) against that CA as well as the
system's - --upstream-ca HOST=FILE; the files are read at each start; without one such a server is shown to programs
with a certificate nothing trusts: curl fails like on the server, curl -k works),
package_registries (mirrors and registries of your own the package guard reads as an ecosystem's, an object
{"HOST[/PREFIX]": ECOSYSTEM} such as {"nexus.example.org/repository/npm-all": "npm"}; every start's
--package-registry comes after it; the public registries and their common mirrors are known without it),
dns_lists (the DNS blocklists a start enforces without --dns-lists: false - none -, or a list of list ids, instead
of the lists you ticked; without it the ticked ones; `sandbox-ai dns-lists`),
agent_intro (false: no start tells its agent what its sandbox has - no /sandbox/session/INTRO.md, no line in its
instructions; --intro turns it on for one start, --no-intro off; the default true),
mcp_auto_update (false: a start does not update its MCP servers of a signed catalog to the image that catalog pins now -
it only says the hint; the default true: updated before the start, as `sandbox-ai mcp update NAME --yes`; the
administrator's policy mcp_auto_update false wins),
fix_questions (what a start lacks and sandbox-ai can provide - its image not built, an MCP server not added, a
toolchain not in the store: all, the default - the start lists everything and asks once, Fix all / Choose / Cancel -
or each - one question per fix; --fix does it without asking, and without a terminal nothing is asked),
keep_at_stop (when a sandbox ends, what it was given during the run that its project file lacks - hosts allowed,
workspaces, devices, MCP servers, kits, toolchains, agents, limits added: ask, the default - the list, saved into its
.sandbox-ai.json on your yes -, save - the ticked ones, unasked, said -, off - nothing; `sandbox-ai keep`),
again_at_resume (what a stopped session's last run released for the run - hosts, names, addresses, ports - at its
resume or restart: ask, the default - one question, release these again for this run? -, yes - released again,
said -, off - nothing; `sandbox-ai resume NAME --again` / `--no-again`),
monitor_interval (the system monitor's seconds between two samples of a run, 1 to 3600, default 10; 0: no
recording; `sandbox-ai top`, `sandbox-ai stats usage`), budget (USD a start's model requests may cost, as --budget;
`sandbox-ai spend`), login (the named login every start uses, as --login NAME, or {"claude": "work"} per agent;
`sandbox-ai login AGENT --name NAME`),
usage_limits (the limits an account or API key has left, `sandbox-ai llm limits`: an object {"passive": true - the
proxy reads them out of the answers' headers, "warn": 80 - the percent of a window at which you are told, "interval":
10 - minutes between two active polls, "show": "left" - what the bars and lines say of a window: what is left,
the default, or "used", the share used (the colour follows what is left either way), "poll": [] - the LLM servers
asked their limits (OpenRouter, OpenCode Go, DeepSeek, Melious), "subscription": {"claude": false, "codex": false} - the plan logins asked (undocumented
endpoints: they may change or limit you), "admin": {"anthropic": false, "openai": false} - the month's spend through
an admin key, the secrets ANTHROPIC_ADMIN_KEY and OPENAI_ADMIN_KEY}; set it as JSON: sandbox-ai defaults set
usage_limits '{"poll": ["openrouter"]}'),
pentest_profile (the name of a pentest profile every start without --pentest-profile applies, `sandbox-ai approvals
profiles list`; a name that is no profile stops that start),
instructions (the instructions every start without --instructions is told: the name of a prompt of your library,
`sandbox-ai prompts list`, or the absolute path of a .md file; a name that is no prompt stops that start),
the workspace checkpoints (`sandbox-ai checkpoint`): checkpoint_start (true: one when a start begins),
checkpoint_every (minutes between two while it runs, 0 to 1440, default 0: none), checkpoint_mounts (false: the rw
--mount folders too), checkpoint_exclude (names or relative paths never checkpointed nor restored; default
node_modules, .venv, target and build caches), and their limits per project: checkpoint_days (30), checkpoint_count
(50), checkpoint_gb (10; 0: no limit for each). The storage check (`sandbox-ai gc --check`, the app's Optimize…):
storage_check (off, weekly - the default -, daily: how often the app runs it by itself), storage_threshold_gb (5: what
could be freed above that is said), storage_growth_gb (2: a start that grew more since the last check is named), and
its automatic rules, each off unless set, applied by the check and gc: storage_caches_days (empty the download caches
of the stopped kept starts unused for that many days), storage_compact_days (compact the transcripts older than that,
also of a running start), storage_pack_days (pack the stopped kept starts unused for that long), storage_logs_days
(remove the log folders not written for that long). prune_caches (true, the default: the download caches a start made
in its kept HOME - pip, uv, npm, Cargo, Go, Playwright's browsers ... - are dropped when it ends, and by plain gc and
its daily pass in the HOMEs of the stopped starts; the tools fetch them again; false: only `gc --caches` empties them).
The update mode's keys (update_mode, update_window,
update_source) are shown here and set by `sandbox-ai update mode`, which makes or removes its timer too.
mcp_update_mode and toolchain_update_mode (off, notify - the default -, ask, auto): what happens when an MCP server's
catalog pins a newer image or the catalog has a newer version of an installed toolchain line (`sandbox-ai outdated`;
auto takes it in update_window when nothing uses it, never in the modes high and paranoid, never unsigned).
privacy_rules (the folder of your own privacy rules - scrub_guard's global.rules.toml and PROJECT.rules.toml - for every
start without --privacy-rules; set, it is checked: every rule file must read; a folder that is gone stops the start).
privacy_writes (which writes the privacy check's warnings are asked about: every - the default - every write the proxy
checks, POST, PUT, PATCH and DELETE with a body to a host a push to would be checked for; publish - only those to a
forge's or registry's publishing endpoints, the others' warnings recorded; blocking findings are refused in both;
--privacy-writes wins, the modes high and paranoid hold every).
address_by_name (a connection to an address nobody released, for a host name released for its port: follow - the
default - opens every address a name you allowed points to, on its ports (a private one only for a name you gave
yourself), else as verified; verified - passes once the name is proven: the server's certificate for it and that name
as every request's Host, or, where TLS stays unopened, the host's own resolver giving the name that address; never a
private address; ask - asked about, as every unreleased address; --address-by-name wins).
mcp_egress_default (where an MCP server of the network egress-all may go: session, the default - what its session's
agent may reach, a question for the rest -, or internet - the whole public internet, as before 0.2.80; a warning is
said where you set it; a server set to --network session or internet keeps its own; a running server follows at
its next connection), mcp_tls_check (true: the TLS connections of a server that is the session's must name - SNI, or a
plain request's Host header - a host its session allows, else they are refused and asked about; nothing is
decrypted; false, the default; `sandbox-ai mcp set NAME --tls-check on|off` is one server's),
packages_sync (the package guard's copy of the known malicious packages: daily - the default - builds it at the
installation and refreshes it once a day by the update timer, whatever the update mode is - the signed copy when the
release source publishes a newer one, else OSV's dumps built here; off: the installation builds none and the timer
refreshes none - sandbox-ai packages update builds it when you say; with the update mode off too, no timer is made),
images_refresh (the images in use - named by a start that runs or is kept - that a rebuild is advised for: daily -
the default - rebuilds each by the update timer at most once a day, at the reviewed release, and removes the image it
replaced once no container uses it; off: only sandbox-ai build, outdated --update and update --all rebuild them).
A value is checked by the launcher itself before the file is replaced
(atomically, mode 0600); the other keys stay as they are. An option given at a start wins over the file.
The web interface and the desktop app change other hosts' defaults through this command.

Standard library only.
"""
import argparse
import contextlib
import importlib.util
import json
import os
from pathlib import Path
import secrets
import sys
import tempfile
import threading

LOADING = threading.RLock()  # the lazily loaded helper modules below

HERE = Path(__file__).resolve().parent

# sandbox-ai's own value of each key: what holds while the key is not in the file (`defaults` shows it, marked
# "(default)"; `show --json` as "builtin"). None: nothing literal - WORDS says what holds. tests/test_defaults_cmd.py
# checks every key has one and that those with a constant in the code are that constant.
BUILTIN = {
    "address_by_name": "follow", "again_at_resume": "ask", "agent_intro": True, "ask_timeout": 60, "budget": None, "login": None,
    "canaries": ["credentials", "home"], "checkpoint_count": 50, "checkpoint_days": 30, "checkpoint_every": 0,
    "checkpoint_exclude": ["node_modules", ".venv", "target", "__pycache__", ".pytest_cache", ".mypy_cache",
                           ".ruff_cache", ".tox", ".gradle", ".next", ".parcel-cache", ".turbo"],
    "checkpoint_gb": 10, "checkpoint_mounts": False, "checkpoint_start": True, "connection_bodies": "all",
    "decide": {}, "desktop_notifications": "all", "dns_lists": None, "file_reads": "folders",
    "fix_questions": "all", "hide_secrets": False, "instructions": None, "keep_at_stop": "ask", "keep_days": 90,
    "llm_traffic": "llm", "llm_traffic_limit": 4, "log_days": 30, "loop_guard": None, "mcp_auto_update": True,
    "mcp_egress_default": "session", "mcp_tls_check": False, "mcp_update_mode": "notify", "mode": "medium",
    "monitor_interval": 10, "name_style": "codename", "package_min_age_days": 14, "package_registries": {}, "pcap_limit": 100,
    "packages_sync": "daily", "images_refresh": "daily",
    "pentest_profile": None, "preset_dirs": [], "privacy_rules": None, "privacy_writes": "every",
    "prune_caches": True, "redact_activity": False, "response_body_limit": 512, "response_media": False,
    "safeguard_mute": [], "storage_caches_days": None, "storage_check": "weekly", "storage_compact_days": None,
    "storage_growth_gb": 2, "storage_logs_days": None, "storage_pack_days": None, "storage_threshold_gb": 5,
    "subnet": None, "subnet6": None, "tcp_capture_limit": 256, "telemetry": "off", "tls_debug": False,
    "toolchain_update_mode": "notify", "update_mode": "notify", "update_source": "https://github.com/c0decave/sandbox-ai",
    "update_window": "03:00-05:00", "upstream_ca": {}, "usage_limits": None,
}
WORDS = {"budget": "no budget", "login": "the unnamed login (default)", "dns_lists": "the lists ticked in sandbox-ai dns-lists", "instructions": "none",
         "loop_guard": "sandbox-ai's layers (sandbox-ai llm)", "pentest_profile": "none", "privacy_rules": "none",
         "storage_caches_days": "off", "storage_compact_days": "off", "storage_logs_days": "off",
         "storage_pack_days": "off", "subnet": "chosen at each start", "subnet6": "chosen at each start",
         "usage_limits": "read from the answers, told at 80 %"}


def builtin_text(key):
    """What holds for KEY while the file does not set it, for the listing."""
    value = BUILTIN.get(key)
    return WORDS.get(key, "none") if value is None else value_text(value)


def printable(text):
    """TEXT with control and other unprintable characters escaped (a hand-edited defaults.json may hold any)."""
    return "".join(c if c.isprintable() else c.encode("unicode_escape").decode("ascii") for c in str(text))


def value_text(value):
    """A key's VALUE for a reader: a word as it is ("medium"), a list as its items ("node_modules, .venv"), true/false
    and numbers as defaults set takes them, an empty one as "none"; an object (decide) as compact JSON."""
    if value in (None, "", [], {}):
        return "none"
    if isinstance(value, str):
        return printable(value)
    if isinstance(value, list) and all(isinstance(item, (str, int, float)) and not isinstance(item, bool)
                                       for item in value):
        return ", ".join(printable(str(item)) for item in value)
    return printable(json.dumps(value, separators=(", ", ": ")))
_launcher = None


def textout():
    """textout.py beside this file (aligned tables, colour only for a terminal): the one copy of this process."""
    loaded = sys.modules.get("sandbox_ai_textout")
    if loaded is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_textout", HERE / "textout.py")
        made = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(made)
        loaded = sys.modules.setdefault("sandbox_ai_textout", made)
    return loaded


def launcher():
    global _launcher
    if _launcher is None:
        spec = importlib.util.spec_from_file_location("agent_sandbox_for_defaults", HERE / "agent_sandbox.py")
        with LOADING:  # published only once loaded: another thread never sees a half-made module
            if _launcher is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _launcher = loaded
    return _launcher


def keys():
    """The keys of defaults.json (configio.DEFAULTS_KEYS, the launcher's set: no launcher is loaded for them)."""
    return sorted(configio().DEFAULTS_KEYS - {"version"})


_configio = None


def configio():
    global _configio
    if _configio is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_configio_for_defaults", HERE / "configio.py")
        with LOADING:
            if _configio is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _configio = loaded
    return _configio


_filelock = None


def locked():
    """The lock of a read-modify-write of defaults.json (filelock.py): `defaults set` and `unset` run by the CLI, the
    app and the web interface at the same time never lose each other's change (a security mode set in one, dropped by
    the other's write of what it had read before)."""
    global _filelock
    if _filelock is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_filelock", HERE / "filelock.py")
        with LOADING:
            if _filelock is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _filelock = loaded
    return _filelock.locked(launcher().defaults_file())


def read():
    """(document, path) of the defaults file ({"version": 1} without one); a broken file is a ValueError."""
    path = launcher().defaults_file()
    try:
        document = json.loads(path.read_text())
    except FileNotFoundError:
        return {"version": 1}, path
    except RecursionError:  # (nested deeper than Python reads: damaged)
        raise ValueError(f"{path}: not valid JSON (nested too deeply); fix or remove it first") from None
    except (OSError, ValueError) as exc:
        raise ValueError(f"{path}: {exc}; fix or remove it first") from None
    if not isinstance(document, dict) or document.get("version") != 1:
        raise ValueError(f"{path}: expected an object with \"version\": 1; fix or remove it first")
    return document, path


def check(document, path):
    """DOCUMENT as the launcher reads it at a start: its own checks, on a copy next to PATH."""
    L = launcher()
    candidate = path.with_name(f".{path.name}.{os.getpid()}-{secrets.token_hex(4)}.check")
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        write(candidate, document)
        original = L.defaults_file
        L.defaults_file = lambda: candidate
        empty = tempfile.mkdtemp(prefix="sandbox-ai-defaults-")  # a workspace that holds nothing of yours
        try:
            L.load_user_defaults(L.parse_args(["claude", "--no-config", "--workspace", empty]))
        except ValueError as exc:  # named as the file it is about, not the copy it was checked on
            raise ValueError(str(exc).replace(str(candidate), str(path))) from None
        finally:
            L.defaults_file = original
            os.rmdir(empty)
    finally:
        candidate.unlink(missing_ok=True)


def write(path, document):
    temporary = path.with_name(f".{path.name}.{os.getpid()}-{secrets.token_hex(4)}.tmp")
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
    try:
        with os.fdopen(fd, "w") as stream:
            json.dump(document, stream, indent=2)
            stream.write("\n")
        os.replace(temporary, path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def parse_value(text):
    with contextlib.suppress(ValueError):
        return json.loads(text)
    return text


def check_preset_dirs(value):
    """Extra preset directories: never inside a folder sandboxes can or could write (presets.py's check), unless you
    chose that one (`presets dirs add --writable DIR`: presets.writable_accepted)."""
    spec = importlib.util.spec_from_file_location("sandbox_ai_presets_for_defaults", HERE / "presets.py")
    presets = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(presets)
    trees, accepted = presets.writable_trees(), presets.writable_accepted()
    for path in presets.check_dirs(value):
        why = presets.unsafe_dir(path, trees, Path(path) in accepted)
        if why:
            raise ValueError(f"preset_dirs: {path} cannot hold presets: {why}" + (
                "" if presets.unsafe_dir(path, trees, True) else
                f"; to read presets from it all the same: sandbox-ai presets dirs add --writable {path}"))


def check_privacy_rules(value, out=print):
    """VALUE of privacy_rules as it is kept (an absolute path), when it is a folder whose rule files all read (a rule
    set that cannot be read would stop every start); ValueError otherwise. A folder sandboxes can write is taken, with a
    warning (OUT): the agent could read and change what the check uses."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError("privacy_rules is the folder with your own privacy rules (global.rules.toml, "
                         "PROJECT.rules.toml)")
    folder = Path(os.path.normpath(Path(value).expanduser().absolute()))
    privacy = launcher().load_privacy_module()
    count, why = privacy.rules_dir_status(folder)
    if why:
        raise ValueError(f"privacy_rules: {why}")
    spec = importlib.util.spec_from_file_location("sandbox_ai_presets_for_defaults", HERE / "presets.py")
    presets = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(presets)
    with contextlib.suppress(Exception):  # (where sandboxes write cannot be known: nothing to warn about then)
        for tree, where in presets.writable_trees():
            if folder == tree or Path(tree) in folder.parents or folder in Path(tree).parents:
                out(f"warning: {folder} and {tree} ({where}) overlap: the agent can read and change what the check "
                    "uses; keep the rules outside every workspace")
                break
    out(f"privacy_rules: {count} rule file(s) in {folder}, all readable")
    return str(folder)


def describe():
    """What `show --json` adds to the values: the keys and the choices of each."""
    L = launcher()
    canary = L.load_canary_module()
    return {"keys": keys(), "telemetry_levels": list(getattr(L, "TELEMETRY_LEVELS", ())),
            "modes": list(L.MODES.NAMES), "canary_categories": list(canary.CATEGORIES),
            "canary_default": list(canary.DEFAULT_CATEGORIES), "name_styles": list(L.NAME_STYLES),
            "desktop_notifications": list(getattr(L, "DESKTOP_NOTIFICATIONS", ())),
            # mcp_update_mode, toolchain_update_mode (outdated.py)
            "outdated_modes": list(getattr(L, "OUTDATED_MODES", ())),
            "privacy_writes": list(getattr(L, "PRIVACY_WRITES", ())),
            "decide_categories": list(L.RUNTIME.DECIDE_CATEGORIES), "decide_values": list(L.RUNTIME.DECIDE_VALUES),
            "address_by_name": list(getattr(L, "ADDRESS_BY_NAME", ())),
            "mcp_egress_default": list(getattr(L, "MCP_EGRESS_DEFAULTS", ())),
            "packages_sync": list(getattr(L, "PACKAGES_SYNC", ())),
            "images_refresh": list(getattr(L, "IMAGES_REFRESH", ())),
            **loop_layers(L),
            **({"safeguard_kinds": [{"kind": k, "level": v[0], "title": v[1]}
                                    for k, v in L.load_safeguards_module().KINDS.items()]}
               if hasattr(L, "load_safeguards_module") else {})}


def loop_layers(L):
    """The loop guard's layers with sandbox-ai's own values and the ranges of the counts (for the front ends)."""
    try:
        llm = L.load_llm_module()
        return {"loop_guard_layers": dict(llm.LOOP_DEFAULTS),
                "loop_guard_ranges": {key: list(value) for key, value in llm.LOOP_RANGES.items()}}
    except (AttributeError, OSError, ImportError):
        return {}


def help_style(prog):
    """The layout of this command's help, the one of every command with subcommands (helpstyle.py)."""
    loaded = sys.modules.get("sandbox_ai_helpstyle")
    if loaded is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_helpstyle", HERE / "helpstyle.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        sys.modules["sandbox_ai_helpstyle"] = loaded
    return loaded.CommandsFormatter(prog)


def cli(argv, out=print):
    parser = argparse.ArgumentParser(prog="sandbox-ai defaults", formatter_class=help_style,
                                     description=__doc__.split("\n\n")[0])
    commands = parser.add_subparsers(dest="command")
    showing = commands.add_parser("show", help="the file and its keys")
    showing.add_argument("-j", "--json", action="store_true", help="print the result as JSON (for programs)")
    setting = commands.add_parser("set", help="set a key")
    setting.add_argument("key")
    setting.add_argument("value")
    unsetting = commands.add_parser("unset", help="remove a key")
    unsetting.add_argument("key")
    a = parser.parse_args(argv)
    if a.command in (None, "show"):
        document, path = read()
        values = {k: v for k, v in document.items() if k != "version"}
        if getattr(a, "json", False):
            out(json.dumps({"path": str(path), "values": values, "builtin": BUILTIN, **describe()}, indent=2))
        else:
            t = textout()
            out(t.home_short(printable(str(path))) + ("" if path.exists() else " " + t.style("(none yet)", "muted")))
            retired = getattr(launcher(), "TELEMETRY_RETIRED", None)
            rows = []
            for key in keys():
                note = "  (ignored: telemetry is always off since 0.1.95; sandbox-ai defaults unset telemetry)" \
                    if key == "telemetry" and retired is not None and values.get(key) == retired else ""
                # A key the file does not set: sandbox-ai's own value, marked (it was "-": nothing said what holds).
                rows.append([key, "yours" if key in values else t.style("default", "muted"),
                             (value_text(values[key]) if key in values else builtin_text(key)) + note])
            t.grid(["KEY", "FROM", "VALUE"], rows, out=out)
        return 0
    if a.key not in keys():
        # (one line: the keys like it, and where all of them are - not a line of 65 names)
        import difflib
        like = difflib.get_close_matches(a.key, keys(), n=3, cutoff=0.6) or \
            [key for key in keys() if a.key and a.key.lower() in key][:3]
        raise ValueError(f"no key {a.key!r}" + (f"; did you mean {', '.join(like)}?" if like else "")
                         + " (every key: sandbox-ai defaults show)")
    mode = parse_value(a.value) if a.key == "update_mode" and a.command == "set" else None
    if isinstance(mode, str) and launcher().FIXES.step_asked("set it as update mode does (its timer too)",
                                                             ["sandbox-ai", "update", "mode", mode]):
        # (dead-end r9 s5a: the update mode was a line to type)
        return launcher().FIXES.run_one(["sandbox-ai", "update", "mode", mode], True)[0]
    if a.key in getattr(launcher(), "UPDATE_KEYS", ()):
        raise ValueError(f"{a.key} is set by sandbox-ai update mode (it makes or removes the update timer too): "
                         "sandbox-ai update mode MODE [--at HH:MM-HH:MM] [--source URL]")
    with locked():  # from reading the file to writing it back
        document, path = read()
        if a.command == "set":
            document[a.key] = parse_value(a.value)
            if a.key == "mcp_tls_check" and document[a.key] in ("on", "off"):
                document[a.key] = document[a.key] == "on"  # (the word of mcp set --tls-check)
            if a.key == "telemetry" and document[a.key] == getattr(launcher(), "TELEMETRY_RETIRED", None):
                raise ValueError("telemetry is off or strict: the agents' telemetry is always off since 0.1.95 "
                                 "(on is gone)")
            if a.key == "preset_dirs":
                check_preset_dirs(document[a.key])
            if a.key == "privacy_rules":
                document[a.key] = check_privacy_rules(document[a.key], out)
        elif document.pop(a.key, None) is None:
            out(f"{a.key} was not set")
            return 0
        check(document, path)
        write(path, document)
    out(f"{a.key} = {json.dumps(document[a.key])}" if a.command == "set" else f"{a.key} removed")
    if a.key == "mcp_egress_default" and a.command == "set" and document[a.key] == "internet":
        out("  WARNING: an egress-all MCP server now reaches the whole public internet, whatever its session's allow-list "
            "says (a server set to --network session keeps to its session); running servers follow at their next "
            "connection")
    if a.key in ("packages_sync", "images_refresh"):
        keep_update_timer(out)
    return 0


def keep_update_timer(out=print):
    """The daily refresh of the known malicious packages and of the images in use run in the update timer:
    packages_sync or images_refresh daily makes sure there is one, both off with the update mode off takes it away
    (updates.keep_timer). Never a failure of
    the setting that was saved."""
    spec = importlib.util.spec_from_file_location("sandbox_ai_updates_for_defaults", HERE / "updates.py")
    try:
        updates = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(updates)
        updates.keep_timer(out=out)
    except Exception as exc:  # noqa: BLE001
        out(f"  note: the update timer was not changed ({exc})")


def main(argv=None):
    try:
        return cli(sys.argv[1:] if argv is None else argv)
    except ValueError as exc:
        print(f"sandbox-ai defaults: {launcher().printable(str(exc))}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
