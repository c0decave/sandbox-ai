"""What a running start's services leave and how they are reached (service_live.py): `sandbox-ai service add` of the
pcap service (its capability for its container alone, its files= folder of the run made on this host and recorded in
run.json), `service files` and `service get` (also as --json pieces, how the app takes a capture from another host),
`service restart` (run.json "restarting" while it is, then the same container) and `sandbox-ai logs START --service
NAME` (podman logs of its container; once it is gone, its kept output) - against the running session of the
browser's runtime tests (a real supervisor; Podman's answers recorded)."""
import base64
import io
import json

import pytest

import test_browser_runtime as T
from test_browser_runtime import NS, bl, live  # noqa: F401 - the running session's fixture

sl = T.load("service_live_files_test", "service_live.py")
sl._live = bl
SV = bl.services()
PCAP = {"kind": "built", "image": "localhost/sandbox-ai-image-pcap:latest", "id": "sha256:" + "e" * 64,
        "builtin": "pcap", "user": "10001:10001", "ports": [], "os": {}, "reviewed": False, "added": "2026-12-26"}


@pytest.fixture
def svc(live, tmp_path, monkeypatch):
    config = tmp_path / "cfg" / "sandbox-ai"
    config.mkdir(parents=True, exist_ok=True)
    (config / "user-images.json").write_text(json.dumps({"version": 1, "images": {"pcap": PCAP}}))
    monkeypatch.setattr(SV.hostinit_module(), "wants_init", lambda *a, **k: True)
    (live.session / "hosts").write_text("127.0.0.1 localhost agent-session-web\n::1 localhost agent-session-web\n")
    live.make()
    return live


def run_record(live):
    return json.loads((T.L.runs_dir() / "session-web" / "run.json").read_text())


def added(svc, spec="pcap:filter=tcp port 443"):
    result = sl.add("web", spec, out=svc.said.append, run=svc.podman, sleep=lambda s: None)
    assert result["ok"]
    return next(item for item in run_record(svc)["services"] if item["name"] == "pcap")


def test_the_pcap_service_added_gets_its_capability_and_its_folder(svc):
    service = added(svc)
    created = svc.podman.created()[0]
    assert "--cap-add=NET_RAW" in created and "--cap-drop=ALL" in created and "PCAP_FILTER=tcp port 443" in created
    assert service["caps"] == ["NET_RAW"] and service["files"].startswith(str(svc.logs / "service-files" / "web"))
    folder = T.Path(service["files"])
    assert folder.is_dir() and f"type=bind,src={folder},dst=/pcap,rw,nodev,nosuid" in created
    assert any("NET_RAW" in line and "firewall" in line for line in svc.said), "said once, with what it means"


def test_files_and_get_of_what_the_service_wrote(svc, tmp_path, capsys):
    folder = T.Path(added(svc)["files"])
    (folder / "capture.pcap0").write_bytes(b"\xd4\xc3\xb2\xa1" + b"x" * 100)
    (folder / "elsewhere").symlink_to("/etc/passwd")
    result = sl.files("web", out=lambda line: None)
    names = [row["name"] for row in result["files"]]
    assert names == [f"{folder.name}/capture.pcap0"] and result["files"][0]["size"] == 104
    assert result["files"][0]["service"] == "pcap"
    target = tmp_path / "out"
    target.mkdir()
    got = sl.get("web", names[0], str(target), out=lambda line: None)
    assert (target / "capture.pcap0").read_bytes().startswith(b"\xd4\xc3\xb2\xa1")
    with pytest.raises(ValueError, match="there already"):
        sl.get("web", names[0], str(target), out=lambda line: None)
    piece = sl.get("web", names[0], as_json=True, offset=100)
    assert base64.b64decode(piece["data"]) == b"xxxx" and piece["size"] == 104 and piece["more"] is False
    sink = io.BytesIO()
    sl.get("web", names[0], "-", stdout=sink)
    assert sink.getvalue()[:4] == b"\xd4\xc3\xb2\xa1" and got["to"] == str(target / "capture.pcap0")
    for wrong in (f"{folder.name}/elsewhere", "../../etc/passwd", f"{folder.name}/../x"):
        with pytest.raises(ValueError, match="has no file"):
            sl.get("web", wrong, str(target / "x"), out=lambda line: None)
    # The command line (as the app and the web interface run it on the start's host)
    lines = []
    assert sl.main(["files", "web", "--json"], out=lines.append) == 0
    assert json.loads(lines[-1])["files"][0]["name"] == names[0]
    lines.clear()
    assert sl.main(["get", "web", names[0], "--json"], out=lines.append) == 0
    assert base64.b64decode(json.loads(lines[-1])["data"])[:4] == b"\xd4\xc3\xb2\xa1"


def test_restart_marks_it_restarting_meanwhile(svc):
    service = added(svc)
    seen = []
    original = svc.podman.__call__

    def podman(argv, **kwargs):
        if argv[1:2] == ["restart"]:
            seen.append(next(item for item in run_record(svc)["services"] if item["name"] == "pcap").get("restarting"))
        return original(argv, **kwargs)
    result = sl.restart("web", "pcap", out=svc.said.append, run=podman, sleep=lambda s: None)
    assert result["ok"] and seen == [True]
    assert ["restart", "--time", "10", service["container"]] in [call[-4:] for call in svc.podman.calls] or \
        any(call[:1] == ["restart"] and call[-1] == service["container"] for call in svc.podman.calls)
    assert next(item for item in run_record(svc)["services"] if item["name"] == "pcap")["restarting"] is False
    with pytest.raises(ValueError, match="runs no service named db"):
        sl.restart("web", "db", out=svc.said.append, run=podman)


def test_logs_of_a_service(svc, capsys):
    service = added(svc)
    lines = []
    assert sl.logs_command("web", "pcap", 50, as_json=True, run=svc.podman, out=lines.append) == 0
    found = json.loads(lines[-1])
    assert found["lines"] == ["browser said this"] and found["source"] == "podman" and found["service"] == "pcap"
    logs_call = [call for call in svc.podman.calls if call[:1] == ["logs"]][-1]
    assert logs_call == ["logs", "--tail", "50", service["container"]]
    lines.clear()
    assert sl.logs_command("web", "nothing", as_json=True, run=svc.podman, out=lines.append) == 1
    assert json.loads(lines[-1])["ok"] is False
    # Its container gone: the output kept in the log directory
    (svc.logs / "service-cache-session-web.log").write_text("first\nlast words\n")
    lines.clear()
    assert sl.logs_command("web", "cache", 1, as_json=True, run=svc.podman, out=lines.append) == 0
    assert json.loads(lines[-1])["lines"] == ["last words"]
    # A stopped session's kept output, named by its last run (its folder's session.json: "claude-1a2b3c4d")
    (svc.logs / "service-gone-claude-1a2b3c4d.log").write_text("bye\n")
    entry = dict(sl.start_entry("web")[0], directory=str(svc.logs / "sess"), run=None)
    (svc.logs / "sess").mkdir()
    (svc.logs / "sess" / "session.json").write_text(json.dumps({"run": "claude-1a2b3c4d"}))
    assert sl.kept_output(entry, None, "gone") == svc.logs / "service-gone-claude-1a2b3c4d.log"
    assert sl.kept_output({**entry, "directory": str(svc.logs / "none")}, None, "gone") is None
