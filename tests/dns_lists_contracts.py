"""Happy/sad/edge contracts of the functions the DNS blocklists add to the launcher (dns_lists_*, load_dns_lists_module in
sandbox/agent_sandbox.py) and to the runtime (dns_parents, dns_hit_due in sandbox/runtime.py). The contracts file
(tests/test_agent_sandbox_contracts.py) takes them in by name with bind(), so that its manifest test finds them; they
live here so that this feature's tests do not sit in the middle of that file's own."""
import json

s = rt = None  # the launcher and the runtime as the contracts file loaded them (bind)


def bind(namespace):
    """Make each contract of this file a test_NAME of NAMESPACE (the contracts file's globals), with its module."""
    global s, rt
    s, rt = namespace["s"], namespace["rt"]
    for name, function in list(CONTRACTS.items()):
        namespace["test_" + name] = function


def lists_home(tmp_path, monkeypatch, synced=("fake-ads",), ticked=("fake-ads",)):
    """A catalog of one list, ticked and synced in a data and config home of its own."""
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    catalog = tmp_path / "catalog.json"
    catalog.write_text(json.dumps({"format": 1, "lists": [
        {"id": "fake-ads", "name": "Fake ads", "category": "ads-tracking", "source": "Fake",
         "url": "https://example.test/ads", "format": "domains", "license": "MIT"},
        {"id": "fake-other", "name": "Fake other", "category": "security", "source": "Fake",
         "url": "https://example.test/other", "format": "domains", "license": "MIT"}]}))
    monkeypatch.setenv("SANDBOX_AI_DNS_LISTS_CATALOG", str(catalog))
    lists = s.load_dns_lists_module()
    if ticked:
        lists.enable(list(ticked))
    for ident in synced:
        (lists.data_dir()).mkdir(parents=True, exist_ok=True)
        (lists.data_dir() / f"{ident}.list").write_bytes(b"tracker.test\n")
        lists.install(lists.data_dir(), ident, b"tracker.test\n",
                      {"sha256": "0" * 64, "fetched": lists.stamp(), "entries": 1, "bytes": 13})
    return lists


def contract_load_dns_lists_module(scenario):
    lists = s.load_dns_lists_module()
    if scenario == "happy":
        assert lists.FORMAT == 1 and callable(lists.proxy_settings)
    elif scenario == "sad":
        assert lists.module("runtime") is s.RUNTIME  # one runtime, one mount point
        assert lists.module("runtime").DNS_LISTS_DIR == s.DNS_LISTS_DIR
    else:
        assert s.load_dns_lists_module() is lists  # loaded once


def contract_dns_lists_asker(scenario, tmp_path):
    if scenario == "happy":
        assert s.dns_lists_asker(s.parse_args(["claude"])) == "agent"
    elif scenario == "sad":
        assert s.dns_lists_asker(s.parse_args(["claude", "--no-dns-lists"])) == "agent"
    else:  # an MCP server's own sandbox names its server
        a = s.parse_args(["claude"])
        a.mcp_socket_dir = tmp_path / "web" / "sock"
        assert s.dns_lists_asker(a) == "MCP server web"


def contract_dns_lists_plan(scenario, tmp_path, monkeypatch):
    if scenario == "happy":
        lists_home(tmp_path, monkeypatch)
        a = s.parse_args(["claude", "--allow-host", "exempt.tracker.test", "--allow-host", "*.wild.test"])
        plan = s.dns_lists_plan(a)
        assert plan["ids"] == ["fake-ads"] and plan["missing"] == [] and plan["unknown"] == []
        assert plan["settings"]["lists"][0]["file"] == "fake-ads.list" and plan["settings"]["asker"] == "agent"
        # (an exact --allow-host name, kept apart from `dns-lists allow` entries - review 2026-12-02 r4-4; never a wildcard)
        assert plan["settings"]["allow"] == [] and plan["settings"]["allow_exact"] == ["exempt.tracker.test"]
        assert s.dns_lists_plan(a) is plan  # worked out once for a start
    elif scenario == "sad":  # ticked but not on this machine: nothing to search, said
        lists_home(tmp_path, monkeypatch, synced=())
        plan = s.dns_lists_plan(s.parse_args(["claude"]))
        assert plan["settings"] is None and plan["missing"] == ["fake-ads"]
    else:  # the option, the off switch and your default
        lists_home(tmp_path, monkeypatch, ticked=())
        assert s.dns_lists_plan(s.parse_args(["claude"]))["settings"] is None  # (nothing ticked)
        assert s.dns_lists_plan(s.parse_args(["claude", "--dns-lists", "fake-ads,nope"]))["unknown"] == ["nope"]
        a = s.parse_args(["claude", "--no-dns-lists"])
        assert s.dns_lists_plan(a)["ids"] == []
        a = s.parse_args(["claude"])
        a.dns_lists_default = ["fake-ads"]
        assert s.dns_lists_plan(a)["ids"] == ["fake-ads"]
        b = s.parse_args(["claude"])
        b.dns_lists_default = False
        assert s.dns_lists_plan(b)["ids"] == []


def contract_check_dns_lists(scenario, tmp_path, monkeypatch):
    """review 2026-12-02 r4-3: a typo, both options together or (in high and paranoid) a failed plan refuse the start."""
    lists_home(tmp_path, monkeypatch)
    if scenario == "happy":
        s.check_dns_lists(s.parse_args(["claude", "--dns-lists", "fake-ads"]))
        s.check_dns_lists(s.parse_args(["claude", "--mode", "high"]))
    elif scenario == "sad":
        for options in (["--dns-lists", "fake-adz"], ["--dns-lists", "fake-ads", "--no-dns-lists"]):
            try:
                s.check_dns_lists(s.parse_args(["claude", *options]))
            except ValueError as exc:
                assert "dns-lists" in str(exc)
            else:
                raise AssertionError(options)
    else:  # a damaged choices file: loud in the lax modes, a refusal in the strict ones, none with --no-dns-lists
        (tmp_path / "config" / "sandbox-ai").mkdir(parents=True, exist_ok=True)
        (tmp_path / "config" / "sandbox-ai" / "dns-lists.json").write_text("{")
        monkeypatch.setattr(s, "warner", lambda warn=None: (lambda text: None))
        s.check_dns_lists(s.parse_args(["claude", "--mode", "medium"]))
        s.check_dns_lists(s.parse_args(["claude", "--mode", "paranoid", "--no-dns-lists"]))
        try:
            s.check_dns_lists(s.parse_args(["claude", "--mode", "paranoid"]))
        except ValueError as exc:
            assert "dns-lists.json" in str(exc)
        else:
            raise AssertionError("paranoid")


def contract_dns_lists_covered(scenario, tmp_path, monkeypatch):
    if scenario == "happy":
        lists_home(tmp_path, monkeypatch)
        a = s.parse_args(["claude"])
        assert s.dns_lists_covered(a, {"ads.tracker.test": ["192.0.2.1"], "fine.example.test": []}) == \
            [("ads.tracker.test", ["Fake ads"])]
    elif scenario == "sad":  # no lists in this start
        lists_home(tmp_path, monkeypatch, ticked=())
        assert s.dns_lists_covered(s.parse_args(["claude"]), {"ads.tracker.test": []}) == []
    else:  # a host you named exactly with --allow-host is yours: it passes
        lists_home(tmp_path, monkeypatch)
        a = s.parse_args(["claude", "--allow-host", "ads.tracker.test"])
        assert s.dns_lists_covered(a, {"ads.tracker.test": [], "x.tracker.test": []}) == [("x.tracker.test", ["Fake ads"])]


def contract_dns_lists_mount(scenario, tmp_path, monkeypatch):
    if scenario == "happy":
        lists = lists_home(tmp_path, monkeypatch)
        assert s.dns_lists_mount(s.parse_args(["claude"])) == lists.data_dir()
    elif scenario == "sad":
        lists_home(tmp_path, monkeypatch, synced=())
        assert s.dns_lists_mount(s.parse_args(["claude"])) is None  # nothing on this machine to mount
    else:
        lists_home(tmp_path, monkeypatch)
        assert s.dns_lists_mount(s.parse_args(["claude", "--no-dns-lists"])) is None


def contract_dns_lists_notes(scenario, tmp_path, monkeypatch):
    if scenario == "happy":
        lists_home(tmp_path, monkeypatch)
        assert s.dns_lists_notes(s.parse_args(["claude"])) == []
        notes = s.dns_lists_notes(s.parse_args(["claude"]), [("ads.tracker.test", ["Fake ads"])])
        assert "dns-lists allow ads.tracker.test" in notes[0]
    elif scenario == "sad":
        lists_home(tmp_path, monkeypatch, synced=())
        notes = s.dns_lists_notes(s.parse_args(["claude"]))
        assert len(notes) == 1 and "ticked but not synced" in notes[0] and "sandbox-ai dns-lists sync" in notes[0]
    else:  # the strict modes suggest the recommended lists where none is ticked - a line, never a refusal
        lists_home(tmp_path, monkeypatch, ticked=(), synced=())
        a = s.parse_args(["claude"])
        a.mode = "high"
        assert "dns-lists enable --recommended" in s.dns_lists_notes(a)[0]
        a = s.parse_args(["claude", "--no-dns-lists"])
        a.mode = "paranoid"
        assert s.dns_lists_notes(a) == []
        a = s.parse_args(["claude"])
        a.mode = "medium"
        assert s.dns_lists_notes(a) == []


def contract_dns_parents(scenario):
    if scenario == "happy":
        assert rt.dns_parents("a.b.example.com") == ["a.b.example.com", "b.example.com", "example.com"]
    elif scenario == "sad":
        assert rt.dns_parents("localhost") == ["localhost"] and rt.dns_parents("") == [""]
    else:  # at most the last 24 labels count
        assert len(rt.dns_parents(".".join(["x"] * 40 + ["example", "com"]))) == 23


def contract_dns_hit_due(scenario):
    if scenario == "happy":
        assert [n for n in range(1, 1200) if rt.dns_hit_due(n)] == [1, 10, 100, 1000]
    elif scenario == "sad":
        assert not rt.dns_hit_due(0) and not rt.dns_hit_due(-10) and not rt.dns_hit_due(20)
    else:
        assert rt.dns_hit_due(10 ** 9) and not rt.dns_hit_due(10 ** 9 + 1)


CONTRACTS = {name[len("contract_"):]: function for name, function in list(globals().items())
             if name.startswith("contract_")}
