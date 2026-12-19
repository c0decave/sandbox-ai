#!/bin/sh
# Live check of ARTEX's pentest flow in sandbox-ai, on this host with your own Podman (docs/LIVE_CHECK.md, "ARTEX end
# to end"). Run it on the host, in a checkout of sandbox-ai, not inside a sandbox:
#
#   scripts/live_check_artex.sh                              the scripted model (no provider, no key leaves here)
#   scripts/live_check_artex.sh --llm URL --model NAME       a real model instead (e.g. LM Studio on your network:
#                                                            --llm http://ADDRESS:1234 --model NAME); its key, if it
#                                                            needs one: --api-key-env VARIABLE
#   scripts/live_check_artex.sh --no-build                   never build (the codex and artex images must be there)
#
# A real session (tmux) with --artex --artex-data session against a throwaway target on this host's own address: the
# console's password logs in, a task for the target is made through ARTEX's API, ARTEX's agent fetches the target's
# page once and stores a finding; the connection proxy logged the request, the model's key never reached ARTEX, a
# target not on the allow-list is not reached; the session is stopped and resumed - a new password, the finding kept
# - and deleted with ARTEX's data volume. Everything it started is removed at the end, asking nothing. Your own
# sandbox-ai stays untouched (the check has its own HOME, configuration and secrets; Podman alone sees yours).
# The report - ~/.local/state/sandbox-ai/live-check/DATE-TIME-artex/report.md, its path printed at the end, with no
# password or key in it - is the short text to send back.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
exec python3 "$here/../tests/devtools/artex_flow.py" "$@"
