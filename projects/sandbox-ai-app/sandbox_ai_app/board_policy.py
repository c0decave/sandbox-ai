"""Whose administrator policy the Board judges a start by (the user 2026-12-10: "Policy vom jeweiligen HOST, ABER
umstellbar und mit Hinweis, wenn diese differn").

A board for another host used to be checked against THIS machine's policy: an error-level allow_hosts finding could
block a start on a host whose own policy allows it. Now the board's findings (and the Start page, which shows them)
apply the policy of the host the board starts on - `sandbox-ai policy show --json` there, read in the background and
kept per host, never one host's for another - unless the setting policy_source says "local" (this machine's: the old
behaviour). Where the two policies really differ a short note says so, its details in the tooltip, logged once.
The host's own launcher (its dry run) has the last word either way.

BoardPolicy is BoardPage's part of it (policy(), forbidden, the note); the pure helpers are in board.py
(policy_difference, policy_value_text)."""
from __future__ import annotations

import time

from . import applog, backend, board as B
from .files import printable, printable_text
from .i18n import tr
from .widgets import background, plain_label, safe_tooltip

LOCAL = "local"
POLICY_TTL = 300.0  # seconds a policy read on a host is used before the next host read asks again
UNKNOWN_TTL = 60.0  # ... one that could not be read (an older sandbox-ai: updated meanwhile, a host down): sooner
SOURCES = ("host", "local")
NOTE_KEYS = 4  # the keys named in the note's line; the tooltip lists them all


class BoardPolicy:
    def policy_init(self):
        """The state of this part, before anything asks for the policy: {host: what was read}, the host being read,
        what was logged already; the note's label (the page lays it out)."""
        self.host_policies, self.policy_reading, self.policy_logged = {}, None, set()
        self.policy_note = plain_label(role="secondary", selectable=True)
        self.policy_note.hide()
        return self.policy_note

    def policy_source(self):
        """"host" (the default: the policy of the host the board starts on) or "local" (this machine's)."""
        value = backend.setting("policy_source", self.settings())
        return value if value in SOURCES else "host"

    def board_host_name(self):
        """The host the board starts on, LOCAL while the page is not built yet."""
        choice = self.__dict__.get("host_choice")
        return choice.current() if choice is not None else LOCAL

    def applies_local_policy(self):
        """Whether this machine's policy judges the board: a start here, or the setting says so."""
        return self.board_host_name() == LOCAL or self.policy_source() == "local"

    def policy(self):
        """The administrator policy the board's findings apply: this machine's, or that of the board's host as read
        there ({} while it is not read, and where it cannot be: the host's launcher decides at the start)."""
        if self.applies_local_policy():
            return self.policy_data
        entry = self.__dict__.get("host_policies", {}).get(self.board_host_name())
        return entry["policy"] if entry is not None and entry["state"] == "read" else {}

    @property
    def forbidden(self):
        """{option: forbidden value or None} of the policy that applies (the form greys those out)."""
        if self.applies_local_policy():
            return self.local_forbidden
        return backend.forbidden_of(self.policy())

    @forbidden.setter
    def forbidden(self, value):
        """This machine's list (a page of a start here; what the tests of the form set)."""
        self.local_forbidden = value

    # -- reading another host's policy --

    def load_host_policy(self, force=False):
        """Read the policy of the board's host in the background (sandbox-ai policy show --json there), unless it is
        read already and young, or being read (FORCE: the host was just chosen). Always, whichever policy applies:
        the note says where the two differ."""
        host = self.board_host_name()
        if host == LOCAL or self.policy_reading == host:
            return
        entry = self.host_policies.get(host)
        if entry is not None and not force:
            if time.monotonic() - entry["at"] < (POLICY_TTL if entry["state"] != "unknown" else UNKNOWN_TTL):
                return
        self.policy_reading = host

        def done(result, error):
            self.host_policy_read(host, result, error)
        background(self.sai.host_policy, host, timeout=90, done=self.while_alive(done),
                   what=f"reading the administrator's policy of {host} (sandbox-ai policy show)")

    def host_policy_read(self, host, result, error):
        """HOST's policy was read (or not). It is kept under HOST's name, whichever host the board has now: another
        host's is never used for this one; the board is judged again when this host's is the shown one and changed."""
        if self.policy_reading == host:
            self.policy_reading = None
        if error is None and isinstance(result, dict) and isinstance(result.get("policy"), dict):
            error_text = result.get("error")
            entry = {"state": "broken" if error_text else "read", "policy": {} if error_text else result["policy"],
                     "error": printable_text(str(error_text))[:300] if error_text else None,
                     "path": result.get("path")}
        else:
            entry = {"state": "unknown", "policy": {}, "path": None,
                     "error": printable_text(str(error or "no answer"))[:300]}
        entry["at"] = time.monotonic()
        before = self.host_policies.get(host)
        self.host_policies[host] = entry
        if host != self.board_host_name():
            return
        if before is None or (before["state"], before["policy"]) != (entry["state"], entry["policy"]):
            self.policy_applied()
        else:
            self.show_policy_note()

    def policy_applied(self):
        """The policy that judges the board changed (another host chosen, its policy read, the setting): the findings
        are worked out again, the form's greyed-out options too, and the note shown."""
        self.show_policy_note()
        self.refresh()
        self.inspect_timer.start()

    def policy_host_changed(self):
        """Another host chosen: its policy is read (again), its note shown; the findings follow its policy."""
        self.show_policy_note()
        self.load_host_policy(force=True)
        self.refresh()

    def read_again(self):
        """After a fix of what the verdict or the policy's note says (the store unlocked, the host updated): the
        host's policy is read again and the launcher asked again (audit r6 F3: the line stayed)."""
        self.load_host_policy(force=True)
        self.check()

    def policy_source_changed(self):
        """The setting policy_source was changed (Settings): the board is judged by the other policy now."""
        self.load_host_policy()
        self.policy_applied()

    # -- the note --

    def policy_difference_keys(self, host=None):
        """The keys in which the policy of HOST (the board's) differs from this machine's, None while it is not
        read or cannot be."""
        host = host or self.board_host_name()
        entry = self.host_policies.get(host)
        if host == LOCAL or entry is None or entry["state"] != "read":
            return None
        return B.policy_difference(self.policy_data, entry["policy"])

    def policy_note_text(self):
        """(line, tooltip) of the note about the board's host: where its policy differs from this machine's (and which
        one applies), where its launcher refuses its policy file, where it cannot be read (the launcher there
        decides). ("", "") when nothing is to say - the same policy, a start here."""
        host = self.board_host_name()
        entry = self.host_policies.get(host)
        if host == LOCAL or entry is None:
            return "", ""
        name = printable(host)
        if entry["state"] == "broken":
            return (tr("The launcher on {host} refuses its policy file: {error} - no start there runs.", host=name,
                       error=entry["error"]),
                    tr("{path} on {host}: {error}", path=printable(str(entry.get("path") or "")), host=name,
                       error=entry["error"]))
        if entry["state"] == "unknown":
            if self.policy_source() == "local":
                return "", ""
            return (tr("The policy of {host} is not known ({error}): its launcher decides at the start.", host=name,
                       error=entry["error"]),
                    tr("Not read: {error}", error=entry["error"]))
        keys = self.policy_difference_keys(host)
        if not keys:
            return "", ""
        named = ", ".join(keys[:NOTE_KEYS]) + (" …" if len(keys) > NOTE_KEYS else "")
        if self.policy_source() == "local":
            line = tr("The policy of {host} differs from this machine's ({keys}): this machine's is applied "
                      "(Settings), the launcher of {host} decides at the start.", host=name, keys=named)
        else:
            line = tr("The policy of {host} differs from this machine's ({keys}): the host's applies (Settings).",
                      host=name, keys=named)
        rows = [tr("{name}: on {host} {there}; on this machine {here}", name=key, host=name,
                   there=B.policy_value_text(entry["policy"], key), here=B.policy_value_text(self.policy_data, key))
                for key in keys]
        return line, "\n".join(rows)

    def show_policy_note(self):
        """The note under the host's line: shown only when there is something to say; logged once per case."""
        line, details = self.policy_note_text()
        label = self.policy_note
        label.setText(line)
        label.setToolTip(safe_tooltip(details) if details else "")
        label.setVisible(bool(line))
        if line and (self.board_host_name(), line) not in self.policy_logged:
            self.policy_logged.add((self.board_host_name(), line))
            applog.log("INFO", "board_policy", " ".join(line.split()))
        return line
