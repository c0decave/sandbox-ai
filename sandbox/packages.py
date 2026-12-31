#!/usr/bin/env python3
"""sandbox-ai packages: the package guard's host side - the offline copy of the known malicious packages and the
packages you allow.

  sandbox-ai packages [status] [--json]              the offline copy: its age, its entries, who signed it; the guard
  sandbox-ai packages sync [--source URL | --from DIR] [--sha256 HEX] [--json]
                                                     fetch the signed copy and check it; replaces the one here
  sandbox-ai packages sync --osv [--from DIR]        build the copy here from OSV's own dumps (not signed: said)
  sandbox-ai packages update [--source URL] [--json] build or refresh the copy now, as the installation and the daily
                                                     update do: the signed copy if the release source publishes a
                                                     newer one, else OSV's dumps (--if-missing, --if-due: their steps)
  sandbox-ai packages check SPEC... [--json]         is this package on the list? Looked up here, nothing is sent
  sandbox-ai packages allow SPEC... [--project DIR]  allow a package in every run of the project
  sandbox-ai packages allow SPEC@VERSION... --everywhere   allow that exact version in every project
  sandbox-ai packages forget SPEC... [--project DIR | --everywhere]   take that back
  sandbox-ai packages list [--project DIR | --all] [--json]     what is allowed
  sandbox-ai packages build --from DIR --out DIR [--sign KEY]   maintainers: make a copy to publish from OSV's dumps

SPEC is ECOSYSTEM:NAME or ECOSYSTEM:NAME@VERSION, the ecosystem one of npm, pypi, crates, go, rubygems, nuget, maven,
packagist: npm:left-pad, npm:@scope/name@1.2.3, pypi:requests@2.32.0, crates:serde, go:github.com/x/y@v1.2.3,
rubygems:rails@7.1.0, nuget:Newtonsoft.Json@13.0.1, maven:org.apache.logging.log4j:log4j-core@2.17.0,
packagist:monolog/monolog@3.5.0.

The guard itself is the connection proxy's (runtime.PackageGuard): for what npm, pip, cargo, go, gem, dotnet, mvn,
gradle and composer download, it
refuses a version that OSV lists as malicious (the advisory MAL-...), asks before a version younger than 14 days, and
records a name the registry does not know or that is brand new (asked about in the modes high and paranoid). Release
dates come from the registry's answers to the agent's own requests. The malicious packages are looked up in the copy
on this machine and nowhere else: no package name ever leaves it for a lookup.

The copy (~/.local/share/sandbox-ai/osv-malicious): osv-malicious.json (when it was made, each list's SHA-256) with
its signature osv-malicious.json.sig, and one list per ecosystem (npm.list ...: NAME, advisory, versions; sorted,
so the proxy searches the file in place). `sync` takes it from the release source (update_source, as sandbox-ai
update) under releases/download/osv-malicious, or from a folder; the signature must be a release key's (the keys
of sandbox/release-signers, in a namespace of its own), every list must match its checksum, and a copy older than
the one here is refused. A copy of your own making that no release key signed (a mirror in your network, made with
`packages build`) is taken only when you name its osv-malicious.json's SHA-256 yourself (--sha256); status and doctor
say that it is not signed. `sandbox-ai update` syncs it along. `sync --osv` instead downloads OSV's dumps of whole
ecosystems (osv-vulnerabilities.storage.googleapis.com/ECOSYSTEM/all.zip: every advisory, no package of yours is
named) and builds the lists here; nobody signs those, and status and doctor say so.

The copy is there without your doing (packages_sync, defaults.json: daily, the default, or off): the installation
builds it when there is none (install.sh, and sandbox-ai install: data:malicious-packages) - the signed copy when the
release source publishes one (every sandbox-ai release publishes it: scripts/publish_osv.py), else OSV's dumps, with
their progress on the terminal; offline, it says so in one line and goes on - and the update timer (sandbox-ai update
mode: a systemd user timer or a LaunchAgent, every 15 minutes, which the installation makes) refreshes it at most once a
day, whatever the update mode is, even in mode off (which asks nothing else of the network): sandbox-ai update --scheduled
runs `packages update` when it is due. The signed copy is taken only when it is newer than the one here; else OSV's dumps
are built (never under a policy that demands signatures). A try that fails - offline, a damaged dump, a full disk - is
recorded (osv-malicious-sync.json beside the copy's folder: the last try, the last success, the last error) and tried
again an hour later; status and doctor show the age, the last try and its error. The dumps are read one at a time and
deleted after (the disk holds the largest, about 2 GiB must be free); the copy that was there stays until the new one
is built and checked, and is replaced in one step (renameat2 with RENAME_EXCHANGE on Linux, renamex_np on macOS, else
two renames): a start sees the old copy or the new one. A sandbox that runs keeps the lists its proxy mapped at its
start (their files live on until it ends): a new copy is seen by the next start. SANDBOX_AI_OSV_DUMPS names a mirror
of OSV's dumps of your own (https, or http to this machine).

The allow-list (~/.config/sandbox-ai/packages.json, per project; --allow-package for one start) lets a package pass
the age check and the new-name check. An exact version can be allowed in every project (--everywhere; "Allow always"
of a package question does that): a young version you checked once is not asked about again elsewhere. It never covers a version on the malicious list: that one is allowed by your
answer to its question only, for that one download.

Standard library only.
"""
import argparse
import contextlib
import fcntl
import gzip
import hashlib
import importlib.util
import io
import json
import os
import re
from pathlib import Path
import shutil
import sys
import tempfile
import threading
import time
import urllib.parse
import zipfile

HERE = Path(__file__).resolve().parent
LOADING = threading.RLock()
_modules = {}

# The copy's format. 1 (until 0.2.86): npm, PyPI, crates.io and Go; a line's versions are "*" or exact versions; every
# advisory is one of OSV's MAL-... . 2: eight ecosystems; a line's versions may be ranges (">=1.95.6 <1.95.8",
# compared by the ecosystem's own version order); the advisory may be DATADOG (an entry of Datadog's dataset) or
# another id of osv.dev (GHSA-...: an advisory of embedded malicious code, CWE-506). A client of format 1 refuses a
# manifest it does not know (another format, a list of an ecosystem it has not), so both are published side by side
# under the same release: osv-malicious.json (+ .sig, osv-malicious-ECOSYSTEM.list.gz) stays format 1, exactly as
# those clients read it, and osv-malicious-2.json (+ .sig, osv-malicious-2-ECOSYSTEM.list.gz) is format 2. This
# client asks for format 2 first and takes format 1 from a source that has no other (an older mirror). On this
# machine the copy is one folder either way: osv-malicious.json (its "format" says which), its signature, the lists.
FORMAT = 2
FORMATS = (1, 2)
MANIFEST, SIGNATURE = "osv-malicious.json", "osv-malicious.json.sig"
PUBLISHED = {1: ("osv-malicious.json", "osv-malicious-{}.gz"), 2: ("osv-malicious-2.json", "osv-malicious-2-{}.gz")}
LEGACY_ECOSYSTEMS = ("npm", "pypi", "crates", "go")   # the lists of format 1
LEGACY_NAME = 214                                     # characters of a name in format 1
STATE = "state.json"                      # beside the copy: when it was synced, from where, who signed it
RELEASE_TAG = "osv-malicious"             # SOURCE/releases/download/osv-malicious/FILE
OSV_DUMPS = "https://osv-vulnerabilities.storage.googleapis.com"
OSV_DUMPS_ENV = "SANDBOX_AI_OSV_DUMPS"    # a mirror of OSV's dumps of your own (https, or http to this machine)
OSV_NAMES = {"npm": "npm", "pypi": "PyPI", "crates": "crates.io", "go": "Go", "rubygems": "RubyGems", "nuget": "NuGet",
             "maven": "Maven", "packagist": "Packagist"}  # ours: OSV's ecosystem (and folder)
ECOSYSTEMS = tuple(OSV_NAMES)             # runtime.PACKAGE_ECOSYSTEMS (a test keeps them the same)
MANIFEST_LIMIT = 1 << 20
LIST_LIMIT = 512 << 20                    # bytes of one list, unpacked
DUMP_LIMIT = 4 << 30                      # bytes of one of OSV's dumps
ENTRY_LIMIT = 8 << 20                     # bytes of one advisory in a dump
VERSIONS_LIMIT = 500                      # versions listed for one advisory; more: every version
STALE_DAYS = 14                           # doctor and status warn about a copy older than this
SIGNED_KEEP_DAYS = STALE_DAYS             # a signed copy younger than this is not replaced by a build of our own
OLD_DAYS = 30                             # a signed copy older than this is taken only when you say so (--old)
AHEAD_SECONDS = 86400                     # a copy dated further ahead of this machine's clock than this is never taken
NEWEST = ".osv-malicious-newest.json"     # beside the copy: the newest signed copy this machine took (a replay's bar)
SHRINK = 2                                # a build with a list less than 1/SHRINK of the one here is refused
MALICIOUS_CODE = b"CWE-506"               # an advisory of osv.dev without a MAL- id that names embedded malicious code
SYNC_EVERY = 86400                        # `sandbox-ai update` syncs at most this often by itself
RETRY_AFTER = 3600                        # the daily refresh tries again this long after a failure
SYNC_SETTING = "packages_sync"            # in defaults.json: daily (the default) or off
SYNC_SETTINGS = ("daily", "off")
SYNC_RECORD = "osv-malicious-sync.json"   # beside the copy's folder: the last try, the last success, the last error
MIN_FREE = 2 << 30                        # bytes free the build from OSV's dumps asks for (one dump at a time is kept)
FETCH_TIMEOUT = 60
NO_FETCH_ENV = "SANDBOX_AI_NO_PACKAGES_FETCH"  # =1: a start fetches no copy of its own (tests/conftest.py)
UPDATE_TIMEOUT = 15                       # the sync that goes along with an update never holds it up for long


def module(name):
    """A sibling module, loaded once by its path (the launcher runs with python -I)."""
    with LOADING:
        if name not in _modules:
            spec = importlib.util.spec_from_file_location(f"sandbox_ai_{name}_for_packages", HERE / f"{name}.py")
            loaded = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(loaded)
            _modules[name] = loaded
        return _modules[name]


def runtime():
    return module("runtime")


def osv_ring():
    """The key ring that signs the copy: the release keys, in a namespace of its own - a release's signature is
    none of a copy's, and the other way round."""
    keys = module("release_keys")
    return {"namespace": "sandbox-ai-osv", "principal": keys.PRINCIPAL, "signers": keys.SIGNERS, "label": "release"}


def printable(text, limit=300):
    text = "".join(char if char.isprintable() else "?" for char in str(text))
    return text if len(text) <= limit else text[:limit - 1] + "…"


def stamp(seconds=None):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(seconds))


def stamp_seconds(value):
    """The seconds since the epoch of a time as stamp() writes it (2026-11-19T10:00:00Z), or None. The copy's own
    times: read without the runtime (doctor, the status and a start's note load no 18000 lines for a date)."""
    import calendar
    try:
        return calendar.timegm(time.strptime(value, "%Y-%m-%dT%H:%M:%SZ")) if isinstance(value, str) else None
    except (ValueError, OverflowError):
        return None


# --- where things are ---------------------------------------------------------------------------------------------

def data_dir():
    """The offline copy's folder."""
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "sandbox-ai" / "osv-malicious"


def allow_file():
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "sandbox-ai" / "packages.json"


def osv_dumps():
    """Where OSV's dumps are fetched from: OSV's own bucket, or the mirror SANDBOX_AI_OSV_DUMPS names (https, or http
    to this machine: a mirror in your network, the tests)."""
    chosen = os.environ.get(OSV_DUMPS_ENV)
    return check_url(chosen) if chosen else OSV_DUMPS


def sync_setting(path=None):
    """packages_sync of defaults.json: "daily" (the default - a copy is built at the installation and refreshed once a
    day) or "off". Anything else, or a file that cannot be read: the default. SANDBOX_AI_NO_PACKAGES=1 in the
    environment counts as "off" (tests, a host that builds the copy some other way)."""
    if os.environ.get("SANDBOX_AI_NO_PACKAGES") == "1":
        return "off"
    path = Path(path) if path else Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "sandbox-ai" \
        / "defaults.json"
    document = read_json(path, 1 << 20) or {}
    return document[SYNC_SETTING] if document.get(SYNC_SETTING) in SYNC_SETTINGS else SYNC_SETTINGS[0]


# --- the lists ----------------------------------------------------------------------------------------------------

def list_line(name, advisory, versions):
    """One line of a list: NAME, ADVISORY and VERSIONS (None: every version)."""
    return f"{name}\t{advisory}\t{'*' if versions is None else ','.join(sorted(versions))}\n".encode("ascii")


def version_item(text):
    """TEXT is what a list's versions hold in format 2: a version, or a range of them (">=A", "<B", "<=B", ">=A <B",
    ">=A <=B")."""
    rt = runtime()
    if rt.PACKAGE_VERSION.fullmatch(text) and text[0] not in "<>":
        return True
    bounds = text.split(" ")
    signs = [bound[:2] if bound[:2] in (">=", "<=") else bound[:1] for bound in bounds]
    return signs in ([">="], ["<"], ["<="], [">=", "<"], [">=", "<="]) and all(
        rt.PACKAGE_VERSION.fullmatch(bound[len(sign):]) and bound[len(sign)] not in "<>="
        for bound, sign in zip(bounds, signs) if len(bound) > len(sign)) and all(
        len(bound) > len(sign) for bound, sign in zip(bounds, signs))


def check_list(data, name="the list", format=FORMAT):
    """The number of entries of the list DATA (bytes); ValueError when it is not one: every line NAME, advisory and
    versions, in ASCII, and the lines sorted - the proxy searches it as a sorted file, and one that is not would
    hide entries. FORMAT 1: a name of at most 214 characters, versions without ranges (what a client until 0.2.86
    takes)."""
    rt = runtime()
    count, before = 0, b""
    legacy = format == 1
    for number, line in enumerate(data.split(b"\n"), 1):
        if not line:
            if number <= data.count(b"\n"):
                raise ValueError(f"{name}, line {number}: an empty line")
            continue
        fields = line.split(b"\t")
        try:
            text = [field.decode("ascii") for field in fields]
        except UnicodeDecodeError:
            raise ValueError(f"{name}, line {number}: not ASCII") from None
        if len(text) != 3 or not rt.PACKAGE_NAME.fullmatch(text[0]) or not rt.PACKAGE_ADVISORY.fullmatch(text[1]) or \
                (legacy and len(text[0]) > LEGACY_NAME) or \
                not (text[2] == "*" or all(rt.PACKAGE_VERSION.fullmatch(v) if legacy else version_item(v)
                                           for v in text[2].split(","))):
            raise ValueError(f"{name}, line {number}: not NAME, advisory and versions")
        if line <= before:
            raise ValueError(f"{name}, line {number}: not sorted (or twice)")
        before, count = line, count + 1
    if data and not data.endswith(b"\n"):
        raise ValueError(f"{name}: the last line is cut")
    return count


def affected_ranges(affected, ecosystem):
    """The ranges of an OSV "affected" entry as a list's items ([">=1.95.6 <1.95.8", ...]): each pair of events of
    its SEMVER and ECOSYSTEM ranges (introduced, then fixed, last_affected or limit). None where a range covers
    every version (introduced 0 and nothing after) or cannot be written - a bound the ecosystem's order does not
    read, events in no order: every version then, the safe side. Ranges of commits (GIT) say nothing of versions."""
    rt = runtime()
    items = []
    for entry in affected.get("ranges") if isinstance(affected.get("ranges"), list) else []:
        if not isinstance(entry, dict) or entry.get("type") not in ("SEMVER", "ECOSYSTEM"):
            continue
        low, opened = None, False
        for event in entry.get("events") if isinstance(entry.get("events"), list) else []:
            if not isinstance(event, dict) or len(event) != 1:
                return None
            (kind, value), = event.items()
            bound = rt.package_version(ecosystem, value) if isinstance(value, str) and value != "0" else None
            if value != "0" and (bound is None or rt.PackageVersions.key(ecosystem, bound) is None):
                return None
            if kind == "introduced":
                if opened:
                    return None
                low, opened = bound, True
            elif kind in ("fixed", "last_affected", "limit") and opened and bound is not None:
                upper = ("<=" if kind == "last_affected" else "<") + bound
                items.append(f">={low} {upper}" if low is not None else upper)
                low, opened = None, False
            else:
                return None
        if opened:
            if low is None:
                return None  # from the first release on, never fixed: every version
            items.append(f">={low}")
    return items


def affected_versions(affected, ecosystem, legacy=False):
    """The versions an OSV "affected" entry names for the lists: None for every version, else a set of versions and
    ranges - the versions it lists and the ranges it gives (affected_ranges), so that a compromised package's clean
    versions stay clean (npm:@solana/web3.js: 1.95.6 and 1.95.7 of MAL-2024-11183, not 1.98.0). Every version: a
    range from the first release on with no fix, nothing said at all, a version or a bound that cannot be kept, or
    more versions than a line holds where no range says the same. LEGACY (format 1, which compares no order): any
    range that is open, and any range without a list of versions, is every version."""
    rt = runtime()
    ranges = affected.get("ranges") if isinstance(affected.get("ranges"), list) else []
    listed = affected.get("versions") if isinstance(affected.get("versions"), list) else []
    versions = {rt.package_version(ecosystem, value) for value in listed}
    versions.discard(None)
    whole = len(versions) == len(set(map(str, listed)))  # (every version it lists could be kept)
    if legacy:
        for entry in ranges:
            events = entry.get("events") if isinstance(entry, dict) and isinstance(entry.get("events"), list) else []
            keys = {key for event in events if isinstance(event, dict) for key in event}
            if "introduced" in keys and not keys & {"fixed", "last_affected", "limit"}:
                return None
        return versions if versions and len(versions) <= VERSIONS_LIMIT and whole else None
    items = affected_ranges(affected, ecosystem)
    if items is None or not whole or (not items and not versions):
        return None
    if len(versions) > VERSIONS_LIMIT:
        if not items:
            return None
        versions = set()  # (the ranges say which: OSV lists the versions of a range beside it)
    # (a version a range holds already is not written twice)
    within = rt.PackageVersions.within
    return {version for version in versions if not any(within(ecosystem, version, item) for item in items)} | set(items)


def malicious_code(document):
    """An advisory of osv.dev without a MAL- id says the package holds embedded malicious code (CWE-506 in its
    database_specific.cwe_ids): event-stream 3.3.6, ua-parser-js 0.7.29 - a compromised release that got a GHSA."""
    specific = document.get("database_specific") if isinstance(document.get("database_specific"), dict) else {}
    cwes = specific.get("cwe_ids") if isinstance(specific.get("cwe_ids"), list) else []
    return MALICIOUS_CODE.decode() in cwes


def advisory_lines(document, legacy=False):
    """{ecosystem: [(name, advisory, versions)]} of one OSV advisory DOCUMENT; {} unless it is a malicious-package
    one (MAL-...) that was not withdrawn - or another advisory of embedded malicious code (malicious_code), which
    counts for the versions it names and never for a whole package. LEGACY: as format 1 has it - MAL- alone, its
    four ecosystems, no ranges, names of at most 214 characters."""
    rt = runtime()
    ident = document.get("id") if isinstance(document, dict) else None
    if not isinstance(ident, str) or not rt.PACKAGE_ADVISORY.fullmatch(ident) or document.get("withdrawn") or \
            ident.upper().startswith(rt.PACKAGE_DATADOG):
        return {}
    listed_only = not ident.startswith("MAL-")
    if listed_only and (legacy or not malicious_code(document)):
        return {}
    ours = {theirs: mine for mine, theirs in OSV_NAMES.items() if not legacy or mine in LEGACY_ECOSYSTEMS}
    found = {}
    for affected in document.get("affected") if isinstance(document.get("affected"), list) else []:
        package = affected.get("package") if isinstance(affected, dict) else None
        if not isinstance(package, dict):
            continue
        ecosystem = ours.get(str(package.get("ecosystem", "")).split(":")[0])
        name = rt.package_name(ecosystem, package.get("name")) if ecosystem else None
        if not name or (legacy and len(name) > LEGACY_NAME):
            continue
        versions = affected_versions(affected, ecosystem, legacy)
        if listed_only and versions is None:
            continue
        found.setdefault(ecosystem, []).append((name, ident, versions))
    return found


def merge_lines(entries):
    """The list (bytes) of ENTRIES [(name, advisory, versions)]: one line per name and advisory (its versions joined;
    every version wins), sorted by their bytes."""
    merged = {}
    for name, advisory, versions in entries:
        key = (name, advisory)
        if versions is None or merged.get(key, ()) is None:
            merged[key] = None
        else:
            merged[key] = set(versions) | merged.get(key, set())
    return b"".join(sorted(list_line(name, advisory, versions) for (name, advisory), versions in merged.items()))


def read_dump(path, into, legacy=None):
    """Add the malicious-package advisories of the OSV dump PATH (a .zip of advisories, a folder of .json files, or
    one .json) to INTO ({ecosystem: [entries]}) - and, LEGACY given (a dict), as format 1 has them to that; returns
    how many advisories it read."""
    count = 0

    def take(data):
        nonlocal count
        with contextlib.suppress(ValueError, RecursionError, UnicodeError):
            document = json.loads(data)
            for ecosystem, entries in advisory_lines(document).items():
                into.setdefault(ecosystem, []).extend(entries)
            if legacy is not None:
                for ecosystem, entries in advisory_lines(document, legacy=True).items():
                    legacy.setdefault(ecosystem, []).extend(entries)
        count += 1
    path = Path(path)
    if path.is_dir():
        for file in sorted(path.rglob("*.json")):
            if file.is_file() and file.stat().st_size <= ENTRY_LIMIT:
                take(file.read_bytes())
        for file in sorted(path.rglob("*.zip")):
            count += read_dump(file, into, legacy)
    elif zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as archive:
            for info in archive.infolist():
                # Only the malicious-package advisories are parsed (a dump holds every advisory of the ecosystem):
                # MAL-..., and of the others those that name embedded malicious code (malicious_code).
                name = info.filename.rsplit("/", 1)[-1]
                if not name.endswith(".json") or info.file_size > ENTRY_LIMIT:
                    continue
                if name.startswith("MAL-"):
                    take(archive.read(info))
                else:
                    data = archive.read(info)
                    if MALICIOUS_CODE in data:
                        take(data)
    elif path.is_file() and path.stat().st_size <= ENTRY_LIMIT:
        take(path.read_bytes())
    else:
        raise ValueError(f"{path}: not a folder, a .zip or a .json of OSV advisories")
    return count


def make_copy(entries, generated=None, source="OSV (osv.dev)", format=FORMAT, sources=None):
    """(manifest, {file name: list bytes}) of the ENTRIES ({ecosystem: [(name, advisory, versions)]}, read_dump's) in
    FORMAT. SOURCES: {name: what it is} of what went into it beside OSV (the manifest's "sources")."""
    rt = runtime()
    files, listed = {}, {}
    for ecosystem in LEGACY_ECOSYSTEMS if format == 1 else rt.PACKAGE_ECOSYSTEMS:
        data = merge_lines(entries.get(ecosystem, []))
        files[f"{ecosystem}.list"] = data
        listed[f"{ecosystem}.list"] = {"sha256": hashlib.sha256(data).hexdigest(),
                                       "entries": check_list(data, f"{ecosystem}.list", format), "bytes": len(data)}
    return {"format": format, "generated": generated or stamp(), "source": source, "files": listed,
            **({"sources": sources} if sources else {})}, files


def read_dumps(sources):
    """(entries, entries as format 1 has them) of the OSV dumps SOURCES (read_dump); ValueError when they hold no
    advisory at all."""
    entries, legacy = {}, {}
    read = sum(read_dump(path, entries, legacy) for path in sources)
    if not read:
        raise ValueError("no OSV advisory found in " + ", ".join(str(path) for path in sources))
    return entries, legacy


def build(sources, generated=None, source="OSV (osv.dev)", format=FORMAT):
    """(manifest, {file name: list bytes}) of a copy made from the OSV dumps SOURCES (read_dump) in FORMAT."""
    entries, legacy = read_dumps(sources)
    return make_copy(legacy if format == 1 else entries, generated, source, format)


def shrunk(manifest, before):
    """Why the copy MANIFEST describes is no successor of the one with the entry counts BEFORE ({ecosystem: n}, a
    status's "entries"): a list of it is empty, or holds less than 1/SHRINK of what the list here holds - a dump
    that did not come whole, a layout that changed. None when it is plausible."""
    for name, entry in sorted(manifest["files"].items()):
        count, had = entry.get("entries") or 0, (before or {}).get(name[:-5]) or 0
        if not count and (had or (name[:-5] in LEGACY_ECOSYSTEMS and name[:-5] in (before or {}))):
            return f"{name} came out empty"
        if count * SHRINK < had:
            return f"{name} came out with {count} entries where the copy here has {had}"
    return None


def manifest_bytes(manifest):
    return (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()


def write_published(directory, manifest, files, key=None):
    """The copy as it is published, in DIRECTORY, under its format's names (PUBLISHED): the manifest
    (osv-malicious-2.json; format 1: osv-malicious.json), its signature by KEY (a private key file or the .pub of one
    in ssh-agent; None: unsigned - sync refuses that) and each list packed (osv-malicious-2-ECOSYSTEM.list.gz)."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    data = manifest_bytes(manifest)
    manifest_name, list_name = PUBLISHED[manifest["format"]]
    (directory / manifest_name).write_bytes(data)
    if key:
        (directory / f"{manifest_name}.sig").write_bytes(module("release_keys").sign(data, key, osv_ring()))
    for name, content in files.items():
        with open(directory / list_name.format(name), "wb") as stream, \
                gzip.GzipFile(fileobj=stream, mode="wb", mtime=0) as packed:
            packed.write(content)
    return directory


# --- fetching -----------------------------------------------------------------------------------------------------

class NotPublished(ValueError):
    """The source has no copy at all (no osv-malicious.json there): nothing to check, nothing refused. own_host: the
    404 came from the host the request went to (not from where a redirect led it) - what a private source answers."""
    own_host = False


class Older(ValueError):
    """The published copy is not newer than the one on this machine."""


def check_url(url):
    """URL as a source: https, or http to this machine itself (a mirror of your own, the tests)."""
    parsed = urllib.parse.urlsplit(url)
    local = parsed.hostname in ("127.0.0.1", "localhost", "::1")
    if parsed.scheme not in ("https", "http") or not parsed.hostname or (parsed.scheme == "http" and not local) or \
            parsed.username or parsed.password:
        raise ValueError(f"{printable(url)}: the source is an https:// address (without a user or password in it) "
                         "or a folder")
    return url.rstrip("/")


TOKEN_VARIABLE = "SANDBOX_AI_TOKEN"  # as for sandbox-ai update, install.sh and scripts/publish_release.py
TOKEN_SHAPE = re.compile(r"[A-Za-z0-9_.~+/=-]{8,512}")


def source_token(base, environ=None):
    """(token, host) of the release source BASE: the access token in SANDBOX_AI_TOKEN and the one host (host:port) it
    may go to - the source's own, so a private Gitea serves the signed copy to the login the check has (without one it
    says 404) - or (None, None) where there is no token. ValueError where the token is not one (nothing is sent). A
    reader asks for it only after a 404 (source_reader), so a malformed one never harms a public source."""
    token = (os.environ if environ is None else environ).get(TOKEN_VARIABLE)
    if not token:
        return None, None
    if not TOKEN_SHAPE.fullmatch(token):
        raise ValueError(f"{TOKEN_VARIABLE} does not look like an access token")
    return token, urllib.parse.urlsplit(base).netloc


def https_only_redirect(token=None, token_host=None):
    """The redirect handler of a download: it follows a redirect only to an address check_url takes (https, or http to this
    machine itself) - never to plain http, ftp or another scheme, never to one with a login in it: what OSV's dumps have
    to vouch for them is TLS, and a redirect off it would take that away. A refusal is an HTTPError that says so.
    TOKEN goes along only to a redirect that stays on TOKEN_HOST (the request's own header is never carried over: urllib
    would hand it to any host)."""
    import urllib.error
    import urllib.request

    class HttpsOnly(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            target = urllib.parse.urljoin(req.full_url, newurl)
            try:
                check_url(target)
            except ValueError:
                raise urllib.error.HTTPError(req.full_url, code, f"a redirect to {printable(newurl, 80)} (not https) is "
                                             "not followed", headers, fp) from None
            new = super().redirect_request(req, fp, code, msg, headers, newurl)
            if new is not None and token and urllib.parse.urlsplit(target).netloc == token_host:
                new.add_unredirected_header("Authorization", f"token {token}")
            return new
    return HttpsOnly()


def fetch(url, limit, into=None, timeout=None, progress=None, token=None, token_host=None):
    """The bytes at URL (at most LIMIT; ValueError beyond), or - INTO, a file open for writing - written there.
    PROGRESS(done, total) is called as the bytes come (total: None when the server does not say). TOKEN (an access
    token) is sent as `Authorization: token` only to TOKEN_HOST (a source's host:port) - to no other host, redirects
    included."""
    import urllib.error
    import urllib.request
    request = urllib.request.Request(url, headers={"User-Agent": "sandbox-ai-packages", "Accept": "*/*"})
    sent = bool(token) and urllib.parse.urlsplit(url).netloc == token_host
    if sent:
        request.add_unredirected_header("Authorization", f"token {token}")
    try:
        opener = urllib.request.build_opener(https_only_redirect(token, token_host))
        with opener.open(request, timeout=timeout or FETCH_TIMEOUT) as answer:  # noqa: S310 - check_url
            try:
                total = int(answer.headers.get("Content-Length") or 0) or None
            except (ValueError, AttributeError):
                total = None
            chunks, size = [], 0
            while True:
                chunk = answer.read(1 << 16)
                if not chunk:
                    break
                size += len(chunk)
                if size > limit:
                    raise ValueError(f"{printable(url)}: larger than {limit >> 20} MiB")
                (into.write if into is not None else chunks.append)(chunk)
                if progress:
                    progress(size, total)
            return b"".join(chunks)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            # (a private repository says 404 to a request without a login, as if nothing were there: the hint only where
            # this host said it and no token went along - a 404 of another host or after the token is no such sign)
            own = urllib.parse.urlsplit(getattr(exc, "url", None) or url).netloc == urllib.parse.urlsplit(url).netloc
            error = NotPublished(f"{printable(url)}: not there (HTTP 404)"
                                 + (f"; a private source needs {TOKEN_VARIABLE}" if own and not sent else ""))
            error.own_host = own
            raise error from None
        if 300 <= exc.code < 400:
            raise ValueError(f"{printable(url)}: {exc.msg}") from None
        raise ValueError(f"{printable(url)}: HTTP {exc.code}") from None
    except (urllib.error.URLError, OSError) as exc:
        raise ValueError(f"{printable(url)}: {printable(getattr(exc, 'reason', None) or exc)}") from None


def source_reader(source, timeout=None, environ=None):
    """(read(name, limit) -> bytes, where) for a published copy at SOURCE: a folder or an https:// address. A request goes
    without a login first; only a 404 of the address's own host (a private Gitea says that to a request without one) is
    asked again, once, with the token of SANDBOX_AI_TOKEN, which goes to that address's host and no other
    (source_token) - and a token that is none is an error only then."""
    if "://" in str(source):
        base = check_url(str(source))

        def read_url(name, limit):
            try:
                return fetch(f"{base}/{name}", limit, timeout=timeout)
            except NotPublished as exc:
                if not exc.own_host or not (os.environ if environ is None else environ).get(TOKEN_VARIABLE):
                    raise
            token, host = source_token(base, environ)
            return fetch(f"{base}/{name}", limit, timeout=timeout, token=token, token_host=host)
        return read_url, base
    folder = Path(source).expanduser()
    if not folder.is_dir():
        raise ValueError(f"{folder}: no such folder")

    def read(name, limit):
        path = folder / name
        try:
            if path.stat().st_size > limit:
                raise ValueError(f"{path}: larger than {limit >> 20} MiB")
            return path.read_bytes()
        except FileNotFoundError:
            raise NotPublished(f"{path}: not there") from None
        except OSError as exc:
            raise ValueError(f"{path}: {exc.strerror or exc}") from None
    return read, str(folder)


def default_source(base=None):
    """Where the signed copy is published: the release source BASE (default: update_source in defaults.json, else
    SANDBOX_AI_SOURCE, else the project's own - as sandbox-ai update), under releases/download/osv-malicious."""
    updates = module("updates")
    if base is None:
        with contextlib.suppress(Exception):
            base = updates.settings()["source"]
    return f"{updates.release_source(base).rstrip('/')}/releases/download/{RELEASE_TAG}"


def signatures_required():
    """The administrator's policy demands signatures (require_signed_updates in /etc/sandbox-ai/policy.json): a copy
    no release key signed is then never taken - not one built here from OSV's dumps, not one by its checksum. A
    policy that cannot be read counts as demanding them."""
    try:
        return bool(module("agent_sandbox").load_policy().get("require_signed_updates", False))
    except (Exception, SystemExit):  # noqa: BLE001 - an unreadable policy stops (fail closed): the strict reading
        return True


# --- the copy on this machine ---------------------------------------------------------------------------------------

def read_json(path, limit=MANIFEST_LIMIT):
    try:
        data = json.loads(Path(path).read_bytes()[:limit])
    except (OSError, ValueError, RecursionError):
        return None
    return data if isinstance(data, dict) else None


def checked_manifest(data, where, format=None):
    """The manifest in DATA (bytes) as a dict; ValueError when it is not one of a format this client reads (FORMATS;
    FORMAT given: of that one) with the lists of that format's ecosystems."""
    try:
        manifest = json.loads(data)
    except (ValueError, RecursionError, UnicodeError):
        manifest = None
    files = manifest.get("files") if isinstance(manifest, dict) else None
    found = manifest.get("format") if isinstance(manifest, dict) else None
    known = LEGACY_ECOSYSTEMS if found == 1 else ECOSYSTEMS
    if not isinstance(manifest, dict) or found not in FORMATS or isinstance(found, bool) or \
            (format is not None and found != format) or \
            stamp_seconds(manifest.get("generated")) is None or not isinstance(files, dict) or \
            set(files) - {f"{ecosystem}.list" for ecosystem in known} or not files or \
            any(not isinstance(entry, dict) or not isinstance(entry.get("sha256"), str) or
                len(entry["sha256"]) != 64 for entry in files.values()):
        raise ValueError(f"{where}/{MANIFEST}: not a copy of the malicious packages in format "
                         f"{format or ' or '.join(map(str, FORMATS))}")
    return manifest


def trusted_keys():
    """The release keys of this installation (sandbox/release-signers): who may have signed a copy."""
    return module("release_keys").load()


def copy_damage(directory, manifest, data, state, keys=None):
    """Why the copy in DIRECTORY (its MANIFEST, read from the bytes DATA; its STATE) is not the one that was synced,
    or None: a list that is missing or not the bytes the manifest names (a line removed, a list cut or emptied, lines
    moved), and - where the state says a release key signed it - a signature that is gone or is no longer a release
    key's over this manifest. The lists are read whole (some MiB: milliseconds)."""
    directory = Path(directory)
    for name, entry in sorted(manifest["files"].items()):
        digest = hashlib.sha256()
        try:
            with open(directory / name, "rb") as stream:
                for chunk in iter(lambda: stream.read(1 << 20), b""):
                    digest.update(chunk)
        except FileNotFoundError:
            return f"missing: {name}"
        except OSError as exc:
            return f"{name} cannot be read ({exc.strerror or exc})"
        if digest.hexdigest() != entry["sha256"]:
            return f"damaged: {name} is not the list that was synced (it does not match its checksum)"
    if state.get("signed") is True:
        try:
            signature = (directory / SIGNATURE).read_bytes()[:MANIFEST_LIMIT]
        except OSError:
            return f"damaged: its signature ({SIGNATURE}) is gone"
        try:
            verdict, detail = module("release_keys").verify(data, signature, trusted_keys() if keys is None else keys,
                                                            osv_ring(), what=MANIFEST)
        except RuntimeError:  # (no ssh-keygen on this machine now: the checksums above are what could be checked)
            return None
        if verdict != "good":
            return f"damaged: {detail}"
    return None


def sync_info(directory, broken=None):
    """The daily refresh in DIRECTORY's status: {"setting" (packages_sync), "last_attempt", "last_ok" (stamps, None:
    never), "error" (of the last try, None when it worked), "via" (signed or osv, the last that worked), "next" (when
    the next try is due, None: as soon as the job runs; not under "off")}."""
    record = read_record(directory)
    state = read_json(Path(directory) / STATE) or {}
    ok = max([value for value in (record["ok"], stamp_seconds(state.get("synced"))) if value is not None],
             default=None)
    setting = sync_setting()
    when = next_try(directory, broken=broken) if setting == "daily" else None
    failed = record["attempt"] is not None and (ok is None or record["attempt"] > ok)
    return {"setting": setting, "last_attempt": None if record["attempt"] is None else stamp(record["attempt"]),
            "last_ok": None if ok is None else stamp(ok), "error": record["error"] if failed else None,
            "via": record["via"], "next": None if when is None else stamp(when)}


def status(directory=None, now=None, keys=None, verify=True):
    """What `packages status` and doctor say of the copy in DIRECTORY (data_dir): {"present", "directory", "format",
    "generated", "age_days", "stale", "signed", "signer", "synced", "source", "entries": {ecosystem: n}, "total",
    "without": [the ecosystems it has no list of], "sources", "problem", "sync": sync_info()}. The copy is checked
    as it is read (VERIFY; copy_damage): "problem" says a list that is missing or changed after the sync, a signature
    that is gone or no release key's (KEYS: those that count, default trusted_keys())."""
    directory = Path(directory) if directory is not None else data_dir()
    result = {"present": False, "directory": str(directory), "format": None, "generated": None, "age_days": None,
              "stale": False, "signed": False, "signer": None, "unsigned": None, "synced": None, "source": None,
              "entries": {}, "total": 0, "without": list(ECOSYSTEMS), "sources": {},
              "problem": None, "sync": None}
    manifest_path = directory / MANIFEST
    if not manifest_path.is_file():
        return {**result, "sync": sync_info(directory, False)}
    try:
        data = manifest_path.read_bytes()[:MANIFEST_LIMIT]
        manifest = checked_manifest(data, str(directory))
    except (OSError, ValueError) as exc:
        return {**result, "problem": printable(exc), "sync": sync_info(directory, True)}
    state = read_json(directory / STATE) or {}
    made = stamp_seconds(manifest["generated"])
    age = max(0, int(((time.time() if now is None else now) - made) // 86400))
    entries = {name[:-5]: entry.get("entries") if isinstance(entry.get("entries"), int) else 0
               for name, entry in manifest["files"].items()}
    missing = [name for name in manifest["files"] if not (directory / name).is_file()]
    problem = f"missing: {', '.join(missing)}" if missing else \
        copy_damage(directory, manifest, data, state, keys) if verify else None
    return {**result, "present": True, "format": manifest["format"], "generated": manifest["generated"], "age_days": age,
            "without": [ecosystem for ecosystem in ECOSYSTEMS if f"{ecosystem}.list" not in manifest["files"]],
            "sources": manifest["sources"] if isinstance(manifest.get("sources"), dict) else {},
            "stale": age > STALE_DAYS, "signed": state.get("signed") is True,
            "signer": state.get("signer") if isinstance(state.get("signer"), str) else None,
            # why a copy without a release key's signature was taken: you named its checksum, or it was built here
            "unsigned": None if state.get("signed") is True else
            "taken by the SHA-256 you named" if isinstance(state.get("checksum"), str) else
            "built here from OSV's dumps",
            "synced": state.get("synced") if isinstance(state.get("synced"), str) else None,
            "source": printable(state.get("source") or manifest.get("source") or "", 300) or None,
            "entries": entries, "total": sum(entries.values()), "problem": problem,
            "sync": sync_info(directory, bool(problem) if verify else None)}


def mount_dir(directory=None):
    """The folder a start mounts for its proxy (runtime.PACKAGES_DIR), or None when there is no copy to mount."""
    directory = Path(directory) if directory is not None else data_dir()
    return directory if (directory / MANIFEST).is_file() else None


def ensure(directory=None, out=print, ask=None, source=None, base=None, timeout=None):
    """A start's own repair of the copy in DIRECTORY, done there and then: where there is none, or the one here is
    damaged (status's "problem"), the signed copy is fetched from the release source now - a few MiB, checked as any
    sync - and OUT says so in one line. With packages_sync off it is yours to say: ASK(text) -> bool is asked once
    (None: not fetched). Never raises, never builds from OSV's dumps (hundreds of MiB: the daily update's work, which
    goes on in the background). Returns the status after it."""
    directory = Path(directory) if directory is not None else data_dir()
    info = status(directory)
    if info["present"] and not info["problem"]:
        return info
    why = f"the copy here is damaged ({printable(info['problem'], 160)})" if info["present"] else "none on this machine"
    if os.environ.get("SANDBOX_AI_NO_PACKAGES") == "1" or os.environ.get(NO_FETCH_ENV) == "1":
        return info
    record = read_record(directory)
    if source is None and record["error"] and record["attempt"] is not None and \
            0 <= time.time() - record["attempt"] < record["wait"]:
        # A try that failed a moment ago (this machine is offline, the source is down) is not made again by every
        # start: the next one is the daily update's, or a start's after the wait.
        return info
    if sync_setting() == "off" and not (ask and ask(f"The package guard has no usable copy of the known malicious "
                                                    f"packages ({why}), and packages_sync is off. Fetch the signed "
                                                    "copy now?")):
        return info
    out(f"sandbox-ai: fetching the signed copy of the known malicious packages ({why})")
    with refresh_lock(directory) as got:
        if not got:
            out("sandbox-ai: the copy is being built by another run already; this start goes on without waiting")
            return status(directory)
        try:
            info = sync(source if source is not None else default_source(base), directory, out=lambda line: None,
                        timeout=timeout or UPDATE_TIMEOUT)
        except (ValueError, OSError, RuntimeError) as exc:
            out(f"sandbox-ai: not fetched ({printable(exc, 300)}): the daily update builds it as soon as it can; "
                "downloads of this run are not looked up in it")
            with contextlib.suppress(OSError):
                write_record(directory, {**{key: value for key, value in record.items() if value is not None},
                                         "attempt": time.time(), "error": printable(exc, 600), "wait": RETRY_AFTER})
            return status(directory)
    made = module("textout").local_time(info["generated"])
    for line in module("textout").fit(f"sandbox-ai: the known malicious packages: {info['total']} entries, made "
                                      f"{made}, signed by a release key"):
        out(line)
    return info


def exchange(first, second):
    """Swap two folders in one step (renameat2 with RENAME_EXCHANGE on Linux, renamex_np with RENAME_SWAP on macOS):
    no moment where either is missing. False where the system cannot (a file system without it, another system, a
    name that is not there): nothing moved then."""
    try:
        import ctypes
        libc = ctypes.CDLL(None, use_errno=True)
        names = os.fsencode(first), os.fsencode(second)
        if sys.platform == "darwin":
            call = libc.renamex_np
            call.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_uint]
            return call(*names, 2) == 0  # RENAME_SWAP
        if sys.platform.startswith("linux"):
            call = libc.renameat2
            call.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
            return call(-100, names[0], -100, names[1], 2) == 0  # AT_FDCWD, RENAME_EXCHANGE
    except (OSError, AttributeError, ImportError, ValueError):
        pass
    return False


def install(directory, manifest, files, state):
    """Put the copy (MANIFEST, FILES {name: bytes}, its STATE) in DIRECTORY, whole or not at all: written beside it,
    then swapped in - in one step where the system has one (exchange), else by two renames. The copy that was there
    is removed afterwards; a proxy that runs keeps the lists it mapped (their files stay until it lets go), and a
    start sees the old copy or the new one, never a half-written one."""
    directory = Path(directory)
    directory.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fresh = Path(tempfile.mkdtemp(prefix=".osv-malicious-", dir=directory.parent))
    try:
        for name, data in files.items():
            (fresh / name).write_bytes(data)
        (fresh / MANIFEST).write_bytes(manifest_bytes(manifest))
        if state.get("signature"):
            (fresh / SIGNATURE).write_bytes(state.pop("signature"))
        (fresh / STATE).write_text(json.dumps(state, indent=2) + "\n")
        for path in fresh.iterdir():  # the proxy of a sandbox reads them as another user: world-readable, not secret
            path.chmod(0o644)
        fresh.chmod(0o755)
        if directory.is_dir() and not directory.is_symlink() and exchange(fresh, directory):
            return  # (fresh holds the old copy now: removed below)
        old = directory.with_name(f".{directory.name}.old-{os.getpid()}")
        if directory.exists():
            os.rename(directory, old)
        try:
            os.rename(fresh, directory)
        except OSError:
            if old.exists():
                os.rename(old, directory)
            raise
        shutil.rmtree(old, ignore_errors=True)
    finally:
        shutil.rmtree(fresh, ignore_errors=True)


def sync(source=None, directory=None, keys=None, out=print, timeout=None, checksum=None, newer_only=False, at=None,
         old=False, only=None):
    """Fetch the published copy from SOURCE (a folder or an https:// address; default_source()), check it and put it
    in DIRECTORY: its manifest must be signed by one of KEYS (the release keys) - or, CHECKSUM given (the SHA-256 of
    its osv-malicious.json, which the human names: a copy of their own making), have exactly that checksum - and must
    not be older than the copy here (NEWER_ONLY: not the same age either), every list must match the manifest's SHA-256 and be a sorted list. Returns the
    new status; ValueError says what was refused - the copy here then stays as it was. The copy of this client's
    format is asked for first (osv-malicious-2.json) and, where the source has none, the one of format 1
    (osv-malicious.json: four ecosystems, no ranges). A signed copy made more than OLD_DAYS ago is refused unless
    OLD: nothing says that it is the newest one (a source that stopped publishing, an old one served again). ONLY: the
    one format to ask for (the publisher's check of what an older client would take)."""
    release_keys = module("release_keys")
    directory = Path(directory) if directory is not None else data_dir()
    read, where = source_reader(source if source is not None else default_source(), timeout)
    data = None
    for shape in sorted(FORMATS if only is None else (only,), reverse=True):
        manifest_name, list_name = PUBLISHED[shape]
        try:
            data = read(manifest_name, MANIFEST_LIMIT)
            break
        except NotPublished as exc:
            missing = exc
    if data is None:
        raise NotPublished(f"no copy of the known malicious packages is published at {where} ({missing}). "
                           "sandbox-ai packages sync --osv builds one here from OSV's own dumps") from None
    signature, detail = None, None
    if checksum is not None:
        wanted = str(checksum).strip().lower()
        if len(wanted) != 64 or set(wanted) - set("0123456789abcdef"):
            raise ValueError("--sha256 takes the SHA-256 of the copy's osv-malicious-2.json (64 hex digits)")
        if hashlib.sha256(data).hexdigest() != wanted:
            raise ValueError(f"{where}: {manifest_name} does not have the SHA-256 you named - not taken")
    else:
        try:
            signature = read(f"{manifest_name}.sig", MANIFEST_LIMIT)
        except ValueError as exc:
            raise ValueError(f"{where}: no signature ({exc}) - an unsigned copy is never taken (a copy of your own "
                             f"making: name its {manifest_name}'s SHA-256 with --sha256)") from None
        keys = trusted_keys() if keys is None else keys
        if not keys:
            raise ValueError("this installation knows no release key (sandbox/release-signers): nothing could prove a "
                             "copy")
        verdict, detail = release_keys.verify(data, signature, keys, osv_ring(), what=MANIFEST)
        if verdict != "good":
            raise ValueError(f"{where}: {detail} - not taken")
    manifest = checked_manifest(data, where, format=shape)
    now = time.time() if at is None else at
    made_days = (now - stamp_seconds(manifest["generated"])) / 86400
    if made_days * 86400 < -AHEAD_SECONDS:
        # (review 3, B9: taken, it made every later real copy "older - not taken")
        raise ValueError(f"{where}: its copy says it was made on {manifest['generated']}, which is ahead of this "
                         "machine's clock - not taken (a copy dated ahead would keep every later one out; set the "
                         "clock if it is wrong; sandbox-ai packages sync --osv builds a copy here)")
    if signature is not None and made_days > OLD_DAYS and not old:
        raise ValueError(f"{where}: its copy was made {int(made_days)} days ago ({manifest['generated']}) - older than "
                         f"{OLD_DAYS} days, so nothing says it is the newest one: not taken (sandbox-ai packages sync "
                         "--old takes it; sandbox-ai packages sync --osv builds a new one here)")
    have = status(directory, keys=keys)
    if have["present"] and not have["problem"]:
        made, ours = stamp_seconds(manifest["generated"]), stamp_seconds(have["generated"])
        if made < ours or (newer_only and made == ours):
            raise Older(f"{where}: its copy is {'older' if made < ours else 'no newer'} ({manifest['generated']}) than "
                        f"the one here ({have['generated']}) - not taken")
        if shape < (have["format"] or 0) and not old:
            # (review 3, B9: a source that answers "not there" for format 2 took the lists of four ecosystems and
            # every range away, with a copy as new as the one here)
            lost = [ecosystem for ecosystem in ECOSYSTEMS if ecosystem not in LEGACY_ECOSYSTEMS]
            raise ValueError(f"{where}: its copy is of format {shape} and the one here of format {have['format']} - "
                             f"taking it would lose the lists of {', '.join(lost)} and every version range: not taken "
                             "(sandbox-ai packages sync --old takes it; sandbox-ai packages sync --osv builds a new "
                             "copy here)")
    elif signature is not None and not old:
        # (weekly review 2026-12-27, R2-B; OSV review 3, B9: the copy here damaged or removed, nothing was compared -
        # an older signed copy served again was taken)
        newest = newest_taken(directory)
        if newest and stamp_seconds(manifest["generated"]) < stamp_seconds(newest):
            raise ValueError(f"{where}: its copy ({manifest['generated']}) is older than the newest copy this machine "
                             f"took ({newest}), as an old one served again would be - not taken (sandbox-ai packages "
                             "sync --old takes it; sandbox-ai packages sync --osv builds a new one here)")
    files = {}
    for name, entry in sorted(manifest["files"].items()):
        packed_name = list_name.format(name)
        packed = read(packed_name, LIST_LIMIT)
        try:
            with gzip.GzipFile(fileobj=io.BytesIO(packed)) as stream:
                content = stream.read(LIST_LIMIT + 1)
        except (OSError, EOFError, ValueError):
            raise ValueError(f"{where}: {packed_name} is not a gzip file - not taken") from None
        if len(content) > LIST_LIMIT or hashlib.sha256(content).hexdigest() != entry["sha256"]:
            raise ValueError(f"{where}: {packed_name} does not match its checksum in the signed "
                             f"{manifest_name} - not taken")
        check_list(content, name, shape)
        files[name] = content
        out(f"{name}: {content.count(bytes([10]))} entries")
    install(directory, manifest, files, {"synced": stamp(at), "source": where, "signed": signature is not None,
                                         "signer": detail, **({"signature": signature} if signature else {}),
                                         **({"checksum": hashlib.sha256(data).hexdigest()} if checksum else {})})
    if signature is not None:
        keep_newest(directory, manifest["generated"])
    return status(directory, keys=keys)


def newest_taken(directory):
    """The "generated" of the newest signed copy ever taken into DIRECTORY (NEWEST beside it), or None."""
    try:
        value = json.loads((Path(directory).parent / NEWEST).read_text()[:4096]).get(Path(directory).name)
        stamp_seconds(value)
        return value
    except (OSError, ValueError, TypeError, AttributeError, RecursionError):
        return None


def keep_newest(directory, generated):
    """GENERATED kept as the newest signed copy taken into DIRECTORY, unless a newer one was; never raises (the copy
    is in place: a mark not written only lets an older one in again, as before)."""
    path = Path(directory).parent / NEWEST
    try:
        kept = json.loads(path.read_text()[:4096]) if path.exists() else {}
        kept = kept if isinstance(kept, dict) else {}
        before = newest_taken(directory)
        if before and stamp_seconds(before) >= stamp_seconds(generated):
            return
        kept[Path(directory).name] = generated
        temporary = path.with_name(f"{path.name}.{os.getpid()}")
        temporary.write_text(json.dumps(kept) + "\n")
        os.replace(temporary, path)
    except (OSError, ValueError, TypeError, RecursionError) as exc:
        module("launchlog").warning("packages", f"the date of the newest copy taken could not be kept ({path})", exc)


def progress_lines(label, out, clock=time.monotonic, every=2.0):
    """A progress(done, total) that says `  label: 12.5 MiB of 310.0 MiB (4%)` through OUT, at most once every EVERY
    seconds, and once more when the download is whole."""
    last = [None]

    def mib(count):
        return f"{count / 1048576:.1f} MiB" if count >= 1048576 else f"{count / 1024:.0f} KiB"

    def progress(done, total):
        now = clock()
        whole = bool(total) and done >= total
        if last[0] is not None and now - last[0] < every and not whole:
            return
        last[0] = now
        out(f"  {label}: {mib(done)}" + (f" of {mib(total)} ({done * 100 // total}%)" if total else ""))
    return progress


def sync_osv(sources=None, directory=None, out=print, download=None, progress=False, free=MIN_FREE, at=None,
             shrink=False):
    """Build the copy in DIRECTORY from OSV's own dumps: SOURCES (folders, .zip files) or, without, each ecosystem's
    dump downloaded from osv_dumps() - one at a time, read, and deleted before the next (the disk holds the largest
    one, not all), PROGRESS: with its lines through OUT. The old copy stays until the new one is built and checked.
    Nobody signed those dumps: the state says so. A build that is implausibly small beside the copy here (shrunk: a
    list empty, or less than half of the one here) is refused - a dump that did not come whole would replace a good
    copy with a worse one - unless SHRINK. OSV's dumps alone go into it: Datadog's dataset is in the signed copy."""
    directory = Path(directory) if directory is not None else data_dir()
    download = download or fetch
    entries, read = {}, 0
    if not sources:
        directory.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        left = shutil.disk_usage(directory.parent).free
        if left < free:
            raise ValueError(f"not enough free disk space for the build ({left >> 20} MiB free in {directory.parent}; "
                             f"OSV's dumps need about {free >> 20} MiB while they are read, and are deleted after)")
        base = osv_dumps()
        with tempfile.TemporaryDirectory(prefix=".osv-dumps-", dir=directory.parent) as scratch:
            for ours, theirs in OSV_NAMES.items():
                url = f"{base}/{urllib.parse.quote(theirs)}/all.zip"
                out(f"fetching {url} (every advisory of {theirs}: no package of yours is named)")
                dump = Path(scratch) / f"{ours}.zip"
                with open(dump, "wb") as stream:
                    if progress:
                        download(url, DUMP_LIMIT, stream, progress=progress_lines(ours, out))
                    else:
                        download(url, DUMP_LIMIT, stream)
                read += read_dump(dump, entries)
                dump.unlink()
        where = f"{base} (OSV's dumps, built here)"
    else:
        read = sum(read_dump(path, entries) for path in sources)
        where = "OSV dumps in " + ", ".join(str(path) for path in sources) + " (built here)"
    if not read:
        raise ValueError("no OSV advisory found in the dumps")
    manifest, files = make_copy(entries, stamp(at), "OSV (osv.dev), built on this machine")
    have = status(directory, verify=False)
    small = None if shrink else shrunk(manifest, have["entries"] if have["present"] and not have["problem"] else
                                       {} if sources else dict.fromkeys(LEGACY_ECOSYSTEMS, 0))
    if small:
        raise ValueError(f"the build from OSV's dumps is implausibly small ({small}): a dump that did not come whole? "
                         "The copy here stays as it is (sandbox-ai packages sync --osv --shrink takes the build)")
    for name, entry in manifest["files"].items():
        out(f"{name}: {entry['entries']} entries")
    install(directory, manifest, files, {"synced": stamp(at), "source": where, "signed": False, "signer": None})
    return status(directory)


def sync_due(directory=None, now=None):
    """`sandbox-ai update` with packages_sync off syncs the signed copy: not when the copy here was synced within
    SYNC_EVERY."""
    state = read_json((Path(directory) if directory is not None else data_dir()) / STATE) or {}
    synced = stamp_seconds(state.get("synced"))
    return synced is None or (time.time() if now is None else now) - synced >= SYNC_EVERY


def sync_with_update(out=print, directory=None, source=None, base=None):
    """What `sandbox-ai update` does for the copy with packages_sync off: the signed sync from the release source
    (BASE: the one the update uses), at most once a day. A source that publishes no copy is passed over without a
    word (doctor says that there is none here); any other failure - a copy that is not signed, older, damaged - is
    said in one line and fails nothing: the update itself went through. Returns the new status, or None when nothing
    was taken."""
    if not sync_due(directory):
        return None
    try:
        result = sync(source if source is not None else default_source(base), directory, out=lambda line: None,
                      timeout=UPDATE_TIMEOUT)
    except NotPublished:
        return None
    except (ValueError, OSError, RuntimeError) as exc:
        out(f"sandbox-ai: the copy of the known malicious packages was not synced: {printable(exc, 400)} "
            "(sandbox-ai packages sync tries again; sandbox-ai packages status shows the copy here)")
        return None
    for line in module("textout").fit(f"sandbox-ai: synced the known malicious packages: {result['total']} entries, "
                                      f"made {module('textout').local_time(result['generated'])}"):
        out(line)
    return result


# --- the daily refresh ------------------------------------------------------------------------------------------------

def record_file(directory=None):
    """The record of the refresh's tries, beside the copy's folder (the swap of the folder never touches it)."""
    directory = Path(directory) if directory is not None else data_dir()
    return directory.parent / SYNC_RECORD


def read_record(directory=None):
    """{"attempt", "ok", "error", "via", "wait"} of the last tries (seconds since the epoch), each None when unknown."""
    document = read_json(record_file(directory)) or {}

    def number(key):
        value = document.get(key)
        return value if isinstance(value, (int, float)) and not isinstance(value, bool) else None
    error = document.get("error")
    return {"attempt": number("attempt"), "ok": number("ok"), "wait": number("wait") or RETRY_AFTER,
            "error": printable(error, 600) if isinstance(error, str) and error else None,
            "via": document.get("via") if document.get("via") in ("signed", "osv") else None}


def write_record(directory, record):
    path = record_file(directory)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}-{os.urandom(4).hex()}")
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
    try:
        with os.fdopen(fd, "w") as stream:
            json.dump(record, stream, indent=1)
        os.replace(temporary, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(temporary)
        raise


def damaged(directory):
    """Whether the copy in DIRECTORY is there but not whole (an unreadable manifest, a list missing or changed after
    the sync, a signature gone: status's "problem")."""
    try:
        data = (Path(directory) / MANIFEST).read_bytes()[:MANIFEST_LIMIT]
        manifest = checked_manifest(data, str(directory))
    except FileNotFoundError:
        return False
    except (OSError, ValueError):
        return True
    return copy_damage(directory, manifest, data, read_json(Path(directory) / STATE) or {}) is not None


def next_try(directory=None, now=None, broken=None):
    """When the daily refresh may run again (seconds since the epoch), None: as soon as it is asked. After a failure:
    RETRY_AFTER (or the wait the record names) after it; else a day after the last success - the refresh's own, or
    the copy's (a copy you synced by hand counts); a copy that is damaged is due at once."""
    directory = Path(directory) if directory is not None else data_dir()
    record = read_record(directory)
    state = read_json(directory / STATE) or {}
    synced = stamp_seconds(state.get("synced"))
    ok = max([value for value in (record["ok"], synced) if value is not None], default=None)
    if record["error"] and record["attempt"] is not None and (ok is None or record["attempt"] > ok):
        return record["attempt"] + record["wait"]
    if ok is None or (damaged(directory) if broken is None else broken):
        return None
    return ok + SYNC_EVERY


def refresh_due(directory=None, now=None):
    """Whether the daily refresh runs now: its next try has come - or the clock was set back by more than the wait."""
    now = time.time() if now is None else now
    when = next_try(directory, now)
    if when is None or now >= when:
        return True
    return when - now > SYNC_EVERY + RETRY_AFTER


@contextlib.contextmanager
def refresh_lock(directory=None):
    """The lock of a refresh (flock, not waited for): True while it is held - the install, the timer and a command of
    yours never build the copy at the same time (the dumps are large)."""
    directory = Path(directory) if directory is not None else data_dir()
    directory.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd = os.open(directory.parent / ".osv-malicious-sync.lock", os.O_RDWR | os.O_CREAT | getattr(os, "O_CLOEXEC", 0),
                 0o600)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            yield False
        else:
            yield True
    finally:
        os.close(fd)


def wait_text(seconds):
    return "one hour" if seconds == RETRY_AFTER else "a day" if seconds == SYNC_EVERY else f"{round(seconds / 60)} minutes"


def refresh(directory=None, out=print, source=None, base=None, now=None, download=None, progress=False,
            report=True):
    """The copy as the installation and the daily job make it: the signed copy of the release source (SOURCE, else
    BASE's: the update's) when it publishes one that is newer than the one here, else OSV's dumps built here (not
    signed; never under a policy that demands signatures). Never raises: {"ok": True, "via": "signed"|"osv",
    "status"}, or {"ok": False, "error"} - the copy here then stays as it was, and the try is recorded (a failed
    one is tried again after RETRY_AFTER). {"ok": None}: another refresh is under way (nothing done)."""
    directory = Path(directory) if directory is not None else data_dir()
    clock = time.time if now is None else (lambda: now)
    with refresh_lock(directory) as got:
        if not got:
            out("sandbox-ai: the copy of the known malicious packages is being built already (another run): nothing "
                "done here")
            return {"ok": None, "via": None, "error": None, "status": None}
        record = read_record(directory)
        started = clock()
        via, error, wait, result, note, kept = None, None, RETRY_AFTER, None, None, False
        try:
            try:
                result = sync(source if source is not None else default_source(base), directory,
                              out=lambda line: None, timeout=UPDATE_TIMEOUT, newer_only=True, at=now)
                via = "signed"
            except (NotPublished, Older):
                pass
            except (ValueError, OSError, RuntimeError) as exc:
                note = printable(exc, 300)  # (a copy that is damaged or not signed: said if OSV's does not work either)
            have = status(directory, now=clock())
            if via is None and have["present"] and not have["problem"] and have["signed"] and \
                    have["age_days"] < SIGNED_KEEP_DAYS:
                # A signed copy that is not old is not replaced by a build nobody signed (which would also lose what
                # only the signed copy holds: Datadog's entries): it stays until a newer signed one is published.
                via, result, kept = "signed", have, True
            if via is None:
                if signatures_required():
                    error = ("the administrator's policy requires signatures (require_signed_updates): nothing is "
                             "built from OSV's dumps, and the release source publishes no newer signed copy"
                             + (f" ({note})" if note else ""))
                    wait = SYNC_EVERY
                else:
                    try:
                        result = sync_osv(directory=directory, out=out, download=download, progress=progress, at=now)
                        via = "osv"
                    except (ValueError, OSError, RuntimeError) as exc:
                        error = printable(exc, 400) + (f" (the signed copy: {note})" if note else "")
        except Exception as exc:  # noqa: BLE001 - never a failure of whoever asked: it is recorded
            error = printable(f"{type(exc).__name__}: {exc}", 400)
        finished = clock()
        with contextlib.suppress(OSError):
            write_record(directory, {"attempt": started, "ok": finished if via else record["ok"],
                                     "via": via or record["via"], "error": None if via else error or "nothing made",
                                     "wait": wait})
    if kept:
        made = module("textout").local_time(result["generated"])
        for line in module("textout").fit(
                f"sandbox-ai: the known malicious packages: the signed copy here (made {made}) is the newest "
                f"published; it is kept (a build from OSV's dumps replaces it only once it is {SIGNED_KEEP_DAYS} days "
                "old)"):
            out(line)
    elif via == "signed":
        for line in module("textout").fit(f"sandbox-ai: the known malicious packages: {result['total']} entries, made "
                                          f"{module('textout').local_time(result['generated'])}, signed by a release "
                                          "key"):
            out(line)
    elif via == "osv":
        out(f"sandbox-ai: the known malicious packages: {result['total']} entries, built from OSV's dumps (not "
            "signed; sandbox-ai packages status says so)")
    elif report:
        out(f"sandbox-ai: the copy of the known malicious packages was not refreshed: {error} (tried again after "
            f"{wait_text(wait)}; sandbox-ai packages update tries now)")
    return {"ok": via is not None, "via": via, "error": None if via else error, "status": result}


def lookup(spec, directory=None, whole=False):
    """{"spec", "ecosystem", "name", "version", "malicious": [advisory ...]} for SPEC, looked up in the copy here. A
    SPEC without a version names every advisory of the package - or, WHOLE, only those for the whole package (what
    an allow-list entry for the name would have to cover)."""
    rt = runtime()
    ecosystem, name, version = rt.package_spec(spec)
    directory = Path(directory) if directory is not None else data_dir()
    listed = rt.PackageList.open(directory / f"{ecosystem}.list")
    found = listed.find(name)
    return {"spec": f"{ecosystem}:{name}" + (f"@{version}" if version else ""), "ecosystem": ecosystem, "name": name,
            "version": version, "checked": bool(len(listed)),
            "malicious": [advisory for advisory, versions in found
                          if versions is None or (version is None and not whole)
                          or (version and rt.PackageVersions.listed(ecosystem, version, versions))]}


# --- the allow-list -------------------------------------------------------------------------------------------------

def spec_text(spec):
    ecosystem, name, version = runtime().package_spec(spec)
    return f"{ecosystem}:{name}" + (f"@{version}" if version else "")


def project_key(project):
    return str(Path(project).expanduser().resolve())


def read_allowed(path=None):
    """{project: [spec ...]} of the allow-list file (valid entries only); {} when there is none or it is damaged."""
    data = read_json(path or allow_file(), 4 << 20) or {}
    projects = data.get("projects") if isinstance(data.get("projects"), dict) else {}
    result = {}
    for project, entry in projects.items():
        specs = []
        for spec in entry.get("allow", []) if isinstance(entry, dict) and isinstance(entry.get("allow"), list) else []:
            with contextlib.suppress(ValueError):
                specs.append(spec_text(spec))
        if specs:
            result[str(project)] = list(dict.fromkeys(specs))
    return result


def allowed_everywhere(path=None):
    """The exact versions allowed in every project (packages.json "everywhere")."""
    data = read_json(path or allow_file(), 4 << 20) or {}
    entry = data.get("everywhere") if isinstance(data.get("everywhere"), dict) else {}
    specs = []
    for spec in entry.get("allow", []) if isinstance(entry.get("allow"), list) else []:
        with contextlib.suppress(ValueError):
            if runtime().package_spec(spec)[2]:  # (an exact version only, as allow() takes it)
                specs.append(spec_text(spec))
    return list(dict.fromkeys(specs))


def allowed_for(project, path=None):
    """The packages allowed in every run of PROJECT (its folder): the project's, and the exact versions allowed in
    every project."""
    return list(dict.fromkeys([*read_allowed(path).get(project_key(project), []), *allowed_everywhere(path)]))


@contextlib.contextmanager
def allow_store(path=None):
    """The allow-list file as a dict, read and written back under a lock. A damaged file is kept aside, never
    written over."""
    path = Path(path or allow_file())
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with open(path.with_name(".packages.lock"), "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        data = None
        if path.exists():
            data = read_json(path, 4 << 20)
            if data is None and path.read_bytes().strip():
                aside = path.with_name(f"{path.name}.damaged-{time.strftime('%Y%m%dT%H%M%S')}-{os.getpid()}")
                os.rename(path, aside)
                print(f"sandbox-ai: warning: {path} could not be read (not a JSON object): kept as {aside.name}; a "
                      "new one is begun", file=sys.stderr)
        data = data if isinstance(data, dict) else {}
        data.setdefault("version", 1)
        if not isinstance(data.get("projects"), dict):
            data["projects"] = {}
        yield data
        temporary = path.with_name(f".packages.{os.getpid()}.json")
        temporary.write_text(json.dumps(data, indent=2) + "\n")
        temporary.chmod(0o600)
        os.replace(temporary, path)


def allow(project, specs, path=None, directory=None):
    """Allow SPECS in every run of PROJECT - PROJECT None: in every project, an exact version only (ECOSYSTEM:NAME@VERSION:
    a version you checked, never a package's later ones); returns (added, refused): REFUSED [(spec, why)] are those on
    the malicious list here - an allow-list never covers them."""
    wanted = [spec_text(spec) for spec in specs]
    if project is None:
        loose = [spec for spec in wanted if not runtime().package_spec(spec)[2]]
        if loose:
            raise ValueError(f"{', '.join(loose)}: every project takes an exact version only (ECOSYSTEM:NAME@VERSION)")
    refused = [(spec, ", ".join(found["malicious"])) for spec in wanted
               for found in [lookup(spec, directory, whole=True)] if found["malicious"]]
    taken = [spec for spec in wanted if spec not in {spec for spec, _ in refused}]
    added = []
    if taken:
        with allow_store(path) as data:
            if project is None:
                entry = data["everywhere"] if isinstance(data.get("everywhere"), dict) else {}
                data["everywhere"] = entry
            else:
                entry = data["projects"].setdefault(project_key(project), {})
            listed = entry.get("allow") if isinstance(entry.get("allow"), list) else []
            details = entry.get("details") if isinstance(entry.get("details"), dict) else {}
            for spec in taken:
                if spec not in listed:
                    listed.append(spec)
                    details[spec] = {"added": stamp()}
                    added.append(spec)
            entry["allow"], entry["details"] = listed, details
    return added, refused


def forget(project, specs, path=None):
    """Take SPECS off PROJECT's allow-list (PROJECT None: off every project's); returns those that were on it."""
    wanted = [spec_text(spec) for spec in specs]
    gone = []
    with allow_store(path) as data:
        key = None if project is None else project_key(project)
        entry = data.get("everywhere") if project is None else data["projects"].get(key)
        if isinstance(entry, dict) and isinstance(entry.get("allow"), list):
            gone = [spec for spec in wanted if spec in entry["allow"]]
            entry["allow"] = [spec for spec in entry["allow"] if spec not in wanted]
            if isinstance(entry.get("details"), dict):
                for spec in gone:
                    entry["details"].pop(spec, None)
            if not entry["allow"]:
                data.pop("everywhere", None) if project is None else data["projects"].pop(key, None)
    return gone


# --- what a start gives its proxy -------------------------------------------------------------------------------------

def proxy_settings(rulesets, mode=None, mode_name=None, allow=(), min_age_days=None, mode_base=None):
    """proxy.json's "packages" for a run: the defaults - MODE_BASE in place of them where the security mode has its
    own (lax records young versions instead of asking), MIN_AGE_DAYS (package_min_age_days of your defaults.json; 0:
    no age check) in place of the 14 days when given - with the mode's settings (MODE: modes.py's "packages") and
    every enforcing ruleset's "packages" section weighed in (runtime.package_decisions: the strictest wins), the
    audit rulesets' sections beside them ("audit": recorded, never enforced), and ALLOW (the run's and the project's
    allow-list entries)."""
    rt = runtime()
    base = dict(rt.PACKAGE_DEFAULTS)
    if isinstance(mode_base, dict):
        with contextlib.suppress(ValueError):
            base.update(rt.package_settings(mode_base, report=True))
    if isinstance(min_age_days, int) and not isinstance(min_age_days, bool) and \
            rt.PACKAGE_AGE_RANGE[0] <= min_age_days <= rt.PACKAGE_AGE_RANGE[1]:
        base["min_age_days"] = min_age_days
    sections = [(f"mode {mode_name}", mode)] if mode else []
    audit = []
    for source in rulesets:
        section = source.get("packages") if isinstance(source, dict) else None
        if not isinstance(section, dict):
            continue
        if source.get("mode") == "audit":
            audit.append({"name": source.get("name", "rules"), **section})
        else:
            sections.append((source.get("name", "rules"), section))
    settings = rt.package_decisions(sections, base)
    return {**settings, "allow": list(dict.fromkeys(allow)), **({"audit": audit} if audit else {})}


# --- the command ------------------------------------------------------------------------------------------------------

def advisory_text(advisory):
    """An entry's advisory as a line says it: OSV's with its address, Datadog's by its name."""
    if runtime().PackageGuard.source(advisory) == "datadog":
        return "Datadog's malicious-software-packages-dataset"
    return f"{advisory} (https://osv.dev/vulnerability/{advisory})"


def when_text(stamped):
    """A stamp as a line says it (2026-12-10 14:30 UTC), or "soon" for None: the job's next run."""
    return "soon (at the next run of the update timer)" if not stamped else module("textout").local_time(stamped)


def no_copy_hint(info, verb="builds"):
    """What a start, doctor and the report say besides "no copy": when it is built (VERB: builds, refreshes), or how
    to build it now."""
    sync = info.get("sync") or {}
    if sync.get("setting") == "off":
        return "packages_sync is off: build it now with sandbox-ai packages update"
    where = f"the daily update {verb} it"
    if sync.get("error"):
        return (f"{where} (the last try, {sync['last_attempt']}, failed: {printable(sync['error'], 160)}; next try "
                f"{when_text(sync.get('next'))}); build it now: sandbox-ai packages update")
    return f"{where} (next try {when_text(sync.get('next'))}); build it now: sandbox-ai packages update"


def sync_fields(info):
    """The fields of `packages status` about the daily refresh: [(key, value)]."""
    sync = info.get("sync") or {}
    if sync.get("setting") == "off":
        fields = [("update", "packages_sync is off: sandbox-ai packages update builds the copy now "
                             "(sandbox-ai defaults set packages_sync daily: once a day, by the update timer)")]
    else:
        fields = [("update", f"daily, by the update timer (sandbox-ai update mode); next try "
                             f"{when_text(sync.get('next'))}")]
    if sync.get("last_attempt"):
        fields.append(("last try", f"{when_text(sync['last_attempt'])}, " + (
            f"failed: {printable(sync['error'], 300)} - tries again after the wait of a failure (an hour)"
            if sync.get("error") else "worked (" + ("the signed copy" if sync.get("via") == "signed" else
                                                    "built from OSV's dumps") + ")")))
    return fields


def sync_lines(info):
    """The lines of `packages status` about the daily refresh."""
    return [f"  {key}:  {value}" for key, value in sync_fields(info)]


def status_lines(info, colour=None):
    """`packages status` as lines: what the copy is in one line, then its fields (textout.fields: the keys aligned,
    each value wrapped at the terminal's width; times to the minute, the folder with ~)."""
    t, lines = module("textout"), []
    if not info["present"]:
        if (info.get("sync") or {}).get("setting") == "off":
            fetch_text = "Build it: sandbox-ai packages update (the signed copy if the release source publishes one, " \
                         "else OSV's dumps), or sandbox-ai packages sync"
        else:
            fetch_text = "It is built from OSV's dumps by the daily update (or the signed copy, when the release " \
                         "source publishes one); build it now: sandbox-ai packages update"
        lines += t.fit(t.style("no copy of the known malicious packages on this machine", "warn", colour) +
                       ": the guard checks release age and new names only.")
        lines += t.fit(fetch_text)
        t.fields(sync_fields(info), out=lines.append, colour=colour)
        return lines
    signed = f"signed by a release key ({info['signer']})" if info["signed"] else \
        t.style("not signed", "warn", colour) + f" ({info['unsigned']})"
    age = f"{info['age_days']} day{'' if info['age_days'] == 1 else 's'} old"
    lines += t.fit("The known malicious packages (OSV MAL-...): made " + t.local_time(info["generated"]) + ", "
                   + (t.style(age, "warn", colour) if info["stale"] else age))
    fields = [("signed", signed),
              ("entries", f"{info['total']:,} (" + ", ".join(f"{name} {count:,}" for name, count in
                                                            sorted(info["entries"].items())) + ")")]
    if info.get("sources"):
        fields.append(("sources", "OSV (osv.dev), " + ", ".join(f"{printable(name, 40)} ({printable(what, 120)})"
                                                                for name, what in sorted(info["sources"].items()))))
    if info.get("without"):
        fields.append(("no list of", t.style(", ".join(info["without"]), "warn", colour) + " (a copy in the older "
                       "format: their downloads are not looked up) - sandbox-ai packages update"))
    # (the source without its https:// - the release source's own address fits 80 columns then)
    fields += [("synced", (t.local_time(info["synced"]) if info["synced"] else "?") + " from "
                + re.sub(r"^https://", "", info["source"] or "?")),
               ("folder", t.home_short(info["directory"])), *sync_fields(info)]
    if info["problem"]:
        fields.append(("problem", t.style(info["problem"], "bad", colour) + " - sandbox-ai packages update fetches it "
                       "again (the next start does so by itself)"))
    elif info["stale"]:
        fields.append((f"older than {STALE_DAYS} days", "sandbox-ai packages update (new malware is missing; the age "
                       "check covers part of the gap)"))
    t.fields(fields, out=lines.append, colour=colour)
    return lines


def parser():
    p = argparse.ArgumentParser(prog="sandbox-ai packages", description=__doc__.split("\n\n")[0],
                                epilog="SPEC: ECOSYSTEM:NAME[@VERSION] (npm, pypi, crates, go, rubygems, nuget, "
                                       "maven, packagist). Nothing is ever looked up outside this machine.")
    sub = p.add_subparsers(dest="command")
    shown = sub.add_parser("status", help="The offline copy: its age, entries, signature")
    shown.add_argument("--json", action="store_true", help="As JSON")
    fetched = sub.add_parser("sync", help="Fetch the signed copy of the known malicious packages and check it")
    fetched.add_argument("--source", metavar="URL", help="Where the copy is published (default: the release source, "
                                                         "under releases/download/osv-malicious)")
    fetched.add_argument("--from", dest="origin", metavar="DIR", action="append",
                         help="A folder with the published copy; with --osv: OSV dumps (folders, .zip files)")
    fetched.add_argument("--sha256", metavar="HEX",
                         help="Take a copy no release key signed - one of your own making - whose osv-malicious.json "
                              "has this SHA-256")
    fetched.add_argument("--osv", action="store_true",
                         help="Build the copy here from OSV's own dumps (whole ecosystems; not signed)")
    fetched.add_argument("--old", action="store_true",
                         help=f"Take a signed copy made more than {OLD_DAYS} days ago too, and one of the older "
                              "format (fewer ecosystems, no version ranges) in place of the copy here")
    fetched.add_argument("--shrink", action="store_true",
                         help="With --osv: take a build that is much smaller than the copy here")
    fetched.add_argument("--json", action="store_true", help="The new status as JSON")
    updated = sub.add_parser("update", help="Build or refresh the copy now: the signed copy, else OSV's dumps")
    updated.add_argument("--source", metavar="URL", help="The release source to ask for the signed copy first")
    updated.add_argument("--if-missing", action="store_true",
                         help="Only when there is no copy (the installation's step); a failure is one line, exit 0")
    updated.add_argument("--if-due", action="store_true",
                         help="Only when the daily refresh is due (the timer's step); a failure is one line, exit 0")
    updated.add_argument("--json", action="store_true", help="The new status as JSON")
    checked = sub.add_parser("check", help="Is a package on the list? Looked up here, nothing is sent")
    checked.add_argument("spec", nargs="+", metavar="SPEC")
    checked.add_argument("--json", action="store_true", help="As JSON")
    for name, text in (("allow", "Allow packages in every run of the project (never a known malicious version)"),
                       ("forget", "Take packages off the project's allow-list")):
        command = sub.add_parser(name, help=text)
        command.add_argument("spec", nargs="+", metavar="SPEC")
        where = command.add_mutually_exclusive_group()
        where.add_argument("--project", metavar="DIR", default=None,
                           help="The project's folder: the first workspace of its starts (default: this one)")
        where.add_argument("--everywhere", action="store_true",
                           help="Every project: an exact version only (ECOSYSTEM:NAME@VERSION)" if name == "allow"
                           else "The list of every project")
    listed = sub.add_parser("list", help="The packages allowed for the project")
    listed.add_argument("--project", metavar="DIR", default=".",
                        help="The project's folder: the first workspace of its starts (default: this one)")
    listed.add_argument("-a", "--all", action="store_true", help="Every project's")
    listed.add_argument("--json", action="store_true", help="As JSON")
    made = sub.add_parser("build", help="Maintainers: make a copy to publish from OSV's dumps")
    made.add_argument("--from", dest="origin", metavar="DIR", action="append", required=True,
                      help="OSV dumps: folders of advisories or .zip files")
    made.add_argument("--out", metavar="DIR", required=True, help="Where the files to publish are written")
    made.add_argument("--sign", metavar="KEY", help="Sign with this release key (a private key file, or the .pub of "
                                                    "one in ssh-agent)")
    return p


def update_command(a, out=print):
    """`packages update`: refresh() with its lines, progress and all. --if-missing and --if-due are the steps of the
    installation and of the timer: they do nothing when the copy is there or not due (or packages_sync is off), and
    never fail - what went wrong is one line, and the daily job tries again; by hand it ends 1 when nothing was
    made. The installation's step also makes sure the update timer is there to do the daily refresh."""
    say = (lambda line: None) if a.json else out
    lenient = a.if_missing or a.if_due
    if lenient and sync_setting() == "off":
        if a.if_missing:
            say("sandbox-ai: packages_sync is off: no copy of the known malicious packages is built here "
                "(sandbox-ai packages update builds it)")
        return 0
    if a.if_missing:
        with contextlib.suppress(Exception):
            module("updates").keep_timer(out=say)
        info = status()
        if info["present"] and not info["problem"]:
            return 0
    if a.if_due and not refresh_due():
        return 0
    done = refresh(out=say, source=a.source, progress=not a.if_due, report=not a.if_missing)
    if a.if_missing and done["ok"] is False:
        say(f"sandbox-ai: no copy of the known malicious packages yet ({printable(done['error'], 300)}): the daily "
            "update builds it as soon as it can (the update timer; sandbox-ai packages update builds it now)")
    if a.json:
        out(json.dumps(status(), indent=2))
    return 0 if done["ok"] or done["ok"] is None or lenient else 1


def needs_update(info):
    """The copy of status() INFO is what `packages update` mends: not here, damaged, too old, of the older format."""
    return not info.get("present") or bool(info.get("problem") or info.get("stale") or info.get("without"))


def update_offered(out=print):
    """The update a command names as its next step (`sandbox-ai packages update`: the signed copy if the release source
    publishes one, else OSV's dumps): asked once on a terminal - with --fix unasked - and done right here; its exit
    status, None when nobody was asked or it was declined (the line naming it stands then: dead-end round 9, r8 C8-7)."""
    if not module("fixes").step_asked("build the copy", ["sandbox-ai", "packages", "update"]):
        return None
    return update_command(parser().parse_args(["update"]), out)


def main(argv=None, out=print):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["--json"]:
        argv = ["status", "--json"]
    a = parser().parse_args(argv or ["status"])
    try:
        if a.command == "status":
            info = status()
            for line in [json.dumps(info, indent=2)] if a.json else status_lines(info):
                out(line)
            if not a.json and needs_update(info):  # (what it names: asked once, built right here)
                built = update_offered(out)
                return 0 if built is None else built
            return 0
        if a.command == "sync":
            if a.osv and (a.source or a.sha256):
                raise ValueError("--osv builds the copy from OSV's dumps: not with --source or --sha256")
            if not a.osv and a.origin and (a.source or len(a.origin) > 1):
                raise ValueError("one source: --source URL or --from DIR")
            if (a.osv or a.sha256) and signatures_required():
                raise ValueError("the administrator's policy requires signatures (require_signed_updates): only a copy "
                                 "signed by a release key is taken, not one built from OSV's dumps (--osv) or taken by "
                                 "its checksum (--sha256)")
            shown = (lambda line: None) if a.json else out
            # (quiet on success: each list's count once, in the status below - not a line per list before it)
            say = (lambda line: None if re.fullmatch(r"[\w-]+\.list: \d+ entries", str(line)) else shown(line))

            def from_osv():
                say("Building the copy from OSV's dumps: nobody signed them (TLS to their host is all that vouches "
                    "for them); sandbox-ai packages status and doctor will say so.")
                with refresh_lock() as got:  # (the daily refresh builds the same copy: not both at once)
                    if not got:
                        raise ValueError("the copy is being built by another run (the daily refresh, the installation): "
                                         "wait for it, sandbox-ai packages status shows the result")
                    return sync_osv(a.origin, out=say, progress=not a.origin, shrink=a.shrink)
            if a.osv:
                info = from_osv()
            else:
                try:
                    info = sync(a.origin[0] if a.origin else a.source, out=say, checksum=a.sha256, old=a.old)
                except NotPublished as exc:
                    # (the release source has none: the build from OSV's dumps it names, asked once - round 9, r8 L8-9)
                    if a.json or a.origin or a.sha256 or signatures_required():
                        raise
                    print(f"sandbox-ai packages: {printable(exc, 1000)}", file=sys.stderr)
                    if not module("fixes").step_asked("build one from OSV's dumps",
                                                      ["sandbox-ai", "packages", "sync", "--osv"]):
                        return 2
                    info = from_osv()
            for line in [json.dumps(info, indent=2)] if a.json else status_lines(info):
                out(line)
            return 0
        if a.command == "update":
            return update_command(a, out)
        if a.command == "check":
            for attempt in (1, 2):  # (a copy built right here after the question: checked again with it - r8 C8-7)
                found = [lookup(spec) for spec in a.spec]
                info = status()
                # A list that is not there, or not the one that was synced, was not searched: never "not on the list".
                why = None if info["present"] and not info["problem"] else \
                    f"the copy here is damaged ({printable(info['problem'], 200)})" if info["present"] else \
                    "no copy of the known malicious packages on this machine"
                for entry in found:
                    entry["checked"] = entry["checked"] and why is None
                unchecked = [entry for entry in found if not entry["checked"] and not entry["malicious"]]
                if a.json:
                    out(json.dumps(found, indent=2))
                else:
                    for entry in found:
                        out(f"{printable(entry['spec'])}: " + ("KNOWN MALICIOUS: " + ", ".join(
                            advisory_text(advisory) for advisory in entry["malicious"])
                            if entry["malicious"] else "not on the list" if entry["checked"] else
                            f"NOT CHECKED ({why or 'the copy here has no list of ' + entry['ecosystem']})"))
                if unchecked:
                    print(f"sandbox-ai packages: not checked: {why or 'the copy here is in the older format'} - "
                          "sandbox-ai packages update fetches it", file=sys.stderr)
                if not unchecked or a.json or attempt == 2 or update_offered(out) != 0:
                    break
            return 1 if any(entry["malicious"] for entry in found) else 2 if unchecked else 0
        if a.command == "allow":
            project = None if a.everywhere else (a.project or ".")
            added, refused = allow(project, a.spec)
            where = "every project" if project is None else project_key(project)
            for spec in added:
                out(f"allowed {spec} in every run of {where} (its age and a new name are not asked "
                    "about; from the next start on)")
            for spec in sorted(set(spec_text(s) for s in a.spec) - set(added) - {spec for spec, _ in refused}):
                out(f"{spec} was allowed already")
            for spec, advisories in refused:
                print(f"sandbox-ai packages: {spec} is on the list of known malicious packages ({advisories}): an "
                      "allow-list never covers it. Only your answer to its question allows one download.",
                      file=sys.stderr)
            return 1 if refused else 0
        if a.command == "forget":
            project = None if a.everywhere else (a.project or ".")
            gone = forget(project, a.spec)
            for spec in gone:
                out(f"forgot {spec}")
            missing = sorted(set(spec_text(s) for s in a.spec) - set(gone))
            for spec in missing:
                print(f"sandbox-ai packages: {spec} is not on the allow-list of "
                      f"{'every project' if project is None else project_key(project)}", file=sys.stderr)
            return 1 if missing else 0
        if a.command == "list":
            known = read_allowed()
            if not a.all:
                key = project_key(a.project)
                known = {key: known[key]} if key in known else {}
            everywhere = allowed_everywhere()  # (they hold in this project too: listed with it)
            if a.json:
                out(json.dumps({**known, **({"*": everywhere} if everywhere else {})}, indent=2))
            elif not known and not everywhere:
                out("(none)" + ("" if a.all else f" for {module('textout').home_short(project_key(a.project))}; "
                                             "--all: every project's"))
            else:
                module("textout").table(["PROJECT", "PACKAGE"], [["(every project)", spec] for spec in everywhere] +
                                        [[printable(project), spec] for project, specs in sorted(known.items())
                                         for spec in specs], out, indent=0)
            return 0
        if a.command == "build":
            entries, legacy = read_dumps(a.origin)
            generated = stamp()
            for shape, listed in ((1, legacy), (FORMAT, entries)):  # (format 1 beside it: what older clients read)
                manifest, files = make_copy(listed, generated, format=shape)
                write_published(a.out, manifest, files, a.sign)
            for name, entry in manifest["files"].items():
                out(f"{name}: {entry['entries']} entries")
            names = ", ".join(PUBLISHED[shape][0] for shape in sorted(FORMATS, reverse=True))
            out(f"written to {a.out}: {names}" + (", their signatures (.sig)" if a.sign else
                                                  " (NOT signed: sync refuses them)")
                + f" and the lists; publish them as the release {RELEASE_TAG}")
            return 0
    except (ValueError, OSError, RuntimeError) as exc:
        print(f"sandbox-ai packages: {printable(exc, 1000)}", file=sys.stderr)
        return 2
    return 2


if __name__ == "__main__":
    sys.exit(main())
