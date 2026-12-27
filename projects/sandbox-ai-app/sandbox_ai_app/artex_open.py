"""ARTEX's console opened from the app (customer priority; user 2026-12-25: "Wir wollen immer direkt aus der App eine
Lösung haben!"), for a start on this computer and on another host alike - never an `ssh -N -L ...` or `sandbox-ai hosts
run HOST --artex-tunnel -- artex console START` to copy.

- open_console(parent, sai, host, start, opener): `sandbox-ai artex console START --json` on HOST (its address, user and
  password; backend.artex_console), for another host an SSH tunnel to its 127.0.0.1:PORT made by the app
  (SandboxAI.open_artex_tunnel: the host's own key, port and known hosts) and kept while the app runs (one per host,
  start and port: opened again, the tunnel that holds is used), then the console in the desktop's browser and its user
  and password in a window to copy from.
- close_all(): the tunnels ended (the app's end; stop_commands ends their processes too).
"""
from __future__ import annotations

import threading

from . import applog
from .files import printable, printable_text
from .i18n import tr

LOCAL = "local"
TUNNELS = {}  # {(host, start, port): backend.LlmTunnel} - the console's tunnels this app holds
_MAKING = {}  # {(host, start, port): threading.Lock}: one worker makes a key's tunnel, a second waits and takes it
_MAKING_LOCK = threading.Lock()


def held(key):
    """The tunnel for KEY while its ssh still runs, else None (a dead one forgotten)."""
    tunnel = TUNNELS.get(key)
    process = getattr(tunnel, "process", None)
    if tunnel is not None and process is not None and process.poll() is None:
        return tunnel
    TUNNELS.pop(key, None)
    return None


def console_and_tunnel(sai, host, start):
    """(console, local url) of START's ARTEX on HOST - from a worker thread: the console asked there, for another host
    the tunnel to it made (or the one held). ValueError: sandbox-ai's words."""
    console = sai.artex_console(host, start)
    if host == LOCAL:
        return console, console["url"]
    port = int(str(console["url"]).rpartition(":")[2])
    key = (host, start, port)
    with _MAKING_LOCK:
        making = _MAKING.setdefault(key, threading.Lock())
    with making:  # (two quick opens: one tunnel - the second one's would replace it, its ssh left running unseen)
        tunnel = held(key) or sai.open_artex_tunnel(host, port)
        TUNNELS[key] = tunnel
    return console, f"http://127.0.0.1:{tunnel.port}"


def console_text(console, host, url):
    """What the console's window says: its address here (URL), user and password, where it runs and its data."""
    from .session_components import artex_console_text
    return artex_console_text({**console, "url": url}, host)


def open_console(parent, sai, host, start, opener=None, done=None):
    """The console of START's ARTEX on HOST opened in the desktop's browser (OPENER: instead of it), its user and
    password shown; what fails is said (never the password). DONE(url or None) at the end. Returns at once."""
    from . import widgets
    host = host or LOCAL

    def ready(result, error):
        from .session_components import without_secrets
        if error is not None:
            applog.log("WARNING", "artex", f"ARTEX's console of {printable(start)} on {printable(host)}: "
                                           f"{applog.error_text(error)}")
            widgets.warn(parent, tr("ARTEX's console"), without_secrets(printable_text(str(error))[:500]))
            if done is not None:
                done(None)
            return
        console, url = result
        from .terminal_tools import system_browser
        (opener or system_browser)(url)
        widgets.show_text(parent, tr("ARTEX's console: {run}", run=printable(start)), console_text(console, host, url),
                          modal=False)
        if done is not None:
            done(url)
    widgets.background(lambda: console_and_tunnel(sai, host, start), owner=parent, timeout=120, work=False,
                       what=f"ARTEX's console of {printable(start)} on {printable(host)}", done=ready)


def close_all():
    for key in list(TUNNELS):
        tunnel = TUNNELS.pop(key, None)
        if tunnel is not None:
            tunnel.close()
