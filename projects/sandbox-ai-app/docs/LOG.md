# The log

Part of the [sandbox-ai-app README](../README.md). `app.log`, debug mode, the log window, the bug report.

The app writes `~/.local/state/sandbox-ai/app.log` however it is started (from the desktop menu, at login, from
a terminal; rotated at 5 MiB, `app.log.1` … `app.log.3` kept, mode 0600); started from a terminal it runs in the
background and its output goes there too, `--foreground` keeps it on the terminal. If the process itself
crashes (a segfault in Qt), Python's faulthandler writes the stack of every thread into the log. *Debug mode*
(*Settings > Window*, `--debug` or `SANDBOX_AI_APP_DEBUG=1`) also logs every page switch, theme change,
background call and sandbox-ai command with its time and outcome, and Qt's debug messages; *Help > Show the log*
shows the end of the log. Every entry the app writes starts with a line that says when, what and where:

```
2026-11-06T16:49:22.522+01:00 ERROR [images_page.ImagesPage.edited] pid 3568531, thread MainThread, app 0.1.11,
  pyside 6.11.3, qt 6.11.3, python 3.13.5, sandbox-ai 0.1.50 at images_page.py:798 (delivered by MainWindow / ImagesPage / CodeEditor)
  AttributeError: 'ImagesPage' object has no attribute 'check_timer'
  | Traceback (most recent call last): ...
```

The component is the innermost frame of the app's own code; "delivered by" is the window, page and widget
that had the focus. Qt's warnings get the same header (`WARNING [qt.qpa.xcb qxcbwindow.cpp:42]`), the
first line of a start names the platform and the QtWebEngine flags. Lines of native libraries
(Chromium, Mesa) reach the log as they print them.

What a user did and how it ended can be followed there without debug mode: what each Start was asked (agent, host,
session, options with secrets masked), what it waits for or why it was refused, the prerequisites found and made,
every `sandbox-ai` command the app runs (its command line, time, exit status and the end of its error output; a
failure once per change), every message and question with its answer, the pages' actions (Sessions,
the Board, MCP and LLM servers, approvals, terminal tabs, the file editor) and state changes once per change. A
repeated entry is counted, not written again; tokens, keys, passwords and `NAME=VALUE` of a credential are masked.
The **log window** at the bottom of every page (folded at first; *Own window* or Ctrl+Shift+L opens it in a window
of its own, usable while a dialog is open) shows the entries from a level and of one area (the Board, commands,
terminals, approvals, a page). *Copy for a bug report* there puts the versions, the system and the last 400 lines
of `app.log` and of sandbox-ai's `launcher.log` on the clipboard, every secret masked and the home folder written
as `~` - paste that into a report.
