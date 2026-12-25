"""The four intros' finish, drawn with the real renderer (intro.render_image): each ends on the clean title card,
which only fades (one Skip button, no second, scaled copy of the card or the scene over it); every text is
readable at every window size (a minimum relative to the stage, and in pixels); the stories keep out of the
captions' band; the night city's host names stand clear of the towers; every text the intros show is in German,
Polish and Finnish; the title card's agents line says that there are more than three."""
import pytest

from sandbox_ai_app import i18n, intro_choice as IC, intro_timeline as C

IDS = IC.IDS
TITLE = ("word", "tag", "agents")


def renderer(which, mode="dark"):
    from sandbox_ai_app import intro
    return intro.renderer_class(which)(mode)


# -- the end: the clean title card, fading --

def unpremultiplied(image):
    from PySide6.QtGui import QImage
    return image.convertToFormat(QImage.Format.Format_ARGB32)


@pytest.mark.parametrize("mode", ("dark", "light"))
@pytest.mark.parametrize("which", IDS)
def test_the_last_frames_are_the_clean_title_card_fading_out(qapp, which, mode):
    """Every pixel of a last frame is the title card's (as it stands when the fade begins) at the fade's opacity:
    no scaled copy of the card or of the scene before it, no second Skip button."""
    from sandbox_ai_app import intro
    width, height = 640, 400
    draw = renderer(which, mode)
    timeline = draw.TIMELINE
    card = unpremultiplied(intro.render_image(width, height, C.OUT[0], mode, renderer=draw))
    layout = draw.prepare(width, height)
    pill = layout.skip.adjusted(-3, -3, 3, 3)
    for t in (C.OUT[0] + 0.08, C.OUT[0] + 0.18, C.OUT[0] + 0.24):
        fade = timeline.scene(t)["fade"]
        assert 0.2 < fade < 1, t
        frame = unpremultiplied(intro.render_image(width, height, t, mode, renderer=draw))
        checked = wrong = 0
        for y in range(0, height - 6, 3):  # (the progress line along the bottom grows: left out)
            for x in range(0, width, 3):
                if pill.contains(x, y):
                    continue
                a, b = frame.pixelColor(x, y), card.pixelColor(x, y)
                checked += 1
                if abs(a.alpha() - round(255 * fade)) > 2 or \
                        max(abs(a.red() - b.red()), abs(a.green() - b.green()), abs(a.blue() - b.blue())) > 10:
                    wrong += 1
        assert wrong <= checked * 0.002, (which, mode, t, wrong, checked)
        # one Skip button, where it always is, fading with the rest
        centre = frame.pixelColor(round(layout.skip.center().x()), round(layout.skip.center().y()))
        assert 0 < centre.alpha() <= round(255 * fade) + 2, (which, t)


# -- type: readable at every size, one scale for all four --

READABLE = {  # kind: (stage units, pixels at least)
    "caption": (26, 16), "label": (16, 12), "small": (13, 11), "skip": (14, 13),
}


def kind(name):
    if name.startswith("caption"):
        return "caption"
    if name == "skip":
        return "skip"
    if name in ("esc",) or name.startswith(("num", "call")):
        return "small"
    return "label"


@pytest.mark.parametrize("language", i18n.LANGUAGES)
@pytest.mark.parametrize("size", [(960, 600), (1280, 800), (1920, 1080), (1600, 900)])
@pytest.mark.parametrize("which", IDS)
def test_every_text_is_readable(qapp, which, size, language):
    i18n.set_language(language)
    try:
        layout = renderer(which).LAYOUT(*size)
        for name, text in layout.texts.items():
            if name in TITLE:
                continue
            units, least = READABLE[kind(name)]
            wanted = max(least, units * layout.s) - 0.5
            assert text.font.pixelSize() >= wanted, (which, name, text.text, text.font.pixelSize(), size, language)
    finally:
        i18n.set_language("en")


@pytest.mark.parametrize("which", IDS)
def test_one_type_scale_for_every_intro(qapp, which):
    """The same kind of text has the same size and weight in every intro: captions, the Skip button."""
    classic = renderer("classic").LAYOUT(1280, 800)
    layout = renderer(which).LAYOUT(1280, 800)
    for name in ("caption0", "caption1", "caption2", "skip", "esc", *TITLE):
        a, b = classic.texts[name].font, layout.texts[name].font
        assert (a.weight(), a.pixelSize() if name != "caption0" else 0) == \
            (b.weight(), b.pixelSize() if name != "caption0" else 0), (which, name)
    assert classic.skip.size() == layout.skip.size()


# -- composition --

@pytest.mark.parametrize("size", [(960, 600), (1280, 800), (1920, 1080), (900, 1200)])
@pytest.mark.parametrize("which", IDS)
def test_the_stories_keep_out_of_the_captions_band(qapp, which, size):
    """The captions and the progress dots have their own band at the stage's foot: no text of the story in it."""
    from PySide6.QtCore import QRectF
    layout = renderer(which).LAYOUT(*size)
    band = layout.rect(0, C.CAPTION_Y - 34, C.WIDTH, 34 + 60)
    for name, text in layout.texts.items():
        if name.startswith("caption") or name in TITLE + ("skip", "esc"):
            continue
        assert not band.intersects(text.rect), (which, name, text.text, size)
    assert isinstance(band, QRectF)


def test_the_story_shapes_keep_out_of_the_captions_band():
    from sandbox_ai_app import intro_city_timeline as Y, intro_glass_timeline as G, intro_vault_timeline as V
    top = C.CAPTION_Y - 34
    x, y, w, h = C.CARD
    assert y + h <= top, "the classic approval card"
    assert C.PANEL[1] + C.PANEL[3] <= top
    _cx, _cw, ch = G.CHIP
    assert max(G.CHIP_Y) + ch / 2 <= top
    assert Y.HORIZON <= top
    vx, vy, vw, vh = V.CHIP
    assert vy + vh + 40 <= top, "the vault's host and the line under it"
    assert V.CENTRE[1] + V.RINGS[-1] + V.BAND / 2 <= top


def test_each_scene_is_centred_on_the_stage():
    """The parts of each scene, taken together, sit in the stage's middle (within 5 % of its width)."""
    from sandbox_ai_app import intro_glass_timeline as G, intro_vault_timeline as V
    middle = C.WIDTH / 2
    left, right = C.PANEL[0], C.CHIP[0] + C.CHIP[1]
    assert abs((left + right) / 2 - middle) <= 0.05 * C.WIDTH, "classic"
    reach = G.SIZE * 1.45  # the turned cube's projected half width, about
    left, right = G.CENTRE[0] - reach, G.CHIP[0] + G.CHIP[1]
    assert abs((left + right) / 2 - middle) <= 0.05 * C.WIDTH, "glass"
    left = V.CENTRE[0] - V.RINGS[-1] - V.BAND / 2
    right = max(V.TERMINAL[0] + V.TERMINAL[2], V.CHIP[0] + V.CHIP[2])
    assert abs((left + right) / 2 - middle) <= 0.05 * C.WIDTH, "vault"


def test_glass_the_cube_starts_in_the_middle_and_makes_room_for_the_hosts():
    from sandbox_ai_app import intro_glass_timeline as G
    assert G.cube_state(0.5)["cx"] == C.WIDTH / 2, "alone, it stands in the middle"
    assert G.cube_state(4.6)["cx"] == G.CENTRE[0], "then it moves aside for the hosts"
    first_chip = min(G.CHIP[0] for _ in G.SIGNALS)
    moved = 3.75  # the first host appears
    assert G.cube_state(moved)["cx"] == G.CENTRE[0] and first_chip > G.CENTRE[0]


def test_city_the_host_names_stand_clear_of_the_towers(qapp):
    from PySide6.QtCore import QRectF
    from sandbox_ai_app import intro_city_timeline as Y
    from sandbox_ai_app.intro_city import CityLayout
    for language in i18n.LANGUAGES:
        i18n.set_language(language)
        try:
            layout = CityLayout(1280, 800)
            pills = [layout.host_pill(k) for k in range(len(Y.HOSTS))]
        finally:
            i18n.set_language("en")
        towers = []
        for k, (x, w, h, host) in enumerate(Y.TOWERS):
            antenna = 30 if host >= 0 or k % 3 == 0 else 0  # (its antenna and the light on it)
            towers.append(QRectF(x - w / 2, Y.HORIZON - h - antenna, w, h + antenna))
        stage = QRectF(24, 0, Y.WIDTH - 48, Y.HORIZON)
        for k, pill in enumerate(pills):
            assert stage.contains(pill), (k, pill)
            for j, tower in enumerate(towers):
                assert not pill.adjusted(0, 0, 0, 8).intersects(tower), (language, k, j)
            for other in pills[k + 1:]:
                assert not pill.intersects(other), (language, k)


# -- words: true, and in every language --

def test_the_agents_line_does_not_say_there_are_only_three(qapp):
    from sandbox_ai_app import intro
    line = intro.agents_line()
    assert line.startswith("Claude Code") and "Codex" in line and "OpenCode" in line and "more" in line
    i18n.set_language("de")
    try:
        assert "mehr" in intro.agents_line()
    finally:
        i18n.set_language("en")


def test_the_city_says_what_a_leaked_decoy_key_does(qapp):
    """By default a decoy key's token leaving the sandbox is refused and the run is stopped (sandbox/canary.py)."""
    from sandbox_ai_app import intro_city
    text = " ".join(intro_city.captions())
    assert "sings" not in text and "decoy key never leaves" in text
    layout = intro_city.CityLayout(1280, 800)
    assert layout.texts["paused"].text == "Run stopped"


def intro_keys():
    """Every tr() key the four intros show (texts laid out, captions) and the words around them."""
    from sandbox_ai_app import intro
    keys = {"Press Esc to skip", "Watch the intro again", IC.ROTATE_TITLE, *IC.TITLES.values(), "Intro animation"}
    for which in IDS:
        layout = renderer(which).LAYOUT(1280, 800)
        keys.update(text.text for text in layout.texts.values() if text.text in i18n.TEXTS)
    keys.add(intro.agents_line())
    return keys


def test_every_intro_text_is_in_german_polish_and_finnish(qapp):
    keys = intro_keys()
    assert len(keys) > 35
    for key in sorted(keys):
        assert key in i18n.TEXTS and i18n.TEXTS[key]["de"].strip(), key
        for language in ("pl", "fi"):
            assert i18n.table(language).get(key, "").strip(), (language, key)


@pytest.mark.parametrize("language", ("de", "pl", "fi"))
def test_the_intros_are_shown_in_the_apps_language(qapp, language):
    from sandbox_ai_app import intro, intro_city, intro_glass, intro_vault
    english = [m.captions() for m in (intro, intro_glass, intro_city, intro_vault)] + [intro.tagline(),
                                                                                        intro.agents_line()]
    i18n.set_language(language)
    try:
        shown = [m.captions() for m in (intro, intro_glass, intro_city, intro_vault)] + [intro.tagline(),
                                                                                       intro.agents_line()]
        layout = renderer("vault").LAYOUT(1280, 800)
        assert layout.texts["caption0"].text == shown[3][0]
    finally:
        i18n.set_language("en")
    for a, b in zip(english, shown):
        if isinstance(a, tuple):
            assert all(x != y for x, y in zip(a, b)), (language, a)
        else:
            assert a != b, (language, a)


# -- the brand: the bracketed "[ai]" mark with its gold cursor, teal "-ai" --

BRAND = {"light": ("#1b1f24", "#1f7a72", "#c8902e"), "dark": ("#e8e6e1", "#3fb8ac", "#e0a93e")}


def near(colour, hex_colour, tolerance=26):
    from PySide6.QtGui import QColor
    want = QColor(hex_colour)
    return max(abs(colour.red() - want.red()), abs(colour.green() - want.green()),
               abs(colour.blue() - want.blue())) <= tolerance


def count(image, rect, hex_colour):
    found = 0
    for y in range(int(rect.top()), int(rect.bottom())):
        for x in range(int(rect.left()), int(rect.right())):
            if near(image.pixelColor(x, y), hex_colour):
                found += 1
    return found


@pytest.mark.parametrize("mode", ("light", "dark"))
@pytest.mark.parametrize("which", IDS)
def test_the_title_card_shows_the_bracketed_ai_mark(qapp, which, mode):
    """The mark is the "[ai]" one: ink brackets, a teal "ai", a gold cursor (the variant for the theme's
    brightness); "-ai" of the word mark is teal too. The old blue shield is gone."""
    from sandbox_ai_app import intro
    ink, teal, gold = BRAND[mode]
    draw = renderer(which, mode)
    image = unpremultiplied(intro.render_image(960, 600, 8.1, mode, renderer=draw))
    layout = draw.prepare(960, 600)
    x, y, size = C.MARK_TITLE
    mark = layout.centred(x, y, size * 1.2, size * 1.2)
    area = mark.width() * mark.height()
    assert count(image, mark, teal) > area * 0.03, "the teal ai"
    assert count(image, mark, gold) > area * 0.008, "the gold cursor"
    assert count(image, mark, ink) > area * 0.05, "the brackets"
    word = layout.texts["word"].rect
    tail = word.adjusted(word.width() * 0.8, 0, 0, 0)
    assert count(image, tail, teal) > tail.width() * tail.height() * 0.05, "-ai in teal"
    assert count(image, word.adjusted(0, 0, -word.width() * 0.3, 0), teal) == 0, "sandbox in ink"
    # the reduced-motion card is the same
    still = unpremultiplied(intro.render_image(960, 600, 4.5, mode, reduced=True, renderer=draw))
    assert count(still, mark, gold) > area * 0.008


def test_the_brand_colours_follow_the_theme(qapp):
    from sandbox_ai_app import intro, theme
    light, dark = intro.Palette("light"), intro.Palette("dark")
    assert (light.ink.name(), light.teal.name(), light.gold.name()) == BRAND["light"]
    assert (dark.ink.name(), dark.teal.name(), dark.gold.name()) == BRAND["dark"]
    for name in theme.THEMES_DATA:  # any theme of the app: the brand still reads on its ground
        pal = intro.Palette(name)
        assert theme.contrast(pal.ink, pal.bg) >= 4.5 and theme.contrast(pal.teal, pal.bg) >= 3, name
