"""The restart of the starts that still run an older image after an update - one flow for Settings › Updates ›
"Restart them" and Update everything… (audit r6 F6: both sent `resume --restart` to a start known as paused by a
canary and showed sandbox-ai's raw refusal, "… sandbox-ai canaries resume NAME", with nothing to press).

A start a canary paused is never restarted without the canary's own question (canary_pause.first: asked before
anything is sent for one the list named, and for one sandbox-ai refuses for it): Yes resumes it on its host and it
is restarted with the others, No leaves it paused - said as that, in the app's words. What else fails is said with
what its host said: the label is a status line, so a locked store or a too-old sandbox-ai has its fix beside it
(widgets.NoticeLabel), and the fix runs the restart of what failed again."""
from __future__ import annotations

from . import canary_pause, said_fix
from .files import printable, printable_text
from .i18n import tr
from .widgets import background


def restart(page, sai, pending, label, name_of=None, source=None):
    """Each start of PENDING ([{"name", "kind", "host"}]) restarted where it runs (SandboxAI.update_all_restart),
    LABEL saying how it goes. NAME_OF(entry): its name as the view lists it."""
    name_of = name_of or (lambda entry: entry["name"])
    done, failed, left, again = [], [], [], []

    def names(entries):
        return ", ".join(printable(name_of(entry)) for entry in entries)

    def show():
        label.update_then = (lambda: restart(page, sai, list(again), label, name_of, source)) if again else None
        label.setText("\n".join(printable_text(line) for line in (
            *([tr("Not restarted: {list}", list="; ".join(failed))] if failed else []),
            *([tr("Left paused by a canary: {list}", list=names(left))] if left else []),
            *([tr("Restarted: {list}", list=names(done))] if done else []))))

    def go(entries, paused):
        left.extend(paused)
        if not entries:
            show()
            return
        label.setText(tr("Restarting: {list}", list=names(entries)))
        background(lambda: sai.update_all_restart(entries), owner=page, work=True, source=source,
                   timeout=1000 * max(1, len(entries)), what="resume --restart",
                   done=lambda result, error: ended(entries, result, error))

    def ended(entries, result, error):
        if error is not None:
            again.extend(entries)
            failed.append(printable_text(str(error))[-800:])
            show()
            return
        refused = []
        for entry, said in zip(entries, result):
            if said["ok"]:
                done.append(entry)
            elif canary_pause.said(said["said"]) is not None and not entry.get("asked"):
                refused.append({**entry, "said": said["said"], "asked": True})  # (asked once: never a loop)
            elif canary_pause.said(said["said"]) is not None:
                left.append(entry)
            else:
                again.append(entry)
                failed.append(printable(name_of(entry)) + said_fix.bracketed(said["said"]))
        if refused:
            canary_pause.first(page, sai, refused, go, refused=True)
        else:
            show()
    canary_pause.first(page, sai, list(pending), go)
