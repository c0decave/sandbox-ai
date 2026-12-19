"""Where a start gets HTTP/3 interception (0.2.84, stage 2) and where it keeps stage 1: a Podman start whose gateway
parts are fetched (quic_extras.present) mounts them read-only at /sandbox/quic with the gateway beside runtime.py,
tells the proxy its QUIC port (proxy.json "quic") and the firewall to send UDP/443 there, and its browser may speak
QUIC; Bubblewrap, a run behind Tor and a start without the parts keep stage 1 (said once, in one line). The proxy
starts the listener only where proxy.json asks and the parts are whole (quic_serve)."""
import importlib.util
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import home_guard  # noqa: E402

home_guard.ensure()
SPEC = importlib.util.spec_from_file_location("sandbox_quic_launch", ROOT / "sandbox/agent_sandbox.py")
s = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(s)
rt = s.RUNTIME


@pytest.fixture
def parts(tmp_path, monkeypatch):
    """The gateway's parts as `sandbox-ai doctor --fix` leaves them (only the marker: nothing is run here, and the
    check of the files against the wheels - tests/test_quic_extras.py - is taken as passed)."""
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    q = s.load_quic_module()
    monkeypatch.setattr(q, "verified", lambda found, lock, marker, arch: (found / q.COMPLETE).read_text() == marker)
    folder = q.folder(q.machine_arch())
    folder.mkdir(parents=True)
    (folder / q.COMPLETE).write_text(q.lock_hash(q.lock_text()))
    return folder


def args(tmp_path, *more):
    return s.parse_args(["codex", "--workspace", str(tmp_path), *more])


def test_a_podman_start_with_the_parts_mounts_them_and_the_gateway(tmp_path, parts):
    a = args(tmp_path)
    assert s.quic_folder(a) == parts
    _, run = s.pod_commands(a, "owned-fixture", tmp_path / "session", tmp_path / "home")
    assert f"type=bind,src={parts},dst=/sandbox/quic,ro,nodev,nosuid" in run
    assert f"type=bind,src={s.HERE / 'quic_gateway.py'},dst=/sandbox/quic_gateway.py,ro,nodev,nosuid" in run
    assert s.proxy_config(a, {}, "connections.jsonl")["quic"] == {"port": rt.QUIC_PORT}


def test_stage_1_alone_without_the_parts_bubblewrap_or_tor(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    a = args(tmp_path)
    assert s.quic_folder(a) is None
    assert "doctor --fix" in capsys.readouterr().err
    assert s.quic_folder(args(tmp_path)) is None and capsys.readouterr().err == ""  # (said once)
    _, run = s.pod_commands(a, "owned-fixture", tmp_path / "session", tmp_path / "home")
    assert not any("/sandbox/quic" in part for part in run)
    assert "quic" not in s.proxy_config(a, {}, "connections.jsonl")


def test_bubblewrap_and_tor_keep_stage_1_even_with_the_parts(tmp_path, parts):
    assert s.quic_folder(args(tmp_path, "--backend", "bwrap")) is None
    tor = args(tmp_path)
    tor.vpn_profile = {"type": "tor"}
    assert s.quic_folder(tor) is None


def test_the_browser_speaks_quic_only_where_the_gateway_is(tmp_path, parts):
    browser = s.load_browser_module()
    a = args(tmp_path, "--browser")
    assert s.quic_folder(a) == parts  # (found once per start: the browser's launcher reads the same answer)
    assert browser.config(a)["quic"] is True
    runtime = importlib.util.spec_from_file_location("browser_runtime_quic", ROOT / "sandbox/browser_runtime.py")
    br = importlib.util.module_from_spec(runtime)
    runtime.loader.exec_module(br)
    cfg = {"screen": "1280x800x24", "quic": True}
    assert "--disable-quic" not in br.chromium_command(cfg, "/p")
    assert "--disable-quic" in br.chromium_command({**cfg, "quic": False}, "/p")
    assert "--disable-quic" in br.chromium_command({"screen": "1280x800x24"}, "/p")
    assert "QUIC through the proxy's HTTP/3 gateway" in " ".join(browser.settings_text(a))


def test_the_browser_settings_say_quic_off_without_the_gateway(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    browser = s.load_browser_module()
    assert "QUIC off" in " ".join(browser.settings_text(args(tmp_path, "--browser")))


def test_the_proxy_listens_for_quic_only_where_asked_and_the_parts_are_whole(tmp_path):
    class Server:
        logged = []

        def log(self, record):
            self.logged.append(record)
    extras = tmp_path / "quic"
    extras.mkdir()
    assert rt.quic_serve(Server(), {"quic": {"port": 0}}, extras) is None  # (not whole)
    (extras / ".complete").write_text("")
    assert rt.quic_serve(Server(), {}, extras) is None  # (not asked)
    server = Server()
    if sys.version_info[:2] != (3, 11):
        assert rt.quic_serve(server, {"quic": {"port": 0}}, extras) is None
        return
    gateway = rt.quic_serve(server, {"quic": {"port": 0}}, extras)
    try:
        assert gateway is not None and server.quic is gateway and gateway.process is None  # (started on first use)
    finally:
        gateway.off()
