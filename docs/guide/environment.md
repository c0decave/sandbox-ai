# GUI apps, toolchains and hardware

[Deutsch](de/environment.md) · [Guide index](README.md) · [README](../../README.md)

Browsers and GUI apps in the sandbox, build tools mounted in, and devices and GPUs.

**Contents of this page**

- [GUI apps and browsers](#gui-apps-and-browsers)
  - [The sandbox's own browser (`--browser`)](#the-sandboxs-own-browser---browser)
- [Toolchains: build tools mounted in](#toolchains-build-tools-mounted-in)
- [Hardware: devices and GPUs](#hardware-devices-and-gpus)
  - [1. A service on the host (safest)](#1-a-service-on-the-host-safest)
  - [2. `--device PATH`](#2---device-path)
  - [3. `--gpu`](#3---gpu)

**At a glance**

- **GUI apps and browsers:** `--gui` gives a virtual display, `--gui-vnc DIR` a VNC socket to watch it, `--browser` the sandbox's own browser ([GUI apps and browsers](#gui-apps-and-browsers)).
- **Toolchains:** build tools (Go, Rust, a JDK and more) are mounted in from a signed catalog with `sandbox-ai toolchain add NAME` ([Toolchains](#toolchains-build-tools-mounted-in)).
- **Hardware:** devices and GPUs are handed over by rule, asked first; the safest way is a service on the host ([Hardware](#hardware-devices-and-gpus)).

## GUI apps and browsers

| Option | Effect |
|---|---|
| `-gu`, `--gui` | Virtual X display `:99` (Xvfb); `DISPLAY` is set, `/dev/shm` enlarged for Chromium. |
| `-gs`, `--gui-screen WxHxD` | Screen size, default `1920x1080x24`. |
| `-gv`, `--gui-vnc DIR` | Implies `--gui`; VNC on the Unix socket `DIR/vnc.sock` (mode `0700`, no TCP). |
| `-gw`, `--gui-wayland` | Expose the host's Wayland socket: windows appear on your desktop. |

Xvfb and x11vnc run in the supervisor with every capability removed; the VNC
directory is hidden from the agent and must lie outside workspaces. View the
display with a client that speaks Unix sockets, e.g.
`vncviewer DIR/vnc.sock` (TigerVNC) or
`socat TCP-LISTEN:5901,bind=127.0.0.1 UNIX-CONNECT:DIR/vnc.sock` plus any
viewer on `127.0.0.1:5901`. `--gui-wayland` gives the agent access to your
compositor and prints a warning; X11 passthrough is deliberately not offered,
because X11 exposes the keystrokes and screen of every host window.

Browsers are not in the image; Playwright fetches them (network needed):

```bash
./sandbox-ai codex --workspace "$HOME/src/app" --gui --egress-all-allow \
  --state-dir "$HOME/.local/state/sandbox-ai/pw" --binary /bin/bash
# inside: uvx --from playwright playwright install chromium
#         uv run --with playwright python my_browser_test.py   # headless=False works
```

**Sound** (`--audio virtual`): a PulseAudio server inside the sandbox, with a
null sink: what programs play can be recorded from its monitor (text to speech,
screen videos with sound, `ffmpeg -f pulse -i sandbox.monitor`), and nothing
reaches your sound card or your microphones. It runs as a user of its own,
without capabilities; the agent's programs find it through `PULSE_SERVER`. The
image needs PulseAudio: `sandbox-ai images recipe media --from claude` makes the
variant `media` (ffmpeg, PulseAudio, SoX, espeak-ng, ImageMagick, scrot, Piper),
`sandbox-ai build media` builds it, `--image-variant media` starts it. Without
PulseAudio in the image the start says so and goes on without sound. Playing
through your own speakers is not offered: your sound server would hand the
sandbox your microphones as well.

### The sandbox's own browser (`--browser`)

| Option | Effect |
|---|---|
| `-bw`, `--browser [chromium\|firefox\|torbrowser]` | Podman: a browser in its own container beside the agent, in the sandbox's pod; Chromium when no KIND is given. `torbrowser`: [Tor Browser](#tor-browser---browser-torbrowser), only with a Tor profile. |
| `-bc`, `--browser-control human\|agent\|both` | Who drives it: `human` (the default: you, in the app; the agent reaches nothing of it), `agent` (the agent, on `127.0.0.1:9222` in the pod: Chromium's DevTools Protocol, Firefox's and Tor Browser's WebDriver BiDi with the MCP server `sandbox-browser`), `both`. |
| `-bp`, `--browser-profile fresh\|session\|DIR` | Its profile: `fresh` (the default: new at every start, gone with the run), `session` (kept with the session, beside its HOME and never in it), or an absolute folder of yours (outside workspaces). A kept profile is made yours alone (0700) and is used by one run at a time. |
| `-bt`, `--browser-tor-security standard\|safer\|safest` | Tor Browser's security level (`--browser torbrowser`): `safer` by default, set at each start of it. |

```bash
sandbox-ai build browser                          # once: localhost/sandbox-ai-browser
sandbox-ai claude --browser                       # Chromium for you; the app's Browser button shows it
sandbox-ai claude --browser --browser-control agent   # the agent's browser (Playwright connect_over_cdp)
sandbox-ai claude -bw firefox -bp session         # Firefox ESR, its logins kept with the session
```

**Where it runs.** Its own container (`POD-service-browser`) of
`localhost/sandbox-ai-browser`, which `sandbox-ai build browser` makes from
Debian's own packages (chromium, firefox-esr, Xvfb, x11vnc, NSS's certutil),
its Debian base pulled once and pinned by its digest (the image is labelled
`sandbox-ai.base=docker.io/library/debian@sha256:...`). It is started like a
[service](install.md#your-own-images-services-beside-the-agent-bases-of-variants):
created, initialised, proven to be in the pod's user namespace and - with
`--vpn` - behind the VPN's kill switch, and only then started, once the
supervisor's firewall and proxy are up. Its runtime runs as the pod's root
(your user on the host, as the agent's processes), so that the display's
socket folder and a kept profile stay yours; without new privileges, with a
read-only root and `/tmp` a tmpfs. Chromium and Firefox with a fresh profile
(the default) run as a user of their own (uid 953) without capabilities:
their container shares only the pod's network with the agent, so the
approvals' questions can name their lookups and connections only by that
user - "asked by the session's browser" - never as the agent's. For that
alone its runtime holds the capabilities to change to that user and stop the
browser (`setuid`, `setgid`, `kill`, and `setpcap`, with which the display's
processes drop every capability); the display and the browser have none. A
kept profile (`session`, a folder of yours) and Tor Browser run as the pod's
root without capabilities (another user's files in your folder would not be
yours on the host). So does a browser that cannot become its own user after
all (a container of an older sandbox-ai, a kernel that refuses the switch):
it still starts, without capabilities, its runtime then drops its own, and
`sandbox-ai browser status` and the app's view of the browser say why. A file of a workspace that only you may read (mode 0600)
does not open in a browser of its own user. Chromium's own sandbox does not
run (the container is the boundary; Chromium shows a note about
`--no-sandbox`); Firefox and Tor Browser keep their seccomp sandbox without a
user namespace of their own (`MOZ_ASSUME_USER_NS=0`: in the container theirs
crashed every tab). Bubblewrap has no pod: `--browser` is refused there.

**A browser that ends is said.** Its runtime starts it again when it ends (a
closed window, a crash) and says how it ended (`signal SIGSEGV`, `exit status
1`); after 20 ends within 10 minutes it is not started again, and says so.
An x11vnc that ended is started again alone (the browser keeps its pages);
when its X server ended, the browser is started again with it, said the same
way - also for a browser on another host (its `sandbox-ai list --json` names
it). A container that ended (its runtime killed, e.g. by the out-of-memory killer
at the browser's 2 GiB limit, or the container stopped or removed) is said
too, with its exit status. `sandbox-ai browser status NAME` and the app's view
of the browser show all of it (the app: "Its browser does not run: …" and
*Start it again* instead of reconnecting); `sandbox-ai browser start NAME`
starts it anew. A browser tab closes by itself only when its session ended
(said in the tab first), never while its session runs - also for a session on
another host, and for one that runs on without its supervisor (orphaned). On a
macOS host the view's relay that ended is started again by the view (through
`sandbox-ai browser status`).

**Where the browser's logs are.** RUNS is `$XDG_RUNTIME_DIR/sandbox-ai/runs`
(Linux, e.g. `/run/user/1000/sandbox-ai/runs`), else
`$XDG_STATE_HOME/sandbox-ai/runs` (`~/.local/state/sandbox-ai/runs`, also on
macOS); RUN is the run's id (`sandbox-ai browser status NAME --json`: `run`,
`container`).

- `sandbox-ai browser status NAME` (`--json`: `display`, `container` with
  exit code and `oom_killed`) - how it ended, and the way on.
- `podman logs RUN-POD-service-browser` (the `container` of the status) - the
  browser's own output while the run lasts; `podman inspect` of it says its
  exit code and `OOMKilled`.
- `~/.local/state/sandbox-ai/logs/PROJECT-HASH/service-browser-RUN.log` - that
  output kept once the browser was stopped or the run ended (`sandbox-ai logs
  NAME` lists the folder).
- `RUNS/RUN.browser-vnc/display.json` - the runtime's word on its display:
  `ended` (how it ended last, how often), `gone` (why it is not started again),
  `refused`, `root`, its size.
- macOS only: `RUNS/RUN.browser-view/relay.log` - the relay between the app
  and the browser's container (`podman exec` into podman machine) and what it
  could not do.
- `sandbox-ai logs NAME --supervisor` (the session's `supervisor.log`, in
  `~/.local/state/sandbox-ai/sessions/NAME/`) and `sandbox-ai logs --launcher`
  (`~/.local/state/sandbox-ai/launcher.log`: every `browser start`/`stop`).
- The app: `~/.local/state/sandbox-ai/app.log` (the `[browser]` lines: opened,
  connected, lost, ended, closed and why).

**Nothing of its own on the network.** Each of the browser's own calls home
would be an approval question (and behind Tor a link between your visits), so
they are off: Chromium's flags (no background networking, component updates,
pings, network time) and its policies (no sync or sign-in, metrics, Safe
Browsing, variations, network time, password leak check, DNS over HTTPS, QUIC,
and no extension may be installed) - the policies are mounted from the session
folder at every start, so an image built before one was added has it too;
Firefox's `user.js` (no DNS over HTTPS, HTTP/3, prefetching, Safe Browsing
lists, telemetry, studies, push service, extension installs and updates, breach
alerts) and its policies. The session's browser has no extensions.

**A browser on another host.** The app shows the browser of a start on a [host](hosts.md) like a local one (*Browser*, a terminal tab's *Browser ▸*): the display's socket is on that host, so the app forwards it with `ssh -N -L` (the host's own SSH settings, a connection of its own, `ExitOnForwardFailure`) to a socket in a private folder of yours (0700, under `$XDG_RUNTIME_DIR/sandbox-ai/fwd`, a path short enough for macOS). It ends with the browser's tab or window and with the app; a forward that dropped is said in the tab, and *Reconnect* makes it again. The host needs a sandbox-ai that lists its browser's display (*Update sandbox-ai*); the web interface has no display of a browser.

**The agent's control.** With `agent` or `both` Chromium's DevTools listen on
`127.0.0.1:9222` of the pod and the agent is told so
(`SANDBOX_AI_BROWSER_CDP=http://127.0.0.1:9222`; the sandbox-ai skill explains
it): Playwright's `chromium.connect_over_cdp("http://127.0.0.1:9222")`, or a
Playwright MCP server started with `--cdp-endpoint http://127.0.0.1:9222`.
Whatever runs in the pod reaches that port (your services too); so it is refused
as a host port (`--allow-host-port 9222`) or a service's port beside it. With `both`,
whatever you sign in to there the agent can use. With `human` there is no
control port at all.

**Firefox and Tor Browser, driven by the agent.** They speak no DevTools
Protocol (Firefox dropped it in version 129), but WebDriver BiDi, the W3C
protocol, through their own Remote Agent: with `agent` or `both` the browser is
started with `--remote-debugging-port 9222`, and BiDi answers at
`ws://127.0.0.1:9222/session` - nothing is installed beside it (no geckodriver,
no Selenium). The agent's harness gets the MCP server **`sandbox-browser`**
(`browser_mcp.py`, put into the run's session folder and started by the harness
as a stdio server): the tools the Playwright MCP server offers for Chromium -
`browser_navigate`, `browser_snapshot` (the page as an outline whose elements
carry refs), `browser_click`, `browser_type`, `browser_select_option`,
`browser_press_key`, `browser_take_screenshot`, `browser_evaluate`,
`browser_tabs`, `browser_wait_for`, `browser_console_messages`,
`browser_handle_dialog`. The agent is told `SANDBOX_AI_BROWSER_BIDI` and
`SANDBOX_AI_BROWSER_MCP`; from a shell (or for a browser added while it runs,
whose server its harness does not name yet) `python3
/sandbox/session/browser_mcp.py --call TOOL '{...}'` does one call. What holds
as for Chromium: the agent reaches that port and nothing else of the browser -
not its display, not its VNC socket. And the Remote Agent gives no privileged
access without `--remote-allow-system-access`, which is never passed: the agent
drives pages, never the browser's own code, files or container (checked with
Tor Browser 16.0.1: "System access is required"). A page cannot open the port
(an Origin or a foreign Host is refused). Firefox keeps one BiDi session at a
time: the server ends its own when it ends. While the agent drives it,
`navigator.webdriver` is true in its pages - sites can tell.

**Modes and platforms.** `paranoid` refuses `--browser` (as it refuses
`--gui`); `high` refuses a folder of yours as the profile of a browser the
agent drives. The administrator's policy can forbid `--browser` or one of its
values. On macOS (podman machine) the socket lives in the machine's VM, which
macOS cannot connect to through a shared folder: a helper process of the start
relays the view out of the VM (`podman exec` into the browser's container, one
per viewer) and ends with the start, so the app, the web interface and a viewer
of yours connect as on Linux. Tor Browser does not run on macOS at all: no Tor
start there opens its SocksPort.

**While it runs.** A start begun without `--browser` gets it later, the same
container in its pod - the same checks, image, network, CA, display socket,
limits and labels; it goes with the run:

```bash
sandbox-ai browser start NAME                     # its own kind, else asked which opens now; the app shows it
sandbox-ai browser start NAME --control agent     # the agent's (on 127.0.0.1:9222: DevTools or WebDriver BiDi)
sandbox-ai browser start NAME firefox --profile session --keep   # kept for its later starts too
sandbox-ai browser status NAME                    # what it has; browser stop NAME ends it
sandbox-ai browser size NAME 1920x1080            # its display itself at that size (not only scaled)
sandbox-ai browser start NAME --size 1600x1000    # the same, once it runs (the default is 1280x800)
sandbox-ai browser open NAME ./report.html        # a file of its workspace (or an http(s) address) in its browser
```

Without KIND it takes the browser the session predefines - its own `--browser`
options (the Board's Browser part may have added them after the run began), else
the kind chosen at its last `browser start` (kept with the session). When none
is set it asks **which browser opens now**: on a terminal a numbered choice, each
kind with the line that tells it apart (who can drive it, what sites see);
without a terminal, with `--yes` or `--json` it takes Chromium and says so. The
app and the web ask the same in one dialog (`--dry-run`: the checks and the
plan; `--json` for programs). The agent was started without it: its
environment does not name the browser; with `agent` or `both` its intro
(`/sandbox/session/INTRO.md`) is rewritten with the DevTools address - tell it
to look. It is in the start's history, the run's activity and report, and in
`sandbox-ai keep`'s list (the stop question offers `--browser` for the project
file); `--keep` puts it into the start's options at once. A refusal says why
and what helps: paused (resume it first), Bubblewrap or a run of an older
sandbox-ai (the restart that gives it), the image missing (`sandbox-ai build
browser`, offered on a terminal and in the app), the DevTools port in use in the
sandbox already (a program of the agent listens there).

**Open a file in it.** The browser has the start's workspaces mounted
**read-only** at the paths the agent sees (`/work`, `/workspaces/NAME`) - the
same files, on the same network and firewall, so nothing new reaches it (not with
`--hide`, which hides files from the agent that the browser would see: it gets no
workspace then, also when the run's `--hide` list is not empty; a workspace
added with `workspace add` after the browser started is not in it until you stop
and start it). **`workspace remove` reaches the browser:** a mount cannot be
taken from a running container (and an agent-driven Chromium could still read
the removed folder), so a browser that has the folder mounted is made again
without it - `browser stop` and `browser start` with the settings it had - and
one line says that it was restarted and its tabs closed; where it cannot be
started again (the run cannot take one while it runs, the image is gone) it
stays stopped and the line says why. `sandbox-ai browser open NAME PATH`
(also `--dry-run`, `--json`) opens a file or folder of them there: PATH is a path
on this machine, the agent's path (`/work/a.html`) or a `file:///` URL of that;
an http(s) address opens as well. Anything outside the workspaces is refused
(`..`, a link that leads out, control characters, `file:///etc/passwd`), first
by the launcher and again by the browser's runtime, which resolves links in the
container. Chromium opens a new tab; Firefox and Tor Browser are started again
on it (their open tabs close). A page in a workspace runs scripts in the
sandbox's browser, never in yours; behind Tor Browser what a page loads comes
through Tor. The file:/// form gets the same look on this machine as a path (a link out, a
file that is not there). A browser of an older sandbox-ai has no workspace - nor
one whose record does not name the host folder of its mounts, or whose mount at a
path is another folder than the run has there now (removed, added again): the
refusal says `sandbox-ai browser stop NAME`, then `browser start NAME`. The app's Files page
has it in the menu of a file: **Open in the session's browser** (and **Open in
the system browser**: your own default browser, outside the sandbox, with your
profile - for a file of this machine; the status line warns for HTML). It hands
over only what a browser renders - a page (HTML, XHTML, SVG), an image, a PDF,
text (JSON, XML, CSS, JS, plain text), sound and video a browser plays - and only
a regular file with no executable or set-ID bit: the system would run or install
anything else (`.command` and `.terminal` open in Terminal, `.jar`, `.pkg`,
`.dmg`); for those the entry is disabled and its tooltip says why.

**Where 127.0.0.1 is.** The browser shares the pod's network namespace: 127.0.0.1
in it is the sandbox's own loopback - what the agent, Cairn (its board at
127.0.0.1:8000) or a service serves there -, never your machine's; only the
ports released with `--allow-host-port` reach your machine's, and the start's
notes and the app's view name them. With `--cairn` it opens on Cairn's board;
the notes say so ("127.0.0.1:8000 is this sandbox, not your machine").

**Larger, maximised, always framed.** In the app the browser's view sits in
a coloured frame of the app's (the theme's accent) whose title strip says
what it is - "AI sandbox NAME: its browser (Chromium)", behind Tor a badge
and a second line in Tor's purple, and an icon for who controls it (you only,
you and the agent, the agent only: its words on hover; the link to the display
is an icon too, a line of words only while it connects or something is wrong) -
at every size. The
frame is drawn by the app outside the area the display is painted in: a
page cannot draw over it. Maximize (or Shift+F11, which the browser never
gets; F11 alone stays the page's) fills the app's window with it - in the
Operator its window, the other panes come back on Restore, the saved
layout is not touched; a browser in a window of its own is maximised or
full screen. Display size makes the display itself larger, not only
scaled: Fit the display to the view, a common size (1024×768 to 2560×1440) or
Other size… typed, kept per session (`sandbox-ai browser size NAME
WIDTHxHEIGHT` from a terminal, `browser start NAME --size WIDTHxHEIGHT` at its
start). Reconnect connects to the display again from the first try and says
that it does and how it went. The right click on a terminal tab (and on the
browser's tab, its row among what a session runs on the Sessions page and the
Board's Browser part) has Browser: Open, Reconnect, Other browser… (the one
dialog: Chromium, Firefox ESR or Tor Browser, and who drives it; a browser that
runs is replaced) and Stop its browser. Its Xvfb is started at the largest size, 2560×1600 - Xvfb's
RandR resizes only within the size it was started with - and set to
1280×800 at once; the screen and the browser's window then follow the size
asked for, and x11vnc tells the viewer. The largest costs memory from the
start: 16 MiB for Xvfb's screen (4 MiB at 1280×800), a copy in x11vnc of
the size shown and the browser's own buffers for a window that size; the
container's limits stay. The size is asked for through the run's display
folder, which only you and the browser's container reach - never the
agent; sizes outside 640×480 to 2560×1600 are refused. A browser started
by an older sandbox-ai keeps its size (scaled smoothly; stop and start it
again). The web interface only starts the browser: it has no view of it.
#### Tor Browser (`--browser torbrowser`)

```bash
sandbox-ai build tor && sandbox-ai build torbrowser   # once (archive.torproject.org while it builds)
sandbox-ai vpn add anon --tor                         # a Tor profile (no --socks needed)
sandbox-ai claude --vpn anon --browser torbrowser     # Tor Browser beside the agent, for you
sandbox-ai claude --vpn anon -bw torbrowser -bt safest   # its security level: no JavaScript at all
```

**What it is.** The Tor Project's own Tor Browser for Linux (x86_64 and
aarch64: the Tor Project builds both; another architecture is refused at the
build), at the version `sandbox/torbrowser_fetch.py` pins with its release date
and its SHA-256 per architecture. `sandbox-ai build torbrowser` downloads it
from archive.torproject.org (dist.torproject.org second) and installs it only
when its SHA-256 is the pinned one **and** its signature verifies with gpgv
against the Tor Browser Developers' signing key committed beside it
(`sandbox/torbrowser-signing-key.asc`, primary key `EF6E 286D DA85 EA2A 4BA7
DE68 4E2C 6E87 9329 8290`, pinned by fingerprint and file hash). Its own tor
and pluggable transports are removed from the image; its updater, telemetry and
extension updates are off (its policies). It is never in an agent's image.

**Only with Tor.** It runs only with a Tor profile as `--vpn`; otherwise the
start is refused with the reason: without Tor it would either fail or start a
tor of its own through the firewall, and a tor of its own is never allowed. It
starts none (`TOR_PROVIDER=none`, `TOR_SKIP_LAUNCH=1`, its launcher off) and
uses a SocksPort of the Tor container, `127.0.0.1:9150` (Tor Browser's own
flags: circuits isolated per site). Its container runs with a group of its own
(951): the agent's firewall lets only that group reach the port, and nothing
else of that group leave - the agent cannot reach Tor Browser's port, and Tor
Browser reaches nothing but Tor, not the pod's loopback, not a lookup.

**While it runs.** Every Tor start where Tor Browser can run has that
SocksPort ready - not in the modes `high` and `paranoid`, not under a policy
that forbids `--browser`, not on macOS or with `--podman-url` - guarded the same
way: while no Tor Browser runs nothing in the pod has group 951 (the agent
and the proxy cannot take it on, a `--service` with it is refused), so nothing
reaches the port, and only tor may answer there. So `sandbox-ai browser start
NAME torbrowser` - the app's Browser button, the Operator, the Board's
Browser part - starts it in a running Tor session without a restart (asked
first which browser opens, Tor Browser first there); a Tor run of an older
sandbox-ai (or one started without the port) offers the restart, a run without
Tor is refused with your Tor profiles named (or `sandbox-ai vpn add NAME --tor`).
`--allow-host-port 9150` is refused in every Tor start that has the port.

**Not inspected.** Its connections go straight to Tor's SocksPort, past the
connection proxy, on purpose: TLS inspection would change its TLS fingerprint
and break what makes Tor Browser users look alike. So what passes it is **not
inspected** and not logged one by one (the connection log says it once:
`"event": "tor-browser"`, "Tor Browser, not inspected"), the **privacy check
of uploads does not see it**, and approvals and canaries do not apply - it is
your browser, not the agent's. The start, the dry run and the app's Browser tab
say so. The kill switch still holds: `sandbox-ai net cut` (every mode but
`local`) stops it, open connections too. No CA of the run goes into it.

**Yours, or the agent's when you choose so.** `--browser-control agent` or
`both` lets the agent drive it through its WebDriver BiDi, as Firefox above -
your choice, never refused, and said before it runs: what the agent sends
through it is not inspected either (it passes the connection proxy, the privacy
check, approvals and canaries by, like your own browsing there); the agent can
change its settings (its preferences page, the security level among them - each
start sets the level again); and sites can tell a driven Tor Browser
(`navigator.webdriver`), which weakens what makes Tor Browser users look alike.
Keep the security level at `safer` or `safest`. Its container's group answers
the agent on that port and nothing more (only replies, from the loopback to the
loopback). Its profile is fresh by default; `session` or a folder keeps
one, and the start warns that sites can link the runs then. *New identity* in
its tab of the app starts it again on new circuits for every site, a fresh
profile emptied first. `--browser-tor-security` sets its security level at each
of its starts (`safer` by default: no JavaScript JIT, JavaScript only on HTTPS
sites; `safest`: none at all; `standard`: Tor Browser's own default). The mode
`high` refuses it (as it refuses `--no-inspect`), `paranoid` every browser; a
page of the pod's loopback (Cairn's board) is not for it, so `--cairn` is
refused with it. The preset `tor-browser` is the `tor` preset with Tor Browser.

## Toolchains: build tools mounted in

The agent images are small: no Go, no Rust, no JDK. A **toolchain** is a compiler or interpreter with its package
manager, kept in a store on your host and mounted **read-only** into a sandbox at `/opt/toolchains/NAME`, its
commands on the agent's PATH. The agent builds in its own shell, under the sandbox's rules; nothing of a toolchain
runs on your host. Every agent, Podman and Bubblewrap.

```bash
sandbox-ai toolchain catalog                 # what the signed catalog offers for this machine
sandbox-ai toolchain add go                  # download, check, unpack into the store
sandbox-ai claude --toolchain go             # at a start (repeatable: --toolchain jdk --toolchain node)
sandbox-ai toolchain attach go               # into the running sandbox (RUN may be named: attach RUN go)
sandbox-ai toolchain detach go               # and out again
sandbox-ai toolchain list                    # the store; list --run [RUN]: a running sandbox's toolchains
sandbox-ai toolchain show go                 # commands, variables, registries, what it needs, its sources
sandbox-ai toolchain remove go               # out of the store
sandbox-ai toolchain update                  # the newest version of each installed line (asked first)
```

In a project file it is one of the `"options"`: `["--toolchain", "go"]`.

**Versions.** The catalog has older versions of several toolchains beside the newest (JDK 17 and 11, Node.js 24 and
22, Python 3.13, 3.12 and 3.11, Go 1.26, Rust 1.98 and 1.97: the lines their projects still support), and the store
keeps versions side by side. `NAME` is the newest - of the catalog for `toolchain add`, of the store at a start or an
attach -; `NAME@VERSION` is that version, or the newest whose version starts so up to a `.`, `+`, `-` or `_`: a
major or a line.

```bash
sandbox-ai toolchain catalog                 # NAME column: jdk (21.0.13+9), jdk@17 (17.0.21+9), jdk@11 ...
sandbox-ai toolchain add jdk@17              # the newest 17.x of the catalog, beside jdk 21 in the store
sandbox-ai claude --toolchain jdk@17         # it; --toolchain jdk is the newest in the store
sandbox-ai claude --toolchain python@3.12 --toolchain node@22
```

Each version is mounted at `/opt/toolchains/NAME`, so a sandbox has one version of a toolchain: two of one name at a
start (`--toolchain jdk --toolchain jdk@17`) are refused with the reason, and `attach` of another version than the
one attached says to detach that first. A toolchain another requires is its newest unless the start names a version
of it (`--toolchain rust@1.98` brings the newest `cc`). `toolchain list` and `catalog` show each version with what to
give for it (`jdk@17`); `remove jdk@17` takes those versions out, `remove jdk` every one. A store of an older
sandbox-ai (one version per name) is read as it is.

**Updates of a line.** `sandbox-ai toolchain update [NAME[@LINE]...]` reads the catalog (its signature checked as
`add` checks it) and gives each installed line its newest version: `jdk` 17.0.20 -> 17.0.21, never 17 -> 21 (another
line is a choice: `toolchain add jdk@21`). A line is what the catalog's versions of a name tell apart (JDK 21/17/11:
the major; Python 3.14/3.13: two numbers; a name with one version: all but its patch level). The new version goes
beside the old one, and new starts take it (`jdk@17` is the newest 17); the old one is removed once no running
sandbox mounts it (now, or by a later update or `sandbox-ai outdated --check`; `--keep` keeps it). The same version
rebuilt in the catalog (another SHA-256: a recipe changed) is taken in place, once no sandbox mounts it. `--check`
only says it, `--yes` for scripts, `--unsigned` for one added unsigned (never in high and paranoid), `--json`;
android-sdk's license counts as accepted when it was for the version it replaces. What does this by itself: [what
runs](install.md#what-runs-mcp-servers-toolchains-images-sandbox-ai-outdated).

The language presets bring theirs (`--preset python`, `node`, `rust`, `go`, `jvm`, `dotnet`, `c-cpp`, `zig`,
`qt-python`, `qt-cpp`;
`development` brings python and node, `data-ml` python). A start that names a toolchain the store lacks offers
to add it from the signed catalog: on a terminal it asks, `--fix` adds it, `--fix-plan` lists it, the app asks in
its window.

**Qt for Python.** `pyside6` is PySide6 with Qt itself - The Qt Company's own wheels from PyPI: every module of the
open-source edition (Core, Gui, Widgets, Qml, Quick and Quick Controls, Network, Sql with SQLite, Svg, WebSockets,
Charts, Graphs, 3D, Quick 3D, Multimedia, WebEngine, Pdf ...), the platforms offscreen, xcb and wayland, and the
tools `pyside6-uic`, `pyside6-rcc`, `pyside6-designer`, `pyside6-linguist`, `pyside6-assistant`, `pyside6-lupdate`,
`pyside6-lrelease`, `pyside6-qmllint`, `pyside6-qmlformat`, `pyside6-qmlls`. `pyside6` is Qt 6.12, `pyside6@6.11`
the long-term line. It brings the toolchain `python`.

```bash
sandbox-ai toolchain add pyside6             # about 175 MB to download, 660 MB in the store (and python)
sandbox-ai claude --toolchain pyside6        # python3 -c "from PySide6 import QtWidgets, QtQuick" works
sandbox-ai claude --preset qt-python         # the same as a preset; its registries closed until you open them
sandbox-ai claude --toolchain pyside6 --gui  # a real window on the sandbox's display (Designer, your program)
```

**Qt for C++.** `qt` is the Qt SDK - the open-source builds of download.qt.io that the Qt installer installs:
headers, libraries, CMake packages, mkspecs, plugins, QML modules and the tools `qmake`, `qt-cmake`, `moc`, `uic`,
`rcc`, `lupdate`, `lrelease`, `designer`, `linguist`, `assistant`, `qmllint`, `qmlformat`, `qmlls`, every module as
in `pyside6`. `qt` is Qt 6.12, `qt@6.11` the long-term line; it brings `pyside6` (and so `python`):
`--toolchain qt` is Qt for C++ and for Python.

```bash
sandbox-ai images recipe gcc --from claude && sandbox-ai build gcc   # once: GCC, make, CMake, Ninja
sandbox-ai claude --preset qt-cpp                                    # --toolchain qt, --image-variant gcc
sandbox-ai claude --toolchain qt --image-variant gcc --gui           # by hand, with a display
```

**Security tools.** `security` is a command-line toolchain for authorised testing, with exactly these tools: **ffuf**
(web fuzzer), **WhatWeb** (web fingerprinting), **gowitness** and **aquatone** (page screenshots) and **sqlmap** (SQL
injection). WhatWeb runs on a portable Ruby built into the toolchain, with its gems vendored; the two screenshot
tools use Chrome for Testing's `chrome-headless-shell`, which the toolchain starts with `--no-sandbox` (Chrome's own
sandbox needs user namespaces a process inside sandbox-ai's rootless sandbox does not get: the whole browser already
runs inside that sandbox, with its firewall and file scope); sqlmap runs on the image's `python3` and writes below
`~/.local/share/sqlmap`. No tool updates itself or phones home, nothing is fetched at run time, and the toolchain opens
no host: the tools reach what the run's allow-list opens (`--allow-host`), nothing else. aquatone has been
unmaintained since 2019 (its last release). x86_64 and aarch64; about 140 MB to download, 520 MB in the store. It needs
glibc 2.25 and Chromium's runtime libraries, which every agent image has.

```bash
sandbox-ai toolchain add security
sandbox-ai claude --toolchain security --allow-host target.example   # ffuf, whatweb, gowitness, aquatone, sqlmap on PATH
```

**Where they come from.** `toolchains.json` of
[sandbox-ai-mcp](https://github.com/c0decave/sandbox-ai-mcp), signed with the same key as its MCP catalog
(`sandbox/mcp-signers`; see [Servers from an MCP catalog](mcp.md#servers-from-an-mcp-catalog)). Each entry is built by
that repository's CI from the upstream release, pinned by URL and SHA-256 (and its upstream signature where one is
published, each release at least 14 days old), and was used to compile and run a hello world through sandbox-ai's
own mount under Podman and under Bubblewrap before the catalog was signed. `toolchain add` takes an entry only
from a catalog whose signature verifies, checks the archive against the entry's SHA-256 before anything is
unpacked, and unpacks it without trusting it (no path that leaves the tree, no device, no set-user-ID bit) into
`~/.local/share/sandbox-ai/toolchains/`, read-only. `--catalog FILE_OR_URL` reads another catalog; `--unsigned`
takes an entry of a catalog nobody signed (your own) - never one whose signature is bad - and every start with
such a toolchain says so.

**A toolchain built on your machine: the Android SDK.** `android-sdk` is in the catalog as a signed **recipe**, not
as an archive. The Android SDK is published under the Android Software Development Kit License Agreement
(https://developer.android.com/studio/terms), whose section 3.4 forbids copying and redistributing the SDK or any
part of it: nobody but Google may hand it to you, so sandbox-ai and its catalog ship nothing of it. What is signed
is the list of Google's own files, each with its size and SHA-256 (and Google's SHA-1).

```bash
sandbox-ai toolchain add android-sdk         # says the license and asks; then fetches, checks, builds the tree
sandbox-ai toolchain add android-sdk --accept-android-sdk-license     # for a script: you accept it by the option
sandbox-ai toolchain add android-sdk@36      # another API level (36, 35), beside it in the store
sandbox-ai claude --toolchain android-sdk    # ANDROID_HOME, ANDROID_NDK_HOME, adb ...; brings the toolchain jdk
```

`toolchain add` checks the catalog's signature, says the license and asks - on a terminal; the app asks in its
window; without either only the option accepts; the security modes `high` and `paranoid` never ask (the option or
nothing). Then each file is fetched from `dl.google.com` on your machine, held to the recipe's size and hashes
before it is unpacked, unpacked without trusting it and kept read-only in your store: about 1.1 GB to fetch, 3 GB
in the store, x86_64 only (Google ships its Linux SDK tools for no other architecture). A line is one API level -
`android-sdk`: the platform `android-37.0` with build-tools 37.0.0; `android-sdk@36`, `android-sdk@35` - with
platform-tools (adb, fastboot), the command-line tools, the NDK r30 and CMake 4.1.2 and 3.22.1. It requires the
toolchain `jdk` (the JDK, Gradle, Kotlin), added and mounted with it, and opens `dl.google.com` and
`maven.google.com` beside the jdk's registries.

**What a toolchain needs.** Under Podman the sandbox's `/usr` is the agent image's, under Bubblewrap it is your
host's. A toolchain brings everything but the kernel, the C library and the few libraries its entry names
(`sandbox-ai toolchain show NAME`: `needs: glibc 2.28+, libstdc++.so.6`). A host below that is refused with the
reason before anything is mounted; an image of your own (`--image`) is not known and gets a note. A library the
agent's image lacks is looked up in the image itself (`ldconfig -p`, no network); one it really lacks is offered as
the image's extension with its Debian package and a rebuild (`images extend AGENT --add-os PKG`, then the build),
and a Bubblewrap start whose host is too old is offered under Podman (`--backend podman`).

**In the sandbox.** `/opt/toolchains` is a folder of the run on your host, read-only in the sandbox: sandbox-ai
writes one small wrapper per command into `/opt/toolchains/bin` (first on the agent's PATH; the supervisor's own
processes do not use it) and the toolchains' variables (`JAVA_HOME` ...) into `/opt/toolchains/env.sh`. A
toolchain's command comes before the image's of the same name (`node`, `python3`); the image's is still there by
its path. Package managers keep their caches in the sandbox's HOME as always (`~/go`, `~/.cargo`, `~/.m2`,
`~/.npm` ...): nothing is ever written into a toolchain. A toolchain's variables never steer code it does not
ship: an entry that sets one that decides what the loader, an interpreter, a shell, git, the agents or sandbox-ai's
own hooks load or read (`LD_*`, `GCONV_PATH`, `LOCPATH`, `GLIBC_TUNABLES`, `PYTHON*`, `NODE_*`, `PERL5*`, `RUBY*`,
`BASH_ENV`, `PATH`, `GIT_*`, `XDG_*`, `CLAUDE_*`, `CODEX_*`, a proxy or a certificate file ...) is refused - in the
catalog, and at a start or an attach for one added before (`toolchain list` names it, `toolchain remove` takes it
out). The one exception: `PYTHONPATH` as one folder of the toolchain's own read-only tree (`pyside6`: its Python
packages); any other value of it is refused.

**Into a running sandbox.** `toolchain attach` runs nothing in the sandbox: a helper of your own user - the one
`devices add` and `workspace add` use - enters the sandbox's user namespace, clones the store's tree, makes the
clone read-only, `nosuid`, `nodev` and mounts it in each of the sandbox's own mount namespaces (Linux 5.12 or
later). A command the agent starts afterwards finds the toolchain at once (the folder was on its PATH from the
start); each new `bash -c` also has its variables (`BASH_ENV`), a shell that is already open reads them with
`. /opt/toolchains/env.sh`. `detach` takes the commands away first, then unmounts - refused while a process of
the sandbox still runs from the toolchain or has a file of it open (`--force` detaches it anyway). A toolchain
given at the start stays for the run; `detach` takes it out of the session's options and offers the restart
without it. One attached to a session is kept in its options, so a restart starts with it. A toolchain another
one requires (`jdk` for `android-sdk`) is detached after those, asked first; `toolchain remove` of one a running
sandbox uses asks to detach it there (or stop that run, for one given at its start) first. On macOS a toolchain is given at a start only (the sandbox's namespaces are in `podman machine`'s VM), and so is
it for a run of an older sandbox-ai or on another Podman service: there `attach` keeps `--toolchain NAME` in the
session's options and says so - the restart `sandbox-ai resume NAME --restart` starts with it (a run without a kept
session: `sandbox-ai resume NAME --restart --toolchain NAME`).

**The network.** The registries a toolchain names (`proxy.golang.org`, Maven Central, `registry.npmjs.org` ...)
are opened with it, as `--allow-host` and the host sets (`--allow-github` ...) open hosts; the start says which, the plan
(`--dry-run`) lists them under `toolchain_hosts`, and for a running sandbox `attach` goes through
`sandbox-ai net allow`. In the modes `high` and `paranoid`, which refuse every option that opens a host, the
toolchain is mounted and its registries stay closed - a connection there is asked or refused as the mode does
with any other. `--toolchain-offline` (and `toolchain attach --offline`) mounts without opening anything;
`--offline` does too. The package guard and the secret guard hold for these hosts as for all others.

## Hardware: devices and GPUs

Out of the box a sandbox sees no host hardware: Podman and Bubblewrap give it
its own minimal `/dev`, and `--mount` refuses device files. There are three
ways to give the agent hardware, the safest first:

| Way | How | Isolation | Works out of the box? |
|---|---|---|---|
| 1. Service on the host | The device stays on the host; a program there offers it over TCP, the sandbox may reach that port | No host driver reachable, replugging does not matter | You run and set up the service |
| 2. `--device PATH` | The device file itself | The agent talks to the device's driver in your host's kernel | Often (see table below) |
| 3. `--gpu nvidia\|dri\|rocm` | All GPU devices in one option | As `--device` | Yes for NVIDIA with CDI; Intel/AMD need GPU libraries in the image |

`sandbox-ai claude --help` sums this up at its end.

### 1. A service on the host (safest)

The agent gets a network port, not a device. With Podman,
`--allow-host-port PORT` makes `127.0.0.1:PORT` in the sandbox reach the same
port on the host's loopback; with Bubblewrap use `--allow-tcp HOST_IP:PORT`.

| Hardware | On the host | In the sandbox |
|---|---|---|
| Serial port (microcontroller) | `ser2net` with RFC 2217, or `socat TCP-LISTEN:4000,bind=127.0.0.1,fork,reuseaddr FILE:/dev/ttyACM0,raw,echo=0` | `--allow-host-port 4000`; esptool and pyserial speak `rfc2217://127.0.0.1:4000` (ser2net) or `socket://127.0.0.1:4000` (socat) |
| Debug probe (JTAG/SWD) | `openocd` (GDB port 3333) or a GDB server | `--allow-host-port 3333`; `target extended-remote 127.0.0.1:3333` |
| Android device | `adb start-server` (port 5037) | `--allow-host-port 5037`; `adb -H 127.0.0.1 -P 5037 ...` (the image variant `android` brings adb, fastboot, apktool, smali, jadx and Frida: `sandbox-ai images recipe android --from AGENT`; the preset `android-debugging` sets it all up). A device for an adb server beside the sandbox instead - the agent gets no USB device: `--service adb:device=usb:VID:PID` (`sandbox-ai devices scan`; the preset `android-debugging`'s value `device`); handed to the agent's sandbox itself: `--device usb:VID:PID`. An MCP server reaches **neither** the host's port 5037 nor its forwarded ports: give the frida server the device's own address (`--env FRIDA_DEVICE=IP:27042` and `sandbox-ai mcp set frida --allow-tcp IP:27042`) |
| GPU for models | Ollama, llama.cpp or vLLM | `--llm NAME` or `--allow-host-port 11434` and similar, see [LLM servers](llm.md#llm-servers-local-and-remote) |

Only the protocol of that service reaches the host. The device can be
replugged at will, because the service, not the sandbox, opens it.

**The Android image.** `sandbox-ai images recipe android --from AGENT` makes the variant `android` and
`sandbox-ai build android` builds it: adb and fastboot, aapt, zipalign and apksigner from Debian, and - each a
release file pinned by its SHA-256, fetched only while the image is built - apktool 3.0.3 with its own aapt2 and
framework, baksmali and smali 3.0.10, jadx 1.5.7 and Frida 17.31.0's Python bindings, with `frida-server` and
`frida-gadget` for every Android ABI in `/opt/frida/android` (about 140 MB, as published). The same versions as the
MCP servers `smali` and `frida`, so the agent sees the same tools either way. `frida-tools` is not included
(`sandbox/recipes/android/requirements.txt` says why, and how to add it). The preset `android-debugging` uses this
variant, the four MCP servers and a ruleset that asks before anything is installed on a device, wiped or flashed.

**The Android development image.** `sandbox-ai images recipe android-dev --from AGENT` makes the variant
`android-dev` and `sandbox-ai build android-dev` builds it: everything of the variant `android` (the recipe includes
it), JDK 17 from Debian (what the Android Gradle plugin needs) and, in `/opt/android-sdk` (`ANDROID_HOME`), the
Android SDK - cmdline-tools 23.0 (`sdkmanager`, `avdmanager`), platform-tools 37.0.1, the platforms `android-37.0`,
`android-36` and `android-35` with build-tools 37.0.0, 36.0.0 and 35.0.0 (the current stable API level and the two
before it), the NDK r30 (30.0.16248370, `ANDROID_NDK_HOME`), CMake 4.1.2 and 3.22.1 (the Android Gradle plugin's
default), the emulator 37.2.13 and the system image `system-images;android-37.0;google_apis;x86_64` - Gradle 9.8.2 in
`/opt/gradle` (projects use their wrapper) and the Kotlin compiler 2.4.21 for scripts; Jetpack Compose comes per
project through Gradle. Every version was released at least 14 days before it was pinned and is on Google's stable
channel.

**Android without the big image: a toolchain and two services.** The SDK as the toolchain
[`android-sdk`](#toolchains-build-tools-mounted-in) (`--toolchain android-sdk`: mounted read-only, about 3 GB in the
store instead of 10 GB in an image, the same pinned files), the emulator as the service `android-emulator`
(`--service android-emulator`: beside the sandbox, `/dev/kvm` for the service alone, `adb connect
android-emulator:5555`) and a phone through the service `adb` (`--service adb:device=usb:VENDOR:PRODUCT`: an adb
server beside the sandbox gets the USB device, the agent only `adb`) - see
[sandbox-ai's own services](install.md#your-own-images-services-beside-the-agent-bases-of-variants). The agent's sandbox then
holds no device at all.

The preset `android-development` starts with them: the project is the workspace, the toolchain `android-sdk` with
the `jdk` (the value `sdk`; `android-sdk@36` for another API level), only `dl.google.com`, `maven.google.com`,
`services.gradle.org`, `downloads.gradle.org`, `plugins.gradle.org`, `plugins-artifacts.gradle.org`,
`repo.maven.apache.org` and `repo1.maven.org` open (another repository a project names: `--allow-host NAME`), the
host's adb server through port 5037, a USB device for the service `adb` at port 5038 (the value `device`:
`adb -P 5038 devices`), and the emulator as the service `android-emulator` with `/dev/kvm` (the value `kvm`,
`/dev/kvm` by default; a host without it leaves the emulator out with a note and everything else works):
`adb -P 5038 connect android-emulator:5555`, then `adb -P 5038 install -r
app/build/outputs/apk/debug/app-debug.apk`. What is not there yet - the toolchain, the service images - the start
offers to add and build; Google's license is asked on its own each time. The image variant still works:
`--preset-value variant=android-dev --preset-value sdk= --preset-value kvm=` and, for its own emulator in the
sandbox, `--device /dev/kvm` (`android-emulator start`; `--gui`: on the sandbox's screen; its adb server on port
5038). The MCP servers of
`android-debugging` are optional values (`jadx`, `smali`, `frida`); `frida` given and the emulator there, it is linked
to the emulator's adb server (`--mcp-service frida:FRIDA_ADB_SERVER=android-emulator:5039`).

**Frida against the emulator.** The preset `android-debugging` takes the value `kvm`, `/dev/kvm` by default: the
emulator runs beside the sandbox and the MCP server `frida` is linked to its own adb
server at port 5039, where the emulator is `emulator-5554` - `list_devices` shows it, no address typed;
`push_server` (with `FRIDA_WRITE=1`) puts the x86_64 `frida-server` on it. For that start frida reaches the link and
only the targets you released (its network is `targets` then; in the mode high the link alone - allowed there since
0.2.25, refused in paranoid - though high takes no device of a service, so the emulator itself needs `--mode medium`;
in high: `--preset-value kvm=`). `--preset-value kvm=` starts it without the emulator, with the warning that none can
start then; a host without `/dev/kvm` leaves the emulator out and says so (and which value starts it on purpose
without one). The agent reaches the same adb server
(`adb -P 5039 devices`). A real device needs its address still (`frida_device`, `mcp set frida --allow-tcp`; while it
runs: `sandbox-ai mcp allow frida --allow-tcp IP:27042`). An
emulator image built before 0.2.21 is built anew for it (`images build-image android-emulator --builtin
android-emulator --replace`). Its ruleset asks before an app is installed on a
device or the emulator (`adb install`, `./gradlew installDebug`, the connected tests), uninstalled or its data
cleared, before the emulator is wiped or an AVD deleted, and before anything is flashed or unlocked.

### 2. `--device PATH`

```bash
sandbox-ai claude --device /dev/serial/by-id/usb-Raspberry_Pi_Pico_E660-if00
sandbox-ai claude --device usb:2e8a:000a       # the same board by its USB IDs, whatever node it gets
sandbox-ai claude --device /dev/kvm            # emulators, QEMU
sandbox-ai claude --device /dev/bus/usb        # raw USB, devices plugged in later appear too
```

- Accepted are character devices under `/dev` and the directories
  `/dev/bus/usb`, `/dev/dri` and `/dev/snd` (or one below them). Symlinks
  such as `/dev/serial/by-id/...` are resolved; the agent sees the real name
  (`/dev/ttyACM0`).
- Always refused: block devices (disks), `/dev/mem`, `/dev/kmem`, `/dev/port`,
  consoles (`/dev/console`, `/dev/tty`, `/dev/tty1`, `/dev/vcs*`), input
  devices (`/dev/input/*`, `/dev/uinput`, `/dev/hidraw*`, which are also
  security keys), raw disk access (`/dev/sg*`, `/dev/nvme0`, `/dev/vfio`,
  `/dev/mapper/control`, `/dev/loop-control`), host internals (`/dev/kmsg`,
  watchdog, TPM, Intel ME, `/dev/cpu`, MTD flash) and channels around the
  firewall (`/dev/vsock`, `/dev/vhost-*`).
- Cameras (`/dev/video*`) and sound (`/dev/snd`) are passed with a warning:
  the agent can take pictures and record through your microphones.
- The start lists every device. With Podman single devices become
  `--device`, directories bind mounts; with Bubblewrap both become
  `--dev-bind`.

**Access rights.** The sandbox keeps none of your supplementary groups
(Firejail drops them). The agent can open a device only if your user may as
owner, through its primary group, as anyone, or through an ACL entry, which a
desktop session adds for devices udev tags `uaccess`. The launcher checks this
and warns otherwise.

| Device | Usual rights | Out of the box? |
|---|---|---|
| `/dev/kvm` | `0666` (systemd) | Yes |
| `/dev/dri/renderD*`, `/dev/kfd` | `0666` (systemd, `kfd` on newer versions) | Yes |
| `/dev/nvidia*` | `0666` (NVIDIA driver) | Yes |
| `/dev/video*`, `/dev/snd/*` | ACL for the user at the desktop (`uaccess`) | At the desktop, not over SSH |
| `/dev/ttyUSB*`, `/dev/ttyACM*` | Group `dialout` or `uucp` | No: udev rule |
| `/dev/bus/usb/...` | `0664` root, ACL for some devices | Depends on the device's udev rules |

A udev rule gives your user one device (find the IDs with `lsusb`):

```bash
# /etc/udev/rules.d/70-sandbox-ai.rules (before 73-seat-late.rules, which applies uaccess)
SUBSYSTEM=="tty", ATTRS{idVendor}=="2e8a", ATTRS{idProduct}=="000a", TAG+="uaccess"
SUBSYSTEM=="usb", ATTRS{idVendor}=="0483", ATTRS{idProduct}=="3748", TAG+="uaccess"
# on a server without a desktop session instead: ..., OWNER="youruser"
```

Then run `sudo udevadm control --reload && sudo udevadm trigger` and replug
the device.

**By USB identity.** `--device usb:VENDOR:PRODUCT[:SERIAL]` (the IDs as
`lsusb` shows them) finds the device through sysfs and passes its nodes: its
serial port, camera or sound nodes and its raw USB node
(`/dev/bus/usb/BBB/DDD`). Nodes `--device` refuses (`hidraw`, `input`) are left
out, and so is the raw node of a device with a HID, mass-storage, smart-card or
Bluetooth interface: through raw USB the agent could take such a device from
its kernel driver. Several devices with the same IDs are refused unless a
serial tells them apart, and so are two that claim the same serial.

**What a host has.** `sandbox-ai devices scan [--json]` lists the devices of
this machine a sandbox could be given, read-only and without root: USB devices
by their IDs with their names (`FTDI FT232R USB UART (usb:0403:6001) -
/dev/ttyUSB0`; two of a kind by their serial), serial ports with their udev
links, cameras, render nodes, `/dev/kvm`, sound (`/dev/snd`), the GPU kinds
`--gpu` takes, and what the launcher refuses (keyboards, input devices) with
why. On another host it runs there (`sandbox-ai hosts run HOST -- devices scan
--json`). The app's Board offers these in its Devices part's drop-down,
grouped by kind, for the board's host (another host's are read over SSH, never
this machine's; a GPU kind chosen sets `--gpu`; a path or `usb:...` can still
be typed; nothing found or the host not answering is said in one line); the
Sessions page's Add device… and the web interface's Resources
card offer them for a running start, minus the devices it has.

**During a run.** `sandbox-ai devices add [RUN] PATH|usb:VENDOR:PRODUCT[:SERIAL]`
hands a device to a running sandbox, with the same checks as `--device`
(refused devices, the udev rule, Bluetooth, the administrator's policy, the
[device rules](approvals.md#rulesets)); `devices remove [RUN] PATH|usb:...|ID` takes an
added one away. `devices list [RUN] [--json]` shows every device of the run,
given at the start or added: its nodes, what it is (IDs, product name, the
serial as a short hash, USB port), the rule that decided and its state
(`attached`, `held` for a question, `gone`, `dropped`, `refused`, `removed`).
Nothing runs in the sandbox for it: a helper of your user enters the sandbox's
user namespace, which you own, and mounts the node into each of the sandbox's
mount namespaces, the agent's under Firejail included (Linux 5.2 or later).

While a start of a board's project runs, the Board's Devices part shows its
devices now with their state, adds one of its host's devices with *Add device
now…* (asked first, then whether the board's later starts get it too) and
takes one added during the run away with *Remove from the run*; it is read
again on Refresh and when a USB device is plugged in or out. `--gpu` cannot
change while a sandbox runs: it is offered there as needing a restart.
Devices given at the start stay until the sandbox ends.

**Unplugging and replugging.** While the sandbox runs, the launcher watches
each single USB device it was given, through sysfs once a second:

- Unplugged, or another device on its node now: its nodes are taken from the
  sandbox (`detach`). A node left there would open whatever device gets its
  device number next.
- Given by identity (`usb:...`): when a device with these IDs (and serial)
  comes back, under whatever node (`ttyACM1`, a bootloader mode), and the
  device rules still allow it, its nodes are attached again (`replug`). With
  several candidates the one on the same USB port is taken, else none. Given by
  path: only the same device (IDs and serial) back at the same path.
- Gone for more than 5 minutes: dropped (`drop`); plugging it in later does
  nothing.

Directories (`/dev/bus/usb`, `/dev/dri`, `/dev/snd`) are bound whole, so
devices plugged in later appear in them, unwatched.

**Device rules.** The `"devices"` rules of the [rulesets](approvals.md#rulesets) judge
each device at the start, at `devices add` and at each replug. A deny refuses
it (the start stops). An ask holds it: the sandbox starts without it, the
question (kind `device`: its nodes, IDs, product, the serial's hash, the rule)
appears in `sandbox-ai approvals`, the app and as a desktop notification, and
once allowed the device is attached. *Allow always* counts for the run, and
with `run` a replug is not asked about again. With `--ask off` a start with a
device an ask rule holds is refused; `devices add` on a terminal asks the
question right there (No first), elsewhere it waits for the answer.

**The log.** With a log directory (the default with the proxy),
`devices.jsonl` records each grant, refusal, question, answer, attach, detach,
replug, drop and removal, with the device's IDs, product, port, the rule and
the ruleset. Serial numbers are written as a short hash (`sha256:...`; in full
with `--log-debug`): they can identify a person's device. Opens of the nodes
are counted through inotify on the host and written at most every 10 seconds
per node (`open`: how many opens, how many closes after writing). The watch is
on the device node's inode, which the sandbox's bind mount shares, so it sees
opens inside the sandbox; it also sees the host's own (ModemManager, udev
probes), which it cannot tell apart, and nothing of what a process does with
a node it keeps open.

**What USB IDs are worth.** USB IDs, serial numbers, product names and the
`/dev/serial/by-id` links udev makes from them are what a device reports about
itself. A device built for it can claim any of them: a match identifies, it
does not authenticate. The watcher tells one plug from the next by what the
kernel assigns (the node's device number, the USB bus and device number, new at
every plug), and reads sysfs only below `/sys/devices`, without following a
symlink planted where an attribute should be.

**Bluetooth** does not work through `--device`: the host's kernel driver
(`btusb`) owns the adapter, so its `/dev/bus/usb` node gives the agent nothing
useful, and Bluetooth itself goes through BlueZ on the host's system D-Bus,
which a sandbox never gets. Run the Bluetooth part on the host and let the
agent reach it over the network (`--allow-host-port PORT`). The launcher says
so when a device you pass is a Bluetooth adapter, and for a device your user
cannot open it prints the udev rule with the device's USB IDs.

**What it costs.** Every device is kernel code on your host that the agent
can call, past both sandbox layers. Raw USB (`/dev/bus/usb`) reaches every USB
device your user may open, including ones plugged in later. A modem, Wi-Fi
adapter or SDR can also send data past the egress firewall. Pass only what the
task needs, and prefer way 1.

### 3. `--gpu`

| Value | Podman | Bubblewrap | GPU libraries |
|---|---|---|---|
| `nvidia` | CDI device `nvidia.com/gpu=all`; first `sudo nvidia-ctk cdi generate --output=/etc/cdi/nvidia.yaml` (NVIDIA Container Toolkit) | `/dev/nvidia0...`, `/dev/nvidiactl`, `/dev/nvidia-uvm*`, `/dev/nvidia-modeset` | CDI adds the driver's libraries and `nvidia-smi`; with Bubblewrap they come from the host's `/usr` |
| `dri` | `/dev/dri` (Intel/AMD render nodes) | as Podman | Mesa, Vulkan, VA-API or OpenCL are not in the images: build your own on top and start it with `--image` |
| `rocm` | `/dev/dri` and `/dev/kfd` | as Podman | ROCm likewise in your own image |

```dockerfile
# Containerfile.gpu, built with: podman build -t localhost/claude-gpu -f Containerfile.gpu .
FROM localhost/claude-sandbox:latest
RUN apt-get update && apt-get install -y --no-install-recommends \
      mesa-vulkan-drivers mesa-opencl-icd vainfo && rm -rf /var/lib/apt/lists/*
```

`sandbox-ai claude --gpu dri --image localhost/claude-gpu`, or the same packages as a
[variant](install.md#extensions-and-variants) (`images new gpu --from claude`, `--image-variant gpu`). With
`--podman-url` only `--gpu nvidia` is possible (the remote's CDI); `--device`
and `--gpu dri|rocm` name devices of this host.
