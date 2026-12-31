"""DNS blocklists you tick (sandbox-ai dns-lists): the catalog shipped with sandbox-ai, the three list formats, the
sync from a fake list server on loopback, the ticks and your exceptions, the search in place of a list of a million
names (without loading it), and the lookup."""
import http.server
import importlib.util
import json
import resource
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


dl = load("sandbox_dns_lists_under_test", "dns_lists.py")
rt = dl.module("runtime")


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.delenv(dl.CATALOG_ENV, raising=False)
    return tmp_path


# --- the catalog -----------------------------------------------------------------------------------------------

def test_the_shipped_catalog_is_valid_and_every_category_has_lists():
    catalog = dl.load_catalog()
    by_category = {}
    for entry in catalog["lists"]:
        by_category.setdefault(entry["category"], []).append(entry["id"])
        if entry.get("builtin"):  # (sandbox-ai's own list: a file of the package, never downloaded)
            assert (ROOT / "sandbox" / entry["builtin"]).is_file() and "url" not in entry, entry["id"]
        else:
            assert entry["url"].startswith("https://"), entry["id"]
        assert entry["verified"], f"{entry['id']}: a URL nobody checked is not shipped"
        assert entry.get("note") and entry.get("note_de"), entry["id"]
        if entry.get("kind") == "ip":
            assert entry["format"] == "ips"
    assert set(by_category) == set(dl.CATEGORIES)
    assert {c["id"] for c in catalog["categories"]} == set(dl.CATEGORIES)
    assert all(c["title_de"] for c in catalog["categories"])


def test_hagezi_main_variants_and_oisd_exclude_each_other_and_two_lists_are_recommended():
    groups = dl.exclusive_groups()
    assert {"hagezi-light", "hagezi-normal", "hagezi-pro", "hagezi-pro-plus", "hagezi-ultimate", "hagezi-pro-mini",
            "hagezi-pro-plus-mini", "hagezi-ultimate-mini"} == set(groups["hagezi-main"])
    assert {"oisd-small", "oisd-big"} == set(groups["oisd-main"])
    assert set(dl.recommended()) == {"hagezi-pro", "hagezi-tif-medium"}


def test_a_catalog_with_an_unusable_entry_is_refused():
    good = {"id": "x", "name": "X", "category": "security", "source": "S", "url": "https://example.test/x",
            "format": "domains", "license": "MIT"}
    dl.checked_catalog({"format": 1, "lists": [good]})
    for bad in ({**good, "id": "Bad Id"}, {**good, "url": "http://example.test/x"}, {**good, "category": "other"},
                {**good, "format": "csv"}, {**good, "license": ""}):
        with pytest.raises(ValueError):
            dl.checked_catalog({"format": 1, "lists": [bad]})
    with pytest.raises(ValueError):
        dl.checked_catalog({"format": 1, "lists": [good, good]})


# --- the three formats ----------------------------------------------------------------------------------------

@pytest.mark.parametrize("line, kind, expected", [
    ("0.0.0.0 ads.example.com", "domains", ["ads.example.com"]),
    ("127.0.0.1 a.example.com b.example.com # two", "domains", ["a.example.com", "b.example.com"]),
    ("127.0.0.1 localhost", "domains", []),
    ("::1 ip6-localhost", "domains", []),
    ("0.0.0.0 0.0.0.0", "domains", []),
    ("tracker.example.org", "domains", ["tracker.example.org"]),
    ("*.wild.example.org", "domains", ["wild.example.org"]),
    ("Upper.Example.ORG.", "domains", ["upper.example.org"]),
    ("||adblock.example.net^", "domains", ["adblock.example.net"]),
    ("||adblock.example.net^$important", "domains", ["adblock.example.net"]),
    ("||path.example.net/ads^", "domains", []),
    ("||example.net^$third-party", "domains", []),
    ("||*.example.net^", "domains", ["example.net"]),
    ("@@||allowed.example.net^", "domains", []),
    ("# comment", "domains", []), ("! comment", "domains", []), ("[Adblock Plus 2.0]", "domains", []), ("", "domains", []),
    ("example.com##.banner", "domains", []),
    ("not a domain at all", "domains", []),
    ("localhost", "domains", []), ("nodot", "domains", []), ("1.2.3.4", "domains", []),
    ("1.2.3.4", "ip", ["1.2.3.4"]), ("2001:db8::1 # v6", "ip", ["2001:db8::1"]), ("ads.example.com", "ip", []),
    ("0.0.0.0 ads.example.com", "ip", []),
])
def test_one_line_of_each_format(line, kind, expected):
    assert sorted(dl.parse_line(line, kind)) == sorted(expected)


def test_names_below_another_name_of_the_list_are_left_out_and_the_file_is_sorted():
    data = dl.list_bytes({"b.example.com", "example.com", "a.b.example.com", "zzz.net", "aaa.org"})
    assert data == b"aaa.org\nexample.com\nzzz.net\n"
    assert dl.list_bytes({"10.0.0.1", "9.9.9.9", "1.1.1.1"}, "ip") == b"1.1.1.1\n10.0.0.1\n9.9.9.9\n"


# --- a fake list server on loopback ------------------------------------------------------------------------------

BODIES = {
    "/hosts": b"# a hosts file\n127.0.0.1 localhost\n0.0.0.0 ads.example.com\n0.0.0.0 tracker.example.org\n",
    "/plain": b"phish.example.net\n*.wild.example.net\n# x\nads.example.com\n",
    "/adblock": b"! title\n||bad.example.io^\n||evil.example.io^$important\n",
    "/ips": b"# ips\n192.0.2.7\n198.51.100.9\n",
    "/empty": b"# nothing here\n",
}


@pytest.fixture
def fake_server():
    served = []
    pages = dict(BODIES)

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            served.append(self.path)
            if self.path == "/slow":
                time.sleep(3)
            body = pages.get(self.path)
            if self.path == "/huge":
                body = b"a.example.com\n" * 200000
            if body is None:
                self.send_response(404)
                self.end_headers()
                return
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}", served, pages
    server.shutdown()
    server.server_close()


def test_catalog_for(base, tmp_path, monkeypatch, **extra):
    entries = [
        {"id": "fake-hosts", "name": "Fake hosts", "category": "ads-tracking", "source": "Fake", "url": f"{base}/hosts",
         "format": "hosts", "license": "MIT", "note": "n", "note_de": "n"},
        {"id": "fake-plain", "name": "Fake plain", "category": "security", "source": "Fake", "url": f"{base}/plain",
         "format": "domains", "license": "MIT"},
        {"id": "fake-adblock", "name": "Fake adblock", "category": "security", "source": "Fake", "url": f"{base}/adblock",
         "format": "adblock", "license": "MIT", "exclusive": "fake-main"},
        {"id": "fake-adblock2", "name": "Fake adblock 2", "category": "security", "source": "Fake", "url": f"{base}/adblock",
         "format": "adblock", "license": "MIT", "exclusive": "fake-main", "recommended": True},
        {"id": "fake-ips", "name": "Fake IPs", "category": "dns-bypass", "source": "Fake", "url": f"{base}/ips",
         "format": "ips", "kind": "ip", "license": "MIT"},
        {"id": "fake-empty", "name": "Fake empty", "category": "security", "source": "Fake", "url": f"{base}/empty",
         "format": "domains", "license": "MIT"},
        {"id": "fake-missing", "name": "Fake missing", "category": "security", "source": "Fake", "url": f"{base}/nope",
         "format": "domains", "license": "MIT"},
        {"id": "fake-huge", "name": "Fake huge", "category": "security", "source": "Fake", "url": f"{base}/huge",
         "format": "domains", "license": "MIT"}]
    path = tmp_path / "catalog.json"
    path.write_text(json.dumps({"format": 1, "categories": [], "lists": entries}))
    monkeypatch.setenv(dl.CATALOG_ENV, str(path))
    return entries


test_catalog_for.__test__ = False


def test_sync_downloads_normalises_and_keeps_the_state(home, fake_server, monkeypatch):
    base, served, _ = fake_server
    test_catalog_for(base, home, monkeypatch)
    dl.enable(["fake-hosts", "fake-plain", "fake-ips"])
    said = []
    done, failed = dl.sync(out=said.append)
    assert not failed and {row["id"] for row in done} == {"fake-hosts", "fake-plain", "fake-ips"}
    folder = dl.data_dir()
    assert (folder / "fake-hosts.list").read_bytes() == b"ads.example.com\ntracker.example.org\n"
    assert (folder / "fake-plain.list").read_bytes() == b"ads.example.com\nphish.example.net\nwild.example.net\n"
    assert (folder / "fake-ips.list").read_bytes() == b"192.0.2.7\n198.51.100.9\n"
    state = dl.read_state()
    info = state["fake-hosts"]
    assert info["entries"] == 2 and info["sha256"] and info["fetched"].endswith("Z") and info["bytes"] == 36
    assert oct((folder / "fake-hosts.list").stat().st_mode & 0o777) == "0o644"  # (the proxy reads it as another user)
    status = dl.status()
    assert status["entries"] == 7 and [row["id"] for row in status["lists"]] == ["fake-hosts", "fake-plain", "fake-ips"]
    assert not status["problems"]
    lines = "\n".join(dl.status_lines(status))
    rows = [line.split() for line in lines.splitlines()]
    assert ["LIST", "CATEGORY", "ENTRIES", "AGE", "STATE"] in rows and rows[2][0] == "fake-hosts" and rows[2][2] == "2"


def test_a_failed_list_keeps_the_copy_it_had_and_says_why(home, fake_server, monkeypatch):
    base, _, pages = fake_server
    test_catalog_for(base, home, monkeypatch)
    dl.sync(["fake-plain"])
    before = (dl.data_dir() / "fake-plain.list").read_bytes()
    pages["/plain"] = b"# the format changed\n<html>\n"
    done, failed = dl.sync(["fake-plain", "fake-empty", "fake-missing"])
    assert not done and [ident for ident, _ in failed] == ["fake-plain", "fake-empty", "fake-missing"]
    assert "no name found" in failed[0][1] and "HTTP 404" in failed[2][1]
    assert (dl.data_dir() / "fake-plain.list").read_bytes() == before


def test_a_download_larger_than_the_cap_or_slower_than_the_timeout_is_refused(home, fake_server, monkeypatch):
    base, _, _ = fake_server
    test_catalog_for(base, home, monkeypatch)
    entry = dl.lists_by_id()["fake-huge"]
    with pytest.raises(ValueError, match="larger than"):
        with open(home / "x", "wb") as stream:
            dl.fetch(entry["url"], stream, limit=1000)
    slow = {**entry, "url": f"{base}/slow", "id": "fake-slow"}
    with pytest.raises(ValueError):
        with open(home / "y", "wb") as stream:
            dl.fetch(slow["url"], stream, timeout=0.5)
    with pytest.raises(ValueError, match="https"):
        dl.check_url("http://example.com/list")
    with pytest.raises(ValueError):
        dl.check_url("https://user:pw@example.com/list")


def test_ticking_a_second_variant_of_an_exclusive_group_replaces_the_first(home, fake_server, monkeypatch):
    test_catalog_for(fake_server[0], home, monkeypatch)
    assert dl.enable(["fake-adblock"]) == (["fake-adblock"], [])
    ticked, replaced = dl.enable(["fake-adblock2", "fake-hosts"])
    assert replaced == [("fake-adblock", "fake-adblock2", "fake-main")]
    assert dl.enabled_ids() == ["fake-hosts", "fake-adblock2"]
    assert dl.disable(["fake-hosts", "fake-plain"]) == ["fake-hosts"]
    with pytest.raises(ValueError, match="no such list"):
        dl.enable(["not-a-list"])
    assert (home / "config" / "sandbox-ai" / "dns-lists.json").stat().st_mode & 0o777 == 0o600


def test_the_command_line_ticks_syncs_checks_and_allows(home, fake_server, monkeypatch, capsys):
    base, _, _ = fake_server
    test_catalog_for(base, home, monkeypatch)
    out = []
    assert dl.main(["enable", "fake-adblock", "fake-adblock2"], out.append) == 0
    assert any("replaces" in line for line in out)
    assert dl.main(["enable", "--recommended"], out.append) == 0  # (the catalog's own: fake-adblock2)
    assert dl.enabled_ids() == ["fake-adblock2"]
    assert dl.main(["sync"], out.append) == 0
    out.clear()
    assert dl.main(["check", "sub.bad.example.io", "fine.example.io"], out.append) == 1
    assert "on Fake adblock 2" in out[0] and "bad.example.io" in out[0] and "on no ticked list" in out[1]
    out.clear()
    assert dl.main(["check", "bad.example.io", "--json"], out.append) == 1
    assert json.loads(out[0])[0]["lists"][0]["id"] == "fake-adblock2"
    project = home / "proj"
    project.mkdir()
    out.clear()
    assert dl.main(["allow", "Bad.Example.IO", "--project", str(project)], out.append) == 0
    assert dl.exceptions_for(project) == ["bad.example.io"] and dl.exceptions_for(home) == []
    assert dl.main(["allow", "bad.example.io", "--project", str(project)], out.append) == 0
    assert "was allowed already" in out[-1]
    assert dl.main(["allow", "x.example.com", "--everywhere"], out.append) == 0
    assert dl.exceptions_for(project) == ["x.example.com", "bad.example.io"]
    out.clear()
    assert dl.main(["list", "--all", "--json"], out.append) == 0
    assert {row["domain"] for row in json.loads(out[0])} == {"bad.example.io", "x.example.com"}
    assert dl.main(["forget", "bad.example.io", "--project", str(project)], out.append) == 0
    assert dl.main(["forget", "bad.example.io", "--project", str(project)], out.append) == 1
    assert dl.main(["allow", "not a domain"], out.append) == 2
    assert dl.main(["mute", "fake-adblock2"], out.append) == 0 and dl.muted_lists() == {"fake-adblock2"}
    assert dl.main(["unmute", "fake-adblock2"], out.append) == 0 and dl.muted_lists() == set()
    assert dl.main(["sync", "no-such"], out.append) == 2
    assert dl.main(["disable", "--all"], out.append) == 0 and dl.enabled_ids() == []
    assert dl.main(["sync"], out.append) == 2  # (nothing ticked: said)
    assert dl.main([], out.append) == 0


def test_status_json_says_what_is_stale_not_synced_or_damaged(home, fake_server, monkeypatch):
    base, _, _ = fake_server
    test_catalog_for(base, home, monkeypatch)
    dl.enable(["fake-plain", "fake-hosts", "fake-ips"])
    dl.sync(["fake-plain", "fake-ips"])
    state = dl.read_state()
    state["fake-plain"]["fetched"] = dl.stamp(time.time() - 20 * 86400)
    dl.write_state(dl.data_dir(), state)
    (dl.data_dir() / "fake-ips.list").write_bytes(b"1.2.3.4\n")
    info = dl.status()
    rows = {row["id"]: row for row in info["lists"]}
    assert rows["fake-plain"]["stale"] and rows["fake-plain"]["age_days"] == 20 and info["stale"]
    assert not rows["fake-hosts"]["synced"] and "not synced" in rows["fake-hosts"]["problem"]
    assert "size differs" in rows["fake-ips"]["problem"]
    assert len(info["problems"]) == 3
    assert dl.sync_due(now=time.time() + 2 * 86400)


def test_update_syncs_the_ticked_lists_along_once_a_day_and_says_so(home, fake_server, monkeypatch):
    base, served, _ = fake_server
    test_catalog_for(base, home, monkeypatch)
    said = []
    assert dl.sync_with_update(said.append) is None and not said  # (nothing ticked: nothing is fetched)
    dl.enable(["fake-plain"])
    done = dl.sync_with_update(said.append)
    assert done and said[0].startswith("sandbox-ai: syncing the DNS blocklists you ticked")
    assert "synced 1 DNS blocklist" in said[-1]
    said.clear()
    assert dl.sync_with_update(said.append) is None and not said  # (once a day)
    assert served.count("/plain") == 1


# --- the search in place -----------------------------------------------------------------------------------------

def test_a_name_matches_itself_and_every_name_above_it_never_a_neighbour(tmp_path):
    path = tmp_path / "x.list"
    path.write_bytes(dl.list_bytes({"example.com", "ads.example.org", "tracker.net"}))
    found = rt.DnsList.open(path)
    assert found.matches("example.com") == "example.com"
    assert found.matches("a.b.c.example.com") == "example.com"
    assert found.matches("ads.example.org") == "ads.example.org" and found.matches("www.example.org") is None
    assert found.matches("notexample.com") is None and found.matches("example.com.evil.io") is None
    assert found.matches("com") is None and found.matches("") is None and found.matches("tracker.net.") is None
    assert rt.DnsList.open(tmp_path / "missing").matches("example.com") is None
    assert rt.DnsList().has(b"x") is False


def test_a_list_of_a_million_names_is_searched_in_place_without_loading_it(tmp_path):
    names = sorted(f"host{n:07d}.example{n % 997}.test" for n in range(1_000_000))
    path = tmp_path / "million.list"
    path.write_bytes(("\n".join(names) + "\n").encode())
    names = None
    code = (
        "import resource, sys, time, importlib.util\n"
        "spec = importlib.util.spec_from_file_location('rt', sys.argv[1]); rt = importlib.util.module_from_spec(spec)\n"
        "spec.loader.exec_module(rt)\n"
        "before = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss\n"
        "found = rt.DnsList.open(sys.argv[2])\n"
        "assert found.matches('www.host0000042.example42.test') == 'host0000042.example42.test'\n"
        "assert found.has(b'host0000042.example42.test') and found.has(b'host0999999.example%d.test' % (999999 % 997))\n"
        "assert not found.has(b'host0000042.example43.test')\n"
        "start = time.perf_counter()\n"
        "for n in range(0, 1_000_000, 997):\n"
        "    assert found.has(b'host%07d.example%d.test' % (n, n % 997))\n"
        "per = (time.perf_counter() - start) / (1_000_000 // 997 + 1)\n"
        "grown = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss - before\n"
        "print(grown, per)\n")
    result = subprocess.run([sys.executable, "-I", "-c", code, str(ROOT / "sandbox" / "runtime.py"), str(path)],
                            capture_output=True, text=True, timeout=120)
    assert result.returncode == 0, result.stderr
    grown_kib, per_lookup = result.stdout.split()
    # The file is 32 MB: reading it into memory would grow the process by that much and more; mapped, only the pages a
    # lookup touches are read (a few dozen KiB each).
    assert int(grown_kib) < 12 * 1024, f"the process grew by {grown_kib} KiB"
    assert float(per_lookup) < 0.002, f"a lookup took {per_lookup} s"


def test_the_lookup_uses_the_proxys_own_search_and_only_ticked_lists(home, fake_server, monkeypatch):
    base, _, _ = fake_server
    test_catalog_for(base, home, monkeypatch)
    dl.enable(["fake-plain"])
    dl.sync(["fake-plain", "fake-hosts"])
    found = dl.lookup("x.phish.example.net")
    assert [item["id"] for item in found] == ["fake-plain"] and found[0]["matched"] == "phish.example.net"
    assert dl.lookup("ads.example.com", ["fake-hosts"])[0]["id"] == "fake-hosts"  # (--in-list: ticked or not)
    assert dl.lookup("tracker.example.org") == []  # (fake-hosts is not ticked)
    with pytest.raises(ValueError):
        dl.lookup("not a name")


# --- what a start takes ------------------------------------------------------------------------------------------

def test_a_start_takes_the_option_else_your_default_else_the_ticked_lists(home, fake_server, monkeypatch):
    test_catalog_for(fake_server[0], home, monkeypatch)
    dl.enable(["fake-hosts", "fake-plain"])
    assert dl.start_lists() == (["fake-hosts", "fake-plain"], [])
    assert dl.start_lists(["fake-ips", "bogus"]) == (["fake-ips"], ["bogus"])
    assert dl.start_lists(None, True) == ([], [])
    assert dl.start_lists(None, False, False) == ([], [])
    assert dl.start_lists(None, False, ["fake-ips"]) == (["fake-ips"], [])
    assert dl.start_lists(["fake-ips"], False, False) == (["fake-ips"], [])  # (the option wins over your default)


def test_the_proxys_settings_name_the_lists_that_exist_and_the_names_that_pass(home, fake_server, monkeypatch):
    base, _, _ = fake_server
    test_catalog_for(base, home, monkeypatch)
    dl.sync(["fake-plain"])
    settings, missing = dl.proxy_settings(["fake-plain", "fake-hosts"], ["b.example.com", "a.example.com"],
                                          asker="MCP server tools", muted=["fake-plain"])
    assert missing == ["fake-hosts"]
    assert settings["lists"] == [{"id": "fake-plain", "name": "Fake plain", "category": "security", "kind": "domains",
                                  "file": "fake-plain.list"}]
    assert settings["allow"] == ["a.example.com", "b.example.com"] and settings["asker"] == "MCP server tools"
    assert dl.mount_dir() == dl.data_dir()


def test_the_notes_of_a_start():
    notes = dl.start_notes(["a"], ["b"], ["zz"], ["c"], [("x.example.com", ["Fake"])], recommend=False)
    text = "\n".join(notes)
    assert "no such list zz" in text and "ticked but not synced" in text and "older than 14 days" in text
    assert "x.example.com, a host this start allows" in text and "dns-lists allow x.example.com" in text
    assert dl.start_notes([], [], [], [], [], recommend=True)[0].startswith("note: no DNS blocklist is ticked")
    assert dl.start_notes(["a"], [], [], [], [], recommend=True) == []


# --- hits ----------------------------------------------------------------------------------------------------------

def record(host, count, via, when, asker="agent", ident="hagezi-pro"):
    return {"kind": "dns-list", "time": when, "run": "r1", "target": "HaGeZi Pro",
            "details": {"list": ident, "list_name": "HaGeZi Pro", "category": "all-in-one", "host": host,
                        "asker": asker, "via": via, "hits": count}}


def test_hits_are_deduplicated_with_a_count_and_summed_over_the_ways():
    rows = dl.hits_from([record("ads.example.com", 1, "dns", "2026-11-30T10:00:00Z"),
                         record("ads.example.com", 10, "dns", "2026-11-30T10:05:00Z"),
                         record("ads.example.com", 3, "sni", "2026-11-30T10:06:00Z"),
                         record("t.example.org", 2, "host", "2026-11-30T10:07:00Z", asker="MCP server web"),
                         {"kind": "network", "time": "x"}])
    assert [(r["host"], r["count"]) for r in rows] == [("ads.example.com", 13), ("t.example.org", 2)]
    assert rows[0]["via"] == ["dns", "sni"] and rows[0]["first"] == "2026-11-30T10:00:00Z"
    assert rows[1]["asker"] == "MCP server web"
    summary = dl.hit_summary(rows)
    assert summary["total"] == 15 and summary["names"] == 2 and summary["lists"][0]["list"] == "hagezi-pro"
    assert summary["top"][0] == {"host": "ads.example.com", "count": 13}
    assert dl.end_line(summary, "r1").startswith("DNS blocklists: 15 refused (2 names; HaGeZi Pro)")
    assert dl.end_line({"total": 0}, "r1") is None


# --- doctor -----------------------------------------------------------------------------------------------------

def test_doctor_says_nothing_ticked_is_fine_and_a_list_not_loaded_or_old_is_a_warning(home, fake_server, monkeypatch):
    doctor = load("sandbox_doctor_for_dns_lists", "doctor.py")
    assert doctor.check_dns_lists({"enabled": []})[0] == "ok"
    status, title, detail, hint = doctor.check_dns_lists({"enabled": ["a"], "entries": 5, "problems": []})
    assert (status, title) == ("ok", "DNS blocklists") and "1 ticked, 5 entries" in detail and hint == ""
    status, _, detail, hint = doctor.check_dns_lists({"enabled": ["a", "b"], "entries": 5,
                                                      "problems": ["B: not synced: nothing is refused by it yet"]})
    assert status == "warn" and "not synced" in detail and hint == "sandbox-ai dns-lists sync"
    status, _, detail, _ = doctor.check_dns_lists({"enabled": [], "error": "x/dns-lists.json: damaged", "problems": []})
    assert status == "warn" and "no DNS blocklist is enforced" in detail  # (review 2026-12-02 r4-3)
    test_catalog_for(fake_server[0], home, monkeypatch)  # (the real status of this machine)
    dl.enable(["fake-plain"])
    assert doctor.check_dns_lists()[0] == "warn"
    dl.sync(["fake-plain"])
    assert doctor.check_dns_lists()[0] == "ok"


def test_an_update_syncs_the_ticked_lists_along_and_says_so(home, fake_server, monkeypatch):
    main = load("sandbox_main_for_dns_lists", "main.py")
    test_catalog_for(fake_server[0], home, monkeypatch)
    dl.enable(["fake-plain"])
    said = []

    class Updates:  # (the update's own packages sync goes nowhere here)
        @staticmethod
        def sync_packages_along(*args):
            return None
    monkeypatch.setattr(main, "say", said.append)
    monkeypatch.setattr(main, "module", lambda name: Updates if name == "updates" else dl)
    assert main.update_then_packages(lambda rest: 0, []) == 0
    assert any("syncing the DNS blocklists you ticked" in line for line in said)
    assert (dl.data_dir() / "fake-plain.list").is_file()
    said.clear()
    assert main.update_then_packages(lambda rest: 0, ["--check"]) == 0 and not said  # (a check fetches nothing)
    assert main.update_then_packages(lambda rest: 1, []) == 1 and not said  # (a failed update neither)


# --- review 2026-12-02 r4-3, r4-9 ---------------------------------------------------------------------------------

def test_a_choices_file_that_exists_but_is_damaged_is_an_error_never_nothing_ticked(home):
    """review 2026-12-02 r4-3: read_config turned an unreadable or invalid dns-lists.json into 'nothing ticked'."""
    assert dl.read_config()["enabled"] == []  # (no file: no choice made)
    path = dl.config_file()
    path.parent.mkdir(parents=True)
    for text in ("{not json", "[]", "", json.dumps({"enabled": "all"}), json.dumps({"allow": []})):
        path.write_text(text)
        with pytest.raises(ValueError, match="dns-lists.json"):
            dl.read_config()
    path.write_text("{not json")
    with pytest.raises(ValueError):
        dl.enable(["hagezi-pro"])
    assert path.read_text() == "{not json", "a damaged file is not written over"
    info = dl.status()
    assert info["enabled"] == [] and info["error"] and info["problems"] == [info["error"]]
    assert "dns-lists.json" in "\n".join(dl.status_lines(info))
    assert dl.main(["status"], out=lambda line: None) == 1
    path.write_text(json.dumps({"enabled": ["hagezi-pro"]}))
    assert dl.read_config()["enabled"] == ["hagezi-pro"]


def test_a_redirect_is_checked_like_the_first_address_and_the_kelvin_sign_is_no_k(home, monkeypatch):
    """review 2026-12-02 r4-9: urllib followed a redirect from https to plain http or ftp; U+212A lower-cased to a k."""
    answers = {"/down": "http://example.test/list", "/ftp": "ftp://example.test/list", "/loop": "http://127.0.0.1:{port}/ok",
               "/user": "https://user:pw@example.test/list"}

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            target = answers.get(self.path)
            if target is None:
                body = b"a.example.com\n"
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            self.send_response(302)
            self.send_header("Location", target.format(port=server.server_address[1]))
            self.end_headers()
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        base = f"http://127.0.0.1:{server.server_address[1]}"
        import io
        for path in ("/down", "/ftp", "/user"):
            with pytest.raises(ValueError, match="https:// address"):
                dl.fetch(base + path, io.BytesIO())
        into = io.BytesIO()
        assert dl.fetch(base + "/loop", into) == 14 and into.getvalue() == b"a.example.com\n"  # (loopback: as before)
    finally:
        server.shutdown()
        server.server_close()
    assert dl.clean_name("Kaos.example.com") is None and dl.clean_name("K.Example.com") == "k.example.com"
    assert dl.parse_line("0.0.0.0 Kaos.example.com") == []
    assert dl.clean_name("*.Ads.Example.com.") == "ads.example.com"


def test_proxy_settings_carry_the_exact_names_apart_from_the_exceptions(home, fake_server, monkeypatch):
    """review 2026-12-02 r4-4: the names of --allow-host are not `dns-lists allow` entries."""
    test_catalog_for(fake_server[0], home, monkeypatch)
    dl.sync(["fake-plain"])
    settings, _ = dl.proxy_settings(["fake-plain"], ["b.example.com"], exact=["z.example.com", "a.example.com"])
    assert settings["allow"] == ["b.example.com"] and settings["allow_exact"] == ["a.example.com", "z.example.com"]
    assert "allow_exact" not in dl.proxy_settings(["fake-plain"], ["b.example.com"])[0]
    notes = dl.start_notes(["fake-plain"], [], [], empty=["fake-plain"])
    assert len(notes) == 1 and "fake-plain" in notes[0] and "empty" in notes[0]
