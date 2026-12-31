#!/usr/bin/env python3
"""The sandbox's own browser (--browser [chromium|firefox|torbrowser]): a container of sandbox-ai's browser image in
the sandbox's Podman pod, beside the agent, with its own display that only you see - or that the agent drives.

  --browser [KIND]                   chromium (the default when no KIND is given), firefox, or torbrowser (Tor
                                     Browser, only with a Tor profile as --vpn: see "Tor Browser" below)
  --browser-control human|agent|both who drives it (default human): human - you, in the desktop app's viewer; agent -
                                     the agent, on 127.0.0.1:9222 in the pod (Chromium: the Chrome DevTools Protocol;
                                     Firefox and Tor Browser: WebDriver BiDi, with the MCP server sandbox-browser);
                                     both - the two
  --browser-profile fresh|session|DIR  its profile: fresh (default) - a new, empty one at every start, gone with the
                                     run; session - kept with the session like its HOME (but never in it: the agent's
                                     HOME does not hold your browser's logins); DIR - a folder of yours (absolute)
  --browser-tor-security standard|safer|safest  Tor Browser's security level (default safer), set at each start

Where it runs: its own container (POD-service-browser) of localhost/sandbox-ai-browser (sandbox-ai build browser:
Debian's chromium and firefox-esr, Xvfb, x11vnc, NSS's certutil; its Debian base pinned by digest when it is built),
started like a service (services.py: created, initialised, proven to be in the pod's user namespace and - with
--vpn - behind the VPN's kill switch, only then started, after the supervisor's firewall and proxy are up). It shares
the pod's network namespace, so it has the agent's exit and nothing more: the firewall and the allow-list, the kill
switch (sandbox-ai net cut), the VPN or Tor, the connection proxy with its TLS inspection (the run's CA goes into the
browser's trust store: Chromium's NSS database, Firefox's policies), the approvals for unknown hosts and the logs.
What you type in it - passwords too - passes that proxy like the agent's own traffic (logged with credentials
redacted, checked by the privacy rules).

Nothing of its own on the network: at every start its runtime (browser_runtime.py) sets Chromium's DNS over HTTPS
off (Local State) beside its flags (no QUIC, background networking, component updates, pings, crash reports, network
time), Chromium's policies (CHROMIUM_POLICIES: sync, sign-in, variations, network time, the password leak check, no
extension installed) are mounted from the session folder beside the image's own, and the runtime writes Firefox's
user.js (no DNS over HTTPS, HTTP/3, prefetching, Safe Browsing lists, telemetry, push service, region or plugin
downloads, extension installs and updates, breach alerts). Behind Tor (config "tor") WebRTC gathers no address (the pod's - with pasta this
host's own - would reach a site's JavaScript) and Firefox looks .onion names up, which it refuses otherwise.

Its display: Xvfb without TCP and without the abstract socket (the agent shares the pod's network namespace and
would reach an abstract X socket); the abstract name itself is held by its runtime from before Xvfb starts, bound and
never listening, so that the agent cannot listen there for the browser's and x11vnc's connections (X clients try it
first) - taken already, the display is not started, said in display.json and by `browser status`
(runtime.hold_display_name, review 2026-11-28); and x11vnc on a Unix socket only (runtime.start_gui, as --gui-vnc
DIR), in a folder beside the run's directory that only you can open (RUN.browser-vnc/vnc.sock; no TCP port anywhere). The
desktop app's Browser button shows it. With control human the agent reaches nothing of it: no DevTools port, no X
socket, no VNC socket. With agent or both, the browser's control listens on 127.0.0.1:9222 of the pod - Chromium's
DevTools, or Firefox's and Tor Browser's own WebDriver BiDi (their Remote Agent: --remote-debugging-port, nothing
installed beside them) -: whatever runs in the pod reaches it (the agent, your services) - and in both whatever you
sign in to there, the agent can use. That port is all the agent reaches of it: the display and the VNC socket stay
out of its reach as with control human (review 2026-11-28), and Firefox's Remote Agent gives no privileged ("chrome")
access without --remote-allow-system-access, which is never passed - only pages, never the browser's own code, its
files or its container (Firefox 138 and later; checked with Tor Browser 16.0.1, 2026-11-29). A page cannot reach the
port either: the Remote Agent refuses a WebSocket with an Origin and a Host other than the loopback's. For Firefox and
Tor Browser every harness gets the MCP server sandbox-browser (browser_mcp.py, a copy in the run's session folder:
/sandbox/session/browser_mcp.py), the tools the Playwright server offers for Chromium (browser_navigate,
browser_snapshot, browser_click, browser_type, ...): MCP_SERVER. While the agent drives it, navigator.webdriver is true
in its pages - sites can tell.

Its runtime runs as the pod's root (your user on the host, as the agent's processes; no new privileges, a read-only
root, /tmp a tmpfs), so that a folder of yours (its profile, the VNC socket's) stays yours. Chromium and Firefox with
a fresh profile run as a user of their own (BROWSER_UID, without capabilities; the runtime holds OWN_USER_CAPS for
that alone): the supervisor sees their sockets, never their processes, and names them "the session's browser" by that
user (review D2). A kept profile and Tor Browser run as the pod's root without capabilities (setpriv: the runtime's
DROP_ALL), and so does a browser whose own user cannot be had after all - said in its display's state (DISPLAY_STATE
"root": the app's view, `sandbox-ai browser status`), and its runtime then drops its own. Chromium's own sandbox
does not run (--no-sandbox): the container is the boundary. SysV shared memory - the pod's IPC namespace is
shared with the agent - is not used: Xvfb has no MIT-SHM, x11vnc runs with -noshm, Chromium keeps its shared memory
in /tmp (--disable-dev-shm-usage). The pod's /dev/shm is the agent's too: the browser's container has one of its own
(a tmpfs, SHM_OPTIONS), where Firefox - which has no such switch - keeps the POSIX shared memory it makes there.

Linux: the app reaches the socket directly. macOS (podman machine): the socket lives in the machine's VM - its file
shows in the shared folder, but a Unix socket does not cross the share (a connect from macOS is refused). So the host
serves a socket of its own there, beside the run's directory (RUN.browser-view/vnc.sock, in a folder only you can
open; view_socket, run.json's "vnc"), and carries each connection to the socket in the browser's container through
`podman exec` (serve_view: one small process of yours per run, started with the browser, gone with its display's
folder; VIEW_CLIENT is all that runs in the container for it). The app connects to it as on Linux, also over its
`ssh -N -L` for a Mac that is another host. Bubblewrap has no pod and no container engine: --browser needs the Podman
backend.

Tor Browser (--browser torbrowser): the Tor Project's own build (localhost/sandbox-ai-torbrowser, `sandbox-ai build
torbrowser`: its version, SHA-256 and signing key pinned in torbrowser_fetch.py, its own tor removed), only with a Tor
profile as --vpn - without Tor it would either fail or start a tor of its own through the firewall, and a tor of its
own is never allowed. It uses the Tor container's SocksPort for it alone, 127.0.0.1:TOR_BROWSER_SOCKS_PORT (the Tor
container opens it for this start, vpn_runtime.tor_config; Tor Browser's own launcher is off: TOR_PROVIDER=none,
TOR_SKIP_LAUNCH=1). Its container runs as the pod's root with the group TOR_BROWSER_GID, and the agent's firewall lets
only that group reach that port and nothing else of that group leave (vpn.tor_browser_rules): the agent cannot reach
the port, and Tor Browser reaches nothing but it. Its connections pass the connection proxy by on purpose: TLS
inspection would change its TLS fingerprint and break what makes Tor Browser users look alike. So they are not
inspected, not logged one by one (the connection log says once: "Tor Browser, not inspected"), the privacy check of
uploads does not see them, and approvals and canaries do not apply. The kill switch (sandbox-ai net cut) still stops
it (runtime.cut_mode_rules: its port is "remote"). Control is yours by default; with agent or both the agent drives it
through its WebDriver BiDi as Firefox - your choice, said before it runs and never refused (the user's rule), with what
it means: what the agent sends through it is not inspected either, it can change Tor Browser's settings (the security
level in its preferences page; each start sets it again), and sites can tell a driven Tor Browser from others
(navigator.webdriver), which weakens what makes its users look alike. Its group answers the agent on that port and
nothing more (vpn.tor_browser_rules: replies only). Its profile is fresh by default; a kept one (session, DIR) is said
to link runs. No CA of the run goes into it. Its settings stay Tor Browser's own but the SocksPort, the security level and its policies
(no updater, no telemetry, no extension updates).

Standard library only.
"""
import contextlib
import json
import os
from pathlib import Path
import posixpath
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import urllib.parse

HERE = Path(__file__).resolve().parent
KINDS = ("chromium", "firefox", "torbrowser")
CONTROLS = ("human", "agent", "both")
DEFAULT_KIND = "chromium"
IMAGE = "localhost/sandbox-ai-browser:latest"
ROLE = "browser"  # the image's label sandbox-ai.role (build_image.sh)
BUILD = "sandbox-ai build browser"
TORBROWSER = "torbrowser"
TORBROWSER_IMAGE = "localhost/sandbox-ai-torbrowser:latest"  # Containerfile.torbrowser
IMAGES = {"chromium": (IMAGE, ROLE, BUILD), "firefox": (IMAGE, ROLE, BUILD),
          TORBROWSER: (TORBROWSER_IMAGE, "torbrowser", "sandbox-ai build torbrowser")}
# Tor Browser's SocksPort in the pod (the Tor container's, for it alone: vpn_runtime.TOR_BROWSER_SOCKS_PORT, Tor
# Browser's own default) and the group its container runs as, which alone may reach it (vpn_runtime.TOR_BROWSER_GID).
TOR_BROWSER_SOCKS_PORT = 9150
TOR_BROWSER_GID = 951
TOR_BROWSER_USER = f"0:{TOR_BROWSER_GID}"
SECURITY_LEVELS = ("standard", "safer", "safest")
DEFAULT_SECURITY = "safer"
NAME = "browser"  # the container: POD-service-browser (services.container_name)
USER = "0:0"
# The user Chromium and Firefox run as with a fresh profile (own_user; runtime.BROWSER_UID, browser_runtime.BROWSER_UID):
# their container shares only the pod's network with the agent, so the supervisor sees their sockets in /proc/net but
# never their processes - by this owner it names them "the session's browser" (review D2: they were "a process not
# identified", said to have ended). Its runtime stays the pod's root (the VNC folder, and a kept profile, are yours on
# the host) and becomes this user for the browser alone: OWN_USER_CAPS (setuid, setgid; kill to stop it; setpcap for
# setpriv --bounding-set=-all of the display's processes, as the supervisor's). No other process of the pod may be it
# (services.reserved_uids, nested_reserved_ids).
BROWSER_UID = 953
OWN_USER_CAPS = ("SETUID", "SETGID", "SETPCAP", "KILL")
CDP_PORT = 9222  # the browser's control port in the pod: Chromium's DevTools, Firefox's and Tor Browser's BiDi
CDP_URL = f"http://127.0.0.1:{CDP_PORT}"
BIDI_URL = f"ws://127.0.0.1:{CDP_PORT}/session"  # Firefox's and Tor Browser's WebDriver BiDi (their Remote Agent)
# The agent's MCP server for Firefox and Tor Browser (browser_mcp.py), in the run's session folder, which the agent's
# harness starts as a stdio server under this name (agent_sandbox.stdio_mcp_names).
MCP_SERVER = "sandbox-browser"
MCP_FILE = "browser_mcp.py"
MCP_PATH = "/sandbox/session/" + MCP_FILE
BIDI_KINDS = ("firefox", "torbrowser")
SCREEN = "1280x800x24"
# The largest and the smallest display the human may ask for while it runs (sandbox-ai browser size, the app's Display
# size): its Xvfb is started at MAX_SCREEN - Xvfb's RandR changes the screen's size only within the size it was started
# with (xorg-server's hw/vfb, RandR 1.2) - and set to SCREEN at once (x11_size.py). What the largest costs: Xvfb holds
# 2560 x 1600 x 4 bytes = 16 MiB for its screen from the start (at 1280x800 it held 4 MiB), x11vnc a copy of the size
# shown, the browser buffers of its own for a window that size - a few times that; the container's limits stay.
MAX_SCREEN, MIN_SCREEN = (2560, 1600), (640, 480)
SIZES = ((1024, 768), (1280, 800), (1366, 768), (1600, 1000), (1920, 1080), (2560, 1440))  # offered by the app's Display size menu
# In the VNC folder (only you and the browser's container reach it, never the agent): a size the launcher or the app
# asks for (request_size), and the display's size now, written by its runtime (browser_runtime.DISPLAY_STATE).
SIZE_REQUEST = "size.req"
DISPLAY_STATE = "display.json"
SIZE = re.compile(r"([1-9][0-9]{2,3})x([1-9][0-9]{2,3})")
DISPLAY = ":42"  # not the agent's (:99): the pod shares its network namespace, so the displays must differ
MOUNT = "/sandbox-browser"  # in its container: the runtime, its configuration, the CA, the VNC folder, the profile
CONFIG_FILE = "browser.json"  # in the run's session folder, mounted at MOUNT/config.json
CA_FILE = "browser-ca.pem"  # written by the supervisor into the run's directory (runtime.share_browser_ca)
# Chromium's policies: nothing of its own on the network (updates, studies, metrics, sync, sign-in, network time, the
# password leak check, variations, extensions - each call would be an approval question, and behind Tor a link between
# visits), no password manager (the agent may drive it). The image carries them (Containerfile.browser, the same JSON);
# they are also written into the run's session folder at every start and mounted as a file of their own in Chromium's
# managed policy folder (create_command), so an image built before a policy was added gets it too. No extension may be
# installed (ExtensionInstallBlocklist "*"): the session's browser has no option for extensions, and each would update
# itself from Google's servers.
CHROMIUM_POLICIES = {
    "MetricsReportingEnabled": False, "SyncDisabled": True, "BrowserSignin": 0, "PasswordManagerEnabled": False,
    "SafeBrowsingProtectionLevel": 0, "ComponentUpdatesEnabled": False, "BackgroundModeEnabled": False,
    "DefaultBrowserSettingEnabled": False, "PromotionalTabsEnabled": False, "SpellCheckServiceEnabled": False,
    "SearchSuggestEnabled": False, "NetworkPredictionOptions": 2, "TranslateEnabled": False,
    "UrlKeyedAnonymizedDataCollectionEnabled": False, "DnsOverHttpsMode": "off", "QuicAllowed": False,
    "BrowserNetworkTimeQueriesEnabled": False, "PasswordLeakDetectionEnabled": False, "ChromeVariations": 2,
    "ExtensionInstallBlocklist": ["*"]}
POLICY_FILE = "browser-policies.json"  # in the run's session folder (create_command), mounted read-only at POLICY_MOUNT
POLICY_MOUNT = "/etc/chromium/policies/managed/sandbox-ai-session.json"
CA_LIMIT = 64 << 10
VNC_SOCKET = "vnc.sock"
# A URL the launcher hands to the browser (request_open), in the VNC folder: only you and the browser's container
# reach it, never the agent. browser_runtime.py opens it (OPEN_REQUEST there).
OPEN_REQUEST = "open.url"
OPEN_URL = re.compile(r"https?://[!-~]{1,4000}")
LIMITS = {"memory": "2g", "cpus": "2", "pids": 1024}
SHM_OPTIONS = "rw,nosuid,nodev,noexec,size=512m,mode=1777"  # the browser's own /dev/shm (create_command)
READY_TIMEOUT = 90  # agent and both: the agent starts once the DevTools port answers
TOR_NOTE = ("behind Tor this is {name}, not Tor Browser: sites can fingerprint it and link its visits to each other "
            "(and to you, if you sign in); use Tor Browser for anonymity")
# What tells the kinds apart, in the question "which browser opens now?" (browser_live.offers; the app and the web say
# the same): who can drive it, what sites see.
KIND_LINES = {"chromium": "you, or the agent too (DevTools); sites see an ordinary Chromium",
              "firefox": "you, or the agent too (WebDriver BiDi); sites see an ordinary Firefox",
              "torbrowser": "you, or the agent too, only behind Tor; every user looks alike to sites (less so while "
                            "the agent drives it); not inspected by the proxy"}
KIND_LINES_TOR = {"chromium": "you, or the agent too; behind Tor sites see a Tor exit but can fingerprint it",
                  "firefox": "you, or the agent too; behind Tor sites see a Tor exit but can fingerprint it",
                  "torbrowser": KIND_LINES["torbrowser"]}


def preset(options, chosen=None):
    """{"kind", "control", "from"} of the browser a session predefines, or None: its own options' --browser [KIND]
    ("start": the start's, the Board's Browser part's; --browser alone is Chromium, its documented default), else the
    kind chosen at an earlier `browser start` of this session (CHOSEN: session.json "browser_chosen", "chosen"). None:
    the app, the web and a terminal ask which browser opens now."""
    words = [str(word) for word in options or [] if isinstance(word, str)]

    def value(names):
        for index, token in enumerate(words):
            head, equal, tail = token.partition("=")
            if head in names:
                if equal:
                    return tail
                if index + 1 < len(words) and not words[index + 1].startswith("-"):
                    return words[index + 1]
                return ""
        return None
    kind = value(("--browser", "-bw"))
    if kind is not None:
        control = value(("--browser-control", "-bc"))
        return {"kind": kind if kind in KINDS else DEFAULT_KIND,
                "control": control if control in CONTROLS else "human", "from": "start"}
    if isinstance(chosen, dict) and chosen.get("kind") in KINDS:
        return {"kind": chosen["kind"], "control": chosen.get("control") if chosen.get("control") in CONTROLS
                else "human", "from": "chosen"}
    return None
NAMES = {"chromium": "Chromium", "firefox": "Firefox ESR", TORBROWSER: "Tor Browser"}
# A request of the app (BrowserPanel's New identity), in the VNC folder as OPEN_REQUEST: Tor Browser started anew, a
# fresh profile emptied first (browser_runtime.NEW_IDENTITY).
NEW_IDENTITY = "new-identity"
TOR_BROWSER_NOTE = ("Tor Browser's connections go straight to Tor's SocksPort (127.0.0.1:{port}, its alone), past the "
                    "connection proxy: not inspected and not logged one by one (the connection log says once: Tor "
                    "Browser, not inspected), the privacy check does not see what you upload there, and approvals and "
                    "canaries do not apply - neither do the allow-list, the DNS stub with its DNS blocklists, or the "
                    "secret guard: only Tor's own exit stands between it and a site. It is your "
                    "browser, not the agent's. The kill switch (sandbox-ai net cut) still stops it")


def control_of(a):
    return getattr(a, "browser_control", None) or "human"


def is_tor_browser(a):
    return getattr(a, "browser", None) == TORBROWSER


def security_of(a):
    """Tor Browser's security level of A (--browser-tor-security, default DEFAULT_SECURITY)."""
    return getattr(a, "browser_tor_security", None) or DEFAULT_SECURITY


def tor_browser_version():
    """The pinned Tor Browser's version (torbrowser_fetch.VERSION)."""
    return _module("torbrowser_fetch").VERSION


def parse_profile(value):
    """(kind, path): ("fresh", None), ("session", None) or ("dir", absolute Path) of --browser-profile VALUE (None:
    fresh). ValueError for anything else."""
    if value in (None, "", "fresh"):
        return "fresh", None
    if value == "session":
        return "session", None
    text = str(value)
    if any(c in text for c in (",", "\n", "\r", "\0")) or not (text.startswith("/") or text.startswith("~")):
        raise ValueError(f"--browser-profile is fresh, session or an absolute folder (no commas): {text!r}")
    return "dir", Path(os.path.normpath(Path(text).expanduser().absolute()))


def agent_drives(a):
    return control_of(a) in ("agent", "both")


def browser_mcp(a):
    """Whether the agent's harness gets the MCP server sandbox-browser: Firefox or Tor Browser that the agent drives
    (Chromium's is the Playwright server's, through its DevTools)."""
    return bool(getattr(a, "browser_container", None)) and getattr(a, "browser", None) in BIDI_KINDS and \
        agent_drives(a)


def human_sees(a):
    return control_of(a) in ("human", "both")


def session_key(a):
    """The kept start whose folder keeps a session profile: a foreground kept start's key, a session's id (its
    supervisor runs with --start-id and its HOME as --state-dir); None for a start that keeps nothing."""
    key = getattr(a, "start_key", None)
    if key:
        return key
    if getattr(a, "tmux_socket_dir", None) and getattr(a, "state_dir", None) and getattr(a, "start_id", None):
        return a.start_id
    return None


def keeps_profile(a):
    """Whether this start can keep a profile with its session: it keeps a HOME of sandbox-ai's (a session, a kept
    start), not one of yours (--state-dir) nor none."""
    if getattr(a, "tmux_socket_dir", None):
        return bool(getattr(a, "state_dir", None))
    return bool(getattr(a, "keep_home", False)) or bool(getattr(a, "start_key", None))


def session_profile(a, sessions=None):
    """The folder of a session profile (the session's folder/browser/KIND, beside its HOME, never in it), or None
    while it is not known yet (a dry run, a session not begun)."""
    key = session_key(a)
    if not key:
        return None
    if sessions is None:
        sessions = launcher().load_sessions_module()
    return sessions.session_dir(key) / "browser" / a.browser


_launcher = None
_launcher_source = None  # starts.py's launcher() when it loaded this module (a listing reads preset(), loads none)


def launcher():
    global _launcher
    if _launcher is None and _launcher_source is not None:
        _launcher = _launcher_source()
    if _launcher is None:
        import importlib.util
        spec = importlib.util.spec_from_file_location("agent_sandbox_for_browser", HERE / "agent_sandbox.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        _launcher = loaded
    return _launcher


def check(a, l=None):
    """--browser and its options, checked; a.browser_container gets the browser's container (a service of
    services.members), None without --browser. ValueError for whatever the launcher refuses."""
    a.browser_container = None
    if not getattr(a, "browser", None):
        for option, value in (("--browser-control", "browser_control"), ("--browser-profile", "browser_profile"),
                              ("--browser-tor-security", "browser_tor_security")):
            if getattr(a, value, None):
                raise ValueError(f"{option} sets an option of the sandbox's browser; add --browser "
                                 "[chromium|firefox|torbrowser]")
        return None
    l = l or launcher()
    if a.browser not in KINDS:
        raise ValueError(f"--browser is chromium, firefox or torbrowser: {a.browser!r}")
    control = control_of(a)
    if control not in CONTROLS:
        raise ValueError(f"--browser-control is human, agent or both: {control!r}")
    if getattr(a, "browser_tor_security", None) and not is_tor_browser(a):
        raise ValueError(f"--browser-tor-security sets Tor Browser's security level; {NAMES[a.browser]} has none "
                         "(--browser torbrowser)")
    if security_of(a) not in SECURITY_LEVELS:
        raise ValueError(f"--browser-tor-security is standard, safer or safest: {security_of(a)!r}")
    if a.backend != "podman":
        raise ValueError("--browser needs the Podman backend: the browser is a container of its own in the sandbox's "
                         "Podman pod, on the agent's network; Bubblewrap has no pod and no container engine (start "
                         "with --backend podman, or use --gui with a browser in the agent's image)")
    if a.podman_url:
        raise ValueError("--browser with --podman-url: its display's socket would be on that machine, out of this "
                         "app's reach; start it there (sandbox-ai hosts run HOST -- ...)")
    if getattr(a, "mcp_socket_dir", None) or getattr(a, "helper_of", None):
        raise ValueError("--browser is for an agent's start; an MCP server's or helper's sandbox has none")
    if a.browser in BIDI_KINDS and control != "human" and MCP_SERVER in (getattr(a, "mcp", None) or []):
        raise ValueError(f"--mcp {MCP_SERVER}: that name is the agent's MCP server of the sandbox's browser "
                         f"(--browser {a.browser} --browser-control {control}); name yours otherwise")
    if is_tor_browser(a):
        check_tor_browser(a, l, control)
    kind, path = parse_profile(getattr(a, "browser_profile", None))
    if kind == "session" and not keeps_profile(a):
        raise ValueError("--browser-profile session keeps the profile with the session, but this start keeps none (its "
                         "HOME is discarded or your own --state-dir): use fresh, or a folder of yours")
    if kind == "dir":
        if path.is_symlink() or (path.exists() and not path.is_dir()):
            raise ValueError(f"--browser-profile {path}: not a folder (or a symbolic link)")
        if path.exists() and path.stat().st_uid != os.getuid():
            raise ValueError(f"--browser-profile {path}: not your folder (its owner is another user)")
        l.check_private_dir(a, path, "--browser-profile")
        l.check_output_dir(path, "--browser-profile")
    if agent_drives(a):
        if CDP_PORT in l.host_ports(a):
            raise ValueError(f"--browser-control {control}: the DevTools port {CDP_PORT} is a port of the host here "
                             f"(--allow-host-port {CDP_PORT})")
    for service in getattr(a, "services", None) or []:
        if service["name"] == NAME:
            raise ValueError(f"--service {NAME}: that name is the sandbox's browser's (--browser); name it otherwise")
        if agent_drives(a) and CDP_PORT in service.get("ports", []):
            raise ValueError(f"--service {service['name']}: port {CDP_PORT} is the browser's DevTools port")
    image, role, _ = IMAGES[a.browser]
    a.browser_container = {
        "name": NAME, "browser": True, "kind": a.browser, "control": control, "profile": kind,
        "profile_dir": str(path) if path else None, "image": role,
        "user": TOR_BROWSER_USER if is_tor_browser(a) else USER,
        "ports": [CDP_PORT] if agent_drives(a) else [], "ready": CDP_PORT if agent_drives(a) else "none",
        "ready_timeout": READY_TIMEOUT, "env": [], "secrets": [], "data": [], "keep": False, "read_only": True,
        **LIMITS, "record": {"image": image, "id": None, "kind": "sandbox-ai"}}
    if is_tor_browser(a):
        a.browser_container["tor_browser"] = {"socks_port": TOR_BROWSER_SOCKS_PORT, "gid": TOR_BROWSER_GID,
                                              "security": security_of(a)}
    return a.browser_container


def check_tor_browser(a, l, control):
    """--browser torbrowser: only with a Tor profile as --vpn, never with Cairn's board (a page of the pod's loopback,
    which Tor Browser does not reach), its SocksPort no port of the host's. The agent's control is your choice, said
    (tor_browser_notes), never refused."""
    if not launcher_tor(a):
        error = ValueError("--browser torbrowser needs a Tor profile as --vpn (sandbox-ai vpn add NAME --tor, then "
                           "--vpn NAME): this Tor Browser never starts a tor of its own - it reaches the internet only "
                           "through the Tor container's SocksPort; without Tor it would either fail or pass the "
                           "sandbox's firewall with a tor of its own")
        error.fixes = tor_browser_ways(a, l)
        raise error
    if l.on_machine(a):  # (vpn.tor_browser_wanted: no Tor start on a Mac opens its SocksPort - as browser start says)
        error = ValueError("--browser torbrowser does not run on macOS yet: no Tor start there opens its SocksPort (Tor "
                           "Browser would reach nothing); Chromium or Firefox the "
                           "agent drives: --browser chromium --browser-control agent")
        error.fixes = other_browser_ways(a, l, "--browser torbrowser does not run on macOS yet")
        raise error
    if getattr(a, "cairn", False) or getattr(a, "cairn_container", None):
        error = ValueError("--browser torbrowser with --cairn: Cairn's board is a page of the pod's loopback, and Tor "
                           "Browser reaches nothing but Tor; leave --browser out (Cairn brings Chromium)")
        error.fixes = other_browser_ways(a, l, "--browser torbrowser does not go with --cairn", chromium=False)
        raise error
    if TOR_BROWSER_SOCKS_PORT in set(l.host_ports(a)):
        raise ValueError(f"--allow-host-port {TOR_BROWSER_SOCKS_PORT}: Tor Browser's SocksPort is there in the "
                         "sandbox (--browser torbrowser)")


def tor_browser_ways(a, l):
    """The ways on of a start A with --browser torbrowser whose --vpn is no Tor profile (fixes.py, one question): the
    start with a Tor profile that is there as its --vpn, or one made now (`vpn add tor --tor`: nothing to fill in), or
    the start without the browser - never only the two commands to type (dead-end round R11). [] where none can be
    said (a launcher without the fixes)."""
    fixes = getattr(l, "FIXES", None)
    if fixes is None:
        return []
    choice = "browser:torbrowser"
    missing = "--browser torbrowser needs a Tor profile as --vpn"
    try:
        vpn = l.load_vpn_module()
        names = vpn.list_profiles()
        tor = []
        for name in names:
            with contextlib.suppress(Exception):  # (a profile that cannot be read is no Tor profile to offer)
                if vpn.load_profile(name).get("type") == "tor":
                    tor.append(name)
    except Exception:  # noqa: BLE001 - only the offer: the refusal stands as it is without it
        return []
    change = {"add": [], "remove": ["--vpn"]}
    found = [fixes.fix("option", f"vpn-{name}", missing, f"start with the Tor profile {name} as --vpn",
                       options={**change, "add": ["--vpn", name]}, choice=choice) for name in tor]
    if not tor:
        name = next(name for name in ("tor", "tor-browser", "tor-start") if name not in names)
        found.append(fixes.fix("vpn", name, missing, f"make a Tor profile {name} and start with it as --vpn",
                               [["sandbox-ai", "vpn", "add", name, "--tor"]], duration="seconds",
                               options={**change, "add": ["--vpn", name]}, choice=choice,
                               security="the sandbox's connections go through Tor: its exits see them"))
    found.append(l.without_options_fix(a, {"--browser": None}, missing, choice))
    return found


def other_browser_ways(a, l, missing, chromium=True):
    """The ways on of a start A whose Tor Browser cannot be (MISSING, in words; fixes.py, one question): the start with
    Chromium instead (CHROMIUM), or without the browser (dead-end round R11). [] for a launcher without the fixes."""
    fixes = getattr(l, "FIXES", None)
    if fixes is None:
        return []
    choice = "browser:torbrowser"
    found = [fixes.fix("option", "browser-chromium", missing, "start with Chromium instead",
                       options={"add": ["--browser", "chromium"], "remove": ["--browser"]}, choice=choice)
             ] if chromium else []
    return [*found, l.without_options_fix(a, {"--browser": None}, missing, choice)]


def notes(a):
    """What a start with the browser says about it before it runs."""
    if not getattr(a, "browser_container", None):
        return []
    if is_tor_browser(a):
        return tor_browser_notes(a)
    name, control = NAMES[a.browser], control_of(a)
    way = (f"WebDriver BiDi at {BIDI_URL} (its MCP server {MCP_SERVER}: browser_navigate, browser_snapshot, "
           "browser_click ...)" if a.browser in BIDI_KINDS else f"the DevTools Protocol at {CDP_URL}")
    found = [{"human": f"browser: {name} in its own container beside the agent, for you only (the app's Browser "
                       "button; no control port, the agent cannot drive it)",
              "agent": f"browser: {name} in its own container beside the agent, driven by the agent through {way}; "
                       "only the agent's: the app shows no display for you of it (--browser-control both to watch "
                       "it too)",
              "both": f"browser: {name} in its own container beside the agent, for you and the agent ({way}): "
                      "whatever you sign in to there, the agent can use"}[control]]
    if a.browser in BIDI_KINDS and control != "human":
        found.append("browser: while the agent drives it, navigator.webdriver is true in its pages: sites can tell "
                     "it is driven")
    if getattr(a, "offline", False):
        found.append("browser: the run is offline (--offline): the browser reaches no network either")
    elif getattr(a, "no_proxy", False):
        found.append("browser: its connections take the agent's exit - firewall, allow-list, kill switch, VPN or Tor; "
                     "no connection proxy (--no-proxy): what it sends is neither inspected nor logged")
    else:
        found.append("browser: its connections take the agent's exit - firewall, allow-list, kill switch, VPN or Tor, "
                     "the connection proxy: what you type in it (passwords too) passes the proxy, logged with "
                     "credentials redacted only with redact_activity on")
    if launcher_tor(a):
        found.append("browser: " + TOR_NOTE.format(name=name))
    if getattr(a, "agent", None) == "openhands" and not getattr(a, "cairn_container", None):
        canvas = start_url(a)
        if canvas:
            found.append(f"browser: it starts on OpenHands' Agent Canvas ({canvas.rstrip('/')}): the app's Browser "
                         "button shows it")
    found += loopback_notes(a)
    kind, path = parse_profile(getattr(a, "browser_profile", None))
    if kind == "dir":
        found.append(f"browser: its profile (logins, cookies, history) is kept in {path}")
        found += profile_folder_notes(a)
    elif kind == "session":
        found.append("browser: its profile (logins, cookies, history) is kept with the session, outside its HOME")
    if kind != "fresh" and launcher_tor(a):
        found.append("browser: behind Tor a kept profile brings the cookies, logins, history and cache of its "
                     "earlier runs (with Tor or without, from your own address) into this one: a site links this "
                     "run's visits to them at once; use --browser-profile fresh behind Tor")
    return found


# Where 127.0.0.1 is (the user, 2026-11-28: the browser reached Cairn at 127.0.0.1:8000 and asked what that is): the
# browser shares the pod's network namespace, so its loopback is the sandbox's - never the host's, but for the ports
# released with --allow-host-port.
LOOPBACK_NOTE = ("127.0.0.1 in it is the sandbox's own loopback - what the agent, Cairn or a service serves there -, "
                 "never your machine's")
PAGES = {"cairn": "Cairn's board", "openhands": "OpenHands' Agent Canvas"}


def opens_on(a):
    """{"page": cairn|openhands, "url"} of the page of the sandbox's loopback the browser starts on, or None."""
    url = start_url(a)
    if not url:
        return None
    return {"page": "cairn" if getattr(a, "cairn_container", None) else "openhands", "url": url}


def loopback_notes(a, l=None):
    """What a start says of where 127.0.0.1 is in its browser: the page it opens on, the loopback, the host ports."""
    found = []
    opens = opens_on(a)
    if opens:
        address = opens["url"].split("//", 1)[1].rstrip("/")
        found.append(f"browser: it opens on {PAGES[opens['page']]} ({address} is this sandbox, not your machine)")
    ports = released_ports(a, l)
    found.append("browser: " + LOOPBACK_NOTE + (
        f" - except 127.0.0.1:{', '.join(str(port) for port in ports)}, your machine's (--allow-host-port)"
        if ports else ""))
    return found


def released_ports(a, l=None):
    """The ports of the host's loopback the start releases to the sandbox (--allow-host-port), [] when unknown."""
    try:
        return list((l or launcher()).host_ports(a)) if getattr(a, "allow_host_port", None) else []
    except (ValueError, AttributeError, TypeError):
        return []


TOR_BROWSER_AGENT_NOTE = (
    "browser: the agent drives Tor Browser ({control}, WebDriver BiDi at {url}, its MCP server {server}) - your "
    "choice, so it is given: what the agent sends through it speaks SOCKS5 to Tor itself, not inspected by the "
    "connection proxy either - nor do the allow-list (it reaches any site Tor does), the DNS stub and the DNS "
    "blocklists, the secret guard, the canaries, the privacy check and approvals hold for it - and is not logged one "
    "by one; it can change its settings (its preferences page: the security level - each start sets it again); and "
    "sites can tell a driven Tor Browser "
    "(navigator.webdriver), which weakens what makes Tor Browser users look alike. Keep its security level (safer or "
    "safest), and let it browse there only where that is acceptable")


def tor_browser_dns_lists(a):
    """The ids of the DNS blocklists this start enforces ([] when none or when they cannot be told): said beside the
    agent-driven Tor Browser, which they do not reach (review 2026-12-02 r4-1)."""
    try:
        plan = getattr(a, "_dns_lists_plan", None) or launcher().dns_lists_plan(a)
        return [str(item) for item in plan.get("ids") or []] if plan.get("settings") else []
    except Exception:  # (a note only: never stops the start)
        return []


def tor_browser_notes(a):
    """What a start with Tor Browser says about it before it runs."""
    control = control_of(a)
    found = [f"browser: Tor Browser {tor_browser_version()} (the Tor Project's, signature checked at its build) in its "
             "own container beside the agent, " + (
                 "for you only (the app's Browser button; the agent can neither reach nor drive it)"
                 if control == "human" else "for the agent" + (" and you" if control == "both" else "") +
                 " (the app's Browser button shows it" + (")" if control == "both" else " only with both)")),
             "browser: " + TOR_BROWSER_NOTE.format(port=TOR_BROWSER_SOCKS_PORT),
             f"browser: its security level is {security_of(a)} (--browser-tor-security standard|safer|safest), set at "
             "each start of it; the app's New identity starts it again on new circuits"]
    if control != "human":
        found.append(TOR_BROWSER_AGENT_NOTE.format(control=control, url=BIDI_URL, server=MCP_SERVER))
        lists = tor_browser_dns_lists(a)
        if lists:
            found.append("browser: the DNS blocklists of this start (" + ", ".join(lists) + ") do not hold for this "
                         "browser: the agent drives it past the DNS stub and the proxy, so a name on a list that "
                         "this Tor Browser looks up through Tor is answered all the same")
    kind, path = parse_profile(getattr(a, "browser_profile", None))
    if kind != "fresh":
        found.append("browser: Tor Browser keeps its profile " + (f"in {path}" if kind == "dir" else
                     "with the session") + ": what it writes there (bookmarks, settings; cookies, history and logins "
                     "once you turn its always-private mode off) comes into later runs, and a site can link this run's "
                     "visits to them; use --browser-profile fresh (the default)")
    return found


def launcher_tor(a):
    return (getattr(a, "vpn_profile", None) or {}).get("type") == "tor"


def launcher_quic(a):
    """The proxy's HTTP/3 gateway carries the pod's QUIC (the launcher's quic_folder); a stand-in A without a backend
    (a test's, the app's) has none."""
    return getattr(a, "backend", None) == "podman" and launcher().quic_folder(a) is not None


def vnc_dir(a, l=None):
    """The folder of the browser's VNC socket on the host: beside the run's directory (only you can open it)."""
    if getattr(a, "control_dir", None):
        return Path(a.control_dir).with_name(Path(a.control_dir).name + ".browser-vnc")
    l = l or launcher()
    return l.runs_dir() / f"{a.run_id}.browser-vnc"


# --- macOS: the display's socket is in podman machine's VM; the host serves one of its own (see the module's text) ---

VIEW_LOG = "relay.log"  # in the view's folder: what the relay had to say (a `podman exec` that did not run)
VIEW_POLL = 1.0  # seconds between two looks at the folders the relay lives with
# All that runs in the browser's container for a viewer: its standard input and output joined to the VNC socket
# (argv[1]). Ends with either side; status 3 when nothing listens there (the display is not up).
VIEW_CLIENT = r'''
import os, socket, sys, threading
link = socket.socket(socket.AF_UNIX)
try:
    link.connect(sys.argv[1])
except OSError:
    sys.exit(3)

def up():
    try:
        while True:
            data = os.read(0, 65536)
            if not data:
                break
            link.sendall(data)
    except OSError:
        pass
    os._exit(0)

threading.Thread(target=up, daemon=True).start()
try:
    while True:
        data = link.recv(65536)
        if not data:
            break
        view = memoryview(data)
        while view:
            view = view[os.write(1, view):]
except OSError:
    pass
os._exit(0)
'''


def view_dir(a, l=None):
    """macOS: the folder of the host's own socket to the browser's display, beside the run's directory (only you can
    open it); the display's folder (vnc_dir) is shared with the VM, this one is not."""
    folder = vnc_dir(a, l)
    return folder.with_name(folder.name[:-len(".browser-vnc")] + ".browser-view")


def view_socket(a, l=None):
    """The socket a viewer on this host connects to: the browser's own VNC socket, or on macOS (podman machine) the
    one the host serves for it (view_dir)."""
    l = l or launcher()
    return (view_dir(a, l) if l.on_machine(a) else vnc_dir(a, l)) / VNC_SOCKET


def view_command(a, l=None, pod=None):
    """macOS: the `podman exec` that joins one viewer to the VNC socket in the browser's container (VIEW_CLIENT, as
    the pod's root: the socket's folder is its own)."""
    l = l or launcher()
    pod = pod or l.pod_name(a, getattr(a, "run_id", None))
    return l.podman_command(a, "exec", "--interactive", "--user=0:0", f"{pod}-service-{NAME}", "python3", "-I", "-S",
                            "-c", VIEW_CLIENT, f"{MOUNT}/vnc/{VNC_SOCKET}")


def view_served(folder):
    """Something answers on the view's socket in FOLDER (a relay of this run serves it already)."""
    import socket
    back = os.open(".", os.O_RDONLY)
    try:
        os.chdir(folder)  # (by its name from its folder: a socket's path is short - 104 bytes on macOS)
        with socket.socket(socket.AF_UNIX) as probe:
            probe.settimeout(2)
            probe.connect(VNC_SOCKET)
        return True
    except OSError:
        return False
    finally:
        os.fchdir(back)
        os.close(back)


def start_view_relay(folder, watched, command, popen=subprocess.Popen):
    """macOS: the process of yours that serves FOLDER/vnc.sock (0700, made here) and carries each connection through
    COMMAND (view_command) - serve_view, in a session of its own so that it outlives the command that started the
    browser (`sandbox-ai browser start`); it ends by itself once one of the folders WATCHED is gone (the display's:
    `browser stop`, the end of the run; the run's directory). None when one serves it already."""
    folder = Path(folder)
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    folder.chmod(0o700)
    if view_served(folder):
        return None
    with open(folder / VIEW_LOG, "ab") as log:
        return popen([sys.executable, "-I", str(Path(__file__).resolve()), "--view-relay", str(folder),
                      json.dumps([str(path) for path in watched]), "--", *command], stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=log, start_new_session=True, close_fds=True)


def serve_view(folder, watched, command, popen=subprocess.Popen, poll=VIEW_POLL):
    """The relay itself (start_view_relay): listens on FOLDER/vnc.sock (0600), one COMMAND per connection with the
    connection as its standard input and output, until FOLDER or one of WATCHED is gone; then its socket and folder
    go too. 0."""
    import select
    import socket
    import threading
    folder, running = Path(folder), []
    os.chdir(folder)
    with contextlib.suppress(OSError):
        os.unlink(VNC_SOCKET)
    listener = socket.socket(socket.AF_UNIX)
    old = os.umask(0o177)
    try:
        listener.bind(VNC_SOCKET)
    finally:
        os.umask(old)
    listener.listen(4)

    def carry(connection):
        process = None
        try:
            process = popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=sys.stderr, bufsize=0)
            running.append(process)

            def up():
                try:
                    while True:
                        data = connection.recv(65536)
                        if not data:
                            break
                        process.stdin.write(data)
                except (OSError, ValueError):
                    pass
                with contextlib.suppress(OSError, ValueError):
                    process.stdin.close()
            threading.Thread(target=up, daemon=True).start()
            while True:
                data = process.stdout.read(65536)
                if not data:
                    break
                connection.sendall(data)
        except (OSError, ValueError) as exc:
            print(f"sandbox-ai browser view: {exc}", file=sys.stderr, flush=True)
        finally:
            with contextlib.suppress(OSError):
                connection.shutdown(socket.SHUT_RDWR)  # (wakes the thread that reads it: a close alone would not)
            with contextlib.suppress(OSError):
                connection.close()
            if process is not None:
                with contextlib.suppress(OSError):
                    process.kill()
                process.wait()
                if process in running:
                    running.remove(process)

    try:
        while folder.is_dir() and all(Path(path).exists() for path in watched):
            if select.select([listener], [], [], poll)[0]:
                connection, _ = listener.accept()
                threading.Thread(target=carry, args=(connection,), daemon=True).start()
    finally:
        listener.close()
        for process in list(running):
            with contextlib.suppress(OSError):
                process.kill()
        os.chdir("/")
        shutil.rmtree(folder, ignore_errors=True)
    return 0


def profile_dir(a, l=None):
    """The host folder of the profile, or None (fresh: a tmpfs in its container)."""
    kind, path = parse_profile(getattr(a, "browser_profile", None))
    if kind == "dir":
        return path
    if kind == "session":
        return session_profile(a, (l or launcher()).load_sessions_module())
    return None


def own_user(a):
    """Whether A's browser runs as BROWSER_UID: Chromium and Firefox with a fresh profile. A kept profile (session, a
    folder of yours) is written by the pod's root - its files stay yours on the host; another user's would be a
    subordinate user's there, which you could not read or remove. Tor Browser keeps its group (TOR_BROWSER_USER)."""
    kind, _ = parse_profile(getattr(a, "browser_profile", None))
    return a.browser in ("chromium", "firefox") and kind == "fresh"


def config(a):
    """MOUNT/config.json of the browser's runtime (browser_runtime.py)."""
    kind, _ = parse_profile(getattr(a, "browser_profile", None))
    found = {"kind": a.browser, "control": control_of(a), "screen": SCREEN, "display": DISPLAY,
             "screen_max": f"{MAX_SCREEN[0]}x{MAX_SCREEN[1]}x24",
             "cdp_port": CDP_PORT if agent_drives(a) else None, "profile": kind, "tor": launcher_tor(a)}
    if launcher_quic(a):  # QUIC where the proxy's HTTP/3 gateway carries it (the pod's firewall sends UDP/443 there)
        found["quic"] = True
    if is_tor_browser(a):
        found.update({"socks_port": TOR_BROWSER_SOCKS_PORT, "security": security_of(a)})
    if own_user(a):
        found["uid"] = BROWSER_UID
    # (where a file may be opened from: its workspaces' paths as mounted, mounts(); the runtime's gate, open_roots)
    found["workspaces"] = [inside for _, inside in workspace_mounts(a)]
    start = start_url(a)
    return {**found, "start_url": start} if start else found


def start_url(a):
    """The page the browser starts on (browser_runtime.START_URL): Cairn's board with --cairn, OpenHands' Agent Canvas
    for an OpenHands start whose browser you see, else None (and always for Tor Browser, which reaches no page of the
    pod's loopback)."""
    if is_tor_browser(a):
        return None
    if getattr(a, "cairn_container", None):
        return _module("cairn").browser_start(a)
    if getattr(a, "agent", None) == "openhands" and human_sees(a):
        return _module("openhands").browser_start(a)
    return None


def _module(name):
    """sandbox/NAME.py, loaded from beside this file."""
    import importlib.util
    spec = importlib.util.spec_from_file_location(f"{name}_for_browser", HERE / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def prepare_folders(a, l=None, pod=None):
    """At a real start: the VNC folder (0700, removed with the run by the caller) and the profile's folder, both
    yours alone (a folder of yours made with a plain mkdir is 0755: Firefox's databases in it, 0644, would be every
    user's to read). On macOS, for a browser you can see, the host's own socket to its display is served from now on
    (start_view_relay; POD: the run's pod when the caller knows it). Returns the VNC folder."""
    folder = vnc_dir(a, l)
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    folder.chmod(0o700)
    profile = profile_dir(a, l)
    if profile is not None:
        profile.mkdir(mode=0o700, parents=True, exist_ok=True)
        if not profile.is_symlink():  # (a link at its end: the folder it names keeps its mode - review 2026-12-02 r4-7)
            profile.chmod(0o700)
    a.browser_vnc_dir = folder
    l = l or launcher()
    if human_sees(a) and l.on_machine(a):
        start_view_relay(view_dir(a, l), [folder, *([Path(a.control_dir)] if getattr(a, "control_dir", None) else [])],
                         view_command(a, l, pod))
    return folder


def profile_folder_notes(a):
    """What a start says of the mode it gives a --browser-profile folder (prepare_folders): 0700, yours alone - but not
    through a link at its end, whose target keeps its mode. [] for another profile."""
    kind, path = parse_profile(getattr(a, "browser_profile", None))
    if kind != "dir":
        return []
    if path.is_symlink():
        return [f"browser: {path} is a link: the folder it names keeps its mode (make it 0700 yourself - its databases "
                "are readable by others otherwise)"]
    return [f"browser: its profile folder {path} is set to mode 0700 (yours alone: Firefox's databases in it would be "
            "readable by every user otherwise)"]


def forget_run_cas_on_host(a, l=None, run=subprocess.run):
    """A kept Firefox profile (session, a folder of yours) without the CA of this run, taken out here when the run has
    ended: the browser's own runtime does it on a clean exit only, and a container that was killed left the CA in the
    profile's database for later starts (review 2026-12-02 r4-7). Done with certutil where the host has it. The number
    of certificates removed; never an error of the run's end."""
    kind, _ = parse_profile(getattr(a, "browser_profile", None))
    if getattr(a, "browser", None) != "firefox" or kind not in ("session", "dir") or not shutil.which("certutil"):
        return 0
    try:
        profile = profile_dir(a, l)
        if profile is None or not (profile / "cert9.db").is_file():
            return 0
        return _module("browser_runtime").forget_run_cas({"kind": "firefox", "profile": kind}, profile, run)
    except Exception:  # noqa: BLE001 - a step of the cleanup
        return 0


def image_of(a):
    """(image, its role label, its build command) of A's browser."""
    return IMAGES.get(getattr(a, "browser", None) or "chromium", IMAGES["chromium"])


def tools_missing(l, tools):
    """The refusal for host TOOLS that are not installed, with the package fix of the launcher's fix plan
    (fixes.tools_missing: asked about with everything else the start lacks)."""
    fixes = getattr(l, "FIXES", None)
    return fixes.tools_missing(tools) if fixes else ValueError(f"Required tool missing: {tools[0]}")


def image_id(a, l=None, run=None):
    """The ID of sandbox-ai's browser image (Tor Browser's for torbrowser) in this machine's Podman, or None when it is
    not there (or is not sandbox-ai's: its label sandbox-ai.role must be browser, or torbrowser)."""
    l = l or launcher()
    run = run or subprocess.run
    image, role, _ = image_of(a)
    try:
        done = run(l.podman_command(a, "image", "inspect", "--format",
                                    '{{.Id}} {{index .Labels "sandbox-ai.role"}}', image),
                   stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
    except FileNotFoundError:
        raise tools_missing(l, ["podman"]) from None
    words = (done.stdout or "").split()
    if done.returncode != 0 or len(words) != 2 or words[1] != role or \
            not re.fullmatch(r"(?:sha256:)?[0-9a-f]{64}", words[0]):
        return None
    return words[0].removeprefix("sha256:")


def prepare(a, l=None, run=None):
    """At a real start (not a dry run): the browser's image is there; its ID is what the container is made of (a
    later change of the tag does not change this run's browser). ValueError naming the build otherwise."""
    container = getattr(a, "browser_container", None)
    if not container:
        return None
    found = image_id(a, l, run)
    if found is None:
        l = l or launcher()
        image, role, build = image_of(a)
        try:  # (there, but without sandbox-ai's label: another image holds the tag - said, not "not there")
            there = (run or subprocess.run)(l.podman_command(a, "image", "exists", image), stdin=subprocess.DEVNULL,
                                            capture_output=True, timeout=60).returncode == 0
        except (OSError, subprocess.SubprocessError):
            there = False
        if there:
            raise ValueError(f"--browser: the image {image} is not sandbox-ai's own browser image (its label "
                             f"sandbox-ai.role is not {role}: another build holds the tag); build sandbox-ai's, which "
                             f"replaces it: {build}")
        raise ValueError(f"--browser: sandbox-ai's browser image {image} is not there (nothing is pulled at a start); "
                         f"build it once: {build}")
    container["record"]["id"] = found
    return found


def read_ca(control_dir):
    """The run's CA certificate the supervisor put into its directory (runtime.share_browser_ca), checked: one PEM
    certificate of at most CA_LIMIT bytes, else None (no proxy, or nothing usable)."""
    path = Path(control_dir) / CA_FILE
    try:
        if path.is_symlink() or not path.is_file() or path.stat().st_size > CA_LIMIT:
            return None
        data = path.read_bytes()
    except OSError:
        return None
    text = data.decode("ascii", "replace")
    if text.count("-----BEGIN CERTIFICATE-----") != 1 or "-----END CERTIFICATE-----" not in text or \
            "PRIVATE KEY" in text:
        return None
    return data


HIDE_WHY = ("--hide puts an empty file over what the agent must not read, and the browser would see the real one: it "
            "gets no workspace")


def hidden(a):
    """The --hide globs of this start (its options) and of the RUN (run.json "hide": a browser added while it runs is
    judged by what the run hides, a start's options may have changed since): any of them, and the browser has no
    workspace."""
    return list(getattr(a, "hide", None) or []) + list(getattr(a, "run_hide", None) or [])


def workspace_mounts(a, l=None):
    """[(host folder, sandbox path)] of the workspaces the browser's container gets, read-only, at the paths the agent
    sees (/work, /workspaces/NAME): so that a file of them opens in it (browser_runtime.file_url_path judges what may).
    Those of the RUN when it is known (A.browser_workspaces: run.json's workspace_checks, resolved as the start mounted
    them), else the start's (workspace_targets). Left out: every workspace with --hide (the browser would see what is
    hidden from the agent), a folder that is none here (a remote one not mounted) and one a Podman bind cannot carry
    (a comma or a line break in its path). Workspaces added while the run goes (workspace add) are not mounted."""
    if hidden(a):
        return []
    pairs = getattr(a, "browser_workspaces", None)
    if pairs is None:
        pairs = (l or launcher()).workspace_targets(a) if getattr(a, "workspaces", None) else []
    found = []
    for host, inside in pairs:
        real = os.path.realpath(os.path.expanduser(str(host)))
        if not os.path.isdir(real) or any(c in real + inside for c in (",", "\n", "\r")):
            continue
        if (real, inside) not in found:
            found.append((real, inside))
    return found


def workspaces_why(a, l=None):
    """Why the browser has no workspace (said where a file would open), or None: it has."""
    if hidden(a):
        return HIDE_WHY
    return None if workspace_mounts(a, l) else "there is no workspace folder on this machine to mount"


def runtime_parts():
    """The files of runtime.py's own code (runtime_NN_topic.py, beside it): runtime.py runs them in its namespace.
    Not a load of runtime.py (this module does not need it); tests/test_runtime_parts.py holds this to its PARTS."""
    return sorted(path.name for path in HERE.glob("runtime_[0-9][0-9]_*.py"))


def mounts(a, session, l=None, ca=None):
    """[(host path, container path, mode)] of the browser's container."""
    session = Path(session)
    found = [(session / "resolv.conf", "/etc/resolv.conf", "ro"), (session / "hosts", "/etc/hosts", "ro"),
             (HERE / "runtime.py", f"{MOUNT}/runtime.py", "ro"),
             *((HERE / part, f"{MOUNT}/{part}", "ro") for part in runtime_parts()),  # runtime.py runs them, beside it
             (HERE / "agent_helpers.py", f"{MOUNT}/agent_helpers.py", "ro"),  # runtime.py loads it beside itself
             (HERE / "browser_runtime.py", f"{MOUNT}/browser_runtime.py", "ro"),
             (HERE / "pid1.py", f"{MOUNT}/pid1.py", "ro"),  # its PID 1: sandbox-ai's own init, nothing of the host
             (HERE / "x11_size.py", f"{MOUNT}/x11_size.py", "ro"),  # its display's size, changed while it runs
             (session / CONFIG_FILE, f"{MOUNT}/config.json", "ro"), (vnc_dir(a, l), f"{MOUNT}/vnc", "rw")]
    if ca is not None:
        found.append((ca, f"{MOUNT}/ca.pem", "ro"))
    if a.browser == "chromium":  # (its policies, written by create_command: CHROMIUM_POLICIES)
        found.append((session / POLICY_FILE, POLICY_MOUNT, "ro"))
    profile = profile_dir(a, l)
    if profile is not None:
        found.append((profile, f"{MOUNT}/profile", "rw"))
    # The session's workspaces, read-only, where the agent has them: a file of them opens here (open_request).
    found += [(host, inside, "ro") for host, inside in workspace_mounts(a, l)]
    return found


def create_command(a, pod, service, session, l=None, limits=None):
    """(podman create command, environment) of the browser's container in POD: created only (services.launch
    proves its namespaces before it starts it). The run's CA, when the proxy made one, is copied from the run's
    directory into SESSION and mounted read-only."""
    l = l or launcher()
    services = l.load_services_module()
    limits = services.enforceable(a, l) if limits is None else limits
    ca = None
    # (never into Tor Browser: it trusts no CA of the run - its connections are not inspected)
    data = read_ca(a.control_dir) if getattr(a, "control_dir", None) and not is_tor_browser(a) else None
    if data is not None:
        ca = Path(session) / CA_FILE
        ca.write_bytes(data)
        ca.chmod(0o644)
    if a.browser == "chromium":
        policies = Path(session) / POLICY_FILE
        policies.write_text(json.dumps(CHROMIUM_POLICIES))
        policies.chmod(0o644)
    image = (service.get("record") or {}).get("id")
    if not image:
        raise ValueError(f"the browser's image was not checked ({image_of(a)[2]})")
    argv = l.podman_command(a, "create", "--pull=never", "--pod", pod, "--name", services.container_name(pod, service),
                            "--label", f"{l.RUN_LABEL}={a.run_id}", "--label", f"{services.SERVICE_LABEL}={NAME}",
                            "--user", TOR_BROWSER_USER if is_tor_browser(a) else USER, "--cap-drop=ALL",
                            *(f"--cap-add={cap}" for cap in (OWN_USER_CAPS if own_user(a) else ())),
                            "--security-opt=no-new-privileges",
                            # (no --init: that is the host's catatonit, which a host need not have - its PID 1 is
                            # sandbox-ai's own init, pid1.py, run by the image's Python: the entrypoint below)
                            "--read-only", "--log-driver=k8s-file", "--log-opt", "max-size=10mb",
                            "--image-volume=tmpfs", "--tmpfs", "/tmp:rw,nosuid,nodev,size=1g,mode=1777",
                            # A /dev/shm of its own: the pod's (its IPC namespace's) is the agent's too. Chromium keeps
                            # its shared memory in /tmp; Firefox has no such switch.
                            "--tmpfs", f"/dev/shm:{SHM_OPTIONS}",
                            "--env", "HOME=/tmp/home")
    if "memory" in limits:
        argv += ["--memory", service["memory"]]
    if "cpus" in limits:
        argv += ["--cpus", str(service["cpus"])]
    if "pids" in limits:
        argv += ["--pids-limit", str(service["pids"])]
    for source, target, mode in mounts(a, session, l, ca):
        argv += l.mount_option(source, target, mode)
    return argv + ["--entrypoint", "/usr/bin/python3", image, "-I", f"{MOUNT}/pid1.py",
                   "/usr/bin/python3", "-I", f"{MOUNT}/browser_runtime.py"], {}


def write_config(a, session):
    """The runtime's configuration in the run's session folder."""
    path = Path(session) / CONFIG_FILE
    path.write_text(json.dumps(config(a)))
    path.chmod(0o644)
    return path


def plan(a, l=None):
    """The dry run's account of the browser, or None without one."""
    if not getattr(a, "browser_container", None):
        return None
    l = l or launcher()
    kind, path = parse_profile(getattr(a, "browser_profile", None))
    profile = {"fresh": {"kind": "fresh", "where": "a tmpfs in its container: new at every start, gone with the run"},
               "session": {"kind": "session", "where": str(session_profile(a, l.load_sessions_module()))
                           if session_key(a) else "the session's folder (browser/" + a.browser + "), beside its HOME"},
               "dir": {"kind": "dir", "where": str(path)}}[kind]
    pod = l.pod_name(a, getattr(a, "run_id", None))
    vnc = vnc_dir(a, l)
    tor_browser = is_tor_browser(a)
    shown = [{"host": str(source), "container": target, "mode": mode}
             for source, target, mode in mounts(a, Path("SESSION"), l, Path("SESSION") / CA_FILE
                                                if l.proxy_enabled(a) and not tor_browser else None)]
    for entry in shown:
        if entry["host"].startswith("SESSION/"):
            entry["host"] = "the run's session folder: " + entry["host"][len("SESSION/"):]
    image, _, build = image_of(a)
    found = {"kind": a.browser, "name": NAMES[a.browser], "control": control_of(a),
            "container": f"{pod}-service-{NAME}", "image": image, "build": build,
            "user": TOR_BROWSER_USER if tor_browser else USER,
            "browser_user": BROWSER_UID if own_user(a) else None,  # (Chromium's or Firefox's own: own_user)
            "network": (f"only Tor's SocksPort 127.0.0.1:{TOR_BROWSER_SOCKS_PORT} in the pod (the firewall lets its "
                        f"group {TOR_BROWSER_GID} reach that port and nothing else; the agent cannot reach the port): "
                        "past the connection proxy, not inspected; the kill switch still holds" if tor_browser else
                        "the pod's own, which is the agent's: its firewall, allow-list, connection proxy, approvals, "
                        "kill switch and VPN or Tor"),
            "capabilities": (f"its runtime: {', '.join(c.lower() for c in OWN_USER_CAPS)} - to run the browser as its "
                             "own user; the browser and the display none (--cap-drop=ALL, no-new-privileges), also a "
                             "browser that runs as the pod's root after all (said by `sandbox-ai browser status`), "
                             "whose runtime then drops its own")
            if own_user(a) else "none (--cap-drop=ALL, no-new-privileges)", "read_only": True,
            "limits": dict(LIMITS), "mounts": shown,
            "ca": ("the run's CA (the connection proxy's), " + ("into Chromium's NSS database" if a.browser ==
                                                                 "chromium" else "through Firefox's policies"))
            if l.proxy_enabled(a) and not tor_browser else None,
            "display": {"xvfb": f"{DISPLAY} {SCREEN}, without TCP and without an abstract socket; its size can be "
                                f"changed while it runs up to {MAX_SCREEN[0]}x{MAX_SCREEN[1]} (sandbox-ai browser size,"
                                " the app's Display size)",
                        "vnc_socket": str(view_socket(a, l)), "tcp": False},
            "tcp_ports": [CDP_PORT] if agent_drives(a) else [],
            "cdp": CDP_URL if agent_drives(a) and a.browser not in BIDI_KINDS else None,
            "bidi": BIDI_URL if agent_drives(a) and a.browser in BIDI_KINDS else None,
            "mcp": MCP_SERVER if agent_drives(a) and a.browser in BIDI_KINDS else None, "profile": profile,
            "config": config(a), "settings": settings_text(a),
            "tor": TOR_NOTE.format(name=NAMES[a.browser]) if launcher_tor(a) and not tor_browser else None,
            "start_url": start_url(a)}
    if tor_browser:
        found["tor_browser"] = {"version": tor_browser_version(), "security": security_of(a),
                                "socks": f"127.0.0.1:{TOR_BROWSER_SOCKS_PORT}", "inspected": False,
                                "note": TOR_BROWSER_NOTE.format(port=TOR_BROWSER_SOCKS_PORT)}
    return found


def settings_text(a):
    """What the runtime sets in the browser at every start (browser_runtime.py), said for the plan."""
    if is_tor_browser(a):
        return [f"Tor Browser's own settings, but: its proxy is Tor's SocksPort 127.0.0.1:{TOR_BROWSER_SOCKS_PORT} "
                "(no tor of its own: TOR_PROVIDER=none, TOR_SKIP_LAUNCH=1, its launcher off), its security level "
                f"{security_of(a)}; its policies: no updater, no telemetry, no extension updates"]
    found = ["DNS: only the pod's resolv.conf and hosts - " + (
        "DNS over HTTPS off (Local State dns_over_https.mode off), " +
        ("QUIC through the proxy's HTTP/3 gateway" if launcher_quic(a) else "QUIC off") if a.browser == "chromium" else
        "DNS over HTTPS off (network.trr.mode 5), HTTP/3 off"),
             "no prefetching, Safe Browsing lists, telemetry, crash reports, updates or other calls of its own"]
    if launcher_tor(a):
        found.append("behind Tor: WebRTC gathers no address (" + (
            "--force-webrtc-ip-handling-policy=disable_non_proxied_udp" if a.browser == "chromium" else
            "media.peerconnection.enabled false") + "); .onion names resolve into Tor's virtual network and load "
            "through Tor" + (" (network.dns.blockDotOnion false)" if a.browser == "firefox" else ""))
    return found


def record(a, pod):
    """The browser in run.json: the app's Browser button finds its VNC socket there."""
    if not getattr(a, "browser_container", None):
        return None
    kind, _ = parse_profile(getattr(a, "browser_profile", None))
    mounted = workspace_mounts(a)
    found = {"kind": a.browser, "control": control_of(a), "profile": kind,
             "vnc": str(view_socket(a)) if human_sees(a) else None,
             "cdp": CDP_URL if agent_drives(a) and a.browser not in BIDI_KINDS else None,
             "bidi": BIDI_URL if agent_drives(a) and a.browser in BIDI_KINDS else None,
             "container": f"{pod}-service-{NAME}",
             "tor": launcher_tor(a),  # the app's Browser tab says that it is not Tor Browser
             # the workspaces it has mounted read-only (sandbox paths): where `browser open` and the Files page may open a
             # file from; absent in an older browser's record - which has none mounted
             "workspaces": [inside for _, inside in mounted], "workspaces_why": workspaces_why(a),
             # ... and the host folder of each, as mounted ([{"host", "sandbox"}]): a file of a folder the run has at that
             # path now opens only when it is the same folder (browser_live.open_target)
             "workspace_mounts": [{"host": host, "sandbox": inside} for host, inside in mounted],
             # where 127.0.0.1 is: the page it opens on, the host's ports released (the app's view says it)
             "opens": opens_on(a), "host_ports": released_ports(a)}
    if is_tor_browser(a):  # the app's Browser tab: not inspected, its New identity
        found.update({"inspected": False, "security": security_of(a), "socks_port": TOR_BROWSER_SOCKS_PORT})
    return found


def agent_environment(a):
    """What the agent is told of the browser (the sandbox-ai skill explains it)."""
    if not getattr(a, "browser_container", None):
        return {}
    env = {"SANDBOX_AI_BROWSER": a.browser, "SANDBOX_AI_BROWSER_CONTROL": control_of(a)}
    if agent_drives(a) and a.browser in BIDI_KINDS:
        env.update(SANDBOX_AI_BROWSER_BIDI=BIDI_URL, SANDBOX_AI_BROWSER_MCP=MCP_SERVER)
    elif agent_drives(a):
        env["SANDBOX_AI_BROWSER_CDP"] = CDP_URL
    return env


def file_gate():
    """browser_runtime.py (the container's own, in which the gate of a file URL lives), loaded from beside this file:
    the launcher checks a file request with the very function the runtime checks it with."""
    global _gate
    if _gate is None:
        _gate = _module("browser_runtime")
    return _gate


_gate = None


def request_open(folder, url, roots=None):
    """URL to the browser of the run whose VNC folder is FOLDER: written into it (OPEN_REQUEST, 0600, replaced at
    once), where its runtime takes it within a second - Chromium opens it in a new tab, Firefox is started again on
    it. ValueError for anything but an http(s) URL of printable ASCII - or, with ROOTS (the sandbox paths of the
    workspaces its browser has mounted, record()'s "workspaces"), a file:/// URL below one of them (the runtime's own
    gate, browser_runtime.file_url_path, looked at once more here; its links are resolved in the container)."""
    if isinstance(url, str) and url[:5].lower() == "file:":
        taken, why = file_gate().file_url_path(url, roots, realpath=None)
        if taken is None:
            raise ValueError(f"a file is not opened in the session browser: {why}")
        write_request(folder, OPEN_REQUEST, taken + "\n")
        return
    if not isinstance(url, str) or not OPEN_URL.fullmatch(url):
        raise ValueError("only an http(s) URL, or a file of a workspace, is opened in the session browser")
    write_request(folder, OPEN_REQUEST, url + "\n")


FILE_QUOTE_SAFE = "/-._~!$&'()*+,;=:@"  # (browser_runtime.file_url_path writes the path the same way)
OPEN_TEXT_LIMIT = 3000


def open_file_url(text, pairs, cwd=None, realpath=os.path.realpath):
    """(file:/// URL, the file's path in the sandbox) of TEXT: a file or folder of one of PAIRS ([(host folder, sandbox
    path)]: the workspaces its browser has mounted), given as a path of this machine (absolute, or relative to CWD:
    links followed - what it points to must be in a workspace) or as the path the agent sees (/work/...: its links are
    followed on the host side too, and must not lead out) or as a file:/// URL of that. ValueError (said as it is) for
    a control character, a path outside every workspace, a link out of them, a file that is not there."""
    if not isinstance(text, str) or not text.strip():
        raise ValueError("nothing to open: give an http(s) address or the path of a file in a workspace")
    if len(text) > OPEN_TEXT_LIMIT or any(ord(c) < 32 or ord(c) == 127 for c in text):
        raise ValueError("a path with a control character (or one that is too long) is not opened")
    roots = [inside for _, inside in pairs]
    suffix, from_url = "", text[:5].lower() == "file:"
    if from_url:  # (the agent's path as a URL: the gate judges it, then it is looked at as the path it names)
        taken, why = file_gate().file_url_path(text, roots, realpath=None)
        if taken is None:
            raise ValueError(f"a file is not opened: {why}")
        encoded = re.split(r"[?#]", taken[len("file://"):], maxsplit=1)[0]
        text, suffix = urllib.parse.unquote(encoded), taken[len("file://") + len(encoded):]
    hosts = [(realpath(host), inside) for host, inside in pairs]

    def below(value, folder):
        return value == folder or value.startswith(folder.rstrip("/") + "/")
    absolute = text if text.startswith("/") else os.path.join(cwd or os.getcwd(), text)
    lexical = "/" + posixpath.normpath(absolute).lstrip("/")
    found = None
    real = realpath(absolute)
    for host, inside in ([] if from_url else hosts):  # (a path of this machine: followed to where it really is, then
        if below(real, host):                          # named as the agent has it)
            found = (inside + real[len(host):]) if real != host else inside
            break
    if found is None:
        # (the agent's own path: its host side must stay in a workspace, links followed - an absolute path only: a
        # relative one is this machine's, relative to CWD, even where CWD lies below /work)
        for host, inside in hosts if from_url or text.startswith("/") else []:
            if below(lexical, inside):
                there = realpath(host + lexical[len(inside):])
                if not any(below(there, other) for other, _ in hosts):
                    raise ValueError(f"{lexical} is a link that leads out of the workspaces: it is not opened")
                found = lexical
                break
    if found is None:
        if any(below(lexical, host) for host in [*(host for host, _ in hosts), *(host for host, _ in pairs)]):
            raise ValueError(f"{text} is a link that leads out of the workspaces: it is not opened")
        raise ValueError(f"{text} is not inside a workspace of the session ({', '.join(roots)}); a web address needs "
                         "http:// or https://")
    host_side = next(host + found[len(inside):] for host, inside in hosts if below(found, inside))
    if not os.path.lexists(host_side):
        raise ValueError(f"no such file: {text}")
    return "file://" + urllib.parse.quote(found, safe=FILE_QUOTE_SAFE) + suffix, found


def write_request(folder, name, text):
    """TEXT as the file NAME in the VNC folder FOLDER, replaced at once (0600). The folder is the browser container's
    to write too: the temporary file is a new one of a name nobody can know (O_EXCL, never through a link, never a
    FIFO put there to hold the write - and the app's window - forever)."""
    folder = Path(folder)
    fd, temporary = tempfile.mkstemp(prefix=f".{name}.", dir=folder)
    try:
        with os.fdopen(fd, "w") as stream:
            stream.write(text)
        os.replace(temporary, folder / name)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(temporary)
        raise


def read_folder_file(path, limit):
    """The bytes of the regular file PATH in the VNC folder (at most LIMIT), or None: no file, a link, a FIFO or
    anything else, or larger. One descriptor that cannot wait (O_NONBLOCK) and is itself checked (fstat): the browser's
    container may swap the file between a check and the read."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError:
        return None
    try:
        found = os.fstat(fd)
        if not stat.S_ISREG(found.st_mode) or found.st_size > limit:
            return None
        data = os.read(fd, limit + 1)
    except OSError:
        return None
    finally:
        os.close(fd)
    return data if len(data) <= limit else None


def parse_size(text):
    """(width, height) of WIDTHxHEIGHT within MIN_SCREEN and MAX_SCREEN; ValueError for anything else."""
    found = SIZE.fullmatch(str(text or "").strip().lower())
    if not found:
        raise ValueError(f"a display size is WIDTHxHEIGHT, e.g. 1600x1000: {str(text)[:40]!r}")
    width, height = int(found[1]), int(found[2])
    if not (MIN_SCREEN[0] <= width <= MAX_SCREEN[0] and MIN_SCREEN[1] <= height <= MAX_SCREEN[1]):
        raise ValueError(f"the display is {MIN_SCREEN[0]}x{MIN_SCREEN[1]} at the least and {MAX_SCREEN[0]}x"
                         f"{MAX_SCREEN[1]} at the most: {width}x{height}")
    return width, height


def request_size(folder, width, height):
    """The display of the run whose VNC folder is FOLDER at WIDTH x HEIGHT: asked through the folder (SIZE_REQUEST,
    0600, replaced at once), where its runtime takes it within a second (browser_runtime.take_size_request), resizes
    the X screen and the browser's window and says the size in DISPLAY_STATE. ValueError for a size out of bounds."""
    width, height = parse_size(f"{int(width)}x{int(height)}")
    write_request(folder, SIZE_REQUEST, f"{width}x{height}\n")
    return width, height


def printable_text(text):
    """TEXT with control, escape and bidi characters escaped (\\x1b, \\u202e): the browser's container writes
    display.json's "why", and the agent can influence that container (review 2026-12-02 r4-6). Line breaks go too: it is
    one line."""
    return "".join(c if c.isprintable() else f"\\x{ord(c):02x}" if ord(c) < 256 else f"\\u{ord(c):04x}"
                   for c in str(text))


def display_state(folder):
    """What the browser's runtime says of its display (DISPLAY_STATE: {"size": [w, h], "max": [w, h], "min": [w, h],
    "resizable": bool, "why": text or None, "refused": bool, "root": text or None - why the browser runs as the pod's
    root, without capabilities, although its own user was asked for -, "ended": {"why", "count"} or None, "gone": why
    it is not started again or None}), checked; None when it says nothing (a runtime of
    an older sandbox-ai, not started yet)."""
    raw = read_folder_file(Path(folder) / DISPLAY_STATE, 4096)
    if raw is None:
        return None
    try:
        data = json.loads(raw.decode("utf-8"))
    except (ValueError, RecursionError):
        return None
    if not isinstance(data, dict):
        return None

    def pair(value):
        return [int(v) for v in value] if isinstance(value, list) and len(value) == 2 and all(
            isinstance(v, int) and not isinstance(v, bool) and 0 < v <= 8192 for v in value) else None
    size = pair(data.get("size"))
    if size is None:
        return None
    why = data.get("why")
    return {"size": size, "max": pair(data.get("max")) or list(MAX_SCREEN), "min": pair(data.get("min"))
            or list(MIN_SCREEN), "resizable": data.get("resizable") is True,
            "why": printable_text(why[:600]) if isinstance(why, str) else None,
            # (the display was not started, or ended, for WHY: the name of its X socket was another process's)
            "refused": data.get("refused") is True,
            "root": printable_text(data["root"][:600]) if isinstance(data.get("root"), str) else None,
            # (how its browser ended last and how often - it was started again -, and why it is not started again)
            "ended": ended_of(data.get("ended")),
            "gone": printable_text(data["gone"][:600]) if isinstance(data.get("gone"), str) else None}


def ended_of(value):
    """DISPLAY_STATE's "ended" ({"why": how the browser ended last, "count": how often}), checked; else None."""
    if not isinstance(value, dict) or not isinstance(value.get("why"), str) or \
            not isinstance(value.get("count"), int) or isinstance(value.get("count"), bool) or value["count"] < 1:
        return None
    return {"why": printable_text(value["why"][:200]), "count": min(value["count"], 1 << 20)}
def request_new_identity(folder):
    """Tor Browser of the run whose VNC folder is FOLDER started anew (NEW_IDENTITY, 0600): new circuits for every site,
    and a fresh profile emptied first (browser_runtime.py takes it within a second)."""
    write_request(folder, NEW_IDENTITY, "1\n")


def remove_vnc_dir(folder):
    """The display's folder FOLDER gone - and with it, on macOS, the host's own socket to it (its relay ends by
    itself once the folder is gone: serve_view)."""
    shutil.rmtree(folder, ignore_errors=True)
    folder = Path(folder)
    if folder.name.endswith(".browser-vnc"):
        shutil.rmtree(folder.with_name(folder.name[:-len(".browser-vnc")] + ".browser-view"), ignore_errors=True)


if __name__ == "__main__":  # the view's relay on macOS (start_view_relay): --view-relay FOLDER WATCHED-JSON -- COMMAND
    if len(sys.argv) > 5 and sys.argv[1] == "--view-relay" and sys.argv[4] == "--":
        sys.exit(serve_view(sys.argv[2], json.loads(sys.argv[3]), sys.argv[5:]))
    sys.exit(2)
