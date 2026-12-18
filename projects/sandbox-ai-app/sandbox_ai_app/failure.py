"""A failed start's message (sandbox-ai's, sessions.failed_start) as the structure a message box shows: the reason first
(error colour, bold), what goes with it, the warnings that matter below it, everything else behind Details…"""
from __future__ import annotations

import re

# "sandbox-ai resume: Session failed to start: CAUSE", "agent-sandbox: Session failed ...", "Why: Session failed ..."
HEAD = re.compile(r"^(?:(?:sandbox-ai(?: [a-z][\w./-]*)*|agent-sandbox(?: [a-z][\w-]*)?): |Why: )"
                  r"(Session failed to start.*)$")
MORE_WARNINGS = re.compile(r"^\+(\d+) more warnings in the log$")
CONTEXT = re.compile(r"^sandbox-ai(?: [a-z][\w./-]*)*: ")
# A line of the command's own output (not a line its caller put before it): sandbox-ai's and the launcher's, a warning.
OUTPUT = re.compile(r"^(?:sandbox-ai(?: [a-z][\w./-]*)*: |agent-sandbox(?: [a-z][\w-]*)?: |Why: |warning: |Log: )")


def split(text):
    """{"error": the reason (its first line), "body": the lines that go with it (the cause's own, Podman's words, the
    line before a "Why:"), "warnings": [text, ...], "skipped": N more in the log, "log": the log's path, "lead": the
    lines a caller put before the command's output ("Could not start X:"), shown at the top} of the LAST failed-start
    message in TEXT; None when TEXT holds none."""
    lines = str(text or "").replace("\r\n", "\n").split("\n")
    found = [(index, HEAD.match(line)) for index, line in enumerate(lines) if HEAD.match(line)]
    if not found:
        return None
    index, match = found[-1]
    lead = []
    for line in lines[:index]:
        if OUTPUT.match(line):
            break
        lead.append(line.rstrip())
    body, warnings, skipped, log = [], [], 0, ""
    if lines[index].startswith("Why: ") and index > 0 and CONTEXT.match(lines[index - 1]):
        body.append(CONTEXT.sub("", lines[index - 1], count=1))  # (the restart that was stopped for it, and how on)
    for line in lines[index + 1:]:
        counted = MORE_WARNINGS.match(line)
        if line.startswith("warning: "):
            warnings.append(line[len("warning: "):].strip())
        elif counted:
            skipped = int(counted.group(1))
        elif line.startswith("Log: "):
            log = line[len("Log: "):].strip()
        elif line.strip():
            body.append(line.rstrip())
    return {"error": match.group(1).strip(), "body": "\n".join(body), "warnings": warnings, "skipped": skipped,
            "log": log, "lead": "\n".join(lead).strip("\n")}
