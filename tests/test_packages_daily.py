"""The package guard's copy, built at the installation and refreshed once a day: the signed copy when the release
source publishes one, else OSV's dumps (fakes for every download - the real dumps are never fetched), the retry after
a failure, the atomic replacement, the setting packages_sync, the update timer that runs it, and the texts."""
import io
import json
import os
from pathlib import Path
import shutil
import sys
import threading
import time
import zipfile

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import release_kit  # noqa: E402
from test_packages_cmd import ADVISORIES, _plenty_of_room, pk, published  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
needs_ssh = pytest.mark.skipif(not shutil.which("ssh-keygen"), reason="needs ssh-keygen")
DAY, HOUR = 86400, 3600
T0 = 1795000000.0  # 2026-11-18 (the clock of the tests)


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.delenv("SANDBOX_AI_SOURCE", raising=False)
    monkeypatch.setenv("SANDBOX_AI_OSV_DUMPS", "http://127.0.0.1:9")  # (a mirror that is not there: no real dump)
    _plenty_of_room(monkeypatch)
    monkeypatch.setattr(pk, "OLD_DAYS", 10 ** 6)  # (how old a signed copy may be: its own test, test_packages_format2)
    return tmp_path


def dump_zips():
    """{OSV ecosystem name: the bytes of its all.zip} for ADVISORIES: what OSV's dump of each ecosystem holds."""
    names = {theirs: ours for ours, theirs in pk.OSV_NAMES.items()}
    result = {}
    for theirs in names:
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            for entry in ADVISORIES:
                if entry["affected"][0]["package"]["ecosystem"] == theirs:
                    archive.writestr(f"{entry['id']}.json", json.dumps(entry))
            archive.writestr("GHSA-unrelated.json", "{}")
        result[theirs] = buffer.getvalue()
    return result


# Datadog's manifests as its repository has them: a package made to be malware (null), a compromised one's versions.
DATADOG = {"npm": {"evil-pkg": None, "dd-only-evil": None, "left-pad": ["1.3.1", "1.3.9"], "bad name": None},
           "pypi": {"reqeusts": None, "requests": ["2.99.0", "2.98.0"], "dd-only": None}}


class FakeDumps:
    """A download that serves dump_zips() (or fails), and remembers what it was asked for."""

    def __init__(self, fail=None):
        self.zips, self.asked, self.fail, self.paths, self.datadog = dump_zips(), [], fail, [], []

    def __call__(self, url, limit, into=None, progress=None, timeout=None):
        if url.endswith("/manifest.json"):  # (Datadog's manifests: scripts/publish_osv.py asks for them)
            self.datadog.append(url)
            return json.dumps(DATADOG[url.rsplit("/", 2)[-2]]).encode()
        self.asked.append(url)
        if self.fail:
            raise ValueError(f"{url}: {self.fail}")
        theirs = url.rsplit("/", 2)[-2].replace("%2E", ".")
        data = self.zips[theirs]
        self.paths.append(getattr(into, "name", None))
        for start in range(0, len(data), 400):
            into.write(data[start:start + 400])
            if progress:
                progress(min(len(data), start + 400), len(data))
        return b""


def no_osv(*args, **kwargs):
    raise AssertionError("OSV's dumps were fetched")


# --- the build from OSV's dumps shows its progress and keeps no dump ----------------------------------------------------

def test_the_osv_build_shows_progress_and_deletes_the_dumps(home):
    said, dumps = [], FakeDumps()
    info = pk.sync_osv(out=said.append, download=dumps, progress=True)
    assert info["present"] and not info["signed"] and info["total"] == 9
    assert len(dumps.asked) == 8 and all(url.startswith(pk.osv_dumps()) for url in dumps.asked)
    assert any(line.strip().startswith("npm: ") and "KiB" in line and "%" in line for line in said), said
    # the dumps are temporary: nothing but the copy is left beside it, and every dump was gone when the next came
    assert sorted(path.name for path in pk.data_dir().parent.iterdir()) == ["osv-malicious"]
    assert all(not Path(path).exists() for path in dumps.paths)


def test_the_osv_build_asks_for_disk_space_first_and_says_what_is_missing(home, monkeypatch):
    monkeypatch.setattr(shutil, "disk_usage", lambda path: shutil._ntuple_diskusage(10 << 30, 10 << 30, 100 << 20))
    with pytest.raises(ValueError, match=r"not enough free disk space.*100 MiB.*OSV's dumps need"):
        pk.sync_osv(out=lambda line: None, download=no_osv)
    assert not pk.status()["present"]


def test_the_osv_dumps_can_come_from_a_mirror_of_your_own(home, monkeypatch):
    monkeypatch.setenv("SANDBOX_AI_OSV_DUMPS", "https://mirror.example.org/osv/")
    assert pk.osv_dumps() == "https://mirror.example.org/osv"
    monkeypatch.setenv("SANDBOX_AI_OSV_DUMPS", "http://127.0.0.1:8123")
    assert pk.osv_dumps() == "http://127.0.0.1:8123"
    monkeypatch.setenv("SANDBOX_AI_OSV_DUMPS", "http://mirror.example.org/osv")
    with pytest.raises(ValueError, match="https"):
        pk.osv_dumps()


# --- the replacement is atomic -------------------------------------------------------------------------------------------

def test_the_copy_is_replaced_whole_and_the_old_one_stays_until_then(home, monkeypatch):
    pk.sync_osv(out=lambda line: None, download=FakeDumps())
    before = {path.name: path.read_bytes() for path in pk.data_dir().iterdir()}
    seen = []
    real = pk.install

    def broken(directory, manifest, files, state):
        # the new copy fails half way (a full disk): the old one is whole at that moment and after it
        seen.append({path.name for path in Path(directory).iterdir()})
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(pk, "install", broken)
    with pytest.raises(OSError):
        pk.sync_osv(out=lambda line: None, download=FakeDumps())
    monkeypatch.setattr(pk, "install", real)
    assert {path.name: path.read_bytes() for path in pk.data_dir().iterdir()} == before
    assert pk.status()["problem"] is None


def test_a_running_guard_keeps_the_lists_it_mapped_when_the_copy_is_replaced(home):
    rt = pk.runtime()
    pk.sync_osv(out=lambda line: None, download=FakeDumps())
    guard_lists = rt.open_package_lists(pk.data_dir())  # what a proxy maps at its start
    assert guard_lists["npm"].find("evil-pkg") == [("MAL-2025-1", None)]
    replacement = FakeDumps()
    # the next dump lists one more package: the copy is replaced while the guard runs
    extra = io.BytesIO()
    with zipfile.ZipFile(extra, "w") as archive:
        archive.writestr("MAL-2026-1.json", json.dumps(ADVISORIES[0] | {"id": "MAL-2026-1", "affected": [
            {"package": {"ecosystem": "npm", "name": "another-evil"}, "versions": ["1.0.0"]}]}))
    replacement.zips["npm"] = extra.getvalue()
    pk.sync_osv(out=lambda line: None, download=replacement, shrink=True)  # (far smaller: said to be wanted)
    assert guard_lists["npm"].find("evil-pkg") == [("MAL-2025-1", None)]          # it still reads its own, whole
    assert rt.open_package_lists(pk.data_dir())["npm"].find("another-evil")        # the next start sees the new one
    assert rt.open_package_lists(pk.data_dir())["npm"].find("evil-pkg") == []


def test_the_swap_of_two_folders_is_one_step_where_the_system_has_it(tmp_path):
    first, second = tmp_path / "a", tmp_path / "b"
    first.mkdir(), second.mkdir()
    (first / "x").write_text("one")
    (second / "x").write_text("two")
    if pk.exchange(first, second):
        assert (first / "x").read_text() == "two" and (second / "x").read_text() == "one"
    else:
        assert (first / "x").read_text() == "one"  # (a system without it: nothing moved, install() renames twice)
    assert pk.exchange(tmp_path / "missing", second) is False


# --- the refresh: the signed copy first, else OSV's dumps ---------------------------------------------------------------

@needs_ssh
def test_the_refresh_takes_the_signed_copy_when_the_source_publishes_a_newer_one(tmp_path, home, monkeypatch):
    key = release_kit.new_key(tmp_path / "key")
    monkeypatch.setattr(pk.module("release_keys"), "load", lambda path=None, ring=None: [(key.kind, key.key)])
    dump = tmp_path / "osv"
    dump.mkdir()
    for entry in ADVISORIES:
        (dump / f"{entry['id']}.json").write_text(json.dumps(entry))
    folder = published(tmp_path, dump, key, generated="2026-11-17T00:00:00Z")
    said = []
    result = pk.refresh(out=said.append, source=folder, download=no_osv, now=T0)
    assert result["ok"] and result["via"] == "signed" and pk.status()["signed"]
    # (its time in this machine's zone, to the minute - cli review R2 2026-12-30)
    made = time.strftime("%Y-%m-%d %H:%M", time.localtime(1794873600))
    assert said == [f"sandbox-ai: the known malicious packages: 9 entries, made {made}, signed by a release key"]
    # the same copy again is not newer - and a signed copy that is not old is not replaced by a build nobody signed
    # (O10: the signature lasted a day; the build would also lose what only the signed copy holds)
    kept = pk.refresh(out=said.append, source=folder, download=no_osv, now=T0 + DAY + 60)
    assert kept["ok"] and kept["via"] == "signed" and pk.status()["signed"] and "it is kept" in said[-1]
    assert pk.next_try(now=T0 + DAY + 60) == T0 + 2 * DAY + 60                       # asked again a day later
    # once it is two weeks old and the source still has no newer one, OSV's dumps give a fresher copy (said: not signed)
    dumps = FakeDumps()
    again = pk.refresh(out=said.append, source=folder, download=dumps, now=T0 + 15 * DAY)
    assert again["ok"] and again["via"] == "osv" and not pk.status()["signed"] and len(dumps.asked) == 8
    # a policy that demands signatures never takes OSV's copy: the signed one stays, said once
    monkeypatch.setattr(pk, "signatures_required", lambda: True)
    held = pk.refresh(out=said.append, source=folder, download=no_osv, now=T0 + 3 * DAY)
    assert not held["ok"] and "require_signed_updates" in held["error"]


def test_the_refresh_builds_from_osv_when_the_source_publishes_nothing(tmp_path, home):
    (tmp_path / "nothing").mkdir()
    said, dumps = [], FakeDumps()
    result = pk.refresh(out=said.append, source=tmp_path / "nothing", download=dumps, now=T0)
    assert result["ok"] and result["via"] == "osv" and result["status"]["total"] == 9
    assert any("built from OSV's dumps" in line and "not signed" in line for line in said), said
    record = json.loads((pk.data_dir().parent / "osv-malicious-sync.json").read_text())
    assert record["attempt"] == record["ok"] == T0 and record["via"] == "osv" and record["error"] is None


def test_a_refresh_that_fails_keeps_the_old_copy_and_says_why(tmp_path, home):
    (tmp_path / "nothing").mkdir()
    pk.sync_osv(out=lambda line: None, download=FakeDumps())
    before = {path.name: path.read_bytes() for path in pk.data_dir().iterdir()}
    said = []
    result = pk.refresh(out=said.append, source=tmp_path / "nothing", download=FakeDumps("connection refused"),
                        now=T0)
    assert not result["ok"] and "connection refused" in result["error"]
    assert {path.name: path.read_bytes() for path in pk.data_dir().iterdir()} == before
    assert "was not refreshed" in said[-1] and "connection refused" in said[-1]
    assert "one hour" in said[-1] and "sandbox-ai packages update" in said[-1]
    record = json.loads((pk.data_dir().parent / "osv-malicious-sync.json").read_text())
    assert record["attempt"] == T0 and "connection refused" in record["error"]


def test_a_second_refresh_at_the_same_time_does_nothing(tmp_path, home):
    (tmp_path / "nothing").mkdir()
    started, release = threading.Event(), threading.Event()

    def slow(url, limit, into, progress=None, timeout=None):
        started.set()
        release.wait(10)
        raise ValueError("stopped")
    first = threading.Thread(target=lambda: pk.refresh(out=lambda line: None, source=tmp_path / "nothing",
                                                       download=slow, now=T0))
    first.start()
    assert started.wait(10)
    said = []
    second = pk.refresh(out=said.append, source=tmp_path / "nothing", download=no_osv, now=T0)
    release.set()
    first.join(10)
    assert second["ok"] is None and second["via"] is None and "being built already" in said[0]


# --- once a day, and an hour after a failure ------------------------------------------------------------------------------

def test_a_refresh_is_due_once_a_day_and_an_hour_after_a_failure(tmp_path, home):
    (tmp_path / "nothing").mkdir()
    assert pk.refresh_due(now=T0) is True                                  # no copy, never tried
    pk.refresh(out=lambda line: None, source=tmp_path / "nothing", download=FakeDumps("offline"), now=T0)
    assert pk.refresh_due(now=T0 + HOUR - 1) is False and pk.refresh_due(now=T0 + HOUR) is True
    pk.refresh(out=lambda line: None, source=tmp_path / "nothing", download=FakeDumps(), now=T0 + HOUR)
    assert pk.refresh_due(now=T0 + HOUR + DAY - 1) is False and pk.refresh_due(now=T0 + HOUR + DAY) is True
    assert pk.refresh_due(now=T0 - 5 * DAY) is True                         # a clock set back is not waited for


def test_a_copy_you_synced_by_hand_counts_for_the_day(home):
    pk.sync_osv(out=lambda line: None, download=FakeDumps())
    now = pk.stamp_seconds(pk.read_json(pk.data_dir() / pk.STATE)["synced"])
    assert pk.refresh_due(now=now + DAY - 5) is False and pk.refresh_due(now=now + DAY + 5) is True


def test_a_damaged_copy_is_due_at_once(home):
    pk.sync_osv(out=lambda line: None, download=FakeDumps())
    now = pk.stamp_seconds(pk.read_json(pk.data_dir() / pk.STATE)["synced"])
    (pk.data_dir() / "npm.list").unlink()
    assert pk.refresh_due(now=now + 60) is True


def test_the_setting_packages_sync_is_daily_unless_you_say_off(home):
    assert pk.sync_setting() == "daily"
    path = home / "config/sandbox-ai/defaults.json"
    path.parent.mkdir(parents=True)
    path.write_text('{"packages_sync": "off"}')
    assert pk.sync_setting() == "off"
    path.write_text('{"packages_sync": "weekly"}')
    assert pk.sync_setting() == "daily"
    path.write_text("{broken")
    assert pk.sync_setting() == "daily"


# --- the texts: status, doctor, a start's note -------------------------------------------------------------------------------

def test_status_shows_the_age_the_last_try_and_the_last_error(tmp_path, home):
    (tmp_path / "nothing").mkdir()
    assert pk.status()["sync"]["setting"] == "daily" and pk.status()["sync"]["last_attempt"] is None
    lines = pk.status_lines(pk.status())
    text = "\n".join(lines)
    assert "no copy of the known malicious packages on this machine" in text
    assert "built from OSV's dumps by the daily update" in text and "sandbox-ai packages update" in text
    pk.refresh(out=lambda line: None, source=tmp_path / "nothing", download=FakeDumps("offline"), now=T0)
    info = pk.status(now=T0 + 60)
    assert info["sync"]["error"] and "offline" in info["sync"]["error"]
    assert info["sync"]["last_attempt"] == pk.stamp(T0) and info["sync"]["last_ok"] is None
    assert info["sync"]["next"] == pk.stamp(T0 + HOUR)
    text = "\n".join(pk.status_lines(info))
    assert "last try" in text and "failed: " in text and "offline" in text and "tries again" in text
    pk.refresh(out=lambda line: None, source=tmp_path / "nothing", download=FakeDumps(), now=T0 + HOUR)
    info = pk.status(now=T0 + HOUR + 60)
    assert info["sync"]["error"] is None and info["sync"]["last_ok"] == pk.stamp(T0 + HOUR)
    assert info["sync"]["next"] == pk.stamp(T0 + HOUR + DAY)
    text = "\n".join(pk.status_lines(info))
    assert "daily" in text and "next" in text and "failed" not in text


def test_status_says_when_the_daily_update_is_off(home):
    (home / "config/sandbox-ai").mkdir(parents=True)
    (home / "config/sandbox-ai/defaults.json").write_text('{"packages_sync": "off"}')
    text = "\n".join(pk.status_lines(pk.status()))
    assert "packages_sync is off" in text and "sandbox-ai packages update" in text


def test_the_note_of_a_start_and_doctor_say_when_the_copy_will_be_built(home):
    launcher = load("agent_sandbox_for_daily_notes", "agent_sandbox.py")
    doctor = load("doctor_for_daily_notes", "doctor.py")
    supply = load("supply_chain_for_daily_notes", "supply_chain.py")
    hint = pk.no_copy_hint(pk.status())
    assert "the daily update builds it" in hint and "sandbox-ai packages update" in hint
    status, title, detail, fix = doctor.check_packages()
    assert status == "warn" and "the daily update builds it" in detail and fix == "sandbox-ai packages update"
    why = supply.offline_findings(pk.status())[0]
    assert "the daily update builds it" in why["why"] and why["fix"] == "sandbox-ai packages update"
    # a failed try is named in all of them
    (home / "data/sandbox-ai").mkdir(parents=True, exist_ok=True)
    (home / "data/sandbox-ai/osv-malicious-sync.json").write_text(json.dumps(
        {"attempt": T0, "ok": None, "error": "offline", "via": None, "wait": HOUR}))
    status, title, detail, fix = doctor.check_packages()
    assert "last try" in detail and "offline" in detail


def load(name, file):
    import importlib.util
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# --- the update timer runs it, whatever the update mode is --------------------------------------------------------------

import subprocess  # noqa: E402

from test_updates import make_tree  # noqa: E402

U = load("updates_for_daily", "updates.py")
PU = U.load_module("packages")  # the module the update's functions use


@pytest.fixture
def tools(home, monkeypatch):
    monkeypatch.setenv("HOME", str(home / "home"))
    monkeypatch.delenv("SANDBOX_AI_UPDATE_NOW", raising=False)
    (home / "home").mkdir(exist_ok=True)
    # no network: OSV's dumps and the release source are fakes
    dumps = FakeDumps()
    monkeypatch.setattr(PU, "fetch", dumps)
    (home / "nothing").mkdir()
    monkeypatch.setattr(U, "settings", lambda: {"mode": "notify", "set": False, "window": "03:00-05:00",
                                                "source": str(home / "nothing")})
    return dumps


def test_the_timer_run_refreshes_the_copy_once_a_day_whatever_the_update_mode_is(home, tools, monkeypatch):
    for mode in ("notify", "off", "auto"):
        shutil.rmtree(PU.data_dir(), ignore_errors=True)
        if PU.record_file().exists():
            PU.record_file().unlink()
        monkeypatch.setattr(U, "settings", lambda mode=mode: {"mode": mode, "set": True, "window": "03:00-05:00",
                                                              "source": str(home / "nothing")})
        said = []
        at = [T0]
        before = len(tools.asked)
        U.sync_packages_along(["--scheduled"], None, said.append, clock=lambda: at[0])
        assert PU.status()["present"] and any("built from OSV's dumps" in line for line in said), (mode, said)
        asked = len(tools.asked) - before
        at[0] += HOUR
        U.sync_packages_along(["--scheduled"], None, said.append, clock=lambda: at[0])   # not again within the day
        assert len(tools.asked) - before == asked
        at[0] += DAY
        U.sync_packages_along(["--scheduled"], None, said.append, clock=lambda: at[0])
        assert len(tools.asked) - before == 2 * asked, mode


def test_a_failed_refresh_is_tried_again_after_an_hour_not_at_every_tick(home, tools, monkeypatch):
    tools.fail = "offline"
    said, at = [], [T0]

    def run():
        return U.sync_packages_along(["--scheduled"], None, said.append, clock=lambda: at[0])
    run()
    first = len(tools.asked)
    assert first == 1 and any("was not refreshed" in line for line in said)
    for step in (900, 1800, 2700):                   # the timer's ticks (every 15 minutes) within the hour
        at[0] = T0 + step
        run()
    assert len(tools.asked) == first
    at[0] = T0 + HOUR
    tools.fail = None
    run()
    assert PU.status()["present"] and PU.status(now=at[0])["sync"]["error"] is None
    assert PU.status(now=at[0])["sync"]["next"] == PU.stamp(T0 + HOUR + DAY)


def test_with_packages_sync_off_the_timer_refreshes_nothing_and_the_update_syncs_the_signed_copy_as_before(
        home, tools, monkeypatch):
    (home / "config/sandbox-ai").mkdir(parents=True)
    (home / "config/sandbox-ai/defaults.json").write_text('{"packages_sync": "off"}')
    assert U.packages_sync() == "off"
    monkeypatch.setattr(U, "settings", lambda: {"mode": "off", "set": True, "window": "03:00-05:00", "source": None})
    calls = []
    monkeypatch.setattr(U, "sync_packages", lambda source=None, out=print: calls.append(source))
    U.sync_packages_along(["--scheduled"], None, clock=lambda: T0)
    assert calls == [] and tools.asked == []
    U.sync_packages_along(["--install"], "https://forge.example.org/me/sandbox-ai", clock=lambda: T0)
    assert calls == ["https://forge.example.org/me/sandbox-ai"] and tools.asked == []   # the signed copy only


def test_the_refresh_never_fails_the_timer(home, tools, monkeypatch):
    monkeypatch.setattr(PU, "refresh_due", lambda directory=None, now=None: 1 / 0)
    said = []
    assert U.sync_packages_along(["--scheduled"], None, said.append, clock=lambda: T0) is None
    assert len(said) == 1 and "was not refreshed" in said[0]


def test_the_timers_run_refreshes_even_when_the_update_itself_failed(monkeypatch):
    main = load("main_for_daily", "main.py")
    seen = []
    monkeypatch.setattr(main, "module", lambda name: type("U", (), {"sync_packages_along": staticmethod(
        lambda words, source, out: seen.append(list(words))), "sync_with_update": staticmethod(
        lambda out: None)}))
    assert main.update_then_packages(lambda rest: 1, ["--scheduled"]) == 1
    assert seen == [["--scheduled"]]            # the timer's run: the refresh is not the update's
    assert main.update_then_packages(lambda rest: 1, ["--apply"]) == 1
    assert seen == [["--scheduled"]]            # a failed update by hand: nothing fetched


@pytest.fixture
def installed(home, monkeypatch):
    data = home / "share" / "sandbox-ai"
    make_tree(data / "versions" / "1.0.0", "1.0.0")
    os.symlink("versions/1.0.0", data / "current")
    monkeypatch.setattr(U, "own_version", lambda: "1.0.0")
    return {"kind": "user", "tree": str(data / "versions" / "1.0.0"), "data": str(data), "prefix": None,
            "package": None}


@pytest.fixture
def systemctl(monkeypatch):
    calls = []
    monkeypatch.delenv("SANDBOX_AI_NO_TIMER", raising=False)  # (conftest: no test makes a real timer; these are faked)
    schedule = U.load_module("schedule")
    monkeypatch.setattr(schedule.shutil, "which", lambda name: f"/usr/bin/{name}")
    monkeypatch.setattr(schedule.sys, "platform", "linux")

    def run(argv, **kwargs):
        calls.append(list(argv))
        return subprocess.CompletedProcess(argv, 0, "", "")
    return calls, run


def timer_files(home):
    return sorted(path.name for path in (home / "config/systemd/user").glob("sandbox-ai-update.*"))


def test_update_mode_off_keeps_the_timer_for_the_daily_refresh_unless_packages_sync_is_off(
        home, installed, systemctl):
    calls, run = systemctl
    said = []
    U.set_mode("notify", info=installed, out=said.append, run=run)
    assert timer_files(home) == ["sandbox-ai-update.service", "sandbox-ai-update.timer"]
    U.set_mode("off", info=installed, out=said.append, run=run)
    assert timer_files(home) == ["sandbox-ai-update.service", "sandbox-ai-update.timer"]
    # (the images in use are refreshed by it too since 0.2.89's images_refresh: a build asks the network, so mode off
    # no longer "asks nothing else")
    assert any("copy of the known malicious packages" in line and "images_refresh off" in line for line in said)
    assert not any(call[:3] == ["systemctl", "--user", "disable"] for call in calls)
    U.save_settings({"packages_sync": "off"})
    U.set_mode("off", info=installed, out=said.append, run=run)
    assert timer_files(home) == ["sandbox-ai-update.service", "sandbox-ai-update.timer"]  # images_refresh daily
    U.save_settings({"images_refresh": "off"})
    U.set_mode("off", info=installed, out=said.append, run=run)
    assert timer_files(home) == []
    assert ["systemctl", "--user", "disable", "--now", "sandbox-ai-update.timer"] in calls


def test_keep_timer_makes_it_for_daily_and_takes_it_away_for_off_in_mode_off(home, installed, systemctl):
    calls, run = systemctl
    said = []
    U.save_settings({"update_mode": "off"})
    assert U.keep_timer(installed, run, said.append) is True               # packages_sync daily (the default)
    assert timer_files(home) == ["sandbox-ai-update.service", "sandbox-ai-update.timer"]
    assert U.keep_timer(installed, run, said.append) is True               # there already
    U.save_settings({"packages_sync": "off"})
    assert U.keep_timer(installed, run, said.append, ensure=False) is True  # images_refresh daily (the default)
    assert timer_files(home) == ["sandbox-ai-update.service", "sandbox-ai-update.timer"]
    U.save_settings({"images_refresh": "off"})
    assert U.keep_timer(installed, run, said.append, ensure=False) is False
    assert timer_files(home) == []
    # update mode notify wants its timer however packages_sync is set; ensure=False never makes one
    U.save_settings({"update_mode": "notify"})
    assert U.keep_timer(installed, run, said.append, ensure=False) is False and timer_files(home) == []
    # a checkout: no timer of its own is made for it
    U.save_settings({"packages_sync": "daily"})
    assert U.keep_timer({**installed, "kind": "checkout"}, run, said.append) is False and timer_files(home) == []


def test_keep_timer_without_a_timer_system_says_so_and_raises_nothing(home, installed, systemctl, monkeypatch):
    calls, run = systemctl
    said = []
    monkeypatch.setattr(U, "timer_on", lambda *args, **kwargs: (_ for _ in ()).throw(ValueError("no systemctl")))
    assert U.keep_timer(installed, run, said.append) is False
    assert len(said) == 1 and "no update timer" in said[0] and "no systemctl" in said[0]


def test_defaults_set_packages_sync_is_checked_and_keeps_the_timer_in_step(home, monkeypatch):
    dc = load("defaults_cmd_for_daily", "defaults_cmd.py")
    launcher = dc.launcher()
    assert "packages_sync" in launcher.DEFAULTS_KEYS and launcher.PACKAGES_SYNC == PU.SYNC_SETTINGS
    assert "packages_sync" not in launcher.UPDATE_KEYS      # a plain default: `defaults set` takes it
    with pytest.raises(ValueError, match="packages_sync is one of daily, off"):
        dc.cli(["set", "packages_sync", '"weekly"'], out=lambda line: None)
    kept = []
    monkeypatch.setattr(dc, "keep_update_timer", lambda out=print: kept.append(1))
    lines = []
    assert dc.cli(["set", "packages_sync", '"off"'], out=lines.append) == 0
    assert PU.sync_setting() == "off" and kept == [1]
    assert dc.cli(["unset", "packages_sync"], out=lines.append) == 0
    assert PU.sync_setting() == "daily" and kept == [1, 1]
    shown = []
    dc.cli(["show", "--json"], out=shown.append)
    assert json.loads(shown[0])["packages_sync"] == ["daily", "off"]


def test_the_command_line_starts_the_daily_refresh_when_there_is_no_timer_even_in_mode_off(home, tools, monkeypatch):
    started = []
    monkeypatch.setattr(U, "settings", lambda: {"mode": "off", "set": True, "window": "03:00-05:00", "source": None})
    U.cli_hint("status", [], stream=io.StringIO(), clock=lambda: T0, interactive=True,
               start=lambda: started.append(1))
    assert started == [1]                                   # nothing built yet: due
    U.cli_hint("status", [], stream=io.StringIO(), clock=lambda: T0 + 60, interactive=True,
               start=lambda: started.append(1))
    assert started == [1]                                   # one background run at a time
    (home / "config/sandbox-ai").mkdir(parents=True, exist_ok=True)
    # (images_refresh daily also starts a run for a user, never for root: off too, so nothing else is due)
    (home / "config/sandbox-ai/defaults.json").write_text('{"packages_sync": "off", "images_refresh": "off"}')
    U.cli_hint("status", [], stream=io.StringIO(), clock=lambda: T0 + 5 * DAY, interactive=True,
               start=lambda: started.append(1))
    assert started == [1]                                   # packages_sync off: no refresh, mode off: no check


# --- the installation's step ---------------------------------------------------------------------------------------------

def packages_main(argv, monkeypatch=None):
    lines = []
    status = pk.main(argv, out=lines.append)
    return status, lines


def test_the_installation_builds_the_copy_and_falls_back_to_osv_when_nothing_is_published(home, tmp_path, monkeypatch):
    dumps = FakeDumps()
    (tmp_path / "nothing").mkdir()
    monkeypatch.setattr(pk, "fetch", dumps)
    monkeypatch.setattr(pk, "default_source", lambda base=None: str(tmp_path / "nothing"))
    kept = []
    monkeypatch.setattr(pk.module("updates"), "keep_timer", lambda **kwargs: kept.append(1))
    status, lines = packages_main(["update", "--if-missing"])
    assert status == 0 and pk.status()["present"] and not pk.status()["signed"] and kept == [1]
    assert any("fetching" in line for line in lines) and any("%" in line for line in lines)   # the progress is shown
    # there is a copy: nothing more
    before = len(dumps.asked)
    assert packages_main(["update", "--if-missing"])[0] == 0 and len(dumps.asked) == before


def test_an_installation_that_is_offline_goes_on_with_one_line(home, tmp_path, monkeypatch):
    (tmp_path / "nothing").mkdir()
    monkeypatch.setattr(pk, "fetch", FakeDumps("connection refused"))
    monkeypatch.setattr(pk, "default_source", lambda base=None: str(tmp_path / "nothing"))
    monkeypatch.setattr(pk.module("updates"), "keep_timer", lambda **kwargs: None)
    status, lines = packages_main(["update", "--if-missing"])
    assert status == 0 and not pk.status()["present"]
    final = [line for line in lines if "no copy of the known malicious packages yet" in line]
    assert len(final) == 1 and "connection refused" in final[0] and "daily update builds it" in final[0]
    assert not any("was not refreshed" in line for line in lines)
    # the daily job takes over: the failure is recorded, due an hour later
    attempt = pk.read_record()["attempt"]
    assert pk.status()["sync"]["error"] and pk.refresh_due(now=attempt + HOUR + 5)


def test_the_installation_builds_nothing_when_packages_sync_is_off(home, monkeypatch):
    (home / "config/sandbox-ai").mkdir(parents=True)
    (home / "config/sandbox-ai/defaults.json").write_text('{"packages_sync": "off"}')
    monkeypatch.setattr(pk, "fetch", no_osv)
    status, lines = packages_main(["update", "--if-missing"])
    assert status == 0 and not pk.status()["present"] and "packages_sync is off" in lines[0]
    assert packages_main(["update", "--if-due"])[1] == []


def test_packages_update_by_hand_says_how_it_went_and_ends_1_when_nothing_was_made(home, tmp_path, monkeypatch):
    (tmp_path / "nothing").mkdir()
    monkeypatch.setattr(pk, "default_source", lambda base=None: str(tmp_path / "nothing"))
    monkeypatch.setattr(pk, "fetch", FakeDumps("connection refused"))
    status, lines = packages_main(["update"])
    assert status == 1 and "was not refreshed" in lines[-1]
    monkeypatch.setattr(pk, "fetch", FakeDumps())
    status, lines = packages_main(["update", "--json"])
    assert status == 0 and json.loads(lines[-1])["present"] is True


def test_the_installation_step_of_sandbox_ai_install_is_an_item_of_its_own(home, monkeypatch):
    inst = load("install_for_daily", "install.py")
    row = inst.packages_item(pk.status())
    assert row["id"] == "data:malicious-packages" and row["installed"] is False and row["kind"] == "data"
    assert row["command"] == ["packages", "update"] and row["all"] is True
    pk.sync_osv(out=lambda line: None, download=FakeDumps())
    assert inst.packages_item(pk.status())["installed"] is True


def test_sandbox_ai_no_packages_counts_as_packages_sync_off(home, monkeypatch):
    assert pk.sync_setting() == "daily"
    monkeypatch.setenv("SANDBOX_AI_NO_PACKAGES", "1")
    assert pk.sync_setting() == "off" and U.packages_sync() == "off"
    assert pk.status()["sync"]["setting"] == "off"

