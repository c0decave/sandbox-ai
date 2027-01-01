# Performance round 0.2.92 - area remote, round p2

p1 (perf-remote-p1.md) made hosts.run trust a master that carried a command a moment ago and asked the hosts of
`why --hosts`, `update --all --hosts` and `outdated --hosts` side by side. p2 went after what it left: `hosts run` and
every HOST:NAME command (main routes them through it), which always opened a connection of their own.

Measured as p1 did: an isolated HOME/XDG under /root/.cache with a local user and hosts (live_fakes users) behind a
stand-in ssh that plays OpenSSH's multiplexing (a fresh connection 6 round trips, a session through a live master 1,
`-O check` local; round trip 100 ms); interleaved A/B (base work/0.2.92 vs this branch, 10 alternating runs, median);
"warm" = a shared connection to the host open before each run (as the app's polls, the web's or `hosts list` keep
one), "cold" = none. Live: the user's Mac over the LAN with real OpenSSH 9.2 (an isolated sandbox-ai copy and XDG
folders there, removed afterwards; the key copied into an isolated HOME here, removed afterwards).

## Measured (base)

| what | cost | what costs |
|---|---|---|
| real OpenSSH to the Mac, the bare connection | fresh `ssh HOST true` 284 ms, `ssh -O check` 6 ms, a session through a master 19 ms | the handshake (TCP, key exchange, login): ~93 % of a short command's connection |
| `hosts run nas -- version` (no terminal), warm | 0.74 s, 1 login | a connection of its own although the master answered |
| `session status nas:web`, `hosts run nas -- list --json` (HOST:NAME, --json into a program), warm | 0.76 s each, 1 login | the same |
| `hosts run`'s own work before ssh starts | ~45 ms of the command (Python start, hosts/main imports 15 ms, ~7 ms of regular expressions, starts' parser for a start's name 12 ms) | < 10 % of a connection: left |
| `hosts run` after ssh | ~17 ms (the log line) | left |
| RAM | `hosts run` VmHWM 19.5 MiB | nothing of this area's own |
| code of this gate's review rounds | passed_on (64 KiB reads, selectors), json_asked/json_words, fix_option, fix_for_host, host_run_here (only `service get`), skill_older/services_older/mode_open_older (the kept status read; SSH only for a known-older host's stale status, at most once per STATUS_TTL) | no per-call round trip or spawn worth a change |

## Changed

- sandbox/hosts.py live_master(): (entry, socket) of a host's shared connection when one answers now - it carried a
  command of this process a moment ago (master_carried), or `ssh -O check` (answered by the master on this machine,
  no round trip) - else None; never one started (an unreachable host never waits twice, no master left behind by a
  one-off command). SANDBOX_AI_SSH_MULTIPLEX=0, no socket, a master start that failed: None without asking.
- sandbox/hosts_02_install_cli.py cli run: without a terminal (and not `artex console`) the command goes through it;
  a terminal still connects on its own (the rule since 2026-11-08). The reruns after a fix (reached_again,
  update_offered, secrets_brought) stay on a connection of their own, as before.
- ran_there(shared, alone) / passed_on(binary, shared) / held_back(): through a shared connection the output passes
  on through this process - byte for byte for a command without --json (straight to the descriptors: an archive of
  `session export -` too; a reader that went away ends ssh as before), as text for --json (main sees the answer, as
  r3 made it). ssh's own lines that the master took no session (MUX_REFUSED, at the start of standard error; a first
  line that may be one is held until its end, anything else at once) are held back: nothing else came and it ended
  255 -> the master is asked to stop and the command runs once more on a connection of its own (as hosts.run);
  OpenSSH connected on its own after them -> left out (a connection of its own never says them; in the log); a
  command that answered and then failed -> never run twice, ssh's words said. A 255 through it stops the master
  (`-O stop`: its running sessions go on) so the next command makes a new one. One difference kept on purpose: a
  long command through it (the app's image and traffic streams) now also ends when the host's connection settings
  change, it is removed or a new host key is trusted (`-O exit`, as every other command of that connection).
- Numbers (A/B, 10 alternating runs, median): stand-in warm `hosts run nas -- version` 0.739 -> 0.276 s,
  `hosts run nas -- list --json` 0.760 -> 0.322 s, `session status nas:web` 0.764 -> 0.302 s (ssh 1 -> 2 processes,
  logins 1 -> 0); cold 0.740 -> 0.738 s and 0.770 -> 0.762 s (the same single ssh, no check: no socket). Live, real
  OpenSSH to the Mac: `hosts run mac -- version` 372 -> 146 ms, the same answer. Output of 8 commands (version, list,
  list --json, doctor --json, session status / stop / why --json of HOST:NAME, an unknown command) byte-identical
  base vs new. RAM: VmHWM 19.5 -> 19.6 MiB (selectors, codecs: already loaded for --json).
- Guards: tests/test_perf_092_remote_p2.py (no socket: one own connection, not asked; a live master: `-O check` +
  one shared session; --json the same; a terminal and SANDBOX_AI_SSH_MULTIPLEX=0 never ask; a master that does not
  answer is left alone; a refused session once more on its own connection without ssh's line; ssh's own fallback
  without its line; a command that answered and failed never twice; 768 bytes of every value passed on unchanged;
  the hold-back of a partial first line; an e2e through ./sandbox-ai of `hosts run` and `stop nas:web`). On the base:
  9 of 12 fail (the 3 "as before" pass).

## Left, and why

- A terminal's `hosts run` (every HOST:NAME command typed on a terminal, agents' starts, attach): still a connection
  of its own - a terminal through a master ends with it (`-O exit` when the host's settings change, a master whose
  connection died), the rule since multiplexing came. The gain would be the same 0.27 s per command; a human's choice.
- Starting a master for `hosts run`: a script's second command within 60 s would gain, but an unreachable host would
  wait for the master's ConnectTimeout and then its own, and a one-off command would leave a master running 60 s.
- The ~45 ms before ssh starts (Python, imports, a start's parser to find HOST:NAME): < 10 % of a connection.
- `outdated --hosts`, `update --all --hosts` step 4, `hosts test`: as p1 left them (streams of hours, questions,
  the doctor waits for the version).
