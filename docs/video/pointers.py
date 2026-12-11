"""Pointers for the learning videos: a red box around, or an arrow towards, a part of a screenshot of the app.

A caption of an "app" scene of docs/video/storyboard.py names the parts of the picture it talks about:

    T("The switch at the top right changes the view.", "Der Schalter oben rechts wechselt die Ansicht.",
      show=[{"what": "launch.view-switch", "how": "box+arrow", "label": T("Board or Expert", "Board oder Experte")}])

`what` is the key of an element (docs/video/capture_app.py ELEMENTS, which also finds it in the app and records its
rectangle next to each screenshot, NAME-LANG.json), `how` is "box", "arrow" or "box+arrow", `label` an optional short
text in a pill beside the arrow (or the box). The pointer is shown while its caption is spoken, with a short fade in
and out; the box grows a little once at its appearance.

This module has the parts that need no renderer: the checks of a `show` list, the mapping of a rectangle of the
screenshot into the picture of the video, the timing and the placement of the arrow and its label (it picks the side
automatically, inside the frame and clear of the element). `draw` paints a pointer with Pillow (only that function needs it).
"""
import math

RED = "#e5484d"
HOWS = ("box", "arrow", "box+arrow")
FADE = 0.25  # seconds of fade in and fade out
PULSE = 0.6  # seconds the box takes to settle once, after it appears
PULSE_GROW = 11  # px (at 1920 x 1080) the box is larger at its appearance
PAD = 7  # px between the element and its box
GAP = 9  # px between the arrow's tip and the element (or its box)
LENGTH = 120  # px, the arrow's length (shortened where there is no room)
STEPS = 8  # frames with the same step look the same


# -- the storyboard's `show` lists --------------------------------------------------------------------------------


def problems(show, known=None):
    """What is wrong with a `show` list (a list of strings; empty when it is well formed). KNOWN: the element keys
    that exist (every `what` must be one of them)."""
    if not isinstance(show, list) or not show:
        return ["show is a non-empty list"]
    found = []
    for index, item in enumerate(show):
        where = f"show[{index}]"
        if not isinstance(item, dict) or not set(item) <= {"what", "how", "label"} or "what" not in item:
            found.append(f"{where}: a dictionary with what, how and an optional label")
            continue
        if not isinstance(item["what"], str) or not item["what"]:
            found.append(f"{where}: what is an element key")
        elif known is not None and item["what"] not in known:
            found.append(f"{where}: unknown element {item['what']!r}")
        if item.get("how", "box") not in HOWS:
            found.append(f"{where}: how is one of {', '.join(HOWS)}")
        label = item.get("label")
        if label is not None and (not isinstance(label, dict) or set(label) != {"en", "de"}
                                  or not label["en"].strip() or not label["de"].strip()):
            found.append(f"{where}: label is a text in English and German")
    return found


def hows(item):
    """(box, arrow) of one highlight."""
    how = item.get("how", "box")
    return "box" in how, "arrow" in how


# -- the screenshot's rectangles ----------------------------------------------------------------------------------


class Placement:
    """Where a screenshot (or the part CROP of it, in its pixels: x0, y0, x1, y1) is in the video's picture: its top
    left corner at LEFT, TOP, enlarged by SCALE."""

    def __init__(self, left, top, scale, crop):
        self.left, self.top, self.scale, self.crop = left, top, scale, crop

    def rect(self, rect):
        """RECT [x, y, w, h] of the screenshot as (x0, y0, x1, y1) in the picture."""
        x, y, w, h = rect
        cx0, cy0, _, _ = self.crop
        return (self.left + (x - cx0) * self.scale, self.top + (y - cy0) * self.scale,
                self.left + (x + w - cx0) * self.scale, self.top + (y + h - cy0) * self.scale)

    def shows(self, rect, slack=2):
        """Whether RECT lies in the part of the screenshot that the picture shows."""
        x, y, w, h = rect
        x0, y0, x1, y1 = self.crop
        return x >= x0 - slack and y >= y0 - slack and x + w <= x1 + slack and y + h <= y1 + slack


# -- time ---------------------------------------------------------------------------------------------------------


def level(t, start, end, fade=FADE):
    """How strongly a pointer shows at T (0 to 1) for a caption spoken from START to END: it fades in and out; it
    is 0 outside the window."""
    if t < start or t >= end:
        return 0.0
    return max(0.0, min(1.0, (t - start) / fade, (end - t) / fade))


def pulse(t, start, duration=PULSE):
    """1 at the appearance, down to 0 after DURATION: the box settles once."""
    if t < start or t >= start + duration:
        return 0.0
    return (1 - (t - start) / duration) ** 2


def step(t, start, end):
    """A key: frames with the same step look the same (the encoder gets the previous frame again)."""
    return (int(level(t, start, end) * STEPS), int(pulse(t, start) * STEPS))


# -- placement of the arrow and the label ---------------------------------------------------------------------------

DIRECTIONS = {"S": (0, 1), "SE": (1, 1), "SW": (-1, 1), "N": (0, -1), "E": (1, 0), "W": (-1, 0), "NE": (1, -1),
              "NW": (-1, -1)}  # from the element towards the arrow's tail


def _anchor(rect, name):
    x0, y0, x1, y1 = rect
    dx, dy = DIRECTIONS[name]
    return ((x0 + x1) / 2 if dx == 0 else x1 if dx > 0 else x0, (y0 + y1) / 2 if dy == 0 else y1 if dy > 0 else y0)


def _inside(rect, bounds):
    return rect[0] >= bounds[0] and rect[1] >= bounds[1] and rect[2] <= bounds[2] and rect[3] <= bounds[3]


def _meets(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def _clamp(rect, bounds):
    """RECT moved (not resized) into BOUNDS as far as it fits."""
    w, h = rect[2] - rect[0], rect[3] - rect[1]
    x = min(max(rect[0], bounds[0]), max(bounds[0], bounds[2] - w))
    y = min(max(rect[1], bounds[1]), max(bounds[1], bounds[3] - h))
    return (x, y, x + w, y + h)


def _padded(rect, pad):
    return (rect[0] - pad, rect[1] - pad, rect[2] + pad, rect[3] + pad)


def _label_at(tail, d, size, k):
    """The label's rectangle beside TAIL, on the far side of the arrow (direction D)."""
    w, h = size
    dx, dy = d
    cx = tail[0] + dx * (w / 2 + 4 * k)
    cy = tail[1] + dy * (h / 2 + 4 * k)
    return (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)


def place(rect, frame, safe, label_size=None, arrow=True, k=1.0, prefer=None, others=()):
    """Where the pointer for the element RECT (x0, y0, x1, y1, in the picture) goes: the box, the arrow (TAIL to
    HEAD, the tip at HEAD) and the label's rectangle. FRAME is (width, height) of the picture, SAFE the part where
    arrows and labels should be (x0, y0, x1, y1); LABEL_SIZE (w, h) or None; ARROW False: a label beside the box
    only. K scales the sizes (1 at 1920 x 1080). PREFER: a direction (a key of DIRECTIONS) tried first. OTHERS:
    rectangles (the other elements pointed at at the same time) that a label of a box should not cover.

    The side is taken where there is the most room, so that the arrow comes from a free area, and is the first of
    them where arrow and label are inside SAFE and clear of the element. Where none is, the arrow is shorter; where
    that fails too, the arrow and label are moved into the frame (the tip stays at the element). Everything is inside
    FRAME in every case."""
    frame_box = (0, 0, frame[0], frame[1])
    pad = PAD * k
    avoid = _padded(rect, pad)
    result = {"box": avoid, "tail": None, "head": None, "label": None}
    if not arrow:
        if label_size:
            result["label"] = _label_beside(avoid, label_size, safe, frame_box, k, others)
        return result
    space = {name: _room(rect, name, safe) for name in DIRECTIONS}
    order = sorted(DIRECTIONS, key=lambda n: (n != prefer, -space[n], list(DIRECTIONS).index(n)))
    best = None
    for fraction in (1.0, 0.7, 0.45):
        length = LENGTH * k * fraction
        for name in order:
            d = _unit(DIRECTIONS[name])
            anchor = _anchor(avoid, name)
            head = (anchor[0] + d[0] * GAP * k, anchor[1] + d[1] * GAP * k)
            tail = (head[0] + d[0] * length, head[1] + d[1] * length)
            label = _label_at(tail, d, label_size, k) if label_size else None
            parts = [(min(head[0], tail[0]) - 8 * k, min(head[1], tail[1]) - 8 * k,
                      max(head[0], tail[0]) + 8 * k, max(head[1], tail[1]) + 8 * k)]
            if label:
                parts.append(label)
            if all(_inside(p, safe) and not _meets(p, avoid) for p in parts):
                return {**result, "tail": tail, "head": head, "label": label}
            if best is None:
                best = (name, d, head, length)
    name, d, head, length = best  # nothing fits: the first choice, moved into the frame
    tail = (head[0] + d[0] * length, head[1] + d[1] * length)
    tail = (min(max(tail[0], 4), frame[0] - 4), min(max(tail[1], 4), frame[1] - 4))
    head = (min(max(head[0], 4), frame[0] - 4), min(max(head[1], 4), frame[1] - 4))
    label = _clamp(_label_at(tail, d, label_size, k), frame_box) if label_size else None
    return {**result, "tail": tail, "head": head, "label": label}


def _unit(d):
    n = math.hypot(*d)
    return (d[0] / n, d[1] / n)


def _room(rect, name, safe):
    """How far the safe area reaches from RECT in direction NAME (the smaller reach of a diagonal)."""
    dx, dy = DIRECTIONS[name]
    reach = []
    if dx:
        reach.append((safe[2] - rect[2]) if dx > 0 else (rect[0] - safe[0]))
    if dy:
        reach.append((safe[3] - rect[3]) if dy > 0 else (rect[1] - safe[1]))
    return min(reach)


def _label_beside(avoid, size, safe, frame_box, k, others=()):
    """A label for a box without an arrow: above it, else below, else to its right or left, else moved into the
    frame."""
    w, h = size
    gap = 6 * k
    cx = (avoid[0] + avoid[2]) / 2
    cy = (avoid[1] + avoid[3]) / 2
    for rect in ((cx - w / 2, avoid[1] - gap - h, cx + w / 2, avoid[1] - gap),
                 (cx - w / 2, avoid[3] + gap, cx + w / 2, avoid[3] + gap + h),
                 (avoid[2] + gap, cy - h / 2, avoid[2] + gap + w, cy + h / 2),
                 (avoid[0] - gap - w, cy - h / 2, avoid[0] - gap, cy + h / 2)):
        moved = _clamp(rect, safe)  # (sliding along the edge only: a centred label may stick out sideways)
        if _inside(moved, safe) and not _meets(moved, avoid) and not any(_meets(moved, o) for o in others):
            return moved
    return _clamp((cx - w / 2, avoid[1] - gap - h, cx + w / 2, avoid[1] - gap), frame_box)


# -- drawing (Pillow) ---------------------------------------------------------------------------------------------


def label_size(font, text, k):
    """The pill's size (w, h) for TEXT in FONT."""
    left, top, right, bottom = font.getbbox(text)
    return (right - left + 2 * round(16 * k), bottom - top + 2 * round(10 * k))


def draw(img, planned, label, font, k, strength, settle, box=True, shade="#1b1d22"):
    """Paint the pointer PLANNED (from place) onto the RGB image IMG at STRENGTH (0 to 1); SETTLE (0 to 1): the box
    is still that much larger (the pulse). LABEL: the text (or None); BOX: draw the box. Drawn at three times the
    size and scaled down, for smooth edges."""
    from PIL import Image, ImageDraw
    parts = []
    if box:
        grow = PULSE_GROW * k * settle
        parts.append(_padded(planned["box"], grow + 3 * k))
    if planned["head"]:
        parts.append((min(planned["head"][0], planned["tail"][0]) - 20 * k,
                      min(planned["head"][1], planned["tail"][1]) - 20 * k,
                      max(planned["head"][0], planned["tail"][0]) + 20 * k,
                      max(planned["head"][1], planned["tail"][1]) + 20 * k))
    if planned["label"]:
        parts.append(_padded(planned["label"], 4 * k))
    x0 = max(0, int(min(p[0] for p in parts)) - 2)
    y0 = max(0, int(min(p[1] for p in parts)) - 2)
    x1 = min(img.width, int(max(p[2] for p in parts)) + 3)
    y1 = min(img.height, int(max(p[3] for p in parts)) + 3)
    if x1 <= x0 or y1 <= y0 or strength <= 0:
        return img
    ss = 3
    layer = Image.new("RGBA", ((x1 - x0) * ss, (y1 - y0) * ss), (0, 0, 0, 0))
    pen = ImageDraw.Draw(layer)

    def at(point):
        return ((point[0] - x0) * ss, (point[1] - y0) * ss)

    red = _rgb(RED)
    if box:
        outer = _padded(planned["box"], PULSE_GROW * k * settle)
        pen.rounded_rectangle([*at(outer[:2]), *at(outer[2:])], radius=11 * k * ss, fill=(*red, 34),
                              outline=red, width=max(3, round(4 * k)) * ss)
    if planned["head"]:
        _arrow(pen, at, planned["tail"], planned["head"], k, ss, red)
    if planned["label"] and label:
        left, top, right, bottom = planned["label"]
        pen.rounded_rectangle([*at((left, top)), *at((right, bottom))], radius=(bottom - top) / 2 * ss,
                              fill=_rgb(shade) + (240,), outline=red, width=max(2, round(3 * k)) * ss)
        bb = font.getbbox(label)
        tx = (left + right) / 2 - (bb[0] + bb[2]) / 2
        ty = (top + bottom) / 2 - (bb[1] + bb[3]) / 2
        big = font.font_variant(size=round(font.size * ss)) if hasattr(font, "font_variant") else font
        pen.text(((tx - x0) * ss, (ty - y0) * ss), label, font=big, fill=(255, 255, 255, 255))
    layer = layer.resize((x1 - x0, y1 - y0), Image.LANCZOS)
    if strength < 1:
        alpha = layer.getchannel("A").point(lambda v: int(v * strength))
        layer.putalpha(alpha)
    region = img.crop((x0, y0, x1, y1)).convert("RGBA")
    img.paste(Image.alpha_composite(region, layer).convert("RGB"), (x0, y0))
    return img


def _rgb(colour):
    colour = colour.lstrip("#")
    return tuple(int(colour[i:i + 2], 16) for i in (0, 2, 4))


def _arrow(pen, at, tail, head, k, ss, red):
    """A shaft from TAIL to HEAD (the tip), with a triangular head; a dark outline beneath it for contrast."""
    dx, dy = head[0] - tail[0], head[1] - tail[1]
    length = math.hypot(dx, dy) or 1.0
    ux, uy = dx / length, dy / length
    size = min(30 * k, length * 0.6)
    base = (head[0] - ux * size, head[1] - uy * size)
    side = (-uy * size * 0.5, ux * size * 0.5)
    triangle = [at(head), at((base[0] + side[0], base[1] + side[1])), at((base[0] - side[0], base[1] - side[1]))]
    width = max(4, round(6 * k)) * ss
    outline = max(2, round(2.5 * k)) * ss
    pen.line([at(tail), at(base)], fill=(10, 10, 14, 190), width=width + 2 * outline)
    pen.polygon(triangle, fill=(10, 10, 14, 190), outline=(10, 10, 14, 190), width=outline)
    pen.line([at(tail), at(base)], fill=red, width=width)
    pen.ellipse([*at((tail[0] - width / 2 / ss, tail[1] - width / 2 / ss)),
                 *at((tail[0] + width / 2 / ss, tail[1] + width / 2 / ss))], fill=red)
    pen.polygon(triangle, fill=red)
