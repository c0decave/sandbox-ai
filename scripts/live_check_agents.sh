#!/bin/sh
# Live check of the agents and parts with a live test of their own (Hermes, Qwen Code, DSH, Goose, OpenHands, nanobot, Letta Code, Pi,
# Cairn, ARTEX and the sandbox's own browser), on this host with your own Podman. Run it on the host, in a checkout of sandbox-ai, not
# inside a sandbox:
#
#   scripts/live_check_agents.sh                  build their images, then check all of them
#   scripts/live_check_agents.sh hermes qwen      only these (hermes, qwen, dsh, goose, openhands, nanobot, letta, opencode2, pi, omp, vibe, zcode, cairn,
#                                                 artex, artex-flow, browser)
#   scripts/live_check_agents.sh --no-build ...   use the images you have (each check that lacks one says so)
#
# Each agent starts in a real sandbox against a scripted model server on this host's loopback (no provider, no key,
# nothing leaves this machine for a model), answers one prompt, calls a tool of sandbox-ai's demo MCP server through
# the bridge, and must reach no telemetry host; each of its switches must open exactly its hosts. Cairn: its own
# container, its server on the pod's loopback and one task of its dispatcher through the relay to the session's claude.
# ARTEX: its image as built, then a start beside codex - its console on this host's 127.0.0.1, its password logs in;
# artex-flow: a pentest task through ARTEX's API end to end (scripts/live_check_artex.sh: the same, its own report).
# Your configuration stays untouched (each check has its own). The report -
# ~/.local/state/sandbox-ai/live-check/DATE-TIME/report.md, its path printed at the end - is the short text to send back.
# Building every image takes a while (and the network for their packages).
# The same as: scripts/live_check.py --agents NAME,... --build (scripts/live_check.py --help).
set -eu
here=$(cd "$(dirname "$0")" && pwd)
build=--build
if [ "${1:-}" = "--no-build" ]; then
    build=
    shift
fi
agents=$(printf '%s,' "$@")
agents=${agents%,}
exec python3 "$here/live_check.py" --agents "${agents:-all}" $build
