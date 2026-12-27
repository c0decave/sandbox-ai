"""The launcher's options hidden from its --help (help=SUPPRESS), in one list (class review R1-3, 2026-12-21: six
hand-kept lists had drifted, and a preset that is not yours could carry --dns-lists-allow). Every list of what a
project file, a preset, a preset start, a session's rebirth, an imported Board and the app refuse or leave out takes
INTERNAL_OPTIONS from here; a test fails on a hidden option of the parser that is in neither list. Standard library
only: the commands that load no launcher (presets, session_new) and the app read it too."""

# The launcher's own options of one start: what it sets itself for a session, a resume, a helper, a team member, an MCP
# server's sandbox or the app's terminal handling - each start gets its own. Never a human's choice: never from a
# project file, a preset (yours neither), a Board, an import or a rebirth. {option: takes a value}
INTERNAL_OPTIONS = {
    "--tmux-socket-dir": True, "--pod-name": True, "--start-id": True, "--mcp-socket-dir": True,
    "--mcp-approvals-dir": True, "--helper-of": True, "--vpn-lent-by": True, "--team-member": True,
    "--workspaces-as-given": False, "--last-config": False, "--no-first-prompt": False,
    # the start's own exceptions to the DNS blocklists (sandbox-ai dns-lists allow), handed on to its MCP servers
    "--dns-lists-allow": True,
}
# The human's options hidden from --help (the app's folder names: --workspace-name NAME=DIR, sandbox-ai 0.1.92; a
# folder kept read-only: --workspace-read-only DIR, 0.2.87):
# known to every host the app starts on although its --help does not list them.
HUMAN_HIDDEN = ("--workspace-name", "--workspace-read-only")
