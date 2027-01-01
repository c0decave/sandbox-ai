# Review 0.2.92 - area launcher, round 3

Scope: what r1 and r2 did not reach, live on the Mac (podman machine 4 CPUs/8 GiB; isolated HOME and XDG dirs,
CONTAINER_HOST at the machine's API socket, SANDBOX_AI_NO_AUTO_BUILD=1, existing images only). That covers claude, codex
and qwen started live with a typical option set (--llm at a scripted model on the Mac's loopback,
tests/devtools/agent_model.py, plus --memory/--cpus/--pids/--tmp-size/--mount/--copy/--env), with the plan compared to what
the sandbox got. Also: starts under memory pressure (--memory 6m..300m), Ctrl+C at each stage (host lookup, MCP server
start, pod creation, a running agent) with Podman's state compared before and after and `why` read, --nested-containers,
--browser, and r2's kept docs item (preset order). Also the failing resume test of tests/test_cli_direct_fix_r4.py.
opencode, goose, hermes and dsh have no image on the Mac (no builds allowed): their starts stop at "the image is not
built on this host" with the build offered.

## Fixed

- H1 (medium, live on the Mac) sandbox/runtime_04_proxy_memory_tls.py:2197 record_oom_kills,
  runtime_03_nested_logging.py:665, launcher_09_manifests_presets_errors.py:2591 sandbox_oom_kills / 2609
  oom_at_end / 2359: on macOS (and with --podman-url) the launcher cannot read the container's cgroup, so there is no
  resource watch. A start whose agent ran out of its --memory ended with exit 137 and not a word, and `why` said "a
  process in the sandbox did (the agent's own kill, pkill or killall) ... (no OOM kill was counted)". Now the
  supervisor (PID 1, never the OOM killer's pick) writes its cgroup's memory.events oom_kill to the control
  directory once the agent ends. The launcher says "the sandbox ran out of memory (--memory 300m): the kernel ended 1
  process; start with a larger --memory ..." and `why` gives the OOM killer with `resume NAME --memory 16g`. Live:
  --memory 300m with a node allocation. Tests: test_the_supervisor_leaves_..., test_the_end_of_a_run_the_launcher_
  could_not_watch_says_the_oom_kill, ..._not_said_twice; contracts record_oom_kills, sandbox_oom_kills, oom_at_end.
- H2 (medium, live on the Mac) launcher_04_validate_telemetry_logins.py:1356 resolve_pod_hosts, 1337 remove_lookup:
  Ctrl+C during "looking up N allowed host names" left the lookup's container behind in podman machine
  ("brave_bassi Created": a remote client's --rm does not take it). It had no name or label of sandbox-ai's, so
  `gc` never removed it, and every interrupted start added one. Now it is named sandbox-ai-lookup-PID-RANDOM and
  removed (Ctrl+C held meanwhile, asked again while a remote engine is still making it) when the lookup ended by
  Ctrl+C, by its timeout or by a signal to its client. Live: none left after Ctrl+C at the lookup, the MCP start,
  the pod and the agent. Tests: test_ctrl_c_in_the_host_lookup_removes_its_container_and_shows_no_traceback (real
  ./sandbox-ai, fake Podman with FAKE_PODMAN_LOOKUP_HOLD), test_a_lookup_that_ended_on_its_own_removes_nothing,
  contract remove_lookup.
- H3 (low, live) agent_sandbox.py:997 and launcher_09:2625 interrupted_by: Ctrl+C at any step before the agent ran
  (host lookup, MCP servers, pod creation) printed Python's KeyboardInterrupt traceback, and `why` of a kept start
  said "not known - the launcher ended without the agent's exit status". Now the start prints one line,
  "agent-sandbox: interrupted (Ctrl+C)", ends by SIGINT (a shell sees 130) and `why` says "the supervisor got SIGINT".
  The clean-up of each step ran before, as now. Tests: the e2e test above, test_why_of_a_start_interrupted_...,
  contract interrupted_by.
- H4 (low) launcher_05_codex_config_logins.py:2130 engine_cpus, 2149 podman_info_cpus: when `podman machine inspect`
  names no machine (one not called podman-machine-default, CONTAINER_HOST), and always with --podman-url, the engine's
  CPUs were this machine's. Live: the default `--cpus 9` (the Mac's 18 / 2) for a 4-CPU VM, which limits nothing and
  gives the agent's tools a CPU count of 9. The highest --cpus taken was 18. Now the engine is asked (podman info,
  once per run). Linux without --podman-url is unchanged (never asked). Tests: test_the_cpus_of_a_remote_engine_are_
  its_own, test_an_engine_that_cannot_say_its_cpus_leaves_this_machines, contract podman_info_cpus.
- H5 (low, live) launcher_05:2188 MEMORY_FLOOR: r1 F6's floor was Podman's 6m. Live, --memory 32m and 64m ended with
  exit 137 before the agent ran (the supervisor itself was killed, so H1 has nothing to count), and 96m killed one of
  its helpers. 128m started. Refused below 128m now, with why ("the sandbox's own supervisor - its firewall and
  connection proxy - needs some 100m"). r1's test moved to 128m. Test:
  test_a_memory_limit_the_sandbox_itself_cannot_start_in_is_refused.
- (docs, r2 K5) docs/guide/start.md, de/start.md, sandbox/presets.py docstring: the preset order is project file <
  preset < command line (verified with --memory 2g in .sandbox-ai.json, 3g in a preset, 5g typed: 3g, then 5g). The
  presets.py docstring said "the preset [wins] over nothing else" (wrong).
- (test) tests/test_cli_direct_fix_r4.py:518 stopped_session, tests/test_live_mcp_add_running.py:66: these failed on
  work/0.2.92 because of r1 F8 (--state-dir must be 0700), not r1's later-mount-wins or r2's later-copies-win. Their
  fixtures made the session HOME with mkdir (0755), and real sessions make it 0700
  (sessions_01:1821, sessions_02:1973). Made 0700 as test_sessions.make_session does. For a real HOME of another
  mode, the resume offers `chmod 700` right there.

## Kept (with why)

- K1 live: claude, codex and qwen answer the scripted model through --llm. The dry run's plan (limits, tmp_size,
  mounts, copies, env_names) matches the sandbox: nproc 2, /tmp and /var/tmp 300M, the :ro mount read-only, ~/.npmrc
  copied, FOO set.
- K2 Ctrl+C while the agent runs, sent as a signal to the process group (no terminal): `why` says "a process in the
  sandbox did ... from whom exactly is not known". On a real terminal the start runs with --tty, so Ctrl+C is the
  agent's keystroke, not a signal. endcause (sessions area).
- K3 --nested-containers with an image without Podman (claude's) starts. The plan lists the nested setup and the
  agent meets `podman: not found`. The guide says the image needs Podman (`images recipe dev --from claude && build
  dev`, `--image-variant dev`). Telling it at the start needs a look into the image (a container run). Low; hand-over.
- K4 --browser: control "human" by default, so 127.0.0.1:9222 is refused in the agent. By design: said at the start,
  and the plan says so.
- K5 "nft refused the table that gives pasta's resets their ACK" warning at every Mac start (network area, said as a
  warning with its effect).
- K6 tests/test_why_ended.py::test_class_review_r2c5_... fails on work/0.2.92 too (`why nosuch --json` prints the JSON
  refusal on stdout; cli area).
- K7 more test fixtures make a session HOME with mkdir 0755 (test_agent_swap, test_derived_starts, ...). Only those
  that run a resume or start on it reach r1 F8's check. The two found failing are fixed.
