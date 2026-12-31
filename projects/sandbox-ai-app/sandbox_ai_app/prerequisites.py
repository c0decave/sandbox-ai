"""What a start needs on its host before it can run - an identity, an image variant (made from its recipe and built),
a VPN profile, MCP servers - found and provided instead of left for the launcher to refuse: for the Board and the
Board page alike (every preset and profile). A page mixes Prerequisites in and gives prerequisite_argv() (its
launcher options), prerequisite_agent(), host() and, optionally, show_notice(text, role)."""
from __future__ import annotations

import json
import os
import re
import shutil
import sys
import tempfile
import time
import weakref

from . import applog, backend, board as B, mcp_missing, preparing as P, root_fix, said_fix, unlock_offer
from .files import printable, printable_text
from .i18n import tr
from .widgets import accept_license, accept_terms, ask_first, background, confirm, warn

LOCAL = "local"  # this machine, as `sandbox-ai hosts` names it

# The slow part of preparing a start (an image built, MCP servers added: their images pulled), run in a terminal tab
# of the app so that it is seen as it goes: each step said with its number, its own output (podman's build and pull
# output bounded by sandbox-ai's progress.py), how long it took, and the end. Arguments: [--end=TEXT] [STATUS]
# [[title, argv], ...] (the steps always last; TEXT: what its last line says comes next - which tab the start goes on
# in, or that nothing starts by itself). With STATUS (a file) it also writes there what it sees of each step - its
# state, when it began, its last line and the last that named its step ("(stage 2/2, step 9/14)") - for the app's
# progress (preparing.Preparation.read); each step then runs on a pseudo-terminal of its own when the tab is a
# terminal (its questions and its way of printing as before), else through a pipe.
CHAIN = r"""
import json, os, re, subprocess, sys, time
*rest, steps = sys.argv[1:]
end = next((word[len("--end="):] for word in rest if word.startswith("--end=")), "the start goes on")
rest = [word for word in rest if not word.startswith("--end=")]
steps, begun, path = json.loads(steps), time.monotonic(), rest[0] if rest else None
state = [{"state": "waiting", "begun": None, "took": None, "status": None, "mark": "", "last": ""} for _ in steps]
MARK = re.compile(r"\bstep \d+/\d+\)")
ANSI = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)")
written = [0.0]
def took(since):
    return f"{time.monotonic() - since:.0f} s"
def write(now=False):
    if not path or (not now and time.monotonic() - written[0] < 0.25):
        return
    written[0] = time.monotonic()
    try:
        with open(path + ".part", "w", encoding="utf-8") as out:
            json.dump({"steps": state}, out)
        os.replace(path + ".part", path)
    except OSError:
        pass
def watch(entry):
    rest = [""]
    def seen(data):
        *lines, rest[0] = re.split(r"[\r\n]", rest[0] + data.decode("utf-8", "replace"))
        for line in lines:
            line = ANSI.sub("", line).strip()
            if line:
                entry["last"] = line[-300:]
                if MARK.search(line):
                    entry["mark"] = line[-300:]
        write()
    return seen
def run(argv, entry):
    if not path:
        return subprocess.call(argv)
    seen = watch(entry)
    if os.name == "posix" and sys.stdin.isatty():
        import pty, shutil, signal
        if shutil.which(argv[0]) is None:
            raise OSError(f"{argv[0]}: no such command")
        master = []
        def size(*_):
            try:
                import fcntl, termios
                fcntl.ioctl(master[0], termios.TIOCSWINSZ, fcntl.ioctl(0, termios.TIOCGWINSZ, b"\0" * 8))
            except (OSError, IndexError, ImportError):
                pass
        def read(fd):
            if not master:
                master.append(fd)
                size()
            data = os.read(fd, 4096)
            seen(data)
            return data
        signal.signal(signal.SIGWINCH, size)
        return os.waitstatus_to_exitcode(pty.spawn(argv, read))
    process = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                               env={**os.environ, "PYTHONUNBUFFERED": "1"})
    while True:
        data = os.read(process.stdout.fileno(), 4096)
        if not data:
            break
        sys.stdout.buffer.write(data)
        sys.stdout.flush()
        seen(data)
    process.stdout.close()
    return process.wait()
failed = []
for number, (title, argv) in enumerate(steps, 1):
    entry = state[number - 1]
    print(f"agent-sandbox: preparing the start ({number}/{len(steps)}): {title}…", flush=True)
    since = time.monotonic()
    entry["state"], entry["begun"] = "running", time.time()
    write(True)
    try:
        status = run(argv, entry)
    except OSError as exc:
        status = 127
        print(f"agent-sandbox: {exc}", flush=True)
    entry["took"], entry["status"] = round(time.monotonic() - since, 1), status
    if status != 0:
        # (one that fails stops nothing else: each step is made on its own - user 2026-12-09 "warum wird der Rest
        # nicht erledigt, wenn der stirbt?" -, and at the end it is said what failed)
        entry["state"] = "failed"
        write(True)
        failed.append((title, status))
        print(f"agent-sandbox: {title} failed (exit status {status}) after {took(since)}; going on with the rest",
              flush=True)
        continue
    entry["state"] = "done"
    write(True)
    print(f"agent-sandbox: {title}: done in {took(since)}", flush=True)
if failed:
    print(f"agent-sandbox: {len(failed)} of {len(steps)} failed: " + "; ".join(f"{t} (exit status {s})"
          for t, s in failed) + " - the rest is made; the start does not go on: fix what failed (the lines above say "
          "why), then press Start again", flush=True)
    sys.exit(failed[0][1])
print(f"agent-sandbox: prepared in {took(begun)}; {end}", flush=True)
"""
# The same check of what a start needs, more often than this within LOOP_SECONDS, is a loop (a bug: in 0.1.95 the
# check remembered the wrong thing as done and ran again every 0.15 s, and Start did nothing): it is stopped, said.
# A loop of the Board's start whose every round ran the launcher (0.2.81: dry run, fix plan, 0.8 s a round, for minutes
# while the secrets were locked) is slower than 5 s for 8: the window is long enough for that too.
LOOP_LIMIT, LOOP_SECONDS = 8, 20.0

# A start promised to go on - the tab Preparing the start ended with "the start goes on in a tab of its own", a login's
# terminal with "the start goes on when it ends with a login" - goes on, or the human is told at once where they look
# (the page's notes and panel, a notification, the line above that tab) why it did not and what to press; never only
# in the log (user report 2026-11-27: "aber leider ging er nicht weiter" - the board had changed meanwhile, and only
# app.log said "made, but the page shows another start now - not started"). Kept: its terminal opens
# (start_continued). Each way it stops says so itself (start_not_continued); one that says nothing is found by a
# look twice a second: PROMISE_QUIET seconds with nothing under way for it and no question open - said then, with
# what the page last warned of, if anything. Something under way longer than PROMISE_WAIT seconds is said too.
PROMISE_QUIET, PROMISE_WAIT = 3.0, 900.0


class StartPromise:
    """A start that was promised to go on (see PROMISE_QUIET): CONTEXT, what was MADE for it (words), the terminal
    tab VIEW whose last line promised it (None: none known), RAW: the page's start itself (Start it now)."""

    def __init__(self, context, made, view, raw, why="start"):
        self.context, self.made, self.view, self.raw, self.why = context, made, view, raw, why
        self.since, self.quiet_since = time.monotonic(), None


def done_said():
    """How the end of preparing a start is told: by a notification only while notifications are on (Settings; off by
    default, when the page's notes alone say it)."""
    from .backend import setting
    return tr("A notification says when it is done.") if setting("notifications") else \
        tr("The notes here say when it is done.")


# Where a sandbox sees its folders (mcp.SANDBOX_PLACES): a start's --mcp-mount whose folder is one of these and that this
# machine does not have is the agent's view of a folder, never handed to `mcp add` as this machine's (user report
# 2026-11-20: "--mount /work=/work:rw: /work is not there and cannot be created"); the folder is asked for instead.
SANDBOX_PLACES = ("/work", "/workspaces")


def sandbox_path(folder):
    """True for FOLDER (an --mcp-mount's HOST, MODE stripped) that is where a sandbox sees a folder and is not a folder
    of this machine."""
    folder = str(folder)[:-3] if str(folder).endswith((":ro", ":rw")) else str(folder)
    return any(folder == place or folder.startswith(place + "/") for place in SANDBOX_PLACES) and \
        not os.path.isdir(folder)


# The words a start's --mcp-mount names a /work with (sandbox-ai's mcp_exchange.WORDS, and `default`): the start's own
# choice - the exchange folder of its session, an empty one, the project, the server's default - never a folder of this
# machine. `mcp add` is not handed one: the server is added with its own default (the exchange folder), and the start
# applies its word itself, for that start only (live 0.2.81: "--mount /work=workspace:rw: HOST must be an absolute
# folder" from a sandbox-ai that did not know the word - and where it knows it, the project would have been that
# server's default for every later start, writable, because one start said so).
START_WORDS = ("default", "exchange", "empty", "workspace")


def folder_word(host):
    """True for the HOST of an --mcp-mount (its :ro or :rw stripped) that is one of START_WORDS (or @word)."""
    host = str(host)
    host = host[:-3] if host.endswith((":ro", ":rw")) else host
    return host in START_WORDS or (host.startswith("@") and host[1:] in START_WORDS)


def start_word_targets(argv, name):
    """The folders (targets) of MCP server NAME that the start ARGV gives a word (START_WORDS), not a folder."""
    return {rest.partition("=")[0] for rest in start_mounts(argv, name, words=True) if folder_word(rest.partition("=")[2])}


def start_mounts(argv, name, host=None, words=False):
    """The folders the start ARGV gives its MCP server NAME (--mcp-mount NAME:TARGET=HOST[:MODE]): [TARGET=HOST...],
    the last one for each target, and only a folder of this machine - not a word (START_WORDS; WORDS: with them):
    what `mcp add` is given (a word the start says last is the start's, whatever a folder before it said).
    HOST LOCAL: without one whose folder is a sandbox's view of a folder this machine does not have (sandbox_path)."""
    mounts = {}
    for index, token in enumerate(argv):
        option, equals, value = token.partition("=")
        if option != "--mcp-mount":
            continue
        value = value if equals else (argv[index + 1] if index + 1 < len(argv) else "")
        server, colon, rest = value.partition(":")
        if colon and server == name and "=" in rest and not B.PLACEHOLDER.search(rest) and rest.partition("=")[2]:
            if host == LOCAL and sandbox_path(rest.partition("=")[2]):
                applog.log("WARNING", "board", f"MCP server {name}: --mcp-mount {printable(rest)} names a folder as "
                                               "a sandbox sees it, not one of this machine: asked for instead")
                mounts.pop(rest.partition("=")[0], None)  # (the start's last word for the target: an earlier folder is not its)
                continue
            mounts[rest.partition("=")[0]] = rest
    return [rest for rest in mounts.values() if words or not folder_word(rest.partition("=")[2])]


def start_named_targets(argv, name):
    """The folders (targets) of MCP server NAME that the start ARGV names with --mcp-mount NAME:TARGET=..., whatever
    it gives them - also none (cleared: NAME:TARGET=), a preset's folder not filled in, a sandbox's view."""
    named = set()
    for index, token in enumerate(argv):
        option, equals, value = token.partition("=")
        if option != "--mcp-mount":
            continue
        value = value if equals else (argv[index + 1] if index + 1 < len(argv) else "")
        server, colon, rest = value.partition(":")
        if colon and server == name and "=" in rest:
            named.add(rest.partition("=")[0])
    return named


def mcp_add_args(argv, name, folders=(), entry=None, network=False, host=None, build=()):
    """`sandbox-ai mcp add NAME` for a server the start ARGV uses, with the folders the start gives it (--mcp-mount
    NAME:TARGET=HOST[:MODE]) and FOLDERS (TARGET=HOST, asked for: ask_mcp_folders) as its --mount: a catalog server
    that must have a folder (engram, memory, exiftool) is not added without one, and the start's is the one it
    asked for. ENTRY: the catalog entry a preset names for it (hub:binwalk), added as NAME (`--as NAME` where NAME is
    not the entry's own: a hub twin, hub-binwalk = hub:binwalk --as hub-binwalk). NETWORK: with the outside
    network (--network full; a server whose entry lists the hosts it needs gets only those without it). BUILD: its
    build from source, asked for (build_args: an entry without a signed image yet)."""
    mounts = []
    for value in [*start_mounts(argv, name, host), *folders]:
        mounts += ["--mount", value]
    own = str(entry).rpartition(":")[2] if entry else name
    return ("mcp", "add", entry or name, *(["--as", name] if own != name else []), *mounts,
            *(["--network", "full"] if network else []), *build)


def catalog_entry(entries, name):
    """The catalog entry NAME ("binwalk", "hub:binwalk") of ENTRIES (catalog_entries' [(prefix, entry)], or the
    entries of `mcp catalog --json`), or None when no catalog read has it."""
    prefix, _, bare = str(name).rpartition(":")
    for item in entries or []:
        found_prefix, entry = item if isinstance(item, tuple) and len(item) == 2 else \
            ((item or {}).get("prefix"), item)
        if isinstance(entry, dict) and entry.get("name") == bare and (not prefix or found_prefix == prefix):
            return entry
    return None


def catalog_prefixes(entries, name):
    """The catalogs (their prefixes, in order, each once) of ENTRIES that have NAME ("radare2", or "hub:radare2": that
    catalog's only)."""
    prefix, _, bare = str(name).rpartition(":")
    found = []
    for item in entries or []:
        found_prefix, entry = item if isinstance(item, tuple) and len(item) == 2 else \
            ((item or {}).get("prefix"), item)
        if isinstance(entry, dict) and entry.get("name") == bare and (not prefix or found_prefix == prefix):
            found_prefix = found_prefix if isinstance(found_prefix, str) else ""  # ("": a catalog not named)
            if found_prefix not in found:
                found.append(found_prefix)
    return found


def twin_entry(entries, name):
    """"PREFIX:ENTRY" for the server NAME made of a catalog and its entry (hub-radare2: catalog hub, entry radare2 - the
    way to have both catalogs' radare2, binwalk or capa side by side, added as `mcp add hub:radare2 --as hub-radare2`)
    when ENTRIES have that entry in that catalog, else None. The caller looks first for an entry named NAME itself:
    that one wins (sandbox/agent_sandbox.py's mcp_fixes reads a name the same way)."""
    prefix, dash, bare = str(name).partition("-")
    if not (dash and prefix and bare):
        return None
    for item in entries or []:
        found_prefix, entry = item if isinstance(item, tuple) and len(item) == 2 else \
            ((item or {}).get("prefix"), item)
        if found_prefix == prefix and isinstance(entry, dict) and entry.get("name") == bare:
            return f"{prefix}:{bare}"
    return None


def required_folders(entries, name):
    """The folders (targets in the server's container) the catalog entry NAME ("binwalk", "hub:binwalk") requires,
    from ENTRIES (catalog_entry); None when no catalog read has it (nothing known: `mcp add` says what it misses)."""
    entry = catalog_entry(entries, name)
    if entry is None:
        return None
    return [m["target"] for m in entry.get("mounts", []) if isinstance(m, dict) and m.get("required")
            and isinstance(m.get("target"), str)]


def needed_hosts(entries, name):
    """The hosts ("html.duckduckgo.com:443") the catalog entry NAME needs when it lists them (its network
    "allowlist", which sandbox-ai cannot limit a server to yet: `mcp add` wants --network full), else []."""
    entry = catalog_entry(entries, name)
    if entry is None or entry.get("network") != "allowlist":
        return []
    return [str(h) for h in entry.get("hosts") or [] if isinstance(h, str)][:20] or ["?"]


def unpublished_entry(entries, name):
    """The catalog entry NAME ("jadx", "mcp:jadx") of ENTRIES when its catalog has no image of it yet (pending:
    reviewed, not published - `mcp add` refuses it, `mcp add --build` builds it from its source), else None. An entry
    of a catalog whose signature does not verify is never one: nothing of that catalog is used."""
    entry = catalog_entry(entries, name)
    if not isinstance(entry, dict):
        return None
    if "published" in entry:  # (`mcp catalog --json`'s; catalog_entries' own entries: their digest)
        published = entry["published"]
    elif "_signature" in entry:
        published = bool(entry.get("digest"))
    else:
        return None  # (a host that does not say: not offered - `mcp add` there says what it misses)
    return None if published or entry_signature(entry) == "bad" else entry


def entry_signature(entry):
    """good, bad or none: the signature of ENTRY's catalog (`mcp catalog --json`'s, or catalog_entries' _signature)."""
    if "signature" in entry and isinstance(entry.get("signature"), str):
        return entry["signature"] if entry["signature"] in ("good", "bad") else "none"
    state = (entry.get("_signature") or {}).get("state") if isinstance(entry.get("_signature"), dict) else None
    return {"good": "good", "bad": "bad"}.get(state, "none")


def build_plan_args(add_args, entry):
    """`mcp add ... --build-plan` for the server `mcp add` ADD_ARGS (mcp_add_args) would add: what would be built,
    nothing built (--unsigned where ENTRY's catalog is not signed: said in the question)."""
    return (*add_args, "--build-plan", *(["--unsigned"] if entry_signature(entry) != "good" else []))


def build_args(plan, entry):
    """What `mcp add` gets after the human's yes to PLAN (`mcp add --build-plan`'s): that commit and source archive,
    nothing else (--commit, --source-sha256), and --yes - the question was asked here."""
    return ("--build", "--commit", str(plan["commit"]), "--source-sha256", str(plan["archive_sha256"]), "--yes",
            *(["--accept-terms"] if plan_terms(plan) else []),  # (the license terms were accepted in the question)
            *(["--unsigned"] if entry_signature(entry) != "good" else []))


def built_from_source(plan, host, tab=False):
    """What building PLAN on HOST makes, in a whole text of its own for this computer (test_host_texts): the source
    (repository, commit, path, archive SHA-256), UNSIGNED, minutes; TAB: its output is in a terminal tab."""
    fill = {"repository": plan["repository"], "commit": plan["commit"], "path": plan["path"],
            "sha256": plan["archive_sha256"]}
    if host == LOCAL and tab:
        return tr("Built on this computer from {repository}, commit {commit}, {path} (source archive SHA-256 "
                  "{sha256}); UNSIGNED: nobody signed the image built here. The build takes minutes (the software is "
                  "downloaded from its publisher); its output is in a terminal tab.", **fill)
    if tab:
        return tr("Built on {host} from {repository}, commit {commit}, {path} (source archive SHA-256 {sha256}); "
                  "UNSIGNED: nobody signed the image built here. The build takes minutes (the software is downloaded "
                  "from its publisher); its output is in a terminal tab.", host=printable(host), **fill)
    if host == LOCAL:
        return tr("Built on this computer from {repository}, commit {commit}, {path} (source archive SHA-256 "
                  "{sha256}); UNSIGNED: nobody signed the image built here. The build takes minutes and downloads the "
                  "software from its publisher.", **fill)
    return tr("Built on {host} from {repository}, commit {commit}, {path} (source archive SHA-256 {sha256}); "
              "UNSIGNED: nobody signed the image built here. The build takes minutes and downloads the software "
              "from its publisher.", host=printable(host), **fill)


def plan_terms(plan):
    """The license terms of the build PLAN (checked_plan's) that are not accepted yet - its server is built only once
    the human accepts them (widgets.accept_terms; `mcp add --accept-terms`) - else None."""
    terms = plan.get("terms") if isinstance(plan, dict) else None
    return terms if isinstance(terms, dict) and terms.get("accepted") is not True else None


def checked_terms(terms):
    """The terms a host's `mcp add --build-plan` or `mcp catalog --json` says (an entry of an unsigned catalog is
    anyone's text), every value one printable line and bounded; None for none, or for terms that are not these."""
    if not isinstance(terms, dict) or not all(isinstance(terms.get(key), str) and terms[key].strip()
                                              for key in ("name", "url", "summary")):
        return None
    if not str(terms["url"]).startswith("https://"):
        return None
    found = {key: printable(" ".join(str(terms.get(key) or "").split()))[:limit]
             for key, limit in (("name", 120), ("url", 300), ("file", 300), ("summary", 1500), ("accept_env", 64),
                                ("accept_value", 32), ("kept_in", 300), ("accepted_at", 40))}
    return {**found, "accepted": terms.get("accepted") is True, "build_only": terms.get("build_only") is True}


def checked_plan(text):
    """`mcp add --build-plan`'s JSON: {entry, repository, commit, path, archive_sha256, catalog_label, signature}
    checked (a host's answer is its text: every value one printable line), else ValueError."""
    try:
        plan = json.loads(text)
    except (ValueError, RecursionError):
        raise ValueError("not a build plan") from None
    if not isinstance(plan, dict) or not re.fullmatch(r"[0-9a-f]{40}", str(plan.get("commit") or "")) or \
            not re.fullmatch(r"[0-9a-f]{64}", str(plan.get("archive_sha256") or "")):
        raise ValueError("not a build plan (no commit, no source archive's SHA-256)")
    found = {key: printable(str(plan.get(key) or ""))[:500] for key in
             ("entry", "title", "repository", "commit", "path", "archive_sha256", "catalog_label", "signature")}
    terms = checked_terms(plan.get("terms"))
    if plan.get("terms") is not None and terms is None:
        raise ValueError("not a build plan (its license terms are not terms)")  # (never taken for none)
    return {**found, **({"terms": terms} if terms else {})}


def start_workspace(argv):
    """The start's (first) workspace of its options ARGV (--workspace PATH[:ro|rw]), or None."""
    for index, token in enumerate(argv):
        option, equals, value = str(token).partition("=")
        if option not in ("--workspace", "-w"):
            continue
        value = value if equals else (argv[index + 1] if index + 1 < len(argv) else "")
        value = value[:-3] if value.endswith((":ro", ":rw")) else value
        if value and not B.PLACEHOLDER.search(value):
            return value
    return None


# The login of the start's agent (and of each agent --with): asked for on the start's host as an option's value is,
# under this name in the needs ({LOGIN: [agents]}). An agent `sandbox-ai login` takes; not when the start configures
# its login otherwise (LOGIN_ELSEWHERE: these options).
LOGIN = "login"
LOGIN_AGENTS = backend.LOGIN_AGENTS_ANYWHERE  # (one list of them, sandbox/login.py's: test_backend.py)
LOGIN_ELSEWHERE = frozenset({"--no-auth", "--copy-auth", "--auth-file", "--import-codex-auth", "--auth-from-session",
                             "--llm", "--api-key", "--local-config", "--offline", "--state-dir", "--binary",
                             "--probe", "--dry-run"})


KEY_VARIABLE = re.compile(r"API_KEY|AUTH_TOKEN|OAUTH_TOKEN|ACCESS_TOKEN")  # a variable's name that holds a login

# The start's --llm server, shared with the start's host (llm share), that the host cannot reach and this machine can:
# a tunnel from this machine is possible (sandbox-ai llm tunnel). Read with the rest under this name in the needs
# ({LLM_TUNNEL: [server]}) and asked about on its own - never part of "Fix all", the default No, like a license -;
# only a yes opens it (board_view.run_start), one tunnel for that start.
LLM_TUNNEL = "llm-tunnel"


def llm_of_start(argv):
    """The name of the server --llm of the start ARGV (its launcher options) names, or None."""
    for index, token in enumerate(argv):
        option, equals, value = str(token).partition("=")
        if option in ("--llm", "-lm"):
            value = value if equals else (str(argv[index + 1]) if index + 1 < len(argv) else "")
            return value.partition(":")[0] or None
    return None

# The image of the start's agent (localhost/AGENT-sandbox:latest), when it is not built on the start's host: asked
# about in the question with the rest under this name in the needs ({IMAGE: [agent]}) instead of by the start in its
# terminal tab - by a check that costs no launcher run (this machine: `podman image exists`; another host: the list
# the Images page read of it, when it shows that host).
IMAGE = "agent-image"
IMAGE_SEEN_SECONDS = 600  # an agent's image found built is not looked at again for so long (Podman is asked once)
IMAGE_UNBUILT_SECONDS = 30  # one found not built: looked at again sooner (built in a terminal meanwhile)
# Options with which the start runs another image than the agent's own (or none of this host's Podman). --with: the
# team image of every agent of the run (the launcher's team_image.image()), named by the launcher's plan (PLAN_OPTIONS).
OTHER_IMAGE = frozenset({"--image", "-i", "--image-variant", "-iv", "--podman-url", "--probe", "--dry-run", "--with"})

# What the start lacks as its host's sandbox-ai says it (`AGENT ... --fix-plan`: sandbox/fixes.py), read with the
# rest under this name in the needs ({PLAN: ["start"]}): the fixes of what this check does not look for itself - the
# agent's image not built, a toolchain not in the store, a kit - join what is asked about and made.
PLAN = "plan"
# The kinds of the launcher's plan this check provides itself (asked with their folders, catalogs, a terminal).
PLAN_OWN = frozenset({"identity", "variant", "mcp", "vpn", "service", "login", "plugin", "secret"})
# The start's options that name what this check does not look for itself: with one of them (or anything else to
# check) the launcher's plan is read first.
# (--cairn: its workers may name an agent the session does not have - a choice between ways to start; --with: the
# team image the start runs, which the plan names when it is not built. The browser's image that is not built is
# asked about by the start itself, in its terminal.)
PLAN_OPTIONS = frozenset({"--toolchain", "--kit", "--llm", "--cairn", "--with"})


# The kinds of the launcher's plan this check provides itself, each with the option whose names it looks for: where
# the launcher refused the start (everything it lacks is asked about at once), a fix of such a kind that this check
# did not find missing itself is the launcher's to offer - an MCP server a preset did not name, a service's image
# this installation knows no Containerfile of.
PLAN_OWN_OPTIONS = {"identity": "--identity", "variant": "--image-variant", "mcp": "--mcp", "vpn": "--vpn",
                    "service": "--service"}


def plan_extras(plan, needs, attempted=(), found=None):
    """(the fixes of PLAN (backend.checked_fix_plan) that this check does not provide itself and the start needs,
    those of them that ran before in this preparation and are missing still). An image that is a variant's (built
    with `build --variant`) is the check's own where the start names a variant; the agent's own image where the
    check looked at it (IMAGE). FOUND ({option: [names]}: what this check found missing itself, given where the
    launcher refused the start): a fix of a kind this check provides is then left out only when the check found
    that very thing - everything else the launcher's plan lists is asked about with it, in the one question."""
    extras, again = [], []
    own_builds = [["sandbox-ai", "build", agent] for agent in needs.get(IMAGE, [])] if isinstance(needs, dict) else []
    for item in (plan or {}).get("fixes") or []:
        if not item.get("needed"):
            continue
        if item.get("kind") in PLAN_OWN:
            option = PLAN_OWN_OPTIONS.get(item["kind"])
            if found is None or option is None or item.get("name") in (found.get(option) or ()):
                continue
        commands = item.get("commands") or []
        if "--image-variant" in needs and any(command[1:3] == ["build", "--variant"] for command in commands):
            continue
        if own_builds and commands and all(command in own_builds for command in commands):
            continue
        (again if item.get("id") in attempted else extras).append(item)
    return extras, again


def mcp_row(name, host, page, entry_name):
    """The MCP server NAME's line of the one question (provide's rows: (key, text, marked)), with what PAGE (the
    catalogs and build plans read before it) says of it: one without a signed image yet with what would be built on
    HOST - repository, commit, source archive - UNSIGNED, a question of its own whose default is No; else added from
    its catalog."""
    plan = (page.get("plans") or {}).get(name)
    entry = unpublished_entry(page.get("entries"), entry_name) if page.get("entries") is not None else None
    if isinstance(plan, dict):
        signed = tr("signed: the entry was reviewed, its image is not published yet") \
            if entry_signature(entry or {}) == "good" else tr("NOT signed: nobody vouched for the entry")
        values = dict(name=name, repository=plan["repository"], commit=plan["commit"], path=plan["path"],
                      sha256=plan["archive_sha256"], catalog=plan["catalog_label"], signed=signed)
        return (("mcp", name), tr("the MCP server {name} has no signed image in its catalog yet → built on this "
                                  "computer from its reviewed source and added UNSIGNED (minutes): {repository}, "
                                  "commit {commit}, {path}; source archive SHA-256 {sha256}; catalog {catalog} "
                                  "({signed})", **values) if host == LOCAL else
                tr("the MCP server {name} has no signed image in its catalog yet → built on {host} from its reviewed "
                   "source and added UNSIGNED (minutes): {repository}, commit {commit}, {path}; source archive SHA-256 "
                   "{sha256}; catalog {catalog} ({signed})", host=printable(host), **values), True)
    if plan is not None:  # (what would be built could not be read: said, its own question follows)
        error = printable_text(str(plan))[:300]
        return (("mcp", name), tr("the MCP server {name} has no signed image in its catalog yet → built on this "
                                  "computer from its source after its own question (what would be built could not "
                                  "be read yet: {error})", name=name, error=error) if host == LOCAL else
                tr("the MCP server {name} has no signed image in its catalog yet → built on {host} from its source "
                   "after its own question (what would be built could not be read yet: {error})", name=name,
                   host=printable(host), error=error), True)
    return (("mcp", name), tr("the MCP server {name} is not added on this computer → added from its catalog (its "
                              "image is pulled; one without a signed image is asked about on its own, named "
                              "unsigned)", name=name) if host == LOCAL else
            tr("the MCP server {name} is not added on {host} → added from its catalog (its image is pulled; one "
               "without a signed image is asked about on its own, named unsigned)", name=name, host=printable(host)),
            False)


def host_update_fix(host, error):
    """A fix of the plan for HOST, whose sandbox-ai is too old for the start (ERROR: backend.HostTooOld of its
    `--fix-plan`): its signed update, `sandbox-ai hosts update HOST` - run on THIS machine ("here"), offered in the
    prerequisites' question; declined, the start goes on as before (the launcher there says what it does not know)."""
    missing = getattr(error, "missing", None) or []
    return {"id": f"host:{host}", "kind": "host", "name": str(host),
            "missing": tr("sandbox-ai on {host} is too old for this start (it does not know {options})",
                          host=printable(host), options=printable(" ".join(missing)) or "--fix-plan"),
            "title": tr("update it with its signed release, from this machine"),
            "commands": [["sandbox-ai", "hosts", "update", str(host)]],
            "command": f"sandbox-ai hosts update {printable(host)}", "duration": tr("a minute or two"),
            "unsigned": False, "security": "", "terminal": False, "needed": True, "verdict": "offered",
            "options": None, "choice": "", "start": "", "why": "", "here": True}


# What `sandbox-ai hosts update` says when sudo on the host must ask (hosts.update: "needs_password", or a root
# installation updated without sudo, "needs_sudo"): only a terminal can answer it (update_in_tab).
SUDO_IN_TERMINAL = re.compile(r"wants a password|belongs to root")


def fix_text(item):
    """One fix of the launcher's plan in a line: what is missing, and what is done (its command, how long), named
    UNSIGNED and with what is security-relevant about it."""
    done = item.get("title") or ""
    if item.get("unsigned"):
        done += tr(", UNSIGNED")
    if item.get("security"):
        done += tr("; security: {text}", text=item["security"])
    if item.get("command"):
        done += f": {item['command']}"
    if item.get("duration"):
        done += f" ({item['duration']})"
    return tr("{missing} → {done}", missing=item.get("missing") or item.get("id") or "?", done=done)



def changed_options(argv, add, remove, flags=()):
    """The start's options ARGV as a chosen way to start changes them (sandbox/fixes.py start_options): each option
    of REMOVE taken out with its value (--name VALUE and --name=VALUE), each of FLAGS alone (it takes no value), the
    words ADD put at the end."""
    kept, skip = [], False
    for word in [str(word) for word in argv]:
        if skip:
            skip = False
        elif word in flags:
            continue
        elif word in remove:
            skip = True
        elif not any(word.startswith(name + "=") for name in remove):
            kept.append(word)
    return [*kept, *[str(word) for word in add]]


def apply_way(page, options):
    """PAGE's start changed as a fix's OPTIONS ({"add", "remove", "flags"?}) say (prerequisite_apply_options): True
    when the page did it."""
    add, remove, flags = list(options["add"]), list(options["remove"]), list(options.get("flags") or [])
    return page.prerequisite_apply_options(add, remove, flags) if flags else page.prerequisite_apply_options(add, remove)


def start_agents(agent, argv):
    """AGENT and the agents the start ARGV runs beside it (--with A[,B...], repeatable), each once."""
    found = [agent]
    for index, token in enumerate(argv):
        option, equals, value = str(token).partition("=")
        if option != "--with":
            continue
        value = value if equals else (argv[index + 1] if index + 1 < len(argv) else "")
        found += [name.strip() for name in str(value).split(",") if name.strip()]
    return list(dict.fromkeys(found))


def login_needs(agent, argv, skipped=()):
    """The agents of the start (AGENT, ARGV: its launcher options) whose login the start's host must have: those
    `sandbox-ai login` takes, unless the start configures its login otherwise (LOGIN_ELSEWHERE) - then none - or the
    human said to start without it (SKIPPED)."""
    if any(str(token).partition("=")[0] in LOGIN_ELSEWHERE for token in argv):
        return []
    for index, token in enumerate(argv):
        # A key or token handed in as a variable (--env ANTHROPIC_API_KEY=..., --secret-env OPENAI_API_KEY=NAME): the
        # agent signs in with that.
        option, equals, value = str(token).partition("=")
        if option in ("--env", "--secret-env"):
            value = value if equals else (str(argv[index + 1]) if index + 1 < len(argv) else "")
            if KEY_VARIABLE.search(value.partition("=")[0]):
                return []
    return [name for name in start_agents(agent, argv) if name in LOGIN_AGENTS and name not in skipped]


def service_image(value):
    """The image the --service VALUE names (NAME[:image=IMAGE,...]; without image= its name), else None."""
    name, _, rest = str(value).partition(":")
    image = next((item.partition("=")[2].strip() for item in rest.split(",") if item.strip().startswith("image=")),
                 name.strip())
    return image or None


def need_word(option, name, agent):
    """What the start needs (OPTION NAME, for AGENT) in words: "image variant tor of claude"."""
    return {"--identity": tr("identity {name}", name=name),
            "--service": tr("service image {name}", name=name),
            "--image-variant": tr("image variant {name} of {agent}", name=name, agent=agent),
            "--vpn": tr("VPN profile {name}", name=name),
            "--mcp": tr("MCP server {name}", name=name),
            LOGIN: tr("login of {name}", name=name),
            LLM_TUNNEL: tr("tunnel to the LLM server {name}", name=name),
            PLAN: tr("what sandbox-ai there says the start lacks")}.get(option, f"{option} {name}")


def busy_now(page):
    """True while the start PAGE shows is being prepared (its needs read, asked for or made)."""
    return page.prerequisite_context() in page.__dict__.get("preparing_contexts", set())


def needs_text(needs):
    """{option: [names]} for a log line: "--identity investigation, --image-variant media"."""
    return ", ".join(f"{option} {', '.join(printable(n) for n in names)}" for option, names in (needs or {}).items())


def agent_name(page):
    try:
        return page.prerequisite_agent()
    except Exception as exc:  # noqa: BLE001 - only for the log line
        return f"? ({type(exc).__name__})"


class Prerequisites:
    """The mixin (see the module's docstring)."""

    PREREQUISITES = ("--identity", "--image-variant", "--vpn", "--mcp", "--service")

    def board_needs(self):
        """{option: [names]} of what the start uses that must exist on its host first: --identity, --image-variant,
        --vpn, --mcp, and the images of its services (--service) that are sandbox-ai's own Containerfiles - built
        first when they are not (placeholders left out: they are asked for first)."""
        argv = self.prerequisite_argv()
        own = set(self.prerequisite_own_servers())
        needs = {}
        templates = None
        for index, token in enumerate(argv):
            option, has_value, value = token.partition("=")
            if option in self.PREREQUISITES:
                value = value if has_value else (argv[index + 1] if index + 1 < len(argv) else "")
                if value and not B.PLACEHOLDER.search(value):
                    if option == "--mcp" and value in own:
                        continue  # the project's own server: defined by its project file, nothing to add
                    if option == "--mcp" and ":" in value:
                        continue  # (no server's name: hub:radare2 - the board says so; added, it was never found)
                    if option == "--service":
                        templates = self.prerequisite_templates() if templates is None else templates
                        value = service_image(value)
                        if value not in templates or value in needs.get(option, []):
                            continue  # (an image of yours: the board's check and the launcher's say what is missing)
                    needs.setdefault(option, []).append(value)
        return needs

    def image_look_agent(self, host):
        """The start's agent when its own image is to be looked at before the start (IMAGE): the start runs it (no
        --image, --image-variant, remote Podman, Bubblewrap or Team part), else None."""
        if os.environ.get("SANDBOX_AI_MCP_NO_IMAGE_CHECK") == "1":
            return None  # (as the launcher's: no image is asked of Podman before a start - the tests' made-up images)
        argv = [str(token) for token in self.prerequisite_argv()]
        agent = self.prerequisite_agent()
        if not agent or any(token.partition("=")[0] in OTHER_IMAGE for token in argv) or \
                (hasattr(self, "board") and B.team_node(self.board) is not None):
            return None
        for index, token in enumerate(argv):
            option, equals, value = token.partition("=")
            if option == "--backend" and (value if equals else argv[index + 1] if index + 1 < len(argv) else "") \
                    in ("bwrap", "both"):
                return None
        return agent

    def agent_image_need(self, host):
        """[the start's agent] when its own image is known not to be built on HOST (IMAGE) - what Start reads, never
        asking Podman itself: this machine's answer of the look in the background (look_at_agent_image: while the
        page shows the agent), another host's from the list the Images page read (kept_image_list). Not known (yet):
        the start is not held up, its own image is asked about by the start itself, in its terminal."""
        agent = self.image_look_agent(host)
        if agent is None:
            return []
        if host == LOCAL:
            self.look_at_agent_image()  # (none yet, or an old one: looked at again in the background, for later)
            return [agent] if self.known_agent_image(host, agent) is False else []
        kept = self.kept_image_list(host)
        return [agent] if kept is not None and kept.get(agent, True) is False else []

    def known_agent_image(self, host, agent):
        """Whether AGENT's own image is built on HOST as the last look said (True, False), None when never looked at:
        an old answer too (the look is made again by look_at_agent_image - a start that has its image is not held
        up for it; one found not built is read again with the rest of the start's needs, in the background)."""
        entry = self.__dict__.get("images_known", {}).get((host, agent))
        return None if entry is None else entry[1]

    def agent_images_answered(self, host, found):
        """FOUND ({agent: built}, a look or the start's read of its needs) kept as what is known of HOST's images."""
        known = self.__dict__.setdefault("images_known", {})  # {(host, agent): (when it was looked at, built)}
        for agent, built in (found or {}).items():
            if isinstance(built, bool):
                known[(host, str(agent))] = (time.monotonic(), built)

    def look_at_agent_image(self):
        """The start's agent's own image looked at on this machine in the background (`podman image exists`, IMAGE)
        as soon as the page shows that agent and when the agent changes (the pages call this when shown and on every
        change: cheap while the answer is fresh), the answer kept (known_agent_image): pressing Start only reads it
        and never waits for Podman. Looked at again after IMAGE_SEEN_SECONDS (built) or IMAGE_UNBUILT_SECONDS (not
        built: a build in a terminal meanwhile)."""
        try:
            host = self.host()
            agent = self.image_look_agent(host) if host == LOCAL else None
        except Exception as _exc:  # noqa: BLE001 - a page not filled yet: looked at with its next change
            applog.swallowed("prerequisites", "Prerequisites.look_at_agent_image: no agent yet", _exc)
            return
        if agent is None:
            return
        key = (host, agent)
        reading = self.__dict__.setdefault("images_reading", set())
        entry = self.__dict__.get("images_known", {}).get(key)
        if key in reading or (entry is not None and time.monotonic() - entry[0] < (
                IMAGE_SEEN_SECONDS if entry[1] else IMAGE_UNBUILT_SECONDS)):
            return
        if not shutil.which("podman"):
            return
        reading.add(key)
        page = weakref.ref(self)

        def looked(found, error):
            from shiboken6 import isValid
            this = page()
            if this is None or not isValid(this):
                return
            reading.discard(key)
            if error is None and isinstance(found, dict):
                this.agent_images_answered(host, found)
            else:
                applog.log("DEBUG", "prerequisites", f"the image of {agent} could not be looked at: "
                                                     f"{applog.error_text(error)} (the start asks itself)")
        background(self.agent_images_built, host, [agent], timeout=30, done=looked,
                   what=f"looking whether the image of {agent} is built on this machine (podman image exists)")

    def kept_image_list(self, host):
        """{target: built} of the Images page's list when that page shows HOST (read there already: no launcher run
        for it now), else None."""
        window = self.window() if hasattr(self, "window") else None
        page = getattr(window, "images", None) if window is not None and window is not self else None
        try:
            if page is None or page.host() != host or not getattr(page, "rows", None):
                return None
            return {str(target): bool(built) for target, built in page.rows}
        except Exception as _exc:  # noqa: BLE001 - not known then: the start asks itself
            applog.swallowed("prerequisites", "Prerequisites.kept_image_list: not read", _exc)
            return None

    def agent_images_built(self, host, agents):
        """{agent: whether its own image is built on HOST} (IMAGE), in the background only (look_at_agent_image, the
        start's read of its needs): this machine asks its Podman (`podman image exists`, no launcher run, bounded by
        5 s); another host's by asking it (`sandbox-ai images --json` there), else from the list the Images page read;
        an agent not known: True (the start asks itself, in its terminal)."""
        import subprocess
        kept, there = None, None
        if host != LOCAL:
            # Asked of the host itself (this runs in the background): the Images page's list was read before a build
            # of this very preparation, and said "still not built after its build ran" of an image just tagged there
            # (user 2026-12-10). That list only where the host cannot be asked.
            try:
                rows = self.sai.host_json(host, "images", "--json", timeout=90)  # (every agent's row: present or not)
                if not isinstance(rows, list):
                    raise ValueError("sandbox-ai images --json: not a list of images")
                there = {str(row.get("image")) for row in rows if isinstance(row, dict) and row.get("present") is True}
            except Exception as _exc:  # noqa: BLE001 - not answered: the Images page's list, else the start asks
                applog.swallowed("prerequisites", "agent_images_built: the host's images not read", _exc)
                kept = self.kept_image_list(host)
        found = {}
        for agent in agents:
            if host != LOCAL:
                found[agent] = f"localhost/{agent}-sandbox:latest" in there if there is not None else \
                    (kept or {}).get(agent, True)
                continue
            try:
                done = subprocess.run(
                    ["podman", "image", "exists", f"localhost/{agent}-sandbox:latest"], stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)
                found[agent] = done.returncode != 1  # (1: not there; any other answer: the start says it)
            except (OSError, subprocess.SubprocessError):
                found[agent] = True
        return found

    def prerequisite_templates(self):
        """The names of sandbox-ai's own Containerfiles for services (images build-image NAME --builtin NAME) a start
        may need built: this installation's, and those of the page's host where it read them (image_templates)."""
        found = set(self.__dict__.get("image_templates") or ())
        try:
            found |= set(self.sai.module("services").builtin_images())
        except Exception as _exc:  # noqa: BLE001 - an older sandbox-ai: none of its own
            applog.swallowed("prerequisites", "Prerequisites.prerequisite_templates: none known here", _exc)
        return found

    def prerequisite_plan_argv(self):
        """The options the launcher's plan of the start is asked for (`AGENT ... --fix-plan`): the start's own; a
        page whose start takes part of them from elsewhere says which (the Board: its project's own MCP servers
        come from its project file)."""
        return self.prerequisite_argv()

    def prerequisite_refused(self):
        """Whether the launcher's last check refused this very start (a page that asks it first says: the Board):
        everything the start lacks is then read from its host (`--fix-plan`) and asked about at once."""
        return False

    def prerequisite_own_servers(self):
        """The MCP servers the start's project defines itself (none known: a page may say)."""
        return set()

    def prerequisite_named_logins(self):
        """{agent: NAME} of the start's --login NAME (its lead's named login), or {}: checked and made (R3)."""
        name, argv = None, [str(token) for token in self.prerequisite_argv()]
        for index, token in enumerate(argv):
            option, equals, value = token.partition("=")
            if option == "--":
                break
            if option in ("--login", "-lg"):
                name = value if equals else (argv[index + 1] if index + 1 < len(argv) else None)
        return {self.prerequisite_agent(): name} if name and name != "default" else {}

    def prerequisite_login_agents(self):
        """The agents whose login the start's host must have (login_needs: the start's agent and those --with; a
        page that starts several - the Board's Team part, each member - says which)."""
        return login_needs(self.prerequisite_agent(), self.prerequisite_argv())

    def prerequisite_context(self):
        """What the start is about (a board, a project, a host): a continuation made for another is dropped."""
        return self.host()

    def prerequisite_identity(self):
        """Which start the page shows (identity_of its context)."""
        return self.identity_of(self.prerequisite_context())

    def identity_of(self, context):
        """Which start CONTEXT is, kept across an edit of it: a continuation for the same start whose options are the
        same (prerequisite_start_key) still goes on when only the context changed (a part moved). The context itself
        here; the Board maps its board's number to the board it was made from by an edit (identity_of there) - only
        what the page itself recorded so, never a context that merely differs (another board: another start)."""
        return context

    def prerequisite_start_key(self):
        """What would start (the agent and its options), as a comparable value: changed meanwhile, a continuation does
        not start it by itself (start_verdict)."""
        try:
            return json.dumps([str(self.prerequisite_agent()), [str(t) for t in self.prerequisite_argv()]])
        except Exception as exc:  # noqa: BLE001 - a page that cannot say: taken as changed
            return f"? ({type(exc).__name__})"

    def prerequisite_label(self):
        """The start the page shows, in words for a sentence ("the board of ~/proj on lab")."""
        host = self.host()
        return tr("the start on this computer") if host == LOCAL else tr("the start on {host}", host=printable(host))

    def remember_start(self, context):
        """CONTEXT's start as it is now (identity, start key, label): what a continuation for it compares with."""
        self.__dict__.setdefault("prerequisite_starts", {})[context] = (
            self.identity_of(context), self.prerequisite_start_key(), self.prerequisite_label())

    def start_verdict(self, context):
        """"same" (the page shows CONTEXT's start, at most moved about), "changed" (that start, its options edited
        meanwhile) or "other" (another start: another board, project, host or agent)."""
        now = self.prerequisite_context()
        if now == context:
            return "same"
        remembered = self.__dict__.get("prerequisite_starts", {}).get(context)
        if remembered is None or self.identity_of(now) != remembered[0]:
            return "other"
        return "same" if self.prerequisite_start_key() == remembered[1] else "changed"

    def still_ours(self, context):
        """True while the page shows CONTEXT's start (start_verdict "same")."""
        return self.start_verdict(context) == "same"

    def why_not_ours(self, context):
        """Why a continuation for CONTEXT does not start by itself, in words, and the buttons that help."""
        remembered = self.__dict__.get("prerequisite_starts", {}).get(context)
        label = remembered[2] if remembered else tr("the start")
        if self.start_verdict(context) == "changed":
            return tr("its options were changed meanwhile, so it does not start by itself."), [
                (tr("Start it now"), self.raw_start_of(context))]
        return tr("the page shows another start now. Show this one again and press Start: {start}.", start=label), []

    def raw_start_of(self, context):
        """Start it now: the page's start (Start pressed), for the promise of CONTEXT (or the page's own)."""
        promise = (self.__dict__.get("start_promises") or {}).get(context)
        raw = getattr(promise, "raw", None)
        page = weakref.ref(self)

        def start():
            me = page()
            if me is not None and callable(raw):
                raw()
            elif me is not None and callable(getattr(me, "start", None)):
                me.start()
        return start

    def start_again_of(self, context, then):
        """Start again of a start of CONTEXT that was held (no login): THEN while the page shows that start; else
        why not, with what starts the one shown (it did nothing at all: no word, no log line)."""
        page = weakref.ref(self)

        def start():
            me = page()
            if me is None:
                return
            if then is not None and me.still_ours(context):
                then()
                return
            why_text, actions = me.why_not_ours(context)
            applog.log("INFO", "prerequisites", f"Start again: not started - {why_text}")
            text = tr("Not started: {why}", why=why_text)
            me.prerequisite_notice(text, "notice-warn")
            me.show_missing(text, [("", list(actions))] if actions else [])
        return start

    def prerequisites_made(self, host):
        """Something was made on HOST for the start (a page that keeps lists of that host reads them again)."""

    def mcp_entry_of(self, server):
        """The catalog entry SERVER is added from: the one the start names (hub:binwalk), the one chosen of several
        (resolve_mcp_entries), else its name."""
        return self.__dict__.get("mcp_entries_chosen", {}).get(server) or \
            self.prerequisite_mcp_entries().get(server) or server

    def prerequisite_workspace(self, host, argv):
        """The start's workspace (of its options ARGV) when it is a folder of HOST, the start's host - offered as the
        folder of an MCP server there; None for none (a page whose workspace may be this machine's folder on another
        host says so: the Board)."""
        return start_workspace(argv)

    def prerequisite_mcp_entries(self):
        """{server: catalog entry} for the MCP servers the start's preset names by their catalog (hub:binwalk): added
        from that entry when missing; the rest by their name."""
        return {}

    def check_prerequisites(self, then=None, why="start"):
        """Everything the board needs that its host does not have yet - an identity, an image variant (made, or only
        not built), a VPN profile, an MCP server: a preset's "investigation" identity, "media" variant and Tor profile,
        say - read in the background, then provided (provide()). THEN runs after it all is there (the start goes on);
        nothing is left for the launcher to refuse. True while that is under way."""
        if why == "start" and then is not None and self.secrets_gate(then, why):
            return True  # (the secrets the start names that its host lacks: asked about first, then this check again)
        needs = self.board_needs()
        host = self.host()
        if why == "start" and then is not None and hasattr(self.sai, "host_logged_in") and \
                self.login_terminal() is not None:  # (no terminal for a login: the launcher says what is missing)
            # The login of the start's agent (and of those --with) on its host: asked for before the start, not left
            # for the launcher's "the host has no codex login" in the terminal - with a login there first, on request.
            logins = [name for name in self.prerequisite_login_agents() if name not in self.logins_skipped(host)]
            if logins and host == LOCAL and hasattr(self.sai, "logged_in_here"):
                # This machine's own: read here and now from the login files (no process). With every login there the
                # start is held up by nothing; one that is missing is asked about below.
                try:
                    named = self.prerequisite_named_logins()
                    there = self.sai.logged_in_here(logins, self.prerequisite_session(), *([named] if named else []))
                except Exception as exc:  # noqa: BLE001 - not read: the launcher says what is missing
                    applog.log("INFO", "prerequisites", f"{why}: this machine's logins could not be read "
                                                        f"({applog.error_text(exc)}): the launcher checks them")
                    there = set(logins)
                logins = [name for name in logins if name not in there]
            if logins:
                needs = {**needs, LOGIN: logins}
        # ("fix": the Board's Fix… - what a start lacks is read, asked about and made; nothing starts, THEN is None)
        wanted = (why == "start" and then is not None) or why == "fix"
        served = llm_of_start([str(token) for token in self.prerequisite_argv()])
        if why == "start" and then is not None and host != LOCAL and served and \
                callable(getattr(self.sai, "llm_tunnel_offer", None)):
            needs = {**needs, LLM_TUNNEL: [served]}  # (shared with that host and not reached by it: asked below)
        if wanted and self.fix_questions_mode() is not None:
            own = self.agent_image_need(host)
            if own:
                needs = {**needs, IMAGE: own}
        # The launcher's last check refused this very start (a --mount whose folder is not there, an MCP server
        # nobody added ...): everything it lacks is read from its host now and asked about at once - never one
        # refusal after the other (user, 2026-11-29). "fix": the same without a start (the Board's Fix…).
        self.fixing_only = why == "fix"  # (what the one question says comes next: ask_fix_plan)
        refused = wanted and bool(self.prerequisite_refused())
        everything = refused or why == "fix"  # (the whole plan is asked about: plan_extras, FOUND)
        if wanted and self.fix_questions_mode() is not None and \
                callable(getattr(self.sai, "host_fix_plan", None)) and \
                not any(B.PLACEHOLDER.search(str(token)) for token in self.prerequisite_argv()) and \
                (needs or refused or why == "fix" or
                 any(str(token).partition("=")[0] in PLAN_OPTIONS for token in self.prerequisite_argv())):
            # What else the start lacks, as its host's sandbox-ai says it (its image, a toolchain, a kit ...): read
            # with the rest, asked about with it, made before the start - not left for the start's terminal. Where
            # the start names nothing that can be missing, its host is not asked first (a start is not held up for
            # it): its own image, when that is not built, is asked about by the start itself, in its terminal.
            needs = {**needs, PLAN: ["start"]}
        if not needs or not hasattr(self.sai, "host_image_variants"):
            applog.log("DEBUG", "prerequisites", f"{why}: nothing to check first (needs {needs or 'none'})")
            return False
        context = self.prerequisite_context()
        self.promise_follows(context)
        busy = self.__dict__.setdefault("preparing_contexts", set())
        stages = self.__dict__.setdefault("preparing_stages", {})  # {context: (since, what is under way)}
        if context in busy:  # (this start's needs are read or made already; another board or host is not held up)
            since, stage = stages.get(context, (None, "unknown"))
            applog.log("INFO", "prerequisites", f"{why} on {printable(host)} waits: what it needs is still being "
                       f"prepared for {printable(context)} ({stage}"
                       + (f", for {applog.seconds(time.monotonic() - since)}" if since else "") + ")")
            if then is not None:  # (a Start pressed while a preset's needs are made: it goes on once they are)
                self.__dict__.setdefault("preparing_waiters", {})[context] = then
            # What runs now and how far, as information (a Start pressed again is no warning), seen on the Board.
            self.prerequisite_notice(self.still_preparing(), "secondary", status=True, link=True)
            self.preparing_refresh(shown=True)
            return True
        key = (host, json.dumps(needs, sort_keys=True))
        if getattr(self, "prerequisites_done", None) == key:
            # (only while the start that found them there goes on: every Start reads its host again - a server
            # removed there, a host made anew, was taken as there for good, and the launcher refused the start)
            applog.log("DEBUG", "prerequisites", f"{why} on {printable(host)}: its needs were found there just now: "
                       f"{needs_text(needs)}")
            return False
        if self.prerequisite_loop(key, needs):
            return True
        busy.add(context)  # from the read on: a second Start meanwhile starts nothing twice
        if LLM_TUNNEL in needs:
            self.llm_tunnel_answers.clear()  # (a yes is for the start it was given for, never a later one)
        self.remember_start(context)  # (what a continuation compares with: an edit meanwhile, another board)
        self.prerequisite_reading = (host, needs)
        stages[context] = (time.monotonic(), f"reading on {host} whether it has {needs_text(needs)}")
        applog.log("INFO", "prerequisites", f"{why} on {printable(host)} needs {needs_text(needs)}: read there first "
                                            f"(agent {agent_name(self)})")
        agent = self.prerequisite_agent()  # (the start's, also when the page shows another one by the answer)
        session = self.prerequisite_session()  # (its session's name: one that has a login of its own needs no other)
        plan_argv = list(self.prerequisite_plan_argv())  # (the start's options, as they are now)

        def same():
            # (the page shows this start: also when it was made anew by an edit that left its options as they were -
            # a part moved, an Undo and Redo)
            return self.still_ours(context)

        def go_on():
            """THEN, unless the page now shows another start (another board, project or host) or this one with other
            options: never one the human did not start - said, when the start was promised (start_not_continued)."""
            if then is None:
                return
            if same():
                then()
                return
            why_text, actions = self.why_not_ours(context)
            self.start_not_continued(context, why_text, actions)
        go_on.raw = getattr(then, "raw", then)  # (Start it now: the page's start itself)
        go_on.preset = getattr(then, "preset", False)  # (a preset's own continuation: a Start pressed meanwhile wins)

        def read():
            """{option: {names there}} on HOST for the options of NEEDS ("--image-variant": {name: built}; None: not
            answered - the launcher says what is missing at the start)."""
            def plan():
                # The launcher's plan there; a sandbox-ai there too old for it (or for an option of the start): its
                # update offered in the question (host_update_fix) - once per run of the app, declined.
                try:
                    return self.sai.host_fix_plan(host, agent, plan_argv)
                except Exception as exc:  # noqa: BLE001 - only an older host is turned into an offer
                    if type(exc).__name__ != "HostTooOld" or host == LOCAL or \
                            host in self.__dict__.get("updates_declined", set()):
                        raise
                    return {"fixes": [host_update_fix(host, exc)], "questions": "all", "mode": ""}

            def variants():
                # {(name, agent): built}: each agent has variants of its own (the recipe media for claude and dsh);
                # a target is NAME, or NAME@AGENT where several agents have a variant of that name.
                data = self.sai.host_json(host, "images", "--json", timeout=90)
                return {(str(e["target"]).partition("@")[0], str(e.get("agent") or "")): bool(e.get("present"))
                        for e in data if isinstance(e, dict) and e.get("variant") and isinstance(e.get("target"), str)}
            def service_images():
                # {image: built}: your images there (built), sandbox-ai's own templates there not built (False)
                mine = {str(row.get("name")): True for row in self.sai.user_images(host) if isinstance(row, dict)}
                templates = self.sai.service_templates(host)
                # (the license of what one is built from - android-emulator: Google's SDK -, kept for the question
                # asked before it is built: licensed_images, on the GUI thread, asks no host)
                from . import backend
                self.__dict__.setdefault("template_licenses", {})[host] = {
                    str(row["image"]): terms for row in templates for terms in [backend.license_terms(row)] if terms}
                return {**{str(row["image"]): False for row in templates}, **mine}
            readers = {"--identity": lambda: self.sai.identities() if host == LOCAL else self.sai.host_identities(host),
                       "--service": service_images,
                       "--image-variant": variants,
                       "--vpn": lambda: [e["profile"] for e in self.sai.host_vpn_profiles(host)],
                       "--mcp": lambda: [row[0] for row in self.sai.host_mcp_servers(host)],
                       LOGIN: lambda: self.sai.host_logged_in(host, needs[LOGIN], session, *(
                           [self.prerequisite_named_logins()] if self.prerequisite_named_logins() else [])),
                       LLM_TUNNEL: lambda: self.read_tunnel_offers(host, needs[LLM_TUNNEL]),
                       IMAGE: lambda: self.agent_images_built(host, needs[IMAGE]),
                       PLAN: plan}
            have = {}
            for option in needs:
                began = time.monotonic()
                try:
                    found = readers[option]()
                    have[option] = found if isinstance(found, dict) and option in (
                        "--image-variant", "--service", PLAN, IMAGE, LLM_TUNNEL) else set(found)
                    applog.log("DEBUG", "prerequisites", f"{option} on {host}: {len(have[option])} there, read in "
                                                         f"{applog.seconds(time.monotonic() - began)}")
                except Exception as exc:  # noqa: BLE001 - not answered: the launcher says what is missing at the start
                    applog.log("INFO", "prerequisites", f"{option} on {printable(host)} could not be read (after "
                               f"{applog.seconds(time.monotonic() - began)}; the launcher checks it at the start): "
                               f"{applog.error_text(exc)}")
                    have[option] = None
                    if host != LOCAL and not ssh_met:  # (the host's SSH failure with a fix from here: asked in done)
                        from . import ssh_offer
                        found = ssh_offer.problem_of(str(exc), ran_on=host)
                        if found:
                            ssh_met.append(found)
                    if option != PLAN:  # (no plan - an older sandbox-ai there, a refusal: its start says it itself)
                        unread[option] = printable_text(str(exc)).strip()[-300:] or type(exc).__name__
            return have
        unread = self.prerequisite_unread = {}  # {option: why it could not be read on the host} (said, not silent)
        ssh_met = []  # [(host, problem)]: the host did not answer for an SSH failure that has a fix from here

        def done(have, error):
            self.prerequisite_reading = None
            if not same():  # the page shows another start now: nothing is asked or made for this one
                applog.log("INFO", "prerequisites", f"{why}: the page shows another start now - nothing is made or "
                                                    f"started for {printable(context)}")
                busy.discard(context)
                self.drop_waiter(context, why)
                stages.pop(context, None)
                if then is not None:  # (a start promised before - its preparation's end -: said, not only logged)
                    why_text, actions = self.why_not_ours(context)
                    self.start_not_continued(context, why_text, actions)
                return
            if ssh_met and why == "start" and then is not None:
                # The host was not reached for something with a fix from here (a changed host key, a refused key,
                # no sandbox-ai there): never on into a terminal tab with ssh's raw words - the fix's question now,
                # then this check and the start again (live audit 2026-12-25, R1).
                from . import ssh_offer
                if not ssh_offer.fixed_recently(*ssh_met[0]) and callable(getattr(self.sai, "host_key_review", None)):
                    applog.log("INFO", "prerequisites", f"{why}: {printable(host)} was not reached ({ssh_met[0][1]}): "
                                                        "its fix is offered, then the start again")
                    busy.discard(context)
                    self.drop_waiter(context, why)
                    stages.pop(context, None)
                    self.prerequisite_notice(tr("Not started") + ": " + ssh_offer.title(*ssh_met[0]), "notice-warn")
                    ssh_offer.offer(self, self.sai, ssh_met[0][0], ssh_met[0][1],
                                    lambda: same() and not self.check_prerequisites(then, why) and then())
                    return
            if error is not None:
                applog.log("WARNING", "prerequisites", f"{why}: what {printable(host)} has could not be read: "
                           f"{applog.error_text(error)} - the start goes on, the launcher checks it")
            complete = error is None and isinstance(have, dict) and all(have.get(o) is not None for o in needs)
            if error is not None or not isinstance(have, dict):
                have = {}
            missing, unbuilt = {}, []
            if isinstance(have.get(IMAGE), dict):  # (what Start reads next time: looked at just now)
                self.agent_images_answered(host, have[IMAGE])
            if isinstance(have.get("--image-variant"), dict):  # whose variant each name is (variant_target)
                self.variant_owners = {}
                for name, owner in have["--image-variant"]:
                    self.variant_owners.setdefault(name, set()).add(owner)
            for option, names in needs.items():
                there = have.get(option)
                if there is None:
                    continue
                if option == PLAN:  # the launcher's own plan: what this check does not look for itself
                    extras, again = plan_extras(there, needs, self.__dict__.get("plan_attempted", {}).get(context, ()),
                                                found={**missing, "--image-variant": [
                                                    *missing.get("--image-variant", []), *unbuilt]}
                                                if everything else None)
                    if extras or again:
                        missing.setdefault(PLAN, []).extend(extras + [{**item, "verdict": "manual", "commands": [],
                                                                       "why": tr("still so after its fix ran: see "
                                                                                 "what it said")} for item in again])
                    continue
                for name in names:
                    if option == IMAGE:  # the agent's own image: not built there - built first, asked
                        if there.get(name) is False and \
                                name in self.__dict__.get("images_attempted", {}).get(context, ()):
                            # (built in this preparation and still not there: said, not built a second time)
                            missing.setdefault(PLAN, []).append({
                                "id": f"image:{name}", "kind": "image", "name": name, "verdict": "manual",
                                "missing": tr("the image of {name} is still not built after its build ran",
                                              name=name), "why": tr("see the tab Preparing the start"),
                                "commands": [], "command": f"sandbox-ai build {name}", "needed": True})
                        elif there.get(name) is False:
                            missing.setdefault(option, []).append(name)
                        continue
                    if option == LLM_TUNNEL:  # a tunnel is possible and not asked about yet: asked on its own
                        if there.get(name) == "possible" and (host, name) not in self.llm_tunnel_answers:
                            missing.setdefault(option, []).append(name)
                        continue
                    if option == "--service":  # sandbox-ai's own there, not built: built first
                        if name in there and not there[name]:
                            missing.setdefault(option, []).append(name)
                        continue  # (yours, or none there: the board's check and the launcher say it)
                    # (not `key`: that is what check_prerequisites remembers as done - overwritten here, every start
                    # with a prerequisite read its needs again and started itself again, without end)
                    wanted = (name, agent) if option == "--image-variant" else name
                    if option == "--image-variant" and wanted not in there and (name, "") in there:
                        wanted = (name, "")  # (a host whose listing names no agent: its variant of that name)
                    if wanted not in there:
                        missing.setdefault(option, []).append(name)
                    elif option == "--image-variant" and not there[wanted]:
                        unbuilt.append(name)
            self.prerequisite_report(host, agent, key, needs, have, missing, unbuilt)
            if unread and why == "start":  # (said, never only in the log: the launcher has the last word now)
                self.prerequisite_notice(tr("{host} did not say what it has of {list} ({error}): the launcher checks "
                                            "it at the start.", host=printable(host), list=printable(", ".join(
                                                need_word(o, n, agent) for o in unread for n in needs.get(o, []))),
                                            error=printable(next(iter(unread.values())))), "notice-warn")
            if not missing and not unbuilt:
                # Found there (or not answered: the launcher checks it): the start goes on now, and its own check
                # within that is not read again (it read, went on, read again ... without end while a host did not
                # answer); the next Start reads the host again (a server removed there meanwhile was taken as there
                # for good, and the launcher refused every start).
                self.prerequisites_done = key
                self.__dict__.get("plan_attempted", {}).pop(context, None)
                self.__dict__.get("images_attempted", {}).pop(context, None)
                applog.log("INFO", "prerequisites", f"{why} on {printable(host)}: everything it needs is there"
                           + ("" if complete else " (as far as it could be read)")
                           + ("; the start goes on" if then is not None and same() else ""))
                busy.discard(context)
                stages.pop(context, None)
                waiter = self.__dict__.get("preparing_waiters", {}).pop(context, None)
                try:
                    go_on()
                    if then is None and waiter is not None and same():  # (a Start pressed while this was read)
                        applog.log("INFO", "prerequisites", f"{why}: the start that waited for this check goes on")
                        waiter()
                finally:
                    if getattr(self, "prerequisites_done", None) == key:
                        self.prerequisites_done = None
                return
            applog.log("INFO", "prerequisites", f"{why} on {printable(host)}: missing "
                       f"{needs_text(missing) or 'nothing'}"
                       + (f"; image variants not built: {', '.join(unbuilt)}" if unbuilt else "")
                       + " - provided first")
            stages[context] = (time.monotonic(), "asking and providing what is missing")
            self.provide(missing, unbuilt, host, key, go_on if then is not None else None, why, context, agent)
        background(read, owner=self, timeout=180, done=done,
                   what=f"the prerequisites check: whether {host} has {needs_text(needs)}")
        return True

    def secrets_gate(self, then, why="start"):
        """Before the start goes on: the secrets it names that its host keeps none of are asked about - copied from this
        machine on a yes (secret_copy) - and THEN this check runs again (and THEN after it, as a caller does when it
        returns False). True while that is read or asked; False when the start names none, or it was answered just now."""
        from . import secret_copy
        if not secret_copy.names_something([str(word) for word in self.prerequisite_argv()]):
            return False  # (nothing in the start names a secret: no look at the host)
        context = self.prerequisite_context()
        self.remember_start(context)

        def go_on():
            if not self.check_prerequisites(then=then, why=why):
                then()
        return secret_copy.gate(self, self.host(), self.prerequisite_argv(), go_on,
                                still=lambda: self.still_ours(context), runner=lambda *a, **k: background(*a, **k))

    def preset_continuation(self):
        """The start a preset's preparation goes on with once everything is made: the page's Start as its controls are
        set (in the app or a window, as a session), marked .preset (a Start pressed meanwhile wins: made()); None on
        a page without a Start of its own."""
        controls = getattr(self, "start_controls", None)
        if controls is None or not callable(getattr(controls, "start", None)):
            return None

        def go_on():
            applog.log("INFO", "prerequisites", "preset: everything it needs is made; its start goes on by itself")
            return controls.start()
        go_on.preset = True
        return go_on

    def drop_waiter(self, context, why):
        """A Start that waited for the preparation of CONTEXT (check_prerequisites kept it) is not started: nothing
        was made, or another start is shown - said in the log; the Board's notes say why already."""
        if self.__dict__.get("preparing_waiters", {}).pop(context, None) is not None:
            applog.log("INFO", "prerequisites", f"{why}: the start that waited for this preparation is not started "
                                                "(nothing was made for it)")

    # -- a start promised to go on: it does, or the human is told why not (PROMISE_QUIET) --

    def promise_start(self, context, made, view, then, why="start"):
        """The start of CONTEXT was promised to go on (MADE: what was made for it, in words; VIEW: the tab whose last
        line said so; THEN: the continuation). Looked at twice a second until it is kept or said."""
        promise = StartPromise(context, made, view, getattr(then, "raw", then), why)
        self.__dict__.setdefault("start_promises", {})[context] = promise
        timer = self.__dict__.get("promise_timer")
        if timer is None:
            from PySide6.QtCore import QTimer
            timer = self.promise_timer = QTimer(self)
            timer.setInterval(500)
            timer.timeout.connect(self.promise_tick)
        timer.start()
        return promise

    def promise_follows(self, context):
        """A check of CONTEXT: a promise of the same start under another context (its board made anew by an edit
        that left its options as they were) follows it there."""
        promises = self.__dict__.get("start_promises") or {}
        for old, promise in list(promises.items()):
            if old != context and context not in promises and self.still_ours(old):
                promises.pop(old)
                promise.context = context
                promises[context] = promise
                remembered = self.__dict__.get("prerequisite_starts", {}).get(old)
                if remembered is not None:
                    self.__dict__.setdefault("prerequisite_starts", {})[context] = remembered

    def promised(self, context=None):
        """The promise of CONTEXT's start (None: of the start the page shows), or None."""
        promises = self.__dict__.get("start_promises") or {}
        if context is not None:
            return promises.get(context)
        return next((p for c, p in promises.items() if self.still_ours(c)), None)

    def made_lead(self):
        """"Made for the start: …. One more is needed:" and a blank line, when the start shown was promised to go on
        and something more is asked or missing now (the continuation of its preparation), else ""."""
        promise = self.promised()
        if promise is None or not promise.made:
            return ""
        return tr("Made for the start: {made}. One more is needed:", made=printable(promise.made)) + "\n\n"

    def start_continued(self, title=""):
        """The start the page shows went to its terminal (TITLE): its promise is kept - the log and the line above
        the tab that promised it say so."""
        promises = self.__dict__.get("start_promises") or {}
        for context, promise in list(promises.items()):
            if not self.still_ours(context):
                continue
            promises.pop(context, None)
            applog.log("INFO", "prerequisites", f"{promise.why}: made, started: {printable(promise.made) or '-'}"
                       + (f" - its terminal: {printable(title)}" if title else ""))
            self.say_in_tab(promise.view, tr("The start went on in a tab of its own: {title}.",
                                             title=printable(title) or tr("the start")), [], level="info")

    def start_not_continued(self, context, why_text, actions=()):
        """The start of CONTEXT does not go on (WHY_TEXT, ACTIONS [(button, function)]): when it was promised, said at
        once - the page's notes and panel, a notification, the line above the tab that promised it - and logged in
        one line; else only logged, as before. True when it was promised."""
        promise = (self.__dict__.get("start_promises") or {}).pop(context, None)
        if promise is None:
            applog.log("INFO", "prerequisites", f"not started: {why_text}")
            return False
        applog.log("WARNING", "prerequisites", f"{promise.why}: made, not started: {why_text} (made: "
                   f"{printable(promise.made) or '-'})")
        text = tr("Made for the start: {made}. Not started: {why}", made=printable(promise.made) or "-",
                  why=why_text) if promise.made else tr("Not started: {why}", why=why_text)
        self.prerequisite_notice(text, "notice-warn", toast=True)
        self.show_missing(tr("Not started, although its preparation ended well."), [(text, list(actions))])
        self.say_in_tab(promise.view, text, list(actions))
        return True

    def say_in_tab(self, view, text, actions, level="warn"):
        """TEXT in the line above the terminal tab VIEW (Preparing the start), with ACTIONS as its buttons."""
        bar = getattr(view, "bar", None) if view is not None else None
        if bar is None:
            return
        try:
            if actions:
                bar.ask(text, [*actions, (tr("Close"), lambda: None)], level=level)
            else:
                bar.say(text, seconds=0, level=level)
        except RuntimeError:  # the tab was closed meanwhile: the page and the notification say it
            pass

    def start_under_way(self, context):
        """What the start of CONTEXT still waits for, in words (None: nothing): its needs read or made, a question
        open, a read in the background, what the page itself waits for (start_waits)."""
        from . import widgets as W
        if context in self.__dict__.get("preparing_contexts", set()) or busy_now(self):
            return self.still_preparing()
        if W.QUESTIONS_OPEN:
            return tr("a question is open")
        if getattr(self, "_background", 0):
            return tr("a read in the background")
        waits = getattr(self, "start_waits", None)
        return waits() if callable(waits) else None

    def promise_tick(self):
        """Twice a second while a start is promised: one that neither went on nor was said, with nothing under way
        for PROMISE_QUIET seconds (or under way for longer than PROMISE_WAIT), is said now."""
        from . import widgets as W
        promises = self.__dict__.get("start_promises") or {}
        if not promises:
            timer = self.__dict__.get("promise_timer")
            if timer is not None:
                timer.stop()
            return
        now = time.monotonic()
        for context, promise in list(promises.items()):
            waiting = self.start_under_way(context)
            if waiting and now - promise.since < PROMISE_WAIT:
                promise.quiet_since = None
                continue
            if waiting:
                self.start_not_continued(context, tr("it still waits after {minutes} minutes: {what}",
                                                     minutes=int(PROMISE_WAIT // 60), what=waiting),
                                         [(tr("Start it now"), self.raw_start_of(context))])
                continue
            promise.quiet_since = promise.quiet_since or now
            if now - promise.quiet_since < PROMISE_QUIET:
                continue
            told = W.LAST_WARNING if W.LAST_WARNING and W.LAST_WARNING[0] >= promise.since else None
            if told is not None:
                # (the page said why already - a message, its panel: that is the outcome, in the tab's line too)
                promises.pop(context, None)
                said = " ".join(printable_text(told[2]).split())[:400]
                applog.log("WARNING", "prerequisites", f"{promise.why}: made, not started: {printable(told[1])}: "
                                                       f"{said}")
                self.say_in_tab(promise.view, tr("Not started: {why}", why=said),
                                [(tr("Start it now"), promise.raw)] if callable(promise.raw) else [])
                continue
            self.start_not_continued(context, tr("it stopped before its terminal opened, and nothing said why (a "
                                                 "fault of the app: the log window has each step)."),
                                     [(tr("Start it now"), self.raw_start_of(context))])

    def provide(self, missing, unbuilt, host, key, then, why, context=None, agent=None, yes=()):
        """Make what MISSING ({option: [names]}) lacks on HOST: identities at once (empty: no logins, none of yours);
        image variants of a recipe made, and built with those only defined (UNBUILT) - after one question, in the
        background, the output in the log window; a VPN profile as a Tor profile (nothing to fill in) or on the VPN
        page; MCP servers added from their catalog. Then THEN, once everything is there. YES: what is made without
        its question ("build", "mcp", "vpn": a button of the Board's note said so already)."""
        agent = agent or self.prerequisite_agent()
        argv = self.prerequisite_argv()  # (the folders the start gives its MCP servers: --mcp-mount)
        self.mcp_entries_chosen = {}  # (the catalog chosen for a server in several: for this preparation only)
        self.mcp_builds = {}  # (the servers built from their source, asked: ask_mcp_builds)
        context = context if context is not None else self.prerequisite_context()
        if context not in self.__dict__.get("prerequisite_starts", {}) and self.prerequisite_context() == context:
            self.remember_start(context)  # (provided without a check first: a button, a preset)
        busy = self.__dict__.setdefault("preparing_contexts", set())
        logins = list(missing.get(LOGIN, []))
        if logins:
            # The login first (asked): in a terminal on the start's host, the start going on when it ends with one;
            # or the start without it (said); or not at all. What else is missing is read again afterwards.
            self.provide_login(logins, {k: v for k, v in missing.items() if k != LOGIN}, unbuilt, host, key, then,
                               why, context, agent, yes)
            return
        recipes = set()
        try:
            recipes = set(self.sai.module("images").RECIPES)
        except Exception as _exc:  # noqa: BLE001 - an older sandbox-ai: no recipes known here
            applog.swallowed("prerequisites", "Prerequisites.provide: an older sandbox-ai: no recipes known here", _exc)
        identities = list(missing.get("--identity", []))
        variants = [v for v in missing.get("--image-variant", []) if v in recipes]
        no_recipe = [v for v in missing.get("--image-variant", []) if v not in recipes]
        vpns, servers = list(missing.get("--vpn", [])), list(missing.get("--mcp", []))
        images = list(dict.fromkeys(missing.get("--service", [])))
        # The agent's own image, not built (IMAGE): built first, in the tab Preparing the start (provide_rest).
        agent_builds = self.__dict__.setdefault("agent_builds", {})
        agent_builds[context] = list(dict.fromkeys(missing.get(IMAGE, [])))
        questions = self.fix_questions_mode()
        # The MCP servers' catalogs, and what would be built of one without a signed image yet (its repository,
        # commit and source archive), read BEFORE the question: they are in it - one page of the plan - and not
        # asked about on their own afterwards (mcp_page). Read once per preparation, in the background.
        pages = self.__dict__.setdefault("mcp_page", {})
        if servers and questions is not None and "mcp" not in yes and context not in pages:
            pages[context] = None  # (being read)

            def read_first():
                entries = self.read_mcp_catalog(host)
                pending = [n for n in servers if unpublished_entry(entries, self.mcp_entry_of(n)) is not None]
                return entries, (self.read_build_plans(host, pending, argv, entries, {}, set(), why)
                                 if pending else {})

            def first_read(result, error):
                if not self.still_ours(context):
                    pages.pop(context, None)
                    busy.discard(context)
                    self.drop_waiter(context, why)
                    self.start_not_continued(context, *self.why_not_ours(context))
                    return
                if error is not None:
                    applog.log("WARNING", "prerequisites", f"{why}: the MCP catalogs of {printable(host)} could not "
                                                           f"be read before the question: {applog.error_text(error)}")
                pages[context] = {"entries": result[0], "plans": result[1], "decided": {}} if error is None else \
                    {"entries": None, "plans": {}, "decided": {}}
                self.provide(missing, unbuilt, host, key, then, why, context, agent, yes)
            busy.add(context)
            self.__dict__.setdefault("preparing_stages", {})[context] = (
                time.monotonic(), f"reading the MCP catalogs of {host} for {', '.join(servers)}")
            background(read_first, owner=self, timeout=900, done=first_read,
                       what=f"reading the MCP catalogs of {host} (and what would be built) for {', '.join(servers)}")
            return
        # (taken: the next preparation reads them anew; what the question decided goes on with this one)
        page = pages.pop(context, None) or {"entries": None, "plans": {}, "decided": {}}
        self.__dict__.setdefault("mcp_page_now", {})[context] = page
        # [(what is not made, [(button, function)])]: said, and on the Board each with the button that makes it.
        problems = []

        def again(what, names, *, built=(), fixes=False):
            """The button's function: NAMES of WHAT made now, without asking again (YES; FIXES: the launcher's plan's
            fixes NAMES - its items - done too, unasked)."""
            page = weakref.ref(self)

            def make():
                me = page()
                if me is None:
                    return
                if busy_now(me):  # (a click while it is made already: what runs is said)
                    me.prerequisite_notice(me.still_preparing(), "secondary", status=True, link=True)
                    return
                me.provide({what: list(names)} if what else {}, list(built), host, None, None, "action",
                           me.prerequisite_context(), agent, yes={"build", "mcp", "vpn", *(["fix"] if fixes else [])})
            return make
        def read_again():
            """What a button made is there: the start's needs are read again and the start goes on (THEN)."""
            if then is not None and why == "start":
                self.check_prerequisites(then, why)
            else:
                self.check_prerequisites(None, "action")

        def make_recipes(names):
            """Make it now: each of NAMES as a variant of the start's agent on its host (`images new NAME --from
            AGENT`, the Images page's own call), then read again - it is built with the rest and the start goes on
            (dead-end audit r2, A15: "make it on the Images page (sandbox-ai images new ...)")."""
            def make():
                def work():
                    for name in names:
                        result = self.sai.host_run(host, "images", "new", name, "--from", agent, "--json", timeout=120)
                        if result[0] != 0:
                            return name, result
                    return None, (0, "", "")

                def made(result, error):
                    name, (status, out, err) = result if error is None else ("", (1, "", str(error)))
                    if status != 0:
                        warn(self, tr("Images"), tr("sandbox-ai did not create the variant {name}.",
                                                    name=printable(name)),
                             details=printable_text((err or out).strip()[-3000:]), unlock_host=host)
                        return
                    read_again()
                background(work, owner=self, work=True, timeout=300, done=made,
                           what=f"sandbox-ai images new {', '.join(names)} --from {agent} on {host}")
            return make

        def make_vpn(names, cancelled=None):
            """New VPN profile…: the VPN page's own dialog for the start's host, the name filled in; added, the next
            one, then read again (A15: "make it under Credentials › VPN ..., then start again"). CANCELLED(name):
            what follows a profile that was not made."""
            def make(left=None):
                from . import vpn_page
                left = list(names) if left is None else left
                if not left:
                    return read_again()
                vpn_page.add_profile(self, self.sai, lambda name: make(left[1:]) if name else
                                     cancelled and cancelled(left[0]), host=host,
                                     host_label="" if host == "local" else printable(host), name=left[0])
            return lambda: make()
        if no_recipe:
            problems.append((tr("Image variant {names}: no recipe of that name.", names=", ".join(no_recipe)),
                             [(tr("Make it now"), make_recipes(list(no_recipe))),
                              (tr("Open the Images page"), lambda: self.open_page("images"))]))
        tor_profiles, vpn_page, vpn_new = [], [], []
        # A VPN profile that is not there: a Tor profile of that name offered in the one question with the rest (it
        # needs nothing filled in; named security-relevant); without the question (an older backend), asked here.
        tor_asked = [] if "vpn" in yes or questions is None else list(vpns)
        for name in vpns:
            if name in tor_asked:
                continue
            choice = "tor" if "vpn" in yes else self.ask_vpn_kind(name, host)
            (tor_profiles if choice == "tor" else vpn_new if choice == "new" else vpn_page).append(name)
        if vpn_new:
            # (New VPN profile… in the question itself: its dialog now, then this check again - not one more box with
            # the same button; audit r8 A8-17)
            busy.discard(context)
            self.__dict__.setdefault("preparing_stages", {}).pop(context, None)
            self.prerequisites_done = None
            make_vpn(vpn_new, lambda name: self.prerequisite_notice(tr(
                "Not started: the VPN profile {name} is not on {host}.", name=printable(name),
                host=printable(host)), "notice-warn", status=True))()
            return
        if vpn_page:
            problems.append((tr("VPN profile {names}: it needs its keys or login.", names=", ".join(vpn_page)),
                             [(tr("New VPN profile…"), make_vpn(list(vpn_page))),
                              (tr("Make a Tor profile"), again("--vpn", vpn_page))]))
        to_build = list(dict.fromkeys(unbuilt + variants))
        # What the launcher's own plan lists beyond this check (PLAN): offered with the rest; what sandbox-ai cannot
        # do itself (it needs root, or the security mode does not take it) is said with its command, never run.
        extras = [item for item in missing.get(PLAN, [])]
        for item in extras:
            if item["verdict"] == "offered" and item.get("terminal"):
                # (it asks for a value or a login: the start's own terminal asks it - the start goes on to it)
                self.prerequisite_notice(tr("{missing}: the start asks for it in its terminal ({command}).",
                                            missing=item["missing"], command=item.get("command") or ""), "secondary")
            elif item["verdict"] == "manual" and root_fix.runnable(item):
                # (root's commands, a program's own - podman machine start: run in a terminal tab on the host, where
                # sudo asks; then the start again)
                problems.append((tr("{missing}: Run in a terminal… does it on this computer.",
                                    missing=item["missing"]) if host == LOCAL else
                                 tr("{missing}: Run in a terminal… does it on {host}.", missing=item["missing"],
                                    host=printable(host)),
                                 [root_fix.problem_action(self, self.sai, host, item, then)]))
            elif item["verdict"] != "offered":
                problems.append((tr("{missing}: {why}", missing=item["missing"], why=item.get("why") or tr(
                    "it runs in a terminal")) + (f" ({item['command']})" if item.get("command") and
                                                 item["verdict"] != "refused" else ""), []))
        fixes = [item for item in extras if item["verdict"] == "offered" and not item.get("terminal")
                 and not item.get("options")]
        self.plan_fixes = []
        # A choice between ways to start (the launcher's plan: add an agent beside the lead, or take another worker):
        # asked, and the page that starts changes its options (prerequisite_apply_options) and starts again; where
        # the page cannot, the ways are said.
        changes = [item for item in extras if item["verdict"] == "offered" and item.get("options")]
        if changes:
            applied = self.ask_start_choice(host, changes)
            if applied is None:
                problems.append((tr("{missing}: change the start - {ways}.", missing=changes[0]["missing"], ways=tr(
                    " or ").join(f"{item['title']} ({' '.join(item['options']['add']) or item.get('start', '')})"
                                 for item in changes)), []))
            elif applied and why == "start" and then is not None:
                applog.log("INFO", "prerequisites", f"{why}: the start's options were changed as chosen "
                                                    f"({applied}); it is checked and started again")
                busy.discard(context)
                self.__dict__.setdefault("preparing_stages", {}).pop(context, None)
                self.prerequisites_done = None
                then()
                return
        if questions is not None:
            # One question for everything that is missing (Fix all / Choose… / Cancel), or one per item - as the
            # setting says (Settings > Polling: What a start lacks; sandbox-ai's default fix_questions).
            here, where = host == LOCAL, printable(host)
            rows = [(("agent-image", name), tr("the image of {name} is not built on this machine → built (about 5 "
                                               "minutes, room on the disk)", name=name) if here else
                     tr("the image of {name} is not built on {host} → built (about 5 minutes, room on the disk)",
                        name=name, host=where), False)
                    for name in agent_builds[context] if "build" not in yes]
            rows += [(("tor", name), tr("the VPN profile {name} is not on this machine → made a Tor profile (nothing "
                                        "to fill in; security: the sandbox's connections go through Tor, whose exits "
                                        "see them) - or one of yours, made under Credentials › VPN", name=name)
                      if here else
                      tr("the VPN profile {name} is not on {host} → made a Tor profile (nothing to fill in; security: "
                         "the sandbox's connections go through Tor, whose exits see them) - or one of yours, made "
                         "under Credentials › VPN", name=name, host=where), True)
                     for name in tor_asked]
            rows += [(("build", name), tr("the image variant {name} of {agent} is not built → built{made} (some "
                                         "minutes, room on the disk)", name=name, agent=agent,
                                         made=tr(", made from its recipe first") if name in variants else ""), False)
                    for name in to_build if "build" not in yes]
            # What is built from downloads under a license (the toolchain android-sdk, the service image
            # android-emulator: Google's SDK) is no row of that question: a license is asked on its own, No first,
            # and never accepted by "Fix all" (license_rows, below).
            licensed_images = self.licensed_images(host, images)
            licensed_fixes = [item for item in fixes if item.get("terms")]
            rows += [(("service", name), tr("the service image {name} is not built on this computer → built from "
                                            "sandbox-ai's own Containerfile (a minute or two; like your images it "
                                            "is UNCHECKED)", name=name) if here else
                      tr("the service image {name} is not built on {host} → built from sandbox-ai's own "
                         "Containerfile (a minute or two; like your images it is UNCHECKED)", name=name, host=where),
                      False)
                     for name in images if "build" not in yes and name not in licensed_images]
            # A server whose build asks for license terms (CodeQL's) is no row either: its terms are asked on their
            # own, Cancel the default, never accepted by "Fix all" (below, with the other licenses).
            terms_asked = {name: plan_terms(page["plans"].get(name)) for name in servers if "mcp" not in yes}
            terms_asked = {name: terms for name, terms in terms_asked.items() if terms}
            rows += [mcp_row(name, host, page, self.mcp_entry_of(name)) for name in servers
                     if "mcp" not in yes and name not in terms_asked]
            rows += [(("fix", item["id"]), fix_text(item), bool(item.get("unsigned") or item.get("security")))
                     for item in fixes if item not in licensed_fixes and "fix" not in yes]
            chosen = self.ask_fix_plan(host, rows, questions) if rows else set()
            answered = bool(chosen) or not rows  # (Cancel of that question: nothing more is asked)
            asked = [(("service", name), tr("The service image {name}", name=printable(name)), terms, None)
                     for name, terms in licensed_images.items()] + \
                [(("fix", item["id"]), printable(item["missing"]), None, printable(item.get("security") or ""))
                 for item in licensed_fixes] + \
                [(("mcp", name), tr("The MCP server {name}", name=printable(name)), terms, None)
                 for name, terms in terms_asked.items()]
            for key, what, terms, text in asked:
                rows.append((key, what, True))
                if key[0] == "mcp":  # (its license terms, in one question with what is built)
                    plan = page["plans"][key[1]]
                    accepted = answered and accept_terms(self, printable(key[1]), terms, building=built_from_source(plan, host))
                elif answered:
                    accepted = accept_license(self, what, terms, text)
                else:
                    accepted = False
                if accepted:
                    chosen.add(key)
                applog.log("INFO", "prerequisites", f"a license for {printable(str(key[1]))} on {printable(host)}: "
                                                    f"{'accepted' if key in chosen else 'not accepted'}")
            self.accepted_licenses = {name: terms["option"] for name, terms in licensed_images.items()
                                      if ("service", name) in chosen}
            declined = [key for key, _text, _marked in rows if key not in chosen]
            tor_profiles += [name for name in tor_asked if ("tor", name) in chosen]
            no_tor = [name for kind, name in declined if kind == "tor"]
            if no_tor:
                problems.append((tr("VPN profile {names}: it needs its keys or login.", names=", ".join(no_tor)),
                                 [(tr("New VPN profile…"), make_vpn(list(no_tor))),
                                  (tr("Make a Tor profile"), again("--vpn", no_tor))]))
            no_agent_image = [name for kind, name in declined if kind == "agent-image"]
            if no_agent_image:
                problems.append((tr("The image of {names}: not built (sandbox-ai build NAME).",
                                    names=", ".join(no_agent_image)),
                                 [(tr("Build now"), again(IMAGE, no_agent_image))]))
                agent_builds[context] = [n for n in agent_builds[context] if n not in no_agent_image]
            not_built = [name for kind, name in declined if kind == "build"]
            if not_built:
                problems.append((tr("Image variant {names}: not built (sandbox-ai build --variant NAME).",
                                    names=", ".join(not_built)),
                                 [(tr("Build now"), again("--image-variant", [n for n in not_built if n in variants],
                                                          built=[n for n in not_built if n not in variants]))]))
                to_build = [name for name in to_build if name not in not_built]
            no_image = [name for kind, name in declined if kind == "service"]
            no_license = [name for name in no_image if name in licensed_images and answered]
            if no_license:
                problems.append((tr("Service image {names}: not built - its licence was not accepted (sandbox-ai "
                                    "images build-image NAME --builtin NAME asks for it).",
                                    names=", ".join(no_license)), [(tr("Build now"), again("--service", no_license))]))
            if [name for name in no_image if name not in no_license]:
                problems.append((tr("Service image {names}: not built (sandbox-ai images build-image NAME --builtin "
                                    "NAME).", names=", ".join(n for n in no_image if n not in no_license)),
                                 [(tr("Build now"), again("--service", [n for n in no_image if n not in no_license]))]))
            if no_image:
                images = [name for name in images if name not in no_image]
            # (what the page said of a server to build from its source: decided there - not asked again)
            page["decided"] = {name: ("mcp", name) in chosen for name in servers
                               if isinstance(page["plans"].get(name), dict)}
            not_added = [name for kind, name in declined if kind == "mcp"]
            for name in [n for n in not_added if n in page["decided"]]:  # (to build from its source: declined)
                problems.append((tr("MCP server {name}: not built - its catalog has no signed image of it yet "
                                    "(sandbox-ai mcp add {name} --build builds it from its reviewed source and adds it "
                                    "unsigned, asked first).", name=printable(name)),
                                 [(tr("Add MCP server"), again("--mcp", [name]))]))
            servers = [name for name in servers if name not in page["decided"] or name not in not_added]
            not_added = [name for name in not_added if name not in page["decided"]]
            if not_added:
                problems.append((tr("MCP servers {names}: not added (the MCP page adds them from a catalog).",
                                    names=", ".join(not_added)), [(tr("Add MCP server"), again("--mcp", not_added))]))
                servers = [name for name in servers if name not in not_added]
            for item in fixes:
                if "fix" in yes and not item.get("terms"):  # (its button: Do it now - asked already)
                    chosen.add(("fix", item["id"]))
                elif ("fix", item["id"]) not in chosen and item.get("here"):
                    # (the update of an older host: declined, the start goes on as before - not asked again until
                    # the app ends; the launcher there says what it does not know)
                    self.__dict__.setdefault("updates_declined", set()).add(item["name"])
                    self.prerequisite_notice(tr("{host} keeps its sandbox-ai for now: the start goes on, and the "
                                                "launcher there says what it does not know (Hosts › Update sandbox-ai).",
                                                host=printable(item["name"])), "secondary")
                elif ("fix", item["id"]) not in chosen:  # (declined: its button does it, unasked)
                    problems.append((tr("{missing}: not done ({command}).", missing=item["missing"],
                                        command=item.get("command") or item.get("title") or ""),
                                     [(tr("Do it now"), again(PLAN, [item], fixes=True))]))
            self.plan_fixes = [item for item in fixes if ("fix", item["id"]) in chosen]
            yes = {*yes, "build", "mcp"}  # (asked just now: the questions below are not asked again)
        for name in missing.get(LLM_TUNNEL, []):
            self.llm_tunnel_answers[(host, name)] = self.ask_tunnel(host, name)
        if to_build and "build" not in yes and not confirm(self, tr("Image variant"), tr(
                "This start needs the image variant {names}{made}. Build it now? It takes some minutes and room on "
                "the disk; the output goes to the log window, and the start goes on when it is built.",
                names=", ".join(to_build), made=tr(" (made from its recipe first)") if variants else ""),
                tr("Build")):
            problems.append((tr("Image variant {names}: not built (sandbox-ai build --variant NAME).",
                                names=", ".join(to_build)),
                             [(tr("Build now"), again("--image-variant", variants,
                                                      built=[n for n in to_build if n not in variants]))]))
            to_build = []
        if images and "build" not in yes and not confirm(self, tr("Service image"), tr(
                "This start needs the service image {names}: sandbox-ai's own Containerfile, not built on this "
                "computer yet. Build it now? Its FROM is pulled once and pinned by digest, its RUN steps get no "
                "network; the output goes to the tab Preparing the start, and the start goes on when it is built. "
                "Like your images it is UNCHECKED.", names=", ".join(images)) if host == LOCAL else tr(
                "This start needs the service image {names}: sandbox-ai's own Containerfile, not built on {host} yet. "
                "Build it now? Its FROM is pulled once and pinned by digest, its RUN steps get no network; the output "
                "goes to the tab Preparing the start, and the start goes on when it is built. Like your images it is "
                "UNCHECKED.", names=", ".join(images), host=printable(host)), tr("Build")):
            problems.append((tr("Service image {names}: not built (sandbox-ai images build-image NAME --builtin "
                                "NAME).", names=", ".join(images)),
                             [(tr("Build now"), again("--service", images))]))
            images = []
        # One built from downloads under a license (android-emulator: Google's SDK): the license is asked on its
        # own, whatever was answered before ("Build now" is no acceptance); without a yes it is not built.
        accepted_before = dict(self.__dict__.get("accepted_licenses") or {}) if questions is not None else {}
        for name, terms in self.licensed_images(host, images).items():
            if name in accepted_before:
                continue
            if accept_license(self, tr("The service image {name}", name=printable(name)), terms):
                accepted_before[name] = terms["option"]
            else:
                images = [other for other in images if other != name]
                problems.append((tr("Service image {names}: not built - its licence was not accepted (sandbox-ai "
                                    "images build-image NAME --builtin NAME asks for it).", names=name),
                                 [(tr("Build now"), again("--service", [name]))]))
        self.accepted_licenses = accepted_before
        if servers and "mcp" not in yes and not confirm(self, tr("MCP servers"), tr(
                "This start uses the MCP servers {names}, which are not added on this computer. Add them from their "
                "catalogs now (their images are pulled)?", names=", ".join(servers)) if host == LOCAL else tr(
                "This start uses the MCP servers {names}, which are not added on {host}. Add them from their catalogs "
                "now (their images are pulled)?", names=", ".join(servers), host=printable(host)), tr("Add")):
            problems.append((tr("MCP servers {names}: not added (the MCP page adds them from a catalog).",
                                names=", ".join(servers)), [(tr("Add MCP server"), again("--mcp", servers))]))
            servers = []
        def read_catalog():  # (in the background: the catalogs are read over the network, or on the host)
            return self.read_mcp_catalog(host)
        if servers:
            # A catalog server that must have a folder (exiftool's /work, binwalk's): the start's own (--mcp-mount),
            # else asked for (the start's workspace offered) - read from the catalogs in the background first.
            busy.add(context)

            def catalog_read(entries, error):
                if not self.still_ours(context):
                    applog.log("INFO", "prerequisites", f"{why}: the page shows another start now - the MCP servers "
                                                        f"{', '.join(servers)} are not added for {printable(context)}")
                    busy.discard(context)
                    self.drop_waiter(context, why)
                    self.__dict__.setdefault("preparing_stages", {}).pop(context, None)
                    self.start_not_continued(context, *self.why_not_ours(context))
                    return
                if error is not None:
                    applog.log("WARN", "board", f"the MCP catalogs could not be read for the folders of "
                                                f"{', '.join(servers)}: {error}")
                read = None if error is not None else entries
                # Each server by its catalog entry first: one no catalog there has is not tried (`mcp add` would
                # only refuse it), one in several catalogs (radare2 of mcp and hub) is asked for - `mcp add NAME`
                # refused it as ambiguous (user report 2026-11-19).
                chosen, unknown = self.resolve_mcp_entries(host, servers, read)
                if chosen:
                    self.mcp_entries_chosen = {**self.__dict__.get("mcp_entries_chosen", {}), **chosen}
                left = [n for n in servers if n not in unknown]
                folders, dropped = self.ask_mcp_folders(host, left, argv, read)
                networks, declined = self.ask_mcp_network(host, [n for n in left if n not in dropped], read)
                dropped.update(declined)

                def go_on(builds, refused):
                    """On, with the servers to build from source (BUILDS: {server: build_args}) and those not
                    (REFUSED: {server: why})."""
                    dropped.update(refused)
                    self.mcp_builds = builds
                    self.provide_rest(identities, variants, to_build, tor_profiles,
                                      [n for n in left if n not in dropped], folders,
                                      problems + [(text, [(tr("Add MCP server"), again("--mcp", [name]))])
                                                  for name, text in dropped.items()]
                                      + [(text, [(mcp_missing.label(name), lambda name=name: mcp_missing.from_elsewhere(
                                          self, self.sai, host, name, read_again)),  # (copied here, then on: r5 S10)
                                          (tr("Open the MCP servers page"), lambda: self.open_page("mcp"))])
                                         for name, text in unknown.items()],
                                      host, key, then, why, context, agent, argv, networks, images=images)
                # One its catalog lists without a signed image yet (pending): built from its source on that host,
                # after a question naming the commit and the archive's hash - else said, not tried (user report
                # 2026-11-21: "warum werden die nicht automatisch gebaut oder gefragt ob sie direkt gebaut werden
                # sollen???").
                pending = [n for n in left if n not in dropped and read is not None
                           and unpublished_entry(read, self.mcp_entry_of(n)) is not None]
                if pending:
                    self.ask_mcp_builds(host, pending, argv, read, folders, networks, context, why, go_on)
                    return
                go_on({}, {})
            self.__dict__.setdefault("preparing_stages", {})[context] = (
                time.monotonic(), f"reading the MCP catalogs for the folders of {', '.join(servers)}")
            if page.get("entries") is not None:  # (read for the question already: not again)
                catalog_read(page["entries"], None)
                return
            background(read_catalog, owner=self, timeout=200, done=catalog_read,
                       what=f"reading the MCP catalogs of {host} for the servers {', '.join(servers)}")
            return
        self.provide_rest(identities, variants, to_build, tor_profiles, servers, {}, problems, host, key, then, why,
                          context, agent, argv, images=images)

    # -- what is missing, asked about: once for everything, or each (the setting) --

    def fix_questions_mode(self):
        """"all" (one question for everything that is missing) or "each" (one per item), as sandbox-ai's default
        fix_questions says (Settings > Polling: What a start lacks); None with a backend that has no such default:
        the questions as they were, one per kind."""
        read = getattr(self.sai, "fix_questions", None)
        if not callable(read):
            return None
        try:
            value = read()
        except Exception as _exc:  # noqa: BLE001 - not read: the default
            applog.swallowed("prerequisites", "Prerequisites.fix_questions_mode: not read (all)", _exc)
            value = "all"
        return value if value in ("all", "each") else "all"

    def prerequisite_apply_options(self, add, remove, flags=()):
        """The start's options changed as a chosen way to start says: the options REMOVE taken out (with their
        values), FLAGS (without one), the words ADD added. True when the page did it (its next start has them); False where a page cannot
        change its start from here (the ways are then said, for the human to make the change)."""
        return False

    def licensed_images(self, host, images):
        """{name: terms} of the service images IMAGES (sandbox-ai's own Containerfiles, to be built on HOST) whose
        downloads are under a license (`images templates`: "terms" - android-emulator: Google's SDK): asked about
        on their own before they are built. One whose host did not tell is built as the others: its build then
        refuses without the option, and says so."""
        known = (self.__dict__.get("template_licenses") or {}).get(host) or {}  # (read with the start's check)
        return {name: known[name] for name in images if name in known}

    @property
    def llm_tunnel_answers(self):
        """{(host, server): True|False} the human's answer to the tunnel question of the start now being prepared."""
        return self.__dict__.setdefault("llm_tunnel_answers_", {})

    def read_tunnel_offers(self, host, names):
        """{server: state} of `sandbox-ai llm tunnel NAME HOST --check` for each of NAMES ("possible" when HOST cannot
        reach the shared server and this machine can; "direct", "none" ... otherwise); the offers are kept for the
        question (ask_tunnel)."""
        found = {}
        for name in names:
            offer = self.sai.llm_tunnel_offer(host, name)
            self.__dict__.setdefault("llm_tunnel_offers", {})[(host, name)] = offer
            found[name] = offer.get("state")
        return found

    def ask_tunnel(self, host, name):
        """Whether a tunnel from this machine to the LLM server NAME is opened for this start on HOST: asked on its own,
        No the default (a tunnel opens a way into the host's loopback, which Fix all never does for you)."""
        from .widgets import choose
        offer = self.__dict__.get("llm_tunnel_offers", {}).get((host, name)) or {}
        text = tr("{host} cannot reach the LLM server {name} ({server}), but this machine can. Open a tunnel for this "
                  "start? An SSH connection from this machine to {host} carries it to the server: it is bound to "
                  "127.0.0.1 on {host} only, the sandbox reaches it through --allow-host-port (its firewall and proxy "
                  "still see it), and it ends with the start. Without it, the start cannot use {name}.",
                  host=printable(host), name=printable(name), server=printable(offer.get("server") or "?"))
        answer = choose(self, tr("Tunnel to the LLM server {name}", name=printable(name)), text,
                        [("do", tr("Open the tunnel"))], cancel=tr("No tunnel")) == "do"
        applog.log("INFO", "prerequisites", f"tunnel from this machine to {printable(name)} for the start on "
                                            f"{printable(host)}: {'yes' if answer else 'no'}")
        return answer

    def ask_start_choice(self, host, changes):
        """A choice between ways to start (CHANGES: the launcher's fixes with "options", the answers of one question
        or several): asked, and the chosen way applied to the page's start (prerequisite_apply_options). What was
        applied (its words), "" when nothing had to be asked, None when nothing was chosen or the page could not
        apply it."""
        from .widgets import choose
        applied = []
        for choice in dict.fromkeys(item.get("choice") or item["id"] for item in changes):
            answers = [item for item in changes if (item.get("choice") or item["id"]) == choice]
            text = printable(answers[0]["missing"]) + "\n\n" + "\n".join(
                f"{letter}) {printable(item['title'])}: {printable(' '.join(item['options']['add']) or item.get('start') or '')}"
                + (" - " + tr("security: {text}", text=printable(item["security"])) if item.get("security") else "")
                for letter, item in zip("abcdefgh", answers))
            answer = choose(self, tr("What the start lacks"), text,
                            [(item["id"], printable(item["title"])[:80]) for item in answers])
            chosen = next((item for item in answers if item["id"] == answer), None)
            applog.log("INFO", "prerequisites", f"a way to start on {printable(host)} ({printable(choice)}): "
                                                f"{chosen['id'] if chosen else 'none chosen'}")
            if chosen is None or not apply_way(self, chosen["options"]):
                return None
            applied.append(" ".join(chosen["options"]["add"]) or "-" + " ".join(chosen["options"]["remove"]))
        return ", ".join(applied)

    def ask_fix_plan(self, host, rows, questions):
        """The keys of ROWS ([(key, what is missing and what is done, unsigned or security-relevant)]) the human
        wants done. QUESTIONS "all": everything listed, one question - Fix all, Choose… (each one asked then) or
        Cancel (nothing); "each": one question per row. What is unsigned or security-relevant is asked as a
        question whose default is No when asked on its own (fix_step.ask: the same question everywhere)."""
        from .fix_step import ask
        place = tr("on this machine") if host == LOCAL else tr("on {host}", host=printable(host))
        lead = self.made_lead()  # (asked as the continuation of a preparation that ended well: what it made)
        # (asked by Fix…, where no start waits: said so - it promised a start that never came otherwise)
        text = lead + (tr(
            "This start needs what is not there yet {place}:\n\n{list}\n\nDo it now? Its progress shows in the "
            "notes here and in the tab Preparing the start; the board is checked again when everything is "
            "there. Nothing starts by itself: Start starts it.", place=place, list="{list}")
            if self.__dict__.get("fixing_only") else tr(
            "This start needs what is not there yet {place}:\n\n{list}\n\nDo it now? Its progress shows in the "
            "notes here and in the tab Preparing the start; the start goes on when everything is there.",
            place=place, list="{list}"))
        return ask(self, place, rows, questions, text, lead=lead, confirm=confirm)

    # -- the agent's login on the start's host --

    def prerequisite_session(self):
        """The session's name the start is made under (None: none, or not known): the page's start() notes it."""
        return self.__dict__.get("starting_session") or None

    def logins_skipped(self, host):
        """The agents the human chose to start without a login of on HOST (until the app ends): not asked again."""
        return {agent for where, agent in self.__dict__.get("login_skipped", set()) if where == host}

    def login_terminal(self):
        """run(argv, title, ended) -> bool: a command in a terminal (a tab of the app or a window, as the setting
        says) whose end is told - the window's in_terminal, else the page's own terminal function; None: none."""
        window = self.window() if hasattr(self, "window") else None
        in_terminal = getattr(window, "in_terminal", None) if window is not self else None
        if callable(in_terminal):
            return lambda argv, title, ended: in_terminal(argv, title, ended=ended)
        return None

    def ask_login(self, host, agents):
        """"login" (log in now, in a terminal on HOST), "without" (start without it) or None (Cancel) for the agents
        AGENTS whose login HOST does not have."""
        from .widgets import choose
        names = printable(", ".join(agents))
        place = tr("on this machine") if host == LOCAL else tr("on {host}", host=printable(host))
        text = tr("There is no login for {agents} {place}: the sandbox would start without one, and the agent asks "
                  "for it in its terminal. Log in to {agents} {place} now? `sandbox-ai login` runs in a terminal "
                  "there - a sign-in with a one-time code opens its page in your browser - and the start goes on "
                  "when it ends with a login, kept for every later sandbox of that agent there.", place=place,
                  agents=names)
        return choose(self, tr("Log in to {agents}", agents=names), text,
                      [("login", tr("Log in now")), ("without", tr("Start without a login"))])

    def provide_login(self, agents, missing, unbuilt, host, key, then, why, context, agent, yes=()):
        """The logins of AGENTS, which HOST lacks, before the start: asked (ask_login) - "Log in now" runs `sandbox-ai
        login AGENT` on HOST in a terminal, one agent after the other, and the start's needs are read again when the
        last ended well (the start goes on with a login there); "Start without a login" is remembered for this run
        of the app and said, and the start goes on with what else it needs; Cancel: not started."""
        busy = self.__dict__.setdefault("preparing_contexts", set())
        stages = self.__dict__.setdefault("preparing_stages", {})
        place = tr("on this machine") if host == LOCAL else tr("on {host}", host=printable(host))

        def over():
            busy.discard(context)
            stages.pop(context, None)

        def again(promised=False):
            """The needs read once more (without the logins that are there now, or left out), then THEN. PROMISED:
            after the login's terminal, whose notice said that the start goes on (start_promise)."""
            over()
            self.prerequisites_done = None
            if promised and then is not None:
                self.promise_start(context, tr("the login of {agents}", agents=printable(", ".join(agents))), None,
                                   then, why)
            if not self.still_ours(context):
                self.drop_waiter(context, why)
                if promised and then is not None:
                    self.start_not_continued(context, *self.why_not_ours(context))
                return
            if then is not None and not self.check_prerequisites(then=then, why=why):
                then()
        run = self.login_terminal()
        answer = self.ask_login(host, agents) if why == "start" else None
        if answer == "login" and run is None:
            warn(self, tr("Not started"), tr("No terminal could be opened for the login. Run it yourself, then start "
                                             "again: {command}", command="sandbox-ai login " + printable(agents[0])))
            answer = None
        if answer is None:
            applog.log("INFO", "prerequisites", f"{why}: not started - no login of {', '.join(agents)} on "
                                                f"{printable(host)}, and none was asked for")
            self.prerequisite_notice(tr("Not started: there is no login for {agents} {place}.", place=place,
                                        agents=printable(", ".join(agents))), "notice-warn")
            self.show_missing(tr("Not started: the start needs what is not there yet."), [(
                tr("There is no login for {agents} {place}.", place=place, agents=printable(", ".join(agents))),
                [(tr("Start again"), self.start_again_of(context, then))])])
            over()
            self.drop_waiter(context, why)
            return
        if answer == "without":
            self.__dict__.setdefault("login_skipped", set()).update((host, name) for name in agents)
            applog.log("INFO", "prerequisites", f"{why}: started without a login of {', '.join(agents)} on "
                                                f"{printable(host)} (chosen; not asked again until the app ends)")
            self.prerequisite_notice(tr("Started without a login of {agents} {place}: the agent asks for it in its "
                                        "terminal (Codex: its device sign-in runs there first).",
                                        agents=printable(", ".join(agents)), place=place), "notice-warn", status=True)
            again()
            return
        left = list(agents)

        def next_login():
            name = left.pop(0)
            stages[context] = (time.monotonic(), f"the login of {name} in a terminal on {host}")
            try:
                named = self.prerequisite_named_logins().get(name)
                argv = self.sai.login_argv(host, name, **({"name": named} if named else {}))
            except Exception as exc:  # noqa: BLE001 - said; the start waits
                warn(self, tr("Not started"), printable_text(exc))
                over()
                self.drop_waiter(context, why)
                return
            title = (f"{printable(host)}: " if host != LOCAL else "") + tr("Log in to {agents}", agents=name)
            applog.log("INFO", "prerequisites", f"{why}: the login of {name} on {printable(host)} runs in a terminal; "
                                                "the start goes on when it ends with a login")
            self.prerequisite_notice(tr("Log in to {agent} in its terminal ({place}): the start goes on when it "
                                        "ends with a login.", agent=name, place=place), "secondary", status=True)

            def ended(status):
                applog.log("INFO" if status == 0 else "WARNING", "prerequisites",
                           f"{why}: the login of {name} on {printable(host)} ended with exit status {status}")
                if status != 0:
                    text = tr("The login of {agent} {place} did not end with a login (exit status {status}): not "
                              "started.", agent=name, place=place, status=status)
                    self.prerequisite_notice(text, "notice-warn", toast=True)
                    self.show_missing(tr("Not started: the start needs what is not there yet."), [(text, [
                        (tr("Start again"), self.start_again_of(context, then))])])
                    over()
                    self.drop_waiter(context, why)
                    return
                if left:
                    next_login()
                    return
                self.prerequisites_made(host)
                again(promised=True)
            if not run(argv, title, ended):
                ended(-1)
        busy.add(context)
        next_login()

    def resolve_mcp_entries(self, host, servers, entries):
        """({server: "prefix:name"} chosen, {server: why it is not added}) for SERVERS, by the catalogs of HOST
        ENTRIES (None: not read - nothing is said, `mcp add` has the last word): a server whose catalog entry the
        start names (hub:binwalk) or that one catalog has is added as before; one made of a catalog and its entry
        (hub-radare2) that no catalog has by that name is that entry, added under that name (--as); one in no
        catalog is not tried, and said (the MCP servers page defines one of your own); one in several is asked for - Cancel: not added."""
        from .widgets import choose
        chosen, unknown = {}, {}
        if entries is None:
            return chosen, unknown
        named = {**self.prerequisite_mcp_entries(), **self.__dict__.get("mcp_entries_chosen", {})}
        for server in servers:
            if named.get(server) and catalog_entry(entries, named[server]) is not None:
                continue
            prefixes = catalog_prefixes(entries, named.get(server) or server)
            twin = None if prefixes or named.get(server) else twin_entry(entries, server)
            if twin:  # (no catalog has it by that name, one has its entry: hub-radare2 is hub:radare2, added under it)
                chosen[server] = twin
                applog.log("INFO", "board", f"MCP server {server}: added from {twin} (a catalog's entry under its "
                                            f"own name, --as {server})")
                continue
            if len(prefixes) == 1 or "" in prefixes:  # (one catalog has it, or one that names none: as before)
                continue
            if not prefixes:
                unknown[server] = tr("MCP server {name}: no catalog of {host} has it, so it is not added and the "
                                     "start does not go on.", name=printable(server), host=printable(host))
                applog.log("INFO", "board", f"MCP server {server}: in no catalog of {host}: not added")
                continue
            title = tr("MCP server {name}", name=printable(server))
            answer = choose(self, title, tr(
                "{name} is in several catalogs of {host}: {list}. Which one is added?", name=printable(server),
                host=printable(host), list=", ".join(f"{p}:{server}" for p in prefixes)),
                [(prefix, f"{prefix}:{server}") for prefix in prefixes])
            if answer not in prefixes:
                unknown[server] = tr("MCP server {name}: not added - it is in several catalogs and none was chosen "
                                     "(the MCP servers page adds the one you want).", name=printable(server))
                continue
            chosen[server] = f"{answer}:{server}"
            applog.log("INFO", "board", f"MCP server {server}: added from {answer}:{server} (chosen)")
        return chosen, unknown

    def ask_mcp_folders(self, host, servers, argv, entries):
        """({server: [TARGET=HOST]}, {server: why it is not added}) for the folders the catalog entries of SERVERS
        require (ENTRIES: the catalogs read, None: not read) that the start ARGV does not give them (--mcp-mount):
        each asked for - the start's workspace (when it is a folder of HOST: prerequisite_workspace), another folder
        (chosen; on another host from that host's folders, remote_chooser, starting in the workspace there or its
        HOME - never at a path of this machine; New folder… makes one there), or Cancel (that server is not added,
        and said)."""
        from . import remote_chooser as RC
        from .state import file_dialog, run_dialog
        from .widgets import choose
        folders, dropped = {}, {}
        workspace = self.prerequisite_workspace(host, argv)
        for server in servers:
            entry = self.mcp_entry_of(server)
            required = required_folders(entries, entry) if entries is not None else None
            given = {value.partition("=")[0] for value in start_mounts(argv, server, host)}
            # (0.1.214) A folder with a default where the server is added - /work the start's workspace, any other
            # one of the server's own - is not asked for: `mcp add` without --mount gives it. Asked only where that
            # sandbox-ai has no defaults (an older one: its add would refuse it), or where the start names the folder
            # but gives it none (cleared, a preset's folder not filled in, a sandbox's view of a folder).
            cleared = start_named_targets(argv, server) - given - start_word_targets(argv, server)
            defaults = self.mcp_folder_defaults(host, entries, entry) if required else {}
            for target in [t for t in required or [] if t not in given and t in defaults and t not in cleared]:
                applog.log("INFO", "board", f"MCP server {server}: {target} gets its default folder on "
                                            f"{printable(host)} (" + ("the start's workspace" if defaults[target].get(
                                                "default") == "workspace" else "a folder of its own") + ")")
            for target in [t for t in required or [] if t not in given and (t not in defaults or t in cleared)]:
                title = tr("MCP server {name}", name=printable(server))
                choices = ([("workspace", tr("The start's workspace: {path}", path=printable(workspace)))]
                           if workspace else []) + [("other", tr("Another folder…"))]
                answer = choose(self, title, tr(
                    "The MCP server {name} needs a folder of {host} for {target} in its container (what it works on). "
                    "Which folder does it get?", name=printable(server), host=printable(host),
                    target=printable(target)), choices)
                path = workspace if answer == "workspace" else None
                if answer == "other" and host == LOCAL:
                    chosen = run_dialog(file_dialog(self, title, workspace or "", "folder"))
                    path = chosen[0] if chosen else None
                elif answer == "other":
                    path = RC.choose_folder(self, host, title, "mcp-folder", start=workspace or "") or None
                if not path:
                    dropped[server] = tr("MCP server {name}: not added - it needs a folder for {target} (the MCP page "
                                         "adds it with one).", name=printable(server), target=printable(target))
                    folders.pop(server, None)
                    break
                folders.setdefault(server, []).append(f"{target}={path}")
                applog.log("INFO", "board", f"MCP server {server}: {target} gets the folder {path}")
        return folders, dropped

    def mcp_folder_defaults(self, host, entries, name):
        """{target: {"default": "workspace"|"own", "mode"}} of the folders the catalog entry NAME (of ENTRIES) gets
        by default where HOST's sandbox-ai adds it (mcp_fields.folder_defaults: this machine's MCP module, another
        host's `mcp catalog --json`); {} where it has none (older than 0.1.212) or the entry is not known."""
        from . import mcp_fields as MF
        entry = catalog_entry(entries, name)
        if entry is None:
            return {}
        return MF.folder_defaults(MF.mcp_module(self.sai) if host == LOCAL else None, entry,
                                  "local" if host == LOCAL else host)

    def ask_mcp_builds(self, host, servers, argv, entries, folders, networks, context, why, then):
        """SERVERS (each listed by its catalog of HOST, ENTRIES, without a signed image yet) offered to be built there
        from their source: what would be built read first (`mcp add ... --build-plan` on HOST, in the background:
        the catalog's repository at its exact commit, the source archive's SHA-256), then asked, each on its own - it
        is built and added UNSIGNED. THEN({server: build_args}, {server: why it is not built}). Nothing is built
        without a yes, and a yes builds that commit and archive only (--commit, --source-sha256)."""
        page = (self.__dict__.get("mcp_page_now") or {}).get(context) or {"plans": {}, "decided": {}}

        def read_plans():
            if all(isinstance(page["plans"].get(server), dict) for server in servers):
                return {server: page["plans"][server] for server in servers}  # (read for the question)
            return self.read_build_plans(host, servers, argv, entries, folders, networks, why)

        def asked(plans, error):
            builds, refused = {}, {}
            if self.prerequisite_context() != context:
                applog.log("INFO", "prerequisites", f"{why}: the page shows another start now - not built")
                then({}, {server: tr("MCP server {name}: not built (another start is shown now).",
                                     name=printable(server)) for server in servers})
                return
            for server in servers:
                plan = (plans or {}).get(server, error)
                entry = unpublished_entry(entries, self.mcp_entry_of(server)) or {}
                if not isinstance(plan, dict):
                    refused[server] = tr("MCP server {name}: its catalog has no signed image of it yet, and what "
                                         "would be built from its source on {host} could not be read: {error}",
                                         name=printable(server), host=printable(host),
                                         error=printable_text(plan if plan is not None else "?")[:400])
                    continue
                signed = tr("signed: the entry was reviewed, its image is not published yet") \
                    if entry_signature(entry) == "good" else tr("NOT signed: nobody vouched for the entry")
                terms = plan_terms(plan)
                if server not in page["decided"] and terms:
                    # A license's terms first (CodeQL's): Accept builds it, Cancel nothing - in one question with what
                    # is built; the acceptance is kept once for the user (mcp_terms.py), not asked for each start.
                    yes = accept_terms(self, printable(server), terms, building=built_from_source(plan, host))
                else:
                    yes = None
                yes = yes if yes is not None else page["decided"][server] if server in page["decided"] else ask_first(
                    self, "mcp-build", tr("Build MCP server {name}?", name=printable(server)), tr(
                    "{entry} has no signed image in its catalog yet. Build it {place} from its reviewed source and "
                    "add it UNSIGNED?\n\nSource: {repository}, commit {commit}, {path}\nSource archive SHA-256: "
                    "{sha256}\nCatalog: {catalog} ({signed})\n\nPodman builds it as the catalog's CI does (base images "
                    "pinned by digest) and its smoke test checks it with sandbox-ai's own run line; that takes "
                    "minutes, its output goes to the tab Preparing the start. Built here, not signed: nobody signed "
                    "this image, and it is shown so wherever it appears.", entry=plan["entry"],
                    place=tr("on this machine") if host == LOCAL else tr("on {host}", host=printable(host)),
                    repository=plan["repository"], commit=plan["commit"], path=plan["path"],
                    sha256=plan["archive_sha256"], catalog=plan["catalog_label"], signed=signed), tr("Build"))
                applog.log("INFO", "prerequisites", f"{why}: build {server} on {printable(host)} from "
                           f"{plan['repository']} at {plan['commit']} (archive {plan['archive_sha256']}): "
                           + ("yes" if yes else "no"))
                if yes:
                    builds[server] = build_args(plan, entry)
                else:
                    refused[server] = tr("MCP server {name}: not built - its catalog has no signed image of it yet "
                                         "(sandbox-ai mcp add {name} --build builds it from its reviewed source and "
                                         "adds it unsigned, asked first).", name=printable(server))
            then(builds, refused)
        self.__dict__.setdefault("preparing_stages", {})[context] = (
            time.monotonic(), f"reading what building {', '.join(servers)} on {host} would build")
        background(read_plans, owner=self, timeout=900, done=asked,
                   what=f"reading what building the MCP servers {', '.join(servers)} on {host} would build")

    def read_mcp_catalog(self, host):
        """The MCP catalogs' entries as HOST reads them (this machine's, or `mcp catalog --json` there)."""
        if host == LOCAL:
            return self.sai.mcp_catalog()[0]
        data = self.sai.host_json(host, "mcp", "catalog", "--json", timeout=150)
        return data.get("entries", []) if isinstance(data, dict) else []

    def read_build_plans(self, host, servers, argv, entries, folders, networks, why):
        """{server: build plan (checked_plan) or the ValueError why none} of SERVERS, which their catalogs of HOST
        list without a signed image yet: `mcp add ... --build-plan` there - what would be built (the catalog's
        repository at its exact commit, the source archive's SHA-256), nothing built."""
        named = {**self.prerequisite_mcp_entries(), **self.__dict__.get("mcp_entries_chosen", {})}
        plans = {}
        for server in servers:
            entry = unpublished_entry(entries, self.mcp_entry_of(server)) or {}
            args = build_plan_args(mcp_add_args(argv, server, folders.get(server, ()), named.get(server),
                                                server in networks, host), entry)
            status, out, err = self.sai.host_run(host, *args, timeout=600)
            applog.log("INFO" if status == 0 else "WARNING", "prerequisites",
                       f"{why}: what building {server} on {printable(host)} would build: exit {status}"
                       + ("" if status == 0 else ": " + applog.redact((err or out or "").strip()[-2000:])))
            if status != 0:
                plans[server] = ValueError(said_fix.ending(err or out, f"exit status {status}"))
                continue
            try:
                plans[server] = checked_plan(out)
            except ValueError as exc:
                plans[server] = exc
        return plans

    def ask_mcp_network(self, host, servers, entries):
        """({servers added with the outside network}, {server: why it is not added}) for SERVERS: nothing is asked
        any more. A server whose catalog entry (of ENTRIES, None: not read) lists the hosts it needs is added with
        exactly those (`mcp add`'s default for such an entry: network allowlist, held in its namespace) - before,
        sandbox-ai could not limit it to them and the Board asked whether to give it the whole outside network."""
        for server in servers:
            hosts = needed_hosts(entries, self.mcp_entry_of(server)) if entries is not None else []
            if hosts:
                applog.log("INFO", "board", f"MCP server {server}: added with only the hosts its catalog entry "
                                            f"needs ({', '.join(hosts)})")
        return set(), {}

    def provide_rest(self, identities, variants, to_build, tor_profiles, servers, folders, problems, host, key, then,
                     why, context, agent, argv, networks=(), images=()):
        """provide(), once the MCP servers' folders are known (FOLDERS: {server: [TARGET=HOST]}). PROBLEMS: [(what
        is not made, [(button, function)])]. NETWORKS: the servers added with the outside network (a yes to it).
        IMAGES: the services' images of sandbox-ai's own Containerfiles to build (images build-image --builtin)."""
        images = list(images)
        accepted = dict(self.__dict__.get("accepted_licenses") or {})  # {service image: the option of its license}
        self.accepted_licenses = {}
        # The agent's own image, not built and asked for (provide: agent_builds): built first.
        agent_images = list(self.__dict__.get("agent_builds", {}).pop(context, None) or [])
        # The fixes of the launcher's own plan that were asked for (provide: plan_fixes): each its commands on HOST.
        fixes = list(self.__dict__.get("plan_fixes") or [])
        self.plan_fixes = []
        busy = self.__dict__.setdefault("preparing_contexts", set())
        problems = [p if isinstance(p, tuple) else (p, []) for p in problems]
        stages = self.__dict__.setdefault("preparing_stages", {})
        if problems and why == "start":
            warn(self, tr("Not started"), self.made_lead() + "\n".join(text for text, _ in problems))
            self.show_missing(tr("Not started: the start needs what is not there yet."), problems)
            if not (identities or variants or to_build or tor_profiles or servers or images or fixes or agent_images):
                applog.log("INFO", "prerequisites", f"{why}: not started, nothing can be made for it here")
                busy.discard(context)
                self.drop_waiter(context, why)
                stages.pop(context, None)
                return
            then = None  # what can be made is made; the start waits for the rest
            applog.log("INFO", "prerequisites", f"{why}: what can be made is made; the start itself waits for the rest")
        elif problems and why == "preset" and then is not None:
            # A preset's part declined (a build, an MCP server): what can be made is made, the start does not go on by
            # itself (it would lack that part) - said, each with its button, and Start anyway (the page's Start, which
            # asks about what is missing again).
            warn(self, tr("Preparing the start"), "\n".join(text for text, _ in problems))
            held, then = then, None
            problems = [*problems, (tr("Not started by itself."), [(tr("Start anyway"), lambda: held())])]
            self.show_missing(tr("Not started: the start needs what is not there yet."), problems)
            applog.log("INFO", "prerequisites", f"{why}: a part was declined; what can be made is made, the start "
                                                "waits for Start anyway")
        elif problems:
            warn(self, tr("Preparing the start"), "\n".join(text for text, _ in problems))
            self.show_missing(tr("Not made for the start:"), problems)
        busy.add(context)
        fix_steps = [(f"{item['title']}: {command_text}", item, tuple(command[1:]))
                     for item in fixes for command in item["commands"]
                     for command_text in [" ".join(command)]]
        # (what is done on THIS machine - the update of an older host, sandbox-ai hosts update HOST: here, first)
        local_steps = [step for step in fix_steps if step[1].get("here")]
        fix_steps = [step for step in fix_steps if not step[1].get("here")]
        steps = [*(label for label, _item, _args in local_steps),
                 *(tr("the image of {name} (built: about 5 minutes)", name=n) for n in agent_images),
                 *(label for label, _item, _args in fix_steps),
                 *(tr("identity {name}", name=n) for n in identities),
                 *(tr("image variant {name} (made and built: some minutes)", name=n) for n in to_build),
                 *(tr("image variant {name}", name=n) for n in variants if n not in to_build),
                 *(tr("Tor profile {name}", name=n) for n in tor_profiles),
                 *(tr("MCP server {name}", name=n) + (tr(" (built from its source: minutes)")
                                                       if n in (self.__dict__.get("mcp_builds") or {}) else "")
                   for n in servers),
                 *(tr("service image {name} (built: a minute or two)", name=n) for n in images)]
        if not steps:  # nothing to make here (each part said above why): no "Preparing: ." whose end never came
            busy.discard(context)
            stages.pop(context, None)
            if not problems and then is not None and why in ("start", "preset") and \
                    self.prerequisite_context() == context:
                # (only what the start goes on without was declined - an older host's update: it goes on as before)
                applog.log("INFO", "prerequisites", f"{why}: nothing is made (declined); the start goes on")
                self.prerequisites_done = key
                try:
                    then()
                finally:
                    if getattr(self, "prerequisites_done", None) == key:
                        self.prerequisites_done = None
                return
            applog.log("INFO", "prerequisites", f"{why}: nothing is made (each part declined or not possible)")
            self.drop_waiter(context, why)
            return
        # (a preset's hub:binwalk: never `mcp add binwalk`, in two catalogs; one chosen of several: resolve_mcp_entries)
        entries = {**self.prerequisite_mcp_entries(), **self.__dict__.get("mcp_entries_chosen", {})}
        builds = dict(self.__dict__.get("mcp_builds") or {})  # (asked: ask_mcp_builds)
        self.mcp_builds = {}
        stages[context] = (time.monotonic(), "making " + ", ".join(steps))
        applog.log("INFO", "prerequisites", f"{why} on {printable(host)}: making " + printable(", ".join(steps)))
        self.prerequisite_notice(tr("Preparing what the start needs: {list}.", list=printable(", ".join(steps))) + " "
                                 + done_said(), "secondary", toast=True)
        # The builds and MCP servers (minutes) in a terminal tab, seen as they go; the rest (seconds) here.
        # (the launcher's fixes first: the agent's image before what is added or built for it)
        # (the titles are the terminal tab's lines - "agent-sandbox: preparing the start (16/42): adding the MCP server
        # exec (its image is pulled)…" - which are sandbox-ai's own English, whatever language the app speaks, so they
        # are plain English here and no tr(): live 0.2.81 mixed them, "der MCP-Server exec wird hinzugefügt" in an
        # English frame. The page's own words for each step are the Preparing panel's.)
        slow = [("image", name, f"building the image of {name}", ("build", name)) for name in agent_images] + \
            [("fix", label, label, args) for label, _item, args in fix_steps] + \
            [("build", name, f"building the image variant {name}",
              ("build", "--variant", self.variant_target(name, agent))) for name in to_build] + \
            [("mcp", name, f"building the MCP server {name} from its source (unsigned; minutes)" if name in builds
              else f"adding the MCP server {name} (its image is pulled)",
              mcp_add_args(argv, name, folders.get(name, ()), entries.get(name), name in networks,
                           host, builds.get(name, ())))
             for name in servers] + \
            [("service", name, f"building the service image {name} (sandbox-ai's own Containerfile)",
              # (--accept-...: only for one whose license was asked and accepted in this preparation)
              ("images", "build-image", name, "--builtin", name,
               *([accepted[name]] if accepted.get(name) else []))) for name in images]
        in_tab = self.prerequisite_terminal() if slow else None
        here = fix_steps  # (made here, in the background, where no terminal tab runs them)
        if in_tab is not None:
            to_build, servers, images, here, agent_images = [], [], [], [], []
        if agent_images or any(kind == "image" for kind, *_rest in slow):  # (built once per preparation)
            self.__dict__.setdefault("images_attempted", {}).setdefault(context, set()).update(
                name for kind, name, *_rest in slow if kind == "image")
        if fixes:  # (a fix that ran and is missing still is not offered again in this preparation)
            self.__dict__.setdefault("plan_attempted", {}).setdefault(context, set()).update(
                item["id"] for item in fixes)
        # What is made, in the order it is made (work() here, then the tab): the Board's progress and its line.
        order = [*(("fix", label) for label, _item, _args in local_steps), *(("image", n) for n in agent_images),
                 *(("fix", label) for label, _item, _args in here),
                 *(("identity", n) for n in identities), *(("recipe", n) for n in variants),
                 *(("build", n) for n in to_build), *(("vpn", n) for n in tor_profiles),
                 *(("mcp", n) for n in servers), *(("service", n) for n in images)]
        tab = [(kind, name) for kind, name, _, _ in slow] if in_tab is not None else []
        preparation = P.Preparation([P.Item(kind, name) for kind, name in order] +
                                    [P.Item(kind, name, in_tab=True) for kind, name in tab])
        index_of = {(item.kind, item.name): i for i, item in enumerate(preparation.items) if not item.in_tab}
        self.track(preparation, problems)

        def work():
            def run(*args, timeout=600, where=None):
                began = time.monotonic()
                status, out, err = self.sai.host_run(where or host, *args, timeout=timeout)
                text = (out + err).strip()
                applog.log("INFO" if status == 0 else "ERROR", "board", f"sandbox-ai {applog.argv_text(args)} on "
                           f"{printable(host)}: exit {status} after {applog.seconds(time.monotonic() - began)}\n"
                           + applog.redact(text[-20000:]))
                return status, text

            def step(kind, name, *args, timeout, where=None):
                """One item made here (from this thread: the page's timer shows how far)."""
                index = index_of.get((kind, name))
                if index is not None and preparation.items[index].state == "waiting":
                    preparation.start(index)
                status, text = run(*args, timeout=timeout, where=where)
                if index is not None:
                    if text:
                        preparation.line(index, text.splitlines()[-1])
                    preparation.finish(index, status == 0, status)
                return status, text
            said = []
            for label, _item, args in local_steps:  # (on this machine: an older host's update)
                said.append(("fix", label, *step("fix", label, *args, timeout=1800, where=LOCAL)))
            if any(status != 0 for _kind, _name, status, _text in said):
                # (an update that failed: nothing else is tried on that host - each said as not tried, never left
                # "waiting"; the tab's are added by quick_done)
                kinds = {"recipe": "variant"}
                return said + [(kinds.get(kind, kind), name, -1, tr("not tried: an earlier step failed"))
                               for kind, name in order[len(local_steps):]]
            for name in agent_images:  # (no terminal tab: built here, its output in the log)
                said.append(("image", name, *step("image", name, "build", name, timeout=3600)))
            for label, _item, args in here:
                if any(kind == "fix" and status != 0 for kind, _n, status, _t in said):
                    said.append(("fix", label, -1, tr("not tried: an earlier step failed")))
                    continue
                said.append(("fix", label, *step("fix", label, *args, timeout=7200)))
            for name in identities:
                said.append(("identity", name, *step("identity", name, "identities", "add",
                                                     "--description=made for a start (no logins)", "--",
                                                     name, timeout=60)))
            for name in variants:
                said.append(("variant", name, *step("recipe", name, "images", "recipe", name, "--from", agent,
                                                    timeout=120)))
            for name in to_build:
                if any(kind == "variant" and n == name and status != 0 for kind, n, status, _ in said):
                    continue
                said.append(("build", name, *step("build", name, "build", "--variant",
                                                  self.variant_target(name, agent), timeout=3600)))
            for name in tor_profiles:
                index = index_of.get(("vpn", name))
                if index is not None:
                    preparation.start(index)
                status, text = run("vpn", "add", name, "--tor", "--socks", timeout=120)
                if status != 0 and "build tor" in text:  # the Tor VPN's image first, then the profile again
                    if index is not None:
                        preparation.items[index].detail = tr("building the Tor VPN's image first")
                    said.append(("build", "tor (VPN)", *run("build", "tor", timeout=3600)))
                    status, text = run("vpn", "add", name, "--tor", "--socks", timeout=120)
                if index is not None:
                    preparation.finish(index, status == 0, status)
                said.append(("vpn", name, status, text))
            for name in servers:
                said.append(("mcp", name, *step("mcp", name, *mcp_add_args(argv, name, folders.get(name, ()),
                                                                           entries.get(name), name in networks, host,
                                                                           builds.get(name, ())),
                                                timeout=7200 if name in builds else 900)))
            for name in images:
                said.append(("service", name, *step("service", name, "images", "build-image", name, "--builtin", name,
                                                    timeout=3600)))
            return said

        def quick_done(said, error):
            """The quick part made: the slow one in its terminal tab (made() at its end), or the end now. A quick step
            that failed stops nothing else (an identity, a Tor profile: the MCP servers are added all the same); only
            a failed update of an older host holds back what is made there - said as not tried."""
            locals_ = {label for label, _item, _args in local_steps}
            update_failed = any(kind == "fix" and name in locals_ and status != 0 for kind, name, status, _ in said)
            asking = [(label, item) for label, item, _args in local_steps if error is None and any(
                kind == "fix" and name == label and status != 0 and SUDO_IN_TERMINAL.search(text or "")
                for kind, name, status, text in said)]
            if asking:
                # Sudo on the older host wants its password (hosts update with sudo): its update in a terminal tab,
                # where sudo asks; ended well, made() reads the plan again and the start goes on.
                label, item = asking[0]

                def updated_in_tab(status):
                    if status == 0:
                        made([("fix", label, 0, "")], None)
                    else:
                        made(said, None)
                if self.update_in_tab(item["name"], updated_in_tab):
                    stages[context] = (time.monotonic(), f"the update of {item['name']} in a terminal tab")
                    return
            if error is not None or in_tab is None or update_failed:
                if error is None and in_tab is not None:
                    said = said + [(kind, name, -1, tr("not tried: an earlier step failed"))
                                   for kind, name, _, _ in slow]
                made(said, error)
                return
            failed_before = any(status != 0 for _, _, status, _ in said)
            steps_ = [[title, self.sai.command(*args) if host == LOCAL else self.sai.host_terminal(host, *args)]
                      for _, _, title, args in slow]
            # Its last line says what comes next: the start in a tab of its own, or - prepared for a preset or a
            # button, no start waiting - that nothing starts by itself (it said "the start goes on" either way).
            # (what it promises holds: the start goes on, or the line above this tab says why not - start_promise)
            argv = self.chain_argv(preparation, steps_, end=tr("an earlier step failed: nothing starts by itself; "
                                                               "the Board says what failed")
                                   if failed_before else
                                   tr("the start goes on in a tab of its own; if it cannot, the line above says why")
                                   if then is not None else
                                   tr("nothing starts by itself: Start starts it (a Start pressed meanwhile goes on "
                                      "now, in a tab of its own)"))
            tab = {"view": None}  # (the tab, once the window opened it: its line says how the start went on)

            def ended(status, view=None):
                tab["view"] = view
                applog.log("INFO" if status == 0 else "ERROR", "prerequisites", f"{why}: the terminal tab Preparing "
                           f"the start ended with exit status {status}: " + ", ".join(t for _, _, t, _ in slow))
                text = "" if status == 0 else tr("see the terminal tab Preparing the start (exit status {status})",
                                                 status=status)
                # The tab goes on past a failure (each step on its own): by its status file, a step done is made, a
                # failed one failed, one never begun (the tab closed early) said as not tried.
                preparation.read()
                items = {(item.kind, item.name): item for item in preparation.items if item.in_tab}
                stopped = status != 0 and any(item.state == "failed" for item in items.values())
                results = []
                for kind, name, _, _ in slow:
                    item = items.get((kind, name))
                    if status == 0 or (item is not None and item.state == "done"):
                        results.append((kind, name, 0, ""))
                    elif stopped and item is not None and item.state == "waiting":
                        results.append((kind, name, -1, tr("not tried: an earlier step failed")))
                    else:  # (a failed step: its own last line says why - not only that the tab is to be read)
                        why_not = printable(item.detail) if item is not None and item.state == "failed" \
                            and item.detail else ""
                        results.append((kind, name, status, why_not or text))
                made(said + results, None, view)
            stages[context] = (time.monotonic(), "in the terminal tab Preparing the start: "
                               + ", ".join(t for _, _, t, _ in slow))
            applog.log("INFO", "prerequisites", f"{why}: the slow part runs in the terminal tab Preparing the start: "
                       + ", ".join(t for _, _, t, _ in slow))
            from .session_start import StartTab  # (the window notes its tab: the line above it says the outcome)
            if not in_tab(argv, tr("Preparing the start"), ended=StartTab(ended)):
                applog.log("WARNING", "prerequisites", f"{why}: the terminal tab Preparing the start did not open")
                ended(-1)

        def made(said, error, view=None):
            busy.discard(context)
            # A Start pressed meanwhile (check_prerequisites kept it): it goes on with this preparation's end.
            waiter = self.__dict__.get("preparing_waiters", {}).pop(context, None)
            nonlocal then
            if waiter is not None and (then is None or getattr(then, "preset", False)):
                then = waiter  # (a Start pressed meanwhile: as it was pressed - in the app or a window, its session)
                applog.log("INFO", "prerequisites", f"{why}: a start waits for this preparation: it goes on when "
                                                    "everything is made, not when something failed")
            items = {("variant" if item.kind == "recipe" else item.kind, item.name): index
                     for index, item in enumerate(preparation.items)}
            for kind, name, status, _text in said:  # (each item as it ended: done, failed or not tried)
                index = items.get((kind, name))
                if index is None or preparation.items[index].state in ("done", "failed", "skipped"):
                    continue
                if status == -1 and preparation.items[index].state == "waiting":
                    preparation.not_tried(index)
                else:
                    preparation.finish(index, status == 0, status)
            self.untrack(preparation, error is None and all(status == 0 for _, _, status, _ in said))
            stages.pop(context, None)
            applog.log("INFO" if error is None and all(s == 0 for _, _, s, _ in said) else "WARNING", "prerequisites",
                       f"{why}: preparing ended" + (f" with an error: {applog.error_text(error)}" if error is not None
                                                    else ": " + "; ".join(f"{kind} {name}: exit {status}"
                                                                          for kind, name, status, _ in said)))
            if error is not None:  # (the end told as promised, as for a part that failed)
                self.prerequisite_notice(tr("Not everything could be made for the start."), "notice-error", toast=True)
                warn(self, tr("Preparing the start"), printable_text(error))
                return
            words = {"identity": tr("identity"), "variant": tr("image variant"), "build": tr("built"),
                     "vpn": tr("Tor profile"), "mcp": tr("MCP server"), "service": tr("service image"),
                     "fix": tr("done"), "image": tr("image of")}
            ok = [f"{words[kind]} {name}" for kind, name, status, _ in said if status == 0]
            if ok:
                self.prerequisites_made(host)  # (the page's lists of that host read again: the Board's MCP servers)
            failed = [f"{words[kind]} {name}: {printable_text(said_fix.ending(text))[-600:]}"
                      for kind, name, status, text in said if status != 0]
            if ok:
                self.prerequisite_notice(tr("Made for the start: {list}.", list=printable(", ".join(ok))), "notice-ok",
                                         toast=not failed)
            if failed:
                self.prerequisite_notice(tr("Not everything could be made for the start."), "notice-error", toast=True)
                def again():  # (the secrets were locked: unlocked right in the message, then what is left is made)
                    # The page's own start (THEN's raw: it reads the board as it is now), never THEN itself, which is
                    # bound to the board that failed: changed meanwhile, it said "its options were changed" and
                    # started nothing - the human's Try again is for the start shown now.
                    start = getattr(then, "raw", then)
                    if not self.check_prerequisites(then=start, why=why) and start is not None:
                        start()
                locked_here = any(status != 0 and unlock_offer.locked(text) for _kind, _name, status, text in said)
                warn(self, tr("Preparing the start"), tr("Not everything could be made (the log window has the output):") +
                     "\n" + "\n".join(failed), unlock=again if locked_here else None)

                def retry():  # (what failed made again - a pull that broke off -; then the start goes on as promised)
                    applog.log("INFO", "prerequisites", f"{why}: what failed is tried again (Try again)")
                    again()
                # What failed, each with Try again, on the page's panel (not only in a message that is gone once read).
                self.show_missing(tr("Not made for the start:"), [(line, [(tr("Try again"), retry)]) for line in failed],
                                  "notice-error")
                return
            self.prerequisites_done = None  # read again: what was made is there now
            if then is None:  # (prepared for a preset or a button: nothing starts by itself - the tab said so)
                applog.log("INFO", "prerequisites", f"{why}: made; no start waits for it (Start starts it)")
                return
            # The tab said that the start goes on: it does, or the human is told why not (start_promise).
            # (what was made, short: a fix of the launcher's plan by its command - "sandbox-ai toolchain add go")
            made_words = [(name.rpartition(": ")[2] or name) if kind == "fix" else f"{words[kind]} {name}"
                          for kind, name, status, _ in said if status == 0]
            self.promise_start(context, ", ".join(made_words), view, then, why)
            if not self.still_ours(context):
                # Another board, project or host shown now, or this board's options edited meanwhile: not started by
                # itself - that would start what was not asked for. Said, with what helps.
                self.start_not_continued(context, *self.why_not_ours(context))
                return
            if self.prerequisite_context() != context:
                applog.log("INFO", "prerequisites", f"{why}: made; the page made its board anew meanwhile (a part "
                                                    "moved, an Undo), its start is the same: it goes on")
            # (a board edited meanwhile to need nothing any more starts at once)
            if not self.check_prerequisites(then=then, why=why):
                then()
        background(work, owner=self, work=True, timeout=4 * 3600, done=quick_done,
                   what=f"preparing the start on {host}: " + ", ".join(steps))

    # -- what the check found, and what is prepared now (user report 2026-11-14) --

    PREREQUISITE_LOG = "start"  # where the check's results are logged (the Board's: "board")

    def prerequisite_report(self, host, agent, key, needs, have, missing, unbuilt):
        """Each check's result in plain words at INFO, once per change: what the start NEEDS on HOST, what is there,
        what is missing (MISSING, UNBUILT), what could not be read (asked again at the next start)."""
        wanted, there, lacking, unknown = [], [], [], []
        # (the launcher's own plan: what it says is missing beyond this check's own needs, in a sentence of its own)
        also = [item.get("missing") or item.get("id") or "?" for item in missing.get(PLAN, [])]
        for option, names in needs.items():
            if option == PLAN:
                continue
            for name in names:
                word = need_word(option, name, agent)
                wanted.append(word)
                if have.get(option) is None:
                    unknown.append(word)
                elif name in missing.get(option, []):
                    lacking.append(word)
                elif option == "--image-variant" and name in unbuilt:
                    lacking.append(tr("{thing} (not built)", thing=word))
                else:
                    there.append(word)
        here = host == LOCAL
        text = (tr("The start needs on this computer: {list}.", list=", ".join(wanted)) if here else
                tr("The start needs on {host}: {list}.", host=printable(host), list=", ".join(wanted))) if wanted else \
            tr("The start was checked on this computer.") if here else \
            tr("The start was checked on {host}.", host=printable(host))
        if there:
            text += " " + tr("Present: {list}.", list=", ".join(there))
        if lacking:
            text += " " + tr("Missing: {list}.", list=", ".join(lacking))
        if unknown:
            text += " " + tr("Not answered (read again at the next start): {list}.", list=", ".join(unknown))
        if also:
            text += " " + (tr("sandbox-ai also says: {list}.", list="; ".join(also)) if here else
                           tr("sandbox-ai there also says: {list}.", list="; ".join(also)))
        self.__dict__.setdefault("prerequisite_lacking", {})[key] = lacking + also or unknown
        text = printable(text)
        if text != self.__dict__.get("prerequisite_said"):
            self.prerequisite_said = text
            applog.log("INFO", self.PREREQUISITE_LOG, text)

    def nothing_made(self):
        """True while the start goes on from a check that found everything there (or could not read it: the launcher
        checks it) - nothing was made for it, so the launcher's verdict before is not out of date (user 2026-12-15,
        0.2.81: a start whose fix plan could not be read for locked secrets was checked again, read again, checked
        again ... without end). False after something was made: the launcher's refusal is then checked again."""
        return getattr(self, "prerequisites_done", None) is not None

    def prerequisite_loop(self, key, needs):
        """True (and said, as an error the Board shows) when the check of KEY came back LOOP_LIMIT times within
        LOOP_SECONDS: a loop, whatever its cause - nothing is read or started then, until the checks are older."""
        now = time.monotonic()
        checks = self.__dict__.setdefault("prerequisite_checks", {})
        recent = [at for at in checks.get(key, []) if now - at < LOOP_SECONDS]
        if len(recent) < LOOP_LIMIT:
            checks[key] = recent + [now]
            return False
        checks[key] = recent
        agent = self.prerequisite_agent()
        items = self.__dict__.get("prerequisite_lacking", {}).get(key) or \
            [need_word(option, name, agent) for option, names in needs.items() for name in names]
        text = tr("The check of what the start needs came back {count} times within {seconds} s and is stopped (a "
                  "loop, a fault of the app): {list}. Nothing is started; press Start again in a moment - the log "
                  "has each check.", count=len(recent), seconds=int(LOOP_SECONDS), list=printable(", ".join(items)))
        self.prerequisite_notice(text, "notice-error")
        self.show_missing(text, [], role="notice-error")
        return True

    def still_preparing(self):
        """What a Start pressed while the start is prepared is told: what runs now, how far, what comes next."""
        preparation = self.__dict__.get("preparation")
        if preparation and not preparation.finished():
            preparation.read()
            return preparation.summary(still=True) + tr(". The start goes on when it is done.")
        reading = self.__dict__.get("prerequisite_reading")
        if reading:
            host, needs = reading
            agent = self.prerequisite_agent()
            return tr("Still checking on {host} what the start needs: {list}.", host=printable(host), list=printable(
                ", ".join(need_word(option, name, agent) for option, names in needs.items() for name in names)))
        return tr("Still preparing what the start needs: a question about it is open, or the MCP catalogs are "
                  "read for the folders of its MCP servers.")

    def chain_argv(self, preparation, steps, end=None):
        """The terminal tab's command for STEPS ([[title, argv]]): CHAIN, writing its status to a file of a private
        folder that PREPARATION reads (none when no folder can be made: it runs all the same). END: what its last line
        says comes next (default: the start goes on)."""
        argv = [sys.executable, "-I", "-c", CHAIN, *([f"--end={printable(end)}"] if end else []), json.dumps(steps)]
        try:
            folder = tempfile.mkdtemp(prefix="sandbox-ai-app-preparing.")
        except OSError:
            return argv
        preparation.status = os.path.join(folder, "status.json")
        preparation.tab_argv = argv = P.chain_status_argv(argv, preparation.status)
        return argv

    def track(self, preparation, problems=()):
        """PREPARATION is what the start's preparation does from now on: shown (the Board's panel) and logged once per
        item, read again twice a second. PROBLEMS: what is not made (shown again once it is done)."""
        self.preparation, self.last_preparation = preparation, preparation
        self.preparing_logged, self.preparing_problems = None, list(problems)
        timer = self.__dict__.get("preparing_timer")
        if timer is None:
            from PySide6.QtCore import QTimer
            timer = self.preparing_timer = QTimer(self)
            timer.setInterval(500)
            timer.timeout.connect(self.preparing_tick)
        timer.start()
        self.preparing_refresh(shown=True)

    def untrack(self, preparation, ok):
        """PREPARATION is over (OK: everything made): its last state shown (a failure stays, its line opens where it
        ran), its status file removed."""
        preparation.read()
        for index, item in enumerate(preparation.items):
            if ok and item.state != "done":
                preparation.finish(index, True, 0)
            elif not ok and item.state == "running":
                preparation.finish(index, False)
        if not ok and preparation.failed() is None:  # (the tab ended before its first step said anything)
            waiting = next((i for i, item in enumerate(preparation.items) if item.state == "waiting"), None)
            if waiting is not None:
                preparation.finish(waiting, False)
        if not ok:  # (what never began after a failure: not tried - never "waiting" for good)
            for index, item in enumerate(preparation.items):
                if item.state == "waiting":
                    preparation.not_tried(index)
        if preparation.status:
            shutil.rmtree(os.path.dirname(preparation.status), ignore_errors=True)
            preparation.status = None
        if self.__dict__.get("preparation") is preparation:
            self.preparation = None
            timer = self.__dict__.get("preparing_timer")
            if timer is not None:
                timer.stop()
        panel = getattr(self, "preparing_panel", None)
        if not ok:
            self.prerequisite_notice(preparation.summary(timed=False), "notice-error", link=True)
            if panel is not None:
                panel.show_preparation(preparation)
        elif panel is not None and self.__dict__.get("preparation") is None:
            problems = self.__dict__.get("preparing_problems") or []
            if problems:
                self.show_missing(tr("Not started: the start needs what is not there yet."), problems)
            else:
                panel.done()

    def preparing_tick(self):
        """Twice a second while a start is prepared: the tab's status read, the panel and the log brought up to it."""
        preparation = self.__dict__.get("preparation")
        if preparation is None:
            timer = self.__dict__.get("preparing_timer")
            if timer is not None:
                timer.stop()
            return
        preparation.read()
        self.preparing_refresh()

    def preparing_refresh(self, shown=False):
        """The panel (SHOWN: also when it was closed) and, once per item that begins, the log: what is prepared."""
        preparation = self.__dict__.get("preparation")
        if preparation is None:
            return
        panel = getattr(self, "preparing_panel", None)
        if panel is not None and (shown or not getattr(panel, "dismissed", False)):
            panel.dismissed = False
            panel.show_preparation(preparation)
        key = preparation.changed_key()
        if key != self.__dict__.get("preparing_logged") and not preparation.finished():
            self.preparing_logged = key
            self.prerequisite_notice(preparation.summary(timed=False), "secondary", link=True)

    def show_missing(self, text, rows, role="notice-warn"):
        """TEXT and ROWS [(what is not there, [(button, function)])] on the page's panel (the Board's), not only in
        the log: why a start did not go on, and what makes it."""
        panel = getattr(self, "preparing_panel", None)
        if panel is not None:
            panel.dismissed = False
            panel.show_missing(printable(text), [(printable(what), list(actions)) for what, actions in rows], role)

    def show_preparing_where(self):
        """Where the start's preparation runs or ran: its terminal tab (the Terminals page), else the log window."""
        window = self.window()
        preparation = self.__dict__.get("preparation") or self.__dict__.get("last_preparation")
        terminals = getattr(window, "terminals", None) if window is not self else None
        if preparation is not None and preparation.tab_argv and terminals is not None:
            for view in terminals.views():
                if list(getattr(view, "argv", []) or []) == list(preparation.tab_argv):
                    show = getattr(window, "show_page", None)
                    if callable(show):
                        show("terminals")
                    terminals.tabs.setCurrentWidget(view)
                    view.setFocus()
                    return "tab"
        opener = getattr(window, "open_log_window", None)
        if callable(opener):
            opener()
            return "log"
        return None

    def open_page(self, key, tab=None):
        """The window's page KEY (and its tab TAB: the Credentials page's "vpn")."""
        window = self.window()
        show = getattr(window, "show_page", None)
        if not callable(show):
            return False
        show(key)
        if tab:
            page = getattr(window, key, None)
            index = page.tab_of(tab) if page is not None and hasattr(page, "tab_of") else -1
            if index >= 0:
                page.tabs.setCurrentIndex(index)
        return True

    def variant_target(self, name, agent):
        """The variant NAME of AGENT as `sandbox-ai build --variant` takes it: NAME, or NAME@AGENT when another agent
        has a variant of that name too (as the host's images listing said: variant_owners)."""
        owners = getattr(self, "variant_owners", None) or {}
        return f"{name}@{agent}" if owners.get(name, set()) - {agent} else name

    def update_in_tab(self, host, ended):
        """HOST's update in a terminal tab of the app, where sudo there asks for its password (hosts with an update
        by sudo: the background update cannot ask); ENDED(status) at its end. False when no tab opens (no terminal
        tabs in the app, the command not made: logged) - the caller says the failure as before."""
        in_tab = self.prerequisite_terminal()
        if in_tab is None:
            return False
        try:
            argv = self.sai.host_update_terminal(host)
        except (OSError, ValueError) as exc:
            applog.log("WARNING", "prerequisites", f"the update of {printable(host)} in a terminal tab: "
                                                   f"{applog.error_text(exc)}")
            return False
        from .session_start import StartTab
        applog.log("INFO", "prerequisites", f"sudo on {printable(host)} asks for its password: the update runs in a "
                                            "terminal tab")
        return bool(in_tab(argv, tr("{host}: update", host=printable(host)),
                           ended=StartTab(lambda status, _view: ended(status))))

    def prerequisite_terminal(self):
        """in_terminal(argv, title, ended=...) of the window when its commands run in a terminal tab of the app (the
        setting terminal "app", QtWebEngine and xterm.js there), else None: the slow part runs in the background then,
        its output in the log window."""
        window = self.window()
        in_terminal = getattr(window, "in_terminal", None)
        if not callable(in_terminal):
            return None
        try:
            from . import terminal
            if self.sai.settings().get("terminal", "app") != "app" or not terminal.available()[0]:
                return None
        except Exception as _exc:  # noqa: BLE001 - no terminal tabs: in the background
            applog.swallowed("prerequisites", "Prerequisites.prerequisite_terminal: no terminal tabs: in the ba…", _exc)
            return None
        return lambda argv, title, ended: in_terminal(argv, title, embedded=True, ended=ended)

    def ask_vpn_kind(self, name, host):
        """"tor" when the missing VPN profile NAME is to be made as a Tor profile now (nothing to fill in), "new" when
        it is made in the VPN page's dialog now (a WireGuard, OpenVPN, Mullvad or Tailscale profile needs its keys or
        login), else None (not now: the list of what is missing offers it)."""
        from . import widgets as W
        if W.AUTO_ANSWER is not None:
            return "tor" if W.AUTO_ANSWER else None
        # (the name comes from the board, a preset or a project's .sandbox-ai.json: choose() never draws it as markup)
        chosen = W.choose(self, tr("VPN profile {name}", name=printable(name)), tr(
            "This start goes through the VPN profile {name}, which is not on {host}. A Tor profile needs nothing "
            "filled in and is made now; another kind (WireGuard, OpenVPN, Mullvad, Tailscale) needs its keys or "
            "login.", name=printable(name), host=printable(host)),
            [("tor", tr("Make a Tor profile")), ("new", tr("New VPN profile…"))], cancel=tr("Not now"))
        applog.log("INFO", "prerequisites", f"VPN profile {printable(name)} missing on {printable(host)}: "
                                            + {"tor": "a Tor profile is made", "new": "it is made in its dialog"}.get(
                                                chosen, "left for later"))
        return chosen


    def prerequisite_notice(self, text, role="notice-warn", toast=False, status=False, link=False):
        """TEXT into the page's notes (and so the log window); with TOAST also as a notification: preparing a start
        takes minutes and goes on in the background, its beginning and its end are told where they are seen. STATUS:
        also in the window's status line; LINK: a click on it in the log window opens where the preparation runs."""
        shown = getattr(self, "show_notice", None)
        if callable(shown):
            shown(text, role)
        else:
            applog.log({"notice-warn": "WARNING", "notice-error": "ERROR"}.get(role, "INFO"), "start", text)
        if link:
            try:
                from . import logview
                where = weakref.WeakMethod(self.show_preparing_where)
                logview.link(text, lambda: (where() or (lambda: None))())
            except Exception:  # noqa: BLE001 - no log window (no Qt): the text alone
                pass
        bar = getattr(self.window(), "statusBar", None) if status and self.window() is not self else None
        if callable(bar):
            try:
                bar().showMessage(text, 15000)
            except Exception:  # noqa: BLE001 - no status bar: the log window has it
                pass
        notify = getattr(self.window(), "notify", None) if toast else None
        if callable(notify):
            level = {"notice-ok": "success", "notice-error": "error", "notice-warn": "warning"}.get(role, "info")
            try:
                notify(tr("Preparing the start"), text, level=level)
            except Exception as _exc:  # noqa: BLE001 - a notification that cannot be shown: the log has it
                applog.swallowed("prerequisites", "Prerequisites.prerequisite_notice: a notification that canno…", _exc)
