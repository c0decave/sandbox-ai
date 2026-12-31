#!/usr/bin/env python3
"""sandbox-ai dns-lists: DNS blocklists you only tick - and see when a sandbox asks for a name on one.

  sandbox-ai dns-lists catalog [--json]                the lists sandbox-ai knows, by category, with what is ticked
  sandbox-ai dns-lists enable ID... | --recommended   tick lists (a second HaGeZi variant replaces the first)
  sandbox-ai dns-lists disable ID... | --all          untick lists
  sandbox-ai dns-lists sync [ID...] [--json]           download the ticked lists (or ID...) here, on this machine
  sandbox-ai dns-lists status [--json]                 what is ticked, how old each copy is, how many names
  sandbox-ai dns-lists check DOMAIN... [--json]        which ticked lists have it (looked up here, nothing is sent)
  sandbox-ai dns-lists allow DOMAIN... [--project DIR | --everywhere]    your exception: a name that passes anyway
  sandbox-ai dns-lists forget DOMAIN... [--project DIR | --everywhere]   take an exception back
  sandbox-ai dns-lists list [--project DIR | --all] [--json]             the exceptions
  sandbox-ai dns-lists mute ID... | unmute ID...       a list's hits are recorded but never announced
  sandbox-ai dns-lists hits [START] [--json]           which names a run asked for that a ticked list refused

A DNS blocklist is a list of names (ads, trackers, malware, phishing, telemetry, DNS bypass, ...) that someone else
keeps. Tick the ones you want (`enable`, or the app's Settings > DNS blocklists); every start then refuses a name on
a ticked list - the name or any name below it - at the connection proxy and the DNS stub: no address is answered, the
connection is refused with "on the DNS blocklist NAME (CATEGORY)", also where an allow rule or a question would
have passed it. Every refusal is recorded (the name, the list, who asked: the agent, an MCP server, a service) as
the safeguard "dns-list": the app shows it live, `dns-lists hits` and the web interface list it, and the run's end
says how many. Your exception (`allow`) and a host you name exactly with --allow-host pass; nothing else does.
A refused name is a decision of yours, not an error of the agent's: it asks you, and does not go around it.

The lists are downloaded here, on this machine, by `sync` (and by `sandbox-ai update`, which says so) - never at a
start and never from inside a sandbox. They are not part of sandbox-ai: each comes from its project (the catalog names
the source, its licence and the address). A copy is normalised (hosts files, plain domains and adblock `||name^` all
read, comments skipped), deduplicated and sorted in ~/.local/share/sandbox-ai/dns-lists/ID.list, with its SHA-256,
the day it was fetched and its number of names kept in state.json; the proxy searches the sorted file in place
(mapped, a binary search), so a million names cost no memory of its own. Lists of IP addresses (kind "ip") refuse a
connection to an address instead. Per start: --dns-lists ID,ID (these instead of the ticked ones), --no-dns-lists.
Your ticks are in ~/.config/sandbox-ai/dns-lists.json. A copy older than 14 days is said by status and doctor.
HaGeZi's main variants (Light ... Ultimate) and OISD's Small and Big exclude each other: one of each at a time.

One list is sandbox-ai's own and ships with it: sandbox-ai-telemetry (sandbox/dns_telemetry.txt), the intake names of
telemetry, crash reports and analytics - never an API, a login, a registry or an update host an agent needs. It is
ticked unless you untick it (`disable sandbox-ai-telemetry`), is never downloaded (a start, check, status and sync
copy it from the package into the folder above) and never gets stale. Your exception passes as for any list.

Standard library only.
"""
import argparse
import contextlib
import fcntl
import hashlib
import importlib.util
import ipaddress
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile
import threading
import time
import urllib.parse

HERE = Path(__file__).resolve().parent
CATALOG_FILE = HERE / "dns_lists.json"
CATALOG_ENV = "SANDBOX_AI_DNS_LISTS_CATALOG"   # tests and mirrors: another catalog file (this machine's environment)
LOADING = threading.RLock()
_modules = {}

FORMAT = 1
STATE = "state.json"
STALE_DAYS = 14
SYNC_EVERY = 86400                  # `sandbox-ai update` syncs at most this often by itself
FETCH_TIMEOUT = 60                  # seconds without a byte
FETCH_TOTAL = 600                   # seconds for one list
SIZE_LIMIT = 192 << 20              # bytes of one download
UPDATE_TIMEOUT = 20
CATEGORIES = ("all-in-one", "security", "ads-tracking", "telemetry", "dns-bypass", "cryptomining", "content")
KINDS = ("domains", "ip")
FORMATS = ("hosts", "domains", "adblock", "ips")
ID = re.compile(r"[a-z0-9][a-z0-9-]{0,63}")
NAME = re.compile(r"(?=.{3,253}$)(?:[a-z0-9_](?:[a-z0-9_-]{0,61}[a-z0-9_])?\.)+[a-z][a-z0-9-]{0,62}")
SKIP_NAMES = {"localhost", "localhost.localdomain", "local", "broadcasthost", "ip6-localhost", "ip6-loopback",
              "ip6-localnet", "ip6-mcastprefix", "ip6-allnodes", "ip6-allrouters", "ip6-allhosts", "0.0.0.0"}
ADBLOCK_OPTIONS = {"", "important", "all", "badfilter-not"}
EXCEPTION_LIMIT = 4096
BUILTIN_FILE = re.compile(r"dns_[a-z0-9_]{1,40}\.txt")  # a list shipped with sandbox-ai (the catalog's "builtin")


def module(name):
    """A sibling module, loaded once by its path (the launcher runs with python -I)."""
    with LOADING:
        if name not in _modules:
            spec = importlib.util.spec_from_file_location(f"sandbox_ai_{name}_for_dns_lists", HERE / f"{name}.py")
            loaded = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(loaded)
            _modules[name] = loaded
        return _modules[name]


def sync_offered(ids, out=print):
    """The sync a command names as its next step (IDS: the lists it needs): asked once on a terminal - with --fix
    unasked (fixes.step_asked) - and done right here; its exit status, None when nobody was asked or it was declined
    (the command's line with `sandbox-ai dns-lists sync` stands then: dead-end round 9)."""
    if not ids or not module("fixes").step_asked("sync them", ["sandbox-ai", "dns-lists", "sync", *ids]):
        return None
    done, failed = sync(list(ids), out=out)
    for ident, why in failed:
        print(f"sandbox-ai dns-lists: {ident}: {why}", file=sys.stderr)
    return 1 if failed else 0


def to_sync(info):
    """The ticked lists of status() INFO that a sync would mend: not synced here, too old, not the file synced."""
    return [row["id"] for row in info.get("lists") or [] if row.get("enabled") and "sync" in str(row.get("problem"))]


def printable(text, limit=300):
    text = "".join(char if char.isprintable() else "?" for char in str(text))
    return text if len(text) <= limit else text[:limit - 1] + "…"


def stamp(seconds=None):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(seconds))


def stamp_seconds(value):
    import calendar
    try:
        return calendar.timegm(time.strptime(value, "%Y-%m-%dT%H:%M:%SZ")) if isinstance(value, str) else None
    except (ValueError, OverflowError):
        return None


# --- where things are ------------------------------------------------------------------------------------------

def data_dir():
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "sandbox-ai" / "dns-lists"


def config_file():
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "sandbox-ai" / "dns-lists.json"


# --- the catalog -----------------------------------------------------------------------------------------------

def load_catalog(path=None):
    """The catalog (sandbox/dns_lists.json, or SANDBOX_AI_DNS_LISTS_CATALOG): {"categories": [{"id", "title",
    "title_de"}], "lists": [...]}; ValueError for one that is none."""
    path = Path(path or os.environ.get(CATALOG_ENV) or CATALOG_FILE)
    try:
        document = json.loads(path.read_text())
    except (OSError, ValueError, RecursionError) as exc:
        raise ValueError(f"{path}: {exc}") from None
    return checked_catalog(document, str(path))


def checked_catalog(document, where="the catalog"):
    if not isinstance(document, dict) or document.get("format") != FORMAT or not isinstance(document.get("lists"), list):
        raise ValueError(f"{where}: not a catalog of DNS blocklists (format {FORMAT})")
    seen = set()
    for entry in document["lists"]:
        if not isinstance(entry, dict) or not ID.fullmatch(str(entry.get("id", ""))) or entry["id"] in seen:
            raise ValueError(f"{where}: a list without a usable id, or twice: {printable(entry)}")
        seen.add(entry["id"])
        builtin = entry.get("builtin")
        for key in ("name", "category", "source", "format", "license") + (() if builtin else ("url",)):
            if not isinstance(entry.get(key), str) or not entry[key]:
                raise ValueError(f"{where}: list {entry['id']}: {key} missing")
        if entry["category"] not in CATEGORIES or entry.get("kind", "domains") not in KINDS or \
                entry["format"] not in FORMATS:
            raise ValueError(f"{where}: list {entry['id']}: a category, kind or format that is none")
        if builtin is not None:  # (a file of the package beside this module: a plain name, nothing else)
            if not isinstance(builtin, str) or not BUILTIN_FILE.fullmatch(builtin) or entry.get("kind", "domains") != "domains":
                raise ValueError(f"{where}: list {entry['id']}: a built-in file that is none")
        else:
            check_url(entry["url"])
    return document


def lists_by_id(catalog=None):
    return {entry["id"]: entry for entry in (catalog or load_catalog())["lists"]}


def exclusive_groups(catalog=None):
    """{group: [ids]} of the lists that exclude each other (the catalog's "exclusive")."""
    groups = {}
    for entry in (catalog or load_catalog())["lists"]:
        if entry.get("exclusive"):
            groups.setdefault(entry["exclusive"], []).append(entry["id"])
    return groups


def builtin_ids(catalog=None):
    """The lists that ship with sandbox-ai (the catalog's "builtin": a file beside this module): ticked unless you
    unticked them, never downloaded."""
    return [entry["id"] for entry in (catalog or load_catalog())["lists"] if entry.get("builtin")]


def builtin_bytes(entry):
    """The list file of the built-in ENTRY, made from the package's own file (as sync makes a downloaded one)."""
    return list_bytes(parse_lines((HERE / entry["builtin"]).read_text(encoding="utf-8").splitlines()))


def builtin_install(ids=None, directory=None, catalog=None):
    """Put the built-in lists among IDS (default: all of them) into DIRECTORY, where they are not there or differ
    from the package's: a start, check, status and sync find them like a synced list, with nothing downloaded.
    Returns the ids written."""
    catalog = catalog or load_catalog()
    directory = Path(directory) if directory is not None else data_dir()
    written = []
    for entry in catalog["lists"]:
        if not entry.get("builtin") or (ids is not None and entry["id"] not in ids):
            continue
        data = builtin_bytes(entry)
        digest = hashlib.sha256(data).hexdigest()
        info = read_state(directory).get(entry["id"]) if directory.is_dir() else None
        path = list_path(entry["id"], directory)
        with contextlib.suppress(OSError):
            if isinstance(info, dict) and info.get("sha256") == digest and path.stat().st_size == len(data) and \
                    hashlib.sha256(path.read_bytes()).hexdigest() == digest:
                continue
        directory.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        install(directory, entry["id"], data, {"sha256": digest, "fetched": stamp(), "entries": data.count(b"\n"),
                                               "bytes": len(data), "builtin": True})
        written.append(entry["id"])
    return written


def recommended(catalog=None):
    return [entry["id"] for entry in (catalog or load_catalog())["lists"] if entry.get("recommended")]


def check_url(url):
    parsed = urllib.parse.urlsplit(url)
    local = parsed.hostname in ("127.0.0.1", "localhost", "::1")
    if parsed.scheme not in ("https", "http") or not parsed.hostname or (parsed.scheme == "http" and not local) or \
            parsed.username or parsed.password:
        raise ValueError(f"{printable(url)}: a list is fetched from an https:// address (without a user or password)")
    return url


# --- parsing: hosts files, plain domains, adblock rules ---------------------------------------------------------

def clean_name(text):
    """TEXT as a lower-case domain name in the lists' form (no wildcard, no dot at the end), or None."""
    text = text.strip()
    if not text.isascii():  # (U+212A, the Kelvin sign, lower-cases to "k": review 2026-12-02 r4-9)
        return None
    name = text.lower().rstrip(".")
    if name.startswith("*."):
        name = name[2:]
    name = name.lstrip(".")
    if not name or name in SKIP_NAMES or not NAME.fullmatch(name):
        return None
    return name


def clean_address(text):
    try:
        return str(ipaddress.ip_address(text.strip().strip("[]")))
    except ValueError:
        return None


def parse_line(line, kind="domains"):
    """The names (kind "domains") or addresses (kind "ip") one LINE of a list holds: a hosts line (ADDRESS NAME ...),
    a plain name (or *.name), an adblock rule ||name^ (a rule with a path, a pattern or another option is
    skipped), an address alone. Comments (# ! ;), exceptions (@@) and anything else give none."""
    line = line.strip()
    if not line or line[0] in "#!;[":
        return []
    if line.startswith("||"):
        body = line[2:]
        end = body.find("^")
        if end < 0:
            return []
        name, rest = body[:end], body[end + 1:]
        options = set(rest[1:].split(",")) if rest.startswith("$") else {rest}
        if name.startswith("*."):
            name = name[2:]
        if any(char in name for char in "/*|:") or not options <= ADBLOCK_OPTIONS:
            return []
        found = clean_name(name)
        return [found] if found and kind == "domains" else []
    if line.startswith(("@@", "|", "/")) or "##" in line or "#@#" in line:
        return []
    tokens = line.split("#", 1)[0].split()
    if not tokens:
        return []
    if len(tokens) >= 2 and clean_address(tokens[0]) is not None:
        return [name for name in map(clean_name, tokens[1:]) if name] if kind == "domains" else []
    if len(tokens) == 1:
        address = clean_address(tokens[0])
        if address is not None:
            return [address] if kind == "ip" else []
        name = clean_name(tokens[0])
        return [name] if name and kind == "domains" else []
    return []


def parse_lines(lines, kind="domains"):
    """The set of names (or addresses) of LINES (strings)."""
    found = set()
    for line in lines:
        found.update(parse_line(line, kind))
    return found


def pruned(names):
    """The sorted names without those that lie below another one of the list: a name matches its parents' entries
    anyway (a suffix match), so the file holds the parent alone."""
    keep = set(names)
    result = []
    for name in sorted(keep):
        parts = name.split(".")
        if any(".".join(parts[index:]) in keep for index in range(1, len(parts) - 1)):
            continue
        result.append(name)
    return result


def list_bytes(entries, kind="domains"):
    """The bytes of a list file: one entry a line, sorted by their bytes (the proxy searches it in place)."""
    if kind == "ip":
        ordered = sorted(set(entries), key=lambda text: text.encode())
    else:
        ordered = sorted(pruned(entries), key=lambda text: text.encode())
    return "".join(f"{entry}\n" for entry in ordered).encode("ascii")


# --- the copies on this machine ---------------------------------------------------------------------------------

def read_json(path, limit=8 << 20):
    try:
        data = json.loads(Path(path).read_bytes()[:limit])
    except (OSError, ValueError, RecursionError):
        return None
    return data if isinstance(data, dict) else None


def read_state(directory=None):
    state = read_json((Path(directory) if directory is not None else data_dir()) / STATE) or {}
    lists = state.get("lists") if isinstance(state.get("lists"), dict) else {}
    return {key: value for key, value in lists.items() if ID.fullmatch(str(key)) and isinstance(value, dict)}


@contextlib.contextmanager
def locked(directory):
    directory = Path(directory)
    directory.mkdir(mode=0o755, parents=True, exist_ok=True)
    with open(directory / ".lock", "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def write_state(directory, lists):
    path = Path(directory) / STATE
    temporary = path.with_name(f".state.{os.getpid()}.json")
    temporary.write_text(json.dumps({"version": 1, "lists": lists}, indent=2, sort_keys=True) + "\n")
    temporary.chmod(0o644)
    os.replace(temporary, path)


def install(directory, ident, data, info):
    """Put the list ID (bytes DATA, its state INFO) in DIRECTORY: the file written beside and renamed in, then the
    state. A proxy that runs keeps the file it mapped."""
    directory = Path(directory)
    with locked(directory):
        temporary = directory / f".{ident}.list.{os.getpid()}"
        temporary.write_bytes(data)
        temporary.chmod(0o644)
        os.replace(temporary, directory / f"{ident}.list")
        lists = read_state(directory)
        lists[ident] = info
        write_state(directory, lists)


def list_path(ident, directory=None):
    return (Path(directory) if directory is not None else data_dir()) / f"{ident}.list"


def entry_status(entry, info, enabled, directory=None, now=None, verify=False):
    """The row `status` shows of the catalog ENTRY: ticked, fetched, how old, how many, problems."""
    directory = Path(directory) if directory is not None else data_dir()
    row = {"id": entry["id"], "name": entry["name"], "category": entry["category"], "kind": entry.get("kind", "domains"),
           "enabled": enabled, "synced": False, "fetched": None, "age_days": None, "stale": False, "entries": 0,
           "bytes": 0, "sha256": None, "problem": None}
    path = list_path(entry["id"], directory)
    if not isinstance(info, dict) or not path.is_file():
        if enabled and entry.get("builtin"):  # (copied from the package, never downloaded: a sync cannot help)
            row["problem"] = (f"not copied from the package into {directory} (the folder cannot be written?): "
                              "nothing is refused by it yet")
        elif enabled:
            row["problem"] = "not synced: nothing is refused by it yet (sandbox-ai dns-lists sync)"
        return row
    made = stamp_seconds(info.get("fetched"))
    age = None if made is None else max(0, int(((time.time() if now is None else now) - made) // 86400))
    size = path.stat().st_size
    row.update(synced=True, fetched=info.get("fetched"), age_days=age,
               stale=age is not None and age > STALE_DAYS and not entry.get("builtin"),  # (the package's own file)
               entries=info.get("entries") if isinstance(info.get("entries"), int) else 0, bytes=size,
               sha256=info.get("sha256") if isinstance(info.get("sha256"), str) else None)
    if info.get("bytes") != size:
        row["problem"] = "the file is not the one that was synced (its size differs): sync it again"
    elif verify and hashlib.sha256(path.read_bytes()).hexdigest() != row["sha256"]:
        row["problem"] = "the file does not match its SHA-256: sync it again"
    elif enabled and row["stale"]:
        row["problem"] = f"{age} days old: sandbox-ai dns-lists sync"
    return row


# --- the human's choices ---------------------------------------------------------------------------------------

def read_config(path=None):
    """Your choices (dns-lists.json). A file that is not there is no choice made; one that is there but cannot be read
    or is not what this module writes is a ValueError (review 2026-12-02 r4-3): it used to become 'nothing ticked',
    and a start enforced no list without a word."""
    path = Path(path or config_file())
    try:
        raw = path.read_bytes()[:4 << 20]
    except FileNotFoundError:
        raw = None
    except OSError as exc:
        raise ValueError(f"{printable(path)}: your DNS blocklist choices cannot be read ({printable(exc.strerror or exc)})"
                         ) from None
    data = {}
    if raw is not None:
        try:
            data = json.loads(raw)
        except (ValueError, RecursionError):
            data = None
        if not isinstance(data, dict) or any(
                key in data and not isinstance(data[key], expected)
                for key, expected in (("enabled", list), ("muted", list), ("allow", dict), ("unticked", list))):
            raise ValueError(f"{printable(path)}: your DNS blocklist choices are not valid JSON of the form "
                             "sandbox-ai writes, so none would be ticked: repair or remove the file "
                             "(sandbox-ai dns-lists status)")
    allow = data.get("allow") if isinstance(data.get("allow"), dict) else {}
    projects = allow.get("projects") if isinstance(allow.get("projects"), dict) else {}
    return {"enabled": [i for i in data.get("enabled", []) if isinstance(i, str) and ID.fullmatch(i)]
            if isinstance(data.get("enabled"), list) else [],
            "muted": [i for i in data.get("muted", []) if isinstance(i, str) and ID.fullmatch(i)]
            if isinstance(data.get("muted"), list) else [],
            # (the built-in lists you unticked: they are ticked by default)
            "unticked": [i for i in data.get("unticked", []) if isinstance(i, str) and ID.fullmatch(i)]
            if isinstance(data.get("unticked"), list) else [],
            "everywhere": [d for d in allow.get("everywhere", []) if isinstance(d, str) and clean_name(d) == d]
            if isinstance(allow.get("everywhere"), list) else [],
            "projects": {str(k): [d for d in v if isinstance(d, str) and clean_name(d) == d]
                         for k, v in projects.items() if isinstance(v, list)}}


@contextlib.contextmanager
def config_store(path=None):
    """The choices as a dict, read and written back under a lock."""
    path = Path(path or config_file())
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with open(path.with_name(".dns-lists.lock"), "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        data = read_config(path)
        yield data
        document = {"version": 1, "enabled": list(dict.fromkeys(data["enabled"])), "muted": list(dict.fromkeys(data["muted"])),
                    **({"unticked": list(dict.fromkeys(data["unticked"]))} if data.get("unticked") else {}),
                    "allow": {"everywhere": list(dict.fromkeys(data["everywhere"])),
                              "projects": {k: list(dict.fromkeys(v)) for k, v in data["projects"].items() if v}}}
        temporary = path.with_name(f".dns-lists.{os.getpid()}.json")
        temporary.write_text(json.dumps(document, indent=2) + "\n")
        temporary.chmod(0o600)
        os.replace(temporary, path)


def enabled_ids(catalog=None, config=None):
    """The ticked lists the catalog knows, in its order: the ones you ticked and the built-in ones you did not
    untick."""
    known = lists_by_id(catalog)
    config = config or read_config()
    ticked = set(config["enabled"])
    unticked = set(config.get("unticked") or ())
    return [ident for ident, entry in known.items()
            if ident in ticked or entry.get("builtin") and ident not in unticked]


def enable(ids, catalog=None, path=None):
    """Tick IDS. Returns (ticked, replaced): REPLACED [(old, new, group)] are exclusive variants that gave way."""
    known = lists_by_id(catalog)
    groups = exclusive_groups(catalog)
    unknown = [ident for ident in ids if ident not in known]
    if unknown:
        raise ValueError(f"no such list: {', '.join(unknown)} (sandbox-ai dns-lists catalog)")
    replaced, ticked = [], []
    with config_store(path) as data:
        for ident in ids:
            group = known[ident].get("exclusive")
            for other in groups.get(group, []) if group else []:
                if other != ident and other in data["enabled"]:
                    data["enabled"].remove(other)
                    replaced.append((other, ident, group))
            if known[ident].get("builtin"):
                data.setdefault("unticked", [])
                data["unticked"] = [other for other in data["unticked"] if other != ident]
            elif ident not in data["enabled"]:
                data["enabled"].append(ident)
            ticked.append(ident)
    return ticked, replaced


def disable(ids, catalog=None, path=None):
    known = lists_by_id(catalog)
    unknown = [ident for ident in ids if ident not in known]
    if unknown:
        raise ValueError(f"no such list: {', '.join(unknown)} (sandbox-ai dns-lists catalog)")
    gone = []
    with config_store(path) as data:
        for ident in ids:
            if known[ident].get("builtin"):
                data.setdefault("unticked", [])
                if ident not in data["unticked"]:
                    data["unticked"].append(ident)
                    gone.append(ident)
            elif ident in data["enabled"]:
                data["enabled"].remove(ident)
                gone.append(ident)
    return gone


def set_muted(ids, muted, catalog=None, path=None):
    known = lists_by_id(catalog)
    unknown = [ident for ident in ids if ident not in known]
    if unknown:
        raise ValueError(f"no such list: {', '.join(unknown)}")
    with config_store(path) as data:
        for ident in ids:
            if muted and ident not in data["muted"]:
                data["muted"].append(ident)
            if not muted and ident in data["muted"]:
                data["muted"].remove(ident)
    return list(ids)


def muted_lists(path=None):
    return set(read_config(path)["muted"])


def project_key(project):
    return str(Path(project).expanduser().resolve())


def exceptions_for(project=None, path=None):
    """The names that pass in every run of PROJECT (its folder): yours for everywhere, then the project's."""
    config = read_config(path)
    names = list(config["everywhere"])
    if project is not None:
        names += config["projects"].get(project_key(project), [])
    return list(dict.fromkeys(names))


def allow(names, project=None, path=None):
    """Your exception for NAMES: in every run of PROJECT, or (PROJECT None) of every project. Returns the names added."""
    wanted = []
    for text in names:
        name = clean_name(str(text))
        if name is None:
            raise ValueError(f"{printable(text)}: not a domain name")
        wanted.append(name)
    added = []
    with config_store(path) as data:
        target = data["everywhere"] if project is None else data["projects"].setdefault(project_key(project), [])
        for name in wanted:
            if name not in target:
                if len(target) >= EXCEPTION_LIMIT:
                    raise ValueError(f"more than {EXCEPTION_LIMIT} exceptions")
                target.append(name)
                added.append(name)
    return added


def forget(names, project=None, path=None):
    wanted = [clean_name(str(text)) for text in names]
    gone = []
    with config_store(path) as data:
        target = data["everywhere"] if project is None else data["projects"].get(project_key(project), [])
        for name in wanted:
            if name in target:
                target.remove(name)
                gone.append(name)
    return gone


# --- looking a name up -----------------------------------------------------------------------------------------

def lookup(domain, ids=None, directory=None, catalog=None, config=None):
    """[{"id", "name", "category", "matched"}] for the ticked lists (IDS: these) that hold DOMAIN or a name above it,
    looked up in the copies here with the proxy's own search."""
    rt = module("runtime")
    directory = Path(directory) if directory is not None else data_dir()
    known = lists_by_id(catalog)
    name = clean_name(domain)
    if name is None:
        raise ValueError(f"{printable(domain)}: not a domain name")
    found = []
    wanted = ids if ids is not None else enabled_ids(catalog, config)
    with contextlib.suppress(OSError):
        builtin_install(wanted, directory, catalog)
    for ident in wanted:
        entry = known.get(ident)
        if entry is None or entry.get("kind", "domains") != "domains" or not list_path(ident, directory).is_file():
            continue
        match = rt.DnsList.open(list_path(ident, directory)).matches(name)
        if match:
            found.append({"id": ident, "name": entry["name"], "category": entry["category"], "matched": match})
    return found


# --- fetching and syncing --------------------------------------------------------------------------------------

def fetch(url, into, limit=SIZE_LIMIT, timeout=FETCH_TIMEOUT, total=FETCH_TOTAL):
    """Write the body at URL into INTO (a binary file open for writing): at most LIMIT bytes, TIMEOUT seconds
    without a byte, TOTAL for all of it. Returns the bytes written."""
    import urllib.error
    import urllib.request
    check_url(url)

    class Checked(urllib.request.HTTPRedirectHandler):
        """Every redirect is looked at as the first address was (review 2026-12-02 r4-9): no step down from https to
        plain http (or to ftp, which urllib would follow), no address with a user or password."""

        def redirect_request(self, req, fp, code, msg, headers, newurl):
            check_url(urllib.parse.urljoin(req.full_url, newurl))
            return super().redirect_request(req, fp, code, msg, headers, newurl)

    request = urllib.request.Request(url, headers={"User-Agent": "sandbox-ai-dns-lists", "Accept": "*/*"})
    begun, size = time.monotonic(), 0
    try:
        with urllib.request.build_opener(Checked).open(request, timeout=timeout) as answer:  # noqa: S310 - check_url
            declared = answer.headers.get("Content-Length")
            if declared and declared.isdigit() and int(declared) > limit:
                raise ValueError(f"{printable(url)}: larger than {limit >> 20} MiB")
            while True:
                chunk = answer.read(1 << 16)
                if not chunk:
                    break
                size += len(chunk)
                if size > limit:
                    raise ValueError(f"{printable(url)}: larger than {limit >> 20} MiB")
                if time.monotonic() - begun > total:
                    raise ValueError(f"{printable(url)}: not finished within {total} seconds")
                into.write(chunk)
    except urllib.error.HTTPError as exc:
        raise ValueError(f"{printable(url)}: HTTP {exc.code}") from None
    except (urllib.error.URLError, OSError) as exc:
        raise ValueError(f"{printable(url)}: {printable(getattr(exc, 'reason', None) or exc)}") from None
    return size


def sync_one(entry, directory=None, out=print, download=fetch, timeout=FETCH_TIMEOUT, total=FETCH_TOTAL):
    """Download the list ENTRY (a catalog entry) here, normalise it and install it. Returns its status row; ValueError
    says what went wrong - the copy here stays as it was."""
    directory = Path(directory) if directory is not None else data_dir()
    directory.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    directory.mkdir(mode=0o755, exist_ok=True)
    kind = entry.get("kind", "domains")
    with tempfile.TemporaryDirectory(prefix=".fetch-", dir=directory) as scratch:
        raw = Path(scratch) / "raw"
        with open(raw, "wb") as stream:
            try:
                size = download(entry["url"], stream, timeout=timeout, total=total)
            except TypeError:  # (a fake download without the limits)
                size = download(entry["url"], stream)
        found = set()
        with open(raw, "rb") as stream:
            for line in stream:
                found.update(parse_line(line.decode("utf-8", "replace"), kind))
    if not found:
        raise ValueError(f"{entry['name']}: no {'address' if kind == 'ip' else 'name'} found in what {entry['url']} "
                         f"answered (its format may have changed; it said {size} bytes) - the copy here is kept")
    data = list_bytes(found, kind)
    info = {"sha256": hashlib.sha256(data).hexdigest(), "fetched": stamp(), "entries": data.count(b"\n"),
            "raw_entries": len(found), "bytes": len(data), "downloaded": size, "url": entry["url"]}
    install(directory, entry["id"], data, info)
    unit = "addresses" if kind == "ip" else "names"
    left = len(found) - info["entries"]
    out(f"{entry['id']}: {info['entries']} {unit}" + (f" ({left} below another name of the list left out)" if left > 0 else ""))
    return entry_status(entry, info, True, directory)


def sync(ids=None, directory=None, out=print, download=fetch, catalog=None, config=None):
    """Sync the lists IDS (default: the ticked ones). Returns ([rows synced], [(id, why) failed])."""
    catalog = catalog or load_catalog()
    known = lists_by_id(catalog)
    wanted = list(ids) if ids else enabled_ids(catalog, config)
    unknown = [ident for ident in wanted if ident not in known]
    if unknown:
        raise ValueError(f"no such list: {', '.join(unknown)} (sandbox-ai dns-lists catalog)")
    done, failed = [], []
    for ident in wanted:
        try:
            if known[ident].get("builtin"):  # (the package's own file: copied, never downloaded)
                builtin_install([ident], directory, catalog)
                done.append(entry_status(known[ident], read_state(directory).get(ident), True, directory))
                continue
            done.append(sync_one(known[ident], directory, out, download))
        except (ValueError, OSError) as exc:
            failed.append((ident, printable(exc, 500)))
    return done, failed


def sync_due(directory=None, now=None, catalog=None, config=None):
    """`sandbox-ai update` syncs along: a ticked list not fetched within SYNC_EVERY is due."""
    state = read_state(directory)
    clock = time.time() if now is None else now
    builtin = set(builtin_ids(catalog))
    for ident in enabled_ids(catalog, config):
        if ident in builtin:  # (nothing to download)
            continue
        fetched = stamp_seconds((state.get(ident) or {}).get("fetched"))
        if fetched is None or clock - fetched >= SYNC_EVERY:
            return True
    return False


def sync_with_update(out=print, directory=None, download=fetch):
    """What `sandbox-ai update` does for the lists you ticked: sync them, at most once a day, and say so. A failure is
    one line and never fails the update. None when nothing is ticked or nothing is due."""
    try:
        if not sync_due(directory):
            return None
        out("sandbox-ai: syncing the DNS blocklists you ticked (sandbox-ai dns-lists status)")
        done, failed = sync(None, directory, out=lambda line: None, download=download)
    except (ValueError, OSError) as exc:
        out(f"sandbox-ai: the DNS blocklists were not synced: {printable(exc, 400)}")
        return None
    for ident, why in failed:
        out(f"sandbox-ai: the DNS blocklist {ident} was not synced: {why}")
    if done:
        out(f"sandbox-ai: synced {len(done)} DNS blocklist{'' if len(done) == 1 else 's'}: "
            f"{sum(row['entries'] for row in done)} entries")
    return done


# --- status ------------------------------------------------------------------------------------------------------

def status(directory=None, now=None, catalog=None, config=None, verify=False):
    """What `status` and doctor say: {"directory", "enabled": [ids], "lists": [row of every ticked list], "stale",
    "problems": [text], "entries"}. Reads the state only (never the lists) unless VERIFY."""
    directory = Path(directory) if directory is not None else data_dir()
    catalog = catalog or load_catalog()
    try:
        config = config or read_config()
    except ValueError as exc:  # (said as the one problem: nothing is ticked as far as a start can tell)
        return {"directory": str(directory), "enabled": [], "lists": [], "muted": [], "stale": False, "entries": 0,
                "problems": [str(exc)], "error": str(exc)}
    enabled = enabled_ids(catalog, config)
    with contextlib.suppress(OSError):
        builtin_install(enabled, directory, catalog)
    state = read_state(directory)
    rows = [entry_status(entry, state.get(entry["id"]), entry["id"] in enabled, directory, now, verify)
            for entry in catalog["lists"] if entry["id"] in enabled]
    return {"directory": str(directory), "enabled": enabled, "lists": rows, "muted": config["muted"],
            "stale": any(row["stale"] for row in rows), "entries": sum(row["entries"] for row in rows),
            "problems": [f"{row['name']}: {row['problem']}" for row in rows if row["problem"]]}


def status_lines(info, colour=None):
    t = module("textout")
    if info.get("error"):
        return [t.style(f"problem: {info['error']}", "bad", colour)]
    if not info["enabled"]:
        return ["no DNS blocklist is ticked: nothing is refused by name beyond your allow-list",
                "Tick some: sandbox-ai dns-lists catalog, then sandbox-ai dns-lists enable ID... (or --recommended)"]
    lines, rows = [f"{len(info['enabled'])} DNS blocklist{'' if len(info['enabled']) == 1 else 's'} ticked, "
                   f"{info['entries']} entries here:"], []
    for row in info["lists"]:
        age = f"{row['age_days']} day{'' if row['age_days'] == 1 else 's'}" if row["synced"] else "-"
        rows.append([row["id"], row["category"], row["entries"] if row["synced"] else "-",
                     t.style(age, "warn", colour) if row["synced"] and row["stale"] else age,
                     t.state("muted" if row["id"] in info["muted"] else "not synced" if not row["synced"] else
                             "stale" if row["stale"] else "ok", colour)])
    t.grid(["LIST", "CATEGORY", "ENTRIES", "AGE", "STATE"], rows, right=(2, 3), out=lines.append, colour=colour)
    for problem in info["problems"]:
        lines.append(t.style(f"  problem: {problem}", "bad", colour))
    return lines


# --- what a start gives its proxy -------------------------------------------------------------------------------

def mount_dir(directory=None):
    """The folder a start mounts for its proxy and DNS stub (runtime.DNS_LISTS_DIR), or None without any copy."""
    directory = Path(directory) if directory is not None else data_dir()
    with contextlib.suppress(OSError):
        if any(directory.glob("*.list")):
            return directory
    return None


def start_lists(chosen=None, off=False, default=None, catalog=None, config=None):
    """(ids, unknown) of the lists a start enforces: --no-dns-lists (OFF): none; --dns-lists IDS (CHOSEN): those;
    else defaults.json's dns_lists (DEFAULT: False for none, a list of ids), else the ticked ones. UNKNOWN: ids named
    that the catalog does not have."""
    known = lists_by_id(catalog)
    if off:
        return [], []
    if chosen is not None:
        wanted = list(chosen)
    elif default is False:
        return [], []
    elif isinstance(default, list):
        wanted = [ident for ident in default if isinstance(ident, str)]
    else:
        return enabled_ids(catalog, config), []
    return [ident for ident in dict.fromkeys(wanted) if ident in known], [ident for ident in wanted if ident not in known]


def proxy_settings(ids, exceptions=(), directory=None, catalog=None, asker=None, muted=(), exact=()):
    """proxy.json's "dns_lists" (runtime.DnsBlocklists): the lists to search, which exist here (a ticked list that is
    not synced refuses nothing), and the names that pass anyway: EXCEPTIONS (yours, `dns-lists allow`) with the names
    below them, EXACT (a start's --allow-host names) that very name only (review 2026-12-02 r4-4). Returns
    (settings, missing)."""
    known = lists_by_id(catalog)
    directory = Path(directory) if directory is not None else data_dir()
    lists, missing = [], []
    with contextlib.suppress(OSError):  # (one that cannot be written is said as missing below)
        builtin_install(list(ids), directory, catalog)
    for ident in ids:
        entry = known.get(ident)
        if entry is None:
            continue
        if not list_path(ident, directory).is_file():
            missing.append(ident)
            continue
        lists.append({"id": ident, "name": entry["name"], "category": entry["category"],
                      "kind": entry.get("kind", "domains"), "file": f"{ident}.list"})
    settings = {"lists": lists, "allow": sorted(set(exceptions)), "muted": sorted(set(muted))}
    if exact:
        settings["allow_exact"] = sorted(set(exact))
    if asker:
        settings["asker"] = asker
    return settings, missing


def start_notes(ids, missing, unknown, stale=(), covered=(), recommend=False, empty=()):
    """The lines a start says about the lists: ticked but not synced, stale, a host it allows that a list has, an
    unknown id, and (modes high and paranoid, nothing ticked: RECOMMEND) a suggestion."""
    notes = []
    if unknown:
        notes.append(f"note: --dns-lists: no such list {', '.join(unknown)} (sandbox-ai dns-lists catalog)")
    if missing:
        notes.append(f"note: the DNS blocklist{'s' if len(missing) > 1 else ''} {', '.join(missing)} {'are' if len(missing) > 1 else 'is'} "
                     "ticked but not synced on this machine, so nothing is refused by it: sandbox-ai dns-lists sync")
    if empty:
        notes.append(f"note: the DNS blocklist file{'s' if len(empty) > 1 else ''} of {', '.join(empty)} "
                     f"{'are' if len(empty) > 1 else 'is'} empty on this machine, so nothing is refused by "
                     f"{'them' if len(empty) > 1 else 'it'}: sandbox-ai dns-lists sync")
    if stale:
        notes.append(f"note: the DNS blocklist copies of {', '.join(stale)} are older than {STALE_DAYS} days: "
                     "sandbox-ai dns-lists sync")
    for host, lists in covered:
        notes.append(f"note: {host}, a host this start allows, is on the DNS blocklist {', '.join(lists)}: it is "
                     f"refused; to let it pass: sandbox-ai dns-lists allow {host}")
    if recommend and not set(ids) - set(builtin_ids()):  # (the built-in list alone: none you ticked)
        notes.append("note: no DNS blocklist is ticked; in this security mode the recommended ones are a good start: "
                     "sandbox-ai dns-lists enable --recommended, then sandbox-ai dns-lists sync")
    return notes


# --- hits ------------------------------------------------------------------------------------------------------

def hits_from(entries):
    """The hits in safeguard records (kind "dns-list"): [{"host", "list", "name", "category", "asker", "via", "count",
    "first", "last"}], one row per name, list and asker. A record says how many times so far (its "hits"); of one
    name, list, asker and way the largest counts, and the ways (the DNS stub's, the proxy's) are added. Most asked
    first."""
    ways = {}
    for entry in entries:
        details = entry.get("details") if isinstance(entry.get("details"), dict) else {}
        host = details.get("host") or entry.get("target")
        if entry.get("kind") != "dns-list" or not host:
            continue
        key = (host, details.get("list"), details.get("asker"), details.get("via"))
        count = details.get("hits") if isinstance(details.get("hits"), int) else entry.get("count") or 1
        row = ways.setdefault(key, {"host": host, "list": details.get("list"), "name": details.get("list_name"),
                                    "category": details.get("category"), "asker": details.get("asker"),
                                    "via": details.get("via"), "count": 0, "first": entry.get("time"),
                                    "last": entry.get("time"), "run": entry.get("run")})
        row["count"] = max(row["count"], count)
        row["last"] = max(str(row["last"]), str(entry.get("time")))
        row["first"] = min(str(row["first"]), str(entry.get("time")))
    found = {}
    for (host, ident, asker, _), row in ways.items():
        merged = found.setdefault((host, ident, asker), {**row, "count": 0, "via": []})
        merged["count"] += row["count"]
        merged["via"] = sorted({*merged["via"], row["via"]} - {None})
        merged["last"] = max(str(merged["last"]), str(row["last"]))
        merged["first"] = min(str(merged["first"]), str(row["first"]))
    return sorted(found.values(), key=lambda row: (-row["count"], row["host"]))


def hit_summary(hits, top=5):
    """{"total", "names", "lists": [{"list", "name", "category", "count", "names"}], "top": [{"host", "count"}]}."""
    lists = {}
    names = {}
    for row in hits:
        entry = lists.setdefault(row["list"], {"list": row["list"], "name": row["name"], "category": row["category"],
                                               "count": 0, "names": 0})
        entry["count"] += row["count"]
        entry["names"] += 1
        names[row["host"]] = names.get(row["host"], 0) + row["count"]
    return {"total": sum(row["count"] for row in hits), "names": len(names),
            "lists": sorted(lists.values(), key=lambda row: -row["count"]),
            "top": [{"host": host, "count": count} for host, count in
                    sorted(names.items(), key=lambda item: (-item[1], item[0]))[:top]]}


def run_hits(run=None, files=None):
    """The hits of RUN (or of the safeguard files FILES)."""
    safeguards = module("safeguards")
    if files is None:
        found = safeguards.find_run(safeguards.run_id(run)) if run else None
        if run and found is None:
            raise ValueError(f"no records of a run {run!r} found")
        files = [found] if found else [safeguards.default_log_dir(Path(os.getcwd()).resolve()) / safeguards.FILE]
    keep = safeguards.matcher(safeguards.run_id(run) if run else None, ["dns-list"])
    return hits_from(safeguards.collect(files, keep))


def end_line(counts, run):
    """The line of a run's end for N hits ({"total", "names", "lists"})."""
    if not counts or not counts.get("total"):
        return None
    lists = ", ".join(sorted({row["name"] or row["list"] for row in counts["lists"]})[:4])
    return (f"DNS blocklists: {counts['total']} refused ({counts['names']} name{'' if counts['names'] == 1 else 's'}; "
            f"{lists}): sandbox-ai dns-lists hits {run}")


# --- the command -----------------------------------------------------------------------------------------------

def catalog_document(catalog=None, config=None):
    """`catalog --json`."""
    catalog = catalog or load_catalog()
    ticked = set((config or read_config())["enabled"])
    titles = {entry["id"]: entry for entry in catalog.get("categories", []) if isinstance(entry, dict)}
    categories = []
    for category in CATEGORIES:
        rows = [{**entry, "kind": entry.get("kind", "domains"), "enabled": entry["id"] in ticked,
                 "recommended": bool(entry.get("recommended"))}
                for entry in catalog["lists"] if entry["category"] == category]
        if rows:
            title = titles.get(category, {})
            categories.append({"id": category, "title": title.get("title", category),
                               "title_de": title.get("title_de", title.get("title", category)),
                               "note": title.get("note"), "note_de": title.get("note_de"), "lists": rows})
    return {"categories": categories, "enabled": [i for i in lists_by_id(catalog) if i in ticked],
            "recommended": recommended(catalog), "exclusive": exclusive_groups(catalog),
            "sources": catalog.get("sources", [])}


def catalog_lines(document, colour=None):
    t = module("textout")
    lines = []
    for category in document["categories"]:
        lines.append("")
        t.section(category["title"], lines.append, colour)
        rows = [["[x]" if entry["enabled"] else "[ ]", entry["id"], entry["source"],
                 entry["name"] + (f" ({t.style('recommended', 'ok', colour)})" if entry["recommended"] else "")
                 + f"; licence {entry['license']}"] for entry in category["lists"]]
        t.table(["", "ID", "SOURCE", "LIST"], rows, lines.append, indent=2, colour=colour)
    lines.append("")
    t.prose("Tick: sandbox-ai dns-lists enable ID... (or --recommended), then sandbox-ai dns-lists sync.", lines.append)
    lines.append("Notes and addresses: sandbox-ai dns-lists catalog --json")
    return lines


def parser():
    p = argparse.ArgumentParser(prog="sandbox-ai dns-lists", description=__doc__.split("\n\n")[0],
                                epilog="Nothing is looked up outside this machine except by sync, which downloads "
                                       "the lists you ticked from their projects. The lists judge names: a CNAME that "
                                       "hides a listed name behind an unlisted one, and a raw TCP connection to an "
                                       "allowed IP address, are not covered by them.")
    sub = p.add_subparsers(dest="command")
    for name, text in (("catalog", "The lists, by category, with what is ticked"),
                       ("status", "What is ticked, how old each copy is, how many names")):
        command = sub.add_parser(name, help=text)
        command.add_argument("--json", action="store_true", help="As JSON")
    ticked = sub.add_parser("enable", help="Tick lists (a second variant of an exclusive group replaces the first)")
    ticked.add_argument("ids", nargs="*", metavar="ID")
    ticked.add_argument("--recommended", action="store_true", help="The recommended lists")
    ticked.add_argument("--json", action="store_true", help="As JSON")
    unticked = sub.add_parser("disable", help="Untick lists")
    unticked.add_argument("ids", nargs="*", metavar="ID")
    unticked.add_argument("--all", action="store_true", help="Every list")
    unticked.add_argument("--json", action="store_true", help="As JSON")
    synced = sub.add_parser("sync", help="Download the ticked lists (or the ones named) here")
    synced.add_argument("ids", nargs="*", metavar="ID")
    synced.add_argument("--json", action="store_true", help="As JSON")
    checked = sub.add_parser("check", help="Which ticked lists have a name? Looked up here, nothing is sent")
    checked.add_argument("domains", nargs="+", metavar="DOMAIN")
    checked.add_argument("--in-list", dest="ids", action="append", metavar="ID", help="Look in this list (ticked or not)")
    checked.add_argument("--json", action="store_true", help="As JSON")
    for name, text in (("allow", "Your exception: a name (and the names below it) that passes whatever a list says"),
                       ("forget", "Take an exception back")):
        command = sub.add_parser(name, help=text)
        command.add_argument("domains", nargs="+", metavar="DOMAIN")
        where = command.add_mutually_exclusive_group()
        where.add_argument("--project", metavar="DIR", help="The project's folder (default: this one)")
        where.add_argument("--everywhere", action="store_true", help="Every project")
    listed = sub.add_parser("list", help="The exceptions")
    listed.add_argument("--project", metavar="DIR", default=".", help="The project's folder (default: this one)")
    listed.add_argument("-a", "--all", action="store_true", help="Every project's")
    listed.add_argument("--json", action="store_true", help="As JSON")
    for name, text in (("mute", "A list's hits are recorded, never announced"), ("unmute", "Announce its hits again")):
        command = sub.add_parser(name, help=text)
        command.add_argument("ids", nargs="+", metavar="ID")
    hit = sub.add_parser("hits", help="The names a run asked for that a ticked list refused")
    hit.add_argument("start", nargs="?", metavar="START", help="A run id or the name of a start (default: this "
                                                             "project's runs)")
    hit.add_argument("--json", action="store_true", help="As JSON")
    return p


def main(argv=None, out=print):
    argv = list(sys.argv[1:] if argv is None else argv)
    a = parser().parse_args(argv or ["status"])
    try:
        if a.command == "catalog":
            document = catalog_document()
            for line in [json.dumps(document, indent=2)] if a.json else catalog_lines(document):
                out(line)
            return 0
        if a.command == "status":
            info = status()
            for line in [json.dumps(info, indent=2)] if a.json else \
                    [part for line in status_lines(info) for part in module("textout").fit(line)]:
                out(line)
            if not a.json and not info.get("error"):  # (what it found to sync: asked once, synced right here)
                synced = sync_offered(to_sync(info), out)
                if synced is not None:
                    return synced
            return 1 if info.get("error") else 0  # (a damaged choices file: said, and not "fine")
        if a.command == "enable":
            ids = list(a.ids) + (recommended() if a.recommended else [])
            if not ids:
                raise ValueError("name the lists to tick (sandbox-ai dns-lists catalog), or --recommended")
            ticked, replaced = enable(ids)
            if a.json:
                out(json.dumps({"enabled": enabled_ids(), "replaced": [list(item) for item in replaced]}))
                return 0
            for old, new, group in replaced:
                out(f"{new} replaces {old}: only one of {group} at a time")
            for ident in ticked:
                out(f"ticked {ident}")
            missing = [ident for ident in ticked if not list_path(ident).is_file()]
            if missing:
                out(f"not on this machine yet: {', '.join(missing)} - sandbox-ai dns-lists sync")
                synced = sync_offered(missing, out)  # (asked once, synced right here: round 9)
                return 0 if synced is None else synced
            return 0
        if a.command == "disable":
            ids = list(a.ids) or (enabled_ids() if a.all else [])
            if not ids:
                raise ValueError("name the lists to untick, or --all")
            gone = disable(ids)
            if a.json:
                out(json.dumps({"enabled": enabled_ids()}))
                return 0
            for ident in gone:
                out(f"unticked {ident}")
            for ident in sorted(set(ids) - set(gone)):
                out(f"{ident} was not ticked")
            return 0
        if a.command == "sync":
            if not a.ids and not enabled_ids():
                chosen = recommended()
                if a.json or not chosen or not module("fixes").step_asked(
                        "no list is ticked: tick the recommended ones and sync them",
                        ["sandbox-ai", "dns-lists", "enable", "--recommended"]):
                    raise ValueError("no list is ticked: sandbox-ai dns-lists enable ID... (or --recommended) first")
                for ident in enable(chosen)[0]:
                    out(f"ticked {ident}")
            done, failed = sync(a.ids or None, out=(lambda line: None) if a.json else out)
            if a.json:
                out(json.dumps({"synced": done, "failed": [{"id": ident, "error": why} for ident, why in failed]}))
            for ident, why in failed:
                print(f"sandbox-ai dns-lists: {ident}: {why}", file=sys.stderr)
            return 1 if failed else 0
        if a.command == "check":
            rows = []
            for domain in a.domains:
                rows.append({"domain": clean_name(domain) or domain, "lists": lookup(domain, a.ids)})
            if a.json:
                out(json.dumps(rows, indent=2))
            else:
                if not enabled_ids() and not a.ids:
                    out("no DNS blocklist is ticked: sandbox-ai dns-lists enable ID...")
                for row in rows:
                    out(f"{printable(row['domain'])}: " + ("on " + ", ".join(
                        f"{item['name']} ({item['category']}; {item['matched']})" for item in row["lists"])
                        if row["lists"] else "on no ticked list"))
            return 1 if any(row["lists"] for row in rows) else 0
        if a.command == "allow":
            project = None if a.everywhere else (a.project or ".")
            added = allow(a.domains, project)
            where = "every project" if project is None else project_key(project)
            for name in added:
                out(f"allowed {name} (and the names below it) in every run of {where}, whatever a DNS blocklist "
                    "says (from the next start on)")
            for name in sorted({clean_name(d) for d in a.domains} - set(added)):
                out(f"{name} was allowed already")
            return 0
        if a.command == "forget":
            project = None if a.everywhere else (a.project or ".")
            gone = forget(a.domains, project)
            for name in gone:
                out(f"forgot {name}")
            missing = sorted({clean_name(d) or d for d in a.domains} - set(gone))
            for name in missing:
                print(f"sandbox-ai dns-lists: {name} is not an exception of "
                      f"{'every project' if project is None else project_key(project)}", file=sys.stderr)
            return 1 if missing else 0
        if a.command == "list":
            config = read_config()
            rows = [{"project": None, "domain": name} for name in config["everywhere"]]
            for project, names in sorted(config["projects"].items()):
                if a.all or project == project_key(a.project):
                    rows += [{"project": project, "domain": name} for name in names]
            if a.json:
                out(json.dumps(rows, indent=2))
            elif not rows:
                out("(none)")
            else:
                module("textout").table(["PROJECT", "DOMAIN"], [[row["project"] or "(every project)", row["domain"]]
                                                              for row in rows], out, indent=0)
            return 0
        if a.command in ("mute", "unmute"):
            for ident in set_muted(a.ids, a.command == "mute"):
                out(f"{a.command}d {ident}: its hits are " + ("recorded, never announced" if a.command == "mute"
                                                              else "announced again"))
            return 0
        if a.command == "hits":
            hits = run_hits(a.start)
            if a.json:
                out(json.dumps({"hits": hits, "summary": hit_summary(hits)}, indent=2))
            elif not hits:
                out("no name was refused by a DNS blocklist")
            else:
                module("textout").table(["COUNT", "NAME", "LIST", "CATEGORY", "ASKED BY", "LAST"],
                                        [[str(row["count"]), printable(row["host"], 80), row["name"] or row["list"] or "?",
                                          row["category"] or "", row["asker"] or "?", str(row["last"] or "")[:19]]
                                         for row in hits], out, indent=0)
            return 0
    except (ValueError, OSError, RuntimeError) as exc:
        print(f"sandbox-ai dns-lists: {printable(exc, 1000)}", file=sys.stderr)
        return 2
    return 2


if __name__ == "__main__":
    sys.exit(main())
