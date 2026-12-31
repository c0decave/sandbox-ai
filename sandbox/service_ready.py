#!/usr/bin/env python3
"""Ready services: databases, caches, a message broker and object storage beside the agent with one word.

  --service postgres                     PostgreSQL with its defaults (the image built on first use, asked)
  --service postgres:env=POSTGRES_DB=app a default replaced, key by key (a variable by its name)
  --service db2:postgres                 a second one, named db2 (NAME:KIND is NAME:image=KIND)
  sandbox-ai service list [START] [--json]   the ready services (alias: catalog); START: the services of that start

Each kind is one of sandbox-ai's own Containerfiles (service-images/KIND: an exact release pinned by its digest,
UNCHECKED like every image) whose service.json says how its service starts ("spec": ports, user, data folders,
limits) and how the agent connects ("connect"):

  "passwords": ["POSTGRES_PASSWORD", ...]  the service's variables that take the password: made for the run (an HMAC
                                           of the run's id with a key of this host, so every process of the run makes
                                           the same), for a kept start (keep=yes) once for the session (its data keep
                                           the first); yours instead with secret=VARIABLE[=SECRET] or env=VARIABLE=...
  "listen": {"env": {VAR: "{port}"}} | {"cmd": "... {port} {port2}"}
                                           how its ports are set: a second one of a kind gets the next free ports
                                           (none: one per start, its ports fixed)
  "variables": {NAME: "postgresql://{POSTGRES_USER}:{pw}@localhost:{port}/{POSTGRES_DB}", ...}
                                           what the agent gets in its environment ({port}, {port2}, {pw}: its
                                           password, the service's own variables; quoted in a URL). A name an
                                           earlier service of the start has already is prefixed with the service's
                                           name: DB2_DATABASE_URL.

The agent's environment has them from its start, and /sandbox/session/services.env (KEY=VALUE lines, rewritten when a
service is added while it runs: `. /sandbox/session/services.env`) has them for every service of the run.

Standard library only.
"""
import base64
import contextlib
import hashlib
import hmac
import importlib.util
import json
import os
from pathlib import Path
import re
import secrets
import shlex
import string
import sys
from urllib.parse import quote

HERE = Path(__file__).resolve().parent
ENV_FILE = "services.env"  # (in the run's session folder: /sandbox/session/services.env for the agent)
KEY_FILE = "service-passwords.key"
PLACEHOLDERS = ("port", "port2", "pw")
CONNECT_KEYS = frozenset({"passwords", "listen", "variables"})
VARIABLE = re.compile(r"[A-Z_][A-Z0-9_]{0,63}")
_services = None


def services():
    """services.py (the templates, the specs): the copy that loaded this module (it binds itself), else one of its
    own."""
    global _services
    if _services is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_services_for_ready", HERE / "services.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        loaded._ready = sys.modules[__name__] if sys.modules.get(__name__) is not None else None
        _services = loaded
    return _services


def textout():
    loaded = sys.modules.get("sandbox_ai_textout")
    if loaded is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_textout", HERE / "textout.py")
        made = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(made)
        loaded = sys.modules.setdefault("sandbox_ai_textout", made)
    return loaded


# --- what a template says ------------------------------------------------------------------------------------------

def check_connect(connect, spec):
    """CONNECT (service.json "connect") checked against its SPEC (parse_spec of the template's keys); ValueError."""
    if not isinstance(connect, dict) or set(connect) - CONNECT_KEYS:
        raise ValueError(f"connect is {{{', '.join(sorted(CONNECT_KEYS))}}}")
    passwords = connect.get("passwords", [])
    variables = connect.get("variables", {})
    listen = connect.get("listen")
    if not isinstance(passwords, list) or not all(isinstance(v, str) and VARIABLE.fullmatch(v) for v in passwords):
        raise ValueError("connect.passwords is a list of variable names")
    if not isinstance(variables, dict) or not variables or not all(
            VARIABLE.fullmatch(str(k)) and isinstance(v, str) for k, v in variables.items()):
        raise ValueError("connect.variables is {NAME: TEXT} (NAME upper-case letters, digits and _)")
    own = {item["name"] for item in spec["env"] if "value" in item}
    known = {*PLACEHOLDERS, *own}
    texts = list(variables.values())
    if listen is not None:
        if not isinstance(listen, dict) or len(listen) != 1 or not (
                isinstance(listen.get("cmd"), str) or (isinstance(listen.get("env"), dict) and all(
                    VARIABLE.fullmatch(str(k)) and isinstance(v, str) for k, v in listen["env"].items()))):
            raise ValueError('connect.listen is {"env": {VAR: TEXT}} or {"cmd": TEXT}')
        texts += [listen["cmd"]] if "cmd" in listen else list(listen["env"].values())
    for text in texts:
        try:
            names = [name for _, name, _, _ in string.Formatter().parse(text) if name is not None]
        except ValueError as exc:
            raise ValueError(f"connect: {text!r}: {exc}") from None
        unknown = [name for name in names if name not in known]
        if unknown:
            raise ValueError(f"connect: {text!r}: {{{unknown[0]}}} is none of {', '.join(sorted(known))}")
        if "pw" in names and not passwords:
            raise ValueError(f"connect: {text!r} takes {{pw}} (the password), and no variable of the service takes one")
    if "port2" in "".join(texts) and len(spec["ports"]) < 2:
        raise ValueError("connect: {port2} is the second of its ports: name two")
    return {"passwords": list(passwords), "listen": listen, "variables": dict(variables)}


_kinds = None


def kinds():
    """{kind: {"about", "version", "connect", "spec"}} of sandbox-ai's own Containerfiles that are ready services
    (service.json with "connect"), in name order. A template that cannot be read is left out (its build says why)."""
    global _kinds
    if _kinds is None:
        s, found = services(), {}
        for template in s.builtin_images():
            with contextlib.suppress(ValueError, OSError):
                info = s.template_info(template)
                if info.get("connect"):
                    found[template] = info
        _kinds = found
    return _kinds


def kind_of(service):
    """The ready kind SERVICE (a checked service: its image's record) is of, or None."""
    template = (service.get("record") or {}).get("builtin") or service.get("ready_kind")
    return template if template in kinds() else None


# --- a start's services -------------------------------------------------------------------------------------------

def adjust(service, template, own, taken):
    """SERVICE (parse_spec with its template's keys) of the ready kind TEMPLATE: its ports moved to the next free
    ones when TAKEN ({port: whose}) has one and OWN (the --service value's own parse_spec) names none, then set for
    the server as its "listen" says. ValueError for a kind whose ports are fixed and taken."""
    info = kinds().get(template)
    if not info:
        return service
    connect, ports = info["connect"], list(service["ports"])
    clash = [port for port in ports if port in taken]
    if clash and not own["ports"]:
        if not connect.get("listen"):
            raise ValueError(f"--service {service['name']}: {template} runs once per start (its ports "
                             f"{', '.join(map(str, ports))} are fixed): port {clash[0]} is {taken[clash[0]]}")
        moved = next((shift for shift in range(1, 200) if all(
            port + shift < 65536 and port + shift not in taken for port in ports)), None)
        if moved is None:
            raise ValueError(f"--service {service['name']}: no free ports for {template} near "
                             f"{', '.join(map(str, ports))}; give them: port=PORT")
        if isinstance(service.get("ready"), int) and service["ready"] in ports:
            service["ready"] += moved
        ports = [port + moved for port in ports]
        service["ports"] = ports
    listen = connect.get("listen") or {}
    values = {"port": ports[0] if ports else "", "port2": ports[1] if len(ports) > 1 else ""}
    if "env" in listen:
        for name, text in listen["env"].items():
            service["env"] = [item for item in service["env"] if item["name"] != name] + [
                {"name": name, "value": text.format(**values)}]
    elif "cmd" in listen and not service.get("cmd") and not own.get("cmd"):
        service["cmd"] = shlex.split(listen["cmd"].format(**values))
    service["ready_kind"] = template
    return service


def host_key(create=True):
    """The key of this host the made passwords are derived with (config_dir()/service-passwords.key, 0600)."""
    path = services().config_dir() / KEY_FILE
    with contextlib.suppress(OSError):
        data = path.read_bytes()
        if len(data) >= 32:
            return data
    if not create:
        return None
    path.parent.mkdir(parents=True, exist_ok=True)
    made = secrets.token_bytes(32)
    scratch = path.with_name(f".{KEY_FILE}.{os.getpid()}")
    descriptor = os.open(scratch, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "wb") as handle:
        handle.write(made)
    try:
        os.link(scratch, path)  # (another process made it first: its key, never a second)
    except FileExistsError:
        pass
    finally:
        scratch.unlink()
    return path.read_bytes()


def made_password(a, service):
    """The password made for SERVICE of the start A: the same in every process of the run (and, kept, of the
    session), or None before the run has an id."""
    key = services().volume_key(a) if service.get("keep") else None
    seed = f"kept:{key}" if key else (f"run:{a.run_id}" if getattr(a, "run_id", None) else None)
    if seed is None:
        return None
    digest = hmac.new(host_key(), f"{seed}/{service['name']}".encode(), hashlib.sha256).digest()
    return base64.urlsafe_b64encode(digest).decode().rstrip("=")[:24].replace("-", "x").replace("_", "y")


def given_password(service, name):
    """(given, value) of the variable NAME of SERVICE: given by you (env= or secret=: the secret's value once the
    start read it), else (False, None)."""
    for item in service.get("env") or []:
        if item["name"] == name:
            return True, os.environ.get(name) if item.get("from_host") else item.get("value")
    for item in service.get("secrets") or []:
        if item["name"] == name:
            return True, item.get("value")
    return False, None


def password(a, service):
    """The password of SERVICE: the first of its "passwords" you gave, else the one made for it."""
    for name in kinds()[kind_of(service)]["connect"]["passwords"]:
        given, value = given_password(service, name)
        if given:
            return value
    return made_password(a, service)


def made_environment(a, service):
    """{VAR: password} of SERVICE's password variables you did not give (create_command passes them by name)."""
    kind = kind_of(service)
    if not kind:
        return {}
    names = [n for n in kinds()[kind]["connect"]["passwords"] if not given_password(service, n)[0]]
    value = password(a, service) if names else None
    return {name: value for name in names} if value else {}


def variables(a, service, values=True):
    """{NAME: value} the agent gets for SERVICE (its kind's "variables"); VALUES False: {NAME: None}."""
    kind = kind_of(service)
    if not kind:
        return {}
    texts = kinds()[kind]["connect"]["variables"]
    if not values:
        return dict.fromkeys(texts)
    known = {item["name"]: item.get("value", "") for item in service.get("env") or [] if "value" in item}
    ports = service.get("ports") or []
    word = password(a, service) if "{pw}" in "".join(texts.values()) else ""
    found = {}
    for name, text in texts.items():
        if word is None and "{pw}" in text:  # (a secret not read yet, a run without an id: not known)
            found[name] = None
            continue
        plain = {**known, "port": ports[0] if ports else "", "port2": ports[1] if len(ports) > 1 else "",
                 "pw": word or ""}
        if "://" in text:  # (a user name or password with @ : / in a URL: quoted)
            plain = {key: quote(str(value), safe="") for key, value in plain.items()}
        found[name] = text.format(**plain)
    return found


def named(a, values=True, more=(), used=()):
    """[(service, {VARIABLE: value})] of the start A's ready services (and MORE: services added while it runs), the
    names an earlier one has prefixed with the service's name (DB2_DATABASE_URL). USED: names taken already (those of
    services added while the run runs, kept_blocks)."""
    used, found = set(used), []
    for service in [*(getattr(a, "services", None) or []), *more]:
        own = {}
        for name, value in variables(a, service, values).items():
            if name in used:
                name = re.sub(r"[^A-Z0-9_]", "_", service["name"].upper()) + "_" + name
            used.add(name)
            own[name] = value
        if own:
            found.append((service, own))
    return found


def agent_environment(a):
    """{VARIABLE: value} of every ready service of the start A, for the agent's environment (values not known yet -
    a secret before the start read it - left out)."""
    return {name: value for _, own in named(a) for name, value in own.items() if value is not None}


ENV_HEADER = "# The services of this run (sandbox-ai --service): . /sandbox/session/services.env"


def env_blocks(session):
    """[(service name, [its KEY=VALUE lines])] of the services.env in SESSION as it is written now (env_file_text),
    in its order; [] without one."""
    try:
        text = (Path(session) / ENV_FILE).read_text(encoding="utf-8")
    except (OSError, ValueError):
        return []
    blocks = []
    for line in text.splitlines():
        if line == ENV_HEADER:
            continue
        if line.startswith("# "):
            blocks.append((line[2:], []))
        elif blocks and line:
            blocks[-1][1].append(line)
    return blocks


def kept_blocks(session, names):
    """The blocks of env_blocks(SESSION) of the services NAMES - added while the run runs, which no start's options
    make again: their lines as their add wrote them (final review 0.2.91: a second `service add` wrote the file
    anew from the start's own services and lost them)."""
    return [(name, lines) for name, lines in env_blocks(session) if name in set(names)]


def block_names(blocks):
    """The variable names of BLOCKS (kept_blocks)."""
    return {line.partition("=")[0] for _, lines in blocks for line in lines}


def env_file_text(a, more=(), kept=()):
    lines = [ENV_HEADER]
    for service, own in named(a, more=more, used=block_names(kept)):
        lines.append(f"# {service['name']}")
        lines += [f"{name}={shlex.quote(value)}" for name, value in own.items() if value is not None]
    for name, block in kept:
        lines += [f"# {name}", *block]
    return "\n".join(lines) + "\n"


def write_env_text(session, text):
    """TEXT as services.env in the run's SESSION folder, whole (a file beside it renamed over it); its path, or None
    where it could not be written."""
    path = Path(session) / ENV_FILE
    try:
        scratch = path.with_name(f".{ENV_FILE}.{os.getpid()}")
        descriptor = os.open(scratch, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0), 0o644)
        with os.fdopen(descriptor, "w") as handle:
            handle.write(text)
        os.replace(scratch, path)
        return path
    except OSError:
        return None


def write_env_file(a, session, more=(), keep=()):
    """services.env in the run's SESSION folder (the agent's /sandbox/session) for every ready service; nothing
    when the run has none. KEEP: the names of services added while it runs whose lines stay as they are (those A
    does not hold: kept_blocks). Never raises: the start says what failed."""
    mine = {service["name"] for service in [*(getattr(a, "services", None) or []), *more]}
    kept = kept_blocks(session, [name for name in keep if name not in mine]) if keep else []
    if not named(a, False, more) and not kept:
        return None
    return write_env_text(session, env_file_text(a, more, kept))


def drop_env_block(session, name):
    """The lines of the service NAME out of SESSION's services.env (`service remove`: a removed service's variables
    named nothing that runs); nothing where the file does not name it."""
    blocks = env_blocks(session)
    if not any(found == name for found, _ in blocks):
        return None
    lines = [ENV_HEADER]
    for found, block in blocks:
        if found != name:
            lines += [f"# {found}", *block]
    return write_env_text(session, "\n".join(lines) + "\n")


def notes(a):
    """What a start with ready services says about each: the variables the agent gets."""
    found = []
    for service, own in named(a, False):
        kind = kind_of(service)
        made = [n for n in kinds()[kind]["connect"]["passwords"] if not given_password(service, n)[0]]
        kept = [volume for _, how, volume in services().data_mounts(a, service) if how == "volume"] \
            if service.get("keep") else []
        found.append(f"service {service['name']} ({kind}): for the agent {', '.join(own)}"
                     + ("; its password made for " + ("the session" if kept else "this run") if made else "")
                     + (f"; its data kept in the Podman volume{'s' if len(kept) > 1 else ''} {', '.join(kept)}"
                        if kept else "; its data in memory, gone with the run" if service.get("keep") else ""))
    return found


# --- sandbox-ai service list ---------------------------------------------------------------------------------------

def catalog(found=None):
    """[{name, what, version, ports, variables, image, built}] of the ready services: BUILT the names of your images
    built from each (FOUND: read_registry_parts' records)."""
    s = services()
    if found is None:
        try:
            found = s.read_registry_parts()[0]
        except ValueError:
            found = {}
    rows = []
    for kind, info in kinds().items():
        spec = s.parse_spec(f"{kind}:{info['spec']}")
        rows.append({"name": kind, "what": info.get("about") or "", "version": info.get("version") or "",
                     "ports": spec["ports"], "variables": list(info["connect"]["variables"]),
                     "once": not info["connect"].get("listen"),
                     "image": kind, "built": sorted(n for n, e in found.items() if e.get("builtin") == kind),
                     "spec": info["spec"]})
    return rows


def show_catalog(rows, out=print):
    t = textout()
    headers = ["NAME", "VERSION", "PORTS", "BUILT", "WHAT", "VARIABLES"]
    cells = [[row["name"], row["version"], ", ".join(map(str, row["ports"])), t.state("yes" if row["built"] else "no"),
              row["what"], " ".join(row["variables"])] for row in rows]
    if cells and 2 + sum(max(t.visible_len(c) for c in [headers[i], *(r[i] for r in cells)]) + 2 for i in range(5)) \
            + 20 > t.width():
        # A terminal too narrow for them all (it ran to 105 of 80 columns; cli review R5): what each is, last and
        # wrapped; its variables are those `service list START` shows of a start's (and --json here), VERSION goes
        # next where even that does not fit.
        headers, cells = t.fit_columns(headers[:5], [cell[:5] for cell in cells], [1], indent=2)
    t.table(headers, cells, out=out, empty="(no ready services)")


def show_running(start, rows, out=print, printable=str):
    t = textout()
    t.table(["NAME", "KIND", "PORTS", "VARIABLES"],
            [[printable(row["name"]) + (" (added)" if row["live"] else ""), row["kind"] or "-",
              ", ".join(f"localhost:{p}" for p in row["ports"]) or "-", " ".join(row["variables"]) or "-"]
             for row in rows], out=out, empty=f"({printable(start)} has no services)")
