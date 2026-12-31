"""The copy of the known malicious packages in format 2 and what review O3-O12 (2026-12-25) asked of its host side:
version ranges and the new ecosystems in the lists, Datadog's dataset mixed in at build time, format 1 kept beside it
for older clients (a real 0.2.86 client takes what is published), a copy changed after its sync noticed where it is
read, a start that fetches a missing copy itself, a build that never replaces a good copy with a worse one, a signed
copy that is too old, and `packages check` that never says "not on the list" of a list it could not search."""
import gzip
import importlib.util
import io
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import time

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import release_kit  # noqa: E402
from test_packages_cmd import ADVISORIES, advisory, dump, home, pk, published, rt  # noqa: E402,F401
from test_packages_daily import DATADOG, FakeDumps  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
needs_ssh = pytest.mark.skipif(not shutil.which("ssh-keygen"), reason="needs ssh-keygen")
spec = importlib.util.spec_from_file_location("publish_osv_for_format2", ROOT / "scripts/publish_osv.py")
osv = importlib.util.module_from_spec(spec)
spec.loader.exec_module(osv)


@pytest.fixture(scope="module")
def key(tmp_path_factory):
    return release_kit.new_key(tmp_path_factory.mktemp("format2-key"))


@pytest.fixture
def trusted(key, monkeypatch):
    """The throwaway key is this installation's release key (sandbox/release-signers is never the tests')."""
    monkeypatch.setattr(pk, "trusted_keys", lambda: [(key.kind, key.key)])
    return [(key.kind, key.key)]


def affected(versions=None, events=None, kind="SEMVER"):
    entry = {"package": {"ecosystem": "npm", "name": "x"}}
    if versions is not None:
        entry["versions"] = versions
    if events is not None:
        entry["ranges"] = [{"type": kind, "events": events}]
    return entry


# --- O6: a range is a range ------------------------------------------------------------------------------------------

@pytest.mark.parametrize("entry, ecosystem, versions", [
    (affected(None, [{"introduced": "1.95.6"}, {"fixed": "1.95.8"}]), "npm", {">=1.95.6 <1.95.8"}),
    (affected(["1.95.6", "1.95.7"], [{"introduced": "1.95.6"}, {"fixed": "1.95.8"}]), "npm", {">=1.95.6 <1.95.8"}),
    (affected(None, [{"introduced": "0"}, {"fixed": "0.1.0"}]), "go", {"<0.1.0"}),
    (affected(None, [{"introduced": "0.1.3"}]), "go", {">=0.1.3"}),
    (affected(None, [{"introduced": "1.82.7"}, {"last_affected": "1.82.8"}], "ECOSYSTEM"), "pypi",
     {">=1.82.7 <=1.82.8"}),
    (affected(None, [{"introduced": "1.0.0"}, {"fixed": "1.0.1"}, {"introduced": "2.0.0"}, {"fixed": "2.0.1"}]), "npm",
     {">=1.0.0 <1.0.1", ">=2.0.0 <2.0.1"}),
    (affected(["3.0.0"], [{"introduced": "1.0.0"}, {"fixed": "1.0.1"}]), "npm", {"3.0.0", ">=1.0.0 <1.0.1"}),
    (affected(["1.0.0", "1.0.1"]), "npm", {"1.0.0", "1.0.1"}),
    # every version: from the first release on and never fixed, nothing said, a bound nobody can place, commits only
    (affected(["0.0.1"], [{"introduced": "0"}]), "npm", None),
    (affected(), "npm", None),
    (affected(None, [{"introduced": "not-a-version"}, {"fixed": "1.0.0"}]), "npm", None),
    (affected(None, [{"introduced": "0"}, {"fixed": "abc123"}], "GIT"), "npm", None),
    (affected(["1.0.0"], [{"introduced": "0"}, {"fixed": "abc123"}], "GIT"), "npm", {"1.0.0"}),
])
def test_what_an_advisory_says_of_versions(entry, ecosystem, versions):
    assert pk.affected_versions(entry, ecosystem) == versions


def test_format_1_knows_no_range_and_says_every_version_instead():
    bounded = affected(None, [{"introduced": "1.95.6"}, {"fixed": "1.95.8"}])
    assert pk.affected_versions(bounded, "npm", legacy=True) is None
    assert pk.affected_versions(affected(["1.0.0"], [{"introduced": "1.0.0"}, {"fixed": "1.0.1"}]), "npm",
                                legacy=True) == {"1.0.0"}


def test_a_list_of_format_2_takes_ranges_and_one_of_format_1_refuses_them():
    data = b"a\tMAL-1\t>=1.0.0 <1.0.2,2.0.0\nb\tDATADOG\t*\nc\tGHSA-aaaa-bbbb-cccc\t<=1.0.0\nd\tMAL-2\t>=3.0.0\n"
    assert pk.check_list(data) == 4
    with pytest.raises(ValueError, match="not NAME, advisory and versions"):
        pk.check_list(data, "npm.list", format=1)
    for versions in (b">=", b"<1.0 >=2.0", b">1.0", b">=1.0 <2.0 <3.0", b"1.0 2.0", b">=1.0,,"):
        with pytest.raises(ValueError, match="not NAME, advisory and versions"):
            pk.check_list(b"a\tMAL-1\t" + versions + b"\n")
    with pytest.raises(ValueError, match="not NAME"):  # format 1: a name as long as only format 2 takes
        pk.check_list(("x" * 300).encode() + b"\tMAL-1\t*\n", "go.list", format=1)
    assert pk.check_list(("x" * 300).encode() + b"\tMAL-1\t*\n", "go.list") == 1


def test_the_check_of_a_package_goes_by_the_range(home):  # noqa: F811
    folder = home / "osv"
    folder.mkdir()
    (folder / "MAL-2024-11183.json").write_text(json.dumps(advisory(
        "MAL-2024-11183", "npm", "@solana/web3.js", None, [{"introduced": "1.95.6"}, {"fixed": "1.95.8"}])))
    pk.sync_osv([folder], out=lambda line: None)
    assert pk.lookup("npm:@solana/web3.js@1.95.7")["malicious"] == ["MAL-2024-11183"]
    assert pk.lookup("npm:@solana/web3.js@1.98.0")["malicious"] == []       # clean: it was "KNOWN MALICIOUS"
    assert pk.lookup("npm:@solana/web3.js")["malicious"] == ["MAL-2024-11183"]
    # the allow-list: the package may be allowed (its age), the malicious versions never
    assert pk.lookup("npm:@solana/web3.js", whole=True)["malicious"] == []


# --- the new ecosystems and other advisories of malicious code (O8) ---------------------------------------------------

def test_advisories_of_the_new_ecosystems_and_of_embedded_malicious_code(tmp_path):
    folder = tmp_path / "osv"
    folder.mkdir()
    entries = [
        advisory("MAL-2026-1", "RubyGems", "Evil_Gem", ["0.1.0"]),
        advisory("MAL-2026-2", "NuGet", "Evil.Package", ["1.0.0.0", "01.2.0"]),
        advisory("MAL-2026-3", "Maven", "org.evil:lib", None, [{"introduced": "0"}]),
        advisory("MAL-2026-4", "Packagist", "Evil/Pkg", ["v1.0.0", "dev-main"]),
        advisory("MAL-2026-5", "Maven", "no-colon", ["1.0"]),                                   # no Maven name
        # a compromised release that got a GHSA (ua-parser-js): taken for the versions it names, by its CWE
        advisory("GHSA-pjwm-rvh2-c87w", "npm", "ua-parser-js", ["0.7.29", "0.8.0", "1.0.0"],
                 [{"introduced": "0.7.29"}, {"fixed": "0.7.30"}], database_specific={"cwe_ids": ["CWE-506", "CWE-912"]}),
        advisory("GHSA-whol-epkg-0000", "npm", "whole-pkg", None, [{"introduced": "0"}],
                 database_specific={"cwe_ids": ["CWE-506"]}),                                   # never a whole package
        advisory("GHSA-vuln-0000-0000", "npm", "lodash", ["4.17.20"], database_specific={"cwe_ids": ["CWE-79"]}),
    ]
    with __import__("zipfile").ZipFile(folder / "all.zip", "w") as archive:
        for entry in entries:
            archive.writestr(f"{entry['id']}.json", json.dumps(entry))
    manifest, files = pk.build([folder])
    assert files["rubygems.list"] == b"evil_gem\tMAL-2026-1\t0.1.0\n"
    assert files["nuget.list"] == b"evil.package\tMAL-2026-2\t1.0.0,1.2.0\n"
    assert files["maven.list"] == b"org.evil:lib\tMAL-2026-3\t*\n"
    assert files["packagist.list"] == b"evil/pkg\tMAL-2026-4\t1.0.0,dev-main\n"
    assert files["npm.list"] == b"ua-parser-js\tGHSA-pjwm-rvh2-c87w\t0.8.0,1.0.0,>=0.7.29 <0.7.30\n"
    old, lists = pk.build([folder], format=1)
    assert lists["npm.list"] == b"" and sorted(lists) == ["crates.list", "go.list", "npm.list", "pypi.list"]


# --- Datadog's dataset ------------------------------------------------------------------------------------------------

def test_datadogs_entries_are_marked_and_never_double_what_osv_says(dump):  # noqa: F811
    entries, _ = pk.read_dumps([dump])
    numbers = osv.merge_datadog(pk, entries, DATADOG)
    manifest, files = pk.make_copy(entries, "2026-12-25T00:00:00Z", sources={"datadog": osv.DATADOG_SOURCE})
    assert files["npm.list"].decode().splitlines() == [
        "@bad/scoped\tMAL-2025-8\t>=2.0.0 <2.0.5",
        "dd-only-evil\tDATADOG\t*",                # made to be malware: whole
        "evil-pkg\tMAL-2025-1\t*",                 # OSV lists it whole already: not twice
        "left-pad\tDATADOG\t1.3.9",                # a compromised package: the version OSV has not, never the package
        "left-pad\tMAL-2025-12\t1.3.3",
        "left-pad\tMAL-2025-2\t>=1.3.1 <1.3.2"]
    assert files["pypi.list"].decode().splitlines() == [
        "dd-only\tDATADOG\t*", "reqeusts\tMAL-2025-3\t*", "requests\tDATADOG\t2.98.0",
        "requests\tMAL-2025-4\t2.99.0,2.99.1"]
    assert numbers["npm"] == {"dataset": 4, "in_osv": 1, "added": 2, "whole": 1, "versions": 1, "unreadable": 1}
    assert numbers["pypi"] == {"dataset": 3, "in_osv": 1, "added": 2, "whole": 1, "versions": 1, "unreadable": 0}
    assert manifest["sources"] == {"datadog": osv.DATADOG_SOURCE} and "Apache-2.0" in osv.DATADOG_SOURCE
    # the guard says where a verdict comes from, and OSV's advisory first where both hold a version
    guard = rt.PackageGuard({}, {"npm": rt.PackageList(files["npm.list"])})
    found = guard.verdict({"ecosystem": "npm", "name": "left-pad", "version": "1.3.9"})
    assert found["package"]["malicious"] == "DATADOG" and found["package"]["source"] == "datadog"
    assert "Datadog's malicious-software-packages-dataset" in found["reason"] and "osv.dev" not in found["reason"]
    assert guard.verdict({"ecosystem": "npm", "name": "left-pad", "version": "1.3.1"})["package"]["source"] == "osv"
    assert "malicious" not in guard.verdict({"ecosystem": "npm", "name": "left-pad", "version": "1.3.0"})["package"]


def test_a_datadog_manifest_that_is_none_is_refused():
    for data in (b"<html>rate limited</html>", b"[]", b'{"a": "1.0"}', b'{"a": []}', b"{}"):
        with pytest.raises(SystemExit, match="Datadog's manifest of npm is not one"):
            osv.read_datadog(data, "npm")
    small = json.dumps({f"p{n}": None for n in range(20)}).encode()
    with pytest.raises(SystemExit, match="at least 10000 names"):
        osv.read_datadog(small, "npm")


# --- O9: a build that is implausibly small ------------------------------------------------------------------------

@needs_ssh
def test_the_publisher_refuses_a_copy_below_its_floors_or_far_smaller_than_the_published_one(tmp_path, key, dump,  # noqa: F811
                                                                                              monkeypatch):
    with pytest.raises(SystemExit, match=r"too few advisories in the dumps: npm 4 \(at least 100000\)"):
        osv.build_copy(pk, [dump], tmp_path / "out", key.path)
    monkeypatch.setattr(osv, "FLOORS", dict.fromkeys(osv.FLOORS, 0))
    with pytest.raises(SystemExit, match="implausibly small beside the published one .npm.list came out with 4 "
                                         "entries where the copy here has 400."):
        osv.build_copy(pk, [dump], tmp_path / "out", key.path, before={"npm": 400, "pypi": 2})
    assert not (tmp_path / "out").exists() or not list((tmp_path / "out").iterdir())
    manifests, _ = osv.build_copy(pk, [dump], tmp_path / "out", key.path, before={"npm": 400}, allow_shrink=True)
    assert sorted(manifests) == [1, 2]
    manifests, _ = osv.build_copy(pk, [dump], tmp_path / "out2", key.path, before={"npm": 7, "maven": 1})
    assert manifests[2]["files"]["npm.list"]["entries"] == 4


def test_a_build_here_never_replaces_the_copy_with_a_far_smaller_one(home, dump):  # noqa: F811
    pk.sync_osv([dump], out=lambda line: None)
    before = pk.status()
    small = home / "small"
    small.mkdir()
    (small / "MAL-2025-1.json").write_text(json.dumps(ADVISORIES[0]))
    with pytest.raises(ValueError, match="implausibly small .crates.list came out empty"):
        pk.sync_osv([small], out=lambda line: None)
    assert pk.status()["entries"] == before["entries"] and pk.status()["generated"] == before["generated"]
    assert pk.main(["sync", "--osv", "--from", str(small), "--shrink"], out=lambda line: None) == 0
    assert pk.status()["total"] == 1


# --- O4: a copy changed after the sync -------------------------------------------------------------------------------

@needs_ssh
def test_a_copy_changed_after_the_sync_is_damaged_wherever_it_is_read(tmp_path, home, dump, key, trusted):  # noqa: F811
    folder = published(tmp_path, dump, key, generated=pk.stamp())
    info = pk.sync(folder, out=lambda line: None)
    assert info["signed"] and info["problem"] is None and not pk.damaged(pk.data_dir())
    lists = pk.data_dir()
    whole = (lists / "npm.list").read_bytes()

    def damage(change, why):
        change()
        info = pk.status()
        assert info["present"] and why in info["problem"], info["problem"]
        assert pk.damaged(lists) and pk.next_try() is None           # the refresh is due at once
        # (a field of status: "problem  ..." - aligned fields since cli review R2 2026-12-30)
        assert re.search(r"^  problem +\S", "\n".join(pk.status_lines(info, colour=False)), re.M)
        # the run side says it too: the proxy's own check when it maps the lists
        opened = rt.open_package_lists(lists)
        return opened
    # a line removed
    opened = damage(lambda: (lists / "npm.list").write_bytes(whole.replace(b"evil-pkg\tMAL-2025-1\t*\n", b"")),
                    "damaged: npm.list is not the list that was synced")
    assert opened["npm"].problem == "damaged" and opened["pypi"].problem is None
    guard = rt.PackageGuard({}, opened)
    package = guard.verdict({"ecosystem": "npm", "name": "evil-pkg", "version": "1.0.0"})["package"]
    assert package["malicious_checked"] is False and package["unchecked"] == "damaged"
    # `packages check` never says "not on the list" of it
    said = []
    assert pk.main(["check", "npm:evil-pkg@1.0.0"], out=said.append) == 2
    assert said == ["npm:evil-pkg@1.0.0: NOT CHECKED (the copy here is damaged (damaged: npm.list is not the list "
                    "that was synced (it does not match its checksum)))"]
    # five lines moved; a list cut to nothing
    (lists / "npm.list").write_bytes(b"".join(reversed(whole.splitlines(keepends=True))))
    assert "damaged: npm.list" in pk.status()["problem"]
    opened = damage(lambda: (lists / "npm.list").write_bytes(b""), "damaged: npm.list")
    assert opened["npm"].problem == "no list" and len(opened["npm"]) == 0
    (lists / "npm.list").write_bytes(whole)
    assert pk.status()["problem"] is None
    # the signature deleted, or another one's
    signature = (lists / pk.SIGNATURE).read_bytes()
    damage(lambda: (lists / pk.SIGNATURE).unlink(), "its signature (osv-malicious.json.sig) is gone")
    other = release_kit.new_key(tmp_path / "other-key")
    damage(lambda: (lists / pk.SIGNATURE).write_bytes(pk.module("release_keys").sign(
        (lists / pk.MANIFEST).read_bytes(), other.path, pk.osv_ring())), "not a trusted release key")
    (lists / pk.SIGNATURE).write_bytes(signature)
    assert pk.status()["problem"] is None
    # a damaged copy is replaced by the same published one (it was "not newer")
    (lists / "pypi.list").write_bytes(b"")
    assert pk.refresh(out=lambda line: None, source=folder, download=None)["via"] == "signed"
    assert pk.status()["problem"] is None and pk.lookup("pypi:reqeusts")["malicious"] == ["MAL-2025-3"]


# --- O3: no copy is said, and fetched there and then ------------------------------------------------------------------

@needs_ssh
def test_a_start_fetches_the_signed_copy_when_there_is_none_or_it_is_damaged(tmp_path, home, dump, key, trusted,  # noqa: F811
                                                                             monkeypatch):
    monkeypatch.delenv("SANDBOX_AI_NO_PACKAGES", raising=False)
    monkeypatch.delenv("SANDBOX_AI_NO_PACKAGES_FETCH", raising=False)
    folder = published(tmp_path, dump, key, generated=pk.stamp())
    said = []
    info = pk.ensure(out=said.append, source=folder)
    assert info["present"] and info["signed"] and not info["problem"]
    assert said[0] == "sandbox-ai: fetching the signed copy of the known malicious packages (none on this machine)"
    assert "signed by a release key" in said[-1] and len(said) == 2
    del said[:]
    assert pk.ensure(out=said.append, source=folder)["present"] and said == []      # there and whole: not a word
    (pk.data_dir() / "npm.list").write_bytes(b"")
    info = pk.ensure(out=said.append, source=folder)
    assert not info["problem"] and "the copy here is damaged" in said[0]


def test_a_start_that_cannot_fetch_it_says_so_and_goes_on(tmp_path, home, monkeypatch):  # noqa: F811
    monkeypatch.delenv("SANDBOX_AI_NO_PACKAGES", raising=False)
    monkeypatch.delenv("SANDBOX_AI_NO_PACKAGES_FETCH", raising=False)
    (tmp_path / "nothing").mkdir()
    said = []
    info = pk.ensure(out=said.append, source=tmp_path / "nothing")
    assert info["present"] is False and "not fetched (no copy of the known malicious packages is published" in said[-1]
    assert "downloads of this run are not looked up in it" in said[-1]
    # packages_sync off: yours to say - asked once, and nothing is fetched without a yes
    (home / "config/sandbox-ai").mkdir(parents=True)
    (home / "config/sandbox-ai/defaults.json").write_text('{"packages_sync": "off"}')
    asked = []
    del said[:]
    assert pk.ensure(out=said.append, source=tmp_path / "nothing")["present"] is False and said == []
    pk.ensure(out=said.append, source=tmp_path / "nothing", ask=lambda text: asked.append(text) or False)
    assert len(asked) == 1 and "Fetch the signed copy now?" in asked[0] and said == []
    pk.ensure(out=said.append, source=tmp_path / "nothing", ask=lambda text: True)
    assert said and said[0].startswith("sandbox-ai: fetching the signed copy")


def test_a_try_that_just_failed_is_not_made_again_by_every_start(tmp_path, home, monkeypatch):  # noqa: F811
    monkeypatch.delenv("SANDBOX_AI_NO_PACKAGES", raising=False)
    monkeypatch.delenv("SANDBOX_AI_NO_PACKAGES_FETCH", raising=False)
    (tmp_path / "nothing").mkdir()
    monkeypatch.setattr(pk, "default_source", lambda base=None: tmp_path / "nothing")
    said = []
    pk.ensure(out=said.append)
    assert len(said) == 2 and "not fetched (" in said[1]
    record = pk.read_record()
    assert record["error"] and record["attempt"] and pk.status()["sync"]["error"]
    del said[:]
    assert pk.ensure(out=said.append)["present"] is False and said == []  # within the wait: no second try
    monkeypatch.setattr(pk.time, "time", lambda: record["attempt"] + pk.RETRY_AFTER + 1)
    pk.ensure(out=said.append)
    assert said and said[0].startswith("sandbox-ai: fetching the signed copy")
    # the tests' switch: a start fetches nothing
    monkeypatch.setenv("SANDBOX_AI_NO_PACKAGES_FETCH", "1")
    del said[:]
    monkeypatch.setattr(pk.time, "time", lambda: record["attempt"] + 3 * pk.RETRY_AFTER)
    assert pk.ensure(out=said.append)["present"] is False and said == []


# --- O11, O12 ---------------------------------------------------------------------------------------------------------

@needs_ssh
def test_a_signed_copy_older_than_a_month_is_taken_only_when_you_say_so(tmp_path, home, dump, key, trusted,  # noqa: F811
                                                                        monkeypatch):
    monkeypatch.setattr(pk, "OLD_DAYS", 30)
    old = published(tmp_path, dump, key, "old", generated=pk.stamp(time.time() - 45 * 86400))
    with pytest.raises(ValueError, match="was made 45 days ago .* older than 30 days.*sync --old"):
        pk.sync(old, out=lambda line: None)
    assert pk.status()["present"] is False
    assert pk.main(["sync", "--from", str(old), "--old"], out=lambda line: None) == 0
    assert pk.status()["age_days"] == 45 and pk.status()["stale"]


def test_packages_check_without_a_copy_says_not_checked_and_ends_2(home, dump, capsys):  # noqa: F811
    said = []
    assert pk.main(["check", "npm:axios@1.14.1"], out=said.append) == 2
    assert said == ["npm:axios@1.14.1: NOT CHECKED (no copy of the known malicious packages on this machine)"]
    assert "not checked" in capsys.readouterr().err
    pk.sync_osv([dump], out=lambda line: None)
    assert pk.main(["check", "npm:axios@1.14.1"], out=said.append) == 0 and said[-1].endswith("not on the list")
    assert pk.main(["check", "npm:evil-pkg@1.0.0", "npm:axios@1.14.1"], out=said.append) == 1
    assert pk.main(["check", "rubygems:rails@7.1.0"], out=said.append) == 2          # a list with nothing in it
    assert said[-1] == "rubygems:rails@7.1.0: NOT CHECKED (the copy here has no list of rubygems)"
    (pk.data_dir() / "go.list").unlink()
    assert pk.main(["check", "go:github.com/boltdb-go/bolt@1.3.1"], out=said.append) == 2
    assert "NOT CHECKED (the copy here is damaged (missing: go.list))" in said[-1]
    found = []
    assert pk.main(["check", "--json", "npm:axios@1.14.1"], out=found.append) == 2
    assert json.loads(found[0])[0]["checked"] is False


# --- the two formats side by side: what an older client takes ---------------------------------------------------------

@needs_ssh
def test_this_client_takes_format_2_and_format_1_from_a_source_that_has_no_other(tmp_path, home, dump, key, trusted):  # noqa: F811
    both = tmp_path / "both"
    for shape in (1, 2):
        published(tmp_path, dump, key, "both", generated=pk.stamp(), format=shape)
    info = pk.sync(both, out=lambda line: None)
    assert info["format"] == 2 and info["without"] == [] and info["entries"]["maven"] == 1
    only_old = published(tmp_path, dump, key, "only-old", generated=pk.stamp(time.time() + 60), format=1)
    # (review 3, B9) over the copy of format 2 here it is taken only when you say so: it has four lists less
    with pytest.raises(ValueError, match="of format 1 and the one here of format 2 .*rubygems, nuget, maven, "
                                         "packagist.*not taken.*sync --old"):
        pk.sync(only_old, out=lambda line: None)
    assert pk.status()["format"] == 2 and pk.status()["problem"] is None
    assert pk.main(["sync", "--from", str(only_old), "--old"], out=lambda line: None) == 0
    info = pk.status()
    assert info["format"] == 1 and info["without"] == ["rubygems", "nuget", "maven", "packagist"] and info["signed"]
    shown = "\n".join(pk.status_lines(info, colour=False))  # (aligned fields since cli review R2 2026-12-30)
    assert re.search(r"^  no list of +rubygems, nuget, maven, packagist", shown, re.M)
    # the run says which ecosystems it cannot look up
    lists = rt.open_package_lists(pk.data_dir())
    assert lists["maven"].problem == "no list" and lists["npm"].problem is None
    assert rt.PackageGuard({}, lists).unchecked("maven") == "no list"
    assert rt.PackageGuard({}, lists).unchecked("npm") is None


@needs_ssh
def test_a_client_of_0_2_86_takes_the_published_copy_as_before(tmp_path, dump, key, monkeypatch):  # noqa: F811
    """The real thing: sandbox/packages.py and the runtime of the release 0.2.86 (from this repository's history)
    sync what scripts/publish_osv.py's build writes. They read osv-malicious.json - format 1, four lists, no range -
    and never see the files of format 2 beside it."""
    packed = subprocess.run(["git", "archive", "v0.2.86", "sandbox"], cwd=ROOT, capture_output=True)
    if packed.returncode != 0:
        pytest.skip("the tag v0.2.86 is not in this checkout")
    with tarfile.open(fileobj=io.BytesIO(packed.stdout)) as archive:
        archive.extractall(tmp_path / "old")  # (this repository's own files)
    old_spec = importlib.util.spec_from_file_location("sandbox_packages_0_2_86", tmp_path / "old/sandbox/packages.py")
    old = importlib.util.module_from_spec(old_spec)
    old_spec.loader.exec_module(old)
    assert old.FORMAT == 1 and tuple(old.OSV_NAMES) == ("npm", "pypi", "crates", "go")
    monkeypatch.setattr(osv, "FLOORS", dict.fromkeys(osv.FLOORS, 0))
    entries_dump = tmp_path / "dump2"
    shutil.copytree(dump, entries_dump)
    (entries_dump / "MAL-2024-11183.json").write_text(json.dumps(advisory(
        "MAL-2024-11183", "npm", "@solana/web3.js", None, [{"introduced": "1.95.6"}, {"fixed": "1.95.8"}])))
    osv.build_copy(pk, [entries_dump], tmp_path / "out", key.path, DATADOG)
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "old-data"))
    info = old.sync(str(tmp_path / "out"), keys=[(key.kind, key.key)], out=lambda line: None)
    assert info["present"] and info["signed"] and info["problem"] is None
    assert info["entries"] == {"npm": 5, "pypi": 2, "crates": 1, "go": 1}           # OSV's alone, its four lists
    assert old.lookup("npm:left-pad@1.3.1")["malicious"] == ["MAL-2025-2"]
    assert old.lookup("npm:@solana/web3.js@1.98.0")["malicious"] == ["MAL-2024-11183"]  # (as it was there: no order)
    # the files of format 2 are refused by that client, which is why they have names of their own
    with gzip.open(tmp_path / "out" / "osv-malicious-2-npm.list.gz") as stream:
        with pytest.raises(ValueError):
            old.check_list(stream.read(), "npm.list")
    with pytest.raises(ValueError, match="not a copy of the malicious packages in format 1"):
        old.checked_manifest((tmp_path / "out" / "osv-malicious-2.json").read_bytes(), "x")


# --- review 3, B9 and B10 ---------------------------------------------------------------------------------------------

@needs_ssh
def test_b9_format_1_never_replaces_format_2_without_your_word(tmp_path, home, dump, key, trusted):  # noqa: F811
    """The review's run: the source answers 404 for osv-malicious-2.json and serves a format-1 copy of the same or a
    newer date - taken, it left the run "without: rubygems, nuget, maven, packagist"."""
    good = published(tmp_path, dump, key, "good", generated=pk.stamp(time.time() - 3600))
    assert pk.sync(good, out=lambda line: None)["format"] == 2
    for name, when in (("same", time.time() - 3600), ("newer", time.time() - 60)):
        down = published(tmp_path, dump, key, name, generated=pk.stamp(when), format=1)
        with pytest.raises(ValueError, match="of format 1 and the one here of format 2"):
            pk.sync(down, out=lambda line: None)
        with pytest.raises(ValueError, match="not taken"):    # (the daily refresh's and a start's own way in)
            pk.sync(down, out=lambda line: None, newer_only=True)
    info = pk.status()
    assert info["format"] == 2 and info["without"] == [] and info["problem"] is None
    # where there is no copy, or the one here is damaged, the older format is better than none: taken, and said
    (pk.data_dir() / "npm.list").write_bytes(b"")
    info = pk.sync(down, out=lambda line: None)
    assert info["format"] == 1 and info["without"] == ["rubygems", "nuget", "maven", "packagist"]
    # and format 2 comes back over it whenever the source has it again
    assert pk.sync(published(tmp_path, dump, key, "again", generated=pk.stamp()), out=lambda line: None)["format"] == 2


@needs_ssh
def test_b9_a_copy_dated_ahead_of_the_clock_is_never_taken(tmp_path, home, dump, key, trusted):  # noqa: F811
    """The review's run: a copy dated 400 days ahead was taken, and every later real copy was "older - not taken"."""
    ahead = published(tmp_path, dump, key, "ahead", generated=pk.stamp(time.time() + 400 * 86400))
    for extra in ({}, {"old": True}):
        with pytest.raises(ValueError, match="ahead of this machine's clock - not taken"):
            pk.sync(ahead, out=lambda line: None, **extra)
    assert pk.status()["present"] is False
    # a clock a few hours off is no reason: within a day it is taken
    near = published(tmp_path, dump, key, "near", generated=pk.stamp(time.time() + 6 * 3600))
    assert pk.sync(near, out=lambda line: None)["present"]


@needs_ssh
def test_b9_a_recent_signed_copy_is_taken_where_there_is_none(tmp_path, home, dump, key, trusted):  # noqa: F811
    """What stays as it is, and why: on a machine without a copy nothing says which signed copy is the newest - one
    of up to OLD_DAYS is taken (the review's 10-day-old one), an older one only by --old; its age is in the status."""
    replayed = published(tmp_path, dump, key, "replayed", generated=pk.stamp(time.time() - 10 * 86400))
    info = pk.sync(replayed, out=lambda line: None)
    assert info["present"] and info["age_days"] == 10 and "10 days" in "\n".join(pk.status_lines(info, colour=False))


def test_b10_the_proxy_says_of_a_changed_copy_what_status_says(tmp_path, home, dump):  # noqa: F811
    pk.sync_osv([dump], out=lambda line: None)
    lists = pk.data_dir()
    digest = pk.hashlib.sha256((lists / pk.MANIFEST).read_bytes()).hexdigest()
    good = rt.open_package_lists(lists, {"manifest_sha256": digest})
    assert good["npm"].problem is None and good["rubygems"].problem is None and len(good["npm"])
    # the review's first: the manifest unreadable, a list changed - searched with no checksum, and nothing said
    whole = (lists / "npm.list").read_bytes()
    manifest = (lists / pk.MANIFEST).read_bytes()
    (lists / "npm.list").write_bytes(whole.replace(b"evil-pkg\tMAL-2025-1\t*\n", b""))
    (lists / pk.MANIFEST).write_bytes(b"{not json")
    opened = rt.open_package_lists(lists)
    assert opened["npm"].problem == "damaged" and opened["pypi"].problem == "damaged"
    package = rt.PackageGuard({}, opened).verdict({"ecosystem": "npm", "name": "left-pad", "version": "1.3.0"})["package"]
    assert package["malicious_checked"] is False and package["unchecked"] == "damaged"
    assert opened["pypi"].find("reqeusts"), "what is still listed still refuses"
    # the review's second: the list changed and the manifest's SHA-256 changed with it - the start read another
    document = json.loads(manifest)
    changed = (lists / "npm.list").read_bytes()
    document["files"]["npm.list"]["sha256"] = pk.hashlib.sha256(changed).hexdigest()
    (lists / pk.MANIFEST).write_bytes(pk.manifest_bytes(document))
    assert rt.open_package_lists(lists)["npm"].problem is None  # (by itself the proxy cannot tell: no signature there)
    opened = rt.open_package_lists(lists, {"manifest_sha256": digest})
    assert opened["npm"].problem == "damaged" and opened["go"].problem == "damaged"
    # ... and what the start found on the host, where the signature is checked, is said by the proxy
    opened = rt.open_package_lists(lists, {"manifest_sha256": pk.hashlib.sha256(pk.manifest_bytes(document)).hexdigest(),
                                           "problem": "damaged: the signature does not match"})
    assert opened["npm"].problem == "damaged"
    guard = rt.PackageGuard({"lists": str(lists), "copy": {"problem": "damaged: x"}})
    assert guard.unchecked("npm") == "damaged" and guard.unchecked("crates") == "damaged"
    # a copy without a manifest at all (the tests' own lists) is read as before
    (lists / pk.MANIFEST).unlink()
    assert rt.open_package_lists(lists)["pypi"].problem is None


# --- weekly review 2026-12-27 (R2-B): the replay OSV review 3 left open (B9) -----------------------------------------

@needs_ssh
def test_b9_an_older_signed_copy_is_not_taken_where_the_newer_one_was_damaged_or_removed(
        tmp_path, home, dump, key, trusted):  # noqa: F811
    """The review's replay: the copy here damaged (or removed) - nothing compared, and an older signed copy served
    again was taken. The newest copy this machine took is kept beside it (NEWEST): one older than that is refused
    unless --old, the copy here as it was; one as new or newer is taken as ever."""
    newest = published(tmp_path, dump, key, "newest", generated=pk.stamp(time.time() - 3600))
    older = published(tmp_path, dump, key, "older", generated=pk.stamp(time.time() - 5 * 86400))
    assert pk.sync(newest, out=lambda line: None)["present"]
    for harm in ("damaged", "removed"):
        if harm == "damaged":
            (pk.data_dir() / "npm.list").write_bytes(b"")
        else:
            shutil.rmtree(pk.data_dir())
        with pytest.raises(ValueError, match="older than the newest copy this machine took .*[Nn]ot taken.*sync --old"):
            pk.sync(older, out=lambda line: None)
        with pytest.raises(ValueError, match="not taken"):  # (the daily refresh's and a start's own way in)
            pk.sync(older, out=lambda line: None, newer_only=True)
        assert pk.main(["sync", "--from", str(older), "--old"], out=lambda line: None) == 0
        assert pk.status()["present"] and pk.status()["age_days"] == 5
        assert pk.sync(newest, out=lambda line: None)["present"]  # (the newest one again: taken as ever)
