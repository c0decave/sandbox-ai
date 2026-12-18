"""Where another host is, for the icon of its tabs (user 2026-12-15): a SERVER (a machine of the local network) or a
CLOUD (one out on the internet) behind the drawing of a tab that runs on a host of `sandbox-ai hosts`.

Automatic, from the host's address (the SSH target of its entry): a private address (10/8, 172.16/12, 192.168/16), a
shared one (100.64/10: carriers' NAT, Tailscale), link-local (169.254/16, fe80::/10), loopback, a unique local IPv6
address (fc00::/7), a name of a local zone (.lan, .local, .home.arpa, .internal, a Tailscale ts.net name) or a bare
hostname (no dot) is a server; a public address or a public DNS name is a cloud. A name that says nothing by its
spelling is looked up - in a thread (widgets.background), never on the GUI thread, a server until the answer is there:
first what ssh makes of it (`ssh -G`: a host is reached with ssh, and an alias of ~/.ssh/config such as lab.box is its
HostName, judged by its spelling again), then the resolver, judged by classify_all; a name that does not resolve is a
cloud (asked again after RETRY_SECONDS, the answer kept KEEP_SECONDS).

A host's own choice beats it (Hosts page › Edit: Automatic, Server, Cloud; the app's settings.json "host_places":
{host: "server"|"cloud"}, a host on automatic has no entry). No Qt."""
from __future__ import annotations

import ipaddress
import re
import socket
import subprocess
import threading
import time
import weakref

SETTING = "host_places"  # settings.json: {host: "server" | "cloud"}
AUTO, SERVER, CLOUD = "auto", "server", "cloud"
NAME = "name"  # classify's answer for a name that has to be resolved
KEEP_SECONDS = 1800  # an answer of the resolver is kept this long
RETRY_SECONDS = 120  # a name that did not resolve is asked again after this long
LOOKUP_TIMEOUT = 10  # seconds a lookup may take (widgets.background)
SSH_SECONDS = 5  # `ssh -G` (it connects nowhere), at most - part of the lookup's time
SSH_NAME = re.compile(r"[a-z0-9_][a-z0-9_.-]{0,252}")  # a name given to ssh -G (never an option)

PRIVATE = tuple(ipaddress.ip_network(net) for net in (
    "0.0.0.0/8", "10.0.0.0/8", "100.64.0.0/10", "127.0.0.0/8", "169.254.0.0/16", "172.16.0.0/12", "192.168.0.0/16",
    "::1/128", "::/128", "fc00::/7", "fe80::/10"))
LOCAL_SUFFIXES = (".lan", ".local", ".home.arpa", ".internal", ".ts.net", ".localhost")


def address_of(target):
    """The host or address in an SSH TARGET (USER@HOST, ssh://USER@HOST:PORT, USER@[::1]:22, a bare name), lower case,
    without the user, the port, the brackets and a trailing dot; "" when there is none."""
    text = str(target or "").strip()
    if "://" in text:
        text = text.split("://", 1)[1]
    text = text.split("/", 1)[0].rpartition("@")[2].strip()
    if text.startswith("["):  # [v6] or [v6]:port
        text = text[1:].partition("]")[0]
    elif text.count(":") == 1:  # host:port (more than one colon: an IPv6 address)
        text = text.partition(":")[0]
    return text.strip().lower().rstrip(".")


def private(address):
    """Whether the ADDRESS (an ipaddress.ip_address) is one of a local network or of this machine."""
    mapped = getattr(address, "ipv4_mapped", None)
    if mapped is not None:
        address = mapped
    return any(address.version == net.version and address in net for net in PRIVATE)


def classify(address):
    """SERVER or CLOUD for an ADDRESS (an address or a name, address_of's form); NAME when it is a name whose spelling
    says nothing (it has to be resolved). Nothing to judge (empty): SERVER."""
    text = address_of(address)
    if not text:
        return SERVER
    try:
        found = ipaddress.ip_address(text.partition("%")[0])
    except ValueError:
        found = None
    if found is not None:
        return SERVER if private(found) else CLOUD
    if "." not in text or any(text.endswith(suffix) for suffix in LOCAL_SUFFIXES):
        return SERVER
    return NAME


def resolve(name):
    """The addresses NAME resolves to. BLOCKS (the system's resolver): in a thread only (widgets.background)."""
    return [info[4][0] for info in socket.getaddrinfo(name, None, type=socket.SOCK_STREAM)]


def classify_all(addresses):
    """What a name that resolved to ADDRESSES is. Its IPv4 addresses decide: a SERVER when every one is private, a
    CLOUD when one is public. A machine of the local network has a private IPv4 address and, where the network has
    IPv6, often a global IPv6 address beside it (SLAAC) - that one says nothing about where the machine stands, the
    private IPv4 address behind the network's NAT does; a public IPv4 address among them is a machine served on the
    internet. Only a name without IPv4 addresses is judged by its IPv6 ones: a SERVER when every one is private (unique
    local, link-local), else a CLOUD. One that resolved to none: a CLOUD."""
    found = []
    for item in addresses or ():
        try:
            found.append(ipaddress.ip_address(str(item).partition("%")[0]))
        except ValueError:
            continue
    v4 = [one for one in found if one.version == 4 or getattr(one, "ipv4_mapped", None) is not None]
    judged = v4 or found
    return SERVER if judged and all(private(one) for one in judged) else CLOUD


def ssh_hostname(name, ssh="ssh"):
    """The host name ssh connects to for NAME (`ssh -G`, which connects nowhere: an alias's HostName, else the name),
    in lower case; None where ssh cannot say. BLOCKS: in a thread only (lookup)."""
    if not isinstance(name, str) or not SSH_NAME.fullmatch(name):
        return None
    try:
        done = subprocess.run([ssh, "-G", "--", name], capture_output=True, text=True, timeout=SSH_SECONDS,
                              stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError, ValueError):
        return None
    if done.returncode != 0:
        return None
    for line in (done.stdout or "").splitlines():
        key, _, value = line.strip().partition(" ")
        if key.lower() == "hostname" and value.strip():
            return value.strip().lower()
    return None


def lookup(name, resolve=resolve, hostname=ssh_hostname):
    """SERVER or CLOUD for NAME (one classify calls NAME): the host ssh connects to (HOSTNAME: ssh -G) judged by its
    spelling, else what the resolver (RESOLVE) gives for it (classify_all). BLOCKS: in a thread only. OSError (or
    the resolver's own error) for a name that resolves to nothing."""
    real = None
    if hostname is not None:
        try:
            real = hostname(name)
        except Exception:  # noqa: BLE001 - ssh cannot say: the name itself is looked up
            real = None
    real = address_of(real) or name
    kind = classify(real)
    if kind != NAME:
        return kind
    found = resolve(real)
    if not found:
        raise OSError(f"{real}: no address")
    return classify_all(found)


def choices(settings):
    """{host: SERVER | CLOUD} of the choices made (SETTINGS: the app's settings), damaged values left out."""
    found = settings.get(SETTING) if isinstance(settings, dict) else None
    if not isinstance(found, dict):
        return {}
    return {host: value for host, value in found.items() if isinstance(host, str) and value in (SERVER, CLOUD)}


def choice(host, settings):
    """AUTO, SERVER or CLOUD: what was chosen for HOST."""
    return choices(settings).get(host, AUTO)


_listeners = []


def listen(function):
    """FUNCTION() is called when a host's choice changed (notify); held weakly (a page that is gone is dropped)."""
    _listeners.append(weakref.WeakMethod(function) if hasattr(function, "__self__") else weakref.ref(function))


def notify():
    """The choice of a host changed: whoever shows its place looks again."""
    for reference in list(_listeners):
        function = reference()
        if function is None:
            _listeners.remove(reference)
            continue
        function()


class Places:
    """Where each host is: place(HOST) is SERVER or CLOUD at once, never waiting for anything.

    ENTRIES() lists the hosts ([{"name", "ssh", ...}], hosts.entries), SETTINGS() is the app's settings (the choices);
    RUN(function, name, done) runs function(name) in a thread and calls done(result, error) on the GUI thread
    (widgets.background; without it a name is never resolved); CHANGED(host) is told when an answer arrived;
    RESOLVE (the resolver), HOSTNAME (ssh -G) and NOW are for tests."""

    def __init__(self, entries, settings, run=None, changed=None, resolve=resolve, now=time.monotonic,
                 hostname=ssh_hostname):
        self.entries, self.settings, self.run, self.changed = entries, settings, run, changed
        self.resolver, self.now, self.hostname = resolve, now, hostname
        self.answers = {}  # name: (SERVER | CLOUD, time, failed)
        self.pending = {}  # name being looked up: [the hosts that asked]
        self.lock = threading.Lock()

    def settings_now(self):
        try:
            return self.settings() or {}
        except Exception:  # noqa: BLE001 - damaged settings: no choice, never a failure of a tab's icon
            return {}

    def target_of(self, host):
        try:
            for entry in self.entries() or ():
                if isinstance(entry, dict) and entry.get("name") == host:
                    return entry.get("ssh") or host
        except Exception:  # noqa: BLE001 - no list of hosts (unreadable, none): the tab's own host name
            pass
        return host

    def place(self, host):
        """SERVER or CLOUD for HOST: its choice, else by its address (a name: as resolved, a server until it is)."""
        chosen = choice(host, self.settings_now())
        if chosen != AUTO:
            return chosen
        address = address_of(self.target_of(host))
        kind = classify(address)
        if kind != NAME:
            return kind
        found = self.answers.get(address)
        age = None if found is None else self.now() - found[1]
        if found is None or age >= (RETRY_SECONDS if found[2] else KEEP_SECONDS):
            self.ask(host, address)
        return found[0] if found is not None else SERVER

    def look_up(self, name):
        """SERVER or CLOUD for NAME (lookup, with this one's resolver and ssh): runs in the thread of RUN."""
        return lookup(name, self.resolver, self.hostname)

    def ask(self, host, address):
        if self.run is None:
            return
        with self.lock:
            if address in self.pending:  # (asked already: this host is told with the others when it is there)
                if host not in self.pending[address]:
                    self.pending[address].append(host)
                return
            self.pending[address] = [host]

        def done(result, error, address=address):
            with self.lock:
                hosts = self.pending.pop(address, [host])
            failed = error is not None or result not in (SERVER, CLOUD)
            self.answers[address] = (CLOUD if failed else result, self.now(), failed)
            if self.changed is not None:
                for one in hosts:
                    self.changed(one)
        try:
            self.run(self.look_up, address, done)
        except Exception:  # noqa: BLE001 - not asked (the application is closing): asked again at the next look
            with self.lock:
                self.pending.pop(address, None)
