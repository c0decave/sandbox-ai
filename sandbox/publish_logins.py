#!/usr/bin/env python3
"""sandbox-ai publish-logins: your package registries' and forges' logins, used by the connection proxy, never
inside the sandbox.

  sandbox-ai publish-logins add KIND --secret NAME [--url URL]   a login: the token is the secret NAME
  sandbox-ai publish-logins list [--json]                         the logins (kinds, hosts, secret names)
  sandbox-ai publish-logins edit KIND [--secret NAME] [--url URL] change a login: which secret, which server
  sandbox-ai publish-logins remove KIND
  sandbox-ai publish-logins check [KIND]                          whether each login's secret is there
  sandbox-ai publish-logins kinds                                 what each kind opens, sets and asks about
  sandbox-ai publish-logins give RUN KIND                         why a running sandbox cannot be given one, and what to do

KIND is npm, pypi, testpypi, crates, gitlab or github. --url names another server of that kind (a private npm
registry, your GitLab, GitHub Enterprise). Keep the token first: sandbox-ai secrets set NAME.

A start uses them only when it says so: sandbox-ai AGENT --publish pypi,npm. Then the sandbox can reach that
kind's upload and API hosts, the agent's tools get their usual variables (TWINE_PASSWORD, UV_PUBLISH_TOKEN,
CARGO_REGISTRY_TOKEN, NPM_TOKEN with an npmrc, GITLAB_TOKEN, GH_TOKEN) holding only a placeholder, and the proxy
puts the token in its place on the wire, only in a credential header of HTTPS requests to that kind's hosts
(PyPI's Basic login too). Every request that publishes, changes a release or takes something back (an upload, an
npm publish or unpublish, a crate yank, a GitHub or GitLab release, a file written through the API, which a push's
privacy check would not see) is asked first; with --ask off it is refused. Answers of those hosts reach the agent
with the token masked.

`edit` changes a login in place (--url default: back to the service's public server); the token itself is the
secret's (sandbox-ai secrets set NAME replaces its value). It is for the starts from then on: a publish login
cannot be given to a sandbox that runs (its tools' variables are set at the start, and the questions before every
upload are its start's rules), so a running one needs a restart with --publish KIND (sandbox-ai resume NAME
--restart --publish KIND); `give RUN KIND` says so for a run, with the way to give the token alone as an API key.

The list is ~/.config/sandbox-ai/publish-logins.json (mode 0600): kinds, hosts and secret names, no tokens.
Git pushes are sandbox-ai git-logins. Standard library only.
"""
import argparse
import contextlib
import importlib.util
import json
import os
from pathlib import Path
import re
import sys
import urllib.parse
import threading

LOADING = threading.RLock()  # the lazily loaded helper modules below

HERE = Path(__file__).resolve().parent


_filelock = None


def textout():
    """textout.py beside this file (tables, state colours; colour only for a terminal): the one copy of this process."""
    loaded = sys.modules.get("sandbox_ai_textout")
    if loaded is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_textout", HERE / "textout.py")
        made = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(made)
        loaded = sys.modules.setdefault("sandbox_ai_textout", made)
    return loaded


def settings_lock(file):
    """The lock of a read-modify-write of the settings file FILE (filelock.py): commands that run at the same time
    never lose each other's change."""
    global _filelock
    if _filelock is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_filelock", HERE / "filelock.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        _filelock = loaded
    return _filelock.locked(file)
SECRET = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,63}")
HOST = re.compile(r"(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z][a-z0-9-]{0,62}")
WRITES = ["POST", "PUT", "PATCH", "DELETE"]


def placeholder(kind):
    # pypi and testpypi share one: TWINE_PASSWORD then works for either, each host gets its own token.
    return f"sandbox-ai-publish-placeholder-{'pypi' if kind in ('pypi', 'testpypi') else kind}"


# A GraphQL request that is not a plain query: every one except a JSON object whose "query" is a text without the
# word mutation (GraphQL has no escapes in names, so a mutation's keyword is always there as written; a batch, a
# body that is no JSON or a key given twice is unknown, so asked).
GRAPHQL_MUTATION = {"not": {"type": "object", "properties": {"query": {"type": "string", "not": {"glob": "*mutation*"}}}}}
# A body that may make a repository public: anything but an object whose visibility fields (if any) keep it private.
MADE_PUBLIC_GITHUB = {"not": {"type": "object", "properties": {
    "private": {"optional": True, "const": True}, "visibility": {"optional": True, "enum": ["private"]}}}}
MADE_PUBLIC_GITLAB = {"not": {"type": "object", "properties": {
    "visibility": {"optional": True, "enum": ["private"]}}}}


# What each kind is: its hosts (the first is the one --url replaces), how the token goes on the wire
# ("header": in place of the placeholder in a credential header; "basic": inside a Basic login), the agent's
# variables (VALUE "{placeholder}" or a fixed text) and the requests that are asked.
KINDS = {
    "npm": {"title": "npm registry (npm publish, unpublish, dist-tag)", "hosts": ["registry.npmjs.org"],
            "wire": "header", "env": {"NPM_TOKEN": "{placeholder}"}, "npmrc": True,
            "ask": [{"methods": ["PUT", "DELETE", "PATCH"], "path": "/**", "reason": "publishes, changes or "
                     "unpublishes a package on {host}"}]},
    "pypi": {"title": "PyPI uploads (twine, uv publish, poetry, hatch, flit)", "hosts": ["upload.pypi.org"],
             "wire": "basic",
             "env": {"TWINE_USERNAME": "__token__", "TWINE_PASSWORD": "{placeholder}", "UV_PUBLISH_TOKEN": "{placeholder}",
                     "POETRY_PYPI_TOKEN_PYPI": "{placeholder}", "HATCH_INDEX_USER": "__token__",
                     "HATCH_INDEX_AUTH": "{placeholder}", "FLIT_USERNAME": "__token__", "FLIT_PASSWORD": "{placeholder}"},
             "ask": [{"methods": ["POST"], "path": "/legacy/**", "reason": "uploads a release to {host}"}]},
    "testpypi": {"title": "TestPyPI uploads", "hosts": ["test.pypi.org"], "wire": "basic",
                 "env": {"TWINE_USERNAME": "__token__", "TWINE_PASSWORD": "{placeholder}",
                         "UV_PUBLISH_TOKEN": "{placeholder}", "POETRY_PYPI_TOKEN_TESTPYPI": "{placeholder}"},
                 "ask": [{"methods": ["POST"], "path": "/legacy/**", "reason": "uploads a release to {host}"}]},
    "crates": {"title": "crates.io (cargo publish, yank, owner)", "hosts": ["crates.io"], "wire": "header",
               "env": {"CARGO_REGISTRY_TOKEN": "{placeholder}"},
               "ask": [{"methods": WRITES, "path": "/api/v1/crates/**", "reason": "publishes, yanks or changes "
                        "the owners of a crate on {host}"}]},
    "gitlab": {"title": "GitLab API (glab, packages, releases)", "hosts": ["gitlab.com"], "wire": "header",
               "env": {"GITLAB_TOKEN": "{placeholder}"},
               # A project is named by its number or its path (group%2Fsub%2Fproject, glab's way: decoded, several
               # segments - hence ** for it).
               "ask": [{"methods": WRITES, "path": ["/api/v4/projects/**/packages/**",
                                                    "/api/v4/projects/**/releases/**",
                                                    "/api/v4/projects/**/repository/files/**",
                                                    "/api/v4/projects/**/repository/commits/**",
                                                    "/api/v4/projects/**/uploads/**", "/api/v4/snippets/**",
                                                    "/api/v4/projects/**/snippets/**"],
                        "reason": "publishes on {host} (a package, a release, a file or commit the push's privacy "
                                  "check does not see, a snippet)"},
                       {"methods": WRITES, "path": "/api/graphql", "body": GRAPHQL_MUTATION,
                        "reason": "changes something on {host} through its GraphQL API (commitCreate writes files "
                                  "the push's privacy check does not see)"},
                       {"methods": ["PUT", "POST"], "path": "/api/v4/projects/**", "body": MADE_PUBLIC_GITLAB,
                        "reason": "changes a project's visibility on {host} (a public one publishes all of it)"},
                       {"methods": ["PUT", "POST"], "path": "/api/v4/projects/**",
                        "query": {"visibility": {"not": {"enum": ["private"]}}},
                        "reason": "changes a project's visibility on {host} (a public one publishes all of it)"}]},
    "github": {"title": "GitHub API (gh, releases, packages)", "hosts": ["api.github.com", "uploads.github.com"],
               "wire": "header", "env": {"GH_TOKEN": "{placeholder}"},
               # (/repositories/ID/...: a repository by its number, as GitHub's own links name it)
               "ask": [{"methods": WRITES, "path": ["/repos/*/*/releases/**", "/repos/*/*/contents/**",
                                                    "/repos/*/*/git/**", "/repositories/*/releases/**",
                                                    "/repositories/*/contents/**", "/repositories/*/git/**",
                                                    "/gists/**", "/user/packages/**", "/orgs/*/packages/**"],
                        "reason": "publishes on {host} (a release, a file or commit the push's privacy check does not "
                                  "see, a gist, a package)"},
                       {"methods": WRITES, "path": ["/graphql", "/api/graphql"], "body": GRAPHQL_MUTATION,
                        "reason": "changes something on {host} through its GraphQL API (createCommitOnBranch writes "
                                  "files the push's privacy check does not see)"},
                       {"methods": ["PATCH", "POST", "PUT"], "path": ["/repos/*/*", "/repositories/*"],
                        "body": MADE_PUBLIC_GITHUB,
                        "reason": "changes a repository's visibility on {host} (a public one publishes all of it)"},
                       {"host": 1, "methods": WRITES, "path": "/**", "reason": "uploads a release asset to {host}"},
                       {"own": True, "methods": WRITES, "path": "/api/uploads/**",
                        "reason": "uploads a release asset to {host}"}],
               # GitHub Enterprise (a server of your own) answers its REST API below /api/v3, its uploads below
               # /api/uploads: each path above holds there too.
               "own_prefix": "/api/v3"},
}
_launcher = None


def launcher():
    global _launcher
    if _launcher is None:
        spec = importlib.util.spec_from_file_location("agent_sandbox_for_publish_logins", HERE / "agent_sandbox.py")
        with LOADING:  # published only once loaded: another thread never sees a half-made module
            if _launcher is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _launcher = loaded
    return _launcher


def path():
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "sandbox-ai" / "publish-logins.json"


def server_host(kind, url):
    """The host of KIND's server URL (https only, no path beyond /, no port): ValueError otherwise."""
    if kind not in KINDS:
        raise ValueError(f"no kind {kind!r}; kinds: {', '.join(KINDS)}")
    if url is None:
        return KINDS[kind]["hosts"][0]
    parts = urllib.parse.urlsplit(url)
    host = (parts.hostname or "").rstrip(".").lower()
    try:
        port = parts.port
    except ValueError:
        port = -1
    if parts.scheme != "https" or not HOST.fullmatch(host) or port not in (None, 443) or parts.username \
            or parts.password or parts.path not in ("", "/") or parts.query or parts.fragment:
        raise ValueError(f"--url is https://HOST (a host name, port 443, no path): {url!r}")
    return host


def load():
    """[{"kind", "host", "secret"}] of the list ([] without one); ValueError for a damaged or unsafe file."""
    file = path()
    try:
        info = os.lstat(file)
    except FileNotFoundError:
        return []
    if not os.path.isfile(file) or os.path.islink(file) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise ValueError(f"{file} must be a regular file of yours with mode 0600")
    try:
        data = json.loads(file.read_text())
    except RecursionError:  # (nested deeper than Python reads: damaged)
        raise ValueError(f"{file}: not valid JSON (nested too deeply)") from None
    except (OSError, ValueError) as exc:
        raise ValueError(f"{file}: {exc}") from None
    logins = data.get("logins") if isinstance(data, dict) and data.get("version") == 1 else None
    if not isinstance(logins, list):
        raise ValueError(f"{file}: version 1 with a list of logins")
    for entry in logins:
        if not (isinstance(entry, dict) and isinstance(entry.get("kind"), str) and entry["kind"] in KINDS and isinstance(entry.get("host"), str)
                and HOST.fullmatch(entry["host"]) and isinstance(entry.get("secret"), str)
                and SECRET.fullmatch(entry["secret"])):
            raise ValueError(f"{file}: each login is {{kind, host, secret}}")
    return logins


def save(logins):
    file = path()
    file.parent.mkdir(parents=True, exist_ok=True)
    # A name of its own each time, gone again when the write fails: one left behind (a full disk, a kill) by this
    # PID never refuses a later save.
    temporary = file.with_name(f".{file.name}.{os.getpid()}-{os.urandom(4).hex()}")
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
    try:
        with os.fdopen(fd, "w") as stream:
            json.dump({"version": 1, "logins": logins}, stream, indent=2)
        os.replace(temporary, file)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def hosts_of(kind, host):
    """The hosts a KIND login with its first host HOST covers (GitHub Enterprise has no uploads host of its own)."""
    defaults = KINDS[kind]["hosts"]
    if host == defaults[0]:
        return list(defaults)
    return [host]


def kinds_value(values):
    """The kinds of --publish KIND[,KIND] (repeatable), each once, in order; ValueError for an unknown one."""
    kinds = []
    for value in values or []:
        for part in value.split(","):
            part = part.strip().lower()
            if not part:
                continue
            if part not in KINDS:
                raise ValueError(f"--publish: no kind {part!r}; kinds: {', '.join(KINDS)}")
            if part not in kinds:
                kinds.append(part)
    return kinds


def selected(kinds, logins=None):
    """[(login, KINDS entry)] for KINDS (from --publish); ValueError naming a kind without a login."""
    logins = load() if logins is None else logins
    by_kind = {entry["kind"]: entry for entry in logins}
    found = []
    for kind in kinds:
        if kind not in by_kind:
            raise ValueError(f"--publish {kind}: no login; add one with: sandbox-ai publish-logins add {kind} "
                             f"--secret NAME (after sandbox-ai secrets set NAME)")
        found.append((by_kind[kind], KINDS[kind]))
    return found


def environment(kinds, logins=None):
    """{variable: value} the agent gets for KINDS: placeholders and fixed user names, never a token."""
    env = {}
    for login, spec in selected(kinds, logins):
        for name, value in spec["env"].items():
            env[name] = value.format(placeholder=placeholder(login["kind"]))
    return env


def npmrc(kinds, logins=None):
    """The npm configuration for --publish npm (its registry's token from $NPM_TOKEN), or None."""
    for login, spec in selected(kinds, logins):
        if spec.get("npmrc"):
            return f"//{login['host']}/:_authToken=${{NPM_TOKEN}}\n"
    return None


def proxy_entries(kinds, get, logins=None):
    """proxy.json's "api_keys" entries for KINDS: per host the placeholder and the token (GET reads the secret
    store); ValueError for a secret that is not kept or not usable in a header."""
    entries = []
    for login, spec in selected(kinds, logins):
        token = get(login["secret"])
        if token is None:
            raise ValueError(f"--publish {login['kind']}: no secret {login['secret']}; keep one with: "
                             f"sandbox-ai secrets set {login['secret']}")
        if not token or any(ord(c) < 33 or ord(c) == 127 for c in token):
            raise ValueError(f"--publish {login['kind']}: the secret {login['secret']} is not usable in a header")
        for host in hosts_of(login["kind"], login["host"]):
            entries.append({"host": host, "port": 443, "name": f"publish:{login['kind']}",
                            "placeholder": placeholder(login["kind"]), "key": token,
                            **({"basic": True} if spec["wire"] == "basic" else {})})
    return entries


def rules(kinds, logins=None):
    """The ruleset "publish" for KINDS: every request that publishes is asked (None without kinds)."""
    http = []
    for login, spec in selected(kinds, logins):
        hosts = hosts_of(login["kind"], login["host"])
        own = login["host"] != spec["hosts"][0]
        for index, rule in enumerate(spec["ask"], 1):
            if rule.get("own") and not own:
                continue
            paths = [rule["path"]] if isinstance(rule["path"], str) else list(rule["path"])
            if own and spec.get("own_prefix"):
                paths += [spec["own_prefix"] + path for path in paths if not path.startswith("/api/")]
            if isinstance(rule.get("host"), int):
                if rule["host"] >= len(hosts):
                    continue  # GitHub Enterprise: no uploads host of its own
                host = hosts[rule["host"]]
            else:
                host = hosts[0]
            http.append({"id": f"publish-{login['kind']}-{index}", "host": host, "methods": rule["methods"],
                         "path": paths if len(paths) > 1 else paths[0],
                         **{key: rule[key] for key in ("query", "body") if key in rule},
                         "decision": "ask", "reason": rule["reason"].format(host=host)})
    return {"version": 1, "description": "--publish: every request that publishes is asked", "http": http} if http \
        else None


def plan(kinds, logins=None):
    """What --publish does, for the dry run: kinds, hosts, variables and secret names, never a token."""
    return [{"kind": login["kind"], "hosts": hosts_of(login["kind"], login["host"]), "secret": login["secret"],
             "variables": sorted(spec["env"])} for login, spec in selected(kinds, logins)]


def help_style(prog):
    """The layout of this command's help, the one of every command with subcommands (helpstyle.py)."""
    loaded = sys.modules.get("sandbox_ai_helpstyle")
    if loaded is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_helpstyle", HERE / "helpstyle.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        sys.modules["sandbox_ai_helpstyle"] = loaded
    return loaded.CommandsFormatter(prog)


def main(argv, out=print):
    p = argparse.ArgumentParser(prog="sandbox-ai publish-logins", description=__doc__.split("\n\n")[0],
                                formatter_class=help_style, allow_abbrev=False,
                                epilog="\n\n".join(__doc__.split("\n\n")[1:5]))
    commands = p.add_subparsers(dest="command", required=True)
    added = commands.add_parser("add", help="a login: the token is the secret NAME")
    added.add_argument("kind", choices=sorted(KINDS))
    added.add_argument("--secret", required=True, metavar="NAME", help="the secret (sandbox-ai secrets) holding the access token")
    added.add_argument("--url", metavar="URL", help="the server's URL (default: the service's public one)")
    listing = commands.add_parser("list", help="the logins (kinds, hosts, secret names)")
    listing.add_argument("--json", action="store_true", help="print the result as JSON (for programs)")
    edited = commands.add_parser("edit", help="change a login: which secret, which server",
                                 description="Change the login of KIND in place: --secret which secret holds the "
                                             "token, --url its server (default: the service's public one). For the "
                                             "starts from then on; a sandbox that runs needs a restart with "
                                             "--publish KIND.")
    edited.add_argument("kind", choices=sorted(KINDS))
    edited.add_argument("--secret", metavar="NAME", help="the secret (sandbox-ai secrets) holding the access token")
    edited.add_argument("--url", metavar="URL", help="the server's URL (default: back to the service's public one)")
    removed = commands.add_parser("remove", help="forget a login")
    removed.add_argument("kind", choices=sorted(KINDS))
    checked = commands.add_parser("check", help="whether each login's secret is there")
    checked.add_argument("kind", nargs="?", choices=sorted(KINDS))
    commands.add_parser("kinds", help="what each kind opens, sets and asks about")
    given = commands.add_parser("give", help="a running sandbox cannot be given a publish login: why, and what to do",
                                description="A publish login is set up when a sandbox starts (--publish KIND): its "
                                            "tools' variables hold the placeholder from the start, and the "
                                            "questions before every upload are rules of that start. Neither can be "
                                            "given to a sandbox that runs, so this command gives nothing: it says "
                                            "so for RUN, with the restart that brings the login and the way to "
                                            "give the token alone as an API key (without the questions).")
    given.add_argument("run")
    given.add_argument("kind", choices=sorted(KINDS))
    args = p.parse_args(argv)
    if args.command == "give":
        return give_refusal(args.run, args.kind)
    try:
        with settings_lock(path()) if args.command in ("add", "edit", "remove") else contextlib.nullcontext():
            return run_command(args, out)
    except ValueError as exc:  # the lock not taken in time
        print(f"sandbox-ai publish-logins: {exc}", file=sys.stderr)
        return 1


def give_refusal(run, kind):
    """`publish-logins give RUN KIND`: never given (exit status 1) - why, for the run named as sandbox-ai list names
    it, and the two ways that work."""
    printable = launcher().printable
    shown, name = printable(run), printable(run)
    try:
        spec = importlib.util.spec_from_file_location("sandbox_ai_net_for_publish_logins", HERE / "net.py")
        net = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(net)
        net._launcher_source = launcher
        record = net.choose(net.running(), run, command="publish-logins give")
        shown, name = net.who(record, run), printable(str(net.label(record.get("run") or run, record)))
    except (ValueError, OSError) as exc:
        print(f"sandbox-ai publish-logins: {exc}", file=sys.stderr)
        return 1
    login = next((entry for entry in load() if entry["kind"] == kind), None)
    host = (login or {}).get("host") or KINDS[kind]["hosts"][0]
    variable = next(name_ for name_, value in KINDS[kind]["env"].items() if "{placeholder}" in value)
    secret = (login or {}).get("secret") or "NAME"
    print(f"sandbox-ai publish-logins: {shown} cannot be given the publish login {kind} while it runs: its tools' "
          f"variables ({', '.join(sorted(KINDS[kind]['env']))}) are set when a sandbox starts, and the questions "
          f"before every upload are rules of that start. Restart it with the login: sandbox-ai resume {name} "
          f"--restart --publish {kind}. The token alone, without those questions, as an API key of the running "
          f"sandbox: sandbox-ai secrets give {name} {secret} --api-key {host} --as {variable}", file=sys.stderr)
    # (the restart with the login: asked once on a terminal, No first, and run right here - dead-end r9)
    status = launcher().FIXES.restart_offered(None, words=["resume", name, "--restart", "--publish", kind])
    return 1 if status is None else status


def secret_name(name, nothing):
    """NAME when it is a valid secret name; else, asked once on a terminal, its nearest valid one (secret_store's
    name_offered); without a terminal the refusal names it (dead-end round R25)."""
    if SECRET.fullmatch(name):
        return name
    return launcher().load_secret_store_module().name_offered(name, nothing)


def run_command(args, out):
    """One command of main (the changing ones under the file's lock, from reading it to writing it back)."""
    try:
        if args.command == "kinds":
            textout().table(["KIND", "HOSTS", "WHAT"],
                            [[kind, ", ".join(spec["hosts"]), f"{spec['title']}; variables {', '.join(sorted(spec['env']))}"]
                             for kind, spec in KINDS.items()], out=out, indent=0)
            return 0
        logins = load()
        if args.command == "add":
            host = server_host(args.kind, args.url)
            args.secret = secret_name(args.secret, "nothing was added")
            logins = [e for e in logins if e["kind"] != args.kind] + [
                {"kind": args.kind, "host": host, "secret": args.secret}]
            save(logins)
            out(f"{args.kind}: {', '.join(hosts_of(args.kind, host))} with the secret {args.secret}; "
                f"a start uses it with --publish {args.kind}")
            if launcher().load_secret_store_module().get(args.secret) is None and not \
                    launcher().FIXES.secret_offered(args.secret):  # (asked on a terminal: kept right there)
                out(f"note: the secret {args.secret} is not kept yet: sandbox-ai secrets set {args.secret}")
            return 0
        if args.command == "edit":
            entry = next((e for e in logins if e["kind"] == args.kind), None)
            if entry is None:
                raise ValueError(f"no login for {args.kind} (sandbox-ai publish-logins list)")
            if args.secret is None and args.url is None:
                raise ValueError("nothing to change: give --secret NAME or --url URL (default: back to the "
                                 "service's public server)")
            if args.secret is not None:
                args.secret = secret_name(args.secret, "nothing was changed")
            before = dict(entry)
            if args.url is not None:
                entry["host"] = server_host(args.kind, None if args.url == "default" else args.url)
            if args.secret is not None:
                entry["secret"] = args.secret
            if entry == before:
                out(f"{args.kind}: unchanged (it is that already)")
                return 0
            save(logins)
            textout().prose(f"{args.kind}: {', '.join(hosts_of(args.kind, entry['host']))} with the secret "
                            f"{entry['secret']}; a start uses it with --publish {args.kind}", out=out)
            if launcher().load_secret_store_module().get(entry["secret"]) is None and not \
                    launcher().FIXES.secret_offered(entry["secret"]):  # (asked on a terminal: kept right there)
                out(f"note: the secret {entry['secret']} is not kept yet: sandbox-ai secrets set {entry['secret']}")
            textout().prose(f"note: this is for the starts from now on; a sandbox that runs with --publish {args.kind} "
                            "keeps the login it was started with until it is restarted (sandbox-ai resume NAME "
                            "--restart)", out=out)
            return 0
        if args.command == "list":
            if args.json:
                out(json.dumps(logins, indent=2))
            else:
                if logins:
                    textout().table(["KIND", "HOSTS", "SECRET"],
                                    [[entry["kind"], ", ".join(hosts_of(entry["kind"], entry["host"])), entry["secret"]]
                                     for entry in logins], out=out, indent=0)
                else:
                    textout().prose("no publish logins; add one with: sandbox-ai publish-logins add KIND --secret NAME",
                                    out=out)
            return 0
        if args.command == "remove":
            kept = [e for e in logins if e["kind"] != args.kind]
            if len(kept) == len(logins):
                raise ValueError(f"no login for {args.kind}")
            save(kept)
            out(f"{args.kind}: removed")
            return 0
        store, rows = launcher().load_secret_store_module(), []
        for entry in logins:
            if args.kind and entry["kind"] != args.kind:
                continue
            ok = store.get(entry["secret"]) is not None or (  # (kept right here, asked on a terminal - round R15)
                launcher().FIXES.secret_offered(entry["secret"], f"the publish login {entry['kind']}")
                and store.get(entry["secret"]) is not None)
            rows.append([entry["kind"], entry["secret"], "ok" if ok else "missing"])
        if not rows:
            textout().prose(f"no publish login{' for ' + args.kind if args.kind else 's'}; add one with: sandbox-ai "
                            "publish-logins add KIND --secret NAME", out=out)
            return 1 if args.kind else 0
        t = textout()
        t.table(["KIND", "SECRET", "STATE"], [row[:2] + [t.state(row[2])] for row in rows], out=out, indent=0)
        missing = [row[1] for row in rows if row[2] != "ok"]
        for name in dict.fromkeys(missing):  # (the web's Check reads the names of these lines)
            out(f"keep it with: sandbox-ai secrets set {name}")
        return 1 if missing else 0
    except ValueError as exc:
        print(f"sandbox-ai publish-logins: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
