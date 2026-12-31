"""The Sessions page: under each running (or paused) start, every part that runs for it - its agent's container, the
connection proxy, the VPN or Tor container, the sandbox's browser, Cairn (its port on the sandbox's loopback), ARTEX,
its services, toolchains, kits, workspaces, devices, the LLM server it uses, its display - each a row of its own with
its kind's icon, its name, one short fact and its state (the user 2026-11-28: "in der sitzung fenster sollte man unter
der sitzung alle komponenten / items sehen die laufen"). The MCP servers, helpers and agents beside it are the tree's
own rows already (start_tree.related): one list, not two.

What runs is the run's own facts on its host - `sandbox-ai session parts START --json` there (session_parts.py: its
record and the containers of its pod as Podman lists them) -, never the project folder's file. A part its options name
that does not run says so ("not running", why); a part that runs and that no option names is shown in the warning
colour - it should never happen, and the human must be able to see it.

Read in the background for a start whose group is open while the page is on the screen, at most once per FRESH
seconds per start (a click on Refresh, an action: at once); a sandbox-ai there without it: one row saying so, never an
error box. A right-click on a part's row offers what its kind has elsewhere (the browser: Show its browser; Cairn:
its board in the sandbox's browser; ARTEX: its console - its address, user and password, opened in this computer's
browser; a service: Logs…, Restart service, Captures… (one with files=, such as pcap: service_tools); a service, a
toolchain, a workspace, a device, a kit added while it runs: Remove now; an MCP server: Remove now), and Show on the Board for every row - the session's active board with that part selected (board_active)."""
from __future__ import annotations

import re
import time

from . import applog, backend, board_icons, dns_lists_view, tor_view
from .files import printable, printable_text
from .i18n import N_, tr
from .widgets import background, local_time, on_screen

LOCAL = "local"
FRESH = 30.0  # seconds what runs for a start is shown again without asking anew
# A read that found what the one before found: the next waits longer (FRESH, then 2x, then 3x at most) - what runs for a
# start changes by what the human does (an action asks at once) or rarely otherwise. The DNS blocklist hits are asked
# at the same pace only while there are some (or none were read yet): else every DNS_FRESH seconds.
UNCHANGED_FACTOR = 3
DNS_FRESH = 120.0
AT_ONCE = 3  # reads of what runs open together: a page with many open starts does not start one process per start
RUNNING = ("running", "paused")
STARTS = ("session", "run")  # what has parts of its own (not an MCP server's sandbox)
ELSEWHERE = ("mcp", "helper", "companion")  # the tree's own rows show them (start_tree.related)
TITLES = {"agent": N_("Agent"), "proxy": N_("Connection proxy"), "vpn": N_("VPN"), "tor": N_("Tor"),
          "browser": N_("Browser"), "cairn": N_("Cairn"), "artex": N_("ARTEX"), "service": N_("Service"),
          "toolchain": N_("Toolchain"), "kit": N_("Kit"), "workspace": N_("Workspace"), "device": N_("Device"),
          "llm": N_("LLM server"), "gui": N_("Display"), "container": N_("Container"),
          "dns-lists": N_("DNS blocklists")}
# The Board's part kind (and icon) of each: Show on the Board selects that part on the active board.
BOARD_KINDS = {"agent": "agent", "proxy": "proxy", "vpn": "vpn", "tor": "vpn", "browser": "browser", "cairn": "cairn",
               "artex": "artex", "service": "service", "toolchain": "toolchains", "kit": "kits",
               "workspace": "workspace", "device": "devices", "llm": "llm", "gui": "display", "mcp": "mcp",
               "helper": "helper", "companion": "companion", "container": "agent"}
STATES = {"running": N_("running"), "paused": N_("paused"), "not running": N_("not running")}
CONTROLS = {"human": N_("you"), "agent": N_("the agent"), "both": N_("you and the agent")}
# A service's state as sandbox-ai list says it (service_state.py): "ready" needs no word, "exited" names its code
SERVICE_STATES = {"starting": N_("starting"), "restarting": N_("restarting"), "gone": N_("its container is gone")}


def browser_name(kind):
    """The browser's kind as people name it (Chromium, Firefox ESR, Tor Browser)."""
    from .vnc_view import KIND_NAMES
    return KIND_NAMES.get(str(kind), printable(kind))


def fact(item, host=None):
    """One short fact of the part ITEM (session parts' "components") of a start of HOST, in the app's language."""
    kind, detail = item.get("kind"), item.get("detail") if isinstance(item.get("detail"), dict) else {}
    if kind == "agent":
        return tr("a process of its own (Bubblewrap)") if detail.get("backend") == "bubblewrap" else \
            tr("its container {name}", name=printable(item.get("container") or "?"))
    if kind == "proxy":
        return tr("every connection passes it")
    if kind == "vpn":
        return tr("profile {name}: every connection leaves through it", name=printable(item.get("name")))
    if kind == "tor":
        return tr("every connection leaves through Tor")
    if kind == "browser":
        control = str(detail.get("control") or "")
        return tr("{browser}, used by {who}", browser=browser_name(detail.get("browser") or item.get("name")),
                  who=tr(CONTROLS[control])) if control in CONTROLS else browser_name(item.get("name"))
    if kind == "cairn":
        return tr("port {port} on this sandbox's loopback", port=printable(detail.get("port") or "8000"))
    if kind == "artex":  # (forwarded to its host's 127.0.0.1, at the port its forward took: session parts)
        port = str(detail.get("port") or "")
        if not port.isdigit():
            return tr("its console on its host's 127.0.0.1, once it started")
        return tr("its console on this computer's 127.0.0.1:{port}", port=port) if (host or LOCAL) == LOCAL else \
            tr("its console on {host}'s 127.0.0.1:{port}", host=printable(host), port=port)
    if kind == "service":
        ports = ", ".join(printable(p) for p in detail.get("ports") or [])
        image = printable(detail.get("image") or "?")
        text = tr("image {image}, ports {ports}", image=image, ports=ports) if ports else \
            tr("image {image}", image=image)
        caps = [printable(cap) for cap in detail.get("caps") or [] if isinstance(cap, str)]
        if caps:
            text += ", " + tr("capabilities {list}", list="+".join(caps))
        state = SERVICE_STATES.get(str(detail.get("service_state") or ""))
        if detail.get("service_state") == "exited":
            text += ", " + tr("ended (exit {code})", code=printable(detail.get("exit") if detail.get("exit") is not None
                                                                    else "?"))
        elif state:
            text += ", " + tr(state)
        return text
    if kind == "toolchain":
        return tr("mounted into the sandbox")
    if kind == "kit":
        return tr("its files in the agent's HOME")
    if kind == "workspace":
        return tr("a folder of its host, mounted")
    if kind == "device":
        return tr("a device of its host, passed in")
    if kind == "llm":
        return tr("reached through the proxy")
    if kind == "gui":
        return tr("a display in the agent's container")
    if kind == "container":
        service = detail.get("service")
        return tr("a container of its pod (service {name})", name=printable(service)) if service else \
            tr("a container of its pod")
    return printable(item.get("fact") or "")


SECRET_FIELD = re.compile(r'("?password"?\s*[:=]\s*)("[^"]*"|\S+)', re.IGNORECASE)


def without_secrets(text):
    """TEXT for a message: an answer that is JSON (the console's own, with its password) is never shown; a password
    named in it is masked."""
    stripped = text.strip()
    if stripped[:1] in ("[", "{"):
        return tr("sandbox-ai artex console gave no usable answer.")
    return SECRET_FIELD.sub(lambda match: match.group(1) + "…", text)


def artex_console_text(console, host=LOCAL):
    """What the window of ARTEX's console says: its address (this computer's - for a start on another host the end of
    the app's tunnel to it), user and password, and where its data is kept."""
    lines = [tr("Address: {url}", url=printable(console.get("url"))),
             tr("User: {user}", user=printable(console.get("user"))),
             tr("Password: {password}", password=printable(console.get("password"))), ""]
    volume = console.get("volume")
    if isinstance(volume, str) and volume:  # (0.2.84: kept with the session by default)
        lines += [tr("Its data (findings, database, skills) is kept with the session in the Podman volume {volume}. "
                     "Back it up: {command}", volume=printable(volume),
                     command=f"podman volume export {printable(volume)} --output artex-data.tar"), ""]
    elif console.get("data") == "fresh":
        lines += [tr("Its data is new at every start (gone with the run)."), ""]
    if host == LOCAL:
        lines.append(tr("It opens in your browser: log in with this user and password. The password is new at every "
                        "start of ARTEX."))
    else:  # (the app holds the tunnel to that host's 127.0.0.1: artex_open; the address above is this computer's)
        lines.append(tr("This start runs on {host}: the app holds an SSH tunnel to its console for as long as it runs. "
                        "Log in with this user and password; the password is new at every start of ARTEX.",
                        host=printable(host)))
    return "\n".join(lines)


def tip(item):
    """The row's tooltip: the option that names it and how it got it, why it does not run, a warning."""
    lines = []
    option = item.get("option")
    if option:
        lines.append(tr("Named by {option} ({how})", option=printable(" ".join(option)),
                        how=tr("its start") if item.get("how") == "start" else tr("added while it runs")))
    if not item.get("expected", True):
        lines.append(tr("It runs, but no option of its start names it and none was added."))
    elif item.get("why"):
        lines.append(tr("Not running: {why}", why=printable_text(item["why"])[:300]))
    if item.get("container"):
        lines.append(tr("Its container: {name}", name=printable(item["container"])))
    if item.get("kind") == "tor":
        lines.append(tr("What tor itself says of its state is read from it (its control socket); right-click: Tor "
                        "status… (its circuits and warnings, New circuits), the Tor log."))
    lines.append(tr("Right-click: what can be done with it; Show on the Board selects it on the active board."))
    return "\n".join(lines)


def row_fields(host, item, tor=None):
    """{cells, color, tip, icon} of the row of the part ITEM of a start of HOST. TOR: what tor itself said last, (status,
    error) as tor_view.known gives it - the Tor part's row says it beside its fact."""
    state = str(item.get("state") or "")
    color = "warn" if not item.get("expected", True) else "muted" if state == "not running" else None
    name = browser_name(item.get("name")) if item.get("kind") == "browser" else printable(item.get("name"))
    said = fact(item, host)
    if item.get("kind") == "tor" and tor and (tor[0] is not None or tor[1]):
        said = f"{said} - {tor_view.summary(*tor)}"
        color = color or {"warn": "warn", "bad": "warn"}.get(tor_view.COLOUR.get(tor_view.state_of(tor[0])))
    cells = [tr(TITLES.get(item.get("kind"), "Container")), name, said, "",
             "podman" if item.get("container") else "", local_time(item.get("since")) if item.get("since") else "",
             tr(STATES[state]) if state in STATES else printable(state), "",
             tr("this machine") if host == LOCAL else printable(host), ""]
    return {"cells": cells, "color": color, "tip": tip(item), "icon": BOARD_KINDS.get(item.get("kind"), "fallback")}


def summary(data):
    """(text, warn) of what runs for a start in one line (the Operator's header): each part's kind and name; WARN when
    one runs that no option names. None when DATA (session parts) does not say what runs (an older sandbox-ai)."""
    if not isinstance(data, dict) or not isinstance(data.get("components"), list):
        return None
    shown, warn = [], False
    for item in data["components"]:
        if not isinstance(item, dict) or item.get("state") == "not running":
            continue
        kind, name = item.get("kind"), printable(item.get("name"))
        title = tr(TITLES[kind]) if kind in TITLES else tr("MCP server") if kind == "mcp" else \
            tr("Helper") if kind == "helper" else tr("Companion") if kind == "companion" else printable(kind)
        detail = item.get("detail") if isinstance(item.get("detail"), dict) else {}
        text = f"{title} :{printable(detail.get('port'))}" if kind == "cairn" and detail.get("port") else \
            title if name.lower() in (title.lower(), "proxy", "display") else f"{title} {name}"
        if not item.get("expected", True):
            warn, text = True, "⚠ " + text
        shown.append(text)
    return tr("Runs: {parts}", parts=", ".join(shown) or "-"), warn


def note_fields(host, text):
    return {"cells": [tr("What runs"), text, "", "", "", "", "", "", tr("this machine") if host == LOCAL else
                      printable(host), ""], "color": "muted", "tip": text}


class SessionComponents:
    """SandboxesPage's part of it (self: the page - sai, rows, open_groups, starts_open, show_instances, ...)."""

    def components_init(self):
        # {(host, key): {"run", "data", "error", "when"}} as last read; the reads on their way; {row id: (key, item)}
        # of the part rows shown (their right-click).
        self.components, self.components_reading, self.component_of = {}, set(), {}
        # {(host, key): {"run", "summary", "when"}}: the names a ticked DNS blocklist refused in each running start
        # (sandbox-ai dns-lists hits RUN --json, "summary"): its row shows below the parts, only when there are some.
        self.dns_summaries, self.dns_reading = {}, set()

    @staticmethod
    def has_components(instance):
        return getattr(instance, "kind", None) in STARTS and getattr(instance, "state", None) in RUNNING

    def component_target(self, instance):
        host = getattr(instance, "host", LOCAL) or LOCAL
        return (instance.run or instance.name) if host == LOCAL else instance.name

    def component_plan(self, host, instance, start_id, ident_of):
        """The plan's rows of what runs for INSTANCE (below START_ID); IDENT_OF(suffix): a row id."""
        if not self.has_components(instance):
            return []
        known = self.components.get((host, instance.key))
        if known is None or known.get("run") != getattr(instance, "run", None):
            return []
        rows, seen = [], set()
        if known.get("error") is not None:
            error = known["error"]
            text = tr("sandbox-ai on {host} does not report the parts that run (an older version).",
                      host=printable(host)) if isinstance(error, backend.HostTooOld) or "invalid choice" in str(error) \
                else tr("What runs for it could not be read: {error}", error=printable_text(error)[:200])
            ident = ident_of("component\nnote")
            rows.append((start_id, ident, "part", None, note_fields(host, text)))
            return rows
        data = known.get("data") or {}
        if "components" not in data:
            ident = ident_of("component\nnote")
            rows.append((start_id, ident, "part", None, note_fields(host, tr(
                "Its sandbox-ai does not report the parts that run (an older version)."))))
            return rows
        for item in data.get("components") or []:
            if not isinstance(item, dict) or item.get("kind") in ELSEWHERE:
                continue
            suffix = f"component\n{item.get('kind')}\n{item.get('name')}"
            if suffix in seen:
                continue
            seen.add(suffix)
            ident = ident_of(suffix)
            self.component_of[ident] = (instance.key, item)
            tor = tor_view.known(*tor_view.start_of(instance)) if item.get("kind") == "tor" else None
            rows.append((start_id, ident, "part", None, row_fields(host, item, tor)))
        dns = self.dns_summaries.get((host, instance.key))
        line = dns_lists_view.sessions_line(dns["summary"]) if dns and dns.get("run") == getattr(instance, "run", None) \
            else None
        if line is not None:
            ident = ident_of("component\ndns-lists\nhits")
            item = {"kind": "dns-lists", "name": tr("names refused"), "fact": line[0]}
            self.component_of[ident] = (instance.key, item)
            fields = row_fields(host, item)
            fields.update(color="warn", tip="\n".join([line[1], tr("Right-click: the names, one by one. Settings of the "
                                                                 "lists: Activity › DNS blocklists.")]), icon="proxy")
            rows.append((start_id, ident, "part", None, fields))
        return rows

    def wants_components(self, host, instance, row, capped=True):
        """Whether what runs for INSTANCE is read now: its group open (ROW: its row id), the page on the screen, no
        read on its way, the last one older than FRESH seconds (or of another run). CAPPED: not while AT_ONCE reads
        are open (the starts of one host are read together by one command: read_components_all)."""
        if not self.has_components(instance) or (host, instance.key) in self.components_reading:
            return False
        if not self.open_groups.get(row, self.starts_open):
            return False
        room = len(self.components_reading) < AT_ONCE or not capped
        known = self.components.get((host, instance.key))
        if known is None or known.get("run") != getattr(instance, "run", None):
            return room
        wait = FRESH * min(1 + known.get("same", 0), UNCHANGED_FACTOR) if known.get("when") else 0
        return time.monotonic() - known.get("when", 0) >= wait and room

    def parts_batched(self, host):
        """Whether the starts of HOST are read together (`session parts --all`): another host whose sandbox-ai has it."""
        return host != LOCAL and host not in getattr(self, "parts_all_unknown", set()) and \
            callable(getattr(self.sai, "session_parts_all", None))

    def read_components(self, force=False):
        """What runs for each start whose group is open, in the background (see the module's text). The starts of
        another host that are due together are read by one command there (when its sandbox-ai has it), else each by one."""
        if not on_screen(self):
            return
        from .start_tree import row_id
        batched = {}
        for instance in list(getattr(self, "rows", {}).values()):
            host = getattr(instance, "host", LOCAL) or LOCAL
            if force and (host, instance.key) in self.components:
                self.components[(host, instance.key)]["when"] = 0
            row = row_id(host, instance.key)
            if self.parts_batched(host):
                if self.wants_components(host, instance, row, capped=False):
                    batched.setdefault(host, []).append(instance)
            elif self.wants_components(host, instance, row):
                self.read_components_of(host, instance)
        for host, group in batched.items():
            if len(group) >= 2:
                self.read_components_all(host, group)
            else:
                self.read_components_of(host, group[0])

    def read_components_all(self, host, group):
        """What runs for each of GROUP (starts of HOST) by one `session parts --all` there."""
        targets = {}
        for instance in group:
            target = self.component_target(instance)
            if backend.valid_run(str(target or "")):
                targets[instance.key] = (instance, target, getattr(instance, "run", None))
        keys = {(host, key) for key in targets}
        if not keys:
            return
        self.components_reading |= keys

        def done(data, error):
            self.components_reading -= keys
            if isinstance(error, backend.HostTooOld) or error is not None and \
                    re.search(r"unrecognized arguments|invalid choice", str(error)):
                self.parts_all_unknown = {*getattr(self, "parts_all_unknown", set()), host}  # (each by itself then)
                self.show_instances()
                return
            found, failed = data if error is None else ({}, {})
            for instance, target, run in targets.values():
                one = found.get(printable(target)[:80])
                why = error if error is not None else None if one is not None else \
                    ValueError(failed.get(printable(target)[:80]) or "not listed by the host")
                self.finish_components(host, instance, target, run, one, why, redraw=False)
            self.show_instances()
        background(self.sai.session_parts_all, host, owner=self, timeout=240, work=False,
                   what="session parts --all (the Sessions page)", done=done)

    def read_components_of(self, host, instance):
        key, run, target = (host, instance.key), getattr(instance, "run", None), self.component_target(instance)
        if not backend.valid_run(str(target or "")):
            return
        self.components_reading.add(key)

        def done(data, error):
            self.components_reading.discard(key)
            self.finish_components(host, instance, target, run, data, error)
        background(self.sai.session_parts, host, target, owner=self, timeout=180, work=False,
                   what="session parts (the Sessions page)", done=done)

    def finish_components(self, host, instance, target, run, data, error, redraw=True):
        """What runs for INSTANCE was read (DATA) or not (ERROR): kept, the follow-up reads started, the list shown."""
        key = (host, instance.key)
        if error is not None:
            applog.log("INFO", "sandboxes", f"what runs for {printable(target)} on {printable(host)} not read: "
                                            f"{applog.error_text(error)}")
        before = self.components.get(key) or {}
        now = data if error is None else None
        same = before.get("run") == run and before.get("data") == now and \
            str(before.get("error")) == str(error)  # (the same failure again counts as the same too)
        self.components[key] = {"run": run, "data": now, "error": error, "when": time.monotonic(),
                                "same": before.get("same", 0) + 1 if same else 0}
        if error is None and any(isinstance(c, dict) and c.get("kind") == "tor"
                                 for c in (data or {}).get("components") or []):
            self.read_tor_of(host, instance)  # (what its tor says: the Tor part's row)
        if error is None and self.dns_due(key, run, same):
            self.read_dns_of(host, instance)  # (the names a ticked DNS blocklist refused: its row, if any)
        if redraw:
            self.show_instances()

    def dns_due(self, key, run, unchanged):
        """Whether the DNS blocklist hits of the start KEY are read with this read of its parts: when none were read for
        this run yet, when some were found (their count grows), when its parts changed, else every DNS_FRESH seconds."""
        known = self.dns_summaries.get(key)
        if known is None or known.get("run") != run or not unchanged or \
                (known.get("summary") and dns_lists_view.sessions_line(known["summary"]) is not None):
            return True
        return time.monotonic() - known.get("when", 0) >= DNS_FRESH

    def read_tor_of(self, host, instance):
        """What the tor of INSTANCE says of itself (sandbox-ai tor status, read from tor), in the background: the Tor
        part's row shows it when the group is shown again."""
        host_, start = tor_view.start_of(instance)
        if not backend.valid_run(str(start or "")):
            return

        def done(result, error):
            if error is not None or not isinstance(result, tuple):
                return
            tor_view.remember(host_, start, *result)
            self.show_instances()
        background(lambda: tor_view.read(self.sai, host_, start), owner=self, timeout=120, work=False,
                   what="sandbox-ai tor status (the Sessions page)", done=done)

    def read_dns_of(self, host, instance):
        """The names a ticked DNS blocklist refused in INSTANCE's run (sandbox-ai dns-lists hits RUN --json, its summary),
        in the background: the row below its parts shows them when the group is shown again; none, or a sandbox-ai there
        without the command: no row."""
        target = self.component_target(instance)
        key = (host, instance.key)
        if not backend.valid_run(str(target or "")) or key in self.dns_reading or \
                not hasattr(self.sai, "dns_hits"):
            return
        self.dns_reading.add(key)
        run = getattr(instance, "run", None)

        def done(result, error):
            self.dns_reading.discard(key)
            summary = (result or {}).get("summary") if error is None and isinstance(result, dict) else None
            before = (self.dns_summaries.get(key) or {}).get("summary")
            self.dns_summaries[key] = {"run": run, "summary": summary, "when": time.monotonic()}
            if error is not None:
                applog.log("DEBUG", "sandboxes", f"the DNS blocklist hits of {printable(target)} on "
                                                 f"{printable(host)} not read: {applog.error_text(error)}")
            if summary != before:
                self.show_instances()
        background(lambda: self.sai.dns_hits(host, target), owner=self, timeout=120, work=False,
                   what="sandbox-ai dns-lists hits (the Sessions page)", done=done)

    def show_dns_hits(self, instance):
        """The names the DNS blocklists refused in INSTANCE's run, one per line (a window of plain text)."""
        host, target = getattr(instance, "host", LOCAL) or LOCAL, self.component_target(instance)

        def done(result, error):
            if error is not None:
                from .widgets import warn
                warn(self, tr("DNS blocklists"), printable_text(str(error))[:500])
                return
            rows = dns_lists_view.hit_rows(result)
            lines = [dns_lists_view.summary_line(result), ""] + [
                f"{count} ×  {name}  ({list_name}, {category or '?'}; {asker})  {last}"
                for name, list_name, category, asker, count, last, _hit in rows]
            from .widgets import show_text
            show_text(self, tr("DNS blocklists: {run}", run=printable(target)), "\n".join(lines), modal=False)
        background(lambda: self.sai.dns_hits(host, target), owner=self, timeout=120, work=False,
                   what="sandbox-ai dns-lists hits (the Sessions page)", done=done)

    def open_artex_console(self, instance, opener=None):
        """ARTEX's console of INSTANCE (--artex) opened in the desktop's browser, its address, user and password in a
        window to copy from (artex_open: `sandbox-ai artex console START --json` on its host; a start on another host
        through an SSH tunnel the app makes and holds - never a command to copy, user 2026-12-25). Without it the app
        had no way to its password but a terminal (check of ARTEX out of the box, 2026-12-17)."""
        from . import artex_open
        host, target = getattr(instance, "host", LOCAL) or LOCAL, self.component_target(instance)
        artex_open.open_console(self, self.sai, host, target, opener)

    def artex_entry(self, instance):
        """"ARTEX console…" of a start with ARTEX (sandbox-ai list: "artex") - on the right click of its row and of its
        terminal tab (review round 4 of 0.2.84: every command of a list on its right click too); greyed with why while
        it does not run. None without ARTEX."""
        record = getattr(instance, "record", None)
        if not (isinstance(record, dict) and record.get("artex") is True):
            return None
        why = None if getattr(instance, "state", "") == "running" else tr("Only while the session runs.")
        return (tr("ARTEX console…"), why is None, why, lambda: self.open_artex_console(instance))

    def login_entry(self, instance):
        """"Login…" of a Claude start - on the right click of its row and of its terminal tab (user 2026-12-29): the
        login it gets chosen (the central login, the setup token, another session's), shown, asked, given; greyed
        with why while it can take none. None for another agent's start (session_login_switch)."""
        from . import session_login_switch
        return session_login_switch.entry(self, instance)

    # -- a part's row: its right-click --

    def component_at(self, item):
        """(instance, part) of the part row ITEM (one of what runs for a start), else None."""
        from .start_tree import ID_ROLE
        found = self.component_of.get(item.data(0, ID_ROLE)) if item is not None else None
        if found is None:
            return None
        instance = getattr(self, "rows", {}).get(found[0])
        return (instance, found[1]) if instance is not None else None

    def server_at(self, item):
        """(instance, server name) of an MCP server's or helper's row below a start (start_tree.related)."""
        from .start_tree import ID_ROLE, KIND_ROLE
        if item is None or item.data(0, KIND_ROLE) != "part":
            return None
        ident = str(item.data(0, ID_ROLE) or "")
        parts = ident.split("\n")
        # row_id(host, f"{key}\n{kind}\n{name}")
        if len(parts) != 4 or parts[2] not in ("mcp", "helper"):
            return None
        instance = getattr(self, "rows", {}).get(parts[1])
        return (instance, parts[3]) if instance is not None and self.has_components(instance) else None

    def show_part_on_board(self, instance, kind, name=None):
        """Show on the Board: the session's active board with that part selected."""
        request = getattr(self, "board_request", None)
        if request is None:
            return False
        self.log_asked("show-on-board", instance, f"the part {kind} {printable(name or '')}")
        try:
            return request(instance, part=(kind, name))
        except TypeError:  # (a window of an older make: the board without the part selected)
            return request(instance)

    def companion_at(self, item):
        """(instance, agent) of an agent's row beside a start's own (start_tree.related: "companion"), else None."""
        from .start_tree import ID_ROLE, KIND_ROLE
        if item is None or item.data(0, KIND_ROLE) != "part":
            return None
        parts = str(item.data(0, ID_ROLE) or "").split("\n")
        if len(parts) != 4 or parts[2] != "companion" or parts[3] not in backend.AGENTS:
            return None
        instance = getattr(self, "rows", {}).get(parts[1])
        return (instance, parts[3]) if instance is not None else None

    def companion_terminal_why(self, instance, agent):
        """Why the agent AGENT beside INSTANCE's own has no terminal to open now, in the app's words; None: it has.
        Each with its fix from here: a paused start resumed, a stopped kept one resumed by this page's Resume, an
        orphaned one (its supervisor gone) restarted - dead-end round R26: orphaned and stopped were greyed with
        "Only while the session runs." and nothing to press."""
        record = instance.record if isinstance(getattr(instance, "record", None), dict) else {}
        from . import live_fixes
        host = getattr(instance, "host", LOCAL) or LOCAL
        state = getattr(instance, "state", "")
        if state == "paused":  # (its resume is the fix: asked once, then its terminal)
            return live_fixes.reason(tr("Only while the session runs."), host, getattr(instance, "name", None))
        if state == "orphaned" and getattr(instance, "kind", "") == "session":  # (only its restart gives one back)
            from .ui_sessions_data import ORPHANED_WHY
            return live_fixes.reason(tr(ORPHANED_WHY), host, getattr(instance, "name", None), restart=True)
        if state == "stopped" and callable(getattr(self, "stopped_why", None)):
            return self.stopped_why(instance, tr("Only while the session runs."))
        if state != "running":
            return tr("Only while the session runs.")
        if agent not in (record.get("agent_tabs") or []):
            # (a restart as it is gives it its terminal: the one restart question)
            return live_fixes.reason(tr(
                "It has no terminal of its own (started with --no-companion-tabs, or by an older sandbox-ai): "
                "type its name in the session's shell, or restart the session."), host,
                getattr(instance, "name", None) if getattr(instance, "kind", "") == "session" else None, restart=True)
        return None

    def open_companion_terminal(self, instance, agent):
        """The terminal of AGENT beside INSTANCE's own (`sandbox-ai attach NAME --agent AGENT`, here or on its host)
        in a tab of its own: "NAME: Codex"."""
        from .agents_live_view import title as agent_title
        why = self.companion_terminal_why(instance, agent)
        if why is not None:
            from . import live_fixes
            from .widgets import inform
            fix = live_fixes.fix_for(self, why, lambda: self.open_companion_terminal(instance, agent))
            if fix is not None:
                fix()
                return None
            inform(self, tr("Open its terminal"), why)
            return None
        host, name = self.start_host(instance)
        self.log_asked("companion-terminal", instance, agent)
        try:
            argv = self.sai.agent_terminal_argv(host, ["attach", name, "--agent", agent])
        except ValueError as exc:
            from .widgets import warn
            warn(self, tr("Open its terminal"), printable_text(str(exc)))
            return None
        label = f"{printable(name)}: {agent_title(agent)}"
        return self.terminal(argv, label if host == LOCAL else f"{printable(host)}: {label}", embedded=True)

    def part_menu(self, item):
        """The right-click entries of a part's row, or None when ITEM is no part of a running start."""
        from . import board_follow
        companion = self.companion_at(item)
        if companion is not None:  # an agent beside its own: its terminal, its part on the Board
            instance, agent = companion
            why, board_why = self.companion_terminal_why(instance, agent), board_follow.why_not(instance)
            return [(tr("Open its terminal"), why is None, why, lambda: self.open_companion_terminal(instance, agent)),
                    (tr("Show on the Board"), board_why is None, board_why,
                     lambda: self.show_part_on_board(instance, "companion", agent)),
                    None, self.refresh_button]
        found = self.component_at(item)
        server = self.server_at(item) if found is None else None
        if found is None and server is None:
            return None
        if server is not None:
            instance, name = server
            why = board_follow.why_not(instance)
            host = getattr(instance, "host", LOCAL) or LOCAL
            kind = "helper" if name.startswith("helper-") else "mcp"
            return [(tr("Show on the Board"), why is None, why,
                     lambda: self.show_part_on_board(instance, kind, None if kind == "helper" else name)),
                    (tr("Remove now"), True, None, lambda: self.detach_chosen(host, instance.name, name)),
                    None, self.refresh_button]
        instance, part = found
        if part.get("kind") == "dns-lists":  # the names a ticked list refused: not a part of the board
            return [(tr("Show the names…"), True, None, lambda: self.show_dns_hits(instance)), None,
                    self.refresh_button]
        host, kind = getattr(instance, "host", LOCAL) or LOCAL, part.get("kind")
        name, added = str(part.get("name") or ""), part.get("how") == "added"
        run = self.component_target(instance)
        why = board_follow.why_not(instance)
        entries = [(tr("Show on the Board"), why is None, why,
                    lambda: self.show_part_on_board(instance, BOARD_KINDS.get(kind, "agent"),
                                                    name if kind in ("service", "workspace") else None))]
        not_added = tr("Only what was added while it runs is taken out now; the rest goes with a restart.")
        if kind == "browser":
            # Show it, Reconnect, Other browser…, Stop it: the same as a terminal tab's Browser ▸ (browser_entries)
            entries.append((tr("Show its browser"), True, None, lambda: self.open_browser(instance)))
            entries += self.browser_entries(instance)[1:]
        elif kind == "cairn":
            entries.append((tr("Open its board in the sandbox's browser"), True, None,
                            lambda: self.open_browser(instance)))
        elif kind == "artex":
            ended = None if part.get("state") in (None, "running") else \
                printable(part.get("why") or "") or tr("Only while the session runs.")
            entries.append((tr("Open its console…"), ended is None, ended, lambda: self.open_artex_console(instance)))
        elif kind == "tor":
            from . import run_logs
            start = tor_view.start_of(instance)[1]
            entries += [(tr("Tor status…"), True, None,
                         lambda: tor_view.open_window(self, self.sai, host, start, instance.name, instance)),
                        (tr("Tor log"), run_logs.why_not(instance, "tor") is None, run_logs.why_not(instance, "tor"),
                         lambda: self.open_run_log(instance, "tor"))]
        elif kind == "service":  # its logs, a restart, its files (the pcap service's captures): service_tools
            from . import service_tools
            entries += service_tools.entries(self, self.sai, instance, name, part.get("detail"))
            entries.append((tr("Remove now"), added, None if added else not_added,
                            lambda: self.remove_service(instance, name)))
        elif kind == "toolchain":
            entries.append((tr("Remove now"), added, None if added else not_added,
                            lambda: self.detach_toolchain(host, run, name, tr("Remove toolchain from {run}",
                                                                              run=printable(run)))))
        elif kind == "workspace":
            entries.append((tr("Remove now"), added, None if added else not_added,
                            lambda: self.detach_workspace(host, run, name, tr("Remove workspace"))))
        elif kind == "device":
            entries.append((tr("Remove now"), added, None if added else not_added,
                            lambda: self.device_remove_for(host, run, name)))
        elif kind == "kit":
            from .kits_live_view import take_out
            entries.append((tr("Remove now"), added, None if added else not_added,
                            lambda: take_out(self, self.sai, host, instance.name, name,
                                             after=lambda: self.refresh_soon(again=True))))
        return [*entries, None, self.refresh_button]

    def open_component(self, item):
        """Double-click on a part's row: Show on the Board with it selected (an agent beside the start's own: its
        terminal, where it has one)."""
        companion = self.companion_at(item)
        if companion is not None and self.companion_terminal_why(*companion) is None:
            self.open_companion_terminal(*companion)
            return True
        found = self.component_at(item)
        if found is None:
            return False
        instance, part = found
        if part.get("kind") == "dns-lists":
            self.show_dns_hits(instance)
            return True
        if part.get("kind") == "artex":  # its console, not the Board (review round 4 of 0.2.84); not running: why
            if part.get("state") in (None, "running"):
                self.open_artex_console(instance)
            else:
                from .widgets import inform
                inform(self, tr("ARTEX's console"), printable(part.get("why") or "") or tr("Only while the session runs."))
            return True
        from . import board_follow
        if board_follow.why_not(instance) is not None:
            return False
        kind = part.get("kind")
        return self.show_part_on_board(instance, BOARD_KINDS.get(kind, "agent"),
                                       part.get("name") if kind in ("service", "workspace") else None)


def icon_of(name):
    """The QIcon of a part row's ICON field (a Board part kind)."""
    return board_icons.icon(name or "fallback")
