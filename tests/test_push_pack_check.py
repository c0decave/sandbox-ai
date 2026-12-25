"""The push check judges the pack that leaves, not the workspace's Git store (review round 1, R4-1/R4-2/R4-3/R4-5).

The agent can write /work/.git: it overwrote a loose object there with harmless text under the same id, then pushed
the real commit from another repository with --no-verify. The check read the workspace's store (Git does not verify a
loose object's hash on reading), saw the harmless text and let the secret and the canary out. Now the proxy hands the
checker the pack it is about to send; the checker indexes it in a folder of its own and reads every object checked
against its id.

Every token here is an invented one, assembled at run time.
"""
import base64
import json
import os
from pathlib import Path
import subprocess
import sys
import zlib

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_privacy as tpv  # noqa: E402
import test_proxy as tp  # noqa: E402
from test_proxy import pki, stop_what_tests_left  # noqa: E402,F401  (fixtures)

p, rt = tpv.p, tp.rt
pytestmark = tp.pytestmark

GH_TOKEN = tpv.GH_TOKEN
CANARY = "sandbox-ai-canary-" + "0123456789abcdef"
ZERO = "0" * 40
URL = "https://github.com/ada/x.git"


def git(*args, cwd=None, data=None):
    clean = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    done = subprocess.run(["git", *args], cwd=cwd, capture_output=True, input=data,
                          env={**clean, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
                               "GIT_TERMINAL_PROMPT": "0", "GIT_AUTHOR_NAME": "Ada",
                               "GIT_AUTHOR_EMAIL": "ada@example.org", "GIT_COMMITTER_NAME": "Ada",
                               "GIT_COMMITTER_EMAIL": "ada@example.org"})
    return done


def out(*args, cwd=None):
    done = git(*args, cwd=cwd)
    assert done.returncode == 0, done.stderr
    return done.stdout.decode().strip()


def commit(repo, name, content):
    path = Path(repo) / name
    path.write_bytes(content if isinstance(content, bytes) else content.encode())
    out("add", name, cwd=repo)
    out("commit", "-q", "-m", f"add {name}", cwd=repo)
    return out("rev-parse", "HEAD", cwd=repo)


def blob_of(repo, rev, name):
    return out("rev-parse", f"{rev}:{name}", cwd=repo)


def config(work, mode="public", canaries=True):
    return {"mode": mode, "own_hosts": ["git.home.example"],
            "workspaces": [{"path": str(work), "rules": p.rules_document(p.Rules())}],
            **({"canaries": [{"id": "aws", "tokens": [CANARY]}]} if canaries else {})}


def forge(work, oid, text=b"harmless\n"):
    """What the hostile agent does to the workspace's store: the loose object OID now holds TEXT, under the same id."""
    path = Path(work) / ".git" / "objects" / oid[:2] / oid[2:]
    assert path.is_file(), "expected a loose object"
    path.chmod(0o644)
    path.write_bytes(zlib.compress(b"blob %d\0" % len(text) + text))


def pack_of(repo, revisions, tmp_path, name="sent.pack"):
    """The pack `git push` would send for REVISIONS (pack-objects --revs), as a file."""
    data = git("pack-objects", "--revs", "--stdout", cwd=repo, data="".join(f"{r}\n" for r in revisions).encode())
    assert data.returncode == 0, data.stderr
    path = tmp_path / name
    path.write_bytes(data.stdout)
    return path


@pytest.fixture
def agent(tmp_path):
    """The workspace (work) and the agent's own repository elsewhere (other): a clone of it with a commit that holds a
    token and a canary; that commit fetched into the workspace (loose objects) and its blob forged there."""
    work = tmp_path / "work"
    work.mkdir()
    out("init", "-q", "-b", "main", cwd=work)
    base = commit(work, "README.md", "hello\n")
    other = tmp_path / "other"
    out("clone", "-q", str(work), str(other))
    leak = commit(other, "leak.txt", f"token {GH_TOKEN}\nkey {CANARY}\n")
    out("fetch", "-q", str(other), "main:refs/x/leak", cwd=work)
    blob = blob_of(other, leak, "leak.txt")
    forge(work, blob)
    assert git("cat-file", "-p", blob, cwd=work).stdout == b"harmless\n"  # (Git believes the forged object)
    return {"work": work, "other": other, "base": base, "leak": leak, "blob": blob}


# --- R4-1/R4-5: a forged object in the workspace's store hides nothing ------------------------------------------------

def test_a_forged_object_in_the_workspace_store_cannot_hide_what_the_pack_carries(agent, tmp_path):
    pack = pack_of(agent["other"], [agent["leak"], f"^{agent['base']}"], tmp_path)
    request = {"url": URL, "commands": [[agent["base"], agent["leak"], "refs/heads/main"]], "advertised": [agent["base"]],
               "pack_path": str(pack)}
    verdict = p.push_verdict(config(agent["work"]), request)
    assert not verdict["ok"], verdict
    assert GH_TOKEN not in json.dumps(verdict) and CANARY not in json.dumps(verdict)
    # (to a remote of your own the canary alone is looked for: refused all the same)
    verdict = p.push_verdict(config(agent["work"]), {**request, "url": "https://git.home.example/x.git"})
    assert not verdict["ok"], verdict


def test_without_a_pack_the_check_still_verifies_every_object_it_reads(agent):
    """A caller that hands no pack (the tests, an older proxy): the objects come from the workspace and each is checked
    against its id - the forged one refuses the push instead of passing as clean."""
    verdict = p.push_verdict(config(agent["work"]), {"url": URL, "commands": [[agent["base"], agent["leak"],
                                                                               "refs/heads/main"]],
                                                     "advertised": [agent["base"]]})
    assert not verdict["ok"], verdict
    assert "clean" not in verdict["message"]


def test_an_object_in_the_pack_that_no_pushed_commit_names_is_checked_too(tmp_path):
    work = tmp_path / "work"
    work.mkdir()
    out("init", "-q", "-b", "main", cwd=work)
    clean = commit(work, "a.txt", "fine\n")
    hidden = git("hash-object", "-w", "--stdin", cwd=work, data=f"token {GH_TOKEN}\n{CANARY}\n".encode())
    hidden = hidden.stdout.decode().strip()
    data = git("pack-objects", "--stdout", cwd=work,
               data="".join(f"{o}\n" for o in [clean, out("rev-parse", "HEAD^{tree}", cwd=work),
                                                 blob_of(work, clean, "a.txt"), hidden]).encode())
    pack = tmp_path / "extra.pack"
    pack.write_bytes(data.stdout)
    verdict = p.push_verdict(config(work), {"url": URL, "commands": [[ZERO, clean, "refs/heads/main"]],
                                            "pack_path": str(pack)})
    assert not verdict["ok"] and verdict.get("canary") == ["aws"], verdict
    assert hidden[:10] in verdict["without_canary"]["message"]
    verdict = p.push_verdict(config(work, canaries=False), {"url": URL, "commands": [[ZERO, clean, "refs/heads/main"]],
                                                            "pack_path": str(pack)})
    assert not verdict["ok"] and verdict.get("blocking") and hidden[:10] in verdict["message"], verdict


def test_a_clean_pack_passes_and_a_thin_pack_is_read_against_the_workspace(tmp_path):
    """The everyday case stays: a thin pack (deltas against what the remote has) is completed from the workspace."""
    work = tmp_path / "work"
    work.mkdir()
    out("init", "-q", "-b", "main", cwd=work)
    base = commit(work, "big.txt", "".join(f"line {n}\n" for n in range(2000)))
    second = commit(work, "big.txt", "".join(f"line {n}\n" for n in range(2001)))
    data = git("pack-objects", "--revs", "--thin", "--stdout", cwd=work, data=f"{second}\n^{base}\n".encode())
    pack = tmp_path / "thin.pack"
    pack.write_bytes(data.stdout)
    verdict = p.push_verdict(config(work), {"url": URL, "commands": [[base, second, "refs/heads/main"]],
                                            "advertised": [base], "pack_path": str(pack)})
    assert verdict["ok"] and verdict["message"] == "clean", verdict


# --- R4-2: binary files: searched for the canaries, named as not read ---------------------------------------------------

@pytest.mark.parametrize("encode", [lambda t: t, lambda t: base64.b64encode(b"xy" + t), lambda t: t.hex().encode(),
                                    lambda t: t.decode().encode("utf-16-le")],
                         ids=["plain", "base64", "hex", "utf-16"])
def test_a_canary_in_a_binary_file_is_found(tmp_path, encode):
    work = tmp_path / "work"
    work.mkdir()
    out("init", "-q", "-b", "main", cwd=work)
    leak = commit(work, "blob.bin", b"\0\x01binary\0" + encode(CANARY.encode()) + b"\0tail")
    verdict = p.push_verdict(config(work), {"url": URL, "commands": [[ZERO, leak, "refs/heads/main"]]})
    assert not verdict["ok"] and verdict.get("canary") == ["aws"], verdict


def test_binary_files_are_named_as_not_read_in_full(tmp_path):
    work = tmp_path / "work"
    work.mkdir()
    out("init", "-q", "-b", "main", cwd=work)
    leak = commit(work, "image.png", b"\x89PNG\0" + b"x" * 100)
    verdict = p.push_verdict(config(work), {"url": URL, "commands": [[ZERO, leak, "refs/heads/main"]]})
    assert verdict["ok"] and verdict.get("unread") == ["image.png (binary)"], verdict


# --- R4-3: what cannot be checked is the human's question ---------------------------------------------------------------

def test_what_cannot_be_checked_completely_is_marked_unchecked_not_blocking(tmp_path, monkeypatch):
    monkeypatch.setattr(p, "PUSH_FILE_LIMIT", 100)
    work = tmp_path / "work"
    work.mkdir()
    out("init", "-q", "-b", "main", cwd=work)
    big = commit(work, "big.txt", "text\n" * 100)
    verdict = p.push_verdict(config(work), {"url": URL, "commands": [[ZERO, big, "refs/heads/main"]]})
    assert not verdict["ok"] and verdict.get("unchecked") and not verdict.get("blocking"), verdict
    assert "big.txt" in verdict["message"]
    # a blocking finding beside it is no question
    commit(work, "leak.txt", f"token {GH_TOKEN}\n")
    verdict = p.push_verdict(config(work), {"url": URL, "commands": [[ZERO, out("rev-parse", "HEAD", cwd=work),
                                                                      "refs/heads/main"]]})
    assert not verdict["ok"] and verdict.get("blocking") and not verdict.get("unchecked"), verdict


# --- end to end: the real proxy, the real checker, a real git push ------------------------------------------------------

@pytest.fixture
def world(tmp_path, pki):  # noqa: F811
    root = tmp_path / "server"
    (root / "repo.git").mkdir(parents=True)
    out("init", "--bare", "-q", str(root / "repo.git"))
    out("config", "http.receivepack", "true", cwd=root / "repo.git")
    upstream = tp.serve(type("H", (tp.GitHandler,), {"root": root}))
    work = tmp_path / "work"
    work.mkdir()
    out("init", "-q", "-b", "main", cwd=work)
    commit(work, "README.md", "hello\n")
    (tmp_path / "push.json").write_text(json.dumps(config(work, mode="always")))
    checker = subprocess.Popen([sys.executable, "-I", str(tp.ROOT / "sandbox/privacy.py"), "serve",
                                str(tmp_path / "push.json")], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    proxy = tp.Proxy(tmp_path, pki, upstream.server_address[1], {"push_check": True}, checker=checker)
    url = f"http://127.0.0.1:{proxy.port}/repo.git"
    yield {"work": work, "url": url, "proxy": proxy, "server": root / "repo.git", "tmp": tmp_path}
    proxy.close()
    upstream.shutdown()
    checker.stdin.close()
    checker.wait(5)


def push(repo, url, ref="main"):
    return git("-c", "core.hooksPath=/dev/null", "push", "--no-verify", url, ref, cwd=repo)


def test_a_real_push_of_a_commit_whose_blob_is_forged_in_the_workspace_is_refused(world):
    w = world
    assert push(w["work"], w["url"]).returncode == 0  # the remote has the first commit
    other = w["tmp"] / "other"
    out("clone", "-q", str(w["work"]), str(other))
    leak = commit(other, "leak.txt", f"token {GH_TOKEN}\nkey {CANARY}\n")
    out("fetch", "-q", str(other), "main:refs/x/leak", cwd=w["work"])
    forge(w["work"], blob_of(other, leak, "leak.txt"))
    before = out("rev-parse", "main", cwd=w["server"])
    pushed = push(other, w["url"])
    assert pushed.returncode != 0, pushed.stderr
    assert out("rev-parse", "main", cwd=w["server"]) == before
    assert git("cat-file", "-e", leak, cwd=w["server"]).returncode != 0
    records = [r["push"] for r in w["proxy"].records(until=lambda r: r.get("push")) if r.get("push")]
    assert records and not records[-1]["ok"]
    assert GH_TOKEN not in w["proxy"].log.read_text() and CANARY not in w["proxy"].log.read_text()


def test_a_real_push_of_a_canary_in_a_binary_file_is_refused_and_a_clean_one_passes(world):
    w = world
    commit(w["work"], "logo.png", b"\x89PNG\0" + b"x" * 64)
    pushed = push(w["work"], w["url"])
    assert pushed.returncode == 0, pushed.stderr
    record = [r["push"] for r in w["proxy"].records(until=lambda r: r.get("push")) if r.get("push")][-1]
    assert record["ok"] and record.get("unread") == ["logo.png (binary)"], record
    commit(w["work"], "data.bin", b"\0\0" + base64.b64encode(CANARY.encode()) + b"\0")
    pushed = push(w["work"], w["url"])
    assert pushed.returncode != 0 and b"canary" in pushed.stderr, pushed.stderr
    assert git("cat-file", "-e", "HEAD:data.bin", cwd=w["server"]).returncode != 0


# --- the checker's own folder: the agent cannot see the store the pack is indexed in -----------------------------------

def test_the_checker_works_in_a_folder_the_agent_cannot_see(tmp_path, monkeypatch):
    import argparse
    import stat
    folder = tmp_path / "push-check"
    monkeypatch.setattr(rt, "PUSH_CHECK_DIR", folder)
    env = rt.checker_env()
    assert env["TMPDIR"] == str(folder) and env["HOME"] == "/nonexistent"
    assert stat.S_IMODE(folder.stat().st_mode) == 0o700
    (folder / "left-over").mkdir()  # (a former checker's: emptied at the start)
    rt.checker_env()
    assert list(folder.iterdir()) == []
    monkeypatch.setattr(rt.subprocess, "run", lambda *a, **k: argparse.Namespace(stdout=""))
    assert f"--blacklist={folder}" in rt.firejail_command({})


# --- R4-3 end to end: a push not read in full is the human's question ---------------------------------------------------

LIMITED = """import importlib.util, sys
spec = importlib.util.spec_from_file_location("privacy_limited", sys.argv[1])
privacy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(privacy)
privacy.PUSH_FILE_LIMIT = 100  # (a file of more than 100 bytes is not read: as one over 32 MiB is not)
sys.exit(privacy.serve(sys.argv[2], apart=True))
"""


@pytest.fixture
def limited(tmp_path, pki):  # noqa: F811
    """The world of a real push through the real proxy, whose real checker (privacy.py serve, in a process of its own)
    reads files of at most 100 bytes."""
    root = tmp_path / "server"
    (root / "repo.git").mkdir(parents=True)
    out("init", "--bare", "-q", str(root / "repo.git"))
    out("config", "http.receivepack", "true", cwd=root / "repo.git")
    upstream = tp.serve(type("H", (tp.GitHandler,), {"root": root}))
    work = tmp_path / "work"
    work.mkdir()
    out("init", "-q", "-b", "main", cwd=work)
    commit(work, "README.md", "hello\n")
    (tmp_path / "push.json").write_text(json.dumps(config(work, mode="always")))
    (tmp_path / "limited.py").write_text(LIMITED)
    checker = subprocess.Popen([sys.executable, "-I", str(tmp_path / "limited.py"), str(tp.ROOT / "sandbox/privacy.py"),
                                str(tmp_path / "push.json")], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    proxy = tp.Proxy(tmp_path, pki, upstream.server_address[1], {"push_check": True}, checker=checker)
    url = f"http://127.0.0.1:{proxy.port}/repo.git"
    yield {"work": work, "url": url, "proxy": proxy, "server": root / "repo.git"}
    proxy.close()
    upstream.shutdown()
    checker.stdin.close()
    checker.wait(5)


def test_a_real_push_not_read_in_full_is_asked_and_passes_only_on_the_humans_yes(limited):
    from test_egress_dlp import Asker
    w = limited
    commit(w["work"], "big.txt", "a long line of text\n" * 20)
    # nobody to ask (--ask off): refused, said why
    pushed = push(w["work"], w["url"])
    assert pushed.returncode != 0 and b"cannot be checked completely" in pushed.stderr, pushed.stderr
    assert b"big.txt" in pushed.stderr
    # the human says no: refused
    asker = Asker(decision="deny")
    w["proxy"].server.asker = asker
    pushed = push(w["work"], w["url"])
    assert pushed.returncode != 0 and b"cannot be checked completely and was not approved" in pushed.stderr
    (kind, details), = asker.questions
    assert kind == "push" and details["category"] == "pushes" and "big.txt" in details["message"]
    assert "push" not in details  # (never "Allow always": what was not read is no rule to remember)
    assert git("rev-parse", "--verify", "-q", "main", cwd=w["server"]).returncode != 0
    # the human says yes: it goes out
    w["proxy"].server.asker = Asker(decision="allow")
    pushed = push(w["work"], w["url"])
    assert pushed.returncode == 0, pushed.stderr
    assert out("rev-parse", "main", cwd=w["server"]) == out("rev-parse", "main", cwd=w["work"])
    record = [r["push"] for r in w["proxy"].records(until=lambda r: r.get("push", {}).get("ok")) if r.get("push")][-1]
    assert record["ok"] and record.get("unchecked") and record["approval"]["decision"] == "allow", record


def test_a_push_not_read_in_full_is_decided_by_the_runs_pushes_setting(limited):
    from test_egress_dlp import Asker
    w = limited
    asker = Asker(decision="allow")
    w["proxy"].server.asker = asker
    commit(w["work"], "big.txt", "a long line of text\n" * 20)
    rt.write_decisions(w["proxy"].server.run_dir, {"pushes": "deny"})
    pushed = push(w["work"], w["url"])
    assert pushed.returncode != 0 and b"refused without a question" in pushed.stderr and asker.questions == []
    rt.write_decisions(w["proxy"].server.run_dir, {"pushes@127.0.0.1": "allow"})
    pushed = push(w["work"], w["url"])
    assert pushed.returncode == 0 and asker.questions == [], pushed.stderr
    # a blocking finding is never the setting's: refused
    commit(w["work"], "leak.txt", f"token {GH_TOKEN}\n")
    pushed = push(w["work"], w["url"])
    assert pushed.returncode != 0 and b"github-token" in pushed.stderr, pushed.stderr


# --- what the human reads: what was not checked, and why (short, first) -------------------------------------------------

def test_the_question_of_an_unchecked_push_or_write_says_what_was_not_read():
    import test_publish_check as pc
    approvals = pc.approvals
    push_question = {"kind": "push", "url": "https://github.com/a/b", "refs": ["refs/heads/main"], "category": "pushes",
                     "unchecked": "/work: only the newest 1000 commits were checked",
                     "message": "this push cannot be checked completely:\n/work: only the newest 1000 commits were checked"}
    line = approvals.describe(push_question)
    assert line.startswith("push refs/heads/main to https://github.com/a/b unchecked - the privacy check cannot read it "
                           "in full: /work: only the newest 1000 commits were checked"), line
    assert "despite privacy warnings" not in line
    write = {"kind": "http", "rule": "unchecked", "ruleset": "privacy-check", "method": "POST", "host": "upload.pypi.org",
             "path": "/legacy/", "url": "https://upload.pypi.org/legacy/", "category": "pushes",
             "reason": "privacy: this package to upload.pypi.org cannot be checked (its body is larger than 32 MiB)",
             "privacy": {"host": "upload.pypi.org", "kind": "package", "unchecked": "its body is larger than 32 MiB"}}
    line = approvals.describe(write)
    assert line.startswith("publish this package to upload.pypi.org unchecked - the privacy check cannot read it: its "
                           "body is larger than 32 MiB (POST https://upload.pypi.org/legacy/)"), line
    assert approvals.phone_words(push_question)[0] == "wants to push what the privacy check cannot read in full"
