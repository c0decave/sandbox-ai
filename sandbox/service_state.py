#!/usr/bin/env python3
"""The state of the services (--service, `sandbox-ai service add`) of the running starts, as Podman has their containers
now - for `sandbox-ai list` (its "services", each with "state" and "exit"), `sandbox-ai session parts`, the app's
Board and Sessions page and the web interface.

  state     starting    its container is made or runs, and the sandbox's supervisor has not found it ready yet (its
                        ready port: services-ready.json of the run's directory; a service added while it runs is
                        recorded once it is ready)
            ready       it runs and is ready (or waits for no port)
            restarting  `sandbox-ai service restart` is restarting it (run.json "restarting")
            exited      its container ended: "exit" is its exit status, "last" its last lines of output
            gone        Podman has no container of that name (removed from outside)
            unknown     Podman did not answer

One `podman ps -a` for all of them (only when a run has services). Standard library only.
"""
import json
from pathlib import Path
import subprocess

SERVICE_LABEL = "sandbox-ai.service"
SERVICES_READY = "services-ready.json"  # (runtime.SERVICES_READY: the supervisor names each service ready there)
PODMAN_SECONDS = 20
LAST_LINES = 3
STARTING = ("created", "configured", "initialized", "starting")
ENDED = ("exited", "stopped", "dead")


def containers(run=subprocess.run, podman=("podman",)):
    """{name: {"state", "exit"}} of the containers of services as `podman ps -a` lists them; None when Podman does
    not answer."""
    try:
        done = run([*podman, "ps", "-a", "--filter", f"label={SERVICE_LABEL}", "--format", "json"],
                   stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=PODMAN_SECONDS)
        rows = json.loads(done.stdout or "[]") if done.returncode == 0 else None
    except (OSError, subprocess.SubprocessError, ValueError, RecursionError):
        return None
    if not isinstance(rows, list):
        return None
    found = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        names = row.get("Names")
        name = names[0] if isinstance(names, list) and names else names if isinstance(names, str) else None
        code = row.get("ExitCode")
        if isinstance(name, str) and name:
            found[name] = {"state": str(row.get("State") or "").lower(),
                           "exit": code if type(code) is int else None}
    return found


def ready_names(directory):
    """The services the run's supervisor found ready (services-ready.json of its directory)."""
    try:
        found = json.loads((Path(directory) / SERVICES_READY).read_text()).get("ready")
    except (OSError, ValueError, RecursionError, AttributeError, TypeError):
        return set()
    return {name for name in found if isinstance(name, str)} if isinstance(found, list) else set()


def last_lines(container, run=subprocess.run, podman=("podman",), count=LAST_LINES):
    """The last COUNT lines CONTAINER wrote (its output and errors), one line joined by " / "; "" when none."""
    try:
        done = run([*podman, "logs", "--tail", str(count), container], stdin=subprocess.DEVNULL, capture_output=True,
                   timeout=PODMAN_SECONDS)
    except (OSError, subprocess.SubprocessError):
        return ""
    data = b"".join(part if isinstance(part, bytes) else str(part).encode() for part in (done.stdout, done.stderr)
                    if part)
    text = data.decode(errors="replace")
    lines = ["".join(c if c.isprintable() else "?" for c in line.strip())[:300] for line in text.splitlines()
             if line.strip()]
    return " / ".join(lines[-count:])


def state(service, seen, ready, live=False):
    """{"state", "exit"} of SERVICE (a run.json "services" entry) by SEEN (containers(): its container's row, None:
    none of that name) and READY (ready_names of its run)."""
    if service.get("restarting") is True:
        return {"state": "restarting", "exit": None}
    if seen is None:
        return {"state": "gone", "exit": None}
    if seen["state"] in ENDED:
        return {"state": "exited", "exit": seen["exit"]}
    if seen["state"] in STARTING:
        return {"state": "starting", "exit": None}
    if seen["state"] == "running":
        return {"state": "ready" if live or service.get("name") in ready else "starting", "exit": None}
    return {"state": seen["state"] or "unknown", "exit": None}


def annotate(pairs, run=subprocess.run, podman=("podman",)):
    """Each listed service of PAIRS ([(services, record)]: record_services' list of a run and its run.json) with its
    "state" and "exit" (and "last" when it exited), in place; one podman call for all."""
    pairs = [(services, record) for services, record in pairs if services]
    if not pairs:
        return
    seen = containers(run, podman)
    for services, record in pairs:
        ready = ready_names(record.get("directory")) if isinstance(record.get("directory"), str) else set()
        own = {item.get("name"): item for item in record.get("services") or [] if isinstance(item, dict)}
        for service in services:
            if seen is None:
                service.update(state="unknown", exit=None)
                continue
            mine = own.get(service["name"], {})
            found = state(mine, seen.get(service.get("container") or ""), ready, live=mine.get("live") is True)
            service.update(found)
            if found["state"] == "exited" and service.get("container"):
                service["last"] = last_lines(service["container"], run, podman)
