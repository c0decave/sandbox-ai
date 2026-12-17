#!/usr/bin/env python3
"""What a host is (sandbox/host_kinds.json): the label "telemetry (Sentry)" beside a name in what a question says, what
`approvals list --json` carries for the app and the web interface, and what `why` says of the provider. A LABEL ONLY: no
verdict reads it (tests/test_host_kinds_decide_nothing.py).

runtime.py has the same lookup (host_kind, kind_label) for the connection proxy; this module is for the commands that
list and describe: runtime.py is 33 000 lines and 25 ms to load, and the app and the web interface poll `approvals list
--json` - a label is not worth that. tests/test_host_labels.py compares the two name for name. Standard library only.
"""
import ipaddress
import json
from pathlib import Path

FILE = Path(__file__).resolve().parent / "host_kinds.json"
KIND_NAMES = {"telemetry": "telemetry", "analytics": "analytics", "crash-reporting": "crash reporting", "ads": "ads",
              "tracker": "tracker", "model-provider": "model provider", "package-registry": "package registry",
              "code-host": "code host", "cdn": "CDN", "os-update": "OS update", "auth": "sign-in",
              "web-search": "web search API"}  # (runtime.KIND_NAMES: a test keeps them the same)
_loaded = []  # [(hosts, domains)] read once; empty tables: no file, a damaged one, no entry that is fit


def printable_text(text, limit=4000):
    """TEXT with everything but printable ASCII percent-escaped (agent_helpers.printable_text)."""
    data = str(text)[:limit].encode("utf-8", "replace")
    return "".join(chr(b) if 0x20 <= b < 0x7f and b != 0x25 else f"%{b:02X}" for b in data)


def reset():
    """Read the file again at the next lookup (tests)."""
    _loaded.clear()


def tables():
    """({host: [entry]}, {domain: [entry]}) of the file: only entries that name a host or domain and a category it knows."""
    if not _loaded:
        hosts, domains = {}, {}
        try:
            entries = json.loads(FILE.read_text())["entries"]
            for entry in entries if isinstance(entries, list) else ():
                if not isinstance(entry, dict) or entry.get("category") not in KIND_NAMES or ("host" in entry) == ("domain" in entry):
                    continue
                name = entry.get("host") or entry.get("domain")
                if isinstance(name, str) and name:
                    (hosts if "host" in entry else domains).setdefault(name, []).append(entry)
        except (OSError, ValueError, KeyError, TypeError, RecursionError):
            hosts, domains = {}, {}
        _loaded.append((hosts, domains))
    return _loaded[0]


def host_kind(host):
    """{"category", "service"} of HOST (a name, lower case or not; an address is none) where the file knows it, else None
    (runtime.host_kind): an entry's "host" is that name, its "domain" that name and every name below it; the more specific
    wins."""
    host = str(host or "").strip().lower().rstrip(".")
    if not host:
        return None
    try:
        ipaddress.ip_address(host.strip("[]"))
        return None
    except ValueError:
        pass
    hosts, domains = tables()
    labels = host.split(".")
    for name, table in [(host, hosts)] + [(".".join(labels[index:]), domains) for index in range(len(labels))]:
        for entry in table.get(name, ()):
            return {"category": entry["category"], "service": entry.get("service") or ""}
    return None


def kind_label(found, translate=None):
    """The one short tag of a host_kind FOUND ("telemetry (Sentry)"; None: ""), the category name through TRANSLATE where
    given (runtime.kind_label)."""
    if not isinstance(found, dict) or found.get("category") not in KIND_NAMES:
        return ""
    name = KIND_NAMES[found["category"]]
    name = translate(name) if callable(translate) else name
    service = printable_text(str(found.get("service") or ""), 40)
    return f"{name} ({service})" if service else name
