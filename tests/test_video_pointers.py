"""The pointers of the learning videos (docs/video/pointers.py, capture_app.py, make_video.py): the app's widgets'
rectangles are recorded beside each screenshot and scaled as the picture is, an element that is not there stops the
capture loudly, a box and an arrow are drawn where the element is, the arrow stays in the frame, a pointer shows only
while its caption is spoken, and every pointer of the storyboard names an element that exists."""
import importlib.util
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
VIDEO = ROOT / "docs" / "video"


def load(name):
    import sys
    sys.path.insert(0, str(VIDEO))
    spec = importlib.util.spec_from_file_location(f"pointer_{name}", VIDEO / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


PT = load("pointers")
CAP = load("capture_app")
SB = load("storyboard")


# -- a fake widget tree (only what capture_app's geometry uses) -------------------------------------------------------


class W:
    def __init__(self, x, y, w, h, parent=None, name="", acc="", text=None, icon=None, visible=True, window=False):
        self._geo = (x, y, w, h)
        self._parent, self._name, self._acc, self._text, self._icon = parent, name, acc, text, icon
        self._visible, self._window, self._children = visible, window, []
        if parent is not None:
            parent._children.append(self)
        if icon:
            self.icon_key = icon

    def x(self): return self._geo[0]
    def y(self): return self._geo[1]
    def width(self): return self._geo[2]
    def height(self): return self._geo[3]
    def parentWidget(self): return self._parent
    def children(self): return list(self._children)
    def isWidgetType(self): return True
    def isWindow(self): return self._window
    def objectName(self): return self._name
    def accessibleName(self): return self._acc

    def isVisible(self):
        return self._visible and (self._parent is None or self._parent.isVisible())


class TextW(W):
    def text(self):
        return self._text


class QComboBox(W):
    pass


class Rect:
    def __init__(self, x, y, w, h):
        self._r = (x, y, w, h)

    def x(self): return self._r[0]
    def y(self): return self._r[1]
    def width(self): return self._r[2]
    def height(self): return self._r[3]


class QTabBar(W):
    def __init__(self, *args, tabs=(), **kwargs):
        super().__init__(*args, **kwargs)
        self.tabs = tabs  # (text, data, (x, y, w, h))

    def count(self): return len(self.tabs)
    def tabText(self, i): return self.tabs[i][0]
    def tabData(self, i): return self.tabs[i][1]
    def tabRect(self, i): return Rect(*self.tabs[i][2])


def fake_app():
    """A window 800 x 600 with a page, in which: a button, a combo, an icon button, a tab bar, a row of two buttons, a
    scroll area that cuts a button off, and a hidden button."""
    window = W(0, 0, 800, 600, window=True)
    page = W(100, 50, 700, 500, window)
    W(10, 20, 80, 30, page, name="viewSwitch")
    W(120, 20, 100, 28, page, acc="Host")  # (a plain widget class)
    QComboBox(250, 20, 100, 28, page, acc="Agent")
    W(400, 20, 34, 32, page, icon="allow", acc="Allow")
    TextW(10, 100, 60, 20, page, text="&Gallery…")
    QTabBar(10, 150, 300, 30, page, acc="Which", tabs=[("Open (3)", "open", (0, 0, 80, 30)),
                                                        ("Timed out (0)", "timeout", (80, 0, 120, 30))])
    row = W(10, 200, 400, 40, page)
    W(0, 5, 90, 30, row)
    W(100, 5, 120, 30, row)
    W(300, 5, 50, 30, row, visible=False)  # (a hidden one inside the row is not counted)
    scroll = W(10, 300, 300, 100, page)  # shows y 300..400 of the page
    W(10, 80, 100, 40, scroll, acc="Cut")  # sticks out at the bottom by half
    W(20, 450, 50, 20, page, acc="Hidden", visible=False)
    ctx = SimpleNamespace(window=window, page=page, tr=lambda key: {"tab|Open": "Open"}.get(key, key))
    return window, page, ctx


def test_rectangles_are_in_the_windows_coordinates_and_scaled_by_the_ratio():
    window, page, ctx = fake_app()
    assert CAP.element_rect({"object": "viewSwitch", "window": True}, ctx) == (110, 70, 190, 100)
    assert CAP.scaled((110, 70, 190, 100), 1.5) == [165, 105, 120, 45]
    assert CAP.scaled((110, 70, 190, 100), 1.0) == [110, 70, 80, 30]
    assert CAP.scaled((0.4, 0.4, 10.4, 20.6), 2.0) == [1, 1, 20, 40]  # rounded at the corners, not summed


def test_each_kind_of_spec_finds_its_widget():
    _, _, ctx = fake_app()
    assert CAP.element_rect({"name": "Host"}, ctx) == (220, 70, 320, 98)
    assert CAP.element_rect({"name": "Agent", "cls": "QComboBox"}, ctx) == (350, 70, 450, 98)
    assert CAP.element_rect({"icon": "allow"}, ctx) == (500, 70, 534, 102)
    assert CAP.element_rect({"text": "Gallery…"}, ctx) == (110, 150, 170, 170)  # (the mnemonic's & ignored)
    assert CAP.element_rect({"tab": {"data": "timeout", "bar": "Which"}}, ctx) == (190, 200, 310, 230)
    assert CAP.element_rect({"tab": {"text": "tab|Open"}}, ctx) == (110, 200, 190, 230)  # ("Open (3)")
    assert CAP.element_rect({"tabbar": {"has": "tab|Open"}}, ctx) == (110, 200, 410, 230)


def test_a_union_and_an_extent_are_the_box_around_the_visible_parts():
    _, page, ctx = fake_app()
    union = {"union": [{"name": "Host"}, {"name": "Agent"}]}
    assert CAP.element_rect(union, ctx) == (220, 70, 450, 98)
    page.row = page._children[6]  # the row of buttons
    got = CAP.element_rect({"extent": {"attr": "row"}}, ctx)
    assert got == (110, 255, 330, 285)  # the hidden button and the row's own empty space do not count


def test_an_element_that_is_not_there_is_an_error_that_says_which():
    _, _, ctx = fake_app()
    for spec, why in (({"name": "Nowhere"}, "no such widget"), ({"name": "Hidden"}, "no such widget"),
                      ({"name": "Cut"}, "visible"), ({"object": "missing"}, "no such widget"),
                      ({"nonsense": 1}, "unknown spec")):
        with pytest.raises(CAP._Problem, match=why):
            CAP.element_rect(spec, ctx)
    with pytest.raises(CAP._Problem, match="not a known element"):
        CAP.element_rect("no.such-key", ctx)


def test_a_widget_cut_off_by_its_scroll_area_is_refused():
    _, _, ctx = fake_app()
    with pytest.raises(CAP._Problem, match="50% of it is visible"):
        CAP.element_rect({"name": "Cut"}, ctx)


def test_two_matching_widgets_are_ambiguous():
    window, page, ctx = fake_app()
    W(300, 400, 10, 10, page, acc="Host")
    with pytest.raises(CAP._Problem, match="2 widgets match"):
        CAP.element_rect({"name": "Host"}, ctx)


def test_the_capture_stops_loudly_naming_the_scene_and_the_element():
    _, _, ctx = fake_app()
    with pytest.raises(SystemExit) as stop:  # (a SystemExit: the capture's `except Exception` for states lets it pass)
        CAP.record("launch", [("launch/0", "launch.host")], ctx, 1.0, "de")
    assert isinstance(stop.value, CAP.MissingElement) and not isinstance(stop.value, Exception)
    message = str(stop.value)
    assert "launch/0" in message and "launch.host" in message and "launch" in message and "(de)" in message
    assert CAP.record("x", [], ctx, 1.0, "de") == {}


def test_save_writes_the_json_beside_the_picture_scaled_like_the_picture(tmp_path, monkeypatch):
    window, page, ctx = fake_app()
    ctx.tr = lambda key: key

    class Image:
        def width(self): return 1200  # the window's 800 x 1.5

        def save(self, path): Path(path).write_bytes(b"png")

    class Status:
        def clearMessage(self): pass

    window.statusBar = lambda: Status()
    window.nope = None
    fake = SimpleNamespace(window=window, out=tmp_path, lang="de", settle=lambda seconds=0: None)
    window.launch = page  # the page's own key
    fake.element_rects = lambda name, image: CAP.record(name, [("v/0", "x")], ctx, image.width() / window.width(), "de")
    monkeypatch.setitem(CAP.ELEMENTS, "x", {"name": "Agent", "cls": "QComboBox"})
    CAP.Capture.save(fake, "launch", Image())
    assert (tmp_path / "launch-de.png").read_bytes() == b"png"
    assert json.loads((tmp_path / "launch-de.json").read_text()) == {"x": [525, 105, 150, 42]}  # 350,70,100,28 x 1.5
    fake.element_rects = lambda name, image: {}
    CAP.Capture.save(fake, "launch", Image())
    assert not (tmp_path / "launch-de.json").exists(), "a picture that points at nothing has no stale file"


def test_wanted_lists_the_elements_a_pictures_captions_point_at():
    series = [({"id": "v"}, 0, {"kind": "app", "page": "launch", "captions": [
        {"en": "a", "de": "a", "show": [{"what": "k1"}, {"what": "k2"}]}, {"en": "b", "de": "b"},
        {"en": "c", "de": "c", "show": [{"what": "k1"}]}]}),
        ({"id": "v"}, 1, {"kind": "app", "page": "launch", "shot": "launch-network", "captions": [
            {"en": "d", "de": "d", "show": [{"what": "k3"}]}]}),
        ({"id": "v"}, 2, {"kind": "bullets", "captions": [{"en": "e", "de": "e", "show": [{"what": "k9"}]}]})]
    assert CAP.wanted("launch", series) == [("v/0", "k1"), ("v/0", "k2")]
    assert CAP.wanted("launch-network", series) == [("v/1", "k3")]


def test_real_widgets_scale_like_the_grab():
    """The same on real Qt widgets, offscreen: the rectangle of a child, recorded with the ratio of the grab's size
    to the window's, is where the child is in the grabbed picture (checked by its colour)."""
    pytest.importorskip("PySide6")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtGui import QColor
    from PySide6.QtWidgets import QApplication, QFrame, QMainWindow, QPushButton, QWidget
    app = QApplication.instance() or QApplication([])
    window = QMainWindow()
    page = QWidget()
    window.setCentralWidget(page)
    window.resize(400, 300)
    box = QFrame(page)
    box.setAccessibleName("Box")
    box.setStyleSheet("background: #ff0000")
    box.setGeometry(40, 60, 100, 50)
    QPushButton("Hidden", page).setGeometry(0, 0, 10, 10)
    window.show()
    app.processEvents()
    image = window.grab().toImage()
    ratio = image.width() / window.width()
    ctx = SimpleNamespace(window=window, page=page, tr=lambda key: key)
    x, y, w, h = CAP.scaled(CAP.element_rect({"name": "Box"}, ctx), ratio)
    inside = QColor(image.pixel(x + w // 2, y + h // 2))
    just_outside = QColor(image.pixel(x - 3, y + h // 2))
    assert (inside.red(), inside.green(), inside.blue()) == (255, 0, 0) and just_outside.red() != 255
    window.close()


# -- the storyboard's pointers -------------------------------------------------------------------------------------


def all_pointers():
    for video, index, scene in SB.iter_series_scenes():
        for number, caption in enumerate(scene["captions"]):
            for item in caption.get("show", []):
                yield f"{video['id']}/{index}/{number}", scene, item


def test_the_storyboard_points_at_something():
    assert len({where.split("/")[0] for where, _, _ in all_pointers()}) >= 3, \
        "the Board, Sessions and Approvals videos point at things"  # (Terminals pointed at its Sessions section: gone)


def test_every_pointer_of_the_storyboard_names_a_known_element():
    for video, index, scene in SB.iter_series_scenes():
        for number, caption in enumerate(scene["captions"]):
            if "show" in caption:
                where = f"{video['id']}/{index}/{number}"
                assert scene["kind"] == "app", f"{where}: only a scene with a picture of the app can point"
                assert not PT.problems(caption["show"], known=CAP.ELEMENTS), (where, PT.problems(caption["show"], CAP.ELEMENTS))
    for key, spec in CAP.ELEMENTS.items():
        for part in spec.get("union", []):
            assert not isinstance(part, str) or part in CAP.ELEMENTS, (key, part)


def test_the_checks_find_a_wrong_show_list():
    known = {"a.b"}
    assert PT.problems([{"what": "a.b", "how": "box+arrow", "label": {"en": "x", "de": "y"}}], known) == []
    assert PT.problems([{"what": "a.c"}], known) and PT.problems([{"what": "a.b", "how": "circle"}], known)
    assert PT.problems([], known) and PT.problems([{"how": "box"}], known)
    assert PT.problems([{"what": "a.b", "label": {"en": "x"}}], known)
    assert PT.problems([{"what": "a.b", "colour": "red"}], known)


def test_the_shots_geometry_has_every_pointer_when_the_shots_are_there():
    shots = os.environ.get("SANDBOX_AI_VIDEO_SHOTS")
    if not shots or not Path(shots).is_dir():
        pytest.skip("SANDBOX_AI_VIDEO_SHOTS (the folder of capture_app.py's pictures) is not set")
    for where, scene, item in all_pointers():
        for lang in SB.LANGUAGES:
            name = f"{scene.get('shot') or scene['page']}-{lang}.json"
            path = Path(shots) / name
            if not path.is_file():
                continue  # (a language not captured)
            assert item["what"] in json.loads(path.read_text()), f"{where}: {item['what']} is not in {name}"


def test_a_scene_that_zooms_shows_every_element_it_points_at():
    """A pointer at something outside the zoomed part would point at nothing: the zoom of each such scene covers
    the element's usual place. Checked with the window 1600 x 900 (capture_app's default) and the rectangles of
    a real capture, when SANDBOX_AI_VIDEO_SHOTS has them."""
    shots = os.environ.get("SANDBOX_AI_VIDEO_SHOTS")
    if not shots or not Path(shots).is_dir():
        pytest.skip("SANDBOX_AI_VIDEO_SHOTS is not set")
    from PIL import Image
    for where, scene, item in all_pointers():
        zoom = scene.get("zoom")
        path = Path(shots) / f"{scene.get('shot') or scene['page']}-de.png"
        if not zoom or not path.is_file():
            continue
        with Image.open(path) as picture:
            size = picture.size
        crop = (int(zoom[0] * size[0]), int(zoom[1] * size[1]), int(zoom[2] * size[0]), int(zoom[3] * size[1]))
        rect = json.loads(path.with_suffix(".json").read_text())[item["what"]]
        assert PT.Placement(0, 0, 1, crop).shows(rect), f"{where}: {item['what']} is outside the zoom"


# -- time ----------------------------------------------------------------------------------------------------------


def test_a_pointer_shows_only_while_its_caption_is_spoken():
    assert PT.level(1.9, 2.0, 6.0) == 0 and PT.level(6.0, 2.0, 6.0) == 0 and PT.level(7, 2.0, 6.0) == 0
    assert PT.level(2.0, 2.0, 6.0) == 0  # (it fades in from nothing)
    assert 0 < PT.level(2.1, 2.0, 6.0) < 1 and PT.level(2.0 + PT.FADE, 2.0, 6.0) == 1
    assert PT.level(4.0, 2.0, 6.0) == 1
    assert 0 < PT.level(5.9, 2.0, 6.0) < 1  # and out again before the caption ends
    assert PT.pulse(1.0, 2.0) == 0 and PT.pulse(2.0, 2.0) == 1 and PT.pulse(2.0 + PT.PULSE, 2.0) == 0
    assert PT.pulse(2.1, 2.0) > PT.pulse(2.3, 2.0) > 0  # settles once and stays
    assert PT.step(1.0, 2.0, 6.0) == (0, 0) and PT.step(4.0, 2.0, 6.0) == (PT.STEPS, 0)


def test_the_key_of_a_frame_changes_while_a_pointer_fades_and_not_when_it_is_still():
    keys = {PT.step(t / 25, 2.0, 6.0) for t in range(50, 150)}
    assert len(keys) > 3
    assert PT.step(3.5, 2.0, 6.0) == PT.step(4.5, 2.0, 6.0)


# -- placement ------------------------------------------------------------------------------------------------------

FRAMES = ((1920, 1080), (1280, 720))


def safe_of(frame):
    k = frame[0] / 1920
    return (24 * k, 100 * k, frame[0] - 24 * k, frame[1] - 160 * k)


def elements_of(frame):
    """Rectangles at every edge and corner of the frame, in its middle, and big ones (x0, y0, x1, y1)."""
    w, h = frame
    k = w / 1920
    bw, bh = 160 * k, 50 * k
    out = {"middle": ((w - bw) / 2, (h - bh) / 2, (w + bw) / 2, (h + bh) / 2)}
    out["top-left"], out["top-right"] = (0, 0, bw, bh), (w - bw, 0, w, bh)
    out["bottom-left"], out["bottom-right"] = (0, h - bh, bw, h), (w - bw, h - bh, w, h)
    out["left"], out["right"] = (0, (h - bh) / 2, bw, (h + bh) / 2), (w - bw, (h - bh) / 2, w, (h + bh) / 2)
    out["top"], out["bottom"] = ((w - bw) / 2, 0, (w + bw) / 2, bh), ((w - bw) / 2, h - bh, (w + bw) / 2, h)
    out["wide"] = (0, h / 2 - bh / 2, w, h / 2 + bh / 2)  # across the whole width
    out["tall"] = (w / 2 - bw / 2, 0, w / 2 + bw / 2, h)  # the whole height
    out["almost-all"] = (10, 10, w - 10, h - 10)
    return out


@pytest.mark.parametrize("frame", FRAMES)
@pytest.mark.parametrize("label", [None, (260, 48)])
@pytest.mark.parametrize("arrow", [True, False])
def test_the_arrow_and_the_label_stay_inside_the_frame_for_an_element_anywhere(frame, label, arrow):
    k = frame[0] / 1920
    size = None if label is None else (label[0] * k, label[1] * k)
    for name, rect in elements_of(frame).items():
        planned = PT.place(rect, frame, safe_of(frame), size, arrow, k)
        points = [planned[p] for p in ("tail", "head") if planned[p]]
        assert bool(planned["head"]) == arrow, name
        for x, y in points:
            assert 0 <= x <= frame[0] and 0 <= y <= frame[1], (name, planned)
        if planned["label"]:
            x0, y0, x1, y1 = planned["label"]
            assert 0 <= x0 and 0 <= y0 and x1 <= frame[0] and y1 <= frame[1], (name, planned)
        assert (planned["label"] is not None) == (size is not None), name


@pytest.mark.parametrize("frame", FRAMES)
def test_the_arrow_points_at_the_element_from_free_space_and_does_not_cover_it(frame):
    k = frame[0] / 1920
    for name, rect in elements_of(frame).items():
        if name in ("wide", "tall", "almost-all"):
            continue  # (nothing free around them)
        planned = PT.place(rect, frame, safe_of(frame), (260 * k, 48 * k), True, k)
        tx, ty = planned["tail"]
        hx, hy = planned["head"]
        # the tip is next to the element (its box and the gap), the tail further out
        near = PT.PAD * k + PT.GAP * k + 1
        dx = max(rect[0] - hx, 0, hx - rect[2])
        dy = max(rect[1] - hy, 0, hy - rect[3])
        assert max(dx, dy) <= near, (name, planned)
        assert (tx, ty) != (hx, hy)
        covered = PT._padded(rect, PT.PAD * k)
        assert not PT._meets(planned["label"], covered), name
        mid = ((tx + hx) / 2, (ty + hy) / 2)  # (the shaft outside the element's box)
        assert not (covered[0] < mid[0] < covered[2] and covered[1] < mid[1] < covered[3]), name


@pytest.mark.parametrize("frame", FRAMES)
def test_the_arrow_comes_from_where_there_is_the_most_room(frame):
    k = frame[0] / 1920
    w, h = frame
    left = (40 * k, h / 2, 200 * k, h / 2 + 40 * k)  # at the left edge: the arrow comes from the right
    assert PT.place(left, frame, safe_of(frame), None, True, k)["tail"][0] > left[2]
    right = (w - 200 * k, h / 2, w - 40 * k, h / 2 + 40 * k)
    assert PT.place(right, frame, safe_of(frame), None, True, k)["tail"][0] < right[0]
    top = (w / 2 - 80 * k, 110 * k, w / 2 + 80 * k, 150 * k)  # near the top: from below, or from the side
    tail = PT.place(top, frame, safe_of(frame), None, True, k)["tail"]
    assert tail[1] > top[1] or tail[0] < top[0] or tail[0] > top[2]
    assert PT.place(top, frame, safe_of(frame), None, True, k, prefer="W")["tail"][0] < top[0]  # a preferred side


def test_a_box_without_an_arrow_puts_its_label_above_or_below_the_box():
    frame, k = (1920, 1080), 1.0
    rect = (800, 500, 1000, 560)
    planned = PT.place(rect, frame, safe_of(frame), (120, 44), False, k)
    x0, y0, x1, y1 = planned["label"]
    assert planned["head"] is None and (y1 <= 500 - PT.PAD or y0 >= 560 + PT.PAD)
    assert x0 <= 900 <= x1  # centred on the element


def test_a_label_does_not_cover_the_other_element_pointed_at_with_it():
    frame, k = (1920, 1080), 1.0
    upper, lower = (400, 300, 1400, 350), (400, 360, 1400, 410)  # two rows, one above the other
    alone = PT.place(lower, frame, safe_of(frame), (200, 44), False, k)["label"]
    assert PT._meets(alone, PT._padded(upper, PT.PAD)), "above the lower row it would sit on the upper one"
    around = PT.place(lower, frame, safe_of(frame), (200, 44), False, k, others=[PT._padded(upper, PT.PAD)])["label"]
    assert not PT._meets(around, PT._padded(upper, PT.PAD)) and around[1] > lower[3]


# -- drawing --------------------------------------------------------------------------------------------------------


def red_at(img, x, y, tolerance=40):
    r, g, b = img.getpixel((int(x), int(y)))
    want = PT._rgb(PT.RED)
    return abs(r - want[0]) < tolerance and abs(g - want[1]) < tolerance and abs(b - want[2]) < tolerance


def test_a_box_is_drawn_around_the_element_and_not_over_it():
    Image = pytest.importorskip("PIL.Image")
    from PIL import ImageFont
    img = Image.new("RGB", (1920, 1080), (30, 32, 36))
    rect = (800, 400, 1100, 500)
    planned = PT.place(rect, (1920, 1080), safe_of((1920, 1080)), None, False, 1.0)
    PT.draw(img, planned, None, ImageFont.load_default(), 1.0, 1.0, 0.0, box=True)
    pad = PT.PAD
    left, top = 800 - pad, 400 - pad
    assert red_at(img, left + 1, 450) and red_at(img, 1100 + pad - 2, 450), "the sides of the box"
    assert red_at(img, 950, top + 1) and red_at(img, 950, 500 + pad - 2), "its top and bottom"
    assert img.getpixel((950, 450)) != (30, 32, 36) and not red_at(img, 950, 450, 60), "inside: a faint tint only"
    r, g, b = img.getpixel((950, 450))
    assert r - 30 < 40 and abs(g - 32) < 12, "the element stays readable"
    assert img.getpixel((700, 450)) == (30, 32, 36) and img.getpixel((950, 350)) == (30, 32, 36), "nothing outside"
    assert img.getpixel((1200, 450)) == (30, 32, 36)


def test_a_box_fades_with_its_strength_and_is_larger_while_it_settles():
    Image = pytest.importorskip("PIL.Image")
    from PIL import ImageFont
    rect = (800, 400, 1100, 500)
    planned = PT.place(rect, (1920, 1080), safe_of((1920, 1080)), None, False, 1.0)
    font = ImageFont.load_default()
    full, half, none = (Image.new("RGB", (1920, 1080), (30, 32, 36)) for _ in range(3))
    PT.draw(full, planned, None, font, 1.0, 1.0, 0.0)
    PT.draw(half, planned, None, font, 1.0, 0.5, 0.0)
    PT.draw(none, planned, None, font, 1.0, 0.0, 0.0)
    x, y = 800 - PT.PAD + 1, 450
    assert none.getpixel((x, y)) == (30, 32, 36)
    assert 30 < half.getpixel((x, y))[0] < full.getpixel((x, y))[0]
    pulsing = Image.new("RGB", (1920, 1080), (30, 32, 36))
    PT.draw(pulsing, planned, None, font, 1.0, 1.0, 1.0)
    assert red_at(pulsing, 800 - PT.PAD - PT.PULSE_GROW + 2, 450), "larger at its appearance"
    assert not red_at(full, 800 - PT.PAD - PT.PULSE_GROW + 2, 450)


def test_an_arrow_ends_at_the_element_and_its_label_is_drawn():
    Image = pytest.importorskip("PIL.Image")
    from PIL import ImageFont
    try:
        font = ImageFont.truetype("DejaVuSans-Bold.ttf", 30)
    except OSError:
        pytest.skip("no DejaVu font")
    img = Image.new("RGB", (1920, 1080), (30, 32, 36))
    rect = (600, 500, 900, 560)
    size = PT.label_size(font, "Allow…", 1.0)
    planned = PT.place(rect, (1920, 1080), safe_of((1920, 1080)), size, True, 1.0)
    PT.draw(img, planned, "Allow…", font, 1.0, 1.0, 0.0, box=False)
    hx, hy = planned["head"]
    tx, ty = planned["tail"]
    assert red_at(img, hx - (hx - tx) * 0.1, hy - (hy - ty) * 0.1), "the arrow's head"
    assert red_at(img, (hx + tx) / 2, (hy + ty) / 2), "its shaft"
    assert img.getpixel((rect[0] + 100, rect[1] + 30)) == (30, 32, 36), "the element itself is left alone"
    lx0, ly0, lx1, ly1 = planned["label"]
    assert any(img.getpixel((int(x), int(y)))[0] > 200 and img.getpixel((int(x), int(y)))[2] > 200
               for x in range(int(lx0), int(lx1)) for y in range(int(ly0), int(ly1))), "white label text"
    assert red_at(img, (lx0 + lx1) / 2, ly0 + 1) or red_at(img, (lx0 + lx1) / 2, ly0 + 2), "the pill's border"


# -- in a scene ---------------------------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def make():
    pytest.importorskip("PIL")
    return load("make_video")


def scene_with_pointers(make, tmp_path, zoom=None, geometry=None, show_in=0):
    from PIL import Image
    Image.new("RGB", (2400, 1350), (30, 32, 36)).save(tmp_path / "launch-de.png")
    (tmp_path / "launch-de.json").write_text(json.dumps({"launch.host": [376, 244, 209, 42]} if geometry is None
                                                        else geometry))
    captions = [SB.T("one", "eins"), SB.T("two", "zwei"), SB.T("three", "drei")]
    captions[show_in] = SB.T("pointed", "gezeigt", show=[SB.P("launch.host", "box")])
    scene = {"kind": "app", "page": "launch", "heading": SB.T("H", "H"), "captions": captions}
    if zoom:
        scene["zoom"] = zoom
    try:
        cv = make.Canvas(1280, 720)
        cv.font("bold", 30)
    except SystemExit:
        pytest.skip("no DejaVu fonts")
    page = make.AppPage(cv, "de", None, captions, "launch", "launch/0", scene=scene, shots=str(tmp_path))
    page.plan()
    return page


def test_the_pointer_is_in_the_frames_of_its_caption_only(make, tmp_path):
    page = scene_with_pointers(make, tmp_path, show_in=1)
    (a0, b0, _), (a1, b1, _), (a2, b2, _) = page.cues
    rect = page.place_shot((2400, 1350)).rect([376, 244, 209, 42])
    x, y = int(rect[0]), int((rect[1] + rect[3]) / 2)  # the left side of the box (PAD outside the element)
    side = int(x - PT.PAD * page.cv.k + 1)
    quiet = page.frame((a0 + b0) / 2)
    assert not red_at(quiet, side, y), "before its caption"
    shown = page.frame((a1 + b1) / 2)
    assert red_at(shown, side, y) or red_at(shown, side + 1, y), "while its caption is spoken"
    assert not red_at(page.frame((a2 + b2) / 2), side, y), "after it"
    assert not red_at(page.frame(a1 + 0.01), side, y), "it fades in"
    assert page.key((a1 + b1) / 2) != page.key((a0 + b0) / 2) != page.key((a2 + b2) / 2)


def test_the_box_is_where_the_element_is_in_a_zoomed_scene(make, tmp_path):
    full = scene_with_pointers(make, tmp_path)
    zoomed = scene_with_pointers(make, tmp_path, zoom=[0.1, 0.1, 0.7, 0.4])
    a, b, _ = zoomed.cues[0]
    full_rect = full.place_shot((2400, 1350)).rect([376, 244, 209, 42])
    zoom_rect = zoomed.place_shot((2400, 1350)).rect([376, 244, 209, 42])
    assert zoom_rect[2] - zoom_rect[0] > 2 * (full_rect[2] - full_rect[0]), "larger: the zoom enlarges it"
    assert zoomed.place_shot((2400, 1350)).shows([376, 244, 209, 42])
    frame = zoomed.frame((a + b) / 2)
    cv = zoomed.cv
    y = int((zoom_rect[1] + zoom_rect[3]) / 2)
    assert any(red_at(frame, x, y) for x in range(int(zoom_rect[0] - 14 * cv.k), int(zoom_rect[0])))


def test_a_scene_stops_loudly_where_a_pointer_has_no_place(make, tmp_path):
    with pytest.raises(SystemExit, match="launch.host is not in launch-de.json"):
        scene_with_pointers(make, tmp_path, geometry={"other": [1, 2, 3, 4]})
    with pytest.raises(SystemExit, match="outside the part"):
        scene_with_pointers(make, tmp_path, zoom=[0.5, 0.5, 1.0, 1.0])
    (tmp_path / "launch-de.json").unlink()
    from PIL import Image
    Image.new("RGB", (2400, 1350)).save(tmp_path / "launch-de.png")
    cv = make.Canvas(1280, 720)
    captions = [SB.T("p", "q", show=[SB.P("launch.host")])]
    scene = {"kind": "app", "page": "launch", "heading": SB.T("H", "H"), "captions": captions}
    with pytest.raises(SystemExit, match="launch-de.json is not beside"):
        make.AppPage(cv, "de", None, captions, "launch", "launch/0", scene=scene, shots=str(tmp_path))


@pytest.mark.parametrize("size", ["1280x720", "1920x1080"])
def test_a_pointer_with_a_label_is_drawn_at_both_sizes(make, tmp_path, size):
    from PIL import Image
    Image.new("RGB", (2400, 1350), (30, 32, 36)).save(tmp_path / "launch-de.png")
    (tmp_path / "launch-de.json").write_text(json.dumps({"launch.host": [376, 244, 209, 42]}))
    captions = [SB.T("pointed", "gezeigt", show=[SB.P("launch.host", "box+arrow", ("Host", "Host"))])]
    scene = {"kind": "app", "page": "launch", "heading": SB.T("H", "H"), "captions": captions}
    w, h = (int(v) for v in size.split("x"))
    try:
        cv = make.Canvas(w, h)
        cv.font("bold", 30)
    except SystemExit:
        pytest.skip("no DejaVu fonts")
    page = make.AppPage(cv, "de", None, captions, "launch", "launch/0", scene=scene, shots=str(tmp_path))
    page.plan()
    a, b, _ = page.cues[0]
    with_pointer = page.frame((a + b) / 2)
    without = page.frame(0.0)
    assert with_pointer.size == (w, h)
    assert with_pointer.getbbox() and with_pointer.tobytes() != page.frame(b + 1).tobytes()
    label_font = cv.font("bold", 30)
    assert label_font.size >= 20, "readable at 1280 x 720 as well"
    assert without.size == (w, h)
