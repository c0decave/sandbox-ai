"""The secrets a start names (credrefs.start_secrets) and what `sandbox-ai hosts run HOST -- AGENT ...` says when such a
start ends badly on a host that keeps none of them (user 2026-12-12: a start from the app on another host with --llm NAME
ended with "no secret ..." - the key was kept on this machine only): the refusal is followed by the exact line that
sends it. Names only, never a value."""
import importlib.util
import os
from pathlib import Path
import subprocess
import sys

import pytest

from test_hosts import remote  # noqa: F401 - the stand-in ssh and a remote HOME

ROOT = Path(__file__).resolve().parents[1]
MAIN = ROOT / "sandbox" / "main.py"
KEY = "tok_this_value_never_appears_1234567890"


def load(name):
    spec = importlib.util.spec_from_file_location(f"sandbox_ai_{name}_start_secrets_test", ROOT / "sandbox" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ENDPOINTS = {"cloud": {"name": "cloud", "api_key_secret": "CLOUD_KEY", "headers": {"X-Org": "CLOUD_ORG"}},
             "plain": {"name": "plain"}}


def lookups():
    return dict(
        endpoint=ENDPOINTS.get,
        profile=lambda name: {"settings": {"auth-secret": "VPN_LOGIN", "exit-node": "n1", "provider": None}}
        if name == "work" else None,
        identity=lambda name: {"git": [{"url": "https://git.example", "secret": "GIT_ID"}],
                               "publish": [{"kind": "pypi", "secret": "PUB_ID"}]} if name == "me" else None,
        publish=lambda kind: {"secret": "PYPI_TOKEN"} if kind == "pypi" else None,
        ssh_key=lambda name: {"secret": "KEY_FILE"} if name == "deploy" else None)


# --- credrefs.start_secrets ---------------------------------------------------------------------------------------

def test_the_short_options_it_reads_are_the_launchers():
    credrefs, launcher = load("credrefs"), load("agent_sandbox")
    for long, short in credrefs.LOOKUP_OPTIONS.items():
        assert launcher.SHORT_OPTIONS.get(long) == short, long


def test_what_a_start_names_is_found_in_its_options_and_in_what_they_name():
    credrefs = load("credrefs")
    found = credrefs.start_secrets(
        ["--llm", "cloud:big", "--secret-env", "TOKEN=MY_TOKEN", "-ky", "api.example.org=KEY=API_SECRET", "--vpn=work",
         "--identity", "me", "--publish", "pypi,none", "--ssh-key", "deploy", "--git-token-secret",
         "https://h.example=GIT_TOKEN", "--mcp-env", "srv:VAR@MCP_SECRET"], **lookups())
    assert dict(found) == {"CLOUD_KEY": "--llm cloud", "CLOUD_ORG": "--llm cloud (the header X-Org)",
                           "MY_TOKEN": "--secret-env TOKEN=MY_TOKEN",
                           "API_SECRET": "--api-key api.example.org=KEY=API_SECRET",
                           "VPN_LOGIN": "--vpn work", "GIT_ID": "--identity me", "PUB_ID": "--identity me",
                           "PYPI_TOKEN": "--publish pypi", "KEY_FILE": "--ssh-key deploy",
                           "GIT_TOKEN": "--git-token-secret https://h.example=GIT_TOKEN",
                           "MCP_SECRET": "--mcp-env srv:VAR@MCP_SECRET"}


def test_a_secret_named_twice_is_listed_once_with_both_reasons():
    credrefs = load("credrefs")
    found = credrefs.start_secrets(["--secret-env", "A=SAME", "--secret-env", "B=SAME"], **lookups())
    assert found == [("SAME", "--secret-env A=SAME, --secret-env B=SAME")]


def test_what_cannot_be_looked_up_is_left_out_not_guessed():
    credrefs = load("credrefs")

    def broken(name):
        raise OSError("the host does not answer")
    assert credrefs.start_secrets(["--llm", "cloud", "--vpn", "work", "--secret-env", "T=KEPT"], endpoint=broken,
                                  profile=broken) == [("KEPT", "--secret-env T=KEPT")]
    assert credrefs.start_secrets(["--llm", "nobody", "--publish", "nope", "--identity", "x"], **lookups()) == []
    assert credrefs.start_secrets(["--llm", "cloud"]) == []  # (no lookup given)
    assert credrefs.start_secrets(["--llm", "plain"], **lookups()) == []  # (a server without a key)


def test_what_a_host_answers_is_no_command_for_the_human_and_no_escape_for_the_terminal():
    """The records come from another machine (hosts run HOST -- llm list --json ...): a secret name that is none, a header
    name with escapes, are left out or shown harmless - the note prints a line the human may paste into a shell."""
    credrefs = load("credrefs")
    hostile = {"name": "cloud", "api_key_secret": "X; touch /tmp/pwned", "headers": {
        "X-Org\x1b[31m": "ORG_OK", "Bad": "$(id)", "Third": "ok_secret\n; id"}}
    found = credrefs.start_secrets(["--llm", "cloud"], endpoint=lambda name: hostile)
    assert found == [("ORG_OK", "--llm cloud (the header X-Org??31m)")], found
    assert credrefs.start_secrets(["--secret-env", "T=a b;c"]) == []  # (no secret has such a name)
    assert credrefs.SECRET_NAME.pattern == load("secret_store").NAME.pattern


def test_nothing_after_the_double_dash_and_nothing_malformed_counts():
    credrefs = load("credrefs")
    assert credrefs.start_secrets(["--", "--llm", "cloud"], **lookups()) == []
    assert credrefs.start_secrets(["--llm"], **lookups()) == []  # (an option without its value)
    assert credrefs.start_secrets("not a list", **lookups()) == [] and credrefs.start_secrets([None, 3]) == []
    assert credrefs.option_words(["--llm=a", "-lm", "b", "--", "--llm", "c"], "--llm") == ["a", "b"]


# --- secrets send --plain -----------------------------------------------------------------------------------------

def test_send_can_keep_the_secret_unencrypted_there_when_asked_to():
    store = load("secret_store")
    calls = []

    class Hosts:
        LOCAL = "local"

        @staticmethod
        def load():
            return {"far": {}}

        @staticmethod
        def run(host, args, input=None, timeout=0):
            calls.append((host, args, input))
            return 0, "NAME kept (file, not encrypted)\n" if args[:2] == ["secrets", "set"] else "NAME STORE\n", ""
    store.get = lambda name: KEY
    lines = []
    for plain in (False, True):
        calls.clear()
        assert store.send("NAME", "far", lines.append, yes=True, hosts=Hosts, plain=plain) == 0
        sets = [c for c in calls if c[1][:2] == ["secrets", "set"]]
        assert sets == [("far", ["secrets", "set", "NAME", *(["--plain"] if plain else [])], KEY + "\n")]
    assert KEY not in " ".join(lines)


# --- hosts run: the note after a start that ended badly -----------------------------------------------------------

REMOTE = '''#!{python}
import json, os, sys
args = sys.argv[1:]
kept = {kept!r}
if args[:2] == ["secrets", "list"]:
    print("NAME STORE")
    for name in kept:
        print(name + " file")
elif args[:2] == ["llm", "list"]:
    print(json.dumps([{{"name": "cloud", "api_key_secret": "CLOUD_KEY", "headers": {{"X-Org": "CLOUD_ORG"}}}}]))
elif args[:1] == ["claude"]:
    print("sandbox-ai: LLM endpoint cloud: no secret CLOUD_KEY; keep one with: sandbox-ai secrets set CLOUD_KEY (on "
          "this host, ct1)", file=sys.stderr)
    sys.exit(1)
else:
    print(json.dumps(args))
'''


@pytest.fixture
def world(remote, monkeypatch):  # noqa: F811
    home = remote["home"]
    monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")
    monkeypatch.setenv("SANDBOX_AI_NO_DEPRECATION", "1")
    hosts = load("hosts")
    hosts.save({"ct1": hosts.check("ct1", {"ssh": "user@ct1"})})

    def remote_keeps(*names):
        (home / ".local/bin/sandbox-ai").write_text(REMOTE.format(python=sys.executable, kept=list(names)))

    def keep_here(name):
        done = subprocess.run([sys.executable, "-I", str(MAIN), "secrets", "set", name, "--plain"], input=KEY + "\n",
                              capture_output=True, text=True, env=os.environ.copy())
        assert done.returncode == 0, done.stderr

    def run(*args):
        return subprocess.run([sys.executable, "-I", str(MAIN), "hosts", "run", "ct1", "--", *args],
                              capture_output=True, text=True, env=os.environ.copy())
    remote_keeps()
    return type("World", (), {"remote_keeps": staticmethod(remote_keeps), "keep_here": staticmethod(keep_here),
                              "run": staticmethod(run), "hosts": hosts})


def test_a_start_that_ends_badly_on_a_host_without_its_key_says_how_to_send_it(world):
    world.keep_here("CLOUD_KEY")
    done = world.run("claude", "--llm", "cloud")
    assert done.returncode == 1 and "no secret CLOUD_KEY" in done.stderr
    assert ("note: ct1 keeps no secret CLOUD_KEY (--llm cloud); this machine does: sandbox-ai secrets send CLOUD_KEY ct1"
            in done.stderr), done.stderr
    # (the header's secret too: this machine keeps neither of the two, the second is said with how to keep it)
    assert "note: ct1 keeps no secret CLOUD_ORG (--llm cloud (the header X-Org)); neither does this machine" in \
        done.stderr
    assert KEY not in done.stdout + done.stderr


def test_nothing_is_added_when_the_host_has_them_or_the_start_names_none(world):
    world.remote_keeps("CLOUD_KEY", "CLOUD_ORG")
    done = world.run("claude", "--llm", "cloud")
    assert done.returncode == 1 and "note:" not in done.stderr
    world.remote_keeps()
    done = world.run("claude")  # (no option names a secret: the host is not asked)
    assert done.returncode == 1 and "note:" not in done.stderr


def test_the_note_never_stops_a_start_and_a_host_that_does_not_answer_adds_nothing(world, monkeypatch):
    hosts = world.hosts

    def silent(name, args, **kw):
        return 255, "", "ssh: connect to host ct1 port 22: Connection refused"
    monkeypatch.setattr(hosts, "run", silent)
    assert hosts.secrets_note("ct1", ["--llm", "cloud"]) == []
    assert hosts.secrets_note("ct1", ["--secret-env", "T=SOME"]) == []  # (secrets list failed: nothing to say)
