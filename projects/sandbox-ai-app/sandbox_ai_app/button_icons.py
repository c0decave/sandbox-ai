"""The icon buttons of the Sessions page's two rows ("Session" and "While it runs"): each action an own line drawing,
an inline SVG on a 24x24 grid in currentColor (no icon font, nothing downloaded), drawn with QtSvg in the theme's
text colour (a danger button's in the danger colour, a disabled one's in the disabled colour) and drawn again after a
change of theme. Rendered once per drawing, colour, size and device pixel ratio, then kept.

An IconButton shows its icon alone by default; its text is its tooltip's first line (above what the button does, or
why it is greyed out) and its accessible name; widgets.button_text gives its text to the right-click menus, which
keep their words. Settings › Appearance › "Show button texts beside the icons" (the setting button_texts) brings the
texts back beside the icons, at once in every window (set_texts_shown)."""
from __future__ import annotations

import html
import math
import weakref

from PySide6.QtCore import QByteArray, QEvent, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication, QPushButton, QScrollArea, QToolTip

from . import theme
from .widgets import single_shot

SIZE = 18  # px: an icon in its button
KEPT = 512  # pixmaps kept at most (theme after theme: the old ones go)
_HEAD = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><g fill="none" stroke="currentColor" '
         'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">')
_TAIL = "</g></svg>"
_DOT = '<circle cx="{x}" cy="{y}" r="1.1" fill="currentColor" stroke="none"/>'
PLUS = '<path d="M20 9v6M17 12h6"/>'  # (at the right edge: added)
MINUS = '<path d="M17 12h6"/>'  # (taken away)


def _svg(*parts):
    return _HEAD + "".join(parts) + _TAIL


GLOBE = '<circle cx="9" cy="12" r="6.5"/><path d="M2.5 12h13"/><path d="M9 5.5c2.2 2.2 2.2 10.8 0 13M9 5.5c-2.2 2.2-2.2 10.8 0 13"/>'
WRENCH = ('<path d="M12.5 4.5a3.8 3.8 0 0 0-4.6 4.9L2.5 14.8v2.7h2.7l5.4-5.4a3.8 3.8 0 0 0 4.9-4.6l-2.3 2.3-1.9-.5'
          '-.5-1.9z"/>')  # (a wrench: a build toolchain)
CHIP = '<rect x="4" y="8" width="9" height="8" rx="1.5"/><path d="M6.5 5v3M10.5 5v3M6.5 16v3M10.5 16v3M1.5 10.5H4M1.5 13.5H4"/>'
FOLDER = '<path d="M2 7A1.5 1.5 0 0 1 3.5 5.5h3.5l2 2H14a1.5 1.5 0 0 1 1.5 1.5v8.5a1.5 1.5 0 0 1-1.5 1.5H3.5A1.5 1.5 0 0 1 2 17.5z"/>'
SERVERS = ('<rect x="2.5" y="4.5" width="12" height="6" rx="1.5"/><rect x="2.5" y="13.5" width="12" height="6" rx="1.5"/>'
           + _DOT.format(x=5.5, y=7.5) + _DOT.format(x=5.5, y=16.5))
PERSON = '<circle cx="8.5" cy="7.5" r="3.5"/><path d="M2 20c0-3.6 2.9-6.5 6.5-6.5S15 16.4 15 20"/>'
GROUP = ('<circle cx="6" cy="8" r="2.8"/><circle cx="12.5" cy="6.5" r="2.8"/><path d="M1.5 19c0-2.8 2-5 4.5-5s4.5 2.2 '
         '4.5 5M8.5 16.5c.6-2.6 2.1-4.5 4-4.5 2.5 0 4 2.2 4 5"/>')
BOX = '<rect x="2.5" y="5.5" width="12" height="13" rx="1.5"/><path d="M2.5 9.5h12M6.5 13.5h4"/>'  # a service
CUBE = '<path d="M9 3l6 3.5v9L9 19l-6-3.5v-9z"/><path d="M3 6.5L9 10l6-3.5M9 10v9"/>'


def _gear(teeth=8, outer=10, inner=7.6, hole=3):
    """A cog on the 24 grid: TEETH teeth (flat tops) between the radii INNER and OUTER, a round hole."""
    points = []
    for tooth in range(teeth):
        for fraction, radius in ((-0.2, inner), (-0.11, outer), (0.11, outer), (0.2, inner)):
            angle = 2 * math.pi * (tooth + fraction) / teeth
            points.append(f"{12 + radius * math.sin(angle):.2f} {12 - radius * math.cos(angle):.2f}")
    return f'<path d="M{" L".join(points)}z"/><circle cx="12" cy="12" r="{hole}"/>'


# The drawings of the tabs (TerminalsPage.mark_where, tab_icons.py): what the tab is, each also "with a server or a
# cloud behind it" (SVGS "tab-KIND-server", "-cloud": another host's tab, the host drawn small behind and to the upper
# right, cut away round the front drawing so that the two never run into each other at 16 px).
ROBOT = ('<rect x="4" y="7.5" width="16" height="12.5" rx="3.5"/><path d="M12 7.5V4.2M2 12.5v3M22 12.5v3M9.5 16.8h5"/>'
         '<circle cx="12" cy="3.2" r="1.2" fill="currentColor" stroke="none"/>'
         '<circle cx="9" cy="12.6" r="1.35" fill="currentColor" stroke="none"/>'
         '<circle cx="15" cy="12.6" r="1.35" fill="currentColor" stroke="none"/>')
PROMPT = '<path d="M4 6l6 6-6 6"/><path d="M12.5 18.5h8"/>'  # (">_": a shell)
KEY = '<circle cx="7.5" cy="15.5" r="4"/><path d="M10.5 12.5l9-9M16 7l3 3M13.5 9.5l2 2"/>'
COG = _gear()
WORLD = ('<circle cx="12" cy="12" r="8.5"/><path d="M3.5 12h17M12 3.5c2.6 2.4 3.8 5.2 3.8 8.5S14.6 18.1 12 '
         '20.5M12 3.5C9.4 5.9 8.2 8.7 8.2 12s1.2 6.1 3.8 8.5"/>')
WINDOW = '<rect x="2.5" y="3.5" width="19" height="17" rx="2"/><path d="M2.5 8.5h19M9 8.5v12"/>'
SERVER = ('<rect x="3" y="3.5" width="18" height="7.5" rx="1.8"/><rect x="3" y="13" width="18" height="7.5" rx="1.8"/>'
          '<path d="M7 7.25h.01M7 16.75h.01M11.5 7.25H17M11.5 16.75H17"/>')
CLOUD = '<path d="M18 10h-1.26A8 8 0 1 0 9 20h9a5 5 0 0 0 0-10z"/>'

# Every action of the two rows: the page's key of the button -> its drawing.
SVGS = {
    # Session
    "attach": _svg('<rect x="2.5" y="7.5" width="13" height="13" rx="2"/><path d="M5.5 11.5l2.5 2-2.5 2M10 16h3"/>',
                   '<path d="M14 3.5h6.5V10M20.5 3.5L13 11"/>'),
    "attach-app": _svg('<rect x="2.5" y="3.5" width="19" height="17" rx="2"/><path d="M2.5 8h19"/>',
                       '<path d="M6.5 11.5l3 2.5-3 2.5M12 16.5h5"/>'),
    "shell": _svg('<path d="M4 6l6 6-6 6"/><path d="M12.5 18.5h8"/>'),
    # (a window split in three panes: Split right / down)
    "panes": _svg('<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M12 4v16M12 12h9"/>'),
    # (a pane's grip: six dots - drag it onto another pane, click it for the pane's commands: pane_tree.Grip)
    "grip": _svg(*(f'<circle cx="{x}" cy="{y}" r="1.8" fill="currentColor" stroke="none"/>' for y in (6, 12, 18)
                   for x in (9, 15))),
    # (a magic wand with its sparks: the tab's menu of shells, file managers and panes - shell_menu.py)
    "wand": _svg('<path d="M3.5 20.5l10-10"/><path d="M12.5 7.5l4 4"/>',
                 '<path d="M17.5 2.5v4M15.5 4.5h4M7 3.5v3M5.5 5h3M20 13v3M18.5 14.5h3"/>'),
    # (a window with its bar at the left and two panes: one sandbox's operator window)
    "operator": _svg('<rect x="2.5" y="3.5" width="19" height="17" rx="2"/><path d="M8 3.5v17M8 12h13.5M14.5 12v8.5"/>'),
    "pause": _svg('<path d="M8.5 5.5v13M15.5 5.5v13"/>'),
    "resume": _svg('<path d="M7.5 5l11 7-11 7z"/>'),
    "delete": _svg('<path d="M4 6.5h16M9.5 6.5V4h5v2.5"/><path d="M6 6.5l1 13.5h10l1-13.5"/><path d="M10 10.5v6M14 10.5v6"/>'),
    "resume-with": _svg('<path d="M3.5 5l10 7-10 7z"/>', PLUS),
    # (a globe: the drawing of the browser's tab icon, tab-browser)
    "remote": _svg(WORLD),
    # (a turning arrow: a running session started again as it is)
    "restart": _svg('<path d="M18.5 9A7.5 7.5 0 1 0 19 14"/><path d="M19 3.5V9h-5.5"/>'),
    # (a turning arrow and a plus: a running session started again with something only a restart gives)
    "restart-with": _svg('<path d="M18.5 9A7.5 7.5 0 1 0 19 14"/><path d="M19 3.5V9h-5.5"/>', PLUS),
    # (a turning arrow with a gap at its head, as ↻: a terminal tab whose connection dropped connects again)
    "reconnect": _svg('<path d="M19.5 13A7.5 7.5 0 1 1 17.3 6.7L20 9.5"/><path d="M20 4v5.5h-5.5"/>'),
    "copy": _svg('<rect x="2.5" y="2.5" width="12" height="12" rx="2"/><rect x="9.5" y="9.5" width="12" height="12" rx="2"/>'),
    "move": _svg('<rect x="2.5" y="5.5" width="10" height="13" rx="2"/><path d="M9 12h12.5M17.5 8l4 4-4 4"/>'),
    "duplicate": _svg('<rect x="2.5" y="2.5" width="11" height="11" rx="2"/><rect x="7.5" y="7.5" width="9" height="9" rx="2"/>',
                      PLUS),
    "export-state": _svg('<path d="M3.5 8.5h17v11a1.5 1.5 0 0 1-1.5 1.5H5a1.5 1.5 0 0 1-1.5-1.5z"/><path d="M2.5 4.5h19v4h-19z"/>',
                         '<path d="M12 18v-6.5M9.5 14l2.5-2.5 2.5 2.5"/>'),
    "import": _svg('<path d="M12 3.5V15M7 10l5 5 5-5"/><path d="M4 13.5V19a1.5 1.5 0 0 0 1.5 1.5h13A1.5 1.5 0 0 0 20 19v-5.5"/>'),
    "export": _svg('<path d="M12 15V3.5M7 8.5l5-5 5 5"/><path d="M4 13.5V19a1.5 1.5 0 0 0 1.5 1.5h13A1.5 1.5 0 0 0 20 19v-5.5"/>'),
    "checkpoints": _svg('<path d="M3.5 12A8.5 8.5 0 1 0 6 6"/><path d="M3 3.5V8h4.5"/><path d="M12 7.5V12l3 2"/>'),
    "memory": _svg('<path d="M5 5.5A2.5 2.5 0 0 1 7.5 3H19v15H7.5A2.5 2.5 0 0 0 5 20.5z"/><path d="M5 20.5A2.5 2.5 0 0 1 7.5 18"/>',
                   '<path d="M11 3v7l2-1.5 2 1.5V3"/>'),
    "files": _svg('<path d="M13.5 2.5H6A1.5 1.5 0 0 0 4.5 4v16A1.5 1.5 0 0 0 6 21.5h12a1.5 1.5 0 0 0 1.5-1.5V8.5z"/>',
                  '<path d="M13.5 2.5v6h6"/><path d="M8 13h8M8 17h5"/>'),
    "storage": _svg('<ellipse cx="12" cy="5.5" rx="7.5" ry="2.5"/><path d="M4.5 5.5v13c0 1.4 3.4 2.5 7.5 2.5s7.5-1.1 '
                    '7.5-2.5v-13"/><path d="M4.5 12c0 1.4 3.4 2.5 7.5 2.5s7.5-1.1 7.5-2.5"/>'),
    # Why it ended: a question mark in a circle (sandbox-ai why)
    "why": _svg('<circle cx="12" cy="12" r="9"/><path d="M9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.6.3-1 .9-1 1.6v.6"/>',
                '<path d="M12 17.2v.3"/>'),
    "optimize": _svg('<path d="M15.5 2.5L11 11.5"/><path d="M6 11.5h9.5l1.5 9H4.5z"/><path d="M8.5 15v5.5M12.5 15v5.5"/>'),
    # Show on the Board: two parts and the one they are connected to (the Board's parts and connections)
    "board": _svg('<rect x="2.5" y="3.5" width="7" height="5" rx="1"/><rect x="2.5" y="15.5" width="7" height="5" rx="1"/>'
                  '<rect x="14.5" y="9.5" width="7" height="5" rx="1"/><path d="M9.5 6h2.5v12H9.5M12 12h2.5"/>'),
    # While it runs
    "allow": _svg(GLOBE, PLUS),
    "revoke": _svg(GLOBE, MINUS),
    "allowed": _svg('<path d="M3.5 7l2 2 3.5-3.5M3.5 15.5l2 2 3.5-3.5"/><path d="M12 7.5h8.5M12 16h8.5"/>'),
    # (the list of what it may reach, one entry taken away: Remove… › Network allowances…)
    "allowances": _svg('<path d="M3.5 7l2 2 3.5-3.5M3.5 15.5l2 2 3.5-3.5"/><path d="M12 7.5h5.5M12 16h8.5"/>', MINUS),
    "log": _svg('<path d="M3.5 7.5h15M15 4l3.5 3.5L15 11"/><path d="M20.5 16.5h-15M9 13l-3.5 3.5L9 20"/>'),
    "add-device": _svg(CHIP, PLUS),
    "remove-device": _svg(CHIP, MINUS),
    "add-toolchain": _svg(WRENCH, PLUS),
    "remove-toolchain": _svg(WRENCH, MINUS),
    "add-workspace": _svg(FOLDER, PLUS),
    "remove-workspace": _svg(FOLDER, MINUS),
    "add-mcp": _svg(SERVERS, PLUS),
    "remove-mcp": _svg(SERVERS, MINUS),
    "add-service": _svg(BOX, PLUS),  # a container beside the agent (sandbox-ai service add)
    "remove-service": _svg(BOX, MINUS),
    "add-kits": _svg(CUBE, PLUS),
    # more agents for a running session (agents_live_view.py): an agent, a team made of it, its members
    "agents-add": _svg(PERSON, PLUS),
    "agents-team": _svg(GROUP),
    "agents-member-add": _svg(GROUP, PLUS),
    "agents-member-remove": _svg(GROUP, MINUS),
    "agents-swap": _svg(PERSON, '<path d="M16.5 8.5h5l-2-2M21.5 15.5h-5l2 2"/>'),  # (one agent for another)
    "remove-kits": _svg(CUBE, MINUS),
    "limits": _svg('<path d="M3.5 6h9M17.5 6h3M3.5 12h3M11.5 12h9M3.5 18h11M19.5 18h1"/>',
                   '<circle cx="15" cy="6" r="2.2"/><circle cx="9" cy="12" r="2.2"/><circle cx="17" cy="18" r="2.2"/>'),
    "rules": _svg('<path d="M19.5 10A8 8 0 0 0 5.5 7.5"/><path d="M4.5 3.5v4.5H9"/><path d="M4.5 14a8 8 0 0 0 14 2.5"/>',
                  '<path d="M19.5 20.5V16H15"/><path d="M9 12h6"/>'),
    # Security test allowances…: a shield, opened (the URL guard's protections lifted for a test)
    "test-actions": _svg('<path d="M12 3l7 3v5.5c0 4.2-2.9 7.6-7 9.5-4.1-1.9-7-5.3-7-9.5V6z"/>',
                         '<path d="M9.2 12.2l2.2 2.2 3.8-4.2"/>'),
    # Certificates and TLS…: a certificate seal with a tick (a server's untrusted certificate lifted)
    "certificates": _svg('<rect x="3.5" y="4.5" width="17" height="12" rx="1.5"/><path d="M7.5 9h9M7.5 12.5h4"/>',
                         '<circle cx="16.5" cy="17.5" r="3"/><path d="M15.2 17.6l1 1 1.8-2"/>'),
    "browser": _svg('<rect x="2.5" y="3.5" width="19" height="17" rx="2"/><path d="M2.5 8.5h19"/>',
                    _DOT.format(x=5.5, y=6), _DOT.format(x=8.5, y=6), '<circle cx="12" cy="14.5" r="3.5"/>'),
    "credentials": _svg('<circle cx="7.5" cy="15.5" r="4"/><path d="M10.5 12.5l9-9M16 7l3 3M13.5 9.5l2 2"/>'),
    # Who controls a browser (vnc_view.BrowserPanel's strip and tab, the Sessions page's rows): you alone, you and the
    # agent, the agent alone - each says it on hover; and its link: connected, connecting, lost.
    "control-human": _svg('<circle cx="12" cy="8" r="3.8"/><path d="M4.5 21c0-4.2 3.4-7.5 7.5-7.5s7.5 3.3 7.5 7.5"/>'),
    "control-both": _svg('<circle cx="7.5" cy="8" r="3"/><path d="M2 20.5c0-3.2 2.5-5.7 5.5-5.7s5.5 2.5 5.5 5.7"/>',
                         '<rect x="13.5" y="10.5" width="8.5" height="8" rx="2"/><path d="M17.75 10.5V7.5"/>',
                         _DOT.format(x=16, y=14.5), _DOT.format(x=19.5, y=14.5)),
    "control-agent": _svg('<rect x="4" y="8" width="16" height="12" rx="3"/><path d="M12 8V4.5"/>',
                          '<circle cx="12" cy="3.6" r="1"/>', '<circle cx="9" cy="13.5" r="1.4"/><circle cx="15" cy="13.5" r="1.4"/>',
                          '<path d="M9.5 17h5"/>'),
    "link-ok": _svg('<circle cx="12" cy="12" r="5" fill="currentColor" stroke="none"/>'),
    "link-wait": _svg('<circle cx="12" cy="12" r="6.5"/><path d="M12 8.5V12l2.5 1.5"/>'),
    "link-lost": _svg('<circle cx="12" cy="12" r="6.5"/><path d="M9.2 9.2l5.6 5.6M14.8 9.2l-5.6 5.6"/>'),
    # (a square, as on a player: the selected start stopped - Stop all's is this square with another behind it)
    "stop": _svg('<rect x="5.5" y="5.5" width="13" height="13" rx="2"/>'),
    "stop-all": _svg('<rect x="7.5" y="7.5" width="13" height="13" rx="2"/><path d="M3.5 16.5V5.5a2 2 0 0 1 2-2h11"/>'),
}

def _placed(parts, x, y, scale, width, solid=False):
    """PARTS drawn SCALE times their size with their corner at (X, Y), their lines WIDTH wide whatever the scale
    (SOLID: every shape filled: the room the drawing takes)."""
    return (f'<g transform="translate({x:g} {y:g}) scale({scale:g})" stroke-width="{width / scale:.3g}"'
            + (' fill="currentColor"' if solid else "") + ">" + "".join(parts) + "</g>")


FRONT = dict(x=0.6, y=7.4, scale=0.78, width=2.2)  # the drawing of the tab, at the lower left
BEHIND = dict(x=8.6, y=0.4, scale=0.66, width=2.3)  # the host's, at the upper right
CUT = 2.6  # the width of the gap round the front drawing, in 24 grid units
TAB_KINDS = {"agent": ROBOT, "shell": PROMPT, "host-shell": PROMPT, "browser": WORLD, "login": KEY, "prepare": COG,
             "window": WINDOW}
HOSTS = {"server": SERVER, "cloud": CLOUD}
LAYERS = {}  # key: (what is drawn behind, what is cut away from it round the front drawing): composed drawings


def _compose(front, behind):
    """(the SVG of the front drawing placed at the lower left, the host behind and the cut round the front)."""
    return (_svg(_placed([front], **FRONT)), _svg(_placed([behind], **BEHIND)),
            _svg(_placed([front], **{**FRONT, "width": FRONT["width"] + CUT * FRONT["scale"]}, solid=True)))


for _kind, _parts in TAB_KINDS.items():
    SVGS[f"tab-{_kind}"] = _svg(_parts)
    for _host, _drawing in HOSTS.items():
        SVGS[f"tab-{_kind}-{_host}"], _back, _cut = _compose(_parts, _drawing)
        LAYERS[f"tab-{_kind}-{_host}"] = (_back, _cut)
SVGS["server"], SVGS["cloud"] = _svg(SERVER), _svg(CLOUD)  # (alone: the Hosts page's choice)
SVGS["robot"] = SVGS["tab-agent"]


ICON_ONLY = "QPushButton { padding-left: 5px; padding-right: 5px; min-width: 0px; }"
_pixmaps = {}  # (key, size, colour, ratio): QPixmap
_icons = {}  # (key, tint, size, disabled colour): QIcon (a QIcon is shared by value: one for every button of a kind)
_SHOWN = [False]  # the setting button_texts: the texts beside the icons
_BUTTONS = weakref.WeakSet()


def _renderer(svg, color):
    return QSvgRenderer(QByteArray(svg.replace("currentColor", color).encode("utf-8")))


def pixmap(key, size=SIZE, color=None, ratio=1.0):
    """The drawing KEY, SIZE logical pixels square, in COLOR (default: the theme's text colour), for RATIO device
    pixels per logical pixel; an unknown key or a drawing Qt cannot read: an empty (transparent) pixmap."""
    color = QColor(color if color is not None else theme.colors()["text"]).name()
    size, ratio = max(1, int(size)), max(0.25, min(8.0, round(float(ratio) * 4) / 4))
    found = _pixmaps.get((key, size, color, ratio))
    if found is not None:
        return found
    side = max(1, int(round(size * ratio)))
    made = QPixmap(side, side)
    made.fill(Qt.GlobalColor.transparent)
    drawing = _renderer(SVGS.get(key, ""), color)
    if drawing.isValid():
        painter = QPainter(made)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        target = QRectF(0, 0, side, side)
        if key in LAYERS:  # a host behind the drawing: drawn first, the room of the front one cut out of it
            behind, cut = LAYERS[key]
            _renderer(behind, color).render(painter, target)
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationOut)
            _renderer(cut, color).render(painter, target)
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        drawing.render(painter, target)
        painter.end()
    made.setDevicePixelRatio(ratio)
    if len(_pixmaps) >= KEPT:
        _pixmaps.clear()
        _icons.clear()
    _pixmaps[(key, size, color, ratio)] = made
    return made


def icon(key, tint, size=SIZE):
    """KEY's QIcon: in TINT, greyed in the theme's disabled colour; sharp at ratios 1 and 2."""
    disabled = theme.colors()["disabled"]
    ident = (key, tint if isinstance(tint, str) else QColor(tint).name(), size, disabled)
    found = _icons.get(ident)
    if found is not None:  # (every button of a kind: 3 paints each while the window is made, ~0.2 ms each)
        return found
    made = QIcon()
    for ratio in (1.0, 2.0):
        made.addPixmap(pixmap(key, size, tint, ratio), QIcon.Mode.Normal)
        made.addPixmap(pixmap(key, size, disabled, ratio), QIcon.Mode.Disabled)
    if len(_icons) >= KEPT:
        _icons.clear()
    _icons[ident] = made
    return made


def texts_shown():
    return _SHOWN[0]


def set_texts_shown(on):
    """The texts beside the icons (ON) or the icons alone, at once on every IconButton there is (and those made
    later)."""
    on = bool(on)
    if on == _SHOWN[0]:
        return
    _SHOWN[0] = on
    areas = {}
    for button in list(_BUTTONS):
        try:
            button.apply_text()
        except RuntimeError:  # its C++ side is gone
            _BUTTONS.discard(button)
            continue
        # Its rows laid out again now, up to the page's scroll area (which fits the page again below).
        widget = button.parentWidget()
        while widget is not None and not isinstance(widget, QScrollArea):
            if widget.layout() is not None:
                widget.layout().activate()
            widget = widget.parentWidget()
        if widget is not None:
            areas[id(widget)] = widget
    # A row of icons is lower than one of texts: Qt grows the page's scroll area by itself, but would keep the room
    # of the texts after they went.
    for area in areas.values():
        refit(area)
        single_shot(0, area, lambda a=area: refit(a))  # (and once what is still pending is laid out)


def refit(area):
    """AREA (a QScrollArea) fits its widget to its room and its widget's height for that width again."""
    QApplication.sendEvent(area, QEvent(QEvent.Type.LayoutRequest))


def rich(text):
    """TEXT as the body of a tooltip: kept when it is one already (safe_tooltip's), else escaped."""
    text = str(text or "")
    return text if text.startswith("<p style=") else ("<p style='white-space:pre-wrap'>"
                                                      + html.escape(text, quote=False) + "</p>") if text else ""


class IconButton(QPushButton):
    """A push button of the Sessions page's rows: KEY's icon (SVGS), its TEXT shown beside it only while the setting
    button_texts is on. TEXT is its label (setText changes it), NAME its accessible name (default: TEXT without
    "…"), ROLE its style role (danger). toolTip() is what it does or why it is greyed out, as on any button; the tooltip shown starts with the
    label while the text is hidden (shown_tooltip)."""

    def __init__(self, key, text, name=None, role=None, parent=None):
        super().__init__(parent)
        self.icon_key, self.label = key, str(text)
        if role:
            self.setProperty("role", role)  # (danger: drawn in the danger colour)
        self.setAccessibleName(name or self.label.rstrip("…"))
        self.setIconSize(QSize(SIZE, SIZE))
        _BUTTONS.add(self)
        self.paint_icon()
        self.apply_text()

    # -- the text --

    def setText(self, text):  # noqa: N802 - the label changes (Secrets and logins on HOST…); shown when texts are
        self.label = str(text)
        self.apply_text()

    def apply_text(self):
        """Its text and look as the setting says; nothing is touched (no new layout of the page, no repaint of its
        ~100 widgets) when both are as they were - the Sessions page set the same text at every look (every 3 s)."""
        text = self.label if _SHOWN[0] else ""
        changed = False
        if self.text() != text:
            super().setText(text)
            changed = True
        # The icon alone: little room beside it (the themes give a text 14 px or more on each side).
        sheet = "" if _SHOWN[0] else ICON_ONLY
        if self.styleSheet() != sheet:
            self.setStyleSheet(sheet)
            changed = True
        if changed:
            self.updateGeometry()

    @property
    def menu_text(self):
        """The text of its entry in a right-click menu (widgets.button_text)."""
        return self.label

    def shown_tooltip(self):
        """The tooltip as shown: with the icon alone, the label first (bold), then what toolTip() says."""
        if _SHOWN[0]:
            return self.toolTip()
        head = "<p style='white-space:pre-wrap'><b>" + html.escape(self.label, quote=False) + "</b></p>"
        return head + rich(self.toolTip())

    # -- the icon --

    def tint(self):
        colors = theme.colors()
        return colors["danger"] if self.property("role") == "danger" else colors["text"]

    def paint_icon(self):
        made = icon(self.icon_key, self.tint())
        if self.icon().cacheKey() != made.cacheKey():  # (a style change that changed no colour: nothing to set)
            self.setIcon(made)

    def changeEvent(self, event):  # noqa: N802
        """Another look (theme): drawn again in its colours."""
        super().changeEvent(event)
        if event.type() in (QEvent.Type.PaletteChange, QEvent.Type.StyleChange):
            self.paint_icon()

    def event(self, event):
        if event.type() == QEvent.Type.ToolTip and not _SHOWN[0]:
            QToolTip.showText(event.globalPos(), self.shown_tooltip(), self)
            return True
        return super().event(event)
