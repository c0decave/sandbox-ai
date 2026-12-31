"""The ready services (sandbox-ai's own Containerfiles of databases, caches, a broker and object storage: --service
postgres, redis ... - service_ready.py there) as the app offers them: one line each (name, version, what it is) in
the start form's --service chooser, the Board's image chooser, and Add a service… of a running session. They come from
`sandbox-ai images templates` of the host (rows with "ready"): an older sandbox-ai there has none, and the free spec
stays (Other…). The image is built where it is started, after the question, with its output in place."""
from __future__ import annotations

from . import applog
from .files import printable
from .i18n import tr

READY = "ready services"  # (backend.host_start_choices: their rows beside the options' lists)


def add_choices(found, sai, host):
    """FOUND (host_start_choices) with the ready services of HOST under READY - none where its templates cannot be
    read (an older host: its free spec and your images stay)."""
    try:
        found[READY] = ready_rows(sai.service_templates(host))
    except Exception as exc:  # noqa: BLE001 - not offered then
        applog.swallowed("ready_services", "add_choices: the host's ready services", exc)
    return found


def ready_rows(templates):
    """The rows of TEMPLATES (service_templates of a host) that are ready services, in name order."""
    return sorted((row for row in templates or [] if isinstance(row, dict) and row.get("ready") is True
                   and isinstance(row.get("template"), str)), key=lambda row: row["template"])


def label(row):
    """"postgres 17.11 · relational SQL database" of a ready ROW."""
    parts = [printable(row["template"])]
    if row.get("version"):
        parts[0] += f" {printable(str(row['version']))}"
    if row.get("about"):
        parts.append(printable(str(row["about"])))
    return " · ".join(parts)


def tooltip(row):
    names = [printable(str(name)) for name in row.get("variables") or [] if isinstance(name, str)]
    return tr("The agent gets {variables}; its image is built on first use (you are asked first), UNCHECKED like "
              "your images.", variables=", ".join(names) or "-")


def ready_line(kind, lines=()):
    """The --service value of the ready service KIND: KIND itself, or NAME:KIND where LINES (the --service values
    there are, or the names of the running services) have that name already (postgres2:postgres)."""
    taken = {str(line).partition(":")[0].strip() for line in lines}
    if kind not in taken:
        return kind
    name = next(f"{kind[:22]}{i}" for i in range(2, 100) if f"{kind[:22]}{i}" not in taken)
    return f"{name}:{kind}"
