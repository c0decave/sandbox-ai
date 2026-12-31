"""0.2.25 (the user, 2026-11-27: an MCP server reaches only us and the targets the human released): the network
targets on the MCP pages (Properties, its words), Release a target… (sandbox-ai mcp allow), what was refused and
released in Properties, and the board's link (--mcp-service) in the mode high, offscreen."""
import json
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")

from sandbox_ai_app import backend, board as B, mcp_fields as MF, widgets  # noqa: E402

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")
IMAGE = "ghcr.io/c0decave/sandbox-ai-mcp-frida@sha256:" + "a" * 64
LINK = "frida:FRIDA_ADB_SERVER=android-emulator:5039"


@pytest.fixture(params=["happy", "sad", "edge"])
def scenario(request):
    return request.param


@pytest.fixture
def homes(tmp_path, monkeypatch):
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "runtime"),
                      ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache")):
        monkeypatch.setenv(name, str(tmp_path / sub))
    (tmp_path / "runtime").mkdir()
    monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    return tmp_path


@pytest.fixture
def sai(homes):
    return backend.SandboxAI()


def test_the_network_choice_offers_targets(qapp):
    box = MF.network_choice("targets")
    assert box.currentData() == "targets" and "only what you release" in box.currentText()
    assert "targets" in backend.MCP_NETWORKS and backend.mcp_network_word("targets") == "targets"
    assert "what you release" in box.toolTip()
    assert backend.mcp_set_args("frida", network="targets") == ["mcp", "set", "frida", "--network=targets"]


def test_mcp_allow_option_checks_each_kind(scenario):
    if scenario == "happy":
        assert backend.mcp_allow_option("tcp", "192.168.1.33:27042") == "--allow-tcp=192.168.1.33:27042"
        assert backend.mcp_allow_option("tcp", "[fd00::7]:8080") == "--allow-tcp=[fd00::7]:8080"
        assert backend.mcp_allow_option("host", "gitea.example.org:443") == "--allow-host=gitea.example.org:443"
        assert backend.mcp_allow_option("network", "192.168.1.0/24") == "--allow-private=192.168.1.0/24"
    elif scenario == "sad":
        for kind, value in (("tcp", "192.168.1.33"), ("tcp", "999.1.1.1:22"), ("host", "nohost:443"),
                            ("host", "a.example.org"), ("network", "nonsense"), ("network", "0.0.0.0/0"),
                            ("other", "x")):
            with pytest.raises(ValueError):
                backend.mcp_allow_option(kind, value)
    else:
        with pytest.raises(ValueError, match="port"):
            backend.mcp_allow_option("tcp", "10.0.0.1:70000")


def test_release_a_target_runs_mcp_allow_and_says_a_refusal(qapp, scenario):
    sent = []

    def submit(kind, value, keep, done):
        sent.append((kind, value, keep))
        done(None, ValueError("no MCP server frida") if scenario == "sad" else None)
    dialog = MF.ReleaseTargetDialog(None, "frida", running=scenario != "edge", submit=submit)
    ok = dialog.buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Ok)
    assert not ok.isEnabled(), "nothing typed: nothing to release"
    dialog.value.setText("192.168.1.33")
    assert not ok.isEnabled() and dialog.reason.isVisible() is not None and dialog.reason.text()
    dialog.value.setText("192.168.1.33:27042")
    assert ok.isEnabled() and not dialog.reason.text()
    if scenario == "edge":
        assert dialog.keep.isChecked() and not dialog.keep.isEnabled(), "a server that does not run keeps it"
    dialog.release()
    assert sent == [("tcp", "192.168.1.33:27042", scenario == "edge")]
    if scenario == "sad":
        assert "Not released: no MCP server frida" in dialog.reason.text() and dialog.result() == 0
    else:
        assert dialog.result() == QtWidgets.QDialog.DialogCode.Accepted
    dialog.deleteLater()


def test_the_release_of_a_metadata_service_says_what_it_hands_the_server(qapp):
    """sandbox-ai opens a cloud's metadata service as the human names it - ADDRESS:PORT (0.2.89), another notation of
    it or a network that holds it (0.2.90, the user's decision 2026-12-28; this test said a network of it stays
    sandbox-ai's refusal before): the dialog says the risk (this host's cloud credentials) and leaves Release to the
    human."""
    sent = []
    dialog = MF.ReleaseTargetDialog(None, "terraform", submit=lambda *args: sent.append(args[:3]))
    ok = dialog.buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Ok)
    for value in ("169.254.169.254:80", "[fd00:ec2::254]:80", "[::ffff:169.254.169.254]:80"):
        dialog.value.setText(value)
        assert ok.isEnabled() and "cloud's metadata service" in dialog.reason.text(), value
        assert "cloud credentials" in dialog.reason.text() and dialog.reason.isVisibleTo(dialog)
    dialog.value.setText("10.0.0.7:80")
    assert ok.isEnabled() and not dialog.reason.text()
    dialog.kind.setCurrentIndex(dialog.kind.findData("network"))
    for value in ("169.254.0.0/16", "169.254.169.254/32", "fd00::/8", "::ffff:169.254.0.0/112"):
        dialog.value.setText(value)
        assert ok.isEnabled() and "holds a cloud's metadata service" in dialog.reason.text(), value
        assert "cloud credentials" in dialog.reason.text()
    dialog.value.setText("10.0.0.0/8")
    assert ok.isEnabled() and not dialog.reason.text()
    dialog.deleteLater()


def test_sai_host_mcp_allow_runs_the_command_here(sai, homes):
    with pytest.raises(ValueError, match="no MCP server nosuch"):
        sai.host_mcp_allow("local", "nosuch", "tcp", "10.0.0.1:22")
    with pytest.raises(ValueError, match="not an MCP server"):
        sai.host_mcp_allow("local", "bad name", "tcp", "10.0.0.1:22")


def test_properties_show_what_was_refused_and_released(qapp, sai, homes):
    info = {"name": "frida", "kind": "image", "own": True,
            "definition": {"image": IMAGE, "network": "targets", "env": []},
            "released": {"frida": {"allow_tcp": ["192.168.1.33:27042"]}},
            "refused": [{"time": "2026-11-27T10:00:00Z", "address": "192.168.1.40", "port": 5037, "protocol": "tcp",
                         "why": "not released for it", "release": "sandbox-ai mcp allow frida --allow-tcp "
                                                                  "192.168.1.40:5037"}]}
    dialog = MF.ServerPropertiesDialog(None, sai, info)
    texts = " ".join(label.text() for label in dialog.findChildren(QtWidgets.QLabel))
    assert "192.168.1.33:27042" in texts and "sandbox-ai mcp allow frida --allow-tcp 192.168.1.40:5037" in texts
    assert dialog.network.currentData() == "targets"
    dialog.deleteLater()


def test_the_mcp_page_has_release_a_target_for_one_server(qapp, sai, homes, monkeypatch):
    from sandbox_ai_app import ui
    monkeypatch.setattr(ui.McpPage, "refresh", lambda self: None)
    monkeypatch.setattr(ui.McpPage, "load_catalog", lambda self, auto=False: None)
    page = ui.McpPage(sai)
    # (no server selected: greyed with that reason - audit r4 P16 -, its own tooltip back with a selection)
    assert page.release_button in page.server_buttons and "sandbox-ai mcp allow" in page.release_button._tooltip
    assert not page.release_button.isEnabled() and "Select a server first." in page.release_button.toolTip()
    page.deleteLater()


def test_a_boards_link_round_trips_in_the_mode_high(sai, homes):
    board = B.from_argv(sai, "claude", ["--mode", "high", "--mcp", "frida", "--service",
                                        "android-emulator:device=/dev/kvm", "--mcp-service", LINK])
    argv = B.to_argv(sai, board)
    assert [argv[i + 1] for i, a in enumerate(argv) if a == "--mcp-service"] == [LINK]
    assert ("--mode", "high") in list(zip(argv, argv[1:]))
    modes = sai.launcher.MODES
    a = sai.launcher.parse_args(["claude", "--mode", "high", "--mcp", "frida", "--mcp-service", LINK])
    assert not [why for kinds, given, why in modes.RULES if "high" in kinds and given(a, sai.launcher)
                and "service of the start" in why], "the mode high allows the link"


GITEA = {"id": "mcp:gitea", "name": "gitea", "kind": "oci", "network": "full", "image": "ghcr.io/x/gitea",
         "env": [{"name": "GITEA_HOST", "description": "Your Gitea", "secret": False, "required": False}],
         "mounts": [], "targets": {"note": "Release your Gitea", "from": [{"variable": "GITEA_HOST", "form": "url"}]}}


def typed(env, variable, value):
    row = env.widgets[variable]
    row["source"].setCurrentIndex(row["source"].findData("value"))
    row["value"].setText(value)


def test_the_add_dialog_proposes_the_address_you_gave_it(qapp, sai, scenario):
    from sandbox_ai_app import ui
    parent = QtWidgets.QWidget()
    parent.sai = sai
    dialog = ui.AddServerDialog(parent, dict(GITEA))
    assert dialog.network.currentData() == "targets", "its target is yours: only what you release"
    assert not dialog.given.isVisible() and not dialog.given.wanted()
    if scenario == "happy":
        typed(dialog.env, "GITEA_HOST", "https://gitea.example.org")
        dialog.update_state()
        assert dialog.given.text() == "Release gitea.example.org:443, the address you gave it"
        assert dialog.given.isChecked() and "--allow-given" in dialog.arguments("mcp:gitea")
    elif scenario == "sad":  # unchecked: nothing released (the command says how, sandbox-ai prints it)
        typed(dialog.env, "GITEA_HOST", "https://gitea.example.org")
        dialog.update_state()
        dialog.given.setChecked(False)
        assert "--allow-given" not in dialog.arguments("mcp:gitea")
    else:  # another network chosen, or nothing a target: no box
        typed(dialog.env, "GITEA_HOST", "https://localhost:3000")
        dialog.update_state()
        assert not dialog.given.wanted() and "--allow-given" not in dialog.arguments("mcp:gitea")
        typed(dialog.env, "GITEA_HOST", "https://gitea.example.org")
        dialog.network.setCurrentIndex(dialog.network.findData("full"))
        assert not dialog.given.wanted()
    dialog.deleteLater()
    parent.deleteLater()


def test_properties_propose_the_address_of_a_variable_changed_there(qapp, sai, homes):
    definition = {"image": IMAGE, "network": "targets", "source": "mcp:gitea", "env": []}
    info = {"name": "gitea", "kind": "image", "own": True, "definition": definition}
    dialog = MF.ServerPropertiesDialog(None, sai, info, GITEA)
    typed(dialog.env, "GITEA_HOST", "http://192.168.1.10:3000")
    dialog.update_state()
    assert dialog.given.text() == "Release 192.168.1.10:3000, the address you gave it"
    assert dialog.arguments()[:4] == ["mcp", "set", "gitea", "--allow-given"]
    dialog.deleteLater()
    released = MF.ServerPropertiesDialog(None, sai, {**info, "definition": {**definition, "allow_tcp": ["10.0.0.1:1"]}},
                                         GITEA)
    typed(released.env, "GITEA_HOST", "http://192.168.1.10:3000")
    released.update_state()
    assert not released.given.wanted(), "something released already: nothing proposed"
    released.deleteLater()
