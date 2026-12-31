#!/usr/bin/env python3
"""sandbox-ai supply-chain: read a project's dependency files and say what looks wrong in its supply chain.

  sandbox-ai supply-chain check [DIR] [--json] [--online] [--fail-on block|warn|never]

DIR is the project (default: this folder). The files are only read, never run: npm (package-lock.json,
npm-shrinkwrap.json, pnpm-lock.yaml, yarn.lock, package.json), PyPI (requirements*.txt with the -r files inside DIR,
poetry.lock, uv.lock, Pipfile.lock, pyproject.toml), Cargo.lock, go.mod and go.sum, and the GitHub Actions workflows
(.github/workflows). node_modules, .git, virtual environments and symbolic links are not entered.

Every finding has a severity. block: a version on OSV's list of known malicious packages (the offline copy of the
package guard, sandbox-ai packages), a workflow that runs the code of a pull request with the repository's secrets
(pull_request_target); warn: a dependency from a git URL, a tarball URL or a path outside DIR, a requirement or
manifest dependency that no lockfile pins, an action not pinned to a commit, curl | sh in a workflow; note:
install scripts of npm packages, lockfile entries without a checksum, a missing lockfile, an old or missing copy of
the malicious packages, permissions: write-all.

Offline by default: nothing leaves this machine, the malicious packages are looked up in the copy here. With --online
the names and versions of the registry packages go to osv.dev (known vulnerabilities; a critical one blocks) and to
their registries (release dates: a version younger than the package guard's minimum age, a name the registry does not
know); it says so before it sends anything. Packages from a private registry or index, git or path sources are never
sent.

Exit status: 1 when a finding at or above --fail-on (default block) exists, 0 otherwise, 2 for a usage error or a
folder that cannot be read. --json prints one document: {"version": 1, "directory", "checked", "online", "files",
"packages": {ecosystem: count}, "findings": [{"id", "severity", "kind", "ecosystem", "package", "version", "file",
"line", "why", "fix"}], "summary": {"block", "warn", "note"}, "notes": [...]}.

Everything is bounded: the size and the number of files, the packages, the findings and the online requests. The
project is untrusted: files are opened without following links or waiting for a writer, no pattern backtracks, a
reader that fails on a file is a note, and every text of the report is cleaned (control characters, the credentials
of a URL).

Standard library only; Python 3.9 or later (without tomllib - before 3.11 - pyproject.toml, poetry.lock and uv.lock
are skipped and said).
"""
import argparse
import errno
import http.client
import importlib.util
import json
import os
from pathlib import Path
import re
import stat
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

try:
    import tomllib
except ImportError:  # Python before 3.11
    tomllib = None

HERE = Path(__file__).resolve().parent
LOADING = threading.RLock()
_modules = {}

FORMAT = 1
SEVERITIES = ("block", "warn", "note")
FAIL_ON = ("block", "warn", "never")
FILE_LIMIT = 32 << 20                # bytes of one file read
TOTAL_LIMIT = 256 << 20              # bytes of all files read
CACHE_LIMIT = 1 << 20                # a file of up to this size is kept for a second reader (go.sum)
LINE_LIMIT = 8000                    # characters of a workflow line the patterns look at (a longer one is cut there)
FILES_LIMIT = 500                    # files read
ENTRIES_LIMIT = 2000000              # folder entries looked at
NOTES_LIMIT = 200                    # notes kept; the rest is counted
INCLUDES_LIMIT = 1000                # -r lines followed
LOGICAL_LIMIT = 1 << 16              # characters of one requirements line (continuations joined)
LINE_LIMIT = 4096                    # characters of a line of a lockfile that are looked at for a key
DIRS_LIMIT = 20000                   # folders looked into
DEPTH_LIMIT = 8                      # folders deep
INCLUDE_DEPTH = 8                    # requirements files including requirements files
PACKAGES_LIMIT = 300000              # dependencies kept
FIELD_LIMITS = {"package": 300, "version": 200, "file": 1000, "why": 2000, "fix": 2000}  # as the app and the web cut them
FINDINGS_LIMIT = 2000                # findings listed; the rest is counted
TEXT_NOTES_LIMIT = 40                # note findings shown as text; --json lists all
REGISTRY_LIMIT = 500                 # packages asked their registry for a release date
OSV_LIMIT = 20000                    # packages asked OSV
OSV_BATCH = 1000                     # queries in one querybatch
OSV_DETAIL_LIMIT = 100               # advisories fetched for their severity
FETCH_TIMEOUT = 15                   # seconds of one request
ANSWER_LIMIT = 64 << 20              # bytes of one answer read
ANSWER_SECONDS = 60                  # seconds one answer may take to arrive, altogether
ONLINE_DEADLINE = 300                # seconds of requests altogether
SKIP_DIRS = {"node_modules", ".git", ".hg", ".svn", ".venv", "venv", "__pycache__", ".tox", ".nox", "site-packages",
             ".mypy_cache", ".pytest_cache", ".cache", "target"}
OSV_QUERY = "https://api.osv.dev/v1/querybatch"
OSV_VULN = "https://api.osv.dev/v1/vulns/"
OSV_ECOSYSTEMS = {"npm": "npm", "pypi": "PyPI", "crates": "crates.io", "go": "Go"}
HOSTS = {"npm": "registry.npmjs.org", "pypi": "pypi.org", "crates": "crates.io", "go": "proxy.golang.org"}
ECOSYSTEM_ORDER = ("npm", "pypi", "crates", "go", "github-actions")
NPM_LOCKS = ("package-lock.json", "npm-shrinkwrap.json", "pnpm-lock.yaml", "yarn.lock")
PYPI_LOCKS = ("poetry.lock", "uv.lock", "Pipfile.lock")
PUBLIC_NPM = ("registry.npmjs.org", "registry.yarnpkg.com")
PUBLIC_CARGO = ("registry+https://github.com/rust-lang/crates.io-index", "sparse+https://index.crates.io/")
USER_AGENT = "sandbox-ai-supply-chain"

NAME_VERSION = re.compile(r"^((?:@[^/@\s]+/)?[^/@\s]+)@(.+)$")
EXACT_NPM = re.compile(r"^[v=]*\d+\.\d+\.\d+(?:[-+][0-9A-Za-z.+-]+)?$")
REGISTRY_TARBALL = re.compile(r"/-/[^/]+\.tgz(?:#.*)?$")
SHORTHAND = re.compile(r"^[\w.-]+/[\w.-]+(?:#.*)?$")
JSON_KEY = re.compile(r'^\s*"([^"\\]*)"\s*:')
REQUIREMENT = re.compile(r"^([A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?)\s*(\[[^\]]*\])?\s*(.*)$")
EXACT_PIN = re.compile(r"^={2,3}\s*([^\s,;=<>!~*]+)$")
FULL_SHA = re.compile(r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")
USES = re.compile(r"""^\s*(?:-\s*)?uses:\s*(['"]?)([^'"\s#]+)\1""")
# (A line is as long as a file: no pattern below may rescan the rest of it from every start - no .* or [^|]* in front
# of a second match - and the checks that look at two places do it with two searches.)
DOWNLOADER = re.compile(r"\b(?:curl|wget)\b")
SHELL_AFTER_PIPE = re.compile(r"\s*(?:sudo\s+(?:-\S+\s+)*)?(?:ba|z|da|k)?sh\b")
SHELL_FROM_DOWNLOAD = re.compile(r"\b(?:ba|z|da|k)?sh\s+<\(\s*(?:curl|wget)\b")
REF_KEY = re.compile(r"\b(?:ref|repository):")
PR_HEAD = re.compile(r"github\.event\.pull_request\.(?:head\.|merge_commit_sha)|github\.head_ref|refs/pull/")
GH_CHECKOUT = re.compile(r"\bgh\s+pr\s+checkout\b")
GIT_FETCH = re.compile(r"\bgit\s+(?:checkout|fetch|switch|merge|pull|cherry-pick|clone)\b")
TRIGGER = re.compile(r"\bpull_request_target\b")
COMMENT = re.compile(r"(?:^|\s)#.*$")
URL_USERINFO = re.compile(r"://[^/@\s]*@")
QUOTED = re.compile(r"\"((?:[^\"\\\n]|\\.)*)\"|'([^'\n]*)'")
TOML_KEY = re.compile(r"^\s*([A-Za-z0-9_.-]+)\s*=")
CARGO_CHECKSUM = re.compile(r'^"checksum (\S+) (\S+) \(')
NPMRC_REGISTRY = re.compile(r"""^\s*(@[^:\s=]+:)?registry\s*=\s*["']?(\S+?)["']?\s*$""")
YARNRC_REGISTRY = re.compile(r"""^\s*npmRegistryServer:\s*["']?(\S+?)["']?\s*$""")
SENDABLE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._~@/+-]{0,213}$")
SENDABLE_VERSION = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+~-]{0,127}$")
PYPI_HOSTS = ("pypi.org", "files.pythonhosted.org")
WRITE_ALL = re.compile(r"^\s*permissions:\s*write-all\b")


class NotFound(OSError):
    """A registry answered 404: it does not know the name (or the version)."""


def module(name):
    """A sibling module, loaded once by its path (the launcher runs with python -I)."""
    with LOADING:
        if name not in _modules:
            spec = importlib.util.spec_from_file_location(f"sandbox_ai_{name}_for_supply_chain", HERE / f"{name}.py")
            loaded = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(loaded)
            _modules[name] = loaded
        return _modules[name]


def printable(text, limit=300):
    """TEXT of a file, a registry or a package name, safe for a terminal (as packages.py prints them)."""
    return module("packages").printable(text, limit)


def shown_url(text):
    """TEXT with the user name and password of any URL in it left out (https://USER:TOKEN@host/ -> https://host/): a
    lockfile may carry a private registry's token, and a finding is printed, copied and sent to a page."""
    return re.sub(r"(?<=://)[^/@\s]*@", "", str(text))


def stamp(seconds=None):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(seconds))


# --- what is known: the offline copy, the minimum age -------------------------------------------------------------------

def offline_status(copy=None):
    """The state of the offline copy of the malicious packages (packages.status)."""
    return module("packages").status(copy)


def default_lookup(copy=None):
    """lookup(ecosystem, name, version) -> [advisory ...] in the offline copy (COPY: its folder; default: the
    package guard's). A version names the advisories of that version and of the whole package; none, only those of
    the whole package. Nothing is sent anywhere."""
    packages = module("packages")
    rt = packages.runtime()
    directory = Path(copy) if copy else packages.data_dir()
    lists = {}

    def lookup(ecosystem, name, version):
        if ecosystem not in rt.PACKAGE_ECOSYSTEMS:
            return []
        clean = rt.package_name(ecosystem, name)
        wanted = rt.package_version(ecosystem, version) if version else None
        if not clean or (version and not wanted):
            return []
        if ecosystem not in lists:
            lists[ecosystem] = rt.PackageList.open(directory / f"{ecosystem}.list")
        return [advisory for advisory, versions in lists[ecosystem].find(clean)
                if versions is None or (wanted and rt.PackageVersions.listed(ecosystem, wanted, versions))]
    return lookup


def default_min_age_days():
    """The package guard's minimum release age: package_min_age_days of defaults.json, else the guard's default."""
    rt = module("packages").runtime()
    path = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "sandbox-ai" / "defaults.json"
    try:
        value = json.loads(path.read_bytes()[:1 << 20]).get("package_min_age_days")
    except (OSError, ValueError, AttributeError, RecursionError):
        value = None
    low, high = rt.PACKAGE_AGE_RANGE
    if isinstance(value, int) and not isinstance(value, bool) and low <= value <= high:
        return value
    return rt.PACKAGE_DEFAULTS["min_age_days"]


# --- the network (only with --online) -----------------------------------------------------------------------------------

def fetch_json(url, body=None, timeout=FETCH_TIMEOUT):
    """The JSON a URL answers (POST of the JSON BODY when given). NotFound for a 404; OSError and ValueError for
    any other failure."""
    data = json.dumps(body).encode() if body is not None else None
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=data, headers=headers, method="POST" if data is not None else "GET")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as answer:
            return json.loads(read_answer(answer))
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise NotFound(url) from None
        raise
    except http.client.HTTPException as exc:
        raise OSError(f"a broken answer ({type(exc).__name__})") from None
    except RecursionError:
        raise ValueError("an answer nested too deeply") from None


def read_answer(answer):
    """The bytes of an ANSWER: at most ANSWER_LIMIT of them, in ANSWER_SECONDS (the timeout of a request is for one
    read of the socket: a server may send a byte at a time)."""
    chunks, size, end = [], 0, time.monotonic() + ANSWER_SECONDS
    while True:
        chunk = answer.read(1 << 16)
        if not chunk:
            return b"".join(chunks)
        size += len(chunk)
        if size > ANSWER_LIMIT:
            raise ValueError(f"an answer larger than {ANSWER_LIMIT} bytes")
        chunks.append(chunk)
        if time.monotonic() > end:
            raise OSError(f"an answer too slow: more than {ANSWER_SECONDS} seconds")


# --- reading files --------------------------------------------------------------------------------------------------------

class Dep:
    """One dependency as a file names it. source: None (the registry), "git", "url" or "path" (TARGET says where);
    integrity: True/False when the format has a checksum, else None; unpinned: None, "always" (a requirements line)
    or "manifest" (only without a lockfile); public: may its name go to a public registry."""
    __slots__ = ("ecosystem", "name", "version", "file", "line", "source", "target", "integrity", "install",
                 "unpinned", "public", "spec", "kind")

    def __init__(self, ecosystem, name, version=None, file="", line=None, source=None, target=None, integrity=None,
                 install=False, unpinned=None, public=True, spec=None, kind="lock"):
        self.ecosystem, self.name, self.version, self.file, self.line = ecosystem, name, version, file, line
        self.source, self.target, self.integrity, self.install = source, target, integrity, install
        self.unpinned, self.public, self.spec, self.kind = unpinned, public, spec, kind


def unquote(text):
    text = text.strip()
    return text[1:-1] if len(text) >= 2 and text[0] == text[-1] and text[0] in "'\"" else text


def pep503(name):
    return re.sub(r"[-_.]+", "-", name.lower())


def decode(data):
    """The text of the bytes of a file as the tools that read it see it: a byte order mark of UTF-16 or UTF-32 (pip
    reads such a requirements file) is honoured, a UTF-8 one dropped, anything else is UTF-8 with replacements."""
    for mark, codec in ((b"\xff\xfe\x00\x00", "utf-32"), (b"\x00\x00\xfe\xff", "utf-32"), (b"\xff\xfe", "utf-16"),
                        (b"\xfe\xff", "utf-16")):
        if data.startswith(mark):
            return data.decode(codec, "replace")
    return data.decode("utf-8-sig", "replace")


def clean(text, limit):
    """TEXT of a file or a registry as the report keeps it: the credentials of a URL left out and nothing a terminal
    or a page could take for markup (printable)."""
    return printable(URL_USERINFO.sub("://***@", str(text)), limit)


def json_key_lines(text):
    """{key: first line} of the plain keys of a JSON text (to say where a lockfile names a package)."""
    lines = {}
    for number, line in enumerate(text.splitlines(), 1):
        found = JSON_KEY.match(line)
        if found:
            lines.setdefault(found.group(1), number)
    return lines


def toml_headers(text):
    """{package name: line of its [[package]] header} of a lockfile in TOML."""
    lines, header = {}, None
    for number, line in enumerate(text.splitlines(), 1):
        if line.startswith("[[package]]"):
            header = number
        elif header and line.startswith("name = "):
            lines.setdefault(unquote(line[:LINE_LIMIT].split("=", 1)[1]), header)
            header = None
    return lines


def toml_lines(text):
    """{a quoted string or a bare key: its first line} of a TOML text (to say where a manifest names a dependency)."""
    lines = {}
    for number, line in enumerate(text.splitlines(), 1):
        line = line[:LINE_LIMIT]
        for found in QUOTED.finditer(line):
            lines.setdefault(found.group(1) if found.group(1) is not None else found.group(2), number)
        key = TOML_KEY.match(line)
        if key:
            lines.setdefault(key.group(1), number)
    return lines


class Scan:
    """What one run reads: the files, the dependencies, the findings of the workflows, the notes."""

    def __init__(self, root):
        self.root = root
        self.real = os.path.realpath(root)
        self.files = set()
        self.notes = []
        self.deps = []
        self.direct = []                        # findings of the workflows
        self.counted = {}                       # ecosystem -> {key}
        self.locks = {"npm": set(), "pypi": set()}
        self.manifests = []                     # (ecosystem, file, directory, registry dependencies)
        self.texts = {}
        self.read_files = 0
        self.read_bytes = 0
        self.includes = 0
        self.skipped_toml = []
        self.stopped = False
        self.visited = set()
        self.noted = set()
        self.covers = {}
        # what says a package is not from a public registry (--online never sends those): any PyPI index, any npm
        # registry, the npm scopes with a registry of their own, names a manifest takes from elsewhere
        self.private_pypi = False
        self.private_npm = False
        self.private_scopes = set()
        self.private_names = set()

    def rel(self, path):
        return os.path.relpath(path, self.root).replace(os.sep, "/")

    def inside(self, path):
        try:
            real = os.path.realpath(path)
        except (ValueError, OSError):                   # (a NUL byte in a name)
            return False
        return real == self.real or real.startswith(self.real + os.sep)

    def note(self, text):
        if text in self.noted:
            return
        self.noted.add(text)
        if len(self.notes) < NOTES_LIMIT:
            self.notes.append(text)
        elif len(self.notes) == NOTES_LIMIT:
            self.notes.append("more notes were left out")

    def read(self, path):
        """The text of PATH, or None: a symbolic link, anything but a file, a file too large, one that cannot be read,
        or one more than FILES_LIMIT or TOTAL_LIMIT says. The file is opened without following a link and without
        waiting for a writer (a FIFO put in its place cannot hold the check up)."""
        rel = self.rel(path)
        if rel in self.texts:
            return self.texts[rel]
        fd = None
        try:
            flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0) | \
                getattr(os, "O_CLOEXEC", 0)
            fd = os.open(path, flags)
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode):
                return None
            if info.st_size > FILE_LIMIT:
                self.note(f"{rel}: skipped, larger than {FILE_LIMIT} bytes")
                return None
            if self.read_files >= FILES_LIMIT:
                if not self.stopped:
                    self.stopped = True
                    self.note(f"stopped after {FILES_LIMIT} files: the rest of the folder was not read")
                return None
            if self.read_bytes + info.st_size > TOTAL_LIMIT:
                if not self.stopped:
                    self.stopped = True
                    self.note(f"stopped after {TOTAL_LIMIT} bytes: the rest of the folder was not read")
                return None
            with os.fdopen(fd, "rb") as stream:
                fd = None
                data = stream.read(FILE_LIMIT + 1)
        except OSError as exc:
            if exc.errno != errno.ELOOP:                # (a link: never followed, nothing to say)
                self.note(f"{rel}: not read ({printable(exc.strerror or exc)})")
            return None
        finally:
            if fd is not None:
                os.close(fd)
        self.read_files += 1
        self.read_bytes += len(data)
        text = decode(data)
        if len(data) <= CACHE_LIMIT:
            self.texts[rel] = text
        return text

    def add(self, dep):
        if len(self.deps) >= PACKAGES_LIMIT:
            if not self.stopped:
                self.stopped = True
                self.note(f"stopped after {PACKAGES_LIMIT} dependencies: the rest was not read")
            return
        self.deps.append(dep)
        self.counted.setdefault(dep.ecosystem, set()).add((dep.name, dep.version))

    def full(self):
        return len(self.deps) >= PACKAGES_LIMIT

    def local(self, directory, target):
        """TARGET (a path in a file of DIRECTORY) is outside the project folder."""
        return not self.inside(os.path.join(directory, target)) if target else False


def classify_url(text):
    """How a dependency's URL or specifier is not the registry: "git", "url", "path" or None."""
    if text.startswith(("file:", "link:", "portal:", "./", "../", "/")):
        return "path"
    if text.startswith(("git+", "git://", "git@", "github:", "gitlab:", "bitbucket:", "gist:", "ssh://")):
        return "git"
    if text.startswith(("http://", "https://")):
        return "git" if text.split("#")[0].endswith(".git") else "url"
    return None


def path_of(text):
    for prefix in ("file:", "link:", "portal:"):
        if text.startswith(prefix):
            return text[len(prefix):]
    return text


# --- npm ------------------------------------------------------------------------------------------------------------------

def npm_resolved(resolved):
    """(source, public) of a lockfile's "resolved": a registry tarball is (None, True) at the public registries."""
    if not isinstance(resolved, str) or not resolved:
        return None, True
    kind = classify_url(resolved)
    if kind in ("git", "path"):
        return kind, False
    if resolved.startswith(("http://", "https://")):
        host = urllib.parse.urlsplit(resolved).hostname or ""
        if REGISTRY_TARBALL.search(resolved):
            return None, host in PUBLIC_NPM
        return "url", False
    return "path", False


def npm_lock_json(scan, text, rel):
    try:
        data = json.loads(text)
    except (ValueError, RecursionError):
        scan.note(f"{rel}: not valid JSON, not read")
        return False
    if not isinstance(data, dict):
        scan.note(f"{rel}: not a lockfile, not read")
        return False
    keys = json_key_lines(text)
    directory = os.path.dirname(os.path.join(scan.root, rel))
    packages = data.get("packages")
    if isinstance(packages, dict):                                  # lockfile versions 2 and 3
        for path, entry in packages.items():
            if path == "" or not isinstance(entry, dict) or not isinstance(path, str):
                continue
            name = entry.get("name") if isinstance(entry.get("name"), str) else None
            if name is None and "node_modules/" in path:
                name = path.rsplit("node_modules/", 1)[1]
            if not name:
                continue
            line = keys.get(path)
            resolved = entry.get("resolved") if isinstance(entry.get("resolved"), str) else None
            if entry.get("link"):
                if resolved and scan.local(directory, path_of(resolved)):
                    scan.add(Dep("npm", name, None, rel, line, "path", resolved))
                continue
            if "node_modules/" not in path:                             # a workspace member: the project's own
                continue
            version = entry.get("version") if isinstance(entry.get("version"), str) else None
            source, public = npm_resolved(resolved)
            integrity = None if source or entry.get("inBundle") else bool(entry.get("integrity"))
            scan.add(Dep("npm", name, version, rel, line, source, resolved, integrity,
                         entry.get("hasInstallScript") is True, public=public))
        return True
    stack = [data.get("dependencies")]                              # lockfile version 1
    seen = 0
    while stack and seen < PACKAGES_LIMIT:
        level = stack.pop()
        if not isinstance(level, dict):
            continue
        for name, entry in level.items():
            seen += 1
            if not isinstance(entry, dict) or not isinstance(name, str):
                continue
            version = entry.get("version") if isinstance(entry.get("version"), str) else None
            resolved = entry.get("resolved") if isinstance(entry.get("resolved"), str) else None
            source, public, target = None, True, resolved
            alias = NAME_VERSION.match(version[4:]) if version and version.startswith("npm:") else None
            if alias:                                               # "npm:real-name@1.2.3": the package behind it
                name, version = alias.group(1), alias.group(2)
            if version and not re.match(r"^\d", version):           # a git URL, a path, a tarball: no release
                source = classify_url(version) or ("git" if SHORTHAND.match(version) else "url")
                public, target, version = False, entry.get("version"), None
            else:
                source, public = npm_resolved(resolved)
            integrity = None if source or entry.get("bundled") else bool(entry.get("integrity"))
            scan.add(Dep("npm", name, version, rel, keys.get(name), source, target, integrity, public=public))
            stack.append(entry.get("dependencies"))
    return True


def npm_manifest(scan, text, rel):
    try:
        data = json.loads(text)
    except (ValueError, RecursionError):
        scan.note(f"{rel}: not valid JSON, not read")
        return False
    if not isinstance(data, dict):
        scan.note(f"{rel}: not a package.json, not read")
        return False
    keys = json_key_lines(text)
    directory = os.path.dirname(os.path.join(scan.root, rel))
    registry = 0
    for section in ("dependencies", "devDependencies", "optionalDependencies"):
        found = data.get(section)
        for name, spec in (found.items() if isinstance(found, dict) else ()):
            if not isinstance(name, str) or not isinstance(spec, str):
                continue
            spec = spec.strip()
            line = keys.get(name)
            if spec.startswith("workspace:"):
                continue
            if spec.startswith("npm:"):                             # an alias: the package behind it
                found_alias = NAME_VERSION.match(spec[4:])
                if found_alias:
                    name, spec = found_alias.group(1), found_alias.group(2)
            kind = classify_url(spec) or ("git" if SHORTHAND.match(spec) and not spec.startswith("@") else None)
            if kind == "path":
                if scan.local(directory, path_of(spec)):
                    scan.add(Dep("npm", name, None, rel, line, "path", spec, kind="manifest"))
                continue
            if kind:
                scan.add(Dep("npm", name, None, rel, line, kind, spec, public=False, kind="manifest"))
                continue
            registry += 1
            exact = bool(EXACT_NPM.match(spec))
            scan.add(Dep("npm", name, spec.lstrip("v=") if exact else None, rel, line,
                         unpinned=None if exact else "manifest", spec=spec, kind="manifest"))
    scan.manifests.append(("npm", rel, os.path.dirname(rel), registry))
    return True


def pnpm_lock(scan, text, rel):
    entry_line = re.compile(r"^  (?P<key>'[^']*'|\"[^\"]*\"|\S.*?):(?:\s*\{\})?\s*$")
    current, entries, in_packages = None, [], False
    for number, raw in enumerate(text.splitlines(), 1):
        if raw and not raw[0].isspace() and not raw.startswith("#"):
            in_packages = raw.startswith("packages:")
            current = None
            continue
        if not in_packages:
            continue
        found = entry_line.match(raw) if len(raw) <= LINE_LIMIT else None
        if found:
            current = {"key": unquote(found.group("key")), "line": number, "body": []}
            entries.append(current)
        elif current is not None and raw.startswith("    "):
            current["body"].append(raw.strip())
    for entry in entries:
        key, body = entry["key"], entry["body"]
        name = version = None
        if key.startswith("/"):
            found = NAME_VERSION.match(key[1:])
            if found:
                name, version = found.groups()
            else:
                name, _, version = key[1:].rpartition("/")
        else:
            found = NAME_VERSION.match(key)
            if found:
                name, version = found.groups()
        if not name or not version:
            continue
        version = version.split("(")[0].split("_")[0] if not re.match(r"^\w+:|/", version) else version
        resolution = next((line for line in body if line.startswith("resolution:")), "")
        source, target, public = None, None, True
        if re.match(r"^[a-z+]+:|^/|://", version):
            source, target, public, version = classify_url(version) or "url", version, False, None
        elif "type: git" in resolution or "commit:" in resolution or "repo:" in resolution:
            source, public = "git", False
        elif "type: directory" in resolution or "directory:" in resolution:
            source, public = "path", False
            where = re.search(r"directory:\s*([^,}\s]+)", resolution)
            target = where.group(1) if where else resolution[:LINE_LIMIT]
            if not scan.local(os.path.dirname(os.path.join(scan.root, rel)), target):
                continue
        elif "tarball:" in resolution:
            where = re.search(r"tarball:\s*([^,}\s]+)", resolution)
            target = where.group(1) if where else None
            source, public = npm_resolved(target)
        integrity = None if source else "integrity:" in resolution
        scan.add(Dep("npm", name, version, rel, entry["line"], source, target, integrity,
                     any(line.startswith("requiresBuild: true") for line in body), public=public))
    return True


def yarn_lock(scan, text, rel):
    berry = "__metadata:" in text
    blocks, current = [], None
    for number, raw in enumerate(text.splitlines(), 1):
        if raw and not raw[0].isspace() and not raw.startswith("#") and raw.rstrip().endswith(":"):
            current = {"keys": [part.strip().strip("'\"") for part in raw.rstrip()[:-1].split(",")],
                       "line": number, "body": {}}
            blocks.append(current)
        elif current is not None and raw.startswith("  ") and not raw.startswith("   "):
            field = raw.strip()
            if berry:
                name, _, value = field.partition(":")
            else:
                name, _, value = field.partition(" ")
            current["body"][name] = unquote(value)
    for block in blocks:
        found = NAME_VERSION.match(block["keys"][0])
        if not found or found.group(1) == "__metadata":
            continue
        name, spec = found.groups()
        alias = NAME_VERSION.match(spec[4:]) if spec.startswith("npm:") else None
        if alias:                                                   # "npm:real-name@^1.0.0": the package behind it
            name = alias.group(1)
        body = block["body"]
        version, resolved = body.get("version"), body.get("resolved")
        source, target, public = None, None, True
        if berry:
            protocol = re.match(r"^(\w+):", spec)
            kind = protocol.group(1) if protocol else ""
            if kind in ("workspace", "patch", "exec"):
                continue
            if kind == "npm":
                pass
            elif kind in ("file", "link", "portal"):
                source, target, public = "path", spec, False
                if not scan.local(os.path.dirname(os.path.join(scan.root, rel)), path_of(spec)):
                    continue
            else:
                source, target, public = classify_url(spec) or "git", spec, False
            integrity = None if source else bool(body.get("checksum"))
        else:
            kind = classify_url(spec) or ("git" if SHORTHAND.match(spec) else None)
            if kind == "path":
                source, target, public = "path", spec, False
                if not scan.local(os.path.dirname(os.path.join(scan.root, rel)), path_of(spec)):
                    continue
            elif kind:
                source, target, public = kind, spec, False
            else:
                source, public = npm_resolved(resolved)
                target = resolved
            integrity = None if source else bool(body.get("integrity"))
        scan.add(Dep("npm", name, None if source in ("git", "url") else version, rel, block["line"], source, target,
                     integrity, public=public))
    return True


# --- PyPI -----------------------------------------------------------------------------------------------------------------

def requirement_dep(scan, rel, line, text, editable=False):
    """The Dep of one requirement (without options and hashes), or None."""
    directory = os.path.dirname(os.path.join(scan.root, rel))
    text = text.split(";")[0].strip() if not re.match(r"^\S+://", text) else text
    if not text:
        return None
    kind = classify_url(text)
    if kind == "path" or (editable and not kind) or (not kind and "/" in text and not re.match(r"^[\w.-]+\s*@", text)):
        target = path_of(text)
        if not scan.local(directory, target):
            return None
        return Dep("pypi", target, None, rel, line, "path", text, public=False)
    if kind:
        egg = re.search(r"[#&]egg=([\w.-]+)", text)
        name = pep503(egg.group(1)) if egg else text
        return Dep("pypi", name, None, rel, line, kind, text, public=False)
    found = REQUIREMENT.match(text)
    if not found:
        return None
    name, rest = pep503(found.group(1)), found.group(3).strip()
    if rest.startswith("@"):
        url = rest[1:].strip()
        return Dep("pypi", name, None, rel, line, classify_url(url) or "url", url, public=False)
    pin = EXACT_PIN.match(rest) if "," not in rest else None
    if pin and not pin.group(1).endswith(".*"):
        return Dep("pypi", name, pin.group(1), rel, line, spec=rest)
    return Dep("pypi", name, None, rel, line, unpinned="always", spec=rest or "(no version)")


def logical_lines(text):
    """[(first line number, text)] of a requirements file: the lines a backslash continues are one (as pip joins
    them), a joined line never longer than LOGICAL_LIMIT."""
    pending, start = "", 0
    for number, raw in enumerate(text.splitlines(), 1):
        if not pending:
            start = number
        raw = raw.rstrip()
        if raw.endswith("\\"):
            if len(pending) < LOGICAL_LIMIT:
                pending += raw[:LOGICAL_LIMIT - len(pending)][:-1] + " "
            continue
        yield start, (pending + raw[:LOGICAL_LIMIT])
        pending = ""
    if pending:
        yield start, pending


def private_url(url):
    """Is URL (an index or a registry) none of the public ones?"""
    try:
        return (urllib.parse.urlsplit(url).hostname or "") not in PYPI_HOSTS
    except ValueError:
        return True


def requirements_txt(scan, text, rel, depth=0):
    directory = os.path.dirname(os.path.join(scan.root, rel))
    deps, hashes, private = [], False, False
    for number, line in logical_lines(text):
        if len(deps) >= PACKAGES_LIMIT:
            scan.note(f"{rel}: stopped after {PACKAGES_LIMIT} requirements: the rest was not read")
            break
        line = re.sub(r"(^|\s)#.*$", "", line).strip()
        if not line:
            continue
        found = re.match(r"^(?:-r|--requirement)(?:\s+|=)?(\S+)", line)
        if found:
            include(scan, directory, found.group(1), rel, depth)
            continue
        found = re.match(r"^(?:-i|--index-url|--extra-index-url|-f|--find-links)(?:\s+|=)?(\S+)", line)
        if found:
            if private_url(found.group(1)):
                private = scan.private_pypi = True      # (pip applies an index to every file it reads)
            continue
        editable = False
        found = re.match(r"^(?:-e|--editable)(?:\s+|=)?(.*)$", line)
        if found:
            line, editable = found.group(1), True
        elif line.startswith("-"):
            continue
        has_hash = "--hash" in line
        line = re.sub(r"\s--hash(?:=|\s+)\S+", "", line).strip()
        dep = requirement_dep(scan, rel, number, line, editable)
        if dep is None:
            continue
        hashes = hashes or has_hash
        dep.integrity = True if has_hash else None
        deps.append(dep)
    for dep in deps:
        if hashes and dep.version and dep.integrity is None:
            dep.integrity = False
        dep.public = dep.public and not private
        scan.add(dep)
    return True


def include(scan, directory, name, rel, depth):
    """An included requirements file (-r NAME of REL): read when it is a file inside the project folder."""
    scan.includes += 1
    if scan.includes > INCLUDES_LIMIT:
        scan.note(f"more than {INCLUDES_LIMIT} -r lines: the rest were not followed")
        return
    try:
        path = os.path.normpath(os.path.join(directory, name))
        outside = not scan.inside(path)
    except ValueError:
        path, outside = None, True
    if outside:
        scan.note(f"{rel}: -r {printable(name)} is outside the project folder, not read")
        return
    if os.path.realpath(path) in scan.visited:
        return
    if depth >= INCLUDE_DEPTH:
        scan.note(f"{rel}: -r {printable(name)} is nested more than {INCLUDE_DEPTH} deep, not read")
        return
    if not os.path.exists(path) or os.path.islink(path):
        scan.note(f"{rel}: -r {printable(name)} is not a file here, not read")
        return
    handle(scan, path, requirements_txt, depth + 1)


def toml_load(scan, text, rel):
    try:
        data = tomllib.loads(text)
    except (ValueError, RecursionError):
        scan.note(f"{rel}: not valid TOML, not read")
        return None
    return data


def poetry_lock(scan, text, rel):
    data = toml_load(scan, text, rel)
    if data is None:
        return False
    lines = toml_headers(text)
    directory = os.path.dirname(os.path.join(scan.root, rel))
    metadata = data.get("metadata") if isinstance(data.get("metadata"), dict) else {}
    old_files = metadata.get("files") if isinstance(metadata.get("files"), dict) else {}     # (poetry before 1.0)
    for package in data.get("package", []) if isinstance(data.get("package"), list) else []:
        if not isinstance(package, dict) or not isinstance(package.get("name"), str):
            continue
        name = pep503(package["name"])
        source = package.get("source") if isinstance(package.get("source"), dict) else {}
        kind, url = source.get("type"), str(source.get("url") or "")
        found, public, target = None, True, None
        if kind in ("git", "url", "file", "directory"):
            found = {"git": "git", "url": "url"}.get(kind, "path")
            target, public = url, False
            if found == "path" and not scan.local(directory, url):
                continue
        elif kind == "legacy":
            public = False
        files = package.get("files")
        if not isinstance(files, list):
            files = old_files.get(package["name"], old_files.get(name))
        integrity = None if found else bool(isinstance(files, list) and any(
            isinstance(item, dict) and item.get("hash") for item in files))
        scan.add(Dep("pypi", name, str(package.get("version") or "") or None, rel, lines.get(package["name"]),
                     found, target, integrity, public=public))
    return True


def uv_lock(scan, text, rel):
    data = toml_load(scan, text, rel)
    if data is None:
        return False
    lines = toml_headers(text)
    directory = os.path.dirname(os.path.join(scan.root, rel))
    for package in data.get("package", []) if isinstance(data.get("package"), list) else []:
        if not isinstance(package, dict) or not isinstance(package.get("name"), str):
            continue
        name = pep503(package["name"])
        source = package.get("source") if isinstance(package.get("source"), dict) else {}
        found, target, public = None, None, True
        if "registry" in source:
            public = not private_url(str(source["registry"]))
        elif "git" in source:
            found, target, public = "git", str(source["git"]), False
        elif "url" in source:
            found, target, public = "url", str(source["url"]), False
        else:
            for key in ("editable", "directory", "path", "virtual"):
                if key in source:
                    found, target, public = "path", str(source[key]), False
            if found == "path" and not scan.local(directory, target):
                continue
        wheels = package.get("wheels") if isinstance(package.get("wheels"), list) else []
        sdist = package.get("sdist") if isinstance(package.get("sdist"), dict) else {}
        integrity = None if found else bool(sdist.get("hash") or any(
            isinstance(item, dict) and item.get("hash") for item in wheels))
        scan.add(Dep("pypi", name, str(package.get("version") or "") or None, rel, lines.get(package["name"]), found,
                     target, integrity, public=public))
    return True


def pipfile_lock(scan, text, rel):
    try:
        data = json.loads(text)
    except (ValueError, RecursionError):
        scan.note(f"{rel}: not valid JSON, not read")
        return False
    if not isinstance(data, dict):
        scan.note(f"{rel}: not a Pipfile.lock, not read")
        return False
    keys = json_key_lines(text)
    directory = os.path.dirname(os.path.join(scan.root, rel))
    for section in ("default", "develop"):
        found = data.get(section)
        for name, entry in (found.items() if isinstance(found, dict) else ()):
            if not isinstance(entry, dict) or not isinstance(name, str):
                continue
            kind, target = None, None
            for key, label in (("git", "git"), ("file", "url"), ("path", "path")):
                if isinstance(entry.get(key), str):
                    kind, target = label, entry[key]
            if kind == "url" and not target.startswith(("http://", "https://")):
                kind = "path"
            if kind == "path" and not scan.local(directory, path_of(target)):
                continue
            version = entry.get("version") if isinstance(entry.get("version"), str) else None
            version = version[2:] if version and version.startswith("==") else version
            scan.add(Dep("pypi", pep503(name), None if kind else version, rel, keys.get(name), kind, target,
                         None if kind else bool(entry.get("hashes")),
                         public=not kind and entry.get("index", "pypi") == "pypi"))
    return True


def private_sources(scan, tool):
    """What [tool.poetry] and [tool.uv] of a pyproject say about indexes other than PyPI (never asked with --online)."""
    poetry = tool.get("poetry") if isinstance(tool.get("poetry"), dict) else {}
    uv = tool.get("uv") if isinstance(tool.get("uv"), dict) else {}
    urls = []
    for found in (poetry.get("source"), uv.get("index")):
        urls += [item.get("url") for item in found if isinstance(item, dict)] if isinstance(found, list) else []
    for key in ("index-url", "extra-index-url", "find-links"):
        value = uv.get(key)
        urls += value if isinstance(value, list) else [value]
    if any(isinstance(url, str) and private_url(url) for url in urls):
        scan.private_pypi = True
    sources = uv.get("sources")
    for name in (sources if isinstance(sources, dict) else ()):
        if isinstance(name, str):
            scan.private_names.add(("pypi", pep503(name)))


def pyproject(scan, text, rel):
    data = toml_load(scan, text, rel)
    if data is None:
        return False
    lines = toml_lines(text)

    def where(needle):
        return lines.get(needle)
    tool = data.get("tool") if isinstance(data.get("tool"), dict) else {}
    private_sources(scan, tool)
    requirements = []
    project = data.get("project") if isinstance(data.get("project"), dict) else {}
    requirements += project.get("dependencies") if isinstance(project.get("dependencies"), list) else []
    for group in (project.get("optional-dependencies"), data.get("dependency-groups")):
        for value in (group.values() if isinstance(group, dict) else ()):
            requirements += value if isinstance(value, list) else []
    registry = 0
    for text_req in requirements[:PACKAGES_LIMIT]:
        if not isinstance(text_req, str):
            continue
        dep = requirement_dep(scan, rel, where(text_req), text_req)
        if dep is None:
            continue
        dep.kind = "manifest"
        if dep.unpinned:
            dep.unpinned = "manifest"
        if dep.source is None:
            registry += 1
        scan.add(dep)
    poetry = tool.get("poetry")
    if isinstance(poetry, dict):
        tables = [poetry.get("dependencies"), poetry.get("dev-dependencies")]
        for group in (poetry.get("group") or {}).values() if isinstance(poetry.get("group"), dict) else ():
            tables.append(group.get("dependencies") if isinstance(group, dict) else None)
        for table in tables:
            for name, spec in (table.items() if isinstance(table, dict) else ()):
                if name == "python" or not isinstance(name, str):
                    continue
                version = spec if isinstance(spec, str) else spec.get("version") if isinstance(spec, dict) else None
                line = where(name)
                if isinstance(spec, dict) and spec.get("source"):         # from a source of the project, not PyPI
                    scan.private_names.add(("pypi", pep503(name)))
                if isinstance(spec, dict) and any(key in spec for key in ("git", "url", "path")):
                    kind = "git" if "git" in spec else "url" if "url" in spec else "path"
                    target = str(spec.get(kind))
                    if kind != "path" or scan.local(os.path.dirname(os.path.join(scan.root, rel)), target):
                        scan.add(Dep("pypi", pep503(name), None, rel, line, kind, target, public=False,
                                     kind="manifest"))
                    continue
                registry += 1
                exact = re.match(r"^=*\s*(\d[\w.+-]*)$", str(version or ""))
                scan.add(Dep("pypi", pep503(name), exact.group(1) if exact else None, rel, line,
                             unpinned=None if exact else "manifest", spec=str(version or "*"), kind="manifest"))
    scan.manifests.append(("pypi", rel, os.path.dirname(rel), registry))
    return True


# --- crates and Go ---------------------------------------------------------------------------------------------------------

def cargo_lock(scan, text, rel):
    packages, current, checksums, metadata = [], None, set(), False
    for number, raw in enumerate(text.splitlines(), 1):
        raw = raw[:LINE_LIMIT]
        if raw.startswith("[[package]]"):
            current, metadata = {"line": number}, False
            packages.append(current)
        elif raw.startswith("["):
            current, metadata = None, raw.strip() == "[metadata]"
        elif metadata:                                  # (lockfile version 1: the checksums are here)
            found = CARGO_CHECKSUM.match(raw)
            if found:
                checksums.add(found.groups())
        elif current is not None:
            found = re.match(r'^(name|version|source|checksum)\s*=\s*"([^"]*)"', raw)
            if found:
                current[found.group(1)] = found.group(2)
    for package in packages:
        name, source = package.get("name"), package.get("source")
        if not name or not source:                      # a workspace member or a path dependency: no source
            continue
        if source.startswith("git+"):
            scan.add(Dep("crates", name, package.get("version"), rel, package["line"], "git", source, public=False))
        else:
            scan.add(Dep("crates", name, package.get("version"), rel, package["line"], None, None,
                         bool(package.get("checksum")) or (name, package.get("version")) in checksums,
                         public=source in PUBLIC_CARGO))
    return True


def go_sums(scan, path):
    """{(module, version)} the go.sum at PATH holds a checksum of (the code, not only the go.mod), or None."""
    text = scan.read(path)
    if text is None:
        return None
    scan.files.add(scan.rel(path))
    sums = set()
    for line in text.splitlines():
        fields = line.split()
        if len(fields) == 3 and not fields[1].endswith("/go.mod"):
            sums.add((fields[0], fields[1]))
    return sums


def go_mod(scan, text, rel):
    directory = os.path.dirname(os.path.join(scan.root, rel))
    requires, replaced, block = [], {}, None
    for number, raw in enumerate(text.splitlines(), 1):
        fields = raw[:LINE_LIMIT].split("//")[0].split()
        if not fields:
            continue
        if block:
            if fields[0] == ")":
                block = None
                continue
            directive = block
        else:
            directive, fields = fields[0], fields[1:]
            if directive not in ("require", "replace"):
                continue
            if fields[:1] == ["("]:
                block = directive
                continue
        if directive == "require" and len(fields) >= 2:
            requires.append((fields[0], fields[1], number))
        elif directive == "replace" and "=>" in fields and fields.index("=>") + 1 < len(fields):
            arrow = fields.index("=>")
            replaced[fields[0]] = (fields[arrow + 1], number, fields[arrow + 2] if arrow + 2 < len(fields) else None)
    sum_path = os.path.join(directory, "go.sum")
    sums = go_sums(scan, sum_path) if os.path.exists(sum_path) else None
    for name, version, number in requires:
        target, at, target_version = replaced.get(name, (None, 0, None))
        if target and target.startswith(("./", "../", "/")):
            if scan.local(directory, target):
                scan.add(Dep("go", name, version, rel, at, "path", f"=> {target}", public=False))
            continue
        if target and target_version:                   # replaced by another module: that one is what is built
            scan.add(Dep("go", target, target_version, rel, at, None, None,
                         None if sums is None else (target, target_version) in sums,
                         public="." in target.split("/")[0]))
            continue
        scan.add(Dep("go", name, version, rel, number, None, None, None if sums is None else (name, version) in sums,
                     public="." in name.split("/")[0]))
    if requires and sums is None:
        scan.direct.append({"severity": "note", "kind": "no-integrity", "ecosystem": "go", "package": "",
                            "version": None, "file": rel, "line": None,
                            "why": f"no go.sum beside go.mod: the {len(requires)} modules have no checksum to verify "
                                   "a download against",
                            "fix": "go mod tidy, and commit go.sum"})
    return True


def go_sum(scan, text, rel):
    directory = os.path.dirname(os.path.join(scan.root, rel))
    if os.path.exists(os.path.join(directory, "go.mod")):
        return True                                     # go.mod names the modules; this file only checks them
    seen = set()
    for number, line in enumerate(text.splitlines(), 1):
        fields = line.split()
        if len(fields) == 3 and not fields[1].endswith("/go.mod") and (fields[0], fields[1]) not in seen:
            seen.add((fields[0], fields[1]))
            scan.add(Dep("go", fields[0], fields[1], rel, number, None, None, True,
                         public="." in fields[0].split("/")[0]))
    return True


# --- GitHub Actions --------------------------------------------------------------------------------------------------------

def pipes_to_shell(line):
    """Does LINE pipe a download into a shell (curl ... | sh, wget ... | sudo bash) or run one from a process
    substitution (sh <(curl ...))?"""
    if SHELL_FROM_DOWNLOAD.search(line):
        return True
    parts = line.split("|")
    return any(SHELL_AFTER_PIPE.match(parts[i]) and DOWNLOADER.search(parts[i - 1]) for i in range(1, len(parts)))


def checks_out_head(line):
    """Does LINE check out the code of the pull request (ref: or repository: of its head, gh pr checkout, git checkout
    of its commit)?"""
    if GH_CHECKOUT.search(line):
        return True
    for key in (REF_KEY, GIT_FETCH):
        found = key.search(line)
        if found and PR_HEAD.search(line, found.end()):
            return True
    return False


def workflow(scan, text, rel):
    lines = text.splitlines()
    if any(len(line) > LINE_LIMIT for line in lines):
        scan.note(f"{rel}: a line longer than {LINE_LIMIT} characters was read only up to there")
    live = [(number, line[:LINE_LIMIT]) for number, line in enumerate(lines, 1) if not line.lstrip().startswith("#")]
    target = any(TRIGGER.search(COMMENT.sub("", line)) for _, line in live)

    def say(severity, kind, package, version, number, why, fix):
        scan.direct.append({"severity": severity, "kind": kind, "ecosystem": "github-actions", "package": package,
                            "version": version, "file": rel, "line": number, "why": why, "fix": fix})
    for number, line in live:
        found = USES.match(line)
        if found:
            used = found.group(2)
            if used.startswith(("./", "../")):
                continue
            scan.counted.setdefault("github-actions", set()).add((used, None))
            if used.startswith("docker://"):
                pinned, ref = "@sha256:" in used, used.rsplit(":", 1)[-1]
            else:
                ref = used.rsplit("@", 1)[1] if "@" in used else ""
                pinned = bool(FULL_SHA.match(ref))
            if not pinned:
                say("warn", "ci-unpinned", used, ref or None, number,
                    "the action is not pinned to a full commit SHA (or an image digest): whoever controls the tag "
                    "or branch can change what runs here, with this workflow's secrets",
                    "pin it to the commit of a release you reviewed (owner/repo@40-hex-sha  # v1.2.3); Dependabot "
                    "or Renovate keeps the pins current")
        if pipes_to_shell(line):
            say("warn", "ci-pipe-to-shell", "", None, number,
                "a download is piped into a shell: what runs is whatever the server sends at that moment",
                "download to a file, verify its checksum or signature, then run it; or use a pinned action")
        if target and checks_out_head(line):
            say("block", "ci-pr-target-checkout", "", None, number,
                "pull_request_target runs with the repository's secrets and write token, and this step checks out "
                "the pull request's own code: anyone who opens a pull request can run code with them",
                "use pull_request for code of a pull request; or keep pull_request_target for labels and comments "
                "only and never check out or run the head")
        if WRITE_ALL.match(line):
            say("note", "ci-write-all", "", None, number,
                "permissions: write-all gives every job's token write access to the whole repository",
                "name only the permissions each job needs (permissions: contents: read ...)")
    return True


# --- the walk ---------------------------------------------------------------------------------------------------------------

def npmrc(scan, text, rel):
    """Which registries .npmrc names (the file may hold tokens: nothing of it is kept but which names are private)."""
    for raw in text.splitlines():
        found = NPMRC_REGISTRY.match(raw[:LINE_LIMIT])
        if found and (urllib.parse.urlsplit(found.group(2)).hostname or "") not in PUBLIC_NPM:
            if found.group(1):
                scan.private_scopes.add(found.group(1)[:-1].lower())
            else:
                scan.private_npm = True
    return True


def yarnrc(scan, text, rel):
    """The same for .yarnrc.yml: a registry of its own for any scope makes every npm name private (to be safe)."""
    for raw in text.splitlines():
        found = YARNRC_REGISTRY.match(raw[:LINE_LIMIT])
        if found and (urllib.parse.urlsplit(found.group(1)).hostname or "") not in PUBLIC_NPM:
            scan.private_npm = True
    return True


HANDLERS = {".npmrc": npmrc, ".yarnrc.yml": yarnrc, "package-lock.json": npm_lock_json, "npm-shrinkwrap.json": npm_lock_json, "pnpm-lock.yaml": pnpm_lock,
            "yarn.lock": yarn_lock, "package.json": npm_manifest, "poetry.lock": poetry_lock, "uv.lock": uv_lock,
            "Pipfile.lock": pipfile_lock, "pyproject.toml": pyproject, "Cargo.lock": cargo_lock, "go.mod": go_mod,
            "go.sum": go_sum}
NEEDS_TOML = (poetry_lock, uv_lock, pyproject)


def handler_for(path):
    name = os.path.basename(path)
    parent = os.path.basename(os.path.dirname(path))
    if name in HANDLERS:
        return HANDLERS[name]
    if name.lower().endswith(".txt") and (re.match(r"^requirements.*\.txt$", name, re.I) or parent == "requirements"):
        return requirements_txt
    if name.lower().endswith((".yml", ".yaml")) and parent == "workflows" and \
            os.path.basename(os.path.dirname(os.path.dirname(path))) == ".github":
        return workflow
    return None


def handle(scan, path, handler, *args):
    """Read PATH and give it to HANDLER; the file is listed when it was read and made sense."""
    real = os.path.realpath(path)
    if real in scan.visited:
        return
    scan.visited.add(real)
    if handler in NEEDS_TOML and tomllib is None:
        scan.skipped_toml.append(scan.rel(path))
        return
    text = scan.read(path)
    if text is None:
        return
    try:
        read = handler(scan, text, scan.rel(path), *args)
    except Exception as exc:      # a hostile file is a note: the others are still read
        scan.note(f"{scan.rel(path)}: not read ({type(exc).__name__})")
        return
    if read:
        scan.files.add(scan.rel(path))


def discover(scan):
    """The files to read: [(path, handler)] in a fixed order, from a walk that skips SKIP_DIRS and links, looks at
    ENTRIES_LIMIT entries and DIRS_LIMIT folders at most and finds FILES_LIMIT files at most. ValueError when the
    folder itself cannot be read."""
    found, entries, folders = [], 0, 0
    stack = [(str(scan.root), 0)]
    while stack:
        top, depth = stack.pop()
        folders += 1
        if folders > DIRS_LIMIT:
            scan.note(f"stopped after {DIRS_LIMIT} folders: the rest was not looked into")
            break
        names, dirs = [], []
        try:
            with os.scandir(top) as listing:
                for entry in listing:
                    entries += 1
                    if entries > ENTRIES_LIMIT:
                        break
                    try:
                        if entry.is_symlink():
                            continue
                        if entry.is_dir(follow_symlinks=False):
                            if entry.name not in SKIP_DIRS:
                                dirs.append(entry.name)
                        elif entry.is_file(follow_symlinks=False):
                            names.append(entry.name)
                    except OSError:
                        continue
        except OSError as exc:
            if depth == 0:
                raise ValueError(f"{printable(scan.root)}: cannot be read ({printable(exc.strerror or exc)})")
            scan.note(f"{scan.rel(top)}: not looked into ({printable(exc.strerror or exc)})")
            continue
        if entries > ENTRIES_LIMIT:
            scan.note(f"stopped after {ENTRIES_LIMIT} entries: the rest of the folder was not looked into")
            stack = []
        elif depth < DEPTH_LIMIT:
            stack.extend((os.path.join(top, name), depth + 1) for name in sorted(dirs, reverse=True))
        here = scan.rel(top)
        here = "" if here == "." else here
        for name in sorted(names):
            path = os.path.join(top, name)
            handler = handler_for(path)
            if handler is None:
                continue
            if len(found) < FILES_LIMIT:
                found.append((path, handler))
            elif not scan.stopped:
                scan.stopped = True
                scan.note(f"stopped after {FILES_LIMIT} files: the rest of the folder was not read")
            if name in NPM_LOCKS:
                scan.locks["npm"].add(here)
            if name in PYPI_LOCKS:
                scan.locks["pypi"].add(here)
    return found


def covered(scan, ecosystem, directory):
    """Does a lockfile of ECOSYSTEM in DIRECTORY, or a folder above it inside the project, pin its dependencies?"""
    key = (ecosystem, directory)
    if key not in scan.covers:
        scan.covers[key] = any(lock == "" or directory == lock or directory.startswith(lock + "/")
                               for lock in scan.locks[ecosystem])
    return scan.covers[key]


# --- findings ---------------------------------------------------------------------------------------------------------------

def finding(severity, kind, dep, why, fix, **more):
    return {"severity": severity, "kind": kind, "ecosystem": dep.ecosystem, "package": dep.name,
            "version": dep.version, "file": dep.file, "line": dep.line, "why": why, "fix": fix, **more}


SOURCE_WORDS = {"git": "a git URL", "url": "a tarball URL", "path": "a path outside the project folder"}


def dep_findings(scan, deps, lookup):
    out = []
    for dep in deps:
        directory = os.path.dirname(dep.file)
        by_lock = dep.kind == "manifest" and dep.ecosystem in scan.locks and covered(scan, dep.ecosystem, directory)
        label = f"{dep.name}@{dep.version}" if dep.version else dep.name
        if dep.source:
            out.append(finding(
                "warn", "url-source", dep,
                f"{label} comes from {SOURCE_WORDS[dep.source]} ({printable(shown_url(dep.target))}), not from the registry: "
                "no release with a checksum the registry vouches for, and the code is whatever is there at install "
                "time", "depend on a registry release, or pin a full commit hash and review that code"))
        elif dep.name and lookup is not None and not by_lock:
            advisories = lookup(dep.ecosystem, dep.name, dep.version)
            if advisories:
                # (an advisory of osv.dev with its address; an entry of Datadog's dataset by that name)
                named = ", ".join(module("packages").advisory_text(a) for a in advisories[:5])
                out.append(finding(
                    "block", "malicious", dep,
                    f"{dep.name}@{dep.version if dep.version else '(every version)'} is on the list of known "
                    f"malicious packages: {named}",
                    "remove it and rebuild from a clean lockfile; if it was installed anywhere, treat the secrets "
                    "that machine could reach as exposed and rotate them"))
        if dep.unpinned and not by_lock:
            how = "a requirements line without ==" if dep.unpinned == "always" else "a range, and no lockfile pins it"
            out.append(finding(
                "warn", "unpinned", dep, f"{dep.name} {dep.spec or ''}".strip() + f" is {how}: the next install may "
                "take a different, newer release",
                "pin it with == (ideally with --hash: uv pip compile --generate-hashes) or commit a lockfile"
                if dep.ecosystem == "pypi" else "commit a lockfile (npm install --package-lock-only) and install "
                "with npm ci"))
        if dep.install:
            out.append(finding("note", "install-script", dep,
                               f"{label} runs a script when it is installed (preinstall, install or postinstall): "
                               "code of the package runs on the installing machine before anything is reviewed",
                               "install with --ignore-scripts and allow scripts per package that needs them"))
        if dep.integrity is False:
            out.append(finding("note", "no-integrity", dep,
                               f"{label} has no checksum in the lockfile: a download is not verified against one",
                               "regenerate the lockfile with a current tool so every entry carries its checksum"))
    for manifest in scan.manifests:
        ecosystem, rel, directory, count = manifest
        if count and not covered(scan, ecosystem, directory):
            out.append({"severity": "note", "kind": "no-lockfile", "ecosystem": ecosystem, "package": "",
                        "version": None, "file": rel, "line": None,
                        "why": f"{rel} lists {count} dependencies and no lockfile pins them: every install may "
                               "resolve other releases",
                        "fix": "npm install --package-lock-only (commit package-lock.json)" if ecosystem == "npm"
                        else "uv lock or poetry lock (commit the lockfile)"})
    return out


def offline_findings(status):
    why = fix = None
    if not status.get("present"):
        why = "no copy of the known malicious packages on this machine: nothing was looked up; " + \
            module("packages").no_copy_hint(status)
    elif status.get("problem"):
        why = f"the copy of the known malicious packages is damaged ({printable(status['problem'])})"
    elif status.get("stale"):
        why = (f"the copy of the known malicious packages is {status.get('age_days')} days old: newer malware is "
               "missing from it")
    if why is None:
        return []
    return [{"severity": "note", "kind": "offline-copy", "ecosystem": "", "package": "", "version": None,
             "file": "", "line": None, "why": why, "fix": "sandbox-ai packages update"}]


# --- --online -----------------------------------------------------------------------------------------------------------------

def release_age(ecosystem, answer, version):
    """The seconds since epoch of the release of VERSION in a registry's ANSWER, or None."""
    textout = module("textout")
    try:
        if ecosystem == "npm":
            return textout.utc_seconds(answer["time"][version])
        if ecosystem == "pypi":
            times = [textout.utc_seconds(item.get("upload_time_iso_8601")) for item in answer["urls"]]
            times = [t for t in times if t is not None]
            return min(times) if times else None
        if ecosystem == "crates":
            return textout.utc_seconds(answer["version"]["created_at"])
        return textout.utc_seconds(answer["Time"])
    except (KeyError, TypeError, AttributeError):
        return None


def registry_url(dep):
    quote = urllib.parse.quote
    if dep.ecosystem == "npm":
        return f"https://registry.npmjs.org/{quote(dep.name, safe='@')}"
    if dep.ecosystem == "pypi":
        return f"https://pypi.org/pypi/{quote(dep.name)}/{quote(dep.version, safe='')}/json"
    if dep.ecosystem == "crates":
        return f"https://crates.io/api/v1/crates/{quote(dep.name)}/{quote(dep.version, safe='')}"
    escaped = re.sub(r"[A-Z]", lambda found: "!" + found.group().lower(), dep.name)
    return f"https://proxy.golang.org/{quote(escaped, safe='/!@.')}/@v/{quote(dep.version, safe='')}.info"


def osv_version(dep):
    return dep.version[1:] if dep.ecosystem == "go" and dep.version.startswith("v") else dep.version


def is_private(scan, dep):
    """Does something in the project say DEP comes from a registry or index of its own?"""
    if not dep.public:
        return True
    if dep.ecosystem == "pypi":
        return scan.private_pypi or ("pypi", dep.name) in scan.private_names
    if dep.ecosystem == "npm":
        return scan.private_npm or dep.name.split("/")[0].lower() in scan.private_scopes
    return False


def sendable(dep):
    """Is the name and version of DEP what a registry has: short, plain characters, no path in them?"""
    return bool(SENDABLE_NAME.match(dep.name) and SENDABLE_VERSION.match(dep.version) and
                ".." not in dep.name.split("/") and "//" not in dep.name)


def online_candidates(scan):
    """The registry packages that may be asked about, once each, and how many were left out as private."""
    seen, found, private = set(), [], 0
    for dep in scan.deps:
        if dep.ecosystem not in OSV_ECOSYSTEMS or dep.source or not dep.version:
            continue
        key = (dep.ecosystem, dep.name, dep.version)
        if key in seen:
            continue
        seen.add(key)
        if is_private(scan, dep) or not sendable(dep):
            private += 1
        else:
            found.append(dep)
    return found, private


def online_checks(scan, candidates, fetcher, now, min_age_days, notice):
    """The findings --online adds. NOTICE(count, hosts) is called once, before the first request."""
    out, hosts = [], sorted({HOSTS[d.ecosystem] for d in candidates})
    notice(len(candidates), ["api.osv.dev"] + hosts)
    deadline = time.time() + ONLINE_DEADLINE
    by_key = {}
    for dep in candidates:
        by_key.setdefault((dep.ecosystem, dep.name, dep.version), []).append(dep)
    queries = candidates[:OSV_LIMIT]
    if len(candidates) > OSV_LIMIT:
        scan.note(f"--online asked OSV about {OSV_LIMIT} of {len(candidates)} packages")
    found = {}
    try:
        for start in range(0, len(queries), OSV_BATCH):
            if time.time() > deadline:
                scan.note(f"--online stopped asking osv.dev after {ONLINE_DEADLINE} seconds")
                break
            batch = queries[start:start + OSV_BATCH]
            answer = fetcher(OSV_QUERY, {"queries": [{"package": {"name": d.name, "ecosystem": OSV_ECOSYSTEMS[
                d.ecosystem]}, "version": osv_version(d)} for d in batch]})
            for dep, result in zip(batch, answer.get("results", [])):
                ids = [v["id"] for v in (result or {}).get("vulns", []) if isinstance(v, dict) and
                       isinstance(v.get("id"), str)]
                if ids:
                    found[(dep.ecosystem, dep.name, dep.version)] = ids
    except (OSError, ValueError, KeyError, AttributeError, TypeError) as exc:
        scan.note(f"osv.dev was not reached ({printable(exc)}): known vulnerabilities were not checked")
    details = {}
    for ident in sorted({i for ids in found.values() for i in ids if not i.startswith("MAL-")})[:OSV_DETAIL_LIMIT]:
        if time.time() > deadline:
            break
        try:
            details[ident] = fetcher(OSV_VULN + urllib.parse.quote(ident))
        except (OSError, ValueError):
            pass
    for key, ids in found.items():
        dep = by_key[key][0]
        for ident in ids:
            link = f"https://osv.dev/vulnerability/{urllib.parse.quote(ident)}"
            if ident.startswith("MAL-"):
                out.append(finding("block", "malicious", dep, f"OSV lists {dep.name}@{dep.version} as malicious: "
                                   f"{ident} ({link})", "remove it and rebuild from a clean lockfile; rotate the "
                                   "secrets the installing machine could reach"))
                continue
            detail = details.get(ident) if isinstance(details.get(ident), dict) else {}
            specific = detail.get("database_specific") if isinstance(detail.get("database_specific"), dict) else {}
            level = str(specific.get("severity") or "").upper()
            summary = printable(detail.get("summary") or "", 160)
            out.append(finding("block" if level == "CRITICAL" else "warn", "vulnerable", dep,
                               f"{ident}{' (' + level.lower() + ')' if level else ''}"
                               f"{': ' + summary if summary else ''} - {link}",
                               "update to a release that fixes it (the advisory names it)"))
    if len(candidates) > REGISTRY_LIMIT:
        scan.note(f"--online asked the registries about {REGISTRY_LIMIT} of {len(candidates)} packages")
    cache, failed, last = {}, 0, ""
    for dep in candidates[:REGISTRY_LIMIT]:
        if time.time() > deadline:
            scan.note(f"--online stopped asking the registries after {ONLINE_DEADLINE} seconds")
            break
        url = registry_url(dep)
        try:
            if url not in cache:
                cache[url] = fetcher(url)
            released = release_age(dep.ecosystem, cache[url], dep.version)
        except NotFound:
            out.append(finding("warn", "new", dep,
                               f"the registry does not know {dep.name}" + ("" if dep.ecosystem == "npm" else
                                                                          f"@{dep.version}") +
                               ": a mistyped or removed name, or a private one an attacker can register "
                               "(dependency confusion)", "check the name; scope or pin private packages to their "
                               "own registry"))
            continue
        except (OSError, ValueError) as exc:
            failed, last = failed + 1, printable(exc)
            continue
        if released is not None and min_age_days:
            days = max(0, int((now - released) // 86400))
            if days < min_age_days:
                out.append(finding(
                    "warn", "young", dep, f"{dep.name}@{dep.version} was released "
                    f"{'less than a day' if days == 0 else f'{days} days'} ago, younger than the {min_age_days} "
                    "days the package guard waits: a takeover or a bad release is mostly found within days",
                    "stay on the previous release for now, or allow it on purpose (sandbox-ai packages allow)"))
    if failed:
        scan.note(f"{failed} registry requests failed (last: {last}): those packages were not checked for their age")
    return out


NOTICE = ("--online: package names and versions of {count} packages go to {hosts}. Nothing else of the project is "
          "sent; packages from private registries, git URLs and paths never are.")


# --- the check -----------------------------------------------------------------------------------------------------------------

TEXT_LIMITS = {"package": 300, "version": 200, "file": 1000, "why": 1500, "fix": 600}


def check(directory, online=False, lookup=None, fetcher=None, status=None, now=None, min_age_days=None, copy=None,
          notice=None):
    """The report of DIRECTORY (see the module's docstring for its form). LOOKUP(ecosystem, name, version) and
    STATUS (the offline copy's state) default to the copy here (COPY: its folder); FETCHER(url, body) is what --online
    asks with (default: fetch_json). ValueError when DIRECTORY is not a folder."""
    root = Path(directory)
    if not root.is_dir():
        raise ValueError(f"{printable(directory)}: not a folder")
    root = Path(os.path.abspath(root))
    scan = Scan(root)
    lookup = lookup if lookup is not None else default_lookup(copy)
    status = status if status is not None else offline_status(copy)
    for path, handler in discover(scan):
        handle(scan, path, handler)
    if scan.skipped_toml:
        scan.note("tomllib is not available (Python before 3.11): skipped " + ", ".join(sorted(scan.skipped_toml)))
    findings = dep_findings(scan, scan.deps, lookup) + scan.direct + offline_findings(status)
    if online:
        candidates, private = online_candidates(scan)
        if private:
            scan.note(f"{private} packages from a private registry or index, or with a name or version no registry "
                      "uses, were not sent (--online)")
        if candidates:
            fetcher = fetcher or fetch_json
            findings += online_checks(scan, candidates, fetcher, time.time() if now is None else now,
                                      default_min_age_days() if min_age_days is None else min_age_days,
                                      notice or (lambda count, hosts: None))
    unique, seen = [], set()
    for item in findings:
        key = (item["kind"], item["ecosystem"], item["package"], item["version"], item["file"], item["line"],
               item["why"][:80])
        if key not in seen:
            seen.add(key)
            unique.append(item)
    unique.sort(key=lambda f: (SEVERITIES.index(f["severity"]), f["kind"], f["file"], f["line"] or 0, f["package"]))
    summary = {severity: sum(1 for f in unique if f["severity"] == severity) for severity in SEVERITIES}
    listed = unique[:FINDINGS_LIMIT]
    if len(unique) > len(listed):
        scan.note(f"{len(unique) - len(listed)} more findings are counted but not listed (the first {FINDINGS_LIMIT} "
                  "by severity are)")
    keys = ("id", "severity", "kind", "ecosystem", "package", "version", "file", "line", "why", "fix")
    listed = [dict(zip(keys, [f"SC{number:03d}"] + [f[key] for key in keys[1:]])) for number, f in
              enumerate(listed, 1)]
    for item in listed:                  # (what files and registries said is text, never markup: JSON readers too)
        for key, limit in TEXT_LIMITS.items():
            if item[key] is not None:
                item[key] = clean(item[key], limit)
    return {"version": FORMAT, "directory": clean(root.resolve(), 4096), "checked": stamp(), "online": bool(online),
            "files": [clean(name, 1000) for name in sorted(scan.files)],
            "packages": {eco: len(scan.counted[eco]) for eco in ECOSYSTEM_ORDER if scan.counted.get(eco)},
            "findings": listed, "summary": summary, "notes": [clean(note, 1000) for note in scan.notes]}


# --- output ---------------------------------------------------------------------------------------------------------------------

def render(report, out=print, colour=None):
    """The report as text: findings by severity, the notes, one summary line."""
    textout = module("textout")
    colour = textout.colour_enabled() if colour is None else colour
    textout.section(f"supply chain of {printable(textout.home_short(report['directory']), 400)}", out, colour,
                    "online" if report["online"] else "offline")
    counts = ", ".join(f"{eco} {n}" for eco, n in report["packages"].items())
    out(f"  read {len(report['files'])} files" + (f" ({counts})" if counts else ""))
    if not report["files"]:
        out("  no dependency files found (package-lock.json, yarn.lock, pnpm-lock.yaml, requirements*.txt, "
            "poetry.lock, uv.lock, Pipfile.lock, Cargo.lock, go.mod, .github/workflows ...)")
    colours = {"block": "bad", "warn": "warn", "note": "muted"}
    for severity in SEVERITIES:
        items = [f for f in report["findings"] if f["severity"] == severity]
        if not items:
            continue
        shown = items if severity != "note" else items[:TEXT_NOTES_LIMIT]
        out("")
        out(textout.style(f"{severity.upper()} ({len(items)})", colours[severity], colour))
        room = max(40, textout.width() - 9)
        for f in shown:
            where = f["file"] + (f":{f['line']}" if f["line"] else "")
            package = f["package"] + (f"@{f['version']}" if f["version"] and not
                                      f["package"].endswith((f"@{f['version']}", f":{f['version']}")) else "")  # (an action: its ref)
            out(f"  {textout.style(f['id'], 'bold', colour)}  {f['kind']}" + (f"  {printable(package, 120)}" if package
                                                                              else ""))
            if where:
                out("         " + textout.shortened(printable(where, 400), room, left=True))
            for line in textout.wrap(printable(f["why"], 700), room):
                out("         " + line)
            for number, line in enumerate(textout.wrap(printable(f["fix"], 400), room - 5)):
                out("         " + ("fix: " if number == 0 else "     ") + line)
        if len(shown) < len(items):
            out(f"  ... {len(items) - len(shown)} more notes (--json lists all)")
    if report["notes"]:
        out("")
        for note in report["notes"]:
            out(f"  note: {printable(note, 600)}")
    out("")
    if not report["findings"]:
        out("  no findings")
    summary = report["summary"]
    out(f"supply-chain: {summary['block']} block, {summary['warn']} warn, {summary['note']} note in "
        f"{len(report['files'])} files, {sum(report['packages'].values())} packages")


def failing(report, fail_on):
    if fail_on == "never":
        return False
    wanted = SEVERITIES[:SEVERITIES.index(fail_on) + 1]
    return any(report["summary"][severity] for severity in wanted)


def parser():
    p = argparse.ArgumentParser(prog="sandbox-ai supply-chain", description=__doc__.split("\n\n")[0],
                                epilog="Offline unless --online: then package names and versions go to osv.dev and "
                                       "the registries, said before anything is sent. Exit status: 1 for a finding "
                                       "at or above --fail-on, 2 for a usage error.")
    sub = p.add_subparsers(dest="command")
    checked = sub.add_parser("check", help="Read a project's dependency files and report what looks wrong",
                             description="Read the project's dependency files (never run them) and report known "
                                         "malicious versions, sources outside the registry, unpinned dependencies, "
                                         "install scripts, missing checksums and risky GitHub Actions workflows.")
    checked.add_argument("dir", nargs="?", default=".", metavar="DIR", help="The project (default: this folder)")
    checked.add_argument("--json", action="store_true", help="As JSON")
    checked.add_argument("--online", action="store_true",
                         help="Also ask osv.dev for known vulnerabilities and the registries for release dates "
                              "(young versions, unknown names); sends package names and versions, said first")
    checked.add_argument("--fail-on", choices=FAIL_ON, default="block", metavar="{block,warn,never}",
                         help="Exit 1 when a finding of this severity or worse exists (default: block)")
    return p


def main(argv=None, out=print, fetcher=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    p = parser()
    if not argv:
        p.print_help(sys.stderr)
        return 2
    a = p.parse_args(argv)
    if a.command != "check":
        p.print_help(sys.stderr)
        return 2

    def notice(count, hosts):
        text = NOTICE.format(count=count, hosts=", ".join(hosts))
        if a.json:
            print(f"supply-chain: {text}", file=sys.stderr)
        else:
            out(f"supply-chain: {text}")
    try:
        report = check(a.dir, online=a.online, fetcher=fetcher, notice=notice)
    except ValueError as exc:
        print(f"sandbox-ai supply-chain: {printable(exc, 1000)}", file=sys.stderr)
        return 2
    if a.json:
        out(json.dumps(report, indent=2))
    else:
        render(report, out)
    return 1 if failing(report, a.fail_on) else 0


if __name__ == "__main__":
    sys.exit(main())
