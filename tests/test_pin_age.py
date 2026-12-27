"""scripts/pin_age.py: how far each reviewed agent pin lags behind the newest release that is 14 days old - the
release flow's check (scripts/release.py, prepare) that a pin cannot rot again (0.2.87 pinned Claude Code 2.1.337
while the images before carried 2.1.346: a rebuild went older; live bug 2026-12-26). Offline: a fake registry."""
import datetime
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("pin_age_for_tests", ROOT / "scripts" / "pin_age.py")
pa = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pa)
NOW = datetime.datetime(2026, 12, 26, tzinfo=datetime.timezone.utc)


def day(days_ago):
    return (NOW - datetime.timedelta(days=days_ago)).isoformat().replace("+00:00", "Z")


def registry(versions):
    """A fetch that answers every registry: VERSIONS {version: days ago} for each package."""
    def fetch(url):
        if "registry.npmjs.org" in url:
            return {"time": {"created": day(400), **{v: day(d) for v, d in versions.items()}}}
        if "pypi.org" in url:
            return {"releases": {v: [{"upload_time_iso_8601": day(d)}] for v, d in versions.items()}}
        return [{"tag_name": f"v{v}", "published_at": day(d), "draft": False, "prerelease": "-" in v}
                for v, d in versions.items()] if "page=1" in url else []
    return fetch


def test_a_pin_far_behind_fails_the_check(capsys):
    pins = {"9.0.0": 60, "9.1.0": 20, "9.2.0": 3}  # the pin from 60 days ago; 9.1.0 is 20 days old, 9.2.0 too new
    rows = {}
    for agent, what, kind, package, _ in pa.PINS:
        rows[agent] = pa.row(agent, what, kind, package, "9.0.0", NOW, registry(pins))
    assert rows["claude"]["newest_aged"] == "9.1.0" and rows["claude"]["behind_days"] == 40
    assert rows["goose"]["newest_aged"] == "9.1.0"  # (GitHub releases)
    assert rows["nanobot"]["newest_aged"] == "9.1.0"  # (PyPI)


def test_a_release_younger_than_14_days_is_never_wanted():
    found = pa.row("claude", "Claude Code", "npm", "x", "9.0.0", NOW, registry({"9.0.0": 30, "9.9.9": 13}))
    assert found["newest_aged"] == "9.0.0" and found["behind_days"] == 0


def test_pre_releases_count_only_for_a_pin_that_is_one():
    versions = {"1.0.0": 50, "1.1.0-rc.1": 20, "0.2.1-rc.5": 60}
    assert pa.row("x", "x", "npm", "x", "1.0.0", NOW, registry(versions))["newest_aged"] == "1.0.0"
    assert pa.row("x", "x", "npm", "x", "0.2.1-rc.5", NOW, registry(versions))["newest_aged"] == "1.1.0-rc.1"


def test_main_check_exits_1_for_a_stale_pin_and_0_within_the_days(monkeypatch):
    said = []
    stale = registry({version: 60 for version in ("0.0.1",)} | {"999.0.0": 20})
    monkeypatch.setattr(pa, "PINS", (("claude", "Claude Code", "npm", "x", lambda: "0.0.1"),))
    assert pa.main(["--check"], fetch=stale, now=NOW, out=said.append) == 1
    assert "claude 0.0.1 -> 999.0.0" in said[-1]
    assert pa.main([], fetch=stale, now=NOW, out=said.append) == 0  # (the table alone never fails)
    fresh = registry({"0.0.1": 30, "0.0.2": 20})
    assert pa.main(["--check"], fetch=fresh, now=NOW, out=said.append) == 0
    shown = []
    assert pa.main(["--check", "--json"], fetch=stale, now=NOW, out=shown.append) == 1
    assert json.loads(shown[0])["stale"] == ["claude"]


def test_a_registry_that_cannot_be_read_is_said(monkeypatch):
    def broken(url):
        raise OSError("no route")
    monkeypatch.setattr(pa, "PINS", (("claude", "Claude Code", "npm", "x", lambda: "1.0.0"),))
    said = []
    assert pa.main(["--check"], fetch=broken, now=NOW, out=said.append) == 2
    assert any("no route" in line for line in said)


def test_every_reviewed_agent_is_covered_and_the_team_pins_match_its_agents():
    covered = {agent for agent, *_ in pa.PINS}
    agents = {path.name.split(".", 1)[1] for path in (ROOT / "sandbox").glob("Containerfile.*")
              if not path.name.endswith(".lock")} - {"team", "artex", "browser", "torbrowser", "cairn", "ssh", "tor",
                                                    "vpn", "opencode-python"}
    assert agents <= covered, agents - covered
    assert pa.team_problems() == []
    for agent, _, _, _, pin in pa.PINS:
        assert pa.key(pin().lstrip("v")), agent  # each pin read where it is kept
