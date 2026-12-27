"""The command-line options sandbox-ai gives Claude Code, Codex and OpenCode (1), checked against the release in an image
while it is built: `python3 -IS agent_cli_contract.py AGENT...` (Containerfile.claude, .codex, .opencode, .team) runs
`AGENT [SUBCOMMAND] --help` and fails the build naming each option that release does not list - a renamed or dropped
flag is a failed build, never a dead start in the user's session (class review 0.2.87 R3-3; B4.2: --mcp-config took
the task as a second config). tests/test_review_r3_087.py keeps FLAGS equal to what the launcher (agent_command, the
restart's continue arguments), the helper (agent_mcp.command) and mcp_agent_args emit, and checks it against the
pinned releases' own help texts (tests/data/agent_help/). Standard library only.

Only the option names are checked: the values the launcher gives (Codex's -c keys, Claude Code's settings JSON) need
the release's own review."""
import re
import subprocess
import sys

# {agent: {subcommand words: options}}: what sandbox-ai puts on the agent's command line, per (sub)command whose help
# lists it. "-p" and "--print" are one option: either name listed is enough (ALIASES).
FLAGS = {
    "claude": {(): ("--append-system-prompt", "--continue", "--dangerously-skip-permissions", "--effort",
                    "--mcp-config", "--model", "--output-format", "--print", "--setting-sources", "--settings",
                    "--strict-mcp-config", "--system-prompt")},
    "codex": {(): ("--config", "--dangerously-bypass-approvals-and-sandbox", "--model", "--profile", "--sandbox"),
              ("resume",): ("--last",),
              ("exec",): ("--dangerously-bypass-approvals-and-sandbox", "--output-last-message", "--profile",
                          "--sandbox", "--skip-git-repo-check"),
              ("exec", "resume"): ("--last",)},
    "opencode": {(): ("--continue", "--model", "--prompt"),
                 ("run",): ("--continue",)},
}
# The short names sandbox-ai uses, as the long ones FLAGS names.
ALIASES = {"claude": {"-p": "--print", "-c": "--continue"}, "codex": {"-c": "--config", "-s": "--sandbox"},
           "opencode": {"-c": "--continue", "-m": "--model"}}
# The options that take a value (the next word): to tell a subcommand from an option's value.
VALUES = {"claude": {"--append-system-prompt", "--effort", "--mcp-config", "--model", "--output-format",
                     "--setting-sources", "--settings", "--system-prompt"},
          "codex": {"--config", "--model", "--output-last-message", "--profile", "--sandbox"},
          "opencode": {"--model", "--prompt"}}
OPTION = re.compile(r"--?[A-Za-z0-9][A-Za-z0-9-]*")
ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")


def listed(text):
    """The options a help TEXT lists: each line that starts (after at most 8 spaces) with an option, its short and
    long name ("-p, --print"); a description's wrapped line that starts with one is indented further."""
    found = set()
    for line in ANSI.sub("", text).splitlines():
        rest = line.lstrip(" ")
        if len(line) - len(rest) > 8:
            continue
        while rest.startswith("-"):
            match = OPTION.match(rest)
            if not match:
                break
            found.add(match.group(0))
            rest = rest[match.end():]
            rest = rest[1:].lstrip() if rest.startswith(",") else ""
    return found


def missing(agent, words, text):
    """FLAGS[AGENT][WORDS] that the help TEXT of that (sub)command does not list (by either of its names)."""
    shown = listed(text)
    names = {long: {long} | {short for short, full in ALIASES.get(agent, {}).items() if full == long}
             for long in FLAGS[agent][words]}
    return [long for long, both in names.items() if not both & shown]


def check(agent, run=subprocess.run):
    """[problem] of AGENT's release here: each (sub)command's help without one of its FLAGS, or not to be read."""
    problems = []
    for words in FLAGS[agent]:
        argv = [agent, *words, "--help"]
        try:
            done = run(argv, capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL)
        except (OSError, subprocess.SubprocessError) as exc:
            problems.append(f"{' '.join(argv)}: {exc}")
            continue
        text = (done.stdout or "") + (done.stderr or "")
        if done.returncode != 0 and not listed(text):
            problems.append(f"{' '.join(argv)} ended with {done.returncode}")
            continue
        for flag in missing(agent, words, text):
            problems.append(f"{' '.join(argv[:-1])} has no {flag}")
    return problems


def main(argv=None):
    agents = sys.argv[1:] if argv is None else argv
    unknown = [agent for agent in agents if agent not in FLAGS]
    if not agents or unknown:
        print(f"agent_cli_contract: AGENT... of {', '.join(FLAGS)}", file=sys.stderr)
        return 2
    problems = [problem for agent in agents for problem in check(agent)]
    for problem in problems:
        print(f"sandbox-ai build: {problem}: sandbox-ai's launcher needs it (sandbox/agent_cli_contract.py)",
              file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
