#!/usr/bin/env bash
set -euo pipefail
script_path=$(readlink -f -- "${BASH_SOURCE[0]}")
script_dir=$(dirname -- "$script_path")
synopsis='Usage:  sandbox-ai build [OPTIONS] TARGET... [PODMAN BUILD OPTIONS]

Targets: codex|claude|opencode|opencode2|hermes|dsh|qwen|goose|openhands|nanobot|letta|pi|omp|vibe|zcode,
         all, team, cairn, artex, browser, torbrowser, ssh, vpn|tor, or one of your variants'
usage='Usage:  sandbox-ai build [OPTIONS] TARGET... [PODMAN BUILD OPTIONS]

Build the images of sandbox-ai: an agent'"'"'s, a variant of yours, or a part beside the
agent. What follows the targets goes to podman build.

Targets:
  AGENT       codex, claude, opencode, opencode2, hermes, dsh, qwen, goose, openhands,
              nanobot, letta, pi, omp, vibe, zcode
  VARIANT     One of your variants (sandbox-ai images): its agent'"'"'s base, then the
              variant; NAME@AGENT where several agents have one of that name
  all         Every image: the fifteen agents, team, cairn, artex, browser, ssh, vpn|tor and
              your variants (not torbrowser: build it when you use it)
  team        Claude Code, Codex and OpenCode in one image (a start with --with AGENT);
              team --with AGENT[,AGENT...]: that image with the other agents as layers
  cairn       The container of --cairn
  artex       The container of --artex (ARTEX, built from its reviewed source)
  browser     The sandbox'"'"'s own browser (--browser)
  torbrowser  The sandbox'"'"'s own browser as Tor Browser (--browser torbrowser, with Tor)
  ssh         The container of an SSH key (--ssh-key): the OpenSSH client and its MCP server
  vpn|tor     The container of --vpn: a WireGuard, OpenVPN, Mullvad or Tailscale
              profile (vpn), or a Tor profile (tor)

Options:
  -pu, --podman-url URL    Build with the Podman service at URL (another machine)
  -p,  --pin VERSION       Install exactly this agent version (one agent only); also
                           --build-arg <AGENT>_VERSION=VERSION
       --newest            Claude Code, Codex, OpenCode (and team): the newest npm
                           release instead of the reviewed one (maybe not 14 days old)
  -u,  --uv VERSION        Use this uv image tag instead of the pinned one (agents, team)
  -n,  --node IMAGE        Use this Node.js base image, e.g. a tag or an @sha256 digest
                           (agents, team)
  -e,  --extension-only    Build only the extension layers, on the base image there is
       --variant VARIANT   A variant whose name is also a target (a variant called tor)
  -h,  --help              Show this help
  -V,  --version           Show the version of sandbox-ai

Every agent is built at the release sandbox-ai reviewed (at least 14 days old; the
options the launcher gives are checked while the image is built), on the pinned
uv and Node.js images: claude, codex and opencode take another with --pin VERSION or
--newest (the newest npm release, looked up first; no image is built if that fails).
A rebuild never goes older: when the image there has a newer release than the
reviewed one, that one is kept (said; --pin builds an older one). Each image is
labelled with the agent version in it (sandbox-ai.agent-version).

hermes builds localhost/hermes-sandbox with Hermes Agent at the release sandbox-ai
reviewed (Containerfile.hermes: its tag and commit, its Python dependencies
hash-pinned in Containerfile.hermes.lock); --pin and HERMES_VERSION take no other
release; "all" builds it too.

"all" builds every image sandbox-ai has: the fifteen agents, team, cairn, artex,
browser, ssh, vpn, tor and each of your variants (sandbox-ai images; torbrowser only when
named: it downloads from archive.torproject.org), one build each, so one
that fails stops none of the others; the end says what was built and what
failed. Several targets in a row (sandbox-ai build claude codex team) are built
the same way, one after the other.

dsh builds localhost/dsh-sandbox with DeepSeek Harness, qwen localhost/qwen-sandbox
with Qwen Code, each at the release sandbox-ai reviewed (docs/DSH_REVIEW.md,
docs/QWEN_CODE_REVIEW.md): its npm install hash-locked in Containerfile.dsh.lock or
Containerfile.qwen.lock (npm ci --ignore-scripts); --pin and DSH_VERSION or
QWEN_VERSION take no other release; "all" builds both too.

goose builds localhost/goose-sandbox with Goose at the release sandbox-ai reviewed
(docs/GOOSE_REVIEW.md): the release'"'"'s Linux binary, checked against the SHA-256
in Containerfile.goose.lock; --pin and GOOSE_VERSION take no other release, and
"all" builds it too.

openhands builds localhost/openhands-sandbox with OpenHands (Agent Canvas and Agent
Server) at the releases sandbox-ai reviewed (docs/OPENHANDS_REVIEW.md): the npm
install hash-locked in Containerfile.openhands.lock (npm ci --ignore-scripts), the
Python side in Containerfile.openhands-python.lock (uv pip --require-hashes);
--pin and OPENHANDS_VERSION take no other release, and "all" builds it too.

nanobot builds localhost/nanobot-sandbox with nanobot at the release sandbox-ai
reviewed (docs/NANOBOT_REVIEW.md): its PyPI wheel and every dependency hash-pinned
in Containerfile.nanobot.lock; --pin and NANOBOT_VERSION take no other release, and
"all" builds it too.

letta builds localhost/letta-sandbox with Letta Code at the release sandbox-ai
reviewed (docs/LETTA_REVIEW.md): its npm install hash-locked in
Containerfile.letta.lock (npm ci --ignore-scripts); --pin and LETTA_VERSION take no
other release, and "all" builds it too.

opencode2 builds localhost/opencode2-sandbox with OpenCode 2 (npm @opencode/cli) at
the release sandbox-ai reviewed (docs/OPENCODE2_REVIEW.md): its platform package from
npm'"'"'s registry, checked against the sha512 integrity in Containerfile.opencode2.lock;
--pin and OPENCODE2_VERSION take no other release, and "all" builds it too. The
opencode target stays OpenCode 1 (npm opencode-ai).

pi builds localhost/pi-sandbox with Pi at the release sandbox-ai reviewed
(docs/PI_REVIEW.md): its npm install hash-locked in Containerfile.pi.lock (npm ci
--ignore-scripts); --pin and PI_VERSION take no other release, and "all" builds it
too.

omp builds localhost/omp-sandbox with oh-my-pi at the release sandbox-ai reviewed
(docs/OMP_REVIEW.md) and the Bun release it runs on: both npm installs hash-locked
in Containerfile.omp.lock (npm ci --ignore-scripts); --pin and OMP_VERSION take no
other release, and "all" builds it too.

vibe builds localhost/vibe-sandbox with Mistral Vibe at the release sandbox-ai reviewed
(docs/VIBE_REVIEW.md): its PyPI wheel and every dependency hash-locked in
Containerfile.vibe.lock (uv pip install --require-hashes --no-build, CPython 3.14 from
uv); --pin and VIBE_VERSION take no other release, and "all" builds it too.

zcode builds localhost/zcode-sandbox with ZCode (Z.ai) at the release sandbox-ai reviewed
(docs/ZCODE_REVIEW.md): built from the source archive of the reviewed commit (its commit
id and git tree checked) with pnpm 10.33.2 and the own lock of its repository (pnpm install
--frozen-lockfile --ignore-scripts); --pin and ZCODE_VERSION take no other release, and
"all" builds it too.

Extensions (sandbox-ai images extend/new): the base image is tagged
localhost/AGENT-sandbox:base; an agent with an extension gets it as a layer on
top (localhost/AGENT-sandbox:latest), and building an agent also builds its
variants (localhost/AGENT-sandbox-NAME). A VARIANT builds its agent'"'"'s base and
that variant only; --variant VARIANT names one whose name is also a target here (a
variant called tor: build tor is the image of the Tor VPN); NAME@AGENT names the
variant NAME of AGENT where several agents have one of that name. Each layer is
labelled with the hash of its extension. A variant on one of your images (images new
NAME --base IMAGE) gets the agent'"'"'s layers on that image instead (Debian 12; nothing
but uv'"'"'s image is pulled), then its extension.

team builds localhost/team-sandbox:latest with Claude Code, Codex and OpenCode, the
image of a start with --with AGENT (each agent at its reviewed release, or a newer one
its images there have, or --build-arg CLAUDE_VERSION=X.Y.Z and so on; no extensions).
Building claude, codex or opencode builds the team images there too. team --with A,B
(or --with A --with B, or --with all) builds localhost/team-A-B-sandbox:latest: that
image with Hermes, DSH, Qwen Code, Goose, OpenHands, nanobot, Letta Code, OpenCode 2,
Pi, oh-my-pi, Mistral Vibe or ZCode as layers on it (dsh, goose, hermes, letta,
nanobot, omp, opencode2, openhands, pi, qwen, vibe, zcode), each made from its own
Containerfile at the release sandbox-ai reviewed (its lock, its checks, its telemetry
guard; OpenCode 2 is opencode2 there, opencode stays OpenCode 1). The base is built
first when it is not there; images whose layers begin alike share them, and every one
shares the base: building team again builds the team images with layers that are there
again, on the new base. A start with --with builds the one it needs when it is
missing, or takes a built one that holds more agents.

cairn builds localhost/sandbox-ai-cairn:latest, the container of --cairn: Cairn
at the commit sandbox-ai reviewed (docs/CAIRN_REVIEW.md), unchanged, its Python
dependencies hash-pinned in Containerfile.cairn.lock, on a Debian base pinned by
its digest (--build-arg DEBIAN_IMAGE=REPOSITORY@sha256:DIGEST for another one).
No agent is in it: Cairn'"'"'s workers are the session'"'"'s agents.

artex builds localhost/sandbox-ai-artex:latest, the container of --artex: ARTEX
(AGPL-3.0) from GitHub'"'"'s archive of the commit sandbox-ai reviewed, its git tree
checked, with sandbox-ai'"'"'s security patches (artex-build/; docs/ARTEX.md): no
self-update, loopback-only listeners, the admin password set by sandbox-ai. Its
console from its own npm lock, its server from Go'"'"'s checksummed modules; Debian,
PostgreSQL, Chromium, nmap, Node and Playwright pinned (base images by digest, the
Debian archive at a fixed snapshot). No other commit or base is taken.

vpn builds localhost/sandbox-ai-vpn:latest, the container of --vpn with a
WireGuard, OpenVPN, Mullvad or Tailscale profile (WireGuard, wireguard-go,
OpenVPN, Tailscale, nftables); pin its parts with --build-arg
WIREGUARD_GO_VERSION=v0.0.YYYYMMDD or a pseudo-version (or none) or
TAILSCALE_IMAGE=docker.io/tailscale/tailscale:vX.Y.Z. wireguard-go is only the
fallback for a host without the wireguard module: when Go'"'"'s module proxy cannot
be reached the image is built without it, and the build says so at the end.

tor builds localhost/sandbox-ai-tor:latest, the container of --vpn with a Tor
profile (vpn add NAME --tor): tor, obfs4proxy, the GeoIP files, nftables. Tor is
not a VPN; the two images share no software.

browser builds localhost/sandbox-ai-browser:latest, the sandbox'"'"'s own browser
(--browser): Debian'"'"'s chromium and firefox-esr, Xvfb, x11vnc and certutil. Its
Debian base is pulled once and pinned by its digest (the image is labelled
sandbox-ai.base=docker.io/library/debian@sha256:...); pin another one with
--build-arg DEBIAN_IMAGE=REPOSITORY@sha256:DIGEST.

ssh builds localhost/sandbox-ai-ssh:latest, the container of an SSH key the agent never
sees (sandbox-ai ssh-keys, a start'"'"'s --ssh-key): Debian'"'"'s OpenSSH client and Python with
sandbox-ai'"'"'s MCP server for it (ssh_mcp.py), no key. Its Debian base is pinned by its
digest as the browser'"'"'s; the image is labelled with the hash of the files it was built
from (sandbox-ai.build-hash), so that a sandbox-ai with another server says to build
it again.

torbrowser builds localhost/sandbox-ai-torbrowser:latest, the sandbox'"'"'s browser as
Tor Browser (--browser torbrowser, only with a Tor profile as --vpn): the Tor
Project'"'"'s own build for Linux (x86_64 or aarch64) at the version sandbox-ai pins,
installed only when its SHA-256 is the pinned one and its signature verifies with
the Tor Browser Developers'"'"' key (committed with sandbox-ai; its fingerprint below);
its own tor is removed. Its Debian base is pinned by digest as the browser'"'"'s. It
needs archive.torproject.org (or dist.torproject.org) while it builds.

  EF6E 286D DA85 EA2A 4BA7  DE68 4E2C 6E87 9329 8290'
# A help page: on a terminal coloured as every help of sandbox-ai (textout.help_page), else as it is; wider than the
# terminal, laid out anew within it (helpstyle.fitted, as main.py's pages). Colour as textout.colour_enabled decides
# it: never with NO_COLOR (sandbox-ai --no-color sets it), always with FORCE_COLOR.
show_help() {
  local colour=0 status=0
  if [[ -z "${NO_COLOR:-}" ]] && { [[ -n "${FORCE_COLOR:-}" ]] || [[ -t 1 && "${TERM:-}" != dumb ]]; }; then
    colour=1
  fi
  "${SANDBOX_AI_PYTHON:-python3}" -I -c 'import importlib.util, shutil, sys
def load(name):
    spec = importlib.util.spec_from_file_location(name, sys.argv[1] + "/" + name + ".py")
    made = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(made)
    return made
text = sys.stdin.read().rstrip("\n")
width = shutil.get_terminal_size((100, 24)).columns
if any(len(line) > min(width, 100) for line in text.split("\n")):
    text = load("helpstyle").fitted(text, max(40, min(width, 100) - 2))
try:
    print(load("textout").help_page(text, True) if sys.argv[2] == "1" else text, flush=True)
except BrokenPipeError:  # (| head: the reader went - nothing more to say, no second copy below; review R4)
    import os
    os.dup2(os.open(os.devnull, os.O_WRONLY), 1)
    sys.exit(141)' "$script_dir" "$colour" <<<"$1" 2>/dev/null && return 0 || status=$?
  [[ $status == 141 ]] && exit 141
  printf '%s\n' "$1"
}
# A wrong call: the short synopsis, as docker does, and where the whole help is.
die_usage() { printf '%s\n\nRun '"'"'sandbox-ai build --help'"'"' for more information.\n' "$synopsis" >&2; exit 2; }

# launcher.log (sandbox/launchlog.py, which rotates it): what was asked to be built, how long it took, how it ended.
# Never a secret: a NAME=VALUE whose NAME says token, secret, password or key is written as NAME=[secret].
build_log_file="${XDG_STATE_HOME:-$HOME/.local/state}/sandbox-ai/launcher.log"
build_log() {
  { mkdir -p -m 700 "${build_log_file%/*}" &&
    (umask 077; printf '%s %s %-7s build: %s\n' "$(date '+%Y-%m-%d %H:%M:%S').000" "$$" "$1" \
      "$(printf '%s' "$2" | tr -d '\000-\037' |
         sed -E 's/([A-Za-z0-9_]*([Tt][Oo][Kk][Ee][Nn]|[Ss][Ee][Cc][Rr][Ee][Tt]|[Pp][Aa][Ss][Ss]|[Kk][Ee][Yy])[A-Za-z0-9_]*)=[^ ]*/\1=[secret]/g')" \
      >>"$build_log_file"); } 2>/dev/null || true
}
build_started=$SECONDS
build_log INFO "asked: sandbox-ai build $*"
trap 'build_status=$?; build_log "$([[ $build_status == 0 ]] && echo INFO || echo WARNING)" "ended with exit status $build_status after $((SECONDS - build_started)) s$([[ $build_status == 0 ]] || echo " (its output, Podman'"'"'s error at its end, is on the terminal)")"' EXIT
# The build that ends the script, then its exit with the build's status: it was `exec podman build`, which took the
# EXIT trap along - the team, Cairn, Tor and browser builds left no end in launcher.log.
last_step() { "$@"; exit $?; }

podman_cmd=(podman) podman_url="" pin="" newest="" uv="" node="" agents=() variant="" variant_kind="" extension_only="" vpn="" team=""
python=${SANDBOX_AI_PYTHON:-python3}
images=("$python" -I "$script_dir/images.py")
while [[ $# -gt 0 ]]; do
  case "$1" in
    -V|--version)
      version=$(sed -n 's/^__version__ = "\(.*\)"$/\1/p' "$script_dir/agent_sandbox.py")
      echo "sandbox-ai $version"; exit 0 ;;
    -h|--help) show_help "$usage"; exit 0 ;;
    -pu|--podman-url) [[ $# -ge 2 && -n "$2" ]] || die_usage; podman_cmd+=(--remote --url "$2"); podman_url=$2; shift 2 ;;
    -e|--extension-only) extension_only=1; shift ;;
    -p|--pin) [[ $# -ge 2 && -n "$2" ]] || die_usage; pin=$2; shift 2 ;;
    --newest) newest=1; shift ;;
    -u|--uv) [[ $# -ge 2 && -n "$2" ]] || die_usage; uv=$2; shift 2 ;;
    -n|--node) [[ $# -ge 2 && -n "$2" ]] || die_usage; node=$2; shift 2 ;;
    codex|claude|opencode|opencode2|hermes|dsh|qwen|goose|openhands|nanobot|letta|pi|omp|vibe|zcode) agents=("$1"); shift; break ;;
    all) agents=(codex claude opencode opencode2 hermes dsh qwen goose openhands nanobot letta pi omp vibe zcode); shift; break ;;
    vpn) vpn=vpn; shift; break ;;
    tor) vpn=tor; shift; break ;;
    browser) vpn=browser; shift; break ;;
    torbrowser) vpn=torbrowser; shift; break ;;
    ssh) vpn=ssh; shift; break ;;
    team) team=1; shift; break ;;
    cairn) team=cairn; shift; break ;;
    artex) team=artex; shift; break ;;
    --variant)
      # The variant NAME even when NAME is also a target above (a variant of yours called tor, while "build tor" is
      # the Tor VPN's image).
      [[ $# -ge 2 && "$2" =~ ^[a-z0-9][a-z0-9_.-]{0,29}(@[a-z]{1,20})?$ ]] || die_usage
      plan=$("${images[@]}" build-plan "$2" 2>/dev/null) || {
        why=$("${images[@]}" build-plan "$2" 2>&1 >/dev/null | tail -n 1) || true
        echo "sandbox-ai build: $2 is not a usable variant${why:+ (${why#sandbox-ai images: })}" >&2
        exit 2; }
      agents=("${plan%% *}") variant=$2; read -r _ variant_kind _ <<<"$plan"; shift 2; break ;;
    [a-z0-9]*)
      # A variant (sandbox-ai images new NAME --from AGENT): its agent's base, then the variant only.
      [[ "$1" =~ ^[a-z0-9][a-z0-9_.-]{0,29}(@[a-z]{1,20})?$ ]] || die_usage
      # images.py's own refusal (no such variant, a damaged one) is said once, in this command's name
      plan=$("${images[@]}" build-plan "$1" 2>/dev/null) || {
        why=$("${images[@]}" build-plan "$1" 2>&1 >/dev/null | tail -n 1) || true
        echo "sandbox-ai build: $1 is neither codex, claude, opencode, opencode2, hermes, dsh, qwen, goose, openhands, nanobot, letta, pi, omp, vibe, zcode, all, team, cairn, artex, vpn, tor, browser, torbrowser, ssh nor a usable variant${why:+ (${why#sandbox-ai images: })}" >&2
        exit 2; }
      agents=("${plan%% *}") variant=$1; read -r _ variant_kind _ <<<"$plan"; shift; break ;;
    *) die_usage ;;
  esac
done
[[ ${#agents[@]} -gt 0 || -n "$vpn" || -n "$team" ]] || die_usage
# Built as root for someone else (sudo): Podman keeps images per user - root's store is not the one the user's
# sandboxes (and the app, run as that user) look in. Said, not refused: root may well use sandbox-ai itself.
if [[ -z "$podman_url" && "$(id -u)" == 0 && -n "${SUDO_USER:-}" && "${SUDO_USER}" != root ]]; then
  echo "sandbox-ai build: warning: building as root (sudo): the images go to root's Podman store; sandboxes" \
       "${SUDO_USER} starts (and the app) use ${SUDO_USER}'s own - build as ${SUDO_USER} for those" >&2
fi
# Without a systemd user session (no user bus: an unprivileged LXC or Proxmox container, a login without systemd)
# the RUN steps of a build ask systemd for their cgroup and fail ("sd-bus call: Permission denied"); Podman falls
# back to cgroupfs for its own runs, not for those. Build with cgroupfs then.
# (macOS: podman is the client of podman machine's VM, which has its own systemd; never there.)
if [[ -z "$podman_url" && "$(uname -s)" == Linux && ! -S "/run/user/$(id -u)/bus" ]]; then
  podman_cmd+=(--cgroup-manager=cgroupfs)
  # (`sandbox-ai build all` says it once, at its first image: SANDBOX_AI_BUILD_CGROUP_SAID=1 for the others)
  if [[ "${SANDBOX_AI_BUILD_CGROUP_SAID:-}" != 1 ]]; then
    echo "sandbox-ai build: no systemd user session: building with --cgroup-manager=cgroupfs" \
         "(sudo loginctl enable-linger $(id -un) gives one)" >&2
  fi
fi
# Names during the build: its RUN steps (apt-get, npm, go) resolve through Podman's own network, which on some hosts
# answers no name at all (a local resolver such as systemd-resolved's 127.0.0.53 or dnsmasq that the build's
# network does not reach): every image then fails with "Temporary failure resolving deb.debian.org". Checked first,
# in a container of the base image (pulled by Podman itself, on the host's network); when only the host's network
# resolves, the build uses it (the RUN steps are this repository's own Containerfiles, never an agent's code) and
# says so; when neither does, it stops before anything is built and says what to look at. --network or --dns given
# to the build: left as given. SANDBOX_AI_BUILD_NO_DNS_CHECK=1 skips the check.
build_net=()
given_network() {
  local arg
  for arg in "$@"; do
    case "$arg" in --network|--network=*|--net|--net=*|--dns|--dns=*) return 0 ;; esac
  done
  return 1
}
probe_image=${SANDBOX_AI_BUILD_PROBE_IMAGE:-docker.io/library/debian:bookworm-slim}
dns_works() {
  timeout 60 "${podman_cmd[@]}" run --rm --pull=never "$@" "$probe_image" getent hosts deb.debian.org >/dev/null 2>&1
}
if [[ -z "${SANDBOX_AI_BUILD_NO_DNS_CHECK:-}" ]] && ! given_network "$@"; then
  if "${podman_cmd[@]}" image exists "$probe_image" >/dev/null 2>&1 \
      || "${podman_cmd[@]}" pull -q "$probe_image" >/dev/null 2>&1; then
    if ! dns_works; then
      if dns_works --network=host; then
        build_net=(--network=host)
        export SANDBOX_AI_BUILD_NETWORK=host  # the extension layers (images.py) build the same way
        echo "sandbox-ai build: Podman's build network resolves no names here (deb.debian.org); building with the" \
             "host's network (--network=host): the RUN steps are sandbox-ai's own Containerfiles" >&2
      else
        echo "sandbox-ai build: no name resolves in a container, not even on the host's network (deb.debian.org)." >&2
        echo "  Look at: /etc/resolv.conf (a resolver only on 127.0.0.x?), podman info (networkBackend, pasta or" >&2
        echo "  slirp4netns), a firewall or VPN on this machine. Give a resolver: sandbox-ai build ... --dns IP" >&2
        echo "  (SANDBOX_AI_BUILD_NO_DNS_CHECK=1 builds without this check)" >&2
        exit 1
      fi
    fi
  else
    echo "sandbox-ai build: $probe_image could not be pulled to check the build's name resolution; building anyway" >&2
  fi
fi
# Every podman build and pull from here on says what it does as it goes, bounded and readable (progress.py: its
# steps as "building the image X (step 4/12): ...", a few lines of each step's output, the time it took, the whole
# end of a failure); every other podman command runs as it is. SANDBOX_AI_PODMAN_OUTPUT=full: podman's own output.
raw_podman=("${podman_cmd[@]}")
podman_cmd=("$python" -I "$script_dir/progress.py" podman "${podman_cmd[@]}")
if [[ "$vpn" == browser || "$vpn" == torbrowser || "$vpn" == ssh ]]; then
  [[ -z "$pin$uv$node$extension_only" ]] || {
    echo "sandbox-ai build: --pin, --uv, --node and --extension-only apply to the agent images, not $vpn" >&2; exit 2; }
  if [[ "$vpn" == ssh ]]; then
    [[ -z "$podman_url" ]] || {
      echo "sandbox-ai build: the SSH key's container runs on this machine's Podman (its key comes from this machine's secrets): build it without --podman-url" >&2; exit 2; }
  else
    [[ -z "$podman_url" ]] || {
      echo "sandbox-ai build: the browser runs on this machine's Podman (its display socket is the app's): build it without --podman-url" >&2; exit 2; }
  fi
  image=localhost/sandbox-ai-$vpn:latest
  # What the image is built from, as a label: a sandbox-ai whose server is another one says so (ssh_keys.image_stale).
  hash_label=()
  if [[ "$vpn" == ssh ]]; then
    hash_label=(--label "sandbox-ai.build-hash=$("$python" -I -c 'import hashlib, sys
digest = hashlib.sha256()
for path in sys.argv[1:]:
    digest.update(open(path, "rb").read())
print(digest.hexdigest())' "$script_dir/Containerfile.ssh" "$script_dir/ssh_mcp.py" "$script_dir/ssh_proxy_server.py" "$script_dir/Containerfile.ssh.lock")")
  fi
  # The Debian base pinned by its digest: pulled once here, built with --pull=never from exactly that one (a
  # --build-arg DEBIAN_IMAGE=... given is used as given).
  pinned=()
  given_base=""
  for arg in "$@"; do case "$arg" in *DEBIAN_IMAGE=*) given_base=1 ;; esac; done
  if [[ -z "$given_base" ]]; then
    base=docker.io/library/debian:bookworm-slim
    "${raw_podman[@]}" pull -q "$base" >/dev/null || { echo "sandbox-ai build: $base could not be pulled" >&2; exit 1; }
    digest=$("${raw_podman[@]}" image inspect --format '{{.Digest}}' "$base") || digest=""
    [[ "$digest" =~ ^sha256:[0-9a-f]{64}$ ]] || { echo "sandbox-ai build: Podman names no digest for $base" >&2; exit 1; }
    pinned=(--build-arg "DEBIAN_IMAGE=docker.io/library/debian@$digest")
    echo "sandbox-ai build: the $vpn's base: docker.io/library/debian@$digest ($base)" >&2
  fi
  last_step "${podman_cmd[@]}" build ${build_net[@]+"${build_net[@]}"} --pull=never ${pinned[@]+"${pinned[@]}"} \
    ${hash_label[@]+"${hash_label[@]}"} --tag "$image" --label "sandbox-ai.role=$vpn" --file "$script_dir/Containerfile.$vpn" "$@" "$script_dir"
fi
if [[ -n "$vpn" ]]; then
  [[ -z "$pin$uv$node$extension_only" ]] || {
    echo "sandbox-ai build: --pin, --uv, --node and --extension-only apply to the agent images, not $vpn" >&2; exit 2; }
  image=localhost/sandbox-ai-$vpn:latest
  [[ "$vpn" == vpn ]] || last_step "${podman_cmd[@]}" build ${build_net[@]+"${build_net[@]}"} --pull=newer --tag "$image" --label "sandbox-ai.role=$vpn" \
    --file "$script_dir/Containerfile.$vpn" "$@" "$script_dir"
  "${podman_cmd[@]}" build ${build_net[@]+"${build_net[@]}"} --pull=newer --tag "$image" --label "sandbox-ai.role=$vpn" \
    --file "$script_dir/Containerfile.$vpn" "$@" "$script_dir"
  # wireguard-go is optional (the fallback without the host's wireguard module): say at the end whether it is in.
  wireguard_go=$("${podman_cmd[@]}" run --rm --pull=never --network=none --entrypoint=/bin/cat "$image" \
    /usr/local/share/sandbox-ai/wireguard-go 2>/dev/null) || wireguard_go=""
  case "$wireguard_go" in
    built*) echo "sandbox-ai build: $image: wireguard-go $wireguard_go" >&2 ;;
    "") echo "sandbox-ai build: $image built; whether it has wireguard-go could not be read" >&2 ;;
    *) echo "sandbox-ai build: WARNING: $image has no wireguard-go ($wireguard_go). WireGuard profiles then need" \
            "the host's kernel module (sudo modprobe wireguard; check with sandbox-ai doctor), or rebuild with" \
            "network for Go's module proxy (or --build-arg GOPROXY=URL)." >&2 ;;
  esac
  exit 0
fi
semver='^[0-9]+\.[0-9]+\.[0-9]+([.+-][0-9A-Za-z.+-]+)?$'
if [[ -n "$pin" ]]; then
  [[ ${#agents[@]} == 1 ]] || { echo "sandbox-ai build: --pin applies to one agent, not $([[ -n "$team" ]] && echo team || echo all)" >&2; exit 2; }
  [[ "$pin" =~ $semver ]] || { echo "sandbox-ai build: --pin expects X.Y.Z: $pin" >&2; exit 2; }
fi
if [[ -n "$newest" ]]; then
  [[ -z "$pin" ]] || { echo "sandbox-ai build: --pin or --newest, not both" >&2; exit 2; }
  [[ -n "$team" && "$team" == 1 ]] || [[ " ${agents[*]} " =~ \ (claude|codex|opencode)\  ]] || {
    echo "sandbox-ai build: --newest applies to claude, codex, opencode and team (the others: their reviewed release only)" >&2
    exit 2; }
fi
[[ -z "$uv" || "$uv" =~ ^[0-9A-Za-z._-]+$ ]] || { echo "sandbox-ai build: --uv expects a tag: $uv" >&2; exit 2; }
[[ -z "$node" || "$node" =~ ^[A-Za-z0-9./:@_-]+$ ]] || { echo "sandbox-ai build: --node expects an image: $node" >&2; exit 2; }
if [[ "$variant_kind" == based ]]; then
  # A variant on one of your images (sandbox-ai images new NAME --base IMAGE): that image is its Node.js base.
  [[ -z "$node" ]] || { echo "sandbox-ai build: --node: the variant $variant is built on your own image" >&2; exit 2; }
  [[ -z "$podman_url" ]] || { echo "sandbox-ai build: the variant $variant is built on your own image, which is recorded on this machine: build it without --podman-url" >&2; exit 2; }
fi

package() {
  case "$1" in
    codex) echo "@openai/codex" ;;
    claude) echo "@anthropic-ai/claude-code" ;;
    opencode) echo "opencode-ai" ;;
  esac
}

# OpenCode 2, Hermes, DSH, Qwen Code, Goose, OpenHands, nanobot, Letta Code, Pi: the reviewed release only (its lock file belongs to it), never the newest.
# Claude Code, Codex and OpenCode: the reviewed release by default (its ARG), another with --pin or --newest.
reviewed_version() {
  sed -n "s/^ARG ${1^^}_VERSION=//p" "$script_dir/Containerfile.$1"
}
reviewed_name() {
  case "$1" in opencode2) echo "OpenCode 2" ;; hermes) echo Hermes ;; dsh) echo "DeepSeek Harness" ;; qwen) echo "Qwen Code" ;; goose) echo Goose ;;
    openhands) echo OpenHands ;; nanobot) echo nanobot ;; letta) echo "Letta Code" ;; pi) echo Pi ;; omp) echo oh-my-pi ;; vibe) echo "Mistral Vibe" ;; zcode) echo ZCode ;; esac
}

# The version label LABEL of IMAGE in this Podman's store (X.Y.Z), else nothing: what a rebuild is compared with.
present_version() {
  local found id value
  found=$("${raw_podman[@]}" image inspect --format "{{.Id}} {{index .Labels \"$2\"}}" "$1" 2>/dev/null) || return 0
  read -r id value _ <<<"$found"
  [[ "$id" =~ ^[0-9a-f]{12,64}$ && "$value" =~ $semver ]] && echo "$value"
  return 0
}
# Whether IMAGE is in this Podman's store (its ID answered).
image_there() {
  local id
  id=$("${raw_podman[@]}" image inspect --format '{{.Id}} {{index .Labels "sandbox-ai.role"}}' "$1" 2>/dev/null) || return 1
  [[ "${id%% *}" =~ ^[0-9a-f]{12,64}$ ]]
}
LABEL_VERSION=sandbox-ai.agent-version
# Whether release $1 is newer than $2 (X.Y.Z; a pre-release before its release).
is_newer() {
  "$python" -I -c 'import re, sys
def key(v):
    m = re.match(r"(\d+)\.(\d+)\.(\d+)(.*)", v)
    return (int(m[1]), int(m[2]), int(m[3]), 0 if m[4][:1] == "-" else 1) if m else (-1,)
sys.exit(0 if key(sys.argv[1]) > key(sys.argv[2]) else 1)' "$1" "$2"
}
# The live bug 2026-12-26 ("neu starten nimmt kein neues claude image"): a rebuild at the reviewed release went OLDER
# than the image there (built before at a newer one), and the restart then showed the older agent. Never silently:
# the newer of the reviewed release and the one in IMAGES (IMAGE LABEL pairs) is built; --pin builds an older one.
kept_or_reviewed() {
  local version=$1 found
  shift
  while [[ $# -ge 2 ]]; do
    found=$(present_version "$1" "$2")
    if [[ -n "$found" ]] && is_newer "$found" "$version"; then version=$found; fi
    shift 2
  done
  echo "$version"
}

team_build() {
  # The base (Containerfile.team): Claude Code, Codex and OpenCode, each at the release sandbox-ai reviewed (its ARG
  # there; --newest: the newest npm release) unless a --build-arg pins it; no extensions. --with A,B (repeatable, "all"): the image with those agents as layers on the base
  # (team_image.py), the base built first when it is not there. The base built again: the team images with layers
  # that are there are built again on it, so that they share it.
  local extra=(--pull=newer) labels=() agent given version reviewed with=() rest=() layer_list="" name list status=0
  [[ -z "$pin$extension_only" ]] || {
    echo "sandbox-ai build: --pin and --extension-only apply to one agent's image, not team" >&2; exit 2; }
  while [[ $# -gt 0 ]]; do
    case "$1" in
      --with) [[ $# -ge 2 && -n "$2" ]] || die_usage; with+=("$2"); shift 2 ;;
      --with=*) [[ -n "${1#--with=}" ]] || die_usage; with+=("${1#--with=}"); shift ;;
      *) rest+=("$1"); shift ;;
    esac
  done
  set -- ${rest[@]+"${rest[@]}"}
  if [[ ${#with[@]} -gt 0 ]]; then
    layer_list=$("$python" -I "$script_dir/team_image.py" layers "$(IFS=,; echo "${with[*]}")") || exit 2
    if [[ -n "$layer_list" ]] && "${raw_podman[@]}" image exists localhost/team-sandbox:latest >/dev/null 2>&1; then
      team_layers_build "$layer_list" "$@"
      exit $?
    fi
    [[ -z "$layer_list" ]] || echo "sandbox-ai build: team: the base (localhost/team-sandbox:latest) is not there yet: building it first" >&2
  fi
  for agent in claude codex opencode; do
    given=$(explicit_version "$agent" "$@")
    if [[ -n "$given" ]]; then
      version=${given#set:}
      [[ "$version" =~ $semver ]] || { echo "sandbox-ai build: ${agent^^}_VERSION expects X.Y.Z: '$version'" >&2; exit 2; }
    elif [[ -n "$newest" ]]; then
      version=$(latest_version "$(package "$agent")")
      extra+=(--build-arg "${agent^^}_VERSION=$version")
    else
      reviewed=$(sed -n "s/^ARG ${agent^^}_VERSION=//p" "$script_dir/Containerfile.team")
      # (never older than the team image there, nor than the agent's own image)
      version=$(kept_or_reviewed "$reviewed" localhost/team-sandbox:latest "sandbox-ai.$agent-version" \
                "localhost/$agent-sandbox:base" sandbox-ai.agent-version)
      if [[ "$version" != "$reviewed" ]]; then
        extra+=(--build-arg "${agent^^}_VERSION=$version")
        echo "sandbox-ai build: team: $agent -> $version (kept: newer than the reviewed $reviewed;" \
             "--build-arg ${agent^^}_VERSION=$reviewed builds that)" >&2
        labels+=(--label "sandbox-ai.$agent-version=$version")
        continue
      fi
    fi
    echo "sandbox-ai build: team: $agent -> $version" >&2
    labels+=(--label "sandbox-ai.$agent-version=$version")
  done
  [[ -z "$uv" ]] || extra+=(--build-arg "UV_VERSION=$uv")
  [[ -z "$node" ]] || extra+=(--build-arg "NODE_IMAGE=$node")
  "${podman_cmd[@]}" build ${build_net[@]+"${build_net[@]}"} --tag localhost/team-sandbox:latest --label sandbox-ai.role=team "${labels[@]}" \
    --file "$script_dir/Containerfile.team" "${extra[@]}" "$@" "$script_dir" || exit $?
  if [[ -n "$layer_list" ]]; then
    team_layers_build "$layer_list" "$@"
    exit $?
  fi
  # The team images with layers that are there: again, on the new base (else each kept the old one).
  while read -r name; do
    list=$("$python" -I "$script_dir/team_image.py" layers-of "$name" 2>/dev/null) || continue
    [[ -n "$list" ]] || continue
    echo "sandbox-ai build: team: ${name%:latest} again, on the new base" >&2
    team_layers_build "$list" "$@" || status=1
  done < <("${raw_podman[@]}" images --format '{{.Repository}}:{{.Tag}}' 2>/dev/null | sort -u)
  exit $status
}

# The team image with the agents LIST (team_image.py's order) as layers on the base: each at the release sandbox-ai
# reviewed, made from its own Containerfile (its lock, its checks, its telemetry guard).
team_layers_build() {
  local list=$1 image file agent version given labels=() status=0
  shift
  for agent in $list; do
    given=$(explicit_version "$agent" "$@")
    version=$(reviewed_version "$agent")
    [[ -z "$given" || "${given#set:}" == "$version" || "${given#set:}" == "v$version" ]] || {
      echo "sandbox-ai build: $(reviewed_name "$agent") is built at the release sandbox-ai reviewed, $version, not ${given#set:}" >&2
      return 2; }
    echo "sandbox-ai build: team: $agent -> $version (pinned)" >&2
    labels+=(--label "sandbox-ai.$agent-version=$version")
  done
  # shellcheck disable=SC2086  # (LIST: agent names, one word each)
  image=$("$python" -I "$script_dir/team_image.py" image $list) || return 2
  file=$(mktemp "${TMPDIR:-/tmp}/sandbox-ai-team-Containerfile.XXXXXX") || return 1
  # shellcheck disable=SC2086
  "$python" -I "$script_dir/team_image.py" containerfile $list > "$file" || { rm -f "$file"; return 2; }
  echo "sandbox-ai build: team: $image (claude codex opencode $list)" >&2
  "${podman_cmd[@]}" build ${build_net[@]+"${build_net[@]}"} --pull=never --tag "$image" --label sandbox-ai.role=team \
    --label "sandbox-ai.team-agents=claude,codex,opencode,${list// /,}" "${labels[@]}" --file "$file" "$@" \
    "$script_dir" || status=$?
  rm -f "$file"
  return $status
}

latest_version() {
  local version
  if command -v npm >/dev/null; then
    version=$(npm view "$1" version)
  else
    version=$(python3 -I -c 'import json,sys,urllib.request
print(json.load(urllib.request.urlopen(sys.argv[1], timeout=30))["version"])' "https://registry.npmjs.org/$1/latest")
  fi
  # The value becomes a build argument; accept plain semver only.
  [[ "$version" =~ $semver ]] || {
    echo "sandbox-ai build: unexpected version for $1: $version" >&2; exit 1; }
  echo "$version"
}

# A version given as podman build argument pins too.
# Prints "set:VALUE" when the argument is present (VALUE may be empty), nothing otherwise.
explicit_version() {
  local key="${1^^}_VERSION=" previous="" arg found=""
  for arg in "${@:2}"; do
    if [[ "$previous" == --build-arg && "$arg" == "$key"* ]]; then found="set:${arg#"$key"}"; fi
    if [[ "$arg" == --build-arg="$key"* ]]; then found="set:${arg#--build-arg="$key"}"; fi
    previous=$arg
  done
  echo "$found"
}

# Cairn's own container (--cairn): the commit sandbox-ai reviewed only (Containerfile.cairn: its commit, its lock), on
# a Debian base pinned by its digest (pulled once here; a --build-arg DEBIAN_IMAGE=... given is used as given); uv's
# pinned image is pulled for the build stage. No agent image is needed: its workers are the session's agents.
cairn_build() {
  [[ -z "$pin$extension_only$node" ]] || {
    echo "sandbox-ai build: --pin, --node and --extension-only apply to the agent images, not cairn" >&2; exit 2; }
  local commit arg extra=() given_base="" base digest
  commit=$(sed -n 's/^ARG CAIRN_COMMIT=//p' "$script_dir/Containerfile.cairn")
  for arg in "$@"; do
    case "$arg" in
      *CAIRN_COMMIT=*)
        echo "sandbox-ai build: Cairn is built at the commit sandbox-ai reviewed, $commit" >&2; exit 2 ;;
      *DEBIAN_IMAGE=*) given_base=1 ;;
    esac
  done
  [[ -z "$uv" ]] || extra+=(--build-arg "UV_VERSION=$uv")
  if [[ -z "$given_base" ]]; then
    base=docker.io/library/debian:bookworm-slim
    "${raw_podman[@]}" pull -q "$base" >/dev/null || { echo "sandbox-ai build: $base could not be pulled" >&2; exit 1; }
    digest=$("${raw_podman[@]}" image inspect --format '{{.Digest}}' "$base") || digest=""
    [[ "$digest" =~ ^sha256:[0-9a-f]{64}$ ]] || { echo "sandbox-ai build: Podman names no digest for $base" >&2; exit 1; }
    extra+=(--build-arg "DEBIAN_IMAGE=docker.io/library/debian@$digest")
    echo "sandbox-ai build: Cairn's base: docker.io/library/debian@$digest ($base)" >&2
  fi
  echo "sandbox-ai build: cairn -> $commit (localhost/sandbox-ai-cairn:latest)" >&2
  last_step "${podman_cmd[@]}" build ${build_net[@]+"${build_net[@]}"} --tag localhost/sandbox-ai-cairn:latest \
    --label sandbox-ai.role=cairn --label "sandbox-ai.cairn-commit=$commit" ${extra[@]+"${extra[@]}"} \
    --file "$script_dir/Containerfile.cairn" "$@" "$script_dir"
}

if [[ "$team" == cairn ]]; then
  cairn_build "$@"
fi

# ARTEX's own container (--artex): the reviewed commit only, with sandbox-ai's patches (Containerfile.artex: its
# commit, its tree, its pinned bases and packages; artex-build/). Nothing of it is chosen here: another commit, tree,
# base or snapshot given as a build argument is refused.
artex_build() {
  [[ -z "$pin$extension_only$node$uv" ]] || {
    echo "sandbox-ai build: --pin, --node, --uv and --extension-only apply to the agent images, not artex" >&2; exit 2; }
  local commit arg build_hash
  commit=$(sed -n 's/^ARG ARTEX_COMMIT=//p' "$script_dir/Containerfile.artex" | head -n 1)
  for arg in "$@"; do
    case "$arg" in
      *ARTEX_COMMIT=*|*ARTEX_TREE=*|*DEBIAN_IMAGE=*|*NODE_IMAGE=*|*GO_IMAGE=*|*DEBIAN_SNAPSHOT=*)
        echo "sandbox-ai build: ARTEX is built from the commit sandbox-ai reviewed ($commit) on the bases its" \
             "Containerfile pins" >&2; exit 2 ;;
    esac
  done
  # What it is built from (artex.py build_hash: Containerfile.artex and artex-build/), as a label: a start refuses an
  # image of other files (its security patches may differ), sandbox-ai outdated and doctor name it.
  build_hash=$("$python" -I "$script_dir/artex.py" build-hash) || {
    echo "sandbox-ai build: the hash of ARTEX's build files could not be made" >&2; exit 1; }
  echo "sandbox-ai build: artex -> $commit with sandbox-ai's patches (localhost/sandbox-ai-artex:latest)" >&2
  last_step "${podman_cmd[@]}" build ${build_net[@]+"${build_net[@]}"} --tag localhost/sandbox-ai-artex:latest \
    --label sandbox-ai.role=artex --label "sandbox-ai.artex-commit=$commit" \
    --label "sandbox-ai.build-hash=$build_hash" --file "$script_dir/Containerfile.artex" "$@" "$script_dir"
}

if [[ "$team" == artex ]]; then
  artex_build "$@"
fi
if [[ -n "$team" ]]; then
  team_build "$@"
fi

# Check every extension and resolve every version before building anything.
declare -A kinds=() variant_counts=()
for agent in "${agents[@]}"; do
  plan=$("${images[@]}" build-plan "$agent") || {
    echo "sandbox-ai build: fix the extension of $agent first (sandbox-ai images check $agent)" >&2; exit 1; }
  read -r _ kind count <<<"$plan"
  kinds[$agent]=$kind variant_counts[$agent]=$count
done
declare -A versions=() pinned=()
for agent in "${agents[@]}"; do
  [[ -z "$extension_only" ]] || break
  given=$(explicit_version "$agent" "$@")
  given_set=${given:+1}
  given=${given#set:}
  if [[ -n "$pin" && -n "$given" && "$given" != "$pin" ]]; then
    echo "sandbox-ai build: --pin $pin conflicts with --build-arg ${agent^^}_VERSION=$given" >&2; exit 2
  fi
  if [[ -n "$given_set" && ! "$given" =~ $semver ]]; then
    echo "sandbox-ai build: ${agent^^}_VERSION expects X.Y.Z: '$given'" >&2; exit 2
  fi
  if [[ "$agent" == opencode2 || "$agent" == hermes || "$agent" == dsh || "$agent" == qwen || "$agent" == goose || "$agent" == openhands || "$agent" == nanobot || "$agent" == letta || "$agent" == pi || "$agent" == omp || "$agent" == vibe || "$agent" == zcode ]]; then
    reviewed=$(reviewed_version "$agent")
    for wanted in "$pin" "$given"; do
      [[ -z "$wanted" || "${wanted#v}" == "$reviewed" ]] || {
        echo "sandbox-ai build: $(reviewed_name "$agent") is built at the release sandbox-ai reviewed, $reviewed, not $wanted" >&2; exit 2; }
    done
    versions[$agent]=$reviewed pinned[$agent]=1
  elif [[ -n "$pin" ]]; then
    versions[$agent]=$pin pinned[$agent]=1
  elif [[ -n "$given_set" ]]; then
    versions[$agent]=$given pinned[$agent]=given
  elif [[ -n "$newest" ]]; then
    versions[$agent]=$(latest_version "$(package "$agent")")
  else
    reviewed=$(reviewed_version "$agent")
    # (never older than the image this build replaces: kept_or_reviewed)
    if [[ "$variant_kind" == based ]]; then
      versions[$agent]=$(kept_or_reviewed "$reviewed" "localhost/${agent}-sandbox-${variant%%@*}:base" "$LABEL_VERSION")
    else
      versions[$agent]=$(kept_or_reviewed "$reviewed" "localhost/${agent}-sandbox:base" "$LABEL_VERSION" \
                         "localhost/${agent}-sandbox:latest" "$LABEL_VERSION")
    fi
    pinned[$agent]=reviewed
    [[ "${versions[$agent]}" == "$reviewed" ]] || pinned[$agent]=kept
  fi
  case "${pinned[$agent]:-}" in
    reviewed) said=" (reviewed)" ;; "") said="" ;;
    kept) said=" (kept: the image there has it, newer than the reviewed $reviewed; --pin $reviewed builds that)" ;;
    *) said=" (pinned)" ;;
  esac
  echo "sandbox-ai build: $agent -> ${versions[$agent]}$said" >&2
done

status=0
for agent in "${agents[@]}"; do
  if [[ -z "$extension_only" && "$variant_kind" == based ]]; then
    # The agent's layers on your image (made ready first: images.py prep), with nothing pulled implicitly: uv's image
    # is pulled here as the other builds refresh it, the rest is local (--pull=never).
    prep=$("${images[@]}" prep "$variant" | tail -n 1) || exit 1
    uv_tag=${uv:-$(sed -n 's/^ARG UV_VERSION=//p' "$script_dir/Containerfile.$agent")}
    "${podman_cmd[@]}" pull "ghcr.io/astral-sh/uv:${uv_tag:-latest}" >/dev/null || {
      echo "sandbox-ai build: the uv image ghcr.io/astral-sh/uv:${uv_tag:-latest} could not be pulled" >&2; exit 1; }
    extra=(--pull=never --build-arg "NODE_IMAGE=$prep")
    [[ "${pinned[$agent]:-}" == given ]] || extra+=(--build-arg "${agent^^}_VERSION=${versions[$agent]}")
    [[ -z "$uv" ]] || extra+=(--build-arg "UV_VERSION=$uv")
    extra+=(--label "sandbox-ai.agent-version=${versions[$agent]}")
    # What it is built from (images.py build_hash): sandbox-ai outdated advises a rebuild once that changes.
    extra+=(--label "sandbox-ai.build-hash=$("${images[@]}" build-hash "$agent")")
    "${podman_cmd[@]}" build ${build_net[@]+"${build_net[@]}"} --tag "localhost/${agent}-sandbox-${variant%%@*}:base" \
      --file "$script_dir/Containerfile.$agent" "${extra[@]}" "$@" "$script_dir"
  elif [[ -z "$extension_only" ]]; then
    # Floating base tags are refreshed; pinned ones stay what they name.
    extra=(--pull=newer)
    [[ "${pinned[$agent]:-}" == given ]] || extra+=(--build-arg "${agent^^}_VERSION=${versions[$agent]}")
    [[ -z "$uv" ]] || extra+=(--build-arg "UV_VERSION=$uv")
    [[ -z "$node" ]] || extra+=(--build-arg "NODE_IMAGE=$node")
    extra+=(--label "sandbox-ai.agent-version=${versions[$agent]}")
    extra+=(--label "sandbox-ai.build-hash=$("${images[@]}" build-hash "$agent")")
    # Without an extension the base is the agent's image; with one, the layer below it.
    tags=(--tag "localhost/${agent}-sandbox:base")
    [[ "${kinds[$agent]}" != plain ]] || tags=(--tag "localhost/${agent}-sandbox:latest" "${tags[@]}")
    "${podman_cmd[@]}" build ${build_net[@]+"${build_net[@]}"} "${tags[@]}" --file "$script_dir/Containerfile.$agent" \
      "${extra[@]}" "$@" "$script_dir"
  fi
  layer=(layer "$agent" --variants)
  [[ -z "$variant" ]] || layer=(layer "$variant")
  if [[ -n "$variant" || -n "$extension_only" || "${kinds[$agent]}" != plain || "${variant_counts[$agent]}" != 0 ]]; then
    "${images[@]}" ${podman_url:+--podman-url "$podman_url"} "${layer[@]}" || status=1
  fi
done
# A start with --with runs on the team image (Claude Code, Codex and OpenCode in one): built again too when it is
# there, with the agent just built - else its restart stayed on the old one (live bug 2026-12-26). `build all` and
# `build A B team` build it once themselves (SANDBOX_AI_BUILD_NO_TEAM=1 for the others).
team_args=()
for agent in "${agents[@]}"; do
  [[ -z "$extension_only$variant" ]] || break  # (an extension or a variant: the team image has none of it)
  case "$agent" in claude|codex|opencode) team_args+=(--build-arg "${agent^^}_VERSION=${versions[$agent]}") ;; esac
done
if [[ $status == 0 && -z "$extension_only$variant${SANDBOX_AI_BUILD_NO_TEAM:-}" && ${#team_args[@]} -gt 0 ]] \
    && image_there localhost/team-sandbox:latest; then
  echo "sandbox-ai build: team: the team images there (starts with --with) are built again too, with ${agents[*]}" \
       "${versions[${agents[0]}]}" >&2
  SANDBOX_AI_BUILD_CGROUP_SAID=1 "$BASH" "$script_path" ${podman_url:+--podman-url "$podman_url"} ${uv:+--uv "$uv"} \
    ${node:+--node "$node"} team "${team_args[@]}" "$@" || status=1
fi
exit $status
