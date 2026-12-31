"""A part of board_view.py (see BOARD_VIEW_PARTS: the parts run in its namespace, in order). A mixin of BoardPage: projects and folders, presets, apply, dry run and start."""
from __future__ import annotations


class BoardProjectsMixin:
    """Projects and folders, presets, apply, dry run and start (BoardPage)."""

    # -- projects --

    def open_project(self, directory=None, quiet=False):
        """The board of the project DIRECTORY (asked for when None). QUIET (a switch of the current project):
        what would be a message box is a line above the board instead. The board shown until now is kept for
        its project (activate); reading the same project again drops its unapplied changes, after asking."""
        if directory is None and self.host() != LOCAL:  # a folder of that host, read there
            return self.open_remote_project()
        if directory is None:
            directory = RC.choose_folder(self, LOCAL, tr("Project folder"), "project")
        if not directory:
            return False
        if not quiet and self.key_of(directory) == self.key_of(self.directory) and not self.may_discard():
            return False
        if not self.may_drop_kept(directory):
            self.activate(directory)  # (loaded below, it would replace the board kept for it: its changes with it)
            return True
        self.reasked = None
        self.sources[self.key_of(directory)] = {"digest": None, "trusted": True}  # a board of nothing read from a file
        try:
            review = self.sai.review_project(directory)
        except FileNotFoundError:
            board = B.from_argv(self.sai, self.default_agent(), [], workspaces=[directory])
            self.untrusted.pop(self.key_of(directory), None)
            self.load(board, directory)
            text = tr("{path} has no .sandbox-ai.json yet: Apply writes one.", path=printable(directory))
            self.show_notice(text) if quiet else short_notice(self, tr("Board"), text)
            self.show_reasked()
            return True
        except (OSError, ValueError) as exc:
            if quiet:
                self.load(B.from_argv(self.sai, self.default_agent(), [], workspaces=[directory]), directory)
                self.show_notice(tr("The project's .sandbox-ai.json cannot be read: {error}", error=printable_text(exc)),
                                 "notice-error")
                return False
            warn(self, tr("No project configuration"), printable_text(exc))
            return False
        if review.document is None:
            if quiet:
                self.load(B.from_argv(self.sai, self.default_agent(), [], workspaces=[directory]), directory)
                self.show_notice(tr("The project's .sandbox-ai.json cannot be used: {problems}",
                                    problems="; ".join(map(printable, review.problems))), "notice-error")
                return False
            warn(self, tr("This project configuration cannot be used"), "\n".join(map(printable, review.problems)),
                 details=review.text())
            return False
        board = B.from_project(self.sai, review.document, directory)
        # A project file nobody trusted is shown, never started as it is: the agent can write it (it lies in the
        # workspace), and Start passes --no-config. Apply (written and trusted after you looked) lifts this. Decided
        # before the board is loaded: a draft restored then may be asked about again (restore_saved).
        self.sources[self.key_of(directory)] = {"digest": review.digest, "trusted": bool(review.trusted)}
        if review.trusted:
            self.untrusted.pop(self.key_of(directory), None)
        else:
            self.untrusted[self.key_of(directory)] = str(review.path)
        self.load(board, directory)
        # Keys no part of the board shows (the security mode, canaries, a kept HOME, ...): named here, and again in
        # Apply's question, which trusts them too.
        weak = PT.weakening(self.sai, review.document)
        extra = ", ".join(f"{'⚠ ' if key in weak else ''}{printable(key)}: {PT.short(value, 60)}"
                          for key, value in PT.unshown(review.document).items())
        also = ("\n" + tr("The file also sets (no part of the board shows it; Apply trusts it too): {list}",
                          list=extra)) if extra else ""
        if not review.trusted:
            text = tr("{path} is not trusted yet: the board shows it; Apply trusts what you see after you review it.",
                      path=printable(review.path)) + also
            self.show_notice(text, "notice-warn") if quiet else inform(self, tr("Board"), text)
        elif also:
            risky = weak.keys() & PT.unshown(review.document).keys()
            self.show_notice(also.strip(), "notice-warn" if risky else "secondary")
        self.show_reasked()
        return True

    def show_reasked(self):
        if self.reasked:
            self.show_notice(self.reasked, "notice-warn")
            self.reasked = None

    def clone_on_host(self, host, folder):
        """clone_to_project with another HOST chosen: the board shown with FOLDER (that host's, as it is there) as its
        first workspace - and every workspace that was the same folder with it -, as a board of that host's folder
        (open_remote_project). Nothing is written: Apply is this machine's; on that host it starts as shown."""
        if not backend.valid_directory(folder):
            warn(self, tr("Clone"), tr("Give the absolute path of a folder on {host}.", host=printable(host)))
            return False
        main = next((n for n in self.board.included() if n.kind == "workspace" and
                     str(n.props.get("path", "")).strip()), None)
        before = str(main.props.get("path")).strip() if main is not None else \
            (self.remote_project[1] if self.remote_project else "")
        if before and posixpath.normpath(before) == posixpath.normpath(folder):
            inform(self, tr("Clone"), tr("Choose another folder than this project's."))
            return False
        if self.dirty_for(None) and self.directory is not None and not self.may_discard_unnamed():
            return False
        old = self.remote_project[1] if self.remote_project else self.directory
        untrusted = self.untrusted.get(self.key_of(self.directory))
        board = B.Board.from_state(self.board.state())
        for node in board.of_kind("workspace"):
            path = str(node.props.get("path", "")).strip()
            if node.id == getattr(main, "id", None) or (before and path and
                                                         posixpath.normpath(path) == posixpath.normpath(before)):
                node.props["path"] = folder
        if main is None:
            board.add("workspace", path=folder)
        self.sources[""] = {"digest": None, "trusted": not untrusted}
        if untrusted:
            self.untrusted[""] = untrusted
        else:
            self.untrusted.pop("", None)
        self.load(board, None, positioned=True)
        self.undo.resetClean()  # (not applied: changes of the board shown)
        self.remote_project = (host, folder)
        self.show_folder()
        # (no word about where Apply writes: with a host chosen it writes and trusts the file there - apply_on_host)
        self.show_notice(tr("A clone of {old}: on {host} it starts with {new} as its workspace, as shown.",
                            old=printable(old), host=printable(host), new=printable(folder)) if old else
                         tr("A clone of this board: on {host} it starts with {new} as its workspace, as shown.",
                            host=printable(host), new=printable(folder)),
                         "notice-ok")
        return True

    def open_remote_project(self, folder=None):
        """The board of FOLDER (chosen from that host's folders when None) on the host chosen: its project file read by
        that host's sandbox-ai (`wizard trust --show`, in the background: host_project_show), else the folder as the
        board's workspace. FOLDER stays that host's path as it is there - never resolved or looked at here; the board
        is no project of this machine (no tab, no Apply: on that host it starts as shown, --no-config), and a project
        file nobody trusted there is asked about before its start (start_untrusted_on_host)."""
        host = self.host()
        if folder is None:
            start = self.remote_project[1] if self.remote_project and self.remote_project[0] == host else ""
            folder = RC.choose_folder(self, host, tr("Project folder"), "project", start=start, sai=self.sai)
        folder = str(folder or "").strip()
        if not folder:
            return False
        if self.dirty_for(None) and not self.may_discard_unnamed():
            return False
        path = PT.config_path(folder)
        if path is None:
            warn(self, tr("No project configuration"), tr("Give the absolute path of a folder on {host}.",
                                                          host=printable(host)))
            return False
        self.show_notice(tr("Reading {path} on {host}…", path=printable(path), host=printable(host)))
        background(self.sai.host_project_show, host, path, owner=self, timeout=90,
                   done=lambda shown, error: self.remote_project_read(host, folder, path, shown, error))
        return True

    def remote_project_read(self, host, folder, path, shown, error):
        """What that host's sandbox-ai read of the project file PATH in FOLDER (open_remote_project): its board, else
        the folder as the workspace of a board of the default agent."""
        if host != self.host():  # another host chosen meanwhile: that host's folder is no folder here
            self.show_notice(tr("Not opened: another host was chosen meanwhile."), "notice-warn")
            return False
        document = shown.get("document") if error is None and isinstance(shown, dict) and \
            not shown.get("error") and not shown.get("problem") else None
        if isinstance(document, dict):
            board = B.from_project(self.sai, document, folder)
        else:
            board = B.from_argv(self.sai, self.default_agent(), [], workspaces=[folder])
        trusted = bool(isinstance(document, dict) and shown.get("trusted"))
        self.sources[""] = {"digest": shown.get("digest") if isinstance(document, dict) else None, "trusted": True}
        if isinstance(document, dict) and not trusted:
            self.untrusted[""] = path
        else:
            self.untrusted.pop("", None)
        self.load(board, None)
        self.remote_project = (host, folder)
        self.show_folder()
        self.opened_remote.emit(host, folder)
        if isinstance(document, dict):
            text = tr("The board of {path} on {host}: it starts there as shown (--no-config).", path=printable(path),
                      host=printable(host)) if trusted else \
                tr("{path} on {host} is not trusted: the board shows it; Start asks before it starts it there as "
                   "shown.", path=printable(path), host=printable(host))
            self.show_notice(text, "notice-ok" if trusted else "notice-warn")
        else:
            reason = printable_text(str(error)) if error is not None else \
                printable(shown.get("problem") or shown.get("error") or "") if isinstance(shown, dict) else ""
            self.show_notice(tr("{folder} on {host} is the board's workspace (its project file was not read: "
                                "{reason}).", folder=printable(folder), host=printable(host),
                                reason=reason or tr("none")))
        return True

    def may_discard_unnamed(self):
        """True if the board of no project folder (key "") may be replaced: shown or kept, nothing unapplied, or the
        human agrees."""
        if ask_first(self, "board-discard", tr("Changes not applied"),
                     tr("The new board has changes that are not applied. Drop them?"), tr("Drop the changes"),
                     reject=tr("Keep them")):
            return True
        self.show_unnamed()  # (kept: shown, so that what is kept can be seen, applied or dropped)
        return False

    def load(self, board, directory, positioned=False):
        """Show BOARD for the project DIRECTORY, laid out (its saved layout, if any) unless POSITIONED (a
        preset: its own positions)."""
        self.own_preset = None  # another board: no preset of yours it came from (new_from_preset sets it after)
        if self.key_of(directory) != self.key_of(self.directory):
            self.stash()  # the project shown until now keeps its board
            self.new_stack()
            self.drop_kept(self.key_of(directory))  # replaced by what is loaded now
        if not positioned:
            board.layout(self.grid())
            if directory:
                board.place(B.read_layout(directory))
        self.set_board(board, directory)
        self.fit()
        key = self.key_of(directory)
        if key and self.state is not None and key not in self.restored:
            self.restored.add(key)
            self.restore_saved(self.saved_boards.get(key), key, directory)
        if directory:
            self.opened.emit(str(directory))

    # -- drafts: what was not applied when the app was left --

    def attach_state(self, state):
        self.state = state
        saved = state.get("boards", {})
        self.saved_boards = {k: v for k, v in saved.items() if isinstance(k, str) and isinstance(v, dict)}
        state.collect(self.keep_boards)
        self.restore_host(state)
        self.restore_unnamed(self.saved_boards.get(""))
        self.resume_bridge_waits(state.get("bridge_waits", [], list))
        self.host_choice.chosen.connect(lambda _host: state.schedule())
        self.undo_group.cleanChanged.connect(lambda _clean: state.schedule())
        self.undo_group.indexChanged.connect(lambda _index: state.schedule())
        self.show_cli(state.get("board_cli", False) is True)

    def restore_host(self, state):
        """The host the Board was left with, and that it was the human's choice (board_host_by_hand: kept only while it
        is still the Board's host), from STATE."""
        if isinstance(state.get("board_host"), str):
            self.host_choice.choose(state.get("board_host"))
        kept = state.get("board_host_by_hand")
        self.host_by_hand = kept if isinstance(kept, str) and kept == self.host() else None

    def restore_unnamed(self, entry):
        """The board of no project folder as it was left (keep_boards' entry of the key ""), on the board the page
        starts with: its changes as a draft with their Undo (restore_saved), the folder of the host it is for (when
        that host is still the one chosen), and that its project file there was not trusted. Shown again after the
        window's project when it was the board shown (unnamed_again)."""
        self.unnamed_again = False
        if isinstance(entry, dict) and isinstance(entry.get("draft"), dict) and \
                (self.directory is not None or self.undo.count()):
            return  # (a page in use already: what is kept stays in the state file for the next start)
        self.restored.add("")
        if not isinstance(entry, dict) or not isinstance(entry.get("draft"), dict):
            return
        self.restore_saved(entry, "", None)
        if not self.dirty():
            return  # (a draft this app cannot show: left out, and said in the log)
        remote = entry.get("remote")
        if isinstance(remote, list) and len(remote) == 2 and all(isinstance(v, str) and v for v in remote) and \
                remote[0] == self.host() and backend.valid_directory(remote[1]):
            self.remote_project = (remote[0], remote[1])
            self.show_folder()
        if isinstance(entry.get("untrusted"), str) and entry["untrusted"]:
            self.untrusted[""] = entry["untrusted"]
        # Shown again after the project of the window's tab, which is restored right after this (activate) - not after
        # a project the human opens later: the note is dropped once the window's start is through.
        self.unnamed_again = entry.get("shown") is True
        widgets.single_shot(0, self, lambda: setattr(self, "unnamed_again", False))

    def show_unnamed(self):
        """The board of no project folder, kept while a project's board is shown (the canvas menu, "Keep them"): shown
        again as it was left - the project's board is kept for its tab. True if it is shown now."""
        if self.directory is None:
            return True
        session = self.sessions.get("")
        if session is None or not alive(session["stack"]):
            return False
        self.autosave()
        self.stash()
        self.active_left()
        self.board, self.undo, self.directory = session["board"], session["stack"], None
        self.remote_project = session.get("remote")
        self.undo_group.setActiveStack(self.undo)
        self.inspected = session["inspected"]
        self.show_folder()
        self.rebuild()
        self.view.setTransform(session["transform"])
        self.view.centerOn(session["center"])
        text, role = session["notice"]
        self.show_notice(text, role or "secondary")
        return True

    def unnamed_kept(self):
        """Whether a board of no project folder with changes is kept while a project's board is shown."""
        session = self.sessions.get("") if self.directory is not None else None
        return session is not None and alive(session["stack"]) and not session["stack"].isClean()

    def keep_boards(self):
        """Per project: zoom and scroll position, and the board itself while it has changes not applied (so a
        crash or a restart loses nothing). Projects not opened in this run keep what they had."""
        sessions = dict(self.sessions)
        self.stash()
        if self.key_of(self.directory) in self.sessions:  # (an active board shown: its project's saved one, if kept)
            sessions[self.key_of(self.directory)] = self.sessions[self.key_of(self.directory)]
        boards = {}
        for key, session in sessions.items():
            if not alive(session["stack"]) or (not key and session["stack"].isClean()):
                continue  # (the board of no folder: only while it has changes)
            center = session["center"]
            entry = {"zoom": round(session["transform"].m11(), 4), "center": [round(center.x(), 1), round(center.y(), 1)]}
            if not session["stack"].isClean():
                entry["draft"] = scrub_board(session["board"].state())
                if self.sources.get(key):
                    entry["source"] = dict(self.sources[key])
                history = history_of(session["stack"])  # Undo comes back with the draft
                if history is not None:
                    entry["history"] = history
            if not key:
                # The board of no project folder - a new installation's first board, a preset's without a folder, the
                # board of another host's folder: kept too (it was not: closing the app, an update's restart or a
                # crash lost all of it without a word). With the folder of the host it is for, the project file it
                # came from when nobody trusted that one (Start asks first, as before the restart), and whether it
                # was the board shown.
                remote = session.get("remote")
                if remote:
                    entry["remote"] = [str(remote[0]), str(remote[1])]
                if self.untrusted.get(""):
                    entry["untrusted"] = str(self.untrusted[""])
                entry["shown"] = self.directory is None
            boards[key] = entry
        for key, entry in self.saved_boards.items():
            if key not in boards and key not in self.restored:
                boards[key] = entry
        within_budget(boards, self.key_of(self.directory))
        self.state.data["boards"] = boards
        if not getattr(self, "bridges_ended", False):  # (after the quit's end_bridge_waits: as it was written then)
            self.state.data["bridge_waits"] = self.bridge_waits_kept()
        self.state.data["board_host"] = self.host()
        self.state.data["board_host_by_hand"] = self.host_by_hand if self.host_by_hand == self.host() else None

    def restore_saved(self, entry, key=None, directory=None):
        """The draft kept for this project (as an undo step: Undo goes back to the file; Discard drops it),
        and its zoom and scroll position. A draft of a board read from another version of the project file than the
        one there now, or from one nobody trusted, carries what that version set (also what no part of the board
        shows: the security mode, canaries, options no node holds): the project counts as not trusted then, so Start
        waits for Apply, which names all of it and asks."""
        if not isinstance(entry, dict):
            return
        draft = entry.get("draft")
        if isinstance(draft, dict):
            try:
                B.Board.checked(draft, self.sai, self.policy())
            except ValueError as exc:
                applog.log("WARNING", "board", f"{printable(directory or key)}: the changes kept in the app's state "
                           f"file were left out ({printable_text(exc)})")
                draft = None
            before = self.board.state()
            if draft and draft != before and not self.restore_history(entry.get("history"), before, draft,
                                                                      key or ""):
                self.undo.push(Snapshot(self, tr("Restore the changes not applied"), before, draft))
            if draft and draft != before:
                self.draft_notice = tr("Restored the changes not applied when the app was last closed: Undo goes "
                                       "back to the project's file, Discard drops them.")
                applog.log("INFO", "board", f"{printable(directory or key)}: {self.draft_notice}")
                source, now = entry.get("source"), self.sources.get(key)
                if key and directory and not (isinstance(source, dict) and source == now and source.get("trusted")):
                    self.untrusted[key] = PT.path_text(directory)
                    self.reasked = tr(
                        "These changes were made to a version of the project file that is not trusted or no longer "
                        "there: Apply (it shows everything that will be trusted and asks) before you start them.")
        zoom, center = entry.get("zoom"), entry.get("center")
        if isinstance(zoom, (int, float)) and 0.05 <= zoom <= 20:
            self.fitted = True  # not fitted again when first shown
            self.view.setTransform(QTransform.fromScale(zoom, zoom))
            if isinstance(center, list) and len(center) == 2 and all(isinstance(v, (int, float)) and abs(v) < 1e9
                                                                     for v in center):
                self.view.centerOn(QPointF(*center))

    def restore_history(self, history, before, draft, key=""):
        """The steps of Undo kept with a draft (history_of), back on the stack: the file's board BEFORE first, then
        each step, Undo's place where it was. True when it ends at DRAFT on the folder KEY (else nothing is kept of
        it). A Change folder comes back as a step (with what its folders' trust was: take_trust) when its folders
        still are folders and the steps lead from one to the next to KEY's."""
        try:
            steps, index = history["steps"], int(history["index"])
            states = [self.kept_step(step) for step in steps]
            for _text, older, newer, _made, _folders in states:
                B.Board.checked(older, self.sai, self.policy())
                B.Board.checked(newer, self.sai, self.policy())
        except (KeyError, TypeError, ValueError, AttributeError):
            return False
        if not states or not 0 <= index <= len(states):
            return False
        start = self.folder_at_start(states, index, key)
        if start is None:
            applog.log("INFO", "board", "the steps of Undo kept with a draft were left out: their Change folder "
                                        "does not lead to this folder (or a folder of it is gone)")
            return False
        reached = states[index - 1][2] if index else states[0][1]
        if reached != draft:
            return False
        self.undo.clear()
        self.history_restoring = True  # (a Change folder put back changes the board only, not its folder)
        try:
            if states[0][1] != before and start == key:
                self.undo.push(Snapshot(self, tr("Restore the changes not applied"), before, states[0][1]))
            offset = self.undo.count()
            for text, older, newer, made, _folders in states:
                self.undo.push(made(text, older, newer))
            if start != key:
                # (its first steps were made on another folder: no step of them is what this folder's file says -
                # the board counts as changed at each, Undo ends at that folder's board as it was read then)
                self.undo.resetClean()
            self.undo.setIndex(offset + index)
        finally:
            self.history_restoring = False
        if self.board.state() != draft:
            self.history_restoring = True
            try:
                self.undo.setIndex(0)
                self.undo.clear()
            finally:
                self.history_restoring = False
            return False
        return True

    def kept_step(self, step):
        """(text, before, after, make, folders) of a step of Undo as history_of kept it; make(text, before, after) is
        its command, FOLDERS (folder before, folder after) of a Change folder (else None). ValueError for one that
        cannot be put back."""
        text, older, newer, kind = str(step["text"]), step["before"], step["after"], step.get("kind", "snapshot")
        if kind == "snapshot":
            return text, older, newer, lambda t, b, a: Snapshot(self, t, b, a), None
        if kind == "folder":
            folders = [step["before_dir"], step["after_dir"]]
            if not all(f is None or (isinstance(f, str) and os.path.isabs(f)) for f in folders):
                raise ValueError("not a folder")
            trust = {str(k): {"untrusted": v.get("untrusted") if isinstance(v.get("untrusted"), str) else None,
                              "source": v.get("source") if isinstance(v.get("source"), dict) else None}
                     for k, v in (step.get("trust") or {}).items() if isinstance(v, dict)}
            return (text, older, newer, lambda t, b, a: FolderChange(self, t, folders[0], folders[1], b, a, trust),
                    tuple(folders))
        if kind == "host-folder":
            remotes = [step["before_remote"], step["after_remote"]]
            if not all(r is None or (isinstance(r, list) and len(r) == 2 and all(isinstance(v, str) and v for v in r))
                       for r in remotes):
                raise ValueError("not a host's folder")
            remotes = [tuple(r) if r else None for r in remotes]
            return text, older, newer, lambda t, b, a: HostFolderChange(self, t, remotes[0], remotes[1], b, a), None
        raise ValueError(f"a step of an unknown kind: {kind!r}")

    def folder_at_start(self, states, index, key):
        """The key of the folder the steps STATES (kept_step's) start on, when their Change folder steps follow each
        other - each from the folder the one before went to - and the board stands on the folder KEY at INDEX, every
        folder of them still a folder; else None."""
        moves = [state[4] for state in states]  # (folder before, folder after) of a Change folder, else None
        changes = [move for move in moves if move]
        start = current = self.key_of(changes[0][0]) if changes else key
        for position, move in enumerate(moves):
            if position == index and current != key:
                return None
            if move:
                if self.key_of(move[0]) != current or any(f is not None and not os.path.isdir(f) for f in move):
                    return None
                current = self.key_of(move[1])
        return start if index < len(moves) or current == key else None

    def autosave(self):
        """The board's changes kept now (state file: the draft, its Undo, zoom), not after the usual delay: when the
        page is left, another project is shown or the window goes; a crash then loses nothing."""
        if self.state is not None:
            try:
                self.state.flush(wait=False)  # (the writer thread syncs it to the disk; the switch goes on)
            except Exception as exc:  # noqa: BLE001 - never stops the switch
                applog.log("WARNING", "board", f"the board could not be saved: {exc}")

    def commit_edits(self):
        """What is being typed in the inspector, taken now as leaving the field would take it (a list: without the
        pause): before quitting keeps the draft."""
        focused = QApplication.focusWidget()
        if focused is not None and (self.isAncestorOf(focused) or self.inspector_holder.isAncestorOf(focused)):
            focused.clearFocus()  # (a line edit's editingFinished)
        self.commit_lists()
        self.commit_list_fields()

    def commit_field(self):
        """A field of the inspector the keyboard is still in when another part is selected (from the parts list by
        keyboard, a finding, a search): what was typed is taken for the part it was typed for, as leaving the field
        would take it - the rows made anew for the other part dropped it (the bug class of 2026-11-16). The keyboard
        stays where it is."""
        focused = QApplication.focusWidget()
        if isinstance(focused, QLineEdit) and self.inspector_holder.isAncestorOf(focused) and not focused.isReadOnly():
            focused.editingFinished.emit()

    def commit_list_fields(self):
        """A value typed into a list field (list_fields) and not added yet: added now for the part it was typed for -
        another part selected, quitting -, as leaving the field adds it. (Not when the same part's rows are made
        anew: the field made anew keeps it, restore_focus.)"""
        for field in self.inspector_holder.findChildren(LF.ListFields):
            field.take_typed()

    def commit_lists(self):
        """A list field of the inspector takes what was typed 600 ms after the typing stops: taken now (another part
        selected, quitting), not lost."""
        for edit in self.inspector_holder.findChildren(LinesEdit) + self.findChildren(LinesEdit):
            if edit.timer.isActive():
                edit.timer.stop()
                edit.changed.emit(edit.values())

    def hideEvent(self, event):  # noqa: N802
        self.autosave()
        super().hideEvent(event)

    def discard_changes(self):
        """The board as the project's file says, after asking (what is not applied is lost); the board of no
        project folder: a new one."""
        if self.directory and self.may_discard():
            self.undo.setClean()  # (asked already: open_project need not ask again)
            self.discard_draft()
        elif not self.directory and self.dirty() and self.may_discard():
            self.untrusted.pop("", None)
            self.sources.pop("", None)
            self.set_board(B.with_backend(B.from_argv(self.sai, self.default_agent(), []),
                                          self.settings().get("default_backend")), None)
            self.fit()

    def discard_draft(self):
        """Drop the restored changes: the project's board as its file says."""
        if self.directory:
            self.open_project(self.directory, quiet=True)
        self.discard_button.hide()

    def change_folder(self, folder=None):
        """Change folder…: this board on another project folder (FOLDER, else chosen, the current one preselected).
        Every part and setting stays; its main workspace and the place of its project file and changes follow, as
        one undo step; the folder checks run again; nothing is written there before Apply. A folder with a
        .sandbox-ai.json of its own: asked whether that file is loaded instead (its trust checked as always) - else
        the board's settings stay and the file is left alone (Start waits for Apply, which writes the board there).
        With another host chosen: a folder of that host (change_folder_on_host)."""
        if self.host() != LOCAL:
            return self.change_folder_on_host(self.host(), folder)
        if folder is None:
            from .state import file_dialog, run_dialog
            chosen = run_dialog(file_dialog(self, tr("Change folder"), self.project_folder() or "", "folder"))
            folder = chosen[0] if chosen else None
        if not folder:
            applog.log("DEBUG", "board", "Change folder: no folder chosen")
            return False
        folder = os.path.realpath(os.path.expanduser(str(folder)))
        if self.key_of(folder) == self.key_of(self.directory):
            applog.log("INFO", "board", f"Change folder: {printable(folder)} is the board's folder already: nothing "
                                        "changes")
            return False
        # That folder's own board kept with changes not applied (its tab) is replaced by this one: asked, as Clone asks.
        if self.dirty_for(folder) and not ask_first(
                self, "board-discard", tr("Changes not applied"),
                tr("The board of {path} has changes that are not applied. Drop them?", path=printable(folder)),
                tr("Drop the changes"), reject=tr("Keep them")):
            return False
        applog.log("INFO", "board", f"Change folder: from {printable(self.directory or '-')} to {printable(folder)} "
                                    "asked (is there a project file of its own?)")
        asked_by = self.undo  # the board that asks: the answer is for it, not for the one of the tab shown by then

        def looked(has_file, error):
            if self.undo is not asked_by:
                applog.log("INFO", "board", f"Change folder to {printable(folder)}: not changed, another project's "
                                            "board is shown by now")
                return
            if error is not None:
                warn(self, tr("Change folder"), printable_text(error))
                return
            if has_file and confirm(self, tr("Change folder"), tr(
                    "{path} has a project file of its own (.sandbox-ai.json). Load it into the board? (Keep: this "
                    "board's settings stay and that file is left as it is until you apply.)", path=printable(folder)),
                    tr("Load it"), reject=tr("Keep this board")):
                applog.log("INFO", "board", f"Change folder: the project file of {printable(folder)} is loaded "
                                            "instead of the board")
                self.open_project(folder, quiet=True)  # its trust is checked as for any project opened
                return
            self.switch_folder(folder, own_file=bool(has_file))
        background(lambda: os.path.isfile(os.path.join(folder, ".sandbox-ai.json")), owner=self, timeout=30,
                   done=looked)
        return True

    def host_folder(self, host):
        """The board's folder on HOST as it is there: the folder it was opened from (remote_project), else its main
        workspace's path; "" for none - and for this machine's project folder on another host (is_local_folder: a
        path of this machine, never a folder of that host by default; user report 2026-11-19)."""
        if self.remote_project is not None and self.remote_project[0] == host:
            return self.remote_project[1]
        main = next((n for n in self.board.included() if n.kind == "workspace" and
                     str(n.props.get("path", "")).strip()), None)
        path = str(main.props.get("path")).strip() if main is not None else ""
        return "" if self.is_local_folder(host, path) else path

    def is_local_folder(self, host, path):
        """Whether PATH, used for a start on HOST, is this machine's project folder of the board (the folder of its
        project tab) and not a folder of HOST: another host chosen for the board of a project of this machine, and no
        folder of that host opened (remote_project). Never looked at on either machine: by the paths alone."""
        if host == LOCAL or not path or not self.directory or \
                (self.remote_project is not None and self.remote_project[0] == host):
            return False
        here = {posixpath.normpath(str(self.directory)), self.key_of(self.directory)}
        return posixpath.normpath(str(path)) in here

    def change_folder_on_host(self, host, folder=None):
        """Change folder… with HOST chosen at the bottom: FOLDER (else chosen from that host's folders, the board's
        folder there preselected), kept as that host's path as it is there - never resolved or looked at here. Its
        project file is looked for on that host (`wizard trust --show`, in the background: host_project_show); one of
        its own: asked whether it is loaded instead (open_remote_project) - else the board's main workspace and its
        folder follow, its settings kept, as one undo step (host_folder_looked). Nothing is written: a board of
        another host has no Apply (it starts there as shown, --no-config)."""
        current = self.host_folder(host)
        if folder is None:
            folder = RC.choose_folder(self, host, tr("Change folder"), "project", start=current, sai=self.sai)
        folder = str(folder or "").strip()
        if not folder:
            applog.log("DEBUG", "board", "Change folder: no folder chosen")
            return False
        if current and posixpath.normpath(current) == posixpath.normpath(folder):
            applog.log("INFO", "board", f"Change folder: {printable(folder)} on {printable(host)} is the board's "
                                        "folder already: nothing changes")
            return False
        path = PT.config_path(folder)
        if path is None:
            warn(self, tr("Change folder"), tr("Give the absolute path of a folder on {host}.", host=printable(host)))
            return False
        applog.log("INFO", "board", f"Change folder: from {printable(current or '-')} to {printable(folder)} on "
                                    f"{printable(host)} asked (is there a project file of its own there?)")
        self.show_notice(tr("Reading {path} on {host}…", path=printable(path), host=printable(host)))
        asked_by = self.undo  # (the board that asks: see change_folder)
        background(self.sai.host_project_show, host, path, owner=self, timeout=90,
                   done=lambda shown, error: self.undo is asked_by and self.host_folder_looked(host, folder, path,
                                                                                               shown, error))
        return True

    def host_folder_looked(self, host, folder, path, shown, error):
        """What HOST's sandbox-ai said of the project file PATH in FOLDER (change_folder_on_host): not answered -
        said, nothing changes; a file of its own - Load it (open_remote_project) or Keep this board; else (or Keep)
        the board on FOLDER."""
        if host != self.host():  # another host chosen meanwhile: that host's folder is no folder here
            self.show_notice(tr("Not changed: another host was chosen meanwhile."), "notice-warn")
            return False
        if error is not None:
            self.show_notice("")
            applog.log("WARNING", "board", f"Change folder: {printable(host)} did not answer: nothing changed")
            warn(self, tr("Change folder"), tr("{host} did not answer, so its folder {folder} was not looked at: "
                                               "nothing changed. {error}", host=printable(host),
                                               folder=printable(folder), error=printable_text(str(error))[-400:]))
            return False
        own_file = isinstance(shown, dict) and shown.get("digest") is not None
        self.show_notice("")
        if own_file and confirm(self, tr("Change folder"), tr(
                "{path} on {host} has a project file of its own (.sandbox-ai.json). Load it into the board? (Keep: "
                "this board's settings stay; on {host} it starts as shown.)", path=printable(folder),
                host=printable(host)), tr("Load it"), reject=tr("Keep this board")):
            applog.log("INFO", "board", f"Change folder: the project file of {printable(folder)} on {printable(host)} "
                                        "is loaded instead of the board")
            return self.open_remote_project(folder)  # its trust asked about before its start, as always
        return self.switch_host_folder(host, folder, own_file)

    def switch_host_folder(self, host, folder, own_file=False):
        """The board on HOST's FOLDER, kept as it is: its main workspace (the one on the board's folder there, else
        the first; none: one added) and its folder follow, one undo step."""
        current = self.host_folder(host)
        before = self.board.state()
        board = B.Board.from_state(before)
        workspaces = [n for n in board.of_kind("workspace") if str(n.props.get("path", "")).strip()]
        main = next((n for n in workspaces if current and posixpath.normpath(str(n.props["path"]).strip()) ==
                     posixpath.normpath(current)), None) or (workspaces[0] if workspaces else None)
        if main is not None:
            main.props["path"] = folder
        else:
            added = board.add("workspace", path=folder)
            added.x, added.y = B.snap(40.0, self.grid()), B.snap(40.0, self.grid())
        self.undo.push(HostFolderChange(self, tr("Change folder"), self.remote_project, (host, folder), before,
                                        board.state()))
        applog.log("INFO", "board", f"Change folder: the board is on {printable(folder)} on {printable(host)} now "
                   f"(main workspace {'moved' if main is not None else 'added'}" +
                   ("; its own project file there is not shown: the board starts as shown)" if own_file else ")"))
        if own_file:
            self.show_notice(tr("{path} on {host} has a project file of its own that this board does not show: on "
                                "{host} the board starts as shown (--no-config).", path=printable(folder),
                                host=printable(host)), "notice-warn")
        return True

    def move_to_host_folder(self, remote, state):
        """HostFolderChange's step: the board's folder on its host REMOTE ((host, folder) or None) and its parts as
        STATE say; the checks run again."""
        self.restore(state)
        self.remote_project = tuple(remote) if remote else None
        self.show_folder()
        self.refresh()

    def switch_folder(self, folder, own_file=False):
        """The board on FOLDER, kept as it is (change_folder): one undo step; OWN_FILE: the folder's own project file
        is left alone (the board does not show it: Start waits for Apply)."""
        before_dir, before = self.directory, self.board.state()
        board = B.Board.from_state(before)
        workspaces = board.of_kind("workspace")
        main = next((n for n in workspaces if self.key_of(n.props.get("path")) == self.key_of(before_dir)), None) \
            or (workspaces[0] if workspaces else None)
        if main is not None:
            main.props["path"] = folder
        # A board read from a project file nobody trusted carries what that file set (also what no part shows): on
        # the new folder it is not trusted either - as a clone of it is not - until Apply shows it all and asks.
        # (also a board of no folder: one read from another host's untrusted file, this machine chosen since)
        carried = self.untrusted.get(self.key_of(before_dir))
        if own_file:
            self.untrusted[self.key_of(folder)] = PT.path_text(folder)
            self.reasked = tr("{path} has a project file of its own that this board does not show: Apply writes the "
                              "board there (it shows what changes and asks) before you start it.", path=printable(folder))
        elif carried:
            self.untrusted[self.key_of(folder)] = carried
        self.sources[self.key_of(folder)] = {"digest": None, "trusted": not (own_file or carried)}
        self.undo.push(FolderChange(self, tr("Change folder"), before_dir, folder, before, board.state()))
        applog.log("INFO", "board", f"Change folder: the board is on {printable(folder)} now (main workspace "
                   f"{'moved' if main is not None else 'none'}; " + ("its own project file is left alone: Start waits "
                                                                    "for Apply)" if own_file else "no project file "
                                                                    "there: Apply writes it)"))
        self.show_reasked()
        return True

    def move_to_folder(self, folder, state, step=None):
        """FolderChange's step: the board's folder FOLDER and its parts as STATE say; the checks run again, the
        window's project follows. The board moves with its Undo: what was kept under its old folder (this very board,
        as it was when its tab was last left) and under the new one (that folder's own board: asked about in
        change_folder) is not kept beside it - the old folder's tab reads its project again. Left there, two kept
        boards shared one Undo, and loading one of them deleted it under the other (an exception at every later
        switch to that tab). A STEP that came back from the state file brings FOLDER's trust as it was (take_trust)."""
        if self.key_of(folder) != self.key_of(self.directory):
            for key in (self.key_of(self.directory), self.key_of(folder)):
                self.drop_kept(key)
        if step is not None and step.trust and folder and self.key_of(folder) in step.trust:
            self.take_trust(folder, step.trust.pop(self.key_of(folder)))
        self.directory = str(folder) if folder else None
        self.show_folder()
        self.restore(state)
        self.refresh()
        if self.directory:
            self.opened.emit(self.directory)

    def take_trust(self, folder, record):
        """FOLDER's trust as a step of Change folder kept it in the state file (folder_trust's RECORD), the board back
        on it after a restart (R2-18): trusted only when nothing said it was not and its project file is the very
        version it was then, trusted (none there: as none was) - else Start waits for Apply, which shows everything
        it trusts and asks. Looked at once per step and folder: afterwards the page's own bookkeeping holds."""
        key = self.key_of(folder)
        try:
            review = self.sai.review_project(folder)
            now = {"digest": review.digest, "trusted": bool(review.trusted)}
        except FileNotFoundError:
            now = {"digest": None, "trusted": True}
        except (OSError, ValueError):
            now = None
        record = record if isinstance(record, dict) else {}
        source, untrusted = record.get("source"), record.get("untrusted")
        if now is not None and now["trusted"] and source == now and not untrusted:
            self.sources[key] = now
            self.untrusted.pop(key, None)
            return True
        self.sources[key] = {"digest": now["digest"] if now else None, "trusted": False}
        self.untrusted[key] = str(untrusted) if untrusted else PT.path_text(folder)
        applog.log("INFO", "board", f"{printable(folder)}: the board is back on it (Undo of Change folder after a "
                                    "restart); its project file is not trusted, or not the version it was: Start waits "
                                    "for Apply")
        return False

    def project_folder(self):
        return self.directory or (self.board.of_kind("workspace")[0].props.get("path")
                                  if self.board.of_kind("workspace") else None)

    def preset_folder(self):
        """The folder a preset's board gets as its workspace: the project's here; on another host the board's folder
        there (host_folder) - never this machine's project folder - else none."""
        host = self.host()
        return self.project_folder() if host == LOCAL else (self.host_folder(host) or None)

    def open_gallery(self):
        """The preset gallery: the preset chosen (its placeholders filled in, or left for later) becomes the
        board, after asking whether unapplied changes may go."""
        from .preset_gallery import PresetGallery
        gallery = PresetGallery(self.sai, self.preset_folder(), self.default_agent(), self.policy(), self.board,
                                self, self.settings().get("default_backend"), host=self.host())
        self.gallery = gallery
        chosen = gallery.result_ if gallery.exec() == gallery.DialogCode.Accepted else None
        widgets.drop_after_exec(gallery)  # (made anew each time)
        if chosen is None:
            return None
        preset, values = chosen
        return self.new_from_preset(preset, values)

    def new_from_preset(self, preset, values=None, start=True):
        """The board of PRESET (a Preset, or the key or id of one of the board's host's catalogue: its sandbox-ai
        presets, the app's own and yours) for the current project; VALUES fill in its placeholders (None: they stay,
        shown as problems until filled in on the board)."""
        from . import presets
        if not self.may_discard():
            return None
        if isinstance(preset, str):
            preset = presets.catalogue(self.sai, self.host()).find(preset)
        host = self.host()
        folder = self.preset_folder()
        # Another host: the preset's folder is that host's (the folder of it the board is on, else none), and the
        # board stays the board of what it was - of that host's folder (remote_project), or of this machine's project
        # tab. Loaded as the board of a project of this machine at that host's path, the window opened it here and
        # said "... is not a folder" (user report 2026-11-19).
        remote = self.remote_project if self.remote_project is not None and self.remote_project[0] == host else None
        directory = folder if host == LOCAL else (None if remote is not None else self.directory)
        applog.log("INFO", "board", f"new board from the preset {printable(getattr(preset, 'id', '?'))} "
                   f"({getattr(preset, 'source', '?')}) for {printable(folder or 'no folder')}"
                   + (f" on {printable(host)}" if host != LOCAL else "")
                   + (f", {len(values)} value(s) filled in" if values else ", its placeholders left to fill in"
                      if values is None else ""))
        board = presets.build(self.sai, preset, folder, agent=self.default_agent(), values=values,
                              grid=self.grid(), backend=self.settings().get("default_backend"), host=host)
        self.load(board, directory, positioned=True)
        if remote is not None:
            self.remote_project = remote  # (load forgets it: the board of that host's folder still)
            self.show_folder()
        # Not applied: no project file says this board (Apply writes it). It counted as unchanged - the preset's
        # board (a locked one, say) was gone with the next start of the app, the project's default in its place,
        # and closing its tab asked nothing.
        self.undo.resetClean()
        self.own_preset = preset if preset.source == "mine" else None  # (Save as preset… offers to update it)
        if B.placeholders(board) and values is not None:  # values given and some left empty: asked again, by name
            self.fill_in()
        self.say_left_to_fill()
        # One click prepares AND starts (START: Create; a preset picked in the Start page's chooser only fills it in):
        # what the preset needs (an identity, an image variant) made now, then its start - also when nothing had to be
        # made (it started only when something was missing). With placeholders left the Start asks for them.
        go_on = self.checked_preset_start() if start and not B.placeholders(self.board) else None
        if not self.check_prerequisites(then=go_on, why="preset") and go_on is not None:
            go_on()
        return board

    def checked_preset_start(self):
        """A preset's start (preset_continuation) once the launcher's check of its board is in: right after the board
        was loaded no verdict is there yet, and a board the launcher refuses opened a terminal that failed. None on a
        page without a Start of its own."""
        start = self.preset_continuation()
        if start is None:
            return None

        def go_on():
            state, host = self.board.state(), self.host()
            self.after_check = lambda: start() if self.board.state() == state and self.host() == host else \
                self.changed_while_waiting(tr("the launcher's check ran"))
            self.check()
        go_on.preset = True
        return go_on

    def save_board(self):
        """Save (button, Ctrl+S): the board where it belongs - into the preset of yours it was made from, at once and
        without a question (its name, description, category and notes kept; its folders kept if it kept them), else
        into the project file (Apply), else as a new preset of yours (Save as preset…'s dialog). "preset", "project"
        or None (nothing saved)."""
        from . import presets as PR
        current = None
        if getattr(self, "own_preset", None) is not None:
            current = {p.id: p for p in PR.load_mine(self.sai)[0]}.get(self.own_preset.id)
        if current is not None:
            folders = [p.default for p in current.placeholders if p.kind == "folder" and p.default]
            generated = PR.machine_specific(list(current.options), folders, host=self.host())  # (written anew)
            try:
                preset = PR.from_board(self.sai, self.board, current.title, current.description,
                                       current.category or "simple", ident=current.id,
                                       keep=bool(folders) or "--workspace" in current.options,
                                       notes=[n for n in current.notes if n != generated], host=self.host(),
                                       like=current)
                PR.add_mine(self.sai, preset)
            except (OSError, ValueError) as exc:
                warn(self, tr("Not saved"), printable_text(exc))
                return None
            self.own_preset = preset
            applog.log("INFO", "board", f"Save: into your preset {printable(preset.id)} ({printable(preset.title)})")
            self.show_notice(tr("Saved into your preset {name}.", name=printable(preset.title)), "notice-ok")
            return "preset"
        if self.project_folder() and self.host() == LOCAL:  # (another host's board: no project file of this machine)
            applog.log("INFO", "board", f"Save: into the project file of {printable(self.project_folder())} (Apply)"
                       + (" - the active board of a session" if self.active is not None else ""))
            written = self.apply(lead=self.save_lead())
            if written and self.active is not None:
                self.active["saved_now"] = True  # (the saved board is this one now: Show the saved board reads it)
            return "project" if written else None
        applog.log("INFO", "board", "Save: no folder and no preset of yours: as a new preset (Save as preset…)")
        return "preset" if self.save_as_preset() is not None else None

    def save_as_preset(self, choices=None):
        """The board as a preset of yours (SavePresetDialog unless CHOICES: name, description of several lines,
        category, notes, the folders and values kept by default); made from one of yours (own_preset), it replaces that
        one after asking, unless unticked. The preset, or None."""
        from . import presets as PR
        from .preset_gallery import SavePresetDialog, save_board_preset
        mine = {p.id: p for p in PR.load_mine(self.sai)[0]}
        current = mine.get(self.own_preset.id) if getattr(self, "own_preset", None) is not None else None
        if choices is None:
            dialog = SavePresetDialog(self, self.sai, current)
            accepted = dialog.exec() == QDialog.DialogCode.Accepted
            choices = dialog.choices() if accepted else None
            widgets.drop_after_exec(dialog)  # (made anew each time)
            if not accepted:
                applog.log("INFO", "board", "Save as preset: cancelled")
                return None
        applog.log("INFO", "board", f"Save as preset: {printable(choices.get('title', ''))!r}, category "
                   f"{printable(choices.get('category') or 'simple')}, folders and values kept "
                   f"{bool(choices.get('keep', True))}" + (f", replacing {printable(current.id)}" if current is not None
                                                           and choices.get("replace") else ""))
        preset = save_board_preset(self, self.sai, self.board, choices, replacing=current, host=self.host())
        applog.log("INFO" if preset is not None else "WARNING", "board", "Save as preset: " + (
            f"saved as {printable(preset.id)}" if preset is not None else "not saved (see the message before)"))
        if preset is not None:
            self.own_preset = preset
            self.show_notice(tr("Saved as your preset {name}: New from preset… lists it under My presets.",
                                name=printable(preset.title)), "notice-ok")
        return preset

    def bundle_name(self):
        """The name the board's bundle offers: its preset's, its folder's, else "board"."""
        if getattr(self, "own_preset", None) is not None:
            return self.own_preset.title
        folder = self.project_folder() or (self.remote_project[1] if self.remote_project else None)
        return os.path.basename(str(folder).rstrip("/")) if folder else "board"

    def export_board(self):
        """Export…: the board shown as one file (sandbox-ai board export --board -, on the board's host), where the
        human chooses (bundle_dialogs.ExportDialog: the images too when asked). Nothing of the board changes."""
        if not self.sai.board_bundle_supported():
            warn(self, tr("Export"), backend.too_old(tr(
                "This sandbox-ai cannot export a board yet ({command}): update it.", command="sandbox-ai board export"), LOCAL))
            return None
        self.commit_edits()
        from .bundle_dialogs import ExportDialog
        name = self.bundle_name()
        document = B.bundle_document(self.sai, self.board, name)
        applog.log("INFO", "board", f"Export…: the board {printable(name)} (host {printable(self.host())})")
        dialog = ExportDialog(self, self.sai, name, board=document, host=self.host(), owner=self)
        dialog.exec()
        widgets.drop_after_exec(dialog)
        return dialog.written

    def import_session_state(self):
        """Import a session with its state…: session_state_dialogs.ImportDialog (sandbox-ai session import, checked
        first) - the session it makes is on the Sessions page, to resume."""
        try:
            supported = self.sai.session_state_supported()
        except Exception as _exc:  # noqa: BLE001 - not known: said as not supported
            applog.swallowed("board", "import_session_state: not known", _exc)
            supported = False
        if not supported:
            warn(self, tr("Import a session"), backend.too_old(tr(
                "This sandbox-ai cannot import a session yet ({command}): update it.", command="sandbox-ai session import"), LOCAL))
            return None
        from . import session_state_dialogs as SSD
        return SSD.open_import(self, self.sai, owner=self)

    def import_board(self, path=None):
        """Import…: a board's or session's file taken in on the board's host (bundle_dialogs.ImportDialog: its plan
        first, Import asked), then shown here - not started."""
        if not self.sai.board_bundle_supported():
            warn(self, tr("Import a board"), backend.too_old(tr(
                "This sandbox-ai cannot import a board yet ({command}): update it.", command="sandbox-ai board import"), LOCAL))
            return None
        from .bundle_dialogs import ImportDialog
        dialog = ImportDialog(self, self.sai, host=self.host(), path=path, owner=self,
                              imported=lambda document, host: alive(self) and self.show_imported(document, host))
        dialog.exec()
        widgets.drop_after_exec(dialog)
        return dialog.done_with

    def show_imported(self, document, host):
        """The board `sandbox-ai board import` kept (DOCUMENT), shown for its main workspace (on HOST: its folder there),
        after asking whether unapplied changes may go. Not started: Start does that, as for any board."""
        if host != self.host():
            self.show_notice(tr("Imported on {host}: choose that host to see the board.", host=printable(host)),
                             "notice-warn")
            return False
        try:
            board, folder = B.imported_board(self.sai, document)
            B.Board.checked(board.state(), self.sai, self.policy())  # (shown only when a board can show it)
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            self.show_notice(tr("The imported board cannot be shown: {error}", error=printable_text(exc)),
                             "notice-warn")
            return False
        if not self.may_discard():
            return False
        if host == LOCAL and not self.may_drop_kept(folder):
            return False
        if host == LOCAL:
            self.load(board, folder, positioned=True)
        else:
            self.load(board, None, positioned=True)
            self.remote_project = (host, folder) if folder else None
            self.show_folder()
        self.undo.resetClean()  # (not applied: no project file says this board - kept as a draft like a preset's)
        applog.log("INFO", "board", f"Import…: the board {printable(document.get('name'))} shown (not started)")
        self.show_notice(tr("Imported board {name}: check it, then Start (it was not started).",
                            name=printable(document.get("name"))), "notice-ok")
        return True

    def prerequisite_argv(self):
        """The launcher options the board starts with (what prerequisites.Prerequisites reads its needs from)."""
        return B.launcher_argv(self.sai, self.board, local=self.host() == LOCAL, rules_there=self.rules_there())

    def prerequisite_agent(self):
        return B.values(self.board)[0]

    def prerequisite_login_agents(self):
        """With the Team part: every member's agent (each with the team's options and its own), all on the board's
        host - asked for before team start runs there, as a single start's agent is; else the board's agent and those
        --with."""
        values = B.team_values(self.sai, self.board, local=self.host() == LOCAL, rules_there=self.rules_there()) \
            if B.team_node(self.board) is not None else None
        if not values:
            return super().prerequisite_login_agents()
        from .prerequisites import login_needs
        found = []
        for agent in values["agents"]:
            own = [word for option, value in (values["member_options"].get(agent) or {}).items()
                   for word in (option, value)]
            found += login_needs(agent, [*values["options"], *own])
        return list(dict.fromkeys(found))

    def prerequisite_own_servers(self):
        return set(B.project_servers(self.board))

    def prerequisite_apply_options(self, add, remove, flags=()):
        """A way to start chosen in the prerequisites' question (the launcher's plan: an agent beside the lead for
        --with claude, the Cairn part's workers for --cairn-workers): the board's start line changed so and put
        onto the board's own parts (take_start: an agent part made, the Cairn part's workers set - one step of
        Undo), as an edit of its Expert line would. False with a Team part (the members' options are the team's) or
        when the board does not take the line as asked; the ways are then said instead."""
        from .prerequisites import changed_options
        if B.team_node(self.board) is not None:
            return False
        try:
            agent, argv, agent_args = B.start_argv(self.sai, self.board)
            wanted = changed_options(argv, add, remove, flags)
            serial = self.board.serial
            if self.take_start(agent, wanted, agent_args):
                # (the same start, changed as chosen: what it is about stays - its preparation goes on with it)
                self.board.serial = serial
            now = B.start_argv(self.sai, self.board)[1]
        except Exception as exc:  # noqa: BLE001 - not applied: the ways are said
            applog.log("WARNING", "board", f"the chosen way to start ({' '.join(add)}) was not put onto the board: "
                                           f"{applog.error_text(exc)}")
            return False
        words = [piece for word in map(str, now) for part in (word.split("=", 1) if word.startswith("--") else [word])
                 for piece in ([part] if part.startswith("--") else part.split(","))]  # (--with a,b: each its word)
        applied = all(word in words for word in add) and (bool(add) or not any(word in words
                                                                            for word in [*remove, *flags]))
        applog.log("INFO", "board", f"the chosen way to start put onto the board: {' '.join(add) or '-'}"
                   + ("" if applied else " - not as asked: the ways are said"))
        return applied

    def prerequisite_workspace(self, host, argv):
        """The start's workspace when it is a folder of HOST: on another host not this machine's project folder (the
        board of a project here with that host chosen), which is no folder there to offer an MCP server."""
        workspace = super().prerequisite_workspace(host, argv)
        return None if self.is_local_folder(host, workspace) else workspace

    def prerequisite_mcp_entries(self):
        return {n.props["name"]: n.props["entry"] for n in self.board.of_kind("mcp")
                if isinstance(n.props.get("name"), str) and isinstance(n.props.get("entry"), str)}

    def prerequisite_context(self):
        return (self.host(), self.board.serial, str(getattr(self, "directory", "") or ""))

    def keep_lineage(self):
        """The board shown was made by an edit of this page (change, a step of Undo): its number is noted as the
        board it came from (identity_of)."""
        if self.board.lineage != self.board.serial:
            self.__dict__.setdefault("board_lineages", {})[self.board.serial] = self.board.lineage

    def identity_of(self, context):
        """CONTEXT (host, board number, folder) with the number of the board it was made from by an edit: the same
        board across a part moved or an Undo. A number no edit of this page made (another board loaded, a preset,
        another project's tab) stays itself: another start."""
        if not (isinstance(context, tuple) and len(context) == 3):
            return context
        host, serial, directory = context
        return (host, self.__dict__.get("board_lineages", {}).get(serial, serial), directory)

    def prerequisite_label(self):
        folder = self.directory or (self.remote_project[1] if self.remote_project else "")
        if not folder:
            return tr("the board without a folder") if self.host() == LOCAL else \
                tr("the board without a folder on {host}", host=printable(self.host()))
        return tr("the board of {folder}", folder=printable(folder)) if self.host() == LOCAL else \
            tr("the board of {folder} on {host}", folder=printable(folder), host=printable(self.host()))

    def start_waits(self):
        """What a Start waits for on the Board itself, in words (None: nothing): the launcher's check asked again, your
        images read, team start's check (start_under_way)."""
        if getattr(self, "after_check", None) is not None:
            return tr("the launcher's check of the board")
        if getattr(self, "after_images", None) is not None:
            return tr("your images being read")
        if getattr(self, "after_team_check", None) is not None:
            return tr("team start's check of the team")
        return None

    def changed_while_waiting(self, what):
        """A Start that waited for WHAT does not go on: the board or its host changed meanwhile. Said when the start
        was promised to go on (its preparation's tab), else only logged as before."""
        promise = self.promised() or next(iter((self.__dict__.get("start_promises") or {}).values()), None)
        why = tr("the board was changed while {what}: press Start to start it as it is now.", what=what)
        if promise is None:
            applog.log("INFO", "board", f"not started: {why}")
            return None
        self.start_not_continued(promise.context, why, [(tr("Start it now"), self.raw_start_of(promise.context))])
        return None

    def say_left_to_fill(self):
        """The placeholders still to fill in, by the preset's names for them (the parts are outlined in red)."""
        left = B.placeholders(self.board)
        if left:
            names = ", ".join(B.placeholder_label(self.board, marker) for marker, _ in left)
            self.show_notice(tr("To fill in: {names}. Start asks for them; the parts are outlined in red.",
                                names=printable(names)), "notice-warn")

    def fill_in(self):
        """A form for every placeholder still on the board (the preset's labels and hints, the same fields as the
        gallery's): what is filled in goes onto the board as one undo step. True when none is left."""
        left = B.placeholders(self.board)
        if not left:
            return True
        from .preset_gallery import PlaceholderForm
        from . import presets as PR

        images = B.board_image_markers(self.board)  # a service's image: offered from your images

        class Left:  # what PlaceholderForm reads of a preset
            agent = None
            title = tr("the board")
            # (a workspace left to fill in: the project's folder offered - PR.workspace_markers)
            options = tuple(word for node in self.board.of_kind("workspace")
                            if B.PLACEHOLDER.fullmatch(str(node.props.get("path") or ""))
                            for word in ("--workspace", str(node.props.get("path"))))
            placeholders = tuple(PR.Placeholder(marker, B.placeholder_label(self.board, marker),
                                                (self.board.labels.get(marker) or ["", ""])[1] if
                                                len(self.board.labels.get(marker) or []) > 1 else "",
                                                names="image" if marker in images else "")
                                 for marker, _ in left)

            @staticmethod
            def text(value):
                return value
        form = PlaceholderForm(self.sai, Left, self, agent=B.values(self.board)[0], host=self.host(),
                               folder=self.preset_folder() if not B.PLACEHOLDER.fullmatch(
                                   str(self.preset_folder() or "")) else None)
        if widgets.AUTO_ANSWER is not None or widgets.exec_dropped(form) != QDialog.DialogCode.Accepted:
            return False
        values = {k: v for k, v in (form.values() or {}).items() if str(v or "").strip()}
        if values:
            self.change(tr("Fill in"), lambda: B.fill(self.board, values, self.sai))
        return not B.placeholders(self.board)

    def new_from_template(self, name=None):
        """A built-in preset by name, its placeholders left to fill in (kept for older callers)."""
        return self.new_from_preset(name or "development")

    def choose_host_by_hand(self, host):
        """Choose HOST on the Board for something the human asked for here (New project, New project on the Board from
        a sandbox, Use for a new start, a start line, a profile): it counts as the list's own choice - following the
        session of another page does not take it away (board_follow.follow). False: not among the Board's hosts."""
        if not self.host_choice.choose(host or LOCAL):
            return False
        self.host_by_hand = self.host()
        return True

    def new_from_start(self, host, agent, argv, agent_args=(), name=""):
        """A new board of no project folder for the start AGENT ARGV -- AGENT_ARGS of a session NAME of HOST (New project
        on the Board from this sandbox): HOST chosen beside Apply, the parts of its start, nothing applied - Apply
        writes a project file, Start starts it. False when the board shown has changes the human keeps, HOST is not a
        host the Board starts on, or the settings cannot be shown as a board."""
        if not self.may_discard():
            return False
        if self.dirty_for(None) and self.directory is not None and not self.may_discard_unnamed():
            return False  # (a board of no folder kept with changes: shown, not replaced unasked)
        if host != self.host() and not self.choose_host_by_hand(host):
            warn(self, tr("New project on the Board"), tr("{host} is not among the hosts the Board starts on.",
                                                          host=printable(host)))
            return False
        try:
            board = B.from_argv(self.sai, agent, list(argv), list(agent_args))
            B.Board.checked(board.state(), self.sai, self.policy())
        except Exception as exc:  # noqa: BLE001 - settings of a session this app cannot show as a board
            applog.log("INFO", "board", f"the settings of {printable(name)} are not shown: {applog.error_text(exc)}")
            warn(self, tr("New project on the Board"), printable_text(exc))
            return False
        applog.log("INFO", "board", f"new board from the start of the session {printable(name)}"
                   + (f" on {printable(host)}" if host != LOCAL else ""))
        self.load(board, None)
        self.undo.resetClean()  # (not applied: no project file says this board)
        self.show_notice(tr("The settings of {name}, as a new board: Apply writes them into a project file, Start "
                            "starts them.", name=printable(name)), "notice-ok")
        return True

    # -- New project…: on this machine (the wizard) or in a folder of a host (todos.txt board 10) --

    def new_project(self, ask=True):
        """New project… (its button, the canvas's menu, File > New project…, the tabs' +): where the project
        is - this machine or a host of sandbox-ai hosts, asked only while there is such a host -; this machine: the
        wizard (ASK: the board's unapplied changes asked about first), a host: new_project_on."""
        self.host_choice.reload()  # (a host added meanwhile is offered)
        hosts = [self.host_choice.itemData(index) for index in range(self.host_choice.count())]
        if len(hosts) <= 1:
            return self.open_wizard(ask)
        host = widgets.choose_in_list(self, tr("New project"), tr(
            "Where is the new project? On this machine the wizard sets it up step by step. On a host, its folder "
            "there is chosen (and created there if it is not), and the board starts on that host."),
            [(host, tr("This machine") if host == LOCAL else printable(host)) for host in hosts], tr("New project"),
            default=self.host())
        if host is None:
            return None
        if host == LOCAL:
            if self.host() != LOCAL:
                self.choose_host_by_hand(LOCAL)
            return self.open_wizard(ask)
        return self.new_project_on(host)

    def new_project_on(self, host):
        """A new project in a folder of HOST. Its sandbox-ai must read project files there (`wizard trust --show`,
        as the Board opens a host's folder): else refused with the update to do, before anything is made. Then the
        folder is chosen from HOST's folders or typed (RC.choose_folder: New folder… there too), one not there yet is
        created there after asking (RF.project_folder, over SFTP) - never anything on this machine -, and it is
        opened as HOST's project (open_remote_project, HOST chosen beside Apply) and kept among HOST's recent folders.
        True while it goes on in the background."""
        self.show_notice(tr("Asking {host} whether its sandbox-ai can read a project there…", host=printable(host)))
        background(lambda: self.sai.require_options(host, ("wizard", "trust"), ["--show", "--json"]), owner=self,
                   timeout=90, done=lambda _result, error: self.new_project_checked(host, error))
        return True

    def new_project_checked(self, host, error):
        title = tr("New project on {host}", host=printable(host))
        if error is not None:
            text = printable_text(str(error)) if isinstance(error, backend.HostTooOld) else \
                tr("{host} did not answer.", host=printable(host)) if isinstance(error, TimeoutError) else \
                printable_text(str(error))
            self.show_notice(tr("No new project on {host}: {reason}", host=printable(host), reason=text),
                             "notice-error")
            warn(self, title, text)
            return False
        self.show_notice("")
        # (beside the board's folder there, if it has one - a new project is no folder inside it -, else its HOME)
        start = posixpath.dirname(self.host_folder(host).rstrip("/")) if self.host_folder(host) else ""
        folder = RC.choose_folder(self, host, tr("Folder of the new project"), "project", start=start, sai=self.sai)
        folder = str(folder or "").strip()
        if not folder:
            return False
        if not backend.valid_directory(folder):
            warn(self, title, tr("Give the absolute path of a folder on {host}.", host=printable(host)))
            return False
        self.new_project_folder(host, folder)
        return True

    def new_project_folder(self, host, folder, create=False):
        """Whether FOLDER is on HOST (CREATE: made there), in the background; then new_project_found."""
        self.show_notice(tr("Creating {path} on {host}…", path=printable(folder), host=printable(host)) if create
                         else tr("Looking for {path} on {host}…", path=printable(folder), host=printable(host)))
        background(lambda: RF.project_folder(self.sai, host, folder, create=create), owner=self,
                   timeout=RC.CONNECT_WAIT + RC.MKDIR_WAIT,
                   done=lambda found, error: self.new_project_found(host, folder, found, error))

    def new_project_found(self, host, folder, found, error):
        title = tr("New project on {host}", host=printable(host))
        if error is not None:
            text = tr("{host} did not answer.", host=printable(host)) if isinstance(error, TimeoutError) else \
                printable_text(str(error))
            self.show_notice(tr("No new project on {host}: {reason}", host=printable(host), reason=text),
                             "notice-error")
            warn(self, title, text)
            return False
        if found == "missing":
            self.show_notice("")
            if not confirm(self, title, tr("{path} is not on {host} yet. Create the folder there?",
                                           path=printable(folder), host=printable(host)), tr("Create")):
                return False
            self.new_project_folder(host, folder, create=True)
            return True
        if self.host() != host and not self.choose_host_by_hand(host):
            warn(self, title, tr("{host} is not among the hosts the Board starts on.", host=printable(host)))
            return False
        RC.remember_folder(host, folder)  # (the folders of HOST offered first next time: Recent folders on HOST)
        applog.log("INFO", "board", f"new project {printable(folder)} on {printable(host)}"
                                    + (" (folder created there)" if found == "created" else ""))
        return self.open_remote_project(folder)

    def open_wizard(self, ask=True):
        if ask and not self.may_discard():
            return None
        from .wizard import SandboxWizard
        wizard = SandboxWizard(self.sai, self.settings, self, board_host=self.host())
        wizard.written.connect(lambda board, directory: self.wizard_written(board, directory, asked=ask))
        wizard.board_wanted.connect(self.board_for_host)
        wizard.terminal_wanted.connect(self.wizard_on_host)
        wizard.exec()
        widgets.drop_after_exec(wizard)  # (made anew each time; it wrote what it wrote before it closed)
        return wizard

    def wizard_on_host(self, host):
        """The project wizard of HOST, in a terminal there (`sandbox-ai wizard new` over SSH)."""
        self.terminal(self.sai.host_terminal(host, "wizard", "new"), f"sandbox-ai wizard new ({printable(host)})",
                      embedded=None, cwd=None)

    def board_for_host(self):
        """The wizard is for this machine; "Use the Board for a host" lands here: the host is chosen beside Apply."""
        self.show_notice(tr("Choose the host the board starts on (beside Apply), then a preset (New from preset…) or "
                            "the parts; paths are that host's, typed in."), "notice-warn")
        self.host_choice.setFocus()

    def wizard_written(self, board, directory, asked=True):
        """Show the board the wizard wrote. Opened without asking first (new_project) and written for the
        folder of the board shown, it would replace that board's unapplied changes: asked now."""
        if not asked and self.key_of(directory) == self.key_of(self.directory) and not self.may_discard():
            return  # the board stays, with its changes (the wizard's file is written all the same)
        if not self.may_drop_kept(directory):  # (another project's tab with changes of its own: kept, shown)
            self.activate(directory)
            return
        self.load(board, directory)

    def show_board(self, board, directory):
        """Open BOARD (e.g. from the wizard) for the project DIRECTORY."""
        self.load(board, directory)

    # -- the host it starts on --

    def host(self):
        return self.host_choice.current()

    def host_changed(self):
        """Another host: Apply (it writes this machine's project file) only here; the launcher's verdict, the dry
        run and the start from that host's launcher, whose options are read in the background."""
        host = self.host()
        remote = host != LOCAL
        self.host_failed = {key: when for key, when in self.host_failed.items() if key[0] != host}  # asked again
        self.check_pending = self.check_running  # an answer for the host before is dropped; this one's after it
        # What the launcher of the host before said of this very board (its findings, the buttons of its refusal) is
        # not this host's: gone until this host's own check comes.
        self.launcher_found, self.tools_found, self.launcher_state, self.tools_state = [], [], None, None
        self.launcher_refusal = (None, None, None)
        # (nor its dry run's plan: it is keyed by the board alone, and this very board on the host before showed its
        # registries and what its parts open in the Toolchains and Network parts until this host's check came)
        self.plan_found = (None, None)
        self.offered_keys, self.build_commands, self.bypass_target = [], [], None
        for button in (self.secret_button, self.unlock_button, self.build_button, self.bypass_button):
            button.hide()
        self.show_ways([])
        self.fill_findings()
        self.show_toolchain_needs()
        self.show_reach()
        self.host_note.setVisible(remote)
        self.llm_servers = None  # the agent's Model server: that host's servers, read again (load_llm_servers)
        self.llm_problem = None
        self.__dict__.get("mcp_known", {}).pop(host, None)  # that host's MCP servers, read again (mcp_names)
        self.__dict__.get("host_defaults", {}).pop(host, None)  # its defaults, read again (intro_default)
        # that host's images, templates and variants, read again (a read of the host before: its answer dropped)
        self.user_images, self.image_bases, self.image_templates = None, None, None
        self.kit_inventory, self.kit_loading = None, False  # that host's kits, read again (load_kit_inventory)
        if remote:
            self.host_note_base = tr(
                "Starts on {host}: folders and files are {host}'s (… and Open project folder… list {host}'s folders), "
                "and its sandbox-ai checks the board.", host=printable(host))
            self.host_note.setText(self.host_note_base)
        if self.remote_project is not None and self.remote_project[0] != host:
            # (the board stays as it is; its folder is that other host's, which the label no longer claims for this)
            self.remote_project = None
            self.show_folder()
        self.inspect_timer.start()  # the path fields: a chooser of the host chosen now
        self.policy_host_changed()  # (that host's own policy judges the board: read there; the note)
        self.check_timer.start(0)

    def host_options_read(self, host, agent, found, error):
        self.host_reading.discard((host, agent))
        self.host_known[(host, agent)] = set(found) if error is None and found else None
        if self.host_known[(host, agent)] is None:
            self.host_failed[(host, agent)] = time.monotonic()  # asked again later, or when needed
        else:
            self.host_failed.pop((host, agent), None)
        if host == self.host() and host != LOCAL:
            # Said once, in place of what the read before said (it was added to the note at every failed read: after
            # some minutes on a host that does not answer the note was a paragraph of the same sentence), and taken
            # back once the options are read.
            base = getattr(self, "host_note_base", "") or self.host_note.text()
            self.host_note.setText(base if error is None else base + " " + tr(
                "Its options could not be read: {error}", error=printable_text(str(error))[-200:]))

    # -- actions --

    def missing_folders(self):
        """[(node id, folder)] of the board's workspaces not there on this machine (B.missing_workspaces); none for a
        start on another host (its folders are that host's)."""
        return B.missing_workspaces(self.board) if self.host() == LOCAL else []

    def workspace_asked(self, title):
        """The board's workspace chosen right now on its host (this computer's file dialog, another host's folders;
        TITLE: what waits for it): an empty workspace part of the board takes it, else a new one is added - one step of
        Undo. True when one was chosen."""
        folder = str(RC.choose_folder(self, self.host(), tr("{title}: which folder does the agent work on (/work)?",
                                                            title=title), "project", sai=self.sai) or "").strip()
        if not folder:
            applog.log("INFO", "board", f"{title}: no workspace chosen")
            return False
        empty = next((node for node in self.board.of_kind("workspace") if node in self.board.included()
                      and not str(node.props.get("path") or "").strip()), None)

        def add():
            if empty is not None:
                empty.props["path"] = folder
            else:
                self.board.add("workspace", path=folder, readonly=B.workspaces_read_only(self.board))
        self.change(tr("Add {name}", name=tr(B.KINDS["workspace"].title)), add)
        applog.log("INFO", "board", f"{title}: the workspace {printable(folder)} was chosen")
        return True

    def create_missing(self, then=None, ask=False):
        """Create the board's workspace folders that are not there (the launcher's checks first: refused with the
        reason where a start would refuse it). ASK: after a short question (Start and Apply), THEN once they are
        made. True when nothing is missing (THEN is not run then: the caller goes on)."""
        folders = [folder for _node, folder in self.missing_folders()]
        if not folders:
            return True
        if ask and not confirm(self, tr("Create the folder"), tr(
                "This folder does not exist yet: {list}\n\nCreate it (with the folders above it) and go on?",
                list="\n".join(printable(folder) for folder in folders)), tr("Create")):
            return False

        said = []  # the launcher's warnings of a risky folder you chose (made all the same: you decide)

        def made(result, error):
            if error is not None:
                from . import root_fix  # (below a folder of root's: made with sudo after one question, then on)
                if not root_fix.offered_for(self, self.sai, LOCAL, error, tr("Create the folder"),
                                            lambda: (self.refresh(), then() if then is not None else None)):
                    warn(self, tr("Not created"), printable_text(error))
                return
            self.show_notice(tr("Created: {list}", list=", ".join(printable(folder) for folder in result)))
            from . import applog
            if said and applog.notes_shown():  # (what a risky folder means: a note of what worked, debug mode only)
                warn(self, tr("Created, with a warning"), B.path_warnings(said), modal=False)
            self.refresh()
            if then is not None:
                then()
        background(self.sai.create_folders, folders, said, owner=self, work=True, source=self.create_button,
                   timeout=60, done=made)
        return False

    def build_missing(self):
        """Build now: the image builds the launcher's check named (B.build_offers), on the board's host, in a terminal
        tab of the app with their progress (else in the background, their output in the log window); the board is
        checked again at their end."""
        commands = list(self.build_commands)
        if not commands:
            return
        from . import preparing as P
        host = self.host()
        steps = [[" ".join(args), self.sai.command(*args) if host == LOCAL else self.sai.host_terminal(host, *args)]
                 for args in commands]
        in_tab = self.prerequisite_terminal()
        # Its progress on the Board as a start's preparation's (what is built, its step, how long; the line opens
        # the tab): "--variant NAME" a variant, else the image of an agent (or of the Tor VPN, ...).
        # (Every item runs in CHAIN, in the tab or in the background: its status file says how far.)
        preparation = P.Preparation([P.Item("build", args[args.index("--variant") + 1], in_tab=True)
                                     if "--variant" in args[:-1] else P.Item("image", args[-1], in_tab=True)
                                     for args in commands])
        # (Build now starts nothing: its last line says what follows, not "the start goes on")
        argv = self.chain_argv(preparation, steps, end=tr("the board is checked again; Start starts it"))
        self.build_button.setEnabled(False)
        self.track(preparation)
        applog.log("INFO", "board", f"Build now on {printable(host)}: " + "; ".join(
            "sandbox-ai " + applog.argv_text(args, 200) for args in commands)
            + (" (in a terminal tab)" if in_tab is not None else " (in the background, no terminal tab)"))

        def ended(status):
            applog.log("INFO" if status == 0 else "WARNING", "board", f"Build now ended: exit status {status}"
                       + ("; the board is checked again" if status == 0 else " - its terminal tab (or the entry "
                          "before) says why; the board is checked again"))
            if alive(self):
                self.untrack(preparation, status == 0)
                self.build_button.setEnabled(True)
                if status != 0:
                    self.show_notice(tr("The build failed (exit status {status}): its terminal tab says why.",
                                        status=status))
                self.check()
        if in_tab is not None and in_tab(argv, tr("Building the image"), ended=ended):
            return

        def built(result, error):
            from . import image_changes  # (no terminal tab: its end is said here - the Images page reads again)
            image_changes.ended(argv, 1 if error is not None else result.returncode)
            if error is not None or result.returncode != 0:
                applog.log("ERROR", "board", f"{' '.join(argv[-1:])}: " + printable_text(
                    str(error) if error is not None else (result.stdout or "") + (result.stderr or ""))[-20000:])
            ended(1 if error is not None else result.returncode)
        import subprocess
        background(lambda: subprocess.run(argv, capture_output=True, text=True, stdin=subprocess.DEVNULL),
                   owner=self, work=True, timeout=4 * 3600, done=built)

    def errors(self):
        """The board's errors (a service's image checked against your images: start reads them first), and what the
        launcher's check of this very board refused about its MCP servers."""
        found = [p for p in B.problems(self.sai, self.board, self.policy(), self.user_image_names(),
                                       templates=self.template_names()) if p.level == "error"]
        services = [n for n in self.board.included() if n.kind == "service" and not n.props.get("raw")]
        if services and getattr(self, "user_images_failed", False):
            # (not read: no service's image could be checked - the start would only be refused by the launcher; read
            # again now - never "look at the Images page, then start again")
            self.load_user_images()
            name = printable(services[0].props.get("name") or "?")
            found.append(B.Problem("error", tr(
                "Your images on this computer could not be read (sandbox-ai images list), so the image of the "
                "service {name} is not checked: they are read again now.", name=name)
                if self.host() == LOCAL else tr(
                "Your images on {host} could not be read (sandbox-ai images list), so the image of the service "
                "{name} is not checked: they are read again now.",
                host=printable(self.host()), name=name), services[0].id))
        if getattr(self, "launcher_state", None) == self.board.state():
            found += [p for p in getattr(self, "launcher_found", []) if p.level == "error"]
        return found

    def apply(self, then=None, lead=""):
        """Show the project file of the board and what changes, then write and trust exactly it (in a thread).
        THEN runs once it is written (a start that needs the file); LEAD is said before the question. True when
        the file is being written."""
        host = self.host()
        errors = self.errors()
        if errors:
            warn(self, tr("Not written"), "\n".join(p.text for p in errors))
            return False
        document, main = B.project_document(self.sai, self.board)
        if not main and self.workspace_asked(tr("Project configuration")):
            document, main = B.project_document(self.sai, self.board)  # (chosen right here: dead-end round R02)
        if not main:
            return False
        if host != LOCAL:  # its folders are that host's: the file is written and trusted there, never one here
            return self.apply_on_host(host, main, document, lead, then)
        if not self.create_missing(then=lambda: self.apply(then, lead), ask=True):
            return False  # (made first, after a yes: Apply goes on then)
        # Every key that will be trusted is named, what weakens the sandbox marked, and the details show the changes
        # against the version trusted LAST (never against the file in the folder: the agent may have written it).
        intro = tr("Write {path} with this content and trust exactly it? The details show the changes against the "
                   "version you trusted last, and the whole file.", path=f"{main}/.sandbox-ai.json")
        left = B.left_out_of_file(self.sai, self.board)
        if left:  # (the board and its starts have them; the launcher refuses a project file that holds them)
            intro += "\n\n" + tr("Not written into the file, which cannot hold them (a start of this board still "
                                  "passes them): {options}", options=printable("; ".join(left)))
        read = (self.sources.get(self.key_of(main)) or {}).get("digest")  # (the file the board was read from)
        question, details = PT.question(self.sai, main, document, (lead + "\n\n" + intro) if lead else intro,
                                        read=read)
        # Trusted, the file's options apply at every later start of the project: asked first (Cancel the default).
        if not ask_first(self, "project-trust", tr("Write and trust"), question, tr("Write and trust"), details=details):
            return False
        at = (self.undo, self.undo.index())  # what is written: the board as it is now (it may change meanwhile)
        background(self.sai.write_project, main, document, owner=self, work=True, source=self.apply_button, timeout=60,
                   done=lambda result, error: self.applied(main, result, error, then, at))
        return True

    def apply_on_host(self, host, main, document, lead="", then=None):
        """Apply for a board on HOST: the same question (against that host's defaults and the version trusted last
        there), then MAIN/.sandbox-ai.json written over its SFTP and trusted by its sandbox-ai (host_project). THEN
        runs once it is written and trusted (a start that needs the file there)."""
        from . import host_project
        intro = tr("Write {path} with this content and trust exactly it? The details show the changes against the "
                   "version you trusted last, and the whole file.", path=f"{main}/.sandbox-ai.json")
        left = B.left_out_of_file(self.sai, self.board)
        if left:
            intro += "\n\n" + tr("Not written into the file, which cannot hold them (a start of this board still "
                                  "passes them): {options}", options=printable("; ".join(left)))
        stack, index = self.undo, self.undo.index()  # what is written: the board as it is now

        def written(path):
            try:
                if path and stack.index() == index:
                    stack.setClean()
            except RuntimeError:  # the project's tab was closed meanwhile: its stack is gone
                pass
            if path and then is not None:
                then()
        host_project.ask_and_write(self, self.sai, host, main, document, (lead + "\n\n" + intro) if lead else intro,
                                   source=self.apply_button, done=written)
        return True

    def applied(self, main, result, error, then=None, at=None):
        """The project file was written (ERROR: not). AT: (the undo stack, its index) of the board written - a board
        changed since, or another project's shown by now, is not marked as applied (what changed is no draft then,
        and would be lost)."""
        if isinstance(error, backend.WrittenNotTrusted):  # (the file is there: only the trust is missing)
            warn(self, tr("Written, not trusted"), tr(
                "The project file is written, but it could not be trusted, so the launcher will not read it: {why} "
                "Apply again once that is fixed.", why=printable_text(error)))
            if then is not None:
                warn(self, tr("Not started"), tr("The project file is not trusted, so the start that needs it "
                                                 "did not happen."))
            return
        if error is not None:
            warn(self, tr("Not written"), printable_text(error))
            if then is not None:
                warn(self, tr("Not started"), tr("The project file was not written, so the start that needs it "
                                                 "did not happen."))
            return
        stack, index = at or (self.undo, self.undo.index())
        shown = stack is self.undo
        if shown:
            try:
                B.write_layout(main, self.board)
            except OSError:
                pass  # the layout is a convenience
            self.directory = main
            self.show_folder()
        try:
            if stack.index() == index:
                stack.setClean()
        except RuntimeError:  # the project's tab was closed meanwhile: its stack is gone
            pass
        if shown:
            self.show_notice("")
        self.untrusted.pop(self.key_of(main), None)
        try:  # the file just written and trusted is the source of the board's next draft
            self.sources[self.key_of(main)] = {"digest": self.sai.review_project(main).digest, "trusted": True}
        except (OSError, ValueError):
            self.sources.pop(self.key_of(main), None)
        if shown:  # (another project shown meanwhile stays shown)
            self.opened.emit(str(main))
        if then is not None:  # the start waited for the file: it goes on now (no second message in between)
            then()
            return
        short_notice(self, tr("Project configuration"), tr("Written and trusted: {path}", path=printable(result)))

    def dry_run(self, also=None):
        """The launcher's plan of the board (a dry run on its host), shown when it is there. ALSO: another button that
        asked for it (the Expert view's Dry run: the same check of the same start), waiting with the board's own."""
        agent, _, _ = B.values(self.board)
        self.read_host_options(self.host(), agent, now=True)  # on demand, also after a failed read
        asked = self.dry_run_asked()
        background(self.sai.host_dry_run, self.host(), agent,
                   B.check_argv(self.sai, self.board, local=self.host() == LOCAL, rules_there=self.rules_there()),
                   owner=self,
                   source=[self.dry_button, *([also] if also is not None else [])], timeout=120,
                   done=lambda result, error: self.dry_run_done(result, error, asked, also))

    def dry_run_asked(self):
        """What a dry run is asked for (widgets.dry_run_answer): the board as it is, its host, the time."""
        return "board", self.board.state(), self.host(), time.strftime("%H:%M:%S")

    def dry_run_done(self, result, error, asked=None, also=None):
        """The launcher's plan (or refusal) of the board; one for a board changed meanwhile, or another host chosen,
        is said to be out of date, with the host and time it is from (R2-20)."""
        from .widgets import dry_run_answer, show_text
        suffix, note = dry_run_answer(asked, self.dry_run_asked()) if asked is not None else ("", "")
        lead = note + "\n\n" if note else ""
        plan, message = result if error is None else (None, str(error))
        if isinstance(error, backend.HostUnreachable):  # no answer of that host: no refusal of its launcher
            warn(self, tr("{host} does not answer", host=printable(error.host)), lead + printable_text(message))
            return
        if isinstance(error, TimeoutError):  # (no answer in time: nothing was refused)
            warn(self, tr("The launcher did not answer") + suffix, lead + printable_text(message))
            return
        if plan is None:
            warn(self, tr("The launcher refused these options") + suffix, lead + printable_text(message),
                 unlock=lambda: self.dry_run(also=also))
            return
        show_text(self, tr("Plan (dry run)") + suffix,
                  lead + (printable_text(message) + "\n\n" if message else "") + json.dumps(plan, indent=2))

    def start(self, embedded=False, session=None, recheck=True):
        """Start exactly the board (--no-config: a project file is not merged in on top)."""
        try:
            agent_ = B.values(self.board)[0]
        except Exception as exc:  # noqa: BLE001 - only for the log line
            agent_ = f"? ({type(exc).__name__})"
        applog.log("INFO", "board", f"Start: the board of {printable(self.directory or 'a new board')} with {agent_} "
                   f"on {printable(self.host())}" + (f", session {printable(session)}" if session else "")
                   + (" in a tab of the app" if embedded else "")
                   + ("" if recheck else " (after the launcher's check)"))
        self.starting_session = session or None  # (the login check asks whether that session has a login of its own)
        if not self.agent_chosen_first(lambda: self.start(embedded, session, recheck)):
            return False
        if B.placeholders(self.board) and not self.fill_in():  # asked for, by name, before anything else
            applog.log("INFO", "board", "not started: the board's placeholders are not all filled in")
            self.say_left_to_fill()
            return False
        if self.images_unread(lambda: self.start(embedded, session, recheck)):
            applog.log("INFO", "board", "the start waits for your images (sandbox-ai images list): its services' "
                                        "images are checked first")
            return False
        if self.adopt_refused_servers():
            applog.log("INFO", "board", "the start goes on with the project's own MCP servers read from its project "
                                        "file")
        errors = self.errors()
        found = getattr(self, "launcher_found", [])
        if busy_now(self) and all(problem in found for problem in errors) and \
                self.check_prerequisites(then=lambda: self.start(embedded, session)):
            # What it needs is made right now (an MCP server, a variant, asked for when the preset was loaded): the
            # launcher's refusal of it ("Unknown MCP server") is about to be stale. It goes on once it is made; an
            # error of the board itself is said at once (below), as before.
            applog.log("INFO", "board", "the start waits for what is prepared for it now; it goes on once it is made")
            return False
        # The launcher refused only MCP servers the board uses that its host has not (yet): they are added from their
        # catalogs below - asked first, as for a preset - and the start goes on then. That refusal alone used to be
        # all a Start did ("Unknown MCP server: playwright, radare2 ..."; user report 2026-11-19).
        # (2026-11-29) ... and any other refusal of the launcher about the board's MCP servers (an image Podman no
        # longer has, a server a catalog lists under another name): what its host's plan of the start offers for it
        # is asked about with the rest, at once - the refusal itself is said only when nothing of it can be made.
        held = errors if errors and all(problem in found for problem in errors) else []
        if held:
            errors = []
            applog.log("INFO", "board", "the launcher's check refused what the board's MCP servers need on its host: "
                                        "what is missing there is read and made first (asked), then the start goes "
                                        "on" if self.unknown_servers_only(held) else
                       "the launcher's check refused the board's MCP servers: what its host's plan offers for it is "
                       "read and asked about first")
        if errors and recheck and all(problem in found for problem in errors):
            # Only what the launcher's last check refused - an image not built, an MCP server not added: it may be
            # there by now (built in a terminal meanwhile), and the check ran when the board last changed. Checked
            # again, then started or refused by that verdict (a stale one said "not built" once after the build).
            state, host = self.board.state(), self.host()
            # (only the board the human started: one changed or another host meanwhile is not started by itself)
            self.after_check = lambda: self.start(embedded, session, recheck=False) \
                if self.board.state() == state and self.host() == host else \
                self.changed_while_waiting(tr("the launcher's check ran"))
            self.show_notice(tr("The launcher checks the options…"))
            applog.log("INFO", "board", "the start waits for the launcher's check again (its last check refused: "
                       + "; ".join(applog.redact(p.text)[:200] for p in errors) + ")")
            self.check()
            return False
        if errors:
            self.say_not_started(errors, then=lambda: self.start(embedded, session))
            return False
        if not self.create_missing(then=lambda: self.start(embedded, session), ask=True):
            applog.log("INFO", "board", "the start waits: the board's missing folders are made first (or were not)")
            return False  # (its folders made first, after a yes: the start goes on then)
        if not any(n.props.get("path") for n in self.board.of_kind("workspace") if n in self.board.included()):
            # Without one the launcher takes the folder the app (or the SSH login) runs in, often HOME, as /work: the
            # folder is chosen right here (the chooser of the board's host), and the start begins again with it - not
            # a box that says "Add a workspace first" (dead-end round R02). Cancelled: nothing started.
            if self.workspace_asked(tr("Not started")):
                return self.start(embedded, session)
            return False
        untrusted = self.untrusted.get(self.key_of(self.directory))
        if untrusted and self.host() != LOCAL:
            # The untrusted file is this machine's: on another host the board starts as it is shown (--no-config: no
            # project file is read there), after a yes to what came from that file. (Apply for that host -
            # apply_on_host - writes and trusts the host's own file; the question no longer says there is none: r4 P20.)
            if not self.start_untrusted_on_host(untrusted):
                return False
        elif untrusted:
            # (user 2026-12-13: asked, never only refused) Apply's question - the file as the board shows it, its
            # changes against the version trusted last, Write and trust - and after the yes the start goes on.
            applog.log("INFO", "board", f"Start: {printable(untrusted)} is not trusted - Apply is asked first")
            here = self.directory is not None and \
                self.key_of(os.path.dirname(str(untrusted))) == self.key_of(self.directory)
            # (user 2026-12-14: another folder chosen, and the start named the old folder's file as if it used it:
            # the board's settings came from there, and Apply writes them into the folder chosen)
            lead = tr("{path} is not trusted yet: the start uses what you trust now.", path=printable(untrusted)) \
                if here or self.directory is None else tr(
                "The board's settings come from {path}, which is not trusted yet (another folder is chosen now): Apply "
                "writes them into {folder} and trusts them, then the start goes on there.", path=printable(untrusted),
                folder=printable(self.directory))
            self.apply(then=lambda: self.start(embedded, session, recheck), lead=lead)
            return False
        if session == "":
            inform(self, tr("Session"), tr("Give the session a name first."))
            return False
        servers = B.project_servers(self.board)
        host = self.host()
        if B.project_rules(self.board) is not None and host != LOCAL and self.rules_there(host) is None:
            # The project's own ruleset goes to that host first, over its SSH connection (rules receive there), and
            # holds there as --rules; then the start goes on. Before, the board was refused for another host (user
            # report 2026-11-29: "warum kann das auf einem anderen host nicht gestartet werden").
            self.rules_failed.pop((host, B.rules_digest(B.project_rules(self.board))), None)  # (tried again)
            self.send_rules(host, then=lambda: self.start(embedded, session, recheck), starting=True)
            return False
        # What it needs on the host (an identity, an image variant, a VPN profile, MCP servers) made last, once every
        # check above passed - nothing is made for a start that is refused anyway; then the start goes on.
        if self.check_prerequisites(then=lambda: self.start(embedded, session, recheck if held or
                                                            self.nothing_made() else True)):
            applog.log("INFO", "board", "the start does not go on now: what it needs on the host is read, made or "
                                        "missing (the prerequisites' lines say which: it goes on by itself once "
                                        "made, not when something is missing)")
            return False
        if held:
            # What the launcher refused is there now (made, or found there - added elsewhere meanwhile), or could not be
            # read: its refusal is from before - checked again once, then started or refused by that verdict.
            if recheck:
                state, host = self.board.state(), self.host()
                self.after_check = lambda: self.start(embedded, session, recheck=False) \
                    if self.board.state() == state and self.host() == host else \
                    self.changed_while_waiting(tr("the launcher's check ran"))
                self.show_notice(tr("The launcher checks the options…"))
                applog.log("INFO", "board", "the MCP servers the launcher refused are there now: checked again")
                self.check()
                return False
            if self.unknown_servers_only(held):
                self.say_held(held)
            else:  # (nothing sandbox-ai makes lifts it: the launcher's words, each on its part)
                self.say_not_started(held)
            return False
        if self.shared_unasked(lambda: self.start(embedded, session, recheck)):
            applog.log("INFO", "board", "the start waits: the board's wildcards below a shared service are asked about "
                                        "first")
            return False
        team = B.team_node(self.board) is not None
        # (a team: the launcher's check of the board's own agent is not what starts - each member's is, in team
        # start's verdict, which holds the start back itself)
        if not team and self.start_refused(embedded, session, recheck):
            return False
        if team:
            if servers and self.__dict__.get("team_servers_there") != (host, tuple(servers)):
                return self.register_team_servers(host, servers, embedded)
            return self.run_team_start(embedded)
        # Last, once everything above passed: is a session of that name there already (on this machine or the board's
        # host)? The same agent's that runs: its terminal. Another agent's, a paused one, one in the foreground: said
        # first, with what can be done - not left for the launcher's "is running; attach with" in a tab.
        state = self.board.state()

        def unchanged():
            return self.board.state() == state and self.host() == host
        if session and self.session_in_the_way(session, embedded, lambda name: unchanged() and self.start_now(
                servers, embedded, name), same=unchanged):
            applog.log("INFO", "board", f"the start waits: what is there under the session name {printable(session)} "
                                        f"on {printable(host)} is looked up first (or was said)")
            return False
        return self.start_now(servers, embedded, session)

    def register_team_servers(self, host, servers, embedded):
        """A team whose board uses MCP servers the project defines (SERVERS): its members start without the project
        file, so each is registered on the team's HOST first (team_servers.register: that host's `mcp import`, in the
        background; one of that name there is used as it is), then team start runs (audit r4 P9: it was refused -
        "use MCP servers registered with sandbox-ai mcp" - with only OK). What that host cannot take as it is, is said
        per server; a host that cannot be asked says why, with its fix and the start again."""
        from . import team_servers
        wanted = {n.props["name"]: json.loads(json.dumps(n.props["definition"])) for n in self.board.included()
                  if n.kind == "mcp" and n.props.get("name") in servers and B.is_project_server(n)}
        state = self.board.state()
        self.show_notice(tr("Registering the project's MCP servers on {host}…", host=printable(host)))

        def again():
            return self.start(embedded) if self.host() == host and self.board.state() == state else None

        def known(result, error):
            if error is not None:
                warn(self, tr("Not started"), on_host(host, printable_text(str(error))), unlock=again)
                return
            made, problems = result
            applog.log("INFO", "board", f"the team's start on {printable(host)}: the project's MCP servers "
                                        f"{', '.join(servers)} - registered there now: {', '.join(made) or 'none'}")
            if problems:
                warn(self, tr("Not started"), on_host(host, "\n".join(
                    tr("MCP server {name}: {problem}", name=printable(name), problem=printable_text(problem))
                    for name, problem in problems)), unlock=again)
                return
            if self.host() != host or self.board.state() != state:
                self.changed_while_waiting(tr("the project's MCP servers were registered"))
                return
            self.team_servers_there = (host, tuple(servers))
            self.team_verdict = None  # (its last verdict was from before they were there)
            self.run_team_start(embedded)
        background(lambda: team_servers.register(self.sai, host, wanted), owner=self, source=self.apply_button,
                   timeout=team_servers.IMPORT_SECONDS + 180, done=known)
        return False

    def shared_unasked(self, then):
        """True while the board's wildcards below a shared service (--allow-shared-wildcard: anyone can rent a name
        there) were not asked about for this very board on this host: their risk is read in the background
        (sai.shared_wildcards), asked (ask_first "shared-wildcard", naming the risk and the shared suffix), and THEN
        runs after a yes. A change of the board or of its host asks again."""
        values = [str(v) for v in B.values(self.board)[1].get("--allow-shared-wildcard") or []]
        key = (self.board.state(), self.host())
        if not values or self.__dict__.get("shared_asked") == key:
            return False

        def answered(found, error):
            if (self.board.state(), self.host()) != key:
                return  # changed meanwhile: a new Start asks again
            found = found if error is None else {}
            if error is None and not found:  # none is below a shared service: nothing to ask
                self.shared_asked = key
                then()
                return
            risks = [risk for risk, _ in found.values()] or [tr(
                "{wildcards}: below a shared service, where anyone can rent a name, the agent could open any server "
                "anyone rents there, and send data there", wildcards=", ".join(values))]
            text = tr("The board allows a wildcard below a shared service, where anyone can rent a name:\n\n{risks}"
                      "\n\nStart it on {host} anyway?", risks="\n".join(f"• {printable(r)}" for r in risks),
                      host=printable(key[1]))
            if ask_first(self, "shared-wildcard", tr("Start on {host}", host=printable(key[1])), text,
                         tr("Start anyway")):
                self.shared_asked = key
                then()
            else:
                applog.log("INFO", "board", "not started: the wildcards below a shared service were not confirmed")
        background(self.sai.shared_wildcards, values, owner=self, timeout=60, done=answered)
        return True

    def start_now(self, servers, embedded, session):
        """The start itself, once every check passed: from the project's file when the board uses MCP servers the
        project defines (SERVERS), else exactly the board."""
        if servers and self.host() != LOCAL:
            return self.start_from_host_file(self.host(), servers, embedded, session)
        if servers:
            return self.start_from_project_file(servers, embedded, session)
        return self.run_start(B.launcher_argv(self.sai, self.board, local=self.host() == LOCAL,
                                              rules_there=self.rules_there()), embedded, session)

    def say_held(self, held):
        """Not started: the launcher still refuses MCP servers its host has not (HELD), after the host was read and
        what was missing added. Why, in words - the host did not say what it has, or lists them while its launcher
        does not know them - with what helps: Start again, the MCP servers page; never the launcher's words alone."""
        host = self.host()
        names = [n.strip() for problem in held for n in re.sub(r"^(?:agent-sandbox|sandbox-ai): ", "", problem.text)[
            len("Unknown MCP server: "):].split(";", 1)[0].split(",") if n.strip()]
        unread = self.__dict__.get("prerequisite_unread", {}).get("--mcp")
        if unread:
            text = tr("Not started: {host} did not say which MCP servers it has ({error}), so {names} could not be "
                      "added there. Start again to read it once more, or add them on the MCP servers page.",
                      host=printable(host), error=printable(unread), names=printable(", ".join(names)))
        else:
            text = tr("Not started: the launcher on {host} does not know the MCP servers {names}, although they were "
                      "looked for there: {refusal}", host=printable(host), names=printable(", ".join(names)),
                      refusal="\n".join(p.text for p in held))
        applog.log("WARNING", "board", "not started: " + applog.redact(text)[:600])
        self.show_missing(tr("Not started: the start needs what is not there yet."),
                          [(text, [(tr("Start again"), lambda: self.start()),
                                   (tr("Open the MCP servers page"), lambda: self.open_page("mcp"))])])
        # (no box on top: the panel says it with its two buttons - round 2's leftover, "box plus panel")

    def prerequisites_made(self, host):
        """What the start's preparation made on HOST is there now: the MCP servers listed for it are read again."""
        self.__dict__.get("mcp_known", {}).pop(host, None)
        self.__dict__.get("mcp_read_at", {}).pop(host, None)
        # (the launcher's verdict under the board is from before: a refusal of what is there now would stay red
        # until the next edit - checked again, in a moment)
        if host == self.host():
            self.check_timer.start(0)

    def unknown_servers_only(self, errors):
        """Whether every one of ERRORS is the launcher's refusal of MCP servers the board uses and its host has not
        ("Unknown MCP server: NAME, NAME; defined: ..."): what the start's preparation adds there from a catalog
        (prerequisites), never one the project's file defines (Apply's)."""
        wanted = set(self.board_needs().get("--mcp", []))
        for problem in errors:
            text = re.sub(r"^(?:agent-sandbox|sandbox-ai): ", "", str(getattr(problem, "text", problem)))
            if not text.startswith("Unknown MCP server: "):
                return False
            names = [n.strip() for n in text[len("Unknown MCP server: "):].split(";", 1)[0].split(",")]
            if not names or not set(names) <= wanted:
                return False
        return bool(errors)

    def images_unread(self, then):
        """True while the board has services and your images are not read yet, or their last read failed (the check of
        their images needs them): they are read, and THEN runs once they are - for this very board on this host."""
        if not any(n.kind == "service" for n in self.board.included()) or self.user_image_names() is not None \
                or getattr(self, "images_just_read", False):
            return False
        state, host = self.board.state(), self.host()
        self.after_images = lambda: then() if self.board.state() == state and self.host() == host else \
            self.changed_while_waiting(tr("your images were read"))
        self.show_notice(tr("Reading your images (sandbox-ai images list)…"))
        self.load_user_images()
        return True

    def rules_there(self, host=None):
        """The file the project's ruleset (B.project_rules) was copied to on HOST (default: the board's host), as it
        is now (its digest), for that host's --rules; None on this machine (rules_argv makes its copy), without one,
        and while it is not copied there."""
        host = host or self.host()
        rules = B.project_rules(self.board)
        if host == LOCAL or rules is None:
            return None
        return self.__dict__.setdefault("rules_sent", {}).get((host, B.rules_digest(rules)))

    @property
    def rules_failed(self):
        """{(host, digest): why} of the copies of the project's ruleset that failed (tried again at Start)."""
        return self.__dict__.setdefault("rules_failed_", {})

    def rules_wait(self, host):
        """True when the check of the board on HOST waits for the project's ruleset to be copied there (sent now, the
        check runs again then) or cannot run because that failed (said in the verdict); False: nothing to wait for."""
        rules = B.project_rules(self.board)
        if host == LOCAL or rules is None or self.rules_there(host) is not None:
            return False
        failed = self.rules_failed.get((host, B.rules_digest(rules)))
        if failed is not None:
            self.verdict.setText(tr("The project's ruleset could not be copied to {host}: {error}",
                                    host=printable(host), error=printable_text(failed)[-400:]))
            self.verdict.setProperty("role", "notice-error")
            self.verdict.style().unpolish(self.verdict)
            self.verdict.style().polish(self.verdict)
            return True
        self.verdict.setText(tr("Copying the project's ruleset to {host}…", host=printable(host)))
        self.send_rules(host, then=self.check)
        return True

    def send_rules(self, host, then=None, starting=False):
        """Copy the project's ruleset to HOST (backend.host_receive_rules: over the host's SSH connection, kept there
        as a file of the user's outside every workspace) in the background; THEN once it is there. One line in the log
        and one on the Board say where; a failure is said in the verdict (STARTING: in a message too) and kept until
        the next Start tries again."""
        rules = B.project_rules(self.board)
        if rules is None or host == LOCAL:
            if then is not None:
                then()
            return
        key = (host, B.rules_digest(rules))
        sending = self.__dict__.setdefault("rules_sending", {})  # {key: [(THEN, STARTING) of each who waits for it]}
        if key in sending:  # (being copied: a Start meanwhile waits for that copy, and is told if it fails)
            sending[key].append((then, starting))
            return
        sending[key] = [(then, starting)]

        def done(path, error):
            waiting = sending.pop(key, [])
            if error is not None:
                self.rules_failed[key] = str(error)
                applog.log("WARNING", "board", f"the project's ruleset could not be copied to {printable(host)}: "
                                               f"{applog.error_text(error)}")
                if any(starting_ for _, starting_ in waiting):
                    warn(self, tr("Not started"), tr("The project's ruleset could not be copied to {host}: {error}",
                                                     host=printable(host), error=printable_text(str(error))[-400:]))
                if host == self.host():
                    self.rules_wait(host)  # (the verdict says it)
                return
            self.__dict__.setdefault("rules_sent", {})[key] = path
            applog.log("INFO", "board", f"the project's ruleset was copied to {printable(host)} ({printable(path)}): "
                                        "the board's starts there get it as --rules")
            self.show_notice(tr("The project's ruleset was copied to {host} ({path}): it holds there as --rules.",
                                host=printable(host), path=printable(path)), "notice-ok")
            if host == self.host():
                for then_, _ in waiting:
                    if then_ is not None:
                        then_()
        background(self.sai.host_receive_rules, host, rules, owner=self, timeout=90,
                   what=f"copying the project's ruleset to {host} (sandbox-ai rules receive there)", done=done)

    def running_session_agent(self, host, folder, agent):
        """The Board shows the project of a running session (board_follow.show) whose agent is AGENT: a board of that
        project that names no agent - a project file without "agent", shown where what the session runs with could
        not be (another host, an older sandbox-ai, a slow read) - is checked and started with it (agent_of_running).
        The board itself is not changed by looking (user 2026-12-13)."""
        agent = str(agent or "").strip()
        self.running_agent = (str(host or LOCAL), str(folder), agent) if agent and folder else None

    def agent_of_running(self):
        """The agent of the running session whose project the Board shows now (running_session_agent), or ""."""
        found = getattr(self, "running_agent", None)
        if not found:
            return ""
        host, folder, agent = found
        remote = getattr(self, "remote_project", None)
        here = (remote[0], str(remote[1])) if remote else (LOCAL, str(self.directory) if self.directory else "")
        agents = list(getattr(self.sai, "agents", ()) or ())
        return agent if (host, folder) == here and (agent in agents or not agents) else ""

    def agent_chosen_first(self, then):
        """True when the board's agent is one of this sandbox-ai's; else the agents are offered to choose from (the
        board names none - a project file, a saved board or a start record without one - or one it has not): the one
        chosen goes onto the board (one step of Undo) and THEN goes on; False then, and when none is chosen. Never a
        start whose agent is "" (user report 2026-11-29: "sandbox-ai: unknown command ''")."""
        node = self.board.first("agent")
        agent = str(node.props.get("agent", "claude")) if node is not None else "claude"
        agents = list(getattr(self.sai, "agents", ()) or ())
        if node is None or agent in agents or not agents:
            return True
        running = self.agent_of_running() if not agent.strip() else ""
        if running:  # (the running session's project names none: its session's agent goes onto the board it starts)
            applog.log("INFO", "board", f"the board names no agent: the running session's {printable(running)} is "
                                        "taken for it")
            self.change(tr("Change {name}", name=tr("Agent")), lambda: B.switch_agent(node.props, running))
            return True
        applog.log("INFO", "board", f"not started yet: the board's agent is {printable(agent) or 'empty'}, none of "
                                    "this sandbox-ai's: the agents are offered")
        text = backend.no_agent_text() if not agent.strip() else tr(
            "{agent} is not an agent of this sandbox-ai: choose the agent yourself.", agent=printable(agent))
        chosen = choose(self, tr("Choose an agent"), text, [(name, name) for name in agents], cancel=tr("Close"))
        if chosen is None:
            return False
        self.change(tr("Change {name}", name=tr("Agent")), lambda: B.switch_agent(node.props, chosen))
        then()
        return False

    def say_not_started(self, errors, then=None):
        """Not started, and why (ERRORS); one about a service's image offers to add it right here (from a registry,
        on the board's host: fix_step.offer_images), then THEN - the start again -, or the Images page (Your images)."""
        text = "\n".join(p.text for p in errors)
        mine = self.user_image_names()
        mine = None if mine is None else mine | self.template_names()
        lacking = {n.id: str(n.props.get("image") or "").strip() for n in self.board.of_kind("service")
                   if not n.props.get("raw") and (mine is None or not str(n.props.get("image") or "").strip()
                                                  or n.props.get("image") not in mine)}
        if any(p.node in lacking for p in errors):
            from . import fix_step
            host, state = self.host(), self.board.state()
            # (your images not read - MINE None: which one is missing is not known, so none is offered to be
            # pulled; the Images page says what is there)
            missing = [] if mine is None else list(dict.fromkeys(lacking[p.node] for p in errors if lacking.get(p.node)))

            def added():  # (your images read again; the start goes on on the board it was offered for)
                self.user_images = None
                self.load_user_images()
                if then is not None and self.host() == host and self.board.state() == state:
                    then()
            fix_step.offer_images(self, self.sai, host, tr("Not started"), text, missing, added,
                                  open_images=self.images_wanted.emit,
                                  runner=lambda *args, **kwargs: background(*args, **kwargs))
            return
        warn(self, tr("Not started"), text)

    def start_refused(self, embedded, session, recheck):
        """True (said, or checked again first) when the launcher's last check refused this very board for a reason
        that is neither an MCP server nor an image (those are findings: errors()) - a missing secret, a mode's
        refusal: Start would only open a terminal that says it again. Checked once more first (it may be fixed by
        now: a secret kept in a terminal), then started or refused by that verdict."""
        refusal, state, host = getattr(self, "launcher_refusal", (None, None, None))
        if not refusal or state != self.board.state() or host != self.host():
            return False
        if recheck:
            board_state, board_host = self.board.state(), self.host()
            self.after_check = lambda: self.start(embedded, session, recheck=False) \
                if self.board.state() == board_state and self.host() == board_host else \
                self.changed_while_waiting(tr("the launcher's check ran"))
            self.show_notice(tr("The launcher checks the options…"))
            applog.log("INFO", "board", "the start waits for the launcher's check again (its last check refused: "
                       + applog.redact(refusal)[:200] + ")")
            self.check()
            return True
        applog.log("INFO", "board", "not started: the launcher refuses the board: " + applog.redact(refusal)[:300])
        ways = self.ways if self.ways_state == self.board.state() else []
        if ways:  # (its ways out as answers: the board changed as the chosen one says, then checked again)
            chosen = choose(self, tr("Not started"), tr("The launcher refuses: {message}", message=refusal)
                            + self.ways_about(ways), [(str(index), way_label(way)) for index, way in enumerate(ways)],
                            cancel=tr("Close"))
            if chosen is not None:
                self.take_way(int(chosen))
            return True
        warn(self, tr("Not started"), refusal, unlock=lambda: self.start(embedded, session))
        return True

    def start_untrusted_on_host(self, path):
        """The board came from the untrusted project file PATH of this machine and starts on another host: asked first
        (Cancel the default) whether exactly the board shown may start there - this machine's file is neither
        written nor trusted by it, and nothing of it is read on that host."""
        asked = (self.board.state(), self.host(), str(path))
        if self.__dict__.get("untrusted_host_asked") == asked:  # (this start came round again: said yes to it already)
            return True
        host = printable(self.host())
        hidden = self.hidden_settings()
        text = tr(
            "The board comes from {path}, which is not trusted. On {host} the board starts as it is shown, without "
            "any project file (--no-config): nothing of that file is read there. Look at every part of the board "
            "first: whoever could write that folder chose it. Start it on {host} as shown?",
            path=printable(path), host=host)
        if hidden:
            text += "\n\n" + tr("It also passes what no part of the board shows:") + "\n" + "\n".join(hidden)
            if any(PT.WARN in line for line in hidden):
                text += "\n\n" + tr("Lines marked {mark} weaken the sandbox: trust them only if you chose them.",
                                     mark=PT.WARN)
        if not ask_first(self, "project-trust", tr("Start on {host}", host=host), text, tr("Start as shown")):
            return False
        self.untrusted_host_asked = asked
        return True

    def hidden_settings(self):
        """Lines naming what a start of the board passes that no part of the board shows: the project file's own keys
        (the security mode, canaries, a kept HOME, debug logs, its name: PT.unshown) and the options no node holds
        (Board.extra), each in full, what weakens the sandbox marked."""
        keys = PT.unshown(self.board.document_extra)
        weak = PT.weakening(self.sai, keys)
        lines = [f"  {PT.WARN + ' ' if key in weak else ''}{printable(key)}: {PT.whole(value)}"
                 for key, value in keys.items()]
        if self.board.extra:
            lines.append("  options: " + " ".join(printable(str(token)) for token in self.board.extra))
            lines += [f"    {PT.WARN} {printable(widening)}: " + tr("widens what the sandbox may do or see")
                      for widening in PT.option_warnings(self.sai, self.board.extra)]
        return lines

    def open_tunnel_then(self, served, host, run, options, embedded, session):
        """The tunnel to the LLM server SERVED for the start RUN on HOST, made in the background (the human said yes in the
        start's preparation); then the start goes on with --llm-via PORT (run_start with the tunnel), or is not started and
        the reason said. A board closed meanwhile closes the tunnel it was waiting for."""
        def made(found, error):
            if error is not None or found is None:
                reason = error if error is not None else "no tunnel"
                applog.log("WARNING", "board", f"no tunnel to {printable(served)} for the start on "
                                               f"{printable(host)}: {applog.error_text(reason)}")
                if alive(self):
                    warn(self, tr("Not started"), tr("The tunnel to the LLM server {name} could not be made: {error}",
                                                     name=printable(served), error=printable_text(reason)))
                return
            if not alive(self):
                found.close()
                return
            applog.log("INFO", "board", f"a tunnel to {printable(served)} for the start on {printable(host)}: "
                                        f"127.0.0.1:{found.port} there ({found.ident}), ends with the run "
                                        f"{printable(run)}")
            started = False
            try:
                started = self.run_start([*options, "--llm-via", str(found.port)], embedded, session, rechecked=True,
                                         tunnel=found)
            finally:
                if started is not True:  # (refused there after all: the tunnel made for it is not left open 30 min)
                    found.close()
        background(self.sai.open_llm_tunnel, served, host, run, timeout=100, work=True, owner=self, done=made,
                   what=f"opening a tunnel to the LLM server {printable(served)} for the start on {printable(host)}")

    def update_host_then_start(self, host, agent, options, embedded, session):
        """Update sandbox-ai on HOST with its signed release (sandbox-ai hosts update HOST, in the background), then
        the start again with what HOST takes now; a failed update is said."""
        self.show_notice(tr("Updating sandbox-ai on {host}…", host=printable(host)))
        applog.log("INFO", "board", f"sandbox-ai on {printable(host)} is updated for the start (asked)")

        def updated(result, error):
            problem = printable_text(error) if error is not None else \
                printable(str((result or {}).get("error") or "")) if isinstance(result, dict) else ""
            if problem and isinstance(result, dict) and (result.get("needs_password") or result.get("needs_sudo")):
                # Hosts update with sudo, which cannot ask in the background: the update in a terminal tab, where
                # sudo asks for the password; ended well, the start goes on as after an update here.
                def in_tab(status):
                    if status == 0:
                        updated({}, None)
                    elif alive(self):
                        warn(self, tr("Not updated"), tr("{host}: update", host=printable(host)) + ": "
                             + tr("exit status {status}", status=status))
                if self.update_in_tab(host, in_tab):
                    self.show_notice(tr("  {host}: the update runs in a terminal tab, where sudo asks for the "
                                        "password", host=printable(host)).strip())
                    return
            if problem:
                warn(self, tr("Not updated"), problem)
                return
            self.host_known.pop((host, agent), None)
            getattr(self.sai, "forget_host_options", lambda name: None)(host)
            self.host_reading.add((host, agent))

            def read(found, error):
                self.host_options_read(host, agent, found, error)
                self.run_start(options, embedded, session, rechecked=True)
            background(self.sai.host_launch_options, host, agent, timeout=90,
                       what=f"reading which options the sandbox-ai on {host} takes after its update",
                       done=self.while_alive(read))
        background(self.sai.host_update, host, timeout=1800, what=f"updating sandbox-ai on {host} for a start",
                   done=self.while_alive(updated))

    def run_start(self, options, embedded, session, rechecked=False, tunnel=None):
        """Run the start in a terminal; a failure to start it is a message, never an exception in a slot. The Bridge
        parts are made once it runs (here or on the board's host): it is named for them (its session's name, the
        board's --name, or one given here). Options the host's launcher did not take when it was last read are asked
        of it once more first (RECHECKED: that was done): it may have been updated since. A tunnel to a shared LLM server is
        opened in the background (an SSH connection: seconds, never on the GUI thread) and the start goes on with it
        (TUNNEL: the one made, its port is in OPTIONS already)."""
        try:
            agent, _, agent_args = B.values(self.board, self.sai)
            host = self.host()
            own = backend.without_internal(options)
            if own != list(options):  # (the launcher's own options of a recorded start: each start sets its own)
                applog.log("INFO", "board", "the launcher's own options of an earlier start are not sent again: "
                           + " ".join(word for word in options if word.partition("=")[0] in backend.INTERNAL_OPTIONS))
                options = own
            if session and not backend.session_of_start(options, session):
                applog.log("INFO", "board", "the start is a probe (--probe) or a dry run: it starts no session, so it "
                                            f"goes without the session name {printable(session)}")
                session = None
            bridged = B.bridge_nodes(self.board) and any(str(n.props.get("peer") or "").strip()
                                                         for n in B.bridge_nodes(self.board))
            name = None
            if bridged:
                name = session or next((options[i + 1] for i, word in enumerate(options[:-1]) if word == "--name"),
                                       None)
                if not name:
                    import secrets
                    name = f"{agent}-board-{secrets.token_hex(3)}"
                    options = [*options, "--name", name]
                self.bridge_entries(name, host)  # (what cannot be made is said before anything starts)
            if host != LOCAL:
                known = self.host_known.get((host, agent))
                if not known:  # not read yet, or the read failed: asked again now, for the next start and the verdict
                    self.read_host_options(host, agent, now=True)
                served = llm_of_start(options)
                tunnelled = bool(served and self.llm_tunnel_answers.get((host, served), False))  # (the human said yes)
                unknown = backend.unknown_options(self.sai.options(), [*options, *(["--llm-via", "1"] if tunnelled else [])],
                                                  known) if known else []
                if unknown and not rechecked:
                    # What was read may be from before an update there (user report 2026-11-23: coding-101 just
                    # updated, --toolchain refused): asked once more, then the start goes on - or is refused.
                    self.host_known.pop((host, agent), None)
                    self.host_reading.add((host, agent))

                    def again(found, error):
                        self.host_options_read(host, agent, found, error)
                        self.run_start(options, embedded, session, rechecked=True)
                    self.show_notice(tr("Asking {host} once more which options it takes…", host=printable(host)))
                    getattr(self.sai, "forget_host_options", lambda name: None)(host)  # (kept by the backend too)
                    background(self.sai.host_launch_options, host, agent, timeout=90,
                               what=f"reading again which options the sandbox-ai on {host} takes for {agent}",
                               done=self.while_alive(again))
                    return True
                if unknown:
                    # (only options the human chose are named: the launcher's own were left out above)
                    if confirm(self, tr("Not started"), tr("The sandbox-ai on {host} does not know these options: "
                                                           "{list}. Take them off the board, or update sandbox-ai "
                                                           "there.", host=printable(host), list=" ".join(unknown)),
                               tr("Update sandbox-ai on {host}", host=printable(host)), reject=tr("Close")):
                        if tunnel is not None:  # (that one is closed now: the start after the update opens its own)
                            options = without_llm_via(options)
                            self.llm_tunnel_answers[(host, served)] = True
                        self.update_host_then_start(host, agent, options, embedded, session)
                    return False
                if tunnelled and tunnel is None:  # (asked about in the start's preparation; made for this start, closed with it)
                    self.llm_tunnel_answers.pop((host, served), None)  # (a yes is for this start only)
                    run = session or next((options[i + 1] for i, word in enumerate(options[:-1]) if word == "--name"),
                                          None)
                    if not run:
                        import secrets
                        run = f"{agent}-{secrets.token_hex(3)}"
                        options = [*options, "--name", run]
                    self.show_notice(tr("Opening the tunnel to the LLM server {name}…", name=printable(served)))
                    self.open_tunnel_then(served, host, run, options, embedded, session)
                    return True
                try:
                    argv = self.sai.host_launch_argv(host, agent, options, agent_args, session or None)
                    title = f"{printable(host)}: {agent}" + (f" ({session})" if session else "")
                    applog.log("INFO", "board", f"the start on {printable(host)} goes to a terminal ({title}), "
                                                f"options: {applog.argv_text(options, 2000)}")
                    watch = self.start_watch(host, agent, session, embedded,
                                             lambda name_: self.start(embedded, name_)) if embedded else None
                    if tunnel is not None:
                        watch = TunnelEnd(tunnel, bool(session), watch)
                    self.start_terminal(argv, title, embedded, None, ended=watch)
                except Exception:
                    if tunnel is not None:  # (a start that did not go to a terminal leaves no tunnel open)
                        tunnel.close()
                    raise
                self.session_started(session)
                if name:
                    self.start_bridges(name, host)  # (made once that host lists both as running)
                return True
            argv = self.sai.launch_argv(agent, options, agent_args, session or None)
            workspaces = self.board.of_kind("workspace")
            cwd = workspaces[0].props.get("path") if workspaces else None
            title = agent + (f" ({session})" if session else "")
            applog.log("INFO", "board", f"the start goes to a terminal ({title}, in {printable(cwd or '?')}), options: "
                                        f"{applog.argv_text(options, 2000)}")
            self.start_terminal(argv, title, embedded, cwd, ended=self.start_watch(
                host, agent, session, embedded, lambda name_: self.start(embedded, name_)) if embedded else None)
            self.session_started(session)
        except Exception as exc:  # noqa: BLE001 - the window stays; the reason is shown
            import traceback
            applog.log("WARNING", "board", f"the start failed: {applog.error_text(exc)}\n"
                       + applog.redact("".join(traceback.format_exception(exc))[-3000:]))
            warn(self, tr("Not started"), printable_text(exc))
            return False
        if name:
            self.start_bridges(name, host)
        return True

    def project_file_state(self, main, document):
        """"same" when MAIN/.sandbox-ai.json is trusted and holds exactly DOCUMENT; else "missing", "untrusted"
        (not trusted or changed since), "differs" (another content) or "unreadable"."""
        try:
            review = self.sai.review_project(main)
        except FileNotFoundError:
            return "missing"
        except (OSError, ValueError):
            return "unreadable"
        if review.document != json.loads(json.dumps(document)):
            return "differs"
        return "same" if review.trusted else "untrusted"

    def start_from_host_file(self, host, servers, embedded, session):
        """start_from_project_file for a board on HOST (audit r3 A1: it was refused - "use MCP servers registered
        there" - although Apply writes and trusts the file on the host): the project file there is read by that
        host's sandbox-ai (in the background); trusted and exactly the board, the start takes it; else it is written
        and trusted there after Apply's one question (apply_on_host), and the start goes on by itself."""
        from . import host_project
        document, main = B.project_document(self.sai, self.board)
        names = ", ".join(servers)
        if not main:
            warn(self, tr("Not started"), tr("The board uses MCP servers the project defines ({names}); they are "
                                             "written into the project file, which needs a workspace first.",
                                             names=names))
            return False
        wanted = json.loads(json.dumps(document))

        def read():
            try:
                shown = self.sai.host_project_show(host, host_project.path_of(main))
            except backend.HostTooOld:
                raise
            except ValueError:
                return "missing"
            if shown.get("document") != wanted:
                return "differs" if shown.get("document") is not None else "missing"
            return "same" if shown.get("trusted_digest") and shown["trusted_digest"] == shown.get("digest") \
                else "untrusted"

        def go():
            self.run_start(B.file_start_argv(self.sai, self.board), embedded, session)

        def known(state, error):
            if error is not None:  # (too old, an SSH failure: the warning offers its fix, then the start again)
                warn(self, tr("Not started"), on_host(host, printable_text(str(error))),
                     unlock=lambda: self.start_from_host_file(host, servers, embedded, session))
                return
            applog.log("INFO", "board", f"the start on {printable(host)} uses the project's MCP servers {names}: its "
                                        f"project file {printable(main)}/.sandbox-ai.json there is {state}")
            if state == "same":
                go()
                return
            why = {"missing": tr("The project file is not written yet."),
                   "untrusted": tr("The project file is not trusted (or changed since it was trusted)."),
                   "differs": tr("The project file differs from the board.")}[state]
            lead = tr("The board uses MCP servers the project defines ({names}). The launcher knows them only from "
                      "the project's trusted .sandbox-ai.json. {why} It is written and trusted now, then the sandbox "
                      "starts.", names=names, why=why)
            self.apply_on_host(host, main, document, lead, then=go)
        background(read, owner=self, source=self.apply_button, timeout=90, done=known)
        return True

    def start_from_project_file(self, servers, embedded, session, written=False):
        """The board uses MCP servers the project defines: the launcher knows them only from the trusted project
        file, so the start takes the board from that file (written and trusted by Apply first, after the human
        saw it). Declined: not started, with the reason."""
        document, main = B.project_document(self.sai, self.board)
        names = ", ".join(servers)
        if not main:
            warn(self, tr("Not started"), tr("The board uses MCP servers the project defines ({names}); they are "
                                             "written into the project file, which needs a workspace first.",
                                             names=names))
            return False
        state = self.project_file_state(main, document)
        applog.log("INFO", "board", f"the start uses the project's MCP servers {names}: its project file "
                                    f"{printable(main)}/.sandbox-ai.json is {state}")
        if state == "same":
            return self.run_start(B.file_start_argv(self.sai, self.board), embedded, session)
        if written:  # just written and trusted, and still not the board (swapped meanwhile?): no second round
            warn(self, tr("Not started"), tr("{path} does not hold the board after it was written; look at it, then "
                                             "Apply again.", path=printable(f"{main}/.sandbox-ai.json")))
            return False
        why = {"missing": tr("The project file is not written yet."),
               "untrusted": tr("The project file is not trusted (or changed since it was trusted)."),
               "differs": tr("The project file differs from the board."),
               "unreadable": tr("The project file cannot be read.")}[state]
        lead = tr("The board uses MCP servers the project defines ({names}). The launcher knows them only from the "
                  "project's trusted .sandbox-ai.json. {why} It is written and trusted now, then the sandbox starts.",
                  names=names, why=why)
        if self.apply(then=lambda: self.start_from_project_file(servers, embedded, session, written=True),
                      lead=lead):
            return True
        if not self.errors():  # errors were shown by apply already
            warn(self, tr("Not started"), tr("The board uses MCP servers the project defines ({names}). The launcher "
                                             "knows them only from the project's trusted .sandbox-ai.json, which was "
                                             "not written. Apply it (it is shown first), then start.", names=names))
        return False
