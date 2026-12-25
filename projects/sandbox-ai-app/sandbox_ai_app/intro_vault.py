"""The "Vault" intro (intro_vault_timeline.py tells the story; this draws it, on intro.py's machinery).

A blueprint: a grid on paper (or night-blue paper in a dark theme), construction lines, five rings drawn by a
compass around the agent's core and turned into place, a terminal ticking off the checks, probes stopped at their
rings, and the allowed request passing the lined-up notches, getting its key at the outer ring. Each ring's
shapes are made once (paths in its own units) and turned; the terminal's body and the legend come from pixmaps.
"""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QLinearGradient, QPainterPath, QPen, QRadialGradient

from . import intro_timeline as T, intro_vault_timeline as V
from .i18n import tr
from .intro import Layout, Renderer, draw_text, faded, mix, partial, stroke


def captions():
    return (tr('Each layer locks and is verified.'),
            tr('Every layer stops a different threat.'),
            tr('The proxy adds your key outside.'))


def checks():
    """The terminal's lines: the command, one check per ring (inside out, each with its ring's number: they name
    the rings), the start."""
    return ("$ sandbox-ai claude", tr("Seccomp filter"), tr("capabilities dropped, NoNewPrivs"),
            tr("Firejail: mount and PID namespaces"), tr("rootless Podman or Bubblewrap"),
            tr("default-deny network, proxy"), tr("agent started"))


def line_y(k):
    """The centre of the terminal's line K (stage units)."""
    return V.TERMINAL[1] + V.LINE[0] + k * V.LINE[1]


def polar(r, angle):
    return QPointF(V.CENTRE[0] + r * math.cos(angle), V.CENTRE[1] + r * math.sin(angle))


class VaultLayout(Layout):
    """The vault's texts: the rings' legend and numbers, the terminal's lines, the probes, the host."""

    def captions(self):
        return captions()

    def summary(self):
        return tr('Each layer is verified. The proxy adds your key.')

    def build_story(self):
        semi = QFont.Weight.DemiBold
        left = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        tx, ty, tw, _th = V.TERMINAL
        for k in range(len(V.RINGS)):  # each ring's number: on the ring, and before its check in the terminal
            self.add(f"call{k}", str(k + 1), 16, self.centred(V.CENTRE[0] - V.RINGS[k], V.CENTRE[1], 24, 24),
                     weight=semi, least=12)
            self.add(f"num{k}", str(k + 1), 16, self.centred(tx + 58, line_y(k + 1), 24, 24), weight=semi, least=12)
        for k, line in enumerate(checks()):
            self.add(f"line{k}", line, 17, self.rect(tx + 80, line_y(k) - 14, tw - 100, 28), left, mono=True,
                     least=12)
        for k, (what, _ring, angle, _leave) in enumerate(V.PROBES):  # (outside the rings, a leader line in)
            at = polar(OUTSIDE, angle)
            if math.cos(angle) >= 0:
                box, align = self.rect(at.x() + 30, at.y() - 13, 260, 26), Qt.AlignmentFlag.AlignLeft
            else:
                box, align = self.rect(at.x() - 270, at.y() - 13, 260, 26), Qt.AlignmentFlag.AlignRight
            self.add(f"probe{k}", what, 17, box, align | Qt.AlignmentFlag.AlignVCenter, mono=True, least=12)
        cx, cy, cw, ch = V.CHIP
        self.add("host", V.HOST, 19, self.rect(cx + 52, cy + 7, cw - 110, ch - 14), left, mono=True, least=12)
        self.add("keyed", tr("key added by the proxy"), 17, self.centred(cx + cw / 2, cy + ch + 26, cw + 80, 26),
                 least=15)

    GROUPS = (tuple(f"num{k}" for k in range(5)) + tuple(f"line{k}" for k in range(7)) +
              tuple(f"probe{k}" for k in range(4)) + ("caption0", "skip", "esc"),
              tuple(f"num{k}" for k in range(5)) + tuple(f"line{k}" for k in range(7)) +
              ("host", "keyed", "caption2", "skip", "esc"),
              ("word", "tag", "agents", "skip", "esc"))


OUTSIDE = V.RINGS[-1] + V.BAND / 2 + 24  # where a probe's tag outside the rings starts (from the centre)


class VaultRenderer(Renderer):
    TIMELINE = V
    LAYOUT = VaultLayout

    def __init__(self, mode=None, font=None):
        super().__init__(mode, font)
        self.shapes = [self.ring_shapes(k) for k in range(len(V.RINGS))]

    def ground(self):
        return mix(self.pal.bg, self.pal.accent, 0.13 if self.pal.dark else 0.045)

    def ink(self):
        """The blueprint's line colour."""
        pal = self.pal
        return mix(pal.accent, QColor("#ffffff"), 0.25) if pal.dark else pal.accent_deep

    def paint_backdrop(self, p, width, height):
        """Blueprint paper (in a light theme), the stage's corner marks (none by the Skip button); the grid is
        paint_under's."""
        pal, L = self.pal, self.layout
        if not pal.dark:
            paper = QLinearGradient(0, 0, 0, height)
            paper.setColorAt(0, QColor("#f3f5f4"))
            paper.setColorAt(1, mix(QColor("#f3f5f4"), pal.bg_bottom, 0.6))
            p.fillRect(QRectF(0, 0, width, height), paper)
        ink = self.ink()
        p.setPen(QPen(faded(ink, 0.35), max(1.0, 1.2 * L.s)))
        keep = L.skip.adjusted(-16, -16, 16, 16)
        for cx, cy in ((24, 24), (V.WIDTH - 24, 24), (24, V.HEIGHT - 24), (V.WIDTH - 24, V.HEIGHT - 24)):
            x, y, r = L.ox + cx * L.s, L.oy + cy * L.s, 10 * L.s
            if keep.intersects(QRectF(x - r, y - r, 2 * r, 2 * r)):
                continue
            p.drawLine(QPointF(x - r, y), QPointF(x + r, y))
            p.drawLine(QPointF(x, y - r), QPointF(x, y + r))

    def paint_bridge(self, p, L, s):
        """The innermost ring, last of the rings closing in, rising to the title card and becoming the mark's
        square; the agent's core going with it, its "ai" becoming the mark's letters (the agent is in the mark)."""
        st = s.get("story")
        if not st or s["reduced"] or st["bridge"] <= 0:
            return
        m = s["mark"]
        if m["square"] < 1:
            cx, cy = V.CENTRE
            r = V.RINGS[0]
            outline = [(cx + r * math.sin(2 * math.pi * j / 96), cy - r * math.cos(2 * math.pi * j / 96))
                       for j in range(96)]
            self.morph(p, L, outline, st["bridge"], self.ink(), V.BAND * 0.6)
        if m["shield"] < 1 or m["tick"] < 1:  # (the core's "ai" and cursor become the mark's)
            self.agent_into_mark(p, L, QPointF(*V.CENTRE), 1.0, st["bridge"], m, (0.9 + 0.3 * st["pulse"]))

    def paint_under(self, p, L, s):
        """The blueprint's grid: a fine one with a coarser one over it, strongest around the rings; it fades as
        the title card comes."""
        def grid(q, width, height):
            pal = self.pal
            ink = self.ink()
            for step, (strong, weak) in ((20, (0.05, 0.03)), (100, (0.12, 0.06) if pal.dark else (0.13, 0.07))):
                spacing = step * L.s
                if spacing < 5:
                    continue
                q.setPen(QPen(faded(ink, strong), max(1.0, 0.8 * L.s) if step == 100 else 1.0))
                x = L.ox % spacing
                while x < width:
                    q.drawLine(QPointF(x, 0), QPointF(x, height))
                    x += spacing
                y = L.oy % spacing
                while y < height:
                    q.drawLine(QPointF(0, y), QPointF(width, y))
                    y += spacing
            mask = QRadialGradient(QPointF(L.ox + V.CENTRE[0] * L.s, L.oy + V.CENTRE[1] * L.s),
                                   math.hypot(width, height) * 0.6)  # (from strong to weak, outwards)
            mask.setColorAt(0, QColor(0, 0, 0, 255))
            mask.setColorAt(1, QColor(0, 0, 0, round(255 * 0.45)))
            from PySide6.QtGui import QPainter
            q.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationIn)
            q.fillRect(QRectF(0, 0, width, height), mask)
        if "grid" not in self.layer:
            self.layer["grid"] = self.paint_layer(L.width, L.height, self.ratio, grid)
        p.save()
        p.setOpacity(1 - 0.8 * s["recede"])
        p.drawPixmap(0, 0, self.layer["grid"])
        p.restore()

    @staticmethod
    def ring_shapes(k):
        """Ring K in its own units (centre 0, its notch at angle 0): the band without the notch, its ticks, its
        bolts."""
        r, half = V.RINGS[k], V.BAND / 2
        gap = math.degrees(V.NOTCH) / 2
        outer, inner = QRectF(-r - half, -r - half, 2 * (r + half), 2 * (r + half)), \
            QRectF(-r + half, -r + half, 2 * (r - half), 2 * (r - half))
        band = QPainterPath()
        band.arcMoveTo(outer, -gap)
        band.arcTo(outer, -gap, -(360 - 2 * gap))
        band.arcTo(inner, gap, 360 - 2 * gap)
        band.closeSubpath()
        ticks = QPainterPath()
        count = 72 if k > 1 else 48
        for j in range(count):
            angle = 2 * math.pi * j / count
            if abs(math.remainder(angle, 2 * math.pi)) < V.NOTCH / 2 + 0.03:
                continue
            length = 7.0 if j % 6 == 0 else 3.5
            a = r + half + 2
            ticks.moveTo(a * math.cos(angle), a * math.sin(angle))
            ticks.lineTo((a + length) * math.cos(angle), (a + length) * math.sin(angle))
        bolts = [QPointF(r * math.cos(a), r * math.sin(a)) for a in (math.pi * 2 / 3, math.pi * 4 / 3, math.pi)]
        return band, ticks, bolts

    # -- the story --

    def paint_story(self, p, L, s):
        st = s["story"]
        if st is None:
            return
        self.stage(p, L)
        self.paint_construction(p, st)
        rings = st["rings"]
        closing = max(st["close"]) > 0
        still = [k for k, ring in enumerate(rings) if ring["still"] and not closing]
        if closing:  # the rings closing in on the core, outside in (the innermost one: paint_bridge's)
            cx, cy = V.CENTRE
            for k, ring in enumerate(rings):
                f = st["close"][k]
                if (k == 0 and st["bridge"] > 0) or f >= 1:
                    continue
                p.save()
                p.setOpacity(p.opacity() * (1 - f if k else 1.0))  # (the innermost one stays: it goes on to the mark)
                scale = T.lerp(1.0, V.RINGS[0] / V.RINGS[k], f)  # (landing on the innermost ring, merging into it
                # before it leaves - review 8: they shrank through the core, a ghost ring left behind)
                p.translate(cx, cy)
                p.scale(scale, scale)
                p.translate(-cx, -cy)
                self.ring_body(p, k, ring)
                p.restore()
        elif still:  # the rings that do not move: one pixmap, made again only when that changes
            version = tuple((k, round(rings[k]["angle"], 4)) for k in still)
            out = V.RINGS[-1] + V.BAND / 2 + 16
            area = QRectF(V.CENTRE[0] - out, V.CENTRE[1] - out, 2 * out, 2 * out)
            self.latest(p, "vault-rings", version, area, lambda q: [self.ring_body(q, k, rings[k]) for k in still])
        for k, ring in enumerate(rings):
            if closing:
                break
            if ring["still"]:
                self.ring_hit(p, k, ring)
            else:
                self.paint_ring(p, k, ring)
        if st["bridge"] <= 0 or s["reduced"]:  # (then it is paint_bridge's: on its way into the mark)
            self.paint_core(p, st)
        self.paint_probes(p, L, st)
        p.save()
        p.setOpacity(p.opacity() * (1 - max(st["close"])))
        self.paint_legend(p, L, st)
        p.restore()
        p.save()  # the request's line, the terminal and the host: leaving together, the panels sliding right
        p.setOpacity(p.opacity() * st["aside"])
        if st["aside"] > 0:
            self.paint_request(p, st)
            p.translate(12 * (1 - st["aside"]), 0)
            self.paint_terminal(p, L, st)
            self.paint_chip(p, L, st)
        p.restore()
        p.restore()
        self.paint_caption(p, L, s)

    def paint_construction(self, p, st):
        """The centre lines (dash-dot) through the core, and the way out, drawing themselves from the middle."""
        f = st["lines"]
        if f <= 0:
            return
        ink = self.ink()
        cx, cy = V.CENTRE
        reach = 330 * f
        pen = QPen(self.solid(ink, 0.45), 1.1)
        pen.setDashPattern([14, 4, 2, 4])
        p.setPen(pen)
        p.drawLine(QPointF(cx - reach, cy), QPointF(cx + reach, cy))
        p.drawLine(QPointF(cx, cy - reach), QPointF(cx, cy + reach))
        pen = QPen(self.solid(ink, 0.25), 1.0)
        pen.setDashPattern([4, 5])
        p.setPen(pen)
        p.drawLine(polar(0, V.EXIT), polar(reach * 1.05, V.EXIT))
        p.setPen(QPen(self.solid(ink, 0.4 * f), 1.0))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(QPointF(cx, cy), 6, 6)

    def paint_ring(self, p, k, ring):
        pal = self.pal
        ink = self.ink()
        r, half = V.RINGS[k], V.BAND / 2
        cx, cy = V.CENTRE
        if 0 < ring["compass"] < 1 or (ring["compass"] >= 1 and ring["fill"] < 1):  # the compass at work
            start = ring["angle"]
            sweep = ring["compass"] * 2 * math.pi
            arc = QPainterPath()
            rect = QRectF(cx - r, cy - r, 2 * r, 2 * r)
            arc.arcMoveTo(rect, -math.degrees(start))
            arc.arcTo(rect, -math.degrees(start), -math.degrees(sweep))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(self.solid(ink, 0.7 * (1 - ring["fill"])), 1.2))
            p.drawPath(arc)
            if ring["compass"] < 1:
                tip = polar(r, start + sweep)
                p.setPen(QPen(self.solid(ink, 0.3), 1.0))
                p.drawLine(QPointF(cx, cy), tip)  # the compass' arm
                self.glow(p, tip, 16, pal.accent, 0.8)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(mix(pal.accent, QColor("#ffffff"), 0.5))
                p.drawEllipse(tip, 2.6, 2.6)
        if ring["fill"] <= 0:
            return
        self.ring_body(p, k, ring)
        if ring["lock"] > 0:  # locked: a flash running round it
            self.glow(p, polar(r, ring["angle"] + math.pi), 40, pal.accent, 0.7 * ring["lock"])
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(faded(mix(pal.accent, QColor("#ffffff"), 0.4), 0.8 * ring["lock"]), 2.4))
            grow = (1 - ring["lock"]) * 10
            p.drawEllipse(QPointF(cx, cy), r + half + grow, r + half + grow)
        self.ring_hit(p, k, ring)

    def ring_body(self, p, k, ring):
        """Ring K itself: its band (without the notch), its ticks and bolts, turned to its angle."""
        pal, ink = self.pal, self.ink()
        band, ticks, bolts = self.shapes[k]
        cx, cy = V.CENTRE
        p.save()
        p.setOpacity(p.opacity() * ring["fill"])
        p.translate(cx, cy)
        p.rotate(math.degrees(ring["angle"]))
        fill = faded(pal.accent, (0.16 if pal.dark else 0.11) + 0.25 * ring["lock"])
        p.setBrush(fill)
        p.setPen(QPen(self.solid(ink, 0.85), 1.4))
        p.drawPath(band)
        p.setPen(QPen(self.solid(ink, 0.55), 1.1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(ticks)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(faded(ink, 0.7))
        for bolt in bolts:
            p.drawEllipse(bolt, 2.6, 2.6)
        p.restore()

    def ring_hit(self, p, k, ring):
        pal = self.pal
        r = V.RINGS[k]
        cx, cy = V.CENTRE
        if ring["hit"] > 0:  # a probe stopped here: its arc lights up red
            for what, which, angle, _leave in V.PROBES:
                if which == k:
                    rect = QRectF(cx - r, cy - r, 2 * r, 2 * r)
                    arc = QPainterPath()
                    arc.arcMoveTo(rect, -math.degrees(angle) + 16)
                    arc.arcTo(rect, -math.degrees(angle) + 16, -32)
                    p.setPen(stroke(faded(pal.bad, 0.85 * ring["hit"]), V.BAND - 4, Qt.PenCapStyle.FlatCap))
                    p.drawPath(arc)

    def paint_core(self, p, st):
        """The agent at the core: the mark's tile, a dashed orbit turning around it."""
        f = st["core"]
        if f <= 0:
            return
        cx, cy = V.CENTRE
        p.save()
        p.translate(cx, cy)
        p.scale(f, f)
        p.setBrush(Qt.BrushStyle.NoBrush)
        pen = QPen(faded(self.pal.accent, 0.35), 1.0)
        pen.setDashPattern([3, 3])
        p.setPen(pen)
        p.rotate(math.degrees(st["spin"]))
        p.drawEllipse(QPointF(0, 0), V.CORE - 6, V.CORE - 6)
        p.restore()
        self.agent_tile(p, QPointF(cx, cy), f, st["blink"], 0.0, 0.0, 0.0, 0.9 + 0.3 * st["pulse"])

    def paint_probes(self, p, L, st):
        """The probes: out from the core, stopped at their ring with a shake, their tag with a lock."""
        pal = self.pal
        for k, probe in enumerate(st["probes"]):
            if probe["alpha"] > 0:
                _what, _ring, angle, _leave = V.PROBES[k]
                at = polar(probe["r"], angle) + QPointF(-math.sin(angle), math.cos(angle)) * probe["shake"] * 6
                colour = pal.bad if probe["stopped"] else mix(pal.bad, pal.fg, 0.35)
                p.save()
                p.setOpacity(p.opacity() * probe["alpha"])
                tail = [polar(max(V.CORE, probe["r"] - 7 * j), angle) for j in range(6)]
                if not probe["stopped"]:
                    for j in range(5):
                        p.setPen(stroke(self.solid(colour, 0.5 * (1 - j / 5)), 4.0 * (1 - j / 7)))
                        p.drawLine(tail[j], tail[j + 1])
                self.glow(p, at, 20, pal.bad, 0.5)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(colour)
                p.drawEllipse(at, 5.0, 5.0)
                p.restore()
            if probe["tag"] > 0:
                text = L.texts[f"probe{k}"]
                rect = QRectF((text.rect.left() - L.ox) / L.s - 30, (text.rect.top() - L.oy) / L.s - 4,
                              text.rect.width() / L.s + 40, text.rect.height() / L.s + 8)
                p.save()
                p.setOpacity(p.opacity() * probe["tag"])
                dot = QPointF(rect.left() + 14, rect.center().y())
                p.setPen(QPen(faded(pal.bad, 0.7), 1.2))  # its leader line, from outside the rings
                p.drawLine(*self.probe_leader(k, dot))
                p.setBrush(self.ground())  # (a halo in the ground's colour: clear of the lines under it)
                p.setPen(Qt.PenStyle.NoPen)
                halo = rect.adjusted(-3, -3, 3, 3)
                p.drawRoundedRect(halo, halo.height() / 2, halo.height() / 2)
                p.setBrush(pal.surface)
                p.setPen(QPen(mix(pal.surface, pal.bad, 0.6), 1.1))
                p.drawRoundedRect(rect, rect.height() / 2, rect.height() / 2)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(pal.bad)
                p.drawEllipse(dot, 8.5, 8.5)
                self.paint_lock(p, dot, 0.62, pal.on(pal.bad))
                self.texts(p, L, ((f"probe{k}", pal.fg),))
                p.restore()

    @staticmethod
    def probe_leader(k, dot):
        """Probe K's leader line to its tag's lock DOT: from the outer ring's edge on the probe's way out, not across
        the rings (review 7: a thin red line over the ring band was noise; the tag's lock carries the colour)."""
        return polar(V.RINGS[-1] + V.BAND / 2 + 4, V.PROBES[k][2]), dot

    @staticmethod
    def request_path():
        """The allowed request's way: straight out through the notches, then on to the host."""
        out = V.RINGS[-1] + V.BAND / 2 + 16
        start, edge = polar(V.CORE + 4, V.EXIT), polar(out, V.EXIT)
        end = QPointF(V.CHIP[0] - 6, V.CHIP[1] + V.CHIP[3] / 2)
        path = QPainterPath(start)
        path.lineTo(edge)
        path.cubicTo(edge + QPointF(math.cos(V.EXIT), math.sin(V.EXIT)) * 40, end - QPointF(80, 0), end)  # (turning
        # down sooner: 60+ units clear of the terminal's corner - review 8, it ran along it)
        return path, path.percentAtLength(out - V.CORE - 4)

    def paint_request(self, p, st):
        pal = self.pal
        req = st["request"]
        path, split = self.request_path()
        if req["lane"] > 0:  # the clunk: a light running out along the lane
            f = T.ease_out_cubic(req["lane"])
            point = path.pointAtPercent(split * f)
            self.glow(p, point, 30, pal.accent, 0.8 * (1 - f))
        if st["aligned"] > 0:  # the lane through the lined-up notches
            pen = QPen(self.solid(pal.ok, 0.55 * st["aligned"]), 1.6)
            pen.setDashPattern([3, 4])
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(partial(path, split, 24))
        if req["u"] > 1:
            p.setPen(stroke(self.solid(pal.ok, 0.45), 1.6))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(partial(path, split + (1 - split) * T.clamp(req["u"] - 1), 64))
        if req["alpha"] <= 0:
            return

        def at(u):
            return path.pointAtPercent(T.clamp(split * u if u <= 1 else split + (1 - split) * (u - 1)))
        p.save()
        p.setOpacity(p.opacity() * req["alpha"])
        for j in range(8):
            a, b = at(max(0.0, req["u"] - 0.04 * j)), at(max(0.0, req["u"] - 0.04 * (j + 1)))
            p.setPen(stroke(self.solid(pal.ok, 0.6 * (1 - j / 8)), 5.0 * (1 - j / 10)))
            p.drawLine(a, b)
        head = at(req["u"])
        self.glow(p, head, 26, pal.ok, 0.8)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(pal.ok)
        p.drawEllipse(head, 5.5, 5.5)
        if req["key"] > 0:  # the key the proxy added, riding along
            self.glow(p, head + QPointF(0, -30), 30, pal.gold, 0.6 * req["flash"] + 0.25)
            self.draw_key(p, head + QPointF(2, -30), 1.7 * req["key"], pal.gold)
        p.restore()
        if req["flash"] > 0:
            edge = polar(V.RINGS[-1], V.EXIT)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(faded(pal.gold, 0.8 * req["flash"]), 2.0))
            r = 14 + (1 - req["flash"]) * 40
            p.drawEllipse(edge, r, r)

    @staticmethod
    def draw_key(p, at, scale, colour):
        p.save()
        p.translate(at)
        p.scale(scale, scale)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(stroke(colour, 3.0 / max(1.0, scale ** 0.5)))
        p.drawEllipse(QPointF(-10, 0), 6, 6)
        p.drawLine(QPointF(-4, 0), QPointF(14, 0))
        p.drawLine(QPointF(8, 0), QPointF(8, 6))
        p.drawLine(QPointF(13, 0), QPointF(13, 5))
        p.restore()

    def number(self, p, L, centre, name):
        """A ring's number in its small circle (on the ring, and before its check in the terminal)."""
        ink = self.ink()
        p.setPen(QPen(ink, 1.3))
        p.setBrush(self.pal.surface)
        p.drawEllipse(centre, 13, 13)
        self.texts(p, L, ((name, ink),))

    def paint_legend(self, p, L, st):
        """The rings' numbers on them (left, on the centre line), each as its ring locks; the terminal's check with
        the same number names the ring."""
        pal = self.pal
        for k, ring in enumerate(st["rings"]):
            if ring["label"] > 0:
                p.save()
                p.setOpacity(p.opacity() * ring["label"])
                self.number(p, L, QPointF(V.CENTRE[0] - V.RINGS[k], V.CENTRE[1]), f"call{k}")
                p.restore()
            if ring["pulse"] > 0:  # as it locks: a light from its number to its line in the terminal
                start = QPointF(V.CENTRE[0] - V.RINGS[k], V.CENTRE[1])
                end = QPointF(V.TERMINAL[0] + 58, line_y(k + 1))
                f = T.ease_in_out_cubic(ring["pulse"])
                point = start + (end - start) * f
                self.glow(p, point, 22, pal.accent, 0.7 * math.sin(math.pi * ring["pulse"]))
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(faded(mix(pal.accent, QColor("#ffffff"), 0.4), math.sin(math.pi * ring["pulse"])))
                p.drawEllipse(point, 3.5, 3.5)

    def terminal_body(self, q, L):
        pal = self.pal
        x, y, w, h = V.TERMINAL
        rect = QRectF(x, y, w, h)
        self.shadow(q, rect, 14, 1.0, spread=30, drop=10)
        q.setBrush(pal.editor)
        q.setPen(QPen(mix(pal.hairline, self.ink(), 0.35), 1.2))
        q.drawRoundedRect(rect, 14, 14)
        q.setPen(QPen(pal.hairline, 1.0))
        q.drawLine(QPointF(x + 1, y + 30), QPointF(x + w - 1, y + 30))
        q.setPen(Qt.PenStyle.NoPen)
        for k in range(3):  # (quiet: three ink dots)
            q.setBrush(faded(pal.fg, 0.25))
            q.drawEllipse(QPointF(x + 20 + k * 16, y + 15), 4, 4)

    def terminal_line(self, p, L, k, typed):
        """Line K of the terminal, TYPED (0..1) of it, with its tick (a check) or its dot (the start)."""
        pal = self.pal
        x, y, _w, _h = V.TERMINAL
        count = len(checks())
        text = L.texts[f"line{k}"]
        colour = pal.fg if k == 0 else pal.accent if k == count - 1 else mix(pal.fg, pal.muted, 0.3)
        p.save()
        p.scale(1 / L.s, 1 / L.s)
        p.translate(-L.ox, -L.oy)
        shown = text.rect.width()
        if typed < 1:  # whole characters only
            shown = QFontMetricsF(text.font).horizontalAdvance(text.text[:int(typed * len(text.text))])
            p.setClipRect(QRectF(text.rect.left() - 2, text.rect.top() - 4, shown + 2, text.rect.height() + 8))
        draw_text(p, text, colour)
        p.restore()
        cy = line_y(k)
        if 0 < k < count - 1:  # a tick before each check, and the number of its ring
            p.setPen(stroke(pal.ok, 2.4))
            p.setBrush(Qt.BrushStyle.NoBrush)
            tick = QPainterPath(QPointF(x + 22, cy))
            tick.lineTo(x + 27, cy + 5)
            tick.lineTo(x + 36, cy - 5)
            p.drawPath(partial(tick, T.clamp(typed * 1.5), 12))
            p.save()
            p.setOpacity(p.opacity() * T.clamp(typed * 2))
            self.number(p, L, QPointF(x + 58, cy), f"num{k - 1}")
            p.restore()
        elif k == count - 1:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(pal.accent)
            p.drawEllipse(QPointF(x + 29, cy), 4.5 * typed, 4.5 * typed)
        return QPointF((text.rect.left() - L.ox) / L.s + shown / L.s + 4, cy - 9)

    def paint_terminal(self, p, L, st):
        """The terminal: the command, then a ticked line per ring as it locks, then the agent's start. Its body
        and the lines already typed come from one pixmap (made again when a line is complete)."""
        pal = self.pal
        term = st["terminal"]
        if term["in"] <= 0:
            return
        x, y, w, h = V.TERMINAL
        count = len(checks())
        done = min(count, int(term["lines"]))
        p.save()
        p.setOpacity(p.opacity() * term["in"])
        p.translate(0, (1 - term["in"]) * 16)

        def still(q):
            self.terminal_body(q, L)
            for k in range(done):
                self.terminal_line(q, L, k, 1.0)
        self.latest(p, "vault-terminal", done, QRectF(x - 50, y - 50, w + 100, h + 100), still)
        caret = None
        if done < count and term["lines"] > done:
            caret = self.terminal_line(p, L, done, term["lines"] - done)
        elif done < count:
            caret = QPointF((L.texts[f"line{done}"].rect.left() - L.ox) / L.s + 4, line_y(done) - 9)
        if caret is not None and term["caret"]:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(pal.accent)
            p.drawRect(QRectF(caret.x(), caret.y(), 2.4, 18))
        p.restore()

    def paint_chip(self, p, L, st):
        """The host the allowed request reaches (the chip of every intro): its name, its badge, the key the proxy
        added there (it stays), and that it was added there."""
        pal = self.pal
        shown = st["chip"]
        if shown <= 0:
            return
        req = st["request"]
        x, y, w, h = V.CHIP
        rect = QRectF(x + (1 - shown) * 24, y, w, h)
        p.save()
        p.setOpacity(p.opacity() * shown)
        self.chip_body(p, rect)
        self.texts(p, L, (("host", pal.fg),), dx=(1 - shown) * 24 * L.s)
        if req["badge"] > 0:
            self.chip_status(p, rect, {"badge": req["badge"], "verdict": "allow"})
            key = QPointF(rect.right() - 40, rect.center().y())
            spring = T.spring(req["badge"])
            if req["badge"] < 1:  # it lands: a ring of light going out
                g = T.ease_out_cubic(req["badge"])
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(QPen(faded(pal.gold, 0.7 * (1 - g)), 1.5))
                p.drawEllipse(key, 8 + 32 * g, 8 + 32 * g)
            self.draw_key(p, key, 1.6 * spring, pal.gold)
            p.setOpacity(p.opacity() * req["badge"])
            self.texts(p, L, (("keyed", pal.fg),))
        p.restore()
