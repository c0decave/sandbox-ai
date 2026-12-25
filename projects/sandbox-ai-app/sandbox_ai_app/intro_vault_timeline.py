"""The "Vault" intro's story, as numbers over time (no Qt; intro_vault.py draws it).

A blueprint. sandbox-ai's layers assemble around the agent like the rings of a vault, each verified as it locks:

1. plan    construction lines draw themselves, the agent's core appears in the middle: the AI;
2. rings   five rings, drawn by a compass and turned into place, lock one after the other - Seccomp,
           NoNewPrivs, Firejail's namespaces, rootless Podman or Bubblewrap, the firewall and the proxy - while the
           terminal beside them ticks each check off: the sandbox, verified (a run stops when a check fails);
3. probes  each layer stops something: a mount() call, sudo, a read of ~/.ssh, a connection to a tracker;
4. key     the rings turn until their notches line up, an allowed request passes, and at the outer ring the proxy
           adds the key - outside the sandbox; the agent never sees it;
5. title   the plan recedes: the mark, "sandbox-ai", the tagline and the agents' names (as the classic one);
6. out     everything fades and the app is there.

scene(t) says what is where at second t; scene(t, reduced=True) is the still title card.
"""
from __future__ import annotations

import math

from . import intro_timeline as C
from .intro_timeline import ease_in_out_cubic, ease_in_out_expo, ease_out_cubic, lerp, spring, window

WIDTH, HEIGHT = C.WIDTH, C.HEIGHT
PHASES = (("plan", 0.0, 0.75), ("rings", 0.75, 3.2), ("probes", 3.2, 4.3), ("key", 4.3, 6.6),
          ("title", C.TITLE_START, C.OUT[0]), ("out", *C.OUT))
DURATION = PHASES[-1][2]
STATIC_DURATION = C.STATIC_DURATION
CAPTIONS = ((0, 0.9, 2.7), (1, 2.7, 4.5), (2, 4.5, 6.3))  # (5 to 7 words, each 1.8 s; all gone before the hand-over)
CAPTION_CUES = (1.37, 3.49, 5.4)  # the first ring locked, the first probe stopped, the key added
BRIDGE = (6.3, 6.6)  # the innermost ring becomes the mark's square (the others close in first, outside in; review 7:
# no square holding there with the core's "ai" and no cursor - an "AI badge")

ASIDE = (5.95, 6.3)  # the terminal, the host and the request's line leave (sliding right) before the hand-over
CURSOR_SOLID = 6.2  # the core's cursor stops blinking: the hand-over
STILL_AT = ASIDE[0]  # reduced motion's still: everything there and whole (the host's badge too), nothing leaving
CENTRE = (480.0, 420.0)
CORE = 50.0  # the agent's core
RINGS = (96.0, 138.0, 180.0, 222.0, 264.0)  # the rings' middle radii, inside out
BAND = 20.0  # a ring's width
NOTCH = math.radians(15)  # the gap in each ring
STARTS = (0.75, 1.3, 1.75, 2.12, 2.43)  # when each ring starts drawing: faster and faster (review 7: the first
# one while the opening is still thin)
TERMINAL_IN = (0.95, 1.3)  # the terminal comes in, its command already typed (review 7: not an empty box first)
COMPASS, FILL, LOCK = 0.42, 0.3, 0.62  # after its start: the compass has drawn it, it is filled, it locks
REST = tuple(math.radians(a) for a in (330, 250, 60, 140, 210))  # the notches' places at rest
EXIT = math.radians(17.5)  # the way out, towards the host (stage angles: y downwards)
# What each probe tries, the ring that stops it (its index), its direction and when it leaves the core.
PROBES = (("mount()", 0, math.radians(112), 3.3), ("sudo", 1, math.radians(66), 3.5),
          ("~/.ssh", 3, math.radians(236), 3.7), ("tracker.example.net", 4, math.radians(280), 3.9))
ALIGN = (4.3, 0.45, 0.0)  # the notches line up: from, how long, the stagger from ring to ring (none: together)
CLUNK = ALIGN[0] + ALIGN[1]  # ... and lock in line, all at once
SETTLE = 0.25  # a ring's spring as it locks (about 4 degrees past its place), the clunk's (2 degrees)
REQUEST = (4.95, 5.4, 5.75)  # the allowed request: leaves, reaches the outer ring (the key is added), the host
HOST = "api.anthropic.com"
TERMINAL = (840.0, 294.0, 650.0, 252.0)  # x, y, width, height: right of the rings, centred on them (y 420)
LINE = (44.0, 30.0)  # the terminal's lines: the first one's centre below its top, the step
CHIP = (840.0, 584.0, 360.0, 44.0)  # the host: x, y, width, height (under the terminal, aligned with it)


def ring_times(k):
    start = STARTS[k]
    return start, start + COMPASS, start + FILL + COMPASS * 0.5, start + LOCK


def settle(since, degrees):
    """A rotational spring's swing past its place, SINCE seconds after it got there: DEGREES at most, gone after
    SETTLE (radians)."""
    if not 0 <= since < SETTLE:
        return 0.0
    f = since / SETTLE
    return math.radians(degrees) * math.sin(2 * math.pi * f) * (1 - f) ** 2


def angle_of(k, t):
    """Where ring K's notch is at T (radians): turned into its place while it is made, lined up with the way out
    for the allowed request."""
    start, _drawn, _filled, lock = ring_times(k)
    turn = (1 if k % 2 else -1) * math.radians(150)
    rest = REST[k] + turn * (1 - ease_in_out_cubic(window(t, start, lock))) - math.copysign(1, turn) * \
        settle(t - lock, 4.0)
    begin = ALIGN[0] + k * ALIGN[2]
    target = EXIT + 2 * math.pi * round((REST[k] - EXIT) / (2 * math.pi))
    f = window(t, begin, begin + ALIGN[1])
    direction = math.copysign(1, target - REST[k])
    return lerp(rest, target, f ** 3) + direction * settle(t - CLUNK, 2.0)  # (gathering speed to the clunk)


def ring_state(k, t):
    start, drawn, filled, lock = ring_times(k)
    since = t - lock
    begin = ALIGN[0] + k * ALIGN[2]
    return {"still": t >= lock + 0.5 and not begin <= t < CLUNK + SETTLE,  # (it does not move: one pixmap)
            "pulse": window(t, lock, lock + 0.2) if lock <= t < lock + 0.2 else 0.0,  # to its line in the terminal
            "compass": ease_in_out_cubic(window(t, start, drawn)), "fill": ease_out_cubic(window(t, drawn - 0.1,
                                                                                                  filled)),
            "angle": angle_of(k, t), "lock": 1 - ease_out_cubic(since / 0.5) if 0 <= since < 0.5 else 0.0,
            "locked": t >= lock, "label": ease_out_cubic(window(t, lock - 0.1, lock + 0.3)),
            "hit": 0.0}


def probe_state(index, t):
    """Probe INDEX: its distance from the centre, stopped at the inner edge of its ring, a shake and a fade."""
    _what, ring, _angle, leave = PROBES[index]
    stop = RINGS[ring] - BAND / 2 - 8
    arrive = leave + 0.16 + 0.0011 * (stop - CORE)
    r = lerp(CORE + 6, stop, ease_in_out_cubic(window(t, leave, arrive)))
    since = t - arrive
    return {"r": r, "alpha": (1.0 if t >= leave else 0.0) * (1 - ease_in_out_cubic(window(t, arrive + 0.55,
                                                                                             arrive + 0.95))),
            "stopped": t >= arrive, "shake": math.sin(since * 46) * math.exp(-since * 8) if 0 <= since < 0.6 else 0.0,
            "flash": 1 - ease_out_cubic(since / 0.6) if 0 <= since < 0.6 else 0.0,
            "tag": ease_out_cubic(window(t, arrive - 0.05, arrive + 0.25)) * (1 - ease_in_out_cubic(
                window(t, 5.0, 5.3))),
            "arrive": arrive}


def request_state(t):
    """The allowed request: 0..1 from the core to the outer ring (through the notches), 1..2 on to the host; the
    key from the outer ring on; the host's badge."""
    leave, at_ring, at_host = REQUEST
    u = ease_in_out_cubic(window(t, leave, at_ring))
    if t >= at_ring:
        u = 1 + ease_in_out_cubic(window(t, at_ring, at_host))
    return {"u": u, "alpha": (1.0 if t >= leave else 0.0) * (1 - ease_out_cubic(window(t, at_host, at_host + 0.2))),
            "key": spring(window(t, at_ring, at_ring + 0.45)) if t >= at_ring else 0.0,
            "flash": 1 - ease_out_cubic((t - at_ring) / 0.6) if 0 <= t - at_ring < 0.6 else 0.0,
            "lane": window(t, CLUNK, CLUNK + 0.3) if CLUNK <= t < CLUNK + 0.3 else 0.0,  # a pulse out at the clunk
            "badge": ease_out_cubic(window(t, at_host, at_host + 0.2)) if t >= at_host else 0.0}


def terminal_state(t):
    """How many check lines the terminal shows (a float: the fraction is the line being typed); the last line,
    "agent started", once the last ring locks."""
    lines = 1.0 if t >= TERMINAL_IN[0] else 0.0  # the command
    for k in range(len(RINGS)):
        lock = ring_times(k)[3]
        lines += ease_out_cubic(window(t, max(TERMINAL_IN[0], lock - 0.05), lock + 0.2))
    lines += ease_out_cubic(window(t, CLUNK, CLUNK + 0.25))  # "agent started": once the probes are done and the
    # rings in line (review 7: not while the probes were still red)
    return {"in": ease_out_cubic(window(t, *TERMINAL_IN)), "lines": lines, "caret": (t * 2.2) % 1.0 < 0.6}


def scene(t, reduced=False):
    """Everything at second T (REDUCED: the still title card)."""
    t = max(0.0, t)
    if reduced:
        return C.shared_static(t, still())
    rings = [ring_state(k, t) for k in range(len(RINGS))]
    probes = [probe_state(k, t) for k in range(len(PROBES))]
    for probe, (_what, ring, _angle, _leave) in zip(probes, PROBES):  # its arc: a flash, then a faint red while
        if probe["stopped"]:  # the probe is there, gone with it (every probe the same way)
            rings[ring]["hit"] = max(rings[ring]["hit"], probe["alpha"] * (0.3 + 0.7 * probe["flash"]))
    s = C.shared(t, PHASES, CAPTIONS, DURATION)
    s["mark"] = C.bridged_mark(t, BRIDGE[1])
    s["title"] = C.title_state(t, C.complete_at(BRIDGE[1]))  # (once the mark is complete)
    s["story"] = {
        "lines": ease_in_out_cubic(window(t, 0.1, 0.85)) * (1 - ease_out_cubic(window(t, 6.2, 6.38))),  # the
        # construction lines (gone as the ring leaves: no ghost target - review 9)
        "core": spring(window(t, 0.25, 0.9)) if t >= 0.25 else 0.0,
        "close": [ease_in_out_expo(window(t, 6.05 + (len(RINGS) - 1 - k) * 0.05, 6.30 + (len(RINGS) - 1 - k) * 0.03))
                  for k in range(len(RINGS))],  # the rings closing in on the innermost one, outside in, all of them
        # merged by 6.42 (review 8: they closed until 6.65 while the inner ring had left at 6.3 - one object, two)
        "aside": 1 - ease_in_out_cubic(window(t, *ASIDE)),  # the terminal, the host and the request, leaving first
        "bridge": ease_in_out_cubic(window(t, *BRIDGE)),
        "spin": t * 0.9, "pulse": 0.5 + 0.5 * math.sin(t * 4.2),
        "rings": rings, "probes": probes, "request": request_state(t), "terminal": terminal_state(t),
        "chip": ease_out_cubic(window(t, 5.0, 5.45)),
        "aligned": ease_out_cubic(window(t, CLUNK - 0.1, CLUNK + 0.2)),
        "blink": 1.0 if t >= CURSOR_SOLID else C.blink(t),  # (solid from the hand-over: the cursor makes the "ai"
        # our mark - review 8, it blinked off just as the core became the mark)
    }
    return s


def still():
    """The story told, for reduced motion's still: its scene at STILL_AT, the core's cursor on (review 8: STILL_AT
    fell into the blink's off phase - a core without our cursor)."""
    s = scene(STILL_AT)
    s["story"]["blink"] = 1.0
    return s


def duration(reduced=False):
    return STATIC_DURATION if reduced else DURATION
