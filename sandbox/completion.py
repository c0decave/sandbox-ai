#!/usr/bin/env python3
"""sandbox-ai completion: completion for bash, zsh and fish.

  sandbox-ai completion bash|zsh|fish      the script for that shell (install.sh puts it where the shell finds it)
  sandbox-ai completion install [SHELL]    write the scripts for your shells now, and a marked block into
                                           ~/.bashrc and ~/.zshrc that loads them (--no-rc: not)

A program cannot change a shell that already runs: install says the line that loads it into a terminal open now
(source FILE); new terminals have it.

The scripts ask `sandbox-ai __complete WORDS...` for the candidates, so they always know the commands and options
of the sandbox-ai that runs: every command and subcommand, each option and its choices (--mode, --telemetry,
--backend ...), and the names you have: starts (attach, stop, resume ...), running sandboxes (net, devices, workspace,
canaries), hosts, MCP servers, LLM servers, VPN profiles, kits and secrets. Paths are left to the shell.

Standard library only.
"""
import marshal
import os
import stat
import sys

# Nothing else is imported here: a Tab press (`__complete`) is answered from the snapshot of the command's parser
# (snapshot_of, below) with os, sys and marshal only - argparse, pathlib, runpy, contextlib and io (together some
# 10 ms) are imported where a parser is really built or a name is looked up (lazy(), and __getattr__ for HERE and Path).
HERE_TEXT = os.path.dirname(os.path.realpath(__file__))
FILES, DIRS = "__files__", "__dirs__"  # tell the script to complete paths
AGENTS = ("claude", "codex", "opencode", "opencode2", "hermes", "dsh", "qwen", "goose", "openhands", "nanobot", "letta", "pi", "omp", "vibe", "zcode")
OTHER_COMMANDS = ("build", "update", "version", "help")
PATH_HINTS = ("FILE", "DIR", "PATH", "KEY", "CERT")


class Captured(Exception):
    def __init__(self, parser):
        super().__init__("parser")
        self.parser = parser


def lazy(name):
    """The stdlib module NAME, imported when first needed (argparse, pathlib, runpy, contextlib, io)."""
    return __import__(name)


def path_class():
    return lazy("pathlib").Path


def here():
    return path_class()(HERE_TEXT)


def __getattr__(name):  # HERE (a Path) and Path: made when something asks for them, not at import
    if name in ("HERE", "Path"):
        globals()["Path"], globals()["HERE"] = path_class(), here()
        return globals()[name]
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def module(name):
    try:  # (what importlib.util re-exports: its import is contextlib, functools, collections - 3 ms)
        from _frozen_importlib import module_from_spec
        from _frozen_importlib_external import spec_from_file_location
    except ImportError:  # not CPython
        from importlib.util import module_from_spec, spec_from_file_location
    spec = spec_from_file_location(f"sandbox_{name}_for_completion", os.path.join(HERE_TEXT, f"{name}.py"))
    loaded = module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


def commands():
    """{command: (script, prefix...)} of `sandbox-ai`, as main.py runs them."""
    return dict(module("main").PYTHON_COMMANDS)


# Every way a script asks its parser to parse. All of them are caught: since Python 3.12.7/3.13 the intermixed
# ones no longer go through parse_known_args (they call argparse's internal _parse_known_args2), so catching
# parse_args and parse_known_args alone let `completion` (parse_intermixed_args) print its --help and exit.
PARSE_METHODS = ("parse_args", "parse_known_args", "parse_intermixed_args", "parse_known_intermixed_args")

# Why parser_of found no parser, per command (for the report of a test, or a look by hand): its contract stays
# None, so a script that cannot be read gets no completion and never fails the shell.
NOT_FOUND = {}


def parser_of(command):
    """The argparse parser COMMAND's script builds, caught when it parses: the script runs as it would, up to
    its parse_args (nothing after that), with its output thrown away."""
    table = commands()
    if command not in table:
        NOT_FOUND[command] = "not a command of main.py's PYTHON_COMMANDS"
        return None
    script, *prefix = table[command]
    if script == "agent_sandbox.py":
        return module("agent_sandbox").build_parser()
    argparse, contextlib, io, runpy = lazy("argparse"), lazy("contextlib"), lazy("io"), lazy("runpy")
    here_path = HERE_TEXT
    original = {name: getattr(argparse.ArgumentParser, name) for name in PARSE_METHODS
                if hasattr(argparse.ArgumentParser, name)}

    def capture(self, *args, **kwargs):
        raise Captured(self)
    argv = sys.argv
    for name in original:
        setattr(argparse.ArgumentParser, name, capture)
    sys.argv = [os.path.join(here_path, script), *prefix, "--help"]
    try:
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            runpy.run_path(os.path.join(here_path, script), run_name="__main__")
    except Captured as found:
        parser = found.parser
        # A prefix (starts.py list, attach ...) is the script's own first word: complete below it.
        for word in prefix:
            sub = subparsers(parser).get(word)
            if sub is None:
                break
            parser = sub
        return parser
    except BaseException as exc:  # noqa: BLE001 - a script that cannot be read gets no completion
        NOT_FOUND[command] = (f"{script} ended with {type(exc).__name__}: {exc} before any of "
                              f"{', '.join(original)} was called")
        return None
    finally:
        for name, method in original.items():
            setattr(argparse.ArgumentParser, name, method)
        sys.argv = argv
    NOT_FOUND[command] = f"{script} ran to its end without calling any of {', '.join(original)}"
    return None


# What of argparse's action classes the completion asks about (isinstance, by name: an action of the snapshot has no
# class of argparse's): kinds_of(action) lists which of them it is an instance of.
FLAG_KINDS = ("_StoreTrueAction", "_StoreFalseAction", "_CountAction", "_StoreConstAction", "_AppendConstAction",
              "_HelpAction", "_VersionAction")
KIND_NAMES = ("_SubParsersAction", *FLAG_KINDS)
REMAINDER = "..."  # argparse.REMAINDER


def kinds_of(action):
    """The names of KIND_NAMES that ACTION is an instance of (an action of argparse's, or of a snapshot)."""
    found = getattr(action, "kinds", None)
    if found is None:
        argparse = lazy("argparse")
        found = tuple(name for name in KIND_NAMES if isinstance(action, getattr(argparse, name)))
    return found


def is_sub(action):
    return "_SubParsersAction" in kinds_of(action)


def path_typed(action):
    """The action's type is pathlib.Path (the snapshot says so: it keeps no types)."""
    found = getattr(action, "path_typed", None)
    return action.type is path_class() if found is None else found


def subparsers(parser):
    for action in parser._actions:
        if is_sub(action):
            return dict(action.choices)
    return {}


def options(parser):
    return {option: action for action in parser._actions for option in action.option_strings}


def positionals(parser):
    return [a for a in parser._actions if not a.option_strings and not is_sub(a)]


# --- the snapshot of a parser, kept between Tab presses --------------------------------------------------------
#
# What `complete` reads of a command's parser is little: each action's option strings, nargs, dest, metavar, choices,
# whether its type is Path, and which of argparse's action classes it is - and, for a command with subcommands, the
# same of each subparser. Building the parser (argparse, the command's script, agent_sandbox.py and runtime.py for
# `claude` ...) is 70 ms of a Tab press; its snapshot is read in under 1 ms. The snapshot of a command is kept in
# $XDG_CACHE_HOME/sandbox-ai/completion/parser-COMMAND.bin (marshal: no imports) with the fingerprint of the sandbox-ai
# tree it was made from - the name, mtime, ctime and size of every entry of sandbox/ (a folder's mtime says a file was
# added or removed there), the Python, the platform and where the tree is - and is used only when the fingerprint is
# the same as now: any change of the tree (an update, a hotfix, an edit) makes it stale at once, and it is made anew from
# the real parser. Written atomically (a temporary file, os.replace); one that cannot be read, is not ours, is
# writable by others or has another shape is ignored. A command whose parser depends on more than the tree (UNCACHED)
# is never kept (tests/test_performance_core_r3.py reads every command's parser with the files it opens watched).
SNAPSHOT_FORMAT = 1
UNCACHED = {
    # its parser lists your own recipes (~/.config/sandbox-ai/images/recipes): a state of yours, not the tree
    "images": "choices from the user's recipes folder",
}
SNAPSHOT_LIMIT = 8 << 20  # bytes: a bigger file is not read
CACHE = {"on": True}  # tests turn it off to compare the answers with and without


class SnapAction:
    """An action of a snapshot: the attributes `complete` reads, under the names argparse's own actions have."""
    __slots__ = ("kinds", "option_strings", "nargs", "dest", "metavar", "choices", "path_typed", "help", "type")

    def __init__(self, kinds, option_strings, nargs, dest, metavar, choices, path_typed, suppressed):
        self.kinds, self.option_strings, self.nargs, self.dest, self.metavar = kinds, option_strings, nargs, dest, metavar
        self.choices, self.path_typed = choices, path_typed
        self.help = "==SUPPRESS==" if suppressed else None  # (argparse.SUPPRESS)
        self.type = None


class SnapParser:
    """A parser of a snapshot: its actions (a subparsers action's choices are the SnapParsers, by name)."""

    def __init__(self, actions):
        self._actions = actions


def snapshot(parser):
    """PARSER (argparse's) as plain data - tuples, strings, numbers, None, and dicts of them - that marshal keeps."""
    actions = []
    suppress = lazy("argparse").SUPPRESS
    for action in parser._actions:
        kinds = kinds_of(action)
        if "_SubParsersAction" in kinds:
            choices = {str(name): snapshot(child) for name, child in action.choices.items()}
        else:
            choices = tuple(str(choice) for choice in action.choices) if action.choices else None
        metavar = action.metavar
        if not (metavar is None or isinstance(metavar, str) or
                isinstance(metavar, tuple) and all(isinstance(part, str) for part in metavar)):
            metavar = str(metavar)
        nargs = action.nargs if action.nargs is None or isinstance(action.nargs, (int, str)) else str(action.nargs)
        actions.append((tuple(kinds), tuple(action.option_strings), nargs, str(action.dest), metavar, choices,
                        action.type is path_class(), action.help == suppress))
    return tuple(actions)


def revive(data):
    """The SnapParser of the snapshot DATA."""
    actions = []
    for kinds, option_strings, nargs, dest, metavar, choices, path, suppressed in data:
        if "_SubParsersAction" in kinds:
            choices = {name: revive(child) for name, child in choices.items()}
        actions.append(SnapAction(kinds, option_strings, nargs, dest, metavar, choices, path, suppressed))
    return SnapParser(actions)


def cache_folder():
    return os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.join(os.path.expanduser("~"), ".cache"),
                        "sandbox-ai", "completion")


def fingerprint():
    """What the entries of sandbox/ are now (None when they cannot be read): the kept data is used only for the same."""
    try:
        found = []
        with os.scandir(HERE_TEXT) as entries:
            for entry in entries:
                if entry.name == "__pycache__":
                    continue
                info = entry.stat()
                found.append((entry.name, info.st_mtime_ns, info.st_ctime_ns, info.st_size))
        found.sort()
        return (SNAPSHOT_FORMAT, sys.version, sys.platform, HERE_TEXT, tuple(found))
    except OSError:
        return None


def cache_file(name):
    return os.path.join(cache_folder(), f"{name}.bin")


def read_cache(name, now):
    """The data kept as NAME for the fingerprint NOW, or None (nothing kept, another tree, not ours, unreadable)."""
    if now is None:
        return None
    try:
        fd = os.open(cache_file(name), os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0))
    except OSError:
        return None
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & 0o022 \
                or info.st_size > SNAPSHOT_LIMIT:
            return None
        raw = b""
        while len(raw) < info.st_size:
            chunk = os.read(fd, info.st_size - len(raw))
            if not chunk:
                break
            raw += chunk
        kept = marshal.loads(raw)
    except (OSError, ValueError, EOFError, TypeError):
        return None
    finally:
        os.close(fd)
    if not (isinstance(kept, tuple) and len(kept) == 3 and kept[0] == name and kept[1] == now):
        return None
    return kept[2]


def write_cache(name, now, data):
    """DATA kept as NAME for the fingerprint NOW, written whole or not at all. Never raises: no cache is no harm."""
    if now is None:
        return
    target = cache_file(name)
    temporary = f"{target}.{os.getpid()}.{os.urandom(4).hex()}.tmp"  # (a left one of a reused pid: not O_EXCL's refusal)
    try:
        raw = marshal.dumps((name, now, data))
        os.makedirs(cache_folder(), mode=0o700, exist_ok=True)
        fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_CLOEXEC", 0), 0o600)
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(raw)
            os.replace(temporary, target)
        except BaseException:
            try:
                os.unlink(temporary)
            except OSError:
                pass
            raise
    except (OSError, ValueError, TypeError):
        pass


def snapshot_of(command):
    """The parser `complete` reads for COMMAND: a SnapParser made from the snapshot of its real parser (kept now when
    there was none or it was stale) - or, for a command in UNCACHED, parser_of's own result (argparse's parser, or
    None when none is found)."""
    name = command if command.isascii() and command.replace("-", "").replace("_", "").isalnum() else None
    if name is None or command in UNCACHED or not CACHE["on"]:
        return parser_of(command)
    now = fingerprint()
    kept = read_cache(f"parser-{name}", now)
    if kept is not None:
        try:
            return revive(kept)
        except (ValueError, TypeError, AttributeError):
            pass  # (a file of another shape: made anew)
    parser = parser_of(command)
    if parser is None:
        return None
    data = snapshot(parser)
    write_cache(f"parser-{name}", now, data)
    return revive(data)


def command_names():
    """The names in main.py's PYTHON_COMMANDS (commands()), from the kept list when the tree is the one it was made from."""
    now = fingerprint() if CACHE["on"] else None
    kept = read_cache("commands", now)
    if isinstance(kept, tuple):
        return kept
    names = tuple(commands())
    write_cache("commands", now, names)
    return names


# --- the names you have ---------------------------------------------------------------------------------

def quietly(function):
    try:
        contextlib, io = lazy("contextlib"), lazy("io")
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            return list(function())
    except Exception:  # noqa: BLE001 - completion never fails the shell
        return []


def start_names():
    return quietly(lambda: [e["name"] for e in module("starts").entries(prune=False)])


def other_users_starts():
    """For root: USER:NAME of every other user's start (allusers.py: their records, read as data; Podman is not asked
    on a Tab); nothing for anybody else."""
    def names():
        allusers = module("allusers")
        if allusers.effective_uid() != 0:
            return []
        return [f"{entry['user']}:{entry['name']}" for entry in
                allusers.all_entries(True, own=lambda include_all: [], pods_of=lambda user, runtime: {})]
    return quietly(names)


def start_names_all():
    """The starts here, and for root also the other users' as USER:NAME."""
    return start_names() + other_users_starts()


def profile_names():
    """The pentest profiles' ids (the built-in ones and yours: approvals profiles list)."""
    return quietly(lambda: [entry["id"] for entry in module("pentest_profiles").listing()])


def prompt_names(kind=None):
    """The prompt library's ids (the built-in templates and yours: sandbox-ai prompts list), of one KIND where given."""
    return quietly(lambda: [entry["id"] for entry in module("prompts").listing(kind)])


def run_names():
    def names():
        for run, record in module("net").running().items():
            yield run
            if record.get("name"):
                yield record["name"]
    return quietly(names)


def artex_kept_volumes():
    """The volumes of ARTEX's data kept after their session was deleted (sessions.artex_kept: a file, no Podman call) -
    what `sandbox-ai artex data delete` removes."""
    return quietly(lambda: list(module("sessions").artex_kept()))


def review_runs():
    """The runs whose workspace review sandbox-ai keeps (workspace review RUN --keep|--restore), newest first."""
    def names():
        Path = path_class()
        root = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "sandbox-ai" / "workspace-review"
        found = sorted(root.glob("*/*.json"), key=lambda path: path.stat().st_mtime, reverse=True)
        return list(dict.fromkeys(path.stem for path in found if not path.name.startswith(".")))
    return quietly(names)


def host_names():
    return quietly(lambda: [e["name"] for e in module("hosts").entries()])


def mcp_names():
    return quietly(lambda: sorted(module("mcp").definitions()))


def service_templates():
    """sandbox-ai's own Containerfiles for services (sandbox-ai images templates: android-emulator, adb ...)."""
    return quietly(lambda: sorted(module("services").builtin_images()))


def service_images():
    """What --service names: your images (sandbox-ai images list; read from their record, no Podman call) and
    sandbox-ai's own Containerfiles for services (built once; some bring what their service starts with)."""
    return quietly(lambda: sorted({*module("services").read_registry_parts()[0],
                                   *module("services").builtin_images()}))


def toolchain_names():
    """The toolchains of your store (sandbox-ai toolchain list): NAME, and NAME@VERSION where it has several."""
    def names():
        for name, versions in sorted(module("toolchains").installed().items()):
            yield name
            if len(versions) > 1:
                yield from (f"{name}@{version}" for version in sorted(versions))
    return quietly(names)


def attached_toolchains():
    """The toolchains attached to running sandboxes while they ran (toolchain detach takes one of them)."""
    def names():
        toolchains = module("toolchains")
        for record in module("net").running().values():
            yield from (row["name"] for row in toolchains.run_listing(record) if row["source"] == "added")
    return sorted(set(quietly(names)))


def llm_names():
    return quietly(lambda: sorted(module("llm").load_store().get("endpoints", {})))


def agent_targets_and_images():
    """What `sandbox-ai build` builds besides variants: the agents' images and team, cairn, artex, browser, vpn, tor."""
    return [*AGENTS, "team", "cairn", "artex", "browser", "vpn", "tor"]


def preset_names():
    return quietly(lambda: sorted(module("presets").catalog()))


def dns_list_ids():
    """The ids of the DNS blocklists the catalog ships (sandbox-ai dns-lists catalog): no list is read or fetched."""
    return quietly(lambda: sorted(module("dns_lists").lists_by_id()))


def schedule_names():
    """The schedules of `sandbox-ai schedule` (their files' names: no file is read)."""
    return quietly(lambda: module("schedule").names())


def board_names():
    """The boards kept by `sandbox-ai board import` (their files' names: no file is read)."""
    def read():
        bundle = module("board_bundle")
        return sorted(path.stem for path in bundle.boards_dir().glob("*.json") if bundle.NAME.fullmatch(path.stem))
    return quietly(read)


def hermes_features():
    return quietly(lambda: [*module("hermes").FEATURES, "gateway:all"])


def qwen_features():
    return quietly(lambda: list(module("qwen").FEATURES))


def goose_features():
    return quietly(lambda: [*module("goose").FEATURES, "gateway:all"])


def openhands_features():
    return quietly(lambda: list(module("openhands").FEATURES))


def nanobot_features():
    return quietly(lambda: [*module("nanobot").FEATURES, "gateway:all"])


def letta_features():
    return quietly(lambda: list(module("letta").FEATURES))


def opencode2_features():
    return quietly(lambda: list(module("opencode2").FEATURES))


def pi_features():
    return quietly(lambda: list(module("pi").FEATURES))


def omp_features():
    return quietly(lambda: list(module("omp").FEATURES))


def vibe_features():
    return quietly(lambda: list(module("vibe").FEATURES))


def zcode_features():
    return quietly(lambda: list(module("zcode").FEATURES))


def vpn_names():
    return quietly(lambda: module("vpn").list_profiles())


def kit_names():
    return quietly(lambda: sorted(set(module("kits").available_kits())))


def default_kit_names():
    """--skip-kit: the kits every start gets (kits.default_kits)."""
    return quietly(lambda: module("kits").default_kits())


def plugin_kit_names():
    """The kits whose plugins and marketplaces sandbox-ai kits changes: yours and the default kit."""
    return quietly(lambda: sorted(set(module("kits").available_kits(builtin=False)) | {"default"}))


def marketplace_names():
    return quietly(lambda: module("plugins").marketplace_names())


def host_part_ids():
    """The ids of what the agents on this machine have of their own (sandbox-ai kits host-list)."""
    return quietly(lambda: sorted(p["id"] for p in module("hostkits").inventory(measured=False)["parts"]))


def plugin_ids():
    def ids():
        data = module("plugins").marketplaces()
        for market in data["marketplaces"]:
            if market["agent"] == "claude":
                yield from (p["id"] for p in market["plugins"])
        yield from (p["id"] for p in data["agents"].get("opencode", {}).get("plugins", []))
    return quietly(lambda: sorted(set(ids())))


def question_ids():
    return quietly(lambda: [q.get("id") for _, _, q in module("approvals").questions() if q.get("id")])


def answered_ids():
    """The answered questions of the running sandboxes (approvals ask-again ID)."""
    return quietly(lambda: [q.get("id") for _, _, q in module("approvals").questions(answered=True)
                            if q.get("id") and "result" in q])


def team_names():
    return quietly(lambda: sorted(p.name for p in module("team").teams_dir().iterdir() if p.is_dir()))


def bridge_ids():
    return quietly(lambda: module("bridge").all_ids())


def bridge_sides():
    """A side of a bridge: a start of this machine, or HOST: to go on with a start of another host."""
    return [*start_names(), *(f"{host}:" for host in host_names())]


def identity_names():
    return quietly(lambda: sorted(module("identities").load()))


def git_login_urls():
    return quietly(lambda: sorted({entry["url"] for entry in module("git_logins").load() if entry.get("url")}))


def login_names():
    """The named logins kept (sandbox-ai login AGENT --name NAME: folders below auth/named/AGENT), "default" first."""
    def found():
        Path = path_class()
        base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "sandbox-ai" / "auth" / "named"
        return ["default", *sorted({path.name for agent in base.iterdir() if agent.is_dir() and not agent.is_symlink()
                                    for path in agent.iterdir() if path.is_dir() and not path.is_symlink()})]
    return quietly(found)


def ssh_key_names():
    """The names of your SSH keys (sandbox-ai ssh-keys list): names only, never a key (nor its secret)."""
    return quietly(lambda: [entry["name"] for entry in module("ssh_keys").load()])


def web_users():
    return quietly(lambda: sorted(module("webui").load_users()))


def notify_channels():
    return quietly(lambda: [channel["name"] for channel in module("notify").load()["channels"]])


def own_price_models():
    """The models you priced yourself (sandbox-ai spend prices set): what spend prices remove takes."""
    return quietly(lambda: sorted({model for models in module("spend").load_settings()["prices"].values()
                                   for model in models}))


def default_keys():
    return quietly(lambda: module("defaults_cmd").keys())


def remembered_projects():
    return quietly(lambda: sorted(module("approvals").remembered()))


def remembered_entries(project):
    def entries():
        found = module("approvals").remembered().get(project, {})
        for field in ("hosts", "tcp", "blocked_hosts", "blocked_tcp"):
            yield from found.get(field, [])
    return quietly(entries)


def model_examples():
    """The models the profiles know by name (model_profiles.json beside sandbox-ai: each family's examples)."""
    def names():
        import json
        for family in json.loads((here() / "model_profiles.json").read_text()).get("families", []):
            yield from family.get("examples", [])
    return quietly(lambda: sorted(set(names())))


def use_case_names():
    """The use cases of the local-model research (model_usecases.json beside sandbox-ai: their ids)."""
    def names():
        import json
        for entry in json.loads((here() / "model_usecases.json").read_text()).get("use_cases", []):
            yield entry.get("id")
    return quietly(lambda: [name for name in names() if isinstance(name, str)])


def agent_targets():
    """An agent's image or one of your variants (images extend, check, packages ...)."""
    return [*AGENTS, *variant_names()]


def env_names():
    return sorted(os.environ)


def checkpoint_ids():
    """The workspace checkpoints' ids, newest first (their records only: no manifest is read)."""
    return quietly(lambda: [meta["id"] for meta in module("checkpoints").listing()][:500])


CUT_MODES = ("remote", "local", "api", "all", "off")  # net cut MODE (net.CUT_MODES and off)


# (command, subcommand or None, positional dest) -> what it names
NAMED = {
    ("attach", None, "name"): start_names, ("shell", None, "name"): start_names, ("why", None, "name"): start_names,
    ("pause", None, "name"): start_names,
    ("resume", None, "name"): start_names, ("stop", None, "name"): start_names_all,
    ("delete", None, "name"): start_names, ("rename", None, "old"): start_names, ("keep", None, "name"): start_names,
    ("list", None, "history"): start_names, ("ps", None, "history"): start_names,
    ("net", "*", "run"): run_names, ("devices", "*", "run"): run_names, ("workspace", "list", "run"): run_names,
    ("workspace", "review", "run_id"): review_runs,
    ("limits", None, "run"): run_names, ("usage", None, "run"): run_names,
    ("canaries", "*", "run"): run_names, ("activity", None, "run"): run_names,
    ("safeguards", None, "run"): run_names, ("report", None, "name"): start_names_all,
    ("hosts", "*", "name"): host_names, ("mcp", "*", "name"): mcp_names, ("llm", "*", "name"): llm_names,
    ("llm", "traffic", "run"): run_names, ("llm", "clone", "source"): llm_names, ("artex", "console", "run"): run_names,
    ("artex", "send", "session"): start_names, ("artex", "receive", "session"): start_names,
    ("artex", "delete", "volume"): artex_kept_volumes, ("llm", "tunnel", "host"): host_names,
    ("artex", "send", "session"): start_names, ("artex", "receive", "session"): start_names,
    ("spend", "run", "name"): run_names, ("spend", "raise", "name"): run_names,
    ("spend", "remove", "model"): own_price_models,
    ("vpn", "*", "name"): vpn_names, ("kits", "*", "name"): kit_names,
    # a running start's kits (kits_live.py): the start, and for attach the kit given to it
    ("kits", "attach", "start"): start_names, ("kits", "attach", "kit"): kit_names,
    ("kits", "detach", "start"): start_names, ("kits", "restart-agent", "start"): start_names,
    ("kits", "connectors", "start"): start_names,
    **{("kits", sub, "name"): plugin_kit_names for sub in ("add-plugin", "remove-plugin", "enable-plugin",
                                                            "disable-plugin", "add-marketplace", "remove-marketplace",
                                                            "import-marketplace")},
    ("kits", "remove-plugin", "plugin"): plugin_ids, ("kits", "enable-plugin", "plugin"): plugin_ids,
    ("kits", "disable-plugin", "plugin"): plugin_ids, ("kits", "add-plugin", "plugin"): plugin_ids,
    ("kits", "remove-marketplace", "marketplace"): marketplace_names,
    ("kits", "import-marketplace", "marketplace"): marketplace_names,
    ("kits", "host-show", "part"): host_part_ids, ("kits", "host-export", "parts"): host_part_ids,
    ("kits", "host-import", "parts"): host_part_ids,
    ("plugins", "marketplaces", "name"): marketplace_names,
    ("approvals", "allow", "id"): question_ids, ("approvals", "deny", "id"): question_ids,
    ("approvals", "show", "id"): question_ids,
    ("team", "*", "name"): team_names, ("approvals", "history", "run"): run_names,
    # more agents for a running start (agents_live.py), a team made of one (team.py from-session ...)
    ("agents", "*", "start"): start_names, ("team", "from-session", "start"): start_names,
    ("browser", "*", "start"): start_names,  # the sandbox's browser for a running start (browser_live.py)
    ("tor", "*", "start"): start_names,  # the Tor of a running start (tor_live.py)
    ("browser", "size", "size"): lambda: browser_sizes(),
    ("service", "*", "start"): start_names,  # a service for a running start (service_live.py)
    ("service", "add", "spec"): lambda: service_images(),  # a ready service (postgres ...) or one of your images
    ("team", "remove-member", "member"): lambda: list(AGENTS),
    ("approvals", "ask-again", "id"): answered_ids, ("approvals", "blocked", "run"): run_names,
    ("approvals", "relay", "id"): answered_ids, ("approvals", "callback", "id"): answered_ids,
    ("approvals", "decided", "run"): run_names,
    **{("approvals", sub, "name"): profile_names for sub in ("show", "delete", "export")},  # approvals profiles ...
    ("hosts", "update", "names"): host_names, ("mcp", "update", "names"): mcp_names,
    ("mcp", "check", "names"): mcp_names, ("mcp", "selftest", "names"): mcp_names,
    ("mcp", "attach", "start"): start_names, ("mcp", "change", "start"): start_names,
    ("mcp", "exchange", "start"): start_names, ("mcp", "exchange", "server"): mcp_names,
    ("mcp", "detach", "start"): start_names, ("rules", "show", "name"): start_names,
    ("rules", "reload", "name"): start_names, ("presets", "show", "name"): preset_names,
    ("presets", "check", "name"): preset_names,
    **{("prompts", sub, "name"): prompt_names for sub in ("show", "edit", "delete", "copy", "export")},
    **{("dns-lists", sub, "ids"): dns_list_ids for sub in ("enable", "disable", "sync", "mute", "unmute")},
    ("dns-lists", "check", "ids"): dns_list_ids, ("dns-lists", "hits", "start"): run_names,
    ("bridge", "add", "a"): lambda: bridge_sides(), ("bridge", "add", "b"): lambda: bridge_sides(),
    **{("bridge", sub, "id"): lambda: bridge_ids() for sub in ("show", "revoke", "resume")},
    ("identities", "*", "identity"): lambda: identity_names(),
    **{("git-logins", sub, "url"): lambda: git_login_urls() for sub in ("remove", "give", "revoke", "check", "edit")},
    **{("ssh-keys", sub, "name"): lambda: ssh_key_names() for sub in ("show", "remove", "attach")},
    **{("ssh-keys", sub, "run"): run_names for sub in ("sessions", "watch", "inject", "kill")},
    ("ssh-keys", "replay", "target"): run_names,
    ("ssh-keys", "log", "run"): lambda: run_names(), ("ssh-keys", "attach", "run"): lambda: start_names(),
    ("git-logins", "give", "run"): lambda: run_names(), ("git-logins", "revoke", "run"): lambda: run_names(),
    ("publish-logins", "give", "run"): lambda: run_names(),
    ("secrets", "give", "run"): lambda: run_names(), ("secrets", "revoke", "run"): lambda: run_names(),
    ("secrets", "send", "host"): lambda: host_names(),
    ("login", "give", "run"): lambda: start_names(),
    ("session", "*", "name"): lambda: start_names(), ("session", "copy", "host"): lambda: host_names(),
    ("session", "move", "host"): lambda: host_names(),
    ("schedule", "*", "name"): lambda: schedule_names(),
    ("web", "remove", "name"): lambda: web_users(), ("web", "reset", "name"): lambda: web_users(),
    ("notify", "remove", "name"): lambda: notify_channels(), ("notify", "test", "name"): lambda: notify_channels(),
    ("defaults", "set", "key"): lambda: default_keys(), ("defaults", "unset", "key"): lambda: default_keys(),
    ("llm", "profiles", "model"): lambda: model_examples(),
    ("llm", "recommend", "use_case_word"): use_case_names,  # llm recommend USE_CASE
    **{("images", sub, field): lambda: agent_targets() for sub, field in (
        ("packages", "agent"), ("extend", "target"), ("check", "target"), ("remove", "target"), ("history", "target"),
        ("os", "target"), ("search", "target"))},
    ("completion", None, "only"): lambda: ["bash", "zsh", "fish"],
    # install ITEM: the images and the presets (local); MCP servers and toolchains come from catalogs read over the
    # network, never on a Tab (sandbox-ai install --list names them)
    ("install", None, "items"): lambda: [*(f"image:{target}" for target in agent_targets_and_images()),
                                         *(f"preset:{name}" for name in preset_names() or [])],
    ("board", "show", "name"): lambda: board_names(), ("board", "delete", "name"): lambda: board_names(),
    ("board", "export", "out"): lambda: [FILES], ("session", "export", "out"): lambda: [FILES],
    ("session", "import", "file"): lambda: [FILES],
    ("checkpoint", "create", "run"): lambda: start_names(), ("checkpoint", "list", "run"): lambda: start_names(),
    **{("checkpoint", sub, field): lambda: checkpoint_ids() for sub, field in (
        ("show", "id"), ("diff", "id"), ("diff", "other"), ("delete", "ids"))},
    ("checkpoint", "restore", "target"): lambda: [*start_names(), *checkpoint_ids()],
    ("rules", "builtin", "name"): lambda: builtin_rulesets(),
    ("toolchain", "show", "name"): toolchain_names, ("toolchain", "remove", "name"): toolchain_names,
    ("toolchain", "update", "names"): toolchain_names,
    ("cairn", "workers", "agents"): lambda: list(AGENTS),  # every harness can be Cairn's worker
}

def builtin_rulesets():
    """sandbox-ai's own rulesets (sandbox/rulesets/NAME.json): --rules builtin:NAME, rules builtin NAME."""
    try:
        return sorted(path.stem for path in (here() / "rulesets").glob("*.json"))
    except OSError:
        return []


def hide_globs():
    """--hide: the globs the wizard and the Board suggest (hide.SUGGESTED, kept the same by tests/test_hide.py)."""
    return [".env", ".env.*", "*.pem", "*.key", "id_rsa", "id_ed25519", "id_ecdsa", "credentials*.json", ".npmrc",
            ".pypirc", ".netrc", ".git-credentials"]


# A positional whose words depend on the ones before it: (command, subcommand) -> function(index of the word in
# it, the words before) -> candidates. "[RUN] X": a run's name first (it may be left out), then X.
POSITIONS = {
    ("net", "cut"): lambda index, given: [*(run_names() if index == 0 else []), *(CUT_MODES if index < 2 else ())],
    ("net", "peek"): lambda index, given: [*(run_names() if index == 0 else []), *(("on", "off") if index < 2 else ())],
    # sandbox-ai mode [RUN] [MODE]: a running sandbox first (it may be left out), then the security mode
    ("mode", None): lambda index, given: [*(run_names() if not given else []),
                                          *(module("modes").NAMES if len(given) < 2 else ())],
    # sandbox-ai pentest [RUN] [on|off|status]: a running sandbox first (it may be left out), then the word
    ("pentest", None): lambda index, given: [*(run_names() if not given else []),
                                             *(("on", "off", "status") if len(given) < 2 else ())],
    ("workspace", "add"): lambda index, given: [*(run_names() if index == 0 else []), FILES],
    ("workspace", "remove"): lambda index, given: [*(run_names() if index == 0 else []), FILES],
    ("devices", "add"): lambda index, given: [*(run_names() if index == 0 else []), FILES],
    ("devices", "remove"): lambda index, given: [*(run_names() if index == 0 else []), FILES],
    ("toolchain", "attach"): lambda index, given: [*(run_names() if index == 0 else []),
                                                    *(toolchain_names() if index < 2 else [])],
    ("toolchain", "detach"): lambda index, given: [*(run_names() if index == 0 else []),
                                                    *(attached_toolchains() if index < 2 else [])],
    # approvals kinds [RUN] [CATEGORY=VALUE ...]: a running sandbox first (it may be left out), then the decisions
    ("approvals", "kinds"): lambda index, given: [*(run_names() if index == 0 else []), *decide_pairs(),
                                                  *decide_host_pairs()],
    # approvals profile [RUN] [NAME]: a running sandbox, then a pentest profile
    ("approvals", "profile"): lambda index, given: [*(run_names() if index == 0 else []),
                                                    *(profile_names() if index < 2 else [])],
    # approvals all [RUN] [on|off]: a running sandbox, then on or off
    ("approvals", "all"): lambda index, given: [*(run_names() if index == 0 else []),
                                                *(("on", "off") if index < 2 else ())],
    ("approvals", "forget"): lambda index, given: remembered_projects() if index == 0 else
    remembered_entries(given[0]) if index == 1 else [],
    ("completion", "install"): lambda index, given: [shell for shell in ("bash", "zsh", "fish") if shell not in given],
}

# What nothing can be offered for, and why: a value only you know. The test that walks every parser
# (tests/test_completion.py) wants a provider above or an entry here for each position - a new command cannot miss
# its completion unnoticed. Options by name (whatever command has them), positionals by (command, subcommand, name).

def decide_pairs():
    """CATEGORY=VALUE for every decision per kind of question (--decide, approvals kinds): the runtime's own lists."""
    runtime = module("runtime")
    return [f"{category}={value}" for category in runtime.DECIDE_CATEGORIES if category != "test-actions"
            for value in runtime.GUARD_VALUES.get(category, runtime.DECIDE_VALUES)] + [
        "sqli=allow+except=destructive-sql", "command-injection=allow+except=destructive-commands",
        "test-actions=all", "test-actions=none", "test-actions=ssrf,proxy-requests"]


# The Git hosts pushes@HOST=VALUE is offered for (any DNS name is taken: a push and a publishing write to it, and the
# names below it, are decided).
DECIDE_HOSTS = ("github.com", "gitlab.com", "bitbucket.org", "codeberg.org")


def decide_host_pairs():
    """pushes@HOST=VALUE for the well-known Git hosts (--decide, approvals kinds): a decision for the pushes to one host."""
    runtime = module("runtime")
    return [f"pushes@{host}={value}" for host in DECIDE_HOSTS for value in runtime.DECIDE_VALUES]


def browser_sizes():
    """The display sizes the app's Display size menu offers (browser.SIZES, as WIDTHxHEIGHT); any WxH is taken."""
    return ["1024x768", "1280x800", "1366x768", "1600x1000", "1920x1080", "2560x1440"]

FREE_TEXT = {
    "--seen": "the fingerprint of a host key as you saw it on the host (hosts trust-key)",
    # session import: the manifest digest a check of the archive reported (--check --json: manifest_sha256)
    "--checked": "the manifest_sha256 a check of the same archive reported (session import)",
    # kits restart-agent: the digest its refusal's JSON named for the changed files shown (security review 092 r3)
    "--accepted-changes": "the digest a refusal of kits restart-agent named for the changed files it showed",
    # an item of what a running start got (sandbox-ai keep NAME lists their ids; its supervisor is not asked on a Tab)
    "--only": "an item's id from sandbox-ai keep NAME (install: an item of sandbox-ai install --list)",
    # install: items by id or name, as sandbox-ai install --list names them (the catalogs are read over the network,
    # never on a Tab)
    "--skip": "an item of sandbox-ai install --list (comma-separated)",
    "--accept-license": "an item under a license, from sandbox-ai install --list (comma-separated)",
    # an item the session's last run released for the run (sandbox-ai keep NAME --last-run lists their ids)
    "--again-only": "an item's id from sandbox-ai keep NAME --last-run",
    # a toolchain of the signed catalog: `sandbox-ai toolchain catalog` lists them (nothing is downloaded on a Tab)
    ("toolchain", "add", "name"): "a toolchain of the catalog (sandbox-ai toolchain catalog)",
    # a service as --service takes it (your images: sandbox-ai images list), and the name of one added while it runs
    ("service", "add", "spec"): "NAME[:image=IMAGE,port=PORT,...] as --service takes it (sandbox-ai images list)",
    ("service", "remove", "name"): "the name of a service added while it runs (sandbox-ai list)",
    # a level of the question's name (approvals list --json "domains"; the running supervisor is not asked on a Tab)
    "--domain": "a domain of the question's name (sandbox-ai approvals list --json: domains)",
    # a pentest profile's scope, rate and window, and the profile you save (approvals profile, profiles save, --pentest-*)
    **dict.fromkeys(("--scope", "--window", "--pentest-scope", "--pentest-rate", "--pentest-window"),
                    "a scope (names, *.names, addresses, networks, ranges), a number of requests a second, or a window "
                    "FROM,UNTIL with times and timezones: yours"),
    **dict.fromkeys(("--set", "--unset"), "KIND=VALUE or KIND of a profile you edit (sandbox-ai approvals profiles show)"),
    ("approvals", "save", "name"): "the name of the profile you keep (letters, digits, spaces and . _ : ( ) + -)",
    # where another agent's model runs in a run with --llm: an agent and a model of the server, or "provider"
    "--llm-for": "AGENT=MODEL (a model of --llm's server: sandbox-ai llm models NAME) or AGENT=provider",
    # logs --connections --id: a request of the log, as its === line names it (the log is not read on a Tab)
    "--id": "a request's CONNECTION.N, as the === line of sandbox-ai logs --connections names it",
    # a search in a start's session files: a pattern and a text you type (session files --search, --text)
    **dict.fromkeys(("--search", "--text"), "a pattern or a text of yours"),
    # sizes, counts, times and numbers you choose
    **dict.fromkeys(("--memory", "--swap", "--cpus", "--pids", "--tmp-size", "--tmp", "--llm-traffic-limit", "--tail", "--limit",
                     "--jobs", "--top", "--interval", "--wait", "--timeout", "--tool-timeout", "--context", "--ttl",
                     "--lines",
                     "--older-than", "--logs-older-than", "--transcripts", "--compact-transcripts", "--since",
                     "--until", "--watch", "--request",
                     "--bootstrap-attempts", "--bootstrap-stall", "--bootstrap-timeout", "--port", "--artex-port", "--llm-via",
                     "--for", "--idle", "--password-fd", "--ask-timeout", "--rate", "--quiet", "--every", "--at",
                     "--cron", "--keep-starts", "--budget", "--expect", "--keep-per-project", "--min-age",
                     "--expect-bytes", "--expect-workspace-bytes",
                     "--checkpoint-every"),
                    # (--for: a DURATION, secrets unlock; --rate, --quiet: notify add's seconds and hours; --every,
                    # --at, --cron: schedule add's times; --budget: USD; --expect: login --from-session's
                    # fingerprint, as shown)
                    "a value you choose"),
    # the launcher's list options (LIST_OPTIONS): one or more in one word, separated by commas or spaces (quoted)
    **dict.fromkeys(("--allow", "--allow-host", "--allow-domain", "--allow-shared-wildcard", "--allow-tcp",
                     "--allow-udp", "--allow-host-port", "--nameserver", "--no-inspect", "--vpn-bypass-tcp"),
                    "addresses you name: one or more, separated by commas or spaces"),
    # addresses, hosts, domains, URLs and networks: anything on the network
    **dict.fromkeys(("--subnet", "--subnet6", "--network", "--ip", "--ip6", "--allow-private",
                     "--podman-url", "--url", "--burp-url", "--endpoint", "--address", "--listen", "--hostname", "--check-url", "--login-server",
                     "--exit-node", "--dns", "--tailnet-allow", "--source", "--ntfy", "--webhook", "--api",
                     "--oauth-client-document"),
                    "an address you name"),
    # a remote MCP server's OAuth client id at its provider and the scopes asked for (mcp add --url, mcp login)
    **dict.fromkeys(("--oauth-client-id", "--client-id", "--oauth-scope"),
                    "your OAuth client id at the provider, or OAuth scopes it lists"),
    # the header a remote MCP server's API key goes in (mcp add --url --api-key)
    "--api-key-header": "an HTTP header name (X-API-Key)",
    # texts and names of your own: a description, a new name, a task, a search
    **dict.fromkeys(("--description", "--email", "--user", "--cairn-goal", "--cairn-hint", "--cairn-origin", "--grep",
                     "--project-name", "--as", "--matcher", "--event", "--location", "--exit-country", "--provider",
                     "--digest", "--version", "--model", "--effort", "--image", "--base", "--from",
                     "--project", "--kind", "--map", "--drop-option", "--observer-actions", "--agents",
                     "--llm-models", "--llm-tools", "--canaries", "--publish", "--cairn-workers", "--gui-screen",
                     "--loop-guard", "--events", "--template", "--language", "--chat", "--phone-id", "--recipient",
                     "--commit", "--push",
                     "--label", "--title",
                     "--ca-of"), "a text or name of your own"),
    ("session", "duplicate", "new"): "the new session's name, of your own",
    ("prompts", "save", "name"): "the new prompt's name, of your own (letters, digits, spaces and . _ : ( ) + -)",
    ("prompts", "copy", "new_name"): "the name of the copy, of your own",
    # folder own: named from --root's folder, which a Tab does not read (the shell's files are those of this folder)
    ("folder", "own", "names"): "a file or folder below --root DIR, named from there",
    # folder list, put and get (the web interface's files of a host): the same - a name below --root's folder
    **dict.fromkeys((("folder", "list", "name"), ("folder", "put", "name"), ("folder", "get", "name")),
                    "a file or folder below --root DIR, named from there"),
    # the package guard: a package of a registry, named by you (never looked up anywhere: not on a Tab either)
    "--allow-package": "a package you name: ECOSYSTEM:NAME[@VERSION]",
    "--package-registry": "a mirror or registry of your own: HOST[/PREFIX]=ECOSYSTEM",
    "--fix-only": "the id of a fix as this start's --fix-plan names it (image:..., mcp:NAME): known only then",
    "--sha256": "the SHA-256 you got for the file (64 hex digits)",
    "--source-sha256": "the source archive's SHA-256 mcp add --build-plan said (64 hex digits)",
    ("packages", "*", "spec"): "a package you name: ECOSYSTEM:NAME[@VERSION]",
    # the DNS blocklists: a name of yours (never looked up anywhere: not on a Tab either)
    ("dns-lists", "*", "domains"): "a domain name you give (sandbox-ai dns-lists check looks it up here, nowhere else)",
    # the secret guard: a kind of value and a host, named by you (sandbox-ai secret-guard status lists the kinds)
    "--allow-send": "a kind of value and a host you name: WHAT@HOST",
    ("secret-guard", "*", "spec"): "a kind of value and a host you name: WHAT@HOST",
    # mcp copy and import: folders of another host, a start running there
    **dict.fromkeys(("--path", "--drop-path"), "a folder the export names (and one of the target host)"),
    "--attach": "a running start of the target host (asked over SSH: not on a Tab)",
    # session memory|files --file: a name of that start's listing (its HOME is read only when asked, never on a Tab)
    "--file": "a file of the start's listing (sandbox-ai session memory|files NAME)",
    # NAME=VALUE pairs, mounts and copies: their parts are yours
    **dict.fromkeys(("--env", "--secret-env", "--api-key", "--mcp-env", "--mcp-limits", "--mcp-mount", "--mcp-service",
                     "--mount",
                     "--copy", "--git-token-env", "--git-token-secret", "--add-os", "--add-npm", "--add-pip",
                     "--remove-os", "--remove-npm", "--remove-pip", "--add-file", "--remove-file", "--role",
                     "--member-model", "--member-llm", "--member-mode"),
                    "NAME=VALUE or a mount of your own"),
    # secrets: never listed - reading their names may ask the keyring to unlock, which a Tab must never do
    **dict.fromkeys(("--secret", "--api-key-secret", "--header-secret", "--account-secret", "--auth-secret",
                     "--auth-key-secret", "--bridge-secret", "--token-secret", "--bot-token-secret",
                     "--webhook-secret", "--endpoint-token", "--from-secret"), "a secret's name (not listed: the keyring)"),
    ("secrets", "*", "name"): "a secret's name (not listed: the keyring)",
    # an SSH key: its name is yours; its targets, host keys and size are text (the key itself is a secret, never listed)
    ("ssh-keys", "add", "name"): "the new key's name (lower case letters, digits, - and _)",
    "--known-host": "a host key as ssh-keyscan prints it: \"HOST KEYTYPE KEY\"",
    "--max-transfer": "a size: 50M, 1G or a number of bytes",
    "--commands": "ask-all, read-free, free, or allowlist FILE (the file of command prefixes)",
    ("secrets", "rename", "old"): "a secret's name (not listed: the keyring)",
    ("secrets", "rename", "new"): "the secret's new name",
    # new names, texts and what runs elsewhere
    ("rename", None, "new"): "the new name", ("images", "new", "name"): "the new variant's name",
    ("images", "build-image", "name"): "the new image's name", ("images", "derive", "name"): "the new image's name",
    ("images", "pull", "reference"): "an image in a registry", ("images", "search", "query"): "a package to look for",
    ("kits", "new-skill", "skill"): "the new skill's name", ("kits", "remove-skill", "skill"): "a skill of that kit",
    ("kits", "add-marketplace", "marketplace"): "the new marketplace's name",
    ("kits", "add-marketplace", "source"): "OWNER/REPO or a URL",
    ("defaults", "set", "value"): "the key's value", ("git-logins", "add", "url"): "a new Git host's URL",
    ("identities", "login", "url"): "a Git host's URL", ("identities", "logout", "url"): "a Git host's URL",
    ("mcp", "copy", "names"): "servers of the source host (asked over SSH: not on a Tab)",
    ("mcp", "image-load", "ref"): "the server's pinned image (mcp copy gives it)",
    ("hosts", "add", "ssh"): "USER@HOST of a new host", "--ssh": "USER@HOST where a host is reached", ("hosts", "run", "args"): "a sandbox-ai command on that host",
    "--value": "NAME=VALUE: a value the bundle withholds", "--rename": "KIND:OLD=NEW: a name of your own",
    "--replace": "KIND:NAME of a part the bundle brings",
    ("team", "post", "task"): "the task, in your words", ("web", "add", "name"): "the new user's name",
    ("notify", "add", "name"): "the channel's name (a new one, or one to replace)",
    ("spend", "raise", "usd"): "how many USD more", ("spend", "set", "usd"): "the limit in USD",
    ("spend", "set", "model"): "a model's name (or the start of its names)",
    ("spend", "set", "values"): "in=USD out=USD [cached=USD write=USD] per million tokens",
    ("notify", "link", "url"): "your web interface's public https URL",
    ("schedule", "add", "start"): "the start: AGENT [OPTIONS] [-- AGENT ARGS], as sandbox-ai AGENT takes it",
    ("schedule", "report", "run"): "a run of the schedule's history (sandbox-ai schedule history NAME)",
    "--close": "the id of a tunnel llm tunnels lists (they are few, and short-lived)",
    ("llm", "clone", "name"): "a new endpoint's name (one not in use: sandbox-ai llm list)",
    **{("ssh-keys", sub, "session"): "a session of the run's SSH proxy (sandbox-ai ssh-keys sessions RUN lists them)"
       for sub in ("watch", "inject", "kill", "replay")},
    ("ssh-keys", "inject", "text"): "the text to type into the session (it is recorded as the human's)",
    "--speed": "how much faster the replay runs (1: as recorded)",
    "--max-idle": "the longest pause of the replay, in seconds",
    # wizard options: the start of an option's name (the project file's editors complete this way), or an option itself
    ("wizard", "options", "prefix"): "the start of an option's name, e.g. --allow (after --: --a...)",
    "--values": "an option of the project file's options list (sandbox-ai wizard options lists them)",
    ("llm", "load", "model"): "a model of that server (asked over the network: not on a Tab)",
    ("llm", "unload", "model"): "a model of that server (asked over the network: not on a Tab)",
    # logs --connections: a part of the answers' media type, a time range of the log (the log is not read on a Tab)
    "--content-type": "a part of the answers' media type (image, json, text/html ...)",
    "--time": "a time range of the log: 10:15-11:00, 10:15-, -11:00, or a day such as 2026-12-19",
    # service restart: a service of the running start (its supervisor is not asked on a Tab); service get --offset
    ("service", "restart", "name"): "the name of a service of the running start (sandbox-ai list)",
    "--offset": "a byte of the file to go on from (service get --json: 4 MiB a time)",
}

# Secrets are not listed: reading their names may ask the keyring to unlock, which a Tab must never do.
VALUES = {"--groups": lambda: ["images", "mcp", "toolchains", "data"],  # install --all, --plan (comma-separated)
          # outdated / update --hosts: HOST,... or all (comma-separated)
          "--hosts": lambda: ["all", *(host_names() or [])],
          # logs --connections' filters (conn_filter: its outcomes; a method and a status class - any status is taken)
          "--method": lambda: ["GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "CONNECT", "TRACE"],
          "--status": lambda: ["1xx", "2xx", "3xx", "4xx", "5xx", "none", "refused"],
          "--outcome": lambda: list(module("conn_filter").OUTCOMES),
          "--protocol": lambda: list(module("conn_filter").PROTOCOLS),  # logs --connections: what a connection spoke
          "--size": lambda: browser_sizes(),  # browser start: its display (any WxH is taken)
          "--home": start_names, "--unpack": start_names, "--detail": start_names,  # gc: a kept start
          "--hide": lambda: hide_globs(),  # the suggested globs (any other is yours)
          # a start's --decide: CATEGORY=VALUE (runtime.DECIDE_CATEGORIES and DECIDE_VALUES: the launcher's own lists)
          "--decide": lambda: [*decide_pairs(), *decide_host_pairs()],
          "--instructions": lambda: prompt_names("instructions"), "--prompt": lambda: prompt_names("task"),  # a start's prompts
          "--pentest-profile": profile_names, "--from-run": run_names,  # a start's profile; profiles save --from-run
          "--ssh-key": lambda: ssh_key_names(),
          "--login": lambda: login_names(),  # a start's named login (sandbox-ai login AGENT --name NAME)
          # --mcp-mount: the server (or * for every one that has the target) and its colon; the rest is yours
          "--mcp-mount": lambda: ["*:", *(f"{name}:" for name in mcp_names() or [])],
          "--kit": kit_names, "--skip-kit": default_kit_names, "--mcp": mcp_names, "--llm": llm_names, "--vpn": vpn_names, "--preset": preset_names, "--dns-lists": dns_list_ids, "--in-list": dns_list_ids,
          "--board": lambda: board_names(),
          "--server": llm_names, "--use-case": use_case_names,  # llm recommend, a start's --use-case
          "--to": lambda: ["local", *(host_names() or [])],  # mcp copy: the target host
          "--category": lambda: list(module("presets").CATEGORIES),  # session preset --category: a preset's category
          "--session": start_names, "--auth-from-session": start_names, "--from-session": start_names,
          "--name": start_names, "--for": start_names, "--host": host_names,
          "--key-to": lambda: [name for name in host_names() or [] if name != "local"],  # llm share: other hosts
          "--helper": lambda: list(AGENTS),
          "--mode": lambda: list(module("modes").NAMES),  # team add-member --mode (the launcher's has its choices)
          "--agent": lambda: list(AGENTS),  # models --agent, presets check --agent
          # The agents of the team image: the launcher's own list says which are not in it.
          "--with": lambda: sorted(agent for agent in AGENTS if agent not in module("agent_sandbox").NOT_IN_TEAM),
          "--identity": lambda: identity_names(), "--image-variant": lambda: variant_names(),
          "--run": lambda: run_names(), "--history": lambda: start_names(), "--from-env": env_names,
          "--toolchain": lambda: toolchain_names(),
          "--service": lambda: service_images(), "--builtin": lambda: service_templates(),

          "--hermes-enable": lambda: hermes_features(), "--qwen-enable": lambda: qwen_features(),
          "--goose-enable": lambda: goose_features(), "--openhands-enable": lambda: openhands_features(), "--nanobot-enable": lambda: nanobot_features(), "--letta-enable": lambda: letta_features(),
          "--opencode2-enable": lambda: opencode2_features(),
          "--pi-enable": lambda: pi_features(), "--omp-enable": lambda: omp_features(), "--vibe-enable": lambda: vibe_features(),
          "--zcode-enable": lambda: zcode_features()}


# A word of a command whose script reads the rest with a parser of its own: (command, word) -> that parser
OWN_PARSERS = {("plugins", "marketplaces"): lambda: module("plugins").marketplaces_parser(),
               ("login", "give"): lambda: module("session_login").give_parser()}


def named(command, sub, dest):
    if (command, sub, dest) in FREE_TEXT and not NAMED.get((command, sub, dest)):
        return []  # (a position typed freely, whatever the command's other NAME positions offer: llm clone's new name)
    function =NAMED.get((command, sub, dest)) or NAMED.get((command, "*", dest))
    return function() if function else []


def is_flag(action):
    return any(name in FLAG_KINDS for name in kinds_of(action))


def provider(command, sub, action):
    """What completes ACTION of COMMAND's parser (SUB: its subcommand): "flag", "commands", "choices", "names",
    "path", "free" (FREE_TEXT: nothing to offer, and why) - or None: a position without completion (a gap)."""
    if is_sub(action):
        return "commands"
    if action.help == lazy("argparse").SUPPRESS:
        return "hidden"
    if action.option_strings and (action.nargs == 0 or is_flag(action)):
        return "flag"
    if action.choices:
        return "choices"
    metavar = str(action.metavar or action.dest or "").upper()
    if action.option_strings:
        if any(option in VALUES for option in action.option_strings) and "DURATION" not in metavar:
            return "names"
        if path_typed(action) or any(hint in metavar for hint in PATH_HINTS) or "--workspace" in action.option_strings:
            return "path"
        return "free" if any(option in FREE_TEXT for option in action.option_strings) else None
    if (command, sub, action.dest) in FREE_TEXT and not (command, sub) in POSITIONS and not NAMED.get((command, sub, action.dest)):
        return "free"  # (a position of its own, whatever the command's other NAME positions offer: llm clone's new name)
    if (command, sub) in POSITIONS or NAMED.get((command, sub, action.dest)) or NAMED.get((command, "*", action.dest)):
        return "names"
    if path_typed(action) or any(hint in metavar for hint in PATH_HINTS):
        return "path"
    if (command, sub, action.dest) in FREE_TEXT or (command, "*", action.dest) in FREE_TEXT:
        return "free"
    return None


def place_of(places, used):
    """(the positional the word after USED words fills, its index in it) - one that takes several words takes
    every word after it - or (None, 0)."""
    for place in places:
        if place.nargs in ("*", "+", REMAINDER):
            return place, used
        if used == 0:
            return place, 0
        used -= 1
    return None, 0


def value_candidates(action, option):
    if action.choices:
        return [str(c) for c in action.choices]
    metavar = str(action.metavar or action.dest or "").upper()
    # (activity --home DIR is a folder; secrets unlock --for DURATION is a time, not a start)
    if option in ("--service", "-sv"):  # NAME[:KEY=VALUE,...]: its KEY is no key file - your images, sandbox-ai's own
        return VALUES["--service"]()
    if option in VALUES and not any(hint in metavar for hint in PATH_HINTS) and "DURATION" not in metavar:
        return VALUES[option]()
    if path_typed(action) or any(hint in metavar for hint in PATH_HINTS) or option in ("--workspace", "-w"):
        return [DIRS] if "DIR" in metavar or option in ("--workspace", "-w", "--state-dir", "--kit-dir") else [FILES]
    return []


COMMA_LISTS = ("--with", "--hosts")  # options whose value is NAME,NAME... (the launcher's --with: companion_list)
BUILD_OPTIONS = ("-pu", "--podman-url", "-p", "--pin", "-u", "--uv", "-n", "--node", "-e", "--extension-only", "--variant")
# update: main.py's UPDATE_HELP (install.sh's options and the update mode's), and `update mode` (updates.py).
UPDATE_OPTIONS = ("--all", "--yes", "--dry-run", "--json", "--newest", "--no-restart", "--hosts",
                  "--check", "--apply", "--install", "--rollback", "--while-running", "--scheduled", "--version",
                  "--source", "--force", "--allow-downgrade", "--user", "--system", "--prefix", "--uninstall", "--help")
UPDATE_MODE_OPTIONS = ("--at", "--source", "--json", "--help")
UPDATE_MODES = ("off", "notify", "download", "auto")


def variant_names():
    """The variants of your images (sandbox-ai images), as `sandbox-ai build` takes them (NAME or NAME@AGENT)."""
    def listed():
        images = module("images")
        found = images.variants()
        return sorted({images.shown_target(name, agent, found) for name, agent in found})
    return quietly(listed)


INTERNAL_COMMANDS = {"bridge-stub"}  # run by sandbox-ai itself (over SSH), not typed: never offered
# sandbox-ai's own options, before the command; --no-color, --color and --debug after any command too
# (main.colour_options, main.debug_option)
GLOBAL_OPTIONS = ("-h", "--help", "-V", "--version", "--color", "--no-color", "-nc", "--debug")
COLOUR_OPTIONS = ("--color", "--no-color")
ANY_COMMAND_OPTIONS = (*COLOUR_OPTIONS, "--debug")
COLOUR_CHOICES = ("auto", "always", "never")


def without_colour_options(done):
    """DONE (the words before the one completed) without sandbox-ai's own colour options (and --debug) before
    "--"."""
    kept, index = [], 0
    stop = done.index("--") if "--" in done else len(done)
    while index < len(done):
        word = done[index]
        if index < stop and (word in ("--no-color", "-nc") and not kept or word in ("--no-color", "--debug")
                             or word.startswith("--color=")):
            index += 1
            continue
        if index < stop and word == "--color" and index + 1 < len(done):
            index += 2
            continue
        kept.append(word)
        index += 1
    return kept


def complete(words):
    """Candidates for the last of WORDS (the words after `sandbox-ai`; the last may be empty)."""
    *done, current = words or [""]
    if done[-1:] == ["--color"] and ("--" not in done):
        return [choice for choice in COLOUR_CHOICES if choice.startswith(current)]
    if current.startswith("--color="):
        return [f"--color={choice}" for choice in COLOUR_CHOICES if choice.startswith(current[len("--color="):])]
    done = without_colour_options(done)
    if not done:
        if current.startswith("-"):
            return sorted(option for option in GLOBAL_OPTIONS if option.startswith(current))
        return sorted(c for c in {*command_names(), *OTHER_COMMANDS} if c.startswith(current) and not c.startswith("_")
                      and c not in INTERNAL_COMMANDS)
    command = done[0]
    if command == "help":  # help COMMAND [SUBCOMMAND]: the commands, then the subcommands of the one named
        if current.startswith("-") or len(done) > 2:
            return []
        if len(done) == 1:
            return complete([current])
        found = snapshot_of(done[1]) if done[1] in command_names() else None
        return sorted(name for name in (subparsers(found) if found is not None else {}) if name.startswith(current))
    if command == "build":  # a script of its own (build_image.sh), no argparse parser: its options and targets
        if current.startswith("-"):
            return sorted(o for o in BUILD_OPTIONS if o.startswith(current))
        if len(done) > 1 and done[-1] in ("--pin", "-p", "--uv", "-u", "--node", "-n", "--podman-url", "-pu"):
            return []  # the value of an option: nothing to offer
        if "--variant" in done[1:] and done[-1] == "--variant":
            return [c for c in variant_names() if c.startswith(current)]
        return [c for c in (*AGENTS, "all", "team", "cairn", "artex", "vpn", "tor", "browser", *variant_names())
                if c.startswith(current)]
    if command == "update":  # (no argparse parser: install.sh takes most of its options)
        if done[1:2] == ["mode"]:
            if current.startswith("-"):
                return [o for o in UPDATE_MODE_OPTIONS if o.startswith(current)]
            return [m for m in UPDATE_MODES if m.startswith(current)] if len(done) == 2 else []
        if current.startswith("-"):
            return [o for o in UPDATE_OPTIONS if o.startswith(current)]
        return ["mode"] if len(done) == 1 and "mode".startswith(current) else []
    if command == "completion":
        if current.startswith("-"):
            return [o for o in ("--no-rc", "--help", *ANY_COMMAND_OPTIONS) if o.startswith(current)]
        if len(done) == 1:
            return [c for c in ("bash", "zsh", "fish", "install") if c.startswith(current)]
        given = [word for word in done[2:] if not word.startswith("-")]
        return [c for c in POSITIONS[("completion", "install")](len(given), given) if c.startswith(current)] \
            if done[1] == "install" else []
    parser = snapshot_of(command)
    if parser is None:
        return [FILES]
    sub, used, expecting, after_dashes, given = None, 0, None, False, []
    rest = done[1:]
    own = quietly(lambda: [OWN_PARSERS[(command, rest[0])]()]) if rest and (command, rest[0]) in OWN_PARSERS else []
    if own:
        parser, sub, rest = own[0], rest[0], rest[1:]
    for word in rest:
        if expecting is not None:
            expecting = None
            continue
        if after_dashes:
            continue
        if word == "--":
            after_dashes = True
            continue
        if word.startswith("-"):
            action = options(parser).get(word.split("=", 1)[0])
            if action is not None and action.nargs != 0 and "=" not in word and not any(
                    name in kinds_of(action) for name in FLAG_KINDS[:-1]):  # (all of them but _VersionAction)
                expecting = action
            continue
        children = subparsers(parser)
        if children and word in children:
            parser, sub, used, given = children[word], word, 0, []
            continue
        used += 1
        given.append(word)
    if after_dashes:
        return [FILES]  # the agent's own arguments
    if expecting is not None:
        option = next(o for o in expecting.option_strings if o.startswith("--")) if any(
            o.startswith("--") for o in expecting.option_strings) else expecting.option_strings[0]
        if option in COMMA_LISTS and "," in current:  # AGENT,AGENT...: the next name after the last comma
            head, _, tail = current.rpartition(",")
            return [f"{head},{c}" for c in value_candidates(expecting, option)
                    if c not in (FILES, DIRS) and c.startswith(tail) and c not in head.split(",")]
        return [c for c in value_candidates(expecting, option) if c in (FILES, DIRS) or c.startswith(current)]
    if current.startswith("-"):
        if "=" in current:
            option, _, partial = current.partition("=")
            action = options(parser).get(option)
            return [f"{option}={c}" for c in (value_candidates(action, option) if action else [])
                    if c not in (FILES, DIRS) and c.startswith(partial)]
        return sorted(o for o in {*options(parser), *ANY_COMMAND_OPTIONS} if o.startswith(current))
    children = subparsers(parser)
    if children:
        return sorted(c for c in children if c.startswith(current))
    candidates = []
    place, index = place_of(positionals(parser), used)
    if (command, sub) in POSITIONS:
        candidates = quietly(lambda: POSITIONS[(command, sub)](index, given))
    elif place is not None and place.choices:
        candidates = [str(choice) for choice in place.choices]
    elif place is not None:
        candidates = named(command, sub, place.dest) or (value_candidates(place, place.dest) if index == 0 or
                                                         place.nargs in ("*", "+") else [])
    return [c for c in dict.fromkeys(candidates) if c in (FILES, DIRS) or c.startswith(current)]


# --- the shell scripts ------------------------------------------------------------------------------------

BASH = r'''# sandbox-ai completion for bash (sandbox-ai completion bash)
_sandbox_ai() {
    local current="${COMP_WORDS[COMP_CWORD]}" line word rest="${COMP_LINE:0:COMP_POINT}" spaced prefix i
    local -a words=()
    # bash splits a word at = and : (COMP_WORDBREAKS): the pieces the line has without a space between them are one
    # word again (--color=al, nas:web), and what stands before the piece being completed is left out of each answer
    for ((i = 1; i <= COMP_CWORD; i++)); do
        word="${COMP_WORDS[i]}"
        spaced=1
        if [[ -n "$rest" ]]; then
            [[ $i -eq 1 ]] && rest="${rest#*"${COMP_WORDS[0]}"}"
            spaced=0
            while [[ "$rest" == [[:space:]]* ]]; do rest="${rest:1}"; spaced=1; done
            rest="${rest:${#word}}"
        fi
        if [[ $spaced -eq 0 && ${#words[@]} -gt 0 ]]; then
            words[${#words[@]}-1]+="$word"
        else
            words+=("$word")
        fi
    done
    word="${words[${#words[@]}-1]}"
    current="${word##*[=:]}"  # (what readline replaces: after the word's last = or :)
    prefix="${word%"$current"}"
    COMPREPLY=()
    while IFS= read -r line; do
        case "$line" in
            __files__) COMPREPLY+=($(compgen -f -- "$current")); compopt -o filenames 2>/dev/null ;;
            __dirs__) COMPREPLY+=($(compgen -d -- "$current")); compopt -o filenames 2>/dev/null ;;
            *) COMPREPLY+=("${line#"$prefix"}") ;;
        esac
    done < <(SANDBOX_AI_NO_DEPRECATION=1 command sandbox-ai __complete -- "${words[@]}" 2>/dev/null)
}
complete -o default -F _sandbox_ai sandbox-ai
'''

ZSH = r'''#compdef sandbox-ai
# sandbox-ai completion for zsh (sandbox-ai completion zsh)
_sandbox_ai() {
    local -a found words_before
    local line
    words_before=("${(@)words[2,CURRENT-1]}" "${words[CURRENT]}")
    found=("${(@f)$(SANDBOX_AI_NO_DEPRECATION=1 command sandbox-ai __complete -- "${words_before[@]}" 2>/dev/null)}")
    if (( ${found[(I)__dirs__]} )); then
        _files -/
    elif (( ${found[(I)__files__]} )); then
        _files
    elif (( ${#found} )) && [[ -n "${found[1]}" ]]; then
        compadd -Q -- "${found[@]}"
    fi
}
if [[ "${zsh_eval_context[-1]}" == loadautofunc ]]; then
    _sandbox_ai "$@"
else
    compdef _sandbox_ai sandbox-ai
fi
'''

FISH = r'''# sandbox-ai completion for fish (sandbox-ai completion fish)
function __sandbox_ai_complete
    set -l words (commandline -opc)[2..-1] (commandline -ct)
    for line in (env SANDBOX_AI_NO_DEPRECATION=1 sandbox-ai __complete -- $words 2>/dev/null)
        switch $line
            case __files__
                __fish_complete_path (commandline -ct)
            case __dirs__
                __fish_complete_directories (commandline -ct)
            case '*'
                echo $line
        end
    end
end
complete -c sandbox-ai -f -a '(__sandbox_ai_complete)'
'''

SCRIPTS = {"bash": BASH, "zsh": ZSH, "fish": FISH}


def data_home():
    Path = path_class()
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")


def config_home():
    Path = path_class()
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")


def targets():
    """Where each shell finds them without a line in its rc file (zsh needs its fpath: install.sh adds it)."""
    return {"bash": data_home() / "bash-completion/completions/sandbox-ai",
            "zsh": data_home() / "zsh/site-functions/_sandbox-ai",
            "fish": config_home() / "fish/completions/sandbox-ai.fish"}


def install(shells=None, out=print):
    written = []
    for shell, path in targets().items():
        if shells and shell not in shells:
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.is_symlink():
            raise ValueError(f"{path} is a symlink; remove it first")
        path.write_text(SCRIPTS[shell])
        written.append(path)
        out(f"{shell + ':':<5} {short(path)}")  # (~ for your HOME and the paths in one column, as below: review R4)
    return written


# The rc files' block (bash, zsh): it loads the completion in every new shell - for a bash without the
# bash-completion package and a zsh whose fpath lacks the folder. install.sh's own block ("# >>> sandbox-ai >>>")
# does the same with the PATH: a file that has it gets no second one.
RC_BEGIN, RC_END = "# >>> sandbox-ai completion >>>", "# <<< sandbox-ai completion <<<"
INSTALL_BLOCK = "# >>> sandbox-ai >>>"


def rc_files(shells=None):
    """{shell: rc file} the block goes into: ~/.bashrc (on macOS only when there is one; bash reads ~/.bash_profile
    at login there), ~/.zshrc when there is one or zsh is your shell."""
    home = path_class().home()
    found = {}
    if not shells or "bash" in shells:
        if sys.platform == "darwin":
            for name in (".bashrc", ".bash_profile"):
                if (home / name).is_file():
                    found["bash"] = home / name
                    break
        else:
            found["bash"] = home / ".bashrc"
    if (not shells or "zsh" in shells) and ((home / ".zshrc").is_file() or
                                            os.environ.get("SHELL", "").endswith("/zsh")):
        found["zsh"] = home / ".zshrc"
    return found


def rc_block():
    import shlex
    bash, zsh = targets()["bash"], targets()["zsh"]
    return (f"{RC_BEGIN}\n"
            "# added by sandbox-ai completion install (remove these lines to stop it)\n"
            f'if [ -n "${{BASH_VERSION:-}}" ] && [ -r {shlex.quote(str(bash))} ]; then\n'
            f"  complete -p sandbox-ai >/dev/null 2>&1 || . {shlex.quote(str(bash))}\n"
            f'elif [ -n "${{ZSH_VERSION:-}}" ] && [ -d {shlex.quote(str(zsh.parent))} ]; then\n'
            f"  fpath=({shlex.quote(str(zsh.parent))} $fpath)\n"
            f"  if typeset -f compdef >/dev/null 2>&1; then . {shlex.quote(str(zsh))}; fi\n"
            "fi\n"
            f"{RC_END}\n")


def add_rc_block(path):
    """The block at the end of the rc file PATH, written in place (a link into a dotfiles repository stays one); True
    when it was added - False when PATH has it, or install.sh's block, already."""
    try:
        text = path.read_text(encoding="utf-8", errors="surrogateescape")
    except FileNotFoundError:
        text = ""
    lines = {line.rstrip() for line in text.splitlines()}
    if RC_BEGIN in lines or INSTALL_BLOCK in lines:
        return False
    with open(path, "a", encoding="utf-8", errors="surrogateescape") as stream:
        stream.write(("\n" if text and not text.endswith("\n") else "") + rc_block())
    return True


def short(path):
    home = str(path_class().home())
    return "~" + str(path)[len(home):] if str(path).startswith(home + "/") else str(path)


def running_shell_line(written):
    """What a terminal open now runs to have it: a program cannot change a shell that already runs."""
    shell = os.environ.get("SHELL", "").rsplit("/", 1)[-1]
    chosen = targets().get(shell) or targets()["bash"]
    if chosen not in written:
        chosen = written[0]
    return (f"In a terminal open now run: source {short(chosen)} (new terminals load it themselves; a program "
            "cannot change a shell that already runs)")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    if argv[:1] == ["__complete"]:
        words = argv[2:] if argv[1:2] == ["--"] else argv[1:]
        for candidate in complete(words):
            print(candidate)
        return 0
    if len(argv) == 1 and argv[0] in SCRIPTS:  # the script of a shell: what the parser below would make of it
        sys.stdout.write(SCRIPTS[argv[0]])
        return 0
    argparse = lazy("argparse")
    parser = argparse.ArgumentParser(prog="sandbox-ai completion", description=__doc__.split("\n\n")[0])
    parser.add_argument("shell", choices=["bash", "zsh", "fish", "install"])
    parser.add_argument("only", nargs="*", default=[], help="with install: these shells only")
    parser.add_argument("--no-rc", action="store_true",
                        help="with install: leave ~/.bashrc and ~/.zshrc alone (install.sh keeps them itself)")
    a = parser.parse_intermixed_args(argv)  # (install --no-rc bash: the shells after the option too)
    if any(shell not in SCRIPTS for shell in a.only):
        parser.error("the shells are bash, zsh and fish")
    if a.shell == "install":
        try:
            written = install(a.only or None)
            added = [] if a.no_rc else [path for path in rc_files(a.only or None).values() if add_rc_block(path)]
        except (ValueError, OSError) as exc:
            print(f"sandbox-ai completion: {exc}", file=sys.stderr)
            return 1
        for path in added:
            print(f"{short(path)}: a marked block loads it in every new shell")
        if written:  # (on a terminal within its width: completion's stdout is not main's FittedOut, it prints scripts)
            line = running_shell_line(written)
            print("\n".join(module("textout").fit(line)) if sys.stdout.isatty() else line)
        return 0
    sys.stdout.write(SCRIPTS[a.shell])
    return 0


if __name__ == "__main__":
    sys.exit(main())
