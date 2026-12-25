"""The "Night city" intro's story, as numbers over time (no Qt; intro_city.py draws it).

1. night   dusk falls, a city of hosts rises from the horizon and its windows light up: the internet;
2. dome    on the left a glass dome draws itself over the agent, a decoy key with a canary beside it: the sandbox;
3. trails  the agent's requests rise through the beacon on the dome's top (the proxy) and fly as light trails:
           two reach their towers (allowed), a new host waits at the beacon until it is approved;
4. canary  a script grabs the decoy key and runs for the beacon: the canary raises the alarm, the proxy refuses
           the leak and the run is stopped (sandbox-ai's default for a leaving canary token: sandbox/canary.py);
5. title   the city recedes, the dome's outline becomes the mark: "sandbox-ai", the tagline and the agents' names;
6. out     everything fades and the app is there.

scene(t) says what is where at second t; scene(t, reduced=True) is the still title card.
"""
from __future__ import annotations

import math
import random

from . import intro_timeline as C
from .intro_timeline import clamp, ease_in_out_cubic, ease_out_cubic, lerp, spring, window

WIDTH, HEIGHT = C.WIDTH, C.HEIGHT
PHASES = (("night", 0.0, 1.0), ("dome", 1.0, 2.45), ("trails", 2.45, 4.6), ("canary", 4.6, 6.6),
          ("title", C.TITLE_START, C.OUT[0]), ("out", *C.OUT))
DURATION = PHASES[-1][2]
STATIC_DURATION = C.STATIC_DURATION
CAPTIONS = ((0, 0.9, 2.7), (1, 2.7, 4.95), (2, 4.95, 6.3))  # (each just before what it names)
CAPTION_CUES = (1.45, 3.45, 5.4)  # the agent in its dome, the first host reached, the stolen key refused

HORIZON = 612.0  # the ground line
DOME = (330.0, HORIZON, 236.0, 214.0)  # centre x, base y, radius x, radius y
BEACON = (DOME[0], DOME[1] - DOME[3])  # the proxy: the lantern on the dome's top
AGENT = (DOME[0] + 50.0, HORIZON - 84.0, 30.0)  # centre and radius
KEY = (DOME[0] - 118.0, HORIZON - 26.0)  # the decoy key on the dome's floor; the canary sits beside it
# The towers: (centre x, width, height, host index or -1); the hosts' towers carry a name and a light.
TOWERS = ((640, 58, 168, -1), (712, 74, 252, -1), (808, 92, 304, 0), (902, 62, 196, -1), (978, 80, 270, -1),
          (1046, 96, 236, 1), (1130, 56, 180, -1), (1196, 70, 296, -1), (1282, 98, 338, 3), (1370, 64, 214, -1),
          (1478, 104, 266, 2), (1556, 52, 182, -1))
# The hosts: (name, what happens). "ask" waits for the approval; "canary" is where the decoy key is sent.
HOSTS = (("api.anthropic.com", "allow"), ("pypi.org", "allow"), ("github.com", "ask"), ("drop.example.net", "canary"))
REQUESTS = ((0, 2.45), (1, 2.65), (2, 2.85))  # (host, when it leaves the agent)
UP, ACROSS = 0.38, 0.62  # seconds: from the agent up to the beacon, from the beacon to the tower
TRAIL_SHAPE = {1: (75.0, 0.05), 2: (60.0, -0.12)}  # a trail's arc: (higher by, how far before its tower it turns down;
# default (0, 0.2))
# (pypi.org's over api.anthropic.com's name, github.com's over drop.example.net's: not under them - review 7; not a
# rainbow over the whole city either - review 8: lower, turning down later, 16+ units over drop.example.net)
ASK = (0.1, 0.4, 0.1)  # at the beacon: the card appears, Allow is pressed, it goes on
CARD = (80.0, 222.0, 370.0, 100.0)  # the approval question, above the beacon (its pointer down to it)
# The hand-over, one gesture (review 7: the outline travelled alone for 0.8 s): the city recedes, the dome's outline
# lifts off it (moved and scaled whole) to the title card, and on the way in becomes the mark's square.
RECEDE = (6.0, 6.3)
LIFT = (6.1, 6.45)
BRIDGE = (6.12, 6.45)  # (its colour and line; its shape front-loaded on the flight: shape())
PUSH = (4.6, 5.0, 5.8, 6.1)  # a slight push in on the dome for the key's beat: in, held, out
PUSH_SCALE, PUSH_AT = 1.05, (900.0, 560.0)  # (about a point that keeps the hosts' names inside)
NAMED = (4.6, 5.2)  # the script's name shown (fading out after) ...
KEY_NAME_OUT = (4.45, 4.6)  # ... once the key's name is gone (one name at a time: review 7)
PILL = 44.0  # a host's name tag: the chip of every intro (44 high, radius 12)
SCRIPT = (4.55, 4.75, 5.1, 5.18, 5.55)  # the script: appears, walks to the key, takes it, runs, hits the wire
SCRIPT_FROM = (DOME[0] - 40.0, HORIZON - 66.0)  # (between the key and the agent, clear of both: review 7, it sat on
# the key's teeth; its name above it, inside the dome; it walks down to the key, a visible diagonal)
CARRY = 0.15  # the key going from the floor into the script's hand (its size too: no jump)
PAUSE = 5.85  # the run is stopped ("paused" in the scene: the agent stands still), after the leak is refused
# (review 8: cause before effect - the hit, the leak reaching out, refused and snapping back, then "Run stopped")
STILL_AT = 6.05  # reduced motion's still: the run stopped, the dome whole (before its outline lifts: LIFT)


def tower_top(index):
    x, _w, height, _host = TOWERS[index]
    return x, HORIZON - height


def host_tower(host):
    return next(k for k, tower in enumerate(TOWERS) if tower[3] == host)


def _windows():
    """Each tower's lit windows: (column, row, warmth 0..1, brightness 0..1, when it lights)."""
    rng = random.Random(5)
    found = []
    for k, (_x, width, height, _host) in enumerate(TOWERS):
        columns, rows = max(2, int((width - 14) // 14)), int((height - 24) // 18)
        lit = []
        for row in range(rows):
            for column in range(columns):
                if rng.random() < 0.42:
                    lit.append((column, row, rng.random(), 0.45 + 0.55 * rng.random(),
                                0.55 + 0.9 * rng.random() + k * 0.02))
        found.append((columns, rows, tuple(lit)))
    return tuple(found)


WINDOWS = _windows()


def rise(index, t):
    """How far tower INDEX has risen from below the horizon (0..1, a soft spring)."""
    start = 0.12 + 0.065 * ((index * 5) % len(TOWERS))
    return spring(window(t, start, start + 0.85), 7.5, 1.3) if t >= start else 0.0


def trail(host, t, leave):
    """A request from the agent to tower HOST, leaving at LEAVE: u 0..1 up to the beacon, 1..2 across to the
    tower; its state and the badge of the tower."""
    verdict = HOSTS[host][1]
    at_beacon = leave + UP
    u = ease_in_out_cubic(window(t, leave, at_beacon))
    state, wait = "travel", 0.0
    go = at_beacon + (sum(ASK) if verdict == "ask" else 0.0)
    if t >= at_beacon:
        if t < go:
            state, wait = "waiting", t - at_beacon
        u = 1 + ease_in_out_cubic(window(t, go, go + ACROSS))
        if t >= go + ACROSS:
            state = "arrived"
    arrive = go + ACROSS
    return {"host": host, "verdict": verdict, "u": u, "state": state, "wait": wait, "leave": leave,
            "alpha": 1.0 if t >= leave else 0.0, "at_beacon": at_beacon,
            "badge": ease_out_cubic(window(t, arrive, arrive + 0.35)) if t >= arrive else 0.0,
            "lit": ease_out_cubic(window(t, arrive, arrive + 0.6)) if t >= arrive else 0.0}


def approval_state(t):
    leave = next(when for host, when in REQUESTS if HOSTS[host][1] == "ask")
    at_beacon = leave + UP
    shown, press, go = at_beacon + ASK[0], at_beacon + ASK[0] + ASK[1], at_beacon + sum(ASK)
    return {"in": spring(window(t, shown, shown + 0.5), 6.0, 1.6) if t >= shown else 0.0,
            "press": math.sin(math.pi * window(t, press - 0.18, press + 0.06)),
            "done": ease_out_cubic(window(t, press, press + 0.2)),
            "out": ease_in_out_cubic(window(t, go + 0.2, go + 0.55))}


HIT_STOP = 0.12  # seconds everything holds when the script hits the wire
LEAK = (0.15, 0.32)  # after the hit-stop: the leak reaches out until, and is snapped back by (nothing red moves
# after 6.0, when the city recedes)
REFUSED = (0.25, 0.45)  # after the hit: drop.example.net locked as the leak is stopped


LIFT_FADED = ease_in_out_cubic(window(LIFT[0], *RECEDE))  # how far the city had receded as the outline lifted off


def shape(t):
    """How far the lifting outline has become the mark's square (0..1): with its flight, front-loaded - a rounded
    square midway, its place and shape landing together (review 8: it moved first and changed shape after, a "bun";
    nor a box in place first, then a flight)."""
    return 1 - (1 - ease_in_out_cubic(window(t, *LIFT))) ** 1.4  # (review 9: 2.5 - 82 % at mid-lift - stood a
    # square 1.8x the mark's size, empty)


def push(t):
    """How far the view has pushed in on the dome (0..1; PUSH_SCALE at 1)."""
    come, held, leave, gone = PUSH
    return ease_in_out_cubic(window(t, come, held)) * (1 - ease_in_out_cubic(window(t, leave, gone)))


def script_at(t):
    """Where the script is at T (stage units)."""
    appear, walk, take, run, wire = SCRIPT
    x, y = SCRIPT_FROM
    if t >= walk:
        f = ease_in_out_cubic(window(t, walk, take))
        x, y = lerp(SCRIPT_FROM[0], KEY[0] + 18, f), lerp(SCRIPT_FROM[1], KEY[1] - 6, f)
    if t >= run:
        f = ease_in_out_cubic(window(t, run, wire))
        x, y = lerp(KEY[0] + 18, BEACON[0] - 6, f), lerp(KEY[1] - 6, BEACON[1] + 34, f)  # (to the proxy)
    return x, y


def script_state(t):
    """The script that takes the decoy key: where it is, whether it carries the key, when it is stopped; it crouches
    before it runs, leaves a smear of ghosts as it runs, and holds still a moment at the wire (the hit)."""
    appear, walk, take, run, wire = SCRIPT
    shown = ease_out_cubic(window(t, appear, appear + 0.25))
    x, y = script_at(t)
    caught = t >= wire
    alpha = shown * (1 - ease_out_cubic(window(t, wire + HIT_STOP + 0.1, wire + HIT_STOP + 0.4)))
    crouch = math.sin(math.pi * window(t, run - 0.1, run + 0.02))
    ghosts = [script_at(t - 0.025 * k) for k in range(1, 3)] if run <= t < wire + 0.08 else []  # (overlapping
    # into a blur: review 10, 0.05 s apart they were stamps)
    return {"x": x, "y": y, "alpha": alpha, "carry": ease_in_out_cubic(window(t, take, take + CARRY)) if t >= take
            else 0.0, "caught": caught, "squash": 1 - 0.15 * crouch,
            "ghosts": ghosts, "burst": window(t, wire + HIT_STOP, wire + HIT_STOP + 0.7) if caught else 0.0,
            "bob": math.sin(t * 22) * (walk <= t < run - 0.1)}


def leak_state(t):
    """The refused leak: a trail reaching from the beacon towards the canary's host, to 35% of the way, snapping
    back."""
    start = SCRIPT[4] + HIT_STOP
    if t < start:
        return 0.0
    return 0.35 * ease_out_cubic(window(t, start, start + LEAK[0])) * (1 - window(t, start + LEAK[0],
                                                                                 start + LEAK[1]) ** 3)


def canary_state(t):
    """The canary: sitting calmly on the key, singing (alarm rings) once the key is taken."""
    take, wire = SCRIPT[2], SCRIPT[4]
    alarm = clamp((t - take) / 0.2) * (1 - window(t, PAUSE, PAUSE + 0.4)) if t >= take else 0.0
    return {"in": spring(window(t, 1.65, 2.2)) if t >= 1.65 else 0.0, "alarm": alarm,
            "song": ((t - take) * 1.6) % 1.0 if t >= take else 0.0, "flap": math.sin(t * 30) * alarm *
            (1 - window(t, wire + 0.4, wire + 0.9)), "key": 0.0 if t >= take else 1.0}


def scene(t, reduced=False):
    """Everything at second T (REDUCED: the still title card)."""
    t = max(0.0, t)
    if reduced:
        return C.shared_static(t, resolved())
    wire = SCRIPT[4]
    s = C.shared(t, PHASES, CAPTIONS, DURATION)
    s["recede"] = s["calm"] = ease_in_out_cubic(window(t, *RECEDE))
    s["mark"] = C.bridged_mark(t, BRIDGE[1])
    s["title"] = C.title_state(t, C.complete_at(BRIDGE[1]))  # (once the mark is complete)
    s["story"] = {
        "sky": ease_out_cubic(window(t, 0.0, 0.8)),
        "towers": [rise(k, t) for k in range(len(TOWERS))],
        "windows": [clamp((t - 0.5) / 1.2) for _ in TOWERS],
        "labels": [ease_out_cubic(window(t, 1.9 + k * 0.08, 2.4 + k * 0.08)) for k in range(len(HOSTS))],
        "dome": {"draw": ease_in_out_cubic(window(t, 0.6, 1.3)), "fill": ease_out_cubic(window(t, 0.95, 1.55)),
                 "paused": ease_out_cubic(window(t, PAUSE, PAUSE + 0.3))},
        "beacon": {"in": spring(window(t, 1.55, 2.15)) if t >= 1.55 else 0.0,
                   "spin": t * 1.6, "pulse": 0.5 + 0.5 * math.sin(t * 5.0)},
        "agent": {"in": spring(window(t, 1.0, 1.65)) if t >= 1.0 else 0.0, "spin": t * 1.3,
                  "pulse": 0.5 + 0.5 * math.sin(t * 4.2), "blink": C.blink(t)},
        "trails": [trail(host, t, leave) for host, leave in REQUESTS],
        "approval": approval_state(t),
        "script": script_state(t),
        "canary": canary_state(t),
        "wire": {"in": ease_out_cubic(window(t, 2.0, 2.5)),
                 "flash": (1 - ease_out_cubic(window(t, wire, wire + 0.9))) if t >= wire else 0.0},
        "refused": ease_out_cubic(window(t, wire + REFUSED[0], wire + REFUSED[1])) if t >= wire else 0.0,
        "leak": leak_state(t), "reflect": ease_out_cubic(window(t, 1.7, 2.3)),
        "twinkle": t, "lift": ease_in_out_cubic(window(t, *LIFT)), "bridge": ease_in_out_cubic(window(t, *BRIDGE)),
        "shape": shape(t),
        "push": push(t),
        "named": ease_out_cubic(window(t, NAMED[0], NAMED[0] + 0.15)) * (1 - ease_in_out_cubic(window(t, NAMED[1],
                                                                                                   NAMED[1] + 0.2))),
        "key_name": 1 - ease_in_out_cubic(window(t, *KEY_NAME_OUT)),
    }
    return s


def resolved():
    """The story told (for the still): the requests decided, the leak refused, the run stopped - and the script
    caught under the beacon with the decoy key (review 7: the still's caption names the key; it was not there)."""
    s = scene(STILL_AT)
    s["story"].update(leak=0.0, push=0.0)  # (the leak snapped back, the view back)
    s["story"]["wire"] = dict(s["story"]["wire"], flash=0.0)
    s["story"]["canary"] = dict(s["story"]["canary"], flap=0.0)
    s["story"]["script"] = dict(script_state(SCRIPT[4] + 0.1), alpha=1.0, burst=0.0, ghosts=[])
    return s


def duration(reduced=False):
    return STATIC_DURATION if reduced else DURATION
