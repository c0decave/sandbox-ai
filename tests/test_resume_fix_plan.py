"""`sandbox-ai resume NAME --fix-plan` (direct-fix round 0.2.87, G2): what a resume of a stopped session lacks, as the
launcher's `--fix-plan` says it of a new start - for the app and the web interface, whose Resume runs without a
terminal and before only got "What fixes it (copy these lines), then start again". The real ./sandbox-ai with the
fake Podman (tests/live_fakes.py): nothing is started or saved."""
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import home_guard  # noqa: E402

home_guard.ensure()

import live_fakes as F  # noqa: E402

CLAUDE = "localhost/claude-sandbox:latest"


@pytest.fixture
def host(tmp_path):
    return F.Host(tmp_path / "h")


def stopped(host, name="web", options=()):
    """A stopped session NAME of claude with OPTIONS saved (its record only: it never ran)."""
    directory = host.home / ".local/state/sandbox-ai/sessions" / name
    directory.mkdir(parents=True)
    record = {"agent": "claude", "options": list(options), "name": name, "workspace": str(host.workspace),
              "cwd": str(host.workspace)}
    (directory / "session.json").write_text(json.dumps(record))
    return directory


def plan(done):
    assert done.returncode == 0, done.stderr
    found = json.loads(done.stdout)
    assert found["questions"] in ("all", "each") and found["mode"]
    return {item["id"]: item for item in found["fixes"]}


@pytest.mark.parametrize("command", [("resume",), ("session", "resume")])
def test_the_plan_of_a_resume_names_its_image_not_built(host, command):
    directory = stopped(host)
    before = (directory / "session.json").read_text()
    found = plan(host.run(*command, "web", "--fix-plan"))
    image = next(item for item in found.values() if item["kind"] == "image")
    assert image["verdict"] == "offered" and image["needed"]
    assert image["commands"] == [["sandbox-ai", "build", "claude"]]
    assert (directory / "session.json").read_text() == before, "nothing saved"
    assert not host.builds(), "nothing built"


def test_the_plan_takes_the_resume_options_without_saving_them(host, tmp_path):
    host.add_image(CLAUDE)
    directory = stopped(host)
    before = (directory / "session.json").read_text()
    missing = tmp_path / "apks"
    found = plan(host.run("resume", "web", "--fix-plan", "--mount", f"{missing}:/mnt/apks:ro"))
    assert found[f"folder:{missing}"]["commands"] == [["sandbox-ai", "folder", "create", "--", str(missing)]]
    assert (directory / "session.json").read_text() == before
    assert not missing.exists(), "a plan makes nothing"


def test_a_session_that_lacks_nothing_has_an_empty_plan(host):
    host.add_image(CLAUDE)
    stopped(host)
    assert not [item for item in plan(host.run("resume", "web", "--fix-plan")).values() if item["needed"]]


def test_a_refusal_no_fix_lifts_is_said_and_not_a_plan(host):
    host.add_image(CLAUDE)
    stopped(host, options=["--cpus", "-3"])
    done = host.run("resume", "web", "--fix-plan")
    assert done.returncode != 0 and "cpus" in done.stderr
    said = json.loads(done.stdout)  # no plan: no fix, and the refusal's words for a caller that reads only the JSON
    assert said["fixes"] == [] and "cpus" in said["error"]


def test_fix_plan_goes_without_review_home(host):
    stopped(host)
    done = host.run("resume", "web", "--fix-plan", "--review-home")
    assert done.returncode != 0 and "--fix-plan" in done.stderr
