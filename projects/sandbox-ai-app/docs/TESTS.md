# Tests and CI

Part of the [sandbox-ai-app README](../README.md). The test command, what each file covers, CI.

```bash
SANDBOX_AI_HOME=/path/to/sandbox-ai QT_QPA_PLATFORM=offscreen python -m pytest
```

- `tests/test_backend.py`, `tests/test_files.py`, `tests/test_vendor_xterm.py` and `tests/test_i18n.py`
  need no display; `test_files.py` tries symlink escapes, `..`, FIFOs, size limits and races (a folder
  swapped for a link or moved out of the root during a walk, a file swapped for a link before its copy).
- `tests/test_pty.py` drives real pseudo-terminals (output, input, size, SIGWINCH, hang-up, kill).
- `tests/test_state.py` covers what is kept: the file (round trip, 0600, atomic, debounced, damaged or partial),
  each kind of value through a restart (a second window in the same test), the board draft with Undo and Discard,
  and that secrets typed into password fields, agent arguments or the board never reach a file.
- `tests/test_tabs.py` covers the tabs (opening, switching with the pages following, a board per project,
  closing with unapplied changes, order and persistence, a session that starts opening a tab, the context and *+*
  menus), the window's menus and header buttons (quit through the usual questions and shutdown, maximize and full
  screen toggles, the theme menu, tray, zoom, about, README) and the panels (per page, floating, closed, kept).
- `tests/test_chrome_space.py` covers the window's chrome (the header row, tab strip, panel title bar and status bar as low as their buttons, the page area's height at 640x480 and 1240x840 in four languages and four themes, no project drop-down, the film button in the emergency stop's row and shown only where the video can be played or downloaded, the probe of the release); `tests/test_video_clicks.py` that every click on a film leads somewhere visible.
- `tests/test_projects.py` covers the navigation (sections, shortcuts, a glyph per page), the project tabs and what
  follows it, and every kind of sandbox-ai instance (fake registry entries, sessions, MCP state and harmless sleeper
  processes that look like launchers); `tests/test_kits_page.py` the Kits & plugins page and the Board's kits node
  against a fake inventory, and end to end against the checkout's `sandbox-ai kits` when it has it.
- `tests/test_presets.py` builds every preset (no errors but its placeholders, a layout without overlaps, the
  project file and layout round trip) and fills it in with VPN profiles and LLM servers registered in a private
  configuration until the launcher's dry run accepts it; own presets are saved, exported and imported, and files
  with secrets or unknown options refused. `tests/test_preset_gallery.py` drives the gallery (cards, search, keys,
  the placeholder form, own presets), the Board page and the wizard with the same library.
- `tests/test_start_merge_model.py` (no Qt), `tests/test_start_merge_page.py` and `tests/test_start_merge_tours.py`
  cover the Board page's two views of one start: argv -> board -> argv for every option of the launcher's parser and
  every built-in preset (what no part owns on *Other options*), a start put onto a board that keeps its parts'
  places, a command line read whole or not at all; through the real window: the one navigation entry and the
  switch, a change in either view shown in the other, a line that cannot be read, Undo across both views, the view
  kept, old entry points, the same command started from either view; and every tour step on the page pointing at a
  control that is visible in its view.
- `tests/test_ui.py` builds every page offscreen against a fake run registry, log directory and session;
  answers go through the real `sandbox-ai approvals` command, secrets through `sandbox-ai secrets`
  with the file store.
- `tests/test_terminal.py` runs the terminal page in QtWebEngine with a small stand-in for xterm.js
  (and checks that the page reaches nothing remote); with xterm.js vendored, an end-to-end test runs the
  real one. QtWebEngine in containers and CI needs `QTWEBENGINE_CHROMIUM_FLAGS="--no-sandbox --disable-gpu"`
  (`tests/conftest.py` sets it for the tests only).

## Flicker under a real window manager

The offscreen tests (`tests/test_flicker*.py`, `tests/test_dialog_wm_fight.py`) use a stand-in for the window manager. A
tiling window manager (spectrwm, i3, dwm) does more: it tiles every window that is not a dialog at each map and unmap,
centres every dialog it floats on the screen again at each size the app gives it, keeps to the minimum size a window
tells it (WM_NORMAL_HINTS) and does not make the window smaller again. `scripts/flicker_wm.sh` measures the app under
a real one, on xcb:

    scripts/flicker_wm.sh                      # Xvfb + spectrwm (the binary and libraries from your system), headless
    WM_ON_DISPLAY=1 scripts/flicker_wm.sh      # your own desktop and its window manager (the windows appear on it)
    NEIGHBOUR=1 WHICH=start scripts/flicker_wm.sh   # the app's start only, with a second tiled window beside it

- The *start*: the real app (`python -m sandbox_ai_app`, a home of its own) for 16 s, watched from outside by
  `scripts/xwatch.py` (python-xlib: every window made, mapped, unmapped, moved, resized, every change of its size hints).
  A window shown for a moment only (a widget shown before it had a parent), a window whose size hints change again and
  again, or that is configured again and again, is printed as `FLICKER`.
- The *tests* (`tests/test_flicker_wm.py`, `test_flicker_wm_special.py`, `test_flicker_wm_tiled.py`, run only with
  `SANDBOX_AI_APP_REAL_WM=1`): per top-level window how often it got Resize, Move, Show, Hide, WindowStateChange,
  PlatformSurface and WinIdChange while it opened and while it was idle (`IDLE_MS`, 3 s), one JSON line each in `OUT`
  (`flicker_wm.jsonl`; the geometry events in order are in it). Counters above 0 when idle fail; so do more than a
  few resizes and moves at once. Covered: the main window and every page, every dialog of `tests/test_dialog_sizes.py`
  (opened modally as the app runs it, idle, its drop-downs, ticks and tabs changed), the Operator window, the
  Questions window, the video player, the file editor, the log window, notes, and several windows tiled side by side.
  `ONLY=name` restricts the windows.
- `scripts/wm_answers.py` records what your window manager does with a dialog (shown, resized, moved, given a minimum
  size) and with two plain windows; `tests/recorded/spectrwm_3_4_1.json` is spectrwm 3.4.1's, and the stand-in of
  `tests/test_flicker_wm_place.py` imitates it (and the test keeps it to the recording).
- `tests/test_flicker_toplevel.py` (offscreen) catches what the start showed: a widget shown before it has a parent is
  a window of its own for a moment, and a tiling window manager tiles it over the whole screen.
- `tests/test_flicker_min.py` (offscreen): the main window's least size is one (640 x 480, docs/WINDOW.md), told once -
  through every page, the navigation's two forms, three languages, the lazy start and the tour; the layout's own least
  size does not pass it in four languages and three looks; below 840 px the navigation is the icon strip.
  `test_flicker_editor.py`: the file editor's least size does not change while the file loads, in any view, or while
  the cursor moves. `test_flicker_audit.py`: what the code audit found (`show_page` asks the window manager for
  nothing when the window is in front; a status line coloured at every poll is styled once).
- `tests/test_no_flash.py` also holds the audit's static rules: a style sheet is set through `widgets.set_sheet` (or under
  a comparison, or where the widget is made); a timer callback that moves, sizes, restyles, reparents or raises
  something is one that was looked at (a list with the reason for each); a window sets its least size in `__init__`.

Not measured: the terminal tabs' web view (QtWebEngine draws in its own process: the stack of the app's windows is what
is seen, its content is not).

CI (`.github/workflows/ci.yml`, ubuntu-24.04) checks out sandbox-ai (its default branch, or the ref given
as the `sandbox_ai_ref` input or the `SANDBOX_AI_REF` repository variable), installs PySide6 and the system
libraries Qt needs, vendors xterm.js and runs all tests offscreen with `SANDBOX_AI_APP_REQUIRE_QT=1`: a test
skipped for missing Qt, QtWebEngine or sandbox-ai fails instead (`tests/conftest.py`), and so does a skipped
terminal end-to-end test.
