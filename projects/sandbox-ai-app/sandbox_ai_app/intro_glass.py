"""The "Glass cube" intro (intro_glass_timeline.py tells the story; this draws it, on intro.py's machinery).

A glass cube, turned in 3D and projected on the stage, with a network of light growing inside it; the walls
ripple where a tendril touches them, the port in the right wall (the proxy) lets two signals out to their hosts
and bounces a third. Ripples and the port are drawn in the plane of their face (an affine transform per face).
"""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, QSizeF, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen, QPolygonF, QTransform

from . import intro_glass_timeline as G, intro_timeline as T
from .i18n import tr
from .intro import AGENT_MARK, Layout, Renderer, faded, from_top, glow, mix, partial, resample_corners, stroke

def captions():
    return (tr('Your AI agent works inside the glass.'),
            tr('The only way out is the proxy.'),
            tr('Allowed hosts pass. Others bounce off.'))


RIPPLE_MAX = 0.35  # a ripple's largest radius (face units: a wall is 2 across)
BACK_RIPPLE = 0.25  # ... on a wall seen from behind, at most this strong (review 7: it read as on the network)

LABEL_HALF, LABEL_GAP = 14.0, 12.0  # the port's name: half its height, its gap to the cube's outline
LABEL_BEAM = 6.0  # ... and at least this far under the lowest beam


def letters_from(cube):
    """Where the agent's letters are on their way into the mark (their middle; stage units): from the agent's node
    to the middle of the cube's front face over the first half of its way in, then with it - the letters centre in
    the square as it forms and land with it (review 9: from the node, upper right, straight for the title card,
    they rode on the square's right edge)."""
    x, y, _ = G.project(G.NODES[0], cube)
    y -= (62.7 - 60) / 84 * AGENT_MARK * 1.5  # (the tile's letters sit above its middle)
    front = [G.project(corner, cube)[:2] for corner in G.CORNERS if corner[2] == 1]
    cx, cy = sum(a for a, _ in front) / len(front), sum(b for _, b in front) / len(front)
    f = T.ease_out_cubic(T.clamp(cube["into_mark"] / 0.5))
    return T.lerp(x, cx, f), T.lerp(y, cy, f)


def beam_path(index, cube):
    """The beam from the port to host INDEX's chip (stage units)."""
    x, y, _ = G.project(G.on_face(G.PORT[0], G.PORT[1], G.PORT[2], -0.04), cube)
    start, end = QPointF(x, y), QPointF(G.CHIP[0] - 4, G.CHIP_Y[index])
    path = QPainterPath(start)
    path.cubicTo(start + QPointF(120, 0), end - QPointF(120, 0), end)
    return path


def silhouette_right(cube, top, bottom):
    """The cube's outline (all of it, projected) at its rightmost between heights TOP and BOTTOM (stage units)."""
    points = [G.project(corner, cube)[:2] for corner in G.CORNERS]
    found = [x for x, y in points if top <= y <= bottom]
    for (xa, ya), (xb, yb) in ((a, b) for a in points for b in points if a < b):
        for y in (top, bottom):
            if min(ya, yb) <= y <= max(ya, yb) and ya != yb:
                found.append(xa + (xb - xa) * (y - ya) / (yb - ya))
    return max(found) if found else max(x for x, _ in points)


class GlassLayout(Layout):
    """The glass cube's texts: its hosts and the port's name."""

    def captions(self):
        return captions()

    def summary(self):
        return tr('The walls hold. Only allowed hosts get out.')

    def build_story(self):
        left = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        cx, cw, ch = G.CHIP
        for k, (host, _, _) in enumerate(G.SIGNALS):
            self.add(f"host{k}", host, 20, self.rect(cx + 52, G.CHIP_Y[k] - ch / 2 + 7, cw - 68, ch - 14), left,
                     mono=True, least=12)
        self.proxy_below = 0.0
        settled = G.cube_state(5.0)
        for _ in range(2):  # (a long name - "Välityspalvelin" - set lower, under the lowest beam: review 8)
            x, y = self.port_label_at(settled, self.proxy_below)
            text = self.add("proxy", tr("Proxy"), 18, self.rect(x, y - 13, 180, 26), left, least=12)
            right = x + text.rect.width() / self.s + 6
            beam = beam_path(len(G.SIGNALS) - 1, settled)
            under = max(beam.pointAtPercent(j / 200).y() for j in range(201)
                        if x - 6 <= beam.pointAtPercent(j / 200).x() <= right)
            need = under + LABEL_BEAM + LABEL_HALF - y
            if need <= 0:
                break
            self.proxy_below += need

    @staticmethod
    def port_label_at(cube, below=0.0):
        """Where the port's name starts (its left, its middle; stage units): close below the port (BELOW further: a
        long name, under the beams), set tight to the right of the cube's outline there - no line to it: any line
        from the port out would cross the glass (review 7)."""
        _x, y, _ = G.project(G.on_face(G.PORT[0], G.PORT[1], G.PORT[2]), cube)
        y += G.PORT_RADIUS * cube["size"] + 18 + below  # (close under the port: its name, not the corner's -
        # review 8, 40 under it it read as the corner's)
        return silhouette_right(cube, y - LABEL_HALF, y + LABEL_HALF) + LABEL_GAP, y

    GROUPS = (("host0", "host1", "host2", "host3", "proxy", "caption0", "skip", "esc"),
              ("word", "tag", "agents", "skip", "esc"))


class GlassRenderer(Renderer):
    TIMELINE = G
    LAYOUT = GlassLayout

    def ground(self):
        return mix(self.pal.bg, self.pal.accent, 0.09 if self.pal.dark else 0.05)

    def paint_bridge(self, p, L, s):
        """The shrinking cube, face-on, its front face becoming the mark's square: one shape, its line turning from
        the glass's teal hairline to the mark's ink brackets; the other edges fading."""
        st = s.get("story")
        if not st or s["reduced"]:
            return
        cube = st["cube"]
        if cube["into_mark"] <= 0:
            return
        if s["mark"]["square"] >= 1:
            if st["seed"] > 0 and (s["mark"]["shield"] < 1 or s["mark"]["tick"] < 1):  # (its letters until the mark's)
                self.agent_into_mark(p, L, QPointF(*T.MARK_TITLE[:2]), 1.5, 1.0, s["mark"])
            return
        points = [G.project(corner, cube) for corner in G.CORNERS]
        g = cube["bridge"]
        if g < 1:
            self.stage(p, L)
            p.setOpacity(p.opacity() * (1 - g))
            self.paint_edges(p, points, cube, back=True)
            self.paint_edges(p, points, cube, back=False)
            p.restore()
        front = [(x, y) for (x, y, _z), corner in zip(points, G.CORNERS) if corner[2] == 1]
        colour = QColor("#7fd3c9") if self.pal.dark else mix(self.pal.accent, self.pal.fg, 0.15)
        self.morph(p, L, resample_corners(from_top(front)), g, colour, 1.75, shape=cube["shape"])
        if st["seed"] > 0:  # the agent inside the glass becomes the mark's letters (review 8: it vanished from the
            # box, its letters coming 0.25 s later; a grey tile on light)
            self.agent_into_mark(p, L, QPointF(*letters_from(cube)), 1.5 * st["seed"], cube["into_mark"], s["mark"],
                                 here=True)

    def paint_backdrop(self, p, width, height):
        """(No grid: the cube is the only geometry.)"""

    # -- the story --

    def paint_story(self, p, L, s):
        st = s["story"]
        if st is None:
            return
        self.stage(p, L)
        cube = st["cube"]
        points = [G.project(corner, cube) for corner in G.CORNERS]
        quads = {face: self.face_quad(face, cube) for face, *_ in G.FACES}
        seen = {face: G.facing(face, cube) for face, *_ in G.FACES}
        inner = 1 - cube["into_mark"]
        self.paint_floor(p, cube, st)
        # the far side: back walls and edges, seen through the glass
        for face, *_ in G.FACES:  # (their glass is too faint to be drawn: only their ripples)
            if seen[face] <= 0:
                self.paint_face(p, face, quads[face], cube, st, front=False)
        if cube["into_mark"] <= 0:  # (then: paint_bridge, over the receding scene)
            self.paint_edges(p, points, cube, back=True)
        if inner > 0.01:
            p.save()
            p.setOpacity(p.opacity() * inner)
            self.paint_network(p, cube, st)
            self.paint_tendrils(p, cube, st)
            self.paint_signals_inside(p, cube, st)
            p.restore()
        for face, *_ in G.FACES:
            if seen[face] > 0:
                self.paint_face(p, face, quads[face], cube, st, front=True)
        if cube["into_mark"] <= 0:
            self.paint_edges(p, points, cube, back=False)
        if inner > 0.01:
            p.save()
            p.setOpacity(p.opacity() * inner)
            self.paint_port(p, quads[G.PORT[0]], cube, st)
            p.setOpacity(p.opacity() * st["hosts"])
            self.paint_outside(p, L, cube, st, s)
            p.restore()
        p.restore()
        self.paint_caption(p, L, s)

    @staticmethod
    def face_quad(face, cube):
        corners = [G.project(G.on_face(face, u, v), cube) for u, v in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        return QPolygonF([QPointF(x, y) for x, y, _ in corners])

    @staticmethod
    def face_transform(quad):
        """Face units (-1..1 on each axis) to the stage, through the projected QUAD: an affine map by three of its
        corners (the perspective is gentle; an affine transform is much cheaper to paint through than a
        projective one)."""
        origin, right, down = quad[0], quad[1], quad[3]
        ax, bx = (right - origin) / 2, (down - origin) / 2
        centre = origin + ax + bx
        return QTransform(ax.x(), ax.y(), bx.x(), bx.y(), centre.x(), centre.y())

    def paint_floor(self, p, cube, st):
        """A soft shadow under the floating cube."""
        pal = self.pal
        x, y = cube["cx"], cube["cy"] + G.SIZE * 1.78
        strength = cube["glass"] * (1 - cube["into_mark"])
        if strength <= 0.01:
            return
        for name, radius, colour, alpha in (
                ("shadow", G.SIZE * 1.5, QColor("#000000") if pal.dark else pal.fg, 0.55 if pal.dark else 0.16),
                ("light", G.SIZE * 1.1, pal.accent, pal.glow * 0.9 * (0.7 + 0.3 * st["breath"]))):
            def squashed(q, radius=radius, colour=colour):  # (painted once, a flat ellipse of light)
                q.translate(x, y)
                q.scale(1.0, 0.2)
                glow(q, QPointF(0, 0), radius, colour, 1.0)
            p.save()
            p.setOpacity(p.opacity() * T.clamp(alpha * strength))
            self.cached(p, ("glass-floor", name), QRectF(x - radius, y - radius * 0.2, 2 * radius, radius * 0.4),
                        squashed)
            p.restore()

    def paint_face(self, p, face, quad, cube, st, front):
        """A wall: tinted glass (the near ones with a sheen and the gleam passing), its ripples. The glass is the
        projected quad itself, its gradients from corner to corner (cheap at every size); only the ripples are
        drawn in the face's plane, clipped to it, while there are any."""
        pal = self.pal
        glass = cube["glass"] * cube["fade"]
        if glass <= 0:
            return
        corner, opposite = quad[0], quad[2]
        p.setPen(Qt.PenStyle.NoPen)
        impact = max([t["flash"] for t in st["tendrils"] if t["face"] == face] or [0.0])
        if front or impact > 0:  # a tint from the top down (teal 6% to nothing); a wall flashes where it is hit
            box = quad.boundingRect()
            tint = QLinearGradient(0, box.top(), 0, box.bottom())
            top = (0.06 + 0.15 * impact) * glass if front else 0.15 * impact * glass
            tint.setColorAt(0, faded(pal.accent, top))
            tint.setColorAt(1, faded(pal.accent, 0.15 * impact * glass))
            p.setBrush(tint)
            p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
            p.drawPolygon(quad)
            p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        if front and 0 < cube["gleam"] < 1:  # a light passing over the glass, once
            f = -1.1 + 3.2 * T.ease_in_out_cubic(cube["gleam"])
            band = QLinearGradient(corner, opposite)
            shine = mix(pal.accent, QColor("#ffffff"), 0.6)  # (a cool light, at most 6 %: no grey smear)
            peak, half = 0.06, 0.14
            for at, alpha in ((f - half, 0.0), (f, peak), (f + half, 0.0)):
                if 0 <= at <= 1:
                    band.setColorAt(at, faded(shine, alpha))
            band.setColorAt(0, faded(shine, max(0.0, 1 - abs(f) / half) * peak))
            band.setColorAt(1, faded(shine, max(0.0, 1 - abs(1 - f) / half) * peak))
            p.setBrush(band)
            p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
            p.drawPolygon(quad)
            p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        ripples = [(QPointF(t["u"], t["v"]), t["ripple"], pal.accent, 3, 1.0) for t in st["tendrils"]
                   if t["face"] == face and t["ripple"] is not None and not t["port"]]
        if face == G.PORT[0]:
            ripples += [(QPointF(G.PORT[1], G.PORT[2]), signal["back"], pal.bad, 4, 1.5) for signal in st["signals"]
                        if signal["verdict"] == "block" and signal["state"] == "blocked" and signal["back"] < 1]
        if not ripples:
            return
        p.save()
        clip = QPainterPath()
        clip.addPolygon(quad)
        p.setClipPath(clip)
        p.setTransform(self.face_transform(quad), True)
        p.setBrush(Qt.BrushStyle.NoBrush)
        for centre, f, colour, rings, reach in ripples:
            self.ripple(p, centre, f, colour, front, rings, reach)
        p.restore()

    def ripple(self, p, centre, f, colour, front, rings=3, reach=1.0):
        """Rings spreading over a wall from CENTRE (face units) as F goes 0..1."""
        for k in range(rings):
            g = (f - k * 0.16) / (1 - (rings - 1) * 0.16)
            if not 0 < g < 1:
                continue
            r = 0.04 + (RIPPLE_MAX - 0.04) * min(1.0, reach) * T.ease_out_cubic(g)  # (on its wall, not over it all)
            alpha = (1 - g) ** 1.4 * (0.95 if front else BACK_RIPPLE)  # (fading to nothing; a far wall's faint)
            p.setPen(QPen(faded(colour, alpha), 0.028 * (1 - 0.5 * g)))
            p.drawEllipse(centre, r, r)

    def paint_edges(self, p, points, cube, back):
        """The cube's edges: the ones behind thin and faint, the near ones crisp (a highlight on the top front
        one), each drawing itself."""
        pal = self.pal
        fade = cube["fade"]
        if fade <= 0:
            return
        front = QColor("#7fd3c9") if pal.dark else mix(pal.accent, pal.fg, 0.15)
        p.save()
        p.setOpacity(p.opacity() * fade)
        top_front = None
        for k, (a, b) in enumerate(G.EDGES):
            f = cube["edges"][k]
            if f <= 0:
                continue
            (xa, ya, za), (xb, yb, zb) = points[a], points[b]
            behind = (za + zb) / 2 < -0.35
            if behind != back:
                continue
            end = QPointF(T.lerp(xa, xb, f), T.lerp(ya, yb, f))
            if back:
                p.setPen(stroke(faded(pal.accent, 0.35), 1.0))
            else:
                p.setPen(stroke(front, 1.75))
                if G.CORNERS[a][1] == G.CORNERS[b][1] == 1 and f >= 1 and \
                        (top_front is None or za + zb > top_front[0]):
                    top_front = (za + zb, QPointF(xa, ya), end)
            p.drawLine(QPointF(xa, ya), end)
            if 0 < f < 1 and not back:  # the drawing point glows
                self.glow(p, end, 16, pal.accent, 0.7)
        if top_front is not None and pal.dark:
            p.setPen(stroke(QColor(255, 255, 255, 128), 1.0))
            p.drawLine(top_front[1] + QPointF(0, 1.2), top_front[2] + QPointF(0, 1.2))
        p.restore()

    @staticmethod
    def depth_alpha(z):
        return 0.38 + 0.62 * T.clamp((z + 1.4) / 2.8)

    def link_points(self, k, cube, f=1.0):
        """The link to node K, projected, its first F drawn."""
        path = G.LINK_PATHS[k]
        lengths = [math.dist(a, b) for a, b in zip(path, path[1:])]
        walk = f * sum(lengths)
        points = [G.project(path[0], cube)]
        for (a, b), length in zip(zip(path, path[1:]), lengths):
            if walk >= length:
                points.append(G.project(b, cube))
                walk -= length
            else:
                g = walk / length if length else 0.0
                points.append(G.project(tuple(T.lerp(x, y, g) for x, y in zip(a, b)), cube))
                break
        return points

    def paint_network(self, p, cube, st):
        """The agent's work: links along the grid, square corners; nodes in three sizes, only the hubs glowing;
        signals running along the links; the agent at the root."""
        pal = self.pal
        projected = [G.project(node, cube) for node in G.NODES]
        bright = mix(pal.accent, QColor("#ffffff"), 0.45 if pal.dark else 0.1)
        for k in range(1, G.NODE_COUNT):
            f = st["tree"][k]
            if f <= 0:
                continue
            points = self.link_points(k, cube, f)
            alpha = self.depth_alpha(sum(z for _, _, z in points) / len(points))
            path = QPainterPath(QPointF(points[0][0], points[0][1]))
            for x, y, _ in points[1:]:
                path.lineTo(x, y)
            pen = stroke(faded(pal.accent, 0.3 + 0.45 * alpha), 1.0 + 0.6 * alpha)
            pen.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(path)
        for k, f, strength in st["pulses"]:
            points = self.link_points(k, cube, f)
            x, y, _ = points[-1]
            point = QPointF(x, y)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(faded(bright, strength))
            p.drawEllipse(point, 2.0, 2.0)
        order = sorted(range(1, G.NODE_COUNT), key=lambda k: projected[k][2])
        for k in order:
            f = st["nodes"][k]
            if f <= 0:
                continue
            x, y, z = projected[k]
            alpha = self.depth_alpha(z)
            radius = (5.0 if k in G.HUBS else 3.5 if G.CHILDREN[k] else 2.5) * f
            if k in G.HUBS:
                self.glow(p, QPointF(x, y), 22, pal.accent, pal.glow * 2.2 * min(f, 1.0))
            self.dot(p, QPointF(x, y), radius, mix(pal.accent, bright, round(alpha * 4) / 4))
        if st["seed"] > 0 and st["cube"]["into_mark"] <= 0:  # the agent, at the root of its work (then: paint_bridge,
            x, y, _ = projected[0]  # its letters flying into the mark)
            self.agent_tile(p, QPointF(x, y), 1.5 * st["seed"], st.get("blink", 1.0), 0.0, 0.0)

    def dot(self, p, centre, radius, colour):
        """A round dot, from a small pixmap per colour and size (in half steps): the network has many."""
        radius = max(0.5, round(radius * 2) / 2)
        size = 2 * radius + 2

        def paint(q):
            q.setPen(Qt.PenStyle.NoPen)
            q.setBrush(colour)
            q.drawEllipse(QPointF(size / 2, size / 2), radius, radius)
        pixmap = self.sprite(("dot", colour.rgb(), radius), QSizeF(size, size), paint)
        self.blit(p, QRectF(centre.x() - size / 2, centre.y() - size / 2, size, size), pixmap)

    def paint_tendrils(self, p, cube, st):
        """The tendrils reaching for the walls (a bright tip; it recoils from a wall that holds)."""
        pal = self.pal
        for tendril in st["tendrils"]:
            f = tendril["grow"] * (1 - tendril["back"])
            if f <= 0:
                continue
            xa, ya, za = G.project(G.NODES[tendril["node"]], cube)
            xb, yb, zb = G.project(tendril["end"], cube)
            tip = QPointF(T.lerp(xa, xb, f), T.lerp(ya, yb, f))
            alpha = self.depth_alpha((za + zb) / 2)
            path = QPainterPath(QPointF(xa, ya))
            path.lineTo(tip)
            p.setPen(stroke(faded(pal.accent, 0.75 * alpha), 1.6))
            p.drawPath(path)
            self.glow(p, tip, 14, pal.accent, 0.6 * alpha)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(mix(pal.accent, QColor("#ffffff"), 0.4))
            p.drawEllipse(tip, 2.6, 2.6)

    def signal_point(self, signal, cube):
        """Where SIGNAL is on the stage (inside: along the network to the port; outside: on its beam)."""
        if signal["u"] <= 1:
            f = signal["u"] if signal["state"] != "blocked" else 1 - 0.5 * signal["back"]
            x, y, _ = G.project(G.along(G.PATH, f), cube)
            return QPointF(x, y)
        return self.beam(signal["host"], cube).pointAtPercent(T.clamp(signal["u"] - 1))

    def beam(self, host, cube):
        return beam_path([h for h, _, _ in G.SIGNALS].index(host), cube)

    def paint_signals_inside(self, p, cube, st):
        pal = self.pal
        for signal in st["signals"]:
            if signal["alpha"] <= 0 or signal["u"] > 1:
                continue
            colour = pal.bad if signal["state"] == "blocked" else pal.ok if signal["verdict"] == "allow" and \
                signal["u"] > 0.75 else mix(pal.accent, QColor("#ffffff"), 0.35)
            p.save()
            p.setOpacity(p.opacity() * signal["alpha"])
            trail = [self.signal_point(dict(signal, u=max(0.0, signal["u"] - 0.06 * k)), cube) for k in range(7)]
            for k in range(6):
                p.setPen(stroke(self.solid(colour, 0.6 * (1 - k / 6)), 4.5 * (1 - k / 8)))
                p.drawLine(trail[k], trail[k + 1])
            point = self.signal_point(signal, cube)
            self.glow(p, point, 24, colour, 0.75)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(colour)
            p.drawEllipse(point, 5.0, 5.0)
            p.restore()

    def paint_port(self, p, quad, cube, st):
        """The port in the right wall: a round opening (a ring, softly filled), lit when its tendril arrives,
        flashing per signal."""
        pal = self.pal
        port = st["port"]
        if port["in"] <= 0:
            return
        colour = mix(pal.accent, getattr(pal, port["kind"]), port["flash"])
        x, y, _ = G.project(G.on_face(G.PORT[0], G.PORT[1], G.PORT[2]), cube)
        light = pal.glow + 0.5 * port["flash"] + 0.35 * port.get("pulse", 0.0)  # (softly calling until it is found)
        self.glow(p, QPointF(x, y), 34 + 24 * port["flash"], colour, light * port["in"])
        p.save()
        p.setTransform(self.face_transform(quad), True)
        centre, r = QPointF(G.PORT[1], G.PORT[2]), G.PORT_RADIUS * (0.6 + 0.4 * port["in"])
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(faded(pal.accent, 0.16 * port["in"]))
        p.drawEllipse(centre, r, r)
        if port["flash"] > 0 or 0 < port["reach"] < 1:  # lit inside as a signal passes (or the tendril arrives)
            light = max(port["flash"], 1 - T.clamp(port["reach"])) if port["reach"] > 0 else port["flash"]
            p.setBrush(faded(colour, 0.6 * light))
            p.drawEllipse(centre, r * 0.8, r * 0.8)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(faded(colour, port["in"]), 2.0 / max(1.0, cube["size"])))  # (2 units wide on the stage)
        p.drawEllipse(centre, r, r)
        p.restore()

    def paint_outside(self, p, L, cube, st, s):
        """The beams from the port to the hosts, the hosts with their badges, the signals outside, the port's
        name."""
        pal = self.pal
        shown = st["port"]["in"]
        if shown > 0:
            x, y = GlassLayout.port_label_at(cube, getattr(L, "proxy_below", 0.0))
            x0, y0 = GlassLayout.port_label_at(G.cube_state(5.0), getattr(L, "proxy_below", 0.0))
            p.save()
            p.setOpacity(p.opacity() * shown)
            self.texts(p, L, (("proxy", faded(pal.fg, 0.75)),), dx=(x - x0) * L.s, dy=(y - y0) * L.s)
            p.restore()
        for index, signal in enumerate(st["signals"]):
            chip = st["chips"][index]
            ghost = st.get("ghosts", st["chips"])[index]  # (there faintly first, while the cube waits)
            if max(chip, ghost) <= 0:
                continue
            p.save()
            p.setOpacity(p.opacity() * max(chip, G.GHOST * ghost + (1 - G.GHOST) * chip))
            if chip <= 0:
                self.paint_chip(p, L, index, signal, (1 - ghost) * 20)
                p.restore()
                continue
            path = partial(self.beam(signal["host"], cube), T.clamp(shown * chip), 40)
            colour, dashed = pal.line, False
            if signal["badge"] > 0:
                colour = mix(pal.line, pal.bad if signal["verdict"] == "block" else pal.ok, 0.85 * signal["badge"])
                dashed = signal["verdict"] == "block"
            pen = QPen(colour, 1.6)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            if dashed:
                pen.setDashPattern([2, 4])
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(path)
            self.paint_chip(p, L, index, signal, (1 - max(chip, ghost)) * 20)
            p.restore()
        for signal in st["signals"]:
            if signal["alpha"] <= 0 or signal["u"] <= 1:
                continue
            p.save()
            p.setOpacity(p.opacity() * signal["alpha"])
            trail = [self.signal_point(dict(signal, u=max(1.0, signal["u"] - 0.05 * k)), cube) for k in range(7)]
            for k in range(6):
                p.setPen(stroke(self.solid(pal.ok, 0.55 * (1 - k / 6)), 4.5 * (1 - k / 8)))
                p.drawLine(trail[k], trail[k + 1])
            point = trail[0]
            self.glow(p, point, 24, pal.ok, 0.7)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(pal.ok)
            p.drawEllipse(point, 5.0, 5.0)
            p.restore()

    def paint_chip(self, p, L, index, signal, dx):
        """Host INDEX: the chip (every intro's) with its name and, once decided, its status."""
        cx, cw, ch = G.CHIP
        rect = QRectF(cx + dx, G.CHIP_Y[index] - ch / 2, cw, ch)
        if dx == 0:  # (still: from a pixmap made once)
            self.cached(p, ("glass-chip", index), rect.adjusted(-40, -40, 40, 40),
                        lambda q: self.glass_chip(q, L, index, rect))
        else:
            self.glass_chip(p, L, index, rect, dx)
        self.chip_status(p, rect, signal)

    def glass_chip(self, p, L, index, rect, dx=0.0):
        self.chip_body(p, rect)
        self.texts(p, L, ((f"host{index}", self.pal.fg),), dx=dx * L.s)
