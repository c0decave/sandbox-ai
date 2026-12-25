"""The "Night city" intro (intro_city_timeline.py tells the story; this draws it, on intro.py's machinery).

A skyline of hosts at dusk (a far one in the cached background, the near towers rising), a glass dome on the left
with the agent, a decoy key and its canary inside, a beacon on its top - the proxy - and the requests flying as
light trails. Each tower is painted once into pixmaps (its body, its windows) and moved while it rises; once the
city stands, the whole skyline is one pixmap.
"""
from __future__ import annotations

import math
import random

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient

from . import intro_city_timeline as Y, intro_timeline as T
from .i18n import tr
from .intro import AGENT_MARK, Layout, Renderer, faded, glow, mark_square, mix, partial, stroke

CALM_BAND = (200.0, 0.5)  # the title card's ground: the sky runs into the ground this far under the horizon, into
# this much of the city's haze (review 9: its full peak sat right behind the tagline - 4.2:1)
GHOST_ALPHA = 0.25  # the running script's smear, at most
BIRD = (-40.0, -18.0)  # the canary, from the key: beside it, not on it (the take is the script and the key alone, the
# song the canary's own reaction - review 8)

def captions():
    return (tr("Your agent's sandbox sits beside the internet."),
            tr('Known hosts pass. New ones need approval.'),
            tr('A stolen decoy key never leaves.'))


def dome_path():
    cx, base, rx, ry = Y.DOME
    path = QPainterPath(QPointF(cx - rx, base))
    path.arcTo(QRectF(cx - rx, base - ry, 2 * rx, 2 * ry), 180, -180)
    return path


def dome_x(y):
    """Half the dome's width at height Y."""
    cx, base, rx, ry = Y.DOME
    return rx * math.sqrt(max(0.0, 1 - ((base - y) / ry) ** 2))


LABEL_RISE = 68.0  # a host's name: its centre this far above its tower's top (the antenna and its light below it)
PROPS = 1.6  # the key's beat told big enough to read: the key, the canary, the script
KEY_LABEL = 66.0  # the decoy key's name: this far above the key
SCRIPT = 2.0  # the script's size: the agent's (its diamond 44 units, as the agent's tile)
SCRIPT_LABEL = -(11 * SCRIPT + 20)  # the script's name: this far above it (inside the dome, clear of the key's)
LIFT = {}  # ... and some this much higher (clear of their neighbours)
KEY_AT, KEY_SCALE = QPointF(Y.KEY[0] + 30, Y.KEY[1] + 2), 2.0 * PROPS  # the decoy key on the floor ...
CARRIED, CARRIED_SCALE = QPointF(10, 24), 2.2  # ... in the script's hand (from its middle; review 7: 1.4 was a jump)
LIGHT_LINE_GOLD = "#9c6a16"  # line_gold() on dusk's ground
DOME_PAPER = 0.55  # dusk: the dome's paper ground inside
LABEL_MARGIN = 36.0  # ... and at least this far inside the stage's edges


class CityLayout(Layout):
    """The city's texts: the hosts over their towers, the beacon's and the key's names, the approval card."""

    def captions(self):
        return captions()

    def summary(self):
        return tr('Allowed requests pass. A stolen key never leaves.')

    def build_story(self):
        semi, medium = QFont.Weight.DemiBold, QFont.Weight.Medium
        left = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        for k, (host, _) in enumerate(Y.HOSTS):
            x, top = Y.tower_top(Y.host_tower(k))
            text = self.add(f"host{k}", host, 16, self.centred(x + 13, top - LABEL_RISE - LIFT.get(k, 0.0), 240, 26),
                            mono=True, least=12)
            pill = self.host_pill(k)  # inside the stage, clear of its edge
            shift = max(0.0, LABEL_MARGIN - pill.left()) - max(0.0, pill.right() - (Y.WIDTH - LABEL_MARGIN))
            text.rect.translate(shift * self.s, 0)
        bx, by = Y.BEACON
        self.add("proxy", tr("Proxy"), 19, self.centred(bx - 122, by - 18, 200, 28), weight=medium, least=12)
        ax, ay, ar = Y.AGENT
        self.add("agent", tr("Agent"), 18, self.centred(ax, ay + ar + 26, 170, 26), weight=medium, least=12)
        self.add("paused", tr("Run stopped"), 18, self.centred(ax, ay + ar + 26, 210, 26), weight=semi, least=12)
        kx, ky = Y.KEY
        self.add("key", tr("Decoy key"), 17, self.centred(kx, ky - KEY_LABEL, 220, 26), weight=medium, least=12)
        sx, sy = Y.SCRIPT_FROM  # (moved with the script: paint_script)
        self.add("script", tr("Rogue script"), 17, self.centred(sx, sy + SCRIPT_LABEL, 240, 26), weight=semi,
                 least=12)
        x, y, w, h = Y.CARD
        self.add("ask", tr("Allow {host}?", host=Y.HOSTS[2][0]), 19, self.rect(x + 62, y + 16, w - 78, 28), left,
                 weight=semi, least=12)
        self.add("deny", tr("Deny"), 17, self.rect(*self.button(0)), weight=medium, least=12)
        self.add("allow", tr("Allow"), 17, self.rect(*self.button(1)), weight=semi, least=12)

    def host_pill(self, k):
        """Host K's name tag (stage units): a pill around its name, with room for its badge on the left; above
        its tower's antenna and the light on it, clear of the towers around."""
        text = self.texts[f"host{k}"].rect
        middle = (text.center().y() - self.oy) / self.s
        return QRectF((text.left() - self.ox) / self.s - 44, middle - Y.PILL / 2, text.width() / self.s + 56, Y.PILL)

    @staticmethod
    def button(which):
        x, y, w, h = Y.CARD
        return (x + w - 16 - 112 - (1 - which) * 124, y + h - 16 - 32, 112, 32)

    GROUPS = (("host0", "host1", "host2", "host3", "proxy", "agent", "key", "ask", "deny", "allow", "caption0", "skip",
               "esc"),
              ("host0", "host1", "host2", "host3", "proxy", "agent", "script", "caption2", "skip", "esc"),  # (the key's
              # name is not shown while the script's is: paint_key)
              ("host0", "host1", "host2", "host3", "proxy", "paused", "key", "caption2", "skip", "esc"),
              ("word", "tag", "agents", "skip", "esc"))


REFLECTION = 120.0  # the towers' reflection on the ground fades within this (stage units)


class CityRenderer(Renderer):
    TIMELINE = Y
    LAYOUT = CityLayout

    def __init__(self, mode=None, font=None):
        super().__init__(mode, font)
        self.trail_ends = {}

    # -- the still parts --

    def ground(self):
        top, haze, _ground = self.sky()
        return mix(top, haze, 0.6)

    def sky(self):
        """(top, horizon, ground) colours: a night sky in a dark theme, dusk in a light one."""
        pal = self.pal
        if pal.dark:
            return (mix(pal.bg, QColor("#000000"), 0.45), mix(pal.bg, pal.accent, 0.22),
                    mix(pal.bg, QColor("#000000"), 0.5))
        return (QColor("#e9e4da"), QColor("#f3d9b8"), QColor("#ddd3c4"))  # (dusk: a warm horizon)

    def tower_colour(self, far=False):
        pal = self.pal
        if pal.dark:
            return mix(pal.bg, QColor("#000000"), 0.15 if far else 0.32) if not far else mix(pal.bg, pal.accent, 0.1)
        return mix(QColor("#f3d9b8"), QColor("#3a424b"), 0.3) if far else QColor("#333a42")  # (dusk: dark ink)

    def paint_under(self, p, L, s):
        """As the title card comes (or the city recedes for the hand-over): the far skyline and the horizon line
        fade out, the sky running softly into the ground (a calm ground behind the word mark and its lines)."""
        f = s["calm"] if not s["reduced"] else s.get("recede", 0.0)  # (reduced: calm with the story gone, the dip)
        if f <= 0:
            return
        if "calm" not in self.layer:
            self.layer["calm"] = self.paint_layer(L.width, L.height, self.ratio, self.paint_calm)
        p.save()
        p.setOpacity(p.opacity() * f)
        p.drawPixmap(0, 0, self.layer["calm"])
        p.restore()

    def paint_calm(self, p, width, height):
        """The background without the city: the base, the sky (its stars) running into the ground, the grain."""
        self.paint_base(p, width, height)
        self.paint_sky(p, width, height, city=False)
        self.paint_grain(p, width, height)

    def paint_bridge(self, p, L, s):
        """The dome's outline becoming the mark's square (it lifts from the city to the title card)."""
        st = s.get("story")
        if not st or s["reduced"] or st["lift"] <= 0:
            return
        if s["mark"]["square"] >= 1:
            if s["mark"]["shield"] < 1:  # (its letters until the mark's)
                self.agent_into_mark(p, L, QPointF(Y.AGENT[0], Y.AGENT[1]), 1.0, 1.0, s["mark"], cursor=False)
            return
        g = self.bridge_geometry(st)
        u, shape = st["lift"], st.get("shape", st["bridge"])
        self.morph(p, L, g["moved"], st["bridge"], self.bridge_colour(st), T.lerp(2.4, 3.2, u), shape=shape,
                   square=g["beside"], floor=T.clamp((shape - 0.35) / 0.15))
        # its agent rides with it, its "ai" becoming the mark's (review 9: an empty square for 0.25 s); stopped, no
        # cursor until the mark's own is typed (the run resumes as the brand)
        a = st["agent"]
        self.agent_into_mark(p, L, QPointF(*g["letters"]), a["in"], u, s["mark"], 0.4,
                             alpha=1 - Y.LIFT_FADED * (1 - T.clamp(u * 4)), cursor=False, here=True)  # (from as
        # faded as the city was when it lifted off)

    @staticmethod
    def bridge_geometry(st):
        """The lifting outline at ST: "moved" (the dome's outline, moved and scaled whole along a soft arc), "beside"
        (the square it becomes, where it is) and "letters" (where its agent's "ai" is: from the agent to the box's
        middle over the first 40 % of the lift, then with it); stage units."""
        cx, base, rx, ry = Y.DOME
        outline = [(cx + rx * math.sin(a), base - ry * math.cos(a))
                   for a in (math.pi / 2 * j / 24 for j in range(25))]  # top to the right foot
        outline += [(cx + rx - 2 * rx * j / 24, base) for j in range(1, 24)]  # the floor, right to left
        outline += [(cx - rx * math.cos(math.pi / 2 * j / 24), base - ry * math.sin(math.pi / 2 * j / 24))
                    for j in range(25)]  # the left foot up to the top
        outline = outline[:-1]
        x0, y0 = sum(x for x, _ in outline) / len(outline), sum(y for _, y in outline) / len(outline)
        mx, my, size = T.MARK_TITLE
        corners = mark_square(mx, my, size)
        scale = (corners[1][0] - corners[0][0]) / (2 * rx)
        u = st["lift"]
        k = T.lerp(1.0, scale, 1 - (1 - u) ** 3)  # (its shrink front-loaded, its place on U: review 10, mid-flight
        # it was 2-2.4x the mark's size around small letters)
        x1 = T.lerp(x0, mx, u)
        y1 = T.lerp(y0, my, u) - 60 * math.sin(math.pi * u) * (1 - u)
        moved = [(x1 + (x - x0) * k, y1 + (y - y0) * k) for x, y in outline]
        beside = [(x1 + (x - mx) * k / scale, y1 + (y - my) * k / scale) for x, y in corners]
        f = T.ease_out_cubic(T.clamp(u / 0.4))  # (review 10: on a straight line from the agent they sat low and
        # right in the box)
        lift = (62.7 - 60) / 84 * AGENT_MARK * st["agent"]["in"]  # (the tile's letters sit above its middle)
        letters = (T.lerp(Y.AGENT[0], x1, f), T.lerp(Y.AGENT[1] - lift, y1, f))
        return {"moved": moved, "beside": beside, "letters": letters}

    def bridge_colour(self, st):
        """The lifting outline's colour: the dome's teal heading for the ink of the mark's brackets as it lifts
        (review 7: not a salmon of teal and red)."""
        return mix(self.dome_edge(st), self.pal.ink, T.ease_in_out_cubic(st["lift"]))

    def dome_edge(self, st):
        """The dome's outline: teal, stopped or not (the stop badge and its words carry the alarm: review 7)."""
        return QColor(self.pal.accent)

    def line_gold(self):
        """The gold of the key's beat drawn as lines (the key, the canary, its song): darker on dusk's light ground,
        to be seen (review 7: 2.3:1 there); the brand's gold on the night's."""
        return QColor(self.pal.gold) if self.pal.dark else QColor(LIGHT_LINE_GOLD)

    def paint_backdrop(self, p, width, height):
        self.paint_sky(p, width, height)

    def paint_sky(self, p, width, height, city=True):
        """The sky (night, or dusk), stars, the far skyline, the ground with a teal haze on it (CITY false: no
        skyline, no horizon line, the sky running into the ground)."""
        pal, L = self.pal, self.layout
        top, haze, ground = self.sky()
        horizon = L.oy + Y.HORIZON * L.s
        p.fillRect(QRectF(0, 0, width, height), ground)  # (no seam at the horizon where the app would show through)
        # (the title card's ground, CITY false: a calmer haze, the sky running into the ground under the horizon,
        # no line - review 9: the haze's full peak sat right behind the tagline, 4.2:1)
        end = horizon if city else horizon + CALM_BAND[0] * L.s
        haze = haze if city else mix(top, haze, CALM_BAND[1])
        gradient = QLinearGradient(0, 0, 0, end)
        gradient.setColorAt(0, top)
        gradient.setColorAt(0.75 * horizon / end, mix(top, haze, 0.55))
        gradient.setColorAt(horizon / end, haze)
        gradient.setColorAt(1, haze if city else ground)
        p.fillRect(QRectF(0, 0, width, end), gradient)
        p.save()
        p.setClipRect(QRectF(0, 0, width, horizon if city else height))
        glow(p, QPointF(L.ox + 1100 * L.s, horizon), 700 * L.s, pal.accent if pal.dark else pal.gold,
             (0.16 if pal.dark else 0.10) * (1.0 if city else CALM_BAND[1] ** 2))  # (calm: no bright patch)
        p.restore()
        if pal.dark:  # stars, more of them high up
            rng = random.Random(3)
            p.setPen(Qt.PenStyle.NoPen)
            for _ in range(int(160 * max(1.0, width / 1600))):
                x, y = rng.random() * width, rng.random() ** 1.6 * horizon * 0.82
                p.setBrush(faded(pal.fg, 0.15 + 0.45 * rng.random()))
                r = max(0.6, (0.5 + rng.random() * 1.1) * L.s)
                p.drawEllipse(QPointF(x, y), r, r)
        if city:
            self.paint_far_city(p, L, horizon)
        else:  # the ground darkening under it, as under the city
            fill = QLinearGradient(0, end, 0, height)
            fill.setColorAt(0, ground)
            fill.setColorAt(1, mix(ground, QColor("#000000"), 0.3 if pal.dark else 0.12))
            p.fillRect(QRectF(0, end, width, height - end), fill)
            return
        fill = QLinearGradient(0, horizon, 0, height)
        fill.setColorAt(0, ground)
        fill.setColorAt(1, mix(ground, QColor("#000000"), 0.3 if pal.dark else 0.12))
        p.fillRect(QRectF(0, horizon, width, height - horizon), fill)
        mist = QLinearGradient(0, horizon, 0, horizon + 140 * L.s)  # a teal haze over the near ground
        mist.setColorAt(0, faded(pal.accent, 0.08))
        mist.setColorAt(1, faded(pal.accent, 0))
        p.fillRect(QRectF(0, horizon, width, 140 * L.s), mist)
        p.setPen(QPen(mix(haze, pal.fg, 0.12), max(1.0, L.s)))
        p.drawLine(QPointF(0, horizon), QPointF(width, horizon))

    def paint_far_city(self, p, L, horizon):
        """A far skyline, pale, across the whole width."""
        rng = random.Random(9)
        colour = self.tower_colour(far=True)
        p.setPen(Qt.PenStyle.NoPen)
        x = -40.0
        while x < L.width / L.s - L.ox / L.s + 40:
            w, h = 30 + rng.random() * 60, 50 + rng.random() * 150 * (0.4 + 0.6 * math.sin(x / 500) ** 2)
            p.setBrush(colour)
            p.drawRect(QRectF(L.ox + x * L.s, horizon - h * L.s, w * L.s + 1, h * L.s))
            x += w + rng.random() * 8

    def tower_body(self, q, index):
        """Tower INDEX (in tower units: x from 0, its foot at the bottom), without its windows."""
        pal = self.pal
        _x, w, h, host = Y.TOWERS[index]
        body = QLinearGradient(0, 0, w, 0)
        colour = self.tower_colour()
        body.setColorAt(0, mix(colour, pal.fg, 0.05) if pal.dark else QColor("#3a424b"))
        body.setColorAt(1, mix(colour, QColor("#000000"), 0.12) if pal.dark else QColor("#2b3138"))
        q.setPen(Qt.PenStyle.NoPen)
        q.setBrush(body)
        path = QPainterPath()
        top = 30.0
        style = index % 3
        if style == 0:  # a stepped crown
            path.addRect(QRectF(0, top + 16, w, h - 16))
            path.addRect(QRectF(w * 0.18, top, w * 0.64, 18))
        elif style == 1:  # a slanted roof
            path.moveTo(0, top + 22)
            path.lineTo(w, top + 6)
            path.lineTo(w, top + h)
            path.lineTo(0, top + h)
            path.closeSubpath()
        else:
            path.addRect(QRectF(0, top + 4, w, h - 4))
        q.drawPath(path)
        if not pal.dark:  # (dusk: the last light on the roofs)
            light = QLinearGradient(0, top, 0, top + 70)
            light.setColorAt(0, faded(QColor("#f3d9b8"), 0.16))
            light.setColorAt(1, faded(QColor("#f3d9b8"), 0.0))
            q.setBrush(light)
            q.drawPath(path)
            q.setBrush(body)
        if host >= 0 or style == 0:  # an antenna
            q.setPen(stroke(colour, 2.2))
            q.drawLine(QPointF(w / 2, top + 2), QPointF(w / 2, top - 22))
        q.setPen(QPen(mix(colour, pal.fg if pal.dark else QColor("#f3d9b8"), 0.14), 1.0))
        q.drawLine(QPointF(0.5, top + 20), QPointF(0.5, top + h))

    def tower_windows(self, q, index):
        pal = self.pal
        _x, w, h, _host = Y.TOWERS[index]
        columns, rows, lit = Y.WINDOWS[index]
        cool = mix(pal.accent, QColor("#ffffff"), 0.35)
        warm = mix(pal.gold, QColor("#ffffff"), 0.25)
        step_x = (w - 12) / columns
        q.setPen(Qt.PenStyle.NoPen)
        for column, row, warmth, bright, _when in lit:
            if pal.dark:
                q.setBrush(faded(mix(cool, warm, warmth), 0.35 + 0.6 * bright))
            else:  # (dusk: warm lights in dark towers)
                q.setBrush(faded(pal.gold, 0.4 + 0.3 * bright))
            q.drawRect(QRectF(6 + column * step_x + 2, 30 + 28 + row * 18, step_x - 5, 8))

    def paint_tower(self, p, index, risen, windows):
        x, w, h, _host = Y.TOWERS[index]
        area = QRectF(x - w / 2, Y.HORIZON - h - 30 + (1 - risen) * (h + 40), w, h + 30)

        def body(q):
            self.tower_body(q, index)

        def lights(q):
            self.tower_windows(q, index)
        size = area.size()
        target = QRectF(area.topLeft(), size)
        self.blit(p, target, self.sprite(("tower", index), size, body))
        if windows > 0:
            p.save()
            p.setOpacity(p.opacity() * windows)
            self.blit(p, target, self.sprite(("windows", index), size, lights))
            p.restore()

    def paint_city(self, p, st):
        """The near towers: rising from the horizon, then still (one pixmap for all of them); their reflection on
        the ground, soft, fading within REFLECTION units."""
        if st["reflect"] > 0:
            area = QRectF(560, Y.HORIZON, 1060, REFLECTION)

            def mirrored(q):
                q.save()
                q.translate(0, 2 * Y.HORIZON)
                q.scale(1, -1)
                for dx, dy in ((-2.5, 0), (2.5, 0), (0, 2.5), (0, -1)):  # (a little blurred)
                    q.save()
                    q.setOpacity(0.25)
                    q.translate(dx, dy)
                    for k in range(len(Y.TOWERS)):
                        self.paint_tower(q, k, 1.0, 1.0)
                    q.restore()
                q.restore()
                fade = QLinearGradient(0, Y.HORIZON, 0, Y.HORIZON + REFLECTION)
                fade.setColorAt(0, QColor(0, 0, 0, 255))
                fade.setColorAt(1, QColor(0, 0, 0, 0))
                q.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationIn)
                q.fillRect(area, fade)
            p.save()
            p.setOpacity(p.opacity() * 0.10 * st["reflect"])
            self.cached(p, ("city-reflection",), area, mirrored)
            p.restore()
        if all(r >= 1 for r in st["towers"]) and all(w >= 1 for w in st["windows"]):
            area = QRectF(560, Y.HORIZON - 380, 1060, 384)

            def city(q):
                for k in range(len(Y.TOWERS)):
                    self.paint_tower(q, k, 1.0, 1.0)
            self.cached(p, ("city",), area, city)
            return
        p.save()
        p.setClipRect(QRectF(0, 0, Y.WIDTH + 200, Y.HORIZON))
        for k in range(len(Y.TOWERS)):
            if st["towers"][k] > 0:
                self.paint_tower(p, k, st["towers"][k], st["windows"][k])
        p.restore()

    # -- the story --

    def paint_story(self, p, L, s):
        st = s["story"]
        if st is None:
            return
        self.stage(p, L)
        if st["push"] > 0:  # the slight push in for the key's beat
            zoom = 1 + (Y.PUSH_SCALE - 1) * st["push"]
            p.translate(*Y.PUSH_AT)
            p.scale(zoom, zoom)
            p.translate(-Y.PUSH_AT[0], -Y.PUSH_AT[1])
        self.paint_city(p, st)
        self.paint_beams(p, st)
        self.paint_dome(p, L, st)
        self.paint_trails(p, L, st)
        self.paint_leak(p, st)
        self.paint_hosts(p, L, st)  # (the names over the trails arriving under them)
        self.paint_beacon(p, L, st)
        self.paint_card(p, L, st)
        p.restore()
        self.paint_caption(p, L, s)

    def host_light(self, index, st):
        """(colour, strength) of host INDEX's light on its antenna."""
        pal = self.pal
        for request in st["trails"]:
            if request["host"] == index:
                if request["state"] == "waiting":
                    return pal.warn, 0.6 + 0.4 * math.sin(request["wait"] * 9)
                if request["lit"] > 0:
                    return pal.ok, request["lit"]
        if Y.HOSTS[index][1] == "canary" and st["refused"] > 0:
            return pal.bad, st["refused"]
        return pal.muted, 0.35

    def paint_hosts(self, p, L, st):
        """Each host's tower: its name above it, a light on its antenna, its badge once decided."""
        pal = self.pal
        for k in range(len(Y.HOSTS)):
            shown = st["labels"][k]
            tower = Y.host_tower(k)
            if st["towers"][tower] <= 0:
                continue
            x, top = Y.tower_top(tower)
            top += (1 - st["towers"][tower]) * (Y.TOWERS[tower][2] + 40)
            colour, strength = self.host_light(k, st)
            tip = QPointF(x, top - 22)
            if pal.dark:
                self.glow(p, tip, 24 + 18 * strength, colour, 0.25 + 0.6 * strength)
            else:  # (dusk: a crisp ring, no muddy glow)
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(QPen(faded(colour, 0.6 * (0.4 + 0.6 * strength)), 1.5))
                p.drawEllipse(tip, 8 + 3 * strength, 8 + 3 * strength)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(mix(colour, QColor("#ffffff"), 0.3) if strength > 0.5 and pal.dark else colour)
            p.drawEllipse(tip, 3.6, 3.6)
            if shown <= 0:
                continue
            request = next((r for r in st["trails"] if r["host"] == k), None)
            p.save()
            p.setOpacity(p.opacity() * shown)
            rect = L.host_pill(k)
            p.setPen(Qt.PenStyle.NoPen)  # (an opaque body: no trail shows through it)
            p.setBrush(self.ground())
            p.drawRoundedRect(rect, T.CHIP_RADIUS, T.CHIP_RADIUS)
            self.chip_body(p, rect)
            self.texts(p, L, ((f"host{k}", pal.fg),))
            badge = request["badge"] if request else st["refused"] if Y.HOSTS[k][1] == "canary" else 0.0
            verdict = "block" if Y.HOSTS[k][1] == "canary" else "allow"
            self.chip_status(p, rect, {"badge": badge, "verdict": verdict})
            p.restore()

    def paint_beams(self, p, st):
        """The beacon's two soft beams sweeping the sky, like a lighthouse's: one wedge each, always as long,
        fading along it and as it turns away."""
        pal = self.pal
        strength = T.clamp(st["beacon"]["in"]) * (1 - st["dome"]["paused"] * 0.6)
        if strength <= 0.01:
            return
        bx, by = Y.BEACON
        p.save()
        p.setClipRect(QRectF(0, 0, Y.WIDTH, Y.HORIZON))
        p.setPen(Qt.PenStyle.NoPen)
        p.setOpacity(p.opacity() * 0.4)  # (of what is there: the story's own fade too)
        reach, spread = 900.0, 0.07
        for k in range(2):
            angle = st["beacon"]["spin"] * 0.55 + k * math.pi
            direction = math.cos(angle)
            if direction < 0.05:
                continue
            mid = -math.pi / 2 + 0.9 * math.sin(angle)
            light = QRadialGradient(QPointF(bx, by), reach)
            alpha = (0.2 if pal.dark else 0.15) * strength * direction  # (calm: atmosphere, not a signal)
            light.setColorAt(0, faded(pal.accent, alpha))
            light.setColorAt(0.35, faded(pal.accent, alpha * 0.45))
            light.setColorAt(0.75, faded(pal.accent, alpha * 0.1))
            light.setColorAt(1, faded(pal.accent, 0))
            beam = QPainterPath(QPointF(bx, by - 8))
            beam.lineTo(bx + math.cos(mid - spread) * reach, by + math.sin(mid - spread) * reach)
            beam.lineTo(bx + math.cos(mid + spread) * reach, by + math.sin(mid + spread) * reach)
            beam.closeSubpath()
            p.setBrush(light)
            p.drawPath(beam)
        p.restore()

    def paint_dome(self, p, L, st):
        """The dome: glass over the agent, the key and the canary, the tripwire under the beacon."""
        pal = self.pal
        dome = st["dome"]
        if dome["draw"] <= 0:
            return
        cx, base, rx, ry = Y.DOME
        path = dome_path()
        edge = self.dome_edge(st)
        tint = mix(pal.accent, pal.bg, 0.55 * dome["paused"])  # (stopped: its glass darkens toward the ground)
        if dome["fill"] > 0:
            filled = QPainterPath(path)
            filled.closeSubpath()
            if not pal.dark:  # (dusk: a calm paper ground inside, the far skyline behind it quietened - review 7)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(faded(self.sky()[1].lighter(104), DOME_PAPER * dome["fill"]))
                p.drawPath(filled)
            glass = QLinearGradient(0, base - ry, 0, base)
            glass.setColorAt(0, faded(mix(tint, QColor("#ffffff"), 0.3), (0.16 if pal.dark else 0.2) * dome["fill"]))
            glass.setColorAt(1, faded(tint, (0.07 if pal.dark else 0.08) * dome["fill"]))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(glass)
            p.drawPath(filled)
            p.save()
            p.setClipRect(QRectF(cx - rx * 1.2, base - ry * 1.5, rx * 2.4, ry * 1.5))  # (the sky only)
            self.glow(p, QPointF(cx, base - 40), rx * 0.9, tint, pal.glow * 0.8 * dome["fill"])
            p.restore()
            self.paint_key(p, L, st)
            self.paint_agent(p, L, st)
            self.paint_script(p, L, st)
        if st["lift"] > 0:  # (its outline is paint_bridge's now: becoming the mark)
            return
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(stroke(self.solid(edge, 0.9), 2.4))
        p.drawPath(partial(path, dome["draw"], 120))
        if dome["draw"] >= 1:  # a highlight along the glass
            shine = QPainterPath()
            shine.arcMoveTo(QRectF(cx - rx + 18, base - ry + 18, 2 * rx - 36, 2 * ry - 36), 150)
            shine.arcTo(QRectF(cx - rx + 18, base - ry + 18, 2 * rx - 36, 2 * ry - 36), 150, -38)
            p.setPen(stroke(faded(QColor("#ffffff"), 0.35 if pal.dark else 0.8), 3.0))
            p.drawPath(shine)

    def paint_key(self, p, L, st):
        """The decoy key on the floor, the canary sitting beside it (singing once the key is taken), its name."""
        pal = self.pal
        canary = st["canary"]
        if canary["in"] <= 0:
            return
        kx, ky = Y.KEY
        p.save()
        p.setOpacity(p.opacity() * T.clamp(canary["in"]))
        gold = self.line_gold()
        if canary["key"] > 0:
            self.draw_key(p, KEY_AT, KEY_SCALE, gold)
        bird = QPointF(kx + BIRD[0], ky + BIRD[1] - 3 * abs(canary["flap"]))
        if canary["alarm"] > 0:  # its song: rings going out
            for k in range(3):
                g = (canary["song"] + k / 3) % 1.0
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(QPen(faded(gold, 0.7 * (1 - g) * canary["alarm"]), 1.5))
                r = 26 + 48 * g
                p.drawEllipse(bird, r, r)
        self.draw_canary(p, bird, PROPS * T.clamp(canary["in"]), canary["flap"])
        p.restore()
        p.save()
        p.setOpacity(p.opacity() * st["labels"][0] * canary["key"] * st.get("key_name", 1.0))  # (gone with the key,
        # and before the script's name comes: one name at a time)
        self.texts(p, L, (("key", pal.muted),))
        p.restore()

    def draw_key(self, p, at, scale, colour):
        p.save()
        p.translate(at)
        p.scale(scale, scale)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(stroke(colour, 1.75))
        p.drawEllipse(QPointF(-7, 0), 3.8, 3.8)
        p.drawLine(QPointF(-3.2, 0), QPointF(8, 0))
        p.drawLine(QPointF(4.5, 0), QPointF(4.5, 3.5))
        p.drawLine(QPointF(7.5, 0), QPointF(7.5, 3))
        p.restore()

    def draw_canary(self, p, at, size, flap):
        """The canary: a gold silhouette in one line (head, beak, back, tail, belly; a wing that flaps when it
        sings)."""
        pal = self.pal
        p.save()
        p.translate(at)
        p.scale(size, size)
        p.setBrush(Qt.BrushStyle.NoBrush)
        pen = stroke(self.line_gold(), 1.75)
        p.setPen(pen)
        bird = QPainterPath(QPointF(14, -8))  # the beak's tip
        bird.lineTo(9.5, -10.5)
        bird.cubicTo(QPointF(7, -15), QPointF(0, -14), QPointF(1, -7))  # the head
        bird.cubicTo(QPointF(-6, -6), QPointF(-12, -2), QPointF(-21, -3))  # the back, to the tail
        bird.lineTo(-13, 4)
        bird.cubicTo(QPointF(-6, 10), QPointF(6, 9), QPointF(9, -2))  # the belly
        bird.lineTo(14, -8)
        p.drawPath(bird)
        p.save()
        p.translate(-1, -1)
        p.rotate(-10 - 30 * flap)
        wing = QPainterPath(QPointF(4, 0))
        wing.cubicTo(QPointF(0, -4), QPointF(-6, -3), QPointF(-10, 1))
        p.drawPath(wing)
        p.restore()
        p.drawLine(QPointF(-1, 8), QPointF(-2, 13))
        p.drawLine(QPointF(3, 8), QPointF(3, 13))
        p.restore()

    def paint_agent(self, p, L, st):
        """The agent (the mark's tile); stopped (the run, by the leak): a stop badge and its word."""
        pal = self.pal
        a = st["agent"]
        if a["in"] <= 0:
            return
        ax, ay, ar = Y.AGENT
        paused = st["dome"]["paused"]
        gone = T.clamp(st["lift"] * 4)  # (its tile lifts off with the dome's outline: paint_bridge)
        p.save()
        p.setOpacity(p.opacity() * (1 - gone))
        self.agent_tile(p, QPointF(ax, ay), a["in"], a["blink"] * (1 - paused), 0.0, ar, a["spin"] * (1 - paused),
                        (0.7 + 0.3 * a["pulse"]) * (1 - 0.6 * paused), body=st["lift"] <= 0)
        p.save()
        p.setOpacity(p.opacity() * T.clamp(a["in"]) * (1 - T.clamp(paused * 4)))  # (gone before "Run stopped")
        self.texts(p, L, (("agent", pal.muted),))
        p.restore()
        if paused > 0:  # the stop badge and its word
            badge = QPointF(ax + 22, ay - 22)
            radius = 11 * T.spring(paused)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(pal.bad)
            p.drawEllipse(badge, radius, radius)
            p.setBrush(pal.on(pal.bad))
            k = radius / 12
            p.drawRoundedRect(QRectF(badge.x() - 4.2 * k, badge.y() - 4.2 * k, 8.4 * k, 8.4 * k), 1.5, 1.5)
            p.save()
            p.setOpacity(p.opacity() * T.clamp((paused - 0.1) / 0.5))  # (read before the city recedes)
            self.texts(p, L, (("paused", pal.bad),))
            p.restore()
        p.restore()

    def paint_script(self, p, L, st):
        """The script that takes the key: a diamond with a bracket, carrying the key; it crouches, runs with a
        smear behind it, is stopped at the wire (a burst); the refused leak reaching for its host, snapping back."""
        pal = self.pal
        sc = st["script"]
        if sc["alpha"] > 0:
            p.save()
            p.setOpacity(p.opacity() * sc["alpha"])
            for k, (x, y) in enumerate(sc["ghosts"]):  # the smear: two faint ghosts (review 9: four read as a
                p.save()  # hatched bar)
                p.setOpacity(p.opacity() * GHOST_ALPHA * (1 - k / len(sc["ghosts"]) / 2))
                self.draw_script(p, QPointF(x, y), 1.0, 0.0, glyph=False)  # (tinted, no glyph: motion, not
                # copies - review 10)
                p.restore()
            at = QPointF(sc["x"], sc["y"] + 2 * sc["bob"])
            self.glow(p, at, 40 * SCRIPT / 2, pal.bad, 0.3)
            self.draw_script(p, at, sc["squash"], sc["carry"])
            if st["named"] > 0:  # its name, while it walks to the key
                p.setOpacity(p.opacity() * st["named"])
                sx, sy = Y.SCRIPT_FROM  # (above it, inside the dome)
                self.texts(p, L, (("script", pal.bad),), dx=(sc["x"] - sx) * L.s, dy=min(0.0, sc["y"] - sy) * L.s)
                # (not down with it to the key: clear of the canary there)
            p.restore()
        if 0 < sc["burst"] < 1:  # caught at the wire: rings and sparks
            g = T.ease_out_cubic(sc["burst"])
            at = QPointF(sc["x"], sc["y"])
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(faded(pal.bad, 0.8 * (1 - g)), 2.2))
            p.drawEllipse(at, 14 + 50 * g, 14 + 50 * g)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(faded(pal.bad, 1 - g))
            for k in range(8):
                angle = k * math.pi / 4 + 0.3
                p.drawEllipse(at + QPointF(math.cos(angle), math.sin(angle)) * (12 + 44 * g), 2.4, 2.4)

    def draw_script(self, p, at, squash, carry, glyph=True):
        """The script at AT, the agent's size: a red diamond with a bracket; SQUASH: its height (crouching); CARRY
        (0..1): the key from the floor into its hand (moved and shrunk there: no jump in size). GLYPH false: the
        diamond alone (its smear)."""
        pal = self.pal
        p.save()
        p.translate(at + QPointF(0, 11 * SCRIPT * (1 - squash)))
        p.scale(SCRIPT / squash ** 0.5, SCRIPT * squash)
        diamond = QPainterPath(QPointF(0, -11))
        diamond.lineTo(QPointF(11, 0))
        diamond.lineTo(QPointF(0, 11))
        diamond.lineTo(QPointF(-11, 0))
        diamond.closeSubpath()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(pal.bad)
        p.drawPath(diamond)
        if not glyph:
            p.restore()
            return
        p.setPen(stroke(pal.on(pal.bad), 1.4))
        p.drawLine(QPointF(-3, -4), QPointF(-6, 0))
        p.drawLine(QPointF(-6, 0), QPointF(-3, 4))
        p.drawLine(QPointF(3, -4), QPointF(6, 0))
        p.drawLine(QPointF(6, 0), QPointF(3, 4))
        p.restore()
        if carry > 0:
            hand = at + CARRIED
            self.draw_key(p, QPointF(T.lerp(KEY_AT.x(), hand.x(), carry), T.lerp(KEY_AT.y(), hand.y(), carry)),
                          T.lerp(KEY_SCALE, CARRIED_SCALE, carry), self.line_gold())

    def paint_leak(self, p, st):
        """The refused leak: a red dashed trail from the beacon towards the canary's host, snapping back."""
        f = st["leak"]
        if f <= 0:
            return
        host = next(k for k, (_, kind) in enumerate(Y.HOSTS) if kind == "canary")
        pen = QPen(self.pal.bad, 2.0)
        pen.setDashPattern([3, 3])
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        path = partial(self.trail_path(host), f, 48)
        p.drawPath(path)
        self.glow(p, path.pointAtPercent(1), 18, self.pal.bad, 0.6)

    @staticmethod
    def trail_path(host):
        """From the beacon over the city to the host's tower (its antenna's light, under its name)."""
        bx, by = Y.BEACON
        x, top = Y.tower_top(Y.host_tower(host))
        end = QPointF(x, top - 26)
        path = QPainterPath(QPointF(bx, by - 10))
        higher, turn = Y.TRAIL_SHAPE.get(host, (0.0, 0.2))
        lift = 150 + (x - bx) * 0.12 + higher
        path.cubicTo(QPointF(bx + (x - bx) * 0.25, by - lift), QPointF(x - (x - bx) * turn, top - lift * 0.9), end)
        return path

    def trail_end(self, L, host):
        """How much of host HOST's trail is drawn (0..1): up to its name tag's edge, where it lands (review 7: not
        on under the opaque tag)."""
        pill = L.host_pill(host)
        key = (host, round(pill.left(), 2), round(pill.top(), 2), round(pill.width(), 2))
        found = self.trail_ends.get(key)
        if found is None:
            path, inside = self.trail_path(host), pill.adjusted(-2, -2, 2, 2)
            found = next((j / 400 for j in range(401) if inside.contains(path.pointAtPercent(j / 400))), 1.0)
            self.trail_ends[key] = found
        return found

    @staticmethod
    def up_path():
        ax, ay, ar = Y.AGENT
        bx, by = Y.BEACON
        path = QPainterPath(QPointF(ax, ay - ar))
        path.cubicTo(QPointF(ax, ay - ar - 50), QPointF(bx, by + 60), QPointF(bx, by + 4))
        return path

    def paint_trails(self, p, L, st):
        """The requests: up to the beacon, then as light trails over the city to the hosts' name tags; the faint
        arcs they leave."""
        pal = self.pal
        up = self.up_path()
        for request in st["trails"]:
            if request["alpha"] <= 0:
                continue
            path = self.trail_path(request["host"])
            end = self.trail_end(L, request["host"])
            u = 1 + (request["u"] - 1) * end if request["u"] > 1 else request["u"]
            colour = pal.warn if request["state"] == "waiting" else pal.ok if u > 1 else \
                mix(pal.accent, QColor("#ffffff"), 0.3)
            if u > 1:  # the arc it leaves, staying faintly
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(stroke(self.solid(pal.ok, 0.4), 1.6))
                p.drawPath(partial(path, T.clamp(u - 1), 64))
            if request["state"] == "arrived":
                continue
            heads = []
            for k in range(10):  # the comet: its head and a tail fading behind it
                v = u - 0.035 * k
                if v < 0:
                    break
                heads.append(up.pointAtPercent(T.clamp(v)) if v <= 1 else path.pointAtPercent(T.clamp(v - 1)))
            for k in range(len(heads) - 1):
                p.setPen(stroke(self.solid(colour, 0.75 * (1 - k / 9)), 5.0 * (1 - k / 12)))
                p.drawLine(heads[k], heads[k + 1])
            if heads:
                pulse = 0.6 + 0.4 * math.sin(request["wait"] * 9) if request["state"] == "waiting" else 1.0
                self.glow(p, heads[0], 26, colour, 0.8 * pulse)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(mix(colour, QColor("#ffffff"), 0.4))
                p.drawEllipse(heads[0], 4.2, 4.2)

    def paint_beacon(self, p, L, st):
        """The proxy: a lantern on the dome's top, its light following what passes."""
        pal = self.pal
        b = st["beacon"]
        if b["in"] <= 0:
            return
        bx, by = Y.BEACON
        colour, strength = pal.accent, 0.0
        for request in st["trails"]:
            since = st["twinkle"] - request["at_beacon"]
            if request["state"] == "waiting":
                colour, strength = pal.warn, 0.6 + 0.4 * math.sin(request["wait"] * 9)
            elif request["verdict"] != "ask" and 0 <= since < 0.5:
                colour, strength = pal.ok, 1 - since / 0.5
            elif request["verdict"] == "ask" and request["u"] > 1 and request["u"] < 1.4:
                colour, strength = pal.ok, 1.4 - request["u"]
        if st["wire"]["flash"] > 0:
            colour, strength = pal.bad, st["wire"]["flash"]
        p.save()
        p.translate(bx, by - 6)
        p.scale(b["in"], b["in"])
        self.glow(p, QPointF(0, 0), 40 + 24 * strength, colour, pal.glow * 1.2 + 0.45 * strength)
        p.rotate(90)  # (the gate across the way up: the requests pass it upwards)
        self.gate_glyph(p, QPointF(0, 0), 44, 0.0, colour, strength)
        p.restore()
        p.save()
        p.setOpacity(p.opacity() * T.clamp(b["in"]))
        self.texts(p, L, (("proxy", pal.muted),))
        p.restore()

    def paint_card(self, p, L, st):
        """The approval question for the new host: it pops up above the beacon, Allow is pressed, it goes."""
        pal = self.pal
        a = st["approval"]
        alpha = T.clamp(a["in"]) * (1 - a["out"])
        if alpha <= 0:
            return
        x, y, w, h = Y.CARD
        rect = QRectF(x, y, w, h)
        p.save()
        p.setOpacity(p.opacity() * alpha)
        p.translate(0, -12 * a["out"])
        scale = 0.9 + 0.1 * max(0.0, a["in"])
        if abs(scale - 1) > 0.004:
            anchor = QPointF(Y.BEACON[0], y + h)
            p.translate(anchor)
            p.scale(scale, scale)
            p.translate(-anchor)

        def body(q):
            self.shadow(q, rect, 14, 1.1, spread=26, drop=9)
            bx = Y.BEACON[0]
            pointer = QPainterPath(QPointF(bx - 10, y + h - 1))
            pointer.lineTo(bx, y + h + 11)
            pointer.lineTo(bx + 10, y + h - 1)
            pointer.closeSubpath()
            shape = QPainterPath()
            shape.addRoundedRect(rect, 14, 14)
            q.setBrush(pal.surface)
            q.setPen(QPen(mix(pal.hairline, pal.warn, 0.45), 1.3))
            q.drawPath(shape.united(pointer))
            q.setPen(QPen(mix(pal.bg, pal.fg, 0.30), 1.0))
            q.setBrush(Qt.BrushStyle.NoBrush)
            q.drawRoundedRect(QRectF(*CityLayout.button(0)).adjusted(0.5, 0.5, -0.5, -0.5), 9, 9)
            self.texts(q, L, (("ask", pal.fg), ("deny", faded(pal.fg, 0.85))))
        self.cached(p, ("city-card",), rect.adjusted(-40, -40, 40, 40), body)
        icon = QPointF(x + 33, y + 30)
        colour = mix(pal.warn, pal.ok, a["done"])
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(colour)
        p.drawEllipse(icon, 13, 13)
        ink = pal.on(colour)
        if a["done"] > 0:
            tick = QPainterPath(icon + QPointF(-5, 0.3))
            tick.lineTo(icon + QPointF(-1.5, 4))
            tick.lineTo(icon + QPointF(5.3, -4))
            p.setPen(stroke(ink, 2.4))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(partial(tick, a["done"], 16))
        else:
            p.setBrush(ink)
            p.drawEllipse(icon + QPointF(0, 4.5), 1.6, 1.6)
            p.drawRoundedRect(QRectF(icon.x() - 1.3, icon.y() - 6, 2.6, 8), 1.2, 1.2)
        button = QRectF(*CityLayout.button(1))
        pressed = a["press"]
        if pressed > 0.004:
            p.translate(button.center())
            p.scale(1 - 0.06 * pressed, 1 - 0.06 * pressed)
            p.translate(-button.center())
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(mix(pal.accent, pal.accent_deep, 0.6 * pressed + 0.4 * a["done"]))
        p.drawRoundedRect(button, 9, 9)
        self.texts(p, L, (("allow", pal.on_accent),))
        p.restore()
