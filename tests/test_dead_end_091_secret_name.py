"""A secret's name that is no environment variable's (0.2.91; the user, 2026-12-29, about `sandbox-ai secrets set
CLAUDE_OAUTH_TOKEN_<name>.<name>101`: "warum geht das nicht??? warum 64 digit beschränkung???"). The rule stays - a
secret's name becomes an environment variable (--secret-env NAME, secrets give --env) and stands in option values
(--api-key HOST=VAR=NAME, --git-token-secret URL=NAME) - but the refusal says why in plain words, that 64 means
characters, and offers the nearest valid name: asked once on a terminal and gone on with, carried by --json for the
app and the web page, and the web service's refusal names it for its page. Through the real ./sandbox-ai
(tests/live_fakes.Host), the service's real route and the page's own JavaScript."""
import importlib.util
import json
from pathlib import Path
import subprocess
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import live_fakes as F  # noqa: E402
from test_cli_direct_fix_r3 import typed_on_a_terminal  # noqa: E402
from test_web import FAKE_DOM, logged_in, run_driver  # noqa: E402,F401

ROOT = Path(__file__).resolve().parents[1]
BAD = "CLAUDE_OAUTH_TOKEN_alice.example"
GOOD = "CLAUDE_OAUTH_TOKEN_alice_example"

_SS = importlib.util.spec_from_file_location("secret_store_091_name", ROOT / "sandbox/secret_store.py")
ss = importlib.util.module_from_spec(_SS)
_SS.loader.exec_module(ss)


@pytest.fixture
def host(tmp_path):
    host = F.Host(tmp_path / "h")
    host.env.update(SANDBOX_AI_SECRETS="file", SANDBOX_AI_SECRETS_PLAIN="1")
    return host


def piped(host, *args, text=""):
    return subprocess.run(host.command(*args), cwd=host.workspace, env=host.env, input=text, capture_output=True,
                          text=True, timeout=120)


def kept(host):
    return piped(host, "secrets", "list").stdout


@pytest.mark.parametrize("given, nearest", [
    (BAD, GOOD), ("1PASSWORD_TOKEN", "_1PASSWORD_TOKEN"), ("my-token", "my_token"), ("schlüssel", "schl_ssel"),
    ("A" * 70, "A" * 64), ("9" + "B" * 70, "_9" + "B" * 62), ("", None), ("GOOD_NAME", "GOOD_NAME")])
def test_the_nearest_name_changes_every_other_character_prefixes_a_digit_and_cuts_to_64(given, nearest):
    assert ss.nearest_name(given) == nearest
    assert nearest is None or ss.NAME.fullmatch(nearest)


def test_the_refusal_says_why_that_64_are_characters_and_the_nearest_name(host):
    done = piped(host, "secrets", "set", BAD, text="v4lue\n")
    assert done.returncode == 1
    said = done.stderr
    assert said.startswith(f"sandbox-ai secrets: {BAD!r}"), said  # (the error first)
    assert "becomes an environment variable" in said and "at most 64 characters" in said, said
    assert "(up to 64)" not in said and GOOD in said, said
    assert said.count("\n") == 1, "one line"
    assert BAD not in kept(host) and GOOD not in kept(host)


def test_json_carries_the_nearest_name_and_its_fix(host):
    done = piped(host, "secrets", "set", BAD, "--json", text="v4lue\n")
    assert done.returncode == 1
    said = json.loads(done.stdout.splitlines()[-1])
    assert said["error"] == "bad-name" and said["name"] == GOOD and "environment variable" in said["message"]
    fix = said["fixes"][0]
    assert fix["commands"] == [["sandbox-ai", "secrets", "set", GOOD]] and fix["verdict"] == "offered"
    assert fix["command"] == f"sandbox-ai secrets set {GOOD}"


def test_on_a_terminal_it_asks_once_and_keeps_it_under_the_nearest_name(host):
    def respond(said):
        if said.endswith("instead? [Y/n] ") and respond.step == 0:
            respond.step = 1
            return ""
        if said.rstrip().endswith("(not shown):") and respond.step == 1:
            respond.step = 2
            return "v4lue"
        return None
    respond.step = 0
    status, said = typed_on_a_terminal(host, ["secrets", "set", BAD], respond)
    assert f"Use {GOOD} instead? [Y/n]" in said and f"value of {GOOD} (not shown)" in said, said
    assert status == 0, said
    assert GOOD in kept(host)
    assert piped(host, "secrets", "relay", GOOD).stdout == "v4lue\n"


def test_on_a_terminal_a_no_keeps_nothing(host):
    status, said = typed_on_a_terminal(host, ["secrets", "set", BAD],
                                       lambda said: "n" if said.endswith("instead? [Y/n] ") else None)
    assert status == 1 and "nothing was kept" in said, said
    assert "no secrets" in kept(host)


def test_rename_to_a_name_with_a_dot_asks_and_renames_to_the_nearest(host):
    assert piped(host, "secrets", "set", "OLD_TOKEN", text="v4lue\n").returncode == 0
    status, said = typed_on_a_terminal(host, ["secrets", "rename", "OLD_TOKEN", BAD],
                                       lambda said: "y" if said.endswith("instead? [Y/n] ") else None)
    assert status == 0 and f"OLD_TOKEN is now {GOOD}" in said, said
    done = piped(host, "secrets", "rename", GOOD, "x.y")
    assert done.returncode == 1 and "x_y" in done.stderr and "environment variable" in done.stderr


def test_send_as_a_name_with_a_dot_asks_for_the_nearest(monkeypatch):
    sent = []

    class Far:
        LOCAL = "local"

        def load(self):
            return {"far": {}}

        def run(self, host, args, input=None, timeout=60):
            sent.append(args)
            return 0, "NAME  STORE\n" if args == ["secrets", "list"] else f"{args[2]} kept (file)\n", ""
    monkeypatch.setattr(ss, "get", lambda name, ask=True: "v4lue")
    asked = []
    assert ss.send("TOKEN", "far", lambda line: None, remote_name=BAD, yes=True, hosts=Far(),
                   ask=lambda question: asked.append(question) or True) == 0
    assert asked == [f"{BAD!r} is not a valid secret name: {ss.NAME_RULE}. Use {GOOD} instead?"]
    assert ["secrets", "set", GOOD] in sent


def test_ssh_keys_add_names_the_rule_and_the_nearest_name():
    spec = importlib.util.spec_from_file_location("ssh_keys_091", ROOT / "sandbox/ssh_keys.py")
    keys = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(keys)
    assert keys.SECRET.pattern == ss.NAME.pattern
    with pytest.raises(ValueError) as refused:
        keys.add(type("A", (), {"name": "web", "secret": "KEY.ONE", "targets": "u@192.0.2.1", "key_file": None})(),
                 lambda line: None, terminal=False)
    assert "environment variable" in str(refused.value) and "KEY_ONE" in str(refused.value)


# --- the web service: its refusal names the nearest name, for the page's one click (this machine and other hosts) ---

@pytest.mark.parametrize("host_name", ["local", "ct1"])
def test_the_service_refuses_a_name_with_the_nearest_one_for_its_page(logged_in, host_name):
    status, out = logged_in("POST", f"/api/hosts/{host_name}/secrets/{BAD}", {"secret": "v4lue"})
    assert status == 400 and out["code"] == "bad-secret-name", out
    assert out["params"]["name"] == GOOD and "environment variable" in out["error"], out
    assert not [args for _, args in logged_in.runner.calls if args[:2] == ["secrets", "set"]]
    status, out = logged_in("POST", f"/api/hosts/{host_name}/secrets/OLD/rename", {"new": BAD, "confirm": True})
    assert status == 400 and out["params"]["name"] == GOOD, out


def test_the_page_finds_the_same_nearest_name(tmp_path):
    names = [BAD, "1PASSWORD_TOKEN", "my-token", "schlüssel", "A" * 70, "9" + "B" * 70, "", "GOOD_NAME"]
    driver = FAKE_DOM + "\nconsole.log(JSON.stringify(vm.runInContext(%s, context)));\n" % json.dumps(
        f"{json.dumps(names)}.map(nearestSecretName)")
    assert run_driver(tmp_path, driver, "nearest-name") == [ss.nearest_name(name) or "" for name in names]


def test_the_secrets_page_checks_the_name_as_it_is_typed_and_offers_the_nearest():
    app = (ROOT / "sandbox" / "web" / "app.js").read_text()
    page = app[app.index("pages.secrets = async"):app.index("// The kind of an installation in words")]
    assert "secretNameCheck(name" in page, "the Add form's name field"
    assert "nearestSecretName(v.new)" in page, "the rename asks for the nearest name"
    assert 'e.code === "bad-secret-name"' in page, "the service's refusal offers its name with one click"
