#!/usr/bin/env python3
"""The lookup of a start's allowed host names, each name answered by itself: {name: [addresses]} for a name that
resolves, {name: {"error": CODE, "text": WORDS}} for one that does not - never a traceback, never one name taking
the others along. A temporary failure (the resolver did not answer: EAI_AGAIN, a name past its time) is asked again a
few times with a short pause; every name is looked up in a thread of its own, so a dead name cannot use up the time
of the others, and the whole lookup ends within its BUDGET.

  python3 name_lookup.py '["api.anthropic.com", "pypi.org"]'   the JSON answer on standard output, exit status 0

The same code answers in three places: the launcher's own namespace (Bubblewrap; doctor's check), a Podman container
of the engine's network (agent_sandbox.resolve_pod_hosts passes this file's text to the image's python3 -c) and the
VPN container's lookups through the tunnel (vpn_runtime.resolve_hosts, which shares its codes and words).

CODES: "no_answer" (the resolver did not answer: temporary), "no_name" (NXDOMAIN: the name does not exist),
"no_address" (the name exists, without an address of the asked kind), "failed" (any other error, its words in "text").
Standard library only; Python 3.6 or newer (the images' python3, and the host's).
"""
import json
import socket
import sys
import threading
import time

BUDGET = 12.0     # seconds for the whole lookup, at most (the launcher gives its container 45 s)
NAME_TIME = 5.0   # seconds for one try of one name: past it the name counts as not answered (no_answer)
TRIES = 3         # tries of a name the resolver did not answer
PAUSE = 0.5       # seconds between them
WORKERS = 16      # names looked up at once
# What glibc's resolver waits for each nameserver (the environment of the lookup container; resolv.conf(5)):
# one second, twice - a dead resolver is known in seconds, not after 5 s x 2 per name and family.
RES_OPTIONS = "timeout:1 attempts:2"

WORDS = {"no_answer": "no answer from the resolver", "no_name": "the name does not exist",
         "no_address": "the name has no address", "failed": "the lookup failed"}
TEMPORARY = ("no_answer",)


def code_of(exc):
    """The CODE of a lookup's error EXC (socket.gaierror, OSError, timeout)."""
    number = getattr(exc, "errno", None)
    if isinstance(exc, socket.timeout) or number == getattr(socket, "EAI_AGAIN", -3):
        return "no_answer"
    if number == getattr(socket, "EAI_NONAME", -2):
        return "no_name"
    if number in (getattr(socket, "EAI_NODATA", -5), getattr(socket, "EAI_ADDRFAMILY", -9)):
        return "no_address"
    return "failed"


def failure(code, text=None):
    """{"error": CODE, "text": its words} (TEXT: the resolver's own, for "failed")."""
    words = WORDS.get(code, WORDS["failed"])
    if code == "failed" and text:
        words = f"{words} ({str(text)[:200]})"
    return {"error": code, "text": words}


def look_up_one(name, getaddrinfo, port=443):
    """[addresses] of NAME, or failure(...)."""
    try:
        rows = getaddrinfo(name, port, type=socket.SOCK_STREAM)
    except (OSError, UnicodeError, ValueError) as exc:
        return failure(code_of(exc), getattr(exc, "strerror", None) or str(exc))
    addresses = sorted({str(row[4][0]) for row in rows or [] if row and len(row) > 4 and row[4]})
    return addresses or failure("no_address")


def look_up(names, getaddrinfo=None, sleep=time.sleep, clock=time.monotonic, budget=BUDGET, name_time=NAME_TIME,
            tries=TRIES, pause=PAUSE, workers=WORKERS, port=443):
    """{name: [addresses] | {"error", "text"}} of NAMES (each once, in their order). GETADDRINFO: the resolver
    (default socket.getaddrinfo). A name whose try is not answered within NAME_TIME, or not at all within BUDGET,
    is {"error": "no_answer"}; a temporary failure is tried again (TRIES in all, PAUSE between) while time is left."""
    getaddrinfo = getaddrinfo or socket.getaddrinfo
    names = list(dict.fromkeys(str(name) for name in names))
    deadline = clock() + budget
    answers, lock, queue = {}, threading.Lock(), list(names)

    def one(name):
        result = None
        for attempt in range(max(1, tries)):
            left = deadline - clock()
            if left <= 0:
                break
            box = []
            worker = threading.Thread(target=lambda: box.append(look_up_one(name, getaddrinfo, port)), daemon=True)
            worker.start()
            worker.join(max(0.0, min(name_time, left)))
            result = box[0] if box else failure("no_answer")
            if isinstance(result, list) or result.get("error") not in TEMPORARY:
                break
            if attempt + 1 < tries and deadline - clock() > pause:
                sleep(pause)
        with lock:
            answers[name] = result if result is not None else failure("no_answer")

    def work():
        while True:
            with lock:
                if not queue:
                    return
                name = queue.pop(0)
            one(name)
    threads = [threading.Thread(target=work, daemon=True) for _ in range(max(1, min(workers, len(names))))]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(max(0.0, deadline - clock()) + name_time)
    with lock:
        return {name: answers.get(name) or failure("no_answer") for name in names}


def resolved(answer):
    """The names of ANSWER (look_up's) that resolved, {name: [addresses]}."""
    return {name: value for name, value in answer.items() if isinstance(value, list) and value}


def unresolved(answer):
    """The names of ANSWER that did not resolve, {name: {"error", "text"}}."""
    return {name: value for name, value in answer.items() if not (isinstance(value, list) and value)}


def no_dns(failed, total):
    """Whether FAILED ({name: failure}) of TOTAL names is "no DNS": not one name resolved, and the resolver
    answered none of them (every one no_answer) - not N names of their own."""
    return bool(failed) and len(failed) >= total and all(value.get("error") in TEMPORARY for value in failed.values())


def main(argv):
    try:
        names = json.loads(argv[0]) if argv else []
        if not isinstance(names, list) or not all(isinstance(name, str) for name in names):
            raise ValueError("a JSON list of host names")
    except (ValueError, RecursionError) as exc:
        print(json.dumps({"error": f"name_lookup: {exc}"}))
        return 2
    print(json.dumps(look_up(names)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
