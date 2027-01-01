#!/usr/bin/env python3
"""The runtime of sandbox-ai's browser container (Containerfile.browser; --browser, browser.py): mounted read-only at
/sandbox-browser at every start, like the supervisor's runtime.py beside it, so that a new sandbox-ai needs no
rebuild of the image.

It runs as the pod's root; Chromium and Firefox with a fresh profile run as a user of their own (BROWSER_UID, as_browser:
the only capabilities its container has are for that), everything else as root without capabilities (DROP_ALL: a
browser run as root too - and this runtime then drops its own, pid1.drop_capabilities). It trusts the run's CA (the connection proxy's, when there is one:
MOUNT/ca.pem) in Chromium's NSS database (Firefox takes it from the policies the image carries, which write it into
the profile's own database for good: a kept profile has every run's CA taken out again before Firefox starts and once
the run ends, forget_run_cas), starts the display
with runtime.start_gui - Xvfb without TCP and without the abstract socket, whose name runtime.hold_display_name holds
for as long as this runs (taken already, or no longer this runtime's before a browser starts: nothing of the display
is used, DISPLAY_STATE says "refused" and why, and this ends), x11vnc on MOUNT/vnc/vnc.sock only - and
then the browser, again when it is closed - x11vnc alone when it ended (the browser keeps its pages), and the display
with the browser when its Xvfb ended (that end of the browser said in DISPLAY_STATE "ended", as its own is; at most
RESTARTS times in RESTART_WINDOW seconds together). SIGTERM (the run ends) stops them all. A URL the launcher
hands over (MOUNT/vnc/OPEN_REQUEST, browser.request_open: DeepSeek Harness' web UI) is opened: Chromium's second start
hands it to the running one (a new tab), Firefox (--no-remote) is started again on it. A size asked for there
(MOUNT/vnc/SIZE_REQUEST, browser.request_size: the app's Display size, `sandbox-ai browser size`) resizes the X screen
- Xvfb is started at the largest size its configuration allows (screen_max) and set to the configured one at once:
Xvfb's RandR resizes only within that - and the browser's window to it (x11_size.py); the size now is in
MOUNT/vnc/DISPLAY_STATE, where the app's viewer reads whether it can change. Before each start of the
browser its settings are written into its profile (Chromium's Local State:
no DNS over HTTPS; Firefox's user.js: FIREFOX_PREFS), and behind Tor (config "tor") WebRTC gathers no address and
Firefox looks .onion names up.

The agent's control (config "cdp_port", --browser-control agent or both): Chromium's DevTools, or Firefox's and Tor
Browser's own Remote Agent (--remote-debugging-port: WebDriver BiDi at ws://127.0.0.1:PORT/session, nothing installed
beside them) - never with --remote-allow-system-access: pages only, never a privileged context (the browser's own code,
its files, this container). Its "recommended preferences" are off (remote.prefs.recommended): what the browser does
stays as its settings here say.

Tor Browser (config kind "torbrowser", Containerfile.torbrowser: /opt/tor-browser): started from its own folder with
its own fonts, a profile of its own (fresh: in /tmp, emptied for a new identity) and a user.js of only what is not
its default here (tor_browser_prefs: the Tor container's SocksPort, its launcher off, the security level), its
environment without a tor of its own (TOR_PROVIDER=none, TOR_SKIP_LAUNCH=1, TOR_SOCKS_HOST/TOR_SOCKS_PORT as the Tor
Project documents for a system tor). No CA of the run, no Firefox ESR preferences: what a site sees stays any Tor
Browser's. A request of the app (MOUNT/vnc/NEW_IDENTITY) starts it again.

Standard library only.
"""
import contextlib
import importlib.util
import json
import os
from pathlib import Path
import posixpath
import re
import shutil
import signal
import socket
import subprocess
import sys
import time
import urllib.parse

MOUNT = Path("/sandbox-browser")
HOME = Path("/tmp/home")
# Chromium and Firefox with a fresh profile run as a user of their own (config "uid": browser.BROWSER_UID; the
# supervisor names its sockets "the session's browser", review D2), with a HOME of that user's (its profile in it):
# this runtime, the pod's root, becomes that user in the browser's child alone (as_browser) and there prepares its HOME
# and profile - never a root process writing into a folder another user holds. It needs the capabilities the container
# was made with for it (browser.OWN_USER_CAPS: kill, setgid, setuid, setpcap - CapEff bits 5 to 8); a container
# without them (made by an older sandbox-ai), a kept profile and Tor Browser run as the pod's root, as before.
BROWSER_UID = 953
BROWSER_HOME = Path("/tmp/browser")
OWN_USER_CAPS = (1 << 5) | (1 << 6) | (1 << 7) | (1 << 8)
# What every process this runtime starts as the pod's root runs through (runtime.DROP_ALL, as Xvfb and x11vnc): no
# capability in its bounding, inheritable or ambient set, no privilege gained by execve. A root process keeps the
# container's capabilities across execve otherwise - a browser of root (a kept profile, Tor Browser, no user of its
# own to be had) would hold SETUID and could become the proxy's, the QUIC gateway's or tor's user, whose sockets the
# pod's firewall lets past (review round 2, R2 #2).
DROP_ALL = ["setpriv", "--bounding-set=-all", "--inh-caps=-all", "--ambient-caps=-all", "--no-new-privs", "--"]
RESTARTS = 20
RESTART_WINDOW = 600
# Firefox and Tor Browser: their sandbox without a user namespace of its own (seccomp stays). In the browser's container
# it made one, then its chroot (as its own user) or its uid_map (as root) was refused - every content process died at
# once, each tab "Gah. Your tab just crashed" (live on podman machine, 2026-12-21). Chromium runs --no-sandbox: the
# container is the boundary.
FIREFOX_ENVIRONMENT = {"MOZ_ASSUME_USER_NS": "0"}
OPEN_REQUEST = "open.url"  # browser.OPEN_REQUEST: in MOUNT/vnc, written by the launcher only
OPEN_URL = re.compile(r"https?://[!-~]{1,4000}")
# A file of the session's workspace (`sandbox-ai browser open`, the app's Files page): file:/// and a path of printable
# ASCII (everything else percent-encoded) - no host, no other scheme. Judged by file_url_path.
FILE_URL = re.compile(r"file://(/[!-~]{0,3990})")
# A profile kept from an earlier run (session, a folder) carries the lock of that run's browser, whose host name (the
# pod's) differs: the browser would refuse it as "in use on another computer".
# A page the start opens on (browser.config "start_url": Cairn's board, --cairn): a page of the pod's loopback only,
# waited for up to START_WAIT seconds at the first start (the part that serves it may start a moment later).
START_URL = re.compile(r"http://127\.0\.0\.1:([0-9]{1,5})/")
START_WAIT = 60
# The display's size while it runs (browser.request_size, browser.MAX_SCREEN): a request in MOUNT/vnc (written by the
# launcher or the app only), the size now in DISPLAY_STATE beside it (the app's viewer and `browser size` read it).
SIZE_REQUEST = "size.req"
DISPLAY_STATE = "display.json"
SIZE = re.compile(r"([1-9][0-9]{2,3})x([1-9][0-9]{2,3})")
MIN_SIZE = (640, 480)
LOCKS = {"chromium": ("SingletonLock", "SingletonSocket", "SingletonCookie"),
         "firefox": ("lock", ".parentlock", "parent.lock"), "torbrowser": ("lock", ".parentlock", "parent.lock")}
NEW_IDENTITY = "new-identity"  # browser.NEW_IDENTITY: in MOUNT/vnc, written by the app only
TOR_BROWSER_DIR = Path("/opt/tor-browser/Browser")
TOR_BROWSER_SOCKS_PORT = 9150  # browser.TOR_BROWSER_SOCKS_PORT
# Tor Browser's security level as its own preference says it (browser.security_level.security_slider).
SECURITY_SLIDER = {"standard": 4, "safer": 2, "safest": 1}


def load_runtime(path=None):
    """The supervisor's runtime.py (its start_gui), loaded from beside this file."""
    path = Path(path or MOUNT / "runtime.py")
    spec = importlib.util.spec_from_file_location("sandbox_browser_runtime", path)
    module = importlib.util.module_from_spec(spec)
    exec(source_code(path), module.__dict__)
    return module


def source_code(path):
    """The code of PATH compiled from its source alone: never a bytecode cache beside it (runtime.py's part_code)."""
    return compile(Path(path).read_bytes(), str(path), "exec", dont_inherit=True)


def screen_size(screen):
    width, height, _ = str(screen).split("x")
    return int(width), int(height)


def drop_own_capabilities(mount=MOUNT):
    """This runtime's own capabilities dropped (pid1.drop_capabilities of the pid1.py mounted beside it): once its
    browser runs as the pod's root it needs none - no user to take, no other user's process to stop."""
    path = Path(mount) / "pid1.py"
    spec = importlib.util.spec_from_file_location("sandbox_browser_pid1", path)
    module = importlib.util.module_from_spec(spec)
    exec(source_code(path), module.__dict__)
    module.drop_capabilities()


def load_x11(path=None):
    """x11_size.py (the display's size while it runs), loaded from beside this file; None when it is not there."""
    path = Path(path or MOUNT / "x11_size.py")
    if not path.is_file():
        return None
    spec = importlib.util.spec_from_file_location("sandbox_browser_x11_size", path)
    module = importlib.util.module_from_spec(spec)
    exec(source_code(path), module.__dict__)
    return module


def largest(cfg):
    """(width, height) of the largest display the configuration allows (screen_max), or None: not resizable."""
    try:
        width, height = screen_size(cfg.get("screen_max") or "")
    except ValueError:
        return None
    return (width, height) if MIN_SIZE[0] <= width <= 4096 and MIN_SIZE[1] <= height <= 4096 else None


def take_size_request(folder, cfg):
    """The size the launcher or the app asked for in FOLDER (SIZE_REQUEST), taken (removed): (width, height) within
    MIN_SIZE and the largest, else (None, why) - none there is (None, None)."""
    path = Path(folder) / SIZE_REQUEST
    try:
        if path.is_symlink():
            path.unlink()
            return None, "the size request was a link"
        with open(path, "rb") as stream:
            data = stream.read(64)
        path.unlink()
    except FileNotFoundError:
        return None, None
    except OSError as exc:
        return None, f"the size request could not be read ({exc.strerror or exc})"
    found = SIZE.fullmatch(data.decode("ascii", "replace").strip())
    top = largest(cfg)
    if not found or top is None:
        return None, "not a size this display takes"
    width, height = int(found[1]), int(found[2])
    if not (MIN_SIZE[0] <= width <= top[0] and MIN_SIZE[1] <= height <= top[1]):
        return None, f"{width}x{height} is outside {MIN_SIZE[0]}x{MIN_SIZE[1]} to {top[0]}x{top[1]}"
    return (width, height), None


def write_display_state(folder, size, cfg, resizable, why=None, refused=False, root=None, ended=None, gone=None):
    """The display's size now (and whether it can change, and why not) in FOLDER (DISPLAY_STATE), replaced at once.
    REFUSED: the display was not started, or ended, for WHY (the name of its X socket was another process's:
    runtime.hold_display_name) - the app's view and `sandbox-ai browser status` say it. ROOT: why the browser runs as
    the pod's root (without capabilities) although its own user was asked for - said there too. ENDED: {"why": its last
    end (ended_why), "count": how often it ended}; GONE: why it is not started again (this runtime ends) - said there
    too: a browser that ends is never a window that closes without a word (the user's report 2026-12-21)."""
    top = largest(cfg) if resizable else size
    data = {"size": list(size), "max": list(top or size), "min": list(MIN_SIZE if resizable else size),
            "resizable": bool(resizable), "why": why, **({"refused": True} if refused else {}),
            **({"root": root} if root else {}), **({"ended": ended} if ended else {}), **({"gone": gone} if gone else {})}
    temporary = Path(folder) / f".{DISPLAY_STATE}.tmp"
    try:
        if temporary.is_symlink():
            temporary.unlink()
        fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o644)
        with os.fdopen(fd, "w") as stream:
            stream.write(json.dumps(data))
        os.replace(temporary, Path(folder) / DISPLAY_STATE)
    except OSError as exc:
        print(f"sandbox-ai browser: its display's size could not be written ({exc})", file=sys.stderr)


def start_page(cfg):
    """The page the browser starts on: the configuration's start_url when it is one of START_URL, else about:blank."""
    url = cfg.get("start_url")
    return url if isinstance(url, str) and START_URL.fullmatch(url) else "about:blank"


def wait_for_start(cfg, sleep=time.sleep, clock=time.monotonic, wait=START_WAIT):
    """Until the start page's port accepts (at most WAIT seconds); True when it does."""
    found = START_URL.fullmatch(start_page(cfg))
    if not found:
        return False
    deadline = clock() + wait
    while True:
        try:
            with socket.create_connection(("127.0.0.1", int(found[1])), timeout=1):
                return True
        except OSError:
            if clock() > deadline:
                return False
            sleep(0.5)


# Chromium's own services that call Google (or a server of their own) beyond what --disable-background-networking
# stops: one --disable-features (a second one would replace the first).
CHROMIUM_FEATURES_OFF = ("OptimizationHints", "MediaRouter", "Translate", "AutofillServerCommunication",
                         "CertificateTransparencyComponentUpdater", "InterestFeedContentSuggestions",
                         # its clock from clients2.google.com:80 (the policy BrowserNetworkTimeQueriesEnabled too)
                         "NetworkTimeServiceQuerying")
# Behind Tor WebRTC sends UDP only through a proxy - and the browser has none - so it gathers no candidate at all:
# no address of the pod's (with pasta: this host's own) reaches a site through JavaScript, no STUN over UDP is tried.
CHROMIUM_TOR = ("--force-webrtc-ip-handling-policy=disable_non_proxied_udp",)
# Local State (the browser's, not a profile's): DNS over HTTPS off - every lookup through the pod's resolv.conf and
# hosts (behind Tor: tor's DNSPort, through the redirect), never a DoH server of Chromium's choosing.
CHROMIUM_LOCAL_STATE = {"dns_over_https": {"mode": "off", "templates": ""}}
# Firefox's preferences, written as user.js into its profile at every start (a profile kept with the session or a
# folder of yours too: user.js wins over what was set in it). Nothing of its own on the network: no DNS over HTTPS,
# no HTTP/3 (UDP), no prefetching or speculative connections, no Safe Browsing lists, telemetry, crash reports,
# studies, push service, region or location lookups, plugin (OpenH264) downloads or search updates - each of these
# would be an approval question, and behind Tor a call that makes the browser recognisable.
FIREFOX_PREFS = {
    "network.trr.mode": 5, "network.http.http3.enable": False, "network.http.http3.enabled": False,
    "network.prefetch-next": False, "network.dns.disablePrefetch": True, "network.dns.disablePrefetchFromHTTPS": True,
    "network.predictor.enabled": False, "network.predictor.enable-prefetch": False,
    "network.http.speculative-parallel-limit": 0, "browser.urlbar.speculativeConnect.enabled": False,
    "browser.places.speculativeConnect.enabled": False, "network.proxy.socks_remote_dns": True,
    "browser.safebrowsing.malware.enabled": False, "browser.safebrowsing.phishing.enabled": False,
    "browser.safebrowsing.downloads.enabled": False, "browser.safebrowsing.downloads.remote.enabled": False,
    "browser.safebrowsing.blockedURIs.enabled": False, "browser.safebrowsing.provider.google4.updateURL": "",
    "browser.safebrowsing.provider.google.updateURL": "", "browser.safebrowsing.provider.mozilla.updateURL": "",
    "toolkit.telemetry.enabled": False, "toolkit.telemetry.unified": False, "toolkit.telemetry.archive.enabled": False,
    "datareporting.healthreport.uploadEnabled": False, "datareporting.policy.dataSubmissionEnabled": False,
    "breakpad.reportURL": "", "browser.tabs.crashReporting.sendReport": False,
    "browser.crashReports.unsubmittedCheck.autoSubmit2": False, "app.normandy.enabled": False,
    "app.normandy.api_url": "", "app.shield.optoutstudies.enabled": False, "app.update.auto": False,
    "dom.push.connection.enabled": False, "dom.push.serverURL": "", "browser.region.network.url": "",
    "browser.region.update.enabled": False, "geo.provider.network.url": "", "media.gmp-manager.updateEnabled": False,
    "media.gmp-manager.url": "", "browser.search.update": False, "extensions.getAddons.cache.enabled": False,
    "extensions.systemAddon.update.enabled": False, "network.captive-portal-service.enabled": False,
    "network.connectivity-service.enabled": False, "browser.newtabpage.enabled": False,
    "browser.newtabpage.activity-stream.feeds.section.topstories": False,
    "browser.newtabpage.activity-stream.feeds.topsites": False, "browser.newtabpage.activity-stream.telemetry": False,
    "browser.startup.homepage": "about:blank", "browser.startup.page": 0, "browser.aboutwelcome.enabled": False,
    # Remote Settings (firefox.settings.services.mozilla.com and its attachments' CDN: blocklists, certificate
    # intermediates and CRLite, query stripping lists, translation and other models) pointed nowhere, as Mozilla's
    # own test profiles do; the features that live on it are off. The MITM check after a certificate error
    # (mitm-detection.services.mozilla.com), the private attribution reports (Firefox 128), the captive portal URL
    # and the sponsored top sites, which call out by themselves, too.
    "services.settings.server": "data:,#remote-settings-dummy/v1", "browser.translations.enable": False,
    "browser.ml.enable": False, "security.certerrors.mitm.priming.enabled": False,
    "dom.private-attribution.submission.enabled": False, "captivedetect.canonicalURL": "",
    "browser.topsites.contile.enabled": False, "browser.discovery.enabled": False,
    # No extension installed or updated (the session's browser has no option for them; each would update itself from
    # Mozilla's servers; the image's policies block their installation too), no breach alerts for saved logins.
    "extensions.update.enabled": False, "extensions.update.autoUpdateDefault": False, "xpinstall.enabled": False,
    "extensions.getAddons.showPane": False, "extensions.htmlaboutaddons.recommendations.enabled": False,
    "signon.management.page.breach-alerts.enabled": False,
}
# Behind Tor (and the opposite, Firefox's own defaults, without: a profile kept from a Tor run gets them back).
# .onion names: Firefox refuses to look them up at all (network.dns.blockDotOnion) - behind Tor the pod's resolver
# maps them into tor's virtual network, through which they load. WebRTC: off, as in Tor Browser - its candidates would
# show the pod's address (with pasta: this host's own) to a site's JavaScript. No location lookups.
FIREFOX_TOR = {True: {"network.dns.blockDotOnion": False, "media.peerconnection.enabled": False,
                      "media.peerconnection.ice.default_address_only": True, "media.peerconnection.ice.no_host": True,
                      "media.peerconnection.ice.proxy_only_if_behind_proxy": True, "geo.enabled": False},
               False: {"network.dns.blockDotOnion": True, "media.peerconnection.enabled": True,
                       "media.peerconnection.ice.default_address_only": False,
                       "media.peerconnection.ice.no_host": False,
                       "media.peerconnection.ice.proxy_only_if_behind_proxy": False, "geo.enabled": True}}


def open_roots(cfg):
    """The folders a file may be opened from (config "workspaces": the session's workspaces, mounted read-only at the
    paths the agent sees): plain absolute paths only - never "/", nothing relative or unnormalised, which would widen
    the gate. [] for a browser without them (an older one, --hide, nothing to mount)."""
    found = cfg.get("workspaces") if isinstance(cfg, dict) else None
    if not isinstance(found, list):
        return []
    return list(dict.fromkeys(root for root in found if isinstance(root, str) and root.startswith("/") and root != "/"
                              and not root.startswith("//") and "\0" not in root and posixpath.normpath(root) == root))


def file_url_path(url, roots, realpath=os.path.realpath):
    """(URL, None) for a file:/// URL of a path below one of ROOTS, normalised - the path decoded and encoded again; a
    query and a fragment follow as given -, else (None, why). Where the path ends is where a browser says it does: at
    the first ? or #. The path (percent-decoded) has no NUL or control character, no backslash (Chromium reads it as
    a slash), no encoded slash, no "." or ".." segment and no empty one, is UTF-8, and lies below a root (the root itself
    too) by its name AND once its links are resolved (REALPATH: the container's own - a link of the agent's in the
    workspace to /etc or the browser's profile is refused; None: not looked at, the launcher's second look: the host has
    no /work). A file that is not there is the browser's own error page, not a way out."""
    if not isinstance(url, str):
        return None, "not a text"
    found = FILE_URL.fullmatch(url)
    if not found:
        return None, "not a file:/// URL of printable ASCII (no host, no other scheme)"
    roots = [root for root in roots or [] if isinstance(root, str) and root.startswith("/") and root != "/"
             and not root.startswith("//") and posixpath.normpath(root) == root]
    if not roots:
        return None, "its browser has no workspace mounted (a file opens from a workspace of the session only)"
    rest = found[1]
    cut = min([i for i in (rest.find("?"), rest.find("#")) if i >= 0] or [len(rest)])
    encoded, tail = rest[:cut], rest[cut:]
    if re.search(r"%(?![0-9A-Fa-f]{2})", encoded):
        return None, "a broken percent-encoding in the path"
    if re.search(r"%(?:2[fF]|5[cC])", encoded):
        return None, "an encoded slash or backslash in the path"
    try:
        path = urllib.parse.unquote_to_bytes(encoded).decode("utf-8")
    except UnicodeDecodeError:
        return None, "the path is not UTF-8"
    if any(ord(c) < 32 or ord(c) == 127 for c in path) or "\\" in path:
        return None, "a control character or backslash in the path"
    segments = path.split("/")[1:]
    if any(part in (".", "..") for part in segments) or any(not part for part in segments[:-1]):
        return None, "a . or .. or empty segment in the path"

    def below(value, folder):
        return value == folder or value.startswith(folder + "/")
    if not any(below(path.rstrip("/") or "/", root) for root in roots):
        return None, "the path is outside the session's workspaces"
    if realpath is not None:
        try:
            real = realpath(path)
            real_roots = roots + [realpath(root) for root in roots]
        except (OSError, ValueError, RuntimeError):
            return None, "the path cannot be resolved"
        if not any(below(real, root) for root in real_roots):
            return None, "the path leads outside the session's workspaces (a link)"
    return "file://" + urllib.parse.quote(path, safe="/-._~!$&'()*+,;=:@") + tail, None


def take_open_request(folder, roots=None):
    """The URL the launcher left in FOLDER (OPEN_REQUEST), taken (removed), or None: none there, or neither an http(s)
    URL of printable ASCII nor - with ROOTS (open_roots) - a file URL that file_url_path takes (the URL as it
    returns it; a refusal is said on standard error, the container's log)."""
    path = Path(folder) / OPEN_REQUEST
    try:
        if path.is_symlink():
            path.unlink()
            return None
        with open(path, "rb") as stream:
            data = stream.read(8192)
        path.unlink()
    except OSError:
        return None
    url = data.decode("ascii", "replace").strip()
    if url[:5].lower() == "file:":
        taken, why = file_url_path(url, roots)
        if taken is None:
            print(f"sandbox-ai browser: a file was not opened: {why}", file=sys.stderr)
        return taken
    return url if OPEN_URL.fullmatch(url) else None


def chromium_command(cfg, profile, url=None):
    width, height = screen_size(cfg["screen"])
    argv = ["chromium", f"--user-data-dir={profile}",
            # As root Chromium refuses its own sandbox, and as its own user (BROWSER_UID) it would need namespaces the
            # container does not give; the container (no capabilities, no new privileges, a read-only root, the pod's
            # firewall) is the boundary.
            "--no-sandbox", "--no-first-run", "--no-default-browser-check", "--password-store=basic",
            "--disable-dev-shm-usage",  # its shared memory in /tmp: nothing in the pod's shared /dev/shm
            "--disable-gpu",
            # Nothing of its own on the network (approvals and Tor runs would see it): no updates, pings, metrics.
            "--disable-background-networking", "--disable-component-update", "--disable-sync", "--no-pings",
            "--disable-domain-reliability", "--disable-breakpad", "--metrics-recording-only",
            "--disable-client-side-phishing-detection", "--disable-features=" + ",".join(CHROMIUM_FEATURES_OFF),
            "--window-position=0,0", f"--window-size={width},{height}"]
    if not cfg.get("quic"):  # (QUIC passes the proxy only through its HTTP/3 gateway: config.json "quic")
        argv.append("--disable-quic")
    if cfg.get("tor"):
        argv += list(CHROMIUM_TOR)
    if cfg.get("cdp_port"):
        argv += [f"--remote-debugging-port={int(cfg['cdp_port'])}", "--remote-debugging-address=127.0.0.1"]
    return argv + [url or start_page(cfg)]


def write_profile_file(path, text):
    """TEXT into PATH of the profile, never through a link there (the profile is the browser's to write)."""
    path = Path(path)
    if path.is_symlink():
        path.unlink()
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w") as stream:
        stream.write(text)


def merged(base, extra):
    for key, value in extra.items():
        base[key] = merged(base.get(key) if isinstance(base.get(key), dict) else {}, value) \
            if isinstance(value, dict) else value
    return base


def chromium_settings(profile):
    """Chromium's Local State in PROFILE (its user data folder) with CHROMIUM_LOCAL_STATE merged in."""
    path = Path(profile) / "Local State"
    try:
        state = json.loads(path.read_text()) if path.is_file() and not path.is_symlink() else {}
    except (OSError, ValueError, RecursionError):
        state = {}
    write_profile_file(path, json.dumps(merged(state if isinstance(state, dict) else {}, CHROMIUM_LOCAL_STATE)))


# With the agent's control: the Remote Agent sets no preferences of its own at its start (its "recommended" ones: the
# pop-up blocker off, and more) - the human's Firefox and Tor Browser keep theirs.
REMOTE_PREFS = {"remote.prefs.recommended": False}


def control_port(cfg):
    """The port of the agent's control (config cdp_port), or None: control human, nothing listens."""
    port = cfg.get("cdp_port")
    return port if isinstance(port, int) and not isinstance(port, bool) and 0 < port < 65536 else None


def firefox_prefs(cfg):
    return {**FIREFOX_PREFS, **FIREFOX_TOR[bool(cfg.get("tor"))], **REMOTE_PREFS}


def firefox_settings(cfg, profile):
    """Firefox's user.js in PROFILE (firefox_prefs)."""
    lines = ["// sandbox-ai: written at every start of the sandbox's browser; changes here are replaced"]
    lines += [f"user_pref({json.dumps(name)}, {json.dumps(value)});" for name, value in firefox_prefs(cfg).items()]
    write_profile_file(Path(profile) / "user.js", "\n".join(lines) + "\n")


def settings(cfg, profile):
    if cfg["kind"] == "torbrowser":
        tor_browser_settings(cfg, profile)
    else:
        (chromium_settings(profile) if cfg["kind"] == "chromium" else firefox_settings(cfg, profile))


def socks_port(cfg):
    port = cfg.get("socks_port")
    return port if isinstance(port, int) and not isinstance(port, bool) and 0 < port < 65536 else \
        TOR_BROWSER_SOCKS_PORT


def tor_browser_prefs(cfg):
    """Tor Browser's user.js: only what differs here from how the Tor Project ships it, nothing a site can tell apart -
    the SocksPort (Tor Browser's own default address, said anyway), its tor launcher off, the security level, no
    update check (its policies say so too)."""
    level = cfg.get("security") if cfg.get("security") in SECURITY_SLIDER else "safer"
    return {"extensions.torlauncher.start_tor": False, "extensions.torlauncher.prompt_at_startup": False,
            "network.proxy.type": 1, "network.proxy.socks": "127.0.0.1", "network.proxy.socks_port": socks_port(cfg),
            "network.proxy.socks_version": 5, "network.proxy.socks_remote_dns": True,
            "browser.security_level.security_slider": SECURITY_SLIDER[level],
            "browser.security_level.security_custom": False, "app.update.auto": False,
            **(REMOTE_PREFS if control_port(cfg) else {})}


def tor_browser_settings(cfg, profile):
    lines = ["// sandbox-ai: written at every start of Tor Browser; changes here are replaced"]
    lines += [f"user_pref({json.dumps(name)}, {json.dumps(value)});" for name, value in tor_browser_prefs(cfg).items()]
    write_profile_file(Path(profile) / "user.js", "\n".join(lines) + "\n")


def tor_browser_environment(cfg, home):
    """Tor Browser's environment: the Tor container's SocksPort and no tor of its own (TOR_PROVIDER=none: only the
    proxy, no control port; TOR_SKIP_LAUNCH, TOR_SKIP_CONTROLPORTTEST for its older launcher), its fonts."""
    return {"TOR_PROVIDER": "none", "TOR_SKIP_LAUNCH": "1", "TOR_SKIP_CONTROLPORTTEST": "1",
            "TOR_NO_DISPLAY_NETWORK_SETTINGS": "1", "TOR_SOCKS_HOST": "127.0.0.1",
            "TOR_SOCKS_PORT": str(socks_port(cfg)), "HOME": str(home), "XDG_CACHE_HOME": str(Path(home) / ".cache"),
            "FONTCONFIG_PATH": str(TOR_BROWSER_DIR / "fontconfig"), "FONTCONFIG_FILE": "fonts.conf"}


def tor_browser_command(cfg, profile, url=None):
    width, height = screen_size(cfg["screen"])
    return [str(TOR_BROWSER_DIR / "firefox"), "--class", "Tor Browser", "--profile", str(profile), "--no-remote",
            "--new-instance", "-width", str(width), "-height", str(height), *remote_agent(cfg), *([url] if url else [])]


def remote_agent(cfg):
    """Firefox's and Tor Browser's WebDriver BiDi on the control port, for the agent - nothing without one."""
    port = control_port(cfg)
    return ["--remote-debugging-port", str(port)] if port else []


def firefox_command(cfg, profile, url=None):
    width, height = screen_size(cfg["screen"])
    return ["firefox-esr", "--profile", str(profile), "--no-remote", "--new-instance", "-width", str(width),
            "-height", str(height), *remote_agent(cfg), url or start_page(cfg)]


def command(cfg, profile, url=None):
    if cfg["kind"] == "torbrowser":
        return tor_browser_command(cfg, profile, url)
    return chromium_command(cfg, profile, url) if cfg["kind"] == "chromium" else firefox_command(cfg, profile, url)


def launch_options(cfg, home):
    """popen's keywords of the browser beside its command: Tor Browser's environment and its own folder (its fonts
    are found from there); nothing for the others."""
    if cfg["kind"] != "torbrowser":
        return {}
    return {"env": {**os.environ, **tor_browser_environment(cfg, home)}, "cwd": str(TOR_BROWSER_DIR)}


def take_new_identity(folder):
    """Whether the app asked for a new identity (NEW_IDENTITY in FOLDER), the request taken (removed)."""
    path = Path(folder) / NEW_IDENTITY
    try:
        if not (path.is_symlink() or path.exists()):
            return False
        path.unlink()
    except OSError:
        return False
    return True


def empty_profile(profile):
    """The fresh profile's contents gone (a new identity): the folder itself stays."""
    for entry in Path(profile).iterdir():
        if entry.is_dir() and not entry.is_symlink():
            shutil.rmtree(entry, ignore_errors=True)
        else:
            with contextlib.suppress(OSError):
                entry.unlink()


def trust_ca(cfg, home, ca, run=subprocess.run):
    """Chromium: the run's CA into the NSS database of HOME (~/.pki/nssdb, which Chromium reads). Firefox: its
    policies (in the image) install MOUNT/ca.pem. Returns whether a CA was trusted."""
    if cfg["kind"] == "torbrowser" or not Path(ca).is_file():  # (Tor Browser trusts no CA of the run)
        return False
    if cfg["kind"] != "chromium":
        return True
    database = Path(home) / ".pki" / "nssdb"
    database.mkdir(mode=0o700, parents=True, exist_ok=True)
    if not (database / "cert9.db").exists():
        run(["certutil", "-N", "-d", f"sql:{database}", "--empty-password"], check=True, stdin=subprocess.DEVNULL)
    run(["certutil", "-A", "-d", f"sql:{database}", "-t", "C,,", "-n", "sandbox-ai run CA", "-i", str(ca)],
        check=True, stdin=subprocess.DEVNULL)
    return True


# The subject of every run's CA (runtime.create_ca: "/CN=sandbox-ai session CA (this run only)"), in the nickname
# Firefox gives it in a profile's certificate database (the common name, " #2" and on for more of that subject).
RUN_CA_NAME = "sandbox-ai session CA (this run only)"
CERT_LINE = re.compile(r"(?P<nickname>.+?)\s+(?P<trust>[A-Za-z]*,[A-Za-z]*,[A-Za-z]*)\s*")
FORGET_ROUNDS = 64  # listings at most (every run's CA has the same subject, so the same nickname: one -D per copy)


def forget_run_cas(cfg, profile, run=subprocess.run):
    """Firefox with a kept profile (session, a folder of yours): every CA of sandbox-ai's runs out of the profile's
    certificate database (cert9.db) - Firefox's policy Certificates.Install adds the run's CA there for good, so a
    kept profile would trust each earlier run's CA (valid 30 days) at every later start, and Firefox outside the
    sandbox would too when the folder is one it uses. Called before Firefox starts (its policy then adds this run's)
    and once the run ends. Nothing else of the database is touched; the number of certificates removed."""
    if cfg.get("kind") != "firefox" or cfg.get("profile") not in ("session", "dir") or \
            not (Path(profile) / "cert9.db").is_file():
        return 0
    database, removed = f"sql:{profile}", 0
    try:
        for _ in range(FORGET_ROUNDS):  # (certutil -D removes one certificate of a nickname at a time)
            listed = run(["certutil", "-L", "-d", database], stdin=subprocess.DEVNULL, capture_output=True,
                         text=True, timeout=60)
            names = [found["nickname"].strip() for found in (CERT_LINE.fullmatch(line.strip()) for line in
                                                               (listed.stdout or "").splitlines()) if found]
            ours = [name for name in names if name.startswith(RUN_CA_NAME)]
            if not ours:
                break
            for name in ours:
                run(["certutil", "-D", "-d", database, "-n", name], stdin=subprocess.DEVNULL, capture_output=True,
                    timeout=60)
                removed += 1
    except (OSError, subprocess.SubprocessError) as exc:
        print(f"sandbox-ai browser: the CAs of earlier runs could not be taken out of its kept profile ({exc})",
              file=sys.stderr)
    return removed


LOCK_OWNER = re.compile(r".*[:-]\+?([0-9]{1,9})")  # a lock's target: Firefox "IP:+PID", Chromium "HOST-PID"
BROWSER_NAMES = ("firefox", "chrom", "tor-browser", "tor browser")  # (the name of a process, /proc/PID/comm)


def browser_process_name(pid):
    """The name of the live browser process PID, or None (no such process, none that is a browser, or not told)."""
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return None
    except OSError:  # (not ours to signal: it exists)
        pass
    try:
        name = (Path("/proc") / str(pid) / "comm").read_text().strip()
    except OSError:
        return None
    return name if any(word in name.lower() for word in BROWSER_NAMES) else None


def clear_locks(kind, profile):
    """The lock files of a browser that is gone out of PROFILE (a kept profile: its last run ended without removing
    them). A lock names its owner (Firefox: lock -> IP:+PID, Chromium: SingletonLock -> HOST-PID): where that process
    is a live browser the locks are LEFT - a browser of yours that uses the same folder (--browser-profile DIR) would
    otherwise lose its lock and a second one open the profile (review 2026-12-02 r4-7). Returns the names left."""
    held = []
    for name in LOCKS[kind]:
        path = Path(profile) / name
        if path.is_symlink():
            try:
                owner = LOCK_OWNER.fullmatch(os.readlink(path))
            except OSError:
                owner = None
            if owner and browser_process_name(int(owner[1])):
                held.append(name)
    if held:
        print(f"sandbox-ai browser: {', '.join(held)} in its profile belongs to a browser that is still running; the "
              "locks are left (close that browser, or use another profile folder)", file=sys.stderr)
        return held
    for name in LOCKS[kind]:
        path = Path(profile) / name
        if path.is_symlink() or path.is_file():
            path.unlink()
    return held


def own_uid(cfg):
    """The user the browser runs as (config "uid"), or None: the pod's root. Only Chromium and Firefox with a fresh
    profile (a kept one holds files that are yours on the host)."""
    uid = cfg.get("uid")
    if not isinstance(uid, int) or isinstance(uid, bool) or not 0 < uid < 1 << 31:
        return None
    return uid if cfg.get("kind") in ("chromium", "firefox") and cfg.get("profile") == "fresh" else None


def can_become(status=Path("/proc/self/status")):
    """Whether this process has the capabilities to run the browser as its own user and to stop it (OWN_USER_CAPS in
    its effective set): False where they are not, or cannot be read."""
    try:
        for line in Path(status).read_text().splitlines():
            name, _, value = line.partition(":")
            if name == "CapEff":
                return int(value.strip(), 16) & OWN_USER_CAPS == OWN_USER_CAPS
    except (OSError, ValueError):
        return False
    return False


def switch_user(uid):
    """In the browser's child: no supplementary group, then UID's group and UID as every id (real, effective, saved) -
    the kernel takes every capability with the last root id - and a umask that keeps its files its own."""
    os.setgroups([])
    os.setresgid(uid, uid, uid)
    os.setresuid(uid, uid, uid)
    os.umask(0o077)


PREPARE_FAILED = 70  # the browser's child ended so: its profile could not be prepared (said in the container's log)


def as_browser(uid, prepare=None, switch=None):
    """popen's preexec_fn of a browser run as UID: in the child, before the browser runs, SWITCH (switch_user) to UID -
    a failure there is popen's SubprocessError in the runtime - then PREPARE() as that user; its failure is said and
    the child ends with PREPARE_FAILED (the browser is not started without its settings)."""
    def child():
        try:
            (switch or switch_user)(uid)
        except Exception as exc:  # (said here: popen's error in the runtime names only the preexec_fn)
            print(f"sandbox-ai browser: user {uid} could not be taken ({exc})", file=sys.stderr, flush=True)
            raise
        if prepare is not None:
            try:
                prepare()
            except Exception as exc:  # (anything: the browser never runs without its settings)
                print(f"sandbox-ai browser: its profile could not be prepared ({exc})", file=sys.stderr, flush=True)
                os._exit(PREPARE_FAILED)
    return child


def prepare_own(cfg, home, profile, ca):
    """As the browser's own user, in its child before each start: its HOME and profile (0700), the run's CA in
    Chromium's NSS database there, the locks of an earlier start gone, its settings written (settings)."""
    Path(home).mkdir(mode=0o700, parents=True, exist_ok=True)
    Path(profile).mkdir(mode=0o700, parents=True, exist_ok=True)
    first = not (Path(home) / ".pki" / "nssdb" / "cert9.db").exists()
    if trust_ca(cfg, home, ca) and first:
        print("sandbox-ai browser: the run's CA is trusted (the connection proxy's)", file=sys.stderr, flush=True)
    clear_locks(cfg["kind"], profile)
    settings(cfg, profile)


def own_environment(home):
    """The environment of a browser run as its own user: its own HOME (also XDG_RUNTIME_DIR, as the runtime's own)."""
    return {**os.environ, "HOME": str(home), "XDG_RUNTIME_DIR": str(home)}


class Restarts:
    """The browser is started again when it ends (a closed window), RESTARTS times in RESTART_WINDOW at most."""

    def __init__(self, limit=None, window=None, clock=time.monotonic):
        self.limit = RESTARTS if limit is None else limit
        self.window = RESTART_WINDOW if window is None else window
        self.clock, self.times = clock, []

    def allowed(self):
        now = self.clock()
        self.times = [t for t in self.times if now - t < self.window] + [now]
        return len(self.times) <= self.limit


def ended_why(code):
    """How the browser ended, from its exit status CODE (Popen.returncode): short, for its log and the display's state."""
    if code == 0:
        return "its window was closed"
    if isinstance(code, int) and code < 0:
        try:
            return f"signal {signal.Signals(-code).name}"
        except ValueError:
            return f"signal {-code}"
    return f"exit status {code}" if isinstance(code, int) else "no exit status"


def resize_display(x11, cfg, size):
    """The X screen and the browser's windows at SIZE (x11_size.resize); (True, None) or (False, why)."""
    if x11 is None:
        return False, "this runtime has no x11_size.py"
    try:
        x11.resize(cfg["display"], *size)
    except Exception as exc:  # (an X server without RandR 1.2, a size it refuses, a socket gone)
        return False, f"its X server did not take {size[0]}x{size[1]}: {exc}"
    return True, None


def main(mount=MOUNT, home=HOME, runtime=None, popen=subprocess.Popen, sleep=time.sleep, x11=None,
         browser_home=BROWSER_HOME, capable=None, switch=None, drop=None):
    """The browser's container (see above). DROP: how this runtime drops its own capabilities once its browser runs as
    the pod's root (drop_own_capabilities)."""
    cfg = json.loads((Path(mount) / "config.json").read_text())
    if cfg.get("kind") not in LOCKS:
        print("sandbox-ai browser: no such browser in its configuration", file=sys.stderr)
        return 2
    home = Path(home)
    home.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.environ.update({"HOME": str(home), "DISPLAY": cfg["display"], "XDG_RUNTIME_DIR": str(home),
                       "NO_AT_BRIDGE": "1", **(FIREFOX_ENVIRONMENT if cfg["kind"] != "chromium" else {})})
    ca = Path(mount) / "ca.pem"
    uid = own_uid(cfg)
    vnc_folder = Path(mount) / "vnc"
    # What the display's state says (DISPLAY_STATE, written again at each change): "root" - why the browser runs as the
    # pod's root although its own user was asked for (the app's view and `sandbox-ai browser status` say it).
    shown = {"size": screen_size(cfg["screen"]), "resizable": False, "why": None, "refused": False, "root": None,
             "ended": None, "gone": None}

    def state(**changes):
        shown.update(changes)
        write_display_state(vnc_folder, shown["size"], cfg, shown["resizable"], shown["why"], shown["refused"],
                            shown["root"], shown["ended"], shown["gone"])

    def gave_up(why):
        """Not started again: said in its log and in the display's state (the app's view, `browser status`)."""
        print(f"sandbox-ai browser: {why}", file=sys.stderr, flush=True)
        state(gone=why)
        return 1

    def rootless():
        """The browser runs as the pod's root from now on: this runtime needs no capability any more - dropped (a
        failure is said; the browser still starts through DROP_ALL)."""
        try:
            (drop or (lambda: drop_own_capabilities(mount)))()
        except Exception as exc:  # (anything: no ctypes, a kernel that refuses - the browser never stays away for it)
            print(f"sandbox-ai browser: its runtime keeps its capabilities ({exc}); the browser has none (setpriv)",
                  file=sys.stderr)
    if uid is not None and not (capable or can_become)():
        print("sandbox-ai browser: it runs as the pod's root: its container may not run it as its own user (made by "
              "an older sandbox-ai: sandbox-ai browser stop, then browser start, makes it anew)", file=sys.stderr)
        uid = None
        shown["root"] = ("its container may not run it as its own user (made by an older sandbox-ai: sandbox-ai "
                         "browser stop, then browser start, makes it anew)")
    if uid is None:
        rootless()

    def as_root():
        """The browser as the pod's root (a kept profile, Tor Browser, or no user of its own to be had): its profile
        made and prepared here, by this runtime."""
        found = Path(mount) / "profile" if cfg.get("profile") in ("session", "dir") else home / "profile"
        found.mkdir(mode=0o700, parents=True, exist_ok=True)
        clear_locks(cfg["kind"], found)
        if forget_run_cas(cfg, found):
            print("sandbox-ai browser: the CAs of earlier runs were taken out of its kept profile", file=sys.stderr)
        if trust_ca(cfg, home, ca):
            print("sandbox-ai browser: the run's CA is trusted (the connection proxy's)", file=sys.stderr)
        return found
    profile = Path(browser_home) / "profile" if uid is not None else as_root()

    def own(prepare=False):
        """popen's keywords of a browser run as its own user (its environment, its child's switch and - PREPARE - its
        profile prepared by it); nothing as root."""
        if uid is None:
            return {}
        work = (lambda: prepare_own(cfg, browser_home, profile, ca)) if prepare else None
        return {"env": own_environment(browser_home), "preexec_fn": as_browser(uid, work, switch)}

    def argv(url):
        """The browser's command line: as the pod's root through DROP_ALL (none of the container's capabilities)."""
        return command(cfg, profile, url) if uid is not None else [*DROP_ALL, *command(cfg, profile, url)]
    runtime = runtime or load_runtime(Path(mount) / "runtime.py")
    runtime.VNC_DIR = Path(mount) / "vnc"
    stopping = []
    signal.signal(signal.SIGTERM, lambda *_: stopping.append(True))
    signal.signal(signal.SIGINT, lambda *_: stopping.append(True))
    # Its display at the largest size it may have (Xvfb's RandR resizes within that), set to the configured one at once.
    x11 = x11 or load_x11(Path(mount) / "x11_size.py")
    top = largest(cfg) if x11 is not None else None
    size = screen_size(cfg["screen"])
    gui = {"display": cfg["display"], "screen": f"{top[0]}x{top[1]}x24" if top else cfg["screen"], "vnc": True,
           "private": True, "selection": True, "resizable": bool(top)}

    def sized(display):
        """The display just started, at SIZE: its state written (resizable or not, and why)."""
        if not top:
            state(size=size, resizable=False, why="its configuration names no largest size")
            return display
        done, why = resize_display(x11, cfg, size)
        if not done:
            print(f"sandbox-ai browser: {why}; its display keeps {top[0]}x{top[1]}", file=sys.stderr)
        state(size=size if done else top, resizable=done, why=why)
        return display

    def refused(exc):
        """The display is not used: the name of its X socket was another process's (runtime.DisplayTaken) - said in
        its log and in DISPLAY_STATE, and this runtime ends (with it the container: nothing of it runs on)."""
        why = str(exc)
        print(f"sandbox-ai browser: {why}", file=sys.stderr)
        state(size=size, resizable=False, why=why, refused=True)
        return 1

    def proven():
        """Before every start of the browser (and of a second Chromium handing a URL over): the display's name is
        still this runtime's and Xvfb answers (runtime.prove_display); the browser's X client tries the name first."""
        runtime.prove_display(cfg["display"])
    try:
        display = sized(runtime.start_gui(gui))
    except RuntimeError as exc:
        if getattr(exc, "taken", False):
            return refused(exc)
        raise
    restarts, browser, start_url, handing, stopped = Restarts(), None, None, [], False
    tor_browser = cfg["kind"] == "torbrowser"
    if start_page(cfg) != "about:blank" and not wait_for_start(cfg, sleep):
        print("sandbox-ai browser: its start page did not answer yet; reload it", file=sys.stderr)
    try:
        while not stopping:
            gone = [name for name, process in zip(("Xvfb", "x11vnc"), display) if process.poll() is not None]
            if gone:
                # Its display ended (a crash, the out-of-memory killer): started again, the browser with it -
                # else the container ran on without one, for the rest of the run.
                if not restarts.allowed():
                    return gave_up(f"its display ended ({', '.join(gone)}) {restarts.limit + 1} times within "
                                   f"{restarts.window // 60} minutes; not started again")
                if gone == ["x11vnc"] and len(display) == 2 and hasattr(runtime, "start_vnc"):
                    # Only the viewer's server ended (killed, crashed): it alone is started again - the X server and
                    # the browser run on, its pages and the agent's DevTools connections stay (check 5, 2027-01-01:
                    # all three were started again, the browser's end unsaid).
                    print("sandbox-ai browser: its display's viewer server (x11vnc) ended; started again, the browser "
                          "runs on", file=sys.stderr, flush=True)
                    stale = runtime.VNC_DIR / "vnc.sock"
                    if stale.is_symlink() or stale.exists():
                        stale.unlink()
                    display = [display[0], runtime.start_vnc(gui)]
                else:
                    print(f"sandbox-ai browser: its display ended ({', '.join(gone)}); started again, the browser "
                          "with it", file=sys.stderr, flush=True)
                    if browser is not None and not stopped:  # (it may have ended a moment before: its X is gone)
                        # (the browser goes with its display: said as its own end is - the app's view says it)
                        state(ended={"why": f"its display ended ({', '.join(gone)})",
                                     "count": ((shown["ended"] or {}).get("count") or 0) + 1})
                    for process in ([browser] if browser is not None else []) + list(reversed(display)):
                        runtime.stop_process(process)
                    browser, display, stopped = None, [], True
                    for stale in (runtime.x_socket(cfg["display"]), Path(f"/tmp/.X{cfg['display'][1:]}-lock"),
                                  runtime.VNC_DIR / "vnc.sock"):
                        if stale.is_symlink() or stale.exists():
                            stale.unlink()
                    display = sized(runtime.start_gui(gui))
            wanted, refusal = take_size_request(vnc_folder, cfg)
            if refusal:
                print(f"sandbox-ai browser: a size was refused: {refusal}", file=sys.stderr)
                state(size=size, resizable=bool(top), why=refusal)
            elif wanted and wanted != size and top:
                done, why = resize_display(x11, cfg, wanted)
                if done:
                    size = wanted
                    cfg["screen"] = f"{size[0]}x{size[1]}x24"  # (its next start of the browser: this size)
                    print(f"sandbox-ai browser: its display is {size[0]}x{size[1]} now", file=sys.stderr)
                state(size=size, resizable=True, why=why)
            if tor_browser and take_new_identity(Path(mount) / "vnc"):
                # A new identity: Tor Browser started anew (new SOCKS credentials: new circuits for every site), a fresh
                # profile emptied first - its cookies, cache and history gone.
                print("sandbox-ai browser: a new identity: Tor Browser starts again" + (
                    " with an empty profile" if cfg.get("profile") == "fresh" else " (its kept profile stays)"),
                    file=sys.stderr)
                if browser is not None and browser.poll() is None:
                    runtime.stop_process(browser)
                stopped = True
                if cfg.get("profile") == "fresh":
                    empty_profile(profile)
            url = take_open_request(Path(mount) / "vnc", open_roots(cfg))
            if url and cfg["kind"] == "chromium" and browser is not None and browser.poll() is None:
                # Chromium's own singleton hands the URL to the running browser (a new tab) and ends.
                proven()
                handing.append(popen(argv(url), stdin=subprocess.DEVNULL, **own()))
            elif url:
                start_url = url  # its next start opens it: Firefox (--no-remote) is started again for it
                if browser is not None and browser.poll() is None:
                    runtime.stop_process(browser)
                    stopped = True
            handing = [process for process in handing if process.poll() is None]
            if browser is None or browser.poll() is not None:
                if browser is not None and not stopped:
                    why = ended_why(getattr(browser, "returncode", None))
                    state(ended={"why": why, "count": ((shown["ended"] or {}).get("count") or 0) + 1})
                    if not restarts.allowed():
                        return gave_up(f"it ended ({why}) {shown['ended']['count']} times within "
                                       f"{restarts.window // 60} minutes; not started again")
                    print(f"sandbox-ai browser: it ended ({why}); started again", file=sys.stderr, flush=True)
                if uid is None:  # (its own user's child does it as that user: prepare_own)
                    clear_locks(cfg["kind"], profile)
                    settings(cfg, profile)  # at every start of it: what it changed meanwhile does not stay
                proven()
                try:
                    browser = popen(argv(start_url), stdin=subprocess.DEVNULL, **launch_options(cfg, home),
                                    **own(prepare=True))
                except subprocess.SubprocessError as exc:  # (its child could not take its user: switch_user)
                    if uid is None:
                        raise
                    print(f"sandbox-ai browser: it could not run as its own user ({exc}); it runs as the pod's root "
                          "without capabilities", file=sys.stderr)
                    for process in handing:  # (its own user's: stopped while this runtime may still - CAP_KILL)
                        runtime.stop_process(process)
                    uid, browser, handing = None, None, []
                    rootless()
                    profile = as_root()
                    state(root=f"it could not run as its own user ({exc})")
                    continue  # (started as root at once)
                start_url, stopped = None, False
            sleep(0.5)
        return 0
    except RuntimeError as exc:
        if getattr(exc, "taken", False):  # (a restart of the display, or a browser's start, found the name taken)
            return refused(exc)
        state(gone=f"its runtime failed: {exc}")
        raise
    except Exception as exc:  # (said where you look, not in the container's log alone; its traceback stays there)
        state(gone=f"its runtime failed: {type(exc).__name__}: {exc}")
        raise
    finally:
        for process in ([browser] if browser is not None else []) + handing + list(reversed(display)):
            runtime.stop_process(process)
        forget_run_cas(cfg, profile)  # (a kept profile holds no CA of this run either once it ended)


if __name__ == "__main__":
    sys.exit(main())
