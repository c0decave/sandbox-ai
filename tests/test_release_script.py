"""scripts/release.py: the release driver, end to end against fakes - real Git on temporary repositories (the main
checkout, a work branch's worktree, a bare "Gitea" and a bare "GitHub"), a fake `gh`, fakes of the release scripts,
of the privacy check and of the HTTP APIs (Gitea's token and release endpoints, PyPI). Nothing here reaches a real
server, a real token or a real signing key.
"""
import base64
import datetime
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import urllib.parse

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "release.py"
spec = importlib.util.spec_from_file_location("release_driver", SCRIPT)
release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)

V, OLD = "0.2.84", "0.2.83"
TAG = f"v{V}"
SLUG = "c0decave/sandbox-ai"
GITHUB = "https://github.com/c0decave/sandbox-ai"
GITEA = "http://localhost:3000"
GITEA_SOURCE = f"{GITEA}/owner/sandbox-ai"
GH_TOKEN = "ghp_" + "A1b2C3d4E5f6G7h8I9j0" * 2
GITEA_USER, GITEA_PASS = "alice", "Pa55-w0rd-very-secret"
# (the token and login shapes are put together at run time: this file itself must pass the privacy check of a push)
LOGIN = GITEA_USER + ":" + GITEA_PASS + "@"
SATURDAY = datetime.datetime(2026, 12, 19, 10, 0)
WEDNESDAY = datetime.datetime(2026, 12, 16, 10, 0)
ASSETS = release.load_module(ROOT / "sandbox" / "release_assets.py", "release_assets_for_test")
REQUIRED = ASSETS.required(V)
WRITE_GIT = {"commit", "merge", "tag", "push", "commit-tree", "update-ref", "reset", "checkout", "stash", "clean",
             "rm", "add", "fetch", "init", "read-tree", "symbolic-ref"}


def git(cwd, *args, env=None):
    done = subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True, env=env)
    assert done.returncode == 0, done.stderr
    return done.stdout.strip()


def write_version(root, version):
    (root / "sandbox").mkdir(parents=True, exist_ok=True)
    (root / "sandbox" / "agent_sandbox.py").write_text(f'import os\n\n__version__ = "{version}"\n')
    app = root / "projects" / "sandbox-ai-app" / "sandbox_ai_app"
    app.mkdir(parents=True, exist_ok=True)
    (app / "__init__.py").write_text(f'__version__ = "{version}"  # the same as sandbox-ai\n')


def now_iso():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class World:
    """The fake outside world, and the recorder of what the driver did to it."""

    def __init__(self, tmp):
        self.tmp = tmp
        self.events = []          # (kind, detail) of every action that changes something
        self.calls = []           # every argv / HTTP call
        self.fail = {}            # event name -> (exit code, stderr) for its next call (removed when used)
        self.interrupt = set()    # event names that raise KeyboardInterrupt
        self.interrupt_when = None  # (kind, detail) -> True: that event raises KeyboardInterrupt (once)
        self.ci_outcome = {"release.yml": "success", "ci.yml": "success"}
        self.pypi_gate = "success"  # release.yml's job ci-green (ci.yml of the commit green): pypi needs it
        self.runs = {}            # (workflow, sha) -> run document
        self.pending = {}         # workflow -> how many more queries see its new run in progress
        self.hidden = {}          # workflow -> how many more listings leave its started run out (GitHub's listing does)
        self.polls = []           # (workflow, sha, status seen, GitHub's tag then or "")
        self.run_ids = iter(range(1000, 10**6))
        self.failed_jobs = []     # [(name, annotation text or None, log text)]
        self.releases = {"github": {}, "gitea": {}}   # kind -> tag -> {"draft", "assets": {name: time}}
        self.pypi = set()
        self.tokens = {}          # gitea token id -> (name, value)
        self.token_ids = iter(range(1, 1000))
        self.privacy_findings = []
        self.skip_download = set()  # file names gh run download leaves out
        self.gen_skills_rc = 0
        self.seen_tokens = []     # SANDBOX_AI_TOKEN values the scripts got
        self.privacy_saw = []

    # -- helpers ----------------------------------------------------------------------------------------------------
    def event(self, kind, detail=""):
        if kind in self.interrupt:
            self.interrupt.discard(kind)
            raise KeyboardInterrupt
        if self.interrupt_when and self.interrupt_when(kind, detail):
            self.interrupt_when = None
            raise KeyboardInterrupt
        failure = self.fail.pop(kind, None)
        if failure is not None:
            return failure
        self.events.append((kind, detail))
        return None

    def kinds(self):
        return [kind for kind, _ in self.events]

    def source_kind(self, url):
        return "github" if "github.com" in url else "gitea"

    def github_repo(self):
        return self.tmp / "github.git"

    def osv_release(self, kind):
        return self.releases[kind].get("osv-malicious")

    # -- the runner -------------------------------------------------------------------------------------------------
    def runner(self, argv, cwd=None, env=None, input=None, timeout=None, interactive=False):
        argv = [str(word) for word in argv]
        self.calls.append(("run", argv))
        tool = Path(argv[0]).name
        if tool == "git":
            return self.git(argv, cwd, env, input)
        if tool == "gh-fake":
            return self.gh(argv[1:], env)
        if tool == "privacy-fake":
            return self.privacy(argv[1:])
        if argv[1:2] == [str(ROOT / "sandbox" / "privacy.py")]:  # the real privacy check
            done = subprocess.run(argv, cwd=cwd, env=env, capture_output=True, text=True, timeout=300)
            self.events.append(("privacy-check-real", str(done.returncode)))
            return release.Result(done.returncode, done.stdout, done.stderr)
        if tool == "py-fake":
            return self.script(Path(argv[1]).name, argv[1], argv[2:], env)
        raise AssertionError(f"unexpected command {argv}")

    def git(self, argv, cwd, env, input):
        # the subcommand: the first word after -C DIR / -c KEY=VALUE
        sub, words = "", argv[1:]
        index = 0
        while index < len(words):
            if words[index] in ("-C", "-c"):
                index += 2
                continue
            if words[index].startswith("-"):
                index += 1
                continue
            sub = words[index]
            break
        if sub in ("push", "merge", "tag", "commit") and (sub != "tag" or "-a" in words or "-f" in words):
            failure = self.event(f"git-{sub}", " ".join(words[index + 1:]))
            if failure:
                return release.Result(failure[0], "", failure[1])
        done = subprocess.run(argv, cwd=cwd, env=env, input=input, capture_output=True, text=True)
        return release.Result(done.returncode, done.stdout, done.stderr)

    # -- gh ---------------------------------------------------------------------------------------------------------
    def gh(self, args, env):
        assert env.get("GH_TOKEN") == GH_TOKEN and env.get("GH_HOST") == "github.com"
        assert env.get("GH_CONFIG_DIR") and "hosts.yml" not in os.listdir(env["GH_CONFIG_DIR"])
        if args[:2] == ["run", "download"]:
            return self.download(args[2:])
        assert args[0] == "api", args
        path = args[1]
        assert not any(word in ("-X", "--method", "-f", "-F", "--input") for word in args), args
        url = urllib.parse.urlsplit(path)
        query = dict(urllib.parse.parse_qsl(url.query))
        parts = url.path.split("/")
        assert "/".join(parts[:3]) == f"repos/{SLUG}", path
        rest = parts[3:]
        if rest[:2] == ["actions", "workflows"]:
            found = self.workflow_runs(rest[2], query)
            if found and found[0]["status"] != "completed" and self.hidden.get(rest[2]) and \
                    self.runs[(rest[2], query["head_sha"])].get("_listed"):
                self.hidden[rest[2]] -= 1
                return self.ok({"workflow_runs": []})
            if found:
                self.runs[(rest[2], query["head_sha"])]["_listed"] = True
            return self.ok({"workflow_runs": found})
        if rest[:2] == ["actions", "runs"] and len(rest) == 3:
            return self.ok(dict(self.run_by_id(int(rest[2]))))
        if rest[:2] == ["actions", "runs"] and rest[3] == "jobs":
            return self.ok({"jobs": self.jobs(int(rest[2])) if query.get("page", "1") == "1" else []})
        if rest[0] == "check-runs" and rest[2] == "annotations":
            job = self.job_by_id(int(rest[1]))
            text = job.get("_annotation")
            return self.ok([{"annotation_level": "failure", "title": "pytest failed", "message": text}] if text else [])
        if rest[:2] == ["actions", "jobs"] and rest[3] == "logs":
            return release.Result(0, self.job_by_id(int(rest[2]))["_log"], "")
        if rest[0] == "releases":
            if rest[1:2] == ["tags"]:
                found = self.releases["github"].get(rest[2])
                if found is None or found["draft"]:
                    return release.Result(1, "", "gh: Not Found (HTTP 404)")
                return self.ok(self.release_doc("github", rest[2], found))
            return self.ok([self.release_doc("github", tag, item) for tag, item in self.releases["github"].items()])
        if rest[0] == "commits":
            tree = git(self.github_repo(), "rev-parse", f"{rest[1]}^{{tree}}")
            message = git(self.github_repo(), "log", "-1", "--format=%B", rest[1])
            return self.ok({"sha": rest[1], "commit": {"tree": {"sha": tree}, "message": message}})
        if rest[0] == "compare":
            base, head = rest[1].split("...")
            repo = self.github_repo()
            if base == head:
                return self.ok({"status": "identical"})
            ancestor = subprocess.run(["git", "-C", str(repo), "merge-base", "--is-ancestor", base, head]).returncode
            return self.ok({"status": "ahead" if ancestor == 0 else "diverged"})
        raise AssertionError(f"unexpected gh api {path}")

    def ok(self, document):
        return release.Result(0, json.dumps(document), "")

    def workflow_runs(self, workflow, query):
        """A run starts for a push: release.yml for GitHub's tag, ci.yml for GitHub's main; once started it is found
        by its commit (also after main moved on)."""
        sha = query["head_sha"]
        tag_sha = subprocess.run(["git", "-C", str(self.github_repo()), "rev-parse", "-q", "--verify",
                                  f"refs/tags/{TAG}^{{commit}}"], capture_output=True, text=True).stdout.strip()
        key = (workflow, sha)
        if key not in self.runs:
            main_sha = git(self.github_repo(), "rev-parse", "refs/heads/main")
            wanted = tag_sha if workflow == "release.yml" else main_sha
            if sha != wanted:
                self.polls.append((workflow, sha, None, tag_sha))
                return []
            conclusion = self.ci_outcome[workflow]
            number = next(self.run_ids)
            jobs = [{"id": number * 10 + 1, "name": "build", "status": "completed", "conclusion": "success"}]
            if workflow == "release.yml":
                gate = self.pypi_gate if conclusion == "success" else "skipped"
                jobs.append({"id": number * 10 + 9, "name": "ci-green", "status": "completed", "conclusion": gate})
                jobs.append({"id": number * 10 + 2, "name": "pypi", "status": "completed",
                             "conclusion": "success" if gate == "success" else "skipped"})
            if conclusion != "success":
                for offset, (name, annotation, log) in enumerate(self.failed_jobs):
                    jobs.append({"id": number * 10 + 3 + offset, "name": name, "status": "completed",
                                 "conclusion": "failure", "_annotation": annotation, "_log": log})
            self.runs[key] = {"id": number, "run_number": number, "status": "in_progress", "conclusion": None,
                              "head_sha": sha, "event": "push", "head_branch": TAG if workflow == "release.yml"
                              else "main", "name": workflow, "_jobs": jobs, "_conclusion": conclusion}
        run = self.runs[key]
        if run["status"] != "completed":
            if self.pending.get(workflow):
                self.pending[workflow] -= 1
            else:
                run.update(status="completed", conclusion=run["_conclusion"])
                if workflow == "release.yml" and run["conclusion"] == "success" and \
                        self.pypi_gate == "success":
                    self.pypi.add(V)
        self.polls.append((workflow, sha, run["status"], tag_sha))
        return [dict(run)]

    def run_by_id(self, number):
        return next(run for run in self.runs.values() if run["id"] == number)

    def jobs(self, number):
        return self.run_by_id(number)["_jobs"]

    def job_by_id(self, number):
        return next(job for run in self.runs.values() for job in run["_jobs"] if job["id"] == number)

    def download(self, args):
        number = int(args[0])
        assert self.run_by_id(number)["name"] == "release.yml"
        assert args[1:3] == ["-R", SLUG]
        out = Path(args[args.index("-D") + 1])
        failure = self.event("download", " ".join(args[3:]))
        if failure:
            return release.Result(failure[0], "", failure[1])
        if "-n" in args:
            out.mkdir(parents=True)
            for name in (ASSETS.INSTALLER, ASSETS.PYZ, ASSETS.wheel(V), ASSETS.sdist(V),
                         ASSETS.bundle(V), "SHA256SUMS"):
                if name not in self.skip_download:
                    (out / name).write_text(f"{name} of {V}\n")
        else:
            for kind, arch, name in [("appimage", a, ASSETS.appimage(a)) for a in ASSETS.APPIMAGE_ARCHES] + \
                                    [("macos", a, ASSETS.dmg(a)) for a in ASSETS.MACOS_ARCHES]:
                if name in self.skip_download:
                    continue
                folder = out / f"{kind}-{arch}"
                folder.mkdir(parents=True, exist_ok=True)
                (folder / name).write_text(f"{name}\n")
        return release.Result(0, "", "")

    # -- privacy check ----------------------------------------------------------------------------------------------
    def privacy(self, args):
        assert args[:1] == ["--json"]
        repo = Path(args[-1])
        published = git(repo, "rev-list", "--branches", "--not", "--remotes").split()
        self.privacy_saw.append(published)
        findings = [{"where": "x", "path": "f", "id": "host-email", "severity": "block", "reason": "your e-mail",
                     "line": "***"}] if self.privacy_findings else []
        report = [{"repository": str(repo), "checked": True, "refused": None, "rules": ["built-in"], "scanned": 1,
                   "notes": [], "findings": findings}]
        failure = self.event("privacy-check")
        if failure:
            return release.Result(2, "", failure[1])
        return release.Result(1 if findings else 0, json.dumps(report), "")

    # -- the release scripts ----------------------------------------------------------------------------------------
    def script(self, name, path, args, env):
        token = env.get("SANDBOX_AI_TOKEN")
        if token:
            self.seen_tokens.append(token)
        if name == "bump_version.py":
            root = Path(path).parents[1]
            failure = self.event("bump", args[-1])
            if failure:
                return release.Result(failure[0], "", failure[1])
            write_version(root, args[args.index("--set") + 1])
            return release.Result(0, args[-1] + "\n", "")
        if name == "gen_skills.py":
            failure = self.event("gen-skills")
            if failure:
                return release.Result(failure[0], "", failure[1])
            return release.Result(self.gen_skills_rc, "", "skills differ" if self.gen_skills_rc else "")
        if name == "pin_age.py":  # (the reviewed agent pins: none further behind than 14 days)
            assert "--check" in args
            failure = self.event("pin-age")
            if failure:
                return release.Result(failure[0], failure[1] + "\n", "")
            return release.Result(0, "ok    claude 2.1.346\n", "")
        if name == "release_notes.py":
            return release.Result(0, f"# sandbox-ai {args[args.index('--version') + 1]}\n", "")
        if name == "make_dist.py":
            return self.make_dist(args)
        if name == "release_check.py":
            return self.release_check(args, token)
        if name == "publish_release.py":
            return self.publish_release(args, token)
        if name == "publish_osv.py":
            kind = self.source_kind(args[args.index("--source") + 1])
            self.check_token(kind, token)
            assert "--sign" in args and "--work" in args
            failure = self.event(f"osv-{kind}")
            if failure:
                return release.Result(failure[0], "", failure[1])
            item = self.releases[kind].setdefault("osv-malicious", {"draft": False, "assets": {}})
            item["assets"] = {"osv-malicious.json": now_iso(), "osv-malicious.json.sig": now_iso()}
            return release.Result(0, "", "publish_osv: published\n")
        raise AssertionError(f"unexpected script {name}")

    def check_token(self, kind, token):
        if kind == "github":
            assert token == GH_TOKEN
        else:
            assert token in [value for _, value in self.tokens.values()], "the Gitea script got no live token"

    def make_dist(self, args):
        assert "--sign" in args and "--videos" in args
        out = Path(args[args.index("--out") + 1])
        if "--sums-only" not in args:  # a build here (--gitea-only): every file but the ones only CI builds
            failure = self.event("make-dist-local")
            if failure:
                return release.Result(failure[0], "", failure[1])
            out.mkdir(parents=True, exist_ok=True)
            for name in (ASSETS.INSTALLER, ASSETS.PYZ, ASSETS.wheel(V), ASSETS.sdist(V), ASSETS.bundle(V),
                         ASSETS.VIDEOS):
                (out / name).write_text(f"{name} built here\n")
            names = sorted(p.name for p in out.iterdir())
            (out / "SHA256SUMS").write_text("".join(
                f"{hashlib.sha256((out / n).read_bytes()).hexdigest()}  {n}\n" for n in names))
            (out / "SHA256SUMS.sig").write_text("signature\n")
            return release.Result(0, "", "")
        failure = self.event("make-dist")
        if failure:
            return release.Result(failure[0], "", failure[1])
        index = args.index("--add") + 1
        while index < len(args) and not args[index].startswith("--"):
            source = Path(args[index])
            (out / source.name).write_bytes(source.read_bytes())
            index += 1
        (out / ASSETS.VIDEOS).write_text("videos\n")
        names = sorted(p.name for p in out.iterdir() if p.name not in ("SHA256SUMS", "SHA256SUMS.sig"))
        (out / "SHA256SUMS").write_text("".join(
            f"{hashlib.sha256((out / n).read_bytes()).hexdigest()}  {n}\n" for n in names))
        (out / "SHA256SUMS.sig").write_text("signature\n")
        return release.Result(0, "", "")

    def release_check(self, args, token):
        if "--dir" in args:
            failure = self.event("check-dir")
            return release.Result(failure[0], "", failure[1]) if failure else release.Result(0, "READY\n", "")
        source = args[args.index("--source") + 1]
        kind = self.source_kind(source)
        if kind == "gitea":
            self.check_token(kind, token)
        failure = self.event(f"check-{kind}", "json" if "--json" in args else "")
        if failure:
            return release.Result(failure[0], failure[1], "")
        item = self.releases[kind].get(TAG)
        if item is None or (item["draft"] and not token):
            return release.Result(1, f"release_check: no release {TAG} at {source}\n", "")
        names = item["assets"]
        osv = self.osv_release(kind)
        problems = [f"{n} is missing" for n in REQUIRED if n not in names]
        if not osv:
            problems.append("the release osv-malicious is missing")
        rows = [{"name": n, "present": n in names, "listed": n in names if n not in ("SHA256SUMS", "SHA256SUMS.sig")
                 else None, "sha256": "ok" if n in names else None, "test": "ok: fine" if n in names else None}
                for n in REQUIRED]
        report = {"version": V, "ready": not problems, "problems": problems, "ci": False, "tried": True,
                  "signature": {"state": "good", "signer": "SHA256:fake"}, "files": rows,
                  "release": {"tag": TAG, "draft": item["draft"], "latest": True, "source": source},
                  "osv": {"ok": bool(osv), "entries": 5, "generated": now_iso(), "age_days": 0,
                          "signer": "SHA256:fake", "problem": None if osv else "missing"}}
        text = json.dumps(report) if "--json" in args else ("sandbox-ai %s: %s\n" % (V, "READY" if not problems
                                                                                     else "NOT READY"))
        return release.Result(0 if not problems else 1, text, "")

    def publish_release(self, args, token):
        source = args[args.index("--source") + 1]
        kind = self.source_kind(source)
        self.check_token(kind, token)
        assert args[args.index("--tag") + 1] == TAG
        if "--publish" in args:
            failure = self.event(f"publish-{kind}")
            if failure:
                return release.Result(failure[0], "", failure[1])
            item = self.releases[kind][TAG]
            assert all(name in item["assets"] for name in REQUIRED)
            item["draft"] = False
            return release.Result(0, "", "")
        files = [Path(word) for word in args if os.path.isfile(word) and not word.endswith(".md")]
        failure = self.event(f"upload-{kind}" + ("-draft" if "--draft" in args else ""))
        if failure:
            return release.Result(failure[0], "", failure[1])
        item = self.releases[kind].setdefault(TAG, {"draft": True, "assets": {}})
        for path in files:
            item["assets"][path.name] = now_iso()
        if "--draft" not in args:
            item["draft"] = False
        return release.Result(0, "", "")

    def release_doc(self, kind, tag, item):
        return {"id": abs(hash(tag)) % 10**6, "tag_name": tag, "draft": item["draft"],
                "prerelease": tag == "osv-malicious",
                "assets": [{"name": name, "updated_at": when, "created_at": when, "state": "uploaded", "size": 10}
                           for name, when in item["assets"].items()]}

    # -- HTTP -------------------------------------------------------------------------------------------------------
    def http(self, method, url, headers=None, body=None, timeout=60):
        headers = headers or {}
        self.calls.append(("http", method, url))
        split = urllib.parse.urlsplit(url)
        if split.hostname == "pypi.org":
            assert method == "GET" and "Authorization" not in headers
            match = re.fullmatch(r"/pypi/sandbox-ai-app/([^/]+)/json", split.path)
            return (200, b"{}") if match and match[1] in self.pypi else (404, b"")
        assert url.startswith(GITEA + "/api/v1/"), url
        expected = "Basic " + base64.b64encode(f"{GITEA_USER}:{GITEA_PASS}".encode()).decode()
        assert headers.get("Authorization") == expected
        path = split.path[len("/api/v1"):]
        if method == "POST" and path == f"/users/{GITEA_USER}/tokens":
            number = next(self.token_ids)
            value = hashlib.sha1(str(number).encode()).hexdigest()
            name = json.loads(body)["name"]
            self.tokens[number] = (name, value)
            self.events.append(("gitea-token", name))
            return 201, json.dumps({"id": number, "name": name, "sha1": value}).encode()
        if method == "DELETE" and path.startswith(f"/users/{GITEA_USER}/tokens/"):
            number = int(path.rsplit("/", 1)[1])
            self.tokens.pop(number, None)
            self.events.append(("gitea-token-deleted", str(number)))
            return 204, b""
        assert method == "GET", (method, url)
        prefix = "/repos/owner/sandbox-ai/releases"
        if path.startswith(prefix + "/tags/"):
            tag = path[len(prefix + "/tags/"):]
            item = self.releases["gitea"].get(tag)
            if item is None or item["draft"]:
                return 404, b""
            return 200, json.dumps(self.release_doc("gitea", tag, item)).encode()
        if path == prefix:
            listing = [self.release_doc("gitea", t, i) for t, i in self.releases["gitea"].items()]
            return 200, json.dumps(listing).encode()
        raise AssertionError(f"unexpected Gitea call {method} {url}")


@pytest.fixture
def world(tmp_path, monkeypatch):
    gitconfig = tmp_path / "gitconfig"
    gitconfig.write_text("[user]\n\tname = Private Person\n\temail = private@example.invalid\n"
                         "[init]\n\tdefaultBranch = main\n[advice]\n\tdetachedHead = false\n")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(gitconfig))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    for name in ("GH_TOKEN", "GITHUB_TOKEN", "SANDBOX_AI_TOKEN"):
        monkeypatch.delenv(name, raising=False)
    main = tmp_path / "main"
    main.mkdir()
    git(main, "init", "-q")
    write_version(main, OLD)
    (main / "docs" / "releases").mkdir(parents=True)
    (main / "docs" / "releases" / f"v{OLD}.md").write_text(f"# sandbox-ai {OLD}\n")
    (main / "docs" / "releases" / f"v{V}.md").write_text(f"# sandbox-ai {V}\n")
    (main / "README.md").write_text("private history\n")
    git(main, "add", "-A")
    git(main, "commit", "-q", "-m", "private start")
    git(main, "tag", "-a", f"v{OLD}", "-m", f"sandbox-ai {OLD}")
    git(main, "init", "-q", "--bare", str(tmp_path / "gitea.git"))
    git(main, "remote", "add", "origin", str(tmp_path / "gitea.git"))
    git(main, "push", "-q", "origin", "main", f"v{OLD}")
    # GitHub: a public history of snapshots only
    public = tmp_path / "public"
    public.mkdir()
    git(public, "init", "-q")
    (public / "README.md").write_text("public\n")
    git(public, "add", "-A")
    git(public, "commit", "-q", "-m", f"Release {OLD} (snapshot)")
    git(public, "init", "-q", "--bare", str(tmp_path / "github.git"))
    git(public, "push", "-q", str(tmp_path / "github.git"), "main")
    # the work branch, in a worktree of its own
    git(main, "branch", f"work/{V}")
    worktree = tmp_path / "wt"
    git(main, "worktree", "add", "-q", str(worktree), f"work/{V}")
    (worktree / "feature.txt").write_text("the release driver\n")
    git(worktree, "add", "feature.txt")
    git(worktree, "commit", "-q", "-m", "A feature")
    (worktree / "docs" / "releases" / f"v{V}.md").write_text(f"# sandbox-ai {V}\n\n- A feature.\n")
    git(worktree, "commit", "-q", "-am", "Release note: a feature")
    (main / "untracked-of-the-human.txt").write_text("never touch me\n")
    # secrets and config
    (tmp_path / "token").write_text(GH_TOKEN + "\n")
    (tmp_path / "cred").write_text("http://" + LOGIN + "localhost%3a3000\n")
    (tmp_path / "key").write_text("not a real key\n")
    (tmp_path / "bin").mkdir()
    for tool in ("gh-fake", "privacy-fake"):  # (files, so that the preflight finds them; never executed)
        (tmp_path / "bin" / tool).write_text("")
    (tmp_path / "videos").mkdir()
    (tmp_path / "videos" / "sandbox-ai-app-01-start-de.mp4").write_text("video\n")
    config = {
        "github_repo": SLUG, "github_url": GITHUB, "github_git_url": str(tmp_path / "github.git"),
        "github_token_file": str(tmp_path / "token"),
        "gitea_url": GITEA, "gitea_repo": "owner/sandbox-ai", "gitea_cred_file": str(tmp_path / "cred"),
        "gitea_remote": "origin", "signing_key": str(tmp_path / "key"), "videos_dir": str(tmp_path / "videos"),
        "public_name": "sandbox-ai release", "public_email": "release@sandbox-ai.invalid",
        "temp_root": str(tmp_path / "tmp"), "state_dir": str(tmp_path / "state"), "main_checkout": str(main),
        "privacy_check": [str(tmp_path / "bin" / "privacy-fake")], "gh": [str(tmp_path / "bin" / "gh-fake")],
        "python": "py-fake",
        "ci_poll_seconds": 1, "ci_timeout_minutes": 5, "min_free_gb": 0, "pypi_wait_minutes": 1,
    }
    (tmp_path / "release.json").write_text(json.dumps(config))
    w = World(tmp_path)
    w.main, w.worktree, w.config = main, worktree, tmp_path / "release.json"
    return w


def drive(world, *argv, clock=SATURDAY):
    return release.main([V, "--config", str(world.config), *argv], runner=world.runner, http=world.http,
                        clock=lambda: clock, sleep=lambda seconds: None)


def output(capsys):
    captured = capsys.readouterr()
    return captured.out + captured.err


def ref(repo, name):
    done = subprocess.run(["git", "-C", str(repo), "rev-parse", "-q", "--verify", name], capture_output=True, text=True)
    return done.stdout.strip() or None


# --- the whole flow ---------------------------------------------------------------------------------------------------

def test_happy_path_runs_every_stage_in_order(world, capsys):
    github_main_before = ref(world.github_repo(), "refs/heads/main")
    assert drive(world) == 0, output(capsys)
    text = output(capsys)
    # (GitHub: main, then - after its green ci.yml - the tag)
    order = ["bump", "git-commit", "gen-skills", "pin-age", "git-merge", "git-tag", "git-push", "privacy-check", "git-push",
             "git-push", "download", "download", "make-dist", "check-dir", "upload-github-draft", "osv-github",
             "check-github", "publish-github", "gitea-token", "osv-gitea", "upload-gitea", "check-gitea", "check-github",
             "check-gitea", "gitea-token-deleted"]
    kinds = [kind for kind in world.kinds() if kind in set(order)]
    assert kinds == order, kinds
    # Gitea: the real commit, tagged; GitHub: a snapshot of the same tree on top of the public history
    real = ref(world.main, f"refs/tags/{TAG}^{{commit}}")
    assert ref(world.tmp / "gitea.git", f"refs/tags/{TAG}^{{commit}}") == real
    assert ref(world.tmp / "gitea.git", "refs/heads/main") == ref(world.main, "refs/heads/main")
    snapshot = ref(world.github_repo(), f"refs/tags/{TAG}")
    assert ref(world.github_repo(), "refs/heads/main") == snapshot
    assert git(world.github_repo(), "rev-parse", f"{snapshot}^{{tree}}") == git(world.main, "rev-parse",
                                                                                  f"{real}^{{tree}}")
    assert git(world.github_repo(), "rev-list", "--parents", "-n1", snapshot).split()[1:] == [github_main_before]
    assert git(world.github_repo(), "rev-list", "--count", "refs/heads/main") == "2"  # no private history
    meta = git(world.github_repo(), "log", "-1", "--format=%an <%ae>|%cn <%ce>|%s", snapshot)
    assert meta == (f"sandbox-ai release <release@sandbox-ai.invalid>|sandbox-ai release <release@sandbox-ai.invalid>|"
                    f"Release {V} (snapshot of {TAG} {real[:9]})")
    assert world.privacy_saw == [[snapshot]]
    assert git(world.main, "log", "-1", "--format=%s", f"{TAG}^{{commit}}") .startswith(f"Merge work/{V}")
    assert git(world.main, "cat-file", "-t", TAG) == "tag"
    assert not world.tokens, "the Gitea token was left behind"
    assert (world.main / "untracked-of-the-human.txt").read_text() == "never touch me\n"
    for name in REQUIRED:
        assert name in text
    assert "PyPI" in text and "osv-malicious" in text
    state = json.loads((world.tmp / "state" / f"{V}.json").read_text())
    assert state["version"] == V


def test_a_second_run_of_a_complete_release_changes_nothing(world, capsys):
    assert drive(world) == 0
    before = list(world.events)
    assert drive(world) == 0, output(capsys)
    new = [kind for kind, _ in world.events[len(before):]]
    assert not [kind for kind in new if kind.startswith(("git-", "upload", "publish", "osv", "download", "make",
                                                         "bump"))], new


FAILURES = ["gen-skills", "pin-age", "git-merge", "privacy-check", "download", "make-dist", "check-dir", "upload-github-draft",
            "osv-github", "check-github", "publish-github", "osv-gitea", "upload-gitea", "check-gitea"]


@pytest.mark.parametrize("failing", FAILURES)
def test_resume_after_a_failure_skips_what_is_done(world, capsys, failing):
    world.fail[failing] = (1, f"{failing} broke")
    assert drive(world) != 0
    first = output(capsys)
    assert "ERROR" in first and "broke" in first, first
    done_before = list(world.events)
    assert not world.tokens
    assert drive(world) == 0, output(capsys)
    again = [kind for kind, _ in world.events[len(done_before):]]
    # what was done once is not done again (the Gitea token is per run; the final checks always run)
    once = {"bump", "git-commit", "git-merge", "git-tag", "upload-github-draft", "publish-github", "osv-github"}
    for kind in once:
        assert world.kinds().count(kind) <= 1, (kind, world.kinds())
    assert world.kinds().count("git-push") == 3  # Gitea once, GitHub's main once, its tag once (after ci.yml)
    assert not world.tokens


def test_ci_red_stops_with_the_failed_jobs_and_their_tests(world, capsys):
    world.ci_outcome["release.yml"] = "failure"
    world.failed_jobs = [
        ("tests (part 3)", "exit 1\nFAILED tests/test_alpha.py::test_one - AssertionError", "unused"),
        ("build-appimage (aarch64)", None, "\x1b[36;1mstep\x1b[0m\n2026 ##[error]FAILED tests/test_beta.py::test_two"
                                           "\nsomething \x1b[31mred\x1b[0m\n"),
    ]
    assert drive(world) == 1
    text = output(capsys)
    assert "tests (part 3)" in text and "tests/test_alpha.py::test_one" in text
    assert "build-appimage (aarch64)" in text and "tests/test_beta.py::test_two" in text
    assert "\x1b" not in text
    assert f"release.py {V} --retag" in text
    assert "download" not in world.kinds()
    assert "ERROR" in text


def test_retag_after_a_fix_moves_both_tags(world, capsys):
    world.ci_outcome["release.yml"] = "failure"
    world.failed_jobs = [("tests (part 1)", "FAILED tests/test_x.py::t", "")]
    assert drive(world) == 1
    old_snapshot = ref(world.github_repo(), f"refs/tags/{TAG}")
    # the fix, merged on main
    (world.main / "fix.txt").write_text("fixed\n")
    git(world.main, "add", "fix.txt")
    git(world.main, "commit", "-q", "-m", "Fix the test")
    world.ci_outcome["release.yml"] = "success"
    capsys.readouterr()
    assert drive(world, "--retag") == 0, output(capsys)
    new_snapshot = ref(world.github_repo(), f"refs/tags/{TAG}")
    assert new_snapshot != old_snapshot
    assert git(world.github_repo(), "rev-list", "--parents", "-n1", new_snapshot).split()[1:] == [old_snapshot]
    main_commit = ref(world.main, "refs/heads/main")
    assert ref(world.tmp / "gitea.git", f"refs/tags/{TAG}^{{commit}}") == main_commit
    assert ref(world.main, f"refs/tags/{TAG}^{{commit}}") == main_commit
    assert git(world.github_repo(), "rev-parse", f"{new_snapshot}^{{tree}}") == git(world.main, "rev-parse",
                                                                                      "HEAD^{tree}")


def test_retag_is_refused_when_pypi_has_the_version(world, capsys):
    assert drive(world) == 0
    capsys.readouterr()
    pushes = world.kinds().count("git-push")
    assert drive(world, "--retag") == 2
    text = output(capsys)
    assert "PyPI" in text and "0.2.85" in text
    assert world.kinds().count("git-push") == pushes


def test_a_pypi_job_the_ci_gate_skipped_names_the_gate(world, capsys):
    """R5-1: release.yml's pypi needs ci-green (ci.yml of the commit green); a gate that ran out of time skips it."""
    world.pypi_gate = "failure"
    assert drive(world) == 1
    text = output(capsys)
    assert "pypi: skipped" in text and "ci-green: failure" in text, text
    assert "re-run" in text


def test_prepare_stops_when_a_merge_is_newer_than_the_release_note(world, capsys):
    """R5-7: the note was checked for being there, never against the merges (fixes "believed released")."""
    git(world.worktree, "checkout", "-q", "-b", "fix/approvals")
    (world.worktree / "approvals.txt").write_text("the fix\n")
    git(world.worktree, "add", "approvals.txt")
    git(world.worktree, "commit", "-q", "-m", "Approvals: the fix")
    git(world.worktree, "checkout", "-q", f"work/{V}")
    git(world.worktree, "merge", "-q", "--no-ff", "-m", "Merge fix/approvals: the approvals fix", "fix/approvals")
    assert drive(world) == 1
    text = output(capsys)
    error = text[text.index("ERROR"):]
    assert f"docs/releases/v{V}.md" in error and "Merge fix/approvals: the approvals fix" in error, error
    assert "bump" not in world.kinds()  # stopped before anything changed
    note = world.worktree / "docs" / "releases" / f"v{V}.md"
    note.write_text(f"# sandbox-ai {V}\n\n- The approvals fix.\n\n<!-- covered: fix/approvals -->\n")
    git(world.worktree, "commit", "-q", "-am", "Release note: the approvals fix")
    assert drive(world) == 0, output(capsys)


def merge_branch(world, branch, file, subject=None):
    """A branch BRANCH with one commit (FILE) merged into the work branch, as `git merge --no-ff` names it."""
    git(world.worktree, "checkout", "-q", "-b", branch)
    (world.worktree / file).write_text(f"{branch}\n")
    git(world.worktree, "add", file)
    git(world.worktree, "commit", "-q", "-m", f"{branch}: its change")
    git(world.worktree, "checkout", "-q", f"work/{V}")
    git(world.worktree, "merge", "-q", "--no-ff", "-m", subject or f"Merge branch '{branch}' into work/{V}", branch)


def error_of(capsys):
    text = output(capsys)
    return text[text.index("ERROR"):] if "ERROR" in text else text


def test_prepare_stops_on_an_untracked_release_note(world, capsys):
    """R2B-3 (a): a note never `git add`ed passed (untracked files were not looked at) and was not in the tag."""
    git(world.worktree, "rm", "-q", "--cached", f"docs/releases/v{V}.md")
    git(world.worktree, "commit", "-q", "-m", "The note, untracked")
    assert (world.worktree / "docs" / "releases" / f"v{V}.md").is_file()
    assert drive(world) == 1
    error = error_of(capsys)
    assert f"docs/releases/v{V}.md" in error and "not committed" in error, error
    assert "bump" not in world.kinds()


def test_prepare_names_a_direct_commit_newer_than_the_release_note(world, capsys):
    """R2B-3 (b): only merges were compared; a fix committed straight onto the work branch never was."""
    (world.worktree / "fix.txt").write_text("a fix\n")
    git(world.worktree, "add", "fix.txt")
    git(world.worktree, "commit", "-q", "-m", "Fix: the proxy drops a header")
    assert drive(world) == 1
    error = error_of(capsys)
    assert "Fix: the proxy drops a header" in error and f"docs/releases/v{V}.md" in error, error
    assert "bump" not in world.kinds()
    note = world.worktree / "docs" / "releases" / f"v{V}.md"
    note.write_text(note.read_text() + "- The proxy keeps every header.\n")
    git(world.worktree, "commit", "-q", "-am", "Release note: the header fix")
    assert drive(world) == 0, output(capsys)


def test_prepare_names_merges_a_note_written_last_does_not_cover(world, capsys):
    """R2B-3 (c): a note committed after every merge passed, whatever it said: each merge since the last release
    must be named in the note (its text, or the hidden <!-- covered: ... --> block)."""
    merge_branch(world, "fix/alpha", "alpha.txt")
    merge_branch(world, "fix/beta", "beta.txt", subject="Merge fix/beta: the beta fix")
    note = world.worktree / "docs" / "releases" / f"v{V}.md"
    note.write_text(note.read_text() + "- Something else entirely.\n")
    git(world.worktree, "commit", "-q", "-am", "Release note, written last")
    assert drive(world) == 1
    error = error_of(capsys)
    assert "fix/alpha" in error and "fix/beta" in error, error
    assert "bump" not in world.kinds()
    note.write_text(note.read_text() + "\n<!-- covered: fix/alpha fix/beta -->\n")
    git(world.worktree, "commit", "-q", "-am", "Release note: names both merges")
    assert drive(world) == 0, output(capsys)


def test_the_hidden_covered_block_is_not_on_the_release_page(world):
    notes = release.load_module(release.ROOT / "scripts" / "release_notes.py", "release_notes_for_covered")
    note = world.worktree / "docs" / "releases" / f"v{V}.md"
    note.write_text(f"# sandbox-ai {V}\n\n- A feature.\n\n<!-- covered: fix/alpha\n  work/0.2.83 -->\n")
    assert notes.highlights(V, root=world.worktree) == "- A feature."


def test_prepare_refuses_a_lower_work_branch_the_release_does_not_contain(world, capsys):
    """R2B-1: work/0.2.87 lacked commits of the unreleased work/0.2.86 (a security fix among them), and nothing
    stopped a release that skipped them."""
    git(world.main, "branch", f"work/{OLD}", "main")
    lower = world.tmp / "wt-lower"
    git(world.main, "worktree", "add", "-q", str(lower), f"work/{OLD}")
    (lower / "push-check.txt").write_text("the push check fix\n")
    git(lower, "add", "push-check.txt")
    git(lower, "commit", "-q", "-m", "Push check: judge the pack that leaves")
    assert drive(world) == 2
    error = error_of(capsys)
    assert f"work/{OLD}" in error and "Push check: judge the pack that leaves" in error, error
    assert "bump" not in world.kinds()
    git(world.worktree, "merge", "-q", "--no-ff", "-m", f"Merge branch 'work/{OLD}' into work/{V}", f"work/{OLD}")
    note = world.worktree / "docs" / "releases" / f"v{V}.md"
    note.write_text(note.read_text() + f"\n<!-- covered: work/{OLD} -->\n")
    git(world.worktree, "commit", "-q", "-am", f"Release note: work/{OLD} merged")
    assert drive(world) == 0, output(capsys)


def test_a_merge_that_brings_the_note_naming_it_is_covered(world, capsys):
    """The note written on a fix branch, naming that branch, then merged: the merge is newer than the note's commit,
    but the note names it."""
    git(world.worktree, "checkout", "-q", "-b", "fix/suite")
    note = world.worktree / "docs" / "releases" / f"v{V}.md"
    note.write_text(note.read_text() + "- The suite fixes.\n\n<!-- covered: fix/suite -->\n")
    git(world.worktree, "commit", "-q", "-am", "Release note")
    git(world.worktree, "checkout", "-q", f"work/{V}")
    git(world.worktree, "merge", "-q", "--no-ff", "-m", f"Merge branch 'fix/suite' into work/{V}", "fix/suite")
    assert drive(world) == 0, output(capsys)


def test_merges_of_an_earlier_unreleased_version_are_its_own_notes(world, capsys):
    """An earlier work branch merged in (released together): its merges are covered by its own note
    (docs/releases/vA.B.C.md), not by this one's."""
    git(world.main, "branch", f"work/{OLD}", "main")
    lower = world.tmp / "wt-lower"
    git(world.main, "worktree", "add", "-q", str(lower), f"work/{OLD}")
    git(lower, "checkout", "-q", "-b", "fix/old")
    (lower / "old.txt").write_text("old fix\n")
    git(lower, "add", "old.txt")
    git(lower, "commit", "-q", "-m", "The old fix")
    git(lower, "checkout", "-q", f"work/{OLD}")
    git(lower, "merge", "-q", "--no-ff", "-m", f"Merge branch 'fix/old' into work/{OLD}", "fix/old")
    git(world.worktree, "merge", "-q", "--no-ff", "-m", f"Merge branch 'work/{OLD}' into work/{V}", f"work/{OLD}")
    note = world.worktree / "docs" / "releases" / f"v{V}.md"
    note.write_text(note.read_text() + "- And the earlier release's changes.\n")
    git(world.worktree, "commit", "-q", "-am", "Release note: with the earlier release")
    assert drive(world) == 0, output(capsys)


def test_prepare_refuses_when_the_newest_tag_is_not_in_the_work_branch(world, capsys):
    """R2B-1: a release tagged after the work branch forked (a retag after a fix) must be in what is released."""
    (world.main / "hotfix.txt").write_text("hotfix\n")
    git(world.main, "add", "hotfix.txt")
    git(world.main, "commit", "-q", "-m", "Hotfix of the last release")
    git(world.main, "tag", "-f", "-a", f"v{OLD}", "-m", f"sandbox-ai {OLD}")
    assert drive(world) == 2
    error = error_of(capsys)
    assert f"v{OLD}" in error and "Hotfix of the last release" in error, error
    assert "bump" not in world.kinds()
    git(world.worktree, "merge", "-q", "--no-ff", "-m", f"Merge tag 'v{OLD}' into work/{V}", f"v{OLD}")
    assert drive(world) == 0, output(capsys)


def test_weekday_stops_before_github(world, capsys):
    assert drive(world, clock=WEDNESDAY) == 3
    text = output(capsys)
    assert "Saturday" in text and "--any-day" in text
    assert ref(world.tmp / "gitea.git", f"refs/tags/{TAG}") is not None  # Gitea: any day
    assert ref(world.github_repo(), f"refs/tags/{TAG}") is None
    assert "privacy-check" not in world.kinds()


def test_weekday_stop_says_what_is_done_and_what_is_left(world, capsys):
    """R5-6: the stop named "everything before it is done" while Gitea had a tag and no release."""
    assert drive(world, clock=WEDNESDAY) == 3
    text = output(capsys)
    error = text[text.index("ERROR"):]
    assert "Done: prepare, merge, tag, gitea-push" in error, error
    assert f"Gitea: main and {TAG}, no release" in error, error
    assert "Left (Saturday/Sunday): github-push, ci, artifacts" in error and "pypi, verify" in error, error
    assert "everything before it is done" not in error
    assert "--gitea-only" in error


def test_gitea_only_on_a_weekday_makes_a_partial_gitea_release(world, capsys):
    """R5-6: "Gitea any day" - the files built here (no AppImage, no disk image: only GitHub's CI builds those),
    signed, as a partial Gitea release, checked; GitHub and PyPI untouched; --status says PARTIAL."""
    assert drive(world, "--gitea-only", clock=WEDNESDAY) == 3, output(capsys)
    text = output(capsys)
    item = world.releases["gitea"][TAG]
    assert not item["draft"]
    built = {ASSETS.INSTALLER, ASSETS.PYZ, ASSETS.wheel(V), ASSETS.sdist(V), ASSETS.bundle(V), ASSETS.VIDEOS,
             "SHA256SUMS", "SHA256SUMS.sig"}
    assert built <= set(item["assets"]), item["assets"]
    assert not any(name.endswith((".AppImage", ".dmg")) for name in item["assets"])
    assert ref(world.github_repo(), f"refs/tags/{TAG}") is None and not world.releases["github"].get(TAG)
    assert "privacy-check" not in world.kinds() and V not in world.pypi
    assert "check-gitea" in world.kinds() and "osv-gitea" in world.kinds()
    error = text[text.index("ERROR"):]
    assert "partial" in error and ASSETS.appimage("x86_64") in error, error
    assert "Left (Saturday/Sunday): github-push" in error, error
    assert not world.tokens
    capsys.readouterr()
    assert drive(world, "--status", clock=WEDNESDAY) == 1
    status = output(capsys)
    assert re.search(r"^gitea-release\s+PARTIAL", status, re.M), status
    # on the weekend the whole release follows; the Gitea release gets every file
    assert drive(world) == 0, output(capsys)
    assert not ASSETS.missing(list(world.releases["gitea"][TAG]["assets"]), V)


def test_any_day_overrides_the_weekend_rule(world, capsys):
    assert drive(world, "--any-day", clock=WEDNESDAY) == 0, output(capsys)
    assert ref(world.github_repo(), f"refs/tags/{TAG}") is not None


def test_gitea_token_is_deleted_on_error(world, capsys):
    world.fail["upload-gitea"] = (1, "upload broke")
    assert drive(world) == 1
    assert "gitea-token" in world.kinds() and "gitea-token-deleted" in world.kinds()
    assert not world.tokens


def test_gitea_token_is_deleted_on_ctrl_c(world, capsys):
    world.interrupt.add("upload-gitea")
    assert drive(world) == 130
    assert "gitea-token-deleted" in world.kinds()
    assert not world.tokens
    assert "interrupted" in output(capsys).lower()


def test_secrets_never_appear_in_output_or_state(world, capsys):
    world.fail["upload-github-draft"] = (1, f"HTTP 401 for token {GH_TOKEN} Authorization: token {GH_TOKEN} "
                                            "http://" + LOGIN + "localhost:3000/x")
    assert drive(world) == 1
    assert drive(world) == 0
    assert drive(world, "--status") == 0
    text = output(capsys)
    secrets = [GH_TOKEN, GITEA_PASS, base64.b64encode(f"{GITEA_USER}:{GITEA_PASS}".encode()).decode()]
    created = [hashlib.sha1(str(n).encode()).hexdigest() for n in range(1, 10)]
    for secret in secrets + created:
        assert secret not in text
    for path in (world.tmp / "state").rglob("*"):
        if path.is_file():
            content = path.read_text(errors="replace")
            for secret in secrets + created:
                assert secret not in content, path
    assert "HTTP 401" in text  # the error itself is shown, masked


def test_masker_masks_token_shapes():
    masker = release.Masker()
    masker.add("s3cret-value-1")
    classic = "ghp" + "_abcdefghijklmnopqrstuvwxyz0123456789"
    fine_grained = "github" + "_pat_11ABCDEFG0123456789_abcdefghijkl"
    text = masker.mask(f"a {classic} b {fine_grained} c https://user:" + "pw@host/x d s3cret-value-1 e Authorization: "
                       "Basic YWxpY2U6cHc= f gitea-token 0123456789abcdef0123456789abcdef01234567")
    for secret in ("ghp_abc", "github_pat_11", "user:pw", "s3cret-value-1", "YWxpY2U6cHc=",
                   "0123456789abcdef0123456789abcdef01234567"):
        assert secret not in text, text


def test_a_missing_artifact_stops_before_anything_is_published(world, capsys):
    world.skip_download.add("sandbox-ai-aarch64.AppImage")
    assert drive(world) == 1
    text = output(capsys)
    assert "sandbox-ai-aarch64.AppImage" in text
    assert not [kind for kind in world.kinds() if kind.startswith(("upload", "publish", "osv"))]


def test_status_is_read_only(world, capsys):
    assert drive(world) == 0
    capsys.readouterr()
    world.calls.clear()
    events = list(world.events)
    assert drive(world, "--status") == 0
    text = output(capsys)
    assert world.events == events
    for call in world.calls:
        if call[0] == "http":
            assert call[1] == "GET", call
            continue
        argv = call[1]
        if argv[0] == "git":
            words = [w for i, w in enumerate(argv[1:]) if not w.startswith("-") and argv[i] not in ("-C", "-c")]
            assert words[0] not in WRITE_GIT, argv
        elif Path(argv[0]).name == "gh-fake":
            assert argv[1] == "api", argv
        else:
            raise AssertionError(f"--status ran {argv}")
    for name in REQUIRED:
        assert name in text


def test_status_of_an_unfinished_release_is_not_zero(world, capsys):
    assert drive(world, "--status") == 1
    assert "merge" in output(capsys)
    assert not world.events


def test_dirty_main_checkout_is_refused(world, capsys):
    (world.main / "README.md").write_text("changed\n")
    assert drive(world) == 2
    assert "README.md" in output(capsys)
    assert not world.events


def test_wrong_branch_is_refused(world, capsys):
    git(world.main, "checkout", "-q", "-b", "elsewhere")
    assert drive(world) == 2
    text = output(capsys)
    assert "elsewhere" in text and "main" in text
    assert not world.events


def test_dirty_work_branch_is_refused(world, capsys):
    (world.worktree / "feature.txt").write_text("changed\n")
    assert drive(world) == 2
    assert "feature.txt" in output(capsys)
    assert "git-merge" not in world.kinds()


def test_missing_token_file_is_refused(world, capsys):
    (world.tmp / "token").unlink()
    assert drive(world) == 2
    assert "github_token_file" in output(capsys)
    assert not world.events


def test_privacy_finding_refuses_the_github_push(world, capsys):
    world.privacy_findings = ["finding"]
    before = ref(world.github_repo(), "refs/heads/main")
    assert drive(world) == 2
    text = output(capsys)
    assert "privacy" in text.lower() and "host-email" in text
    assert ref(world.github_repo(), "refs/heads/main") == before
    assert ref(world.github_repo(), f"refs/tags/{TAG}") is None


@pytest.mark.parametrize("planted", [False, True])
def test_the_real_privacy_check_sees_the_snapshot(world, capsys, planted):
    """sandbox/privacy.py itself, on the scratch repository the driver builds: a key on the work branch keeps the
    snapshot off GitHub; without it the push goes ahead."""
    config = json.loads(world.config.read_text())
    config["privacy_check"] = [sys.executable, str(ROOT / "sandbox" / "privacy.py"), "check"]
    world.config.write_text(json.dumps(config))
    if planted:
        armour = "-----" + "BEGIN OPENSSH " + "PRIVATE KEY-----"  # (split: this file itself carries no key shape)
        (world.worktree / "id_test").write_text(
            f"{armour}\nb3BlbnNzaC1rZXktdjEAAAAABG5vbmUAAAAEbm9uZQAAAAAAAAABAAAAMwAAAAtzc2gtZWQyNTUxOQAAACD\n"
            + armour.replace("BEGIN", "END") + "\n")
        git(world.worktree, "add", "id_test")
        git(world.worktree, "commit", "-q", "-m", "oops")
        note = world.worktree / "docs" / "releases" / f"v{V}.md"  # (the note covers it: prepare goes on)
        note.write_text(note.read_text() + "- A test key.\n")
        git(world.worktree, "commit", "-q", "-am", "Release note: the key")
    before = ref(world.github_repo(), "refs/heads/main")
    code = drive(world)
    text = output(capsys)
    assert ("privacy-check-real", "1" if planted else "0") in world.events, text
    if planted:
        assert code == 2 and "private-key" in text, text
        assert ref(world.github_repo(), "refs/heads/main") == before
        assert ref(world.github_repo(), f"refs/tags/{TAG}") is None
    else:
        assert code == 0, text
        assert ref(world.github_repo(), f"refs/tags/{TAG}") is not None


def test_dry_run_changes_nothing(world, capsys):
    assert drive(world, "--dry-run") == 0
    text = output(capsys)
    assert not world.events
    for stage in ("prepare", "merge", "tag", "gitea-push", "github-push", "ci", "artifacts", "verify"):
        assert stage in text
    assert not (world.tmp / "state").exists() or not list((world.tmp / "state").glob("*.json"))


# --- through the real entry point ------------------------------------------------------------------------------------

FAKE_GH = '''import json, sys
args = sys.argv[1:]
if args[:1] == ["api"]:
    print(json.dumps({"workflow_runs": []} if "/runs" in args[1] else []))
    sys.exit(0)
sys.exit(1)
'''


def test_dry_run_through_the_entry_point(world, tmp_path):
    fake_gh = tmp_path / "fake_gh.py"
    fake_gh.write_text(FAKE_GH)
    config = json.loads(world.config.read_text())
    config.update({"gh": [sys.executable, str(fake_gh)], "python": sys.executable,
                   "privacy_check": [sys.executable, "-c", "raise SystemExit(9)"]})
    world.config.write_text(json.dumps(config))
    refs_before = {repo: git(repo, "for-each-ref") for repo in (world.main, world.tmp / "gitea.git",
                                                                 world.github_repo())}
    env = dict(os.environ, SANDBOX_AI_RELEASE_CONFIG=str(world.config))
    done = subprocess.run([sys.executable, str(SCRIPT), V, "--dry-run"], capture_output=True, text=True, env=env,
                          timeout=120)
    text = done.stdout + done.stderr
    assert done.returncode == 0, text
    assert "prepare" in text and "plan" in text and "verify" in text
    assert GH_TOKEN not in text and GITEA_PASS not in text
    assert {repo: git(repo, "for-each-ref") for repo in refs_before} == refs_before
    assert git(world.main, "status", "--porcelain", "--untracked-files=no") == ""
