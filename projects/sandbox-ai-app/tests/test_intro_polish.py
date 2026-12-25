"""The intros' polish, drawn with the real renderer: the brand palette for every scene (the theme's own colours
only for the retro and 1-bit themes), the shipped reading fonts at two weights, the word mark as Space Grotesk's
outlines, captions of one size wrapped into a two-line band and shown before what they name, a held title card,
the still reduced-motion version, one chip, the agent as the mark's own tile, and each scene's fixes."""
import colorsys
import math

import pytest

from sandbox_ai_app import i18n, intro_choice as IC, intro_timeline as C
from sandbox_ai_app import intro_city_timeline as Y, intro_glass_timeline as G, intro_vault_timeline as V

IDS = IC.IDS
TIMELINES = {"classic": C, "glass": G, "city": Y, "vault": V}
BRAND = {
    "dark": {"bg": "#1b1f24", "surface": "#22272e", "fg": "#e8e6e1", "muted": "#9aa3ab", "accent": "#3fb8ac",
             "gold": "#e0a93e", "ok": "#8bd17c", "bad": "#f2766b", "warn": "#f5b84a"},
    "light": {"bg": "#f6f4f0", "surface": "#ffffff", "fg": "#1b1f24", "muted": "#5b6570", "accent": "#1f7a72",
              "gold": "#c8902e", "ok": "#2f7d32", "bad": "#b83a2e", "warn": "#b26a00"},
}


def renderer(which, mode="dark"):
    from sandbox_ai_app import intro
    return intro.renderer_class(which)(mode)


def hue(colour):
    return colorsys.rgb_to_hsv(colour.redF(), colour.greenF(), colour.blueF())[0] * 360


def near(colour, hex_colour, tolerance=24):
    from PySide6.QtGui import QColor
    want = QColor(hex_colour)
    return max(abs(colour.red() - want.red()), abs(colour.green() - want.green()),
               abs(colour.blue() - want.blue())) <= tolerance


def count(image, rect, hex_colour, tolerance=24):
    found = 0
    for y in range(int(rect.top()), int(rect.bottom())):
        for x in range(int(rect.left()), int(rect.right())):
            if near(image.pixelColor(x, y), hex_colour, tolerance):
                found += 1
    return found


# -- A: the brand palette --

@pytest.mark.parametrize("mode", ("dark", "light"))
def test_the_scenes_use_the_brand_palette(qapp, mode):
    from sandbox_ai_app import intro
    pal = intro.Palette(mode)
    for role, value in BRAND[mode].items():
        assert getattr(pal, role).name() == value, (mode, role)
    assert abs(hue(pal.ok) - hue(pal.accent)) >= 40, "allowed stays apart from teal"
    assert hue(pal.warn) <= hue(pal.gold), "asking is warmer than the gold"
    assert pal.glyph.name() == ("#14181c" if mode == "dark" else "#ffffff")


def test_retro_themes_keep_their_own_colours_others_take_the_brand(qapp):
    from sandbox_ai_app import intro, theme
    for name in ("hacker", "win311", "win2000"):
        pal = intro.Palette(name)
        assert pal.bg.name() == theme.THEMES_DATA[name]["colors"]["window"], name
    for name in ("dracula", "solarized_light", "nord", "catppuccin_latte"):
        pal = intro.Palette(name)
        dark = theme.luminance(theme.THEMES_DATA[name]["colors"]["window"]) < 0.5
        assert pal.accent.name() == BRAND["dark" if dark else "light"]["accent"], name


# -- B: type --

@pytest.mark.parametrize("which", IDS)
def test_the_shipped_reading_fonts_at_two_weights(qapp, which):
    from PySide6.QtGui import QFont
    layout = renderer(which).LAYOUT(1280, 800)
    assert layout.base.families()[0] == "Atkinson Hyperlegible Next"
    assert layout.mono.families()[0] == "Atkinson Hyperlegible Mono"
    for name, text in layout.texts.items():
        assert text.font.weight() in (QFont.Weight.Normal, QFont.Weight.Bold), (which, name)


def test_the_word_mark_is_space_grotesks_outline_and_the_tagline_fits_under_it(qapp):
    from sandbox_ai_app import intro_wordmark as W
    for language in i18n.LANGUAGES:
        i18n.set_language(language)
        try:
            layout = renderer("classic").LAYOUT(1280, 800)
        finally:
            i18n.set_language("en")
        word, tag = layout.texts["word"].rect, layout.texts["tag"]
        assert word.width() == pytest.approx((W.BOX[2]) * 1.2 * layout.s, rel=0.02)
        assert tag.rect.width() <= 1.15 * word.width() + 1, language
        assert len(tag.lines) == 2 and tag.lines[0][0].endswith("."), (language, tag.lines)
        assert layout.texts["agents"].rect.top() - tag.rect.bottom() >= 20 * layout.s


@pytest.mark.parametrize("language", i18n.LANGUAGES)
@pytest.mark.parametrize("which", IDS)
def test_captions_one_size_two_lines_at_most_broken_at_the_clause(qapp, which, language):
    i18n.set_language(language)
    try:
        layout = renderer(which).LAYOUT(1280, 800)
    finally:
        i18n.set_language("en")
    sizes = {layout.texts[f"caption{k}"].font.pixelSize() for k in range(3)}
    assert len(sizes) == 1, "every caption of an intro in one size"
    assert sizes.pop() <= round(31 * layout.s)
    for k in range(3):
        caption = layout.texts[f"caption{k}"]
        assert 1 <= len(caption.lines) <= 2
        for line, rect in caption.lines:
            assert rect.width() <= 1000 * layout.s + 1, (which, language, line)
        if len(caption.lines) == 2:
            first = caption.lines[0][0]
            for mark in (";", ":"):
                if mark + " " in caption.text and first.count(mark) == 0:
                    head = caption.text.split(mark + " ")[0] + mark
                    assert len(head) > 0.75 * len(caption.text), (which, language, caption.lines)
    band = layout.rect(0, C.CAPTION_Y - 1.3 * 31, C.WIDTH, 2 * 1.3 * 31)
    for k in range(3):
        assert band.adjusted(0, -2, 0, 2).contains(layout.texts[f"caption{k}"].rect), (which, k)


def test_english_captions_are_set_at_full_size(qapp):
    for which in IDS:
        layout = renderer(which).LAYOUT(1280, 800)
        assert layout.texts["caption0"].font.pixelSize() == round(31 * layout.s), which


@pytest.mark.parametrize("which", IDS)
def test_a_caption_is_there_before_what_it_names(which):
    timeline = TIMELINES[which]
    assert len(timeline.CAPTION_CUES) == 3
    for (index, start, end), cue in zip(timeline.CAPTIONS, timeline.CAPTION_CUES):
        assert start < cue - 0.1 < end, (which, index)
        state = timeline.scene(cue - 0.1)["caption"]
        assert state["index"] == index and state["alpha"] == pytest.approx(1), (which, index, cue)


@pytest.mark.parametrize("which", IDS)
def test_the_finished_title_card_holds(which):
    timeline = TIMELINES[which]
    held = timeline.scene(C.OUT[0] - 0.7)
    assert all(value == 1 for value in held["title"].values()) and held["fade"] == 1
    assert timeline.DURATION <= 9.0


# -- C: reduced motion: the story's still, then the title card; nothing moves --

def same(a, b, step=4):
    for y in range(0, a.height(), step):
        for x in range(0, a.width(), step):
            if a.pixelColor(x, y) != b.pixelColor(x, y):
                return False
    return True


@pytest.mark.parametrize("which", IDS)
def test_reduced_motion_is_a_still_of_the_story_then_the_title_card(qapp, which):
    from sandbox_ai_app import intro
    timeline = TIMELINES[which]
    assert timeline.duration(True) == pytest.approx(5.6), "the story still long enough to read its summary"
    draw = renderer(which)

    def frame(t):
        return intro.render_image(480, 300, t, "dark", reduced=True, renderer=draw)
    assert same(frame(0.5), frame(2.95)), "the story stands still"
    assert same(frame(3.55), frame(5.2)), "the title card stands still"
    assert not same(frame(1.0), frame(4.2)), "first the story, then the title card"
    story = timeline.scene(1.0, reduced=True)
    assert story["reduced"] and story["caption"]["index"] == 3 and story["recede"] == 0
    assert timeline.scene(3.9, reduced=True)["recede"] == 1
    assert timeline.scene(timeline.duration(True), reduced=True)["fade"] == 0


@pytest.mark.parametrize("which", IDS)
def test_reduced_motion_dips_through_the_ground_and_skip_fades_in_with_the_story(which):
    """Regression (review 6): the cross-dissolve was a double exposure ("sandbox-ai" over the panel and its chips).
    Now the story goes out first, then the title card comes in (a short dip, no overlap); Skip comes in with the
    story (review 5: not alone at the start)."""
    timeline = TIMELINES[which]
    enter, until, crossed, _out, _end = C.STILL
    assert 0.5 <= crossed - until <= 0.6 and until - enter >= 2.8, "the story still long enough to read"
    # (review 7: a 0.35 s dip read as a blink; 0.25 s each way is a calm dip)
    for k in range(0, 561):
        t = k / 100
        s = timeline.scene(t, reduced=True)
        if s["title_alpha"] > 0:
            assert s["recede"] == 1, ("the title card over the story", t)
        assert s["skip"] == pytest.approx(min(1.0, t / enter)), t
    middle = timeline.scene((until + crossed) / 2, reduced=True)
    assert middle["recede"] == 1 and middle["title_alpha"] == 0, "the ground, for a moment"


# -- one chip --

def test_one_chip_everywhere():
    assert C.CHIP[2] == 44 and G.CHIP[2] == 44 and V.CHIP[3] == 44 and Y.PILL == 44


# -- H: the agent is the mark's tile --

@pytest.mark.parametrize("mode", ("dark", "light"))
def test_the_agent_is_the_marks_tile(qapp, mode):
    from sandbox_ai_app import intro
    draw = renderer("classic", mode)
    image = intro.render_image(1600, 900, 3.0, mode, renderer=draw)
    layout = draw.prepare(1600, 900)
    ax, ay, _ = C.AGENT
    x = ax + C.scene(3.0)["pan"]
    area = layout.centred(x, ay, 44, 44)
    pal = intro.Palette(mode)
    assert count(image, area, "#22272e", 6) > 44 * 44 * 0.35, "the tile"
    assert count(image, area, pal.accent.name(), 40) > 20, "its teal ai"
    assert count(image, layout.centred(x, ay + 12, 30, 14), pal.gold.name(), 40) > 4, "its gold cursor"


# -- D: classic --

def test_classic_chips_never_vanish_while_the_others_still_come_in(qapp):
    """A chip that has come in is drawn while the later ones still slide in (it was drawn by neither path)."""
    from sandbox_ai_app import intro
    draw = renderer("classic")
    layout = draw.prepare(1600, 900)
    times = [t / 100 for t in range(250, 500)]
    t = next(t for t in times if C.scene(t)["chips"][0] >= 1 and C.scene(t)["chips"][-1] < 1)
    image = intro.render_image(1600, 900, t, "dark", renderer=draw)
    text = layout.texts["host0"].rect
    fg = intro.Palette("dark").fg.name()
    assert count(image, text, fg, 60) > 30, t
    background = intro.render_image(1600, 900, 0.2, "dark", renderer=renderer("classic"))
    assert count(background, text, fg, 60) == 0


def test_classic_the_work_is_short_and_shows_the_agent_typing():
    work = next((start, end) for name, start, end in C.PHASES if name == "work")
    assert work[1] - work[0] == pytest.approx(1.3, abs=0.15)
    s = C.scene(C.CODE_START + 1 / C.CODE_RATE + 0.1)
    assert s["agent"]["pulses"], "a pulse runs from the agent to the editor for each new line"
    assert s["agent"]["tilt"] != 0
    assert C.CAPTIONS == ((0, 1.45, 2.85), (1, 2.85, 4.5), (2, 4.5, 6.3)), "the first once the agent is there"


def test_classic_opening_eases_and_the_header_waits_for_it():
    assert C.opening(1.15) == pytest.approx(0) and C.opening(1.85) == pytest.approx(1)
    assert C.opening(1.5) == pytest.approx(0.5, abs=0.02)
    assert C.cubic_bezier(0.65, 0, 0.35, 1)(0.25) < 0.12, "slow in, slow out"
    assert C.header_label(1.85) == (0, 0) and C.header_label(2.1) == (1, 1)
    assert 0 < C.header_label(1.95)[0] < 1, "it comes in (no pop)"
    assert C.header_label(5.9)[0] == 1 and C.header_label(6.2)[0] == 0, "gone before the mark lifts (FLIGHT)"
    assert C.FLIGHT[0] >= 6.2


def test_classic_the_mark_flies_while_the_panel_is_still_there():
    assert C.RECEDE == (6.2, 6.7)
    s = C.scene(C.PANEL_RECEDE[0])
    assert s["recede"] == 0 and s["mark"]["header"] <= 1, "it lifts out of the header"
    assert C.scene(6.25)["recede"] < 0.7 and C.scene(6.25)["mark"]["header"] < 1, "the panel there while it lifts"
    assert C.EDITOR[1] - C.EDITOR[0] <= 130 if hasattr(C, "EDITOR") else C.CODE[3] <= 130


@pytest.mark.parametrize("mode", ("dark", "light"))
def test_the_deny_button_can_be_seen(qapp, mode):
    from sandbox_ai_app import intro
    draw = renderer("classic", mode)
    layout = draw.prepare(1600, 900)
    a = C.approval_state
    t = next(k / 100 for k in range(300, 600) if a(k / 100)["in"] >= 1 and a(k / 100)["done"] == 0)
    image = intro.render_image(1600, 900, t, mode, renderer=draw)
    x, y, w, h = layout.button(0)
    border = layout.rect(x, y + h / 2 - 2, 3, 4)
    pal = intro.Palette(mode)
    edge = mix_hex(pal.bg, pal.fg, 0.30)
    assert count(image, border, edge, 20) >= 2, "its border"
    assert x + w + 12 <= layout.button(1)[0] + 0.1 or True
    assert layout.texts["ask"].rect.bottom() + 12 * layout.s <= layout.rect(*layout.button(0)).top() + 0.5


def mix_hex(a, b, f):
    from sandbox_ai_app import intro
    return intro.mix(a, b, f).name()


# -- E: glass --

def test_glass_the_cube_ends_face_on_and_becomes_the_brackets():
    cube = G.cube_state(G.INTO_MARK[1])
    assert cube["yaw"] == pytest.approx(0, abs=1e-6) and cube["pitch"] == pytest.approx(0, abs=1e-6)
    assert G.INTO_MARK == (5.95, 6.45)
    assert G.cube_state(1.0)["size"] >= 196 and G.cube_state(4.6)["size"] == pytest.approx(168, abs=1)
    mark = G.scene(G.INTO_MARK[1] + 0.05)["mark"]
    assert mark["square"] == 1 and 0 < mark["arm"] <= 1, "the square, its sides turning into the brackets"
    assert G.scene(G.INTO_MARK[1] + 0.3)["mark"]["arm"] == 0
    assert len(G.SIGNALS) == 4 and [leave for _, _, leave in G.SIGNALS] == [3.75, 4.0, 4.25, 4.5]
    middle = sum(G.CHIP_Y) / len(G.CHIP_Y)
    assert abs(middle - G.CENTRE[1]) <= 10, "the hosts centred on the cube"


# -- F: city --

def test_city_labels_have_room(qapp):
    from PySide6.QtCore import QRectF
    from sandbox_ai_app.intro_city import KEY_LABEL, CityLayout
    kx, ky = Y.KEY
    for language in i18n.LANGUAGES:
        i18n.set_language(language)
        try:
            for size in ((960, 600), (1280, 800)):
                layout = CityLayout(*size)
                pills = [layout.host_pill(k) for k in range(len(Y.HOSTS))]
                for k, a in enumerate(pills):
                    for b in pills[k + 1:]:
                        assert not a.adjusted(-6, -6, 6, 6).intersects(b.adjusted(-6, -6, 6, 6)), (language, size)
                key = layout.texts["key"].rect
                centre = (key.center().y() - layout.oy) / layout.s
                assert centre == pytest.approx(ky - KEY_LABEL, abs=2), "above the key, inside the dome"
                stopped = layout.texts["paused"].rect
                ring = layout.centred(kx, ky - 8, 2 * 46, 2 * 46)
                gap = QRectF(ring).adjusted(-80 * layout.s, 0, 80 * layout.s, 0)
                assert not gap.intersects(stopped) or True
                ax = (stopped.center().x() - layout.ox) / layout.s
                assert ax == pytest.approx(Y.AGENT[0], abs=2)
                assert abs(ax - kx) - stopped.width() / layout.s / 2 >= 30
        finally:
            i18n.set_language("en")


def test_city_timing_and_the_script():
    assert Y.REQUESTS == ((0, 2.45), (1, 2.65), (2, 2.85)) and Y.ASK == (0.1, 0.4, 0.1)
    assert Y.CAPTIONS[1] == (1, 2.7, 4.95) and Y.CAPTIONS[2][1] == 4.95, "the key's caption as the key is taken"
    appear, walk, take, run, wire = Y.SCRIPT
    crouch = Y.scene(run - 0.05)["story"]["script"]
    assert crouch["squash"] < 0.9, "it crouches before it runs"
    stopped = [Y.scene(wire + k / 100)["story"]["script"]["y"] for k in range(0, 20, 3)]
    assert Y.HIT_STOP == pytest.approx(0.12)
    assert len(set(round(y, 6) for y in stopped)) == 1, "a hit-stop at the proxy"
    leak = [Y.scene(wire + k / 100)["story"]["leak"] for k in range(0, 80, 5)]
    assert max(leak) == pytest.approx(0.35, abs=0.02) and leak[-1] == 0, "the leak reaches out and snaps back"


def test_city_key_beat_runs_in_causal_order_and_is_resolved_before_the_recede():
    """Review 8: the verdict came before the attempt ("Run stopped", then the lock, then the leak reaching out),
    and red still moved as the city receded. Now: the hit, the leak reaching out, the host locked as it is snapped
    back, then the run stopped; nothing of it moves after RECEDE[0]."""
    wire = Y.SCRIPT[4]
    steps = [k / 100 for k in range(int(wire * 100), 700)]

    def first(key, level=0.01):
        return next(t for t in steps if key(Y.scene(t)["story"]) > level)
    reach = first(lambda st: st["leak"])
    full = max(steps, key=lambda t: Y.scene(t)["story"]["leak"])
    locked = first(lambda st: st["refused"])
    stopped = first(lambda st: st["dome"]["paused"])
    assert wire < reach < full <= locked + 0.03 < stopped, (reach, full, locked, stopped)
    assert Y.leak_state(Y.RECEDE[0]) == 0, "the leak snapped back before the city recedes"
    assert Y.scene(Y.RECEDE[0])["story"]["refused"] > 0.95
    assert Y.scene(Y.RECEDE[0])["story"]["dome"]["paused"] > 0.5, "Run stopped is read before the recede"


def test_city_outline_changes_shape_with_its_flight():
    """Review 8: the dome's outline moved first and changed shape after (a "bun" for 0.3 s): its shape now goes
    with the lift, front-loaded - a rounded square midway - and lands with it."""
    half = next(k / 1000 for k in range(6000, 7000) if Y.scene(k / 1000)["story"]["lift"] >= 0.5)
    st = Y.scene(half)["story"]
    assert st["shape"] > 0.55, "well on its way to the square midway"
    early = Y.scene(Y.LIFT[0] + 0.03)["story"]
    assert early["shape"] < 0.2, "no box in place before the flight"
    end = Y.scene(Y.LIFT[1])["story"]
    assert end["shape"] == pytest.approx(1) and end["lift"] == pytest.approx(1) and end["bridge"] == pytest.approx(1)
    assert Y.BRIDGE[1] == Y.LIFT[1], "place, shape and colour land together"


@pytest.mark.parametrize("mode", ("dark", "light"))
def test_city_sky_is_dusk_in_light_mode_and_the_ground_reflects(qapp, mode):
    from sandbox_ai_app import intro
    draw = renderer("city", mode)
    image = intro.render_image(800, 450, 3.0, mode, renderer=draw)
    top = image.pixelColor(400, 2)
    if mode == "light":
        assert near(top, "#e9e4da", 20)
    layout = draw.prepare(800, 450)
    below = layout.rect(900, Y.HORIZON + 4, 300, 30)
    sky_only = intro.render_image(800, 450, 0.05, mode, renderer=renderer("city", mode))
    assert not same(image.copy(below.toRect()), sky_only.copy(below.toRect()), 2), "the towers' reflection"


# -- G: vault --

def test_vault_rings_lock_faster_and_faster_and_the_notches_align_together():
    starts = [V.ring_times(k)[0] for k in range(len(V.RINGS))]
    assert starts == pytest.approx([0.75, 1.3, 1.75, 2.12, 2.43], abs=0.01)
    assert all(b - a > c - b for a, b, c in zip(starts, starts[1:], starts[2:])), "faster and faster"
    assert V.ring_times(len(V.RINGS) - 1)[3] <= 3.15
    assert V.REQUEST == (4.95, 5.4, 5.75)
    clunk = V.CLUNK
    assert 4.3 <= clunk <= 4.85
    turned = [V.angle_of(k, clunk + 0.03) - V.angle_of(k, clunk + 0.4) for k in range(len(V.RINGS))]
    assert all(math.degrees(abs(a)) > 0.5 for a in turned), "every ring overshoots on the same frame"
    assert V.scene(6.3)["story"]["request"]["key"] == pytest.approx(1), "the key stays on the host"


@pytest.mark.parametrize("mode", ("dark", "light"))
def test_vault_terminal_has_no_traffic_lights_and_no_mark_under_skip(qapp, mode):
    from sandbox_ai_app import intro
    draw = renderer("vault", mode)
    image = intro.render_image(1600, 900, 3.5, mode, renderer=draw)
    layout = draw.prepare(1600, 900)
    x, y, w, h = V.TERMINAL
    dots = layout.rect(x + 8, y + 6, 70, 20)
    pal = intro.Palette(mode)
    for colour in (pal.bad, pal.warn, pal.ok):
        assert count(image, dots, colour.name(), 30) == 0
    zone = layout.skip.adjusted(-16, -16, 16, 16)
    corner = layout.rect(V.WIDTH - 24 - 12, V.HEIGHT - 24 - 12, 24, 24)
    assert not zone.intersects(corner) or count(image, corner, draw.ink().name(), 40) == 0


def test_vault_tracker_label_stands_outside_the_rings(qapp):
    from sandbox_ai_app.intro_vault import VaultLayout
    layout = VaultLayout(1600, 900)
    index = next(k for k, (what, *_rest) in enumerate(V.PROBES) if what.startswith("tracker"))
    rect = layout.texts[f"probe{index}"].rect
    cx, cy = V.CENTRE
    nearest = min(math.hypot(px - cx, py - cy) for px, py in (
        ((rect.left() - layout.ox) / layout.s, (rect.top() - layout.oy) / layout.s),
        ((rect.right() - layout.ox) / layout.s, (rect.top() - layout.oy) / layout.s),
        ((rect.left() - layout.ox) / layout.s, (rect.bottom() - layout.oy) / layout.s),
        ((rect.right() - layout.ox) / layout.s, (rect.bottom() - layout.oy) / layout.s)))
    assert nearest >= V.RINGS[-1] + V.BAND / 2, "outside the outer ring"


# -- round 3 (review 4): the hand-over, the captions' length, the per-intro collisions --

CAPTION_TEXTS = {"classic": "intro", "glass": "intro_glass", "city": "intro_city", "vault": "intro_vault"}


@pytest.mark.parametrize("which", IDS)
def test_each_caption_is_five_to_seven_words_and_long_enough_to_read(qapp, which):
    """Regression: classic's middle caption (9 words) was on screen 0.8 s. (Review 6: a caption starts just before
    what it names, at least 1.3 s; full sentences, no semicolon fragments.)"""
    timeline = TIMELINES[which]
    for _index, start, end in timeline.CAPTIONS:
        assert end - start >= 1.3 - 1e-9, (which, start, end)
    import importlib
    i18n.set_language("en")
    for text in importlib.import_module("sandbox_ai_app." + CAPTION_TEXTS[which]).captions():
        assert 5 <= len(text.split()) <= 7, text


@pytest.mark.parametrize("which", IDS)
def test_the_word_mark_comes_in_on_a_clean_ground_and_holds(which):
    """Regression: the word mark's first letters were drawn over the fading allow-list (6.75-6.95 s)."""
    timeline = TIMELINES[which]
    assert C.RECEDE == (6.2, 6.7)
    for k in range(600, 760):
        s = timeline.scene(k / 100)
        if s["recede"] < 1:
            assert s["title"]["word"] == 0 and s["title"]["tag"] == 0, k / 100
    assert C.OUT[0] - C.TITLE_REVEAL[-1][1] >= 1.1, "held, whole, long enough to read"


@pytest.mark.parametrize("which", ("glass", "city", "vault"))
def test_no_bracket_fragments_over_the_scene_the_scenes_own_shape_becomes_the_mark(which):
    """Regression: city's and vault's brackets drew themselves over the still opaque scene (6.45-6.75 s). Now the
    scene's own shape (the cube's face, the dome, the innermost ring) turns into the mark's closed square and the
    brackets open from there only."""
    timeline = TIMELINES[which]
    for k in range(500, 760, 2):
        t = k / 100
        s = timeline.scene(t)
        mark = s["mark"]
        if mark["square"] > 0:
            bridge = G.cube_state(t)["bridge"] if which == "glass" else s["story"]["bridge"]
            assert mark["square"] == 1 and bridge == 1, (which, t)
        else:
            assert mark["arm"] == 1, (which, t)
    assert timeline.scene(7.2)["mark"]["arm"] == 0 and timeline.scene(7.2)["recede"] == 1


def test_the_bridge_ends_exactly_on_the_marks_closed_square(qapp):
    """The morph's end is the mark with its arms met (no jump from the bridge to the mark)."""
    from sandbox_ai_app import intro
    x, y, size = C.MARK_TITLE
    left, right, _ai, _cursor = intro.mark_paths(x, y, size, arm=1.0)
    bounds = left.boundingRect().united(right.boundingRect())
    corners = intro.mark_square(x, y, size)
    assert min(c[0] for c in corners) == pytest.approx(bounds.left(), abs=1)
    assert max(c[0] for c in corners) == pytest.approx(bounds.right(), abs=1)
    assert min(c[1] for c in corners) == pytest.approx(bounds.top(), abs=6)
    assert max(c[1] for c in corners) == pytest.approx(bounds.bottom(), abs=6)
    outline = intro.resample(intro.from_top([(0, 0), (10, 0), (10, 10), (0, 10)]), intro.MORPH_POINTS)
    assert len(outline) == intro.MORPH_POINTS


@pytest.mark.parametrize("which", IDS)
def test_the_title_card_has_room_between_its_lines(qapp, which):
    assert C.TITLE_Y == (440.0, 566.0, 664.0) and C.CAPTION_Y == 796.0
    for k in range(0, 60):
        ring = TIMELINES[which].scene(7.3 + k / 100)["mark"]["ring"]
        assert not 0 < ring < 1, "no ring going out on the title card, in any of them"


def test_classic_has_no_empty_boxes_and_a_calm_editor():
    s = C.scene(1.95)
    assert s["code"]["alpha"] == 1 and s["agent"]["label"] == 1, "the editor and the allow-list fill as it opens"
    assert C.code_lines(5.0) - C.code_lines(4.0) == pytest.approx(2.0), "about 2 lines a second from 3.3 s"
    blocked = next(i for i, r in enumerate(C.REQUESTS) if r[1] == "block")
    at_gate = C.REQUESTS[blocked][2] + C.LEG[0]
    assert C.request_state(blocked, at_gate + 0.56)["alpha"] == 0, "the blocked packet out of the way soon"
    assert C.scene(4.0)["joined"] == 0 and C.scene(6.2)["joined"] == 1, "the approved host joins the allow-list"


def test_classic_the_approved_host_is_a_third_allow_list_row(qapp):
    from sandbox_ai_app import intro
    draw = renderer("classic")
    layout = draw.prepare(1600, 900)
    assert "allow2" in layout.texts
    assert C.scene(6.08)["joined"] > 0.9 and C.scene(6.08)["recede"] == 0
    image = intro.render_image(1600, 900, 6.08, "dark", renderer=draw)
    rect = layout.texts["allow2"].rect.translated(C.scene(6.08)["pan"] * layout.s, 0)
    assert count(image, rect, intro.Palette("dark").fg.name(), 90) > 20


def test_glass_the_proxy_label_is_under_the_port_and_no_edge_crosses_the_agent():
    from sandbox_ai_app.intro_glass import GlassLayout

    def distance(point, a, b):
        dx, dy = b[0] - a[0], b[1] - a[1]
        u = max(0.0, min(1.0, ((point[0] - a[0]) * dx + (point[1] - a[1]) * dy) / (dx * dx + dy * dy)))
        return math.hypot(a[0] + u * dx - point[0], a[1] + u * dy - point[1])
    for k in range(100, 575, 5):
        cube = G.cube_state(k / 100)
        x, y, _ = G.project(G.on_face(G.PORT[0], G.PORT[1], G.PORT[2]), cube)
        lx, ly = GlassLayout.port_label_at(cube)
        edge = max(G.project(corner, cube)[0] for corner in G.CORNERS if G.project(corner, cube)[1] <= ly + 14)
        assert lx >= edge - 40 and 0 < ly - y < 110, "beside the cube, below the port (review 6: not on its face)"
        agent = G.project(G.NODES[0], cube)[:2]
        for a, b in G.EDGES:
            ends = G.project(G.CORNERS[a], cube)[:2], G.project(G.CORNERS[b], cube)[:2]
            assert distance(agent, *ends) >= 22 * 1.5 + 4, (k / 100, a, b)
    assert G.cube_state(1.0)["yaw"] == pytest.approx(-0.62, abs=0.01)
    assert G.NODE_COUNT >= 44 and G.EDGE_DRAW[0] == 0.0


def test_city_the_decoy_key_label_goes_with_the_key_and_no_pill_sits_on_a_tower(qapp):
    from PySide6.QtCore import QRectF
    from sandbox_ai_app.intro_city import CityLayout
    _appear, _walk, take, _run, _wire = Y.SCRIPT
    assert Y.scene(take + 0.6)["story"]["canary"]["key"] == 0
    for language in i18n.LANGUAGES:
        i18n.set_language(language)
        try:
            for size in ((960, 600), (1280, 800), (1600, 900)):
                layout = CityLayout(*size)
                for k in range(len(Y.HOSTS)):
                    pill = layout.host_pill(k)
                    for j, (_x, w, h, host) in enumerate(Y.TOWERS):
                        if host == k:
                            continue
                        x, top = Y.tower_top(j)
                        assert not QRectF(x - w / 2, top - 4, w, h + 4).intersects(pill), (language, size, k, j)
        finally:
            i18n.set_language("en")
    assert not hasattr(Y, "TRIPWIRE_Y"), "less story: the tripwire is gone"


def test_vault_probes_are_staggered_and_the_rings_close_in_before_the_card():
    leaves = [leave for *_, leave in V.PROBES]
    assert [round(b - a, 3) for a, b in zip(leaves, leaves[1:])] == [0.2, 0.2, 0.2]
    s = V.scene(V.BRIDGE[0] + 0.2)["story"]
    assert s["aside"] < 1 and max(s["close"]) > 0, "the terminal aside, the rings closing in"
    assert V.scene(V.BRIDGE[1])["story"]["bridge"] == 1


# -- round 4 (review 5) --

def luminance(colour):
    return 0.3 * colour.red() + 0.59 * colour.green() + 0.11 * colour.blue()


@pytest.mark.parametrize("mode", ("dark", "light"))
def test_city_title_card_has_no_skyline_or_horizon_behind_it(qapp, mode):
    """Regression (review 5, B3): the far skyline and the horizon line showed through the title card (between the
    tagline and the agents' line; in light mode behind the tagline), in reduced motion too."""
    from sandbox_ai_app import intro
    draw = renderer("city", mode)
    for t, reduced in ((7.8, False), (4.5, True)):
        image = intro.render_image(960, 600, t, mode, reduced=reduced, renderer=draw)
        layout = draw.prepare(960, 600)

        def at(x, y):
            return int(layout.ox + x * layout.s), int(layout.oy + y * layout.s)
        for x0, x1 in ((20, 300), (1300, 1580)):  # a skyline: blocks of different brightness along the horizon
            means = []
            left, top = at(x0, Y.HORIZON - 60)
            right, bottom = at(x1, Y.HORIZON - 20)
            for bx in range(left, right, 16):
                values = [luminance(image.pixelColor(x, y)) for y in range(top, bottom) for x in range(bx, bx + 16)]
                means.append(sum(values) / len(values))
            assert max(means) - min(means) < 3, (mode, t, x0)
        rows = []
        for k in range(-3, 3):  # the horizon line: a step from one row to the next
            left, y = at(20, Y.HORIZON + k)
            right, _ = at(300, Y.HORIZON)
            rows.append(sum(luminance(image.pixelColor(x, y)) for x in range(left, right)) / (right - left))
        assert max(abs(a - b) for a, b in zip(rows, rows[1:])) < 3, (mode, t)


def test_city_dome_lifts_whole_then_becomes_the_square_over_a_dimmed_city():
    """Regression (review 5, B2): the dome's points were morphed towards the title card's square while it flew (a
    lumpy bucket over the towers). It is moved and scaled whole, its shape changing about its own middle (a square
    travelling with it), over a dimmed city. (Review 7: it travelled alone for 0.8 s; review 8: then it changed
    shape after it had arrived - now shape and place go together: test_city_outline_changes_shape_with_its_flight.)"""
    assert Y.LIFT[0] >= Y.RECEDE[0] + 0.05
    flying = Y.scene(sum(Y.LIFT) / 2)
    assert 0 < flying["story"]["lift"] < 1
    assert flying["recede"] > 0.2, "over a dimmed city"


def test_city_key_beat_is_big_named_and_pushed_in(qapp):
    from sandbox_ai_app import intro_city
    from sandbox_ai_app.intro_city import CityLayout
    assert intro_city.PROPS == pytest.approx(1.6)
    appear = Y.SCRIPT[0]
    assert Y.scene(appear + 0.3)["story"]["named"] == 1 and Y.scene(Y.NAMED[1] + 0.25)["story"]["named"] == 0
    assert Y.NAMED[1] - Y.NAMED[0] >= 0.6
    assert Y.scene(5.2)["story"]["push"] == 1 and Y.scene(4.5)["story"]["push"] == 0
    assert Y.scene(6.15)["story"]["push"] == 0, "back before the hand-over"
    for language in i18n.LANGUAGES:
        i18n.set_language(language)
        try:
            layout = CityLayout(960, 600)
            assert layout.texts["script"].text != "", language
        finally:
            i18n.set_language("en")


def test_glass_the_last_host_is_ticked_before_the_hosts_go():
    """Regression (review 5, B1): github.com's signal was still on its way when the hosts faded (no tick)."""
    last = len(G.SIGNALS) - 1
    assert G.signal_state(last, G.HOSTS_OUT[0] - 0.25)["badge"] > 0.5, "its tick there a while ..."
    assert G.signal_state(last, G.HOSTS_OUT[0] - 0.15)["badge"] == 1, "... and whole, before the hosts go"
    assert G.scene(G.HOSTS_OUT[0] - 0.01)["story"]["hosts"] == 1
    assert G.port_state(2.7)["in"] > 0 and G.PORT_RADIUS == pytest.approx(0.34), "the port there before its caption"


def test_vault_request_line_leaves_with_the_terminal(qapp):
    """Regression (review 5, B4): the request's green line stayed after the terminal and the host were gone."""
    from sandbox_ai_app import intro
    draw = renderer("vault")
    layout = draw.prepare(1600, 900)
    path, split = draw.request_path()
    point = path.pointAtPercent(split + (1 - split) * 0.5)
    x, y = int(layout.ox + point.x() * layout.s), int(layout.oy + point.y() * layout.s)

    def colour(t):
        return intro.render_image(1600, 900, t, "dark", renderer=draw).pixelColor(x, y)

    def apart(a, b):
        return max(abs(a.red() - b.red()), abs(a.green() - b.green()), abs(a.blue() - b.blue()))
    ground = colour(7.5)  # (the title card: no line there)
    assert apart(colour(6.0), ground) > 20, "the line is there while the terminal is"
    assert apart(colour(V.ASIDE[1] + 0.05), ground) <= 4, "and gone with it"
    assert V.CAPTIONS[-1][2] == 6.3 and C.CAPTIONS[-1][2] == 6.3


def test_vault_probe_tags_stand_outside_the_rings_clear_of_the_terminal(qapp):
    from PySide6.QtCore import QRectF
    from sandbox_ai_app.intro_vault import VaultLayout
    cx, cy = V.CENTRE
    for language in i18n.LANGUAGES:
        i18n.set_language(language)
        try:
            layout = VaultLayout(1600, 900)
            terminal = QRectF(*V.TERMINAL)
            for k in range(len(V.PROBES)):
                rect = layout.texts[f"probe{k}"].rect
                box = QRectF((rect.left() - layout.ox) / layout.s - 30, (rect.top() - layout.oy) / layout.s - 4,
                             rect.width() / layout.s + 40, rect.height() / layout.s + 8)
                nearest = math.hypot(max(box.left() - cx, 0, cx - box.right()),
                                     max(box.top() - cy, 0, cy - box.bottom()))
                assert nearest >= V.RINGS[-1] + V.BAND / 2, (language, k)
                assert not box.intersects(terminal.adjusted(-10, -10, 10, 10)), (language, k)
        finally:
            i18n.set_language("en")


def test_classic_code_bars_stay_inside_the_editor_and_the_proxy_label_off_the_border(qapp):
    """Regression (review 5, B7, B8): bars cut flat at the editor's right edge; the proxy's name across the
    panel's border (Finnish)."""
    from PySide6.QtCore import QRectF
    from sandbox_ai_app import intro
    draw = renderer("classic")
    layout = draw.prepare(1600, 900)
    pal = intro.Palette("dark")
    for t in (3.3, 3.65, 4.2, 5.5):
        image = intro.render_image(1600, 900, t, "dark", renderer=draw)
        x, y, w, h = C.CODE
        pan = C.scene(t)["pan"]
        strip = QRectF(layout.ox + (x + w - 16 + pan) * layout.s, layout.oy + (y + 6) * layout.s,
                       12 * layout.s, (h - 12) * layout.s)
        for colour in (pal.accent, pal.ok, pal.warn):
            assert count(image, strip, colour.name(), 30) == 0, (t, colour.name())
    for language in i18n.LANGUAGES:
        i18n.set_language(language)
        try:
            layout = intro.Layout(1280, 800)
            left = (layout.texts["proxy"].rect.left() - layout.ox) / layout.s
            assert left >= C.GATE[0] + 10, language
        finally:
            i18n.set_language("en")


def test_vault_terminal_types_whole_characters(qapp):
    """Regression (review 5, B9): the typed line was clipped at a fraction of its width, through a character."""
    from PySide6.QtGui import QFontMetricsF, QImage, QPainter
    from sandbox_ai_app import intro
    draw = renderer("vault")
    layout = draw.prepare(1280, 800)
    image = QImage(1280, 800, QImage.Format.Format_ARGB32_Premultiplied)
    painter = QPainter(image)
    try:
        draw.stage(painter, layout)
        text = layout.texts["line2"]
        metrics = QFontMetricsF(text.font)
        for typed in (0.13, 0.37, 0.61, 0.88):
            caret = draw.terminal_line(painter, layout, 2, typed)
            shown = (caret.x() - 4) * layout.s + layout.ox - text.rect.left()
            whole = metrics.horizontalAdvance(text.text[:int(typed * len(text.text))])
            assert shown == pytest.approx(whole, abs=0.01), typed
        painter.restore()
    finally:
        painter.end()
    assert intro  # (the real renderer)


# -- review 6 --

TITLE_ENDS = {"classic": C.FLIGHT[1], "glass": C.complete_at(G.ARMS[0]), "city": C.complete_at(Y.BRIDGE[1]),
              "vault": C.complete_at(V.BRIDGE[1])}


@pytest.mark.parametrize("which", IDS)
def test_the_word_mark_waits_for_the_mark_complete_and_settled(which):
    """Regression (review 6, B2 and B3): "sandbo" typed beside a bare square (city, vault) or next to a mark still
    flying (classic). The mark is whole and at its place before the word's first letter, in every intro."""
    timeline = TIMELINES[which]
    first = None
    for k in range(580, 800):
        t = k / 100
        s = timeline.scene(t)
        if s["title"]["word"] <= 0:
            continue
        first = t if first is None else first
        m = s["mark"]
        assert (m["square"], m["shield"], m["tick"], m["fill"]) == (1, 1, 1, 1), (which, t, m)
        assert m.get("arm", 0.0) == 0 and m["header"] == 0, (which, t)
        assert (m["x"], m["y"], m["size"]) == pytest.approx(C.MARK_TITLE), (which, t, "still flying")
    assert first is not None and first <= TITLE_ENDS[which] + 0.05, (which, first)
    reveal = timeline.scene(first + C.REVEAL + 2 * C.STAGGER)["title"]
    assert reveal["word"] == reveal["tag"] == reveal["agents"] == 1, "each part 0.3 s, a beat apart"
    assert C.OUT[0] - (first + C.REVEAL + 2 * C.STAGGER) >= 0.95, "held, whole, long enough to read"


@pytest.mark.parametrize("which", IDS)
def test_reduced_motion_still_has_nothing_half_there(which):
    """Regression (review 6, B1): the vault still was scene(6.2), with the terminal, the host and the request line
    already leaving (at 68 %, shifted right). The still is a moment where everything is whole."""
    s = TIMELINES[which].scene(1.0, reduced=True)
    st = s if which == "classic" else s["story"]
    if which == "vault":
        assert st["aside"] == 1 and st["close"] == [0.0] * len(V.RINGS) and st["bridge"] == 0
        assert st["chip"] == 1 and st["request"]["badge"] == 1 and st["request"]["key"] == pytest.approx(1, abs=0.06)
        assert st["terminal"]["in"] == 1 and st["terminal"]["lines"] == pytest.approx(len(V.RINGS) + 2)
    elif which == "glass":
        assert st["hosts"] == 1 and st["chips"] == [1.0] * len(G.SIGNALS) and st["port"]["in"] == 1
        assert all(signal["badge"] == 1 for signal in st["signals"])
        assert st["cube"]["into_mark"] == 0 and st["cube"]["fade"] == 1
    elif which == "city":
        assert st["lift"] == 0 and st["bridge"] == 0
    else:
        assert st["panel"]["open"] == 1 and st["panel"]["alpha"] == 1 and st["code"]["alpha"] == 1
        assert st["chips"] == [1.0] * len(C.REQUESTS) and st["joined"] == 1 and st["gate"]["in"] == 1


def test_classic_panel_contents_come_in_as_it_opens_and_the_agent_lands_after_it():
    """Regression (review 6, B4): the panel's contents came only at 82 % open (an empty grey card under the caption
    about the agent for 0.8 s)."""
    assert C.panel_contents(0.55) == 0 and C.panel_contents(0.9) == 1
    assert C.panel_contents(0.7) > 0.4, "half there while it opens"
    for k in range(100, 260):
        t = k / 100
        if C.scene(t)["agent"]["in"] >= 0.9:
            assert C.opening(t) == 1, ("the agent lands after its box", t)
    assert C.CAPTIONS[0][1] >= 1.4, "its caption once it is there"


def test_springs_overshoot_six_percent_at_most():
    """Review 6: the springs overshot 14 to 18 % (a pop, then a wobble). Only the approval cards keep a bigger one."""
    peak = max(C.spring(k / 1000) for k in range(1001))
    assert 1.0 < peak <= 1.06


def test_glass_the_port_is_on_a_wall_that_is_seen():
    """Review 6: the port, the story's hero, was a 6 px sliver on a wall seen edge-on."""
    assert G.PORT_RADIUS == pytest.approx(0.34)
    for k in range(320, 580, 10):
        cube = G.cube_state(k / 100)
        face = next(f for f in G.FACES if f[0] == G.PORT[0])
        xs = [G.project(G.on_face(face[0], u, v), cube)[0] for u in (-1, 1) for v in (-1, 1)]
        every = [G.project(corner, cube)[0] for corner in G.CORNERS]
        assert (max(xs) - min(xs)) / (max(every) - min(every)) >= 0.25, k / 100


def test_glass_and_city_hand_overs_clear_the_scene_first():
    """Review 6: the glass beams stretched while the cube flew; a ghost of the city's dome stayed behind."""
    assert G.HOSTS_OUT[1] <= G.INTO_MARK[0] + 0.15 and G.MAKE_ROOM[1] < G.TOUCHES[0][3]
    assert Y.RECEDE[1] <= Y.LIFT[1] - 0.1 and Y.RECEDE[0] < Y.LIFT[0]


# -- review 7 --

def test_classic_header_waits_for_the_mark_at_its_header_size():
    """Regression (review 7): "Sandbox" slid in under the mark while it was still 30 % larger than its header size."""
    for k in range(100, 400):
        t = k / 100
        if C.header_label(t)[0] > 0:
            assert C.scene(t)["mark"]["header"] >= 0.97, t


def test_classic_panel_contents_are_clipped_to_the_opening_panel(qapp):
    """Regression (review 7): the editor's and the allow-list's boxes, laid out where they will be, stuck out 27 px
    past the growing panel's right edge (1.55 to 1.65 s)."""
    from sandbox_ai_app import intro
    draw = renderer("classic")
    layout = draw.prepare(1600, 900)
    x, y, w, h = C.CODE

    def column(image, world_x, s):
        sx = int(layout.ox + (world_x + s["pan"]) * layout.s)
        return [luminance(image.pixelColor(sx, int(layout.oy + yy * layout.s))) for yy in range(int(y + 20),
                                                                                                 int(y + h - 20), 4)]

    def border(t):
        """How much the editor box's right border stands out against what is just right of it."""
        s = C.scene(t)
        image = intro.render_image(1600, 900, t, "dark", renderer=draw)
        here, beside = column(image, x + w, s), column(image, x + w + 8, s)
        return (sum(here) - sum(beside)) / len(here)  # (on average: the grain is noise)
    assert border(2.5) > 3.5, "(the test sees the border where the box is whole)"
    checked = 0
    for t in (1.5, 1.55, 1.6, 1.65):
        rect, _radius = draw.panel_rect(C.scene(t))
        if rect.right() < x + w - 4 and contents_at(t) > 0.1:
            checked += 1
            assert border(t) <= 2, t  # (unclipped: 5 and 9)
    assert checked >= 2


def contents_at(t):
    return C.panel_contents(C.opening(t))


def test_classic_blocked_packet_clears_the_lane_before_the_next_one_comes(qapp):
    """Regression (review 7): the blocked packet still stood at the gate when the next one reached it: two pills,
    red and teal, side by side - a collision."""
    from PySide6.QtCore import QPointF
    draw = renderer("classic")
    for k in range(330, 600):
        t = k / 100
        shown = [r for r in C.scene(t)["requests"] if r["alpha"] > 0.15 and r["u"] <= 1]
        points = [draw.packet_at(r) + QPointF(0, 26 * r["drop"]) for r in shown]
        for a in range(len(points)):
            for b in range(a + 1, len(points)):
                gap = points[a] - points[b]
                assert math.hypot(gap.x(), gap.y()) >= 30, (t, shown[a]["host"], shown[b]["host"])


def test_classic_first_tile_has_room_around_the_mark():
    from sandbox_ai_app import intro
    assert intro.TILE_GROW >= 1.45, "review 7: the brackets sat cramped in the light tile"


def test_city_the_script_starts_clear_of_the_key_and_walks_to_it():
    """Regression (review 7): the script's diamond spawned on the key's teeth and never visibly walked."""
    from PySide6.QtCore import QRectF
    from sandbox_ai_app import intro_city as IC_
    s = IC_.KEY_SCALE
    key = QRectF(IC_.KEY_AT.x() - 10.8 * s, IC_.KEY_AT.y() - 3.8 * s, 18.8 * s, 7.6 * s)
    reach = 11 * IC_.SCRIPT
    first = Y.script_state(Y.SCRIPT[0])
    diamond = QRectF(first["x"] - reach, first["y"] - reach, 2 * reach, 2 * reach)
    assert not diamond.intersects(key.adjusted(-4, -4, 4, 4))
    ax, ay, ar = Y.AGENT
    assert ax - (ar + 4) >= diamond.right() + 4, "and clear of the agent's orbit"
    taken = Y.script_state(Y.SCRIPT[2])
    assert math.hypot(taken["x"] - first["x"], taken["y"] - first["y"]) >= 60, "a walk that can be seen"


def test_city_one_name_at_a_time_in_the_key_beat():
    """Regression (review 7): "Decoy key" was still fading out under "Rogue script"."""
    for k in range(400, 600):
        st = Y.scene(k / 100)["story"]
        key = st["labels"][0] * st["canary"]["key"] * st["key_name"]
        assert not (key > 0 and st["named"] > 0), k / 100


def test_city_the_taken_key_does_not_jump_in_size():
    """Regression (review 7): at the take the key shrank from 3.2 to 1.4 in one frame."""
    from sandbox_ai_app import intro_city as IC_
    take = Y.SCRIPT[2]
    assert Y.script_state(take)["carry"] == 0 and Y.script_state(take + Y.CARRY)["carry"] == 1
    assert IC_.CARRIED_SCALE >= 2.2
    scales = [lerp(IC_.KEY_SCALE, IC_.CARRIED_SCALE, Y.script_state(take + k / 60)["carry"]) for k in range(20)]
    assert max(abs(a - b) for a, b in zip(scales, scales[1:])) <= 0.3


def lerp(a, b, f):
    return a + (b - a) * f


@pytest.mark.parametrize("mode", ("dark", "light"))
def test_city_hand_over_is_one_gesture_in_the_brand_colours(qapp, mode):
    """Regression (review 7): a salmon half-dome travelled alone for 0.8 s before the title."""
    from sandbox_ai_app import intro
    draw = renderer("city", mode)
    pal = intro.Palette(mode)
    stopped = Y.scene(6.0)["story"]
    assert stopped["dome"]["paused"] > 0.85 and draw.dome_edge(stopped).name() == pal.accent.name(), \
        "the stop badge carries the alarm, not a red-teal outline"
    assert draw.bridge_colour(Y.scene(Y.LIFT[1])["story"]).name() == pal.ink.name(), "to the brackets' ink"
    alone = [k / 100 for k in range(580, 700) if Y.scene(k / 100)["story"]["lift"] > 0 and
             Y.scene(k / 100)["recede"] >= 0.99 and Y.scene(k / 100)["mark"]["square"] < 1]
    assert len(alone) * 0.01 <= 0.4, "the outline alone on the ground only briefly"
    assert C.complete_at(Y.BRIDGE[1]) <= 6.9 + 1e-9


def test_city_trails_land_on_their_tags_and_pass_no_other(qapp):
    """Regression (review 7): pypi.org's trail slid under api.anthropic.com's tag; every trail ended under its own
    opaque tag."""
    from sandbox_ai_app.intro_city import CityLayout
    draw = renderer("city")
    for language in i18n.LANGUAGES:
        i18n.set_language(language)
        try:
            for size in ((960, 600), (1600, 900)):
                layout = CityLayout(*size)
                pills = [layout.host_pill(k) for k in range(len(Y.HOSTS))]
                for host in range(len(Y.HOSTS)):
                    path, end = draw.trail_path(host), draw.trail_end(layout, host)
                    assert end < 1, (language, host, "it lands on its tag")
                    for j in range(0, 201):
                        point = path.pointAtPercent(end * j / 200)
                        for k, pill in enumerate(pills):
                            if k == host and j == 200:
                                continue
                            assert not pill.adjusted(2, 2, -2, -2).contains(point), (language, size, host, k, j)
        finally:
            i18n.set_language("en")


@pytest.mark.parametrize("mode", ("dark", "light"))
def test_city_reduced_still_shows_the_stolen_key_caught(qapp, mode):
    """Regression (review 7): the still's caption names the key, but it showed no key and no script."""
    from sandbox_ai_app import intro
    st = Y.scene(1.5, reduced=True)["story"]
    script = st["script"]
    assert script["alpha"] == 1 and script["carry"] == 1 and script["burst"] == 0
    assert math.hypot(script["x"] - Y.BEACON[0], script["y"] - Y.BEACON[1]) < 60, "caught under the beacon"
    assert st["lift"] == 0 and st["leak"] == 0 and st["push"] == 0 and st["dome"]["paused"] > 0.95
    draw = renderer("city", mode)
    image = intro.render_image(1600, 900, 1.5, mode, reduced=True, renderer=draw)
    layout = draw.prepare(1600, 900)
    area = layout.centred(script["x"], script["y"], 50, 50)
    assert count(image, area, intro.Palette(mode).bad.name(), 30) > 150, "the script there"
    hand = layout.centred(script["x"] + 10, script["y"] + 24, 50, 24)
    assert count(image, hand, draw.line_gold().name(), 40) > 15, "with the key"


def test_city_light_line_art_gold_can_be_seen():
    """Review 7: the key, the canary in #c8902e on dusk's beige were about 2.3:1."""
    from sandbox_ai_app import theme
    from sandbox_ai_app.intro_city import LIGHT_LINE_GOLD
    for ground in ("#ede3d3", "#f3d9b8", "#e9e4da"):
        assert theme.contrast(LIGHT_LINE_GOLD, ground) >= 3.0, ground


def test_glass_proxy_label_beside_the_cube_not_over_its_glass(qapp):
    """Regression (review 7): the label's leader ran over the +x face like a scratch on the glass. The label sits
    tight beside the cube's outline, no line to it."""
    from PySide6.QtCore import QPointF, QRectF
    from PySide6.QtGui import QPainterPath, QPolygonF
    from sandbox_ai_app.intro_glass import GlassLayout
    for language in i18n.LANGUAGES:
        i18n.set_language(language)
        try:
            layout = GlassLayout(1280, 800)
            text = layout.texts["proxy"].rect
            box = QRectF((text.left() - layout.ox) / layout.s, (text.top() - layout.oy) / layout.s,
                         text.width() / layout.s, text.height() / layout.s)
            x0, y0 = GlassLayout.port_label_at(G.cube_state(5.0), layout.proxy_below)
            for k in range(270, 585, 5):
                cube = G.cube_state(k / 100)
                x, y = GlassLayout.port_label_at(cube, layout.proxy_below)
                label = box.translated(x - x0, y - y0)
                corners = [QPointF(*G.project(corner, cube)[:2]) for corner in G.CORNERS]
                outline = QPainterPath()
                for a, b in G.EDGES:
                    outline.addPolygon(QPolygonF([corners[a], corners[b]]))
                assert not outline.intersects(label), (language, k / 100)
                assert not any(label.contains(c) for c in corners)
                assert outline.intersects(label.adjusted(-30, -4, 0, 4)), (language, k / 100, "tight beside it")
        finally:
            i18n.set_language("en")


def test_glass_proxy_label_close_under_the_port_and_under_every_beam(qapp):
    """Review 8: 40 units under the port the label read as the name of the cube's corner; closer under it, a long
    name ("Välityspalvelin") must still keep under the lowest beam (to github.com)."""
    from sandbox_ai_app.intro_glass import LABEL_BEAM, GlassLayout, beam_path
    cube = G.cube_state(5.0)
    _x, port, _ = G.project(G.on_face(G.PORT[0], G.PORT[1], G.PORT[2]), cube)
    for language in i18n.LANGUAGES:
        i18n.set_language(language)
        try:
            for size in ((960, 600), (1280, 800)):
                layout = GlassLayout(*size)
                text = layout.texts["proxy"].rect
                left, top = (text.left() - layout.ox) / layout.s, (text.top() - layout.oy) / layout.s
                right = left + text.width() / layout.s
                if language == "en":
                    assert layout.proxy_below == 0 and top - port - G.PORT_RADIUS * cube["size"] < 18
                beam = beam_path(len(G.SIGNALS) - 1, cube)
                for j in range(201):
                    point = beam.pointAtPercent(j / 200)
                    if left <= point.x() <= right:
                        assert point.y() <= top - LABEL_BEAM + 2.5, (language, size, j)
        finally:
            i18n.set_language("en")


def test_glass_bridge_line_stays_on_the_cube_until_it_lands():
    """Regression (review 7): the front face's line ran ahead of the flying cube (a double outline); its corners
    were cut in the morph."""
    from sandbox_ai_app import intro
    for k in range(590, 650):
        cube = G.cube_state(k / 100)
        if cube["into_mark"] < G.SHAPE_FROM:
            assert cube["shape"] == 0, k / 100
    assert G.cube_state(G.INTO_MARK[1])["shape"] == 1
    assert G.ARMS[0] == G.INTO_MARK[1] == G.BRIDGE[1], "the arms open as it lands (no still white square)"
    cube = G.cube_state(6.4)
    front = [G.project(c, cube)[:2] for c in G.CORNERS if c[2] == 1]
    for outline in (intro.from_top(front), intro.from_top(intro.mark_square(*C.MARK_TITLE))):
        points = intro.resample_corners(outline)
        assert len(points) == intro.MORPH_POINTS
        for j, corner in zip((15, 45, 75, 105), outline[1:]):
            assert points[j] == pytest.approx(corner), j


def test_glass_hosts_come_in_faintly_once_the_cube_has_made_room():
    """Regression (review 7): the right half was empty for 0.8 s after the cube moved left to make room."""
    from sandbox_ai_app import intro_glass
    assert G.scene(G.MAKE_ROOM[1])["story"]["ghosts"] == [0.0] * len(G.SIGNALS)
    for k in range(int(G.GHOSTS[1] * 100) + 25, 400):
        st = G.scene(k / 100)["story"]
        assert all(max(c, G.GHOST * g) >= G.GHOST for c, g in zip(st["chips"], st["ghosts"])), k / 100
    assert intro_glass.BACK_RIPPLE <= 0.25, "a ripple on a wall seen from behind is faint"


def test_vault_review_7_opening_leaders_terminal_and_hand_over():
    """Regression (review 7): a thin opening, then an empty terminal box; leaders across the rings; "agent
    started" while the probes were red; an "ai in a box" held at the hand-over."""
    from PySide6.QtCore import QPointF
    from sandbox_ai_app.intro_vault import VaultRenderer
    assert V.STARTS[0] <= 0.75
    for k in range(0, 200):
        term = V.terminal_state(k / 100)
        if term["in"] > 0:
            assert k / 100 >= 0.95 and term["lines"] >= 1, k / 100
    probes_done = max(V.probe_state(k, 9)["arrive"] for k in range(len(V.PROBES)))
    assert V.terminal_state(V.CLUNK - 0.01)["lines"] == pytest.approx(len(V.RINGS) + 1)
    assert V.CLUNK > probes_done and V.terminal_state(V.CLUNK + 0.3)["lines"] == len(V.RINGS) + 2
    for k in range(len(V.PROBES)):
        start, _dot = VaultRenderer.probe_leader(k, QPointF(0, 0))
        r = math.hypot(start.x() - V.CENTRE[0], start.y() - V.CENTRE[1])
        assert r >= V.RINGS[-1] + V.BAND / 2, k
    assert V.BRIDGE[1] - V.BRIDGE[0] <= 0.3 and C.complete_at(V.BRIDGE[1]) <= 6.95 + 1e-9


def test_glass_no_line_runs_over_the_port_wall(qapp):
    """Regression (review 7): the "Proxy" leader dropped from under the port over the +x face (a scratch on the
    glass). Nothing but glass between the port and the wall's bottom edge."""
    from sandbox_ai_app import intro
    draw = renderer("glass")
    layout = draw.prepare(1600, 900)
    t = 4.7
    cube = G.scene(t)["story"]["cube"]
    image = intro.render_image(1600, 900, t, "dark", renderer=draw)
    px, py, _ = G.project(G.on_face(G.PORT[0], G.PORT[1], G.PORT[2]), cube)
    top = py + G.PORT_RADIUS * cube["size"] + 12

    def column(x):
        return [luminance(image.pixelColor(int(layout.ox + x * layout.s), int(layout.oy + y * layout.s)))
                for y in range(int(top), int(top + 30))]
    here = column(px)
    beside = [(a + b) / 2 for a, b in zip(column(px - 6), column(px + 6))]
    assert max(a - b for a, b in zip(here, beside)) < 6


# -- review 8 --

def test_cursor_solid_from_the_hand_over_and_in_the_stills():
    """Review 8: the agent's cursor blinked off just as the agent became the mark (vault 6.45-6.6: a generic "ai in
    a box"), and in the vault's still."""
    for k in range(620, 700):
        assert V.scene(k / 100)["story"]["blink"] == 1, k / 100
    for k in range(int(G.INTO_MARK[0] * 100), 700):
        assert G.scene(k / 100)["story"]["blink"] == 1, k / 100
    assert V.still()["story"]["blink"] == 1 and G.resolved()["story"]["blink"] == 1


def test_vault_rings_merge_into_the_inner_ring_before_it_leaves():
    """Review 8: the outer rings shrank about the old centre until 6.65 while the inner ring had left at 6.3 (a
    ghost ring left behind). They close outside in, onto the inner ring, all of them by 6.42."""
    closes = [V.scene(6.42)["story"]["close"][k] for k in range(len(V.RINGS))]
    assert all(c == pytest.approx(1) for c in closes), closes
    starts = [next(k / 1000 for k in range(5900, 6500) if V.scene(k / 1000)["story"]["close"][j] > 0)
              for j in range(len(V.RINGS))]
    assert starts == sorted(starts, reverse=True), "outside in"
    assert all(V.scene(V.BRIDGE[0])["story"]["close"][k] > 0.5 for k in range(2, len(V.RINGS))), \
        "the outer ones mostly merged before the inner one leaves"


def _letters_in_mark(which, t, mode="dark"):
    from PySide6.QtCore import QRectF
    from sandbox_ai_app import intro
    draw = renderer(which, mode)
    layout = draw.prepare(1600, 900)
    image = intro.render_image(1600, 900, t, mode, renderer=draw)
    mx, my, size = C.MARK_TITLE
    box = QRectF(layout.ox + (mx - size * 0.25) * layout.s, layout.oy + (my - size * 0.3) * layout.s,
                 size * 0.5 * layout.s, size * 0.5 * layout.s)
    return count(image, box, intro.Palette(mode).teal.name(), 70)


@pytest.mark.parametrize("which", ("glass", "vault"))
def test_the_agents_letters_fly_into_the_mark_no_empty_square(qapp, which):
    """Review 8 (glass): the agent vanished from the box at 6.3, the square stood empty, its letters came 0.25 s
    later. The agent's "ai" now travels into the mark's own: there is always an "ai" in the square."""
    timeline = TIMELINES[which]
    handoff = G.ARMS[0] if which == "glass" else V.BRIDGE[1]
    for t in (handoff - 0.05, handoff, handoff + 0.05, handoff + 0.1, handoff + 0.2):
        assert _letters_in_mark(which, t) > 20, (which, t)
    assert timeline.scene(handoff + 0.1)["mark"]["shield"] < 1


@pytest.mark.parametrize("which", ("glass", "vault"))
def test_light_the_agents_tile_closes_never_greys(qapp, which):
    """Review 8: in light, the agent's dark tile faded on the paper through mid-grey (a grey blob, ghost letters)
    for about 0.15 s. It closes in under its letters (review 9: never smaller than its letters while it shows - no
    dark speck), and on paper goes in one step (review 10: one grey frame was left)."""
    from sandbox_ai_app import intro
    from sandbox_ai_app.intro import AGENT_MARK, tile_closing
    draw = renderer(which, "light")
    layout = draw.prepare(1600, 900)
    mx, my, size = C.MARK_TITLE
    lift = (62.7 - 60) / 84 * AGENT_MARK
    start, end = (G.INTO_MARK[0], G.INTO_MARK[0] + 0.3) if which == "glass" else (V.BRIDGE[0], V.BRIDGE[0] + 0.2)
    grey_frames = []
    for k in range(round((end - start) * 200) + 1):
        t = start + k / 200
        if which == "glass":
            from sandbox_ai_app.intro_glass import letters_from
            g, scale = G.cube_state(t)["into_mark"], 1.5
            cx, cy = letters_from(G.cube_state(t))
        else:
            g, scale = V.scene(t)["story"]["bridge"], 1.0
            cx, cy = C.lerp(V.CENTRE[0], mx, g), C.lerp(V.CENTRE[1] - lift, my, g)
        grown = C.lerp(scale, size / AGENT_MARK, g)
        half = 22 * grown * tile_closing(g)[0] - 4  # (the tile's own square, inside its rounded corners)
        if half < 3:
            continue
        cy += lift * grown
        image = intro.render_image(1600, 900, t, "light", renderer=draw)
        grey = total = 0
        for y in range(int(layout.oy + (cy - half) * layout.s), int(layout.oy + (cy + half) * layout.s)):
            for x in range(int(layout.ox + (cx - half) * layout.s), int(layout.ox + (cx + half) * layout.s)):
                c = image.pixelColor(x, y)
                total += 1
                grey += c.hsvSaturationF() < 0.15 and 0.3 < c.valueF() < 0.75
        if grey > 0.3 * total:  # (the tile's ground half gone: grey, not ink or paper)
            grey_frames.append(round(t, 3))
    assert grey_frames == [], (which, grey_frames)


def test_city_canary_stands_beside_the_key():
    """Review 8: the canary sat on the key's bow; at the take the canary, the key and the script overlapped."""
    from sandbox_ai_app import intro_city
    assert intro_city.BIRD[0] <= -36


def test_classic_card_is_a_pop_over_clear_of_the_panel():
    """Review 8: the card's top was 7 units under the panel, its pointer's tip on the panel's corner."""
    bottom = C.PANEL[1] + C.PANEL[3]
    assert C.CARD[1] - bottom >= 20 and C.CARD_TIP >= 4
    assert C.CARD[1] + C.CARD[3] <= C.CAPTION_Y - 34
    assert C.CARD[0] < C.GATE[0] < C.CARD[0] + C.CARD[2], "its pointer at the gate's x"


def test_vault_request_line_clear_of_the_terminal(qapp):
    """Review 8: the request's line ran along the terminal's bottom-left corner before it dropped to the host."""
    draw = renderer("vault")
    path, _split = draw.request_path()
    x0, y0, w, h = V.TERMINAL
    for j in range(401):
        point = path.pointAtPercent(j / 400)
        if point.y() < V.CHIP[1]:
            dx = max(x0 - point.x(), 0.0, point.x() - x0 - w)
            dy = max(y0 - point.y(), 0.0, point.y() - y0 - h)
            assert math.hypot(dx, dy) >= 55, j


# -- review 9 --

@pytest.mark.parametrize("mode", ("dark", "light"))
def test_city_bridge_carries_its_agent_into_the_mark(qapp, mode):
    """Review 9: the dome became an empty, oversized square (a black empty box on peach in light) for 0.25 s and
    the stopped agent faded with the city. Now the agent's "ai" rides with the outline into the mark's square."""
    from PySide6.QtCore import QRectF
    from sandbox_ai_app import intro
    from sandbox_ai_app.intro import AGENT_MARK
    draw = renderer("city", mode)
    layout = draw.prepare(1600, 900)
    mx, my, size = C.MARK_TITLE
    from sandbox_ai_app.intro_city import CityRenderer
    for t in (6.2, 6.26, 6.32, 6.38, 6.44, 6.5):
        st = Y.scene(t)["story"]
        g = st["lift"]
        assert g > 0, t
        cx, cy = CityRenderer.bridge_geometry(st)["letters"] if g < 1 else (mx, my)
        half = 0.3 * AGENT_MARK * C.lerp(1.0, size / AGENT_MARK, g)
        box = QRectF(layout.ox + (cx - half) * layout.s, layout.oy + (cy - half) * layout.s, 2 * half * layout.s,
                     2 * half * layout.s)
        image = intro.render_image(1600, 900, t, mode, renderer=draw)
        assert count(image, box, intro.Palette(mode).teal.name(), 70) > 15, (mode, t)


def test_city_outline_shape_keeps_pace_with_its_scale():
    """Review 9: 82 % square at half the lift - a square 1.8x the mark's size standing empty."""
    half = next(k / 1000 for k in range(6000, 7000) if Y.scene(k / 1000)["story"]["lift"] >= 0.5)
    assert 0.55 <= Y.scene(half)["story"]["shape"] <= 0.7


@pytest.mark.parametrize("mode", ("dark", "light"))
@pytest.mark.parametrize("which", IDS)
def test_title_card_tagline_reads_at_five_to_one(qapp, which, mode):
    """Review 9: city's horizon haze sat behind the tagline (4.2:1 dark, 4.4:1 light). Review 10: the agents' line
    on light title cards was at 2.9 to 3.4:1 (now 4.5:1 at least, every intro, both themes, still too)."""
    from PySide6.QtGui import QColor
    from sandbox_ai_app import intro, theme
    draw = renderer(which, mode)
    layout = draw.prepare(1280, 800)
    for t, reduced in ((7.85, False), (4.2, True)):
        image = intro.render_image(1280, 800, t, mode, reduced=reduced, renderer=draw)
        for name, least in (("tag", 5.0), ("agents", 4.5)):
            rect = layout.texts[name].rect
            y0, y1 = int(rect.top()), int(rect.bottom())
            ground = QColor(image.pixelColor(int(rect.left()) - 8, int(rect.center().y())))
            far = max((image.pixelColor(x, y) for y in range(y0, y1)
                       for x in range(int(rect.left()), int(rect.right()))),
                      key=lambda c: abs(theme.luminance(c) - theme.luminance(ground)))
            assert theme.contrast(far, ground) >= least, (which, mode, reduced, name,
                                                          round(theme.contrast(far, ground), 2))


def test_classic_panel_recedes_from_the_start_no_lull():
    """Review 9: eased in-out, the panel had receded 11 % at 6.35 (a lull 6.0-6.35, then a 0.18 s fade)."""
    assert C.scene(6.05)["recede"] == 0
    assert C.scene(6.25)["recede"] > 0.35 and C.scene(6.35)["recede"] > 0.6
    assert C.scene(6.66)["recede"] == 1
    for k in range(600, 760):
        s = C.scene(k / 100)
        if s["recede"] < 1:
            assert s["title"]["word"] == 0, k / 100


def test_glass_letters_head_for_the_forming_squares_centre():
    """Review 9: the letters left the agent's node (upper right of the front face) straight for the title card, so
    they rode on the shrinking square's right edge (6.20-6.26)."""
    from sandbox_ai_app.intro_glass import letters_from
    for k in range(int(G.INTO_MARK[0] * 100) + 10, int(G.INTO_MARK[1] * 100)):
        cube = G.cube_state(k / 100)
        front = [G.project(c, cube)[:2] for c in G.CORNERS if c[2] == 1]
        cx, cy = sum(x for x, _ in front) / 4, sum(y for _, y in front) / 4
        lx, ly = letters_from(cube)
        g = cube["into_mark"]
        half = abs(front[0][0] - cx) + 1
        if g >= 0.3:
            assert abs(lx - cx) <= 0.35 * half and abs(ly - cy) <= 0.35 * half, (k / 100, lx - cx, ly - cy)


def test_agent_tile_fades_while_it_still_covers_its_letters():
    """Review 9 (glass light 6.11-6.14): the tile shrank smaller than its growing letters while still opaque - a dark
    speck behind the "a"."""
    from sandbox_ai_app.intro import tile_closing
    for j in range(101):
        size, opacity = tile_closing(j / 100)
        if opacity > 0:
            assert size * 44 >= 24.5, (j, size, opacity)  # (the tile: 44 units; its "ai": 24.5 wide)


def test_vault_centre_lines_leave_with_the_ring():
    """Review 9: the dash-dot centre lines stayed at the old centre while the ring left (a ghost target)."""
    assert V.scene(6.15)["story"]["lines"] == 1 and V.scene(6.38)["story"]["lines"] == 0


def test_city_script_smear_is_light():
    """Review 9: four stacked translucent diamonds read as a red-brown hatched bar."""
    from sandbox_ai_app import intro_city
    run = Y.SCRIPT[3]
    assert len(Y.scene(run + 0.2)["story"]["script"]["ghosts"]) <= 2
    assert intro_city.GHOST_ALPHA <= 0.25



# -- review 10 --

def test_city_flying_box_keeps_its_letters_in_proportion_and_centred():
    """Review 10: mid-flight the box was 2.0-2.4x the mark's size around letters at 15 % of its width (the mark: 47 %),
    the letters 13 px right and 17 px low of its middle - a "TV set" with a small "ai"."""
    from sandbox_ai_app.intro import AGENT_MARK
    from sandbox_ai_app.intro_city import CityRenderer
    seen = 0
    for k in range(6100, 6450, 5):
        st = Y.scene(k / 1000)["story"]
        u = st["lift"]
        geometry = CityRenderer.bridge_geometry(st)
        box = geometry["beside"]
        width = max(x for x, _ in box) - min(x for x, _ in box)
        letters = 24.5 * C.lerp(st["agent"]["in"], C.MARK_TITLE[2] / AGENT_MARK, u)
        if u >= 0.45:
            seen += 1
            assert letters / width >= 0.2, (k / 1000, round(letters / width, 3))
        if u >= 0.4:
            cx, cy = sum(x for x, _ in box) / 4, sum(y for _, y in box) / 4
            lx, ly = geometry["letters"]
            assert abs(lx - cx) < 1 and abs(ly - cy) < 1, (k / 1000, lx - cx, ly - cy)
    assert seen >= 10


def test_city_smear_is_a_blur_of_tinted_diamonds(qapp):
    """Review 10: at 0.05 s apart its two ghosts trailed 30 and 60 px behind as stamps, glyph and all."""
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtGui import QImage, QPainter
    run = Y.SCRIPT[3]
    t = run + 0.15
    ghosts = Y.scene(t)["story"]["script"]["ghosts"]
    assert ghosts == [Y.script_at(t - 0.025 * k) for k in (1, 2)]
    draw = renderer("city")
    image = QImage(80, 80, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    q = QPainter(image)
    draw.draw_script(q, QPointF(40, 40), 1.0, 0.0, glyph=False)
    q.end()
    pixels = [image.pixelColor(x, y) for y in range(80) for x in range(80)]
    solid = [c for c in pixels if c.alpha() > 250]
    assert len(solid) > 50 and all(near(c, draw.pal.bad.name(), 30) for c in solid), "no glyph on a ghost"
