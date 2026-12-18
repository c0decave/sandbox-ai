"""Server or cloud behind a remote tab's icon (user 2026-12-15): the address of the host decides - a private, shared
(CGNAT, Tailscale), link-local or loopback address, a name of a local zone (.lan, .local, .home.arpa, .internal, a
Tailscale ts.net name), a bare hostname: a server; a public address or public DNS name: a cloud. A name that needs
resolving is resolved in a thread, never on the GUI thread, the icon staying a server until the answer is known. One
host's choice (auto, server, cloud; the app's settings.json "host_places") beats it all. The classifier needs no Qt."""
import threading

import pytest

from sandbox_ai_app import host_places as HP

SERVER, CLOUD, NAME = HP.SERVER, HP.CLOUD, HP.NAME


@pytest.mark.parametrize("address", [
    "10.0.0.1", "10.255.255.254", "172.16.0.1", "172.31.255.254", "192.168.0.1", "192.168.178.20",
    "100.64.0.1", "100.100.100.100", "100.127.255.255",  # (CGNAT, Tailscale)
    "127.0.0.1", "127.1.2.3", "169.254.1.1",
    "fc00::1", "fd12:3456:789a::1", "fe80::1", "fe80::1%eth0", "febf::1", "::1",
    "::ffff:10.0.0.1",  # (an IPv4 address in IPv6 clothes)
    "nas.lan", "pi.local", "router.home.arpa", "db.internal", "box.tail1234.ts.net", "BOX.Tail1234.TS.NET",
    "NAS.LAN.", "a.b.c.lan",
    "buildhost", "ct101", "localhost", "my-server_1",
])
def test_private_addresses_and_local_names_are_servers(address):
    assert HP.classify(address) == SERVER


@pytest.mark.parametrize("address", [
    "8.8.8.8", "1.1.1.1", "93.184.216.34", "11.0.0.1", "172.15.255.255", "172.32.0.1", "100.63.255.255",
    "100.128.0.1", "192.169.0.1", "192.167.255.255", "9.255.255.255", "126.255.255.255", "128.0.0.1",
    "2606:4700:4700::1111", "2001:4860:4860::8888", "fb00::1", "fe00::1", "fec0::1", "::ffff:8.8.8.8",
])
def test_public_addresses_are_clouds(address):
    assert HP.classify(address) == CLOUD


@pytest.mark.parametrize("address", [
    "example.com", "ct1.example.org", "host.corp.example.net", "foo.local.example.com", "evil-lan.com",
    "lan.example.com", "internal.example.com", "my.ts.net.example.com", "x.homearpa", "not-ts.net.com",
    "local.com",
])
def test_a_public_looking_name_has_to_be_resolved(address):
    assert HP.classify(address) == NAME


@pytest.mark.parametrize("empty", ["", None, "   ", "@", "user@", "[]"])
def test_nothing_to_judge_is_a_server(empty):
    """The default until something is known."""
    assert HP.classify(empty) == SERVER


@pytest.mark.parametrize("target, address", [
    ("root@10.0.0.2", "10.0.0.2"),
    ("alice@build.example.com", "build.example.com"),
    ("build.example.com", "build.example.com"),
    ("ssh://alice@build.example.com", "build.example.com"),
    ("ssh://alice@build.example.com:2222", "build.example.com"),
    ("alice@[fd00::1]", "fd00::1"),
    ("alice@[fd00::1]:22", "fd00::1"),
    ("alice@fe80::1%eth0", "fe80::1%eth0"),
    ("alice@2606:4700::1111", "2606:4700::1111"),
    ("alice@192.0.2.10", "192.0.2.10"),
    ("alice@host:22", "host"),
    ("a@b@c.lan", "c.lan"),
    ("  alice@NAS.LAN.  ", "nas.lan"),
    (None, ""), ("", ""),
])
def test_the_address_of_an_ssh_target(target, address):
    assert HP.address_of(target) == address


def test_a_target_is_judged_by_its_address_not_by_its_user():
    assert HP.classify(HP.address_of("lan@8.8.8.8")) == CLOUD
    assert HP.classify(HP.address_of("admin@192.168.1.5")) == SERVER
    assert HP.classify(HP.address_of("alice@[fd00::1]:22")) == SERVER


def test_the_addresses_a_name_resolved_to_decide():
    assert HP.classify_all(["10.0.0.5"]) == SERVER
    assert HP.classify_all(["10.0.0.5", "fd00::5"]) == SERVER
    assert HP.classify_all(["10.0.0.5", "8.8.8.8"]) == CLOUD, "a public address among them: reachable from outside"
    assert HP.classify_all(["93.184.216.34"]) == CLOUD
    assert HP.classify_all([]) == CLOUD, "a public-looking name that does not resolve"


def test_a_lan_host_with_a_global_ipv6_address_beside_its_private_ipv4_is_a_server():
    """Review 2026-12-17 (L2): a machine of the local network has a private IPv4 address and, with IPv6 at home or in
    the office, a global one (SLAAC) - it counted as a cloud, because only "every address private" was a server. Its
    IPv4 addresses decide; IPv6 decides only for a name that has none."""
    assert HP.classify_all(["192.168.1.20", "2a02:8070:1234::20"]) == SERVER
    assert HP.classify_all(["2a02:8070:1234::20", "10.0.0.5", "fe80::5"]) == SERVER
    assert HP.classify_all(["192.168.1.20", "93.184.216.34", "2a02:8070:1234::20"]) == CLOUD, "a public IPv4 too"
    assert HP.classify_all(["2a02:8070:1234::20"]) == CLOUD, "IPv6 only, a global one"
    assert HP.classify_all(["fd00::20", "fe80::20"]) == SERVER, "IPv6 only, all of a local network"
    assert HP.classify_all(["fd00::20", "2a02:8070:1234::20"]) == CLOUD


# -- the choice of a host --

def test_a_host_is_automatic_until_a_choice_is_made():
    assert HP.choice("ct1", {}) == HP.AUTO
    assert HP.choice("ct1", {"host_places": {"ct2": "cloud"}}) == HP.AUTO
    assert HP.choice("ct1", {"host_places": {"ct1": "cloud"}}) == CLOUD
    assert HP.choice("ct1", {"host_places": {"ct1": "server"}}) == SERVER
    assert HP.choice("ct1", {"host_places": {"ct1": "auto"}}) == HP.AUTO


@pytest.mark.parametrize("damaged", [None, 3, "cloud", ["ct1"], {"ct1": 5}, {"ct1": "moon"}, {"ct1": None}, {5: "cloud"}])
def test_a_damaged_setting_is_no_choice(damaged):
    assert HP.choice("ct1", {"host_places": damaged}) == HP.AUTO
    assert HP.choice("ct1", None) == HP.AUTO
    assert HP.choice("ct1", "nonsense") == HP.AUTO


def test_choices_keeps_the_good_entries_only():
    assert HP.choices({"host_places": {"a": "cloud", "b": "moon", "c": "server", "d": "auto"}}) == {
        "a": "cloud", "c": "server"}, "auto is no entry: it is what a host without one is"


# -- Places --

class Lab:
    """Places with a stand-in for the thread: the lookups wait in `jobs` until the test runs them."""

    def __init__(self, entries, settings=None, answers=None, aliases=None):
        self.entries, self.settings, self.answers = entries, settings or {}, answers or {}
        self.aliases, self.asked_ssh = aliases or {}, []  # ~/.ssh/config: {alias: HostName}
        self.jobs, self.changed, self.lookups, self.clock = [], [], [], [1000.0]
        self.places = HP.Places(lambda: self.entries, lambda: self.settings, run=self.run, changed=self.changed.append,
                                resolve=self.resolve, now=lambda: self.clock[0], hostname=self.hostname)

    def hostname(self, name):
        """`ssh -G NAME`'s hostname line: an alias's HostName, else the name itself."""
        self.asked_ssh.append(name)
        return self.aliases.get(name, name)

    def resolve(self, name):
        self.lookups.append(name)
        answer = self.answers.get(name, OSError("no such host"))
        if isinstance(answer, Exception):
            raise answer
        return answer

    def run(self, function, name, done):
        self.jobs.append((function, name, done))

    def finish(self):
        jobs, self.jobs = self.jobs, []
        for function, name, done in jobs:
            try:
                done(function(name), None)
            except Exception as exc:  # noqa: BLE001
                done(None, exc)


def host(name, ssh):
    return {"name": name, "kind": "ssh", "ssh": ssh}


def test_a_private_host_is_a_server_and_a_public_one_a_cloud_without_any_lookup():
    lab = Lab([host("nas", "u@192.168.1.5"), host("vps", "u@203.0.113.9"), host("pi", "u@pi.local")])
    assert [lab.places.place(n) for n in ("nas", "vps", "pi")] == [SERVER, CLOUD, SERVER]
    assert lab.jobs == [] and lab.lookups == []


def test_a_name_is_a_server_until_it_is_resolved_then_what_it_resolved_to():
    lab = Lab([host("build", "u@build.example.com")], answers={"build.example.com": ["93.184.216.34"]})
    assert lab.places.place("build") == SERVER, "until known"
    assert lab.places.place("build") == SERVER and len(lab.jobs) == 1, "asked once, not at every look"
    lab.finish()
    assert lab.changed == ["build"], "the tabs of that host are told"
    assert lab.places.place("build") == CLOUD
    assert lab.places.place("build") == CLOUD and lab.lookups == ["build.example.com"], "kept"


def test_every_host_of_one_name_is_told_when_the_answer_is_there():
    """Two hosts (two users, two keys) of one machine: one lookup, and the tabs of BOTH look again when it is back
    (review 2026-12-15: only the host that asked first was told, the other kept its old icon until the next look)."""
    lab = Lab([host("a", "u@build.example.com"), host("b", "root@build.example.com")],
              answers={"build.example.com": ["93.184.216.34"]})
    assert lab.places.place("a") == SERVER and lab.places.place("b") == SERVER
    assert len(lab.jobs) == 1, "one lookup for one name"
    lab.finish()
    assert sorted(lab.changed) == ["a", "b"]
    assert lab.places.place("a") == CLOUD and lab.places.place("b") == CLOUD


def test_a_corporate_name_that_resolves_to_a_private_address_is_a_server():
    lab = Lab([host("corp", "u@git.corp.example.com")], answers={"git.corp.example.com": ["10.20.30.40"]})
    lab.places.place("corp")
    lab.finish()
    assert lab.places.place("corp") == SERVER
    assert lab.changed == ["corp"], "told (the tabs look again: nothing to change when it stays a server)"


def test_a_name_that_does_not_resolve_is_a_cloud_for_now_and_asked_again_later():
    lab = Lab([host("gone", "u@gone.example.com")])
    lab.places.place("gone")
    lab.finish()
    assert lab.places.place("gone") == CLOUD
    assert lab.jobs == [], "not asked again at once"
    lab.clock[0] += HP.RETRY_SECONDS + 1
    assert lab.places.place("gone") == CLOUD, "the old answer until the new one is there"
    assert len(lab.jobs) == 1
    lab.answers["gone.example.com"] = ["192.168.0.4"]
    lab.finish()
    assert lab.places.place("gone") == SERVER and lab.changed[-1] == "gone"


def test_a_good_answer_is_kept_for_a_while_then_asked_again():
    lab = Lab([host("build", "u@build.example.com")], answers={"build.example.com": ["93.184.216.34"]})
    lab.places.place("build")
    lab.finish()
    lab.clock[0] += HP.KEEP_SECONDS - 5
    lab.places.place("build")
    assert lab.jobs == []
    lab.clock[0] += 10
    assert lab.places.place("build") == CLOUD and len(lab.jobs) == 1


def test_an_ssh_config_alias_is_judged_by_the_host_name_ssh_connects_to():
    """Review 2026-12-17 (L2): hosts are reached with ssh, which reads ~/.ssh/config - an alias like lab.box
    (HostName 192.168.1.20) went to the resolver, got NXDOMAIN, showed a cloud and was asked about every RETRY_SECONDS.
    The look-up asks `ssh -G` first (in the same thread) and judges the HostName it names."""
    lab = Lab([host("lab", "u@lab.box"), host("vps", "u@vps.alias"), host("nas", "u@nas.alias"),
               host("plain", "u@build.example.com")],
              aliases={"lab.box": "192.168.1.20", "vps.alias": "edge.example.net", "nas.alias": "nas.lan"},
              answers={"edge.example.net": ["93.184.216.34"], "build.example.com": ["10.1.2.3"]})
    assert [lab.places.place(n) for n in ("lab", "vps", "nas", "plain")] == [SERVER] * 4, "until known"
    lab.finish()
    assert lab.asked_ssh == ["lab.box", "vps.alias", "nas.alias", "build.example.com"]
    assert [lab.places.place(n) for n in ("lab", "vps", "nas", "plain")] == [SERVER, CLOUD, SERVER, SERVER]
    assert lab.lookups == ["edge.example.net", "build.example.com"], "an address or a local name: no resolver"
    lab.clock[0] += HP.RETRY_SECONDS + 1
    lab.places.place("lab")
    assert lab.jobs == [], "a good answer: not asked again every RETRY_SECONDS"


def test_ssh_that_cannot_say_leaves_the_name_to_the_resolver():
    lab = Lab([host("b", "u@build.example.com")], answers={"build.example.com": ["10.1.2.3"]})
    lab.places.hostname = lambda name: (_ for _ in ()).throw(OSError("no ssh"))
    lab.places.place("b")
    lab.finish()
    assert lab.places.place("b") == SERVER and lab.lookups == ["build.example.com"]


def test_the_host_name_ssh_connects_to_is_read_from_ssh_g(monkeypatch):
    import subprocess
    seen = []

    def run(argv, **kwargs):
        seen.append(argv)
        assert kwargs.get("timeout") and kwargs.get("stdin") == subprocess.DEVNULL
        return subprocess.CompletedProcess(argv, 0, "user u\nhostname 192.168.1.20\nport 2222\n", "")
    monkeypatch.setattr(HP.subprocess, "run", run)
    assert HP.ssh_hostname("lab.box") == "192.168.1.20"
    assert seen == [["ssh", "-G", "--", "lab.box"]]
    monkeypatch.setattr(HP.subprocess, "run", lambda argv, **kwargs: subprocess.CompletedProcess(argv, 255, "", "bad"))
    assert HP.ssh_hostname("lab.box") is None
    for bad in ("-oProxyCommand=x", "", "a b"):
        assert HP.ssh_hostname(bad) is None, bad


def test_a_choice_beats_the_address_and_never_asks_a_resolver():
    lab = Lab([host("nas", "u@192.168.1.5"), host("vps", "u@203.0.113.9"), host("named", "u@x.example.com")],
              settings={"host_places": {"nas": "cloud", "vps": "server", "named": "cloud"}})
    assert [lab.places.place(n) for n in ("nas", "vps", "named")] == [CLOUD, SERVER, CLOUD]
    assert lab.jobs == []


def test_a_change_of_the_choice_is_seen_at_the_next_look():
    lab = Lab([host("nas", "u@192.168.1.5")])
    assert lab.places.place("nas") == SERVER
    lab.settings = {"host_places": {"nas": "cloud"}}
    assert lab.places.place("nas") == CLOUD
    lab.settings = {"host_places": {"nas": "auto"}}
    assert lab.places.place("nas") == SERVER


def test_a_host_not_in_the_list_is_judged_by_its_own_name():
    """A tab of a host removed meanwhile (or named by the tab only)."""
    lab = Lab([])
    assert lab.places.place("ct101") == SERVER, "a bare hostname"
    assert lab.places.place("pi.local") == SERVER
    assert lab.places.place("10.1.1.1") == SERVER
    assert lab.places.place("8.8.8.8") == CLOUD
    assert lab.places.place(None) == SERVER


def test_a_list_that_cannot_be_read_is_no_reason_to_fail():
    def broken():
        raise OSError("hosts.json: unreadable")
    places = HP.Places(broken, lambda: {}, run=lambda *a: None)
    assert places.place("ct1") == SERVER


def test_a_broken_settings_reader_is_no_reason_to_fail():
    def broken():
        raise ValueError("damaged")
    places = HP.Places(lambda: [host("vps", "u@8.8.8.8")], broken, run=lambda *a: None)
    assert places.place("vps") == CLOUD


def test_places_without_a_runner_never_resolves():
    places = HP.Places(lambda: [host("b", "u@build.example.com")], lambda: {}, resolve=lambda n: pytest.fail("no"))
    assert places.place("b") == SERVER


def test_a_lookup_that_fails_in_its_thread_is_a_cloud_and_never_raises_on_the_gui():
    lab = Lab([host("b", "u@b.example.com")])
    lab.places.place("b")
    function, name, done = lab.jobs.pop()
    done(None, TimeoutError("took too long"))
    assert lab.places.place("b") == CLOUD


# -- never on the GUI thread --

def test_a_real_lookup_runs_in_a_thread_of_its_own(qapp, wait, monkeypatch):
    """The real runner (widgets.background) and the real resolver (socket.getaddrinfo, stood in for): the call that
    resolves is made on another thread than the GUI's, and place() returns at once, a server."""
    import socket

    from sandbox_ai_app import widgets
    seen = []

    def getaddrinfo(host, port, *args, **kwargs):
        seen.append((host, threading.current_thread() is threading.main_thread()))
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0))]
    monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)
    import subprocess

    def ssh_g(argv, **kwargs):  # (ssh -G: in the same thread, before the resolver)
        seen.append((argv[-1], threading.current_thread() is threading.main_thread()))
        return subprocess.CompletedProcess(argv, 0, "hostname build.example.com\n", "")
    monkeypatch.setattr(HP.subprocess, "run", ssh_g)
    told = []
    places = HP.Places(lambda: [host("b", "u@build.example.com")], lambda: {},
                       run=lambda function, name, done: widgets.background(function, name, done=done, timeout=10,
                                                                         what="a test's lookup"),
                       changed=told.append)
    assert places.place("b") == SERVER
    assert wait(lambda: told, 10), "the answer never came"
    assert seen == [("build.example.com", False)] * 2, "ssh -G and the resolver off the GUI thread"
    assert places.place("b") == CLOUD


def test_the_classifier_itself_never_touches_the_network(monkeypatch):
    import socket

    def refuse(*args, **kwargs):
        raise AssertionError("a lookup")
    monkeypatch.setattr(socket, "getaddrinfo", refuse)
    monkeypatch.setattr(socket, "gethostbyname", refuse)
    for address in ("example.com", "10.0.0.1", "nas.lan", "buildhost", "2606:4700::1111"):
        HP.classify(address)
    HP.Places(lambda: [host("x", "u@example.com")], lambda: {}).place("x")


def test_listeners_hear_of_a_changed_choice():
    heard = []

    def listener():
        heard.append(1)
    HP.listen(listener)
    HP.notify()
    HP.notify()
    assert heard == [1, 1]
    del listener
    import gc
    gc.collect()
    HP.notify()  # (held weakly: a page that is gone is no reason to fail)
    assert heard == [1, 1]
