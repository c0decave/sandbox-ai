"""sandbox/host_kinds.json: the names of services by what they are (telemetry, ads, ...), a label shown beside a
connection that is asked about, refused or listed. The file's shape, its loader (the URL guard's: guard_entries,
GuardList) and its entries; what the label shows and that it decides nothing: the tests below and test_host_kinds_label."""
import json
import re
import sys
import types
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_proxy as tp  # noqa: E402

rt = tp.rt
FILE = Path(__file__).resolve().parents[1] / "sandbox" / "host_kinds.json"


@pytest.fixture(scope="module")
def document():
    return json.loads(FILE.read_text())


def test_the_file_has_the_shape_of_the_other_guard_lists(document):
    assert document["format"] == 1 and isinstance(document["note"], str) and document["note"]
    assert set(document) == {"format", "note", "categories", "entries"}
    assert tuple(document["categories"]) == rt.KIND_CATEGORIES
    assert {"telemetry", "analytics", "crash-reporting", "ads", "tracker", "model-provider", "package-registry",
            "code-host", "cdn", "os-update", "auth", "web-search"} == set(rt.KIND_CATEGORIES)


def test_every_entry_is_checked_by_the_loader_and_has_a_real_source(document):
    entries = rt.guard_entries(document["entries"], rt.KIND_CATEGORIES)
    assert 60 <= len(entries) <= 130
    names = [entry.get("domain") or entry["host"] for entry in entries]
    assert len(names) == len(set(names)), "a name listed twice"
    for entry in entries:
        assert set(entry) in ({"domain", "category", "service", "source", "reason"},
                              {"host", "category", "service", "source", "reason"}), entry
        assert re.fullmatch(r"https://[a-z0-9.-]+\.[a-z]{2,}(/[\x21-\x7e]*)?", entry["source"]), entry
        assert entry["service"] and len(entry["service"]) <= 40 and entry["reason"]
        assert entry["category"] in document["categories"]


def test_every_category_has_entries_and_no_exfil_category_is_among_them(document):
    used = {entry["category"] for entry in document["entries"]}
    assert used == set(rt.KIND_CATEGORIES)
    assert not set(rt.KIND_CATEGORIES) & set(rt.EXFIL_CATEGORIES)


def test_the_loader_refuses_a_category_of_the_other_list(document):
    entry = dict(document["entries"][0])
    with pytest.raises(ValueError, match="category is one of"):
        rt.guard_entries([{**entry, "category": "paste"}], rt.KIND_CATEGORIES)
    with pytest.raises(ValueError, match="category is one of"):
        rt.guard_entries([{**entry, "category": "telemetry"}])  # (the exfiltration list's default categories)
    with pytest.raises(ValueError, match="service"):
        rt.guard_entries([{**entry, "service": ""}], rt.KIND_CATEGORIES)


def test_the_launcher_reads_it_as_a_guard_list():
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sandbox"))
    import agent_sandbox as s
    s._guard_lists.clear()
    kinds = s.guard_list("kinds")
    assert len(kinds) >= 60 and s.guard_list("kinds") is kinds
    assert {entry["category"] for entry in kinds} == set(rt.KIND_CATEGORIES)
    assert s.guard_list("exfil") and s.guard_list("relays")  # (the others as before)


def test_a_name_is_found_by_its_domain_and_the_more_specific_entry_wins(document):
    found = rt.GuardList(document["entries"], rt.KIND_CATEGORIES)
    assert found.find("o123.ingest.sentry.io")["service"] == "Sentry"
    assert found.find("sentry.io")["category"] == "crash-reporting"
    assert found.find("statsig.anthropic.com")["category"] == "telemetry"
    assert found.find("api.anthropic.com")["category"] == "model-provider"
    assert found.find("github.com")["category"] == "code-host" and found.find("raw.githubusercontent.com") is None
    assert found.find("example.org") is None and found.find("notsentry.io") is None and found.find("sentry.io.example.org") is None
    assert found.find("") is None and found.find(None) is None


def test_the_proxys_configuration_carries_the_list_for_its_log():
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sandbox"))
    import agent_sandbox as s
    found = s.url_guard_config(s.parse_args(["claude"]), {})
    assert len(found["kinds"]) == len(s.guard_list("kinds")) >= 60
    assert rt.GuardList(found["kinds"], rt.KIND_CATEGORIES).find("o1.ingest.sentry.io")["service"] == "Sentry"
    assert found["kinds"] == json.loads(json.dumps(found["kinds"]))  # (it goes through proxy.json)


# --- a damaged label file never stops a start, an entry without a category crashes nothing (review 0.2.83) -----------------

def test_an_entry_without_a_category_labels_nothing_and_crashes_nothing():
    entry = {"domain": "x.io", "source": "https://x.io/", "service": "X"}
    kinds = rt.GuardList([entry], rt.KIND_CATEGORIES)  # (the list's own check keeps the category optional, as the relays have none)
    assert rt.host_kind("a.x.io", kinds) is None
    server = types.SimpleNamespace(kind_list=kinds)
    record = {"event": "denied", "host": "a.x.io", "reason": "not allowed"}
    assert rt.ProxyServer.labelled(server, record) == record


def test_a_damaged_label_file_does_not_stop_a_start_it_is_said_once_and_the_lists_of_the_guard_still_refuse(
        tmp_path, monkeypatch, capsys):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sandbox"))
    import agent_sandbox as s
    for name in ("relay_hosts.json", "exfil_hosts.json"):
        (tmp_path / name).write_text((FILE.parent / name).read_text())
    (tmp_path / "host_kinds.json").write_text('{"entries": [{"domain": "x.io", "category": "paste", "source": "https://x.io/"}]}')
    monkeypatch.setattr(s, "HERE", tmp_path)
    monkeypatch.setattr(s, "_guard_lists", {})
    monkeypatch.setattr(s, "_WARNED", set())
    a = s.parse_args(["claude"])
    first, second = s.url_guard_config(a, {}), s.url_guard_config(a, {})
    assert first["kinds"] == [] and second["kinds"] == [] and first["exfil"] and first["relays"]
    err = capsys.readouterr().err
    assert err.count("warning:") == 1 and "host_kinds.json" in err and "without" in err
    # (the guard's own lists stay strict: a damaged one still refuses the start)
    (tmp_path / "exfil_hosts.json").write_text("{not json")
    monkeypatch.setattr(s, "_guard_lists", {})
    with pytest.raises(ValueError, match="exfil_hosts.json"):
        s.url_guard_config(a, {})


def test_a_service_the_agent_calls_is_no_crawler_and_a_place_anyone_publishes_to_is_no_model_provider(document):
    """Review 0.2.83: "AI crawler" was the label of search and scrape APIs the agent itself calls; huggingface.co as "model
    provider" read as benign for a POST to a place where anyone publishes files, datasets and apps."""
    by = {entry.get("domain") or entry["host"]: entry for entry in document["entries"]}
    assert "ai-crawler" not in rt.KIND_CATEGORIES
    for domain in ("api.firecrawl.dev", "api.tavily.com", "api.exa.ai"):
        assert by[domain]["category"] == "web-search" and "crawler" not in by[domain]["reason"].lower()
    hub = by["huggingface.co"]
    assert hub["category"] == "code-host" and "anyone" in hub["reason"] and "publish" in hub["reason"]
    assert rt.KIND_NAMES["web-search"] == "web search API"


# --- no label for a name a tenant chose (review 72: anyone's CloudFront distribution was "CDN (Amazon CloudFront)") -----

# Suffixes below which a service's customers (tenants, users) have names of their own. A "domain" entry at or above one
# would give each of those names the service's label in a question - "model provider (Azure OpenAI)" for the
# attacker's own resource, "sign-in (Auth0)" for anyone's tenant. A service that collects (telemetry, analytics, crash
# reporting, ads, trackers) keeps its label for its tenants' names: it says what the data is for and is no reason to let
# it through.
TENANT_SUFFIXES = frozenset("""
openai.azure.com cognitiveservices.azure.com services.ai.azure.com azure.com auth0.com us.auth0.com eu.auth0.com
au.auth0.com jp.auth0.com okta.com oktapreview.com onelogin.com cloudfront.net githubusercontent.com github.io
gitlab.io hf.space sourceforge.net dl.sourceforge.net sourceforge.io blob.core.windows.net amazonaws.com
storage.googleapis.com googleusercontent.com sentry.io ingest.sentry.io datadoghq.com omtrdc.net demdex.net
gateway.scarf.sh
""".split())
COLLECTING = {"telemetry", "analytics", "crash-reporting", "ads", "tracker"}


def covers(domain, suffix):
    return suffix == domain or suffix.endswith("." + domain)


def test_no_domain_entry_reaches_names_anyone_can_have(document):
    psl = rt.PublicSuffixList.load()
    assert psl is not None
    shared = rt.SHARED_SUFFIXES | rt.FALLBACK_PUBLIC_SUFFIXES
    for entry in document["entries"]:
        domain = entry.get("domain")
        if domain is None:
            continue
        assert not psl.refuses(domain), f"{domain}: a public suffix lies at or below it"
        assert not [s for s in shared if covers(domain, s)], f"{domain}: a shared service's names lie below it"
        if entry["category"] not in COLLECTING:
            assert not [s for s in TENANT_SUFFIXES if covers(domain, s)], f"{domain}: its tenants' names get its label"
