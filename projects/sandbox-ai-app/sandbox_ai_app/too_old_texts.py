"""Every text of the app that says a sandbox-ai is too old for what was asked - the one list (dead-end audit r2 A5,
S1, S2; the user: "Wir wollen immer direkt aus der App eine Lösung haben!").

A text listed here is noted by tr() itself (i18n.tr -> note -> backend.too_old) each time it is put together, in any
language and whoever shows it: the warning box that holds it has "Update sandbox-ai on HOST" beside OK
(update_offer.box_button), the label that holds it has that button beside it (widgets.NoticeLabel), and a control
disabled with it as its reason stays enabled and offers the update on a click (widgets.set_enabled). No site has to
remember backend.too_old(); before, about fifty did not, and said "update it" with nothing to press.

TEXTS: {English text: whose sandbox-ai it is about} - LOCAL (this machine's), HOST (the host of its {host}), PAGE (the
host the page that shows it works on: "the sandbox-ai there"). tests/test_too_old_texts.py reads every text of the
app: one that sounds like these (SOUNDS) and is neither here nor in OTHER (said to be something else, with the reason)
fails - a new too-old text cannot be added without its offer.
"""
from __future__ import annotations

import re

LOCAL, HOST, PAGE = "local", "{host}", ""
HOST_NAME = re.compile(r"[a-z0-9][A-Za-z0-9_.-]{0,62}")
# What a too-old text sounds like (in English, the texts' key): the test's net.
SOUNDS = re.compile(
    r"update it\b|update the host|update sandbox-ai there|\btoo old\b|\bis older\b|\bolder than\b|\ban older\b|"
    r"\bolder version|needs a newer|\bor newer\b|\bor later\b|\bnewer sandbox-ai|has no .{3,60} yet|"
    r"cannot .{3,80} yet|does not (?:know|have|report|take|record|offer)|offers no|Update this machine|"
    r"has no .{3,40} \\(sandbox-ai update\\)|"
    # (audit r4 P5: eleven old-version texts said none of the above and had no Update button)
    r"\bhas no --|\bversion cannot\b|\bis missing\)|has no such|cannot .{3,40} from outside|"
    r"not options of this|does not say\b|has no model parameters|is too old for it", re.I)
ABOUT = re.compile(r"sandbox-ai(?!-app)|\bhost's\b|\bThis host\b|older version", re.I)

TEXTS = {
    "This machine's sandbox-ai does not know `sandbox-ai {command}` yet: it needs a newer version.":
        LOCAL,
    'This sandbox-ai has no activity timeline yet; update it with: sandbox-ai update':
        LOCAL,
    'This sandbox-ai has no list of what was refused (an older version).':
        LOCAL,
    'This sandbox-ai has no supply-chain check: it needs sandbox-ai {version} or newer (sandbox-ai update).':
        LOCAL,
    'this sandbox-ai has no services (sandbox-ai update)':
        LOCAL,
    'This sandbox-ai has no --show-thinking yet: update it':
        LOCAL,
    'Your images on this computer could not be read: its sandbox-ai has no images list - update it (sandbox-ai update)':
        LOCAL,
    'This sandbox-ai has no use cases yet (sandbox-ai llm recommend): update it':
        LOCAL,
    'This sandbox-ai has no prompt library yet: update it':
        LOCAL,
    'This sandbox-ai has no --no-llm-profile yet: update it':
        LOCAL,
    'This sandbox-ai cannot export a board yet ({command}): update it.':
        LOCAL,
    'This sandbox-ai cannot import a session yet ({command}): update it.':
        LOCAL,
    'This sandbox-ai cannot import a board yet ({command}): update it.':
        LOCAL,
    'This sandbox-ai has no canary log yet; update it with: sandbox-ai update':
        LOCAL,
    'sandbox-ai on this computer cannot list its devices yet: type a path or usb:VENDOR:PRODUCT[:SERIAL].':
        LOCAL,
    'This sandbox-ai has no DNS blocklists yet; update it with: sandbox-ai update':
        LOCAL,
    'This sandbox-ai has no hosts yet: update it.':
        LOCAL,
    'This sandbox-ai cannot update hosts yet: update it.':
        LOCAL,
    'This sandbox-ai cannot install on hosts yet: update it.':
        LOCAL,
    'This sandbox-ai cannot uninstall on hosts yet: update it.':
        LOCAL,
    'This sandbox-ai cannot update hosts from its own copy yet: update it.':
        LOCAL,
    'This sandbox-ai cannot extend images yet; update it (sandbox-ai update).':
        LOCAL,
    'This sandbox-ai has no images of your own yet; update it (sandbox-ai update).':
        LOCAL,
    'This sandbox-ai has no kits command (sandbox-ai kits); update it with: sandbox-ai update':
        LOCAL,
    'This sandbox-ai has no kit hooks yet; update it.':
        LOCAL,
    'This sandbox-ai has no marketplace browser yet (it came with 0.1.78).':
        LOCAL,
    'This sandbox-ai has no phone notifications yet; update it.':
        LOCAL,
    'This sandbox-ai cannot attach an MCP server to a start yet: update it.':
        LOCAL,
    'This sandbox-ai does not have the system monitor yet: update it.':
        LOCAL,
    'The sandbox-ai here does not have this yet: update it.':
        LOCAL,
    'This sandbox-ai cannot search packages yet; update it (sandbox-ai update).':
        LOCAL,
    'This sandbox-ai version cannot list them yet: update it.':
        LOCAL,
    'Options this sandbox-ai does not know: {options}.':
        LOCAL,
    'This sandbox-ai is too old to suggest options: update it (sandbox-ai update).':
        LOCAL,
    'This sandbox-ai has no prompt library yet (sandbox-ai prompts): update it.':
        LOCAL,
    'This sandbox-ai writes no reports yet: update it (sandbox-ai update).':
        LOCAL,
    "This machine's sandbox-ai is too old for this log: update it (sandbox-ai update).":
        LOCAL,
    'This sandbox-ai has no schedules yet; update it.':
        LOCAL,
    'This sandbox-ai cannot do this: update it.':
        LOCAL,
    'This sandbox-ai has no extra preset folders yet; update it.':
        LOCAL,
    'This sandbox-ai has no telemetry setting yet: update it.':
        LOCAL,
    'This sandbox-ai has no {what} yet: update it.':
        LOCAL,
    'This sandbox-ai cannot send a secret to a host yet: update it.':
        LOCAL,
    'This sandbox-ai cannot forward a socket of another host yet: update it.':
        LOCAL,
    'This sandbox-ai has no loop guard layers yet: update it.':
        LOCAL,
    'This sandbox-ai has no usage limits setting yet: update it.':
        LOCAL,
    'This sandbox-ai has no LLM traffic log yet; update it with: sandbox-ai update':
        LOCAL,
    'This sandbox-ai cannot do it yet: update it.':
        LOCAL,
    'This sandbox-ai cannot filter by {what} yet: update it.':
        LOCAL,
    'This sandbox-ai has no kill switch (sandbox-ai net cut came with 0.1.94): update it.':
        LOCAL,
    'This sandbox-ai cannot stop a run from outside (sandbox-ai net stop is missing; update it).':
        LOCAL,
    'This sandbox-ai cannot copy a session to another host yet ({command}): update it.':
        LOCAL,
    "This sandbox-ai cannot read a start's memory and session files yet ({command}): update it.":
        LOCAL,
    'This sandbox-ai has no checkpoints yet ({command}): update it.':
        LOCAL,
    'This sandbox-ai cannot export a session yet ({command}): update it.':
        LOCAL,
    'This sandbox-ai has no update mode yet (0.1.122 or later): update it.':
        LOCAL,
    "This machine's sandbox-ai cannot say it - update it (sandbox-ai update): {error}":
        LOCAL,
    "The sandbox-ai on {host} ({there}) is newer than this machine's ({here}) and refused `sandbox-ai {command}`: {error}. Update this machine.":
        LOCAL,
    'the sandbox-ai on {host} is too old to tell its policy (0.2.76)':
        HOST,
    "the sandbox-ai on {host} is too old to take the project's ruleset (0.2.53)":
        HOST,
    'The sandbox-ai on {host} does not know `sandbox-ai {command}` yet: it needs a newer version (this machine has {version}).':
        HOST,
    'The sandbox-ai on {host} is too old for this: `sandbox-ai {command}` there does not know {options}.':
        HOST,
    'sandbox-ai on {host} does not report what a session runs with (an older version): the saved board is shown.':
        HOST,
    'Your images on {host} could not be read: its sandbox-ai has no images list - update it (Hosts page, or sandbox-ai update there)':
        HOST,
    'The sandbox-ai on {host} does not know these options: {list}. Take them off the board, or update sandbox-ai there.':
        HOST,
    'sandbox-ai on {host} cannot list its devices yet: type a path or usb:VENDOR:PRODUCT[:SERIAL].':
        HOST,
    'The sandbox-ai on {host} is {version}: sandbox-ai shell needs 0.1.97 or later. Update it first (Hosts › Update sandbox-ai, or sandbox-ai hosts update {host}).':
        HOST,
    'sandbox-ai on {host} has no install command yet: update it (Hosts page)':
        HOST,
    'The sandbox-ai on {host} has no marketplace browser yet (it came with 0.1.78). Its kits on the tab Kits work as before.':
        HOST,
    'The sandbox-ai of {host} has no llm loaded yet.':
        HOST,
    'The sandbox-ai of {host} has no model parameters yet.':
        HOST,
    'The sandbox-ai of {host} has no phone notifications yet; update it.':
        HOST,
    'The sandbox-ai on {host} does not have this yet: update it (Hosts › Update sandbox-ai, or sandbox-ai hosts update {host}).':
        HOST,
    'sandbox-ai on {host} is too old for this start (it does not know {options})':
        HOST,
    'The sandbox-ai on {host} is too old to hand over the ruleset of {name}: update it (Hosts page, Update sandbox-ai), then try again.':
        HOST,
    '{host} cannot start {name}: its sandbox-ai does not know {options}. Update it (Hosts page, Update sandbox-ai), then try again.':
        HOST,
    "{host}'s sandbox-ai is too old for this log: update it (Hosts › Update sandbox-ai).":
        HOST,
    'The sandbox-ai of {host} has no schedules yet; update it.':
        HOST,
    "{host} runs a sandbox-ai that cannot change a running sandbox's security mode yet (sandbox-ai mode): update it (Hosts › Update sandbox-ai), or restart the session with --mode there.":
        HOST,
    'sandbox-ai on {host} does not report the parts that run (an older version).':
        HOST,
    'The sandbox-ai on {host} is older and cannot do this: update it (sandbox-ai hosts update).':
        HOST,
    '{host} runs a sandbox-ai older than 0.2.76: it knows no such view, so the request is shown as recorded.':
        HOST,
    'The sandbox-ai on {host} does not know these options: {list}. Clear them, or update sandbox-ai there; none is left out without a word.':
        HOST,
    'The sandbox-ai on {host} does not know {option}':
        HOST,
    "The sandbox-ai on {host} is older than 0.1.95: it does not say which folders and variables this entry takes. Type each folder as TARGET=FOLDER - TARGET the path inside the server's container, FOLDER one of {host} (read-only; FOLDER:rw writable). Update {host} (Hosts › Update sandbox-ai) to get the fields instead.":
        HOST,
    'Update sandbox-ai on {host}: it does not know sandbox-ai mcp selftest yet':
        HOST,
    "The sandbox-ai of {host} cannot change a server's properties yet: update it there.":
        HOST,
    "The sandbox-ai on {host} does not report its browser's display (an older version): update it, then try again.":
        HOST,
    'The sandbox-ai on {host} is older and cannot change a profile in place: update it, or add the profile again (Add…).':
        HOST,
    "{host}: this host's sandbox-ai cannot say it - update it (sandbox-ai hosts update {host}): {error}":
        HOST,
    'This host has no marketplace browser yet: update it.':
        PAGE,
    'Not recorded there: an older sandbox-ai there does not record this of the host (sandbox-ai hosts update).':
        PAGE,
    'The sandbox-ai there does not have the system monitor yet: update it.':
        PAGE,
    'Adding agents while it runs needs a newer sandbox-ai {where}: update it. Shown until then: the agents sandbox-ai list names.':
        PAGE,
    "That host's sandbox-ai offers no answer for a whole kind: update it.":
        PAGE,
    "That host's sandbox-ai offers no answer for a host: update it.":
        PAGE,
    'Its sandbox-ai does not report the parts that run (an older version).':
        PAGE,
    'sandbox-ai {version} there does not take the answers of this restart: it ran without them.':
        PAGE,
    'sandbox-ai there does not take {options}.':
        PAGE,
    "This host's sandbox-ai is too old to poll (needs {version}).":
        PAGE,
    'The sandbox-ai there does not know llm status yet: update the host.':
        PAGE,
    'The cloud providers (OpenRouter, Mistral, Melious) need sandbox-ai 0.2.72 or newer: update it on that host.':
        PAGE,
    'The sandbox-ai on {host} cannot list pentest profiles (it needs 0.2.77 or later): update the host. {error}':
        HOST,
    "The sandbox-ai on {host} is older than 0.2.76: it does not know the URL guard's decisions (security test allowances).":
        HOST,
    "The sandbox-ai in {path} cannot be told that this app shows the questions (it is older than 0.1.86, or its state folder cannot be written): each question also comes as the launcher's own desktop notification. Update sandbox-ai; runs started before stay so until they are restarted.":
        LOCAL,
    # -- audit r4 P5: old-version texts that said neither "yet" nor "update it" --
    'This sandbox-ai has no --mcp-limits: the server runs with its own limits.':
        LOCAL,
    'This sandbox-ai has no --mcp-env: the server runs with its own variables.':
        LOCAL,
    "This sandbox-ai has no --llm-param: the server's own parameters hold.":
        LOCAL,
    "This sandbox-ai has no model parameters (sandbox-ai llm params): the server's own hold.":
        LOCAL,
    'Not known: the sandbox-ai that checks this board does not say what a start may reach (0.1.245 and newer do).':
        LOCAL,
    'This sandbox-ai cannot list its kits (sandbox-ai kits is missing): type their names below.':
        LOCAL,
    'This sandbox-ai version cannot add workspaces during a run.':
        LOCAL,
    'This sandbox-ai version cannot change devices during a run.':
        LOCAL,
    'This sandbox-ai has no such action.':
        LOCAL,
    'This sandbox-ai cannot stop it from outside: end it in its terminal.':
        LOCAL,
    'These are not options of this sandbox-ai version and were left out:':
        LOCAL,
    'Not moved: the sandbox-ai on {host} is too old for it.':
        HOST,
    'Not copied: the sandbox-ai on {host} is too old for it.':
        HOST,
    'This sandbox-ai does not rebuild the images in use by itself yet: update it.':
        LOCAL,
    'This sandbox-ai cannot list what runs and has an update yet: update it.':
        LOCAL,
}

# Texts that sound alike and are something else: {text: why no update is offered with it}.
OTHER = {
    'It has no kept start to keep them in (a task, or started with --no-keep), or its sandbox-ai is older':
        "the Limits dialog's greyed Keep tooltip when the limits were not read: which of the two is not known, and the "
        "dialog's own read failure offers the update (ui_dialogs.LimitsDialog, limits --keep)",
    'This kind is not known to this sandbox-ai: update it.':
        "a filter field's tooltip: Update sandbox-ai stands beside the filters (conn_page_filters.filter_update)",
    'This outcome is not known to this sandbox-ai: update it.':
        "a filter field's tooltip: Update sandbox-ai stands beside the filters (conn_page_filters.filter_update)",
    "the supervisor recorded no program for this event (an older sandbox-ai, or it could not look): the kernel's file notification (inotify) says that a file was opened, never which program opened it":
        'about a run an older sandbox-ai started: an update changes nothing for it',
    'The team {team} was started by an older sandbox-ai: its members are fixed.':
        'about a run an older sandbox-ai started: an update changes nothing for it',
    '{what}: the project file {path} has not got it any more (the start read an older version): there is nothing to remove there.':
        'an older version of the project file, not of sandbox-ai',
    "Its run recorded no start options (an older sandbox-ai): its session's saved options stand for them.":
        'about a run an older sandbox-ai started: an update changes nothing for it',
    'a member of a team already, or started by an older sandbox-ai.':
        'about a run an older sandbox-ai started: an update changes nothing for it (its restart is offered: R26)',
    '{agent} is a member for the next start. The team {team} was started by an older sandbox-ai: its members are fixed.':
        'about a run an older sandbox-ai started: an update changes nothing for it',
    'its sandbox-ai is older than 0.2.76 and has no SSH keys':
        'its row has the update button of its own (board_view_04_options)',
    '{path} has no .sandbox-ai.json yet: Apply writes one.':
        'a project folder without its file',
    'The sessions run on {a} and {b}: each host runs its half of the bridge, and this machine passes their messages on over two SSH connections (the hosts never connect to each other). When this machine sleeps or loses a host, it re-establishes the bridge with the same grant if both sessions still run (sandbox-ai 0.1.99 or later on both; else it ends); both need sandbox-ai 0.1.98 or later.':
        'how a bridge between two hosts works',
    'Its sandbox-ai is a system installation: update it with sudo':
        "how that host is updated (the Hosts page's own Update)",
    'This sandbox-ai does not know the provider {name}.':
        "a provider's name nobody knows, no version",
    'Its certificate is signed by a CA this host does not know: name that CA (a PEM file) in the field CA.':
        "a certificate's CA",
    '{host} keeps its sandbox-ai for now: the start goes on, and the launcher there says what it does not know (Hosts › Update sandbox-ai).':
        'said after its update was declined in the question before',
    "{entry} has no signed image in its catalog yet. Build it {place} from its reviewed source and add it UNSIGNED?\n\nSource: {repository}, commit {commit}, {path}\nSource archive SHA-256: {sha256}\nCatalog: {catalog} ({signed})\n\nPodman builds it as the catalog's CI does (base images pinned by digest) and its smoke test checks it with sandbox-ai's own run line; that takes minutes, its output goes to the tab Preparing the start. Built here, not signed: nobody signed this image, and it is shown so wherever it appears.":
        "an MCP server's unsigned build",
    'MCP server {name}: not built - its catalog has no signed image of it yet (sandbox-ai mcp add {name} --build builds it from its reviewed source and adds it unsigned, asked first).':
        "an MCP server's unsigned build",
    'Keys it holds that this sandbox-ai does not know are not written (the launcher would refuse the file): {keys}.':
        'keys of a project file nobody knows',
    "It has no terminal of its own (started with --no-companion-tabs, or by an older sandbox-ai): type its name in the session's shell, or restart the session.":
        'about a run an older sandbox-ai started: an update changes nothing for it',
    'The options this session was created with are not known here (its host did not say them, or it was made by an older sandbox-ai)':
        'about a run an older sandbox-ai started: an update changes nothing for it',
    "Starts on {host} (over SSH): workspace and mount paths are {host}'s - type them in, nothing of this computer is chosen. What its sandbox-ai does not know is greyed out and left out.":
        "the Start page's note: each greyed option says it with its update (ui_launch)",
    'Restart the instances of the server selected that run an older image than its definition names (sandbox-ai mcp restart): their open MCP connections end, the starts reach the new image with their next connection':
        "an MCP server's older image",
    'It has not registered with sandbox-ai (yet): starting, or started by an older sandbox-ai.':
        'about a run an older sandbox-ai started: an update changes nothing for it (its Stop: ui_sessions_actions)',
    'Checking for a newer sandbox-ai…':
        "the update check's progress",
    'sandbox-ai is installed for every user ({path}): only root can update it, and there is no sudo here. Run as root (e.g. after su -):\n\n{command}':
        'the update itself, without sudo',
    "The video about {page} is not among the videos on this computer (they are from an older release?). The app looks for them in:\n{folders}\n\nDownload the videos once from the release {version} ({size})? They are used only after the release's signed SHA256SUMS checked out: its signature by a release key this sandbox-ai trusts, the archive's SHA-256, its files.":
        'the videos of an older release',
    "Its browser was started by an older sandbox-ai, which keeps the display's size (it is scaled to the view): stop and start its browser again.":
        'about a run an older sandbox-ai started: an update changes nothing for it',
    'Ask the server for the models it offers now (sandbox-ai llm models)':
        'a tooltip that names a command',
}


def sounds_too_old(text):
    return bool(SOUNDS.search(text) and ABOUT.search(text))


def note(key, values, text):
    """TEXT (KEY put together with VALUES by tr) noted with the host whose sandbox-ai it is about."""
    from . import backend
    whose = TEXTS[key]
    if whose == HOST:
        named = str(values.get("host") or "")
        whose = named if HOST_NAME.fullmatch(named) else PAGE
    backend.too_old(text, whose or None)
