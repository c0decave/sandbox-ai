"""The intro animation at the app's start (intro_timeline.py tells the story; this draws it).

This module draws the classic intro and holds what all four share (intro_choice.py says which plays): the overlay,
the layout of the texts, the cached background and sprites, the captions, the title card and the Skip button. The
others - intro_glass.py, intro_city.py, intro_vault.py - subclass its Layout and Renderer with their own stories.

An overlay over the main window, drawn with QPainter (no images, nothing fetched) in the colours and the font of
the theme in use. Shapes are drawn on the timeline's stage, scaled into the window; texts are laid out in
pixels (Layout), each fitted into its box, so that they stay sharp and inside the window at every size. The
background is painted once per size into pixmaps (HiDPI aware); a frame only draws what moves.

A click or any key (Esc, Space, ...) skips it, and so does the Skip button. The "intro" setting (Settings,
Appearance) or $SANDBOX_AI_APP_NO_INTRO=1 turns it off, "intro_animation" chooses one or a different one at each start
(remembered in the window's state.json); $SANDBOX_AI_APP_REDUCED_MOTION=1 shows a short static
title card instead. A drawing error ends it: it never stands between the user and the app.
"""
from __future__ import annotations

import math
import os
import sys

from PySide6.QtCore import QElapsedTimer, QEvent, QPointF, QRectF, QSize, QSizeF, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor, QFont, QFontMetricsF, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QPolygonF,
    QRadialGradient,
    QTransform,
)
from PySide6.QtWidgets import QApplication, QWidget

from . import applog, intro_choice, intro_timeline as T, theme
from .i18n import tr

# Renderer.paint draws a scene without a fade from OPAQUE_FROM on (the window covered whole: Intro.tick makes it
# opaque then); a fade within OPAQUE_AHEAD seconds ends that before it starts.
OPAQUE_FROM, OPAQUE_AHEAD = 0.998, 0.1

WORDMARK = ("sandbox", "-ai")
ON = ("1", "true", "yes", "on")


def wanted(settings, environ=None):
    """Play the intro: the setting is on, and $SANDBOX_AI_APP_NO_INTRO is not set."""
    environ = os.environ if environ is None else environ
    return bool(settings.get("intro", True)) and not environ.get("SANDBOX_AI_APP_NO_INTRO")


def reduced_motion(settings=None, environ=None):
    """Reduced motion: $SANDBOX_AI_APP_REDUCED_MOTION=1 (or a "reduced_motion" setting) asks for the static card."""
    environ = os.environ if environ is None else environ
    return environ.get("SANDBOX_AI_APP_REDUCED_MOTION", "").strip().lower() in ON or \
        bool((settings or {}).get("reduced_motion", False))


def captions():
    """The three beats' captions."""
    return (tr("Your AI agent works inside a sandbox."),
            tr('Every connection passes the proxy.'),
            tr('Anything else is blocked or asks you.'))


def tagline():
    return tr("Let AI agents work freely. Your machine stays protected.")


def agents_line():
    """Three of the agents sandbox-ai runs, and that there are more (about fifteen: the README's list)."""
    return tr("Claude Code, Codex, OpenCode and more")


# -- colours --

def mix(a, b, f):
    a, b = QColor(a), QColor(b)
    return QColor.fromRgbF(*(x + (y - x) * f for x, y in zip(a.getRgbF()[:3], b.getRgbF()[:3])))


def faded(color, alpha):
    color = QColor(color)
    color.setAlphaF(T.clamp(alpha))
    return color


BRAND = {"light": ("#1b1f24", "#1f7a72", "#c8902e"), "dark": ("#e8e6e1", "#3fb8ac", "#e0a93e")}
# The intros' own palette, the brand's (its logo: ink, teal, gold), for a dark or a light ground.
SCHEME = {
    "dark": {"bg": "#1b1f24", "bg_bottom": "#0f1215", "surface": "#22272e", "hairline": "#2e353d",
             "fg": "#e8e6e1", "muted": "#9aa3ab", "accent": "#3fb8ac", "gold": "#e0a93e", "gold_text": "#e0a93e",
             "ok": "#8bd17c", "bad": "#f2766b", "warn": "#f5b84a", "glyph": "#14181c", "on_accent": "#14181c",
             "shadow": "#000000", "shadow_alpha": 0.45, "glow": 0.22},
    "light": {"bg": "#f6f4f0", "bg_bottom": "#ece9e3", "surface": "#ffffff", "hairline": "#ddd8cf",
              "fg": "#1b1f24", "muted": "#5b6570", "accent": "#1f7a72", "gold": "#c8902e", "gold_text": "#8f6414",
              "ok": "#2f7d32", "bad": "#b83a2e", "warn": "#b26a00", "glyph": "#ffffff", "on_accent": "#ffffff",
              "shadow": "#1b1f24", "shadow_alpha": 0.12, "glow": 0.10},
}
# Themes whose look is their own (one-bit green, the old Windows): the intros keep their colours.
OWN_COLOURS = frozenset(("hacker", "hacker_neon", "win311", "win311_dark", "win2000", "win2000_dark"))
TILE = "#22272e"  # the agent's tile: the mark's dark ground, in either mode


def readable(colour, ground, text, ratio):
    """COLOUR, or moved towards TEXT (the theme's text colour) until it has RATIO of contrast on GROUND."""
    for step in range(11):
        found = mix(colour, text, step / 10) if step else QColor(colour)
        if theme.contrast(found.name(), ground.name()) >= ratio:
            return found
    return QColor(text)


class Palette:
    """The intro's few colours for theme MODE (default: the one in use): the brand's, dark or light as the theme's
    window is; on a theme with a look of its own (OWN_COLOURS) the theme's."""

    def __init__(self, mode=None):
        name = mode if mode in theme.THEMES_DATA else None
        data = theme.THEMES_DATA.get(name) if name else None
        if data is None:
            data = theme.data()
            name = next((key for key, value in theme.THEMES_DATA.items() if value is data), None)
        c = data["colors"]
        self.dark = theme.luminance(c["window"]) < 0.5
        self.own = name in OWN_COLOURS
        if self.own:
            self.from_theme(data)
        else:
            scheme = SCHEME["dark" if self.dark else "light"]
            for key, value in scheme.items():
                setattr(self, key, QColor(value) if isinstance(value, str) else value)
            self.shadow = faded(self.shadow, scheme["shadow_alpha"])
        black = QColor("#000000")
        self.accent_deep = mix(self.accent, black, 0.28 if self.dark else 0.18)
        self.line = mix(self.bg, self.fg, 0.17 if self.dark else 0.14)
        self.editor = mix(self.surface, black, 0.22) if self.dark else mix(self.surface, self.bg, 0.7)
        # The mark's colours ("[ai]": ink brackets, a teal "ai", a gold cursor)
        if self.own:
            ink, teal, gold = BRAND["dark" if self.dark else "light"]
            self.ink = readable(QColor(ink), self.bg, self.fg, 4.5)
            self.teal = readable(QColor(teal), self.bg, self.fg, 3.0)
            self.gold = readable(QColor(gold), self.bg, self.fg, 2.0)
        else:
            self.ink, self.teal = QColor(self.fg), QColor(self.accent)
        self.tile = QColor(TILE)

    def from_theme(self, data):
        c, status = data["colors"], data["status"]
        black, white = QColor("#000000"), QColor("#ffffff")
        self.bg = QColor(c["window"])
        self.bg_bottom = mix(self.bg, black, 0.28) if self.dark else mix(self.bg, QColor(c["title"]), 0.025)
        self.surface = QColor(c["base"])
        if self.dark:
            self.surface = mix(self.surface, white, 0.025)
        self.fg = QColor(c["title"])
        self.muted = QColor(c["secondary"])
        accent = c["accent"] if theme.contrast(c["accent"], c["window"]) >= 2.2 else c["title"]
        self.accent = QColor(accent)
        self.on_accent = white if theme.luminance(accent) < 0.5 else QColor(c["accent_text"])
        self.ok, self.warn, self.bad = QColor(status["ok"]), QColor(status["warn"]), QColor(status["bad"])
        self.glyph = QColor(self.on_accent)
        self.hairline = mix(self.bg, self.fg, 0.10 if self.dark else 0.09)
        self.shadow = QColor(0, 0, 0, 120 if self.dark else 30)
        self.glow = 0.30 if self.dark else 0.16
        self.gold = self.gold_text = readable(QColor(BRAND["dark" if self.dark else "light"][2]), self.bg, self.fg, 2.0)

    def on(self, colour):
        """The glyph's colour on a disc of COLOUR (a tick, a lock)."""
        if self.own:
            return self.on_accent if theme.luminance(QColor(colour).name()) < 0.5 else self.bg
        return self.glyph


# -- layout: every text's box, in pixels --

class Text:
    """One text: what, in which font, and the rectangle it takes (pixels, in the window)."""

    def __init__(self, text, font, rect, align, lines=None):
        self.text, self.font, self.rect, self.align = text, font, rect, align
        self.lines = lines or [(text, rect)]  # a text of more than one line: each line and its rectangle


REGULAR, BOLD = QFont.Weight.Normal, QFont.Weight.Bold  # the two weights the intros use
CAPTION = (31.0, 1000.0, 1.3)  # the captions' size, measure (stage units) and line height (of the size)


class Layout:
    """The stage's scale and offset in a WIDTH x HEIGHT window, and every text fitted into its box. The classic
    intro's story texts (build_story) and captions; another intro's Layout has its own (intro_glass.py, ...), the
    title card and the Skip button are the same in all."""

    def __init__(self, width, height, font=None):
        self.width, self.height = float(width), float(height)
        self.s = min(self.width / T.WIDTH, self.height / T.HEIGHT)
        self.ox = (self.width - T.WIDTH * self.s) / 2
        self.oy = (self.height - T.HEIGHT * self.s) / 2
        from . import reading_fonts
        reading_fonts.register()  # (the shipped Atkinson Hyperlegible: the same letters on every system)
        self.base = QFont(font or theme.font() or QApplication.font())
        self.base.setFamilies([reading_fonts.HELP_FAMILY, *self.base.families()])
        self.mono = QFont(self.base)
        self.mono.setFamilies([reading_fonts.HELP_MONO, *theme.MONO])
        self.mono.setStyleHint(QFont.StyleHint.Monospace)
        self.texts = {}
        self.build()

    def rect(self, x, y, w, h):
        """Stage units to window pixels."""
        return QRectF(self.ox + x * self.s, self.oy + y * self.s, w * self.s, h * self.s)

    def centred(self, cx, cy, w, h):
        return self.rect(cx - w / 2, cy - h / 2, w, h)

    def fit(self, text, px, box, weight=REGULAR, mono=False, spacing=0.0, least=0.0):
        """The font (PX pixels at most, in stage units, but LEAST pixels when that fits) in which TEXT fits BOX;
        its width and height."""
        font = QFont(self.mono if mono else self.base)
        font.setWeight(BOLD if weight >= QFont.Weight.DemiBold else REGULAR)
        size = max(px * self.s, least)
        while True:
            font.setPixelSize(max(1, round(size)))
            if spacing:
                font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, spacing * font.pixelSize())
            metrics = QFontMetricsF(font)
            width, height = metrics.horizontalAdvance(text), metrics.height()
            if (width <= box.width() and height <= box.height()) or font.pixelSize() <= 6:
                return font, width, height
            size = min(size * 0.94, font.pixelSize() - 0.5)

    def add(self, name, text, px, box, align=Qt.AlignmentFlag.AlignCenter, **style):
        font, width, height = self.fit(text, px, box, **style)
        if align & Qt.AlignmentFlag.AlignLeft:
            x = box.left()
        elif align & Qt.AlignmentFlag.AlignRight:
            x = box.right() - width
        else:
            x = box.center().x() - width / 2
        rect = QRectF(x, box.center().y() - height / 2, width, height)
        self.texts[name] = Text(text, font, rect, align)
        return self.texts[name]

    def lines(self, name, texts, px, measure, centre, line_height=CAPTION[2], least=0.0, breaks=("; ", ": "),
              weight=REGULAR):
        """TEXTS (of one kind: the captions, ...), each in at most two lines of MEASURE (stage units), all in the same
        size: PX (stage units), smaller only if one does not fit (LEAST pixels at the smallest), broken at one of
        BREAKS where both halves fit, else where the two lines are most even. Each centred at CENTRE (stage); its
        Text NAME + its index."""
        font = QFont(self.base)
        font.setWeight(weight)
        size = max(px * self.s, least)
        width = measure * self.s
        while True:
            font.setPixelSize(max(1, round(size)))
            metrics = QFontMetricsF(font)
            found = [wrapped(text, metrics, width, breaks) for text in texts]
            if all(found) or font.pixelSize() <= max(6, least):
                break
            size = min(size * 0.96, font.pixelSize() - 0.5)
        step = max(metrics.height(), font.pixelSize() * line_height)
        cx, cy = self.ox + centre[0] * self.s, self.oy + centre[1] * self.s
        for k, (text, parts) in enumerate(zip(texts, found)):
            parts = parts or [text]
            top = cy - step * len(parts) / 2
            rects = []
            for index, part in enumerate(parts):
                w = metrics.horizontalAdvance(part)
                rects.append(QRectF(cx - w / 2, top + index * step + (step - metrics.height()) / 2, w,
                                    metrics.height()))
            union = QRectF(rects[0])
            for rect in rects[1:]:
                union = union.united(rect)
            self.texts[f"{name}{k}"] = Text(text, QFont(font), union, Qt.AlignmentFlag.AlignCenter,
                                            list(zip(parts, rects)))
        return font

    def build(self):
        self.build_story()
        self.build_title()

    def captions(self):
        return captions()

    def build_story(self):
        semi, medium = QFont.Weight.DemiBold, QFont.Weight.Medium
        left = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        px, py, pw, _ = T.PANEL
        self.add("header", tr("Sandbox"), 22, self.rect(px + 72, py + 14, 260, T.HEADER - 28), left, weight=semi,
                 least=12)
        ax, ay, ar = T.AGENT
        self.add("agent", tr("Agent"), 19, self.centred(ax, ay + ar + 34, 200, 30), weight=medium, least=12)
        gx, gy = T.GATE
        # (outside the panel: from just right of its border, never across it)
        self.add("proxy", tr("Proxy"), 19, self.rect(gx + PROXY_LABEL_GAP, gy + T.GATE_SIZE[1] / 2 + 12, 190, 28),
                 left, weight=medium, least=12)
        lx, ly, lw, _ = T.ALLOW
        self.add("allowlist", tr("Allow-list"), 18, self.rect(lx + 18, ly + 10, lw - 36, 28), left, weight=semi,
                 least=12)
        allowed = [host for host, verdict, _ in T.REQUESTS if verdict != "block"]  # (the approved one joins it)
        for k, host in enumerate(allowed):
            self.add(f"allow{k}", host, 18, self.rect(lx + 48, ly + ROW[0] - 14 + k * ROW[1], lw - 66, 28), left,
                     mono=True, least=12)
        cx, cw, ch = T.CHIP
        for k, (host, _, _) in enumerate(T.REQUESTS):
            self.add(f"host{k}", host, 20, self.rect(cx + 52, T.CHIP_Y[k] - ch / 2 + 7, cw - 68, ch - 14), left,
                     mono=True, least=12)
        x, y, w, h = T.CARD
        host = T.REQUESTS[T.approval_state(0)["index"]][0]
        self.add("ask", tr("Allow {host}?", host=host), 20, self.rect(x + 66, y + 16, w - 84, 28), left, weight=semi,
                 least=12)
        self.add("deny", tr("Deny"), 17, self.rect(*self.button(0)), weight=medium, least=12)
        self.add("allow", tr("Allow"), 17, self.rect(*self.button(1)), weight=semi, least=12)

    def summary(self):
        """The one caption of the still (reduced motion): what the story shows."""
        return tr('Allowed hosts pass. The rest is blocked or asks you.')

    def build_title(self):
        """The captions, the title card and the Skip button: the same in every intro."""
        px, measure, height = CAPTION
        self.lines("caption", [*self.captions(), self.summary()], px, measure, (T.WIDTH / 2, T.CAPTION_Y), height,
                   least=16)
        # The word mark: Space Grotesk Bold's outlines (intro_wordmark.py), WORD_SCALE times their 100 px.
        from . import intro_wordmark as W
        x, y, w, h = W.BOX
        k = WORD_SCALE * self.s
        word = QFont(self.base)
        word.setWeight(BOLD)
        word.setPixelSize(max(1, round(100 * WORD_SCALE * self.s)))
        box = QRectF(self.ox + T.WIDTH / 2 * self.s - w * k / 2, self.oy + T.TITLE_Y[0] * self.s - h * k / 2,
                     w * k, h * k)
        self.texts["word"] = Text("".join(WORDMARK), word, box, Qt.AlignmentFlag.AlignCenter)
        # The tagline in two lines (broken after its first sentence), no wider than the word mark.
        text = tagline()
        size = 33.0
        while True:
            font = self.lines("tag", [text], size, 2000, (T.WIDTH / 2, T.TITLE_Y[1]), 1.3, least=14,
                              breaks=(". ", "。", "! "))
            item = self.texts.pop("tag0")
            if item.rect.width() <= 1.15 * box.width() or font.pixelSize() <= 14:
                break
            size *= 0.95
        self.texts["tag"] = item
        agents = self.add("agents", agents_line(), 22, self.centred(T.WIDTH / 2, T.TITLE_Y[2], 1000, 34), weight=BOLD,
                          spacing=0.04, least=12)
        agents.lines = [(agents.text, agents.rect)]
        # The Skip button, in the window's bottom right corner (outside the stage when there is room).
        size = max(13.0, 16.0 * self.s)  # (readable at every size: the type scale's smallest label)
        margin = max(12.0, 22 * self.s)
        left = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        font, width, height = self.fit(tr("Skip"), size / self.s, QRectF(0, 0, 400 * self.s, 200 * self.s),
                                       weight=BOLD)
        key, key_width, _ = self.fit("Esc", max(12.0, size * 0.84) / self.s,
                                     QRectF(0, 0, 200 * self.s, 200 * self.s), weight=BOLD)
        pad = height * 0.75
        pill = QRectF(0, 0, pad + width + pad * 0.6 + key_width + pad * 0.9 + pad * 0.55, height * 2.0)
        pill.moveBottomRight(QPointF(self.width - margin, self.height - margin))
        self.skip = pill
        self.texts["skip"] = Text(tr("Skip"), font, QRectF(pill.left() + pad, pill.center().y() - height / 2, width,
                                                         height), left)
        cap = QRectF(self.texts["skip"].rect.right() + pad * 0.6, pill.top() + pill.height() * 0.22,
                     key_width + pad * 0.9, pill.height() * 0.56)
        self.texts["esc"] = Text("Esc", key, cap, Qt.AlignmentFlag.AlignCenter)

    @staticmethod
    def button(which):
        """Stage rect of the approval card's Deny (0) or Allow (1) button."""
        x, y, w, h = T.CARD
        return (x + w - 16 - 112 - (1 - which) * 124, y + h - 16 - 32, 112, 32)

    # Texts shown together (for the tests: none may overlap another of its group).
    GROUPS = (("header", "agent", "proxy", "allowlist", "allow0", "allow1", "allow2", "host0", "host1", "host2",
               "host3", "ask", "deny", "allow", "caption0", "skip", "esc"),
              ("word", "tag", "agents", "skip", "esc"))


def wrapped(text, metrics, width, breaks=("; ", ": ")):
    """TEXT in one line or two of at most WIDTH (in METRICS' font): broken after one of BREAKS when both halves fit,
    else where the longer line is shortest; None when it does not fit in two."""
    measure = metrics.horizontalAdvance
    if measure(text) <= width and not any(mark in text for mark in breaks if mark in (". ", "。")):
        return [text]
    for mark in breaks:
        at = text.find(mark)
        if at > 0:
            first, second = text[:at + len(mark.rstrip())].strip(), text[at + len(mark.rstrip()):].strip()
            if second and measure(first) <= width and measure(second) <= width:
                return [first, second]
    if measure(text) <= width:
        return [text]
    words = text.split(" ")
    best = None
    for k in range(1, len(words)):
        first, second = " ".join(words[:k]), " ".join(words[k:])
        longest = max(measure(first), measure(second))
        if longest <= width and (best is None or longest < best[0]):
            best = (longest, [first, second])
    return best[1] if best else None


ROW = (60.0, 34.0)  # the allow-list's rows: the first one's centre below its top, the step
WORD_SCALE = 1.2  # the word mark: its outlines' 100 px, times this (in stage units)


def letters(path):
    """PATH's letters: its outlines grouped by the letter they belong to (an outline over another's span: its
    counter, or the dot of an i), left to right."""
    outlines, current = [], None
    for k in range(path.elementCount()):
        e = path.elementAt(k)
        kind = e.type
        if kind == QPainterPath.ElementType.MoveToElement:
            current = QPainterPath()
            current.setFillRule(Qt.FillRule.WindingFill)
            current.moveTo(e.x, e.y)
            outlines.append(current)
        elif kind == QPainterPath.ElementType.LineToElement:
            current.lineTo(e.x, e.y)
        elif kind == QPainterPath.ElementType.CurveToElement:
            c1, c2 = path.elementAt(k + 1), path.elementAt(k + 2)
            current.cubicTo(e.x, e.y, c1.x, c1.y, c2.x, c2.y)
    groups = []
    for outline in sorted(outlines, key=lambda o: o.boundingRect().left()):
        box = outline.boundingRect()
        for group in groups:
            span = group.boundingRect()
            overlap = min(span.right(), box.right()) - max(span.left(), box.left())
            if overlap > 0.5 * min(span.width(), box.width()):
                group.addPath(outline)
                break
        else:
            group = QPainterPath()
            group.setFillRule(Qt.FillRule.WindingFill)
            group.addPath(outline)
            groups.append(group)
    return groups


# -- drawing --

def partial(path, f, steps=96):
    """The first F (0..1) of PATH, as a polyline."""
    if f >= 1:
        return path
    result = QPainterPath()
    if f <= 0:
        return result
    count = max(2, int(steps * f))
    result.moveTo(path.pointAtPercent(0))
    for k in range(1, count + 1):
        result.lineTo(path.pointAtPercent(f * k / count))
    return result


def mark_paths(cx, cy, size, arm=0.0):
    """The mark: "[ai]" - two square brackets, the letters ai and a cursor under them (sandbox-ai's logo; its SVG is
    120 x 120 units, the brackets 84 high), centred at CX, CY, SIZE high. (left bracket, right bracket, ai,
    cursor), the brackets as open lines to be stroked (BRACKET_WIDTH(size) wide), the others to be filled. ARM
    (0..1): the brackets' arms reaching towards each other (1: they meet, a square)."""
    k = size / 84.0

    def at(x, y):
        return QPointF(cx + (x - 60) * k, cy + (y - 60) * k)
    # (the SVG's square caps are in the lines' ends: 4 units longer, stroked with flat caps - no blob while drawing)
    reach = 16 * arm
    left, right = QPainterPath(at(44 + reach, 22)), QPainterPath(at(76 - reach, 22))
    for path, x in ((left, 24), (right, 96)):
        path.lineTo(at(x, 22))
        path.lineTo(at(x, 98))
        path.lineTo(at(44 + reach if x == 24 else 76 - reach, 98))

    def ai(x, y):  # the letters' group: translate(60 61) scale(1.2) translate(-57.25 -61)
        return at(60 + 1.2 * (x - 57.25), 61 + 1.2 * (y - 61))
    g = 1.2 * k
    letters = QPainterPath()
    letters.setFillRule(Qt.FillRule.OddEvenFill)
    bowl = ai(52, 61.5)
    letters.addEllipse(bowl, 8.5 * g, 8.5 * g)
    letters.addEllipse(bowl, 3.5 * g, 3.5 * g)
    stems = QPainterPath()
    for x in (56.5, 66):
        top = ai(x, 53)
        stems.addRoundedRect(QRectF(top.x(), top.y(), 5 * g, 17 * g), 0.6 * g, 0.6 * g)
    dot = QPainterPath()
    dot.addEllipse(ai(68.5, 47), 3.1 * g, 3.1 * g)
    letters = letters.united(stems).united(dot)
    cursor = QPainterPath()
    corner = at(50, 80)
    cursor.addRoundedRect(QRectF(corner.x(), corner.y(), 20 * k, 6 * k), 2 * k, 2 * k)
    return left, right, letters, cursor


def bracket_width(size):
    return 8.0 * size / 84.0


# -- the hand-over: an intro's own shape becoming the mark's closed square --

TILE_GROW = 1.45  # the panel's first tile around the big mark: this much of its size (review 7: 1.3 was cramped)
PROXY_LABEL_GAP = 22.0  # the classic proxy's name: this far right of the panel's border
MORPH_POINTS = 120


TAG_INK = 0.2  # the title card's tagline on a light ground: this much nearer the ink than the muted grey
AGENT_MARK = 61.0  # agent_tile's mark: its size at scale 1


def tile_closing(g):
    """The agent's tile closing in under its letters as it goes into the mark, G (0..1): (its size, its opacity).
    It shrinks over the first 30 %, fading quickly once near its letters' size, gone before it is smaller than its
    "ai" (review 9: a dark speck behind the "a"); never faded whole at full size (review 8: grey on paper)."""
    tile = 1 - T.clamp(g / 0.3)
    return tile, T.clamp((tile - 0.57) / 0.12)  # (its "ai" is 24.5 of its 44 wide: 0.56; the fade a few frames)


def resample(points, count=MORPH_POINTS):
    """The closed polyline POINTS ((x, y), ...: from its top, clockwise) as COUNT points evenly along it."""
    ring = list(points) + [points[0]]
    lengths = [math.dist(a, b) for a, b in zip(ring, ring[1:])]
    total = sum(lengths) or 1.0
    found, k, walked = [], 0, 0.0
    for j in range(count):
        target = total * j / count
        while k < len(lengths) - 1 and walked + lengths[k] < target:
            walked += lengths[k]
            k += 1
        g = (target - walked) / lengths[k] if lengths[k] else 0.0
        (ax, ay), (bx, by) = ring[k], ring[k + 1]
        found.append((ax + (bx - ax) * g, ay + (by - ay) * g))
    return found


def resample_corners(points, count=MORPH_POINTS):
    """As resample(), for an outline of N corners from from_top(): COUNT / N points on each side, whatever its
    length, so that its corners land on the square's corners in the morph (none cut off: review 7)."""
    sides = len(points) - 1
    ring = list(points) + [points[0]]
    shares = [count // sides // 2] + [count // sides] * (sides - 1)
    shares.append(count - sum(shares))
    found = []
    for (a, b), share in zip(zip(ring, ring[1:]), shares):
        found += [(a[0] + (b[0] - a[0]) * j / share, a[1] + (b[1] - a[1]) * j / share) for j in range(share)]
    return found


def from_top(corners):
    """A closed outline through CORNERS (any order around their middle), from its top edge's middle, clockwise."""
    cx = sum(x for x, _ in corners) / len(corners)
    cy = sum(y for _, y in corners) / len(corners)
    ordered = sorted(corners, key=lambda c: math.atan2(c[1] - cy, c[0] - cx))
    edges = [(ordered[k], ordered[(k + 1) % len(ordered)]) for k in range(len(ordered))]
    top = min(range(len(edges)), key=lambda k: edges[k][0][1] + edges[k][1][1])
    (ax, ay), (bx, by) = edges[top]
    start = ((ax + bx) / 2, (ay + by) / 2)
    rest = ordered[top + 1:] + ordered[:top + 1]
    return [start] + rest


def mark_square(cx, cy, size):
    """The mark's brackets closed into a square (their middle lines; MARK_PATHS with ARM 1): its corners."""
    k = size / 84.0
    return [(cx + (x - 60) * k, cy + (y - 60) * k) for x, y in ((24, 22), (96, 22), (96, 98), (24, 98))]


def stroke(color, width, cap=Qt.PenCapStyle.RoundCap):
    pen = QPen(color, width)
    pen.setCapStyle(cap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    return pen


def glow(p, centre, radius, color, strength):
    if strength <= 0.01 or radius <= 0:
        return
    gradient = QRadialGradient(centre, radius)
    gradient.setColorAt(0, faded(color, strength))
    gradient.setColorAt(0.45, faded(color, strength * 0.35))
    gradient.setColorAt(1, faded(color, 0))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(gradient)
    p.drawEllipse(centre, radius, radius)


def soft_shadow(p, rect, radius, pal, strength=1.0, spread=26.0, drop=10.0):
    """A soft shadow under ROUNDED RECT, from a few widening layers."""
    p.setPen(Qt.PenStyle.NoPen)
    layers = 10  # stacked, the layers fall off smoothly: dense near the shape, thin at the edge
    p.setBrush(faded(pal.shadow, pal.shadow.alphaF() * strength * 1.6 / layers))
    for k in range(layers):
        grow = spread * (k + 1) / layers - spread * 0.35
        r = rect.adjusted(-grow, -grow + drop * 0.6, grow, grow + drop)
        p.drawRoundedRect(r, max(1.0, radius + grow), max(1.0, radius + grow))


_grain = []


def grain():
    """A small tile of noise around mid-grey (made once): laid over in soft light, it leaves the colours as they are
    on average and breaks the soft gradients' bands."""
    if not _grain:
        import random
        rng = random.Random(7)
        image = QImage(96, 96, QImage.Format.Format_ARGB32_Premultiplied)
        for y in range(96):
            for x in range(96):
                v = rng.randrange(96, 161)
                image.setPixel(x, y, (255 << 24) | (v << 16) | (v << 8) | v)
        _grain.append(QPixmap.fromImage(image))
    return _grain[0]


def vignette(width, height, pal, inner=0.55, dark=90, light=14):
    """A gradient darkening the corners of a WIDTH x HEIGHT area a little."""
    gradient = QRadialGradient(QPointF(width / 2, height / 2), math.hypot(width, height) * 0.62)
    gradient.setColorAt(inner, QColor(0, 0, 0, 0))
    gradient.setColorAt(1, QColor(0, 0, 0, dark if pal.dark else light))
    return gradient


def draw_text(p, item, color, dx=0.0, dy=0.0):
    p.setFont(item.font)
    p.setPen(color)
    p.drawText(item.rect.translated(dx, dy), Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextDontClip, item.text)


class Renderer:
    """Draws scenes for one palette; keeps the background of the last size in pixmaps. This one draws the classic
    intro; the others (intro_glass.py, ...) are its subclasses with their own TIMELINE, LAYOUT, background and
    story (paint_story), sharing everything else."""
    TIMELINE = T
    LAYOUT = Layout

    def __init__(self, mode=None, font=None):
        self.pal = Palette(mode)
        self.font = font
        self.key = None
        self.layout = self.background = None
        self.layer = {}  # buffers for the moments something fades as one (released after them)
        self.sprites, self.scale, self.ratio = {}, 1.0, 1.0
        self.versions = {}  # latest(): the version of each named pixmap kept
        self.text_cache = {}  # text(): texts painted once, at this size

    def prepare(self, width, height, ratio=1.0):
        key = (int(width), int(height), round(ratio, 3))
        if key != self.key:
            self.key = key
            self.layout = self.LAYOUT(width, height, self.font)
            self.scale, self.ratio = self.layout.s * ratio, ratio
            self.sprites, self.versions, self.text_cache = {}, {}, {}
            self.background = self.paint_layer(width, height, ratio, self.paint_background)
            self.layer = {}
        return self.layout

    # -- sprites: glows and shadows, painted once at the window's resolution and reused --

    def sprite(self, key, size, draw):
        """The pixmap KEY of SIZE (stage units) at the current resolution, painted by DRAW(painter) once."""
        found = self.sprites.get(key)
        if found is None:
            if len(self.sprites) > 256:
                self.sprites.clear()
            scale = self.scale
            found = QPixmap(QSize(max(1, math.ceil(size.width() * scale)), max(1, math.ceil(size.height() * scale))))
            found.fill(Qt.GlobalColor.transparent)
            painter = QPainter(found)
            try:
                painter.setRenderHint(QPainter.RenderHint.Antialiasing)
                painter.scale(scale, scale)
                draw(painter)
            finally:
                painter.end()
            self.sprites[key] = found
        return found

    def glow(self, p, centre, radius, color, strength):
        """A soft radial glow of COLOR around CENTRE (stage units), STRENGTH its opacity."""
        if strength <= 0.01 or radius <= 0:
            return
        color = QColor(color)
        step = max(1, round(radius * self.scale / 6))  # sizes in steps: a few sprites serve every frame
        nominal = max(4.0, round(radius * self.scale / step) * step / self.scale)
        pixmap = self.sprite(("glow", color.rgb(), round(nominal * self.scale)), QSizeF(2 * nominal, 2 * nominal),
                             lambda q: glow(q, QPointF(nominal, nominal), nominal, color, 1.0))
        p.save()
        p.setOpacity(p.opacity() * T.clamp(strength))
        self.blit(p, QRectF(centre.x() - nominal, centre.y() - nominal, 2 * nominal, 2 * nominal), pixmap)
        p.restore()

    def shadow(self, p, rect, radius, strength=1.0, spread=26.0, drop=10.0, size=None):
        """A soft shadow under the rounded RECT; SIZE (default: RECT's) is the shape it is made for, then
        stretched to RECT (the sandbox while it opens)."""
        size = size or rect.size()
        margin = spread + drop + 2
        outer = QSizeF(size.width() + 2 * margin, size.height() + 2 * margin)
        key = ("shadow", round(size.width(), 1), round(size.height(), 1), radius, strength, spread, drop)
        pixmap = self.sprite(key, outer, lambda q: soft_shadow(q, QRectF(margin, margin, size.width(), size.height()),
                                                               radius, self.pal, strength, spread, drop))
        sx, sy = rect.width() / size.width(), rect.height() / size.height()
        target = QRectF(rect.left() - margin * sx, rect.top() - margin * sy, outer.width() * sx, outer.height() * sy)
        self.blit(p, target, pixmap)

    def blit(self, p, target, pixmap):
        """PIXMAP into TARGET (in P's units): pixel for pixel when it has that size there (the fast way),
        else scaled smoothly."""
        transform = p.worldTransform()
        simple = (QTransform.TransformationType.TxNone, QTransform.TransformationType.TxTranslate,
                  QTransform.TransformationType.TxScale)
        if transform.type() in simple:
            mapped = transform.mapRect(target)
            ratio = self.ratio
            if abs(mapped.width() * ratio - pixmap.width()) <= 1.01 and \
                    abs(mapped.height() * ratio - pixmap.height()) <= 1.01:
                p.save()
                p.resetTransform()
                pixmap.setDevicePixelRatio(ratio)
                p.drawPixmap(QPointF(round(mapped.x() * ratio) / ratio, round(mapped.y() * ratio) / ratio), pixmap)
                pixmap.setDevicePixelRatio(1.0)
                p.restore()
                return
        p.save()
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.drawPixmap(target, pixmap, QRectF(pixmap.rect()))
        p.restore()

    @staticmethod
    def paint_layer(width, height, ratio, draw):
        pixmap = QPixmap(QSize(max(1, round(width * ratio)), max(1, round(height * ratio))))
        pixmap.setDevicePixelRatio(ratio)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            draw(painter, width, height)
        finally:
            painter.end()
        return pixmap

    def paint_background(self, p, width, height):
        """The ground every intro shares (paint_base), the intro's own layer over it (paint_backdrop), the grain."""
        self.paint_base(p, width, height)
        self.paint_backdrop(p, width, height)
        self.paint_grain(p, width, height)

    def paint_base(self, p, width, height):
        """The ink (or paper) gradient, a teal light in the stage's middle, the corners a little darker."""
        pal, L = self.pal, self.layout
        gradient = QLinearGradient(0, 0, 0, height)
        gradient.setColorAt(0, pal.bg)
        gradient.setColorAt(1, pal.bg_bottom)
        p.fillRect(QRectF(0, 0, width, height), gradient)
        centre = QPointF(L.ox + T.WIDTH / 2 * L.s, L.oy + T.HEIGHT / 2 * L.s)
        glow(p, centre, max(width, height) * 0.55, pal.accent, pal.glow * 0.5)
        p.fillRect(QRectF(0, 0, width, height), vignette(width, height, pal))

    def paint_backdrop(self, p, width, height):
        """This intro's own layer of the background: a fine dot grid."""
        self.paint_grid(p, width, height)

    def paint_grain(self, p, width, height):
        p.save()
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SoftLight)
        p.setOpacity(0.4 if self.pal.dark else 0.3)
        p.drawTiledPixmap(QRectF(0, 0, width, height), grain())
        p.restore()

    def paint_grid(self, p, width, height):
        """A fine dot grid, strongest in the middle."""
        pal, L = self.pal, self.layout
        step = 40 * L.s
        if step < 8:
            return
        dot = max(0.9, 1.25 * L.s)
        cx, cy = width / 2, height / 2
        reach = math.hypot(width, height) * 0.55
        p.setPen(Qt.PenStyle.NoPen)
        base = 0.16 if pal.dark else 0.13
        x0 = (cx % step) - step
        y0 = (cy % step) - step
        y = y0
        while y < height + step:
            x = x0
            while x < width + step:
                strength = max(0.0, 1 - math.hypot(x - cx, y - cy) / reach) ** 1.3
                if strength > 0.02:
                    p.setBrush(faded(pal.fg, base * strength))
                    p.drawEllipse(QPointF(x, y), dot, dot)
                x += step
            y += step

    # -- a frame --

    def paint(self, p, width, height, s, ratio=1.0):
        """Draw scene S (intro_timeline.scene) into a WIDTH x HEIGHT area of painter P."""
        L = self.prepare(width, height, ratio)
        base = s["fade"] * s["enter"]
        if base <= 0.002:
            return
        if base < OPAQUE_FROM:  # fading in or out: drawn as one layer, so that its parts do not show through, and it
            # dissolves into the app as it is, the title card standing still
            frame = self.buffer("frame", ratio)
            painter = QPainter(frame)
            try:
                self.paint_frame(painter, L, s, ratio)
            finally:
                painter.end()
            p.save()  # (only its opacity changes: a scaled copy would stand beside the card, out of register)
            p.setOpacity(base)
            p.drawPixmap(0, 0, frame)
            p.restore()
        else:
            self.layer.pop("frame", None)
            self.paint_frame(p, L, s, ratio)

    def buffer(self, name, ratio):
        """A transparent pixmap of the window's size, kept for the next frames."""
        if name not in self.layer:
            self.layer[name] = QPixmap(self.background.size())
            self.layer[name].setDevicePixelRatio(ratio)
        self.layer[name].fill(Qt.GlobalColor.transparent)
        return self.layer[name]

    def paint_frame(self, p, L, s, ratio):
        width, height = L.width, L.height
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.drawPixmap(0, 0, self.background)
        self.paint_under(p, L, s)
        scene = 1 - s["recede"]
        if not 0 < s["recede"] < 1:
            self.layer.pop("story", None)
        if scene > 0.003:
            # While it recedes, the story is drawn into a layer that fades as one.
            target = p
            if s["recede"] > 0:
                target = QPainter(self.buffer("story", ratio))
                target.setRenderHint(QPainter.RenderHint.Antialiasing)
                target.setRenderHint(QPainter.RenderHint.TextAntialiasing)
            try:
                target.save()
                if s["recede"] > 0 and not s["reduced"]:  # (reduced motion: it only fades)
                    k = 1 - 0.035 * s["recede"]
                    centre = QPointF(width / 2, height / 2)
                    target.translate(centre)
                    target.scale(k, k)
                    target.translate(-centre - QPointF(0, 14 * L.s * s["recede"]))
                self.paint_story(target, L, s)
                if s.get("story_mark"):
                    self.paint_mark(target, L, s["story_mark"], dict(s, recede=0.0))
                target.restore()
            finally:
                if target is not p:
                    target.end()
            if target is not p:
                p.setOpacity(scene)
                p.drawPixmap(0, 0, self.layer["story"])
        p.setOpacity(1.0)
        self.paint_bridge(p, L, s)
        if s["recede"] > 0:
            if s["reduced"]:
                p.setOpacity(s.get("title_alpha", s["recede"]))
            self.paint_title(p, L, s)
            p.setOpacity(1.0)
        self.paint_mark(p, L, s["mark"], s)
        self.paint_chrome(p, L, s, 1.0)
        p.restore()

    def paint_bridge(self, p, L, s):
        """The intro's own shape turning into the mark (over the receding story; none here: the mark flies)."""

    def agent_into_mark(self, p, L, at, scale, g, mark, light=1.0, alpha=1.0, cursor=True, here=False):
        """The agent (its tile at AT, stage units, SCALE) G (0..1) of the way into the title card's mark (MARK: its
        state): its "ai" and its cursor travel and grow into the mark's own (the agent becomes the mark), the tile
        closing in under them over the first 30 % (shrinking, fading only when small: a dark tile fading on a light
        ground passed through grey - review 8; never smaller than its letters while it shows - review 9: tile_closing).
        The letters stay until the mark's rise, the cursor - solid - until the mark's is typed (CURSOR false: none
        until then, a stopped agent). ALPHA: the whole, as it lifts off a fading scene. HERE: AT is where its
        letters' middle is now (the caller moves them), not where the tile started."""
        mx, my, size = T.MARK_TITLE
        k = (62.7 - 60) / 84 * AGENT_MARK  # (the tile's letters sit this much above its middle, at scale 1)
        grown = T.lerp(scale, size / AGENT_MARK, g)
        centre = QPointF(at) if here else QPointF(T.lerp(at.x(), mx, g), T.lerp(at.y() - k * scale, my, g))
        self.stage(p, L)
        p.setOpacity(p.opacity() * alpha)
        tile, opacity = tile_closing(g)
        if not self.pal.dark:  # (on paper in one step: a dark tile half gone is grey - review 10)
            opacity = 1.0 if opacity >= 0.5 else 0.0
        if opacity > 0:
            p.save()
            p.setOpacity(p.opacity() * opacity)
            self.agent_tile(p, centre + QPointF(0, k * grown), grown * tile, 0.0, 0.0, 0.0, 0.0, light * opacity,
                            letters=False)
            p.restore()
        _left, _right, letters, underline = mark_paths(centre.x(), centre.y(), AGENT_MARK * grown)
        p.setPen(Qt.PenStyle.NoPen)
        word = 1 - mark["shield"]
        if word > 0:
            p.save()
            p.setOpacity(p.opacity() * word)
            p.setBrush(mix(QColor(SCHEME["dark"]["accent"]), self.pal.teal, g))
            p.drawPath(letters)
            p.restore()
        if mark["tick"] < 1 and cursor:
            p.setBrush(mix(QColor(SCHEME["dark"]["gold"]), self.pal.gold, g))
            p.drawPath(underline)
        p.restore()

    def morph(self, p, L, outline, g, colour, width, alpha=1.0, shape=None, square=None, floor=1.0):
        """OUTLINE (a closed polyline from its top, clockwise; stage units) turned G (0..1) of the way into the mark's
        closed square on the title card: its points (SHAPE of the way, if given), its colour (to the mark's ink),
        its line (to the brackets' width). At 1 it is that square exactly (the mark goes on from there).
        SQUARE: the square's corners to morph towards (default: the title card's; an outline moving there itself
        passes one beside it, so that its shape and its place change apart). FLOOR (0..1): how much of the
        outline's bottom edge is drawn (0: its arc only, open - a dome standing on the horizon has no floor line)."""
        x, y, size = T.MARK_TITLE
        square = square or mark_square(x, y, size)
        self.stage(p, L)
        p.setOpacity(p.opacity() * alpha)
        pen = QPen(mix(colour, self.pal.ink, g), T.lerp(width, bracket_width(size), g))
        pen.setCapStyle(Qt.PenCapStyle.SquareCap)
        pen.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
        g = g if shape is None else shape
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        if g >= 0.999:
            p.drawPolygon(QPolygonF([QPointF(a, b) for a, b in square]))
        else:
            target = resample_corners(from_top(square))  # (its corners exact: the square is 72 x 76)
            here = resample(outline)
            points = [QPointF(T.lerp(a, c, g), T.lerp(b, d, g)) for (a, b), (c, d) in zip(here, target)]
            bottom = max(b for _, b in here)
            low = [k for k, (_, b) in enumerate(here) if abs(b - bottom) < 1e-6]
            if floor >= 1 or len(low) < 2 or low[-1] - low[0] != len(low) - 1:
                p.drawPolygon(QPolygonF(points))
            else:  # the arc, open; its floor (between the arc's feet) only FLOOR of the way
                first, last = low[0], low[-1]
                p.drawPolyline(QPolygonF(points[last:] + points[:first + 1]))
                if floor > 0:
                    p.setOpacity(p.opacity() * floor)
                    p.drawPolyline(QPolygonF(points[first:last + 1]))
        p.restore()

    def paint_under(self, p, L, s):
        """Under the story, over the background: what fades only partly as the title card comes (none here)."""

    def stage(self, p, L):
        p.save()
        p.translate(L.ox, L.oy)
        p.scale(L.s, L.s)

    def paint_mark(self, p, L, m, s):
        """The mark: its brackets drawing themselves, the letters rising into them, the cursor typed under them;
        a soft teal light behind it, a ring going out once it is complete, a glint on the cursor on the title card."""
        pal = self.pal
        if m["square"] <= 0 or m.get("alpha", 1.0) <= 0:
            return
        self.stage(p, L)
        p.setOpacity(p.opacity() * m.get("alpha", 1.0))
        cx, cy, size = m["x"], m["y"], m["size"]
        left, right, letters, cursor = mark_paths(cx, cy, size, m.get("arm", 0.0))
        self.glow(p, QPointF(cx, cy), size * 1.25, pal.teal, pal.glow * (0.8 * m["glow"] + 0.55 * s["recede"] *
                                                                    (1 - m["header"])))
        pen = QPen(pal.ink, max(bracket_width(size), 1.4))
        pen.setCapStyle(Qt.PenCapStyle.FlatCap)
        pen.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        f = m["square"]
        p.drawPath(partial(left, f, 48))
        p.drawPath(partial(right, f, 48))
        rise = T.ease_out_cubic(m["shield"])
        if rise > 0:  # the letters: fading in, rising a little, growing to their size
            p.save()
            p.setOpacity(p.opacity() * rise)
            k = 0.9 + 0.1 * rise
            p.translate(cx, cy + (1 - rise) * size * 0.06)
            p.scale(k, k)
            p.translate(-cx, -cy)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(pal.teal)
            p.drawPath(letters)
            p.restore()
        if m["tick"] > 0:  # the cursor, typed from the left
            box = cursor.boundingRect()
            p.save()
            p.setClipRect(QRectF(box.left() - 1, box.top() - 1, box.width() * m["tick"] + 2, box.height() + 2))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(pal.gold)
            p.drawPath(cursor)
            p.restore()
            if 0 < m["sweep"] < 1:  # a glint passing over it
                self.glow(p, box.center(), size * 0.32, pal.gold,
                          0.55 * (1.0 if pal.dark else 0.45) * math.sin(math.pi * m["sweep"]))  # (on paper: no
                # peach smudge - review 9)
        if 0 < m["ring"] < 1:  # ... and a ring going out when it is complete
            f = T.ease_out_cubic(m["ring"])
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(faded(pal.teal, 0.45 * (1 - f)), max(1.2, size * 0.012)))
            r = size * (0.6 + 0.55 * f)
            p.drawRoundedRect(QRectF(cx - r, cy - r, 2 * r, 2 * r), r * 0.3, r * 0.3)
        p.restore()

    def cached(self, p, key, area, draw):
        """What DRAW(painter, in stage units) paints in AREA, from a pixmap made once (for the parts that
        stand still)."""
        def paint(q):
            q.translate(-area.left(), -area.top())
            draw(q)
        pixmap = self.sprite(key, area.size(), paint)
        self.blit(p, QRectF(area.topLeft(), QSizeF(pixmap.width() / self.scale, pixmap.height() / self.scale)), pixmap)

    def text(self, p, font, text, colour, top_left):
        """TEXT in FONT and COLOUR, the top left of its box at TOP_LEFT (in P's units), from a pixmap painted once:
        at large sizes (a caption or the title on a 4K screen) Qt draws glyphs as paths, every frame anew."""
        colour = QColor(colour)
        key = (font.key(), font.letterSpacing(), text, colour.rgba())
        found = self.text_cache.get(key)
        if found is None:
            if len(self.text_cache) > 64:
                self.text_cache.clear()
            metrics = QFontMetricsF(font)
            pad = math.ceil(metrics.height() * 0.3)
            ratio = self.ratio
            pixmap = QPixmap(max(1, math.ceil((metrics.horizontalAdvance(text) + 2 * pad) * ratio)),
                             max(1, math.ceil((metrics.height() + 2 * pad) * ratio)))
            pixmap.setDevicePixelRatio(ratio)
            pixmap.fill(Qt.GlobalColor.transparent)
            painter = QPainter(pixmap)
            try:
                painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
                painter.setFont(font)
                painter.setPen(colour)
                painter.drawText(QPointF(pad, pad + metrics.ascent()), text)
            finally:
                painter.end()
            found = self.text_cache[key] = (pixmap, pad)
        pixmap, pad = found
        at = QPointF(top_left.x() - pad, top_left.y() - pad)
        if p.worldTransform().type() == QTransform.TransformationType.TxNone:  # on whole device pixels: sharp
            at = QPointF(round(at.x() * self.ratio) / self.ratio, round(at.y() * self.ratio) / self.ratio)
            p.drawPixmap(at, pixmap)
        else:
            p.save()
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            p.drawPixmap(at, pixmap)
            p.restore()

    def ground(self):
        """The colour mostly behind the story (solid() mixes over it)."""
        return self.pal.bg

    def solid(self, colour, alpha):
        """COLOUR at ALPHA over ground(), as an opaque colour: Qt's raster engine strokes an opaque antialiased line
        many times faster than a translucent one (for lines over about that colour)."""
        return mix(self.ground(), colour, T.clamp(alpha))

    def latest(self, p, name, version, area, draw):
        """As cached(), for a part that changes now and then (VERSION: what it shows): only its latest pixmap is
        kept."""
        old = self.versions.get(name)
        if old != version:
            self.sprites.pop((name, old), None)
            self.versions[name] = version
        self.cached(p, (name, version), area, draw)

    @staticmethod
    def texts(p, L, items, dx=0.0, dy=0.0):
        """Layout texts ((name, colour), ...) on P, which is in stage units; DX, DY: moved by that (pixels)."""
        p.save()
        p.scale(1 / L.s, 1 / L.s)
        p.translate(-L.ox, -L.oy)
        for name, colour in items:
            draw_text(p, L.texts[name], colour, dx=dx, dy=dy)
        p.restore()

    def paint_story(self, p, L, s):
        """The sandbox, the agent, its editor and allow-list, the gate, the destinations and the requests."""
        panel = s["panel"]
        if panel["alpha"] <= 0:
            self.paint_caption(p, L, s)
            return
        p.save()
        p.translate(s["pan"] * L.s, 0)  # the whole world: shapes and texts
        self.stage(p, L)
        px, py, pw, ph = T.PANEL
        f = panel["open"]
        inside = T.panel_contents(f) * panel["alpha"]  # (its contents come in as it opens: no empty box)
        labels = T.clamp(s["agent"]["label"]) * s["code"]["alpha"]
        clip = None  # (while it opens: its contents, laid out where they will be, cut to the panel as it is)
        if f >= 1 and panel["alpha"] >= 1 and labels >= 1:  # it stands still from here on
            margin = 60
            area = QRectF(px - margin, py - margin, pw + 2 * margin, ph + 2 * margin)
            self.cached(p, ("panel",), area, lambda q: self.paint_panel(q, L, QRectF(px, py, pw, ph), 26, 1.0, 1.0))
        else:
            rect, radius = self.panel_rect(s)
            if f < 1:
                clip = QPainterPath()
                clip.addRoundedRect(rect.adjusted(1, 1, -1, -1), radius, radius)
            p.save()
            p.setOpacity(p.opacity() * panel["alpha"])
            self.paint_panel(p, L, rect, radius, T.panel_contents(f), labels, clip)
            p.restore()
        # the header's name: once the sandbox is open, until the mark lifts out of the header
        mark = s.get("story_mark") or s["mark"]
        shown, come = panel["header"]
        label = shown * T.clamp((mark["header"] - 0.8) / 0.2) * panel["alpha"]
        if label > 0:
            p.save()
            p.setOpacity(p.opacity() * label)
            p.translate(-6 * (1 - come) * L.s, 0)
            self.texts(p, L, (("header", self.pal.fg),))
            p.restore()
        if inside > 0:
            p.save()
            p.setOpacity(p.opacity() * inside)
            if clip is not None:
                p.setClipPath(clip, Qt.ClipOperation.IntersectClip)
            self.paint_editor(p, s)
            self.paint_allow_hits(p, s)
            self.paint_joined(p, L, s)
            self.paint_lane(p, s)
            self.paint_agent(p, s)
            p.restore()
        self.paint_routes(p, s)
        self.paint_chips(p, L, s)
        self.paint_gate(p, L, s)
        self.paint_requests(p, s)
        self.paint_card(p, L, s)
        p.restore()
        p.restore()
        self.paint_caption(p, L, s)

    @staticmethod
    def panel_rect(s):
        """The sandbox's panel as it opens in scene S: (rect, corner radius), stage units, in the panned world. It
        grows out of a tile around the mark (the mark stays inside it on its way)."""
        px, py, pw, ph = T.PANEL
        mx, my, msize = T.MARK_BIG
        f = s["panel"]["open"]
        grown = msize * TILE_GROW
        start = QRectF(mx - s["pan"] - grown / 2, my - grown / 2, grown, grown)
        rect = QRectF(T.lerp(start.left(), px, f), T.lerp(start.top(), py, f), T.lerp(grown, pw, f),
                      T.lerp(grown, ph, f))
        return rect, T.lerp(grown * 0.22, 26, f)

    def paint_panel(self, p, L, rect, radius, inside, labels, clip=None):
        """The sandbox's still parts: its body and header, the editor's and the allow-list's boxes, their
        labels. INSIDE and LABELS (0..1) fade the contents and the labels in; CLIP: what they are cut to."""
        pal = self.pal
        self.shadow(p, rect, 26, 1.0, spread=40, drop=14, size=QSizeF(T.PANEL[2], T.PANEL[3]))
        fill = QLinearGradient(0, rect.top(), 0, rect.bottom())
        fill.setColorAt(0, mix(pal.surface, QColor("#ffffff"), 0.03 if pal.dark else 0))
        fill.setColorAt(1, pal.surface)
        p.setBrush(fill)
        p.setPen(QPen(pal.hairline, 1.4))
        p.drawRoundedRect(rect, radius, radius)
        if inside <= 0:
            return
        p.save()
        p.setOpacity(p.opacity() * inside)
        if clip is not None:
            p.setClipPath(clip, Qt.ClipOperation.IntersectClip)
        p.setPen(QPen(pal.hairline, 1.2))
        p.drawLine(QPointF(rect.left() + 1, rect.top() + T.HEADER), QPointF(rect.right() - 1, rect.top() + T.HEADER))
        dot = QPointF(rect.right() - 40, rect.top() + T.HEADER / 2)  # a calm status light: isolated
        self.glow(p, dot, 16, pal.ok, 0.35)
        p.setBrush(pal.ok)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(dot, 5, 5)
        for x, y, w, h in (T.CODE, T.ALLOW):
            p.setBrush(pal.editor)
            p.setPen(QPen(pal.hairline, 1.0))
            p.drawRoundedRect(QRectF(x, y, w, h), 14, 14)

        if labels > 0:
            p.setOpacity(p.opacity() * labels)
            x, y, w, h = T.ALLOW
            for k in range(2):  # the allow-list's entries, each with a tick
                self.allow_tick(p, k)
            self.texts(p, L, (("agent", pal.muted), ("allowlist", pal.muted), ("allow0", pal.fg), ("allow1", pal.fg)))
        p.restore()

    def allow_tick(self, p, k):
        pal = self.pal
        x, y, w, h = T.ALLOW
        centre = QPointF(x + 30, y + ROW[0] + k * ROW[1])
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(faded(pal.ok, 0.18))
        p.drawEllipse(centre, 9, 9)
        p.setPen(stroke(pal.ok, 2.2))
        p.setBrush(Qt.BrushStyle.NoBrush)
        tick = QPainterPath(centre + QPointF(-4, 0.2))
        tick.lineTo(centre + QPointF(-1.2, 3))
        tick.lineTo(centre + QPointF(4.2, -3))
        p.drawPath(tick)

    def paint_joined(self, p, L, s):
        """The approved host, joining the allow-list as its third entry (lit up as it comes)."""
        f = s.get("joined", 0.0)
        if f <= 0:
            return
        pal = self.pal
        x, y, w, h = T.ALLOW
        p.save()
        p.setOpacity(p.opacity() * f)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(faded(pal.ok, 0.16 * (1 - f) + 0.04))
        p.drawRoundedRect(QRectF(x + 10, y + ROW[0] - 16 + 2 * ROW[1], w - 20, 32), 8, 8)
        self.allow_tick(p, 2)
        self.texts(p, L, (("allow2", pal.fg),), dy=(1 - f) * 8 * L.s)
        p.restore()

    def paint_editor(self, p, s):
        pal = self.pal
        area = QRectF(*T.CODE)  # its box: paint_panel
        code = s["code"]
        if code["alpha"] <= 0:
            return
        p.save()
        p.setOpacity(p.opacity() * code["alpha"])
        base = p.opacity()
        inner = area.adjusted(18, 10, -18, -10)
        clip = QPainterPath()
        clip.addRoundedRect(area.adjusted(1, 1, -1, -1), 13, 13)
        p.setClipPath(clip)
        step = inner.height() / T.CODE_VISIBLE
        done = code["lines"]
        scroll = max(0.0, done + 1 - T.CODE_VISIBLE) * step
        colours = (pal.accent, pal.ok, pal.warn, pal.muted)
        p.setPen(Qt.PenStyle.NoPen)
        first = max(0, int(scroll / step) - 1)
        caret = None
        for line in range(first, int(done) + 1):
            typed = T.clamp(done - line)
            if typed <= 0:
                break
            top = inner.top() + step / 2 - 4.5 + line * step - scroll
            if top < area.top() + 2:
                continue
            p.setOpacity(base * T.clamp((top - inner.top()) / 18))  # lines scroll out softly at the top
            seed = (line * 2654435761) & 0xFFFFFFFF
            indent = 30 + (0, 1, 2, 2, 1, 2, 3, 2, 1, 0)[line % 10] * 22
            tokens = 1 + seed % 3
            p.setBrush(pal.line)  # the gutter's line number
            p.drawRoundedRect(QRectF(inner.left(), top + 1.5, 8 + (line % 3) * 3, 6), 3, 3)
            xx = inner.left() + indent
            total = 0.0
            widths = []
            for t in range(tokens):  # (each inside the editor: none cut flat at its edge)
                width = min(26 + ((seed >> (t * 7)) % 90), inner.right() - xx - total)
                if width < 12:
                    break
                widths.append(width)
                total += width + 10
            shown = total * typed
            for t, width in enumerate(widths):
                visible = min(width, shown)
                if visible <= 0:
                    break
                colour = colours[(seed >> (t * 5 + 3)) % 4] if t else pal.accent if line % 3 else pal.muted
                p.setBrush(faded(colour, 0.85 if t else 0.95))
                p.drawRoundedRect(QRectF(xx, top, visible, 9), 4.5, 4.5)
                xx += width + 10
                shown -= width + 10
            if typed < 1:
                caret = QPointF(inner.left() + indent + total * typed + 3, top - 4)
        p.setOpacity(base)
        if caret is not None and code["caret"]:
            p.setBrush(pal.gold)
            p.drawRoundedRect(QRectF(caret.x(), caret.y(), 2.5, 17), 1, 1)
        p.restore()

    def paint_allow_hits(self, p, s):
        """An entry of the allow-list lights up while the proxy lets its request pass."""
        pal = self.pal
        x, y, w, h = T.ALLOW
        allowed = [i for i, r in enumerate(T.REQUESTS) if r[1] == "allow"]
        for k, index in enumerate(allowed):
            if not s["requests"]:
                return
            request = s["requests"][index]
            since = s["t"] - request["at_gate"]
            if 0 <= since < 0.6:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(faded(pal.ok, 0.16 * (1 - since / 0.6)))
                p.drawRoundedRect(QRectF(x + 10, y + ROW[0] - 16 + k * ROW[1], w - 20, 32), 8, 8)

    def paint_lane(self, p, s):
        """The way out: from the agent to the gate, a faint dashed line."""
        pal = self.pal
        if s["gate"]["in"] <= 0:
            return
        ax, ay, ar = T.AGENT
        gx, gy = T.GATE
        pen = QPen(faded(pal.line, 0.9 * T.clamp(s["gate"]["in"])), 1.6)
        pen.setDashPattern([3, 4])
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.drawLine(QPointF(ax + ar + 14, ay), QPointF(gx - T.GATE_SIZE[0] / 2 - 4, gy))

    def paint_agent(self, p, s):
        """The agent: the mark's tile ("ai", its cursor blinking), an orbit; a pulse to the editor for each line it
        starts, leaning towards it."""
        pal = self.pal
        a = s["agent"]
        if a["in"] <= 0:
            return
        ax, ay, ar = T.AGENT
        target = QPointF(T.CODE[0] - 6, T.CODE[1] + T.CODE[3] - 26)
        start = QPointF(ax + 26, ay - 26)
        for f in a.get("pulses", ()):  # a light running from the agent to the line it types
            point = start + (target - start) * f
            self.glow(p, point, 16, pal.accent, 0.5 * (1 - f * 0.6))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(faded(pal.accent, 1 - 0.5 * f))
            p.drawEllipse(point, 3.2, 3.2)
        self.agent_tile(p, QPointF(ax, ay), a["in"], a.get("blink", 1.0), a.get("tilt", 0.0), ar, a["spin"],
                        0.6 + 0.4 * a["pulse"])

    def agent_tile(self, p, centre, scale, blink=1.0, tilt=0.0, orbit=50.0, spin=0.0, light=1.0, letters=True,
                   body=True):
        """The agent, in every intro: the mark's own tile (44 units, the dark ground, a teal "ai", the gold cursor
        blinking under it), a thin orbit (ORBIT: its radius; 0: none) with three dots at SPIN, a soft light
        (LIGHT); SCALE its size (it springs in), TILT (radians) leaning it. LETTERS false: the tile alone (its "ai"
        and cursor drawn apart: agent_into_mark); BODY false: its light and orbit alone (the tile gone on)."""
        pal = self.pal
        if scale <= 0:
            return
        p.save()
        p.translate(centre)
        p.scale(scale, scale)
        self.glow(p, QPointF(0, 0), 64, pal.accent, pal.glow * light)
        if orbit > 0:
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(faded(pal.accent, 0.35), 1.0))
            p.drawEllipse(QPointF(0, 0), orbit, orbit)
            p.setPen(Qt.PenStyle.NoPen)
            for k in range(3):
                angle = spin + k * 2 * math.pi / 3
                p.setBrush(faded(pal.accent, 0.9 - k * 0.25))
                p.drawEllipse(QPointF(math.cos(angle) * orbit, math.sin(angle) * orbit), 3.2 - k * 0.6,
                              3.2 - k * 0.6)
        if not body:
            p.restore()
            return
        p.rotate(math.degrees(tilt))
        tile = QRectF(-22, -22, 44, 44)
        self.shadow(p, tile, 12, 0.8, spread=14, drop=5)
        p.setBrush(pal.tile)
        p.setPen(QPen(QColor(SCHEME["dark"]["hairline"]), 1.0))
        p.drawRoundedRect(tile, 12, 12)
        if not letters:
            p.restore()
            return
        size = AGENT_MARK  # the mark at this size: its letters about 24 wide
        k = size / 84
        _, _, letters, cursor = mark_paths(0, -(62.7 - 60) * k, size)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(SCHEME["dark"]["accent"]))
        p.drawPath(letters)
        if blink > 0:
            p.setOpacity(p.opacity() * blink)
            p.setBrush(QColor(SCHEME["dark"]["gold"]))
            p.drawPath(cursor)
        p.restore()

    @staticmethod
    def route(index):
        gx, gy = T.GATE
        end = QPointF(T.CHIP[0] - 6, T.CHIP_Y[index])
        path = QPainterPath(QPointF(gx + T.GATE_SIZE[0] / 2, gy))
        path.cubicTo(QPointF(gx + 110, gy), QPointF(end.x() - 110, end.y()), end)
        return path

    def paint_routes(self, p, s):
        pal = self.pal
        if s["routes"] <= 0:
            return
        p.setBrush(Qt.BrushStyle.NoBrush)
        for index, request in enumerate(s["requests"]):
            path = partial(self.route(index), s["routes"], 48)
            colour, width, dashed = pal.line, 1.6, False
            if request["badge"] > 0:
                colour = mix(pal.line, pal.bad if request["verdict"] == "block" else pal.ok, request["badge"] * 0.85)
                width = 1.6 + 0.6 * request["badge"]
                dashed = request["verdict"] == "block"
            pen = QPen(colour, width)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            if dashed:
                pen.setDashPattern([2, 4])
            p.setPen(pen)
            p.drawPath(path)

    def chip(self, p, L, index, dx=0.0):
        """Destination INDEX as it stands before its request is decided."""
        pal = self.pal
        cx, cw, ch = T.CHIP
        rect = QRectF(cx + dx, T.CHIP_Y[index] - ch / 2, cw, ch)
        self.chip_body(p, rect)
        self.texts(p, L, ((f"host{index}", pal.fg),), dx=dx * L.s)

    def chip_body(self, p, rect):
        """A chip (every intro's: 44 high, radius 12) and its empty status disc."""
        pal = self.pal
        self.shadow(p, rect, T.CHIP_RADIUS, 0.6, spread=14, drop=5)
        p.setBrush(pal.surface)
        p.setPen(QPen(pal.hairline, 1.0))
        p.drawRoundedRect(rect, T.CHIP_RADIUS, T.CHIP_RADIUS)
        pen = QPen(pal.line, 1.4)
        pen.setDashPattern([2, 3])
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(QPointF(rect.left() + 26, rect.center().y()), T.CHIP_DISC - 1, T.CHIP_DISC - 1)

    def chip_status(self, p, rect, request):
        """A chip's status once decided: its border in the status colour, the disc with its glyph."""
        pal = self.pal
        if request["badge"] <= 0:
            return
        colour = pal.bad if request["verdict"] == "block" else pal.ok
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(faded(colour, 0.55 * request["badge"]), 1.0))
        p.drawRoundedRect(rect, T.CHIP_RADIUS, T.CHIP_RADIUS)
        self.paint_badge(p, QPointF(rect.left() + 26, rect.center().y()), request)

    def paint_chips(self, p, L, s):
        cx, cw, ch = T.CHIP
        arrived = all(shown >= 1 for shown in s["chips"])
        if arrived:
            top, bottom = T.CHIP_Y[0] - ch / 2 - 30, T.CHIP_Y[-1] + ch / 2 + 30
            area = QRectF(cx - 30, top, cw + 60, bottom - top)
            self.cached(p, ("chips",), area, lambda q: [self.chip(q, L, k) for k in range(len(T.REQUESTS))])
        for index, shown in enumerate(s["chips"]):
            if shown <= 0:
                continue
            request = s["requests"][index]
            p.save()
            if shown < 1:
                p.setOpacity(p.opacity() * shown)
                self.chip(p, L, index, (1 - shown) * 24)
            elif not arrived:  # come in while the others still come
                self.chip(p, L, index)
            self.chip_status(p, QRectF(cx, T.CHIP_Y[index] - ch / 2, cw, ch), request)
            p.restore()

    def paint_badge(self, p, centre, request):
        pal = self.pal
        f = request["badge"]
        if f <= 0:
            return
        colour = pal.bad if request["verdict"] == "block" else pal.ok
        radius = T.CHIP_DISC * T.spring(f)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(colour)
        p.drawEllipse(centre, radius, radius)
        if request["verdict"] == "block":
            self.paint_lock(p, centre, radius / 13, pal.on(colour))
        else:
            tick = QPainterPath(centre + QPointF(-5.0, 0.3))
            tick.lineTo(centre + QPointF(-1.4, 3.9))
            tick.lineTo(centre + QPointF(5.3, -3.8))
            p.setPen(stroke(pal.on(colour), 2.4))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(partial(tick, T.clamp(f * 1.6), 16))

    @staticmethod
    def paint_lock(p, centre, scale, colour):
        p.save()
        p.translate(centre)
        p.scale(scale, scale)
        p.setPen(stroke(colour, 2.0))
        p.setBrush(Qt.BrushStyle.NoBrush)
        shackle = QPainterPath(QPointF(-3.6, -1))
        shackle.lineTo(-3.6, -3.6)
        shackle.arcTo(QRectF(-3.6, -7.2, 7.2, 7.2), 180, -180)
        shackle.lineTo(3.6, -1)
        p.drawPath(shackle)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(colour)
        p.drawRoundedRect(QRectF(-5.8, -1.6, 11.6, 8.6), 2, 2)
        p.restore()

    def paint_gate(self, p, L, s):
        pal = self.pal
        g = s["gate"]
        if g["in"] <= 0:
            return
        p.save()
        p.setOpacity(p.opacity() * T.clamp(g["in"]))
        self.texts(p, L, (("proxy", pal.muted),))
        p.restore()
        gx, gy = T.GATE
        p.save()
        p.translate(gx, gy)
        p.scale(1.0, g["in"])
        colour, strength = pal.accent, 0.0
        for kind, value in g["flash"]:
            if value > strength:
                colour, strength = getattr(pal, kind), value
        self.glow(p, QPointF(0, 0), 70 + 30 * strength, colour, pal.glow * (0.3 + 0.9 * strength))
        self.gate_glyph(p, QPointF(0, 0), T.GATE_SIZE[1], g.get("pass", 0.0), colour, strength)
        for kind, value in g["flash"]:  # a ring widening from the gate
            if kind != "warn" and value > 0:
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(QPen(faded(getattr(pal, kind), value * 0.8), 1.5))
                r = 24 + (1 - value) * 46
                p.drawEllipse(QPointF(0, 0), r, r)
        p.restore()

    def gate_glyph(self, p, centre, height, light=0.0, colour=None, strength=0.0):
        """The proxy, in every intro: two bars (4 wide, 10 apart) and between them a thin slot lighting teal while a
        request passes (LIGHT), or in COLOUR as it flashes (STRENGTH)."""
        pal = self.pal
        p.save()
        p.translate(centre)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(faded(pal.fg, 0.7))
        for x in (-7.0, 3.0):
            p.drawRoundedRect(QRectF(x, -height / 2, 4, height), 2, 2)
        slot = mix(pal.accent, colour or pal.accent, strength)
        p.setBrush(faded(slot, 0.25 + 0.75 * max(light, strength)))
        p.drawRect(QRectF(-1, -height / 2 + 10, 2, height - 20))
        if light > 0.05:
            self.glow(p, QPointF(0, 0), 22, pal.accent, 0.6 * light)
        p.restore()

    def packet_at(self, request):
        ax, ay, ar = T.AGENT
        gx, gy = T.GATE
        u = request["u"]
        if u <= 1:
            stop = gx - (T.GATE_SIZE[0] / 2 + 16 if request["verdict"] != "allow" else 0)
            return QPointF(T.lerp(ax + ar + 14, stop, u), ay + (gy - ay) * u)
        return self.route(T.REQUESTS.index(next(r for r in T.REQUESTS if r[0] == request["host"]))) \
            .pointAtPercent(T.clamp(u - 1))

    def paint_requests(self, p, s):
        pal = self.pal
        for request in s["requests"]:
            if request["alpha"] <= 0:
                continue
            state = request["state"]
            colour = {"blocked": pal.bad, "waiting": pal.warn}.get(state, pal.accent if request["u"] <= 1 else pal.ok)
            if state == "waiting" or (request["verdict"] == "ask" and request["u"] > 1):
                colour = pal.warn if state == "waiting" else pal.ok
            point = self.packet_at(request) + QPointF(request["shake"] * 7, 26 * request.get("drop", 0.0))
            p.save()
            p.setOpacity(p.opacity() * request["alpha"])
            if state == "travel" or (state != "blocked" and 0 < request["u"] < 2 and state != "waiting"):
                u, low = request["u"], 1.0 if request["u"] > 1 else 0.0
                points = [self.packet_at(dict(request, u=max(low, u - 0.16 * k / 8))) for k in range(9)]
                for k in range(8):  # a comet's tail, fading out behind it
                    p.setPen(stroke(faded(colour, 0.5 * (1 - k / 8)), 5.0 * (1 - k / 10)))
                    p.drawLine(points[k], points[k + 1])
            pulse = 0.5 + 0.5 * math.sin(request["wait"] * 9) if state == "waiting" else 1.0
            self.glow(p, point, 26, colour, 0.55 * pulse)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(colour)
            p.drawRoundedRect(QRectF(point.x() - 11, point.y() - 6, 22, 12), 6, 6)
            if state == "blocked":
                lock = point + QPointF(0, -40)
                p.setBrush(pal.bad)
                p.drawEllipse(lock, 11, 11)
                self.paint_lock(p, lock, 11 / 13, pal.on(pal.bad))
            p.restore()

    def card_body(self, p, L):
        """The approval question's still parts: its shadow, body, question and Deny button."""
        pal = self.pal
        rect = QRectF(*T.CARD)
        self.shadow(p, rect, 16, 1.2, spread=30, drop=10)
        tip = T.PANEL[1] + T.PANEL[3] + T.CARD_TIP  # (pointing up at the gate's x, clear of the panel's corner)
        half = 0.7 * (rect.top() - tip)
        pointer = QPainterPath(QPointF(T.GATE[0] - half, rect.top() + 1))
        pointer.lineTo(T.GATE[0], tip)
        pointer.lineTo(T.GATE[0] + half, rect.top() + 1)
        pointer.closeSubpath()
        body = QPainterPath()
        body.addRoundedRect(rect, 16, 16)
        p.setBrush(pal.surface)
        p.setPen(QPen(mix(pal.hairline, pal.warn, 0.45), 1.3))
        p.drawPath(body.united(pointer))
        p.setPen(QPen(mix(pal.bg, pal.fg, 0.30), 1.0))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(QRectF(*Layout.button(0)).adjusted(0.5, 0.5, -0.5, -0.5), 9, 9)
        self.texts(p, L, (("ask", pal.fg), ("deny", faded(pal.fg, 0.85))))

    def paint_card(self, p, L, s):
        """The approval question: it pops up below the gate, Allow is pressed, it says yes and goes."""
        pal = self.pal
        a = s["approval"]
        alpha = T.clamp(a["in"]) * (1 - a["out"])
        if alpha <= 0:
            return
        dy = 14 * a["out"]
        p.save()
        p.setOpacity(p.opacity() * alpha)
        p.translate(0, dy)
        scale = 0.9 + 0.1 * max(0.0, a["in"])
        if abs(scale - 1) > 0.004:  # (texts stay on the fast path once it has settled)
            anchor = QPointF(T.GATE[0], T.CARD[1])
            p.translate(anchor)
            p.scale(scale, scale)
            p.translate(-anchor)
        x, y, w, h = T.CARD
        self.cached(p, ("card",), QRectF(x - 44, y - 44, w + 88, h + 88), lambda q: self.card_body(q, L))
        icon = QPointF(x + 36, y + 30)
        colour = pal.ok if a["done"] > 0 else pal.warn  # (swapped with a small pop: no colour in between)
        self.glow(p, icon, 26, colour, 0.35)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(colour)
        pop = 0.85 + 0.15 * T.ease_out_cubic(a["done"]) if a["done"] > 0 else 1.0
        p.drawEllipse(icon, 14 * pop, 14 * pop)
        ink = pal.on(colour)
        if a["done"] < 1:  # an hourglass while it waits
            p.save()
            p.setOpacity(p.opacity() * (1 - a["done"]))
            glass = QPainterPath(icon + QPointF(-5, -6))
            glass.lineTo(icon + QPointF(5, -6))
            glass.lineTo(icon + QPointF(-5, 6))
            glass.lineTo(icon + QPointF(5, 6))
            glass.closeSubpath()
            p.setBrush(ink)
            p.drawPath(glass)
            p.restore()
        if a["done"] > 0:
            tick = QPainterPath(icon + QPointF(-5.5, 0.3))
            tick.lineTo(icon + QPointF(-1.6, 4.3))
            tick.lineTo(icon + QPointF(5.8, -4.2))
            p.setPen(stroke(ink, 2.6))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(partial(tick, a["done"], 16))
        button = QRectF(*Layout.button(1))
        pressed = a["press"]
        p.save()
        if pressed > 0.004:
            p.translate(button.center())
            p.scale(1 - 0.06 * pressed, 1 - 0.06 * pressed)
            p.translate(-button.center())
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(mix(pal.accent, pal.accent_deep, 0.6 * pressed + 0.4 * a["done"]))
        p.drawRoundedRect(button, 9, 9)
        self.texts(p, L, (("allow", pal.on_accent),))
        p.restore()
        p.restore()

    def lines(self, p, item, colour, dy=0.0):
        """Text ITEM, each of its lines, DY pixels lower."""
        for line, rect in item.lines:
            self.text(p, item.font, line, colour, rect.topLeft() + QPointF(0, dy))

    def paint_caption(self, p, L, s):
        pal = self.pal
        caption = s["caption"]
        if caption is None:
            return
        p.save()
        p.setOpacity(p.opacity() * caption["alpha"])
        self.lines(p, L.texts[f"caption{caption['index']}"], pal.fg, caption["rise"] * 12 * L.s)
        p.restore()

    def word_glyphs(self, L):
        """The word mark's letters, each a path in window pixels with its colour: "sandbox" ink, "-ai" teal."""
        key = ("glyphs", L.width, L.height)
        if self.sprites.get(key) is None:
            from . import intro_wordmark as W
            box = L.texts["word"].rect
            k = WORD_SCALE * L.s
            move = QTransform()
            move.translate(box.left() - W.BOX[0] * k, box.top() - W.BOX[1] * k)
            move.scale(k, k)
            found = []
            for parts, colour in ((W.SANDBOX, self.pal.ink), (W.AI, self.pal.teal)):
                for glyph in letters(W.path(parts)):
                    found.append((move.map(glyph), colour))
            found.sort(key=lambda item: item[0].boundingRect().left())
            self.sprites[key] = found
        return self.sprites[key]

    def paint_title(self, p, L, s):
        """"sandbox-ai", letter by letter, the tagline and the agents' names."""
        pal = self.pal
        title = s["title"]
        glyphs = self.word_glyphs(L)
        p.save()
        p.setPen(Qt.PenStyle.NoPen)
        for index, (glyph, colour) in enumerate(glyphs):
            f = T.ease_out_cubic(T.clamp(title["word"] * 1.9 - index * 0.09))
            if f <= 0:
                continue
            p.save()
            p.setOpacity(p.opacity() * f)
            p.translate(0, (1 - f) * 18 * L.s)
            p.setBrush(colour)
            p.drawPath(glyph)
            p.restore()
        p.restore()
        tag = pal.muted if pal.dark else mix(pal.muted, pal.fg, TAG_INK)  # (5:1 on every title ground: review 9)
        agents = mix(pal.muted, pal.bg, 0.2) if pal.dark else mix(pal.muted, pal.fg, TAG_INK / 2)  # (4.5:1 at
        # least, on dusk's warm ground too: review 10, 2.9-3.4:1 on paper)
        for name, value, colour in (("tag", title["tag"], tag), ("agents", title["agents"], agents)):
            if value > 0:
                p.save()
                p.setOpacity(p.opacity() * value)
                self.lines(p, L.texts[name], colour, (1 - value) * 10 * L.s)
                p.restore()

    def paint_chrome(self, p, L, s, base):
        """The Skip button and a hairline of progress along the bottom."""
        pal = self.pal
        if s["skip"] <= 0:
            return
        p.save()
        p.setOpacity(base * s["skip"])
        pill = L.skip
        p.setBrush(faded(pal.surface, 0.85))
        p.setPen(QPen(pal.hairline, 1.0))
        p.drawRoundedRect(pill, pill.height() / 2, pill.height() / 2)
        draw_text(p, L.texts["skip"], pal.fg)
        key = L.texts["esc"]
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(pal.line, 1.0))
        p.drawRoundedRect(key.rect, 4, 4)
        p.setFont(key.font)
        p.setPen(pal.muted)
        p.drawText(key.rect, Qt.AlignmentFlag.AlignCenter, key.text)
        height = max(2.0, 2.5 * L.s)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(faded(pal.accent, 0.55))
        p.drawRect(QRectF(0, L.height - height, L.width * s["progress"], height))
        p.restore()


def renderer_class(which):
    """The Renderer of intro WHICH (intro_choice.IDS; unknown: the classic one)."""
    if which == "glass":
        from .intro_glass import GlassRenderer
        return GlassRenderer
    if which == "city":
        from .intro_city import CityRenderer
        return CityRenderer
    if which == "vault":
        from .intro_vault import VaultRenderer
        return VaultRenderer
    return Renderer


def render_image(width, height, t, mode=None, reduced=False, ratio=1.0, renderer=None, which="classic"):
    """Scene T of intro WHICH (or RENDERER's) as an image (for tests and stills)."""
    image = QImage(QSize(round(width * ratio), round(height * ratio)), QImage.Format.Format_ARGB32_Premultiplied)
    image.setDevicePixelRatio(ratio)
    image.fill(Qt.GlobalColor.transparent)
    renderer = renderer or renderer_class(which)(mode)
    painter = QPainter(image)
    try:
        renderer.paint(painter, width, height, renderer.TIMELINE.scene(t, reduced), ratio)
    finally:
        painter.end()
    return image


GIVE_BACK_MS = 1000  # after the intro's end: what its pictures took, given back to the system


def give_back_freed_memory():
    """Freed memory back to the system (True), where the C library keeps it otherwise: glibc keeps the heap a
    program freed for its next allocations - ~11 MiB after an intro's pictures. Elsewhere (macOS, musl) nothing."""
    if not sys.platform.startswith("linux"):
        return False
    try:
        import ctypes
        trim = ctypes.CDLL(None).malloc_trim
    except (OSError, AttributeError):  # (no glibc: musl has no malloc_trim)
        return False
    trim(0)
    return True


class Intro(QWidget):
    """Intro WHICH (intro_choice.IDS), over PARENT's whole area; `finished` when it ends or is skipped."""
    finished = Signal()

    def __init__(self, parent, reduced=None, which="classic"):
        super().__init__(parent)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(tr("Press Esc to skip"))
        self.which = which if which in intro_choice.IDS else "classic"
        self.reduced = reduced_motion() if reduced is None else reduced
        self.renderer = renderer_class(self.which)()
        self.timeline = self.renderer.TIMELINE
        self.duration = self.timeline.duration(self.reduced)
        self.clock, self.timer, self.over = QElapsedTimer(), QTimer(self), False
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.setInterval(16)  # about 60 frames a second; the scene follows the clock, not the frames
        self.timer.timeout.connect(self.tick)
        parent.installEventFilter(self)
        self.setGeometry(parent.rect())

    def start(self):
        self.show()
        self.raise_()
        self.setFocus(Qt.FocusReason.OtherFocusReason)
        self.clock.start()
        self.timer.start()

    def elapsed(self):
        return self.clock.elapsed() / 1000.0 if self.clock.isValid() else 0.0

    def tick(self):
        if self.elapsed() >= self.duration:
            self.skip()
        else:
            # While the intro covers the window whole (no fade): opaque - what is under it is not painted again at
            # every frame (the app's page beneath: ~2 s of CPU of a 9 s intro); not when a fade comes within
            # OPAQUE_AHEAD.
            self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, self.covers(self.elapsed()) and
                              self.covers(self.elapsed() + OPAQUE_AHEAD))
            self.update()

    def covers(self, t):
        """Whether the scene at T covers the window whole (Renderer.paint draws it without a fade: opaque)."""
        scene = self.timeline.scene(t, self.reduced)
        return scene["fade"] * scene["enter"] >= OPAQUE_FROM

    def skip(self):
        if self.over:
            return
        self.over = True
        self.timer.stop()
        parent = self.parent()
        if parent is not None:
            parent.removeEventFilter(self)
        self.hide()
        # (the window keeps this Intro to know it is over: its pictures - the background, layers, sprites and texts
        # at the window's size, ~16 MiB - go now, not with the window)
        self.renderer = None
        self.finished.emit()
        self.deleteLater()
        QTimer.singleShot(GIVE_BACK_MS, give_back_freed_memory)  # (once the widget is gone too)

    # -- events --

    def eventFilter(self, watched, event):  # noqa: N802 - follow the window's size
        if watched is self.parent() and event.type() == QEvent.Type.Resize:
            self.setGeometry(self.parent().rect())
        return False

    def keyPressEvent(self, event):  # noqa: N802 - any key skips it (a modifier alone does not)
        if event.key() in (Qt.Key.Key_Shift, Qt.Key.Key_Control, Qt.Key.Key_Alt, Qt.Key.Key_Meta,
                           Qt.Key.Key_AltGr, Qt.Key.Key_CapsLock):
            return super().keyPressEvent(event)
        self.skip()

    def mousePressEvent(self, event):  # noqa: N802
        self.skip()

    # -- drawing --

    def paintEvent(self, event):  # noqa: N802
        if self.over:
            return
        painter = QPainter(self)
        try:
            self.renderer.paint(painter, self.width(), self.height(),
                                self.timeline.scene(self.elapsed(), self.reduced), self.devicePixelRatioF())
        except Exception as error:  # noqa: BLE001 - a broken frame must never keep the app from the user
            applog.write(applog.entry(type(error), error, error.__traceback__, delivered="the intro: it stops"))
            QTimer.singleShot(0, self.skip)
        finally:
            painter.end()


def choose(settings, state=None):
    """The intro to play now (intro_choice.pick): the chosen one, or the next of the rotation after the one STATE
    (the window's state.json) says was played last; STATE keeps the choice for the next time."""
    last = state.get(intro_choice.STATE_KEY, "") if state is not None else None
    which = intro_choice.pick(settings, last)
    if state is not None:
        state.set(intro_choice.STATE_KEY, which)
    return which


def play(window, settings, force=False, state=None, which=None):
    """The intro over WINDOW, if wanted (see wanted()) or FORCEd (watched again); returns it, or None. WHICH (an
    id of intro_choice.IDS), else the one choose() picks."""
    if not force and not wanted(settings):
        return None
    intro = None
    try:
        intro = Intro(window, reduced_motion(settings), which or choose(settings, state))
        intro.start()
    except Exception as error:  # noqa: BLE001 - without the intro the app starts all the same
        applog.write(applog.entry(type(error), error, error.__traceback__, delivered="the intro: it is left out"))
        if intro is not None:
            intro.skip()
        return None
    return intro
