# Interface review 1 of 3: browsers (2026-11-25)

Scope: the sandbox's own browser (`sandbox/browser.py`, `browser_runtime.py`, `Containerfile.browser`, the app's
Browser tab `browser_tabs.py` / `vnc_view.py`, the web's browser questions, `--browser chromium|firefox`,
`--browser-control human|agent|both`, `--browser-profile fresh|session|DIR`, the VNC socket, open-URL requests
(`xdg-open` -> approval -> the host's browser, DSH's web UI -> the session browser), DevTools control, the run's CA in
the browser, the kill switch, limits, the pod's namespaces) and the Tor Browser integration on branch
`feature/torbrowser` (e16305d3, not merged; based on 0.1.246): its image build with the signature and hash pins, the
Tor container's extra SocksPort, the group 951 firewall rules, the "not inspected" path, the refusals, the security
level, New identity, the preset `tor-browser`, the live check entry.

Read as an attacker would use it: a malicious agent in the pod, a hostile web page in the session browser, a
compromised browser container. The code of the named modules was read completely; the entry points were run where
this sandbox allows it (`./sandbox-ai ... --dry-run` of Tor Browser starts and their refusals, the unit and end-to-end
suites with fakes). There is no Podman, tor, certutil, kernel namespace or browser here: what only a live run proves is
listed in section 4.

Branches (not merged, not pushed, no version bump):

- `review/interfaces-1` from main 20c15b4c (0.2.3): 96990cb3, aadf0b4c and this report.
- `review/interfaces-1-torbrowser` from `feature/torbrowser` e16305d3: d8743260.

Severity: **H** high (a boundary broken, or the feature does not work in its documented default), **M** medium (a
promise of the feature broken by a party it does not trust), **L** low (defence in depth, a narrow edge).

## 1. Findings

| # | Sev | Where | What | Status |
|---|-----|-------|------|--------|
| T1 | H | Tor Browser: `vpn_runtime.tor_config` | The torrc held `SocksPort 0` (no SocksPort for the agent) **and** `SocksPort 127.0.0.1:9150 ...` (Tor Browser's). tor refuses that configuration ("You specified a nonzero SocksPort along with 'SocksPort 0' in the same configuration. Did you mean to disable SocksPort or not?") and does not start: every `--browser torbrowser` start with a Tor profile made without `--socks` - the README's own example, the preset `tor-browser`, the live check's own profile - would fail at the Tor container. The end-to-end test asserted both lines. | fixed (d8743260) |
| T2 | L | Tor Browser: `agent_sandbox.nested_reserved_ids` | Tor Browser's group 951 was not reserved in the agent's own user namespace (`--nested-containers`): the agent, root with CAP_SETGID there, could `setgid(951)` and reach Tor Browser's SocksPort past the connection proxy (no allow-list, inspection, approvals, log). Not reachable today: `--nested-containers` is refused behind Tor, and Tor Browser needs Tor. Reserved as the proxy's and tor's IDs are, so that it holds if that refusal ever changes. | fixed (d8743260) |
| T3 | L | Tor Browser: `vpn.tor_browser_rules` | Port 9150 is free to bind for any process of the pod while tor does not hold it (before it listens, after it ended): a server of the agent's there would get Tor Browser's connections (its group may reach that port) - every site the human opens, and plain-HTTP .onion pages to answer. The agent's firewall now resets whatever leaves 127.0.0.1:9150 unless it is tor's (`meta skuid ne 950 reject with tcp reset`, first in the output chain). | fixed (d8743260); the kernel's handling is a live check |
| T4 | L | Tor Browser: `net.own_port` | `sandbox-ai net allow --allow-host-port 9150` during a Tor Browser run (possible with `--vpn-bypass-host-ports`) would put the relay's redirect on Tor Browser's SocksPort (Tor Browser refused by its own firewall rule, the agent handed the host's 9150). Refused with the reason. | fixed (d8743260) |
| M1 | M | `browser_runtime` (Firefox, kept profile) | Firefox's policy `Certificates.Install` writes the run's CA into the profile's own `cert9.db` for good (`addCert(..., "CT,CT,")`). A profile kept with the session or in a folder of yours trusted every earlier run's CA (30 days each) at every later start - and so did Firefox outside the sandbox when the folder is a profile it uses. The runtime takes every CA of sandbox-ai's runs out of that database (certutil, by their common nickname, nothing else touched) before Firefox starts and when the run ends. Chromium is not affected (its NSS database is in the container's tmpfs HOME). | fixed (96990cb3, aadf0b4c) |
| M2 | L | DSH's session browser (`dsh.session_opener`) | The launcher handed **any** `http://127.0.0.1:PORT/?token=...` the sandbox sent to its browser socket to the session browser without a question (5 times a run): a page served by anything in the sandbox on another port opened in the human's browser as if it were DSH's web UI. Only the run's own web UI port (`dsh_web_port`) is taken now; any other URL goes the way of every URL. | fixed (96990cb3) |
| M3 | L | approvals: browser questions of a cut run | `sandbox-ai net cut` keeps a browser question's URL closed when it is answered on the run's host - but the web interface ("Open here and allow", the page opened in the click) and the app for another host (`--no-open`, the page opened after the answer) opened it where the human is, fetching the agent's URL for it past the cut. Now such a question is listed without its URL (`url_refused`: the cut, so the web shows no Open and the app says why) and an allow with `--no-open` is refused while the cut holds. | fixed (96990cb3) |
| M4 | L | `net.own_port` (agent control) | `sandbox-ai net allow --allow-host-port 9222` during a run whose browser the agent drives put the relay's redirect on the DevTools port: the agent's DevTools client would drive whatever listens on the host's 9222. Refused as DSH's web UI's port is. | fixed (96990cb3) |
| P1 | M | session browser: the pod's loopback | Chromium and Firefox share the pod's network namespace with the agent: a page the human opens can send requests to every loopback service of the pod - the agent's dev servers, Cairn's board, OpenHands' canvas, DSH's web UI (token-protected), and the **host ports relayed into the sandbox** (`--allow-host-port`: a local LLM server, a database's web UI of the host). Simple cross-origin POSTs need no preflight. | open: product decision, section 5 |
| P2 | M | Chromium `--no-sandbox` as the pod's root | Documented ("the container is the boundary"), but its reach is wider than said: a renderer exploit owns the container - your user on the host in the pod's user namespace, the VNC folder and a kept profile read-write (a `DIR` that is a desktop browser's own profile carries the compromise out of the sandbox), the agent's network. | open: section 5 |
| P3 | L | `--ask allow` | Opens every URL the agent asks for in the human's host browser without a question (warned at the start). | open: section 5 |
| P4 | L | Tor Browser beside the agent | The agent sees Tor Browser's connections to 127.0.0.1:9150 and tor's to its guard in `/proc/net/tcp` (the shared network namespace): when the human browses, how much - never where. Inherent to the pod; worth one line in the docs. | open: docs |
| P5 | M | Tor Browser's version | The updater is off and the version is pinned in sandbox-ai: Tor Browser's security releases (frequent, Firefox ESR's) reach the image only with a sandbox-ai release and a rebuild; nothing tells the human the image is old. | open: section 5 |

What was checked and holds (no finding): the browser's container is created with `--cap-drop=ALL`, no new privileges,
read-only root, its own `/dev/shm`, no `--init`; the pod shares only net, ipc, uts (no PID namespace: the agent cannot
reach the browser's `/proc`, its mounts or its X socket); Xvfb `-nolisten tcp -nolisten local` without MIT-SHM,
x11vnc on the Unix socket only (IPv4 and IPv6 listeners off, proven by `inet_listeners`); the VNC folder 0700 beside the
run's directory, the app refusing a socket that is not a socket of yours in a folder of yours alone (lstat); the RFB
client bounds every size; the clipboard is off until ticked; `open.url` is written only by the launcher (0600,
O_NOFOLLOW, replaced) and read without following links; `--browser-control human` opens no DevTools port; Firefox
refused for agent control; macOS refused for a view the app cannot show; a DIR profile goes through
`check_private_dir`/`check_output_dir`, strict modes refuse it with agent control; `paranoid` refuses every browser.
Tor Browser: the "not inspected" claim is right (loopback is never redirected to the proxy; the proxy logs the one
`tor-browser` record); no CA of the run is copied or mounted; the gid rules sit after the cut chain and before
loopback is accepted, and the agent's own connection to 9150 is refused; the cut drops 9150 in every mode but
`local`; agent/both control, `--cairn`, a host port 9150 at the start and mode `high` are refused with reasons;
services are refused behind Tor (so no service can run with group 951); the fetch checks the SHA-256 before the
signature and both before unpacking, gpgv's VALIDSIG field 11 must be the pinned primary key, the key file is pinned
by its hash and its single primary fingerprint, unpacking refuses anything outside `tor-browser/`, links out of it,
devices, set-ID bits. The key fingerprint `EF6E 286D DA85 EA2A 4BA7 DE68 4E2C 6E87 9329 8290` matches the Tor
Browser Developers' signing key as I know it.

## 2. How to reproduce (before the fixes)

- T1: `sandbox-ai vpn add anon --tor` (no `--socks`), then a start with `--vpn anon --browser torbrowser` under
  `FAKE_PODMAN_RUN` (tests/test_torbrowser_e2e.py): the Tor container's torrc holds both `SocksPort 0` and
  `SocksPort 127.0.0.1:9150 ...`; `tor -f` on that file exits with the message above.
- T2: `rt.nested_id_map(own, s.nested_reserved_ids())` maps 951 to 951.
- T3: in a Tor Browser run, after tor ended: `python3 -c "import socket; s=socket.socket(); s.bind(('127.0.0.1',9150)); s.listen()"` in the agent's shell, then Tor Browser's next page.
- T4 / M4: `relay_ready(..., browser={...})` then `net allow --allow-host-port 9150|9222` (tests/test_net.py,
  tests/test_torbrowser.py) - relayed.
- M1: two runs with `--browser firefox --browser-profile DIR`, then `certutil -L -d sql:DIR`: two
  "sandbox-ai session CA (this run only)" lines with `CT,C,`.
- M2: in a DSH run with `--browser`: `printf '{"url":"http://127.0.0.1:4444/?token=aaaaaaaaaaaaaaaa"}\n' | socat - UNIX:/sandbox/browser/open.sock` - opened in the session browser, no question.
- M3: `sandbox-ai net cut RUN remote`, then the web's Approvals page: "Open here and allow" on the agent's URL.

## 3. What I fixed, with tests (TDD: each test failed first)

`review/interfaces-1-torbrowser` d8743260 - Tor Browser: tor starts with its SocksPort, its group never the agent's,
only tor answers on its port.
- `vpn_runtime.tor_config`: no `SocksPort 0` beside Tor Browser's (tor opens only the SocksPort lines given, so 9050
  stays closed); tests: `test_tor_opens_its_socks_port_only_for_a_start_with_tor_browser` (corrected),
  `test_e2e_its_tor_opens_its_socks_port_and_the_firewall_keeps_it_its_own` (corrected).
- `agent_sandbox.nested_reserved_ids`: + 951; `test_with_nested_containers_the_agent_cannot_take_on_tor_browsers_group`,
  the reserved-ID expectations in test_nested_containers*.py and test_agent_sandbox_contracts.py.
- `vpn.tor_browser_rules`: the reset of answers from 9150 that are not tor's;
  `test_only_tor_answers_on_tor_browsers_socks_port`, the rule lists in the firewall tests. The generated table
  passes nft's parser (`nft -c`; the kernel check needs a network namespace).
- `net.own_port`: 9150 in a Tor Browser run; `test_a_host_port_relayed_during_the_run_never_takes_tor_browsers_socks_port`.

`review/interfaces-1` 96990cb3, aadf0b4c - browsers on main.
- `browser_runtime.forget_run_cas` (before Firefox starts with a kept profile and when the run ends; every listed copy,
  up to 64 listings; never fatal): `test_a_kept_firefox_profile_keeps_no_ca_of_a_run`,
  `test_the_runtime_forgets_the_run_cas_of_a_kept_firefox_profile_before_and_after`. README/README_DE: one sentence.
- `dsh.session_opener(..., port=)`, `agent_sandbox.session_browser_opener` passes `dsh_web_port(a)`:
  `test_the_session_opener_takes_only_the_runs_own_web_ui_port`, `test_the_launchers_session_opener_names_the_runs_port`.
- `approvals.cut_refusal` in `listed()` and `answer(..., no_open=True)`: `test_a_cut_runs_url_is_not_opened_elsewhere_either`.
- `net.own_port`: 9222 when the record names a DevTools endpoint: `test_the_browsers_devtools_port_is_never_relayed`.

Suites run green (one process at a time): main - tests/test_browser.py, test_dsh.py, test_net.py, test_approvals.py,
test_hotfix_browser.py, test_browser_matrix.py, test_agent_sandbox_contracts.py, test_verify_tor_browser.py,
test_cairn_runtime.py, test_browser_callback_e2e.py, test_docs_claims.py, test_docs_command_lines.py,
test_docs_every_option.py; Python 3.9 compile of every changed module and the new tests under 3.9. Tor Browser branch -
tests/test_torbrowser.py, test_torbrowser_e2e.py, test_nested_containers.py, test_vpn_tor.py,
test_agent_sandbox_contracts.py (nested, Tor), test_net.py, test_vpn.py, test_verify_tor_browser.py, test_browser.py,
test_killswitch.py. Entry points run: `./sandbox-ai vpn add anon --tor`, `./sandbox-ai claude --vpn anon --browser
torbrowser --dry-run` (notes, plan), and its refusals (no Tor, `--browser-control both`, `--mode high`,
`--nested-containers` behind Tor).

## 4. What only a live check can prove

- `torbrowser-live` (scripts/live_check.py): tor accepts the corrected torrc, Tor Browser 16.0.1 starts from
  `/opt/tor-browser/Browser/firefox` with `TOR_PROVIDER=none` and honours the SocksPort, check.torproject.org says
  "Congratulations". The live test makes its profile without `--socks`, so before d8743260 it would have failed at tor.
- The kernel's handling of `ip saddr 127.0.0.1 tcp sport 9150 meta skuid ne 950 reject with tcp reset`: tor's answers
  pass (its SYN-ACK has no full socket and matches no user; its data packets are user 950), an agent's listener on
  9150 is reset. If the live check shows Tor Browser's connections reset, that one rule is to be taken out again.
- The pinned release: its date (2026-11-10), its SHA-256s and the aarch64 build are taken from the branch; this
  sandbox has no route to torproject.org. The build verifies the signature, so a wrong pin fails closed.
- Firefox ESR's nickname for the policy's CA (NSS's `CERT_MakeCANickname`: the common name, shared by every run's CA,
  as the subject is the same) and certutil's removal in a real kept profile; that Firefox's policy adds the current
  CA again afterwards (it checks `isCertTrusted` first).
- That podman's `--user 0:951` gives Tor Browser's processes the primary group 951 (the firewall's `meta skgid`).

## 5. Proposals (product decisions - not done, decided conservatively at night)

1. **P1, the page and the pod's loopback** - options: (a) run the browser container (Chromium/Firefox) with a group of
   its own as Tor Browser's, and let the firewall give that group loopback only for the proxy's redirect, the DNS
   stub and the start page's port (Cairn 8000, OpenHands' canvas, DSH's web UI) - everything else of the pod's
   loopback and every relayed host port refused to it; (b) the same but the host-relay ports only; (c) document it.
   Recommended: (a); it also gives the browser's traffic its own line in the connection log.
2. **P2, Chromium's own sandbox** - options: (a) Chromium as a non-root user of the container with its namespace
   sandbox, if the pod's seccomp profile allows unprivileged user namespaces there (a live check), the profile
   folder's ownership kept by the runtime; (b) a warning at the start when `--browser-profile DIR` lies in a desktop
   browser's own profile tree (`~/.mozilla`, `~/.config/chromium`, `~/.config/google-chrome`, `~/.var/app/...`) -
   never a refusal (the human decides about paths). Recommended: (b) now, (a) as a research item.
3. **P3, `--ask allow` and URLs** - options: (a) browser questions are never answered by `--ask allow` (they stay
   with the human, as a canary's do); (b) keep, as warned. Recommended: (a) - opening a page is the human's act.
4. **P5, Tor Browser's age** - a line in the start's notes with the pinned version and its release date, a warning
   once it is older than ~45 days (Tor Browser ships security releases about monthly), and the browser images in
   `sandbox-ai outdated` (0.2.3 lists agent images only; the Debian Chromium/Firefox of an old browser image misses
   security updates as well). Recommended: both.
5. **P4** - one sentence in the README's Tor Browser section: the agent cannot see where Tor Browser goes, but it can
   see that it is busy.

## 6. Decided by me (night mode)

- No code for "a `--service` with group 951 reaches Tor Browser's SocksPort": services are refused behind Tor, and Tor
  Browser needs Tor - unreachable; noted only.
- T2 and T3 fixed although T2 is unreachable today and T3's kernel behaviour is not provable here: both only narrow
  what the agent can do; T3 is named for the live check and is one line to revert.
- The main-branch fixes are not copied onto `review/interfaces-1-torbrowser`: the lead's merge brings them. Both
  branches add a check at the top of `net.own_port` (9222 and 9150): a small conflict, keep both.
- `feature/torbrowser` is based on 0.1.246, main is 0.2.3: its merge will need the usual rebase; `sandbox-ai outdated`
  (new in 0.2.3) should learn the `torbrowser` image there (proposal 4).
