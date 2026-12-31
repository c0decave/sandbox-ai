"""The Files page: a two-pane file manager. Left: the workspace or HOME of a sandbox or session (or another
folder); right: this machine, starting at HOME. Files go back and forth between the panes (copy, move) and
are deleted, renamed, given new folders, permissions and owners in either.

Either pane can list somewhere else (Pane.mode: "sandbox", "host" - this machine, the human's own - or "remote"): its
chooser offers, after the left pane's sandbox folders, This machine (LOCAL: the page's one Root("/"), the folder shown
last there), sandbox-ai's hosts by name (HOST_PREFIX + name: connected when chosen - FilesPage.connect_host, the
connection of the same target reused, else connect_remote with its question about an unknown key; the pane stays where
it was until it is connected) and the remote systems connected with SSH… (beside both choosers; the same choices under
"Show in this pane" of the context menu). The left chooser also lists the folders of the sandboxes on each of
sandbox-ai's hosts (HOST_FOLDER: read with one call per host in a thread, FilesPage.read_host_folders - a host that does
not answer in time is marked, never waited for), opened over that host's connection in that folder; a heading divides
each section (this machine's sandboxes, the hosts, each host's sandboxes, the remote systems) once there is more than
this machine, and "Sandboxes from:" (FilesPage.host_box) offers one host's alone - the Sessions page's host, followed
as the other pages follow it (ui.FOLLOWERS); the hosts file is followed too (follow_hosts). Both panes may show
remote systems at once - one connection shared when they
show the same - so copies and moves go every way through the same transfer_items: this machine -> host, host -> this
machine, host -> host (remote.relay: fetched into a staging folder of this machine, then sent on; the progress says
"through this machine"); a move within one connection is a rename there. Into one of sandbox-ai's hosts from anywhere
else only after a question that names what goes there (sandboxes run there; their agents may read it).

Everything goes through files.py: relative to open directory descriptors, never through a symbolic link (one
in the middle of a path or as the entry itself), never above the root, within budgets, cancellable, and a copy
cut short leaves nothing behind. Below a sandbox's folder - and in a folder of the right pane that lies in one, by its
path or as that folder itself reached under another path (a bind mount of it: holding_folder) - an agent may have
written everything, so what is copied out of it is never executable, files that tools run are
named, links are not followed even to open a folder, and no set-ID or sticky bit is set. A sandbox's folder that is an
entry of a host folder, or lies inside the folder copied, is copied the same way where it goes out (files.copy_entry's
agents), and never handed to other programs by a drag or the clipboard - nor is a host folder that holds one however deep,
under any name (holds_agents: also one moved there, or mounted there). A sandbox's folder moved or renamed on this
machine stays the agent's, also when the app is started again (its device and inode are kept in the app's state, those
not seen for KEPT_DAYS dropped: FilesPage.keep_identities). The sandboxes'
folders' real paths and identities are read in threads (with the list of folders, every listing and in the jobs), a
folder chosen is opened in one: a folder on a file system that hangs holds up no window - nor does trying again leave
one more thread waiting for good each time: a look, listing or hand-over of the same thing still on its way is waited
for, not started again, and only so many of each wait at once (LIST_STUCK, EXPORT_STUCK, LOCAL_STUCK). Replacing and
deleting ask first. Copies, moves, deletes and owner changes run in a thread with progress and Cancel.

Every folder of both panes begins with "." and "..", whatever the list is sorted by. "." is the folder shown: a double
click or Enter lists it again, a drop on it or a paste from its context menu goes into it, Properties shows the folder
itself. ".." is the folder above (double click, Enter or Backspace); at the top of a pane (a sandbox's folder, or "/")
it is greyed out and its tooltip says why - nothing above the top is ever shown. Neither can be selected (FileRows), so
no copy, move, delete, rename or drag ever takes one, and Ctrl+A selects every entry but them. Both panes list folders
first, then by name as the locale collates names (name_order: letter case ignored, "é" beside "e", NFC and NFD alike) -
and so does a click on Name, either way (folders first in both directions); a sort chosen stays when the folder is
listed again.

Recent (the arrow at the end of each path bar, Alt+Down in it) lists the folders the pane showed lately (the latest
first, each once, at most RECENT): this machine's as paths, elsewhere with the place they are in (a host's as
NAME:/path - choosing one connects again); the right pane's (this machine's and the hosts' by name) are kept in the
app's state across restarts, the others only while their place is in the chooser. Choosing one goes there through the
path bar's own checks (go_path). Below each list, the free space of the folder's file system (Root.free_space:
os.fstatvfs of the open folder), read with every listing - so after a change of folder and after every copy, move or
delete; a remote folder whose SFTP server does not tell (no statvfs@openssh.com) says it is not known.

A file opens in the app's own editor (file_editor.py: text, or a hex editor for other bytes; a Markdown file
rendered, markdown_view.py) with a double click or Enter; it is read and written through the pane's Root like
everything else and never run. The context menu (a right click) and the keys offer Open, View, Edit, the hex editor,
View as Markdown, Copy, Cut, Paste (an internal clipboard of the items, their
paths as text on the system clipboard too), copy or move to the other pane, Rename, Delete, New folder, New file (an
empty file, Root.make_file, then opened in the editor), Copy path, Copy relative path (Ctrl+Shift+C) and Copy path in
the sandbox (path_forms: relative to the folder of the running sandbox or session that holds it, and as its agent
sees it - backend.sandbox_paths, /work, /workspaces/NAME, /root; one path a line, also quoted for the shell) and
Properties (file_properties.py).

SSH… shows a remote system in its pane (remote.RemoteRoot, a Root like the others: the same code path for
listing, copies both ways, the editor and Properties): connect_remote in the background, an unknown host's keys trusted
only after a yes (trust_host), a locked key with a terminal offered; its root is the remote "/", the pane starts in the
remote HOME, its links are named and never followed, its owners shown as numbers. The files of one of sandbox-ai's
hosts (`sandbox-ai hosts`: sandboxes run there, and their agents may have written any file) count as an agent's
(RemoteRoot.agents): copied or moved to this machine they are never executable and files that tools run are named, and
no set-ID or sticky bit is set there. The box "An agent's files" below the list is that choice, for the connection: on
by default for sandbox-ai's hosts, off for any other system; turned off only after a question, kept when SSH… connects
again.

Drag and drop: between the panes and onto a folder of the same pane a drop copies, with Shift it moves - through the
same copy and move as F5 and F6 (asking before anything is replaced), whatever each pane shows (this machine, a
sandbox's folder, a remote system, a sandbox's folder on a host: two remote systems through this machine). Onto a
pane's path bar a drop goes into the folder shown; onto its chooser a menu asks where - its places and recent folders
(chooser_drop) -, the pane goes there and the drop follows once that folder is listed (Pane.pending_drop). Files dropped
onto an editor open each in an editor of its own (editor_drop). Where a drop cannot go it is not taken (the "no"
cursor) and the status line says why (DropPlan.refused); a drag that ends without a drop (Esc) says that nothing was
copied or moved. Files dropped from other programs (local files
only) are copied in - into an agent's folder, or to a remote system that is one of sandbox-ai's hosts, only after a
question that names them; a path that goes through a symbolic link in a sandbox's folder is refused, as in the path bar.
Dragged out to other programs go the host pane's files and folders - a remote system's not at all (they would have to be
fetched as the drag begins, holding up the window: they are copied to this machine first, as the status line says
while they are dragged - drag_out_note); from a sandbox's folder only plain files that are
not executable (a program dropped on would get folders with hooks or executables as they are, executable bits and all),
and those as copies made when they are dragged or copied, in a folder of the app's own (handed_out_folder: by their
path in the agent's folder, the agent could turn one into a link to a file of the human's before the other program
read it). No set-ID or sticky bit is set on a sandbox's folder itself either, also where a host folder lists it.

Keys (in a list): Tab the other pane, Enter open, Backspace up, F3 view, F4 edit (on a folder, or a link to one, both
say it is a folder: Enter opens it), Shift+F4 new file (empty, then edited), F5 copy, F6 move, F7 new folder, F8 or
Delete delete (macOS: Cmd+Backspace too, as in the Finder), F2 rename, Ctrl+C copy, Ctrl+X cut, Ctrl+V paste, Alt+Enter
properties, Ctrl+A select all, Ctrl+Shift+C copy relative paths, Ctrl+R refresh, the menu key (or Shift+F10) the
context menu. Ctrl+Shift+F (anywhere in the page; the magnifying glass beside each pane's Refresh; Search below this
folder in the context menu) searches below the folder a pane shows (file_search_view.py, file_search.py): names with
wildcards, optionally the content, in the background, never through a link, every limit said. On macOS Ctrl is the Cmd key (Qt's naming); the texts name each key as the system writes it (key_text).
"""
from __future__ import annotations

import fnmatch
import grp
import json
import os
import posixpath
import pwd
import secrets
import shlex
import stat
import sys
import threading
import time
import unicodedata

from PySide6.QtCore import QEvent, QItemSelection, QItemSelectionModel, QMimeData, QPoint, QTimer, QUrl, Qt
from PySide6.QtGui import (
    QColor, QCursor, QDesktopServices, QDrag, QGuiApplication, QKeySequence, QPainter, QPalette, QPen, QPixmap,
    QShortcut,
)
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout,
    QInputDialog, QLabel, QLineEdit, QMenu, QPushButton, QSplitter, QStyle, QToolButton, QVBoxLayout, QWidget,
)

from shiboken6 import isValid

from . import applog
from . import l10n
from . import said_fix
from . import files, pane_tree, state as app_state, widgets
from .file_editor import key_text
from . import files_denied
from .files_denied import FilesPageDeniedMixin, Where
from .files import printable
from .host_choice import follow_hosts, follow_note, on_host, valid_host
from .i18n import N_, language, tr
from .state import choose_files, choose_folder
from .widgets import (
    ModelTable, RowModel, Task, ask_first, background, button, choose, confirm, exec_dropped, explanation, fill, find_row,
    flow, inform, nav_button, plain_label, repaint_glyphs, row_key, safe_tooltip, select_keys, selected_rows, set_enabled, table, warn,
    inset_close_tabs, set_tab_button, shown_as_text, ROW_FLAGS,
)

from .part_loader import run_part


# -- the rest of this module is in parts (FILES_PAGE_PARTS, beside it) --
# files_page.py was one file of 5355 lines; since 0.2.83 its code is in files_page_NN_*.py. Each part runs in
# THIS module's namespace, in order, as if its text stood here: every name is still files_page.NAME, and a test's
# monkeypatch.setattr(files_page, "NAME", ...) reaches the code that moved (a module of its own would read its own globals).

FILES_PAGE_PARTS = (
    "files_page_01_helpers.py",
    "files_page_02_pane.py",
    "files_page_03_frame.py",
    "files_page_04_transfers.py",
    "files_page_05_menus.py",
    "files_page_06_panes.py",
)

for _part in FILES_PAGE_PARTS:
    run_part(globals(), _part)


class FilesPage(FilesPageFrameMixin, FilesPageTransfersMixin, FilesPageMenusMixin, FilesPagePanesMixin,
                FilesPageDeniedMixin, QWidget):
    """Two panes: a sandbox's folder and this machine (see the module's docstring). The attributes of the old
    one-pane page (roots, table, relative, entries, go, up, list, open_row, chosen, download, upload, replace)
    stand for the sandbox pane."""
