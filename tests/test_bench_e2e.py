"""The workbench end to end through ./sandbox-ai with live_fakes.py (the fake Podman): `--service bench` as a user
starts it. Its image missing: the start names the build from sandbox-ai's own Containerfile (never a dead end). Its
image there: the plan shows its capabilities and kept folders, and a real start (the fake sandbox runs a few
seconds; this test says the supervisor's go to the services, as the real supervisor does once the firewall is up)
creates its container with the capabilities, the volumes of the kept start and the keys in the environment only, and
puts the key, the `Host bench` block and the pinned host key into the kept HOME of the start."""
import json
from pathlib import Path
import tempfile
import threading
import time

import pytest

from live_fakes import Host

ID = "f" * 64  # (the fake Podman: every image has this ID)
IMAGE = "localhost/sandbox-ai-image-bench:latest"


@pytest.fixture
def host():
    machine = Host(Path(tempfile.mkdtemp(prefix="bench-e2e-", dir=str(Path(__file__).resolve().parents[2] / "bench-tmp")
                                         if (Path(__file__).resolve().parents[2] / "bench-tmp").is_dir() else None)))
    yield machine


def with_image(host):
    config = host.home / ".config/sandbox-ai"
    config.mkdir(parents=True, exist_ok=True)
    (config / "user-images.json").write_text(json.dumps({"version": 1, "images": {"bench": {
        "kind": "built", "id": "sha256:" + ID, "image": IMAGE, "user": "0:0", "ports": [2222], "os": {},
        "builtin": "bench"}}}))
    host.add_image(IMAGE)


def test_without_its_image_the_start_names_its_build(host):
    done = host.run("claude", "--dry-run", "--service", "bench")
    text = done.stdout + done.stderr
    assert "sandbox-ai images build-image bench --builtin bench" in text, text[-3000:]
    assert "Traceback" not in text


def test_the_plan_shows_its_capabilities_and_its_kept_folders(host):
    with_image(host)
    done = host.run("claude", "--dry-run", "--service", "bench", "--name", "lab")
    assert done.returncode == 0, done.stderr[-3000:]
    service = json.loads(done.stdout)["services"][0]
    assert service["name"] == "bench" and service["reachable_at"] == ["localhost:2222"] and service["user"] == "0:0"
    assert service["capabilities"] == ["CHOWN", "DAC_OVERRIDE", "FOWNER", "FSETID"]
    assert [item["path"] for item in service["data"]] == ["/etc", "/usr", "/var", "/opt", "/root", "/home", "/srv"]
    assert {item["kind"] for item in service["data"]} == {"volume"} and service["read_only"] is False
    assert "a workbench" in done.stderr and "ssh bench" in done.stderr and "no SETUID or SETGID" in done.stderr


def say_go(host, stop):
    """The supervisor's go to the services (runtime.SERVICES_GO) in every run's directory, as it says it once the
    sandbox's firewall and proxy are up."""
    runs = host.runtime / "sandbox-ai" / "runs"
    while not stop.is_set():
        for folder in runs.glob("*") if runs.is_dir() else []:
            if folder.is_dir() and (folder / "run.json").exists() and not (folder / "services.go").exists():
                (folder / "services.go").touch()
        time.sleep(0.05)


def test_a_start_creates_it_with_its_keys_and_the_agent_s_home_gets_them(host):
    with_image(host)
    stop = threading.Event()
    thread = threading.Thread(target=say_go, args=(host, stop), daemon=True)
    thread.start()
    try:
        done = host.run("claude", "--service", "bench", "--name", "lab", "--no-tmux",
                        env={"FAKE_PODMAN_RUN": "0:6", "FAKE_PODMAN_MEMBERS": "1"}, timeout=300)
    finally:
        stop.set()
        thread.join(5)
    calls = host.calls()
    created = [call for call in calls if call[:1] == ["create"] and "--name" in call
               and call[call.index("--name") + 1].endswith("-service-bench")]
    assert created, (done.returncode, done.stderr[-4000:])
    argv = created[0]
    assert [word for word in argv if word.startswith("--cap-add=")] == \
        ["--cap-add=CHOWN", "--cap-add=DAC_OVERRIDE", "--cap-add=FOWNER", "--cap-add=FSETID"]
    assert "--cap-drop=ALL" in argv and "--security-opt=no-new-privileges" in argv and "--read-only" not in argv
    assert argv[argv.index("--user") + 1] == "0:0"
    volumes = [argv[i + 1] for i, word in enumerate(argv) if word == "--volume"]
    assert [v.split(":")[1] for v in volumes] == ["/etc", "/usr", "/var", "/opt", "/root", "/home", "/srv"]
    assert all(v.startswith("sandbox-ai-svc-lab_bench-") and not v.endswith(",U") for v in volumes), volumes
    assert "BENCH_AUTHORIZED_KEY" in argv and "BENCH_HOST_KEY" in argv
    assert not [word for word in argv if "PRIVATE KEY" in word or word.startswith("BENCH_AUTHORIZED_KEY=")]
    assert any(word.startswith("type=bind,") and ",dst=/work," in word for word in argv), "the agent's /work"
    made = [call for call in calls if call[:2] == ["volume", "create"]]
    assert len(made) == 7 and all(any(word.startswith("sandbox-ai.service-volume=lab") for word in call)
                                  for call in made), "labelled with the start's key: its delete removes them"
    home = host.home / ".local/state/sandbox-ai/sessions/lab/home"
    key = home / ".ssh/sandbox-ai-bench-bench"
    assert key.is_file() and (key.stat().st_mode & 0o777) == 0o600, done.stderr[-3000:]
    config = (home / ".ssh/config").read_text()
    assert "Host bench\n" in config and "Port 2222" in config and "User root" in config
    known = (home / ".ssh/known_hosts").read_text()
    assert "sandbox-ai-bench-bench ssh-ed25519 " in known and "[127.0.0.1]:2222 ssh-ed25519 " in known
