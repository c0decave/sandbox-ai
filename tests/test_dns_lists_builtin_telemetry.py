"""sandbox-ai's own DNS blocklist "sandbox-ai-telemetry" (sandbox/dns_telemetry.txt): the agents' telemetry is off,
so its intake names are refused without a question in every start - ticked by default, nothing to download or sync -
through the same DnsBlocklists as the lists you tick (the proxy, the DNS stub, the claimed name before a connect
question, the server name on an address you opened). Your exception (`dns-lists allow`) lets one pass; unticking the
list turns it off. Review D 2026-12-20 (D1): mobile.events.data.microsoft.com was asked about 100 times in one run."""
import importlib.util
import json
import os
from pathlib import Path
import socket
import ssl
import sys
import time

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_proxy as tp  # noqa: E402
from test_proxy import pki, stop_what_tests_left  # noqa: E402,F401  (fixtures)

ROOT = Path(__file__).resolve().parents[1]
rt = tp.rt
TELEMETRY = "mobile.events.data.microsoft.com"


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


s = load("agent_sandbox_builtin_telemetry", "agent_sandbox.py")


@pytest.fixture
def home(tmp_path, monkeypatch):
    """A machine where nothing was ever ticked or synced, with the shipped catalog."""
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.delenv("SANDBOX_AI_DNS_LISTS_CATALOG", raising=False)
    lists = s.load_dns_lists_module()

    def no_download(*_args, **_kwargs):
        raise AssertionError("the built-in list is never downloaded")
    monkeypatch.setattr(lists, "fetch", no_download)
    return lists


def test_a_start_on_a_fresh_machine_refuses_the_telemetry_intake_without_a_sync(home):
    plan = s.dns_lists_plan(s.parse_args(["claude"]))
    assert plan["ids"] == ["sandbox-ai-telemetry"] and plan["missing"] == [] and plan["error"] is None
    assert [item["id"] for item in plan["settings"]["lists"]] == ["sandbox-ai-telemetry"]
    assert s.dns_lists_mount(s.parse_args(["claude"])) == home.data_dir()
    guard = rt.DnsBlocklists(plan["settings"], home.data_dir())
    found = guard.find(TELEMETRY)
    assert found["list"] == "sandbox-ai-telemetry" and found["category"] == "telemetry"
    assert found["matched"] == "events.data.microsoft.com"
    for host in ("api.github.com", "github.com", "pypi.org", "files.pythonhosted.org", "registry.npmjs.org",
                 "api.anthropic.com", "login.microsoftonline.com", "sentry.io", "o1.sentry.io", "app.datadoghq.com"):
        assert guard.find(host) is None, host
    # (no notes about it: nothing is missing, nothing is stale)
    assert s.dns_lists_notes(s.parse_args(["claude"])) == []


def test_the_built_in_list_is_ticked_by_default_and_can_be_unticked_and_ticked_again(home):
    assert "sandbox-ai-telemetry" in home.enabled_ids()
    assert home.disable(["sandbox-ai-telemetry"]) == ["sandbox-ai-telemetry"]
    assert "sandbox-ai-telemetry" not in home.enabled_ids()
    assert s.dns_lists_plan(s.parse_args(["claude"]))["settings"] is None
    home.enable(["sandbox-ai-telemetry"])
    assert "sandbox-ai-telemetry" in home.enabled_ids()
    assert home.main(["disable", "--all"], out=lambda line: None) == 0
    assert home.enabled_ids() == []


def test_your_exception_lets_a_telemetry_name_pass(home, tmp_path):
    home.allow(["events.data.microsoft.com"])
    plan = s.dns_lists_plan(s.parse_args(["claude"]))
    assert rt.DnsBlocklists(plan["settings"], home.data_dir()).find(TELEMETRY) is None


def test_check_status_and_sync_need_no_download(home):
    lines = []
    assert home.main(["check", TELEMETRY], out=lines.append) == 1
    assert "events.data.microsoft.com" in lines[0]
    info = home.status()
    row = next(row for row in info["lists"] if row["id"] == "sandbox-ai-telemetry")
    assert row["synced"] and not row["stale"] and row["problem"] is None and row["entries"] > 20
    assert home.sync_due() is False  # (`sandbox-ai update` downloads nothing for it)
    done, failed = home.sync(["sandbox-ai-telemetry"], out=lambda line: None)
    assert failed == [] and done[0]["id"] == "sandbox-ai-telemetry"
    # a copy that is old stays fresh: it is the package's own file
    state = home.read_state()
    state["sandbox-ai-telemetry"]["fetched"] = "2020-01-01T00:00:00Z"
    home.write_state(home.data_dir(), state)
    assert not next(row for row in home.status()["lists"] if row["id"] == "sandbox-ai-telemetry")["stale"]


def test_a_changed_copy_on_this_machine_is_put_back_from_the_package(home):
    s.dns_lists_plan(s.parse_args(["claude"]))
    path = home.list_path("sandbox-ai-telemetry")
    path.write_bytes(b"nothing.test\n")
    a = s.parse_args(["claude"])
    guard = rt.DnsBlocklists(s.dns_lists_plan(a)["settings"], home.data_dir())
    assert guard.find(TELEMETRY) is not None


def test_the_entries_are_intake_names_only_never_what_an_agent_needs():
    """The rule of the file: no API, login, registry, code host or update host - by the labels of host_kinds.json and
    by the name's first label."""
    lists = s.load_dns_lists_module()
    entry = lists.lists_by_id()["sandbox-ai-telemetry"]
    names = lists.parse_lines((ROOT / "sandbox" / entry["builtin"]).read_text().splitlines())
    assert len(names) >= 20
    kinds = json.loads((ROOT / "sandbox" / "host_kinds.json").read_text())["entries"]
    needed = [k.get("domain") or k["host"] for k in kinds
              if k["category"] in ("model-provider", "package-registry", "code-host", "os-update", "auth", "cdn",
                                   "web-search")]
    for name in names:
        assert name.split(".")[0] not in ("api", "login", "auth", "oauth", "registry", "update", "updates",
                                          "download", "pypi", "npm"), name
        for host in needed:  # (neither a needed host nor a domain above one)
            assert host != name and not host.endswith("." + name), (name, host)


# --- the proxy -----------------------------------------------------------------------------------------------------

def proxy(tmp_path, pki, settings, allow, asked):
    """The real proxy, the original destination 198.51.100.7:443 (an address of the internet), asking ASKED."""
    log = tmp_path / "connections.jsonl"
    fd = os.open(log, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    server = rt.ProxyServer({"body_limit": 65536, "allow": allow, "dns_lists": settings}, fd, run_dir=pki["run"],
                            destination=lambda sock: ("198.51.100.7", 443), upstream=pki["upstream"],
                            asker=lambda kind, details: asked.append((kind, details)) or {"decision": "deny",
                                                                                           "reason": "denied"},
                            connect=lambda target, timeout=30: (_ for _ in ()).throw(AssertionError("reached")))
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen()
    server.serve([listener])
    tp.LEFT["proxies"].append((server, [listener]))
    tp.LEFT["fds"].append(fd)
    return listener.getsockname()[1], log


def hello(port, ca, name):
    context = ssl.create_default_context(cafile=str(ca))
    with socket.create_connection(("127.0.0.1", port)) as raw:
        raw.settimeout(5)
        try:
            with context.wrap_socket(raw, server_hostname=name):
                return True
        except (ssl.SSLError, ConnectionError, OSError):
            return False


@pytest.mark.parametrize("allow", [{}, {"tcp": [["198.51.100.7", 443]]}], ids=["unknown-address", "opened-address"])
def test_the_proxy_refuses_the_telemetry_name_before_any_question(home, tmp_path, pki, allow):
    """At an address nobody opened (the connect question) and at one the human opened itself (the question of a new
    name on it, name_gate): the name on the list is refused first, and nobody is asked."""
    settings = s.dns_lists_plan(s.parse_args(["claude"]))["settings"]
    asked = []
    port, log = proxy(tmp_path, pki, {**settings, "directory": str(home.data_dir())}, allow, asked)
    assert not hello(port, pki["ca"], TELEMETRY)
    records = tp.complete_records(log.read_text())
    deadline = time.monotonic() + 3
    while not any(r.get("event") == "denied" for r in records) and time.monotonic() < deadline:
        time.sleep(0.05)
        records = tp.complete_records(log.read_text())
    denied = next(r for r in records if r.get("event") == "denied")
    assert denied["dns_list"]["list"] == "sandbox-ai-telemetry" and denied["dns_list"]["host"] == TELEMETRY
    assert asked == []


def test_a_built_in_list_that_cannot_be_copied_says_why_not_to_sync(home, monkeypatch):
    """The package's own list is never downloaded: when its copy cannot be written (the folder is not writable),
    status says that, not "sandbox-ai dns-lists sync" (which would fail the same way)."""
    def unwritable(*_args, **_kwargs):
        raise PermissionError(13, "Permission denied")
    monkeypatch.setattr(home, "install", unwritable)
    row = next(row for row in home.status()["lists"] if row["id"] == "sandbox-ai-telemetry")
    assert not row["synced"]
    assert "sync" not in row["problem"] and str(home.data_dir()) in row["problem"]
    assert "writ" in row["problem"]
