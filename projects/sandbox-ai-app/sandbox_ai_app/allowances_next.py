"""What the Network allowances window does with a selection of rows beyond Revoke (user 2026-12-10, "können wir das
verbessern?"): which rows `sandbox-ai keep` offers to keep (and why the others are left out), and where a row that its
start opened comes from, so that it can be taken out for the next start. Pure functions of the rows and of what the
commands said: nothing here reads or writes a file or runs a command.

Keep. A row of the list is matched with an item of `sandbox-ai keep NAME --json` by its kind and value (a name: host
NAME; an address without a name: address ADDRESS:443; a TCP port: address ADDRESS:PORT; a network; a DNS server; a port of
this computer; a wildcard). The window then keeps exactly those ids (`keep NAME --yes --only ID`).

Next start. A row its start opened has a source (net show's "started": the project file, the start's own options ...).
The options that name it are looked for in the project file's "options" and in a kept session's saved options, and taken
out of them as exactly that value (also from a list "a,b", written as -A or --allow-host=x)."""
from __future__ import annotations

import ipaddress
import re

from .files import printable
from .i18n import tr

# Where an option's value is a list in one word: "a.example,b.example" (the launcher reads commas and spaces alike).
SPLIT = re.compile(r"[\s,]+")


def tcp_text(address, port):
    """ADDRESS:PORT as sandbox-ai keep writes a TCP target ([ADDRESS]:PORT for IPv6), None when ADDRESS is no address."""
    try:
        text = str(ipaddress.ip_address(str(address).strip("[]").split("%")[0]))
        return f"[{text}]:{int(port)}" if ":" in text else f"{text}:{int(port)}"
    except ValueError:
        return None


# -- keep ---------------------------------------------------------------------------------------------------------


def keep_key(row):
    """(kind, value) of the item `sandbox-ai keep` would list for ROW (a row of the list that was allowed during the run),
    or None when there is none to look for."""
    destination = str(row.get("destination") or "")
    revoke = row.get("revoke") or []
    if row.get("start") or row.get("by_name") or row.get("variable") or row.get("container") or row.get("child"):
        return None
    if row.get("name_row"):
        return "host", destination
    if row.get("address_row"):
        target = tcp_text(destination, 443)
        return ("address", target) if target else None
    option = revoke[0] if revoke else None
    if option == "--allow-tcp":
        host, _, port = destination.rpartition(":")
        target = tcp_text(host, port) if port.isdigit() else None
        return ("address", target) if target else None
    if option == "--allow":
        try:
            return "network", str(ipaddress.ip_network(destination, strict=False))
        except ValueError:
            return None
    if option == "--dns":
        return "dns", destination
    if option == "--allow-host-port" and len(revoke) > 1:
        return "host-port", str(revoke[1])
    if destination.startswith("*."):
        return "wildcard", destination
    return None


def not_kept_why(row):
    """Why ROW can never be kept for later starts (said before anything is read), or None when it may be."""
    revoke = row.get("revoke") or [""]
    if row.get("by_name"):
        return tr("Passed by name, not released by you: there is nothing of yours to keep (keep its name instead).")
    if row.get("start"):
        return tr("Its start opened it: this run was not given it, so there is nothing to keep (the project file, the "
                  "saved options or the start's own options have it already).")
    if row.get("variable") or revoke[0] in ("--api-key", "--variable"):
        return tr("A key or a variable is never kept for later starts: secrets never go into a project file.")
    if revoke[0] == "--git-token-secret":
        return tr("A Git login is never kept for later starts: its token never goes into a project file (sandbox-ai "
                  "git-logins, or --git-token-env at the start).")
    if keep_key(row) is None:
        return tr("This kind of allowance is not kept for later starts.")
    return None


def keep_match(rows, listing):
    """(wanted, left) for the selected ROWS and LISTING (backend.keep_selection): WANTED [(row, item)] of the rows that
    have an offered item of `sandbox-ai keep` (each item once), LEFT [(row, why)] the others - with the reason: a rule
    of keep (the item's own why), or that it is in the project file already."""
    items = {(item["kind"], item["value"]): item for item in listing["items"]}
    dns_all = next((item for item in listing["items"] if item["kind"] == "dns" and item["option"] == ["--dns"]), None)
    wanted, left, taken = [], [], set()
    for row in rows:
        why = not_kept_why(row)
        if why:
            left.append((row, why))
            continue
        key = keep_key(row)
        item = items.get(key) or (dns_all if key and key[0] == "dns" else None)
        if item is None:
            left.append((row, tr("Its project file has it already, or it lies below a wildcard that is kept instead: "
                                 "there is nothing to add.")))
        elif not item["offered"]:
            left.append((row, item.get("why") or tr("sandbox-ai keep never saves it.")))
        elif item["id"] not in taken:
            taken.add(item["id"])
            wanted.append((row, item))
    return wanted, left


# -- the next start -----------------------------------------------------------------------------------------------


def alternatives(reach):
    """[(option, value or None)] that can name the started entry REACH ({"kind", "what", "hosts"}) in a project file or
    a session's saved options, the first that is there is the one; a DNS entry names every one that is there."""
    kind, what = reach.get("kind"), str(reach.get("what") or "")
    if kind == "https":
        return [("--allow-host", what), ("--allow-shared-wildcard", what), ("--allow-domain", what)]
    if kind == "wildcard":
        return [("--allow-host", what), ("--allow-shared-wildcard", what), ("--allow-domain", what[2:])]
    if kind == "tcp":
        return [("--allow-tcp", what)]
    if kind == "network":
        return [("--allow", what)]
    if kind == "host-port":
        return [("--allow-host-port", what)]
    if kind == "preset" and what.startswith("--"):
        return [(what, None)]
    if kind == "everything":
        return [("--egress-all-allow", None)]
    # (--offline is no allowance: taking it out would open the network, never offered)
    if kind == "dns":
        return [("--dns", None), *(("--nameserver", server) for server in re.split(r"[,\s]+", what) if server)]
    return []


def forms(launcher, option):
    """The words that mean OPTION on a command line: its long form, its alias and its short form."""
    names = {option}
    for alias, long in (getattr(launcher, "OPTION_ALIASES", None) or {}).items():
        if option in (alias, long):
            names |= {alias, long}
    short = getattr(launcher, "SHORT_OPTIONS", None) or {}
    names |= {short[name] for name in list(names) if name in short}
    return names


def drop_value(options, option, value, launcher=None, lower=True):
    """(OPTIONS without VALUE of OPTION, True when it was there): OPTION as --option v, --option=v, its short form or an
    alias; a list value ("a,b") loses only VALUE; an option left without a value goes with its word. VALUE None: a
    flag. Everything else stays as written, in its place; what follows a "--" is not read."""
    names, wanted = forms(launcher, option), (value or "").lower() if lower else value
    result, found, index = [], False, 0
    options = [str(token) for token in options]
    while index < len(options):
        token = options[index]
        if token == "--":
            result += options[index:]
            break
        name, equals, given = token.partition("=")
        if value is None and token in names:
            found = True
            index += 1
            continue
        pair = token in names and index + 1 < len(options)
        attached = bool(equals) and name in names and name.startswith("--")
        if value is not None and (pair or attached):
            text = options[index + 1] if pair else given
            parts = [part for part in SPLIT.split(text) if part]
            rest = [part for part in parts if (part.lower() if lower else part) != wanted]
            if len(rest) != len(parts):
                found = True
                if rest:
                    result += [token, ",".join(rest)] if pair else [f"{name}={','.join(rest)}"]
                index += 2 if pair else 1
                continue
        result.append(token)
        index += 1
    return result, found


def spec_of(option, value):
    """OPTION[=VALUE] as `session options --drop-option` takes it: the name without its dashes (a word that starts with
    them is read as an option of its own), as `resume --drop-option allow-host=example.org` is written."""
    name = option[2:] if option.startswith("--") else option
    return name if value is None else f"{name}={value}"


def drop_option(options, option, value, launcher=None):
    """drop_value, host names compared in any case (the launcher lowers them) and everything else as it is written."""
    lower = option.startswith("--allow-host") or option in ("--allow-shared-wildcard", "--allow-domain")
    return drop_value(options, option, value, launcher, lower=lower)


def removals(reach, options, launcher=None):
    """[(option, value)] of the options in OPTIONS (a project file's or a session's, long or short) that name REACH,
    as they are to be taken out: the first of alternatives() that is there (every one of a DNS entry)."""
    found = []
    for option, value in alternatives(reach):
        if drop_option(options, option, value, launcher)[1]:
            found.append((option, value))
            if reach.get("kind") != "dns":
                break
    return found


def without(options, removed, launcher=None):
    """OPTIONS with each (option, value) of REMOVED taken out."""
    for option, value in removed:
        options = drop_option(options, option, value, launcher)[0]
    return options


def words(option, value):
    """The option as a human reads it: --allow-host example.org."""
    return printable(option if value is None else f"{option} {value}")
