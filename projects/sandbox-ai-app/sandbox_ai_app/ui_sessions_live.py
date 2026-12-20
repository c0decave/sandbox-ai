"""The Sessions page: what is added to or removed from a running start (devices, toolchains, workspaces, MCP servers, limits, network) and Resume."""
from __future__ import annotations

import re

from PySide6.QtWidgets import QDialog, QInputDialog

from . import applog, backend, board_follow, device_picker as DP, drafts, host_shell, stop_keep, widgets
from .reviews import home_review, restorable_paths, REVIEW_PATHS, review_refusal
from .host_choice import on_host
from .widgets import outcome
from .files import printable, printable_text
from .i18n import tr
from .lazy import lazy

from .ui_common import alive, LOCAL
from .ui_dialogs import (
    blocked_copy, DNS_ONLY_NOTE, given_network, HELPER_TITLES, LiveMcpDialog, ResumeDialog, workspace_label,
)
from .ui_sessions_data import ACTION_TITLES, ACTIVE_STATES, BULK_ACTIONS
from .ui_hooks import ask_first, background, inform, report, short_notice, warn, late

lazy(globals(), "McpCopyDialog", ".mcp_copy_view")
lazy(globals(), "copy_question", ".mcp_copy_view")


class SessionLiveMixin:
    """The Sessions page's live additions and removals (devices, toolchains, workspaces, MCP servers), limits, network and Resume."""

    # -- devices and limits --

    def load_devices(self):
        """The devices and workspaces added to the selected sandbox during its run (in the background): their lines
        below the list change only with what they say - the page reads them at each refresh, and emptied first, they
        blinked every few seconds (the user 2026-11-24); nothing added: no line (only news is shown)."""
        instance = self.current()
        run = instance.run if instance and getattr(instance, "host", "local") == "local" else None
        self.devices_token += 1
        token = self.devices_token
        host = getattr(instance, "host", LOCAL) if instance is not None else LOCAL
        key = getattr(instance, "key", None)
        if key != getattr(self, "devices_of", None):  # another start: the lines of the one before go at once
            self.devices_of = key
            self.show_added(self.devices_label, "")
            self.show_added(self.workspaces_label, "")
        if host != LOCAL and instance.state in ("running", "paused") and backend.valid_run(instance.name) and \
                self.stale(instance) is None:
            # What was added there during the run, as that host lists it (devices|workspace list NAME --json there).
            self.added, self.added_workspaces = [], []
            name = instance.name
            background(self.sai.host_devices_added, host, name, timeout=90,
                       done=lambda found, error: self.devices_loaded(token, [label for _, label in found or []], None)
                       if error is None else None)
            background(self.sai.host_workspaces, host, name, timeout=90,
                       done=lambda found, error: self.workspaces_loaded(token, found, None) if error is None else None)
            return
        if not run:
            self.added, self.added_workspaces = [], []
            self.show_added(self.devices_label, "")
            self.show_added(self.workspaces_label, "")
            return
        background(self.sai.devices_added, run, timeout=30,
                   done=lambda found, error: self.devices_loaded(token, found, error))
        background(self.sai.workspaces, run, timeout=30,
                   done=lambda found, error: self.workspaces_loaded(token, found, error))

    @staticmethod
    def show_added(label, text):
        """LABEL says TEXT (set only when it changes: no repaint for the same words), hidden while it says nothing."""
        if label.text() != text:
            label.setText(text)
        label.setVisible(bool(text))

    def workspaces_loaded(self, token, found, error):
        if token != self.devices_token:
            return
        entries = list(found or []) if error is None else []
        instance = self.current()
        if getattr(instance, "host", LOCAL) != LOCAL:  # a host's: shown, never what Remove… acts on here
            added = [e for e in entries if e.get("source") == "added"]
            self.show_added(self.workspaces_label, tr(
                "Workspaces added during the run on {host}: {list}", host=printable(instance.host),
                list=", ".join(map(workspace_label, added))) if added else "")
            return
        self.added_workspaces = [e for e in entries if e.get("source") == "added"]
        if isinstance(error, (AttributeError, ImportError)):
            self.show_added(self.workspaces_label, tr("This sandbox-ai version cannot add workspaces during a run."))
            return
        def shown(entry):
            note = entry.get("note") if isinstance(entry.get("note"), str) else ""  # what sandbox-ai says of it
            return workspace_label(entry) + (f": {printable(note)[:300]}" if note else "")
        self.show_added(self.workspaces_label, tr("Workspaces added during the run: {list}",
                                                  list=", ".join(map(shown, self.added_workspaces)))
                        if self.added_workspaces else "")

    def devices_loaded(self, token, found, error):
        if token != self.devices_token:
            return
        instance = self.current()
        if getattr(instance, "host", LOCAL) != LOCAL:  # a host's: shown, never what Remove device acts on here
            found = list(found or [])
            self.show_added(self.devices_label, tr("Added during the run on {host}: {list}",
                                                   host=printable(instance.host), list=", ".join(map(printable, found)))
                            if found else "")
            return
        self.added = list(found or []) if error is None else []
        if isinstance(error, AttributeError):
            self.show_added(self.devices_label, tr("This sandbox-ai version cannot change devices during a run."))
        else:
            self.show_added(self.devices_label, tr("Added during the run: {list}",
                                                   list=", ".join(map(printable, self.added))) if self.added else "")

    def on_host(self, host, method, *args):
        """METHOD(*ARGS) for a sandbox of HOST, to run in the background (another host: host=HOST)."""
        return (lambda: method(*args)) if host == "local" else (lambda: method(*args, host=host))

    def add_device(self):
        target = self.target()
        if not target:
            return
        host, run = target

        def read():  # in the background: the devices of the run's host, this machine's /dev, what the run has already
            candidates = self.sai.device_candidates() if host == LOCAL else []  # (another host's /dev: its scan only)
            try:
                scanned, problem = DP.scan(self.sai, host), None
            except Exception as exc:  # noqa: BLE001 - said in the dialog; a path may still be typed
                scanned, problem = [], exc
            try:
                added = self.sai.devices_added(run) if host == LOCAL else \
                    [label for _, label in self.sai.host_devices_added(host, run)]
            except (AttributeError, ImportError, ValueError, OSError):  # an older sandbox-ai, no answer: not said
                added = None
            try:
                listing = self.sai.devices_listed(run, host)
            except (ValueError, OSError):  # (not read: nothing greyed out for it; devices add says it)
                listing = []
            return candidates, added, {"scanned": scanned, "problem": problem, "listing": listing}
        background(read, owner=self, source=self.run_buttons, timeout=120,
                   done=lambda found, error: self.choose_device(run, *(found if error is None else ([], None, {})),
                                                                host=host))

    def choose_device(self, run, candidates, added=None, found=None, host="local"):
        self.update_buttons()
        remote = host != "local"
        key = ("device", host, run)  # a path typed and not sent: filled in again (drafts.py)
        dialog = late("DeviceDialog")(self, candidates, tr("Add device to {run} on {host}", run=printable(run),
                                                   host=printable(host)) if remote else None, added=added, draft=key,
                              host=host, **(found or {}))
        if widgets.exec_dropped(dialog) != QDialog.DialogCode.Accepted or not dialog.path():
            return
        self.device_for(host, run, dialog.path())

    def device_for(self, host, run, path):
        """The device PATH for RUN on HOST, chosen (in Add device…'s dialog, or the Board's Add now): asked as Add
        device… asks - this machine's after the launcher's own notes on it."""
        remote = host != "local"
        key = ("device", host, run)
        if remote:
            if not backend.valid_device(path):
                warn(self, tr("Not added"), tr("A device is a path under /dev/, or usb:VENDOR:PRODUCT[:SERIAL]."))
                return
            title = tr("Add device on {host}", host=printable(host))
            if ask_first(self, "device-add", title, tr("Give {path} of {host} to {run} until it ends? Devices weaken "
                                                       "the isolation; sandbox-ai there checks the device as at a "
                                                       "start.", path=printable(path), host=printable(host),
                                                       run=printable(run)), tr("Add")):
                background(self.on_host(host, self.sai.add_device, run, path), owner=self, source=self.run_buttons,
                           work=True, timeout=150,
                           done=lambda result, error: self.device_done(title, result, error, draft=key))
            return
        background(self.sai.device_check, path, owner=self, source=self.run_buttons, timeout=30,
                   done=lambda result, error: self.confirm_device(run, path, result, error))

    def confirm_device(self, run, path, result, error):
        """The launcher's own notes on the device (what it exposes, udev, Bluetooth) before it is added."""
        self.update_buttons()
        if error is not None:
            warn(self, tr("Not added"), printable_text(error))
            return
        resolved, notes = result
        text = "\n".join([tr("Give {path} to {run} until it ends? Devices weaken the isolation.",
                             path=printable(resolved), run=printable(run)), ""] + [printable(n) for n in notes])
        if ask_first(self, "device-add", tr("Add device"), text, tr("Add")):
            background(self.sai.add_device, run, path, owner=self, work=True, source=self.run_buttons, timeout=150,
                       done=lambda result, error: self.device_done(tr("Add device"), result, error,
                                                                   draft=("device", LOCAL, run)))

    def remove_device(self):
        target = self.target()
        if not target:
            return
        host, run = target
        if host != "local":  # what was added there, as that host lists it (devices list RUN --json): chosen from
            title = tr("Remove device from {run} on {host}", run=printable(run), host=printable(host))
            background(self.sai.host_devices_added, host, run, owner=self, source=self.run_buttons, timeout=90,
                       done=lambda found, error: self.remote_devices_listed(host, run, title, found, error))
            return
        if not self.added:
            short_notice(self, tr("Remove device"), tr("No device was added to {run} during its run (devices given "
                                                       "at the start stay).", run=printable(run)))
            return
        path = self.added[0]
        if len(self.added) > 1:
            path, ok = QInputDialog.getItem(self, tr("Remove device"), tr("Device"), self.added, 0, False)
            if not ok:
                return
        self.device_remove_for(host, run, path)

    def device_remove_for(self, host, run, path):
        """The device PATH added to RUN during its run taken back (Remove device…, the Board's Remove now); another
        host's by the id that host lists for it."""
        if host == "local":
            background(self.sai.remove_device, run, path, owner=self, work=True, source=self.run_buttons, timeout=150,
                       done=lambda result, error: self.device_done(tr("Remove device"), result, error))
            return
        title = tr("Remove device from {run} on {host}", run=printable(run), host=printable(host))
        background(self.sai.host_devices_added, host, run, owner=self, source=self.run_buttons, timeout=90,
                   done=lambda found, error: self.remote_devices_listed(
                       host, run, title, [(ident, label) for ident, label in found or [] if str(path) in str(label)]
                       if error is None else found, error))

    def remote_devices_listed(self, host, run, title, found, error):
        """The devices added to RUN on HOST, read there: one is removed by its id (the one there is, or the one
        chosen)."""
        self.update_buttons()
        if error is not None:
            warn(self, title, tr("What was added there could not be read: {error}", error=printable_text(error)[:500]),
                 modal=False)
            return
        if not found:
            short_notice(self, title, tr("No device was added to {run} during its run (devices given at the start "
                                         "stay).", run=printable(run)))
            return
        ident = found[0][0]
        if len(found) > 1:
            labels = [label for _, label in found]
            choice, ok = QInputDialog.getItem(self, title, tr("Device"), labels, 0, False)
            if not ok:
                return
            ident = found[labels.index(choice)][0]
        background(self.on_host(host, self.sai.remove_device, run, ident), owner=self, source=self.run_buttons,
                   work=True, timeout=150, done=lambda result, error_: self.device_done(title, result, error_))

    def device_done(self, title, result, error, draft=None):
        """What a change of the devices or workspaces did; taken, the DRAFT it was typed in is done with."""
        if draft is not None and outcome(result, error)[0] == 0:
            drafts.drop(draft)
        report(self, title, result, error)
        self.update_buttons()
        self.load_devices()

    # -- build toolchains of a running sandbox (sandbox-ai toolchain attach, detach) --

    def add_toolchain(self):
        """Add toolchain…: the store and the signed catalog of the run's host and what the run has already (in the
        background), then the choice."""
        target = self.target()
        if not target:
            return
        self.toolchain_for(*target)

    def toolchain_for(self, host, run, value=None):
        """Add toolchain… for RUN on HOST; VALUE (the Board's Add now: NAME or NAME@VERSION) chosen already - its
        questions as after the choice."""

        def read():
            found = self.sai.host_toolchains(host)
            try:
                have = self.sai.toolchains_of_run(run, host)
            except (ValueError, OSError):
                have = []
            return found, [row["name"] for row in have]
        background(read, owner=self, source=self.run_buttons, timeout=150,
                   done=lambda result, error: self.choose_toolchain(host, run, result, error, value))

    def choose_toolchain(self, host, run, result, error, value=None):
        self.update_buttons()
        title = tr("Add toolchain to {run} on {host}", run=printable(run), host=printable(host)) if host != "local" \
            else tr("Add toolchain to {run}", run=printable(run))
        if error is not None:
            warn(self, title, printable_text(str(error)))
            return
        found, have = result
        # every version of a toolchain not attached (one version of a toolchain per sandbox): the store's, then the
        # signed catalog's others, each by what `toolchain attach` and `add` take for it (jdk, jdk@17)
        choices = backend.toolchain_choices(found, attached=set(have))
        if not choices:
            inform(self, title, tr("Every toolchain of the store is attached to it already.") if found["installed"]
                   else tr("No toolchain is in the store, and the signed catalog offers none ({problem}). In a "
                           "terminal: sandbox-ai toolchain catalog", problem=found.get("problem") or tr("it is empty")))
            return
        labels = {}
        for choice in choices:
            row = choice["row"]
            label = tr("{name} {version}: {commands}", name=choice["name"], version=printable(row["version"]),
                       commands=printable(", ".join(row.get("commands") or [])[:80])) if choice["stored"] else \
                tr("{name} {version} (built on this machine from its publisher's downloads first: a licence to "
                   "accept)", name=choice["name"], version=printable(row["version"])) \
                if backend.license_terms(row) else \
                tr("{name} {version} (downloaded from the signed catalog first)", name=choice["name"],
                   version=printable(row["version"]))
            labels[label] = choice
        if value is not None:  # (chosen on the Board: NAME or NAME@VERSION; another version of it is none)
            choice = next((c for c in choices if value in (c["value"], c["name"])), None)
            if choice is None:
                inform(self, title, tr("{name} is not offered for {run}: it is attached already, or neither its "
                                       "host's store nor the signed catalog has it.", name=printable(value),
                                       run=printable(run)))
                return
            labels = {"": choice}
        else:
            chosen, ok = QInputDialog.getItem(self, title, tr("Toolchain"), list(labels), 0, False)
            if not ok or chosen not in labels:
                return
            choice = labels[chosen]
        name, value, row, download = choice["name"], choice["value"], choice["row"], not choice["stored"]
        opens = [*(row.get("hosts") or []), *(f"--allow-{preset}" for preset in row.get("allow") or [])]
        text = tr("Mount {name} read-only into {run} at /opt/toolchains/{name}? Its commands are on the agent's "
                  "PATH from then on.", name=name, run=printable(run))
        if opens:
            text += "\n\n" + tr("Its registries are opened for the run: {hosts} (not in the security modes high and "
                                "paranoid).", hosts=printable(", ".join(opens)))
        terms = backend.license_terms(row) if download else None
        if download and terms:
            text += "\n\n" + tr("It is built in the store first from {by}'s downloads ({size} MiB, each checked "
                                "against the signed catalog's recipe); its licence is asked next.", by=terms["by"],
                                size=int((row.get("size") or 0) / (1 << 20)))
        elif download:
            text += "\n\n" + tr("It is downloaded from the signed catalog into the store first ({size} MiB).",
                                size=int((row.get("size") or 0) / (1 << 20)))
        if not ask_first(self, "toolchain-add", title, text, tr("Add")):
            return
        # A license is the human's to accept: a question of its own, No its default; only then its option is given.
        if terms and not widgets.accept_license(self, tr("The toolchain {name}", name=name), terms):
            return

        def work():
            if download:
                status, out, err = self.sai.toolchain_add(value, host=host, accept=terms["option"] if terms else None)
                if status != 0:
                    return status, out, err
            return self.sai.toolchain_attach(run, value, host=host)
        background(work, owner=self, source=self.run_buttons, work=True, timeout=3900,
                   done=lambda result, error: self.device_done(title, result, error))

    def remove_toolchain(self):
        """Remove toolchain…: one attached during the run, chosen from what its host lists."""
        target = self.target()
        if not target:
            return
        host, run = target
        background(lambda: self.sai.toolchains_of_run(run, host), owner=self, source=self.run_buttons, timeout=90,
                   done=lambda found, error: self.choose_toolchain_removal(host, run, found, error))

    def choose_toolchain_removal(self, host, run, found, error, force=False, name=None):
        self.update_buttons()
        title = tr("Remove toolchain from {run}", run=printable(run))
        if error is not None:
            warn(self, title, printable_text(str(error)))
            return
        added = [row["name"] for row in found if row.get("source") == "added"]
        if not added:
            short_notice(self, title, tr("No toolchain was attached to {run} during its run (toolchains given at "
                                         "the start stay).", run=printable(run)))
            return
        name = added[0]
        if len(added) > 1:
            name, ok = QInputDialog.getItem(self, title, tr("Toolchain"), added, 0, False)
            if not ok or name not in added:
                return
        self.detach_toolchain(host, run, name, title)

    def detach_toolchain(self, host, run, name, title, force=False):
        def done(result, error):
            status, out, err = outcome(result, error)
            if status != 0 and not force and "--force" in (out + err) and ask_first(
                    self, "toolchain-force", title, tr("{name} is still in use in {run}: a program of it runs or has "
                                                       "one of its files open. Detach it anyway? What is open stays "
                                                       "usable until it is closed.", name=name, run=printable(run)),
                    tr("Detach anyway")):
                self.detach_toolchain(host, run, name, title, force=True)
                return
            self.device_done(title, result, error)
        background(lambda: self.sai.toolchain_detach(run, name, host=host, force=force), owner=self,
                   source=self.run_buttons, work=True, timeout=180, done=done)

    def add_workspace(self):
        """Add workspace…: what the run has been given already (`workspace list` on its host, in the background),
        then the dialog."""
        target = self.target()
        if not target:
            return
        self.add_workspace_for(*target)

    def target_of(self, instance):
        """(host, run) of the running start INSTANCE as target() names a selected one; None when it does not run."""
        if instance is None:
            return None
        if getattr(instance, "host", "local") != "local":
            ok = instance.state in ("running", "paused") and backend.valid_run(instance.name)
            return (instance.host, instance.name) if ok else None
        return ("local", instance.run) if instance.run and instance.state in ("running", "paused") else None

    def add_workspace_for(self, host, run, path=None):
        """Add workspace… for RUN on HOST (the Terminals tab menu's Add folder…, the Files page's Add to a running
        session…: PATH filled in): what it has been given already read first, then the dialog."""

        def read():
            try:
                found = self.sai.workspaces(run) if host == LOCAL else self.sai.host_workspaces(host, run)
            except (AttributeError, ImportError, ValueError, OSError):  # an older sandbox-ai, no answer: not said
                return None
            return [entry for entry in found or [] if entry.get("source") == "added"]
        background(read, owner=self, source=self.run_buttons, timeout=120,
                   done=lambda added, error: self.workspace_dialog(host, run, added if error is None else None, path))

    def workspace_dialog(self, host, run, added, path=None):
        self.update_buttons()
        remote = host != "local"
        key = ("workspace", host, run)  # what was typed and not sent: filled in again (drafts.py)
        dialog = late("WorkspaceDialog")(self, run, host=host, added=added, draft=key)
        if path:  # (chosen in the Files page: that folder, its name and read-only still to choose)
            dialog.edit.setText(str(path))
        if widgets.exec_dropped(dialog) != QDialog.DialogCode.Accepted or not dialog.directory():
            return
        directory, read_only = dialog.directory(), dialog.read_only.isChecked()
        name = dialog.name()
        remote_folder = backend.valid_remote(directory)
        if not backend.valid_directory(directory) and not remote_folder:
            warn(self, tr("Not added"), tr("Give the folder or file as an absolute path (or a folder of another "
                                           "machine: sshfs://user@machine/path)."))
            return
        if name and not backend.valid_workspace_name(name):
            warn(self, tr("Not added"), tr("A name is 1-64 letters, digits, _ . -, starting with a letter or digit."))
            return
        title = tr("Add workspace on {host}", host=printable(host)) if remote else tr("Add workspace")
        if not ask_first(self, "workspace-writable", title, tr(
                "Let {run} change the files of {path} until it ends? It is a folder of another machine, mounted with "
                "sshfs; the agent writes and deletes there, on that machine.", run=printable(run),
                path=printable(directory)) if remote_folder else tr(
                "Let {run} change {path} on {host} until it ends? The agent can write, delete and run there.",
                run=printable(run), path=printable(directory), host=printable(host)) if remote else tr(
                "Let {run} change {path} until it ends? The agent can write, delete and run there.",
                run=printable(run), path=printable(directory)), tr("Add"), detail={"read_only": read_only}):
            return
        background(self.on_host(host, self.sai.add_workspace, run, directory, read_only, *([name] if name else [])),
                   owner=self, work=True, source=self.run_buttons, timeout=150,
                   done=lambda result, error: self.workspace_added(title, result, error, draft=key))

    def workspace_added(self, title, result, error, draft=None):
        """The outcome of `sandbox-ai workspace add`: added with a warning (a folder you chose with a risk: HOME,
        sandbox-ai's own folders, a kernel tree...) is shown as a warning that stays, with what the launcher said;
        else as any change of a running sandbox (device_done)."""
        from . import board as B
        status, out, err = outcome(result, error)
        said = B.launcher_warnings(f"{err}\n{out}") if status == 0 else []
        if not said:
            self.device_done(title, result, error, draft=draft)
            return
        drafts.drop(draft)
        warn(self, title, B.path_warnings(said) + "\n\n" + printable_text(out.strip()), modal=False)
        self.update_buttons()
        self.load_devices()

    def remove_workspace(self):
        target = self.target()
        if not target:
            return
        host, run = target
        if host != "local":  # what was added there, as that host lists it (workspace list RUN --json): chosen from
            title = tr("Remove workspace from {run} on {host}", run=printable(run), host=printable(host))
            background(self.sai.host_workspaces, host, run, owner=self, source=self.run_buttons, timeout=90,
                       done=lambda found, error: self.choose_workspace(host, run, title, found, error))
            return
        self.choose_workspace("local", run, tr("Remove workspace"), self.added_workspaces, None)

    def choose_workspace(self, host, run, title, entries, error):
        """One of the workspaces added to RUN (on HOST) during its run is taken back: the one there is, or the one
        chosen."""
        self.update_buttons()
        if error is not None:
            warn(self, title, tr("What was added there could not be read: {error}", error=printable_text(error)[:500]),
                 modal=False)
            return
        added = [e for e in entries or [] if e.get("source") == "added"]
        if not added:
            short_notice(self, title, tr("No workspace was added to {run} during its run (those of the start stay).",
                                         run=printable(run)))
            return
        choices = [workspace_label(e) for e in added]
        index = 0
        if len(choices) > 1:
            choice, ok = QInputDialog.getItem(self, title, tr("Workspace"), choices, 0, False)
            if not ok:
                return
            index = choices.index(choice)
        entry = added[index]
        self.detach_workspace(host, run, entry.get("sandbox") or entry.get("host"), title)

    def detach_workspace(self, host, run, target, title):
        """`sandbox-ai workspace remove RUN TARGET` (on HOST). Refused, sandbox-ai says why (a process uses it, the
        agent took a copy into a namespace of its own, copies cannot be looked for); where it offers --force, its own
        words are in the question whether to detach it anyway."""
        if not backend.valid_directory(target) and not backend.valid_run(str(target)):
            warn(self, title, tr("Give the folder as an absolute path, or its name under /workspaces."))
            return

        def done(result, error):
            status, out, err = outcome(result, error)
            refusal = printable_text((err or out).strip())[-1500:]
            if status != 0 and "--force" in (err or "") and ask_first(
                    self, "workspace-force", title, tr("sandbox-ai did not remove {path} from {run}:\n\n{reason}\n\n"
                                                       "Detach it anyway? Whatever is open there stays usable until "
                                                       "it is closed; a restart takes it away for sure.",
                                                       path=printable(target), run=printable(run), reason=refusal),
                    tr("Detach")):
                background(self.on_host(host, self.sai.remove_workspace, run, target, True), owner=self, work=True,
                           source=self.run_buttons, timeout=150, done=lambda r, e: self.device_done(title, r, e))
                return
            self.device_done(title, result, error)
        background(self.on_host(host, self.sai.remove_workspace, run, target, False), owner=self, work=True,
                   source=self.run_buttons, timeout=150, done=done)

    # -- MCP servers while it runs (sandbox-ai mcp attach|detach … --live) --

    def live_start(self):
        """(host, start name, instance) of the selected running kept start, as `sandbox-ai mcp attach START` takes
        it there; None, said, when none is selected."""
        instance = self.current()
        if instance is None or instance.kind != "session" or instance.state != "running":
            widgets.inform(self, tr("Sessions"), tr("Select a running kept start (a session) first."))
            return None
        host, name = self.start_host(instance)
        if not backend.valid_run(name):
            warn(self, tr("Sessions"), tr("Not a start's name: {ident}", ident=printable(name)[:60]))
            return None
        return host, name, instance

    def add_mcp(self):
        """Add MCP server…: the servers defined on the start's host (`sandbox-ai mcp list` there, in the background),
        then the dialog, asked first (mcp-attach), then `mcp attach … --live` and what sandbox-ai says of it - with
        the offer to restart the agent where it needs one to see the server."""
        target = self.live_start()
        if not target:
            return
        host, name, instance = target
        self.log_asked("add MCP server (live)", instance)
        background(self.sai.host_mcp_servers, host, owner=self, source=self.run_buttons, timeout=90,
                   done=lambda rows, error: self.choose_live_mcp(host, name, instance.agent, rows, error,
                                                                 attached=self.live_servers(instance)))

    def choose_live_mcp(self, host, start, agent, rows, error, attached=()):
        self.update_buttons()
        servers = [(row[0], row[1]) for row in rows or []] if error is None else []
        dialog = LiveMcpDialog(self, start, host, servers, agent, problem=None if error is None else str(error),
                               attached=attached)
        if widgets.exec_dropped(dialog) != QDialog.DialogCode.Accepted:
            return
        kind, value = dialog.value()
        if kind == "copy":
            self.copy_mcp(host, start)
            return
        self.mcp_for(host, start, kind, value, dialog.folder_value())

    def mcp_for(self, host, start, kind, value, folder=""):
        """The MCP server (KIND "server") or helper agent (KIND "helper") VALUE for the running START on HOST, chosen
        (in Add MCP server…'s dialog, or the Board's Add now): asked first (mcp-attach), then `mcp attach … --live`."""
        server, helper = (value, None) if kind == "server" else (None, value)
        applog.log("INFO", "sandboxes", f"add MCP server (live) to {printable(start)} on {printable(host)}: "
                   f"{'server' if server else 'helper'} {printable(value)} chosen")
        what = tr("the MCP server {name}", name=printable(value)) if server else \
            tr("{agent} as a helper", agent=HELPER_TITLES.get(value, printable(value)))
        title = tr("Add MCP server on {host}", host=printable(host)) if host != LOCAL else tr("Add MCP server")
        try:
            backend.mcp_live_args(start, server, helper, mount=folder)
        except ValueError as exc:
            warn(self, title, printable_text(exc))
            return
        where = tr("On {host}: ", host=printable(host)) if host != LOCAL else ""
        if not ask_first(self, "mcp-attach", title, where + tr(
                "Give {start} the tools of {what} now, while it runs, and at its later starts?", start=printable(start),
                what=what), tr("Attach")):
            return
        background(lambda: self.sai.host_mcp_attach_live(host, start, server, helper, folder), owner=self, work=True,
                   source=self.run_buttons,
                   timeout=630, done=lambda result, error_: self.live_mcp_done(host, start, title, result, error_))

    def copy_mcp(self, host, start):
        """From another host…: a server of another host chosen and checked (McpCopyDialog), asked first (mcp-copy;
        mcp-replace too where one of that name is replaced), then copied to HOST and attached to the running START
        there (`sandbox-ai mcp copy ... --attach START`, run here: it reaches both hosts)."""
        dialog = McpCopyDialog(self, self.sai, host, start)
        if widgets.exec_dropped(dialog) != QDialog.DialogCode.Accepted:
            return
        source, name, choices = dialog.values()
        title = tr("Add MCP server on {host}", host=printable(host)) if host != LOCAL else tr("Add MCP server")
        applog.log("INFO", "sandboxes", f"add MCP server (live) to {printable(start)} on {printable(host)}: "
                   f"{printable(name)} of {printable(source)} chosen to copy")
        if not ask_first(self, "mcp-copy", title, copy_question(source, name, host, start, choices), tr("Copy and add")):
            return
        if choices.get("replace") and not ask_first(self, "mcp-replace", title, tr(
                "An MCP server {name} is there already: replace its definition for every start that uses it?",
                name=printable(choices.get("as_name") or name)), tr("Replace")):
            return
        background(lambda: self.sai.host_mcp_copy(source, host, [name], dry_run=False, attach=start, **choices),
                   owner=self, work=True, source=self.run_buttons, timeout=3700,
                   done=lambda result, error: self.mcp_copied(host, start, title, result, error))

    def mcp_copied(self, host, start, title, result, error):
        """What the copy said; attached: as an attach says it (the offer to restart the agent where it needs one)."""
        self.update_buttons()
        self.after_live_change(host)
        if error is None and blocked_copy(result):
            from .mcp_copy_view import plan_lines
            warn(self, title, tr("Not copied: {reason}", reason="\n".join(plan_lines(result))[:3000]), modal=False)
            return
        attached = ((result or {}).get("attached") or [{}]) if error is None else [{}]
        applog.log("INFO" if error is None else "WARNING", "sandboxes", f"copy MCP server to {printable(start)} on "
                   f"{printable(host)}: " + ("copied" if error is None else f"not copied: {applog.error_text(error)}"))
        if error is not None:
            warn(self, title, tr("Not copied: {reason}", reason=printable_text(error)[:1500]), modal=False)
            return
        first = attached[0] if attached and isinstance(attached[0], dict) else {}
        if first.get("error"):
            warn(self, title, tr("Copied, but not attached to {start}: {reason}", start=printable(start),
                                 reason=printable_text(first["error"])[:1500]), modal=False)
            return
        self.live_mcp_done(host, start, title, first, None)

    def live_mcp_done(self, host, start, title, result, error):
        """What sandbox-ai said of the attach, as it said it; where the agent needs (or may need) a restart to see
        the server, the offer to restart it now: inside its sandbox where sandbox-ai says that gives it the server
        (restart_in_place: `sandbox-ai kits restart-agent START`, asked as agent-restart - the sandbox goes on), else
        the restart of the whole start that keeps its session (`sandbox-ai resume START --restart`, asked as
        start-restart), said as such before anything is done. Reported live: a Codex session given a server while it
        ran ended with exit status 143 - the only restart offered was resume --restart, and it said "the conversation
        goes on" of a sandbox that ended."""
        self.update_buttons()
        self.after_live_change(host)
        applog.log("INFO" if error is None else "WARNING", "sandboxes", f"add MCP server (live) to {printable(start)} "
                   f"on {printable(host)}: " + (f"attached, agent restart {result.get('agent_restart') or 'not needed'}"
                                               if error is None else f"not attached: {applog.error_text(error)}"))
        if error is not None:
            warn(self, title, tr("The MCP server was not attached: {reason}", reason=printable_text(error)[:1500]), modal=False)
            return
        text = "\n\n".join([result.get("message") or "", *result.get("notes", [])]).strip()
        if result.get("agent_restart") in ("required", "maybe"):
            hint = tr("Codex and OpenCode see a new server only after a restart.") \
                if result.get("agent_restart") == "required" else tr("If /mcp does not list it, restart the agent.")
            if result.get("restart_in_place") is True:
                if ask_first(self, "agent-restart", title, text + "\n\n" + hint + " " + tr(
                        "Start the agent again inside its sandbox now (sandbox-ai kits restart-agent {start})? What it "
                        "does now ends; its conversation continues, the sandbox, its network and MCP servers stay.",
                        start=printable(start)), tr("Start the agent again")):
                    # (kits restart-agent: its agent again in its tmux window, the sandbox goes on)
                    from .kits_live_view import restarted
                    background(lambda: self.sai.host_agent_restart(host, start), owner=self, work=True,
                               source=self.run_buttons, timeout=150,
                               done=lambda done_, failed: (restarted(self, title, done_, failed),
                                                           self.after_live_change(host)))
                return
            if ask_first(self, "start-restart", title, text + "\n\n" + hint + " " + tr(
                    "The agent of {start} cannot be started again inside its sandbox so that it sees the server: the "
                    "whole start is restarted instead (sandbox-ai resume {start} --restart) - its sandbox ends and "
                    "starts again, its HOME and conversation are kept, the conversation continues.",
                    start=printable(start)), tr("Restart the start (its sandbox starts again)")):
                self.restart_agent(host, start, title)
            return
        short_notice(self, title, text)

    def restart_agent(self, host, start, title):
        """`sandbox-ai resume START --restart` on HOST: the whole start again (its sandbox ends and starts anew, its HOME
        and conversation kept), then attached in the app again - the tab that showed it ended with its sandbox (exit
        status 143), and a restart from here is no tab's own, so nothing else brings it back."""
        current = self.current()
        instance = current if current is not None and getattr(current, "host", LOCAL) == host and \
            start in (current.name, getattr(current, "session", None)) else None

        def done(result, error):
            self.command_done(title, result, error)
            self.after_live_change(host)
            if instance is not None and outcome(result, error)[0] == 0:
                self.session("attach-app", instance)

        def restart_with(again):
            if self.secrets_first(host, start, lambda: restart_with(again)):
                return  # (the secrets its saved options name that the host lacks: asked about first)
            args = backend.resume_args(start, restart=True, again=again)
            background(lambda: self.sai.host_run(host, *args, timeout=300), owner=self, work=True,
                       source=self.run_buttons, timeout=330, done=done)
        # (no terminal to ask on: what the run released for the run is asked about here, the answer goes on)
        stop_keep.again_before(self, self.sai, host, start, restart_with, source=self.run_buttons,
                               runner=background, kept=True)

    def after_live_change(self, host):
        """The start's rows are read again: the server it reaches now shows below it."""
        self.refresh_soon(again=True)
        if host != LOCAL:
            self.refresh_remote([host])

    def live_servers(self, instance):
        """The MCP servers INSTANCE reaches now (run.json's mcp_servers, `sandbox-ai list`'s mcp_running)."""
        from .start_tree import reached
        return [name for name, now in reached(instance) if now]

    def add_kits(self):
        """Add skills/plugins…: a kit, skill folder, command, subagent or plugin into the selected running start now
        (kits_live_view: asked first, then what the agent needs to see it - a restart inside the sandbox offered)."""
        target = self.live_start()
        if not target:
            return
        host, name, instance = target
        from .kits_live_view import GiveDialog, give
        self.log_asked("add skills/plugins (live)", instance)
        dialog = GiveDialog(self, self.sai, host=host, start=name)
        if widgets.exec_dropped(dialog) != QDialog.DialogCode.Accepted:
            return
        _, start, kind, value, keep = dialog.values()
        give(self, self.sai, host, start, kind, value, keep, source=self.run_buttons,
             after=lambda: (self.update_buttons(), self.after_live_change(host)))

    def remove_kits(self):
        """Remove skills/plugins…: what Add skills/plugins… gave the selected running start (its name, a kit's name or
        a plugin NAME@MARKETPLACE), taken out again, asked first."""
        target = self.live_start()
        if not target:
            return
        host, name, instance = target
        from .kits_live_view import take_out
        value, ok = QInputDialog.getText(self, tr("Remove skills/plugins"), tr(
            "What was given: a skill, command or subagent (its name), a kit, or a plugin as NAME@MARKETPLACE"))
        if not ok or not value.strip():
            return
        self.log_asked("remove skills/plugins (live)", instance)
        take_out(self, self.sai, host, name, value.strip(), source=self.run_buttons,
                 after=lambda: (self.update_buttons(), self.after_live_change(host)))

    def remove_mcp(self):
        """Remove MCP server…: one of the servers the start reaches now (as its rows say; else as `sandbox-ai mcp
        list` there says whom each serves), taken out with `mcp detach … --live` - a helper as --helper AGENT."""
        instance = self.current()
        if instance is not None and instance.kind == "session" and instance.state != "running":
            # Stopped or paused: out of its options, for its later starts (mcp detach without --live).
            host, name = self.start_host(instance)
            if not backend.valid_run(name):
                warn(self, tr("Sessions"), tr("Not a start's name: {ident}", ident=printable(name)[:60]))
                return
            from .start_tree import reached
            self.choose_detach(host, name, [server for server, _now in reached(instance)], None, live=False)
            return
        target = self.live_start()
        if not target:
            return
        host, name, instance = target
        servers = self.live_servers(instance)
        if servers:
            self.choose_detach(host, name, servers, None)
            return
        background(self.sai.host_mcp_servers, host, owner=self, source=self.run_buttons, timeout=90,
                   done=lambda rows, error: self.choose_detach(host, name, [
                       row[0] for row in rows or [] if name in [part.strip() for part in str(row[2]).split(",")]],
                       error))

    def choose_detach(self, host, start, servers, error, live=True):
        self.update_buttons()
        title = tr("Remove MCP server from {start} on {host}", start=printable(start), host=printable(host)) \
            if host != LOCAL else tr("Remove MCP server from {start}", start=printable(start))
        servers = [s for s in dict.fromkeys(servers) if re.fullmatch(backend.MCP_NAME, str(s))]
        if not servers and not live:
            short_notice(self, title, tr("{start} has no MCP server in its options.", start=printable(start)))
            return
        if not servers:
            (inform if error is not None else short_notice)(self, title, tr(
                "{start} reaches no MCP server now.", start=printable(start)) + (
                " " + tr("The servers there could not be read: {error}", error=printable_text(error)[:300])
                if error is not None else ""), modal=False)
            return
        labels = [tr("{agent} as a helper ({name})", agent=HELPER_TITLES[backend.helper_of(s)], name=s)
                  if backend.helper_of(s) else s for s in servers]
        choice, ok = QInputDialog.getItem(self, title, tr("MCP server"), labels, 0, False)
        if not ok or choice not in labels:
            return
        server = servers[labels.index(choice)]
        self.detach_chosen(host, start, server, choice, live)

    def detach_chosen(self, host, start, server, choice=None, live=True):
        """SERVER (a helper's server: that helper) out of START on HOST, chosen (in Remove MCP server…, or the Board's
        Remove now; CHOICE: as it was shown): asked first (mcp-detach), then `mcp detach … [--live]`."""
        title = tr("Remove MCP server from {start} on {host}", start=printable(start), host=printable(host)) \
            if host != LOCAL else tr("Remove MCP server from {start}", start=printable(start))
        choice = choice or server
        helper = backend.helper_of(server)
        applog.log("INFO", "sandboxes", f"remove MCP server {'(live) ' if live else ''}from {printable(start)} on "
                   f"{printable(host)}: {printable(server)} chosen")
        where = tr("On {host}: ", host=printable(host)) if host != LOCAL else ""
        question = tr("Take {name} from {start} now? Its relay closes at once: the agent's connections to it end and "
                      "its calls fail; its later starts go without it.", name=printable(choice),
                      start=printable(start)) if live else \
            tr("Take {name} out of {start}'s options? Its later starts go without it.", name=printable(choice),
               start=printable(start))
        if not ask_first(self, "mcp-detach", title, where + question, tr("Remove")):
            return
        call = self.sai.host_mcp_detach_live if live else self.sai.host_mcp_detach
        background(lambda: call(host, start, None if helper else server, helper),
                   owner=self, work=True, source=self.run_buttons, timeout=630,
                   done=lambda result, error_: self.detached(host, title, result, error_))

    def detached(self, host, title, result, error):
        self.update_buttons()
        self.after_live_change(host)
        applog.log("INFO" if error is None else "WARNING", "sandboxes", f"{title}: " + (
            "removed" if error is None else f"not removed: {applog.error_text(error)}"))
        if error is not None:
            reason = "\n".join(printable(line) for line in str(error).splitlines())  # its lines, not \x0a
            warn(self, title, tr("Not removed: {reason}", reason=reason[:1500]), modal=False)
            return
        short_notice(self, title, "\n\n".join([result.get("message") or "", *result.get("notes", [])]).strip())

    def limits(self):
        """The limits dialog, filled with the limits now (read in the background first)."""
        target = self.target()
        if not target:
            return
        host, run = target
        background(self.sai.limits_shown, run, host, owner=self, source=self.run_buttons, timeout=90,
                   done=lambda current, error: self.limits_known(host, run, current, error))

    def limits_known(self, host, run, current, error):
        self.update_buttons()
        note = None if error is None else tr("The limits it has now could not be read: {error}",
                                             error=printable_text(error)[:300])
        dialog = late("LimitsDialog")(self, run, host=host, current=current if error is None else None, note=note)
        if widgets.exec_dropped(dialog) != QDialog.DialogCode.Accepted:
            return
        memory, cpus, pids = dialog.values()
        title = tr("Limits of {run} on {host}", run=printable(run), host=printable(host)) if host != "local" else \
            tr("Limits")
        if not (memory or cpus or pids):
            if getattr(dialog, "cleared", lambda: [])():
                inform(self, title, tr("Nothing changed: an empty field leaves its limit as it is. To remove a limit, "
                                       "type none."), modal=False)
            return  # nothing changed
        # More than now (or no limit, or not known what it has now): asked first, saying what grows.
        values = {"memory": memory, "cpus": cpus, "pids": pids}
        known = current if error is None else None
        labels = {"memory": tr("memory"), "cpus": tr("CPUs"), "pids": tr("processes")}
        raised = backend.raised_limits(known, values)
        changes = ", ".join(tr("{limit}: no limit", limit=labels[key]) if str(values[key]).strip().lower() == "none"
                            else tr("{limit}: {value}", limit=labels[key], value=printable(values[key]))
                            for key in raised)
        text = tr("Let {run} use more of its host until it ends: {changes}?", run=printable(run), changes=changes)
        if known is None:
            text += " " + tr("The limits it has now are not known: this may be more than now.")
        if not ask_first(self, "limits-raise", title, text, tr("Raise"), detail={"current": known, "values": values}):
            return
        background(self.on_host(host, self.sai.set_limits, run, memory, cpus, pids), owner=self, work=True,
                   source=self.run_buttons, timeout=150, done=lambda result, error: self.reported(title, result, error))

    def reported(self, title, result, error, draft=None):
        """What a change of a running sandbox did; once it was taken, the DRAFT it was typed in is done with."""
        if draft is not None and outcome(result, error)[0] == 0:
            drafts.drop(draft)
        report(self, title, result, error)
        self.update_buttons()

    def target(self):
        """(host, run) of the selected running sandbox, RUN as `sandbox-ai net`, `devices`, `workspace` and `limits`
        take it (on another host: the start's name there); None, said, when none is selected."""
        instance = self.current()
        if instance is not None and getattr(instance, "host", "local") != "local":
            if instance.state in ("running", "paused") and backend.valid_run(instance.name):
                return instance.host, instance.name
        elif instance is not None and instance.run:
            return "local", instance.run
        widgets.inform(self, tr("Sessions"), tr("Select a running sandbox first."))
        return None

    def release_for(self, host, run, prefill):
        """Add a release… of a question (the Approvals page's right-click menu): the Allow… dialog for RUN on HOST,
        filled in with PREFILL ({"hosts": [NAME]} or {"tcp": [ADDRESS:PORT]}), sent as Allow… sends it."""
        self.network("allow", target=(host, run), prefill=prefill)

    def network(self, op, target=None, prefill=None):
        target = target or self.target()
        if not target:
            return
        host, run = target

        def read():  # in the background: what sandbox-ai there takes, and what the run may reach now
            found = self.sai.host_net_options(host, op) if host != "local" else self.sai.net_options(op)
            status, out, _ = self.sai.host_run(host, "net", "show", run, "--json", timeout=60)
            return found, given_network(out) if status == 0 else None
        title = self.network_title(host, run, op)
        # What sandbox-ai there takes (its own `net allow --help`, kept per host and version), not what the one here
        # does; and what the run has already, shown in the dialog (a second Erlauben… never looks as if the first was
        # lost). Asked in the background.
        background(read, owner=self, source=self.run_buttons, timeout=150,
                   done=lambda found, error: self.network_dialog(
                       host, run, op, title, found[0] if error is None else None, error,
                       current=found[1] if error is None else None, prefill=prefill))

    def network_dialog(self, host, run, op, title, supported, error, current=None, prefill=None):
        self.update_buttons()
        presets = self.sai.presets()
        if host != LOCAL:
            # Not known (no answer, an older sandbox-ai): only what every version since 0.1.70 takes. Ports "on this
            # computer" would be that host's loopback: never offered from here.
            supported = set(supported or ()) if error is None else set(backend.BASE_NET_OPTIONS)
            supported -= {"--allow-host-port"}
            presets = {name: hosts for name, hosts in presets.items() if f"--allow-{name}" in supported}
        if op != "allow":
            supported = set(supported or ()) - {"--keep"}
        key = ("net", op, host, run)  # what was typed and not sent: filled in again (drafts.py)
        dialog = late("NetworkDialog")(self, presets, title, supported, current=current, op=op, draft=key, prefill=prefill)
        if widgets.exec_dropped(dialog) != QDialog.DialogCode.Accepted or not dialog.arguments():
            if dialog.wants_credentials:  # Git login or API key…: given from Credentials, for this host
                self.open_credentials.emit(host)
            return
        self.network_send(host, run, op, title, dialog.arguments(), dialog.kept(), supported, key)

    def network_title(self, host, run, op="allow"):
        if host != "local":
            return tr("Allow for {run} on {host}", run=printable(run), host=printable(host)) if op == "allow" else \
                tr("Revoke for {run} on {host}", run=printable(run), host=printable(host))
        return tr("Allow for {run}", run=run) if op == "allow" else tr("Revoke for {run}", run=run)

    def allow_for(self, host, run, arguments, op="allow"):
        """`net allow` (OP "revoke": `net revoke`) of ARGUMENTS (--allow-host H ...) for RUN on HOST, chosen (on the
        Board: Add now, Remove now): what sandbox-ai there takes read first, then asked as Allow… asks."""
        title = self.network_title(host, run, op)

        def read():
            return self.sai.host_net_options(host, op) if host != "local" else self.sai.net_options(op)

        def known(supported, error):
            if error is None and supported is not None and \
                    any(word.startswith("--") and word not in supported for word in arguments):
                warn(self, title, tr("sandbox-ai there does not take {options}.", options=printable(
                    " ".join(word for word in arguments if word.startswith("--") and word not in supported))))
                return
            self.network_send(host, run, op, title, list(arguments), False, supported if error is None else None,
                              ("net", op, host, run))
        background(read, owner=self, source=self.run_buttons, timeout=150, done=known)

    def network_send(self, host, run, op, title, arguments, keep, supported, key):
        done = lambda result, error_: self.reported(title, result, error_, draft=key)  # noqa: E731
        if op != "allow":  # a revoke narrows: sent at once
            background(self.sai.host_run, host, "net", "revoke", run, *arguments, owner=self, work=True,
                       source=self.run_buttons, timeout=150, done=done)
            return
        where = tr("on {host}", host=printable(host)) if host != LOCAL else tr("on this machine")
        question = tr("Let {run} ({where}) reach this until it ends, at once?\n\n{what}", run=printable(run),
                      where=where, what=printable(" ".join(arguments)))
        if "--dns" in arguments or "--nameserver" in arguments:  # (what "allow DNS" does, and does not)
            question += "\n\n" + DNS_ONLY_NOTE()
        if keep:  # and into the project's file: every later start of that project gets it
            question += "\n\n" + tr("It is also kept for the later starts of its project: written into its trusted "
                                     ".sandbox-ai.json.")
        if not ask_first(self, "net-allow", title, question, tr("Allow")):
            return
        # (--allow-domain D stands for D and every name below it: asked as the wildcard *.D it holds)
        wildcards = [value if option == "--allow-host" else "*." + value.lower().lstrip(".")
                     for option, value in zip(arguments, arguments[1:])
                     if option == "--allow-host" and value.startswith("*.") or option == "--allow-domain"]

        def shared_asked(found):
            """FOUND (sai.shared_wildcards): the wildcards below a shared service, with their risk - asked by itself
            (ask_first "shared-wildcard", naming the risk and the shared suffix); a yes passes each as
            --allow-shared-wildcard, a no sends nothing."""
            if not found:
                send(arguments)
                return
            risks = "\n".join(f"• {printable(risk)}" for risk, _ in found.values())
            if not ask_first(self, "shared-wildcard", title, tr(
                    "{run} ({where}) would get a wildcard below a shared service, where anyone can rent a name:\n\n"
                    "{risks}\n\nAllow it anyway?", run=printable(run), where=where, risks=risks),
                    tr("Allow anyway")):
                return
            # (each --allow-host *.D it names becomes --allow-shared-wildcard *.D, each --allow-domain D the name and
            # --allow-shared-wildcard *.D - what sandbox-ai's refusal names; flags such as --dns stay as they are)
            confirmed, index = [], 0
            while index < len(arguments):
                token, value = arguments[index], arguments[index + 1] if index + 1 < len(arguments) else None
                wildcard = None if value is None else value.lower() if token == "--allow-host" else \
                    "*." + value.lower().lstrip(".") if token == "--allow-domain" else None
                if wildcard is not None and wildcard in found:
                    confirmed += ["--allow-shared-wildcard", value] if token == "--allow-host" else \
                        ["--allow-host", value, "--allow-shared-wildcard", "*." + value.lstrip(".")]
                    index += 2
                    continue
                confirmed.append(token)
                index += 1
            send(confirmed)

        def send(arguments):
            background(self.sai.host_run, host, "net", "allow", run, *arguments, *(["--keep"] if keep else []),
                       owner=self, work=True, source=self.run_buttons, timeout=150, done=done)

        if wildcards and "--allow-shared-wildcard" in (supported or ()):
            # Below a shared service (anyone can rent a name there): its risk read in the background, then asked;
            # else (an older sandbox-ai there) it refuses such a wildcard itself, saying why.
            background(self.sai.shared_wildcards, wildcards, owner=self, source=self.run_buttons, timeout=60,
                       done=lambda found, error_: shared_asked(found if error_ is None else {}))
            return
        send(arguments)

    def show_allowances(self):
        """Revoke… and Remove… › Network allowances…: the window of everything the selected running sandbox may reach
        (allowances_window): revoke, keep, untaint, copy - the Allowed now list in a window of its own. On another host
        it is read and changed there. It follows the start: when it ends, the window says so."""
        target = self.target()
        if not target:
            return
        from . import allowances_window
        host, run = target
        instance = self.current()
        key = getattr(instance, "key", None)

        def running():  # (None: not listed now - not known; False: listed and no longer running)
            listed = self.instances.get(key) if key is not None else None
            return None if listed is None else listed.state in ACTIVE_STATES
        board = None
        if instance is not None and self.board_request is not None and board_follow.why_not(instance) is None:
            board = lambda: self.board_request(instance)  # noqa: E731
        allowances_window.open_window(
            self.window(), self.sai, host, run, title=getattr(instance, "name", None) or run,
            record=getattr(instance, "record", None), alive=running, board=board,
            session=getattr(instance, "session", None) if getattr(instance, "kind", None) == "session" else None,
            typed=lambda: self.network("revoke", target=(host, run)))

    def show_test_actions(self, preselect=None, target=None):
        """Network › Security test allowances…: the window (test_actions_window) that lifts the URL guard's protections
        for the selected running sandbox live (sandbox-ai approvals kinds RUN ..., on its host). PRESELECT: a refusal's
        {"category", "host", "value"} (the Blocked list's Allow this…). TARGET: (host, run) where no row is selected."""
        target = target or self.target()
        if not target:
            return None
        from . import test_actions_window
        host, run = target
        instance = self.current()
        key = getattr(instance, "key", None)

        def running():  # (None: not listed now - not known; False: listed and no longer running)
            listed = self.instances.get(key) if key is not None else None
            return None if listed is None else listed.state in ACTIVE_STATES
        return test_actions_window.open_window(self.window(), self.sai, host, run,
                                               title=getattr(instance, "name", None) or run, alive=running,
                                               preselect=preselect)

    def show_certificates(self, preselect=None, target=None):
        """Network › Certificates and TLS…: the window (certificates_window) that lifts a server's untrusted certificate for
        the selected running sandbox live (sandbox-ai approvals kinds, net allow --upstream-ca / --no-inspect, on its host).
        PRESELECT: {"tab", "host", "value"} (a refusal's action). TARGET: (host, run) where no row is selected."""
        target = target or self.target()
        if not target:
            return None
        from . import certificates_window
        host, run = target
        instance = self.current()
        key = getattr(instance, "key", None)

        def running():  # (None: not listed now - not known; False: listed and no longer running)
            listed = self.instances.get(key) if key is not None else None
            return None if listed is None else listed.state in ACTIVE_STATES
        return certificates_window.open_window(self.window(), self.sai, host, run,
                                               title=getattr(instance, "name", None) or run, alive=running,
                                               preselect=preselect)

    def show_allowed(self):
        """What it may reach…: the Approvals page's Inspection › Allowed now for the selected running sandbox (the
        window opens it); its plain text (sandbox-ai net show) is copied from there."""
        target = self.target()
        if target:
            self.show_reach.emit(*target)

    def reload_rules(self):
        """`sandbox-ai rules reload RUN` (on its host): the selected running sandbox reads its HTTP rules anew - asked
        first (what you loosened in your rulesets applies at once)."""
        target = self.target()
        if not target:
            return
        host, run = target
        title = tr("Reload the rules of {run} on {host}", run=printable(run), host=printable(host)) if host != LOCAL \
            else tr("Reload the rules of {run}", run=printable(run))
        if not backend.valid_run(run) or not ask_first(self, "rules-reload", title, tr(
                "Let {run} read its HTTP rules anew, as your rulesets and its project's are now? What you loosened in "
                "them applies at once; the administrator's and the security mode's rules stay as they were.",
                run=printable(run)), tr("Reload")):
            return
        background(self.sai.rules_reload, run, host, owner=self, source=self.run_buttons, timeout=120, work=True,
                   done=lambda result, error: self.rules_reloaded(title, result, error))

    def rules_reloaded(self, title, result, error):
        if error is not None:
            warn(self, title, tr("Not reloaded: {error}", error=printable_text(error)[-800:]))
            return
        lines = [tr("Its connection proxy holds these rulesets now:")]
        for source in result.get("rules") or []:
            if isinstance(source, dict):
                lines.append(f"  {printable(source.get('name'))}: " + tr("{count} HTTP rules", count=len(
                    source.get("http") or [])) + (" " + tr("(kept from its start)") if source.get("kept") else ""))
        if result.get("not_reloaded"):
            lines.append(tr("MCP, tool and device rules of {list} apply from its next start.",
                            list=printable(", ".join(result["not_reloaded"]))))
        short_notice(self, title, "\n".join(lines))

    def log(self, instance=None):
        """The connection log of INSTANCE (the selected start by default) on the Connections page."""
        instance = instance or self.current()
        if instance is not None and getattr(instance, "host", LOCAL) != LOCAL:
            # That host's log: its proxy's records through sandbox-ai there (the Connections page's host chooser).
            if backend.valid_run(instance.name):
                self.open_remote_log.emit(instance.host, ["--session", instance.name] if instance.kind == "session"
                                          else [instance.name])
            return
        if instance is not None and instance.project:
            self.open_log.emit(instance.project)

    # -- sessions --

    def session(self, action, instance=None):
        if instance is None and action in BULK_ACTIONS and self.several():
            self.bulk(action)
            return
        instance = instance or self.current()
        if instance is not None:
            self.log_asked(action, instance)
        if instance is not None and getattr(instance, "host", "local") != "local":
            host = printable(instance.host)
            if action in ("attach", "attach-app"):
                try:
                    self.terminal(self.sai.host_terminal(instance.host, "attach", instance.name),
                                  f"{host}: {printable(instance.name)}", embedded=action == "attach-app")
                except Exception as exc:  # noqa: BLE001 - shown, the window stays
                    warn(self, tr("Not attached"), printable_text(exc))
                return
            if action == "shell":
                self.open_shell(instance)
                return
            if action == "delete" and not ask_first(
                    self, "start-delete", tr("Delete"), tr("On {host}: delete session {name} and its HOME?", host=host,
                                                           name=printable(instance.name)), tr("Delete")):
                return
            if action == "resume" and instance.state == "stopped":
                # (a resume in the background has no terminal to ask on: what the last run released for the run is
                # asked about here, after the HOME's review)
                self.resume_checked(instance, lambda: stop_keep.again_before(
                    self, self.sai, instance.host, instance.name,
                    lambda words: self.remote_action(instance, "resume", again=words), restart=False,
                    source=[self.stop_button, *self.session_buttons.values()], runner=background, kept=True))
                return
            self.remote_action(instance, action)
            return
        if instance is not None and instance.kind == "run" and action in ("pause", "resume") and \
                backend.valid_run(instance.name):
            # A run without a kept start: sandbox-ai pause/resume NAME (starts.act), as for another host's.
            title = tr(ACTION_TITLES.get(action, action))
            background(self.sai.call, action, instance.name, owner=self, work=True,
                       source=[self.stop_button, *self.session_buttons.values()], timeout=150,
                       done=lambda result, error: self.command_done(title, result, error))
            return
        if instance is None or instance.kind != "session":
            applog.log("INFO", "sandboxes", f"{action}: not done - "
                       + ("no start selected" if instance is None else f"{instance.kind} {printable(instance.name)} is "
                                                                       "not a session"))
            widgets.inform(self, tr("Sessions"), tr("Select a session first."))
            return
        name = instance.session
        if action == "shell":
            self.open_shell(instance)
            return
        if action in ("attach", "attach-app"):
            try:
                self.terminal(self.sai.command("session", "attach", name), tr("session {name}", name=name),
                              embedded=action == "attach-app")
            except Exception as exc:  # noqa: BLE001 - attaching that cannot be run is a message, the window stays
                warn(self, tr("Not attached"), printable_text(exc))
            return
        if action == "delete" and not ask_first(
                self, "start-delete", tr("Delete"), tr("Delete session {name} and its HOME on this machine? This "
                                                       "cannot be undone.", name=printable(name)), tr("Delete")):
            return
        from .ui_sessions_actions import ask_artex_data, has_artex
        artex = ask_artex_data(self, [printable(name)]) if action == "delete" and has_artex(instance) else []
        title = tr(ACTION_TITLES.get(action, action))

        def go(again=()):
            if action == "resume" and instance.state == "stopped" and self.secrets_first(
                    LOCAL, name, lambda: go(again)):
                return  # (the secrets its saved options name that are not kept here: asked about first)
            background(self.sai.call, "session", action, *again, name,
                       *(["--yes", *artex] if action == "delete" else []),
                       owner=self, work=True, source=[self.stop_button, *self.session_buttons.values()], timeout=150,
                       done=lambda result, error: self.command_done(title, result, error))
        if action == "resume" and instance.state == "stopped":
            # (no terminal to ask on: what the last run released for the run is asked about here - as Resume of
            # several does - and the answer goes to the command)
            self.resume_checked(instance, lambda: stop_keep.again_before(
                self, self.sai, LOCAL, instance.name, go, restart=False,
                source=[self.stop_button, *self.session_buttons.values()], runner=background, kept=True))
            return
        go()

    def open_shell(self, instance):
        """A new terminal tab running `sandbox-ai shell NAME` for the running start INSTANCE (here, or on its host over
        SSH as attach does): a shell of the human under the agent's rules. A tab of its own each time (a shell is
        no session to come back to: closing the tab ends it)."""
        host = getattr(instance, "host", LOCAL)
        title = tr("shell: {name}", name=printable(instance.name))
        message = host_shell.too_old_message(self.sai, host)
        if message is not None:
            warn(self, tr("No shell opened"), message)
            return
        try:
            argv = (self.sai.command("shell", instance.name) if host == LOCAL else
                    self.sai.host_terminal(host, "shell", instance.name))
            self.terminal(argv, title if host == LOCAL else f"{printable(host)}: {title}", embedded=True)
        except Exception as exc:  # noqa: BLE001 - shown, the window stays
            warn(self, tr("No shell opened"), printable_text(exc))

    def resume_with(self, instance=None):
        """Resume with…: the selected kept start (of this machine or a host) started again with what the dialog adds,
        or restarted - each widening asked first: a restart (start-restart), workspaces and writable mounts
        (workspace-writable), MCP servers (mcp-attach). A stopped one's HOME is reviewed first (resume_checked)."""
        instance = instance or self.current()
        if instance is None or instance.kind != "session":
            widgets.inform(self, tr("Sessions"), tr("Select a session first."))
            return
        host, name = self.start_host(instance)
        if host != LOCAL:  # the MCP servers defined on that host (sandbox-ai mcp list --json there), then the dialog
            background(self.sai.host_mcp_servers, host, owner=self, source=[self.resume_with_button], timeout=90,
                       done=lambda rows, error: self.resume_dialog(instance, host, name, sorted(
                           row[0] for row in rows or []) if error is None else []))
            return
        servers = []
        try:
            servers = sorted(self.sai.mcp_definitions())
        except Exception as _exc:  # noqa: BLE001 - a damaged mcp.json: typed in then
            applog.swallowed("ui", "SandboxesPage.resume_with: a damaged mcp.json: typed in then", _exc)
            servers = []
        self.resume_dialog(instance, host, name, servers)

    def resume_dialog(self, instance, host, name, servers):
        """Resume with…'s dialog for INSTANCE (NAME on HOST) with the MCP servers SERVERS of its host, then the
        questions and `sandbox-ai resume` there."""
        self.update_buttons()
        key = ("resume", host, name)  # what was typed and not sent: filled in again (drafts.py)
        start = self.sai.session_start(getattr(instance, "ident", None)) if host == LOCAL and \
            hasattr(self.sai, "session_start") else None
        dialog = ResumeDialog(self, name, host, instance.state in ("running", "paused"), servers, draft=key,
                              start=start)
        title = tr("Resume {name} on {host}", name=printable(name), host=printable(host)) if host != LOCAL else \
            tr("Resume {name}", name=printable(name))
        if widgets.exec_dropped(dialog) != QDialog.DialogCode.Accepted:
            if getattr(dialog, "to_start", False):  # On the Board page…: the whole start there, nothing resumed
                try:
                    agent, argv, arguments = dialog.start_line()
                except ValueError as exc:
                    warn(self, title, printable_text(exc))
                    return
                self.log_asked("resume with: its start shown on the Board page", instance)
                self.start_wanted.emit(agent, argv, arguments, host)
            return
        try:
            workspaces, mounts, mcp, restart = dialog.values()
            options, dropped = dialog.changed_options()
            self.log_asked("resume with", instance, f"restart {restart}, workspaces {len(workspaces)}, mounts "
                           f"{len(mounts)}, MCP {', '.join(map(printable, mcp)) or '-'}, options "
                           f"{applog.argv_text(options, 300) or '-'}, dropped {len(dropped)}")
            args = backend.resume_args(name, restart, workspaces, mounts, mcp, options, dropped)
        except ValueError as exc:
            warn(self, title, printable_text(exc))
            return
        where = tr("On {host}: ", host=printable(host)) if host != LOCAL else ""
        if restart and not ask_first(self, "start-restart", title, where + tr(
                "Restart {name} now? What runs in it ends; the agent continues its conversation.", name=printable(name)),
                tr("Restart")):
            return
        widening = [*workspaces, *(f"{source} -> {destination}" for source, destination, mode in mounts if mode == "rw")]
        if widening and not ask_first(self, "workspace-writable", title, where + tr(
                "Let {name} change these on its host, from now on at every start: {list}?", name=printable(name),
                list=printable(", ".join(widening))), tr("Add")):
            return
        if mcp and not ask_first(self, "mcp-attach", title, where + tr(
                "Give {name} the tools of these MCP servers, from now on at every start: {list}?", name=printable(name),
                list=printable(", ".join(mcp))), tr("Attach")):
            return
        if (options or dropped) and not ask_first(self, "start-options", title, where + tr(
                "Change the options of {name}, from now on at every start: {options}? They are checked as a new "
                "start (the administrator's policy and the security mode still hold).", name=printable(name),
                options=printable(" ".join([*options, *(f"--drop-option={value}" for value in dropped)]))),
                tr("Change")):
            return

        def go(again=()):
            if (restart or instance.state == "stopped") and self.secrets_first(host, name, lambda: go(again),
                                                                               extra=options):
                return  # (the secrets its saved options and the new ones name that the host lacks: asked about first)

            def done(result, error):
                if outcome(result, error)[0] == 0:
                    drafts.drop(key)  # resumed: what was typed is done with (refused: kept)
                self.command_done(title, result, error, quiet_success=False)
                if host != LOCAL:
                    self.refresh_remote([host])
            words = backend.resume_args(name, restart, workspaces, mounts, mcp, options, dropped, again) \
                if again else args
            background(lambda: self.sai.host_run(host, *words, timeout=300), owner=self, work=True,
                       source=[self.stop_button, *self.session_buttons.values(), self.resume_with_button],
                       timeout=330, done=done)

        def ask_again_then_go():
            # (a start in the background has no terminal to ask on: what its run released for the run - the last
            # run's of a stopped session, the running one's before a restart - is asked about here)
            stop_keep.again_before(self, self.sai, host, name, go, restart=bool(restart),
                                   source=[self.stop_button, *self.session_buttons.values(), self.resume_with_button],
                                   runner=background, kept=True)
        if instance.state == "stopped":
            self.resume_checked(instance, ask_again_then_go)
            return
        if restart:
            ask_again_then_go()
            return
        go()

    def transfer(self, move=False, instance=None):
        """Copy to host… (MOVE: Move to host…): the selected session of this machine to a host of sandbox-ai hosts, in
        SessionTransferDialog (`sandbox-ai session copy|move`; a move is asked first there). The lists are read again
        after it, here and on that host."""
        instance = instance or self.current()
        if instance is None or instance.kind != "session" or not instance.session or \
                getattr(instance, "host", LOCAL) != LOCAL:
            widgets.inform(self, tr("Sessions"), tr("Select a session of this machine first."))
            return
        title = tr("Move to host") if move else tr("Copy to host")
        self.log_asked("move to host" if move else "copy to host", instance)
        try:
            supported = self.sai.session_transfer_supported()
        except Exception as _exc:  # noqa: BLE001 - sandbox-ai's sessions module cannot be loaded: said as not supported
            applog.swallowed("ui", "SandboxesPage.transfer: sandbox-ai's sessions module cannot be loaded: said…", _exc)
            supported = False
        if not supported:
            warn(self, title, tr("This sandbox-ai cannot copy a session to another host yet ({command}): update it.",
                                 command="sandbox-ai session copy"))
            return
        from .session_transfer import SessionTransferDialog

        def succeeded(host):
            if alive(self):
                self.refresh_soon(again=True)
                self.refresh_remote([host])
        dialog = SessionTransferDialog(self, self.sai, instance.session, move=move, owner=self, succeeded=succeeded)
        dialog.exec()
        dialog.deleteLater()  # a command still running reports to the page only (succeeded)

    def sai_state_supported(self):
        """Whether this sandbox-ai carries a session's state (duplicate, export with state, import: 0.1.193 on)."""
        try:
            return bool(self.sai.session_state_supported())
        except Exception as _exc:  # noqa: BLE001 - not known: not offered
            applog.swallowed("ui", "SandboxesPage.sai_state_supported: not known: not offered", _exc)
            return False

    def session_state(self, key, instance=None):
        """Duplicate… (KEY duplicate), Export with state… (export-state) of the selected session of this machine, or
        Import… (import): session_state_dialogs, the lists read again after it."""
        from . import session_state_dialogs as SSD

        def made():
            if alive(self):
                self.refresh_soon(again=True)
        if key == "import":
            self.log_asked("import a session", None)
            SSD.open_import(self, self.sai, owner=self, succeeded=made)
            return
        instance = instance or self.current()
        if instance is None or instance.kind != "session" or not instance.session or \
                getattr(instance, "host", LOCAL) != LOCAL:
            widgets.inform(self, tr("Sessions"), tr("Select a session of this machine first."))
            return
        self.log_asked("duplicate" if key == "duplicate" else "export with state", instance)
        dialog = (SSD.DuplicateDialog(self, self.sai, instance.session, owner=self, succeeded=made,
                                       workspace=str(instance.project or ""))
                  if key == "duplicate" else SSD.StateExportDialog(self, self.sai, instance.session, owner=self))
        dialog.exec()
        dialog.deleteLater()

    def resume_checked(self, instance, go):
        """Before a stopped kept start starts again (GO): what changed in the start files of its HOME since its last
        start (`sandbox-ai resume NAME --review-home --json`, in the background), shown in a question when anything
        did or not every file could be checked. Whatever wrote there - the agent too - runs at the next start."""
        host = getattr(instance, "host", "local")
        name = instance.session if host == "local" and instance.session else instance.name
        background(self.sai.review_home, name, host, owner=self,
                   source=[self.stop_button, *self.session_buttons.values()], timeout=150,
                   done=lambda result, error: self.home_reviewed(host, name, result, error, go))

    def home_reviewed(self, host, name, result, error, go):
        self.update_buttons()
        title = tr("Resume {name} on {host}", name=printable(name), host=printable(host)) if host != "local" else \
            tr("Resume {name}", name=printable(name))
        if error is not None:
            if review_refusal(error):  # nothing kept: nothing to review
                go()
            elif ask_first(self, "home-review-skip", title,
                           tr("What changed in the HOME of {name} since its last start could not be checked:\n"
                              "{error}\n\nResume it anyway?", name=printable(name), error=printable_text(error)[-800:]),
                           tr("Resume")):
                go()
            return
        found = home_review(name, result, host)
        if found is None:
            go()
            return
        text, details = found
        if ask_first(self, "home-review-skip", title, text + "\n\n" + tr("Resume it anyway?"), tr("Resume"),
                     details=details):
            go()
            return
        self.offer_restore(host, name, result)

    def offer_restore(self, host, name, review):
        """Not resumed after the HOME review: put back the text its changed start files had at its last start, where
        the record kept it (`sandbox-ai resume NAME --restore-home --yes`), asked first. Starts nothing."""
        paths = restorable_paths(review)
        if not paths:
            return
        title = tr("Restore the HOME of {name} on {host}", name=printable(name), host=printable(host)) \
            if host != LOCAL else tr("Restore the HOME of {name}", name=printable(name))
        text = tr("Put back the text these files had at its last start, as recorded? {list}\nFiles added since, links "
                  "and files without recorded text stay as they are. It does not start.",
                  list=printable(", ".join(paths[:REVIEW_PATHS]) + (" …" if len(paths) > REVIEW_PATHS else "")))
        if not ask_first(self, "home-restore", title, text if host == LOCAL else on_host(host, text),
                         tr("Restore HOME")):
            return
        # Exactly the files asked about: the CLI would also restore what the question did not name.
        background(self.sai.restore_home, name, host, tuple(paths), owner=self, work=True,
                   source=[self.stop_button, *self.session_buttons.values()], timeout=150,
                   done=lambda result, error: self.restored(title, result, error))

    def restored(self, title, result, error):
        if error is not None:
            warn(self, title, tr("Nothing was put back: {error}", error=printable_text(error)[-800:]))
            return
        lines = [tr("Put back: {list}", list=printable(", ".join(result.get("restored") or [])) or "-")]
        for entry in result.get("skipped") or []:
            if isinstance(entry, dict):
                lines.append(tr("Left as it is: {path} ({reason})", path=printable(entry.get("path")),
                                reason=printable(entry.get("reason"))))
        (inform if result.get("skipped") else short_notice)(self, title, "\n".join(lines[:40]))
