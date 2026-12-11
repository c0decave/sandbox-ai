#!/bin/bash
# Flicker measurement under a REAL window manager (a tiling one: spectrwm, i3, dwm...). See "Flicker under a real window
# manager" in the README. Two parts:
#
#   1. START: the real app (python -m sandbox_ai_app, a home of its own) for START seconds (default 16; 0 skips) with
#      scripts/xwatch.py watching the X server from outside: every window made, mapped, unmapped, moved or resized and
#      every change of a window's size hints. A window the app showed for a moment only, a window whose size hints change
#      again and again, or one that is configured again and again, is printed as FLICKER. NEIGHBOUR=1 puts a second tiled
#      window beside it (what a terminal is), so that the tile is half the screen and a minimum size wider than it shows.
#   2. TESTS: tests/test_flicker_wm*.py (pytest, xcb): the main window and every page, every dialog (opened, idle for
#      IDLE_MS, its drop-downs and tabs changed), the Operator window, the Questions window, the video player, the file
#      editor, the log window, notes, and windows tiled side by side: per top-level window how often it got Resize, Move,
#      Show, Hide, WindowStateChange, PlatformSurface, WinIdChange while it opened and while nothing happened; one line of
#      JSON each in OUT. Anything above 0 when idle, or more than a few resizes and moves at once, fails.
#
# On your own desktop (the windows appear on it; use a window manager that tiles):
#     WM_ON_DISPLAY=1 scripts/flicker_wm.sh
# Headless: Xvfb (SCREEN, default 1366x768x24) and the window manager WM (default spectrwm; if its libraries are in a folder
# of your own: WM_LIBS=dir, a config: WM_CONFIG=file - spectrwm wants a bar_font of an installed font, e.g.
# "bar_font = DejaVu Sans Mono:size=10" and "bar_enabled = 0"):
#     scripts/flicker_wm.sh
# What the window manager did with a dialog, a window and a second window (to make the tests' stand-in): wm_answers.py.
#
# Other settings: PYTHON (python3; with PySide6 and pytest), XLIB (a folder with python-xlib, if it is not installed),
# SANDBOX_AI_HOME (default: this checkout), ONLY=name (restrict the windows), IDLE_MS (3000), START_MS (14000, the lazy
# start's watch in the tests), OUT (flicker_wm.jsonl here), TESTS (the test files), WHICH=start|tests|both (both).
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
APP="$(dirname "$HERE")"
PYTHON="${PYTHON:-python3}"
WM="${WM:-spectrwm}"
SCREEN="${SCREEN:-1366x768x24}"
START="${START:-16}"
WHICH="${WHICH:-both}"
export SANDBOX_AI_HOME="${SANDBOX_AI_HOME:-$(dirname "$(dirname "$APP")")}"
export SANDBOX_AI_APP_REAL_WM=1 QT_QPA_PLATFORM=xcb
OUT="${OUT:-$PWD/flicker_wm.jsonl}"
export SANDBOX_AI_APP_REAL_WM_OUT="$OUT"
LOGS="${TMPDIR:-/tmp}"
rm -f "$OUT"
pids=()
cleanup() { for p in "${pids[@]:-}"; do [ -n "$p" ] && kill "$p" 2>/dev/null; done; }
trap cleanup EXIT
if [ -z "${WM_ON_DISPLAY:-}" ]; then
  N=$((200 + RANDOM % 700))
  Xvfb ":$N" -screen 0 "$SCREEN" >"$LOGS/flicker_wm_xvfb.log" 2>&1 &
  pids+=($!)
  sleep 1.5
  export DISPLAY=":$N"
  [ -n "${WM_LIBS:-}" ] && export LD_LIBRARY_PATH="$WM_LIBS${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
  if [ -n "${WM_CONFIG:-}" ]; then "$WM" -c "$WM_CONFIG" >"$LOGS/flicker_wm_wm.log" 2>&1 &
  else "$WM" >"$LOGS/flicker_wm_wm.log" 2>&1 &
  fi
  pids+=($!)
  sleep 1.5
fi
xprop -root _NET_SUPPORTING_WM_CHECK 2>/dev/null | grep -q "window id" || echo "warning: no window manager answers on $DISPLAY" >&2
status=0

if [ "$WHICH" != "tests" ] && [ "$START" != "0" ]; then
  HOME_DIR="$(mktemp -d "$LOGS/flicker_wm_home.XXXXXX")"
  mkdir -p "$HOME_DIR/config" "$HOME_DIR/state" "$HOME_DIR/runtime" "$HOME_DIR/data" && chmod 700 "$HOME_DIR/runtime"
  EVENTS="$OUT.events"
  PYTHONPATH="${XLIB:-}${PYTHONPATH:+:$PYTHONPATH}" "$PYTHON" "$HERE/xwatch.py" $((START + 4)) >"$EVENTS" 2>"$LOGS/flicker_wm_xwatch.err" &
  watcher=$!
  sleep 0.5
  if [ -n "${NEIGHBOUR:-}" ]; then
    "$PYTHON" -c "
import sys, time
from PySide6 import QtWidgets
app = QtWidgets.QApplication(sys.argv); w = QtWidgets.QWidget(); w.setWindowTitle('neighbour'); w.resize(300, 200); w.show()
end = time.monotonic() + $START + 3
while time.monotonic() < end:
    app.processEvents(); time.sleep(0.01)
" >/dev/null 2>&1 &
    pids+=($!)
    sleep 1.5
  fi
  echo "== START: the app for $START s under the window manager"
  (cd "$APP" && HOME="$HOME_DIR" XDG_CONFIG_HOME="$HOME_DIR/config" XDG_STATE_HOME="$HOME_DIR/state" \
    XDG_RUNTIME_DIR="$HOME_DIR/runtime" XDG_DATA_HOME="$HOME_DIR/data" SANDBOX_AI_SECRETS=file \
    timeout "$START" "$PYTHON" -m sandbox_ai_app >"$LOGS/flicker_wm_app.log" 2>&1)
  sleep 3
  wait "$watcher" 2>/dev/null
  "$PYTHON" "$HERE/xwatch.py" --summary "$EVENTS" || status=1
  echo "(events: $EVENTS, the app's log: $LOGS/flicker_wm_app.log)"
fi

if [ "$WHICH" != "start" ]; then
  echo "== TESTS: every window under the window manager"
  cd "$APP" && "$PYTHON" -m pytest -q -p no:cacheprovider -s \
    ${TESTS:-tests/test_flicker_wm.py tests/test_flicker_wm_special.py tests/test_flicker_wm_tiled.py} "$@" || status=1
  echo "results: $OUT"
fi
exit $status
