"""An MCP server a start names that no catalog of its host has: fetched from here, then the start goes on (dead-end
audit r5 S10; the user: "Wir wollen immer direkt aus der App eine Lösung haben!").

Before, the start's refusal ended in "… define it on the MCP servers page, or take it off the start." - words. A
server of that name of your own on this machine or on another host is what the start means: from_elsewhere finds
it (SandboxAI.host_mcp_elsewhere: `mcp list --json` on every other host), asks once (mcp-copy, as the MCP page's
"From another host…"), copies it (`sandbox-ai mcp copy NAME --from SOURCE --to HOST`) and runs THEN - the start's
needs read again. None has it: said, with the page whose catalogs add one."""
from __future__ import annotations

from . import applog
from .files import printable, printable_text
from .i18n import tr

LOCAL = "local"


def label(name):
    return tr("Get {name} from another host…", name=printable(name))


def from_elsewhere(page, sai, host, name, then):
    """The MCP server NAME copied to HOST from the host that has it, then THEN. Returns at once."""
    from . import widgets
    from .mcp_copy_view import copy_question, plan_lines
    title = tr("MCP server {name}", name=printable(name))

    def copied(result, error):
        blocked = error is None and any(isinstance(plan, dict) and plan.get("problems")
                                        for plan in (result or {}).get("servers") or [])
        applog.log("INFO" if error is None and not blocked else "WARNING", "mcp_missing",
                   f"{printable(name)} for {printable(host)}: " + ("copied" if error is None and not blocked else
                                                                      "not copied"))
        if blocked:
            widgets.warn(page, title, tr("Not copied: {reason}", reason="\n".join(plan_lines(result))[:3000]),
                         modal=False)
        elif error is not None:
            widgets.warn(page, title, tr("Not copied: {reason}", reason=printable_text(error)[:1500]), modal=False)
        elif then is not None:
            then()

    def found(rows, error):
        if error is not None:
            widgets.warn(page, title, tr("The other hosts could not be read: {error}", error=printable_text(error)[:500]),
                         modal=False)
            return
        sources = [source for source, servers, _problem in rows or []
                   if any(isinstance(server, dict) and server.get("name") == name for server in servers or [])]
        if not sources:
            silent = [f"{printable(source)}: {printable(problem)}" for source, _servers, problem in rows or [] if problem]
            widgets.warn(page, title, tr("No other host has an MCP server {name} of your own.", name=printable(name))
                         + ("\n" + "\n".join(silent)[:1500] if silent else ""), modal=False)
            return
        source = sources[0] if len(sources) == 1 else widgets.choose(page, title, tr(
            "Which host's {name} is copied?", name=printable(name)), [(one, printable(one)) for one in sources])
        if source not in sources or not widgets.ask_first(page, "mcp-copy", title, copy_question(
                source, name, host, None, {}), tr("Copy")):
            return
        widgets.background(lambda: sai.host_mcp_copy(source, host, [name], dry_run=False), owner=page, work=True,
                           timeout=3700, done=copied, what=f"sandbox-ai mcp copy {name} --from {source} --to {host}")
    widgets.background(sai.host_mcp_elsewhere, host, owner=page, timeout=150, done=found,
                       what=f"the MCP servers of the other hosts (for {name} on {host})")
    return True
