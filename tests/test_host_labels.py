"""sandbox/host_labels.py: what a host is (host_kinds.json), read for `approvals list --json`, `approvals describe` and `why`
without loading runtime.py (33 000 lines, 25 ms) - a label is never worth that to the app's and the web interface's poll
(review 0.2.83). The same labels as runtime.host_kind/kind_label (compared name for name), and a missing, damaged or
category-less file labels nothing."""
import importlib.util
import json
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
FILE = ROOT / "sandbox" / "host_kinds.json"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def hl():
    return load("sandbox_host_labels_tests", "host_labels.py")


@pytest.fixture(scope="module")
def rt():
    return load("sandbox_runtime_for_host_labels", "runtime.py")


NAMES = [entry.get("domain") or entry["host"] for entry in json.loads(FILE.read_text())["entries"]]
VARIANTS = (NAMES + ["a." + n for n in NAMES[::3]] + ["b.a." + n for n in NAMES[::5]] + [n.upper() + "." for n in NAMES[::4]]
            + ["example.org", "sentry.io.example.org", "notsentry.io", "evil-sentry.io", "192.0.2.7", "[2001:db8::1]", "::1",
               "", None, " sentry.io ", "x" * 300, "a\nb.sentry.io", "api.anthropic.com:443", 5])


def test_the_labels_are_the_ones_the_runtime_gives_name_for_name(hl, rt):
    assert hl.KIND_NAMES == rt.KIND_NAMES
    for host in VARIANTS:
        assert hl.host_kind(host) == rt.host_kind(host), host
        found = rt.host_kind(host)
        assert hl.kind_label(found) == rt.kind_label(found), host
        assert hl.kind_label(found, str.upper) == rt.kind_label(found, str.upper), host
    for damaged in (None, "ads", {}, {"category": "nothing"}, {"category": "ads", "service": 5}, {"category": "ads"}, []):
        assert hl.kind_label(damaged) == rt.kind_label(damaged), damaged
    assert sum(1 for host in VARIANTS if hl.host_kind(host)) > 100


def test_a_missing_or_damaged_file_or_an_entry_without_a_category_labels_nothing(hl, tmp_path, monkeypatch):
    for text in (None, "{not json", "[]", '{"entries": 5}', '{"entries": [5, {"domain": "x.io"}, {"domain": 5, "category": "ads"}]}',
                 json.dumps({"entries": [{"domain": "x.io", "source": "https://x.io/", "service": "X"}]}),
                 json.dumps({"entries": [{"domain": "x.io", "category": "nothing", "service": "X"}]})):
        monkeypatch.setattr(hl, "FILE", tmp_path / "none.json")
        if text is not None:
            (tmp_path / "none.json").write_text(text)
        hl.reset()
        assert hl.host_kind("a.x.io") is None, text
    hl.reset()
    monkeypatch.undo()
    assert hl.host_kind("o1.ingest.sentry.io")["service"] == "Sentry"


def test_a_more_specific_entry_wins_and_a_host_entry_is_that_name_only(hl, tmp_path, monkeypatch):
    document = {"entries": [{"domain": "x.io", "category": "ads", "service": "Wide"},
                            {"domain": "a.x.io", "category": "cdn", "service": "Narrow"},
                            {"host": "h.y.io", "category": "auth", "service": "Exact"}]}
    (tmp_path / "k.json").write_text(json.dumps(document))
    monkeypatch.setattr(hl, "FILE", tmp_path / "k.json")
    hl.reset()
    assert [hl.host_kind(h)["service"] for h in ("x.io", "b.x.io", "a.x.io", "c.a.x.io", "h.y.io")] == \
        ["Wide", "Wide", "Narrow", "Narrow", "Exact"]
    assert hl.host_kind("z.h.y.io") is None and hl.host_kind("y.io") is None
    hl.reset()


# Names a service's customer chose (review 72): the service's label made an attacker's own host look like the service.
TENANT_NAMES = ["attacker-res.openai.azure.com", "evil-tenant.auth0.com", "evil-tenant.us.auth0.com",
                "d1234abcd.cloudfront.net", "raw.githubusercontent.com", "objects.githubusercontent.com",
                "evil.sourceforge.net", "evil-mirror.dl.sourceforge.net"]


@pytest.mark.parametrize("host", TENANT_NAMES)
def test_a_name_a_tenant_chose_gets_no_label(hl, rt, host):
    assert hl.host_kind(host) is None and rt.host_kind(host) is None


def test_the_services_own_names_keep_their_label(hl, rt):
    for host in ("sourceforge.net", "downloads.sourceforge.net", "github.com", "api.openai.com"):
        assert hl.host_kind(host) == rt.host_kind(host) and hl.host_kind(host)["category"] in ("code-host", "model-provider")


def test_approvals_and_endcause_label_without_loading_the_runtime(monkeypatch):
    ap = load("sandbox_approvals_for_host_labels", "approvals.py")
    ec = load("sandbox_endcause_for_host_labels", "endcause.py")
    dns = {"kind": "dns", "name": "o1.ingest.sentry.io"}
    assert ap.kind_tag(dns) == " [crash reporting (Sentry)]" and ap.question_kind(dns)["service"] == "Sentry"
    assert ap.what({"kind": "http", "method": "GET", "url": "https://sentry.io/x", "rule": "r", "ruleset": "s"}) \
        .startswith("GET https://sentry.io/x [crash reporting (Sentry)]")
    assert ec.labelled("api.anthropic.com") == "api.anthropic.com [model provider (Anthropic)]"
    assert ap._runtime is None and ec._labels[0].__file__.endswith("host_labels.py"), "the label loaded runtime.py"
    stamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    asked = [{"id": "q1", "kind": "dns", "name": "o1.ingest.sentry.io", "time": stamp, "timeout": 60}]
    monkeypatch.setattr(ap, "questions", lambda runs=None, answered=False, late=False: [("r1", {"run": "r1"}, q) for q in asked])
    monkeypatch.setattr(ap, "policy_scope", lambda: "always")
    lines = []
    assert ap.main(["list", "--json"], out=lines.append) == 0
    assert json.loads(lines[0])[0]["host_kind"]["label"] == "crash reporting (Sentry)"
    assert ap._runtime is None, "approvals list --json loaded runtime.py for the label"
