"""A start that says "no secret NAME" though `secrets set NAME` was run (user 2026-12-10): the two stores that do not see
each other (keyring and private files), the host the key was kept on, a name's case, and the encrypted files that are
locked. Plus `secrets move`, and the keyring's session bus."""
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import socket
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("secret_store_lookup_tests", ROOT / "sandbox/secret_store.py")
ss = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ss)
LSPEC = importlib.util.spec_from_file_location("sandbox_llm_lookup_tests", ROOT / "sandbox/llm.py")
llm = importlib.util.module_from_spec(LSPEC)
LSPEC.loader.exec_module(llm)
FSPEC = importlib.util.spec_from_file_location("sandbox_fixes_lookup_tests", ROOT / "sandbox/fixes.py")
fixes = importlib.util.module_from_spec(FSPEC)
FSPEC.loader.exec_module(fixes)

KEY = "k-" + os.urandom(8).hex()


@pytest.fixture(autouse=True)
def private(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "run"))
    (tmp_path / "run").mkdir(mode=0o700)
    monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")
    monkeypatch.setenv("SANDBOX_AI_SECRETS_PLAIN", "1")
    monkeypatch.setattr(ss, "terminal", lambda: False)
    ss.forget_keys()
    yield
    ss.forget_keys()


def endpoint(**more):
    return {"name": "melious-1", "api_key_secret": "melious_api_key_1", "headers": {}, **more}


class FakeRing:
    """A keyring of a desktop session: a dictionary behind secret-tool's words."""

    name = "keyring"

    def __init__(self, held=None):
        self.held = dict(held or {})

    def get(self, name, ask=True):
        return self.held.get(name)

    def set(self, name, value):
        self.held[name] = value

    def delete(self, name):
        return self.held.pop(name, None) is not None

    def names(self):
        return sorted(self.held)


# --- 1. two stores that do not see each other ----------------------------------------------------------------------

def test_a_secret_set_where_no_keyring_answers_is_read_where_one_does(monkeypatch):
    """The reverse: kept in the files (a login over SSH, the app), read from a desktop session that has a keyring."""
    assert ss.main(["set", "melious_api_key_1"], stdin=io.StringIO(KEY + "\n"), out=lambda *a: None) == 0
    ring = FakeRing()
    monkeypatch.setattr(ss, "store", lambda: ring)
    assert ss.get("melious_api_key_1") == KEY, "the keyring does not have it: the files are looked at too"
    assert llm.secret_values(endpoint(), ss.get)[0] == KEY


def test_the_secret_of_a_keyring_is_not_read_where_none_answers_and_the_start_says_where_it_may_be(monkeypatch):
    ring = FakeRing({"melious_api_key_1": KEY})
    monkeypatch.setattr(ss, "store", lambda: ring)
    assert ss.get("melious_api_key_1") == KEY
    monkeypatch.setattr(ss, "store", lambda: ss.FileStore())  # (the start's environment: no keyring answers)
    assert ss.get("melious_api_key_1") is None
    monkeypatch.setattr(ss.shutil, "which", lambda name: "/usr/bin/secret-tool" if name == "secret-tool" else None)
    monkeypatch.setattr(ss.sys, "platform", "linux")
    with pytest.raises(ValueError) as raised:
        llm.secret_values(endpoint(), ss.get)
    text = str(raised.value)
    assert "no secret melious_api_key_1; keep one with: sandbox-ai secrets set melious_api_key_1" in text
    assert "system keyring, which this start cannot reach" in text
    assert "SANDBOX_AI_SECRETS=file is set here" in text
    assert "sandbox-ai secrets move melious_api_key_1 --to files" in text
    assert KEY not in text


def test_no_keyring_hint_on_a_machine_without_secret_tool(monkeypatch):
    monkeypatch.setattr(ss.shutil, "which", lambda name: None)
    monkeypatch.setattr(ss.sys, "platform", "linux")
    with pytest.raises(ValueError) as raised:
        llm.secret_values(endpoint(), ss.get)
    assert "keyring" not in str(raised.value)


def test_the_hint_names_why_no_session_bus(monkeypatch):
    monkeypatch.delenv("SANDBOX_AI_SECRETS")
    monkeypatch.delenv("DBUS_SESSION_BUS_ADDRESS", raising=False)
    monkeypatch.setattr(ss.shutil, "which", lambda name: "/usr/bin/secret-tool" if name == "secret-tool" else None)
    monkeypatch.setattr(ss.sys, "platform", "linux")
    monkeypatch.setattr(ss, "keychain_usable", lambda: False)
    monkeypatch.setattr(ss, "keyring_usable", lambda run=None: False)
    monkeypatch.setattr(ss.os, "getuid", lambda: 4242424)  # (no /run/user/4242424/bus)
    assert "no D-Bus session here" in ss.missing_text("X_KEY")


def test_secret_tool_gets_the_session_bus_when_the_environment_has_none(tmp_path, monkeypatch):
    monkeypatch.delenv("DBUS_SESSION_BUS_ADDRESS", raising=False)
    seen = []

    def run(argv, **kwargs):
        seen.append(kwargs["env"].get("DBUS_SESSION_BUS_ADDRESS"))
        return subprocess.CompletedProcess(argv, 0, "value\n", "")
    bus = Path(f"/run/user/{os.getuid()}/bus")
    ss.KeyringStore(run).get("X_KEY")
    assert seen == [f"unix:path={bus}" if bus.exists() else None]
    monkeypatch.setenv("DBUS_SESSION_BUS_ADDRESS", "unix:path=/tmp/mine")
    ss.KeyringStore(run).get("X_KEY")
    assert seen[-1] == "unix:path=/tmp/mine", "a bus the environment names is kept"


# --- `secrets move` -------------------------------------------------------------------------------------------------

def test_move_to_files_keeps_it_there_and_takes_it_from_the_keyring(monkeypatch):
    ring = FakeRing({"melious_api_key_1": KEY})
    monkeypatch.setattr(ss, "keychain_usable", lambda: False)
    monkeypatch.setattr(ss, "keyring_usable", lambda run=None: True)
    monkeypatch.setattr(ss, "KeyringStore", lambda: ring)
    said = []
    assert ss.main(["move", "melious_api_key_1", "--to", "files", "--plain"], out=said.append) == 0
    assert ring.held == {} and ss.FileStore().get("melious_api_key_1") == KEY
    assert said == ["melious_api_key_1 moved to sandbox-ai's own files"]
    assert KEY not in "".join(said)


def test_move_back_to_the_keyring(monkeypatch):
    ring = FakeRing()
    monkeypatch.setattr(ss, "keychain_usable", lambda: False)
    monkeypatch.setattr(ss, "keyring_usable", lambda run=None: True)
    monkeypatch.setattr(ss, "KeyringStore", lambda: ring)
    ss.FileStore().set("melious_api_key_1", KEY, plain=True)
    assert ss.main(["move", "melious_api_key_1", "--to", "keyring"], out=lambda *a: None) == 0
    assert ring.held == {"melious_api_key_1": KEY} and ss.FileStore().get("melious_api_key_1") is None


def test_move_refuses_what_it_would_overwrite_or_cannot_find_or_cannot_reach(monkeypatch, capsys):
    ring = FakeRing({"A_KEY": "from-ring"})
    monkeypatch.setattr(ss, "keychain_usable", lambda: False)
    monkeypatch.setattr(ss, "keyring_usable", lambda run=None: True)
    monkeypatch.setattr(ss, "KeyringStore", lambda: ring)
    ss.FileStore().set("A_KEY", "from-file", plain=True)
    assert ss.main(["move", "A_KEY", "--to", "files"], out=lambda *a: None) == 1
    assert "add --replace" in capsys.readouterr().err and ring.held == {"A_KEY": "from-ring"}
    assert ss.main(["move", "A_KEY", "--to", "files", "--replace"], out=lambda *a: None) == 0
    assert ss.FileStore().get("A_KEY") == "from-ring" and ring.held == {}
    assert ss.main(["move", "NOWHERE", "--to", "files"], out=lambda *a: None) == 1
    assert "no secret NOWHERE in the keyring" in capsys.readouterr().err
    monkeypatch.setattr(ss, "keyring_usable", lambda run=None: False)
    assert ss.main(["move", "A_KEY", "--to", "keyring"], out=lambda *a: None) == 1
    assert "no system keyring answers here" in capsys.readouterr().err


def test_move_to_files_without_a_primary_password_is_the_marked_refusal(monkeypatch):
    monkeypatch.delenv("SANDBOX_AI_SECRETS_PLAIN")
    ring = FakeRing({"A_KEY": KEY})
    monkeypatch.setattr(ss, "keychain_usable", lambda: False)
    monkeypatch.setattr(ss, "keyring_usable", lambda run=None: True)
    monkeypatch.setattr(ss, "KeyringStore", lambda: ring)
    assert ss.main(["move", "A_KEY", "--to", "files"], out=lambda *a: None) == 3
    assert ring.held == {"A_KEY": KEY}, "refused: nothing was taken from the keyring"


# --- 2. the wrong host ----------------------------------------------------------------------------------------------

def test_a_shared_server_without_its_key_says_which_host_it_is_shared_from_and_how_to_send_it(monkeypatch):
    monkeypatch.setattr(socket, "gethostname", lambda: "ct1")
    with pytest.raises(ValueError) as raised:
        llm.secret_values(endpoint(shared_from="laptop"), ss.get)
    text = str(raised.value)
    assert "(on this host, ct1)" in text
    assert "shared from laptop" in text
    assert "sandbox-ai llm share melious-1 --key-to THIS_HOST" in text
    assert "sandbox-ai secrets send melious_api_key_1 THIS_HOST" in text
    assert text.count("keep one with: sandbox-ai secrets set melious_api_key_1") == 1


def test_a_server_not_shared_names_only_this_host(monkeypatch):
    monkeypatch.setattr(socket, "gethostname", lambda: "ct1")
    with pytest.raises(ValueError) as raised:
        llm.secret_values(endpoint(), ss.get)
    assert "shared from" not in str(raised.value) and "(on this host, ct1)" in str(raised.value)


def test_the_refusal_keeps_the_shape_the_fixes_and_the_app_offer_to_keep_it_from():
    with pytest.raises(ValueError) as raised:
        llm.secret_values(endpoint(shared_from="laptop"), ss.get)
    found = fixes.recognised(str(raised.value))
    assert [item["name"] for item in found] == ["melious_api_key_1"]
    app_offer = re.compile(
        r"no secret ([A-Za-z_][A-Za-z0-9_]{0,63}); keep one with: sandbox-ai secrets set \1(?![A-Za-z0-9_])")
    assert app_offer.findall(str(raised.value)) == ["melious_api_key_1"]


def test_a_header_secret_is_said_the_same_way():
    with pytest.raises(ValueError, match="no secret HDR for the header X-Key; keep it with: sandbox-ai secrets set HDR"):
        llm.secret_values({"name": "lm", "headers": {"X-Key": "HDR"}}, ss.get)


# --- 3. case and name -----------------------------------------------------------------------------------------------

def test_a_name_set_is_the_name_read_and_another_case_is_another_secret_said_so():
    ss.main(["set", "Melious_API_Key_1"], stdin=io.StringIO(KEY + "\n"), out=lambda *a: None)
    assert ss.get("Melious_API_Key_1") == KEY and ss.get("melious_api_key_1") is None
    assert ss.main(["set", "melious_api_key_1"], stdin=io.StringIO("other\n"), out=lambda *a: None) == 0
    assert ss.get("melious_api_key_1") == "other" and ss.get("Melious_API_Key_1") == KEY
    ss.main(["delete", "melious_api_key_1"], out=lambda *a: None)
    with pytest.raises(ValueError) as raised:
        llm.secret_values(endpoint(), ss.get)
    assert "a secret named Melious_API_Key_1 is kept - another case" in str(raised.value)


def test_the_names_of_a_record_and_of_set_are_the_same_rule():
    for name in ("melious_api_key_1", "Key9", "_x"):
        assert llm.SECRET.fullmatch(name) and ss.NAME.fullmatch(name)
    for name in ("melious-key", "1key", "a b", "k" * 65):
        assert not llm.SECRET.fullmatch(name) and not ss.NAME.fullmatch(name)


# --- 4. locked ------------------------------------------------------------------------------------------------------

def test_encrypted_files_that_are_locked_say_locked_never_no_secret(tmp_path, monkeypatch):
    monkeypatch.setattr(ss, "SCRYPT", {"n": 2 ** 12, "r": 8, "p": 1})
    ss.FileStore().set("melious_api_key_1", KEY, plain=True)
    ss.main(["password", "set", "--password-stdin", "--locked"], stdin=io.StringIO("a long enough password\n"),
            out=lambda *a: None)
    ss.forget_keys()
    with pytest.raises(ValueError) as raised:
        llm.secret_values(endpoint(), lambda name: ss.get(name, ask=False))
    text = str(raised.value)
    assert "no secret" not in text
    assert "the secret melious_api_key_1 is kept in the encrypted private files, and they are locked" in text
    assert "sandbox-ai secrets unlock" in text and KEY not in text
    with pytest.raises(ValueError) as raised:
        llm.Client(endpoint(), lambda name: ss.get(name, ask=False))
    assert "sandbox-ai secrets unlock" in str(raised.value)
