"""The images in use kept current, through the real ./sandbox-ai with only Podman faked (live_fakes.py).

- `sandbox-ai update --scheduled` (the update timer's run) rebuilds the stale image a kept start names, not one
  nobody uses, once a day; images_refresh off: nothing.
- a start of a stale image goes on with it, says so in one line and builds it in the background
  (`update --refresh-image`): the next start finds it current.
- `sandbox-ai outdated --update --yes` with 14 stale images (12 agents, the variant tor of claude, ARTEX) builds each
  of them (user report 2026-12-26: 0.2.86 only named them).
"""
import json
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from live_fakes import Host  # noqa: E402

OLD = {"sandbox-ai.build-hash": "0" * 64, "sandbox-ai.agent-version": "1.0.0"}
QUIET = {"update_mode": "off", "mcp_update_mode": "off", "toolchain_update_mode": "off", "packages_sync": "off"}


def quiet(host, **more):
    """No network asked by the timer's run: the update mode, the catalogs' and the package copy's all off."""
    path = host.home / ".config/sandbox-ai/defaults.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"version": 1, **QUIET, **more}))


def built(host, image):
    return [call for call in host.builds() if image in " ".join(call)]


def kept_start(host, agent, name):
    made = host.run(agent, "--name", name, env={"FAKE_PODMAN_RUN": "0:0"}, timeout=300)
    assert f"{name} keeps its HOME" in made.stderr, made.stderr[-2000:]


def test_e2e_the_timer_rebuilds_the_stale_image_a_kept_start_names_and_only_once_a_day(tmp_path):
    host = Host(tmp_path / "h")
    quiet(host)
    kept_start(host, "codex", "kept1")
    host.add_image("localhost/codex-sandbox:latest", "localhost/qwen-sandbox:latest", labels=OLD)
    before = len(host.builds())
    ran = host.run("update", "--scheduled", timeout=600)
    assert ran.returncode == 0, ran.stdout + ran.stderr
    assert "images: building codex" in ran.stdout + ran.stderr, ran.stdout + ran.stderr
    assert built(host, "localhost/codex-sandbox:latest") and not built(host, "localhost/qwen-sandbox:latest"), \
        "qwen is stale too, but no start names it"
    assert "--newest" not in " ".join(" ".join(c) for c in host.builds()[before:])
    host.add_image("localhost/codex-sandbox:latest", labels=OLD)  # (stale again, for the same reason)
    count = len(host.builds())
    host.run("update", "--scheduled", timeout=600, env={"SANDBOX_AI_UPDATE_NOW": str(time.time() + 2 * 3600)})
    assert len(host.builds()) == count, "built today already: not again"
    host.run("update", "--scheduled", timeout=600, env={"SANDBOX_AI_UPDATE_NOW": str(time.time() + 2 * 86400)})
    assert len(host.builds()) == count + 1, "the next day it is"
    quiet(host, images_refresh="off")
    host.add_image("localhost/codex-sandbox:latest", labels=OLD)
    host.run("update", "--scheduled", timeout=600, env={"SANDBOX_AI_UPDATE_NOW": str(time.time() + 5 * 86400)})
    assert len(host.builds()) == count + 1, "images_refresh off: nothing by itself"


def test_e2e_a_start_of_a_stale_image_goes_on_and_builds_it_in_the_background(tmp_path):
    host = Host(tmp_path / "h")
    quiet(host)
    host.add_image("localhost/codex-sandbox:latest", labels=OLD)
    started = host.run("codex", env={"FAKE_PODMAN_RUN": "0:0"}, timeout=300)
    assert "a newer image of codex is being built; the next restart takes it" in started.stderr, started.stderr
    runs = [call for call in host.calls() if call[:2] == ["run", "--rm"] and "--pod" in call]
    assert runs, "the start went on with the image there: " + started.stderr[-1500:]
    deadline = time.time() + 120
    while time.time() < deadline and not built(host, "localhost/codex-sandbox:latest"):
        time.sleep(0.5)
    assert built(host, "localhost/codex-sandbox:latest"), "built in the background"
    log = host.home / ".local/state/sandbox-ai/image-refresh.log"
    deadline = time.time() + 60
    while time.time() < deadline and "built" not in (log.read_text() if log.exists() else ""):
        time.sleep(0.5)
    again = host.run("codex", env={"FAKE_PODMAN_RUN": "0:0"}, timeout=300)
    assert "a newer image" not in again.stderr, "the next start takes the new one: nothing to say"
    assert host.leftovers(wait=10) == {}


def test_e2e_outdated_update_builds_fourteen_images_with_a_variant_and_artex(tmp_path):
    host = Host(tmp_path / "h")
    quiet(host)
    agents = ["claude", "codex", "opencode", "opencode2", "hermes", "dsh", "qwen", "goose", "openhands", "nanobot",
              "letta", "pi"]
    made = host.run("images", "new", "tor", "--from", "claude", timeout=120)
    assert made.returncode == 0, made.stdout + made.stderr
    host.add_image(*[f"localhost/{agent}-sandbox:latest" for agent in agents], "localhost/claude-sandbox-tor:latest",
                   labels=OLD)
    host.add_image("localhost/sandbox-ai-artex:latest", labels={"sandbox-ai.role": "artex",
                                                               "sandbox-ai.build-hash": "0" * 64})
    listed = json.loads(host.run("outdated", "--json", timeout=300).stdout)
    names = sorted(item["name"] for item in listed["items"] if item["kind"] == "image")
    assert names == sorted([*agents, "tor", "artex"]) and len(names) == 14, names
    taken = host.run("outdated", "--update", "--yes", "--json", timeout=1800)
    result = json.loads(taken.stdout)
    rows = {row["name"]: row["status"] for row in result["done"]["images"]}
    assert rows == {name: "updated" for name in names}, (rows, taken.stderr[-3000:])
    assert "image 14 of 14" in taken.stderr
    for image in [*(f"localhost/{a}-sandbox:latest" for a in agents), "localhost/claude-sandbox-tor:latest",
                  "localhost/sandbox-ai-artex:latest"]:
        assert built(host, image), image
    assert [item for item in result["items"] if item["kind"] == "image"] == [], "the list read again: none left"
