# Install and images

[Deutsch](de/install.md) · [Guide index](README.md) · [README](../../README.md)

Requirements, the four ways to install, updates, the `sandbox-ai` command and the agents' images.

**Contents of this page**

- [Requirements](#requirements)
- [Installation and updates](#installation-and-updates)
  - [Four ways to install](#four-ways-to-install)
  - [Updates, for every kind of installation](#updates-for-every-kind-of-installation)
  - [install.sh](#installsh)
  - [What runs: MCP servers, toolchains, images (`sandbox-ai outdated`)](#what-runs-mcp-servers-toolchains-images-sandbox-ai-outdated)
- [The sandbox-ai command](#the-sandbox-ai-command)
- [Images: build and update](#images-build-and-update)
  - [Install: all, nothing or a part](#install-all-nothing-or-a-part)
  - [Extensions and variants](#extensions-and-variants)
  - [Your own images: services beside the agent, bases of variants](#your-own-images-services-beside-the-agent-bases-of-variants)

**At a glance**

- **Easiest:** `install.sh` installs the command line and the desktop app; `sandbox-ai update` keeps them current, signed. Other ways: `pip install sandbox-ai-app`, the one-file `sandbox-ai.pyz`, the AppImage (Linux) or `sandbox-ai.app` (macOS) - see [Four ways to install](#four-ways-to-install).
- **Needs:** Linux with rootless Podman, or Bubblewrap with Firejail; macOS with a rootless `podman machine`. Run as an ordinary user, never with `sudo` ([Requirements](#requirements)).
- **First, always:** `sandbox-ai doctor` says what is missing on this host and the command that fixes it.
- **Then:** `sandbox-ai build claude` builds an agent's image (or `codex`, `opencode`, `all`; [Images](#images-build-and-update)).
- **Updates:** `sandbox-ai update --check` only looks, `sandbox-ai update` installs, `sandbox-ai update --rollback` goes back ([Updates](#updates-for-every-kind-of-installation)).
- **A git checkout:** `sandbox-ai update` asks on a terminal, then runs `git pull --ff-only` and `./install.sh --from .`; `--yes` does both unasked.

## Requirements

Run as an ordinary host user, without `sudo`. The launchers need Bash,
Python 3.9 or newer and `readlink`.

- **Podman (default backend):** working rootless Podman, delegated UID/GID
  ranges, `pasta`, and one prebuilt image per agent.
- **Bubblewrap:** host-installed agents, `bwrap`, `firejail`, `nft`, `setpriv`,
  `newuidmap`, `newgidmap` and, for networking, `slirp4netns`. `/etc/subuid`
  and `/etc/subgid` need a delegated range of at least 65536 IDs. Bubblewrap
  uses the host's `/usr`, so tools such as `tmux`, `Xvfb` or `x11vnc` must be
  installed on the host for the matching features. An NVM-based installation
  may need an explicit read-only `--runtime` directory. Bubblewrap keeps your
  terminal, so it refuses to start interactively on kernels that allow
  `TIOCSTI` input injection (`dev.tty.legacy_tiocsti` not 0, or a kernel
  before 6.2).

## Installation and updates

### Four ways to install

| Way | For | Needs on the host | Updates |
|---|---|---|---|
| `install.sh` | the command line and the app, kept up to date (recommended) | Bash, Python 3.9+, `readlink`; for the app PySide6 (the installer fetches it) | `sandbox-ai update`, signed |
| `pip install sandbox-ai-app` | the command line and the web interface in a Python environment; `pip install 'sandbox-ai-app[gui]'` adds the desktop app | Python 3.9+; the app: PySide6 (the extra brings it) | `sandbox-ai update` (the release's wheel, signed), or `pip install -U sandbox-ai-app` |
| `sandbox-ai.pyz` | the command line in one file, nothing installed | Python 3.9+ | `./sandbox-ai.pyz update` replaces the file, signed |
| AppImage (Linux) / `sandbox-ai.app` (macOS) | the app with the command line inside, its own Python and Qt | Linux: glibc 2.34+ (aarch64: 2.39+) and the desktop's OpenGL/EGL, xkbcommon, fontconfig libraries; macOS 14+ | Settings › Updates in the app, or `… cli update`: replaces the file or `sandbox-ai.app`, signed |

Every way runs the sandboxes the same way and needs the same backend: on Linux rootless **Podman** or
**Bubblewrap with Firejail** (see [Requirements](#requirements)); on macOS **Podman** with a rootless
`podman machine` that shares `/Users` (`sandbox-ai doctor` checks it and prints the commands), and Homebrew's
Bash for `sandbox-ai build` (`brew install bash`). The release files are on the
[releases page](https://github.com/c0decave/sandbox-ai/releases); `latest/download/NAME` always names the newest.

**sandbox-ai.pyz** - one file, any Python 3.9 or newer:

```bash
mkdir -p ~/.local/bin && cd ~/.local/bin   # not into a project: an agent could rewrite it there
curl -fLO https://github.com/c0decave/sandbox-ai/releases/latest/download/sandbox-ai.pyz
chmod +x sandbox-ai.pyz
./sandbox-ai.pyz doctor                       # or: python3 -I sandbox-ai.pyz doctor (any Python 3.9+)
./sandbox-ai.pyz build claude
./sandbox-ai.pyz claude -w ~/src/myproject
```

- A workspace, an rw mount or `--state-dir` that holds the `.pyz` (or the AppImage) or its unpacked copy is refused.
- **First start:** it unpacks itself into `~/.cache/sandbox-ai/pyz/VERSION-DIGEST-PYTHON/` (about a second; private,
  read-only, each file checked against the manifest inside the `.pyz`) and runs from there.
- **Every later start** checks that copy and refuses it once anything in it changed; remove it with the `chmod -R u+w
  ... && rm -rf ...` the message shows, the next start unpacks it again. A copy that lost files (a cache cleaner) is
  unpacked again.
- **The check finds damage,** not a deliberate change with your own user's rights (the record lies beside the copy).
  Sandboxes never get `~/.cache/sandbox-ai` (a private location for the launcher), and a cache inside a tree an earlier
  run exposed to a sandbox is refused.
- **Old copies:** a start removes the copies of other versions that nothing runs from any more (on Linux; on macOS
  remove them yourself: `chmod -R u+w ~/.cache/sandbox-ai/pyz && rm -rf ~/.cache/sandbox-ai/pyz`).
- `./sandbox-ai.pyz` runs `python3 -I` (the file starts with a shell line); with another Python run it yourself with `-I`.

**AppImage (Linux, x86_64 and aarch64)** - the app, with the command line inside:

```bash
mkdir -p ~/.local/bin && cd ~/.local/bin   # not into a project (see above)
curl -fLO https://github.com/c0decave/sandbox-ai/releases/latest/download/sandbox-ai-x86_64.AppImage
chmod +x sandbox-ai-x86_64.AppImage
./sandbox-ai-x86_64.AppImage                  # the app
./sandbox-ai-x86_64.AppImage cli doctor       # the command line: cli ARGS...
ln -s sandbox-ai-x86_64.AppImage ~/.local/bin/sandbox-ai   # called as sandbox-ai, it is the command line
```

- On ARM the file is `sandbox-ai-aarch64.AppImage`.
- **Without FUSE** (containers, some minimal systems) run it as `TMPDIR=$(mktemp -d) ./sandbox-ai-x86_64.AppImage
  --appimage-extract-and-run ...`: the runtime unpacks into `$TMPDIR/appimage_extracted_<hash>` and reuses a folder
  of that name, so it must not be the shared `/tmp` (AppRun refuses a folder that belongs to another user or that
  others can write).
- **First start:** it copies its Python and sandbox-ai into `~/.cache/sandbox-ai/appimage/` (about 70 MB, checked like
  the `.pyz`), so that sessions and kept starts go on after the AppImage has ended; PySide6 stays inside the AppImage.
- **OpenGL/EGL** comes from the system, as for every Qt program (Debian/Ubuntu: `libegl1 libgl1 libopengl0
  libxkbcommon0 libfontconfig1 libglib2.0-0 libdbus-1-3 libgssapi-krb5-2`, on a desktop already there; Qt's network
  module needs the last one even for the app's local sockets).
- **An X11 session** also needs Qt's xcb libraries (`libxcb-cursor0 libxkbcommon-x11-0 libxcb-icccm4 libxcb-image0
  libxcb-keysyms1 libxcb-render-util0 libxcb-xkb1`; Qt names a missing one); a Wayland session needs none of them.
- The app's terminal tabs (QtWebEngine) are not included: terminals open in a terminal window. A start at login, set
  up in the app, runs the AppImage.

**macOS (Apple silicon and Intel, macOS 14 or newer)** - `sandbox-ai-arm64.dmg` or `sandbox-ai-x86_64.dmg`:
open it and drag `sandbox-ai.app` to Applications. The app is not signed with an Apple developer ID and not
notarised, so macOS refuses the first start: on macOS 14 right-click the app > **Open** > **Open**; on macOS 15
and newer open it once, then System Settings > Privacy & Security > **Open Anyway**. Or remove the quarantine
mark of the download yourself:

```bash
xattr -dr com.apple.quarantine /Applications/sandbox-ai.app
open /Applications/sandbox-ai.app
sudo mkdir -p /usr/local/bin && sudo ln -sf /Applications/sandbox-ai.app/Contents/MacOS/sandbox-ai /usr/local/bin/sandbox-ai   # the command line (the folder is missing on a new Apple silicon Mac)
sandbox-ai doctor                             # podman machine: running, rootless, /Users shared
```

On a Mac:

- **Start at login** (the app's setting) writes a LaunchAgent (`~/Library/LaunchAgents/org.sandbox-ai.app.plist`, read
  at the next login; unticked, it is removed and unloaded).
- **Terminal windows** open in Terminal (`SANDBOX_AI_TERMINAL=iTerm`: iTerm).
- **Notifications:** an app run by a Python of its own (install.sh, pip) notifies through `osascript`.
- **Claude Code** keeps its login in the Keychain, out of a sandbox's reach: log in once with `sandbox-ai login claude`.

**Check a download.** `SHA256SUMS` lists every release file, `SHA256SUMS.sig` signs it with the
release key (fingerprint `SHA256:4Of0GsID4w0KNilg2VbymVRcyopNJbbq7K1P1qXg+Ug`; from 0.1.92 on) ([Signed updates](#installation-and-updates), [RELEASING.md](../../RELEASING.md#check-a-release-by-hand)):

```bash
curl -fLO https://github.com/c0decave/sandbox-ai/releases/latest/download/SHA256SUMS
curl -fLO https://github.com/c0decave/sandbox-ai/releases/latest/download/SHA256SUMS.sig
printf 'release@sandbox-ai namespaces="sandbox-ai-release" %s\n' "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAINQqX1NPqPNC4m+fXyuksr4RrbfFyhT/s+amAm8ABjTJ" > signers
ssh-keygen -Y verify -f signers -I release@sandbox-ai -n sandbox-ai-release -s SHA256SUMS.sig < SHA256SUMS
sha256sum -c --ignore-missing SHA256SUMS      # macOS: shasum -a 256 -c --ignore-missing SHA256SUMS
```

**From PyPI** - the package is called `sandbox-ai-app` (the name `sandbox-ai`
on PyPI is not this project), its command is still `sandbox-ai`:

```bash
pipx install sandbox-ai-app                    # the command line and the web interface (sandbox-ai web)
pipx install 'sandbox-ai-app[gui]'             # with the desktop app: sandbox-ai-app (PySide6)
python3 -m pip install 'sandbox-ai-app[gui]'   # the same with pip, in a virtual environment
sandbox-ai update                              # update: the release's wheel, signed (or from PyPI:
pipx upgrade sandbox-ai-app                    #   pipx upgrade, pip install -U 'sandbox-ai-app[gui]')
```

The extra `[gui]` pins PySide6 exactly (6.12.0 on Python 3.12+; older Pythons
get the release that runs there). Started without it, `sandbox-ai-app` says how
to add it. The app finds the `sandbox-ai` of its own installation. A checkout works
without installing (`./sandbox-ai claude`), but it must not be a workspace
itself: the agent could rewrite the launcher. How releases are built and
published is in [RELEASING.md](../../RELEASING.md).

### Updates, for every kind of installation

- **Source:** the release's files on GitHub (`https://github.com/c0decave/sandbox-ai`; another repository with `--source URL` or `sandbox-ai update mode MODE --source URL`).
- **The check, everywhere:** `SHA256SUMS.sig` must be a good signature of `SHA256SUMS` by a release key the installed copy trusts (`sandbox-ai version --verbose` lists them); the downloaded file must have the SHA-256 listed there; a release older than the installed one is refused.
- **A copy newer than the newest release** (checkout, another source, a release not published there yet) has nothing to update and says so: `update --check` ends with "result: sandbox-ai 0.1.193 is newer than the newest release 0.1.188: nothing to update"; `sandbox-ai update` says the same with status 0; so do the app, the web interface and `hosts list`.
- **A possible replay:** an older release is refused ("an old release served again?") only when this installation has seen a newer one from the same source before (kept per source).
- **In the app:** **Settings > Updates**: Check now, Install now... (downloaded, checked and installed in the background), Roll back..., then **Restart the app**.

| Installed as | Update | It downloads | The version before |
|---|---|---|---|
| `install.sh`, for you | `sandbox-ai update` | `sandbox-ai-bundle-X.Y.Z.tar.gz` | kept in `versions/` (the last 2): `sandbox-ai update --rollback` |
| `install.sh --system` | `sudo sandbox-ai update` (the app: Update now… runs it in a terminal, sudo asks there) | the same | the same, as root |
| `./install.sh --from .` (a checkout, installed) | `sandbox-ai update` takes the next release; from the checkout again: `git pull && ./install.sh --from .` | the same | the same |
| `sandbox-ai.pyz` | `./sandbox-ai.pyz update` | `sandbox-ai.pyz` (it replaces the file it was started from) | kept in `~/.cache/sandbox-ai/update-previous`: `update --rollback` |
| AppImage | the app, or `./sandbox-ai-x86_64.AppImage cli update` | `sandbox-ai-x86_64.AppImage` or `sandbox-ai-aarch64.AppImage` (it replaces the file) | the same |
| `sandbox-ai.app` (macOS) | the app, or `/Applications/sandbox-ai.app/Contents/MacOS/sandbox-ai update` | `sandbox-ai-arm64.dmg` or `sandbox-ai-x86_64.dmg` (the app in it replaces `sandbox-ai.app`; one started from its disk image is copied into Applications first, asked once) | the same |
| pip, pipx | `sandbox-ai update` (the app too) | `sandbox_ai_app-X.Y.Z-py3-none-any.whl`, installed with the environment's own pip | `update --rollback` installs the release before again |
| another host | `sandbox-ai hosts update NAME` runs that host's own update | what its kind downloads | on the host |
| a git checkout (not installed) | `git pull` (`./sandbox-ai update --check` shows the newest release) | nothing | git |

- `sandbox-ai update --all` does everything in one go - the plan first, asked once (`--yes`: not asked; `--dry-run`: only the plan; `--json` for programs, with `--yes` or `--dry-run`):
  1. sandbox-ai itself, the newest signed release; the new version then does the rest (a git checkout or a system installation you cannot write is said and left).
  2. The catalogs read now, signatures checked; the MCP servers and toolchains installed here updated.
  3. Only the images in use: built here and named by a start that runs or is kept (agent, variant, team, browser, torbrowser, artex, cairn, ssh, vpn, tor) - never `build all`. Agents at the reviewed release and only when a rebuild is advised (`--newest`: Claude Code, Codex, OpenCode and team at the newest npm release); browsers always anew.
  4. `--hosts` (`--hosts mac,nas`, or alone for all): the same on those hosts, by their own update.
  5. The running sessions still on an older image are listed and asked about once (`--no-restart`: left; `--yes`: restarted unasked) - `resume NAME --restart`.
  - A step that fails is said first, the others still run; the end names what was updated, failed and left; exit status 1 when anything failed.
  - The app: Settings > Updates, Update everything… (the plan, one question, each step's progress, the restart question, a host picker).
- `sandbox-ai update --check` only looks; `--version X.Y.Z` takes that release; `--install` is what the app's Install now... runs (download, check, install; never while a sandbox or session runs, unless `--while-running`).
- A new package is started once (`--version`) before it takes the old one's place, so a file that does not run replaces nothing.
- A copy in a folder you cannot write says the command that can (`sudo -H /opt/sandbox-ai-x86_64.AppImage cli update`, `sudo -H .../venv/bin/sandbox-ai update`); an unpacked AppImage and a package for a machine none is built for say what to download.
- Packages and pip installations of 0.1.98 or older do not replace themselves: download the new file once (the app's notice and `sandbox-ai update` name it). A pip installation of 0.1.94 or older is the package `sandbox-ai`: `pip uninstall sandbox-ai`, then `pip install sandbox-ai-app`.

### install.sh

`install.sh` installs the newest release, or updates to it, and keeps the
launcher out of every workspace:

```bash
./install.sh                    # from a checkout: newest release of the configured source
./install.sh --from .           # this checkout itself
sandbox-ai-update               # later: update to the newest release (an installation from a release)
sandbox-ai-update --check       # installed and newest version, its signature and the trusted keys; no change
                                # (an installation's own sandbox-ai-update acts on that installation: a system
                                # one under its prefix, also when a user or root runs it)
sandbox-ai version --verbose    # where it is installed and which release keys it trusts
./install.sh --uninstall        # remove commands and installation (secrets, logins, kits, sessions and settings stay)
sandbox-ai uninstall            # the same from the installed command; --purge: also its data (see below)
```

| Mode | Files | Commands |
|---|---|---|
| User (default) | `~/.local/share/sandbox-ai/versions/X.Y.Z`, `current` link | links in `~/.local/bin`, and in `~/.bin` if it exists |
| System (`--system`, or run as root) | `/usr/local/lib/sandbox-ai` (`--prefix`) | `/usr/local/bin` |

- A user install puts the command directory on your `PATH`: `~/.bashrc` (and the `.zshrc` zsh reads - in `$ZDOTDIR` if set, and made when zsh is your login shell) gets one block between `# >>> sandbox-ai >>>` and `# <<< sandbox-ai <<<`, added only when the directory is not on `PATH` already.
- Installing again changes nothing; another `--bin-dir` replaces the block; `--uninstall` removes it. `--no-modify-rc` leaves the files alone and prints the line to add; so does a file that cannot be written (a read-only dotfiles link): it is named, with the line to add by hand. On macOS the block goes into `~/.zshrc` (made if missing) and, where they exist, `~/.bash_profile` and `~/.bashrc`. A new terminal (or `source ~/.bashrc`) finds the commands.
- **The known malicious packages:** a user install also builds the package guard's copy of them when there is none (`sandbox-ai packages update --if-missing`, as the user; a system install leaves it to each user).
  - It uses the signed copy if the release source publishes one, otherwise OSV's dumps: a download of some hundred MB with its progress shown, deleted after the build.
  - It also makes the update timer, which refreshes the copy once a day.
  - Offline, it says so in one line and goes on.
  - It is skipped with `--no-packages`, `SANDBOX_AI_NO_PACKAGES=1`, or `packages_sync` off.
  - `sandbox-ai install` lists it as `data:malicious-packages`, the first thing `--all` builds.
- **Everything at once:** `install.sh --full` installs the rest as well - the agents' images, the MCP servers of the signed catalog, the toolchains ([Install: all, nothing or a part](#install-all-nothing-or-a-part)).
  - `--full=images,toolchains` takes only those groups (`images`, `mcp`, `toolchains`, `data`).
  - It first shows what the rest downloads and takes on disk and the free room (`sandbox-ai install --plan`); on a terminal it then asks once (`--yes`: not), otherwise (`curl | bash`, a script) it does what it was told.
  - It runs as you, so not in a `--system` installation; a failure is one line, never a failure of the installation: `sandbox-ai install --all` does what is left.
  - It leaves out what needs a decision of yours: Tor Browser's image, MCP servers that need a secret, and anything under a license (CodeQL, the Android SDK) unless you say `--accept-license codeql`.

**Uninstall.** `sandbox-ai uninstall` removes the installation it runs from (your own; a system one as root, which a terminal offers to run with sudo) exactly as `install.sh --uninstall` does:

- It removes the installed versions, command links, `PATH` block, Tab completion, menu entry and the app's login entry.
- The schedules' timer (`sandbox-ai schedule enable`: systemd user timer or LaunchAgent) is turned off and its files removed first (only the files sandbox-ai wrote; the schedules themselves stay unless `--purge`). The update timer (`sandbox-ai update mode`) goes the same way, with a release `download` fetched (`update-pending`).
- It first shows a table of what goes, where and how much space; then asks (type `y`). `--dry-run` shows the table only; `--yes` answers for a script (without a terminal nothing is removed otherwise).

```bash
sandbox-ai uninstall --dry-run            # what would go, nothing removed
sandbox-ai uninstall --purge              # also sandbox-ai's data and its own Podman images
sandbox-ai uninstall --purge --secrets    # also the secrets and logins (cannot be recovered)
sandbox-ai uninstall --purge --mcp-data   # also the MCP servers' own folders (a memory server's graph): kept otherwise
```

- `--purge` also removes sandbox-ai's own data of your user: kept starts and their HOMEs, logs and state (`~/.local/state/sandbox-ai`), kits, plugins and other data (`~/.local/share/sandbox-ai`), settings (`~/.config/sandbox-ai`), caches, run directories, the web interface's files, and the Podman images, volumes, networks and stopped containers sandbox-ai built or labelled (never another program's).
- Secrets and logins stay unless you add `--secrets`: the keyring (macOS: Keychain) entries and file store, Git and registry logins, the agents' logins, VPN profiles and keys, the app's login browser.
- Running starts refuse the uninstall (they are listed) unless `--stop-running` stops them first; a terminal asks once to stop them.
- Never touched: your workspaces and mounted folders, anything outside sandbox-ai's folders (one that holds a mounted folder or is a link elsewhere is left and named), and other hosts (`sandbox-ai hosts` lists them; uninstall there).
- A pip or pipx installation and the packages (AppImage, macOS app, `.pyz`) are not removed by it: plain, it says how and removes nothing; with `--purge` it removes the data (an install.sh installation beside it stays) and names how the program itself goes (`/path/python -m pip uninstall sandbox-ai-app`, `pipx uninstall sandbox-ai-app`, `rm` of the AppImage's or `.pyz`'s path and the links to it); a terminal asks once and removes it. A git checkout or a loose folder: plain, it removes nothing; with `--purge` the data goes the same way, and the folder itself stays yours to delete.

- **Source:** `https://github.com/c0decave/sandbox-ai` unless `--source URL` or `SANDBOX_AI_SOURCE` names another Gitea, Forgejo or GitHub repository.
- The installer downloads `sandbox-ai-bundle-X.Y.Z.tar.gz`, `SHA256SUMS` and `SHA256SUMS.sig`, checks the signature, refuses a checksum mismatch, unpacks only regular files below one directory and switches the `current` link atomically; the previous version is kept for a rollback.
- **A private repository:** put a token into `SANDBOX_AI_TOKEN`; it goes only to the repository's own host, never over plain http except to localhost. On GitHub a token also lifts the API limit of 60 requests an hour per address (the installer says when it is reached).
- Existing files in the bin directories that do not belong to sandbox-ai are left alone (`--force` replaces them).

**Signed updates.** A release signs its `SHA256SUMS` with an SSH key (`ssh-keygen -Y sign`, `SHA256SUMS.sig`); `sandbox/release-signers` in the installed tree lists the keys it trusts.

- Once that file lists a key, an update is installed only with a good signature by one of them, checked with `ssh-keygen` (OpenSSH 8.1 or newer) before anything is unpacked. Refused: an unsigned release, a signature by another key or for another purpose, a changed `SHA256SUMS`.
- A release can change the keys (rotation) only when a key trusted now signed it.
- A first install trusts the keys that came with `install.sh` (trust on first use): compare the fingerprint `sandbox-ai version --verbose` shows with the one the project publishes (`SHA256:4Of0GsID4w0KNilg2VbymVRcyopNJbbq7K1P1qXg+Ug`).
- Releases older than the installed version are refused; an older "newest" release than one seen before is pointed out.

| Option | Does |
|---|---|
| `--allow-downgrade` | install a release older than the installed one |
| `--allow-unsigned` | install a release without a good signature, with a loud warning; it still cannot change the trusted keys |
| `--from BUNDLE.tar.gz --verify` | check a downloaded bundle against the `SHA256SUMS` and `SHA256SUMS.sig` next to it |

An administrator can demand signatures with `"require_signed_updates": true`
in `/etc/sandbox-ai/policy.json` ([policy](security.md#administrator-policy)):
`--allow-unsigned` and `--from DIR` are refused, `--from BUNDLE` is always
verified, and an installation that trusts no key cannot update. Keys,
rotation, revocation and the limits are in
[RELEASING.md](../../RELEASING.md#signed-releases).

**Update mode.** One setting, `sandbox-ai update mode` (kept as `update_mode` in `~/.config/sandbox-ai/defaults.json`; app: Settings > Updates; web interface: the Doctor page; another host: `sandbox-ai hosts update NAME --mode MODE`), decides what an installation does by itself about new releases:

| Mode | Does |
|---|---|
| `off` | nothing is checked unless asked (`sandbox-ai update --check`, the app's Check for updates) |
| `notify` (the default) | a check once a day; a newer release signed by a trusted key is announced: a desktop notification, the app's status line (with Update now... where the copy replaces itself), one notification in the app per version, one line on the command line (at most once a day, on standard error, never with `--json` or in a pipe) and the notify channels' event `update`. The app asks hourly whether the day's check is due. A newer release no trusted key signed is not offered, and the status line says why; a failed check says why on the System page and in Settings > Updates (offline, GitHub's rate limit) |
| `download` | also downloads it and checks it in full (`SHA256SUMS` and its signature by a trusted key; `install.sh --fetch`): `sandbox-ai update --apply` or the app's Install now installs it, nothing is switched before |
| `auto` | also installs it, in its window (`--at HH:MM[-HH:MM]`, default `03:00-05:00` local time) and only while no sandbox, session, MCP server or scheduled run of this installation runs or is due within the hour (a paused or kept one is fine); otherwise it waits for the next window and says so. Afterwards a notification names the old and the new version and the release notes |

```bash
sandbox-ai update mode                        # the mode, the last check and its result, the next check
sandbox-ai update mode auto --at 02:00-04:00  # install new signed releases at night
sandbox-ai update --apply                     # install what download fetched (checked again first)
sandbox-ai update --install                   # download the newest signed release now, check it, install it
sandbox-ai update --rollback                  # back to the version kept before (the last 2 are kept)
sandbox-ai update mode off                    # never look by itself (the timer stays for the daily refreshes, unless packages_sync and images_refresh are off)
sandbox-ai defaults set images_refresh off    # the images in use rebuilt only when you say
```

Never a downgrade, never unsigned, never past `require_signed_updates`: an update takes only the signed path (`install.sh --fetch`, then `install.sh --from BUNDLE --verify`), runs no code from a workspace, and the check talks only to the release source (`--source URL`, else `SANDBOX_AI_SOURCE`, else GitHub).

- `--apply` and `--rollback` refuse while something of this installation runs (they name it; `--while-running` goes ahead: what runs goes on with the version it started with). A version rolled back from is not taken again by `download` or `auto`.
- **The update timer:** `update mode` makes a timer beside the schedules' one, the same machinery: a systemd user timer or a LaunchAgent (`sandbox-ai-update`, every 15 minutes, as you; never root for your installation) that runs `sandbox-ai update --scheduled`. `sandbox-ai uninstall` removes it; `sandbox-ai doctor` reports it.
  - **The same timer run refreshes the package guard's copy of the known malicious packages once a day:** the setting `packages_sync`, `daily` (default) or `off`, applies whatever the update mode is.
  - **It also rebuilds the images in use once they are outdated:** the setting `images_refresh`, `daily` (default) or `off` (also in `sandbox-ai update mode`, the app's Settings > Updates, the web's Doctor page).
    - Only the agent images, variants and ARTEX's image that a kept or running start uses and that `sandbox-ai outdated` lists (build hash, extension, base); never `build all`, never `--newest`, at the reviewed release.
    - At most once a day per image, never while it is being built; each step in `~/.local/state/sandbox-ai/image-refresh.log`.
    - A failed build keeps the old image and is said once; `doctor`, `outdated`, the app and the web show it.
    - The replaced image keeps the name `IMAGE:previous` until the new one has started (`podman tag localhost/codex-sandbox:previous localhost/codex-sandbox:latest` puts it back); then it is removed once no container uses it - never one a container or pod uses.
    - Never with `SANDBOX_AI_NO_AUTO_BUILD=1` (a test copy, nothing built or removed); a start with `--image` or `--offline` begins no rebuild.
    - A running session keeps its image until it is restarted: `sandbox-ai list` says "runs on an older image" (`older_image` in `--json`), the app and the web have **Restart with it**.
  - `update mode off` stops the look for releases; the timer stays for these refreshes, unless `packages_sync` and `images_refresh` are off.
  - Without a timer (`notify` never set), the day's check and those refreshes run when sandbox-ai is used on a terminal or the app starts.
- `download` and `auto` are for a copy that replaces itself: an installation of your own made by `install.sh`, the `.pyz`, the AppImage, the macOS app, and a pip or pipx installation, each in a folder you may write (their timer runs the package's file itself).
- A git checkout and a copy you cannot write get `notify`, which names the command that updates them (`git pull` and `./install.sh --from .`, `sudo -H ... update`; from PyPI: `pipx upgrade sandbox-ai-app`). A system installation is root's to update (`sudo sandbox-ai update`) and gets `notify` for each user.
- Releases mark no pre-releases (every published release is stable): there is no channel to choose.

### What runs: MCP servers, toolchains, images (`sandbox-ai outdated`)

sandbox-ai's own update is one thing; what it runs has updates of its own. `sandbox-ai outdated` lists them in one
view, from what the catalogs pinned when they were last read (no network; `--refresh` reads them now, each signature
checked; `--json` for programs):

| Kind | Outdated when | Taken with |
|---|---|---|
| MCP server | its signed catalog pins a newer image (or rootfs) than your definition runs | `sandbox-ai mcp update NAME` |
| older instance | an instance still runs the image from before its update | `sandbox-ai mcp restart NAME` |
| toolchain | the catalog has a newer version of a line you installed (`jdk` 17.0.20 -> 17.0.21), or rebuilt yours (a recipe changed) | `sandbox-ai toolchain update NAME@LINE` |
| image | an agent image built from another Containerfile of sandbox-ai than this version's (its base, pinned tools or guards changed; the label `sandbox-ai.build-hash`), or whose extension or base changed since | `sandbox-ai build AGENT` |
| Burp extension | the jar your Burp loaded is of the image before the server's update | `sandbox-ai mcp burp extension` |

`sandbox-ai outdated --update` takes them all at once (asked first, `--yes` for scripts; `--restart` restarts the
updated servers' running instances and the sessions on an image built again), and builds each image listed again, one
after the other (minutes each; a session that runs keeps its image and is named, a terminal asks once to restart them;
`--no-images` leaves the images out). Then it reads the list again. On a terminal, plain `sandbox-ai outdated` asks at
the end whether to take them now, and first whether to read catalogs never read yet. `--only
mcp,toolchain,image` takes those kinds alone; `--hosts HOST[,HOST|all]` lists and updates other hosts too (each by
`hosts run`, asked once for all; a host too old for it is offered its update first). The app's Update all…
(Settings > Updates, a host chosen above it; the Hosts page's Update what runs there…, the Images page's Rebuild
outdated (N)…) and the web interface's (Doctor page; Hosts, Images) do the same, with each image's progress shown
(image 3 of 14) and what failed first. One update runs at a time: a second one follows the one that runs, then
takes what is left. The app and the web interface run it in the background (`--background`): closing its window or
terminal never ends it, the host's row says what it does, and opening it again shows it (`outdated --follow`; Cancel:
`outdated --stop`). Two
settings decide what happens by itself, `mcp_update_mode` and `toolchain_update_mode` in your defaults (`sandbox-ai defaults set mcp_update_mode
auto`; the app: Settings > Updates; the web interface: the Doctor page):

| Mode | Does |
|---|---|
| `off` | nothing is read or said unless asked |
| `notify` (the default) | a desktop notification once per new version, the app's status line, `sandbox-ai doctor` |
| `ask` | the same, and the question "update now?" - on a terminal (`outdated --check`) and in the app |
| `auto` | taken in the update window (`update_window`, default `03:00-05:00`) when nothing uses it: an MCP server once none of its instances runs (its last start ended), a toolchain beside the old version, which is removed once no sandbox mounts it. Never in the security modes high and paranoid, never unsigned, never a bad signature; an image only by the update timer (`images_refresh`) |

Only what the signed catalogs pin counts, as for `mcp update` and `toolchain add`: an entry whose signature does not
verify is never offered, one of an unsigned catalog only for what was added unsigned (`--unsigned`, by hand, never in
high and paranoid). The check runs by itself while the app runs (the catalogs read at most every 6 hours), with the
update timer of `sandbox-ai update mode`, or from your own cron or systemd timer: `sandbox-ai outdated --check` (reads
the catalogs when 6 hours passed, then each mode's notice, question or update). `sandbox-ai version --verbose` says
the last count (`outdated: N`), `sandbox-ai hosts list` shows it per host, `sandbox-ai hosts run HOST -- outdated`
lists a host's.

```bash
sandbox-ai outdated                          # what has an update (as the catalogs were read last)
sandbox-ai outdated --refresh                # the catalogs read now first
sandbox-ai outdated --update                 # take it all, the images listed built again (asked first)
sandbox-ai outdated --update --hosts all     # here and on every host of sandbox-ai hosts (asked once)
sandbox-ai outdated --update --only image    # the outdated images alone
sandbox-ai outdated --follow                 # the update that runs here now (another terminal's, the app's)
sandbox-ai update --all                      # sandbox-ai too, the images in use rebuilt, sessions restarted
sandbox-ai defaults set mcp_update_mode auto # MCP servers updated at night once none of their instances runs
0 */6 * * *  sandbox-ai outdated --check     # (crontab) the background check without the app
```

## The sandbox-ai command

`sandbox-ai` bundles every tool. The older single commands (`claude-sandbox`,
`codex-sandbox`, `opencode-sandbox`, `sandbox-session`, `sandbox-mcp`,
`sandbox-wizard`, `sandbox-build-image`), deprecated since 0.1.30, are
**removed**: use `sandbox-ai claude`, `sandbox-ai codex`, `sandbox-ai opencode`, `sandbox-ai session` (or
`list`, `attach`, `pause`, `resume`, `stop`, `delete`), `sandbox-ai mcp`,
`sandbox-ai wizard` and `sandbox-ai build`. An update with `install.sh`
removes their links from an earlier installation.

`sandbox-ai --help` lists every command in one short line, in groups as
`docker --help` does: the agents, the common commands, the management
commands (those with subcommands: `net`, `llm`, `mcp` ...) and the others.
`sandbox-ai COMMAND --help` shows a command's syntax; a management command's
help lists its subcommands the way `docker network --help` does, and
`sandbox-ai net allow --help` the options of one of them, the way
`docker run --help` does: `Usage:  sandbox-ai net allow [OPTIONS] [RUN]`, one
line of description, each option on one line with its value once
(`-A, --allow-host HOST`), the options of an agent start under topics
(Workspace and files, Network, VPN and Tor, Agent, Model server, MCP servers
and helpers, Hardware and limits ...), a few examples at the end and where the
other commands are. Every help page keeps to 100 columns.

**Tab completion** for bash, zsh and fish completes every command,
subcommand and option, the choices of options (`--mode`, `--telemetry`,
`--backend` …) and the names you have: starts (`attach`, `shell`, `stop`, `resume`),
running sandboxes (`net`, `devices`, `canaries`), MCP servers, LLM servers,
VPN profiles and kits; paths are left to the shell. `install.sh` sets it up
for all three (the scripts in `~/.local/share/bash-completion/completions/`,
`~/.local/share/zsh/site-functions/` and `~/.config/fish/completions/`, and the
lines bash and zsh need in the `~/.bashrc`/`~/.zshrc` block); a system
installation (`--system`) puts them under `PREFIX/share` (`bash-completion/completions`,
`zsh/site-functions`, `fish/vendor_completions.d`), where the shells look for every
user. `sandbox-ai update` writes them again (also when nothing newer came) and
puts a block removed by hand back. By hand: `sandbox-ai completion install` (with
a marked block in `~/.bashrc` and `~/.zshrc` that loads them; `--no-rc`: not),
or `sandbox-ai completion bash|zsh|fish` for the script itself. A program cannot
change a shell that already runs: the end of an install, an update and
`completion install` says the line for a terminal open now
(`source ~/.bashrc`, or the completion file); new terminals have it. The
candidates come from the commands' own parsers, so they match the installed
version; besides the names above they know bridges (`bridge show|revoke|resume`,
a side of `bridge add`: a start or `HOST:`), identities, Git logins, web users,
the keys of `defaults`, the modes of `net cut`, the runs of `workspace` and
`devices`, the agents and variants of `images`, the models `llm profiles` knows,
and `--color`/`--no-color`/`--debug` after every command. A test walks every parser of
every command and wants each argument and option value completed, or a reason
why nothing can be offered (a size, an address, a text of your own; secrets are
never listed, a Tab must not unlock the keyring).

| Command | Older form | Does |
|---|---|---|
| `sandbox-ai claude\|codex\|opencode\|opencode2\|hermes\|dsh\|qwen\|goose\|openhands\|nanobot\|letta\|pi\|omp\|vibe\|zcode [options] [-- args]` | | start an agent; with `--session NAME` of a session that runs already, on a terminal: attach to it |
| `sandbox-ai list [--stopped] [--mcp] [--all] [--flat] [--no-color] [--json]` | `sandbox-ai ps` | what runs, as `docker ps`: the starts that run, are paused or orphaned, each with its helpers below; `--stopped` adds stopped starts whose HOME is kept, `--mcp` the MCP server sandboxes, `--all` (`-a`) everything; `--flat` one row each; `--json` lists everything ([every start](sessions.md#every-start-names-detach-keep-resume)) |
| `sandbox-ai list --history NAME [--json]`, `sandbox-ai rename OLD [NEW]` | | what happened to a start (start, exit with status, pause, resume, stop, rebirth, rename); give a start another name, or without NEW a fresh codename (its run id stays) |
| `sandbox-ai list --json --watch [--since STAMP] [--timeout SECONDS]` | | a long poll: waits (at most 25 s) until the starts or their states differ from STAMP, then prints `{"stamp", "entries"}` (the entries are what `list --json` prints); the app asks another host this way: one SSH command per change instead of one every 10 s |
| `sandbox-ai help [COMMAND]` | | the commands with what each does; with COMMAND that command's help (the same as `sandbox-ai COMMAND --help`) |
| `sandbox-ai attach\|pause\|resume\|stop\|delete NAME` | `sandbox-ai session …` | any start by its name or run id: attach this terminal (detach with Ctrl-b d or by closing it; a session still starting is waited for), freeze and thaw, end, remove a stopped one with its HOME |
| `sandbox-ai shell NAME [-n] [-- COMMAND ...]` | | a shell of yours in a running start (one in tmux), or COMMAND run there with its exit status passed on ([a shell in a start](sessions.md#a-shell-in-a-running-start)) |
| `sandbox-ai stop --all [--yes] [--wait SECONDS]` | | every start of yours on this host that runs, is paused or orphaned (sessions, runs, tasks; not the MCP servers), one after another, asked first with the list; a summary at the end, exit status 1 when one did not stop |
| `sandbox-ai stop NAME [--keep\|--no-keep]`, `sandbox-ai keep NAME [--json] [--yes [--only ID]... [--all]]`, `sandbox-ai keep NAME --last-run`, `sandbox-ai resume NAME [--again\|--again-only ID\|--no-again]` | | before a start ends: what it got during its run that its project file lacks (hosts allowed, workspaces, devices, MCP servers, kits, toolchains, agents, limits), asked about or saved as `keep_at_stop` says; `keep` lists or saves it at any time ([saving what a run got](network.md#saving-what-a-run-got-when-it-ends)) |
| `sandbox-ai resume NAME [--restart] --workspace DIR` / `--mount SRC:DEST[:ro\|rw]` | | start a kept start (again) with another workspace or mount added (a mount without `:rw` is read-only); the paths get every check of a new start, the agent continues its conversation and the addition stays for later starts. `--restart` stops a running one first; `sandbox-ai workspace add` adds a workspace without a restart |
| `sandbox-ai resume NAME [--restart] [OPTIONS] [--drop-option OPTION[=VALUE]]` | | start a kept start (again) with other launcher options (`--gui`, `--cpus 4`, `--allow-host H` ...): one value replaces the saved one, a list option adds; `--drop-option` takes one out; checked as a new start, kept for later starts ([a rebirth's options](sessions.md#every-start-names-detach-keep-resume)) |
| `sandbox-ai resume NAME [--restart] --last-config` | | start it once with its project file as its last start read it: its file changed since (by its agent?) and is not trusted ([a running sandbox keeps its project file](sessions.md#project-configuration-and-wizard)) |
| `sandbox-ai resume NAME --review-home [--json]` | | what changed in a kept HOME's start files (shell, git, ssh, the agent's settings, hooks, plugins) since its last start; starts nothing ([every start](sessions.md#every-start-names-detach-keep-resume)) |
| `sandbox-ai resume NAME --restore-home [--path PATH] [--yes] [--json]` | | put back the text those files had at its last start, as recorded (small text files, never keys or tokens); asked file by file or `--yes`; starts nothing |
| `sandbox-ai gc [--older-than DAYS] [--logs-older-than DAYS] [--caches] [--images[=unnamed\|old\|prune]] [--no-compact] [--dry-run] [--json]` | | remove leftovers and compress the logs of ended runs; with DAYS also stopped kept starts unused for that long, with their HOME (without keep_days: 90 days, announced first); `--logs-older-than` log folders not written for that long; `--caches` the download caches in their HOMEs ([disk space](sessions.md#disk-space-what-sandbox-ai-keeps-and-gc)) |
| `sandbox-ai gc --usage [--no-color] [--json]` | | how big each part of what sandbox-ai keeps here is, the biggest items, and what gc would free |
| `sandbox-ai gc --usage --detail [NAME] [--json]` | | what in the kept HOMEs is big, by kind (download caches, toolchains, agent state, build output, the agent's work); NAME: one HOME in depth |
| `sandbox-ai gc --build-output \| --toolchains \| --transcripts DAYS [--home NAME] [--yes]` | | also remove that of the stopped kept HOMEs: build output and temp, toolchains, transcripts older than DAYS (never the newest); listed and asked first |
| `sandbox-ai gc --pack [--older-than DAYS] [--home NAME] [--yes]`, `gc --unpack NAME` | | pack stopped kept HOMEs into an archive each (verified before the HOME goes; unpacked again on resume) |
| `sandbox-ai gc --compact-transcripts DAYS [--home NAME] [--yes]` | | compress the agents' transcripts older than DAYS in place (never the newest; verified; safe while a start runs) |
| `sandbox-ai gc --check [--home NAME] [--dry-run] [--json]` | | the storage check: rules applied, a plan of what could be freed (command, safe while running), each start's growth |
| `sandbox-ai gc --only --caches \| --build-output \| --compact-transcripts DAYS ... [--home NAME]` | | that and nothing else (what the check's plan runs) |
| `sandbox-ai checkpoint RUN [--label TEXT] [--json]` | | a checkpoint of a start's workspaces now (one is taken when a start begins); [checkpoints](workspace.md#checkpoints-undo-what-an-agent-did) |
| `sandbox-ai checkpoint restore RUN\|ID [--path P] [--dry-run] [--yes] [--json]` | | put the workspaces back as they were when RUN's last start began (or as checkpoint ID holds them): what changes is shown and asked; a checkpoint of the state now is taken first |
| `sandbox-ai checkpoint list [RUN] [--project DIR] [--json]`, `checkpoint show ID [--files] [--json]`, `checkpoint diff ID [ID2] [--path P] [--json]`, `checkpoint delete ID... [--yes]` | | the checkpoints, one in detail, what changed since one, removing them |
| `sandbox-ai session …` | | the same for sessions, in the older form |
| `sandbox-ai session status NAME [--json]` | | what is there under a session's name right now: its agent, state, whether its supervisor runs, how far its terminal is (`ready`, `starting`, `missing`, `ended`), whether its relay answers and Podman lists its pod, whether its HOME holds a login - what a start of that name would meet |
| `sandbox-ai session options NAME [--drop-option OPTION[=VALUE]]... [--dry-run] [--json]` | | a session's saved options (long forms; what its project file sets is not among them); `--drop-option` takes some out for its later starts, as `resume NAME --drop-option` does, without starting it (a running one runs on with what it has); the app's Network allowances window removes an allowance "at the next start" this way |
| `sandbox-ai session copy\|move NAME HOST [--as NAME] [--map LOCAL=REMOTE] [--with-workspace] [--no-checkpoints] [--include-caches] [--include-secrets] [--grant-approvals] [--yes] [--check] [--replace] [--config-only] [--via-file] [--progress none\|text\|json]` | | a session with its state (HOME, the agent's conversation, memory, checkpoints, approvals) to another host, continued there (move: then stopped here); `--config-only`: only its configuration ([a session to another host](hosts.md#a-session-to-another-host)) |
| `sandbox-ai session import FILE\|- [--as NAME] [--map LOCAL=REMOTE] [--no-workspace] [--check] [--replace] [--grant-approvals] [--yes] [--json] [--progress MODE] [--expect-bytes N] [--expect-workspace-bytes N]`, `session duplicate NAME NEW [--with-workspace] [--map ...] [--no-checkpoints] [--include-caches] [--include-secrets] [--grant-approvals] [--yes] [--json]` | | an archive of `session export` (checked as untrusted input) as a session to resume; a second session here from a session's state; [a session as an archive](hosts.md#a-session-as-an-archive) |
| `sandbox-ai session new-from NAME [--name NEW] [--without-workspaces \| --workspace DIR ...] [--start] [--json] [--host HOST]`, `session preset NAME --as PRESET_ID [--title T] [--description D] [--category ID] [--without-workspaces] [--replace] [--json] [--host HOST]` | | a new sandbox with the settings of a session (its own HOME and conversation; not `duplicate`), with its code workspaces or without, printed as its start command line (`--start` starts it) ([a new sandbox or a preset from a session](hosts.md#a-new-sandbox-from-a-session)) |
| `sandbox-ai session memory NAME [--file F \| --all] [--from auto\|home\|store] [--raw] [--show-secret] [--hide-secrets] [--json] [--host HOST]` | | the agent's memory of a start: its memory file and auto memory - the live copy while it runs, else what went back to the project's memory store; [a session's memory and files](hosts.md#a-sessions-memory-and-files) |
| `sandbox-ai session files NAME [--file F [--full]] [--raw] [--show-secret] [--hide-secrets] [--json] [--host HOST]`, `session files NAME --search PATTERN [--text TEXT] [--case]`, `session export NAME OUT [--with-workspace] [--no-checkpoints] [--include-caches] [--include-secrets [--yes]] [--json] [--progress MODE] [--host HOST]` | | the agents' session files in its HOME, one shown as a conversation (logins and keys listed and marked, shown with `--show-secret`); the start with its state as one tar.gz with a manifest (logins and keys left out and named unless `--include-secrets`) |
| `sandbox-ai board export (--session NAME \| --board FILE\|NAME\|-) OUT [--images] [--host HOST]` | | a session (running or not) or a board as one self-sufficient file: never a secret's value; [a board or session as one file](hosts.md#a-board-or-session-as-one-file) |
| `sandbox-ai board import FILE [--check] [--as NAME] [--map OLD=NEW] [--value NAME=VALUE] [--rename KIND:OLD=NEW] [--replace KIND:NAME] [--images] [--pull] [--yes] [--host HOST]` | | such a file taken in: its plan first, then its parts written and the board kept (on a terminal its start is asked about then); `board list`, `board show NAME [--check]`, `board delete NAME` |
| `sandbox-ai schedule add NAME (--every SPEC \| --at TIME \| --cron SPEC) [--on-push REPO] [--prompt TEXT] ... -- AGENT [OPTIONS]` | | an agent started on a timetable or a trigger, with a report of each run; `schedule list\|show\|history\|report\|pause\|resume\|run-now\|remove`, `schedule enable\|disable` (the user-level timer); [scheduled runs](observe.md#scheduled-runs) |
| `sandbox-ai mcp list\|catalog\|add\|set\|show\|check\|update\|restart\|start\|stop\|attach\|detach\|copy\|export\|import …` | | MCP servers in sandboxes of their own: from the catalogs or yours, checked, updated, attached to a running start ([local MCP servers](mcp.md#local-mcp-servers)) |
| `sandbox-ai bridge add\|list\|show\|revoke\|resume …` | | let one running session reach another (message, ask, files, watch); [a bridge between two running sessions](mcp.md#a-bridge-between-two-running-sessions) |
| `sandbox-ai wizard [new\|edit\|trust\|forget\|models] …` | | project setup, editing and trust |
| `sandbox-ai login claude\|codex\|opencode\|hermes\|qwen\|pi [--host HOST]` | | log in inside a sandbox; the login is kept for all sandboxes of that agent ([login store](workspace.md#login-store-for-sandboxes)); `--host`: the login made on that host, from this terminal |
| `sandbox-ai login --status [--json] [--host HOST]`, `sandbox-ai login AGENT --logout` | | which login each agent's sandboxes get (`--json`: for each agent `where` - store or host -, `problem` - missing, expired or none -, the file); forget a stored login |
| `sandbox-ai login --status --sessions [--json] [--host HOST]`, `sandbox-ai login AGENT --from-session NAME [--yes] [--replace] [--dry-run] [--expect FINGERPRINT] [--json] [--host HOST]`, `sandbox-ai login give RUN [AGENT] [--from-session NAME] [--setup-token] [--yes] [--restart] [--dry-run] [--expect FINGERPRINT] [--json] [--host HOST]`, `sandbox-ai login claude --setup-token [--from-secret NAME \| --make] [--logout] [--host HOST]` | | which login each running or kept session uses (never a token, a fingerprint); a session's login imported as the central login, its account shown and asked first ([logins of sessions](workspace.md#logins-of-sessions-from-a-session-into-the-login-store-or-a-new-start)) |
| `sandbox-ai plugins claude\|codex\|opencode2\|all [--update] [--marketplaces-only]`, `sandbox-ai plugins --status`, `sandbox-ai plugins marketplaces [MARKETPLACE] [--agent A] [--json]`, `sandbox-ai plugins claude -- ARGS`, `sandbox-ai plugins claude\|codex\|opencode2 trust-hooks PLUGIN` | | install the plugins the kits declare for Claude, Codex or OpenCode 2 (one store) ([plugins](workspace.md#kits-project-memory-and-plugins)) |
| `sandbox-ai kits [list\|show\|new\|add-skill\|new-skill\|add-plugin\|enable-plugin\|disable-plugin\|add-marketplace\|remove-marketplace\|import-marketplace\|remove-skill\|remove-plugin\|add-hook\|remove-hook\|trust-hooks\|host-list\|host-show\|host-import\|delete] …` | | every kit and what it brings (`--json` for programs); create kits, copy or write skills, declare, enable and disable plugins and marketplaces, add and approve hooks ([kits](workspace.md#managing-kits-sandbox-ai-kits), [hooks in kits](workspace.md#hooks-in-kits)) |
| `sandbox-ai build [--pin V] [--extension-only] AGENT\|all\|VARIANT\|NAME@AGENT`, `sandbox-ai build --variant NAME`, `sandbox-ai build team [--with AGENT,...]\|cairn\|artex\|vpn\|tor\|browser\|torbrowser` | | build the images and their extensions ([extensions](#extensions-and-variants)), the team image for `--with` ([other agents in the same sandbox](mcp.md#other-agents-in-the-same-sandbox)), Cairn's, ARTEX's ([ARTEX](start.md#artex-an-ai-pentest-platform-beside-the-agent)), the VPN container ([VPN](network.md#vpn)), the Tor container ([Tor](network.md#tor)) or the sandbox's own browser |
| `sandbox-ai install [--list] [--plan] [--all] [--groups G] [--only N] [--skip N] [--accept-license N] [--progress json] [ITEM...] [--dry-run] [--json]` | | agent images, MCP servers, toolchains and what a preset needs: all, nothing or a part ([install](#install-all-nothing-or-a-part)) |
| `sandbox-ai doctor [--backend podman\|bwrap\|both] [--plain] [--no-color] [--json] [--fix]` | | a table by section (System, Engine, Agents, Project), coloured on a terminal (`--no-color` or `NO_COLOR` without; `--plain` one line per check). First sandbox-ai itself (version, where and how installed, its Python; in `--json` the first entry `"id": "sandbox-ai-version"`), then the host: user, Python, user namespaces, Podman (rootless), pasta, catatonit, subuid/subgid, images with agent versions, Bubblewrap tools, TIOCSTI, host logins (expiry only), kits, Claude plugins, project memory, Git identity, project trust, damaged settings files and kept sessions. Each problem comes with what fixes it: on a terminal the doctor asks and does it (a missing host package with your distribution's command under sudo, which asks for the password itself), then asks right away about what that made possible (Podman, then its machine on a Mac, then the images); without a terminal one block to copy; `--fix` (`-f`) builds the images that are not built, without asking (in `--json` such a check has a `"fix"`); exit 1 on a failure |
| `sandbox-ai logs [DIR\|--project P] [--json]` | | summarize blocked egress and file access of a log directory (every start keeps one) and suggest the option for each blocked target (`--allow-pypi`, `--allow-host`, `--allow-tcp`, `--allow-host-port` …) |
| `sandbox-ai logs NAME --supervisor\|--launcher\|--mcp-calls [--errors] [-f\|--follow] [-n\|--lines N] [--since BYTES] [--json]`, `sandbox-ai logs [DIR] --connections [--wire\|--parsed\|--as-sent\|--upstream\|--response\|--proxy] [--part P] [--grep TEXT] [--host H] [--method M] [--status S] [-n N]`, `sandbox-ai logs [DIR] --connections --as curl\|python\|ruby [--id ID]`, `sandbox-ai logs NAME --list [--json]` | | one of a start's own logs: its supervisor.log, this machine's launcher.log or its MCP tool calls as rows - the newest lines of the last 8 MiB, secrets masked, control characters escaped, followed as it grows; which logs a start has and why not ([a start's own logs](observe.md#a-starts-own-logs)) |
| `sandbox-ai activity [RUN\|--session NAME\|--project P\|--log-dir DIR] [-f] [--since T] [-k KIND] [--json]` | | what the agents did: prompts, replies, tool calls, commands, file changes, network, approvals, tokens ([agent activity](observe.md#agent-activity)) |
| `sandbox-ai net list\|show\|allow\|revoke\|untaint\|cut …` | | change what a running sandbox may reach ([network changes](network.md#changing-the-network-of-a-running-sandbox)), cut it at once ([the kill switch](network.md#the-kill-switch-cutting-a-running-sandboxs-network)); it ends with `sandbox-ai stop NAME` |
| `sandbox-ai toolchain catalog\|add\|list\|show\|remove\|update NAME[@VERSION]`, `toolchain attach\|detach [RUN] NAME` | | build toolchains (Go, Rust, a JDK ...) from the signed catalog, mounted read-only into a sandbox; older versions as `jdk@17`; the Android SDK (`android-sdk`) built on your machine from Google's downloads once you accepted their license ([toolchains](environment.md#toolchains-build-tools-mounted-in)) |
| `sandbox-ai cairn workers [AGENT...] [--json]` | | how far each harness is supported as Cairn's worker: its traffic light, one line each; for the AGENTs named the command line a task runs, the evidence, its limits ([Cairn](start.md#cairn-a-board-for-several-agents-experimental)) |
| `sandbox-ai agents list\|add\|remove START [AGENT] [--helper] [--dry-run]`, `agents swap START AGENT [--yes] [--dry-run]` | | more agents for a running start: in its sandbox (each in a terminal of its own: `attach START --agent AGENT`), or as helpers ([more agents while a session runs](mcp.md#more-agents-while-a-session-runs)) |
| `sandbox-ai artex console [RUN] [--json]` | | the console of a running ARTEX: its address, user and password, or that it is starting or why it is not forwarded; `--json`: RUN's object, without RUN a list ([ARTEX](start.md#artex-an-ai-pentest-platform-beside-the-agent)) |
| `sandbox-ai artex data list\|delete [VOLUME...] [--json] [--yes]` | | ARTEX's kept data (its findings): each volume with its size and session; remove one of a deleted session ([ARTEX](start.md#artex-an-ai-pentest-platform-beside-the-agent)) |
| `sandbox-ai artex data send\|receive SESSION` | | ARTEX's data of a session to standard output, or from standard input into a stopped session's own volume (what a copy, move or duplicate does) |
| `sandbox-ai models [--agent AGENT] [--json]` | | the cloud models of each agent and their effort levels ([cloud models](start.md#cloud-models-and-their-effort-sandbox-ai-models)) |
| `sandbox-ai devices list\|add\|remove [RUN] PATH\|usb:VID:PID`, `sandbox-ai limits [RUN] …` | | devices and limits of a running sandbox ([hardware](environment.md#hardware-devices-and-gpus), [limits](security.md#resource-limits)) |
| `sandbox-ai usage [RUN\|--all] [--json] [--follow]` | | what a running sandbox uses now: CPU, memory, processes, its top processes ([limits](security.md#resource-limits)) |
| `sandbox-ai top [--sort cpu\|mem\|io\|net\|pids] [--watch]` | | the system monitor: what every running sandbox uses now, by project, with warnings and what helps ([system monitor](security.md#system-monitor)) |
| `sandbox-ai stats usage [--since 7d] [--by project\|run\|agent]` | | what the runs used over a window: averages, peaks, totals, idle runs holding memory |
| `sandbox-ai browser start\|stop\|status NAME` | | the sandbox's own browser for a running start, now ([adding to a running sandbox](sessions.md#adding-to-a-running-sandbox)) |
| `sandbox-ai tor status\|new-identity\|log NAME [--circuits] [--json]` | | whether the Tor of a running start works: its bootstrap, circuits with their relays and countries, streams and warnings, read from tor itself ([Is Tor working right now?](network.md#tor-status)) |
| `sandbox-ai service add\|remove NAME ...` | | a service beside a running start, now ([adding to a running sandbox](sessions.md#adding-to-a-running-sandbox)) |
| `sandbox-ai workspace list\|add\|remove [RUN] DIR\|FILE [--ro] [--name NAME] [--force]` | | a host directory (or a single file) added to a running sandbox at `/workspaces/<name>` (or `/workspaces/NAME`), with the checks of a start, and taken back ([workspaces and mounts](workspace.md#workspaces-and-mounts)) |
| `sandbox-ai approvals list\|watch\|show\|allow\|deny\|ask-again\|blocked\|decided\|history\|remembered\|forget …` | | answer what running sandboxes ask, change an answer during the run, see what a run refused; what was allowed always ([approvals](approvals.md#approvals-and-browser-requests)) |
| `sandbox-ai mode [RUN] [MODE] [--restart] [--dry-run] [--yes] [--json]` | | the security mode of a running sandbox: shown, changed while it runs (stricter at once, laxer asked), or with a restart ([changing the mode](security.md#changing-the-mode-of-a-running-sandbox-sandbox-ai-mode)) |
| `sandbox-ai rules check\|show\|reload …` | | check ruleset files, show a start's rulesets with where each comes from, make a running start read its HTTP rules anew ([rulesets](approvals.md#rulesets)) |
| `sandbox-ai canaries list [RUN]`, `sandbox-ai canaries resume RUN` | | the decoy files of the runs and what happened to them; continue a sandbox a canary paused ([canary files](security.md#canary-files)) |
| `sandbox-ai dns-lists [catalog\|enable\|disable\|sync\|status\|check\|allow\|forget\|list\|mute\|hits] …` | | DNS blocklists you only tick: load them (`sync`), look a name up, your exceptions, what a run asked for that they refused ([DNS blocklists](network.md#dns-blocklists)) |
| `sandbox-ai packages [status\|update\|sync\|check\|allow\|forget\|list] …` | | the package guard: the offline copy of the known malicious packages (its age, `update`, `sync`), a local lookup, the packages you allow per project ([package guard](network.md#package-guard)) |
| `sandbox-ai supply-chain check [DIR] [--json] [--online] [--fail-on block\|warn\|never]` | | read a project's dependency files and report malicious versions, sources outside the registry, unpinned dependencies, install scripts and risky GitHub Actions ([supply chain check](network.md#supply-chain-check)) |
| `sandbox-ai secret-guard [status\|allow\|forget\|list] …` | | the secret guard: what the proxy looks for in outgoing requests, what you allow to go where per project ([secret guard](network.md#secret-guard)) |
| `sandbox-ai safeguards [RUN\|--all] [--follow] [--json]` | | what the safeguards refused or ended, why, and the fix ([safeguard warnings](approvals.md#safeguard-warnings)) |
| `sandbox-ai scan PATH... [--json]` | | hidden text and instructions to the model in files or folders, before an agent reads them; exit 1 with findings ([hidden text](approvals.md#hidden-text-in-what-agents-read)) |
| `sandbox-ai report [NAME ...\|--all] [-f\|--format md\|html\|pdf] [-o\|--output FILE]` | | one report of runs, running or stopped: statistics, network and why, the security report ([reports](observe.md#reports)) |
| `sandbox-ai secrets list\|set\|delete\|rename\|move\|send\|backend\|status\|password\|unlock\|lock\|give\|revoke` | | API keys and tokens in your system keyring, or in private files encrypted with a primary password; another name for one, carried through what names it; one kept on another host as well; give a running sandbox one as an API key ([secrets](security.md#secrets)) |
| `sandbox-ai ssh-keys add\|list\|show\|remove\|log\|attach\|sessions\|watch\|inject\|kill\|replay …` | | SSH keys the agent never sees: the key stays in your secrets and in a container of its own; by default an SSH proxy (the agent's plain ssh, everything recorded, watched and steered by you), or tools of an MCP server, or an agent socket ([SSH keys](ssh.md)) |
| `sandbox-ai git-logins add\|list\|edit\|remove\|check\|give\|revoke …` | | your Git servers' logins, added by the connection proxy, never inside a sandbox; change one in place; give a running sandbox one ([Git logins](network.md#git-logins-in-the-proxy-sandbox-ai-git-logins)) |
| `sandbox-ai publish-logins add\|list\|edit\|remove\|check\|kinds\|give …` | | your logins for npm, PyPI, crates.io, GitLab and GitHub, for `--publish` ([publishing](network.md#publishing-to-registries-and-forges-sandbox-ai-publish-logins---publish)) |
| `sandbox-ai notify add\|list\|remove\|test\|link\|events …` | | questions and alarms to your phone: ntfy, Telegram, WhatsApp, a webhook ([phone notifications](approvals.md#notifications-on-your-phone-sandbox-ai-notify)) |
| `sandbox-ai spend [--by …] [--since …]`, `sandbox-ai spend run\|raise\|prices\|limit …` | | what the runs' model requests cost, by run, project, agent, provider, model or day; budgets that stop a run ([spend limits](approvals.md#spend-limits-sandbox-ai-spend---budget)) |
| `sandbox-ai identities add\|set\|login\|logout\|publish\|unpublish\|list\|show\|check\|remove …` | | commit name and address, Git and publish logins under one name, for `--identity` ([identities](network.md#identities-sandbox-ai-identities---identity)) |
| `sandbox-ai presets list\|categories\|show\|check\|dirs …`, `sandbox-ai demo-device start\|serve\|status\|stop` | | ready setups for `--preset`; an emulated serial device to practise on ([presets](start.md#presets)) |
| `sandbox-ai team start\|list\|show\|post\|stop\|delete\|from-session\|add-member\|remove-member …` | | a team of agents, one sandbox each, with a task board ([a team of agents](mcp.md#a-team-of-agents)); a running start made a team's lead, members added and removed while it runs ([more agents while a session runs](mcp.md#more-agents-while-a-session-runs)) |
| `sandbox-ai hosts list\|add\|set\|remove\|test\|install\|update\|uninstall\|run …` | | other machines (or LXC containers) whose sandbox-ai this one manages and updates over SSH ([other hosts](hosts.md#other-hosts)) |
| `sandbox-ai web user\|vendor\|serve\|cert …`, `sandbox-ai defaults show\|set\|unset …` | | the web interface; your defaults for every start in `~/.config/sandbox-ai/defaults.json` ([web interface](interfaces.md#web-interface)) |
| `sandbox-ai completion bash\|zsh\|fish\|install` | | Tab completion (see above) |
| `sandbox-ai llm add\|providers\|set\|params\|list\|show\|remove\|models\|status\|loaded\|load\|unload\|check\|detect …` | | LLM servers, local or remote, for `--llm NAME[:MODEL[,MODEL...]]`, with sampling parameters and the loop guard per model ([LLM servers](llm.md#llm-servers-local-and-remote)) |
| `sandbox-ai llm traffic [RUN\|--session NAME] [--follow] [--full] [--request N] [--as-sent\|--upstream] [--json\|--summary\|--markdown]` | | what an agent and its model exchanged, request by request: what is new in each, the answer, the relay's changes ([the LLM traffic log](llm.md#llm-servers-local-and-remote)) |
| `sandbox-ai vpn add\|set\|list\|show\|remove\|check\|rotate …` | | VPN profiles for `--vpn` (WireGuard, OpenVPN, Mullvad, Tailscale, Tor); their keys stay in `sandbox-ai secrets` ([VPN](network.md#vpn)) |
| `sandbox-ai images [packages\|extend\|check\|recipe\|new\|remove\|history\|pull\|build-image\|list\|os\|search\|derive] [--json]` | | the agent images and variants with agent version, age, size and whether each is current with its extension ([extensions](#extensions-and-variants)) |
| `sandbox-ai update [--check] [--version X.Y.Z] [--allow-downgrade]` | `sandbox-ai-update` | update this installation, whatever kind it is (install.sh, `.pyz`, AppImage, macOS app, pip); signed releases only ([updates](#updates-for-every-kind-of-installation)) |
| `sandbox-ai update mode [off\|notify\|download\|auto] [--at HH:MM-HH:MM]`, `update --apply`, `update --rollback` | - | the update mode (a check once a day by default), installing what it downloaded, going back ([installation](#installation-and-updates)) |
| `sandbox-ai outdated [--refresh\|--check\|--update [--yes] [--restart]] [--no-images] [--only KINDS] [--hosts [HOSTS]] [--json]` | - | what runs and has an update: MCP servers, older instances, toolchains, images, the Burp jar; the modes `mcp_update_mode` and `toolchain_update_mode` ([what runs](#what-runs-mcp-servers-toolchains-images-sandbox-ai-outdated)) |
| `sandbox-ai uninstall [--dry-run] [--purge [--secrets] [--mcp-data]] [--stop-running] [--yes]` | | remove this installation; `--purge`: also its data ([uninstall](#installsh)) |
| `sandbox-ai privacy-check [PATH ...] [--all]` | | what the next push would publish that should stay private ([privacy check](observe.md#privacy-check-before-publishing)) |
| `sandbox-ai version [--verbose]` | `-V`, `--version` | version; `--verbose`: where it is installed and the fingerprints of the trusted release keys |

## Images: build and update

```bash
./sandbox-ai build all                 # EVERY image: the fifteen agents (Claude Code, Codex, OpenCode at their
                                       # newest releases; OpenCode 2, Hermes, DSH, Qwen Code, Goose, OpenHands,
                                       # nanobot, Letta Code, Pi, oh-my-pi, Mistral Vibe, ZCode at the reviewed ones), team, Cairn, ARTEX, browser, SSH, VPN,
                                       # Tor and each of your variants; one that fails stops none of the others
./sandbox-ai build claude              # one image, newest Claude Code
./sandbox-ai build --pin 1.0.42 claude # exactly this agent version
```

Each agent has its own `sandbox/Containerfile.<agent>` and image
`localhost/<agent>-sandbox:latest`; an image contains only its own CLI.
A start never pulls an image. One of sandbox-ai's own images that it needs and
Podman does not have (the agent's, its variant, team, Cairn, ARTEX, the browser) it
builds first, exactly as `sandbox-ai build ...` would, and says so - not in a
dry run, not for a remote Podman (`--podman-url`), not with
`SANDBOX_AI_NO_AUTO_BUILD=1`; a build that fails, or any other missing image,
is a problem the start names with its fix before anything is made (with
Podman's image store and user, since rootless Podman keeps one store per user:
`sandbox-ai build` as root builds into root's store, which it says).
An image that is outdated (what `sandbox-ai outdated` lists) does not hold a start up: it goes on with the present
image, says in one line that a newer one is being built, and builds it in the background (under the same lock as the
update timer's); the next restart takes it. Under `sudo`, `build`, `outdated --update` and `update --all` build in
your own store (as `SUDO_USER`), never root's; where that copy cannot run as you, nothing is built and it offers to run
it as you.

`./sandbox-ai build vpn`
builds `localhost/sandbox-ai-vpn:latest` from `sandbox/Containerfile.vpn`, the
container of [`--vpn`](network.md#vpn) with a WireGuard, Mullvad, OpenVPN or Tailscale
profile (Debian with WireGuard tools, OpenVPN and nftables, wireguard-go
v0.0.20231211 built from source, Tailscale's binaries from its official
image, pinned to v1.106.4: `--build-arg TAILSCALE_IMAGE=…:vX.Y.Z` for another). wireguard-go is only the fallback for a host without the `wireguard`
kernel module: when Go's module proxy cannot be reached, the image is built
without it and the build says so at the end (then load the module, or rebuild
with network; `--build-arg GOPROXY=URL` names another proxy,
`WIREGUARD_GO_VERSION=none` leaves it out). `./sandbox-ai build tor` builds
`localhost/sandbox-ai-tor:latest` from `sandbox/Containerfile.tor`, the
container of a [Tor](network.md#tor) profile (Debian's tor, obfs4proxy, the GeoIP files
and nftables). Tor is not a VPN: the two images share no software. `./sandbox-ai build browser` builds
`localhost/sandbox-ai-browser:latest` from `sandbox/Containerfile.browser`, the
sandbox's [own browser](environment.md#the-sandboxs-own-browser---browser) (Debian's chromium
and firefox-esr, Xvfb, x11vnc; its Debian base pinned by digest).
`./sandbox-ai build ssh` builds `localhost/sandbox-ai-ssh:latest` from
`sandbox/Containerfile.ssh`, the container of an [SSH key](ssh.md)
(Debian's OpenSSH client and Python with sandbox-ai's MCP server and SSH proxy for it - asyncssh and cryptography locked
by hash, liboqs built from its pinned release for `sntrup761x25519-sha512`; no key; its Debian base pinned by digest,
the image labelled with the hash of the files it was built from, so that a newer sandbox-ai says to build it again).
`./sandbox-ai build torbrowser` builds `localhost/sandbox-ai-torbrowser:latest`
from `sandbox/Containerfile.torbrowser`: [Tor Browser](environment.md#tor-browser---browser-torbrowser)
as the sandbox's browser, the Tor Project's own build at the version sandbox-ai pins,
installed only when its SHA-256 and its signature match (it needs
archive.torproject.org while it builds; `build all` leaves it out).

**Newest by default, pinned on request.** Every build asks the npm registry
for the newest release of each selected agent first (via `npm view`, or Python
when npm is absent) and passes it as `<AGENT>_VERSION`, so the cached
`npm install` layer is rebuilt whenever a new release exists; if any lookup
fails, nothing is built. To pin instead:

| Option | Pins |
|---|---|
| `--pin VERSION` (or `--build-arg CLAUDE_VERSION=…`) | the agent (one agent per build) |
| `--uv VERSION` | the uv image tag (default `latest`) |
| `--node IMAGE` | the Node.js base image, as a tag or `@sha256:` digest |

### Install: all, nothing or a part

`sandbox-ai install` lists and installs what starts need in one place: the agents' images (and team, Cairn, ARTEX,
browser, VPN, Tor), the MCP servers of the signed catalogs, the toolchains of the signed catalog, and what each preset
needs (its agent's image, its MCP servers, its toolchains). Each item runs the command that does it - `build`,
`mcp add`, `toolchain add` - with its own checks; nothing unsigned is offered.

```bash
sandbox-ai install --list                       # every item: installed or not, its size (~: an estimate)
sandbox-ai install --plan                       # what everything would download and take on disk, and the free room
sandbox-ai install --all                        # say that, then install everything signed that is not installed yet
sandbox-ai install --all --groups images,mcp    # only these groups (images, mcp, toolchains, data)
sandbox-ai install --all --skip team,openhands  # not these (by id or name); --only NAMES: only these
sandbox-ai install image:claude toolchain:go mcp:duckduckgo   # these, one after the other
sandbox-ai install preset:rust                  # what the preset needs (here: an agent image and Rust)
sandbox-ai install --all --dry-run              # the commands --all would run
sandbox-ai install --all --progress json        # events on standard error, for programs (the app uses it)
```

- **The size comes first.** `--plan` (and the start of `--all`) says what is downloaded and what it takes on disk, per group, and the free room where each goes: Podman's image store (images and MCP servers; on a Mac inside the `podman machine`) and the toolchain store. Places on one disk are counted together.
  - Toolchains: the catalog's sizes. MCP servers: the rootfs archive in the catalog, unpacked about three times that. Images: an estimate (built ones show their real size) - marked "about" and `~`.
  - Where it does not fit there is a warning, never a refusal: you decide.
- **Newest only.** Of the toolchains `--all` takes the newest of each name; `--all-versions` takes every line of the catalog.
- **What `--all` leaves out**, and lists with the reason: Tor Browser's image (`image:torbrowser`, build it when you use it), an MCP server without a signed image yet (`mcp:NAME` builds it from its reviewed source after `mcp add --build`'s own question), one that needs a secret of yours (set it, then name it), and anything under a license you did not accept.
  - A license (CodeQL, the Android SDK) is listed with its name and address and accepted by nobody but you: `--accept-license codeql,android-sdk` says that you accept it, and the command then gets its own flag.
- **Running.** What is installed is skipped; one that fails stops none of the others, and the end says what was installed, skipped and failed (and why). A second run does what is left. Ctrl-C or a signal (the app's Cancel) ends the step that runs with what it started and says what was not run.
- **On a host:** `sandbox-ai hosts run HOST -- install --all ...`. The app's menu *Install* is the same as a checklist - *Install everything…* ticks what `--all` takes - for this machine or a host: the sizes and the free room below the list, *Install…* in the background with a progress bar and *Cancel*, *In a terminal…* where a question must be asked. The web interface's Images page lists it and starts it in a terminal.

### Extensions and variants

The images stay small; add what a project needs as an **extension** instead
of editing the recipes. An extension belongs to an agent's own image or to a
named **variant** of it and holds Debian packages, global npm packages, Python
tools (installed with `uv tool`), files to copy in and, optionally, a raw
Containerfile fragment:

```bash
sandbox-ai images extend claude --add-apt build-essential --add-pip ruff==0.6.9
sandbox-ai images extend claude --add-file ./lint.sh:/usr/local/bin/lint:0755
sandbox-ai images extend claude --fragment my.fragment   # or - for standard input
sandbox-ai images check claude      # findings and the final Containerfile
sandbox-ai build claude             # base image, then the extension layer

sandbox-ai images new gpu --from claude    # a variant: localhost/claude-sandbox-gpu
sandbox-ai images extend gpu --add-apt mesa-vulkan-drivers
sandbox-ai build gpu                       # claude's base, then this variant
sandbox-ai claude --image-variant gpu      # or "-iv gpu" in a project file's options
```

| Command | Does |
|---|---|
| `images extend AGENT\|VARIANT` | `--add-os/--remove-os PKG` (the same as `--add-apt/--remove-apt`: the agent images and their variants are Debian 12), `--add-npm/--remove-npm PKG`, `--add-pip/--remove-pip PKG`, `--add-file SRC:TARGET[:MODE]`, `--remove-file TARGET`, `--fragment FILE\|-`, `--clear-fragment`; without changes (or with `--show`) it shows the extension; `--json` |
| `images check AGENT\|VARIANT [--fragment FILE\|-]` | validate (also an unsaved fragment) and print the final Containerfile; exit 1 on errors |
| `images recipe NAME --from AGENT [--as V]` | a variant with a ready extension: `media`, `gcc`, `dev`, `django`, `hyperframes`, `playwright`, `android`, `android-dev` (`images recipe --help` says what each holds) |
| `images packages AGENT\|VARIANT [--json]` | the Debian packages, global npm packages and tools an image holds |
| `images new NAME --from AGENT [--empty] [--base IMAGE]` | a variant of AGENT (NAME as Podman can tag it: lower-case letters and digits joined by `.`, `_`, `__` or dashes), started from the agent's extension unless `--empty`; `--base`: built on one of your images ([your own images](#your-own-images-services-beside-the-agent-bases-of-variants)) |
| `images remove AGENT\|VARIANT [--keep-image]` | drop an extension; a variant's image goes too |
| `images history [AGENT\|VARIANT] [--json]` | every change and build, with the extension's hash |
| `build [-e\|--extension-only] AGENT\|all\|VARIANT` | `--extension-only` rebuilds only the layers, on the base image there is |

**How it is built.** `sandbox-ai build AGENT` builds the base image as
before and tags it `localhost/AGENT-sandbox:base`. Without an extension that
is also `:latest`; with one, a layer `FROM localhost/AGENT-sandbox:base`
(`--pull=never`) becomes `:latest`, and the agent's variants are built on the
same base as `localhost/AGENT-sandbox-NAME:latest`. Each layer carries the
labels `sandbox-ai.extension-hash` (the generated Containerfile and the
files), `sandbox-ai.base-id` and, inherited, `sandbox-ai.agent-version`; the
build cache reuses unchanged layers. `sandbox-ai images` shows per image
whether it is **current**, **outdated** (the extension changed),
**base-changed** (the base was rebuilt since) or **invalid**. The
Containerfile always ends with `USER root` and `WORKDIR /work`, what the
launcher expects. `--image-variant NAME` checks that NAME is a variant of the
agent, applies to Podman only and excludes `--image`; an administrator's
`forbid: ["--image"]` refuses every image but the default one, variants
included. Each agent has variants of its own (kept in
`~/.config/sandbox-ai/images/variants/AGENT/NAME`): a recipe's variant such as
`media` can be made for claude and for dsh alike, each its own image; where a name
is a variant of several agents, `images` lists and its commands take it as
`NAME@AGENT` (`sandbox-ai build media@dsh`). Variants of before are
moved there the first time the variants are read.

**The validator** (`images check`, and every change and build): errors
refuse saving and building, warnings are shown.

| Rule | Severity | What |
|---|---|---|
| `from` | error | `FROM` - the base is always the agent's own image |
| `entrypoint` | error | `ENTRYPOINT`, `CMD` |
| `volume`, `onbuild` | error | `VOLUME` (a writable host volume past the read-only root), `ONBUILD` |
| `setuid`, `setcap` | error | `chmod u+s`/`4755`, `install -m 4755`, `COPY --chmod=4755`, a file mode with setuid/setgid; `setcap` |
| `protected` | error | writing, linking over or removing what the sandbox's setup runs as root: `python3`, `nft`, `firejail`, `setpriv`, `tmux`, `sh`, `bash` (also shadowed in `/usr/local/bin`), `/etc/ld.so.preload`, `/sandbox`, the CA bundle |
| `remove-protected` | error | `apt-get remove/purge` of firejail, nftables, python3, util-linux, tmux, bash, ca-certificates, ... |
| `add-url`, `add-git` | error | `ADD` from a URL without `--checksum=sha256:…`; `ADD` of a Git repository |
| `copy-from`, `copy-source` | error | `COPY --from`; a source that is not `files/NAME` of this extension |
| `loader` | error | `ENV`/`ARG` `LD_PRELOAD`, `LD_AUDIT`, `LD_LIBRARY_PATH` |
| `label` | error | labels `sandbox-ai.*` |
| `heredoc`, `control`, `syntax`, `unknown`, `size` | error | here-documents, control or bidi characters, unparsable lines, unknown instructions, over 64 KiB |
| `package`, `agent-package`, `file`, `mode` | error | invalid package names (no URLs, paths or git sources), the agent's own npm package, bad file entries, world-writable modes |
| `pipe-shell`, `ca-trust` | warning | `curl … \| sh`; new trusted CAs |
| `user`, `workdir`, `shell`, `env` | warning | `USER`, `WORKDIR`, `SHELL`; `ENV PATH`, `HOME`, proxy and CA variables the launcher sets |
| `masked`, `add-local`, `no-effect`, `unknown-flag` | warning | files into `/work`, `/root`, `/tmp` … (mounted over); `ADD` of a local file; `EXPOSE`, `HEALTHCHECK` …; unknown options |

### Ready services: a database with one word

```bash
sandbox-ai service list                          # the ready services: version, ports, the agent's variables, built here?
sandbox-ai claude --service postgres             # PostgreSQL beside the agent: DATABASE_URL, PGHOST ... in its environment
sandbox-ai claude --service postgres --service db2:postgres   # a second one: port 5433, DB2_DATABASE_URL ...
sandbox-ai claude --service postgres:env=POSTGRES_DB=app,keep=yes   # a default replaced, its data kept with the start
```

- **Kinds:** `postgres`, `mariadb`, `mysql`, `redis`, `valkey`, `mongodb`, `clickhouse`, `opensearch`, `rabbitmq`,
  `minio`: sandbox-ai's own Containerfiles (`sandbox/service-images/KIND`), each `FROM` an exact release pinned by
  its digest, UNCHECKED like every image; pulled from its registry, never redistributed (MinIO: built from its
  source, its community edition ships no image). Built on first use, asked first (app, web, terminal, a remote host).
- **Each runs** as its image's numeric user, read-only root, no capabilities, its data in memory; `keep=yes` keeps
  it with the start (a Podman volume, removed by `sandbox-ai delete`).
- **Small defaults** for one agent's data in memory: MySQL without the Performance Schema, MySQL/MariaDB/MongoDB
  with small redo logs and journals, PostgreSQL's WAL at most 64 MB, ClickHouse without its per-second system tables;
  `cmd=` of yours replaces the command line (`postgres:cmd=postgres -c max_wal_size=1GB`).
- **The agent gets** the kind's variables (`sandbox-ai service list` names them): `DATABASE_URL` and `PG*`,
  `MYSQL_*` (host `127.0.0.1`), `REDIS_URL`, `VALKEY_URL`, `MONGODB_URI`, `CLICKHOUSE_*`, `OPENSEARCH_URL`,
  `AMQP_URL`, `S3_*`; all of them also in `/sandbox/session/services.env` (`. /sandbox/session/services.env`;
  rewritten by `service add`). A variable you give with `--env` wins.
- **Password:** made for the run (the same in every process of it; a kept start keeps it for its data); yours with
  `secret=POSTGRES_PASSWORD=NAME` or `env=...`. Redis, Valkey and OpenSearch have none: only the sandbox reaches them.
- **A second one** (`NAME:KIND`, short for `NAME:image=KIND`) takes the next free ports and its variables prefixed
  with its name (`DB2_DATABASE_URL`); `mongodb` and `rabbitmq` run once per start (their ports are fixed).
- **App:** Ready services in the start form's `--service` "+", the Board's image list and Add a service…; web: the
  running start's card.

### Your own images: services beside the agent, bases of variants

Images from a registry (Docker Hub, quay.io, ghcr.io, any registry) or built
from a Containerfile of your own can be used in two ways: as a **service**
next to the agent (a database, a cache, a search engine, a test target), or
as the **base of a variant** (the agent runs on that image, with sandbox-ai's
own layers on top).

```bash
sandbox-ai images pull docker.io/library/postgres:16 --as postgres   # pulled once, now, pinned by digest
sandbox-ai images build-image tools --file ./Containerfile             # every FROM pulled once and pinned
sandbox-ai images list                                                 # each one marked UNCHECKED

sandbox-ai claude --service db:image=postgres,port=5432,env=POSTGRES_PASSWORD=dev,env=PGDATA=/var/lib/postgresql/data/pg,data=/var/lib/postgresql/data,user=999
sandbox-ai claude --service cache:image=redis,port=6379,user=999:1000,data=/data

sandbox-ai images pull python:3.12-bookworm --as py312
sandbox-ai images new py --from claude --base py312    # a variant on your image
sandbox-ai build py                                    # the agent's layers on it, then its extension
sandbox-ai claude --image-variant py
```

**While it runs.** `sandbox-ai service add NAME SPEC [--keep] [--json]` gives
a running start the same container a start with `--service SPEC` gives (the
same checks, image by its ID, user, ports, devices, secrets, limits, labels; in
its pod behind its VPN's kill switch; it goes with the run): its name is put
into the sandbox's `/etc/hosts` (`NAME:PORT` works as `localhost:PORT`), it is
in `sandbox-ai list`, the history, the activity and the report, and keep's
list offers `--service SPEC` for the project file (`--keep`: the start's options
at once). SPEC as the name alone takes the start's own `--service NAME:...`
(the Board may have added it after the run began). The agent was started
without it: `$SANDBOX_AI_SERVICES` does not name it, its intro does - tell it.
Refused as a start refuses it (Bubblewrap, Tor, an image not recorded), and a
port a program of the agent listens on already. `service remove NAME SERVICE`
ends one added while it runs. The app: Add… › Add a service… on the Sessions page (and a
terminal tab's menu), the Operator's Services; the web interface: the running
start's card.

**Pinned when added, never pulled at a start.** `images pull REFERENCE`
pulls once and records the image in `~/.config/sandbox-ai/user-images.json`
by its digest (`repository@sha256:…`) and its image ID, with the user it runs
as (a name resolved to its number from the image's own `/etc/passwd`), its
ports and its operating system - read without running anything of the image.
`images build-image NAME --file CONTAINERFILE [--context DIR]` pulls each
`FROM` and `COPY --from` image once, builds a copy of your Containerfile with
each of them replaced by its digest (`podman build --pull=never`), and
records the result (`localhost/sandbox-ai-image-NAME:latest`) by its ID; a
variable in an image reference or `RUN --mount=…,from=IMAGE` cannot be pinned
and is refused, as is another escape character (`# escape=`). Its `RUN`
steps get **no network** (`--network=none`): `--build-network` gives them
this host's own, outside the sandbox's firewall, VPN and Tor, with your own
address. A Containerfile or build context where a sandbox can write (a
workspace, a rw mount, a sandbox HOME) is refused - an agent could have
changed it, and its build runs on this host - unless `--trust-agent-written`
says you reviewed it (the record keeps both). `--replace` pins an image of
that name anew. `images build-image NAME --builtin TEMPLATE` builds one of sandbox-ai's own
Containerfiles (`sandbox/service-images/TEMPLATE`, its folder the context) the same way,
unchecked like yours (`showcase-web`, `android-emulator`, `adb`, `pcap`: the table
below); `images templates [--json]` lists them with the images
of yours built from each. The app's Board offers them in a service's image
list on the board's host ("sandbox-ai's own, built when needed"), and a start
from the app that uses one not built there builds it first, as
`images build-image TEMPLATE --builtin TEMPLATE`, after asking (the output in
the tab Preparing the start); a start on a terminal offers the same build
([What a start lacks](start.md#what-a-start-lacks-offered-not-only-refused)), without
one it names that command. An agent's image or a variant is no service image: it starts
the sandbox's own supervisor, whose firewall and proxy need capabilities a
service never gets. A damaged record in `user-images.json` (a hand edit, a
name that has become an agent's since) is left out and named on standard
error; the other images stay listed and usable. Every start runs
with `--pull=never` and checks that the recorded ID is in Podman's store. The
age of an image does not matter. **Nobody has reviewed these images**: each
is marked UNCHECKED when it is added, in `images list`, at every start that
uses it, in the dry run and on the board.

**Services** (`--service NAME[:KEY=VALUE,...]`, repeatable; also in a project
file's options and on the board):

| Key | Meaning |
|---|---|
| `image=IMAGE` | one of your images (default: NAME); a registry reference (`postgres:16`) is pulled once as your image of its name, asked first |
| `port=PORT` | a TCP port it listens on (repeatable); the agent reaches it at `localhost:PORT` |
| `ready=PORT\|none`, `ready-timeout=S` | the agent starts once PORT accepts connections (default: the first port, 60 s) |
| `env=KEY=VALUE`, `env=KEY` | a variable (visible on the board and in the project file: nothing secret), or your variable KEY passed on |
| `secret=KEY[=NAME]` | KEY from the secret NAME of `sandbox-ai secrets` (default KEY); the value is never shown or written |
| `data=PATH`, `keep=yes` | a writable folder (repeatable): a tmpfs that goes with the run; with `keep=yes` in a kept start a Podman volume kept with the start (removed by `sandbox-ai delete`) |
| `user=UID[:GID]` | the user it runs as (default: the image's, as a number) |
| `read-only=no` | a writable root file system (default: read-only) |
| `memory=`, `cpus=`, `pids=` | its limits (default `512m`, `1`, `256`) |
| `device=DEVICE` | a device of this host **for the service alone** - the agent's sandbox does not get it (repeatable): a path under `/dev` or `usb:VENDOR:PRODUCT[:SERIAL]`, checked as `--device` is |
| `cap=CAP[+CAP...]` | Linux capabilities **for the service alone** (`podman --cap-add` after `--cap-drop=ALL`; the agent's container never gets them), any of `man 7 capabilities` or `ALL`, with or without `CAP_`; none is refused for what it allows - the start, `service add`, the app and the web say once what each one allows (`NET_RAW`: every packet of the sandbox's network, and raw packets past its firewall); a name that is none is refused with the near ones; `sandbox-ai list --json` and the plan name them |
| `files=PATH` | a folder of the service whose files go to a folder of the run on this host (`LOGDIR/service-files/START/NAME-DATE-TIME`, kept after the run): `sandbox-ai service files START`, `service get START FILE [--to PATH\|-]` |
| `cmd=WORDS`, `entrypoint=WORDS` | the image's command (or entrypoint) replaced: words as a shell splits them (`cmd=redis-server --port 7000`), no shell runs them, no commas |
| `filter=BPF` | the `pcap` service's capture filter (`pcap:filter=tcp port 443`) |

Values contain no commas. A service is a container **in the sandbox's Podman
pod**: it shares the sandbox's network namespace, so whatever it sends meets
the same firewall, connection proxy, allow-list, approvals, kill switch
(`sandbox-ai net cut`) and VPN as the agent's own connections; its lookups go
to the sandbox's resolver and hosts file. It gets nothing on the network the
agent does not get, and the agent nothing of it but its ports (separate
processes, files and capabilities); what a network namespace holds besides
addresses is shared too: abstract Unix sockets (with `--gui`, the virtual
display's); and it shares the pod's IPC namespace with the agent's container
(System V IPC, POSIX message queues). It starts **after** the sandbox's
supervisor has set up the firewall and the proxy (the supervisor waits for it
and for its ready port before the agent runs), and only once it is proven to
be in the pod's user namespace (and, with `--vpn`, in the VPN's network
namespace with its kill switch): it is created and initialised first, nothing
of its image runs before; it is removed with the run;
its output is kept in the log directory (`service-NAME-RUN.log`); `sandbox-ai
logs START --service NAME [--follow] [--lines N] [--json]` shows it (while it
runs: `podman logs`, on the start's host). `sandbox-ai list` shows it with its
state - `starting`, `ready`, `exited` with its code (and its last lines in the
start's parts), `restarting`, `gone` -; `sandbox-ai service restart START NAME`
starts its container again and waits for its ready port. The app (a service's
row on the Sessions page, its part on the Board while it runs) and the web
(the start's parts) offer Logs…, Restart service and, with `files=`,
Captures… (open the folder, save as, Wireshark when it is installed; a host's
file is fetched first). It
runs with `--cap-drop=ALL` (only `cap=` adds any), `no-new-privileges`, a read-only root, the
image's own volumes as tmpfs, its own limits and always a numeric user that
is none of the IDs the firewall lets past its checks (the proxy's, the sound
server's, tor's) nor the session browser's (953, whose sockets the questions
name as the browser's); its ports cannot be the proxy's, DNS, Tor's or a forwarded
host port. Most images run as their own user without root's capabilities
(`user=` the image's user; the Postgres image needs `PGDATA` below the data
folder). Refused with Bubblewrap (no pod), with `--podman-url` (your images
are pinned in this machine's Podman), behind Tor (an unreviewed image beside
the agent, under Podman's system-call filter rather than Firejail's), for MCP
server and helper sandboxes, and in the security mode `paranoid`. macOS: the
same, in podman machine's VM.

**sandbox-ai's own services** (`sandbox-ai images templates`):
Containerfiles that come with sandbox-ai, built once on your machine
(`sandbox-ai images build-image NAME --builtin NAME`; a start that needs one
offers the build, the app after asking), UNCHECKED like your images. Each may
bring the keys its service starts with, so `--service NAME` is enough; what
you give yourself replaces them key by key.

| Service | What it is | It starts with |
|---|---|---|
| `android-emulator` | The Android emulator without a window (API 37, x86_64) with `/dev/kvm` **for itself alone**: the agent's sandbox gets no device. The agent starts once Android has booted and reaches it as `adb connect android-emulator:5555` (a service's name is the loopback in the sandbox, as `localhost` is; with `--allow-host-port 5037` beside it: `adb -P 5038 connect android-emulator:5555`, an adb server of the sandbox's own). Its own adb server stays at port 5039 with the emulator on it (`adb -P 5039 devices`; an MCP server linked to it: `--mcp-service`). Its AVD lives in `/avd`: gone with the run, or kept with a kept start (`keep=yes`). Its image is built from Google's emulator, one system image and platform-tools - the pins of `sandbox/recipes/android-dev/sdk.lock`, fetched from `dl.google.com` by the build, about 2.7 GB - under the Android Software Development Kit License Agreement, which you accept when it is built (asked on a terminal and in the app; `--accept-android-sdk-license` for a script; never asked in the modes `high` and `paranoid`). x86_64 hosts with KVM only: Google publishes no Linux arm64 emulator in its SDK repository, and `podman machine` (macOS) has no `/dev/kvm` - there use a device, or the emulator of the host itself through its adb server (`--allow-host-port 5037`) | `port=5555,port=5554,port=5550,port=5039,ready=5550,ready-timeout=600,data=/avd,memory=6g,cpus=2,pids=1024,device=/dev/kvm` |
| `adb` | An adb server for the USB device you give it: `--service adb:device=usb:VENDOR:PRODUCT` (`sandbox-ai devices scan` shows them). The agent gets `adb devices` at `localhost:5037`, never the USB device. Debian's own adb: nothing of Google's SDK, no license to accept. Its key (the one the phone asks you to allow) is new at every start unless the start is kept (`keep=yes`). Not together with `--allow-host-port 5037`; beside the host's adb server give it another port: `--service adb:port=5038,env=ADB_PORT=5038,device=...`, then `adb -P 5038 devices` | `port=5037,data=/adb,memory=256m,pids=128` |
| `pcap` | tcpdump 4.99.3 (Debian 12.12) beside the agent: every packet of the sandbox's network (`-i any`, no promiscuous mode) in rotating pcap files of the run's folder - `sandbox-ai service files START`, the app's Captures… (Wireshark), the web's download. Runs as its own user (10001) with `NET_RAW` alone, which also lets it send raw packets past the firewall. Size: the setting `pcap_limit` (MiB in all, default 100, in at most 10 files; `sandbox-ai defaults set pcap_limit 500`); `filter=` its BPF filter; a restart begins new files. The files hold what crossed the wire: TLS stays encrypted (what the connection proxy opened is in its connection log, not here) | `cap=NET_RAW,files=/pcap,memory=256m,pids=64` |
| `bench` | A workbench: Debian 13 (trixie, slim) with root in its own container, where the agent installs anything its sandbox lacks - `apt-get install -y`, `pip install`, `npm install -g`, `cargo`. The agent reaches it with `ssh bench` (also `scp`, `sftp`, `rsync` to `bench:`): sandbox-ai makes a key pair and a host key for each start, puts the private key, a `Host bench` entry and the pinned host key into the agent's `~/.ssh` (written again at every start; the rest of the files stays yours) and the public key into the service - no password, no agent forwarding, no port forwarding (dropbear, at `127.0.0.1:2222`). `/work` there is the agent's workspace, mounted as the agent has it (read-only stays read-only, `--hide` hides there too). Its network is exactly the agent's: firewall, proxy (the run's CA is trusted there), approvals, kill switch, VPN; a question about a package mirror (Debian, PyPI, npm, crates.io) offers **Allow the package mirrors for this run** - every mirror in one step (`sandbox-ai approvals allow ID --mirrors`, the app, the web). What is installed stays with a kept start (volumes over `/etc`, `/usr`, `/var`, `/opt`, `/root`, `/home`, `/srv`; `sandbox-ai delete START` removes them); otherwise it goes with the run. Root of its own user namespace only, with `CHOWN`, `DAC_OVERRIDE`, `FOWNER`, `FSETID` and no `SETUID`/`SETGID` (those would let it become the proxy's user, past the firewall): apt runs as root, a package script that switches users fails (add `cap=SETUID+SETGID` yourself if you accept that) | `port=2222,keep=yes,read-only=no,memory=2g,cpus=2,pids=1024,cap=CHOWN+DAC_OVERRIDE+FOWNER+FSETID,data=/var,data=/opt,data=/root,data=/home,data=/srv` |
| `showcase-web` | nginx 1.28.0 for the showcase presets | - |

**A variant on a base image of yours** (`images new NAME --from AGENT --base
IMAGE`, `images extend VARIANT --base IMAGE|--no-base`): `sandbox-ai build
VARIANT` first prepares your image (root, `/etc/ld.so.preload` refused, what
the sandbox's setup runs as root - Python, bash, util-linux, libc -
reinstalled from Debian's archive, Node.js 18 or newer added if missing),
builds the agent's Containerfile on it (`localhost/AGENT-sandbox-VARIANT:base`,
nothing pulled but uv's image) and then the variant's extension. The agent's
layers are made for **Debian 12 (bookworm)**, as the stock image: other
systems are refused when the base is chosen (most images have a `-bookworm`
tag), and so are images whose configuration sets loader variables. **Trust**:
the sandbox's own supervisor - its firewall, connection proxy and approvals -
runs from that image's programs, so an image built to defeat them could; use
only images you trust as much as the stock one. The VPN's kill switch (its own
container) and Podman's isolation hold regardless. The security modes `high`
and `paranoid` refuse such a variant; every start with it says UNCHECKED.
