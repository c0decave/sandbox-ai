"""A part of files_page.py (see FILES_PAGE_PARTS: the parts run in its namespace, in order, as if their text stood in it). A mixin of FilesPage: transfers, opening, search, connections."""
from __future__ import annotations


class FilesPageTransfersMixin:
    """Copies, downloads and uploads, opening and editing, search, connections to hosts (FilesPage)."""

    # -- copy and move --

    def copy_selected(self, pane=None, move=False):
        """Copy (MOVE: move) what is selected in PANE (the active one) into the other pane's folder."""
        source = pane or self.active
        entries = source.chosen()
        if not entries:
            source.waiting() or self.message.setText(tr("Select files or folders first."))
            return False
        return self.transfer(source, entries, self.other(source), move)

    def transfer(self, source, entries, target, move=False):
        """Copy (MOVE: move) ENTRIES of the SOURCE pane's folder into the TARGET pane's folder, in a thread."""
        if source.root is None or target.root is None:
            self.message.setText(tr("Choose a folder in both panes first."))
            return False
        clip = Clip(source.root, [(entry.name, source.path_of(entry), None) for entry in entries], source.untrusted(),
                    source.path_text())
        return self.transfer_items(clip, target, target.relative, move)

    def transfer_items(self, clip, target, target_dir, move=False, began=None, asked=False, unlimited=False):
        """Copy (MOVE: move) the items of CLIP into the folder TARGET_DIR of the TARGET pane, in a thread: through
        files.copy_entry and files.move_entry (links not followed, budgets, Cancel; replacing asks first). BEGAN(): once
        the job has begun - after the question about what exists there, which may come after this returns (a remote
        target, a file system slower than a moment). Into one of sandbox-ai's hosts from anywhere else only after a
        question that names what goes there (ASKED: copy_paths asked it already); between two remote systems through
        this machine (remote.relay). UNLIMITED: without the budget of bytes and entries (the human chose it after a
        refusal of it: offer_unlimited)."""
        if target.root is None:
            self.message.setText(tr("Choose a folder in both panes first."))
            return False
        if self.task.running:  # (a drop is neither a key nor a button: it asked, then found the job running)
            self.message.setText(tr("Wait until the copy, move or delete running now has finished (or cancel it)."))
            return False
        src_root, dst_root, untrusted, items = clip.root, target.root, clip.untrusted, list(clip.items)
        # (items of different folders - a search's results, files dropped from several folders - may share a name: with
        # Replace on, the question named what existed there before, and the second of them replaced the first within the
        # same copy, both reported as copied)
        wanted = [new or name for name, _path, new in items]
        twice = sorted({name for name in wanted if wanted.count(name) > 1})
        if twice:
            self.message.setText(tr("Several items would be copied under the same name: {names}. Nothing was copied; "
                                    "copy them one at a time.", names=", ".join(printable(name) for name in twice[:5])))
            return False
        refused = list(clip.problems)  # (paths refused before: named in the report too)
        target_text = target.path_at(target_dir)
        target_untrusted = target.untrusted_at(target_dir, unknown=None)  # (before the question, as the rest)
        if target_untrusted is None:  # (a host folder on a file system that hangs: neither the agent's nor the human's)
            self.message.setText(tr("{path} does not answer (a file system that hangs?); nothing was copied.",
                                    path=printable(target_text)))
            return False
        # (a remote system's files counted as an agent's since they were copied or cut - the box ticked meanwhile: they
        # came executable, as the choice of the moment of Ctrl+C had it; the stricter choice counts)
        untrusted = untrusted or bool(getattr(src_root, "agents", False))
        remote = getattr(src_root, "remote", False) or getattr(dst_root, "remote", False)
        if target_untrusted and not remote and target.mode() == "host":
            # (between this machine's folders, a target is an agent's only where a sandbox's folder of now holds it -
            # held_now: one kept from before may be a folder of the human's whose device and inode met one by chance,
            # and what came out of a sandbox's folder went in as within the sandboxes' folders, executable, unnamed)
            target_untrusted = self.held_now(target_text)
        if getattr(src_root, "remote", False) and target_untrusted:
            untrusted = True  # what comes from a remote system into a sandbox's folder counts as the agent's
        out = untrusted and not target_untrusted
        # Between this machine's folders the agent's files are treated as such only where they go out of its folders
        # (OUT): a copy or a merging move within a sandbox's folders dropped every executable bit, unsaid. (A remote
        # side keeps its rule: what comes from it into a sandbox's folder went through a staging folder there.)
        untrusted = untrusted if remote else out
        # A sandbox's folder met in what goes where no agent writes - the folder copied itself, or one in it: an entry of
        # a host folder of the human's (~/projects/ws, or ~/projects with ws in it) went as the human's own, its
        # executables executable, its hooks unnamed (files.copy_entry's AGENTS: that part as the agent's).
        # (read in the job's thread: identities_reader)
        agents = frozenset() if target_untrusted or getattr(src_root, "remote", False) else self.identities_reader()
        if not asked and getattr(dst_root, "remote", False) and not same_connection(src_root, dst_root) and \
                self.sandbox_host(dst_root):
            # Sandboxes run on sandbox-ai's hosts and their agents may read what is copied there (as a drop of another
            # program's files there asks): named, asked first.
            host = self.host_name(dst_root)
            if not confirm(
                    self, tr("Move to {host}?", host=host) if move else tr("Copy to {host}?", host=host),
                    tr("{count} item(s) from {source} would go into {folder} on {host}, a host of sandbox-ai's where "
                       "sandboxes run and agents may read them. Go ahead?", count=len(items),
                       source=printable(clip.folder_text), folder=printable(target_text), host=host),
                    tr("Move to {host}", host=host) if move else tr("Copy to {host}", host=host),
                    details="\n".join(printable(item_text(src_root, path)) for _name, path, _new in items)):
                self.message.setText(tr("Nothing was copied."))
                return False
            if target.root is not dst_root:
                # (another folder or system chosen while it asked: the answer was about this one)
                self.message.setText(tr("The folder shown changed meanwhile; nothing was done."))
                return False

        def then(overwrite):
            # (a refusal of permissions: the folder it writes to gets its fix, then this again - files_denied)
            self.acting(Where(dst_root, target_dir, target_text, True, target.mode() == "sandbox"),
                        lambda: self.transfer_items(clip, target, target_dir, move, asked=True, unlimited=unlimited))
            started = self.start_transfer(src_root, dst_root, items, target_dir, target_text, overwrite, untrusted,
                                          target_untrusted, refused, out, move, agents, unlimited=unlimited,
                                          again=lambda over: self.offer_unlimited(clip, over, target, target_dir, move))
            if started and began is not None:
                began()
            return started
        return self.ask_replace([new or name for name, _, new in items], clip.folder_text, dst_root, target_dir,
                                target_text, then=then)

    def start_transfer(self, src_root, dst_root, items, target_dir, target_text, overwrite, untrusted,
                       target_untrusted, refused, out, move, agents=frozenset(), unlimited=False, again=None):
        """The copy or move of transfer_items, once it is known whether to replace (OVERWRITE). AGENTS: the sandboxes'
        folders' identities, or a function that reads them (in the job's thread). UNLIMITED: no budget; AGAIN([name]):
        the items a budget stopped, offered once the report is shown (offer_unlimited)."""
        progress = files.Progress()
        # (read now, not as the defaults of copy_entry: one budget for the whole job)
        limit, entries = (files.UNLIMITED, files.UNLIMITED) if unlimited else (files.LIMIT, files.MAX_ENTRIES)
        over = []  # the names a budget stopped (what was made of them is gone)

        def work(cancelled):
            done, problems = [], list(refused)
            found = frozenset(agents()) if callable(agents) else agents
            for name, path, new in items:
                try:
                    if move:
                        done.append(files.move_entry(src_root, path, dst_root, target_dir, overwrite=overwrite,
                                                     untrusted=untrusted, target_untrusted=target_untrusted,
                                                     cancelled=cancelled, progress=progress, agents=found,
                                                     limit=limit, entries=entries))
                    else:
                        done.append(files.copy_entry(src_root, path, dst_root, target_dir, overwrite=overwrite,
                                                     untrusted=untrusted, name=new, cancelled=cancelled,
                                                     progress=progress, agents=found, limit=limit, entries=entries))
                except files.Cancelled as exc:
                    problems.append(str(exc))
                    break
                except files.OverBudget as exc:
                    over.append(name)
                    problems.append(f"{printable(name)}: {printable(exc)}")
                except (OSError, ValueError) as exc:
                    problems.append(f"{printable(name)}: {printable(exc)}")
            return done, problems
        # (the folder's name as every other on the screen: an agent's line break or escape sequence shown escaped)
        if getattr(src_root, "remote", False) and getattr(dst_root, "remote", False) and \
                not (move and same_connection(src_root, dst_root)):
            # (between two remote systems: fetched to this machine first, then sent on - remote.relay; the progress
            # counts what came here)
            where = printable(dst_root.display(target_dir))
            text = (tr("Moving {count} item(s) to {target} through this machine…", count=len(items), target=where)
                    if move else tr("Copying {count} item(s) to {target} through this machine…", count=len(items),
                                    target=where))
        else:
            text = (tr("Moving {count} item(s) to {target}…", count=len(items), target=printable(target_text)) if move
                    else tr("Copying {count} item(s) to {target}…", count=len(items), target=printable(target_text)))
        def done(result, error):
            self.transferred(result, error, out, move)
            if over and again is not None:
                again(list(over))
        started = self.run_job([src_root, dst_root], work, done, text)
        return self.follow(started, progress, text)

    def offer_unlimited(self, clip, over, target, target_dir, move):
        """The items OVER of CLIP were stopped by the copy's budget (files.OverBudget: more bytes or entries than it
        takes; nothing of them is left there): the human decides - asked once, they go again without a limit."""
        items = [item for item in clip.items if item[0] in over]
        if not items or target.root is None or not confirm(
                self, tr("Move without the limit?") if move else tr("Copy without the limit?"),
                tr("{list}: more than a copy or move takes at once ({size}, {count} files and folders) - it was "
                   "stopped, nothing of it is there. Go on without the limit? It may take long and fill the disk "
                   "there; Cancel stops it.", list=", ".join(printable(item[0]) for item in items[:10]),
                   size=files.size_text(files.LIMIT), count=files.MAX_ENTRIES),
                tr("Move without the limit") if move else tr("Copy without the limit")):
            return False
        again = Clip(clip.root, items, clip.untrusted, clip.folder_text, cut=clip.cut)
        again.folders, again.files = clip.folders, clip.files
        return self.transfer_items(again, target, target_dir, move, asked=True, unlimited=True)

    def ask_replace(self, names, source_text, target_root, target_dir, target_text, then):
        """THEN(True): replace what exists (asked first), THEN(False): leave it (those copies are refused); nothing
        when stopped. Which of NAMES exist is read through root_job (a remote target: in a thread). Returns THEN's
        result (False when stopped); with a remote target True once the check began."""
        if not self.replace.isChecked():
            return then(False)

        def checked(existing, error):
            if error is not None:
                self.message.setText(printable(error))
                return False
            if not existing:
                return then(False)
            if ask_first(self, "files-replace", tr("Replace existing files?"),
                         tr("Already in {target}: {count} of {total} (from {source}). Replace them? Files are "
                            "replaced, folders are filled with what is copied.", count=len(existing),
                            total=len(names), source=printable(source_text), target=printable(target_text)),
                         tr("Replace"), details="\n".join(printable(name) for name in existing)):
                return then(True)
            self.message.setText(tr("Nothing was copied."))  # (not the report of what came before, left standing)
            return False
        return self.root_job(target_root, lambda _cancelled: files.exists_in(target_root, target_dir, names), checked,
                             tr("Looking for what already exists in {target}…", target=printable(target_text)))

    def transferred(self, result, error, out, move):
        done, problems = result if error is None else ([], [str(error)])
        self.refresh_panes()
        self.report(done, problems, copied_out=out, moved=move)

    def report(self, done, problems, copied_out=False, moved=False):
        lines = []
        # (a move whose source was kept as a whole - something in it skipped or changed, or cancelled after the copy -
        # was copied only: it was counted as moved, "... moved", beside "The source was kept")
        whole = [r for r in done if not moved or r.moved or r.left]
        kept = [r for r in done if moved and not (r.moved or r.left)]
        for part, text in ((whole, N_("{size} moved (files: {files}, folders: {folders})") if moved else
                            N_("{size} copied (files: {files}, folders: {folders})")),
                           (kept, N_("{size} copied, the source kept (files: {files}, folders: {folders})"))):
            if part:
                lines.append(tr(text, files=sum(r.files for r in part), folders=sum(r.directories for r in part),
                                size=files.size_text(sum(r.bytes for r in part))))
        skipped = [p for r in done for p in r.skipped]
        if skipped:
            lines.append(tr("skipped: {list}", list=", ".join(f"{printable(p)} ({printable(why)})"
                                                               for p, why in skipped[:10])))
        # (written while they were copied: the copy may hold part old, part new - the report said only "copied")
        changed = [path for r in done for path in r.changed]
        if changed:
            lines.append(tr("Changed while they were copied (the copy may not match the file; copy it again): {list}",
                            list=", ".join(printable(path) for path in changed[:20]) + (" …" if len(changed) > 20
                                                                                       else "")))
        lines += [printable(r.kept) for r in done if r.kept]
        lines += [printable(problem) for problem in problems]
        # (out of a sandbox's folder: whatever was copied; else what came from a sandbox's folder met in it)
        risky = [path for r in done for path in (r.risky if copied_out else files.risky(r.agent_paths))]
        # (wherever bits were dropped: out of a sandbox's folder, or from a remote system into one)
        executable = [path for r in done for path in r.executable]
        if executable:
            lines.append(tr("Copied without the executable bit (make a file executable yourself once you trust it): "
                            "{list}", list=", ".join(printable(path) for path in executable[:20])
                            + (" …" if len(executable) > 20 else "")))
        if risky:
            listed = ", ".join(printable(path) for path in risky[:20]) + (" …" if len(risky) > 20 else "")
            warning = tr("Careful: the agent could have written these files, and tools run them or read them as "
                         "configuration when you use the copy on the host (git, direnv, shells, editors, make): "
                         "{list}. Look at them before you use the copied folder. Copied files are never "
                         "executable on the host.", list=listed)
            lines.append(warning)
            warn(self, tr("Files that run or configure tools"), warning)
        self.message.setText("\n".join(lines))
        self.last_report = lines
        return lines

    # -- the old page's copies: the sandbox pane and a host folder chosen in a dialog --

    def host(self):
        """This machine's Root("/") (the old page's copies to the host, and files of another program: host_items)."""
        return self.local

    def download(self, entries, destination):
        """Copy ENTRIES (of the sandbox pane's folder) into the host folder DESTINATION, in a thread."""
        destination = os.path.realpath(os.fspath(destination))
        root, host, items = self.left.root, self.host(), [(entry.name, self.left.path_of(entry)) for entry in entries]
        target = host_relative(destination)
        if root is None:
            return False
        return self.ask_replace([name for name, _ in items], self.left.path_text(), host, target, destination,
                                then=lambda overwrite: self.start_download(root, host, items, target, overwrite))

    def start_download(self, root, host, items, target, overwrite, unlimited=False):
        """The copy of download(); UNLIMITED: without the budget (asked after a refusal of it, as transfer_items)."""
        progress = files.Progress()
        limit, entries = (files.UNLIMITED, files.UNLIMITED) if unlimited else (files.LIMIT, files.MAX_ENTRIES)
        over = []

        def work(cancelled):
            done, problems = [], []
            for name, path in items:
                try:
                    done.append(files.copy_entry(root, path, host, target, overwrite=overwrite, untrusted=True,
                                                 cancelled=cancelled, progress=progress, limit=limit, entries=entries))
                except files.Cancelled as exc:
                    problems.append(str(exc))
                    break
                except files.OverBudget as exc:
                    over.append(name)
                    problems.append(f"{printable(name)}: {printable(exc)}")
                except (OSError, ValueError) as exc:
                    problems.append(f"{printable(name)}: {printable(exc)}")
            return done, problems

        def done(result, error):
            self.transferred(result, error, True, False)
            again = [item for item in items if item[0] in over]
            if again and confirm(self, tr("Copy without the limit?"), tr(
                    "{list}: more than a copy or move takes at once ({size}, {count} files and folders) - it was "
                    "stopped, nothing of it is there. Go on without the limit? It may take long and fill the disk "
                    "there; Cancel stops it.", list=", ".join(printable(item[0]) for item in again[:10]),
                    size=files.size_text(files.LIMIT), count=files.MAX_ENTRIES), tr("Copy without the limit")):
                self.start_download(root, host, again, target, overwrite, unlimited=True)
        text = tr("Copying to the host…")
        started = self.run_job([root, host], work, done, text)
        return self.follow(started, progress, text)

    def upload(self, paths):
        """Copy the host files or folders PATHS into the sandbox pane's folder, in a thread. A link given as a
        path is refused (its folder is resolved, the link itself is not)."""
        if self.left.root is None:
            return False
        return self.copy_paths(paths, self.left, self.left.relative)

    def host_items(self, paths):
        """(Clip of the host's Root("/"), problems) for the host PATHS (a drop, the clipboard of another program, a
        file dialog): each one's folder resolved, the entry itself not (a link is refused when it is copied). A path
        that goes through a symbolic link in a sandbox's folder is refused, as in the path bar; one in a sandbox's
        folder is copied as the agent's (never executable on the host)."""
        folders, identities = self.sandbox_folders(), dict(self.identities)
        given = [os.path.normpath(os.path.abspath(os.fspath(path))) for path in paths]

        def look():  # (in a thread - answered: files of a file system that hangs held up the window)
            items, problems, untrusted = [], [], False
            for path in given:
                name, folder = os.path.basename(path), os.path.dirname(path)
                if not name or path == "/":
                    problems.append(tr("Choose a file or folder to copy."))
                    continue
                real = os.path.realpath(folder)
                if real != folder and through_link(folder, folders, identities):
                    problems.append(tr("{path} goes through a symbolic link in a sandbox's folder; it is not "
                                       "followed.", path=printable(path)))
                    continue
                whole = os.path.join(real, name)
                untrusted = untrusted or holding_folder(whole, folders, identities) is not None
                items.append((name, host_relative(whole), None))
            return items, problems, untrusted
        try:
            done, found = answered(look, key=answer_key("items", given, folders, identities, language()))
        except (OSError, ValueError) as exc:
            done, found = True, ([], [printable(exc)], True)
        items, problems, untrusted = found if done else ([], [tr(
            "{path} does not answer (a file system that hangs?); nothing was copied.",
            path=", ".join(printable(path) for path in given[:3]) + (" …" if len(given) > 3 else ""))], True)
        clip = Clip(self.local, items, untrusted, tr("this machine"))
        clip.problems = problems
        return clip, problems

    def copy_paths(self, paths, target, target_dir, foreign=False):
        """Copy the host PATHS into the folder TARGET_DIR of the TARGET pane, in a thread (host_items). FOREIGN: another
        program gave them (the system clipboard, a drop) - into an agent's folder only after a question that names
        them: an agent that reaches the desktop (--gui-wayland) can put the URL of any file of the user's there, and a
        Ctrl+V in the sandbox pane copied the user's keys into its folder."""
        if self.task.running:  # (said before the question: asked and answered, the copy was refused all the same)
            self.message.setText(tr("Wait until the copy, move or delete running now has finished (or cancel it)."))
            return False
        clip, problems = self.host_items(paths)
        if problems:
            self.message.setText("\n".join(problems))
        if not clip.items:
            return False
        root = target.root  # (what the questions name: a question blocks nothing, the pane may show another by the answer)
        lab = foreign and target.remote() and self.sandbox_host(target.root)
        if lab and not confirm(
                self, tr("Copy files of another program to {host}?", host=printable(target.root.label)),
                tr("{count} item(s) that another program put on the clipboard or dropped here would be copied into "
                   "{folder} on {host}, a host of sandbox-ai's where sandboxes run and agents may read them. An agent "
                   "that reaches your desktop can put any of your files there. Copy them?", count=len(clip.items),
                   folder=printable(target.path_at(target_dir)), host=printable(target.root.label)),
                tr("Copy to {host}", host=printable(target.root.label)),
                details="\n".join(printable(os.path.join("/", path)) for _name, path, _new in clip.items)):
            self.message.setText(tr("Nothing was copied."))
            return False
        # (a remote system whose files count as an agent's: asked as one - unless it was asked about as sandbox-ai's host)
        inside = target.untrusted_at(target_dir, unknown=None)
        if inside is None:  # (a host folder on a file system that hangs: said before the question, as transfer_items)
            self.message.setText(tr("{path} does not answer (a file system that hangs?); nothing was copied.",
                                    path=printable(target.path_at(target_dir))))
            return False
        if foreign and not lab and inside and not confirm(
                self, tr("Copy files of another program into the agent's folder?"),
                tr("{count} item(s) that another program put on the clipboard or dropped here would be copied into "
                   "{folder}, where the agent reads them. An agent that reaches your desktop can put any of your files "
                   "there. Copy them?", count=len(clip.items), folder=printable(target.path_at(target_dir))),
                tr("Copy into the sandbox"),
                details="\n".join(printable(os.path.join("/", path)) for _name, path, _new in clip.items)):
            self.message.setText(tr("Nothing was copied."))
            return False
        if target.root is None or not same_root(target.root, root):
            # (another sandbox's folder or a remote system chosen while it asked: the files went there - into the folder
            # of that name -, asked about the one before; to a host of sandbox-ai's unasked)
            self.message.setText(tr("The folder shown changed meanwhile; nothing was done."))
            return False
        return self.transfer_items(clip, target, target_dir, asked=bool(lab))

    def download_dialog(self):
        entries = self.left.chosen()
        if not entries or self.left.root is None:
            self.left.waiting() or self.message.setText(tr("Select files or folders first."))
            return
        destination = choose_folder(self, tr("Copy to which folder on the host?"), "copy-out")
        if destination:
            self.download(entries, destination)

    def upload_dialog(self):
        if self.left.root is None:
            return
        paths = choose_files(self, tr("Files to copy into {path}", path=printable(self.left.path_text())), "copy-in")
        if paths:
            self.upload(paths)

    # -- opening: the editor, the properties --

    def open_current(self, pane, mode="auto", read_only=False):
        """F3 (READ_ONLY) and F4: the current file in the editor (a Markdown file: F3 rendered, F4 its text)."""
        entry = pane.current()
        if entry is None:
            pane.waiting() or self.message.setText(tr("Select a file first."))
            return False
        if entry.kind == "dir":
            self.message.setText(tr("{name} is a folder.", name=printable(entry.name)))
            return False
        from .markdown_view import is_markdown
        if mode == "auto" and not read_only and is_markdown(entry.name):
            mode = "text"  # F4 edits
        # (a link to a folder as the folder itself: F3 and F4 entered it, on the folder they say it is one)
        pane.open_entry(entry, mode, read_only, enter=False)
        return True

    def open_editor(self, root, relative, shown, mode="auto", read_only=False):
        """The file RELATIVE of ROOT (SHOWN: its path) in an editor window of its own (file_editor.py); a Markdown file
        opens rendered (markdown_view.py), and a Markdown file of the same root a link of it leads to opens in a
        viewer of its own."""
        from .file_editor import EditorWindow
        from .markdown_view import is_markdown
        if mode == "auto" and is_markdown(relative):
            mode = "markdown"
        # (a link opens through the window's root as it is then: connected() gives it the new connection after SSH…
        # connected again - the root of the moment the window opened was the old one, closed)
        window = EditorWindow(self, root, relative, shown, mode, read_only, saved=self.refresh_panes,
                              open_file=lambda other, where: self.open_editor(window.root, other, where, "markdown",
                                                                              True),
                              top=self.markdown_top(root, relative), dropped=self.editor_drop, dock=self.file_dock)
        self.keep(self.editors, window)
        window.show()
        return window

    def markdown_top(self, root, relative):
        """The folder (relative to ROOT) a Markdown file RELATIVE shows images and opens links of: in the host's
        Root("/"), a file in a sandbox's folder only that folder's (the outermost one that holds it); else the whole
        root ("": a sandbox's root is its folder, a remote one the human's own system)."""
        if getattr(root, "remote", False) or getattr(root, "sandbox", True) or root.path != "/":
            return ""
        path = "/" + "/".join(files.parts(relative))
        outer = self.sandbox_holding(path)
        if outer is None:
            return ""
        return "/".join(files.parts(relative)[:len([part for part in outer.split("/") if part])])

    def may_quit(self):
        """Whether the app may quit as far as the editors are concerned: each one with changes not saved is shown and
        asked about (its own "Discard changes?" question); one kept open ("Keep editing") stops the quitting as a whole,
        before anything was shut down. The main window was shut down first and the editors asked only by Qt's quit
        afterwards: "Keep editing" left an editor open in an app whose window had gone and whose saves never came
        back. (Their changes are dropped only when the app really quits: drop_changes.)"""
        from shiboken6 import isValid
        for window in [window for window in self.editors if isValid(window) and window.dirty
                       and (window.isVisible() or window.docked)]:  # (a docked file is shown with its page)
            window.bring_forward()
            if not window.may_close():
                return False
        return True

    def drop_changes(self):
        """The app quits for good (everything was asked, or nobody is there to answer): the editors close without
        asking again."""
        from shiboken6 import isValid
        for window in self.editors:
            if isValid(window):
                window.dirty = False
                window.dropped = True  # (one still saving asks nothing either)

    @staticmethod
    def keep(windows, window):
        windows.append(window)
        window.destroyed.connect(lambda *_: window in windows and windows.remove(window))

    def properties(self, pane, entries=None):
        """The Properties dialog of ENTRIES (default: those selected; none: the folder shown) of PANE."""
        from .file_properties import PropertiesDialog
        if pane.root is None:
            return None
        entries = pane.chosen() if entries is None else entries
        items = [(entry.name, pane.path_of(entry)) for entry in entries] or [("", pane.relative)]
        relative, text, untrusted, sandbox = pane.relative, pane.path_text(), pane.untrusted(), pane.mode() == "sandbox"
        root = pane.root
        # (the sandboxes' folders' identities read in the thread too: identities_reader)
        reader = None if getattr(root, "remote", False) else self.identities_reader()
        return on_root(root, lambda: (files.entry_infos(root, items), reader() if reader is not None else {}),
                       lambda found, error: self.show_properties(pane, root, items, text, untrusted, sandbox, relative,
                                                                 *(found if error is None else (None, None)), error),
                       owner=self)

    def show_properties(self, pane, root, items, text, untrusted, sandbox, relative, found, agents, error):
        """The Properties dialog of ITEMS, with what files.entry_infos FOUND (in a thread for a remote root) and the
        sandboxes' folders' AGENTS (identities, read there too)."""
        from .file_properties import PropertiesDialog
        if error is not None:
            self.message.setText(printable(error))
            return None
        dialog = PropertiesDialog(self, root, items, text, untrusted, changed=self.refresh_panes, infos=found,
                                  agents=frozenset(agents or ()), busy=lambda: self.task.running, job=self.root_job,
                                  owner=lambda root, shown, folders: self.owner_of(Chosen(
                                      root, shown, relative, text, untrusted, sandbox, folders)))
        self.keep(self.dialogs, dialog)
        dialog.show()
        return dialog

    # -- the search --

    def search_dialog(self, pane=None):
        """The search below the folder PANE (the active one) shows: Ctrl+Shift+F, the pane's search button, its context
        menu. One window a pane, brought to the front again - aimed at the folder shown unless a search runs in it."""
        from .file_search_view import SearchDialog
        pane = pane or self.active
        if pane.root is None:
            self.message.setText(tr("Choose a folder first."))
            return None
        self.activate(pane)
        # (one a pane: the page's own two by their side, those split from them by themselves)
        key = pane.side if pane in (self.left, self.right) else pane
        dialog = self.searches.get(key)
        if dialog is None or not isValid(dialog):
            dialog = self.searches[key] = SearchDialog(self, pane)
        else:
            dialog.aim(pane)
        dialog.show()
        dialog.raise_()
        dialog.activateWindow()
        dialog.names.setFocus(Qt.FocusReason.ShortcutFocusReason)
        dialog.names.selectAll()
        return dialog

    # -- remote systems (remote.py: SSH and SFTP) --

    def sandbox_targets(self):
        """[(name, remote.Target)] of sandbox-ai's hosts (`sandbox-ai hosts`: those reached over SSH)."""
        from . import remote
        found = []
        try:
            entries = self.sai.host_entries()
        except Exception as _exc:  # noqa: BLE001 - an older sandbox-ai, no hosts file: none
            applog.swallowed("files_page", "FilesPage.sandbox_targets: an older sandbox-ai, no hosts file: none", _exc)
            entries = []
        for entry in entries:
            if not isinstance(entry, dict) or entry.get("kind") != "ssh" or not entry.get("ssh"):
                continue
            try:
                target = remote.Target.parse(entry["ssh"], entry.get("identity") or "")
                if entry.get("port") and int(entry["port"]) != 22:
                    target.port = int(entry["port"])
            except (files.Refused, TypeError, ValueError):
                continue
            found.append((str(entry.get("name", "")), target))
        return found

    def sandbox_host(self, root):
        """Whether the remote ROOT is one of sandbox-ai's hosts (by its host name and port, also as ssh resolves them:
        ROOT.endpoint and .sandbox_endpoints, read by connect_remote): sandboxes run there, their agents may read what
        is copied there. In doubt it is one: a name without a port whose port ssh could not tell is taken as any port
        (an alias of ~/.ssh/config with the Port of a sandbox-ai host's entry was "another host", and its files went
        there unasked)."""
        target = getattr(root, "target", None)
        if target is None:
            return False
        endpoint = getattr(root, "endpoint", None)
        if endpoint is not None and endpoint in getattr(root, "sandbox_endpoints", ()):
            return True
        names = {target.host.lower(), *([endpoint[0]] if endpoint else [])}
        ports = {target.port or 22, *([endpoint[1]] if endpoint else [])}
        any_port = not target.port and endpoint is None
        return any(known.host.lower() in names and (any_port or (known.port or 22) in ports)
                   for _name, known in self.sandbox_targets())

    def places(self):
        """[(text, data, tooltip)] of where a pane may list besides a sandbox's folders: this machine, sandbox-ai's hosts
        by name (`sandbox-ai hosts`: connected over SSH when chosen), the remote systems connected with SSH…."""
        found = [(tr("This machine"), LOCAL, tr("This machine's files, from your HOME folder"))]
        targets = dict(self.sandbox_targets())
        for name in self.remote_hosts():
            if name == "local":
                continue
            target = targets.get(name)
            text = tr("Host {name} ({target})", name=printable(name), target=printable(target.text())) if target \
                else tr("Host {name}", name=printable(name))
            found.append((text, HOST_PREFIX + name, tr("A host of sandbox-ai's where sandboxes run: its files over SSH "
                                                       "and SFTP, from its HOME; they count as an agent's")))
        claimed = set(self.host_keys.values())
        for key, root in self.remotes.items():
            if key not in claimed:
                found.append((tr("Remote system {name}", name=printable(root.label)), key, None))
        return found

    def host_root(self, name):
        """The connection of sandbox-ai's host NAME made for a pane (connect_host), or None."""
        key = self.host_keys.get(name)
        return self.remotes.get(key) if key is not None else None

    def host_name(self, root):
        """The remote ROOT as a question names it: "NAME (user@host)" for one of sandbox-ai's hosts, else user@host."""
        label = printable(root.label)
        name = next((name for name, key in self.host_keys.items() if key == getattr(root, "key", None)), None)
        if name is None:
            name = next((name for name, target in self.sandbox_targets() if target == getattr(root, "target", None)),
                        None)
        return f"{printable(name)} ({label})" if name else label

    def connect_host(self, name, pane, select=None):
        """Sandbox-ai's host NAME for PANE: a connection to it that is there already (also one made with SSH…), else one
        made now in the background (connect_remote: its key trusted only after a yes) - PANE shows it once it is (SELECT:
        that entry of its chooser - a folder of a sandbox there -, else the host's own)."""
        target = dict(self.sandbox_targets()).get(name)
        if target is None:
            from . import ssh_offer
            self.message.setText(tr("{name} has no SSH address among sandbox-ai's hosts.", name=printable(name)))
            # (where it gets one, to press: never the command's name alone - audit r6 F15)
            self.message.offer(tr("Open the Hosts page"), lambda: ssh_offer.show_host(self, name))
            return False
        found = next((key for key, root in self.remotes.items() if root.alive and root.target == target), None)
        if found is not None:
            self.host_keys[name] = found
            for other in self.all_panes():
                if other is not pane:
                    other.show_places()
            pane.refresh_roots(select=select or HOST_PREFIX + name, hosts=False)
            return True
        return self.connect_remote(target, pane, name, select)

    def remote_choices(self):
        """[(text shown, remote.Target)]: sandbox-ai's hosts, then the Host entries of ~/.ssh/config."""
        from . import remote
        found = [(tr("{name} (sandbox-ai host, {target})", name=printable(name), target=target.text()), target)
                 for name, target in self.sandbox_targets()]
        for alias in remote.ssh_config_hosts():
            found.append((tr("{name} (~/.ssh/config)", name=alias), remote.Target(alias)))
        return found

    def remote_dialog(self, pane=None):
        """SSH…: which remote system (a sandbox-ai host, a Host of ~/.ssh/config, or user@host[:port] typed), shown in
        PANE (default: the left one)."""
        choices = self.remote_choices()
        text, ok = QInputDialog.getItem(self, tr("Remote system"), shown_as_text(tr(
            "Connect to (user@host, host:port, or a host below). Keys and your ssh-agent only: no password is asked "
            "for or kept.")), [label for label, _ in choices], 0, True)
        if not ok or not text.strip():
            return False
        return self.connect_remote(dict(choices).get(text) or text.strip(), pane)

    def connect_remote(self, target, pane=None, name=None, select=None, want=None):
        """Connect to TARGET (a remote.Target or its text) in the background; PANE (default: the left one) shows it once
        it is - as sandbox-ai's host NAME where it was chosen by name (SELECT: that entry of its chooser then) - unless
        another place was chosen in it meanwhile (WANT: the pane's count when this was asked for, kept through the
        question about an unknown host's keys; None: now)."""
        from . import remote
        if want is None:
            want = (pane or self.left).wanted
        try:
            target = target if isinstance(target, remote.Target) else remote.Target.parse(target)
        except files.Refused as exc:
            self.message.setText(printable(exc))
            return False
        ssh, known, config = self.ssh_program, self.known_hosts, self.ssh_config
        hosts = [known_target for _name, known_target in self.sandbox_targets()]
        if known is None and (name or any(host.text() == target.text() for host in hosts)):
            # (a host of sandbox-ai's: also its own known_hosts, where a changed key is trusted after a yes)
            from .remote_chooser import known_files
            known = known_files(self.sai)
        self.message.setText(tr("Connecting to {host}…", host=printable(target.text())))

        def connect():
            root = remote.RemoteRoot(target, "/", ssh=ssh, known_hosts=known, config=config)
            # (where ssh really connects it and sandbox-ai's hosts to - an alias's HostName and Port: sandbox_host)
            root.endpoint = remote.endpoint_of(target, config, ssh)
            root.sandbox_endpoints = {found for found in (remote.endpoint_of(host, config, ssh) for host in hosts)
                                      if found is not None}
            return root
        # (no time limit as a whole: each step has its own - ssh's ConnectTimeout, REQUEST_TIMEOUT a request, 10 s for
        # each `ssh -G`; 120 s for all of them said "No answer" to a connection that was still being made, which nobody
        # took once it was: its ssh ran on unused)
        background(connect, owner=self, work=False,
                   done=lambda root, error: self.connected(target, root, error, pane, name, select, want))
        return True

    def connected(self, target, root, error, pane=None, name=None, select=None, want=None):
        from . import remote
        if isinstance(error, remote.HostKeyUnknown):
            background(self.scan_keys, target, self.known_hosts, self.ssh_config, owner=self, timeout=60, work=False,
                       done=lambda found, problem: self.trust_host(target, found, problem, pane, name, select, want))
            return False
        problem = "key-refused" if isinstance(error, remote.AuthenticationNeeded) else \
            "host-key-changed" if isinstance(error, remote.HostKeyChanged) else None
        if problem and self.offer_ssh_fix(target, name, problem,
                                          lambda: self.connect_remote(target, pane, name, select, want)):
            self.message.setText(printable(error))
            return False
        if isinstance(error, remote.AuthenticationNeeded):
            self.message.setText(printable(error))
            # (an SSH target that is no host of sandbox-ai's: ssh in a terminal tab of the app asks the passphrase,
            # and once it ends the connection is made again by itself - audit r3 A8: "… then connect again with
            # SSH…", a terminal window outside the app)
            if confirm(self, tr("Unlock your key?"), tr(
                    "{error}\n\nOpen a terminal with ssh to {host} for the key's passphrase? Once it ends, the "
                    "connection is made again.", error=printable(error), host=printable(target.text())),
                    tr("Open a terminal")):
                self.open_terminal(remote.ssh_command(target, self.known_hosts), target.text(),
                                   ended=lambda _status=0: widgets._alive(self) and self.connect_remote(
                                       target, pane, name, select, want))
            return False
        if error is not None:
            self.message.setText(printable(error))
            if isinstance(error, remote.HostKeyChanged):
                warn(self, tr("Host key changed"), printable(error))
            elif self.message.fix_entry() is None:
                # (a host that does not answer: the same connection once more from the line - audit r6 F9)
                self.message.offer(tr("Try again"), lambda: self.connect_remote(target, pane, name, select))
            return False
        old = self.remotes.get(root.key)
        # Whether its files count as an agent's (RemoteRoot.agents): by default for one of sandbox-ai's hosts - its
        # sandboxes' agents may have written any file there (copied to this machine, a program kept its executable bit
        # and an .envrc went unnamed); the human's choice for the connection before stays with one made again.
        root.agents = bool(old.agents) if old is not None and old is not root else self.sandbox_host(root)
        if old is not None and old is not root:
            background(old.close, owner=self, timeout=30, done=lambda *_: None)  # (ssh's end is waited for)
            # What is still open on the old connection goes on through the new one (the same system and folder): an
            # editor could save nothing any more, and what was typed in it was lost.
            for window in [*self.editors, *self.dialogs]:
                if getattr(window, "root", None) is old:
                    window.root = root
                    for view in (getattr(window, "preview", None), getattr(window, "markdown", None)):
                        source = getattr(view, "source", None)
                        if source is not None and getattr(source, "root", None) is old:
                            source.root = root
            for clip in (self.clipboard, self.drag):
                if clip is not None and clip.root is old:
                    clip.root = root
            for window in self.searches.values():  # (a search window of that system: its results are acted on through it)
                if isValid(window) and window.root is old:
                    window.root = root
            for each in self.all_panes():  # (a pane that shows it: the same folder, through the new one)
                if each.root is old:
                    each.root = root
        self.remotes[root.key] = root
        if name:
            self.host_keys[name] = root.key
        self.message.setText(tr("Connected to {host}.", host=printable(root.label)))
        pane = pane or self.left
        for other in self.all_panes():
            if other is not pane:
                other.show_places()  # (offered there too; what it shows stays)
        if want is not None and want != pane.wanted:
            pane.show_places()  # (another place was chosen here meanwhile: the connection is offered, not shown)
            return True
        pane.refresh_roots(select=select or (HOST_PREFIX + name if name else root.key), hosts=False)
        return True

    @staticmethod
    def scan_keys(target, known, config):
        """(known_hosts lines, their fingerprints, the known_hosts file they go to) of TARGET - in a thread (background):
        the file too, which `ssh -G` names (it ran on the GUI thread, after the yes, and held up the window)."""
        from . import remote
        lines = remote.scan_host(target)
        return lines, remote.fingerprints(lines), known or remote.known_hosts_file(target, config)

    def trust_host(self, target, found, problem, pane=None, name=None, select=None, want=None):
        """The host's keys, shown; added to known_hosts (FOUND: (lines, fingerprints, the known_hosts file), read in a
        thread) and connected again only after a yes (for PANE, as NAME: connect_remote). One question at a time: the
        keys of another host that come while one is open wait for it (asked one after the other, never stacked over
        each other), and those of the same host are not asked again after its answer - a yes connects them as well."""
        from . import remote
        if problem is not None:
            self.message.setText(printable(problem))
            return False
        if self.trusting is not None:
            self.trust_waiting.append((target, found, problem, pane, name, select, want))
            return False
        lines, prints, known = found
        self.trusting = target
        try:
            trusted = confirm(self, tr("Trust this host?"), tr(
                "{host} is not among your known hosts. It shows these keys:\n\n{keys}\n\nCompare them with what "
                "whoever runs it tells you (ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub there). Trust them and "
                "connect?", host=printable(target.text()), keys="\n".join(printable(k) for k in prints)),
                tr("Trust and connect"))
            added = None
            if trusted:
                try:
                    remote.add_known_host(lines, known, target)
                except (OSError, ValueError) as exc:
                    added = exc
        finally:
            self.trusting = None
            waiting, self.trust_waiting = self.trust_waiting, []
        if not trusted:
            self.message.setText(tr("Not connected: {host}'s keys were not trusted.", host=printable(target.text())))
        elif added is not None:
            self.message.setText(printable(added))
        done = trusted and added is None and self.connect_remote(target, pane, name, select, want)
        for later in waiting:
            if later[0].text() == target.text():  # (the same host: its answer stands for it - and its connection, for
                if done and later[3] is not pane:  # the same pane; another pane gets its own)
                    self.connect_remote(later[0], *later[3:6], want=later[6])
            else:
                self.trust_host(*later)
        return bool(done)

    def close_connections(self):
        """Every remote system's connection of this page ends (its ssh, in the background: its end is waited for) -
        the page goes (an operator window's Files pane), nothing of it is used any more."""
        roots, self.remotes = list(self.remotes.values()), {}
        for root in roots:
            background(root.close, timeout=30, done=lambda *_: None,
                       what=f"closing the connection to {printable(getattr(root, 'key', '?'))}")
        return len(roots)

    def offer_ssh_fix(self, target, name, problem, again):
        """For a host of sandbox-ai's (NAME, or TARGET is where one is reached): the fix of its SSH failure PROBLEM
        asked right here (ssh_offer: the key's passphrase asked hidden or the key set up there; a changed host key
        with both fingerprints, trusted only on a yes), then AGAIN (the connection). False: no such host, or fixed
        just now and failing again - said as before."""
        from . import ssh_offer
        if not callable(getattr(self.sai, "host_key_review", None)):
            return False
        try:
            name = name or ssh_offer.named(self.sai, target.text())
        except Exception as _exc:  # noqa: BLE001 - the hosts are not read: said as before
            applog.swallowed("files", "offer_ssh_fix: the hosts are not read", _exc)
            return False
        if not name or name == "local" or ssh_offer.fixed_recently(name, problem):
            return False
        applog.log("INFO", "files", f"{printable(name)}: {problem}: its fix is offered")
        QTimer.singleShot(0, lambda: ssh_offer.offer(self, self.sai, name, problem, again))
        return True

    def open_terminal(self, argv, title, ended=None):
        """ARGV (ssh, interactive) in a terminal tab of the app, ENDED(status) once it ends; without the app's window
        a terminal window of its own; without any terminal, the command to run."""
        import shlex
        from PySide6.QtCore import QProcess
        from . import update_offer
        # (the main window's tabs also for a Files page of another window - the Operator window's: before, its ssh
        # went to a terminal emulator, and without one ended in "Run this in a terminal: ..." - dead-end round R17)
        in_tab = getattr(update_offer.window_of(self), "in_terminal", None)
        if callable(in_tab) and in_tab(argv, f"ssh {title}", ended=ended):
            return True
        command = getattr(self.sai, "in_terminal", lambda *_a, **_k: None)(argv, f"ssh {title}")
        if not command or not QProcess.startDetached(command[0], command[1:]):
            self.message.setText(tr("Run this in a terminal: {command}", command=printable(shlex.join(argv))))
            return False
        return True

    def read_sandbox_paths(self, then=None):
        """backend.sandbox_paths in the background (it reads sandbox-ai's registry, which may ask Podman); THEN() once
        it is read (or could not be)."""
        self.read_browser_targets()
        reader = getattr(self.sai, "sandbox_paths", None)
        if reader is None:
            if then is not None:
                then()
            return

        def read(found, error):
            if error is None:
                self.sandbox_paths, self.sandbox_paths_at = dict(found or {}), time.monotonic()
            if then is not None:
                then()
        background(reader, owner=self, timeout=60, work=False, done=read)

    def read_browser_targets(self):
        """backend.browser_targets in the background (it reads sandbox-ai's registry): the running sessions whose
        browser a file may open in (session_browser_options reads what was last read)."""
        reader = getattr(self.sai, "browser_targets", None)
        if reader is None or self.browser_reading:
            return
        self.browser_reading = True

        def read(found, error):
            self.browser_reading = False
            if error is None and isinstance(found, list):
                self.browser_targets, self.browser_targets_at = found, time.monotonic()
        background(reader, owner=self, timeout=60, work=False, done=read)

    def sandbox_base(self, path, pane=None):
        """(host folder, its path in the sandbox) of the innermost folder of a running sandbox or session that holds
        PATH (absolute, without links), or None. PANE: the pane that shows it - one of a host of sandbox-ai hosts: that
        host's running starts (backend.host_sandbox_paths); another remote system's file is in no sandbox."""
        if path.startswith("ssh://"):
            return None
        if pane is not None and pane.remote():
            host = self.own_host(pane)
            known = self.sai.host_sandbox_paths(host) if host and hasattr(self.sai, "host_sandbox_paths") else {}
            found = [(folder, inside) for folder, (inside, _start) in known.items() if below(path, folder)]
            return max(found, key=lambda pair: len(pair[0])) if found else None
        # (folded as the file system compares names: on macOS /users/me/ws is the folder /Users/me/ws)
        found = [(host, inside) for host, inside in self.sandbox_paths.items() if below(path, host, folded=True)]
        return max(found, key=lambda pair: len(pair[0])) if found else None

    def path_forms(self, pane, path):
        """{"absolute", "relative", "sandbox" (or None)} of PATH (absolute) in PANE: relative to the folder of the
        sandbox or session that holds it (its workspace - the agent's /work - or its HOME), in a sandbox's pane to
        the pane's folder, else to the folder shown; in the sandbox: the path the agent sees."""
        base = self.sandbox_base(path, pane)
        if pane.remote() and base is None:
            relative = os.path.relpath(path, pane.path_text())
        elif base is not None:
            relative = relative_to(path, base[0])
        elif pane.mode() == "sandbox" and pane.root is not None:
            relative = os.path.relpath(path, pane.root.path)
        else:
            relative = os.path.relpath(path, pane.path_text())
        inside = None
        if base is not None:
            inside = base[1] if relative == "." else posixpath.join(base[1], relative)
        return {"absolute": path, "relative": relative, "sandbox": inside}

    def copy_path(self, pane, entries=None, form="absolute", quoted=False):
        """The paths of ENTRIES (none: of the folder shown) as text on the clipboard, one a line: FORM "absolute",
        "relative" (Ctrl+Shift+C) or "sandbox" (as the agent sees it, path_forms); QUOTED: each quoted for the shell.
        Control characters in a name are shown escaped (a pasted path never carries a line break or an escape
        sequence into a terminal)."""
        if pane.root is None:  # (no folder shown: Ctrl+Shift+C failed - "no path specified"; the menu greys it out)
            self.message.setText(tr("Choose a folder first."))
            return None
        entries = pane.chosen() if entries is None else entries
        paths = [pane.path_of_entry(entry) for entry in entries] or [pane.path_text()]
        if form == "sandbox" and not pane.remote() and self.sandbox_paths_at is not None and \
                time.monotonic() - self.sandbox_paths_at > SANDBOX_PATHS_FRESH:
            # The sandboxes read at the last Refresh may have stopped since (their folder's path in the sandbox is no
            # path any more): read again - in the background - and copy once they are known.
            self.read_sandbox_paths(then=lambda: self.copy_path_text(pane, paths, form, quoted))
            return None
        return self.copy_path_text(pane, paths, form, quoted)

    def copy_path_text(self, pane, paths, form, quoted):
        """The text of PATHS in FORM to the clipboard (copy_path)."""
        chosen = [self.path_forms(pane, path)[form] for path in paths]
        if any(path is None for path in chosen):
            self.message.setText(tr("Not in a running sandbox or session: there is no path in the sandbox for it."))
            return None
        text = "\n".join(shell_quoted(path) for path in chosen) if quoted else \
            "\n".join(printable(path) for path in chosen)
        from .widgets import copy_to_clipboard, not_copied
        if not copy_to_clipboard(text):
            self.message.setText(not_copied())
            return None
        self.message.setText(tr("Copied to the clipboard: {paths}", paths=text if len(paths) == 1 else
                                tr("{count} paths", count=len(paths))))
        return text
