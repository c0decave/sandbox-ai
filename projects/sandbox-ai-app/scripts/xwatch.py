"""What the X server saw of the app's windows, from outside the app: every create, map, unmap, configure (move or
resize) and destroy of a top-level window, and every change of a window's title, size hints or urgency hint, with the
time, the window's class and name. Used by scripts/flicker_wm.sh: the app's own events (tests/test_flicker_wm.py) are
what Qt sees; this is what the window manager did with it - windows Qt made without telling a widget (a helper window of
the web engine, a tray icon, a GL probe) show here, and a window mapped, unmapped and mapped again is a flicker whatever
the app's widgets say.

    python3 xwatch.py [SECONDS] > events.jsonl      (python-xlib: pip install python-xlib; DISPLAY as the app's)
    python3 xwatch.py --summary events.jsonl        (what happened to each window; what looks like a flicker)

One JSON line per event: {"t", "event", "window", "class", "name", "x", "y", "w", "h", "type", "property"}.
"""
import json
import sys
import time

WATCHED = ("WM_NAME", "_NET_WM_NAME", "WM_NORMAL_HINTS", "WM_HINTS", "_NET_WM_STATE", "WM_TRANSIENT_FOR",
           "_NET_WM_WINDOW_TYPE", "WM_CLASS")


SHORT = 1.5  # s: a window mapped for less than this and then gone is a flash
MANY = 20  # changes of one window's size hints, or geometry events, that are no start-up or resize of a human


def summarize(path):
    """Prints what happened to each window in the events file PATH and what of it is a flicker; returns the number of
    findings: windows mapped for a moment only (a window of the app that was never meant to be seen: a widget shown
    before it had a parent), more than MANY changes of a window's size hints (the minimum size a tiling window manager
    resizes the window to), more than MANY configures of one window after its first."""
    rows = [json.loads(line) for line in open(path) if line.strip()]
    windows = {}
    for row in rows:
        windows.setdefault(row["window"], []).append(row)
    findings = []
    for window, events in windows.items():
        kinds = {}
        for event in events:
            key = event["event"] + (":" + event["property"] if event.get("property") else "")
            kinds[key] = kinds.get(key, 0) + 1
        label = f"{window} {events[0]['class'] or '-'} {next((e['name'] for e in events if e['name']), '')!r}"
        print(f"{label}: {kinds}")
        maps = [e["t"] for e in events if e["event"] == "map"]
        ends = [e["t"] for e in events if e["event"] in ("unmap", "destroy")]
        if maps and ends and ends[-1] - maps[0] < SHORT and events[0]["class"]:
            findings.append(f"{label} was mapped for {ends[-1] - maps[0]:.2f} s only (a flash)")
        if kinds.get("property:WM_NORMAL_HINTS", 0) > MANY:
            findings.append(f"{label}: {kinds['property:WM_NORMAL_HINTS']} changes of its size hints")
        if kinds.get("configure", 0) > MANY:
            findings.append(f"{label}: {kinds['configure']} configures")
    for finding in findings:
        print("FLICKER", finding)
    return len(findings)


def main():
    if len(sys.argv) > 2 and sys.argv[1] == "--summary":
        sys.exit(1 if summarize(sys.argv[2]) else 0)
    from Xlib import X, display
    from Xlib.error import BadWindow
    seconds = float(sys.argv[1]) if len(sys.argv) > 1 else 3600.0
    shown = display.Display()
    root = shown.screen().root
    root.change_attributes(event_mask=X.SubstructureNotifyMask)
    shown.sync()
    atoms = {shown.get_atom(name): name for name in WATCHED}
    names = {}
    start = time.monotonic()

    def info(window):
        key = window.id
        if key not in names:
            try:
                cls = window.get_wm_class()
                name = window.get_wm_name()
                kind = window.get_full_property(shown.get_atom("_NET_WM_WINDOW_TYPE"), 0)
                names[key] = {"class": "/".join(cls) if cls else "", "name": name if isinstance(name, str) else "",
                              "type": [shown.get_atom_name(v) for v in kind.value] if kind else []}
            except (BadWindow, Exception):  # noqa: BLE001 (gone already)
                names[key] = {"class": "", "name": "", "type": []}
        return names[key]

    def emit(kind, window, **more):
        line = {"t": round(time.monotonic() - start, 3), "event": kind, "window": hex(window.id), **info(window), **more}
        print(json.dumps(line), flush=True)

    while time.monotonic() - start < seconds:
        while shown.pending_events():
            event = shown.next_event()
            kind = event.type
            if kind == X.CreateNotify and event.parent.id == root.id:
                try:
                    event.window.change_attributes(event_mask=X.PropertyChangeMask | X.StructureNotifyMask)
                except BadWindow:
                    pass
                emit("create", event.window, x=event.x, y=event.y, w=event.width, h=event.height)
            elif kind == X.MapNotify:
                names.pop(event.window.id, None)
                emit("map", event.window)
            elif kind == X.UnmapNotify:
                emit("unmap", event.window)
            elif kind == X.DestroyNotify:
                emit("destroy", event.window)
                names.pop(event.window.id, None)
            elif kind == X.ConfigureNotify:
                emit("configure", event.window, x=event.x, y=event.y, w=event.width, h=event.height)
            elif kind == X.PropertyNotify and event.atom in atoms:
                names.pop(event.window.id, None) if atoms[event.atom] in ("WM_NAME", "_NET_WM_NAME") else None
                more = {}
                if atoms[event.atom] == "WM_NORMAL_HINTS":  # (the minimum size a tiling window manager keeps to)
                    try:
                        hints = event.window.get_wm_normal_hints()
                        more["min"] = [hints.min_width, hints.min_height] if hints and hints.flags & 16 else None
                        more["max"] = [hints.max_width, hints.max_height] if hints and hints.flags & 32 else None
                    except Exception:  # noqa: BLE001 (gone already)
                        pass
                emit("property", event.window, property=atoms[event.atom], **more)
        time.sleep(0.003)


if __name__ == "__main__":
    main()
