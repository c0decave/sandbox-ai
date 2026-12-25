"""The intro animation's story, as numbers over time (no Qt; intro.py draws it).

1. mark      the sandbox-ai mark ("[ai]": two brackets, the letters, a cursor) draws itself - a short opening;
2. open      it opens up into the sandbox: a panel with the mark in its header;
3. work      an agent (an abstract glyph) works inside it, code flowing in its editor;
4. requests  its requests leave through the proxy gate: two allowed ones pass in green, a tracker is stopped
             with a lock, a new host asks and passes once the approval is given;
5. title     the scene recedes: the mark, "sandbox-ai", the tagline and the three agents' names;
6. out       everything fades and the app is there.

Everything lives on a stage of WIDTH x HEIGHT units (intro.py scales it into the window); scene(t) says what
is where at second t, scene(t, reduced=True) is the short static title card for reduced motion. Values are
0..1 progressions, already eased, unless said otherwise.
"""
from __future__ import annotations

import math

WIDTH, HEIGHT = 1600.0, 900.0
# (name, start, end) in seconds; one after the other, without gaps
PHASES = (("mark", 0.0, 1.15), ("open", 1.15, 2.0), ("work", 2.0, 3.3), ("requests", 3.3, 6.6),
          ("title", 6.6, 8.6), ("out", 8.6, 9.0))
DURATION = PHASES[-1][2]
# Reduced motion: nothing moves. The story's still with one caption saying what it shows, a short dip through the
# ground (the story out, then the title card in: never both), the title card (STILL: fade in, the story until, the
# title card whole from, the fade out from, the end).
STILL = (0.2, 3.0, 3.5, 5.3, 5.6)  # (the dip 0.25 s each way: a calm dip, not a blink - review 7)
STATIC_DURATION = STILL[-1]
STATIC_FADE = 0.3

# The stage's geometry (x, y, width, height or centres), in stage units.
PANEL = (200.0, 190.0, 660.0, 430.0)  # the sandbox
HEADER = 64.0  # its header band
MARK_BIG = (800.0, 400.0, 196.0)  # centre x, y and size of the mark while it draws itself
MARK_HEADER = (PANEL[0] + 44.0, PANEL[1] + HEADER / 2, 30.0)  # ... in the panel's header
MARK_TITLE = (800.0, 292.0, 120.0)  # ... above the title
AGENT = (322.0, 430.0, 50.0)  # centre and radius of the agent's glyph
CODE = (452.0, 282.0, 380.0, 124.0)  # the agent's editor, above the way out
ALLOW = (452.0, 440.0, 380.0, 162.0)  # the allow-list, below it (the approved host joins it)
GATE = (PANEL[0] + PANEL[2], 430.0)  # the proxy gate, on the panel's right edge
GATE_SIZE = (34.0, 150.0)
CHIP = (1060.0, 360.0, 44.0)  # x, width, height of a destination (every intro's chip: 44 high, radius 12)
CHIP_RADIUS, CHIP_DISC = 12.0, 12.0  # its corners, the radius of its status disc
CHIP_Y = (262.0, 370.0, 478.0, 586.0)  # their centres
CARD = (670.0, 644.0, 380.0, 104.0)  # the approval question, below the gate (clear of the captions' band; review 8:
# 16 lower, a pop-over with room under the panel, not stuck to it)
CARD_TIP = 6.0  # its pointer's tip, below the panel's bottom edge (at the gate's x)
CAPTION_Y = 796.0  # the centre of the beat's caption (a band of two lines)
TITLE_Y = (440.0, 566.0, 664.0)  # centres of the word mark, the tagline and the agents' names

# The requests: (host, what the proxy does, when it leaves the agent). "ask" waits for the approval.
REQUESTS = (("api.anthropic.com", "allow", 3.35), ("pypi.org", "allow", 3.55),
            ("tracker.example.net", "block", 3.95), ("github.com", "ask", 4.35))  # (the blocked one gone from the
# gate before the next one reaches it: review 7, two pills side by side there read as a collision)
LEG = (0.45, 0.4)  # seconds from the agent to the gate, from the gate to the destination
ASK = (0.1, 0.45, 0.1)  # after the arrival at the gate: the card appears, Allow is pressed, the packet goes on
# The captions: (index, from, to); intro.py has their texts.
CAPTIONS = ((0, 1.45, 2.85), (1, 2.85, 4.5), (2, 4.5, 6.3))  # (each after its picture; gone before the flight)
# when what each caption names happens (it is there, whole, just before): the agent in its opening sandbox, the first
# request at the gate, the approval card
CAPTION_CUES = (1.8, 3.8, 5.2)
CAPTION_IN = 0.25  # a caption's fade in
CODE_START, CODE_RATE = 1.8, 3.0  # code lines per second (calmer from CALM on: CALM_RATE)
CALM, CALM_RATE = 3.3, 2.0
PULSE = 0.25  # a typed line's pulse from the agent to the editor
CODE_VISIBLE = 5  # lines the editor shows


# -- easing --

def clamp(value, low=0.0, high=1.0):
    return max(low, min(high, value))


def lerp(a, b, f):
    return a + (b - a) * f


def ease_out_cubic(f):
    f = clamp(f)
    return 1 - (1 - f) ** 3


def ease_in_out_cubic(f):
    f = clamp(f)
    return 4 * f ** 3 if f < 0.5 else 1 - (-2 * f + 2) ** 3 / 2


def cubic_bezier(x1, y1, x2, y2):
    """The CSS easing cubic-bezier(X1, Y1, X2, Y2): f(0..1)."""
    def at(a, b, u):
        return 3 * a * (1 - u) ** 2 * u + 3 * b * (1 - u) * u ** 2 + u ** 3

    def ease(f):
        f = clamp(f)
        low, high = 0.0, 1.0
        for _ in range(40):  # the u at which x is F
            u = (low + high) / 2
            if at(x1, x2, u) < f:
                low = u
            else:
                high = u
        return at(y1, y2, (low + high) / 2)
    return ease


ease_open = cubic_bezier(0.65, 0, 0.35, 1)


def ease_in_out_expo(f):
    f = clamp(f)
    if f in (0.0, 1.0):
        return f
    return 2 ** (20 * f - 10) / 2 if f < 0.5 else (2 - 2 ** (-20 * f + 10)) / 2


def spring(f, damping=None, frequency=None):
    """0 to 1 with a soft overshoot that settles, exactly 1 at the end. By default a "back out" curve: about 5 %
    past, over the whole window (calm, not a pop in its first tenth and a wobble after: review 6); with DAMPING and
    FREQUENCY a damped spring (the approval cards' livelier one)."""
    f = clamp(f)
    if f >= 1 or f <= 0:
        return float(f >= 1)
    if damping is None:
        y, s = f - 1, BACK
        return 1 + (s + 1) * y ** 3 + s * y ** 2
    return 1 - math.exp(-damping * f) * math.cos(2 * math.pi * frequency * f) * (1 - f)


BACK = 1.2  # the default spring's overshoot (1.2: about 5 %)


def window(t, start, end):
    """0..1: how far T is between START and END (not eased)."""
    return clamp((t - start) / (end - start)) if end > start else float(t >= start)


def progress(t, phase):
    """0..1: how far phase PHASE is at T (0 before it, 1 after it)."""
    for name, start, end in PHASES:
        if name == phase:
            return window(t, start, end)
    raise KeyError(phase)


def phase_at(t):
    for name, _start, end in PHASES:
        if t < end:
            return name
    return "done"


# -- the parts --

PAN = WIDTH / 2 - (PANEL[0] + PANEL[2] / 2)  # the sandbox starts in the middle, moves left for the gate


def pan(t):
    """How far (stage units) the sandbox and everything around it is right of its place at T."""
    return PAN * (1 - ease_in_out_cubic(window(t, 2.75, 3.35)))  # (settled before the first request leaves)


def opening(t):
    """The mark opening up into the sandbox: the panel grows out of it while it moves into the header."""
    return ease_open(window(t, 1.15, 1.85))


def panel_contents(opened):
    """How much of the panel's contents (its rows, the editor, the allow-list) shows when it is OPENED (0..1) of the
    way: coming in as it opens, from halfway on (review 6: not an empty box first, then everything at once)."""
    return clamp((opened - 0.55) / 0.35)


HEADER_IN = (1.85, 2.1)  # (opening() is 1 from 1.85)


def header_label(t):
    """The header's "Sandbox" at T: (shown 0..1, come in 0..1). It comes in (sliding from the left) once the sandbox
    is open and the mark is at its header size (review 7: not under the still oversized mark), and is gone before
    the mark lifts out of the header."""
    come = ease_out_cubic(window(t, *HEADER_IN))
    return come * (1 - ease_out_cubic(window(t, 5.95, 6.2))), come


def mark_state(t):
    """The mark ("[ai]"): its brackets drawn ("square"), the letters risen into them ("shield"), the cursor typed
    under them ("tick"), complete ("fill"); its glow, the ring going out, the glint on the cursor, where it is."""
    to_header = opening(t)
    flight = window(t, *FLIGHT)
    to_title = ease_in_out_cubic(flight)
    header = (MARK_HEADER[0] + pan(t), MARK_HEADER[1], MARK_HEADER[2])
    x, y, size = (lerp(a, b, to_header) for a, b in zip(MARK_BIG, header))
    if to_title > 0:  # it lifts out of the header (up first), its size easing out
        x, y = lerp(x, MARK_TITLE[0], to_title), lerp(y, MARK_TITLE[1], to_title)
        y -= 30 * math.sin(math.pi * flight) * (1 - flight)  # (a small lift: never above the panel's edge)
        size = lerp(size, MARK_TITLE[2], ease_in_out_cubic(flight))
    return {"square": ease_in_out_cubic(window(t, 0.1, 0.6)), "shield": ease_out_cubic(window(t, 0.42, 0.85)),
            "tick": ease_out_cubic(window(t, 0.72, 0.98)), "fill": ease_out_cubic(window(t, 0.8, 1.1)),
            "glow": math.sin(math.pi * window(t, 0.6, 1.6)) if t < 1.6 else 0.0,
            "ring": window(t, 0.95, 1.6),  # a ring going out once the cursor is there
            "sweep": window(t, 7.35, 8.1),  # a light sweeping over it on the title card
            "x": x, "y": y, "size": size, "header": to_header * (1 - to_title)}


def code_lines(t):
    """How many lines the agent has typed by T (a float: the fraction is the line being typed)."""
    return max(0.0, (min(t, CALM) - CODE_START) * CODE_RATE + max(0.0, t - CALM) * CALM_RATE)


def request_state(index, t):
    """Where request INDEX is: leg 0..1 (agent to gate) then 1..2 (gate to destination); its outcome."""
    host, verdict, leave = REQUESTS[index]
    at_gate = leave + LEG[0]
    u = ease_in_out_cubic(window(t, leave, at_gate))
    state, alpha, shake, wait, drop = "travel", 1.0 if t >= leave else 0.0, 0.0, 0.0, 0.0
    arrive = None
    if t >= at_gate:
        if verdict == "block":
            state = "blocked"
            since = t - at_gate
            shake = math.sin(since * 42) * math.exp(-since * 7) if since < 0.6 else 0.0
            alpha = 1 - ease_out_cubic(window(t, at_gate + 0.15, at_gate + 0.4))
            drop = ease_in_out_cubic(window(t, at_gate + 0.1, at_gate + 0.4))  # (it falls out of the lane)
        else:
            go = at_gate if verdict == "allow" else at_gate + sum(ASK)
            if verdict == "ask" and t < go:
                state, wait = "waiting", t - at_gate
            u = 1 + ease_in_out_cubic(window(t, go, go + LEG[1]))
            arrive = go + LEG[1]
            if t >= arrive:
                state = "arrived"
                alpha = 1 - ease_out_cubic(window(t, arrive, arrive + 0.2))
    # the destination's badge: allowed, blocked or approved, once it is known
    decided = at_gate if verdict == "block" else arrive
    badge = ease_out_cubic(window(t, decided, decided + 0.3)) if decided is not None else 0.0
    return {"host": host, "verdict": verdict, "u": u, "state": state, "alpha": alpha, "shake": shake,
            "wait": wait, "badge": badge, "leave": leave, "at_gate": at_gate, "drop": drop}


def gate_flash(t):
    """(kind, strength) of the gate's flashes at T: "ok" when one passes, "bad" for the blocked one, "warn" while
    one waits."""
    flashes = []
    for index, (_, verdict, leave) in enumerate(REQUESTS):
        at_gate = leave + LEG[0]
        if verdict == "ask":
            go = at_gate + sum(ASK)
            if at_gate <= t < go:
                flashes.append(("warn", 0.55 + 0.45 * math.sin((t - at_gate) * 9)))
            at_gate = go
        since = t - at_gate
        if 0 <= since < 0.5:
            flashes.append(("bad" if verdict == "block" else "ok", 1 - ease_out_cubic(since / 0.5)))
    return flashes


def joined(t):
    """0..1: the host just approved appearing as the allow-list's third entry."""
    arrive = request_state(len(REQUESTS) - 1, t + 100)["at_gate"] + sum(ASK) + LEG[1]
    return ease_out_cubic(window(t, arrive, arrive + 0.35))


def approval_state(t):
    index = next(i for i, r in enumerate(REQUESTS) if r[1] == "ask")
    at_gate = REQUESTS[index][2] + LEG[0]
    shown, press, go = at_gate + ASK[0], at_gate + ASK[0] + ASK[1], at_gate + sum(ASK)
    return {"index": index, "in": spring(window(t, shown, shown + 0.5), 6.0, 1.6) if t >= shown else 0.0,
            "press": math.sin(math.pi * window(t, press - 0.18, press + 0.06)),
            "done": ease_out_cubic(window(t, press, press + 0.2)),
            "out": ease_in_out_cubic(window(t, go + 0.25, go + 0.6))}


def caption_state(t, captions=None):
    """The caption shown at T (of CAPTIONS, default: this intro's): (index, alpha, rise) with rise 0..1 (1: still
    below its place) or None."""
    for index, start, end in CAPTIONS if captions is None else captions:
        if start <= t < end:
            fade_in = ease_out_cubic(window(t, start, start + CAPTION_IN))
            fade_out = 1 - ease_in_out_cubic(window(t, end - 0.25, end))
            return {"index": index, "alpha": fade_in * fade_out, "rise": 1 - fade_in}
    return None


def title_state(t, start=None):
    """The title card's word mark, tagline and agents' names coming in from START (default: TITLE_AT), then held,
    whole, until OUT."""
    start = TITLE_AT if start is None else start
    shown = [window(t, start + k * STAGGER, start + k * STAGGER + REVEAL) for k in range(3)]
    return {"word": shown[0], "tag": ease_out_cubic(shown[1]), "agents": ease_out_cubic(shown[2])}


def complete_at(handoff):
    """When the mark is complete (letters, cursor) where it became the closed square at HANDOFF (bridged_mark):
    the word mark comes in from then."""
    return handoff + MARK_ARMS + MARK_FINISH


def typing(t):
    """The agent at work: a pulse running to the editor for each line it starts (0..1 each, eased) and its tilt
    towards the editor while one runs (radians)."""
    pulses = []
    if t >= CODE_START:
        line = int(code_lines(t))
        for k in range(max(0, line - 1), line + 1):
            started = CODE_START + k / CODE_RATE
            if started > CALM:
                started = CALM + (k - (CALM - CODE_START) * CODE_RATE) / CALM_RATE
            since = t - started
            if 0 <= since < PULSE:
                pulses.append(ease_out_cubic(since / PULSE))
    tilt = sum(0.12 * math.sin(math.pi * f) for f in pulses)
    return pulses, tilt


def scene(t, reduced=False):
    """Everything at second T (REDUCED: the static title card)."""
    t = max(0.0, t)
    if reduced:
        return static_scene(t)
    out = progress(t, "out")
    recede = ease_out_cubic(window(t, *PANEL_RECEDE))
    pulses, tilt = typing(t)
    return {
        "t": t,
        "phase": phase_at(t),
        "reduced": False,
        "enter": ease_out_cubic(window(t, 0.0, 0.3)),  # the intro's background over the app
        "mark": mark_state(t),
        "pan": pan(t),
        "panel": {"open": opening(t), "alpha": ease_out_cubic(window(t, 1.15, 1.4)), "header": header_label(t)},
        "agent": {"in": spring(window(t, 1.6, 2.3)) if t >= 1.6 else 0.0, "spin": t * 1.1,  # (after its box)
                  "label": ease_out_cubic(window(t, 1.65, 1.95)),
                  "pulse": 0.5 + 0.5 * math.sin(t * 4.2), "pulses": pulses, "tilt": tilt,
                  "blink": blink(t)},
        # the editor and the allow-list: with the panel's last part opening (no empty boxes)
        "code": {"lines": code_lines(t), "alpha": ease_out_cubic(window(t, 1.5, 1.8)),
                 "caret": (t * 2.2) % 1.0 < 0.6},
        "gate": {"in": spring(window(t, 3.2, 3.7)) if t >= 3.2 else 0.0, "flash": gate_flash(t),
                 "pass": gate_pass(t)},
        "routes": ease_in_out_cubic(window(t, 3.15, 3.75)),
        "chips": [ease_out_cubic(window(t, 3.2 + k * 0.08, 3.65 + k * 0.08)) for k in range(len(REQUESTS))],
        "requests": [request_state(i, t) for i in range(len(REQUESTS))],
        "approval": approval_state(t),
        "joined": joined(t),  # the approved host joins the allow-list
        "caption": caption_state(t),
        "recede": recede,  # 1: the scene is gone, the title card stays
        "title": title_state(t),
        "skip": ease_out_cubic(window(t, 0.4, 0.9)) * (1 - out),
        "progress": clamp(t / DURATION),
        "fade": 1 - ease_in_out_cubic(out),  # the whole intro, fading into the app
    }


def still(t, story, mark=None):
    """Reduced motion (nothing moves): STORY (the intro's scene where its story is told, resolved) with its summary
    caption, a short dip through the ground to the title card (whole), and the fade. MARK: the mark's state in the
    story, or None."""
    enter, until, crossed, out, end = STILL
    fade = min(window(t, 0.0, enter), 1 - window(t, out, end))
    middle = (until + crossed) / 2
    gone = ease_in_out_cubic(window(t, until, middle))  # the story out, then the title card in
    cross = ease_in_out_cubic(window(t, middle, crossed))
    s = dict(story)
    title_mark = {"square": 1.0, "shield": 1.0, "tick": 1.0, "fill": 1.0, "glow": 0.0, "ring": 0.0, "sweep": 0.0,
                  "x": MARK_TITLE[0], "y": MARK_TITLE[1], "size": MARK_TITLE[2], "header": 0.0, "alpha": cross}
    s.update({"t": t, "phase": "done" if t >= end else ("title" if gone >= 1 else "story"), "reduced": True,
              "enter": 1.0, "mark": title_mark, "story_mark": mark, "title_alpha": cross,
              "caption": {"index": len(CAPTIONS), "alpha": 1.0, "rise": 0.0},
              "recede": gone, "title": {"word": 1.0, "tag": 1.0, "agents": 1.0},
              "skip": window(t, 0.0, enter),
              "progress": clamp(t / end), "fade": fade})
    return s


def static_scene(t):
    """Reduced motion: the sandbox at work, its requests decided (still), then the title card."""
    story = scene(RESOLVED)
    story["panel"] = dict(story["panel"], header=(1.0, 1.0))  # (its header named: the mark stays in it)
    return still(t, story, story["mark"])


RESOLVED = 6.2  # (the moment the classic story is told: every request decided)


def duration(reduced=False):
    return STATIC_DURATION if reduced else DURATION


# -- the ending the other intros share (intro_choice.py): the same title card, the mark drawing itself there --

TITLE_START, OUT = 6.6, (8.6, 9.0)  # their "title" and "out" phases are this intro's
RECEDE = (6.2, 6.7)  # the other intros' title card coming (shared())
PANEL_RECEDE = (6.1, 6.65)  # classic's panel receding, eased out: going from the start, overlapping the mark's lift
# (review 8: from 6.3 a 0.3 s lull, then an abrupt collapse; review 9: eased in-out, still a lull until 6.35)
FLIGHT = (6.2, 6.85)  # the mark's flight from the sandbox's header to the title card (settled before the word)
# the word mark, the tagline, the agents' names coming in, each over REVEAL, one after the other (STAGGER): from
# TITLE_AT (each intro's own: once its mark is complete and in its place)
TITLE_AT, REVEAL, STAGGER = 6.85, 0.3, 0.1
TITLE_REVEAL = tuple((TITLE_AT + k * STAGGER, TITLE_AT + k * STAGGER + REVEAL) for k in range(3))  # (classic's)


def blink(t):
    """The agent's cursor: on, off (0..1, soft edges), about twice a second."""
    phase = (t * 1.8) % 1.0
    return clamp(min(phase, 0.62 - phase) / 0.08) if phase < 0.62 else 0.0


def gate_pass(t):
    """0..1: the gate's slot lighting while a request goes through it."""
    light = 0.0
    for _, verdict, leave in REQUESTS:
        at_gate = leave + LEG[0]
        if verdict == "ask":
            at_gate += sum(ASK)
        if verdict != "block":
            light = max(light, 1 - ease_out_cubic(abs(t - at_gate) / 0.25))
    return light


MARK_ARMS, MARK_FINISH = 0.2, 0.15  # bridged_mark: its sides opening, then its letters and cursor done


def bridged_mark(t, handoff):
    """The title card's mark where an intro's own shape became its closed square at HANDOFF: drawn whole (no fade),
    the square's sides opening into the brackets ("arm" 1..0), then the letters and the cursor."""
    arms = (handoff, handoff + MARK_ARMS)
    done = arms[1] + MARK_FINISH  # (complete_at: the word mark waits for it)
    return {"square": 1.0 if t >= handoff else 0.0, "alpha": 1.0, "arm": 1 - ease_in_out_cubic(window(t, *arms)),
            "shield": ease_out_cubic(window(t, arms[0] + 0.05, done - 0.05)),
            "tick": ease_out_cubic(window(t, arms[1], done)),
            "fill": ease_out_cubic(window(t, arms[1], done)),
            "glow": math.sin(math.pi * window(t, arms[0], arms[0] + 1.0)) if t < arms[0] + 1.0 else 0.0,
            "ring": 0.0, "sweep": window(t, 7.35, 8.1),
            "x": MARK_TITLE[0], "y": MARK_TITLE[1], "size": MARK_TITLE[2], "header": 0.0}


def drawn_mark(t, start=6.8):
    """The mark drawing itself at the title card's place from START (where this intro moves its mark there)."""
    return {"square": ease_in_out_cubic(window(t, start, start + 0.6)),
            "shield": ease_in_out_cubic(window(t, start + 0.25, start + 0.85)),
            "tick": ease_out_cubic(window(t, start + 0.65, start + 0.95)),
            "fill": ease_out_cubic(window(t, start + 0.8, start + 1.15)),
            "glow": math.sin(math.pi * window(t, start + 0.6, start + 1.6)) if t < start + 1.6 else 0.0,
            "ring": 0.0, "sweep": window(t, 7.35, 8.1),
            "x": MARK_TITLE[0], "y": MARK_TITLE[1], "size": MARK_TITLE[2], "header": 0.0}


def shared(t, phases, captions, total):
    """What every intro's scene has, for the drawing they share (intro.Renderer): the fades, the caption, the
    title card and its mark, the Skip button and the progress line. PHASES and CAPTIONS are the intro's."""
    out = window(t, *OUT)
    phase = "done"
    for name, _start, end in phases:
        if t < end:
            phase = name
            break
    return {"t": t, "phase": phase, "reduced": False, "enter": ease_out_cubic(window(t, 0.0, 0.3)),
            "mark": drawn_mark(t), "caption": caption_state(t, captions),
            "recede": ease_in_out_cubic(window(t, *RECEDE)), "title": title_state(t),
            "skip": ease_out_cubic(window(t, 0.4, 0.9)) * (1 - out), "progress": clamp(t / total),
            "fade": 1 - ease_in_out_cubic(out)}


def shared_static(t, story):
    """Reduced motion, for every intro: STORY (its resolved scene) still, its summary caption, then the title
    card (still())."""
    return still(t, story)
