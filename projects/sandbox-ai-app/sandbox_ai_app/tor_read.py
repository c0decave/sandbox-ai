"""The read of `sandbox-ai tor status` for tor_view.py and the Sessions page: it asks the start's host (a process, over
SSH for another host), so it runs in a background thread only (tests/test_references.py: a helper module, its slow
function declared in BLOCKING_HELPERS)."""
from __future__ import annotations

from . import backend
from .files import error_words, printable_text


class Said(str):
    """The words of a refusal with sandbox-ai's CODE ("paused", "old-container", "not-tor" ...): what its fix is."""

    def __new__(cls, text, code=None):
        made = super().__new__(cls, text)
        made.code = code
        return made


def read(sai, host, start, circuits=False):
    """(status, error): `sandbox-ai tor status` for START on HOST - its document, or None with the words that say why
    there is none (a start that does not run behind Tor, one of an older sandbox-ai, a host without the command).
    In the background only: it asks the host."""
    try:
        return sai.tor_status(host, start, circuits), None
    except backend.HostTooOld as exc:
        return None, printable_text(str(exc))
    except backend.AgentsRefused as exc:
        return None, Said(printable_text(str(exc)), getattr(exc, "code", None))
    except (ValueError, OSError) as exc:
        return None, error_words(exc)
