#!/usr/bin/env python3
"""Release sandbox-ai X.Y.Z to Gitea and GitHub with every file, in one command that can be run again to continue.

  scripts/release.py X.Y.Z                  run (or continue) the release: every stage checks the real world first
                                            and skips what is done
  scripts/release.py X.Y.Z --status         only report, change nothing (also audits a release published before)
  scripts/release.py X.Y.Z --dry-run        the plan: what is done, what would run
  scripts/release.py X.Y.Z --retag          after a red CI and the fixes merged on main: the tag moved to main (local,
                                            Gitea), a new snapshot of it on GitHub's main (refused once PyPI has X.Y.Z)
  scripts/release.py X.Y.Z --ci-from-main   X.Y.Z on PyPI, its tag's ci.yml red: a green ci.yml of a snapshot of main
                                            stands in for it (the tag stays; the files are its release.yml's)
  ... --from-branch work/X.Y.Z              the work branch merged into main (default work/X.Y.Z)
  ... --any-day                             publish on GitHub on a weekday too (the rule: Saturday and Sunday)
  scripts/release.py X.Y.Z --gitea-only     Gitea any day: up to the Gitea push, then the files built here (all but
                                            the AppImages and disk images, which only GitHub's CI builds), signed,
                                            as a partial Gitea release, checked; the weekend run completes it
  ... --config FILE                         default $SANDBOX_AI_RELEASE_CONFIG, else ~/.config/sandbox-ai/release.json

The stages, in order (RELEASING.md): prepare (bump, commit "Release X.Y.Z", gen_skills --check, pin_age --check, the
release note),
merge (into main), tag (annotated vX.Y.Z), gitea-push (main and the tag), github-push (a snapshot commit of the tag's
tree on top of GitHub's main - never the private history - privacy-checked, as GitHub's main only), ci (ci.yml of the
snapshot green, only then the snapshot as GitHub's tag - it starts release.yml, which publishes to PyPI - and
release.yml of it green), artifacts (CI's files, the videos, SHA256SUMS and its signature, release_check --dir),
github-draft, github-osv, github-publish, gitea-osv, gitea-release, pypi, verify (release_check of both sources and
the table). The scripts it runs are the checkout's own: make_dist.py, release_check.py, release_notes.py,
publish_release.py, publish_osv.py, bump_version.py, gen_skills.py, pin_age.py.

Machine-specific values (token file, Gitea credentials file, signing key, videos, identity, URLs) come from the config
file (JSON) or SANDBOX_AI_RELEASE_<KEY> variables, never from the repository. Secrets are read into the child
processes' environment only, never printed (anything shaped like a token is masked in all output).
Exit status: 0 complete; 1 failed (the missing piece is named); 2 refused (a guardrail); 3 waiting (GitHub on a
weekday, or a --gitea-only run done: what is done and what is left are named); 130 interrupted. Python 3.9+, standard library and the gh command.
"""
import argparse
import base64
import collections
import datetime
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import secrets
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
VERSION = re.compile(r"(\d+)\.(\d+)\.(\d+)")
WEEKEND = (5, 6)  # Saturday, Sunday
BAD_CONCLUSIONS = ("failure", "timed_out", "cancelled", "action_required", "startup_failure", "stale")
SECRET_ENV = ("GH_TOKEN", "GITHUB_TOKEN", "GH_ENTERPRISE_TOKEN", "GITHUB_ENTERPRISE_TOKEN", "SANDBOX_AI_TOKEN")
VERSION_FILES = ("sandbox/agent_sandbox.py", "projects/sandbox-ai-app/sandbox_ai_app/__init__.py")
OSV_TAG, OSV_FILES = "osv-malicious", ("osv-malicious.json", "osv-malicious.json.sig")

DEFAULT_CONFIG = Path("~/.config/sandbox-ai/release.json")
DEFAULTS = {
    "github_repo": "c0decave/sandbox-ai",            # OWNER/REPO for the API
    "github_url": "https://github.com/c0decave/sandbox-ai",
    "github_git_url": "",                            # default: github_url + ".git"
    "github_token_file": "",                         # a file holding a token that may push and write releases
    "gitea_url": "",                                 # e.g. http://localhost:3000
    "gitea_repo": "",                                # OWNER/REPO there
    "gitea_cred_file": "",                           # git's credential store file: http://USER:PASS@HOST
    "gitea_remote": "origin",
    "signing_key": "",                               # the release key (make_dist.py --sign)
    "videos_dir": "",                                # the rendered videos; "{version}" is replaced
    "public_name": "", "public_email": "",           # the identity of the snapshot commits on GitHub
    "temp_root": "",                                 # default: the system's temporary folder
    "state_dir": "~/.local/state/sandbox-ai-release",
    "main_checkout": "",                             # default: the main worktree of this script's repository
    "main_branch": "main",
    "privacy_check": ["sandbox-ai", "privacy-check"],
    "privacy_rules_dir": "", "privacy_project": "",  # --rules-dir and --project of the privacy check
    "gh": ["gh"],
    "python": "",                                    # default: this interpreter
    "ci_timeout_minutes": 360, "ci_poll_seconds": 60, "ci_appear_minutes": 20,
    "min_free_gb": 6, "osv_max_age_hours": 24, "pypi_wait_minutes": 15,
}
LISTS = ("privacy_check", "gh")
NUMBERS = ("ci_timeout_minutes", "ci_poll_seconds", "ci_appear_minutes", "min_free_gb", "osv_max_age_hours",
           "pypi_wait_minutes")

STAGES = [  # (name, writes to GitHub, what it does)
    ("prepare", False, "bump to {v} on {branch}, commit, gen_skills --check, pin_age --check, release note"),
    ("merge", False, "merge {branch} into main"),
    ("tag", False, "annotated tag v{v} on main"),
    ("gitea-push", False, "push main and v{v} to Gitea"),
    ("github-push", True, "snapshot of v{v}'s tree onto GitHub's main, privacy-checked"),
    ("ci", True, "ci.yml of the snapshot green, then the tag v{v} to GitHub, its release.yml green"),
    ("artifacts", False, "CI's files + videos, SHA256SUMS signed, release_check --dir"),
    ("github-draft", True, "GitHub: draft release with every file"),
    ("github-osv", True, "GitHub: fresh signed osv-malicious"),
    ("github-publish", True, "GitHub: release_check of the draft, publish"),
    ("gitea-osv", False, "Gitea: fresh signed osv-malicious"),
    ("gitea-release", False, "Gitea: release with every file, release_check"),
    ("pypi", False, "PyPI has {v}"),
    ("verify", False, "release_check of both sources, the table"),
]
# --gitea-only (Gitea any day; GitHub and PyPI on Saturdays and Sundays): the stages without GitHub, then a release
# of the files built here
GITEA_ONLY = ["prepare", "merge", "tag", "gitea-push", "local-dist", "gitea-osv", "gitea-partial"]
LOCAL_STAGES = {
    "local-dist": "the files built here from {tag} (no AppImage, no disk image), signed",
    "gitea-partial": "Gitea: partial release of the files built here, release_check",
}

Result = collections.namedtuple("Result", "rc out err")


class Stop(Exception):
    """A failure: the release is not complete; the message names the missing piece."""
    code = 1


class Refused(Stop):
    """A guardrail refused to go on."""
    code = 2


class Waiting(Stop):
    """Nothing wrong: a stage waits (GitHub on a weekday)."""
    code = 3


def load_module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# --- secrets in output ------------------------------------------------------------------------------------------------

class Masker:
    """Replaces secrets in text: the values it was given, and anything shaped like a token or credentials."""
    PATTERNS = [
        (re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{16,}"), "***"),
        (re.compile(r"\bgithub_pat_[A-Za-z0-9_]{16,}"), "***"),
        (re.compile(r"(?i)\b(authorization:?\s*(?:basic|token|bearer)\s+)\S+"), r"\1***"),
        (re.compile(r"(?i)\b(gitea[ _-]?token[\s:=]+)[0-9a-f]{40}\b"), r"\1***"),
        (re.compile(r"(?i)\b((?:password|passwd|token)=)\S+"), r"\1***"),
        (re.compile(r"(://)[^/\s:@]+:[^/\s@]+@"), r"\1***@"),
    ]

    def __init__(self):
        self.values = []

    def add(self, value):
        if value and len(value) >= 6 and value not in self.values:
            self.values.append(value)
            self.values.sort(key=len, reverse=True)

    def mask(self, text):
        text = str(text)
        for value in self.values:
            text = text.replace(value, "***")
        for pattern, replacement in self.PATTERNS:
            text = pattern.sub(replacement, text)
        return text


class Out:
    """One line per step; at the end the error first (highlighted), the warnings below. Everything masked, and
    copied into the log file."""

    def __init__(self, stream, masker):
        self.stream, self.masker, self.log = stream, masker, None
        self.color = hasattr(stream, "isatty") and stream.isatty() and not os.environ.get("NO_COLOR")
        self.warnings = []

    def line(self, text):
        text = self.masker.mask(text)
        self.stream.write(text + "\n")
        self.stream.flush()
        if self.log is not None:
            try:
                with open(self.log, "a", encoding="utf-8") as stream:
                    stream.write(f"{datetime.datetime.now().isoformat(timespec='seconds')} {text}\n")
            except OSError:
                pass

    def step(self, name, mark, detail=""):
        self.line(f"{name:<15} {mark:<5} {detail}".rstrip())

    def warn(self, text):
        self.warnings.append(text)

    def paint(self, text, code):
        return f"\x1b[{code}m{text}\x1b[0m" if self.color else text

    def finish(self, error=None, hint=None):
        if error:
            self.line(self.paint("ERROR", "1;31") + ": " + error)
            if hint:
                self.line("  " + hint)
        for text in self.warnings:
            self.line(self.paint("warning", "33") + ": " + text)


# --- the outside world: processes and HTTP ----------------------------------------------------------------------------

def real_runner(argv, cwd=None, env=None, input=None, timeout=None, interactive=False):
    """A process, its output captured. INTERACTIVE: stdin stays the terminal (ssh-keygen asks for a passphrase)."""
    try:
        done = subprocess.run([str(word) for word in argv], cwd=cwd, env=env, input=input, capture_output=True,
                              text=True, timeout=timeout,
                              stdin=None if (interactive or input is not None) else subprocess.DEVNULL)
    except FileNotFoundError:
        return Result(127, "", f"{argv[0]}: not found")
    except subprocess.TimeoutExpired:
        return Result(124, "", f"{Path(str(argv[0])).name}: no end after {timeout} s")
    return Result(done.returncode, done.stdout, done.stderr)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None  # (credentials go to the host they are meant for only)


def real_http(method, url, headers=None, body=None, timeout=60):
    """(status, body); status 0 when the server was not reached. Redirects are followed only without credentials."""
    headers = dict(headers or {})
    headers.setdefault("User-Agent", "sandbox-ai-release")
    request = urllib.request.Request(url, data=body, method=method, headers=headers)
    opener = urllib.request.build_opener(NoRedirect) if "Authorization" in headers else urllib.request.build_opener()
    try:
        with opener.open(request, timeout=timeout) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()
    except (urllib.error.URLError, OSError) as exc:
        return 0, str(getattr(exc, "reason", exc)).encode()


def read_mounts():
    """[(mount point, file system type, [options])] of this machine (Linux: /proc/self/mounts); [] elsewhere."""
    try:
        text = Path("/proc/self/mounts").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    rows = []
    for line in text.splitlines():
        parts = line.split()
        if len(parts) >= 4:
            rows.append((parts[1].replace("\\040", " "), parts[2], parts[3].split(",")))
    return rows


def place_problem(path, mounts):
    """Why PATH is no place for the release's files - several GB, and release_check runs the AppImages: "in memory
    (tmpfs)" (it counts against the machine's memory), "mounted noexec" - or None. The mount that holds PATH: the
    longest mount point, the later of two on one point."""
    path = Path(os.path.abspath(str(path)))
    found = None
    for point, fstype, options in mounts:
        point = Path(point)
        if (point == path or point in path.parents) and (found is None or len(str(point)) >= len(str(found[0]))):
            found = (point, fstype, options)
    if found is None:
        return None
    if found[1] in ("tmpfs", "ramfs"):
        return f"in memory ({found[1]})"
    if "noexec" in found[2]:
        return "mounted noexec"
    return None


def tail(text, lines=12):
    rows = [row for row in (text or "").strip().splitlines() if row.strip()]
    return "\n".join("    " + row[:300] for row in rows[-lines:])


ANSI = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b[()][0-9A-Za-z]|\x1b[=>]")


def strip_ansi(text):
    return ANSI.sub("", text).replace("\r", "")


def parse_time(text):
    try:
        return datetime.datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    except ValueError:
        return None


def version_tuple(text):
    match = VERSION.fullmatch(text or "")
    return tuple(int(part) for part in match.groups()) if match else None


# --- configuration ----------------------------------------------------------------------------------------------------

def load_config(path, env=None):
    """The configuration: DEFAULTS, the JSON file, then SANDBOX_AI_RELEASE_<KEY> variables. (config, warnings)."""
    env = os.environ if env is None else env
    config, warnings = dict(DEFAULTS), []
    path = Path(os.path.expanduser(str(path or env.get("SANDBOX_AI_RELEASE_CONFIG") or DEFAULT_CONFIG)))
    if path.is_file():
        try:
            document = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise Refused(f"config {path}: not readable JSON ({exc})")
        if not isinstance(document, dict):
            raise Refused(f"config {path}: not a JSON object")
        for key, value in document.items():
            if key not in DEFAULTS:
                warnings.append(f"config {path}: unknown key {key!r} (ignored)")
                continue
            config[key] = value
    for key in DEFAULTS:
        value = env.get(f"SANDBOX_AI_RELEASE_{key.upper()}")
        if value is not None:
            config[key] = value
    for key in LISTS:
        if isinstance(config[key], str):
            config[key] = shlex.split(config[key])
    for key in NUMBERS:
        try:
            config[key] = float(config[key]) if key == "min_free_gb" else int(config[key])
        except (TypeError, ValueError):
            raise Refused(f"config: {key} must be a number")
    config["_path"] = str(path)
    return config, warnings


def expand(value):
    return Path(os.path.expanduser(str(value))) if value else None


# --- state ------------------------------------------------------------------------------------------------------------

class State:
    """~/.local/state/sandbox-ai-release/X.Y.Z.json: what was done and seen (hints; the real world decides)."""

    def __init__(self, path, writable):
        self.path, self.writable, self.data = path, writable, {}
        try:
            self.data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.data = {}

    def get(self, key, default=None):
        return self.data.get(key, default)

    def set(self, **values):
        self.data.update(values)
        self.save()

    def drop(self, *keys):
        for key in keys:
            self.data.pop(key, None)
        self.save()

    def save(self):
        if not self.writable:
            return
        self.data["updated"] = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        scratch = self.path.with_suffix(".tmp")
        scratch.write_text(json.dumps(self.data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        os.replace(scratch, self.path)


# --- Gitea ------------------------------------------------------------------------------------------------------------

class Gitea:
    """Gitea's API with the credentials file's login (reads), and a temporary API token for the scripts (deleted in
    close(), which the driver calls in its finally)."""

    def __init__(self, driver):
        self.d = driver
        base = str(driver.c["gitea_url"]).rstrip("/")
        self.base, self.api = base, f"{base}/api/v1"
        self.source = f"{base}/{str(driver.c['gitea_repo']).strip('/')}"
        self._login = None
        self._token = None  # (id, name, value)

    def login(self):
        if self._login is None:
            path = expand(self.d.c["gitea_cred_file"])
            try:
                lines = [line.strip() for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
            except (OSError, AttributeError):
                raise Refused("gitea_cred_file is not readable")
            url = urllib.parse.urlsplit(lines[0] if lines else "")
            netloc = url.netloc.rsplit("@", 1)
            user = urllib.parse.unquote(url.username or "")
            password = urllib.parse.unquote(url.password or "")
            self.d.masker.add(password)
            host = urllib.parse.unquote(netloc[-1]).lower()
            want = urllib.parse.urlsplit(self.base)
            if not user or not password or len(netloc) != 2:
                raise Refused("gitea_cred_file: its first line holds no login (the form: http://USER:PASS@HOST)")
            if host != want.netloc.lower():
                raise Refused("gitea_cred_file holds the login of another host than gitea_url")
            if want.scheme != "https" and (want.hostname or "") not in ("localhost", "127.0.0.1", "::1"):
                raise Refused("gitea_url: plain http to a remote host - the login would cross the network unencrypted")
            basic = base64.b64encode(f"{user}:{password}".encode()).decode()
            self.d.masker.add(basic)
            self._login = (user, "Basic " + basic)
        return self._login

    def request(self, method, path, body=None):
        user, header = self.login()
        headers = {"Authorization": header, "Accept": "application/json"}
        if body is not None:
            headers["Content-Type"] = "application/json"
            body = json.dumps(body).encode()
        return self.d.http(method, self.api + path, headers, body, 60)

    def get(self, path):
        status, body = self.request("GET", path)
        if status == 404:
            return None
        if status != 200:
            raise Stop(f"Gitea: GET {path.split('?')[0]}: " + (f"HTTP {status}" if status else
                                                                body.decode(errors="replace")))
        return json.loads(body or b"null")

    def token(self):
        if self._token is None:
            user, _ = self.login()
            name = f"sandbox-ai-release-{self.d.v}-{secrets.token_hex(4)}"
            status, body = self.request("POST", f"/users/{urllib.parse.quote(user)}/tokens",
                                        {"name": name, "scopes": ["write:repository"]})
            if status not in (200, 201):
                raise Stop(f"Gitea: cannot create a temporary API token (HTTP {status})")
            document = json.loads(body)
            value = document.get("sha1") or ""
            self.d.masker.add(value)
            self._token = (document.get("id"), name, value)
        return self._token[2]

    def close(self):
        if self._token is None:
            return
        number, name, _ = self._token
        user, _ = self.login()
        status, _ = self.request("DELETE", f"/users/{urllib.parse.quote(user)}/tokens/{number}")
        if status in (200, 204, 404):
            self._token = None
            return
        self.d.out.warn(f"the temporary Gitea token {name} could not be deleted (HTTP {status}): delete it in Gitea, "
                        "Settings > Applications")


# --- the driver -------------------------------------------------------------------------------------------------------

class Driver:
    def __init__(self, args, config, runner, http, clock, sleep, stream):
        self.a, self.c = args, config
        self.v, self.tag = args.version, f"v{args.version}"
        self.branch = args.from_branch or f"work/{args.version}"
        self.runner, self.http, self.clock, self.sleep = runner, http, clock, sleep
        self.masker = Masker()
        self.out = Out(stream, self.masker)
        self.assets = load_module(ROOT / "sandbox" / "release_assets.py", "sandbox_release_assets_for_release")
        self.python = config["python"] or sys.executable
        self.gh_cmd = list(config["gh"])
        self.main = None
        self.gitea = Gitea(self)
        self.state = None
        self._gh_token = None
        self._gh_config = None
        self._cache = {}
        self._workdir = None
        self.snapshot = None
        self.report = {}
        self.finished = []  # the stages done (or found done) in this run, in order

    # -- small helpers ----------------------------------------------------------------------------------------------
    def env(self, extra=None):
        env = {key: value for key, value in os.environ.items() if key not in SECRET_ENV}
        env.update({"GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "never"})
        env.update(extra or {})
        return env

    def run(self, argv, cwd=None, env=None, check=True, what=None, timeout=None, interactive=False, input=None):
        result = self.runner(argv, cwd=str(cwd) if cwd else None, env=env if env is not None else self.env(),
                             input=input, timeout=timeout, interactive=interactive)
        if check and result.rc != 0:
            raise Stop(f"{what or Path(str(argv[0])).name} failed (exit {result.rc}):\n" +
                       tail(result.err or result.out))
        return result

    def git(self, *args, repo=None, check=True, env=None, what=None, config=()):
        prefix = ["git", "-C", str(repo or self.main)]
        for item in config:
            prefix += ["-c", item]
        return self.run([*prefix, *args], env=env, check=check, what=what or f"git {args[0]}")

    def git_out(self, *args, **kwargs):
        return self.git(*args, **kwargs).out.strip()

    def git_ok(self, *args, **kwargs):
        return self.git(*args, check=False, **kwargs).rc == 0

    def rev(self, name, repo=None):
        result = self.git("rev-parse", "-q", "--verify", name, repo=repo, check=False)
        return result.out.strip() if result.rc == 0 and result.out.strip() else None

    def version_at(self, ref, repo=None):
        result = self.git("show", f"{ref}:sandbox/agent_sandbox.py", repo=repo, check=False)
        match = re.search(r'^__version__ = "([^"]+)"$', result.out, re.M) if result.rc == 0 else None
        return match[1] if match else None

    def script(self, name, *args, env=None, check=True, interactive=False, timeout=None):
        if interactive:
            self.out.line(f"  {name}: signs with the release key - ssh-keygen may ask for its passphrase")
        return self.run([self.python, str(self.main / "scripts" / name), *[str(a) for a in args]], cwd=self.main,
                        env=env, check=check, what=name, interactive=interactive, timeout=timeout)

    def workdir(self):
        """TEMP_ROOT/sandbox-ai-release-X.Y.Z; a temp_root in memory or mounted noexec gives way to STATE_DIR/work
        (on disk), with a warning (0.2.85 and 0.2.86 stopped at a tmpfs's few GB and a noexec AppImage)."""
        if self._workdir is None:
            root = expand(self.c["temp_root"]) or Path(tempfile.gettempdir())
            mounts = read_mounts()
            problem = place_problem(root.resolve(), mounts)
            other = expand(self.c["state_dir"]) / "work"
            if problem and not place_problem(other.resolve(), mounts):
                self.out.warn(f"temp_root {root} is {problem}: the release's files (several GB) went to {other} "
                              "instead - set temp_root to a folder on disk")
                root = other
            self._workdir = root / f"sandbox-ai-release-{self.v}"
        return self._workdir

    def fresh_dir(self, name):
        """An empty folder WORKDIR/NAME (only ever inside the work folder)."""
        work = self.workdir()
        path = work / name
        if work.resolve() not in path.resolve().parents:
            raise Refused(f"{path} is not inside {work}")
        shutil.rmtree(path, ignore_errors=True)
        path.mkdir(parents=True)
        return path

    def check_space(self, what):
        need = float(self.c["min_free_gb"])
        work = self.workdir()
        work.mkdir(parents=True, exist_ok=True)
        free = shutil.disk_usage(work).free / 2**30
        if free < need:
            raise Refused(f"{what}: {free:.1f} GB free under {work.parent}, {need:g} GB needed (min_free_gb; "
                          "temp_root names another place)")

    def weekend(self):
        return self.clock().weekday() in WEEKEND

    def weekend_gate(self, what):
        if not self.weekend() and not self.a.any_day:
            raise Waiting(f"{what}: GitHub and PyPI are published on Saturdays and Sundays only. " + self.progress())

    def gitea_state(self):
        """Where Gitea stands: its tag and its release (none, a draft, partial - which files it lacks -, complete)."""
        try:
            pushed = self.done_gitea_push()[0]
            document, assets = self.release_files("gitea")
        except Stop as exc:
            return f"Gitea: unknown ({exc})"
        text = f"Gitea: main and {self.tag}" if pushed else f"Gitea: no {self.tag}"
        if document is None:
            return text + ", no release"
        lacking = self.assets.missing(list(assets), self.v)
        state = "a draft" if document.get("draft") else "partial" if lacking else "complete"
        return text + f", release {state}" + (f" (lacks {', '.join(lacking)})" if lacking else "")

    def progress(self):
        """What this run did and what is left: the stop of a weekday names both, never "everything is done"."""
        left = [name for name, _, _ in STAGES if name not in self.finished]
        return (f"Done: {', '.join(self.finished) or 'nothing'}. {self.gitea_state()}. "
                f"Left (Saturday/Sunday): {', '.join(left)}.")

    # -- secrets ----------------------------------------------------------------------------------------------------
    def gh_token(self):
        if self._gh_token is None:
            path = expand(self.c["github_token_file"])
            try:
                value = path.read_text(encoding="utf-8").strip().split("\n")[0].strip()
            except (OSError, AttributeError):
                raise Refused("github_token_file is not readable (a file with a GitHub token that may push and "
                              "write releases)")
            self.masker.add(value)
            if not re.fullmatch(r"[A-Za-z0-9_]{20,255}", value):
                raise Refused("github_token_file does not hold a GitHub token")
            self._gh_token = value
        return self._gh_token

    def gh_env(self):
        if self._gh_config is None:
            # gh's own configuration: an empty folder of our own, never ~/.config/gh (its logins are not ours to use)
            self._gh_config = tempfile.mkdtemp(prefix="sandbox-ai-release-gh.")
        return self.env({"GH_TOKEN": self.gh_token(), "GH_HOST": "github.com", "GH_CONFIG_DIR": self._gh_config,
                         "GH_PROMPT_DISABLED": "1", "GH_NO_UPDATE_NOTIFIER": "1", "GH_SPINNER_DISABLED": "1",
                         "NO_COLOR": "1", "CLICOLOR": "0", "DO_NOT_TRACK": "1", "GH_TELEMETRY": "false"})

    def github_git(self):
        """(git -c options, env) for GitHub: the token from an environment variable, through a helper."""
        helper = '!f() { echo username=x-access-token; echo "password=$GH_TOKEN"; }; f'
        return ["credential.helper=", f"credential.helper={helper}"], self.env({"GH_TOKEN": self.gh_token()})

    def gitea_git(self):
        path = expand(self.c["gitea_cred_file"])
        return ["credential.helper=", f"credential.helper=store --file={path}"], self.env()

    def github_git_url(self):
        return self.c["github_git_url"] or str(self.c["github_url"]).rstrip("/") + ".git"

    # -- GitHub through gh ------------------------------------------------------------------------------------------
    def gh_api(self, path, raw=False):
        argv = [*self.gh_cmd, "api", path]
        if raw:
            argv.append("--allow-escape-sequences")
        result = self.run(argv, env=self.gh_env(), check=False)
        if result.rc != 0 and raw and "unknown flag" in result.err:
            result = self.run(argv[:-1], env=self.gh_env(), check=False)
        if result.rc != 0:
            if "HTTP 404" in result.err:
                return None
            raise Stop(f"gh api {path.split('?')[0]} failed (exit {result.rc}):\n" + tail(result.err))
        if raw:
            return result.out
        try:
            return json.loads(result.out or "null")
        except ValueError:
            raise Stop(f"gh api {path.split('?')[0]}: no JSON in the answer")

    def slug(self):
        return str(self.c["github_repo"]).strip("/")

    def ls_remote(self, which):
        key = f"ls-{which}"
        if key not in self._cache:
            if which == "github":
                config, env = self.github_git()
                url = self.github_git_url()
            else:
                config, env = self.gitea_git()
                url = self.c["gitea_remote"]
            out = self.git_out("ls-remote", url, f"refs/heads/{self.c['main_branch']}", f"refs/tags/{self.tag}",
                               f"refs/tags/{self.tag}^{{}}", config=config, env=env, what=f"git ls-remote ({which})")
            refs = {}
            for line in out.splitlines():
                parts = line.split()
                if len(parts) == 2:
                    refs[parts[1]] = parts[0]
            self._cache[key] = refs
        return self._cache[key]

    def remote_tag(self, which):
        refs = self.ls_remote(which)
        peeled = refs.get(f"refs/tags/{self.tag}^{{}}")
        if peeled:
            return peeled
        sha = refs.get(f"refs/tags/{self.tag}")
        # (an annotated tag whose peeled line was not listed: peel it here when the object is known)
        return (self.rev(f"{sha}^{{commit}}") or sha) if sha else None

    def forget_remotes(self):
        for key in [key for key in self._cache if key.startswith(("ls-", "release-", "osv-", "runs-"))]:
            del self._cache[key]

    def github_tree(self, sha):
        if self.git_ok("cat-file", "-e", f"{sha}^{{commit}}"):
            return self.rev(f"{sha}^{{tree}}")
        document = self.gh_api(f"repos/{self.slug()}/commits/{sha}")
        return ((document or {}).get("commit") or {}).get("tree", {}).get("sha")

    def github_subject(self, sha):
        """The first line of the message of GitHub's commit SHA."""
        if self.git_ok("cat-file", "-e", f"{sha}^{{commit}}"):
            return self.git_out("log", "-1", "--format=%s", sha)
        document = self.gh_api(f"repos/{self.slug()}/commits/{sha}")
        return (((document or {}).get("commit") or {}).get("message") or "").split("\n")[0]

    def github_contains(self, ancestor, head):
        if ancestor == head:
            return True
        if self.git_ok("cat-file", "-e", f"{ancestor}^{{commit}}") and self.git_ok("cat-file", "-e",
                                                                                     f"{head}^{{commit}}"):
            return self.git_ok("merge-base", "--is-ancestor", ancestor, head)
        document = self.gh_api(f"repos/{self.slug()}/compare/{ancestor}...{head}")
        return (document or {}).get("status") in ("identical", "ahead")

    def find_run(self, workflow, sha):
        key = f"runs-{workflow}-{sha}"
        if key in self._cache:
            return self._cache[key]
        document = self.gh_api(f"repos/{self.slug()}/actions/workflows/{workflow}/runs?head_sha={sha}"
                               f"&event=push&per_page=30") or {}
        want = self.tag if workflow == "release.yml" else self.c["main_branch"]
        runs = [run for run in document.get("workflow_runs") or [] if run.get("head_branch") == want]
        found = max(runs, key=lambda run: run.get("id", 0)) if runs else None
        if found and found.get("status") == "completed":
            self._cache[key] = found
        return found

    def jobs(self, run):
        jobs, page = [], 1
        while True:
            document = self.gh_api(f"repos/{self.slug()}/actions/runs/{run['id']}/jobs?per_page=100&page={page}")
            batch = (document or {}).get("jobs") or []
            jobs += batch
            if len(batch) < 100:
                return jobs
            page += 1

    def snapshot_sha(self):
        return self.remote_tag("github")

    def github_snapshot(self):
        """(the snapshot of the local tag's tree on GitHub or None, detail): GitHub's tag when it is there, else
        GitHub's main when it is that snapshot (pushed, its ci.yml before the tag)."""
        local, tag = self.local_tag(), self.snapshot_sha()
        tree = self.rev(f"{local}^{{tree}}") if local else None
        main = self.ls_remote("github").get(self.main_ref())
        if tag:
            if not tree or self.github_tree(tag) != tree:
                return None, f"GitHub's tag {self.tag} is not the tree of the local tag"
            if not main or not self.github_contains(tag, main):
                return None, "GitHub's main lacks the snapshot"
            return tag, f"snapshot {tag[:10]} on GitHub's main and tag"
        if main and tree and self.github_tree(main) == tree and \
                self.github_subject(main).startswith(f"Release {self.v} (snapshot"):
            return main, f"snapshot {main[:10]} on GitHub's main (the tag follows its green ci.yml)"
        return None, f"GitHub's main has no snapshot of {self.tag}"

    @staticmethod
    def green(run):
        return bool(run) and run.get("status") == "completed" and run.get("conclusion") == "success"

    def ci_proof(self):
        """--ci-from-main: the green ci.yml run of a snapshot of main on top of the tag's (the state's ci_proof,
        checked against GitHub), else None."""
        proof = (self.state.get("ci_proof") if self.state else None) or {}
        sha, number, tag = proof.get("sha"), proof.get("run"), self.snapshot_sha()
        if not sha or not tag:
            return None
        run = self.find_run("ci.yml", sha)
        if not self.green(run) or run.get("id") != number or not self.github_contains(tag, sha):
            return None
        return run

    # -- releases ---------------------------------------------------------------------------------------------------
    def release_doc(self, kind, tag):
        """The release of TAG at KIND ("github", "gitea"): the published one, else its draft; None."""
        key = f"release-{kind}-{tag}"
        if key not in self._cache:
            if kind == "github":
                found = self.gh_api(f"repos/{self.slug()}/releases/tags/{tag}")
                if found is None:
                    listing = self.gh_api(f"repos/{self.slug()}/releases?per_page=100") or []
                    found = next((item for item in listing if isinstance(item, dict) and item.get("draft")
                                  and item.get("tag_name") == tag), None)
            else:
                repo = str(self.c["gitea_repo"]).strip("/")
                found = self.gitea.get(f"/repos/{repo}/releases/tags/{urllib.parse.quote(tag)}")
                if found is None:
                    listing = self.gitea.get(f"/repos/{repo}/releases?limit=50&draft=true") or []
                    found = next((item for item in listing if isinstance(item, dict) and item.get("draft")
                                  and item.get("tag_name") == tag), None)
            self._cache[key] = found
        return self._cache[key]

    def release_files(self, kind):
        """(release document or None, {name: asset})."""
        document = self.release_doc(kind, self.tag)
        assets = {asset.get("name"): asset for asset in (document or {}).get("assets") or [] if isinstance(asset, dict)}
        return document, assets

    def release_complete(self, kind, published):
        document, assets = self.release_files(kind)
        if document is None:
            return False, f"no release {self.tag}"
        missing = self.assets.missing(list(assets), self.v)
        if missing:
            return False, f"release {self.tag} lacks {', '.join(missing)}"
        if published and document.get("draft"):
            return False, f"release {self.tag} is a draft"
        return True, f"release {self.tag} {'published' if not document.get('draft') else 'a draft'}, " \
                     f"{len(self.assets.required(self.v))} files"

    def uploaded_matches(self, key):
        """Our own uploads of these artifacts (after a --retag the files of before do not count)."""
        sums = self.state.get("artifacts_sums") if self.state else None
        return sums is None or (self.state.get("uploaded") or {}).get(key) == sums

    def mark_uploaded(self, key):
        uploaded = dict(self.state.get("uploaded") or {})
        uploaded[key] = self.state.get("artifacts_sums")
        self.state.set(uploaded=uploaded)

    def osv_fresh(self, kind):
        """(fresh, detail) of the release osv-malicious at KIND: younger than osv_max_age_hours (a run refreshes an
        older one); for --status younger than release_check's limit (3 days)."""
        key = f"osv-{kind}"
        if key not in self._cache:
            if kind == "github":
                document = self.gh_api(f"repos/{self.slug()}/releases/tags/{OSV_TAG}")
            else:
                document = self.gitea.get(f"/repos/{str(self.c['gitea_repo']).strip('/')}/releases/tags/{OSV_TAG}")
            assets = {a.get("name"): a for a in (document or {}).get("assets") or [] if isinstance(a, dict)}
            if document is None or any(name not in assets for name in OSV_FILES):
                self._cache[key] = (False, "no signed osv-malicious release")
            else:
                made = parse_time(assets[OSV_FILES[0]].get("updated_at") or assets[OSV_FILES[0]].get("created_at"))
                now = datetime.datetime.now(datetime.timezone.utc)
                hours = (now - made).total_seconds() / 3600 if made else None
                limit = 72 if self.a.status else int(self.c["osv_max_age_hours"])
                self._cache[key] = (hours is not None and hours <= limit,
                                    f"osv-malicious {hours:.0f} h old" if hours is not None else "osv-malicious: age?")
        return self._cache[key]

    def on_pypi(self):
        url = f"https://pypi.org/pypi/{self.assets.PYPI_NAME}/{self.v}/json"
        status, _ = self.http("GET", url, {"Accept": "application/json"}, None, 30)
        if status == 200:
            return True
        if status == 404:
            return False
        raise Stop(f"PyPI did not answer whether {self.assets.PYPI_NAME} {self.v} exists (HTTP {status})")

    # -- local git state --------------------------------------------------------------------------------------------
    def find_main(self):
        given = expand(self.c["main_checkout"])
        if given:
            return given.resolve()
        out = self.run(["git", "-C", str(ROOT), "worktree", "list", "--porcelain"], what="git worktree list").out
        first = next((line[len("worktree "):] for line in out.splitlines() if line.startswith("worktree ")), None)
        return Path(first) if first else ROOT

    def worktree_of(self, branch):
        out = self.git_out("worktree", "list", "--porcelain")
        path = None
        for line in out.splitlines():
            if line.startswith("worktree "):
                path = line[len("worktree "):]
            elif line == f"branch refs/heads/{branch}":
                return Path(path)
        return None

    def check_checkout(self, repo, branch, what):
        current = self.git_out("branch", "--show-current", repo=repo)
        if current != branch:
            raise Refused(f"{what} {repo} is on branch {current or '(detached)'}, not {branch}")
        dirty = [line for line in self.git("status", "--porcelain", "--untracked-files=no", repo=repo).out.splitlines()
                 if line.strip()]
        if dirty:
            raise Refused(f"{what} {repo} has uncommitted changes to tracked files: " +
                          ", ".join(line[3:] for line in dirty[:6]) + (" ..." if len(dirty) > 6 else ""))

    def local_tag(self):
        return self.rev(f"refs/tags/{self.tag}^{{commit}}")

    def main_ref(self):
        return f"refs/heads/{self.c['main_branch']}"

    # -- preflight --------------------------------------------------------------------------------------------------
    def preflight(self, status=False):
        problems = []
        tools = ("git", self.gh_cmd[0]) + (() if status else ("ssh-keygen", self.c["privacy_check"][0]))
        for tool in tools:
            if shutil.which(tool) is None and not Path(tool).is_file():
                problems.append(f"{tool} is not installed (or not on PATH)")
        required = ["github_token_file", "gitea_url", "gitea_repo", "gitea_cred_file"]
        if not status:
            required += ["signing_key", "videos_dir", "public_name", "public_email"]
        for key in required:
            if not self.c.get(key):
                problems.append(f"config {key} is not set ({self.c['_path']} or SANDBOX_AI_RELEASE_{key.upper()})")
        for key in ("github_token_file", "gitea_cred_file") + (() if status else ("signing_key",)):
            path = expand(self.c.get(key))
            if path and not (path.is_file() or (key == "signing_key" and Path(f"{path}.pub").is_file())):
                problems.append(f"{key}: no such file")
        if problems:
            raise Refused("; ".join(problems))
        self.gh_token()
        self.gitea.login()
        if not self.main.is_dir() or not self.git_ok("rev-parse", "--git-dir"):
            raise Refused(f"main_checkout {self.main} is not a Git checkout")
        if not status:
            self.check_checkout(self.main, self.c["main_branch"], "the main checkout")
            if self.c["gitea_remote"] not in self.git_out("remote").split():
                raise Refused(f"the main checkout has no remote {self.c['gitea_remote']} (gitea_remote)")

    # -- stages: done? (read-only) ----------------------------------------------------------------------------------
    def done(self, name):
        return getattr(self, "done_" + name.replace("-", "_"))()

    def done_prepare(self):
        if self.local_tag():
            return True, f"tag {self.tag} exists"
        version = self.version_at(self.main_ref())
        if version == self.v:
            return True, f"main is at {self.v}"
        return False, f"main is at {version}"

    done_merge = done_prepare

    def done_tag(self):
        commit = self.local_tag()
        if not commit:
            return False, f"no tag {self.tag}"
        version = self.version_at(commit)
        if version != self.v:
            raise Stop(f"tag {self.tag} names a commit of version {version}, not {self.v}: fix the tag by hand")
        return True, f"{self.tag} = {commit[:10]}"

    def done_gitea_push(self):
        local = self.local_tag()
        remote = self.remote_tag("gitea")
        if not local or remote != local:
            return False, "Gitea has no tag " + self.tag if not remote else f"Gitea's {self.tag} is another commit"
        main = self.ls_remote("gitea").get(self.main_ref())
        if not main or not self.git_ok("cat-file", "-e", f"{main}^{{commit}}") or \
                not self.git_ok("merge-base", "--is-ancestor", local, main):
            return False, "Gitea's main lacks the tagged commit"
        return True, f"Gitea has main and {self.tag}"

    def done_github_push(self):
        snapshot, detail = self.github_snapshot()
        if snapshot:
            self.snapshot = snapshot
        return bool(snapshot), detail

    def ci_runs(self):
        """(release.yml of GitHub's tag, ci.yml of the snapshot - with --ci-from-main its proof, when there is one)."""
        snapshot = self.snapshot or self.snapshot_sha()
        if not snapshot:
            return None, None
        tag = self.snapshot_sha()
        release_run = self.find_run("release.yml", snapshot) if tag == snapshot else None
        ci_run = self.find_run("ci.yml", snapshot)
        if self.a.ci_from_main and not self.green(ci_run):
            ci_run = self.ci_proof() or ci_run
        return release_run, ci_run

    def done_ci(self):
        snapshot = self.snapshot or self.github_snapshot()[0]
        tag = self.snapshot_sha()
        if not tag:
            return False, f"GitHub has no tag {self.tag} yet (pushed once ci.yml of the snapshot is green)"
        if tag != snapshot:
            return False, f"GitHub's tag {self.tag} is not the snapshot"
        release_run, ci_run = self.ci_runs()
        if self.green(release_run) and self.green(ci_run):
            of = "" if ci_run.get("head_sha", snapshot) == snapshot else \
                f" of main's snapshot {ci_run['head_sha'][:10]} (--ci-from-main)"
            return True, f"release.yml #{release_run.get('run_number')} and ci.yml #{ci_run.get('run_number')}{of} " \
                         "green"
        return False, "CI not green yet"

    def dist(self):
        return self.workdir() / "dist"

    def dist_names(self):
        dist = self.dist()
        return sorted(path.name for path in dist.iterdir() if path.is_file()) if dist.is_dir() else []

    def done_artifacts(self):
        if self.release_complete("github", True)[0] and self.release_complete("gitea", True)[0] \
                and self.uploaded_matches("github-publish") and self.uploaded_matches("gitea-release"):
            return True, "both releases carry every file"
        names = self.dist_names()
        sums = self.dist() / self.assets.SUMS
        if names and not self.assets.missing(names, self.v) and sums.is_file() and self.state and \
                self.state.get("artifacts_sums") == hashlib.sha256(sums.read_bytes()).hexdigest():
            return True, f"{self.dist()} complete and checked"
        return False, "no checked dist/"

    def done_github_draft(self):
        ok, detail = self.release_complete("github", False)
        return ok and self.uploaded_matches("github-draft"), detail

    def done_github_osv(self):
        return self.osv_fresh("github")

    def done_github_publish(self):
        ok, detail = self.release_complete("github", True)
        return ok and self.uploaded_matches("github-publish"), detail

    def done_gitea_osv(self):
        return self.osv_fresh("gitea")

    def done_gitea_release(self):
        ok, detail = self.release_complete("gitea", True)
        return ok and self.uploaded_matches("gitea-release"), detail

    def done_pypi(self):
        return (True, f"PyPI has {self.assets.PYPI_NAME} {self.v}") if self.on_pypi() else \
            (False, f"PyPI has no {self.v}")

    def done_verify(self):
        return False, "always checked"

    def local_dist(self):
        return self.workdir() / "dist-local"

    def done_local_dist(self):
        dist = self.local_dist()
        sums = dist / self.assets.SUMS
        if sums.is_file() and self.state and \
                self.state.get("local_sums") == hashlib.sha256(sums.read_bytes()).hexdigest():
            return True, f"{dist} built and signed"
        return False, "no files built here"

    def done_gitea_partial(self):
        document, assets = self.release_files("gitea")
        if document is not None and not document.get("draft") and not self.assets.missing(list(assets), self.v):
            return True, f"release {self.tag} complete"
        if document is None or document.get("draft"):
            return False, f"no release {self.tag}" if document is None else f"release {self.tag} is a draft"
        sums = self.state.get("local_sums") if self.state else None
        if sums and (self.state.get("uploaded") or {}).get("gitea-partial") == sums:
            return True, f"release {self.tag} partial: the files built here"
        return False, f"release {self.tag} lacks the files built here"

    # -- stages: run ------------------------------------------------------------------------------------------------
    def run_prepare(self):
        main_version = self.version_at(self.main_ref())
        if version_tuple(main_version) and version_tuple(main_version) > version_tuple(self.v):
            raise Refused(f"main is at {main_version}, newer than {self.v}")
        tree = self.worktree_of(self.branch)
        if tree is None:
            if not self.rev(f"refs/heads/{self.branch}"):
                raise Refused(f"no branch {self.branch} (--from-branch)")
            raise Refused(f"{self.branch} is checked out in no worktree: git worktree add DIR {self.branch}")
        self.check_checkout(tree, self.branch, "the work branch's worktree")
        self.nothing_skipped(tree)
        note = tree / "docs" / "releases" / f"v{self.v}.md"
        if not note.is_file():
            raise Stop(f"docs/releases/v{self.v}.md is missing on {self.branch} (the running note, renamed)")
        if not self.git_ok("ls-files", "--error-unmatch", "--", f"docs/releases/v{self.v}.md", repo=tree):
            raise Stop(f"docs/releases/v{self.v}.md is not committed on {self.branch} (git add it, commit): the tag "
                       "would be without it")
        self.note_covers_changes(tree)
        version = self.version_at("HEAD", repo=tree)
        did = "at " + self.v
        if version != self.v:
            if version_tuple(version) and version_tuple(version) > version_tuple(self.v):
                raise Refused(f"{self.branch} is at {version}, newer than {self.v}")
            self.run([self.python, str(tree / "scripts" / "bump_version.py"), "--set", self.v], cwd=tree,
                     what="bump_version.py")
            paths = [path for path in VERSION_FILES if (tree / path).is_file()]
            self.git("commit", "-q", "-m", f"Release {self.v}", "--", *paths, repo=tree)
            did = f"bumped {version} -> {self.v}, committed"
        self.run([self.python, str(tree / "scripts" / "gen_skills.py"), "--check"], cwd=tree,
                 what="gen_skills.py --check (the skills are out of date: scripts/gen_skills.py, commit)")
        # The agents' reviewed releases: none more than 14 days behind the newest one that is 14 days old (a pin
        # nobody raised made 0.2.87's rebuild older than the images before it; live bug 2026-12-26).
        self.run([self.python, str(tree / "scripts" / "pin_age.py"), "--check"], cwd=tree,
                 what="pin_age.py --check (a reviewed agent pin lags: review and raise it, commit)")
        notes = self.run([self.python, str(tree / "scripts" / "release_notes.py"), "--version", self.v], cwd=tree,
                         what="release_notes.py")
        if not notes.out.strip():
            raise Stop("release_notes.py wrote an empty page")
        return did + "; skills, release note ok"

    def released_before(self, repo):
        """(the newest tag vA.B.C below this version, its commit) of REPO's tags, or (None, None)."""
        tags = [(version_tuple(name[1:]), name) for name in self.git_out("tag", "-l", "v*", repo=repo).split()
                if VERSION.fullmatch(name[1:])]
        below = sorted(item for item in tags if item[0] < version_tuple(self.v))
        if not below:
            return None, None
        name = below[-1][1]
        return name, self.rev(f"refs/tags/{name}^{{commit}}", repo=repo)

    def missing_subjects(self, ref, repo, main_too=True):
        """The subjects of REF's commits that the work branch (and main, with MAIN_TOO) lacks: at most 6, then "..."."""
        subjects = self.git_out("log", "--no-merges", "--format=%s", ref, f"^refs/heads/{self.branch}",
                                *([f"^{self.main_ref()}"] if main_too else []), repo=repo).splitlines()
        return "; ".join(subjects[:6]) + (" ..." if len(subjects) > 6 else "")

    def nothing_skipped(self, tree):
        """Refuse a release that leaves out an earlier one (R2B-1): a branch work/A.B.C below this version with commits
        neither the work branch nor main holds (unreleased work that would never ship), or a newest release tag the
        work branch does not contain (a retag after a fix)."""
        refs = self.git_out("for-each-ref", "--format=%(refname:short)", "refs/heads/work/", repo=tree).split()
        for name in sorted(refs, key=lambda ref: version_tuple(ref[len("work/"):]) or (0,)):
            version = version_tuple(name[len("work/"):])
            if not version or not VERSION.fullmatch(name[len("work/"):]) or version >= version_tuple(self.v):
                continue
            missing = self.missing_subjects(f"refs/heads/{name}", tree)
            if missing:
                raise Refused(f"{name} has commits {self.branch} and main lack: {missing}. Merge {name} into "
                              f"{self.branch} first (or release {name[len('work/'):]} before)")
        tag, commit = self.released_before(tree)
        if commit and not self.git_ok("merge-base", "--is-ancestor", commit, "HEAD", repo=tree):
            missing = self.missing_subjects(f"refs/tags/{tag}^{{commit}}", tree, main_too=False)
            raise Refused(f"the release {tag} is not in {self.branch}" + (f" (it lacks: {missing})" if missing else "")
                          + f". Merge {tag} into {self.branch} first")

    @staticmethod
    def merged_name(subject):
        """The branch (or tag) a merge's SUBJECT names: "Merge branch 'fix/x' into work/..." and "Merge fix/x: ..."
        give fix/x; else the subject itself."""
        found = re.match(r"Merge (?:remote-tracking branch |branch |tag )?'?([^\s':]+)'?", subject)
        return found.group(1) if found else subject

    def note_covers_changes(self, tree):
        """Stop when the note does not cover what the work branch brings since the last release (R2B-3): a merge whose
        branch the note does not name (its text, or a hidden <!-- covered: fix/x work/A.B.C --> block, which the
        release page leaves out), and any commit newer than the note's last commit (a merge, or a fix committed
        straight onto the branch): the note was written before it."""
        path = f"docs/releases/v{self.v}.md"
        text = (tree / path).read_text(encoding="utf-8", errors="replace")
        problems = []
        _tag, base = self.released_before(tree)
        merges = self.git_out("log", "--first-parent", "--merges", "--format=%H %P%x09%s",
                              *([f"{base}..HEAD"] if base else ["HEAD"]), repo=tree).splitlines()
        # An earlier version's work branch with a note of its own (released with this one): its merges are that
        # note's to cover, not this one's. Never the branch released now (0.2.89 from work/0.2.87, which has
        # v0.2.87.md: it covered every merge of its own and the check named none). Main: what is on it was released
        # (or is a fix of the release), so a merge of main into the branch brings nothing to say.
        earlier = [ref for ref in self.git_out("for-each-ref", "--format=%(refname:short)", "refs/heads/work/",
                                                repo=tree).split()
                   if ref != self.branch and VERSION.fullmatch(ref[len("work/"):])
                   and version_tuple(ref[len("work/"):]) < version_tuple(self.v)
                   and (tree / "docs" / "releases" / f"v{ref[len('work/'):]}.md").is_file()]
        covered_by = [ref for ref in ([base] if base else []) + [self.main_ref()] +
                      [f"refs/heads/{ref}" for ref in earlier]]

        def brings_nothing(shas):  # a merge of what the last release (main, its tag) or an earlier note has already
            others = shas.split()[2:]
            return bool(others) and all(any(self.git_ok("merge-base", "--is-ancestor", other, ref, repo=tree)
                                            for ref in covered_by) for other in others)
        def named(subject):
            name = self.merged_name(subject)
            return re.search(r"(?<![\w/.-])" + re.escape(name) + r"(?![\w/-])", text) is not None

        unnamed = []
        for line in merges:
            shas, _, subject = line.partition("\t")
            if not brings_nothing(shas) and not named(subject):
                unnamed.append(self.merged_name(subject))
        if unnamed:
            problems.append(f"it names {len(unnamed)} merge(s) not: " + ", ".join(unnamed[:12]) +
                            (" ..." if len(unnamed) > 12 else "") + " (say what they brought; internal names go "
                            "in a hidden <!-- covered: ... --> line)")
        last = self.git_out("log", "-1", "--format=%H", "--", path, repo=tree)
        if last:
            newer = [subject for shas, _, subject in (line.partition("\t") for line in self.git_out(
                "log", "--first-parent", "--format=%H %P%x09%s", f"{last}..HEAD", repo=tree).splitlines())
                     if subject.strip() and subject.strip() != f"Release {self.v}" and not brings_nothing(shas)
                     and not (len(shas.split()) > 2 and named(subject))]  # (a merge the note names is covered)
            if newer:
                problems.append(f"it is older than {len(newer)} commit(s): " + "; ".join(newer[:8]) +
                                (" ..." if len(newer) > 8 else "") + " (add what they brought, commit the note)")
        if problems:
            raise Stop(f"{path} on {self.branch}: " + "; ".join(problems))

    def run_merge(self):
        if not self.rev(f"refs/heads/{self.branch}"):
            raise Refused(f"no branch {self.branch}")
        result = self.git("merge", "--no-ff", "-m", f"Merge {self.branch}: release {self.v}",
                          f"refs/heads/{self.branch}", check=False)
        if result.rc != 0:
            if self.rev("MERGE_HEAD"):
                self.git("merge", "--abort", check=False)
            raise Stop(f"git merge {self.branch} into main failed (aborted, main unchanged):\n" +
                       tail(result.err or result.out))
        version = self.version_at(self.main_ref())
        if version != self.v:
            raise Stop(f"after the merge main is at {version}, not {self.v}")
        return f"main = {self.rev(self.main_ref())[:10]}"

    def run_tag(self):
        if self.version_at(self.main_ref()) != self.v:
            raise Stop(f"main is not at {self.v}")
        self.git("tag", "-a", self.tag, "-m", f"sandbox-ai {self.v}", self.main_ref())
        return f"{self.tag} = {self.local_tag()[:10]}"

    def push_gitea(self, force_tag=False):
        config, env = self.gitea_git()
        tag = ("+" if force_tag else "") + f"refs/tags/{self.tag}:refs/tags/{self.tag}"
        self.git("push", "-q", self.c["gitea_remote"], f"{self.main_ref()}:{self.main_ref()}", tag, config=config,
                 env=env, what="git push to Gitea")
        self.forget_remotes()

    def run_gitea_push(self):
        remote = self.remote_tag("gitea")
        if remote and remote != self.local_tag():
            raise Refused(f"Gitea's tag {self.tag} is another commit than the local one: --retag (when the local "
                          "one is right) or fix it by hand")
        self.push_gitea()
        return f"main and {self.tag} on Gitea"

    def run_github_push(self):
        remote = self.snapshot_sha()
        local = self.local_tag()
        if remote and self.github_tree(remote) != self.rev(f"{local}^{{tree}}"):
            raise Refused(f"GitHub's tag {self.tag} is another tree than the local tag: release.py {self.v} --retag "
                          "(after the fixes are merged on main)")
        if remote:  # (the tag there, its main not: an old run's state; the tag's commit becomes main again)
            raise Stop(f"GitHub's main lacks the snapshot {remote[:10]} that its tag {self.tag} names: fix by hand")
        snapshot = self.push_snapshot(local, f"Release {self.v} (snapshot of {self.tag} {{short}})",
                                      reuse=f"Release {self.v} (snapshot")
        self.snapshot = snapshot
        self.state.set(snapshot=snapshot, commit=local)
        return f"snapshot {snapshot[:10]} (tree of {local[:10]}) as GitHub's main; the tag after its green ci.yml"

    def push_snapshot(self, commit, message, reuse=None, delete_tag=False):
        """A snapshot of COMMIT's tree on top of GitHub's main - privacy-checked - pushed as GitHub's main (never as
        the tag: that is the stage ci's, after ci.yml). GitHub's main is the snapshot already when it has the tree
        and (REUSE given) a message starting with REUSE: nothing is pushed then. MESSAGE: {short} is COMMIT's short
        name. DELETE_TAG: GitHub's tag goes (--retag; it comes back on the new snapshot after its green ci.yml)."""
        config, env = self.github_git()
        url = self.github_git_url()
        self.git("fetch", "-q", "--no-tags", url, self.main_ref(), config=config, env=env, what="git fetch (GitHub)")
        github_main = self.rev("FETCH_HEAD")
        tree = self.rev(f"{commit}^{{tree}}")
        remote_tag = self.snapshot_sha()
        subject = self.git_out("log", "-1", "--format=%s", github_main)
        if self.rev(f"{github_main}^{{tree}}") == tree and (reuse is None or subject.startswith(reuse)):
            snapshot = github_main  # pushed before
        else:
            short = self.git_out("rev-parse", "--short=9", commit)
            identity = self.env({"GIT_AUTHOR_NAME": self.c["public_name"], "GIT_AUTHOR_EMAIL": self.c["public_email"],
                                 "GIT_COMMITTER_NAME": self.c["public_name"],
                                 "GIT_COMMITTER_EMAIL": self.c["public_email"]})
            snapshot = self.git_out("commit-tree", tree, "-p", github_main, "-m", message.format(short=short),
                                    env=identity)
        parents = self.git_out("rev-list", "--parents", "-n1", snapshot).split()[1:]
        if snapshot != github_main and (parents != [github_main] or self.rev(f"{snapshot}^{{tree}}") != tree):
            raise Stop("the snapshot commit is not a single commit on top of GitHub's main: nothing pushed")
        if snapshot != github_main:
            self.privacy_check(snapshot, github_main)
        refspecs = []
        if snapshot != github_main:
            refspecs.append(f"{snapshot}:{self.main_ref()}")
        if delete_tag and remote_tag and remote_tag != snapshot:
            refspecs.append(f":refs/tags/{self.tag}")
        if refspecs:
            self.git("push", "-q", url, *refspecs, config=config, env=env, what="git push to GitHub")
        self.forget_remotes()
        return snapshot

    def push_github_tag(self, snapshot):
        """GitHub's tag: SNAPSHOT (on GitHub's main, its ci.yml green). release.yml starts with it."""
        config, env = self.github_git()
        url = self.github_git_url()
        if not self.git_ok("cat-file", "-e", f"{snapshot}^{{commit}}"):
            self.git("fetch", "-q", "--no-tags", url, self.main_ref(), config=config, env=env,
                     what="git fetch (GitHub)")
        self.git("push", "-q", url, f"{snapshot}:refs/tags/{self.tag}", config=config, env=env,
                 what="git push of the tag to GitHub")
        self.forget_remotes()

    def privacy_check(self, snapshot, base):
        """`sandbox-ai privacy-check` of exactly what the push publishes: a scratch repository (sharing the main
        checkout's objects) whose only commit not on a remote branch is the snapshot."""
        repo = self.fresh_dir("privacy-check") / "repo"
        try:
            self.git("init", "-q", str(repo), repo=self.main)
            common = Path(self.git_out("rev-parse", "--git-common-dir"))
            objects = (common if common.is_absolute() else self.main / common).resolve() / "objects"
            (repo / ".git" / "objects" / "info" / "alternates").write_text(f"{objects}\n")
            self.git("update-ref", "refs/remotes/github/main", base, repo=repo)
            self.git("update-ref", "refs/heads/release", snapshot, repo=repo)
            self.git("symbolic-ref", "HEAD", "refs/heads/release", repo=repo)
            self.git("read-tree", "refs/heads/release", repo=repo)
            argv = [*self.c["privacy_check"], "--json", "--project", self.c["privacy_project"] or self.main.name]
            if self.c["privacy_rules_dir"]:
                argv += ["--rules-dir", str(expand(self.c["privacy_rules_dir"]))]
            result = self.run([*argv, str(repo)], cwd=self.main, check=False)
            try:
                reports = json.loads(result.out)
            except ValueError:
                raise Refused(f"privacy check gave no report (exit {result.rc}): nothing pushed\n" +
                              tail(result.err or result.out))
            refused = [report.get("refused") for report in reports if not report.get("checked")]
            if refused or result.rc == 2:
                raise Refused(f"privacy check REFUSED ({'; '.join(map(str, refused)) or 'exit 2'}): nothing pushed")
            findings = [finding for report in reports for finding in report.get("findings") or []]
            blocking = [f for f in findings if f.get("severity") == "block"]
            for finding in findings:
                if finding.get("severity") != "block":
                    self.out.warn(f"privacy check: {finding.get('where')}: [{finding.get('id')}] "
                                  f"{finding.get('reason')}")
            if blocking or result.rc != 0:
                lines = [f"{f.get('where')}: [{f.get('id')}] {f.get('reason')}" for f in blocking[:10]]
                raise Refused(f"privacy check: {len(blocking)} blocking finding(s) in the snapshot - nothing pushed "
                              "to GitHub:\n" + "\n".join("    " + line for line in lines))
        finally:
            shutil.rmtree(repo.parent, ignore_errors=True)

    def run_ci(self):
        if self.a.ci_from_main:
            return self.run_ci_from_main()
        snapshot = self.snapshot or self.github_snapshot()[0]
        if not snapshot:
            raise Stop(f"GitHub's main has no snapshot of {self.tag} (the stage github-push)")
        tag = self.snapshot_sha()
        if tag and tag != snapshot:
            raise Refused(f"GitHub's tag {self.tag} is another commit than the snapshot: release.py {self.v} --retag")
        if not tag:
            runs = self.wait_runs({"ci.yml": snapshot})
            self.stop_if_red(runs, f"then: scripts/release.py {self.v} --retag")
            self.out.line(f"  ci: ci.yml green - {self.tag} = {snapshot[:10]} to GitHub (release.yml starts)")
            self.push_github_tag(snapshot)
        runs = self.wait_runs({"ci.yml": snapshot, "release.yml": snapshot})
        if any(run.get("conclusion") != "success" for run in runs.values()):
            final = self.on_pypi_or_none()
            again = "--ci-from-main" if final and runs["release.yml"].get("conclusion") == "success" else "--retag"
            self.stop_if_red(runs, f"then: scripts/release.py {self.v} {again}" +
                             (f" (PyPI has {self.v}: the tag stays)" if final else ""))
        self.state.set(runs={name: run["id"] for name, run in runs.items()}, snapshot=snapshot)
        return f"release.yml #{runs['release.yml'].get('run_number')}, ci.yml #{runs['ci.yml'].get('run_number')}"

    def on_pypi_or_none(self):
        try:
            return self.on_pypi()
        except Stop:
            return None

    def wait_runs(self, wanted):
        """WANTED {workflow: commit}: waits until each one's run is completed; {workflow: run}."""
        start = time.monotonic()
        timeout, appear = int(self.c["ci_timeout_minutes"]) * 60, int(self.c["ci_appear_minutes"]) * 60
        last, seen = None, {}
        while True:
            runs = {name: self.find_run(name, sha) or self.run_seen(seen.get(name)) for name, sha in wanted.items()}
            seen.update({name: run for name, run in runs.items() if run})
            line = ", ".join(self.describe_run(name, run) for name, run in runs.items())
            if line != last:
                self.out.line(f"  ci: {line}")
                last = line
            if all(run and run.get("status") == "completed" for run in runs.values()):
                return runs
            waited = time.monotonic() - start
            if any(run is None for run in runs.values()) and waited > appear:
                missing = [f"{name} for {wanted[name][:10]}" for name, run in runs.items() if run is None]
                raise Stop(f"no run of {', '.join(missing)} after {appear // 60} min: did the push reach GitHub, are "
                           "Actions on?")
            if waited > timeout:
                raise Stop(f"CI did not finish in {timeout // 60} min: run release.py {self.v} again to keep waiting")
            self.sleep(int(self.c["ci_poll_seconds"]))

    def run_seen(self, run):
        """RUN (one found before) as GitHub has it now, by its id: the listing by commit leaves a queued run out now and
        then (2026-12-27: ci.yml #246 queued, then "not started", then "no run ... after 20 min"); None without one."""
        if not run or not run.get("id"):
            return None
        return self.gh_api(f"repos/{self.slug()}/actions/runs/{run['id']}") or run

    def stop_if_red(self, runs, then):
        red = [(name, run) for name, run in runs.items() if run.get("conclusion") != "success"]
        if red:
            names = []
            for name, run in red:
                names += self.report_failures(name, run)
            raise Stop(f"CI is red ({', '.join(names) or ', '.join(n for n, _ in red)}). Fix on a branch, merge into "
                       f"main, {then}")

    # -- --ci-from-main ---------------------------------------------------------------------------------------------
    def check_ci_from_main(self):
        """--ci-from-main: only for a version PyPI has, whose tag's release.yml is green and in local main."""
        try:
            on_pypi = self.on_pypi()
        except Stop as exc:
            raise Refused(f"--ci-from-main needs to know that PyPI has {self.v}: {exc}")
        if not on_pypi:
            raise Refused(f"--ci-from-main is for a version on PyPI; PyPI has no {self.v}: fix on a branch, merge into "
                          f"main, then: scripts/release.py {self.v} --retag")
        local = self.local_tag()
        if not local:
            raise Refused(f"no local tag {self.tag}")
        if not self.git_ok("merge-base", "--is-ancestor", local, self.main_ref()):
            raise Refused(f"local main does not contain the local tag {self.tag}")
        tag = self.snapshot_sha()
        if not tag:
            raise Refused(f"GitHub has no tag {self.tag}: --ci-from-main completes a tag pushed before")
        run = self.find_run("release.yml", tag)
        if not self.green(run):
            raise Refused(f"release.yml of {self.tag} is not green ({self.describe_run('release.yml', run)}): its "
                          "files are the release")

    def run_ci_from_main(self):
        """A privacy-checked snapshot of local main's tree on GitHub's main (the tag stays), its ci.yml green: the
        proof for a tag whose own ci.yml is red."""
        tag = self.snapshot_sha()
        release_run = self.find_run("release.yml", tag) if tag else None
        if not self.green(release_run):
            raise Stop(f"release.yml of {self.tag} is not green")
        sha = self.push_snapshot(self.main_ref(), f"Main after {self.v} (snapshot of main {{short}})")
        runs = self.wait_runs({"ci.yml": sha})
        self.stop_if_red(runs, f"then: scripts/release.py {self.v} --ci-from-main")
        changed = self.git_out("diff", "--name-only", tag, sha).splitlines()
        names = ", ".join(changed[:8]) + (f" (+{len(changed) - 8})" if len(changed) > 8 else "")
        self.out.line(f"  ci: main's snapshot {sha[:10]} differs from {self.tag} in {len(changed)} file(s)" +
                      (f": {names}" if changed else ""))
        self.state.set(ci_proof={"sha": sha, "run": runs["ci.yml"]["id"]},
                       runs={"release.yml": release_run["id"], "ci.yml": runs["ci.yml"]["id"]})
        return (f"release.yml #{release_run.get('run_number')} of {self.tag}, "
                f"ci.yml #{runs['ci.yml'].get('run_number')} of main's snapshot {sha[:10]}")

    def describe_run(self, name, run):
        if run is None:
            return f"{name} not started"
        text = f"{name} #{run.get('run_number')} {run.get('status')}"
        return text + (f" {run.get('conclusion')}" if run.get("status") == "completed" else "")

    def report_failures(self, workflow, run):
        """Print each failed job of RUN and its failing tests (the annotation the job writes, else its log)."""
        failed = [job for job in self.jobs(run) if job.get("conclusion") in BAD_CONCLUSIONS]
        names = []
        for job in failed:
            names.append(f"{workflow}: {job.get('name')}")
            self.out.line(f"  FAILED {workflow}: {job.get('name')} ({job.get('conclusion')})")
            lines = []
            annotations = self.gh_api(f"repos/{self.slug()}/check-runs/{job['id']}/annotations") or []
            for note in annotations:
                if note.get("annotation_level") == "failure":
                    lines += [row for row in strip_ansi(note.get("message") or "").splitlines() if row.strip()]
            if not lines:
                log = strip_ansi(self.gh_api(f"repos/{self.slug()}/actions/jobs/{job['id']}/logs", raw=True) or "")
                rows = [re.sub(r"^\S+Z ", "", row) for row in log.splitlines()]
                lines = [row for row in rows if re.search(r"(^|\s)(FAILED|ERROR) |##\[error\]", row)][-15:] or \
                    [row for row in rows if row.strip()][-8:]
            for row in lines[:15]:
                self.out.line("    " + row[:240])
        return names

    def release_run(self):
        snapshot = self.snapshot or self.snapshot_sha()
        run = self.find_run("release.yml", snapshot) if snapshot else None
        if not run or run.get("conclusion") != "success":
            raise Stop(f"release.yml of {self.tag} is not green (the stage ci)")
        return run

    def run_artifacts(self):
        videos = expand(str(self.c["videos_dir"]).replace("{version}", self.v))
        if not videos or not videos.is_dir() or not any(videos.glob("*.mp4")):
            raise Refused(f"videos_dir {videos} holds no rendered video (docs/video/make_video.py --series pages)")
        self.check_space("artifacts")
        run = self.release_run()
        self.state.set(artifacts_sums="pending", uploaded={})
        dist, packages = self.fresh_dir("dist"), self.fresh_dir("packages")
        shutil.rmtree(dist)  # (gh run download makes it)
        gh = [*self.gh_cmd, "run", "download", str(run["id"]), "-R", self.slug()]
        self.run([*gh, "-n", "dist", "-D", str(dist)], env=self.gh_env(), what="gh run download (dist)")
        self.run([*gh, "-p", "appimage-*", "-p", "macos-*", "-D", str(packages)], env=self.gh_env(),
                 what="gh run download (packages)")
        added = sorted(path for path in packages.glob("*/*") if path.is_file())
        have = self.dist_names() + [path.name for path in added]
        missing = self.assets.missing(have, self.v, by=self.assets.CI, signed=False)
        if missing:
            raise Stop(f"CI's files lack {', '.join(missing)} (run {run['id']}): nothing published")
        self.script("make_dist.py", "--sums-only", "--out", dist, "--add", *added, "--videos", videos,
                    "--sign", expand(self.c["signing_key"]), interactive=True)
        self.require_dist()
        check = self.script("release_check.py", self.v, "--dir", dist, "--work", self.fresh_dir("check-dist"),
                            check=False, timeout=3600)
        shutil.rmtree(self.workdir() / "check-dist", ignore_errors=True)
        if check.rc != 0:
            raise Stop(f"release_check.py --dir {dist}: NOT READY\n" + tail(check.out + check.err, 20))
        sums = hashlib.sha256((dist / self.assets.SUMS).read_bytes()).hexdigest()
        self.state.set(artifacts_sums=sums, artifacts_run=run["id"])
        return f"{len(self.dist_names())} files in {dist}, signed, checked"

    def require_dist(self):
        names = self.dist_names()
        missing = self.assets.missing(names, self.v)
        unknown = self.assets.unknown(names, self.v)
        if missing:
            raise Stop(f"dist/ lacks {', '.join(missing)}: nothing published")
        if unknown:
            raise Stop(f"dist/ holds files of no release {self.v}: {', '.join(unknown)}")
        return [self.dist() / name for name in names]

    def notes(self, source=None):
        args = ["--version", self.v] + (["--source", source] if source else [])
        text = self.script("release_notes.py", *args).out
        path = self.workdir() / f"notes-{'gitea' if source else 'github'}.md"
        path.write_text(text, encoding="utf-8")
        return path

    def run_github_draft(self):
        files = self.require_dist()
        notes = self.notes()
        self.script("publish_release.py", "--source", self.c["github_url"], "--tag", self.tag, "--draft",
                    "--notes-file", notes, *files, env=self.env({"SANDBOX_AI_TOKEN": self.gh_token()}), timeout=7200)
        self.mark_uploaded("github-draft")
        return f"draft {self.tag} with {len(files)} files"

    def run_osv(self, kind, source, token):
        self.check_space(f"{kind}-osv")
        work = self.fresh_dir(f"osv-{kind}")
        try:
            self.script("publish_osv.py", "--source", source, "--sign", expand(self.c["signing_key"]), "--work", work,
                        env=self.env({"SANDBOX_AI_TOKEN": token}), interactive=True, timeout=3600)
        finally:
            shutil.rmtree(work, ignore_errors=True)
        return f"osv-malicious refreshed at {source}"

    def run_github_osv(self):
        return self.run_osv("github", self.c["github_url"], self.gh_token())

    def release_check_source(self, kind, source, token, json_report=False):
        self.check_space(f"release_check of {kind}")
        work = self.fresh_dir(f"check-{kind}")
        args = [self.v, "--source", source, "--work", work] + (["--json"] if json_report else [])
        env = self.env({"SANDBOX_AI_TOKEN": token} if token else {})
        try:
            return self.script("release_check.py", *args, env=env, check=False, timeout=7200)
        finally:
            shutil.rmtree(work, ignore_errors=True)

    def run_github_publish(self):
        if not self.done_github_draft()[0]:
            raise Stop(f"GitHub's draft {self.tag} lacks files (the stage github-draft)")
        check = self.release_check_source("github", self.c["github_url"], self.gh_token())
        if check.rc != 0:
            raise Stop("release_check of GitHub's draft: NOT READY - not published\n" +
                       tail(check.out + check.err, 20))
        self.script("publish_release.py", "--source", self.c["github_url"], "--tag", self.tag, "--publish",
                    env=self.env({"SANDBOX_AI_TOKEN": self.gh_token()}))
        self.mark_uploaded("github-publish")
        return f"{self.tag} published on GitHub"

    def run_gitea_osv(self):
        return self.run_osv("gitea", self.gitea.source, self.gitea.token())

    def run_gitea_release(self):
        files = self.require_dist()
        notes = self.notes(self.gitea.source)
        token = self.gitea.token()
        self.script("publish_release.py", "--source", self.gitea.source, "--tag", self.tag, "--notes-file", notes,
                    *files, env=self.env({"SANDBOX_AI_TOKEN": token}), timeout=7200)
        check = self.release_check_source("gitea", self.gitea.source, token)
        if check.rc != 0:
            raise Stop("release_check of the Gitea release: NOT READY\n" + tail(check.out + check.err, 20))
        self.mark_uploaded("gitea-release")
        return f"{self.tag} published on Gitea, checked"

    def run_local_dist(self):
        """Every file a build here makes (make_dist.py: bundle, pyz, wheel, sdist, install.sh, the videos), from a
        clean clone of the tag, SHA256SUMS signed. The AppImages and disk images only GitHub's CI builds."""
        videos = expand(str(self.c["videos_dir"]).replace("{version}", self.v))
        if not videos or not videos.is_dir() or not any(videos.glob("*.mp4")):
            raise Refused(f"videos_dir {videos} holds no rendered video (docs/video/make_video.py --series pages)")
        self.check_space("local-dist")
        source = self.fresh_dir("source") / "sandbox-ai"
        dist = self.local_dist()
        shutil.rmtree(dist, ignore_errors=True)
        try:
            self.run(["git", "clone", "-q", "--shared", "--no-checkout", str(self.main), str(source)],
                     what="git clone (the tag, to build from)")
            self.git("-c", "advice.detachedHead=false", "checkout", "-q", self.tag, repo=source,
                     what=f"git checkout {self.tag} (the clone)")
            self.run([self.python, str(source / "scripts" / "make_dist.py"), "--out", str(dist), "--videos",
                      str(videos), "--sign", str(expand(self.c["signing_key"]))], cwd=source, what="make_dist.py",
                     interactive=True, timeout=7200)
        finally:
            shutil.rmtree(source.parent, ignore_errors=True)
        names = sorted(path.name for path in dist.iterdir() if path.is_file()) if dist.is_dir() else []
        unknown = self.assets.unknown(names, self.v)
        if unknown or self.assets.SUMS not in names:
            raise Stop(f"the build here gave {', '.join(unknown) or 'no SHA256SUMS'}: nothing published")
        self.state.set(local_sums=hashlib.sha256((dist / self.assets.SUMS).read_bytes()).hexdigest())
        return f"{len(names)} files in {dist}, signed"

    def run_gitea_partial(self):
        dist = self.local_dist()
        files = sorted(path for path in dist.iterdir() if path.is_file())
        lacking = self.assets.missing([path.name for path in files], self.v)
        notes = self.notes(self.gitea.source)
        token = self.gitea.token()
        self.script("publish_release.py", "--source", self.gitea.source, "--tag", self.tag, "--partial",
                    "--notes-file", notes, *files, env=self.env({"SANDBOX_AI_TOKEN": token}), timeout=7200)
        check = self.release_check_source("gitea", self.gitea.source, token, json_report=True)
        try:
            problems = json.loads(check.out).get("problems") or []
        except (ValueError, AttributeError):
            raise Stop("release_check of the Gitea release gave no report:\n" + tail(check.out + check.err))
        expected = {f"{name} is missing" for name in lacking}
        other = [problem for problem in problems if problem not in expected]
        if other:
            raise Stop("release_check of the partial Gitea release:\n" + "\n".join("    " + p for p in other))
        uploaded = dict(self.state.get("uploaded") or {})
        uploaded["gitea-partial"] = self.state.get("local_sums")
        self.state.set(uploaded=uploaded)
        return f"{self.tag} on Gitea with {len(files)} files, checked; lacks {', '.join(lacking) or 'nothing'}"

    def run_pypi(self):
        run = self.release_run()
        jobs = {job.get("name"): job for job in self.jobs(run)}
        job, gate = jobs.get("pypi"), jobs.get("ci-green")
        if job and job.get("conclusion") == "skipped" and gate and gate.get("conclusion") != "success":
            raise Stop(f"release.yml's job pypi: skipped (ci-green: {gate.get('conclusion')}) - PyPI lacks {self.v}. "
                       f"ci.yml is green now: re-run the failed jobs of release.yml #{run.get('run_number')}")
        if not job or job.get("conclusion") != "success":
            raise Stop(f"release.yml's job pypi: {job.get('conclusion') if job else 'not there'} - PyPI lacks {self.v}"
                       " (its trusted publisher, RELEASING.md)")
        deadline = time.monotonic() + int(self.c["pypi_wait_minutes"]) * 60
        while not self.on_pypi():
            if time.monotonic() > deadline:
                raise Stop(f"the pypi job succeeded but PyPI shows no {self.v}")
            self.sleep(30)
        return f"PyPI has {self.v}"

    def run_verify(self):
        reports, problems = {}, []
        for kind, source, token in (("github", self.c["github_url"], None),
                                    ("gitea", self.gitea.source, self.gitea.token())):
            check = self.release_check_source(kind, source, token, json_report=True)
            try:
                reports[kind] = json.loads(check.out)
            except ValueError:
                reports[kind] = None
                problems.append(f"{kind}: release_check gave no report:\n" + tail(check.out + check.err))
                continue
            problems += [f"{kind}: {problem}" for problem in reports[kind].get("problems") or []]
            if check.rc != 0 and not reports[kind].get("problems"):
                problems.append(f"{kind}: release_check: NOT READY")
        self.report = reports
        self.table(reports)
        if problems:
            raise Stop("not complete:\n" + "\n".join("    " + problem for problem in problems))
        self.state.set(verified=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"))
        return "every file on both, signed, working"

    # -- the table --------------------------------------------------------------------------------------------------
    def table(self, reports):
        names = self.assets.required(self.v)
        width = max(len(name) for name in names + ["osv-malicious"])
        self.out.line(f"{'file'.ljust(width)}  {'Gitea':<8}  GitHub")
        for name in names:
            cells = []
            for kind in ("gitea", "github"):
                report = reports.get(kind)
                row = next((r for r in (report or {}).get("files") or [] if r.get("name") == name), None)
                if row is None:
                    cells.append("?")
                elif not row.get("present"):
                    cells.append("MISSING")
                elif name == self.assets.SIGNATURE:
                    cells.append("signed" if (report.get("signature") or {}).get("state") == "good" else "BAD SIG")
                elif row.get("listed") is False or row.get("sha256") not in (None, "ok") or \
                        str(row.get("test") or "").startswith("FAILED"):
                    cells.append("BAD")
                else:
                    cells.append("ok")
            self.out.line(f"{name.ljust(width)}  {cells[0]:<8}  {cells[1]}")
        cells = []
        for kind in ("gitea", "github"):
            osv = (reports.get(kind) or {}).get("osv") or {}
            cells.append("ok" if osv.get("ok") else "MISSING")
        self.out.line(f"{'osv-malicious'.ljust(width)}  {cells[0]:<8}  {cells[1]}")
        cells = []
        for kind in ("gitea", "github"):
            info = (reports.get(kind) or {}).get("release") or {}
            cells.append("draft" if info.get("draft") else "latest" if info.get("latest") else
                         "published" if info else "?")
        self.out.line(f"{'release'.ljust(width)}  {cells[0]:<8}  {cells[1]}")
        try:
            pypi = "yes" if self.on_pypi() else "NO"
        except Stop:
            pypi = "?"
        self.out.line(f"PyPI {self.assets.PYPI_NAME} {self.v}: {pypi}")
        release_run, ci_run = self.ci_runs()
        self.out.line("CI: " + ", ".join(self.describe_run(name, run) for name, run in
                                         (("release.yml", release_run), ("ci.yml", ci_run))))

    # -- retag ------------------------------------------------------------------------------------------------------
    def retag(self):
        try:
            on_pypi = self.on_pypi()
        except Stop as exc:
            raise Refused(f"--retag needs to know that PyPI has no {self.v}: {exc}")
        if on_pypi:
            major, minor, patch = version_tuple(self.v)
            raise Refused(f"PyPI has {self.assets.PYPI_NAME} {self.v} already: a version on PyPI is final, its tag "
                          f"stays. Only ci.yml red: scripts/release.py {self.v} --ci-from-main; else bump: "
                          f"scripts/release.py {major}.{minor}.{patch + 1}")
        self.weekend_gate("--retag")
        old = self.local_tag()
        if not old:
            raise Refused(f"no tag {self.tag} to move: run release.py {self.v} without --retag")
        if self.version_at(self.main_ref()) != self.v:
            raise Refused(f"main is not at {self.v}")
        main = self.rev(self.main_ref())
        published = self.snapshot_sha() or self.ls_remote("github").get(self.main_ref()) or main
        if main == old and self.github_tree(published) == self.rev(f"{main}^{{tree}}"):
            raise Refused(f"nothing new on main since {self.tag}: merge the fixes first (a flaky job: re-run it on "
                          "GitHub, then release.py again)")
        if not self.git_ok("merge-base", "--is-ancestor", old, main):
            raise Refused(f"main does not contain {self.tag}'s commit: refusing to move the tag")
        if main != old:
            self.git("tag", "-f", "-a", self.tag, "-m", f"sandbox-ai {self.v}", self.main_ref())
        self.push_gitea(force_tag=True)
        local = self.local_tag()
        # GitHub: the new snapshot as main only, its old tag gone (PyPI has no X.Y.Z: nothing published from it); the
        # stage ci tags the snapshot once its ci.yml is green
        snapshot = self.push_snapshot(local, f"Release {self.v} (snapshot of {self.tag} {{short}})",
                                      reuse=f"Release {self.v} (snapshot", delete_tag=True)
        self.snapshot = snapshot
        self.state.set(snapshot=snapshot, commit=local)
        # (not dropped: "retagged" matches no upload, so the files of before count for nothing)
        self.state.drop("runs", "ci_proof")
        self.state.set(artifacts_sums="retagged", uploaded={}, retags=int(self.state.get("retags") or 0) + 1)
        self._cache.clear()
        self.out.step("retag", "done", f"{self.tag} = {main[:10]} on Gitea, snapshot {snapshot[:10]} on GitHub's main")

    # -- the commands -----------------------------------------------------------------------------------------------
    def stage_text(self, text):
        return text.format(v=self.v, branch=self.branch, tag=self.tag)

    def stages(self):
        """(name, writes to GitHub, text) of this run: every stage, or with --gitea-only those without GitHub."""
        if not self.a.gitea_only:
            return STAGES
        known = {name: (name, github, text) for name, github, text in STAGES}
        return [known.get(name) or (name, False, LOCAL_STAGES[name]) for name in GITEA_ONLY]

    def execute(self):
        error = hint = None
        code = 0
        restore = None
        try:
            if not VERSION.fullmatch(self.v):
                raise Refused(f"the version is X.Y.Z, not {self.v!r}")
            self.main = self.find_main()
            readonly = self.a.status or self.a.dry_run
            state_dir = expand(self.c["state_dir"])
            self.state = State(state_dir / f"{self.v}.json", writable=not readonly)
            self.state.data["version"] = self.v
            if not readonly:
                state_dir.mkdir(parents=True, exist_ok=True)
                self.out.log = state_dir / f"{self.v}.log"
                restore = self.signals()
            if self.a.status:
                self.preflight(status=True)
                return self.status()
            self.preflight()
            if self.a.dry_run:
                return self.plan()
            lock = self.lock(state_dir)
            if self.a.retag:
                self.retag()
            elif self.a.ci_from_main:
                self.check_ci_from_main()
            for name, github, text in self.stages():
                if name != "verify":
                    ok, detail = self.done(name)
                    if ok:
                        self.out.step(name, "skip", detail)
                        self.finished.append(name)
                        continue
                if github:
                    self.weekend_gate(name)
                self.out.step(name, "run", self.stage_text(text))
                try:
                    detail = getattr(self, "run_" + name.replace("-", "_"))()
                except Stop:
                    self.out.step(name, "FAIL")
                    raise
                self.forget_remotes()
                self.out.step(name, "done", detail or "")
                self.finished.append(name)
            if self.a.gitea_only:
                self.finished = [name for name in self.finished if name not in LOCAL_STAGES]
                raise Waiting("--gitea-only: GitHub and PyPI follow on Saturday or Sunday. " + self.progress())
            self.out.line(f"sandbox-ai {self.v}: COMPLETE - Gitea, GitHub, PyPI, osv-malicious")
            del lock
        except Waiting as exc:
            code, error = exc.code, str(exc)
            hint = f"Saturday or Sunday: scripts/release.py {self.v} (--any-day: with the human's go)" + \
                ("" if self.a.gitea_only else f"; Gitea today: scripts/release.py {self.v} --gitea-only")
        except Stop as exc:
            code, error = exc.code, str(exc)
            if code == 1 and not self.a.status and not self.a.dry_run and "--retag" not in error \
                    and "--ci-from-main" not in error:
                hint = f"fix it, then: scripts/release.py {self.v} (it continues where it stopped)"
        except KeyboardInterrupt:
            code, error = 130, "interrupted (Ctrl-C): run the same command again to continue"
        finally:
            try:
                self.gitea.close()
            except (Stop, KeyboardInterrupt, OSError) as exc:
                self.out.warn(f"the temporary Gitea token may be left: {exc} (Gitea, Settings > Applications)")
            if self._gh_config:
                shutil.rmtree(self._gh_config, ignore_errors=True)
            if restore:
                restore()
        self.out.finish(error, hint)
        return code

    def signals(self):
        """SIGTERM ends the run like Ctrl-C does: the finally blocks (the Gitea token) run."""
        def stop(number, frame):
            raise KeyboardInterrupt
        try:
            previous = signal.signal(signal.SIGTERM, stop)
        except ValueError:  # (not the main thread)
            return None
        return lambda: signal.signal(signal.SIGTERM, previous)

    def lock(self, state_dir):
        try:
            import fcntl
        except ImportError:
            return None
        stream = open(state_dir / f"{self.v}.lock", "w")
        try:
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            stream.close()
            raise Refused(f"another release.py {self.v} runs")
        return stream

    def plan(self):
        pending = False
        for name, github, text in STAGES:
            if not pending and name != "verify":
                ok, detail = self.done(name)
                if ok:
                    self.out.step(name, "skip", detail)
                    continue
            pending = True
            later = " (GitHub: Saturday/Sunday only)" if github and not self.weekend() and not self.a.any_day else ""
            self.out.step(name, "plan", self.stage_text(text) + later)
        self.out.line("dry run: nothing was changed")
        return 0

    def status(self):
        missing = []
        for name, _, text in STAGES[:-1]:
            try:
                ok, detail = self.done(name)
            except Stop as exc:
                ok, detail = False, str(exc)
            if name == "artifacts" and not ok:
                continue  # (a local folder: nothing an audit of the release needs)
            mark = "ok" if ok else "TODO"
            if name == "gitea-release" and not ok:
                document, _ = self.release_files("gitea")
                mark = "PARTIAL" if document is not None and not document.get("draft") else mark
            self.out.step(name, mark, detail)
            if not ok:
                missing.append(name)
        names = self.assets.required(self.v)
        width = max(len(name) for name in names)
        self.out.line(f"{'file'.ljust(width)}  {'Gitea':<8}  GitHub   (by name; the full check: release.py {self.v})")
        files = {kind: self.release_files(kind) for kind in ("gitea", "github")}
        for name in names:
            cells = []
            for kind in ("gitea", "github"):
                document, assets = files[kind]
                asset = assets.get(name)
                cells.append("-" if document is None else "MISSING" if asset is None else
                             "draft" if document.get("draft") else "ok")
            self.out.line(f"{name.ljust(width)}  {cells[0]:<8}  {cells[1]}")
        if missing:
            self.out.line(f"sandbox-ai {self.v}: NOT COMPLETE - {', '.join(missing)}")
            return 1
        self.out.line(f"sandbox-ai {self.v}: complete (tags, snapshot, CI, both releases, osv-malicious, PyPI)")
        return 0


def parse_args(argv):
    parser = argparse.ArgumentParser(prog="release.py", description=__doc__.split("\n\n")[0])
    parser.add_argument("version", help="X.Y.Z")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--status", action="store_true", help="only report (read-only)")
    mode.add_argument("--dry-run", action="store_true", help="print the plan, change nothing")
    mode.add_argument("--retag", action="store_true",
                      help="move both tags to main (after fixes for a red CI); refused once PyPI has X.Y.Z")
    mode.add_argument("--gitea-only", action="store_true",
                      help="Gitea any day: a partial Gitea release of the files built here; GitHub and PyPI wait")
    parser.add_argument("--ci-from-main", action="store_true",
                        help="X.Y.Z on PyPI, its tag's ci.yml red: a green ci.yml of main's snapshot stands in (the "
                             "tag and its files stay)")
    parser.add_argument("--from-branch", metavar="BRANCH", help="the work branch (default work/X.Y.Z)")
    parser.add_argument("--any-day", action="store_true", help="publish on GitHub on a weekday too")
    parser.add_argument("--config", metavar="FILE", help=f"default $SANDBOX_AI_RELEASE_CONFIG, else {DEFAULT_CONFIG}")
    args = parser.parse_args(argv)
    if args.retag and args.ci_from_main:
        parser.error("--retag and --ci-from-main exclude each other")
    return args


def main(argv=None, runner=None, http=None, clock=None, sleep=None, stream=None):
    args = parse_args(argv)
    stream = stream or sys.stdout
    try:
        config, warnings = load_config(args.config)
    except Stop as exc:
        print(f"ERROR: {exc}", file=stream)
        return exc.code
    driver = Driver(args, config, runner or real_runner, http or real_http, clock or datetime.datetime.now,
                    sleep or time.sleep, stream)
    for text in warnings:
        driver.out.warn(text)
    return driver.execute()


if __name__ == "__main__":
    sys.exit(main())
