"""The HTTP/3 gateway's wheels (sandbox/quic.lock, 0.2.84): every pin names its PyPI upload date, which is at least 14
days before the date the lock was recorded (third-party releases are pinned only once they are that old), each wheel
has its SHA-256 and a URL on PyPI's file host, and both machines of the agent images (x86_64, aarch64) get every
package. Offline: the dates are in the lock."""
import datetime
import importlib.util
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
LOCK = ROOT / "sandbox" / "quic.lock"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


q = load("quic_extras_for_lock", "sandbox/quic_extras.py")
NEEDED = {"aioquic", "pylsqpack", "cryptography", "cffi", "pyopenssl", "service-identity", "certifi", "attrs",
          "pycparser", "typing-extensions"}


def test_every_pin_is_at_least_14_days_old_on_the_recorded_date():
    lock = q.parse_lock(LOCK.read_text())
    recorded = datetime.date.fromisoformat(lock["recorded"])
    assert lock["entries"]
    for entry in lock["entries"]:
        uploaded = datetime.date.fromisoformat(entry["uploaded"])
        assert (recorded - uploaded).days >= 14, entry


def test_too_new_releases_are_not_pinned():
    versions = {(e["name"].lower(), e["version"]) for e in q.parse_lock(LOCK.read_text())["entries"]}
    assert ("aioquic", "1.9.2") in versions
    assert not {("aioquic", "1.9.3"), ("aioquic", "1.10.0")} & versions


def test_every_package_for_both_machines_with_hash_and_pypi_url():
    lock = q.parse_lock(LOCK.read_text())
    assert lock["python"] == "cp311"
    for arch in ("x86_64", "aarch64"):
        names = {e["name"].lower() for e in q.wheels(lock, arch)}
        assert names == NEEDED, arch
    for entry in lock["entries"]:
        assert re.fullmatch(r"[0-9a-f]{64}", entry["sha256"])
        assert entry["url"].startswith("https://files.pythonhosted.org/packages/") and entry["url"].endswith(".whl")
        assert entry["arch"] in ("x86_64", "aarch64", "any")
        assert entry["arch"] == "any" or entry["arch"] in entry["url"]


def test_a_lock_line_that_is_not_one_is_refused():
    import pytest
    with pytest.raises(ValueError):
        q.parse_lock("# recorded: 2026-12-19\n# python: cp311\naioquic 1.9.2 x86_64\n")
    with pytest.raises(ValueError):  # (no recorded date: the age cannot be held)
        q.parse_lock("# python: cp311\n")


def test_third_party_names_every_package_of_the_lock():
    text = (ROOT / "THIRD-PARTY.md").read_text().lower().replace("_", "-")
    for name in NEEDED:
        assert name in text, name
    assert "quic.lock" in text
