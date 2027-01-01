# The window: projects, tabs, controls, panels, what is kept

Part of the [sandbox-ai-app README](../README.md). Contents: Projects, Tabs, window controls and panels (menu, Back/Forward, lists, navigation, Help and tours, drag and drop, keyboard, drafts, panels), What the app keeps.

## Projects

The tabs above the pages are the projects (there is no project drop-down any more: it took room the pages need).
The header row at the very top shows what is known of the current one - the state of its `.sandbox-ai.json` (none,
trusted, changed since trusted, not trusted), how many of its sandboxes run and ask, its folder - in one line, with
the buttons at its right: the app's browser, the film (only while the video about the page can be played or
downloaded), the emergency stop and the window's controls. *+* beside the tabs
lists the projects sandbox-ai and the app know, without reading inside them (hover one: where it is known from): the app's own recent list, the trusted
project configurations, the sessions, the running sandboxes, projects with answers remembered "always", and
folders of earlier runs (sandbox-ai's `exposed.json`) that have a log folder of their own; *Open folder…* and
*New project (wizard)…* add one. The project drives the pages that are per project: *Start* (one start per project,
shown as a Board or as Expert; its folder is the first workspace, its `.sandbox-ai.json` and
`.sandbox-ai.board.json` are the board's; *Review and trust…* when its file is not trusted), *Connections* and *Statistics* (its log folder), *File manager* (its folder), *Approvals* and
*Sessions* (its rows in bold and counted), *Kits & plugins* (the kits it uses). Each project keeps its own
board - changes not applied yet, the undo history, the zoom - while another project is shown; reading a project's
file again, a preset or the wizard on the same board ask before they drop such changes. The last project opens
again at the next start (`project` and `recent_projects` in the app's `settings.json`).

## Tabs, window controls and panels

### Tabs

Open projects, sessions and sandboxes are tabs across the top of the page area, like a browser's; the
current tab is the current project (a session's or sandbox's tab: its workspace). A session or sandbox tab shows its
state as a dot (running, paused, stopped), its agent and backend; its context menu attaches in the app, pauses,
resumes, stops (after asking) or shows it on *Sessions*. Tabs close with their button, a middle click or
Ctrl+W - the last tab of a project whose board has changes not applied asks first -, move by dragging, and cycle
with Ctrl+Tab and Ctrl+Shift+Tab. *+* lists the known projects, the sessions and sandboxes of the account that are
not open yet, *Open folder…* and *New project (wizard)…*. A session or sandbox that starts while the app runs opens
a tab of its own without taking the focus (setting *Open a tab for each session or sandbox that starts*, on by
default): one tab per start, for its agent - what belongs to the start (its MCP servers, helpers, the other members
of a team it leads) opens none, *Open terminal* on the Terminals page reaches it. One that ran and ended normally
closes its tab by itself a moment (3 s) later, without taking the focus; one whose run failed (its exit status not
0) keeps its tab, marked as failed, until it is closed. The tabs, their order and the current one
are kept for the next start (`tabs`, `tab_current`); a kept tab whose start has ended meanwhile is not restored.

### Window controls

For desktops whose window manager draws no controls: a menu bar - *File* (open a project
folder, new project, switch project, close tab, *Browser* with Ctrl+Shift+O, the emergency stop with Ctrl+Shift+X
that cuts every sandbox's network here and on your hosts, quit with Ctrl+Q), *View* (minimize, maximize or restore, full
screen with F11, hide to the system tray - greyed out with the reason where there is none -, the theme, the board's
zoom, the panels), *Go* (the pages with Ctrl+1 … Ctrl+9, *Back* and *Forward*, next and previous tab), *Settings* (*Settings…*, Ctrl+,:
every setting of the app in one dialog, the same as *All settings…* on the System page), *Install* (a checklist of
what starts need on this machine or a host - the agents' images, the MCP servers of the signed catalogs, the
toolchains, what each preset needs - with what is installed and each one's size (`~`: an estimate); below the list
what the ticked items download and take on disk beside the free room where they go, a warning where it does not fit;
*All*, *None* and *Install…*, which runs `sandbox-ai install ITEM... --progress json` there in the background - a bar
of the steps, what each says, *Cancel*, a summary; what is installed stays, a second run does the rest - and *In a
terminal…* in a terminal tab, where a question is asked (a pending server's build); a license is accepted only by the
question that names it; *Install everything…* opens it with everything ticked that `install --all` takes), *Help* (the videos about the
pages - downloaded once from the release of this version, or from the newest published one when this version's is not
published yet -, the versions of the app, sandbox-ai, PySide6, Qt and Python; this README) - and painted, theme-aware buttons in the header bar: minimize,
maximize/restore (its icon and tooltip follow the window), full screen, to the tray, quit. Quitting asks the usual
questions (running sandboxes, terminals, work in progress) and shuts down as closing does. On the Terminals page
Ctrl+W, Ctrl+Tab, Alt+Left, Alt+Right and Ctrl+Q go to the terminal (Quit there: Ctrl+Shift+Q; macOS: Cmd+Q). Every dialog, message box and extra window (the log
window, the browser, the video player) has an [x] at its top right and closes with Esc, asking first about changes
not saved.

### Back, Forward and the mouse's side buttons

The window keeps the pages shown in order (the Help page with the
section it showed, at most 50 steps): the mouse's back button, Alt+Left (Cmd+[ on macOS) or *Go > Back* goes to the
one before, the forward button, Alt+Right (Cmd+]) or *Go > Forward* on again; a page chosen meanwhile drops what was
ahead, as in a browser. The next side button of a mouse that has one (Qt's ExtraButton3) opens the Settings. The
buttons are taken where the input reaches the window (a filter on its own QWindow and on a floated panel's, never on
the whole application), before a list, a table, the board or a terminal's web view, which would keep them.

### Lists and tables

Ctrl+click adds a row, Shift+click takes a range, Ctrl+A all, wherever acting on several makes
sense: the Sandboxes tree (Stop, Pause, Resume, Delete), secrets, Git and publish logins, identities and VPN profiles
(Remove…), hosts (Remove…), kits (Delete kit…, your own), LLM servers (Remove…), image variants (Delete variant…),
teams (Stop…, Delete…), MCP servers (Stop), the remembered approvals (Forget…) and the files (as before). One question
names them all, then each is done in turn in the background and what failed is said together; the Delete key does
what Remove… does there; buttons for one row are greyed out, saying why, while several are selected. The logs
(Connections, Activity, the history of the answers, the Statistics tables) take several rows too, to copy them. Every list,
table and tree copies: Ctrl+C puts the selected rows on the clipboard as text (tabs between the columns, a line per
row, in the order shown; a single cell as it is), and its context menu has *Copy* and *Copy cell* beside the
commands of its page's buttons for the selected rows (a right click on a row not selected selects it; enabled as the
buttons are, a disabled one with the same reason as its tooltip). A line between
the column titles shows where a column is grabbed to make it wider or narrower.

### The window's least size

The main window has one least size, 640 x 480 px (`MAIN_MIN_WIDTH`, `MAIN_MIN_HEIGHT` in `ui_shell.py`), set once when it is
made and never changed: not by the page shown, not by its panels, not by the language of the navigation's titles. It used
to be what the layout needed (570 to 900 px wide, depending on the page), and the window system was told each change
(`WM_NORMAL_HINTS`). A tiling window manager (spectrwm, i3, dwm) keeps to that size, grows the window to it and never
makes it smaller again: in half of a 1366 px screen (about 690 px, beside a terminal) the window grew to 771 or 900 px
on a page with panels and overlapped its neighbour, and a start told it eight times.

What makes it work at 640 x 480:

- **Pages scroll below what they need.** Most pages are in a scroll area (`PageScroll`): a page wider or higher than the
  room scrolls instead of widening the window. The Board and the Terminals are no scroll areas; their parts wrap and fold
  (`test_layout.py` checks the Board at 1024 and 800 px).
- **The project bar and the tabs fit** in every language and theme (`tests/test_flicker_min.py` measures the layout's own
  least size at 640 x 480 for English, German, Finnish and Polish in the plain, win311 and fallout looks).
- **The navigation is the strip of icons below 840 px** (`NARROW_NAV_WIDTH`), whatever *Only icons* says: with its titles it
  needs 224 to 300 px, and with it the window needs up to 812 px in the widest language and theme. What you chose is kept
  (`nav_compact`) and shown again once the window is wider.
- **The stack of pages asks the layout for 200 x 120 only** (`PageStack.minimumSizeHint`), the same for every page.

Not covered: a panel opened by the human (the Board's properties, the log) on a window this small takes room from the
page; fold or float it, or make the window wider.

The same rule holds for the other windows: a window sets its least size where it is made (`__init__`) and a style sheet is set only
when it changes (`widgets.set_sheet`); `tests/test_no_flash.py` checks both statically, and that a timer callback that moves,
sizes, restyles or raises something is one that was looked at. The file editor's bottom bar wraps at its buttons, so its
least size is the same before and after the file is read.

### Navigation and tours

Each section of the navigation folds with a click on its title; *View > Navigation*
and the navigation's context menu fold or unfold all of them, and *Only icons* (Ctrl+Shift+B, the « button below
it) shrinks it to a strip of icons whose tooltips are the page titles. A page reached another way (Ctrl+1 …, a
tour, a link) unfolds its section. Both are kept for the next start (`nav_collapsed`, `nav_compact`). Besides the
guided tour through all pages, every page has a tour of its own: a few steps, each outlining the control it is
about (and bringing its tab to the front). Start it with F1 on the page, *Help > Tours > Area tours*, the navigation's
context menu, or *Learn this area* in the guided tour.

### Help, (?) and tours through a task

Every page, area and board part has a small round *?* (the one at the right
end of the tab row explains the page shown): it says what the thing is, what it is for, what happens when you use
it and the command-line option behind it, and *More in Help* opens the *Help* page (navigation, *System* section;
*Help > Help*, Shift+F1) at the matching section. The Help page explains every page and feature of the app and the
ideas behind sandbox-ai (sandbox, sessions, network, proxy, approvals, taint, canaries, presets, kits, rulesets,
MCP, devices, display, VPN and Tor, LLM servers, web interface, hosts, teams, memory watch, privacy check,
updates), searchable in both languages, in the app's language or switched to the other. *Help > Tours >
Tours through a task* (and the Help page) walk through whole tasks across pages - the first start, your own board
saved as your own preset, approvals and the network of a running sandbox, the preset gallery, the help itself -
outlining each control and ticking a step off when the window sees it done. Every Help section has one pattern:
one sentence of what it is for; a screenshot of its page made on demand from the window itself (`help_shots.py`: the
page shown for the moment with its panels, as the navigation shows it, never on screen; your theme, language, fonts
and version; nothing saved) with numbered callouts and arrows drawn with QPainter at the real controls - found by the
attribute the tours outline (`tours.control`: one definition for tours and Help) - and a legend whose *Show me* shows
the page and outlines the control; "How do I…" in short numbered steps, each command a block with *Copy*; then the
details folded (a line `## Heading` in a body starts a fold), the command line and related sections. A click on the
screenshot shows it at the page's own size. The text is set in Atkinson Hyperlegible Next (or the reading font),
1.2 times the app's size, lines 1.5 apart, at most about 78 characters a line in a centred column, with WCAG AA
contrast in every theme (`HelpStyle`). The texts live in `help_texts.py` (the (?)s), `help_pages.py` (each
section's first view), `help_content.py` (the details), `help_document.py` (the page's HTML) and `tours.py`.
`scripts/help_previews.py` renders every section from a made-up demo state (no real data) in a theme, language and
scale, for reviewing the look. The pages stay quiet: their intro lines, the hints below
forms and tables and the "how this works" paragraphs show only with *Settings > Appearance > Show explanations* (off
by default, applied at once; `widgets.explanation` in the code) - warnings, errors, status lines, empty lists and what
must be read to act safely always show.

### Drag and drop on the board

Drag a part from the parts panel onto the board: it lands where you drop it (a
dashed card in the theme's accent colour shows where; a part a board has once is greyed out while it is there).
Double-click or Enter still add a part. Connect by dragging from a part's right port onto another part - the parts
that can take the connection are framed, Esc cancels. Folders and files dropped from a file manager become a
workspace, a read-only or writable mount, or the folder of the workspace or mount they were dropped on (a menu
asks); a `.sandbox-ai.json` or a folder with one opens its project, and a preset file of the app is imported (and
the board built from it, if you choose). Every change is one step of Undo.

### The board with the keyboard alone

On the board the arrow keys choose the next part that way (the agent first),
Enter opens its properties with the keyboard in them (OK and Cancel bring it back to the board), Alt and an arrow
key move the chosen parts by one step of the grid, Ctrl+A chooses every part, and the menu key opens the part's
menu: Properties, Connect with and Disconnect from (what a drag from its port does), Cut, Copy, Paste, Remove. A
part added from the parts list (Enter) gets a free place in its column.

### Boards that are not applied yet

A board with changes that Apply has not written is kept in the app's state
with its steps of Undo and comes back at the next start (also after a crash): a project's, one made from a preset
or an import, and the board of no project folder - a new installation's first board, the board of another host's
folder. While a project's board is shown, the canvas menu's *Show the board without a project folder* brings that
one back; *Discard the changes not applied* drops a draft.

### Panels

The Board's parts and its inspector with the findings, and the open questions of *Approvals*, are
panels: they can be floated (a floating panel stays on every page - e.g. the open questions while you work on the
board), docked at another edge or stacked, closed and brought back from *View > Panels*; *Reset the panels*
restores the start. Where they are is kept (`QMainWindow.saveState` in the app's settings: `dock_state`,
`docks_closed`).

## What the app keeps

Everything set up in the window comes back at the next start, from `~/.config/sandbox-ai/app/state.json` (mode
0600, written atomically a moment after a change and when the app quits; `sandbox_ai_app/state.py`): the window's
size, place and state (maximized, full screen), the page shown and the folded sections of the navigation, the
panels, the splitters, every table's sort order and the column widths you dragged, the filters and check boxes
(Connections, Images, Sessions), the last log folders, the row selected on *Sessions*,
the folder each file dialog was left in, the open tabs with their order and the current one, and per project the
board's zoom and scroll position and its changes not applied yet: after a crash or a restart they come back on
the board with a notice, as one step that *Undo* takes back to the project's file, and *Discard* drops them. The
Board page keeps the view chosen last (Board or Expert; `start_view`), the host and the profile chosen; the start
itself is the project's board, in both views. Secrets never go into the file: password fields are not kept, and agent arguments lose
what may be a secret (the value after an option named like key, token, secret, password, auth, …, and anything
that looks like a token). A damaged file - `state.json` or `settings.json` - is kept aside as
`NAME.damaged-TIME`, the app starts with defaults and says so at the top of the window; a value of the wrong type
falls back to its default on its own.
