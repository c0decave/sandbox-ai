"""VPN profiles in the app: the arguments it passes, the dialog per kind, and a real profile added to and removed
from sandbox-ai (a WireGuard configuration with a real key; the key goes to sandbox-ai's secrets, never the app)."""
import json
import os
from pathlib import Path

import pytest

from sandbox_ai_app import backend  # noqa: E402

PEER = "xTIBA5rboUvnH4htodjb6e697QjLERt1NAB4mZqp8Dg="
CONFIG = """[Interface]
PrivateKey = {key}
Address = 10.66.1.2/32
DNS = 10.66.0.1
[Peer]
PublicKey = {peer}
AllowedIPs = 0.0.0.0/0
Endpoint = vpn.example.org:51820
"""


@pytest.fixture
def env(tmp_path, monkeypatch):
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "runtime"),
                      ("XDG_DATA_HOME", "data")):
        monkeypatch.setenv(name, str(tmp_path / sub))
    (tmp_path / "runtime").mkdir()
    monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")
    return tmp_path


def test_the_arguments_of_each_kind_are_checked(env):
    sai = backend.SandboxAI()
    assert sai.vpn_add_argv("home", "wireguard", file="/etc/wg/home.conf") == \
        ["vpn", "add", "home", "--wireguard=/etc/wg/home.conf"]
    assert sai.vpn_add_argv("work", "openvpn", file="/x/w.ovpn", secret="WORK_VPN") == \
        ["vpn", "add", "work", "--openvpn=/x/w.ovpn", "--auth-secret=WORK_VPN"]
    assert sai.vpn_add_argv("mv", "mullvad", secret="MULLVAD", location="se-sto") == \
        ["vpn", "add", "mv", "--mullvad", "--account-secret=MULLVAD", "--location=se-sto"]
    assert sai.vpn_add_argv("ts", "tailscale", secret="TS_KEY", exit_node="exit-1",
                            login_server="https://hs.example.org") == \
        ["vpn", "add", "ts", "--tailscale", "--auth-key-secret=TS_KEY", "--exit-node=exit-1",
         "--login-server=https://hs.example.org"]
    for args, text in ((("Home", "wireguard"), "profile name"), (("-x", "wireguard"), "profile name"),
                       (("a", "ipsec"), "the kind"), (("a", "wireguard"), "absolute path"),
                       (("a", "wireguard", "rel.conf"), "absolute path"),
                       (("a", "wireguard", "/x.conf", "KEY"), "holds its own key"),
                       (("a", "mullvad", None, "bad name"), "secret's name"),
                       (("a", "tailscale", None, None, "se"), "--location does not fit"),
                       (("a", "mullvad", None, None, "-x"), "--location does not fit"),
                       (("a", "tailscale", None, None, None, None, "http://hs"), "--login-server")):
        with pytest.raises(ValueError, match=text):
            sai.vpn_add_argv(*args)


def test_a_typed_key_is_kept_before_the_add_never_on_a_command_line(env, monkeypatch):
    """User 2026-12-11: a profile (or server) never names a key that was not kept: the typed key is kept first as its
    secret, then the profile is added; a profile refused removes a key that was new."""
    sai = backend.SandboxAI()
    calls = []
    monkeypatch.setattr(sai, "call", lambda *args, timeout=120, input=None: calls.append((args, input)) or (0, "", ""))
    assert sai.vpn_add("ts", "tailscale", secret_value="tskey-auth-abc123", secret="TS_KEY")[0] == 0
    (secret_args, secret_input), (add_args, add_input) = calls
    assert secret_args == ("secrets", "set", "TS_KEY") and secret_input == "tskey-auth-abc123\n"
    assert add_args == ("vpn", "add", "ts", "--tailscale", "--auth-key-secret=TS_KEY") and add_input is None
    assert "tskey-auth-abc123" not in json.dumps(add_args)
    with pytest.raises(ValueError, match="needs the name of the secret"):
        sai.vpn_add("ts", "tailscale", secret_value="tskey-x")
    calls.clear()
    monkeypatch.setattr(sai, "call", lambda *args, timeout=120, input=None: calls.append((args, input)) or
                        ((1, "", "refused") if args[:2] == ("vpn", "add") else (0, "", "")))
    status, out, err = sai.vpn_add("ts", "tailscale", secret_value="tskey-x", secret="TS_KEY", existed=False)
    assert status == 1 and "refused" in err and "removed again" in err
    assert [args[:2] for args, _ in calls] == [("secrets", "set"), ("vpn", "add"), ("secrets", "delete")]
    calls.clear()
    monkeypatch.setattr(sai, "call", lambda *args, timeout=120, input=None: calls.append((args, input)) or (0, "", ""))
    monkeypatch.setattr(sai, "set_secret", lambda name, value: (1, "", "the secrets are locked"))
    assert sai.vpn_add("ts", "tailscale", secret_value="tskey-x", secret="TS_KEY") == (1, "", "the secrets are locked")
    assert sai.vpn_add("mv", "mullvad", secret_value="1234123412341234", secret="MV") == (1, "", "the secrets are locked")
    assert calls == [], "no profile naming a key that was not kept"


def test_the_dialog_asks_what_each_kind_needs(qapp, env):
    from sandbox_ai_app.vpn_page import VpnDialog
    dialog = VpnDialog()
    shown = lambda widget: dialog.form.isRowVisible(widget)  # noqa: E731
    dialog.kind.setCurrentIndex(dialog.kind.findData("wireguard"))
    assert shown(dialog.rows["file"][1]) and not shown(dialog.secret) and not shown(dialog.rows["value"][1])
    dialog.kind.setCurrentIndex(dialog.kind.findData("tailscale"))
    assert not shown(dialog.rows["file"][1]) and shown(dialog.secret) and shown(dialog.exit_node)
    assert dialog.form.labelForField(dialog.secret).text().startswith("Secret for the auth key")
    dialog.name.setText("ts")
    dialog.secret.setText("TS_KEY")
    dialog.value.setText("tskey-auth-1")
    dialog.exit_node.setText("exit-1")
    dialog.file.setText("/ignored/for/tailscale")
    assert dialog.request() == ("ts", "tailscale", "tskey-auth-1", {"secret": "TS_KEY", "exit_node": "exit-1"})
    assert dialog.value.property("secret_value") and dialog.value.show_toggle.isChecked(), "Show value: on"
    dialog.deleteLater()


def test_a_real_wireguard_profile_is_added_listed_and_removed(env):
    """End to end against sandbox-ai itself (SANDBOX_AI_HOME): the app's call adds the profile, `vpn list` shows
    it without its key, the key is kept in sandbox-ai's secrets, and remove takes it away."""
    sai = backend.SandboxAI()
    if not hasattr(sai, "vpn_add"):
        pytest.skip("no vpn support")
    key = sai.module("vpn").generate_private_key()
    source = env / "home.conf"
    source.write_text(CONFIG.format(key=key, peer=PEER))
    source.chmod(0o600)
    status, out, err = sai.vpn_add("home", "wireguard", file=str(source))
    assert status == 0, err or out
    profiles = sai.vpn_profiles()
    assert [p["profile"] for p in profiles] == ["home"] and profiles[0].get("type") == "wireguard"
    assert key not in json.dumps(profiles), "a listing never holds a key"
    stored = [p for p in (env / "config").rglob("*") if p.is_file()] + [p for p in (env / "data").rglob("*") if p.is_file()]
    assert stored and not any(key in p.read_text(errors="replace") for p in stored if "secret" not in str(p)), \
        "the key lives only in the secrets"
    status, out, err = sai.vpn_remove("home")
    assert status == 0, err or out
    assert sai.vpn_profiles() == []


def test_the_credentials_page_shows_the_profiles(qapp, env, monkeypatch, wait):
    from sandbox_ai_app.vpn_page import VpnBox
    sai = backend.SandboxAI()
    monkeypatch.setattr(sai, "vpn_profiles", lambda: [{"profile": "home", "type": "wireguard", "provider": "proton"}])
    box = VpnBox(sai)
    box.refresh()
    assert wait(lambda: box.profiles.rowCount() == 1)
    assert [box.profiles.item(0, c).text() for c in range(3)] == ["home", "wireguard", "proton"]
    box.deleteLater()


def test_a_typed_key_does_not_stay_behind_in_the_dialog(qapp, env, monkeypatch, wait):
    """Regression: the dialog of a new profile lived on as a child of the Credentials page after Add, holding the
    typed account number or auth key in its field until the window closed. The value is passed on, then cleared."""
    from PySide6.QtWidgets import QDialog, QLineEdit, QWidget
    from sandbox_ai_app import vpn_page, widgets
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)  # a question shown is collected, never a real dialog
    monkeypatch.setattr(widgets, "SHOWN", [])
    sai = backend.SandboxAI()
    calls = []
    monkeypatch.setattr(sai, "call", lambda *args, timeout=120, input=None: calls.append((args, input)) or (0, "", ""))
    parent = QWidget()
    dialogs = []

    def run(dialog, cancel=False):
        dialogs.append(dialog)
        dialog.name.setText("ts")
        dialog.kind.setCurrentIndex(dialog.kind.findData("tailscale"))
        dialog.secret.setText("TS_KEY")
        dialog.value.setText("tskey-auth-kept-nowhere")
        return QDialog.DialogCode.Rejected if cancel else QDialog.DialogCode.Accepted
    names = []
    for cancel in (False, True):
        monkeypatch.setattr(vpn_page.VpnDialog, "exec", lambda dialog, c=cancel: run(dialog, c))
        vpn_page.add_profile(parent, sai, names.append)
    assert wait(lambda: names == ["ts"])
    assert calls[1][0][:2] == ("vpn", "add") and calls[0] == (("secrets", "set", "TS_KEY"), "tskey-auth-kept-nowhere\n"), \
        "the key first (no profile names a key that was not kept)"
    assert [d.value.text() for d in dialogs] == ["", ""], "added or cancelled: the typed key is gone"
    assert not any(e.text() == "tskey-auth-kept-nowhere" for e in parent.findChildren(QLineEdit))
    assert not widgets.SHOWN, "a secret not kept yet: nothing to replace, nothing asked"
    # A secret of that name is kept already: its value is replaced only after a yes (review round 3, A3).
    monkeypatch.setattr(sai, "secret_exists", lambda name, host="local": True)
    monkeypatch.setattr(widgets, "AUTO_ANSWER", False)
    monkeypatch.setattr(vpn_page.VpnDialog, "exec", lambda dialog: run(dialog))
    count = len(calls)
    vpn_page.add_profile(parent, sai, names.append)
    assert wait(lambda: widgets.SHOWN, 10) and "TS_KEY is kept already" in widgets.SHOWN[-1][1]
    assert len(calls) == count, "declined: nothing kept, nothing added"
    parent.deleteLater()


def test_removing_a_profile_asks_with_cancel_as_the_default(qapp, env, monkeypatch, wait):
    """Regression: Remove asked with QMessageBox.question, whose default is Yes: Enter removed the profile."""
    from sandbox_ai_app import widgets
    from sandbox_ai_app.vpn_page import VpnBox
    sai = backend.SandboxAI()
    removed = []
    monkeypatch.setattr(sai, "vpn_profiles", lambda: [{"profile": "home", "type": "wireguard", "provider": ""}])
    monkeypatch.setattr(sai, "vpn_remove", lambda name: removed.append(name) or (0, "", ""))
    monkeypatch.setattr(widgets, "SHOWN", [])
    monkeypatch.setattr(widgets, "AUTO_ANSWER", False)  # Cancel
    box = VpnBox(sai)
    box.refresh()
    assert wait(lambda: box.profiles.rowCount() == 1)
    box.profiles.selectRow(0)
    box.remove()
    assert widgets.SHOWN[-1][:2] == ("Remove", "Remove the VPN profile home?") and removed == []
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    box.remove()
    assert wait(lambda: removed == ["home"])
    box.deleteLater()


def test_a_mullvad_profile_refused_after_its_new_account_secret_was_kept_removes_the_secret(qapp, env, monkeypatch, wait):
    """Mullvad's account number is kept before `vpn add` reads it: a profile refused left the secret behind (a login
    that is refused does not, add_login); it is removed again when it was not there before, and a removal that fails
    says so."""
    from PySide6.QtWidgets import QDialog, QWidget
    from sandbox_ai_app import vpn_page, widgets
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    sai = backend.SandboxAI()
    calls = []

    def call(*args, timeout=120, input=None):
        calls.append((args, input))
        return (1, "", "no such location") if args[:2] == ("vpn", "add") else (0, "", "")
    monkeypatch.setattr(sai, "call", call)
    monkeypatch.setattr(sai, "secret_exists", lambda name, host="local": False)
    parent = QWidget()

    def run(dialog):
        dialog.name.setText("mv")
        dialog.kind.setCurrentIndex(dialog.kind.findData("mullvad"))
        dialog.secret.setText("MV_ACCOUNT")
        dialog.value.setText("1234123412341234")
        return QDialog.DialogCode.Accepted
    monkeypatch.setattr(vpn_page.VpnDialog, "exec", lambda dialog: run(dialog))
    for removal, said in (((0, "", ""), "removed again"), ((1, "", "locked"), "stays")):
        calls.clear()
        monkeypatch.setattr(widgets, "SHOWN", [])
        monkeypatch.setattr(sai, "delete_secret", lambda name, host="local", removal=removal: removal)
        vpn_page.add_profile(parent, sai, lambda name: None)
        assert wait(lambda: widgets.SHOWN, 10)
        assert "no such location" in widgets.SHOWN[-1][1] and said in widgets.SHOWN[-1][1]
        assert "1234123412341234" not in widgets.SHOWN[-1][1]
    # A secret of that name kept before (or that could not be told): its value is the one typed now, and the refusal
    # says so - it went silently (review 2026-12-02 r5-6).
    for exists, said in ((True, "its earlier value is gone"), (None, "could not be told")):
        monkeypatch.setattr(widgets, "SHOWN", [])
        monkeypatch.setattr(sai, "secret_exists", lambda name, host="local", exists=exists: exists)
        removed = []
        monkeypatch.setattr(sai, "delete_secret", lambda name, host="local": removed.append(name) or (0, "", ""))
        vpn_page.add_profile(parent, sai, lambda name: None)
        assert wait(lambda: [text for _title, text, *_ in widgets.SHOWN if "no such location" in text], 10)
        text = next(text for _title, text, *_ in widgets.SHOWN if "no such location" in text)
        assert said in text and "MV_ACCOUNT" in text and removed == []
    parent.deleteLater()
