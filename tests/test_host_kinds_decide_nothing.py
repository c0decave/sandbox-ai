"""GUARD: a label never changes a verdict. A host that sandbox/host_kinds.json knows is neither allowed nor refused, asked
about or let through, because of what it is: the allow-list, the security mode, the kill switch and the exfiltration guard
decide as they did, with the list empty and with it full. Three proofs: the proxy's deciders answer alike for every host of
the file; a real refused connection and a real allowed one end alike; and no function that decides reads the list."""
import ast
import re
import json
import socket
import ssl
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_proxy as tp  # noqa: E402
from test_proxy import pki, stop_what_tests_left  # noqa: E402,F401
from runtime_source import runtime_source  # noqa: E402

rt = tp.rt
SANDBOX = Path(__file__).resolve().parents[1] / "sandbox"
FULL = json.loads((SANDBOX / "host_kinds.json").read_text())["entries"]
HOSTS = [entry.get("domain") or entry["host"] for entry in FULL] + ["a." + entry.get("domain", entry.get("host")) for entry in FULL[::7]]
ONE_PER_CATEGORY = [next(e.get("domain") or e["host"] for e in FULL if e["category"] == c) for c in rt.KIND_CATEGORIES]
EXFIL = [{"domain": "ingest.sentry.io", "category": "paste", "source": "https://example.org/"},  # (a labelled host that is also an exfil service)
         {"domain": "criteo.com", "category": "tunnel", "source": "https://example.org/"}]


ALLOWED = [entry.get("domain") or entry["host"] for entry in FULL[::2]]  # the allow-list holds every other host of the file (each category some)


def guard(kinds, **more):
    return {"relays": [], "exfil": EXFIL, "kinds": kinds, "names": ["statsig.com", "github.com", *ALLOWED],
            "wildcards": ["*.sentry.io"], "strict": False, **more}


def servers(tmp_path, pki, **config):
    """Two proxies of one configuration: its list of host kinds empty, and full."""
    made = []
    for name, entries in (("empty", []), ("full", FULL)):
        (tmp_path / name).mkdir()
        made.append(tp.Proxy(tmp_path / name, pki, 1, {"url_guard": guard(entries), **config}))
    return made


def test_the_deciders_answer_alike_for_every_host_of_the_list_empty_or_full(tmp_path, pki):
    empty, full = servers(tmp_path, pki)
    try:
        assert len(empty.server.kind_list) == 0 and len(full.server.kind_list) == len(FULL)
        for host in HOSTS + ["api.example.org"]:
            for port in (443, 8080):
                assert empty.server.url_allowed(host, port) == full.server.url_allowed(host, port), host
            assert empty.server.exfil_listed(host) == full.server.exfil_listed(host), host
            assert empty.server.dns_listed(host=host) == full.server.dns_listed(host=host), host
            assert empty.server.decision_for("exfil", host) == full.server.decision_for("exfil", host), host
        # (what the allow-list holds is allowed, what it does not hold is not - whatever the host is)
        names = {"statsig.com", "github.com", *ALLOWED}
        for host in HOSTS:
            expected = host in names or host.endswith(".sentry.io")  # (the names the run allows and its wildcard)
            assert full.server.url_allowed(host) == expected == empty.server.url_allowed(host), host
        assert any(full.server.url_allowed(host) for host in HOSTS) and not all(full.server.url_allowed(h) for h in HOSTS)
        assert not full.server.url_allowed("api.example.org")
        refused = full.server.exfil_listed("o1.ingest.sentry.io")  # (an exfil service stays refused: its label does not soften it)
        assert refused and refused["rule"] == "exfil" and refused["reason"] == \
            empty.server.exfil_listed("o1.ingest.sentry.io")["reason"] and "[" not in refused["reason"].split(":")[0]
    finally:
        empty.close()
        full.close()


def refused_connection(proxy, name):
    """The record of a connection that names NAME with TLS, refused (the destination is not in the allow-list)."""
    context = ssl.create_default_context()
    try:
        with socket.create_connection(("127.0.0.1", proxy.port), timeout=5) as raw:
            context.wrap_socket(raw, server_hostname=name)
    except (ssl.SSLError, OSError):
        pass
    found = proxy.records(until=lambda r: r.get("event") == "denied")
    return next(r for r in found if r.get("event") == "denied")


@pytest.mark.parametrize("host", ONE_PER_CATEGORY)
def test_a_refused_connection_ends_alike_and_a_name_the_agent_claims_gets_no_label(tmp_path, pki, host):
    """The SNI of a refused connection is the agent's claim: the log says nothing of what it is (a label would read as a
    proof of who is at the address); the refusal itself is the same with the list empty and full."""
    empty, full = servers(tmp_path, pki, allow={}, ssh={"block": True, "allowed": [], "public_git": []})
    try:
        without, claimed = refused_connection(empty, host), refused_connection(full, host)
        assert without["event"] == claimed["event"] == "denied" and "host_kind" not in claimed
        assert claimed["reason"] == without["reason"] == "not allowed by the network options"
        for key in ("protocol", "destination", "sni"):  # (the rest of the record is the same)
            assert claimed.get(key) == without.get(key)
    finally:
        empty.close()
        full.close()


@pytest.mark.parametrize("host", ONE_PER_CATEGORY)
def test_a_refusal_about_a_verified_host_says_what_it_is_and_ends_alike(tmp_path, pki, host):
    empty, full = servers(tmp_path, pki)
    try:
        for proxy in (empty, full):
            proxy.server.log({"connection": 1, "event": "denied", "host": host, "reason": "not allowed by the network options"})
        without = next(r for r in empty.records(until=lambda r: r.get("event") == "denied") if r.get("host") == host)
        labelled = next(r for r in full.records(until=lambda r: r.get("event") == "denied") if r.get("host") == host)
        assert "host_kind" not in without and without["reason"] == "not allowed by the network options"
        assert labelled["host_kind"]["category"] in rt.KIND_CATEGORIES
        assert labelled["reason"] == f"{without['reason']} [{rt.kind_label(labelled['host_kind'])}]"
        assert {k: v for k, v in labelled.items() if k not in ("host_kind", "reason")} == \
            {k: v for k, v in without.items() if k != "reason"}
    finally:
        empty.close()
        full.close()


def test_a_name_taken_from_a_clienthello_by_the_kill_switch_is_logged_as_a_claim(tmp_path, pki):
    """The cut at "api" refuses a name that is none of the model API's hosts: the record has it as "host" (a claim,
    marked so), and the log says nothing of what it is."""
    import os
    upstream = tp.serve(tp.Handler, pki["server"])
    log = tmp_path / "connections.jsonl"
    fd = os.open(log, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    cut = {"modes": ["api"], "api": {"https": ["192.0.2.10"], "names": ["example.test"], "tcp": [], "loopback": []}}
    server = rt.ProxyServer({"body_limit": 65536, "allow": {"https": ["192.0.2.10/32"], "cut": cut},
                             "url_guard": guard(FULL)}, fd, run_dir=pki["run"],
                            destination=lambda sock: ("192.0.2.10", 443), upstream=pki["upstream"],
                            connect=lambda address, timeout=None: socket.create_connection(
                                ("127.0.0.1", upstream.server_address[1]), timeout))
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen()
    server.serve([listener])
    try:
        context = ssl.create_default_context()
        with pytest.raises((ssl.SSLError, OSError)), \
                socket.create_connection(("127.0.0.1", listener.getsockname()[1]), timeout=5) as raw:
            context.wrap_socket(raw, server_hostname="api.anthropic.com")
        for _ in range(50):
            records = [json.loads(line) for line in log.read_text().splitlines() if line.strip()]
            if any(r.get("event") == "denied" for r in records):
                break
            time.sleep(0.1)
        denied = [r for r in records if r.get("event") == "denied"]
        assert denied and denied[0]["host"] == "api.anthropic.com" and denied[0]["host_claimed"] is True, records
        assert "host_kind" not in denied[0] and "[" not in denied[0]["reason"]
    finally:
        server.close([listener])  # (its accept loops end before the listener is closed)
        listener.close()
        os.close(fd)
        upstream.shutdown()


def test_an_allowed_destination_is_allowed_alike_a_labelled_host_included(tmp_path, pki):
    """The allow-list holds the destination: it is open for a host the list knows and for one it does not, with the list
    full as with it empty; the connection ends in the same way (here: the upstream's certificate is none for the name)."""
    outcomes = {}
    for kind, entries in (("empty", []), ("full", FULL)):
        directory = tmp_path / kind
        directory.mkdir()
        upstream = tp.serve(tp.Handler, pki["server"])
        proxy = tp.Proxy(directory, pki, upstream.server_address[1], {"url_guard": guard(entries)})
        try:
            for name in ("example.test", "statsig.anthropic.com", "o1.ingest.sentry.io", "api.example.org"):
                try:
                    answer = tp.https_request(proxy.port, pki["ca"], b"GET / HTTP/1.1\r\nHost: " + name.encode() +
                                              b"\r\nConnection: close\r\n\r\n", name=name)
                    outcomes[kind, name] = answer.split(b"\r\n", 1)[0]
                except (ssl.SSLError, OSError) as exc:
                    outcomes[kind, name] = type(exc).__name__
            time.sleep(0.2)
        finally:
            proxy.close()
            upstream.shutdown()
    for name in ("example.test", "statsig.anthropic.com", "o1.ingest.sentry.io", "api.example.org"):
        assert outcomes["empty", name] == outcomes["full", name], (name, outcomes)


# --- no function that decides reads the list --------------------------------------------------------------------------------
# The label of a host is read by name: one of READER_NAMES (a function, a variable, an attribute, an import - also under
# another name: `from runtime import host_kind as hk` - or a string: getattr(x, "host_kind")) or one of READER_STRINGS as a
# key of the proxy's configuration or of a question (`guard.get("kinds")`, `guard_list("kinds")`, `question["host_kind"]`;
# only in a module that deals with the URL guard's lists at all). Every module of sandbox/ is read; a reader is named as module.Class.function,
# and only the readers of ALLOWED may exist: functions that build a text, a field of a record or a question.

READER_NAMES = {"kind_list", "host_kind", "question_host_kind", "kind_label", "labelled", "_host_kinds", "KIND_NAMES",
                "question_kind", "kind_tag", "kind_host", "host_kinds_of", "kind_tag_of", "host_labels"}
KEY_STRINGS = {"kinds", "host_kind"}  # read as a key of the proxy's configuration or of a question: [...] or .get(...)
STRING_NAMES = READER_NAMES - {"question_kind", "labelled"}  # (as strings these two mean other things: a kind of question)
GUARD_MARKS = ("guard_settings", "guard_list")  # (a module that handles the URL guard's lists)
HOME = {  # a module that defines such a name itself is its home; another module that defines it has its own (privacy's host_kind)
    "host_kind": {"runtime", "approvals", "host_labels"}, "question_host_kind": {"runtime"},
    "kind_label": {"runtime", "host_labels"},
    "labelled": {"runtime", "endcause"}, "_host_kinds": {"runtime"}, "KIND_NAMES": {"runtime", "host_labels"},
    "host_labels": {"approvals"}, "question_kind": {"approvals"}, "kind_tag": {"approvals"}, "kind_host": {"approvals"},
    "host_kinds_of": {"net"}, "kind_tag_of": {"net"}}
ALLOWED = {  # the functions that may read what a host is: they build a label (a text, a field of a record or a question)
    "runtime.host_kind", "runtime.question_host_kind", "runtime.kind_label",
    "host_labels", "host_labels.tables", "host_labels.kind_label",  # (the small copy approvals and endcause read)
    "runtime.ProxyServer.load_kinds", "runtime.ProxyServer.labelled", "runtime.ProxyServer.log",
    "runtime.ApprovalBroker.ask",  # (writes the label into the question it asks; see test_ask_only_writes_the_label)
    "approvals.host_kind", "approvals.question_kind", "approvals.kind_tag", "approvals.what", "approvals.listed",
    "net.host_kinds_of", "net.kind_tag_of", "net.show",
    "agent_sandbox",  # (module level: the map of the URL guard's data files)
    "agent_sandbox.kind_entries",
    # (mount host_kinds.json read-only beside runtime.py, for runtime.host_kind in the sandbox: they read none of it)
    "agent_sandbox.pod_commands", "agent_sandbox.bwrap_command",
    "endcause.labelled", "endcause.provider_side",
}


def qualified_readers(source, module):
    """{"module.Class.function": {what it reads}} of the Python SOURCE of MODULE: every function that reads what a host is."""
    tree = ast.parse(source)
    guarded = any(mark in source for mark in GUARD_MARKS)
    own = {n.name for n in tree.body if isinstance(n, (ast.FunctionDef, ast.ClassDef, ast.AsyncFunctionDef))} | \
        {t.id for n in tree.body if isinstance(n, ast.Assign) for t in n.targets if isinstance(t, ast.Name)}
    foreign = {name for name in own & READER_NAMES if module not in HOME.get(name, set())}
    aliases = {a.asname: a.name for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) for a in n.names
               if a.name in READER_NAMES and a.asname}
    found = {}

    def locals_of(function):
        names = {a.arg for a in ast.walk(function.args) if isinstance(a, ast.arg)}
        return names | {n.id for n in ast.walk(function) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)}

    def visit(node, scope, bound):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            scope, bound = scope + [node.name], bound | locals_of(node)
        elif isinstance(node, ast.ClassDef):
            scope = scope + [node.name]
        elif isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant):
            return  # (a docstring)
        name = None
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
            real = aliases.get(node.id, node.id)
            if real in READER_NAMES and real not in foreign and (node.id not in bound or node.id in aliases):
                name = real
        elif isinstance(node, ast.Attribute) and isinstance(node.ctx, ast.Load) and node.attr in READER_NAMES:
            name = node.attr
        elif isinstance(node, ast.ImportFrom):
            name = next((a.name for a in node.names if a.name in READER_NAMES and a.name not in foreign), None)
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            if node.value in STRING_NAMES or node.value == "host_kinds.json":
                name = node.value
        elif isinstance(node, ast.Subscript) and guarded and isinstance(node.slice, ast.Constant) \
                and node.slice.value in KEY_STRINGS:
            name = node.slice.value
        elif isinstance(node, ast.Call) and guarded and node.args and isinstance(node.args[0], ast.Constant) \
                and node.args[0].value in KEY_STRINGS and (
                    (isinstance(node.func, ast.Attribute) and node.func.attr in ("get", "pop", "setdefault"))
                    or (isinstance(node.func, ast.Name) and node.func.id == "guard_list")):
            name = node.args[0].value
        if name:
            found.setdefault(".".join([module, *scope]), set()).add(name)
        for child in ast.iter_child_nodes(node):
            visit(child, scope, bound)

    visit(tree, [], set())
    return found


def all_readers():
    found = {}
    for path in sorted(SANDBOX.glob("*.py")):
        # (a part of runtime.py or of the launcher runs in the namespace of its file: its readers are that module's)
        module = re.sub(r"^(starts|llm|approvals|webui|vpn_runtime|sessions|net|vpn|activity|bridge)_[0-9]{2}_.*", r"\1",
                        re.sub(r"^runtime_[0-9]{2}_.*", "runtime", re.sub(r"^launcher_[0-9]{2}_.*", "agent_sandbox", path.stem)))
        found.update(qualified_readers(path.read_text(), module))
    return found


def test_every_module_is_read_and_only_functions_that_build_a_label_read_what_a_host_is():
    """A new reader of the list in a function that decides (allows, refuses, asks) fails here: it has to be a label."""
    found = all_readers()
    assert len(list(SANDBOX.glob("*.py"))) > 150  # (every module, not a handful)
    extra = set(found) - ALLOWED
    assert extra == set(), f"a function that is no label reads what a host is: {sorted(extra)}"
    assert ALLOWED - set(found) == set(), "an entry of ALLOWED that reads nothing any more (take it out)"


def test_the_verdict_functions_of_the_proxy_never_read_it():
    deciders = {"url_allowed", "exfil_listed", "service_gate", "proxy_gate", "dns_listed", "decision_scope", "decision_for",
                "guard_value", "allowed_destination", "cut_allows", "cut_name_allows", "name_gate", "by_name_pass",
                "passthrough_allowed", "embedded_request", "attack_request", "guard_ask", "remembers", "https_only",
                "again", "offer", "answerable", "widest_answer", "rule_exception", "refusal_kind", "classify_refusal"}
    assert not {name for name in all_readers() if name.rsplit(".", 1)[-1] in deciders}


def test_ask_only_writes_the_label_into_the_question_it_asks():
    """ApprovalBroker.ask asks AND decides: the one thing it does with the list is the label it writes into the question."""
    source = runtime_source()
    tree = ast.parse(source)
    ask = next(f for c in ast.walk(tree) if isinstance(c, ast.ClassDef) and c.name == "ApprovalBroker"
               for f in c.body if isinstance(f, ast.FunctionDef) and f.name == "ask")
    refs = qualified_readers(ast.get_source_segment(source, ask), "runtime")
    assert {name for names in refs.values() for name in names} == {"question_host_kind", "host_kind"}
    parents = {child: parent for parent in ast.walk(ask) for child in ast.iter_child_nodes(parent)}
    uses = [n for n in ast.walk(ask) if isinstance(n, ast.Name) and n.id == "host_label" and isinstance(n.ctx, ast.Load)]
    assert len(uses) == 2  # (`{"host_kind": host_label} if host_label else {}`)
    for use in uses:
        parent = parents[use]
        in_field = isinstance(parent, ast.Dict) and any(
            v is use and isinstance(k, ast.Constant) and k.value == "host_kind" for k, v in zip(parent.keys, parent.values))
        in_test = isinstance(parent, ast.IfExp) and parent.test is use and \
            isinstance(parent.body, ast.Dict) and [k.value for k in parent.body.keys] == ["host_kind"]
        assert in_field or in_test, "the label is used for nothing but the field of the question"


# The reviewer's blind spots (review of 0.2.83), as sources the scanner has to see.
GAPS = {
    "question_kind": "def left_to_human(question):\n    return question_kind(question) is not None\n",
    "kind_tag": 'def auto_answer(question):\n    return "telemetry" in kind_tag(question)\n',
    "kind_host": "def pick(question):\n    return kind_host(question) == 'x'\n",
    "the key": 'def url_allowed(self, host, port=443):\n    kinds = self.guard_settings().get("kinds")\n    return not kinds\n',
    "an alias": "def other(self, host):\n    from runtime import host_kind as hk\n    return hk(host)\n",
    "an alias at module level": "from runtime import host_kind as hk\n\ndef other(host):\n    return hk(host)\n",
    "the attribute": "def other(self, host):\n    return self.runtime.kind_label(self.runtime.host_kind(host))\n",
    "getattr": 'def other(rt, host):\n    return getattr(rt, "host_kind")(host)\n',
    "the question's field": 'def other(q):\n    return q.get("host_kind")\n',
    "the list": "class S:\n    def other(self, host):\n        return self.kind_list.find(host)\n",
}


@pytest.mark.parametrize("gap", sorted(GAPS))
def test_the_scanner_sees_every_way_a_function_can_read_the_label(gap):
    found = qualified_readers(GAPS[gap], "somewhere")
    assert found and all(name.startswith("somewhere") for name in found), gap


def test_a_reader_is_named_by_module_class_and_function_not_by_function():
    found = qualified_readers(GAPS["the list"], "net")
    assert list(found) == ["net.S.other"] and "net.S.other" not in ALLOWED
    # (the same function name in another module or class is no excuse: ALLOWED names module.Class.function)
    assert qualified_readers("class T:\n    def log(self, r):\n        return self.kind_list\n", "report") == \
        {"report.T.log": {"kind_list"}}


def test_what_is_no_reader_is_not_reported():
    unrelated = ("labelled = 1\n"  # (this module's own name, not the proxy's)
                 "def f(x):\n    labelled = x\n    return labelled\n"
                 "def g(kinds):\n    return kinds\n"  # (a variable of that name; the string only counts beside the URL guard)
                 'def h(d):\n    return d["kinds"]\n')
    assert qualified_readers(unrelated, "uninstall") == {}
    assert qualified_readers("def host_kind(h):\n    return h\n\ndef x(h):\n    return host_kind(h)\n", "privacy") == {}
    assert qualified_readers('def g(self):\n    return self.guard_settings().get("kinds")\n', "m") == {"m.g": {"kinds"}}
    assert qualified_readers('"""the label host_kind"""\ndef f():\n    """kinds of host_kind"""\n', "m") == {}
