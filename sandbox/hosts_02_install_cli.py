"""hosts.py, part 2 (run in its namespace, see HOSTS_PARTS): installing and removing sandbox-ai on a host, and the CLI."""

# --- installing sandbox-ai on a host (hosts install) ------------------------------------------------------------
#
# The host needs sshd, bash, tar, gzip and python3; sandbox-ai itself not. This machine's own sandbox-ai is copied
# there (SOURCE "here": the tree this command runs from, so the host gets exactly this version and needs no access
# to the release server), or only its install.sh with the release keys (SOURCE "download": the host fetches the
# signed release itself). Both are unpacked into a private temporary folder there and installed with install.sh:
# for the SSH user (MODE "user": ~/.local/share/sandbox-ai), or for every user (MODE "system": PREFIX/lib/sandbox-ai,
# root's: as root over SSH, or with sudo: `sudo -n`, which never asks; when sudo wants a password, a terminal asks).

INSTALL_TIMEOUT = 900
SKIPPED = {".git", "__pycache__", ".pytest_cache", ".mypy_cache", ".venv", "node_modules", "build", "dist"}
SKIPPED_FILES = {"uv.lock", "pytest.txt", "tests.txt"}
# A ready-made package's own files at the top of its tree (the .pyz's, the AppImage's, the macOS app's): PACKAGING
# says "this copy is the package" - sent along, the host's install.sh installation took itself for an AppImage (its
# update and uninstall refused it, hosts update --from-here too) - and the .pyz's extract record (dead-end round R13).
PACKAGE_FILES = {"PACKAGING", ".sandbox-ai-extract.json"}


def tree_root():
    """The sandbox-ai tree this command runs from (the folder holding install.sh and sandbox/)."""
    return Path(__file__).resolve().parent.parent


# Never sent to a host, whatever lists them: logins, keys and tokens a checkout may hold beside its files.
CREDENTIAL_FILES = re.compile(r"(?:^|/)(?:\.credentials\.json|credentials(?:\.\w+)?|auth\.json|\.netrc|\.git-credentials|"
                              r"\.env(?:\.[\w.-]+)?|\.pypirc|\.npmrc|id_(?:rsa|dsa|ecdsa|ed25519)(?:_sk)?(?:\.pub)?|"
                              r"[^/]*\.(?:pem|key|p12|pfx|kdbx|age|gpg|asc)|"
                              r"[^/]*(?:secret|token|password)s?(?:\.(?:json|txt|env|ya?ml|toml|ini))?)$",
                              re.IGNORECASE)
NEVER_SENT = (".claude/", ".git/", ".sandbox-ai/")


def git_files(folder, runner=subprocess.run):
    """The files of the git checkout FOLDER as install.sh's cmd_copy takes them (tracked and new ones that are not
    ignored: git ls-files --cached --others --exclude-standard; deleted ones are gone), relative; None when FOLDER is
    no checkout (or git is missing)."""
    try:
        done = runner(["git", "-C", str(folder), "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                      capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return None
    if done.returncode != 0:
        return None
    return [name for name in done.stdout.split("\0") if name]


def bundle_files(root, runner=subprocess.run):
    """[relative path] of the files of the sandbox-ai tree ROOT a host gets (hosts install --from here). A git
    checkout: what install.sh's cmd_copy copies (git_files; the app in projects/sandbox-ai-app, a repository of its
    own, likewise; the MCP catalog with its signatures), never .claude/ or .git/; else the tree as it is installed,
    without caches, VCS data and build output (SKIPPED). Never a file that looks like a login, key or token
    (CREDENTIAL_FILES), nor a link or anything else that is no regular file."""
    root = Path(root)
    names = git_files(root, runner) if (root / ".git").exists() else None
    if names is None:
        names = []
        for folder, dirs, files in os.walk(root):
            dirs[:] = sorted(d for d in dirs if d not in SKIPPED and d != ".claude" and not d.endswith(".egg-info"))
            names += [os.path.relpath(os.path.join(folder, f), root) for f in files]
    app = Path("projects") / "sandbox-ai-app"
    if (root / app / ".git").exists():
        listed = git_files(root / app, runner)
        if listed is not None:
            names = [n for n in names if not n.startswith(f"{app}/")] + [f"{app}/{n}" for n in listed]
    catalog = Path("projects") / "sandbox-ai-mcp"
    names += [str(catalog / n) for n in ("catalog.json", "catalog.json.sig", "rootfs.json", "rootfs.json.sig")]
    kept = set()
    for name in names:
        parts = Path(name).parts
        if not parts or ".." in parts or name.startswith(NEVER_SENT) or any(f"/{d}" in f"/{name}" for d in NEVER_SENT):
            continue
        if any(part in SKIPPED for part in parts) or parts[-1] in SKIPPED_FILES or parts[-1].endswith(".pyc"):
            continue
        if len(parts) == 1 and name in PACKAGE_FILES:
            continue
        if CREDENTIAL_FILES.search(name):
            continue
        path = root / name
        if path.is_symlink() or not path.is_file():
            continue  # deleted, a link (cmd_copy skips those too) or no regular file
        kept.add(name)
    return sorted(kept)


def sendable(root):
    """Whether ROOT is a sandbox-ai tree install.sh installs from (a checkout, an installation, a package's tree):
    a pip installation has neither install.sh nor sandbox/ beside its package."""
    root = Path(root)
    return (root / "install.sh").is_file() and (root / "sandbox" / "agent_sandbox.py").is_file()


def release_copy(source, version=None):
    """(the private folder, the tree, the note) of the signed release this machine sends a host when its own copy
    is no tree to send (a pip installation: sendable): SOURCE "here" this machine's version, "download" VERSION or
    the newest (only its install.sh and release keys go there). Downloaded and checked here in full
    (package_update.verified_tree: SHA256SUMS signed by a trusted key); the caller removes the folder. Before, both
    refused with "no sandbox-ai tree with install.sh" - the pip copy had no way to install a host (dead-end R13)."""
    updates = sibling("updates")
    wanted = module_version() if source == "here" else version
    base = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
    base.mkdir(parents=True, exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix="sandbox-ai-release-", dir=base))
    try:
        found = sibling("package_update").verified_tree(updates.release_source(updates.settings()["source"]),
                                                        wanted, folder)
    except Exception as exc:  # noqa: BLE001 - its own words (UpdateError, OSError): the install says them
        shutil.rmtree(folder, ignore_errors=True)
        raise ValueError(f"this machine's copy is a pip installation, which install.sh cannot install from; the "
                         f"signed release {wanted or '(the newest)'} it would send instead: {printable(exc)}") from None
    return folder, found["tree"], (f"this machine's copy is a pip installation: its signed release {found['version']} "
                                   f"was sent instead (checked here: {found['signature']})")


def install_bundle(source="here", root=None, runner=subprocess.run):
    """The gzipped tar sent to the host: the tree's files (SOURCE "here": bundle_files, so that a checkout sends
    what install.sh would install from it and never untracked logins, logs or settings), or only install.sh and the
    release keys (SOURCE "download")."""
    import io
    import tarfile
    root = Path(root or tree_root())
    if not (root / "install.sh").is_file() or not (root / "sandbox" / "agent_sandbox.py").is_file():
        raise ValueError(f"{printable(str(root))} is no sandbox-ai tree with install.sh: install from a release "
                         "on that host instead (--download)")

    def keep(info):
        if not (info.isfile() or info.isdir()):
            return None
        info.uid = info.gid = 0
        info.uname = info.gname = ""
        return info
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as archive:
        if source == "here":
            for name in bundle_files(root, runner):
                archive.add(root / name, arcname=name, filter=keep, recursive=False)
        else:
            archive.add(root / "install.sh", arcname="install.sh", filter=keep)
            if (root / "sandbox" / "release-signers").is_file():
                archive.add(root / "sandbox" / "release-signers", arcname="sandbox/release-signers", filter=keep)
    return buffer.getvalue()


PROBE = ('printf "uid=%s\\n" "$(id -u)"; for tool in bash tar gzip python3; do command -v "$tool" >/dev/null 2>&1 '
         '|| printf "missing=%s\\n" "$tool"; done; if [ "$(id -u)" != 0 ]; then if ! command -v sudo >/dev/null 2>&1; '
         'then echo sudo=none; elif sudo -n true 2>/dev/null; then echo sudo=ok; else echo sudo=password; fi; fi; '
         'v=$({ [ -x "$HOME/.local/bin/sandbox-ai" ] && "$HOME/.local/bin/sandbox-ai" --version; } 2>/dev/null || '
         '{ command -v sandbox-ai >/dev/null 2>&1 && sandbox-ai --version; } 2>/dev/null); printf "installed=%s\\n" "$v"')


def prefix_paths(prefix):
    """The folders a system installation under PREFIX depends on, from / down: every one above PREFIX, PREFIX, its
    bin, lib and lib/sandbox-ai. Whoever may change one of them may change what is installed for every user."""
    parts = [part for part in prefix.split("/") if part]
    above = ["/"] + ["/" + "/".join(parts[:index]) for index in range(1, len(parts))]
    own = "/" + "/".join(parts) if parts else "/"
    return [(path, "above") for path in above if path != own] + [
        (own, ""), (own.rstrip("/") + "/bin", "/bin"), (own.rstrip("/") + "/lib", "/lib"),
        (own.rstrip("/") + "/lib/sandbox-ai", "/lib/sandbox-ai")]


def prefix_problem(prefix, facts):
    """Why the folders of a system installation under PREFIX are no safe place (FACTS: what probe_script reported,
    with "uid", the SSH user's), or None: each must belong to root or the SSH user, and none may be writable by a
    group or by others (a folder above PREFIX may be, with the sticky bit, as /tmp: nobody can replace another's
    entry there)."""
    for index, (path, what) in enumerate(prefix_paths(prefix)):
        value = facts.get(f"folder{index}")
        if value is None:
            continue
        perms, _, owner = value.strip().partition(" ")
        if owner not in ("0", facts.get("uid")):
            return f"{path} belongs to the user {owner}, neither root nor the SSH user"
        sticky = perms[9:10] in ("t", "T")
        if len(perms) >= 10 and (perms[5] == "w" or perms[8] == "w") and not (what == "above" and sticky):
            return f"{path} ({perms}) may be changed by {'others' if perms[8] == 'w' else 'its group'}"
    return None


def probe_script(mode=None, prefix=None):
    """PROBE for an installation in MODE (system: under PREFIX, default /usr/local; None: not decided yet, system
    when the SSH user is root): the mode and owner of every folder prefix_paths names are reported (folderN=PERMS
    UID, by ls -ndL; nothing for one that does not exist), and for system the version is asked of
    PREFIX/bin/sandbox-ai first (the copy that installation replaces, not another one on PATH)."""
    if mode == "user":
        return PROBE
    if prefix is not None and (not re.fullmatch(r"/[A-Za-z0-9._/-]{0,200}", prefix) or ".." in prefix):
        raise ValueError("--prefix is an absolute path of letters, digits, . _ - and /")
    base = shlex.quote(prefix or "/usr/local")
    owners = "; ".join(f'if [ -e {shlex.quote(path)} ]; then printf "folder{index}=%s\\n" "$(ls -ndL '
                       f"{shlex.quote(path)} | awk '{{print $1, $3}}')\"; fi"
                       for index, (path, _) in enumerate(prefix_paths(prefix or "/usr/local")))
    first = (f'w=$({base}/bin/sandbox-ai --version 2>/dev/null); if [ -n "$w" ]; then printf "installed=%s\\n" '
             '"$w"; fi')
    return f"{owners}; {first + '; ' if mode == 'system' else ''}{PROBE}"


def remote_shell(entry, script, input=None, timeout=60, runner=subprocess.run, tty=False, control=None):
    """(status, stdout bytes, stderr text) of SCRIPT run by /bin/sh on host ENTRY (neutral_command: whatever the
    user's login shell is, fish or csh too; no sandbox-ai needed); INPUT: bytes on its standard input. CONTROL: the
    socket of the host's shared connection, ensured by the caller (ensure_master; never with TTY): the script goes
    through it - as run() does, a master that failed as ssh or gave no answer is asked to stop taking sessions, and a
    session it refused (nothing reached the host) runs once more on a connection of its own."""
    if control is None or tty:
        return one_remote_shell(entry, script, input, timeout, runner, tty)
    status, out, err = one_remote_shell(entry, script, input, timeout, runner, control=control)
    if status == 255 or status == 124 and not out:
        stop_master(entry, control, how="stop")
        if status == 255 and mux_refused(out, err):
            status, out, err = one_remote_shell(entry, script, input, timeout, runner)
    return status, out, err


def one_remote_shell(entry, script, input=None, timeout=60, runner=subprocess.run, tty=False, control=None):
    """remote_shell's one try: through the shared connection at CONTROL, else on a connection of its own."""
    command = [*ssh_base(entry, tty, control=control), neutral_command(script)]
    name, begun = entry.get("ssh") if isinstance(entry, dict) else "?", time.monotonic()
    what = f"a shell script ({len(script)} characters)"
    if tty:
        status = runner(command).returncode
        ran(name, what, begun, status, "")
        return status, b"", ""
    try:
        done = runner(command, input=input if input is not None else b"", capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        ran(name, what, begun, 124, f"no answer within {timeout} s")
        return 124, b"", f"no answer within {timeout} s"
    except OSError as exc:
        ran(name, what, begun, 127, f"{command[0]}: {exc.strerror}")
        return 127, b"", f"{command[0]}: {exc.strerror}"
    err = done.stderr.decode("utf-8", "replace") if isinstance(done.stderr, bytes) else (done.stderr or "")
    out = done.stdout if isinstance(done.stdout, bytes) else (done.stdout or "").encode()
    ran(name, what, begun, done.returncode, err)
    return done.returncode, out, err


def install_args(mode, prefix=None, source="here", version=None, folder="$d"):
    """install.sh's arguments on the host (FOLDER: where the bundle lies there, a shell word)."""
    if mode not in ("user", "system"):
        raise ValueError("the mode is user or system")
    if prefix is not None and not re.fullmatch(r"/[A-Za-z0-9._/-]{0,200}", prefix) or prefix and ".." in prefix:
        raise ValueError("--prefix is an absolute path of letters, digits, . _ - and /")
    if version is not None and not VERSION.fullmatch(version):
        raise ValueError("--version expects X.Y.Z")
    # No PySide6 download on a host: the app runs where you are (it reaches the hosts over SSH).
    words = (["--user"] if mode == "user" else ["--system", "--prefix", prefix or "/usr/local"]) + ["--no-app-deps"]
    words += ["--version", version] if version else []
    quoted = " ".join(shlex.quote(word) for word in words)
    return (f'--from "{folder}" ' if source == "here" else "") + quoted


def installer_script(folder, args, sudo=None):
    """The script that runs install.sh from FOLDER on the host and removes the folder afterwards."""
    prefix = SUDO[sudo] if sudo else ""
    return (f"d={shlex.quote(folder)}; case $d in /*/sandbox-ai-install.*) ;; *) exit 2 ;; esac; "
            f"trap 'rm -rf -- \"$d\"' EXIT; {prefix}bash \"$d/install.sh\" {args}")


def cleanup_script(folder, sudo=False):
    """The script that removes the bundle's FOLDER on the host (only a sandbox-ai-install.* folder), as the SSH user,
    and with SUDO by `sudo -n` too for what is left (root's files)."""
    return (f"d={shlex.quote(folder)}; case $d in /*/sandbox-ai-install.*) ;; *) exit 2 ;; esac; "
            f"rm -rf -- \"$d\" 2>/dev/null" + ("; [ -e \"$d\" ] && sudo -n rm -rf -- \"$d\" 2>/dev/null; true"
                                              if sudo else "; true"))


def install(name, mode=None, prefix=None, sudo=None, source="here", version=None, path=None,
            runner=subprocess.run, terminal=False, dry_run=False):
    """Install sandbox-ai on host NAME (see above). MODE None: "system" when the SSH user is root, else "user" (the
    host's `id -u` decides, never the name in USER@HOST). SUDO None: with sudo when a system installation needs it;
    False: never (refused when it would be needed). A system PREFIX (or its bin/, lib/) that belongs to a user other
    than root and the SSH user is refused: that user could change what root installs there. TERMINAL: when sudo
    wants a password, ask for it in this terminal. DRY_RUN: only decide, and say what would be done ("planned":
    True; nothing is copied or installed). {"name", "before", "after", "changed", "mode", "prefix", "sudo",
    "root", "source", "planned", "error", "needs_password", "output", "notes"}."""
    if name == LOCAL:
        raise ValueError("this machine installs with install.sh itself (see sandbox-ai update)")
    if source not in ("here", "download"):
        raise ValueError("the source is here or download")
    entry = load(path).get(name)
    if entry is None:
        raise ValueError(f"no host {printable(name)}; see: sandbox-ai hosts list")
    result = {"name": name, "before": None, "after": None, "changed": False, "mode": mode, "prefix": prefix,
              "sudo": False, "root": False, "source": source, "planned": False, "error": None,
              "needs_password": False, "output": "", "notes": []}
    try:
        probe = probe_script(mode, prefix)
    except ValueError as exc:
        result["error"] = str(exc)
        return result
    status, out, err = remote_shell(entry, probe, timeout=CONNECT_TIMEOUT + 30, runner=runner)
    if status != 0:
        result["error"] = failure(status, "", err)
        return result
    facts = {}
    for line in out.decode("utf-8", "replace").splitlines():  # the first of a key wins (installed= of the prefix)
        if "=" in line:
            facts.setdefault(*line.split("=", 1))
    missing = [line.split("=", 1)[1] for line in out.decode("utf-8", "replace").splitlines()
               if line.startswith("missing=")]
    if missing:
        result["error"] = f"{name} lacks {', '.join(printable(m) for m in missing)}: install them there first"
        result["missing"] = [m for m in missing if m in TOOL_PACKAGES]  # (tools_there: asked and installed there)
        return result
    result["root"] = facts.get("uid") == "0"
    found = VERSION.search(facts.get("installed", ""))
    result["before"] = found.group(0) if found else None
    mode = mode or ("system" if result["root"] else "user")
    result["mode"], result["prefix"] = mode, (prefix or "/usr/local") if mode == "system" else None
    if mode == "user" and result["root"]:
        result["notes"].append("for root (the SSH user): ~/.local of root")
    use_sudo = mode == "system" and not result["root"]
    if use_sudo and sudo is False:
        result["error"] = (f"a system installation on {name} needs root: the SSH user is no root; allow sudo "
                           "(--sudo) or install for the user (--user)")
        return result
    if use_sudo and facts.get("sudo") == "none":
        result["error"] = f"{name} has no sudo, and the SSH user is no root: install for the user (--user)"
        return result
    if mode == "system":
        problem = prefix_problem(result["prefix"], facts)
        if problem:
            result["error"] = (f"{printable(problem)} on {name}: that user could change what is installed there for "
                               "every user; choose another --prefix, or install for the user (--user)")
            return result
    result["sudo"] = use_sudo
    if dry_run:
        result["planned"] = True
        how = ("for every user in " + result["prefix"] if mode == "system" else "for the SSH user") + \
            (" with sudo" + (" (it asks for a password)" if facts.get("sudo") == "password" else "")
             if use_sudo else " as root" if result["root"] else "")
        result["notes"].append(f"would install {how}; nothing was copied")
        return result
    try:
        sent, root = None, None
        if not sendable(tree_root()):  # (a pip installation: the signed release of its version instead)
            sent, root, note = release_copy(source, version)
            result["notes"].append(note)
        try:
            bundle = install_bundle(source, root)
        finally:
            if sent is not None:
                shutil.rmtree(sent, ignore_errors=True)
    except (OSError, ValueError) as exc:
        result["error"] = printable(str(exc))
        return result
    upload = ('umask 077 && d=$(mktemp -d "${TMPDIR:-/tmp}/sandbox-ai-install.XXXXXX") && tar -xzf - -C "$d" '
              '&& printf "%s\\n" "$d"')
    status, out, err = remote_shell(entry, upload, input=bundle, timeout=INSTALL_TIMEOUT, runner=runner)
    folder = out.decode("utf-8", "replace").strip().splitlines()[-1:] if status == 0 else []
    if status != 0 or not folder or not re.fullmatch(r"/[^\s'\"\\$`]*/sandbox-ai-install\.[A-Za-z0-9]+", folder[0]):
        result["error"] = "the copy to the host failed: " + failure(status, "", err)
        return result
    args = install_args(mode, prefix, source, version)
    if use_sudo and facts.get("sudo") == "password":
        if not terminal:
            result["needs_password"] = True
            result["error"] = (f"sudo on {name} wants a password: install it in a terminal (sandbox-ai hosts install "
                               f"{name} --system there), or allow sudo without one")
            remote_shell(entry, cleanup_script(folder[0], False), timeout=30, runner=runner)
            return result
        status, _, _ = remote_shell(entry, installer_script(folder[0], args, "prompt"), runner=runner, tty=True)
        out, err = b"", ""
    else:
        status, out, err = remote_shell(entry, installer_script(folder[0], args, "batch" if use_sudo else None),
                                        timeout=INSTALL_TIMEOUT, runner=runner)
    said = f"{err}\n{out.decode('utf-8', 'replace')}"
    result["output"] = printable(said.strip()[-3000:])
    if status != 0:
        # The script's trap removes the folder; not when sudo or the connection failed on the way, or root left
        # files in it: once more, as the SSH user (and with sudo -n for what root made there).
        remote_shell(entry, cleanup_script(folder[0], use_sudo), timeout=30, runner=runner)
        if use_sudo and any(text in said for text in SUDO_REFUSED):
            result["error"] = f"{name}: this user may not use sudo there: {printable(said.strip()[-300:])}"
        else:
            result["error"] = f"install.sh on {name} ended with exit status {status}: {printable(said.strip()[-400:])}"
        return result
    forget_status(name)  # (read again below, when the version answers)
    if mode == "system":  # the copy just installed, not another one on PATH
        status, raw, err = remote_shell(entry, f"{shlex.quote(result['prefix'])}/bin/sandbox-ai --version", timeout=30,
                                        runner=runner)
        out = raw.decode("utf-8", "replace")
    else:
        status, out, err = run(name, ["--version"], timeout=30, path=path, runner=runner) \
            if runner is subprocess.run else (0, "", "")
    found = VERSION.search(out) if status == 0 else None
    result["after"] = found.group(0) if found else None
    result["changed"] = bool(result["after"]) and result["after"] != result["before"]
    if status != 0:
        result["notes"].append("installed, but sandbox-ai there does not answer yet: " + failure(status, out, err))
    elif runner is subprocess.run:
        refresh_status(name, path, runner, newest=source == "download" and version is None)
    return result


def install_lines(result):
    """What hosts install prints for one host."""
    name = result["name"]
    if result.get("error"):
        lines = [f"{name}: not installed: {printable(result['error'])}"]
    elif result.get("planned"):
        lines = [f"{name}: nothing done (--dry-run)"]
    else:
        how = ("for every user in " + printable(result.get("prefix") or "/usr/local") if result.get("mode") == "system"
               else "for the user") + (" with sudo" if result.get("sudo") else " as root" if result.get("root") else "")
        lines = [f"{name}: sandbox-ai {printable(result.get('after') or '?')} installed {how}"
                 + (f" (was {printable(result['before'])})" if result.get("before") else "")]
    return lines + [f"  note: {printable(note)}" for note in result.get("notes") or []]


def update_lines(result):
    """What hosts update prints for one host."""
    name = result["name"]
    lines = [f"  key: {fixed_text(change)}" for change in result.get("fixed") or []]
    if result.get("error") and not result.get("after"):
        lines.insert(0, f"{name}: not updated: {printable(result['error'])}")
    elif result.get("changed"):
        lines.insert(0, f"{name}: {printable(result['before'] or '?')} -> {printable(result['after'])}"
                        + (" (sudo)" if result.get("sudo") else ""))
    elif result.get("from_here") and result.get("after"):
        # The files were replaced with this machine's copy, of the same version: not "up to date" as it was.
        lines.insert(0, f"{name}: reinstalled from this machine's copy ({printable(result['after'])})"
                        + (" (sudo)" if result.get("sudo") else "")
                        + (f" ({printable(result['error'])})" if result.get("error") else ""))
    else:
        lines.insert(0, f"{name}: {printable(result.get('after') or result.get('before') or '?')}, up to date"
                        + (f" ({printable(result['error'])})" if result.get("error") else ""))
    where = result.get("installation") or {}
    if where.get("kind") in ("user", "system") and (result.get("after") or result.get("changed")):
        # which one (a host may have the user's own and a system one: user report 2026-11-23)
        lines.insert(1, f"  installation: {'the user' + chr(39) + 's own' if where['kind'] == 'user' else 'system'}"
                        f" ({printable(where.get('path') or '?')})")
    lines += [f"  note: {printable(note)}" for note in result.get("notes") or []]
    return lines


UPDATE_FIXES = {"checkout": "update its checkout there now (git pull --ff-only, then ./install.sh --from .)?",
                "from-here": "update it with this machine's copy now (--from-here)?"}


def update_fix_offered(result, a, out, read=None, terminal=None):
    """What host RESULT's own update could not do ("fix": update's), asked once on a terminal and done right here -
    then its update's lines once more (dead-end audit r8, C8-3: a line to type on that machine). An older release
    refused ("downgrade"): asked with No first, never taken unasked (review 0.2.92 hosts r1, F1)."""
    fix, name = result.get("fix"), result.get("name")
    if fix == "downgrade" and not result.get("after"):
        if not FIXES().choice_asked(f"{printable(name)}: install the older release {printable(a.release or '')} "
                                    "there anyway (--allow-downgrade)".replace("  ", " "), read, terminal):
            return
        try:
            again = update(name, a.release, a.sudo, allow_downgrade=True,
                           **({"installation_": a.installation} if a.installation not in (None, "all") else {}))
        except (OSError, ValueError) as exc:
            again = {"error": printable(exc)}
        result.update(again)
        for line in update_lines(result):
            out(line)
        return
    if fix not in UPDATE_FIXES or result.get("after") or (fix == "from-here" and a.release is not None):
        return
    if not (FIXES().on_terminal() if terminal is None else terminal):
        return
    if FIXES().answer(f"{printable(name)}: {UPDATE_FIXES[fix]} [Y/n]", read) not in FIXES().YES[:5]:
        return
    try:
        again = update(name, a.release, a.sudo, fix=True,
                       **({"installation_": a.installation} if a.installation not in (None, "all") else {}))
    except (OSError, ValueError) as exc:
        again = {"error": printable(exc)}
    result.update(again)
    for line in update_lines(result):
        out(line)


def update_many(names, version=None, sudo=None, jobs=1, path=None, runner=subprocess.run, done=None,
                from_here=False, installation_=None, fix=False, allow_downgrade=False):
    """[update result] for the hosts NAMES in their order, JOBS at a time; DONE(result) as each one ends.
    INSTALLATION_: as update's; "all": each install.sh installation of a host, one result each. FIX, ALLOW_DOWNGRADE:
    as update's."""
    def one(name, which=installation_):
        try:
            result = update(name, version, sudo, path, runner, from_here=from_here,
                            **({"installation_": which} if which is not None else {}), **({"fix": True} if fix else {}),
                            **({"allow_downgrade": True} if allow_downgrade else {}))
        except (OSError, ValueError) as exc:
            result = {"name": name, "before": None, "after": None, "changed": False, "error": printable(exc),
                      "needs_password": False, "needs_sudo": False, "notes": [], "fixed": []}
        if done:
            done(result)
        return result

    def every(name):
        try:
            found = installations(name, path, runner)
        except (OSError, ValueError) as exc:
            found = {"error": printable(exc), "installations": []}
        folders = [item["data"] for item in found["installations"] if item.get("executable")]
        if found["error"] or not folders:
            result = {"name": name, "before": None, "after": None, "changed": False, "notes": [], "fixed": [],
                      "error": found["error"] or "no install.sh installation there", "needs_password": False,
                      "needs_sudo": False}
            if done:
                done(result)
            return [result]
        return [one(name, folder) for folder in folders]
    if installation_ == "all":
        return [result for name in names for result in every(name)]
    if jobs <= 1 or len(names) <= 1:
        return [one(name) for name in names]
    with concurrent.futures.ThreadPoolExecutor(min(jobs, len(names))) as pool:
        return list(pool.map(one, names))


# --- removing sandbox-ai on a host (hosts uninstall) -----------------------------------------------------------
#
# The host's own `sandbox-ai uninstall` of the installation chosen, run by that installation's own command (so the
# one removed is exactly that one, whichever another command would find): the user's own (its links, folder, PATH
# block; afterwards a system one is what runs there) or a system one (root's: as root over SSH, or `sudo -n`; when
# sudo wants a password, a terminal asks). --purge, --secrets, --mcp-data and --stop-running are its own options;
# --purge removes the data of whoever runs it, so never under sudo (that would be root's). The host stays in the
# list unless --remove-from-list.

def uninstall_args(purge=False, secrets=False, mcp_data=False, stop_running=False, dry_run=False):
    if (secrets or mcp_data) and not purge:
        raise ValueError(f"{'--secrets' if secrets else '--mcp-data'} goes with --purge")
    return ["uninstall", "--dry-run" if dry_run else "--yes", *(["--purge"] if purge else []),
            *(["--secrets"] if secrets else []), *(["--mcp-data"] if mcp_data else []),
            *(["--stop-running"] if stop_running and not dry_run else [])]


def uninstall_target(name, installation_=None, path=None, runner=subprocess.run):
    """(the installation of host NAME to remove, installations()): INSTALLATION_ "user", "system" or a data folder;
    None: the only install.sh installation there. ValueError: none, or several and none chosen (each named, with
    the option that chooses it)."""
    if name == LOCAL:
        raise ValueError("this machine's sandbox-ai is the one the app runs from: remove it in a terminal here with "
                         "sandbox-ai uninstall (--purge: also its data)")
    if load(path).get(name) is None:
        raise ValueError(f"no host {printable(name)}; see: sandbox-ai hosts list")
    found = installations(name, path, runner)
    if found["error"]:
        raise ValueError(f"{name}: {found['error']}")
    if installation_ is not None:
        return chosen_installation(found, installation_, name), found
    items = [item for item in found["installations"] if item.get("executable")]
    if len(items) == 1:
        return items[0], found
    others = [item for item in found["installations"] if not item.get("executable")]
    if not items:
        there = "; ".join(f"{printable(item.get('kind'))} {printable(item.get('version') or '?')} in "
                          f"{printable(item.get('path') or '?')}" for item in others)
        refusal = ValueError(f"{name} has no install.sh installation of sandbox-ai" + (
            f" (there: {there}: its own sandbox-ai uninstall removes it, after its question)" if there else ""))
        refusal.elsewhere = others  # (uninstall_cli: that one's own uninstall offered there - dead-end round R13)
        raise refusal
    raise ValueError(f"{name} has {len(items)} installations of sandbox-ai; choose one: " + ", or ".join(
        f"--installation {item['kind']} ({printable(item.get('version') or '?')} in "
        f"{printable(item.get('path') or '?')})" for item in items))


def uninstall(name, installation_=None, purge=False, secrets=False, mcp_data=False, stop_running=False, sudo=None,
              dry_run=False, remove=False, path=None, runner=subprocess.run, terminal=False):
    """Remove sandbox-ai on host NAME: the installation chosen (uninstall_target), by its own `sandbox-ai uninstall
    --yes` there. SUDO None: with `sudo -n` for a system installation when the SSH user is no root; False: never.
    DRY_RUN: only its table of what would go ("plan"). REMOVE: the host leaves the list afterwards. TERMINAL: when
    sudo wants a password, ask in this terminal. {"name", "removed", "sudo", "dry_run", "plan", "output", "error",
    "needs_password", "removed_from_list", "remaining": the installations left there, "notes"}."""
    args = uninstall_args(purge, secrets, mcp_data, stop_running, dry_run)
    item, found = uninstall_target(name, installation_, path, runner)
    entry = load(path)[name]
    where = {key: item.get(key) for key in ("kind", "version", "path", "prefix", "data")}
    result = {"name": name, "removed": None, "installation": where, "sudo": False, "dry_run": dry_run, "plan": "",
              "output": "", "error": None, "needs_password": False, "removed_from_list": False, "remaining": None,
              "notes": []}
    root = found.get("uid") == 0 or str(entry.get("ssh", "")).startswith("root@")
    use_sudo = item["kind"] == "system" and not root and sudo is not False
    if item["kind"] == "user" and sudo:
        result["notes"].append("without sudo: the installation there is the user's own")
    if purge and use_sudo:
        result["error"] = (f"--purge removes the data of whoever runs the uninstall - with sudo that is root, not "
                           f"the SSH user: remove the system installation on {name} without --purge (the user's data "
                           f"stays; that user's own sandbox-ai uninstall --purge removes it)")
        return result
    if item["kind"] == "system" and not root and sudo is False:
        result["error"] = (f"the system installation on {name} ({printable(item.get('path') or '?')}) is root's: "
                           "remove it with sudo (without --no-sudo)")
        return result
    result["sudo"] = use_sudo
    if dry_run:
        # (the list only reads: as the SSH user first - an older sandbox-ai there refuses a system one's list
        # to anyone but root, then with sudo -n)
        status, out, err = run(name, args, timeout=180, path=path, runner=runner, executable=item["executable"])
        if status != 0 and use_sudo:
            status, out, err = run(name, args, timeout=180, path=path, runner=runner, sudo="batch",
                                   executable=item["executable"])
        result["plan"] = printable(out.strip()[-6000:])
        if status != 0:
            result["error"] = f"{name}: " + failure(status, out, err)
        return result
    LOG.info("hosts", f"uninstall on {name}: the {item['kind']} installation in {item.get('data')}"
                      + (" and the SSH user's data" if purge else "") + (" with sudo" if use_sudo else ""))
    status, out, err = run(name, args, timeout=UPDATE_TIMEOUT, path=path, runner=runner,
                           sudo="batch" if use_sudo else None, executable=item["executable"])
    said = f"{err}\n{out}"
    result["output"] = printable(said.strip()[-3000:])
    if status != 0 and use_sudo and any(text in said for text in SUDO_PASSWORD):
        if not terminal:
            result["needs_password"] = True
            result["error"] = (f"sudo on {name} wants a password, and nothing here asks for one: remove it in a "
                               f"terminal (sandbox-ai hosts uninstall {name} there), or allow sudo without one")
            return result
        status = runner(argv(name, args, tty=True, path=path, sudo="prompt", executable=item["executable"])).returncode
        said = ""
    if status != 0:
        if use_sudo and any(text in said for text in SUDO_REFUSED):
            result["error"] = f"{name}: this user may not use sudo there: {printable(said.strip()[-300:])}"
        else:
            result["error"] = f"{name}: " + (failure(status, out, err) if said else f"exit status {status}")
        refresh_status(name, path, runner)
        return result
    result["removed"] = where
    if remove:
        remove_host(name, lambda line: result["notes"].append(line))
        result["removed_from_list"] = True
        return result
    try:
        kept = keep_status(name, path, runner)
    except Exception as exc:  # noqa: BLE001 - removed all the same; its status is asked anew next time
        LOG.debug("hosts", f"{name}: its status was not read again: {exc}")
        forget_status(name)
        kept = None
    if kept is not None and kept.get("installations") is not None:
        result["remaining"] = [{key: item.get(key) for key in ("kind", "version", "path")}
                               for item in kept["installations"]]
    return result


def uninstall_terminal(name, installation_=None, purge=False, secrets=False, mcp_data=False, stop_running=False,
                       path=None, runner=subprocess.run):
    """argv of the uninstall of host NAME in a terminal, where sudo may ask for the password (ssh -tt ... sudo)."""
    args = uninstall_args(purge, secrets, mcp_data, stop_running)
    try:
        item, found = uninstall_target(name, installation_, path, runner)
    except ValueError as exc:
        if not getattr(exc, "elsewhere", None) or installation_ is not None:
            raise
        # (a pip installation or a package only: its own uninstall, which asks there before it removes the
        # program - without --yes; the web's and the app's terminal of it, dead-end round R13)
        return argv(name, [word for word in args if word != "--yes"], tty=True, path=path)
    root = found.get("uid") == 0 or str(load(path)[name].get("ssh", "")).startswith("root@")
    use_sudo = item["kind"] == "system" and not root
    if purge and use_sudo:
        raise ValueError("--purge removes the data of whoever runs it - with sudo that is root: without --purge")
    return argv(name, args, tty=True, path=path, sudo="prompt" if use_sudo else None, executable=item["executable"])


def uninstall_lines(result):
    """What hosts uninstall prints for one host."""
    name, where = result["name"], result.get("installation") or {}
    what = (f"{'the user' + chr(39) + 's own' if where.get('kind') == 'user' else 'the system'} installation "
            f"{printable(where.get('version') or '?')} ({printable(where.get('path') or '?')})")
    if result.get("error"):
        lines = [f"{name}: not removed: {printable(result['error'])}"]
    elif result.get("dry_run"):
        lines = [f"{name}: {what} - what its uninstall would remove there:", result.get("plan") or ""]
    else:
        lines = [f"{name}: removed {what}" + (" (sudo)" if result.get("sudo") else "")]
        if result.get("removed_from_list"):
            lines.append(f"  {name} is no longer in the list")
        elif result.get("remaining") is not None:
            left = ", ".join(f"{printable(item.get('kind'))} {printable(item.get('version') or '?')}"
                             for item in result["remaining"])
            lines.append(f"  there now: {left}" if left else f"  no sandbox-ai is left there (install it again: "
                                                             f"sandbox-ai hosts install {name})")
    return lines + [f"  note: {printable(note)}" for note in result.get("notes") or []]


def change_host(name, changes):
    """Host NAME's settings CHANGES ({key: value}; None or "" takes identity, command, description out, False
    update_sudo) written to the list under its lock, checked as hosts add checks them: the entry now. A change of
    where or how it is reached ends its shared connection and forgets what was kept of it (its host key is learnt
    anew at the next contact, as at hosts add). As the web's Edit (edit_host) - the app's Edit runs this."""
    with hosts_file_lock():
        hosts = load()
        if name not in hosts:
            raise ValueError(f"no host {printable(name)}; see: sandbox-ai hosts list")
        before = hosts[name]
        changed = dict(before)
        for key, value in changes.items():
            if value in (None, "", False) and key in ("identity", "command", "description", "update_sudo"):
                changed.pop(key, None)
            else:
                changed[key] = value
        entry = check(name, changed)
        hosts[name] = entry
        save(hosts)
    if any(before.get(key) != entry.get(key) for key in (*CONNECTION, "update_sudo")):
        if any(before.get(key) != entry.get(key) for key in CONNECTION):
            stop_master(before)  # its shared connection was made for what the entry said before
        forget_status(name)
    return entry


def remove_host(name, out=print):
    """Host NAME out of the list (hosts remove): its shared LLM servers first, its kept status, its connection."""
    if name not in load():
        raise ValueError(f"no host {printable(name)}")
    try:  # a shared LLM server is for the hosts of the list: its copy (and the key sent) leaves this one first
        shares = llm_shares()
        if shares is not None:
            shares.host_leaving(name, out)
    except Exception as exc:  # noqa: BLE001 - the host is removed all the same
        out(f"note: shared LLM servers: {printable(exc)}")
    with hosts_file_lock():
        hosts = load()
        if name not in hosts:
            raise ValueError(f"no host {printable(name)}")
        removed = hosts.pop(name)
        save(hosts)
    forget_status(name)
    stop_master(removed)  # its shared connection would otherwise serve commands for up to CONTROL_PERSIST s


def summary(results):
    updated = sum(1 for r in results if r.get("changed"))
    failed = sum(1 for r in results if r.get("error") and not r.get("after"))
    return (f"{len(results)} host{'s' if len(results) != 1 else ''}: {updated} updated, "
            f"{len(results) - updated - failed} up to date, {failed} not updated")


_shares = None


def llm_shares():
    """llm_share.py (the LLM servers shared with every host: sandbox-ai llm share), or None when nothing is shared -
    then nothing is loaded (hosts list stays quick)."""
    global _shares
    if not config_file().with_name("llm-shares.json").exists():
        return None
    if _shares is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_llm_share_hosts", HERE / "llm_share.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        _shares = loaded
    return _shares


def shares_pending(json_out=False, out=print):
    """A copy of a shared LLM server a host did not get yet (it did not answer): tried again now when it is due, and
    said (on stderr where the command prints JSON). Never fails the command."""
    try:
        shares = llm_shares()
        if shares is not None:
            shares.pending(out, err=(lambda line: print(line, file=sys.stderr)) if json_out else None)
    except Exception as exc:  # noqa: BLE001 - the hosts' own command goes on
        LOG.warning("hosts", f"shared LLM servers: {printable(exc)}")


def shared_to_new_host(name, out=print):
    """After hosts add NAME: the LLM servers shared with every host (llm share) copied there now."""
    try:
        shares = llm_shares()
        if shares is not None:
            shares.host_added(name, out)
    except Exception as exc:  # noqa: BLE001 - the host is added all the same
        out(f"  note: shared LLM servers: {printable(exc)}")


def help_style(prog):
    """The layout of this command's help, the one of every command with subcommands (helpstyle.py)."""
    loaded = sys.modules.get("sandbox_ai_helpstyle")
    if loaded is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_helpstyle", HERE / "helpstyle.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        sys.modules["sandbox_ai_helpstyle"] = loaded
    return loaded.CommandsFormatter(prog)


def cli(argv_, out=print):
    parser = argparse.ArgumentParser(prog="sandbox-ai hosts", formatter_class=help_style,
                                     description=__doc__.split("\n\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    listing = commands.add_parser("list", help="the hosts, with their sandbox-ai version and update")
    listing.add_argument("--json", action="store_true", help="print the result as JSON (for programs)")
    asking = listing.add_mutually_exclusive_group()
    asking.add_argument("--cached", action="store_true", help="ask no host: what was found the last time")
    asking.add_argument("--refresh", action="store_true", help="ask every host now")
    adding = commands.add_parser("add", help="add a host reached over SSH")
    adding.add_argument("name")
    adding.add_argument("ssh", metavar="USER@HOST")
    adding.add_argument("--port", type=int, default=22, help="the SSH port (default 22)")
    adding.add_argument("--identity", metavar="FILE", help="the SSH key to use (default: your SSH agent's)")
    adding.add_argument("--description", default="", help="a note about this host, shown in the list")
    adding.add_argument("--command", dest="remote_command", metavar="PATH",
                        help="sandbox-ai's path there, if not the usual")
    adding.add_argument("--update-sudo", action="store_true",
                        help="its sandbox-ai is a system installation: update it with sudo")
    setting = commands.add_parser("set", help="change a host's settings")
    setting.add_argument("name")
    setting.add_argument("--ssh", metavar="USER@HOST", help="where it is reached now (its host key is learnt anew)")
    setting.add_argument("--port", type=int, help="the SSH port")
    setting.add_argument("--identity", metavar="FILE", help="the SSH key to use (\"\": your SSH agent's)")
    setting.add_argument("--description", help="a note about this host, shown in the list (\"\": none)")
    setting.add_argument("--command", dest="remote_command", metavar="PATH",
                         help="sandbox-ai's path there (\"\": the usual)")
    setting.add_argument("--update-sudo", choices=["on", "off"],
                         help="whether hosts update runs its update with sudo (a system installation)")
    removing = commands.add_parser("remove", help="forget a host")
    removing.add_argument("name")
    testing = commands.add_parser("test", help="SSH, the host's sandbox-ai and its doctor")
    testing.add_argument("name")
    testing.add_argument("--json", action="store_true", help="print the result as JSON (for programs)")
    testing.add_argument("--fix", action="store_true",
                         help="what keeps the host from answering (a changed host key, a refused key, no sandbox-ai "
                              "there) is fixed without asking first, then tested again")
    trusting = commands.add_parser("trust-key", help="look at a host's changed SSH host key and trust it")
    trusting.add_argument("name")
    trusting.add_argument("--seen", action="append", default=[], metavar="FINGERPRINT",
                          help="trust it without asking when the host shows exactly this fingerprint (SHA256:...)")
    trusting.add_argument("--json", action="store_true", help="print the result as JSON (for programs)")
    keying = commands.add_parser("key", help="make this machine's SSH key work for a host (unlock it, or put it there)")
    keying.add_argument("name")
    updating = commands.add_parser("update", help="update sandbox-ai on hosts (their own signed update)")
    updating.add_argument("names", nargs="*", metavar="NAME")
    updating.add_argument("--all", action="store_true", help="every host of the list (not this machine)")
    updating.add_argument("--version", dest="release", metavar="X.Y.Z", help="this release instead of the newest")
    updating.add_argument("--sudo", action="store_true", default=None,
                          help="as root with sudo -n (a system installation); a password is asked in a terminal")
    updating.add_argument("--no-sudo", dest="sudo", action="store_false", help="without sudo, whatever the host says")
    updating.add_argument("--jobs", type=int, default=1, metavar="N", help="hosts at a time (1-8, default 1)")
    updating.add_argument("--json", action="store_true", help="print the result as JSON (for programs)")
    updating.add_argument("--from-here", action="store_true",
                          help="install this machine's copy there instead of the signed release (no release server "
                               "needed; the same kind of installation)")
    updating.add_argument("--fix", action="store_true",
                          help="what its own update cannot do is done without asking: a checkout too old to pull "
                               "itself is pulled and installed there, no release to take: this machine's copy "
                               "(default: asked on a terminal)")
    updating.add_argument("--mode", choices=UPDATE_MODES,
                          help="set the host's own update mode instead (off, notify, download, auto: sandbox-ai "
                               "update mode there); nothing is installed now")
    updating.add_argument("--at", metavar="HH:MM[-HH:MM]", help="with --mode auto: its window there (local time)")
    updating.add_argument("--allow-downgrade", action="store_true",
                          help="a release older than the one installed there is installed too (with --version: "
                               "back to that one)")
    updating.add_argument("--installation", choices=["user", "system", "all"],
                          help="which installation there (hosts list --json: installations): the user's own, the "
                               "system one, or all; default: the one the host's commands run (the user's own first, "
                               "as a terminal there finds it)")
    uninstalling = commands.add_parser("uninstall", help="remove sandbox-ai on a host (its own sandbox-ai uninstall)")
    uninstalling.add_argument("name")
    uninstalling.add_argument("--installation", choices=["user", "system"],
                              help="which one, when the host has both: the user's own (a system one is left and "
                                   "runs from then on) or the system one (with sudo)")
    uninstalling.add_argument("--purge", action="store_true",
                              help="also the SSH user's sandbox-ai data there (not with sudo)")
    uninstalling.add_argument("--secrets", action="store_true",
                              help="with --purge: also the secrets and logins there; they cannot be recovered")
    uninstalling.add_argument("--mcp-data", action="store_true",
                              help="with --purge: also the MCP servers' own folders there")
    uninstalling.add_argument("--stop-running", action="store_true",
                              help="stop the starts running there first (else they refuse the uninstall)")
    uninstalling.add_argument("--sudo", action="store_true", default=None,
                              help="with sudo -n for a system installation (the default when the SSH user is no root)")
    uninstalling.add_argument("--no-sudo", dest="sudo", action="store_false", help="never sudo")
    uninstalling.add_argument("--remove-from-list", action="store_true",
                              help="also remove the host from this list afterwards (default: it stays; install "
                                   "again with hosts install)")
    uninstalling.add_argument("--dry-run", action="store_true",
                              help="only show the host's own table of what would go; remove nothing")
    uninstalling.add_argument("-y", "--yes", action="store_true",
                              help="without asking here (needed without a terminal)")
    uninstalling.add_argument("--json", action="store_true", help="print the result as JSON (for programs)")
    installing = commands.add_parser("install", help="install sandbox-ai on a host (from here, or its signed release)")
    installing.add_argument("name")
    target = installing.add_mutually_exclusive_group()
    target.add_argument("--user", dest="mode", action="store_const", const="user",
                        help="for the SSH user (default unless that is root)")
    target.add_argument("--system", dest="mode", action="store_const", const="system",
                        help="for every user under --prefix (as root, or with sudo)")
    installing.add_argument("--prefix", metavar="DIR", help="the system prefix (default /usr/local)")
    installing.add_argument("--sudo", action="store_true", default=None,
                            help="with sudo for a system installation (the default when the SSH user is no root)")
    installing.add_argument("--no-sudo", dest="sudo", action="store_false", help="never sudo")
    origin = installing.add_mutually_exclusive_group()
    origin.add_argument("--from-here", dest="source", action="store_const", const="here",
                        help="copy this machine's sandbox-ai there (default; the host needs no release server)")
    origin.add_argument("--download", dest="source", action="store_const", const="download",
                        help="the host downloads the signed release itself")
    installing.add_argument("--version", dest="release", metavar="X.Y.Z", help="with --download: this release")
    installing.add_argument("--dry-run", action="store_true",
                            help="only say what would be done (user or system, as root or with sudo)")
    installing.add_argument("--json", action="store_true", help="print the result as JSON (for programs)")
    lister = commands.add_parser("ls", help="the folders (and files) of a folder on a host, its HOME by default")
    lister.add_argument("name")
    lister.add_argument("path", nargs="?", default="", metavar="PATH", help="an absolute path there (or ~/...)")
    lister.add_argument("--files", action="store_true", help="list files too")
    lister.add_argument("--hidden", action="store_true", help="list names with a leading dot too")
    lister.add_argument("--json", action="store_true", help="print the result as JSON (for programs)")
    running = commands.add_parser("run", help="run sandbox-ai ARGS on a host")
    running.add_argument("--llm-tunnel", choices=("yes", "no", "ask"), default=None,
                         help="a start whose --llm server the host cannot reach but this machine can: a tunnel from "
                              "here (yes), none (no), or asked on the terminal (ask, the default); also after NAME")
    running.add_argument("--artex-tunnel", action="store_true",
                         help="with -- artex console RUN: an SSH tunnel from this computer's 127.0.0.1 to the console "
                              "of ARTEX on the host, until Ctrl+C; also after NAME")
    running.add_argument("--send-file", metavar="PATH", default=None,
                         help="this machine's file PATH for the command there: sent over the connection, kept "
                              "in a private folder there while it runs, read where ARGS name PATH; also after NAME")
    running.add_argument("--web-tunnel", action="store_true",
                         help="no ARGS: an SSH tunnel from this computer's 127.0.0.1 to the host's web interface "
                              "(127.0.0.1:8443 there, or -- ADDRESS:PORT), until Ctrl+C; also after NAME")
    running.add_argument("--fix", action="store_true",
                         help="what keeps the host from answering (a refused key, no sandbox-ai there) is fixed "
                              "without asking first, then ARGS run; also after NAME, before the --")
    running.add_argument("name")
    running.add_argument("args", nargs=argparse.REMAINDER)
    a = parser.parse_args(argv_)
    if a.command == "run" and a.web_tunnel:
        a.args = ["--web-tunnel", *a.args]
    if a.command == "run" and a.send_file is not None:
        a.args = [f"--send-file={a.send_file}", *a.args]
    if a.command == "run" and a.llm_tunnel:  # (given before NAME: as if it led the words after it)
        a.args = ["--llm-tunnel", a.llm_tunnel, *a.args]
    if a.command == "run" and a.artex_tunnel:
        a.args = ["--artex-tunnel", *a.args]
    if a.command in ("test", "set") or a.command == "list" and not a.cached:  # (--cached asks no host)
        shares_pending(getattr(a, "json", False), out)
    if a.command == "list":
        found = entries()
        remote = [entry["name"] for entry in found if entry["kind"] == "ssh"]
        info = statuses(remote, refresh=a.refresh, cached=a.cached) if remote else {}
        for entry in found:
            if entry["kind"] == "ssh":
                kept = info.get(entry["name"])
                entry["sandbox_ai"] = {key: value for key, value in kept.items() if key not in ("ssh", "port", "name")} \
                    if kept else None
            else:
                entry["sandbox_ai"] = {"version": printable(module_version())}
        if a.json:
            out(json.dumps(found, indent=2))
            return 0
        t, rows, notes = textout(), [], []
        for entry in found:
            where = "this machine" if entry["kind"] == "local" else f"ssh {entry['ssh']}:{entry['port']}"
            version = (entry["sandbox_ai"] or {}).get("version") if entry["kind"] == "local" else \
                status_text(entry["sandbox_ai"])
            rows.append([printable(entry["name"]), printable(where), t.state("unknown" if version in (None, "", "?") else version),
                         printable(entry.get("description", ""))])
            for change in (entry.get("sandbox_ai") or {}).get("fixed") or []:
                notes.append((f"{printable(entry['name'])}: key: {fixed_text(change)}", None))
            why = unreachable_line(entry)
            if why:
                notes.append((f"{printable(entry['name'])}: {why}", "warn"))
        headers, rows = (["NAME", "REACHED", "SANDBOX-AI", "DESCRIPTION"], rows) if any(row[3] for row in rows) else \
            (["NAME", "REACHED", "SANDBOX-AI"], [row[:3] for row in rows])
        if len(headers) == 4:  # (a narrow terminal: REACHED left out - hosts show NAME and --json say it)
            headers, rows = t.fit_columns(headers, rows, (1,))
        t.grid(headers, rows, out=out, indent=0)
        for note, kind in notes:  # (each within the terminal's width, its rest indented: cli review R3)
            t.prose(note, out=out, kind=kind)
        listed_fixed(found, out)
        return 0
    if a.command == "ls":
        try:
            found = browse_host(a.name, a.path, files=a.files, hidden=a.hidden)
        except ValueError as exc:
            print(f"sandbox-ai hosts: {exc}", file=sys.stderr)
            return 1
        if a.json:
            out(json.dumps(found))
            return 0
        t = textout()
        t.section(f"{a.name}:{printable(found['path'])}", out,
                  note=f"({printable(found['missing'])} is not there)" if found.get("missing") else "")
        if found.get("problem"):
            out(t.style(f"  cannot be read: {printable(found['problem'])}", "bad"))
        if found["entries"] or not found.get("problem"):
            t.grid(["KIND", "NAME"],
                    [[printable(str(entry.get("kind"))),
                      printable(str(entry.get("name"))) + ("/" if entry.get("kind") == "dir" else "")
                      + (f" -> {printable(str(entry.get('target') or '?'))}" if entry.get("kind") == "link" else "")]
                     for entry in found["entries"]], out=out, empty="(empty)")
        if found.get("more"):
            out(t.style("  (more entries than listed: type the path)", "muted"))
        if found.get("older"):
            out(t.style(f"  (folders only: sandbox-ai on {a.name} is older than 0.2.91)", "muted"))
        return 0
    if a.command == "install":
        if a.name == LOCAL and not a.json and not a.dry_run:
            # (this machine: a checkout installed from itself for your user, as the doctor's fix; an installation
            # updated - asked once on a terminal and done right here; dead-end round R04: "see sandbox-ai update")
            root = HERE.parent
            command = ["bash", str(root / "install.sh"), "--from", str(root)] if (root / ".git").exists() and \
                (root / "install.sh").is_file() else ["sandbox-ai", "update"]
            done = FIXES().next_offered("install this checkout for your user" if command[0] == "bash" else
                                        "this machine has sandbox-ai: update it", command)
            if done is not None:
                return done
        if a.prefix and a.mode != "system":
            raise ValueError("--prefix is for --system")
        if a.release and a.source != "download":
            raise ValueError("--version is for --download (--from-here installs this machine's version)")
        result = install(a.name, a.mode, a.prefix, a.sudo, a.source or "here", a.release,
                         terminal=not a.json and sys.stdin.isatty(), dry_run=a.dry_run)
        if result.get("missing") and not a.json and not a.dry_run and tools_there(a.name, result["missing"]):
            result = install(a.name, a.mode, a.prefix, a.sudo, a.source or "here", a.release,
                             terminal=sys.stdin.isatty())
        if a.source == "download" and a.release is None and not a.json and not a.dry_run and \
                RELEASE_UNREACHED.search(str(result.get("error") or "")):
            # (the host cannot reach the release server: this machine's copy needs none - asked once on a terminal,
            # dead-end round R23: "not installed" with nothing offered)
            out("\n".join(install_lines(result)))
            if FIXES().on_terminal() and FIXES().answer(f"{printable(a.name)}: install this machine's copy there "
                                                         "instead (--from-here)? [Y/n]") in FIXES().YES[:5]:
                result = install(a.name, a.mode, a.prefix, a.sudo, "here", None, terminal=sys.stdin.isatty())
            else:
                return 1
        out(json.dumps(result, indent=2) if a.json else "\n".join(install_lines(result)))
        return 0 if not result.get("error") else 1
    if a.command == "uninstall":
        return uninstall_cli(a, out)
    if a.command == "update":
        if a.all == bool(a.names):
            raise ValueError("name the hosts to update, or --all (every host of the list)")
        names = sorted(load()) if a.all else list(dict.fromkeys(a.names))
        if not names:
            # (--json: an empty list, never a sentence a program cannot read - review 0.2.92 hosts r1, F3)
            out("[]" if a.json else "no hosts to update; add one with: sandbox-ai hosts add NAME USER@HOST")
            return 0
        if a.at is not None and a.mode is None:
            raise ValueError("--at is the window of --mode auto")
        if a.mode is not None:
            if a.release is not None or a.from_here or a.sudo is not None or a.installation is not None or \
                    a.allow_downgrade:
                raise ValueError("--mode sets the host's update mode; --allow-downgrade, --version, --from-here, "
                                 "--sudo and --installation are for an update now")
            hosts = load()
            for name in names:
                if name != LOCAL and name not in hosts:
                    raise ValueError(f"no host {printable(name)}; see: sandbox-ai hosts list")
            results = [mode_again(update_mode(name, a.mode, a.at), a) for name in names]
            if a.json:
                out(json.dumps(results, indent=2))
            for result in [] if a.json else results:
                if result["error"]:
                    out(f"{result['name']}: {result['error'].removeprefix(result['name'] + ': ')}")
                    continue
                state = result["status"] or {}
                timer = state.get("timer") or {}
                out(f"{result['name']}: update mode {result['mode']}" +
                    (f", window {state.get('window')}" if result["mode"] == "auto" else "") +
                    ("" if result["mode"] == "off" else ", timer made" if timer.get("installed") else ", no timer") +
                    (f" ({state['manual']})" if state.get("manual") else ""))
            return 1 if any(result["error"] for result in results) else 0
        if not 1 <= a.jobs <= 8:
            raise ValueError("--jobs is 1-8")
        if a.release is not None and not VERSION.fullmatch(a.release):
            raise ValueError("--version expects X.Y.Z")
        if a.from_here and (a.release is not None or a.allow_downgrade):
            # before any output or SSH: the two contradict each other (hosts install refuses them the same way)
            raise ValueError("--from-here installs this machine's version; "
                             f"{'--version' if a.release is not None else '--allow-downgrade'} is for the signed "
                             "release")
        if a.from_here and LOCAL in names:
            raise ValueError("--from-here is for another host (this machine updates with: sandbox-ai update)")
        hosts = load()
        for name in names:
            if name != LOCAL and name not in hosts:
                raise ValueError(f"no host {printable(name)}; see: sandbox-ai hosts list")
        if not a.json:
            out(f"updating {', '.join(names)}" + (f" to {a.release}" if a.release else "") + " ...")
        if a.installation is not None and LOCAL in names:
            raise ValueError("--installation is for another host (this machine updates the installation it runs "
                             "from: sandbox-ai update)")
        results = update_many(names, a.release, a.sudo, a.jobs,
                              done=None if a.json else lambda result: [out(line) for line in update_lines(result)]
                              if not (result.get("needs_password") and sys.stdin.isatty()) else None,
                              from_here=a.from_here, installation_=a.installation, fix=a.fix,
                              allow_downgrade=a.allow_downgrade)
        for result in [] if a.json or a.fix else results:
            update_fix_offered(result, a, out)
            other_way(result, a, out)
        if not a.json and sys.stdin.isatty():
            for result in results:
                if not result.get("needs_password"):
                    continue
                out(f"{result['name']}: sudo there wants a password; asking in this terminal")
                if a.from_here:
                    # this machine's copy again, its sudo asking here: not the release update
                    try:
                        again = update(result["name"], sudo=True, from_here=True, terminal=True)
                    except (OSError, ValueError) as exc:
                        again = {"error": printable(exc)}
                    result.update({key: again[key] for key in ("error", "after", "changed", "output", "sudo",
                                                                 "needs_password", "notes") if key in again})
                    for line in update_lines(result):
                        out(line)
                    continue
                which = (result.get("installation") or {}) if a.installation == "all" else {}
                which = (which.get("path") or "").rsplit("/versions/", 1)[0] if which.get("path") else a.installation
                try:
                    command = update_terminal(result["name"], a.release, installation_=which,
                                              allow_downgrade=a.allow_downgrade)
                    status = subprocess.run(command).returncode
                except (OSError, ValueError) as exc:
                    result["error"] = printable(exc)
                else:
                    if status == 0:
                        result.update(error=None, needs_password=False)
                        executable = None
                        if which is not None:
                            with contextlib.suppress(OSError, ValueError):
                                executable = chosen_installation(installations(result["name"]), which)["executable"]
                        finish_update(result["name"], result, newest=a.release is None, executable=executable)
                    else:
                        result["error"] = f"the update in the terminal ended with exit status {status}"
                for line in update_lines(result):
                    out(line)
        for result in [] if a.json else results:
            # A host that did not answer (its key refused, its host key changed, no sandbox-ai there): the fix of
            # `hosts test` asked right here, then its update once more (dead-end audit r4, Q5).
            if result.get("error") and not result.get("after") and result["name"] != LOCAL and \
                    (FIXES().on_terminal() or FIXES().assumed()) and reached_again(result["name"], 255):
                try:
                    again = update(result["name"], a.release, a.sudo, from_here=a.from_here,
                                   allow_downgrade=a.allow_downgrade,
                                   installation_=None if a.installation == "all" else a.installation)
                except (OSError, ValueError) as exc:
                    again = {"error": printable(exc)}
                result.update(again)
                for line in update_lines(result):
                    out(line)
        if a.json:
            out(json.dumps(results, indent=2))
        else:
            out(summary(results))
        for result in results:  # an updated host gets what it could not take before (a shared LLM server)
            if result.get("after") and result.get("name") != LOCAL:
                shared_to_new_host(result["name"], (lambda line: print(line, file=sys.stderr)) if a.json else out)
        return 0 if all(not r.get("error") or r.get("after") for r in results) else 1
    if a.command == "add":
        entry = check(a.name, {"ssh": a.ssh, "port": a.port, **({"identity": a.identity} if a.identity else {}),
                               "description": a.description,
                               **({"command": a.remote_command} if a.remote_command else {}),
                               **({"update_sudo": True} if a.update_sudo else {})})
        with hosts_file_lock():
            hosts = load()
            there = hosts.get(a.name)
            if there is None:
                hosts[a.name] = entry
                save(hosts)
        if there is not None:
            # (a name in the list: what was typed replaces its settings after a yes on a terminal - before, "remove
            # it first", while hosts set changes them in place; dead-end round R04)
            refusal = f"host {a.name} exists ({printable(there.get('ssh'))}"
            refusal += f":{there['port']})" if there.get("port", 22) != 22 else ")"
            if there == entry or not FIXES().choice_asked(f"{refusal}: change it to {printable(a.ssh)}"
                                                          f"{':' + str(a.port) if a.port != 22 else ''}"):
                raise ValueError(f"{refusal}; sandbox-ai hosts set {a.name} changes it")
            change_host(a.name, {key: entry.get(key) for key in KEYS})
            out(f"host {a.name} changed")
        else:
            out(f"host {a.name} added")
        fixed, warnings = protect_keys(entry)
        for change in fixed:
            out(f"  key: {fixed_text(change)}")
        for warning in warnings:
            out(f"  note: {warning}")
        shared_to_new_host(a.name, out)
        if not fixed and FIXES().on_terminal():  # (asked about there: the test, with what it finds offered)
            try:
                result = tested(a.name, out)
                test_said(a.name, result, out)
                doctor_offered(a.name, result)
            except ValueError as exc:  # (declined: the host is added all the same)
                out(str(exc))
            return 0
        if not fixed:
            out(f"check it with: sandbox-ai hosts test {a.name}")
            return 0
        # A key ssh had refused is usable now: whether the host answers with it.
        status, said, err, more, _ = run_fixing(a.name, ["--version"])
        for change in more:
            out(f"  key: {fixed_text(change)}")
        out(f"  connection: ok, {printable(said.strip())}" if status == 0 else
            f"  connection: failed: {failure(status, said, err)}")
        return 0
    if a.command == "set":
        changes = {key: value for key, value in (
            ("ssh", a.ssh), ("port", a.port), ("identity", a.identity), ("description", a.description),
            ("command", a.remote_command),
            ("update_sudo", None if a.update_sudo is None else a.update_sudo == "on")) if value is not None}
        if not changes:
            raise ValueError("name what to change: --ssh, --port, --identity, --description, --command or "
                             "--update-sudo")
        entry = change_host(a.name, changes)
        said = []
        if {"ssh", "port"} & set(changes):
            said.append(f"ssh {entry['ssh']}" + (f":{entry['port']}" if entry.get("port", 22) != 22 else ""))
        if "identity" in changes:
            said.append(f"key {printable(entry['identity'])}" if entry.get("identity") else "key of your SSH agent")
        if "command" in changes:
            said.append(f"command {printable(entry['command'])}" if entry.get("command") else "the usual command")
        if "description" in changes:
            said.append("description " + (repr(printable(entry["description"])) if entry.get("description")
                                          else "none"))
        if "update_sudo" in changes:
            said.append("its update " + ("runs with sudo" if entry.get("update_sudo") else "runs without sudo"))
        out(f"host {a.name}: " + ", ".join(said))
        return 0
    if a.command == "remove":
        remove_host(a.name, out)
        out(f"host {a.name} removed")
        return 0
    if a.command == "trust-key":
        return trust_key_cli(a, out)
    if a.command == "key":
        return key_cli(a, out)
    if a.command == "test":
        result = tested(a.name, out, fix=a.fix, as_json=a.json)
        LOG.log("INFO" if result["ssh"] and not result["error"] else "WARNING", "hosts",
                f"test {a.name}: " + (f"ssh ok, {result['version']}" if result["ssh"] else "ssh failed")
                + (f"; {result['error']}" if result["error"] else "")
                + "".join(f"; doctor {c['status']}: {c.get('check')}: {c.get('detail')}" for c in result["doctor"] or []
                          if isinstance(c, dict) and c.get("status") in ("warn", "fail")))
        if a.json:
            out(json.dumps(result, indent=2))
        else:
            test_said(a.name, result, out)
            doctor_offered(a.name, result)
        return 0 if result["ssh"] and not result["error"] else 1
    fix_given, words = fix_option(a.args)
    fix_given = fix_given or bool(getattr(a, "fix", False))
    (send_file, web_tunnel), words = here_options(words)
    artex_tunnel, words = artex_tunnel_option(words)
    tunnel_mode, words = tunnel_option(words)
    args = words[1:] if words[:1] == ["--"] else words
    if web_tunnel:
        return web_tunnel_cli(a.name, args)
    if not args:
        raise ValueError("sandbox-ai hosts run NAME [--llm-tunnel yes|no|ask] [--artex-tunnel] [--send-file PATH] "
                         "-- ARGS... | sandbox-ai hosts run NAME --web-tunnel [-- ADDRESS:PORT]")
    if send_file is not None:
        return send_file_cli(a.name, args, send_file)
    console = args[:2] == ["artex", "console"]
    if artex_tunnel and not console:
        raise ValueError("--artex-tunnel goes with: sandbox-ai hosts run NAME --artex-tunnel -- artex console RUN")
    if artex_tunnel and a.name == LOCAL:
        raise ValueError("--artex-tunnel: this machine's ARTEX console is on its own 127.0.0.1 and needs no tunnel")
    tunnel = None
    if a.name != LOCAL and tunnel_mode != "no" and any(w in ("--llm", "-lm") or w.startswith("--llm=") for w in args):
        args, tunnel = start_tunnel(a.name, args, tunnel_mode)  # (a shared server the host cannot reach: asked first)
    if a.name != LOCAL and not console and artex_start(args):
        # The start there says "the console is at http://127.0.0.1:PORT": that host's loopback, not this one's.
        print(artex_start_hint(a.name, args), file=sys.stderr)
    if a.name != LOCAL and not console:
        services_older(a.name, args)  # (a --service with cap= ... or pcap on an older host: its update offered first)
        mode_open_older(a.name, args)  # (the security mode open on an older host: its update offered first)
        skill_older(a.name, args)  # (a start there gets that sandbox-ai's skill: an older one said, its update offered)
    # (the host's sandbox-ai names its hint commands as this machine types them: via_host.py - audit r3, R12, C3)
    via = {VIA_HOST_ENV: a.name} if a.name != LOCAL and via_host().wanted(args) and \
        REMOTE_ENV_VALUES[VIA_HOST_ENV].fullmatch(a.name) else None
    # (a --json command whose answer goes to a pipe or a file gets no terminal there: a terminal's one stream would put
    #  the host's messages and questions into its answer, unseen - review 0.2.92 cli r3)
    tty = sys.stdin.isatty() and (not json_asked(args) or sys.stdout.isatty())
    command = alone = argv(a.name, args, tty=tty, env=via)
    # (without a terminal through the host's shared connection when one answers - never one started for it, and never
    # a terminal's: performance round 0.2.92, remote p2)
    shared = live_master(a.name) if a.name != LOCAL and not tty and not console else None
    if shared is not None:
        command = argv(a.name, args, env=via, control=shared[1])
    begun = time.monotonic()
    try:
        if a.name != LOCAL and console:
            # Its answer is read for the console's port (and passed on as it was): the tunnel's command with it.
            done = subprocess.run(command, stdout=subprocess.PIPE, text=True, errors="replace")
            status = done.returncode
            sys.stdout.write(done.stdout or "")
            sys.stdout.flush()
            ports = sorted(set(re.findall(r"http://127\.0\.0\.1:([0-9]{1,5})\b", done.stdout or "")), key=int)
            if status == 0 and artex_tunnel:
                if len(ports) != 1:
                    raise ValueError("--artex-tunnel: name the start whose console it is (artex console RUN)")
                status = artex_console_tunnel(a.name, int(ports[0]))
            elif status == 0:
                for port in ports:
                    print(artex_console_hint(a.name, int(port)), file=sys.stderr)
                # (asked once on a terminal and opened here - ARTEX's console reached from this computer: dead-end
                # round 9, the ssh -L line and --artex-tunnel were the lines to copy)
                if len(ports) == 1 and FIXES().on_terminal() and FIXES().answer(
                        f"open the tunnel to it now (http://127.0.0.1:{ports[0]} here; Ctrl+C ends it)? [Y/n]") \
                        in FIXES().YES[:5]:
                    status = artex_console_tunnel(a.name, int(ports[0]))
        else:
            status = ran_there(command, args, shared, alone)
    finally:
        if tunnel is not None:
            tunnel.close("the start ended")
    # (its output went to this terminal, not here: only how it ended - 255: SSH did not reach the host. Asked for,
    # so said each time, not once per change as the polls' ran())
    text = f"{a.name}: sandbox-ai {LOG.command_line(args)} (hosts run, {time.monotonic() - begun:.1f} s): exit " \
           f"status {status}"
    if status in (255, 126, 127) and a.name != LOCAL and reached_again(a.name, status, text, fix=fix_given):
        status = ran_there(alone, args)  # (what kept the host from answering is fixed: the command again)
        LOG.info("hosts", f"{a.name}: sandbox-ai {LOG.command_line(args)} (hosts run, again after the fix): exit "
                          f"status {status}")
    elif status == 255:
        LOG.warning("hosts", f"{text}: SSH did not reach {a.name} ({hosts_entry_text(a.name)}; ssh's message is on "
                             "the terminal; check it with: sandbox-ai hosts test " + a.name + ")")
    else:
        LOG.log("DEBUG" if status == 0 else "INFO", "hosts", text)
        if status == 2 and a.name != LOCAL and not console and tunnel is None and \
                command_unknown_there(a.name, args) and update_offered(
                    a.name, f"{printable(a.name)}: its sandbox-ai does not know `sandbox-ai "
                            f"{printable(LOG.command_line(args))}` yet", fix=fix_given or None):
            # (an older sandbox-ai there: its update offered, then the same command - r8 C8-2, the raw usage text)
            status = ran_there(alone, args)
        elif status not in (0, 130) and a.name != LOCAL:  # (what the start named and the host lacks: its refusal)
            if secrets_brought(a.name, args) and tunnel is None and not console:
                status = ran_there(alone, args)  # (the host keeps them now: the same start again)
    if status not in (0, 255) and json_asked(args) and not getattr(ran_there, "answered", True) and \
            not getattr(ran_there, "said", True):
        # (a --json command there that gave no answer of its own - a sandbox-ai there before 0.2.92: the dispatcher's
        # shared answer says what failed, never an empty error - review 0.2.92 cli r3)
        print(f"sandbox-ai hosts run: {printable(a.name)}: sandbox-ai {printable(LOG.command_line(args))} gave no "
              f"answer there (exit status {status}; its message is above)", file=sys.stderr)
    return status


def json_asked(args):
    """Whether the command ARGS run on a host was given --json (-j, --json=...) among its own words (before a "--")."""
    words = args[:args.index("--")] if "--" in args else args
    return any(word in ("--json", "-j") or str(word).startswith("--json=") for word in words)


def ran_there(command, args, shared=None, alone=None):
    """The exit status of COMMAND (`hosts run`'s ssh, or this machine's sandbox-ai) for the words ARGS, its output to
    this terminal. For a --json command (json_asked) its standard output is passed on through sys.stdout as it comes,
    so that the dispatcher knows the host's answer and adds none of its own (main.Written; before, a failing command
    there printed its answer and then this side's {"ok": false, "error": ""} - two documents, review 0.2.92 cli r3);
    ran_there.answered says whether any came. SHARED: (entry, control socket) of the host's shared connection that
    COMMAND goes through (live_master), ALONE the same command on a connection of its own: run once more when the
    master took no session (nothing reached the host: passed_on.refused), as run() does; a command that may have run
    is never run twice."""
    ran_there.answered = ran_there.said = True
    if shared is None and not json_asked(args):
        return subprocess.run(command).returncode
    # (its standard output and error both through this process: main sees the host's answer, and from an older host
    # that printed none, its error words for this machine's answer - review 0.2.92 hosts r3)
    status = passed_on(command) if shared is None else passed_on(command, binary=not json_asked(args), shared=True)
    ran_there.answered, ran_there.said = passed_on.answered, passed_on.said
    if shared is None:
        return status
    entry, control = shared
    refused = passed_on.refused
    note_carried(control, status not in (124, 127, 255) and not refused)
    if status == 255:
        # (the master may be dead - it still answers -O check: it takes no new sessions, the next command makes a
        # new one; the commands running through it go on)
        stop_master(entry, control, how="stop")
        if refused and not passed_on.answered and not passed_on.other and alone is not None:
            LOG.debug("hosts", f"the shared SSH connection took no session ({LOG.tail(chr(10).join(refused))}): "
                               "the command on a connection of its own")
            return ran_there(alone, args)
        for line in refused:  # (ssh's own words of why it failed: said as it said them)
            print(line, file=sys.stderr)
    elif refused:  # (ssh connected on its own after them: a connection of its own never says them)
        LOG.debug("hosts", f"the shared SSH connection took no session ({LOG.tail(chr(10).join(refused))}): ssh "
                           "connected on its own")
    return status


SERVICES_SINCE = (0, 2, 89)  # --service cap= files= filter= cmd= entrypoint=, the templates pcap and bench
SERVICE_NEW_KEYS = re.compile(r"(?:^[a-z0-9-]+:|,)(cap|files|filter|cmd|entrypoint)=")


def services_older(name, args):
    """A start ARGS whose --service values use what host NAME's sandbox-ai (known to be older than 0.2.89) lacks:
    its update offered right here (update_offered), else ValueError naming it - before the start, not as its
    parser's refusal there."""
    values = [w[len("--service="):] for w in args if w.startswith("--service=")]
    values += [args[i + 1] for i, w in enumerate(args[:-1]) if w == "--service"]
    keys = sorted({key for value in values for key in SERVICE_NEW_KEYS.findall(value)})
    templates = sorted({value.partition(":")[0] for value in values} & {"pcap", "bench"})
    version = older_than(name, SERVICES_SINCE) if keys or templates else None
    if not version:
        return
    what = " ".join(f"{key}=" for key in keys) + "".join(f" the template {template}" for template in templates)
    message = f"{printable(name)}: sandbox-ai {printable(version)} there does not know --service {what.strip()} " \
              "(0.2.89)"
    if not update_offered(name, message, again="the start goes on"):
        raise ValueError(f"{message}: update it (sandbox-ai hosts update {name})")


MODE_OPEN_SINCE = (0, 2, 91)  # the security mode open (everything allowed): --mode open, mode RUN open, its default


def names_mode_open(args):
    """ARGS (a start's, `mode RUN open`, `defaults set mode open`, a team's --member-mode) choose the security mode
    open."""
    words = [str(word) for word in args]
    if words[:1] == ["mode"] and "open" in words[1:]:
        return True
    if words[:3] == ["defaults", "set", "mode"] and words[3:4] == ["open"]:
        return True
    for index, word in enumerate(words):
        if word in ("--mode", "--mode-at-least", "-mo") and words[index + 1:index + 2] == ["open"]:
            return True
        if word in ("--mode=open", "--mode-at-least=open") or \
                (word.startswith("--member-mode=") and word.endswith("=open")):
            return True
    return False


def mode_open_older(name, args):
    """ARGS choose the security mode open on host NAME, whose sandbox-ai is known to be older than 0.2.91: its update
    offered right here (update_offered), else ValueError naming it - before the command, not as its parser's refusal
    there (remote parity: the same offer as the other new features)."""
    version = older_than(name, MODE_OPEN_SINCE) if names_mode_open(args) else None
    if not version:
        return
    message = (f"{printable(name)}: sandbox-ai {printable(version)} there does not know the security mode open "
               "(0.2.91)")
    if not update_offered(name, message, again="the command goes on"):
        raise ValueError(f"{message}: update it (sandbox-ai hosts update {name})")


def agent_commands():
    """The agents' start commands (kits.AGENTS, read from kits.py without importing it)."""
    found = re.search(r"^AGENTS = \(([^)]*)\)", (HERE / "kits.py").read_text(encoding="utf-8"), re.M)
    return tuple(re.findall(r'"([a-z0-9]+)"', found[1])) if found else ()


def skill_older(name, args, out=None):
    """ARGS start an agent on host NAME (`hosts run NAME -- AGENT ...` or `-- resume NAME ...`, as the app and the web
    run a start there) and NAME's sandbox-ai is older than this one: its sandbox gets the sandbox-ai skill (and the
    features) of that version, not of this machine's - said in one line, and its update offered right here
    (update_offered: asked once on a terminal, --fix: done); declined or nobody to ask, the start goes on (skill
    audit 2026-12-29: an older host's agents were told of commands as that version had them, unsaid). True: updated."""
    words = [str(word) for word in args]
    if name == LOCAL or not words or (words[0] not in agent_commands() and words[0] != "resume"):
        return False
    here = module_version()
    version = older_than(name, version_key(here) or (0, 0, 0), verify=True)
    if not version:
        return False
    message = (f"{printable(name)}: sandbox-ai {printable(version)} there is older than this machine's {printable(here)}: "
               f"the sandbox gets the sandbox-ai skill and the features of {printable(version)}")
    if FIXES().on_terminal() or FIXES().assumed():  # (it says MESSAGE first, then asks; declined: said, goes on)
        return update_offered(name, message, again="the start goes on")
    (out or (lambda text: print(text, file=sys.stderr)))(f"sandbox-ai hosts: {message} (its update: sandbox-ai hosts "
                                                          f"update {name})")
    return False


_via_host = None


def via_host():
    """via_host.py: what a host's sandbox-ai says for the machine that typed `hosts run`."""
    global _via_host
    if _via_host is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_via_host_for_hosts", HERE / "via_host.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        _via_host = loaded  # (published once it ran: another thread never sees it half loaded)
    return _via_host


def fix_option(words):
    """(whether --fix stands among the words between `hosts run NAME` and the "--", the words without it): the
    connection's fix without asking first, as `hosts test NAME --fix` (dead-end audit r4, Q11). Only among hosts
    run's own options: argparse takes the "--" right after NAME away, so in `hosts run nas -- claude --fix -- -p hi`
    the "--" is the command's own and its --fix the command's (before, it was taken here and the start ran there
    without it - review 0.2.92 hosts r2)."""
    index = 0
    while index < len(words) and words[index] != "--":
        word = words[index]
        if word in ("--send-file", "--llm-tunnel"):
            index += 2
        elif word in ("--fix", "--web-tunnel", "--artex-tunnel") or word.startswith(("--send-file=", "--llm-tunnel=")):
            index += 1
        else:
            return False, list(words)  # (the command's own words)
    end = index if index < len(words) else 0  # (no "--": nothing of hosts run's own)
    if "--fix" not in words[:end]:
        return False, list(words)
    return True, [word for word in words[:end] if word != "--fix"] + list(words[end:])


def json_words(args):
    """Whether the sandbox-ai words ARGS run on a host give --json (-j, --json=...) before an agent's "--" (as
    main.json_wanted reads a command's own words)."""
    words = [str(word) for word in args]
    words = words[:words.index("--")] if "--" in words else words
    return any(word in ("--json", "-j") or word.startswith("--json=") for word in words)


# The beginnings of what ssh itself says when a shared connection took no session (MUX_REFUSED), and of its note of a
# host key learnt: a first line of standard error that may be one of them is held until its end (passed_on, SHARED).
MUX_SAID = ("mux_client_", "muxclient", "mux_master", "Control socket connect(", "ControlSocket ",
            "Session open refused by peer", "master refused", "master is not running", "Warning: Permanently added")


def passed_on(command, stdin=None, binary=False, shared=False):
    """The exit status of COMMAND (ssh to a host running a --json command), its standard output and error written
    on through this process's sys.stdout and sys.stderr as they come: main sees the host's own answer (no second
    {"ok": false} after it) and, from an older host that printed none, its error words for this machine's answer.
    Before, the host's output went past both (review 0.2.92 hosts r3). BINARY: byte for byte (straight to the
    streams' descriptors: an archive, any bytes; a reader that went away ends ssh as it would without this process
    between). SHARED (COMMAND goes through a shared connection): ssh's own lines at the start of standard error that
    the master took no session (MUX_REFUSED) are held back - passed_on.refused; passed_on.other: anything else came on
    standard error."""
    import codecs
    import selectors
    process = subprocess.Popen(command, stdin=stdin, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    passed_on.answered = passed_on.said = passed_on.other = False
    passed_on.refused = []

    def writer(stream):
        decoder = codecs.getincrementaldecoder("utf-8")("replace")
        try:
            fd = stream.fileno() if binary else None
        except (AttributeError, OSError, ValueError):  # (no descriptor of its own - a test's: as text)
            fd = None

        def write(data):
            if fd is not None:
                stream.flush()
                view = memoryview(data)
                while view:
                    view = view[os.write(fd, view):]
                return bool(data)
            text = decoder.decode(data, final=not data)
            if text:
                stream.write(text)
                stream.flush()
            return bool(text)
        return write
    out, err = process.stdout.fileno(), process.stderr.fileno()
    writes = {out: writer(sys.stdout), err: writer(sys.stderr)}
    held = b"" if shared else None
    try:
        with selectors.DefaultSelector() as selector:
            for fd in writes:
                selector.register(fd, selectors.EVENT_READ)
            while selector.get_map():
                for key, _ in selector.select():
                    data = os.read(key.fd, 65536)
                    if not data:
                        selector.unregister(key.fd)
                    if key.fd == err and held is not None:
                        data, held = held_back(held + data, not data)
                    try:
                        if writes[key.fd](data):
                            if key.fd == out:
                                passed_on.answered = True
                            else:
                                passed_on.said = True
                    except BrokenPipeError:  # (its reader went away: ssh is told so, as without this process)
                        if key.fd in selector.get_map():
                            selector.unregister(key.fd)
                        (process.stdout if key.fd == out else process.stderr).close()
        return process.wait()
    except BaseException:
        process.kill()
        process.wait()
        raise
    finally:
        process.stdout.close()
        process.stderr.close()


def held_back(held, ended):
    """(what of HELD - the start of a command's standard error through a shared connection - is written on now, what
    is still held, or None once nothing is): ssh's own lines that the master took no session (MUX_REFUSED) are kept
    in passed_on.refused, not written; a first line that may be one is held until its end (ENDED: no more comes)."""
    written = b""
    while True:
        line, newline, rest = held.partition(b"\n")
        text = line.decode("utf-8", "replace").strip()
        if not newline:
            if not ended and len(held) < 4096 and any(said.startswith(text) or text.startswith(said)
                                                     for said in MUX_SAID):
                return written, held
            break
        if not text or text.startswith("Warning: Permanently added"):
            written, held = written + line + newline, rest
        elif MUX_REFUSED.fullmatch(text):
            passed_on.refused.append(text)
            held = rest
        else:
            break
    passed_on.other = passed_on.other or bool(held.strip())
    return written + held, None


REACHING = []  # the hosts whose connection is being fixed just now (run_reached: never from within its own fix)


def run_reached(name, args, **kwargs):
    """run(NAME, ARGS, ...) for a command that talks to a host - a session's copy or move, the presets, secrets or
    logins of a host, `mcp copy` -, with what keeps the host from answering fixed on the way: after exit status 255
    (SSH itself) or 126/127 (no sandbox-ai there) reached_again asks once on a terminal (with the command's --fix:
    not asked) - the key, a changed host key, the install - and the command is run again; it ran never before (the
    host did not answer it). One helper for every such command (dead-end audit r4, Q5): a listing that asks many
    hosts keeps run()."""
    result = run(name, args, **kwargs)
    if name == LOCAL or result[0] not in (255, 126, 127) or name in REACHING or kwargs.get("runner") or not (
            FIXES().on_terminal() or FIXES().assumed()):
        return result
    REACHING.append(name)
    try:
        again = reached_again(name, result[0])
    finally:
        REACHING.remove(name)
    return run(name, args, **kwargs) if again else result


def browse_host(name, path="", files=False, hidden=False):
    """The folder PATH ("": the SSH user's HOME) on host NAME for a chooser of a path there (`hosts ls`, the web's
    chooser): what its own `sandbox-ai folder browse --json` answers (folders.browse), with "host". A sandbox-ai
    there older than 0.2.91 answers with its folder listing of `session import --place` instead (0.2.86 on: folders
    only, "older": true). ValueError in words when the host did not answer - what fixes it named
    (run_reached offers it on a terminal first)."""
    path = str(path or "").strip()
    if path and (not (path.startswith("/") or path == "~" or path.startswith("~/"))
                 or any(c in path for c in "\0\n\r")):
        raise ValueError(f"{printable(path)}: give an absolute path on {printable(name)} (or ~/...)")
    if name == LOCAL:
        found = sibling("folders").browse(path, files=files, hidden=hidden)
        return {"host": name, **found}
    if name not in load():
        raise ValueError(f"no host {printable(name)}; see: sandbox-ai hosts list")
    args = ["folder", "browse", "--json", *(["--files"] if files else []), *(["--hidden"] if hidden else []),
            *(["--", path] if path else [])]
    status, out, err = run_reached(name, args, timeout=90)
    if status == 2 and re.search(r"invalid choice|unrecognized arguments", str(err or "")):
        # (an older sandbox-ai there: its listing of a place, names of folders only)
        status, out, err = run_reached(name, ["session", "import", "-", "--place", "--json"], timeout=90,
                                       input=json.dumps({"folders": [], "list": path if path.startswith("/") else ""}))
        seen = None
        if status == 0:
            try:
                seen = sibling("transfer_folders").listing_of(json.loads(out))
            except (ValueError, RecursionError):
                seen = None
        if seen is not None:
            return {"host": name, "path": seen["path"], "home": None, "parent": seen["parent"],
                    "entries": [{"name": folder, "kind": "dir", "size": None} for folder in seen["folders"]],
                    "more": seen["more"], "hidden": 0, "problem": seen["problem"], "older": True}
        if status == 0:
            # (older than 0.2.86: its own signed update offered right here, then the listing - dead-end round R04)
            message = f"{printable(name)}: its sandbox-ai is too old to list its folders"
            if update_offered(name, message, again="the listing goes on"):
                return browse_host(name, path, files=files, hidden=hidden)
            raise ValueError(f"{message}: update it (sandbox-ai hosts update {name})")
    if status != 0:
        _, text = ssh_failure(name, status, out, err)
        if status in (255, 126, 127, 124):
            raise ValueError(f"{printable(name)}: {text} - sandbox-ai hosts test {name} --fix fixes what it can")
        raise ValueError(f"{printable(name)}: {text}")
    try:
        found = json.loads(out)
    except (ValueError, RecursionError):
        found = None
    if not isinstance(found, dict) or not isinstance(found.get("entries"), list):
        raise ValueError(f"{printable(name)}: its answer is no listing: {printable(str(out)[:200])}")
    return {**found, "host": name}


def reached_again(name, status, text="", fix=False):
    """After `hosts run NAME -- ...` ended with STATUS 255 (SSH itself) or 126/127 (no sandbox-ai there): what kept
    the host from answering, said in one line and fixed as `hosts test` fixes it (tested: a changed host key looked
    at and trusted, this machine's key unlocked or put there, sandbox-ai installed there - asked once on a terminal).
    True when the host answers now: the caller runs the command again. Without a terminal the line names the one
    command that fixes it from here; a host that is just unreachable is said so, on the terminal (it was only in the
    log: live audit r3, R8; C4)."""
    say = lambda line: print(line, file=sys.stderr)  # noqa: E731
    result = test(name)
    if result["ssh"]:
        return False  # (the host answers: the status was the command's own)
    item = ssh_fix(name, result.get("problem"), result["error"])
    if item is None:
        if status == 255:
            say(f"sandbox-ai hosts: {printable(name)} did not answer over SSH: {printable(result['error'] or '')} - "
                f"sandbox-ai hosts test {name} checks it again")
        return False
    fix = bool(fix) or FIXES().assumed()  # (--fix: `hosts run NAME --fix -- ...`, or the command's own)
    if not FIXES().on_terminal() and not fix:
        say(f"sandbox-ai hosts: {printable(result['error'] or '')}: sandbox-ai hosts test {name} --fix fixes it (on "
            "a terminal it asks first), then run this again")
        return False
    try:
        return bool(tested(name, say, fix=fix)["ssh"])
    except ValueError as exc:  # (declined, or the fix failed: said with its line)
        say(str(exc))
        return False


# The tools install.sh needs on a host (PROBE), by the package of each package manager.
TOOL_PACKAGES = {"bash": "bash", "tar": "tar", "gzip": "gzip", "python3": {"pacman": "python", "default": "python3"}}


def tools_there(name, missing, read=None):
    """The tools MISSING on host NAME (hosts install: bash, tar, gzip, python3) installed there by its own package
    manager (read from its /etc/os-release, a Mac's Homebrew; with sudo when its SSH user is no root - sudo asks
    there), after one question here naming the command (dead-end round 9: "install them there first" was all it
    said). True when it ran well; False without a terminal, a manager that is not known, or declined."""
    if not FIXES().on_terminal():
        return False
    entry = load().get(name)
    status, out, _ = remote_shell(entry, 'cat /etc/os-release 2>/dev/null; printf "uname=%s\\nuid=%s\\n" '
                                         '"$(uname -s)" "$(id -u)"', timeout=60)
    text = out.decode("utf-8", "replace") if status == 0 else ""
    ids = [word for line in text.splitlines() if line.split("=", 1)[0] in ("ID", "ID_LIKE")
           for word in line.split("=", 1)[1].strip().strip("\"'").lower().split()]
    managers = (*hostinit_module().MANAGERS, ("brew", (), ["brew", "install"]))
    words = ["brew", "install"] if "uname=Darwin" in text.splitlines() else next(
        (words for manager, families, words in managers if any(family in one for one in ids for family in families)),
        None)  # (a Mac: Homebrew as its user, never sudo)
    if not words:
        return False
    manager = next(manager for manager, _, found in managers if found == words)
    packages = [package.get(manager, package["default"]) if isinstance(package, dict) else package
                for package in (TOOL_PACKAGES[tool] for tool in missing)]
    command = [*(words[1:] if "uid=0" in text.splitlines() and words[0] == "sudo" else words), *packages]
    if FIXES().answer(f"{printable(name)} lacks {', '.join(missing)}: install them there now ({shlex.join(command)})? "
                      "[Y/n]", read) not in FIXES().YES[:5]:
        return False
    # (brew's folders: a shell over SSH is no login shell and lacks them)
    path = 'PATH="$PATH:/opt/homebrew/bin:/usr/local/bin" ' if manager == "brew" else ""
    return remote_shell(entry, path + shlex.join(command), tty=True)[0] == 0


def hostinit_module():
    """hostinit.py: the package managers (MANAGERS) a host's tools are installed with."""
    return sibling("hostinit")


def other_way(result, a, out):
    """After host RESULT's update failed because root's installation was met without sudo (needs_sudo): asked once
    on a terminal and done with sudo, RESULT updated (dead-end round 9: the web had a button, `hosts update` only the
    line; this machine's copy is update_fix_offered's). Nothing without a terminal: the line with --sudo stays."""
    name, error = result.get("name"), str(result.get("error") or "")
    if name == LOCAL or not error or result.get("after") or not FIXES().on_terminal():
        return
    if not result.get("needs_sudo") or a.from_here:
        return  # (no published release, an installer too old: update_fix_offered's "from-here")
    what, way = f"update it with sudo on {printable(name)}", {"sudo": True}
    if FIXES().answer(f"{what} now? [Y/n]") not in FIXES().YES[:5]:
        return
    try:
        again = update(name, None if way.get("from_here") else a.release, way.get("sudo", a.sudo),
                       from_here=bool(way.get("from_here")),
                       installation_=None if a.installation == "all" else a.installation)
    except (OSError, ValueError) as exc:
        again = {"error": printable(exc)}
    result.update(again)
    for line in update_lines(result):
        out(line)


def mode_again(result, a):
    """Host RESULT's update mode, set: a sandbox-ai there too old for it gets its own signed update offered first
    (update_offered: asked once on a terminal, --fix without asking), then the mode again."""
    if result.get("error") and "has no update mode yet" in str(result["error"]) and \
            update_offered(result["name"], result["error"], again="set its update mode"):
        return update_mode(result["name"], a.mode, a.at)
    if result.get("error") and "What fixes it (copy these lines)" in str(result["error"]):
        # (the mode is set there, its timer waits for a fix of root's - no systemd session of the user: the linger
        # fix: the mode set again there in this terminal, where that host asks for it and sudo for the password,
        # then its state read again - dead-end round R23: the block was said as one line to copy)
        name = result["name"]
        words = ["update", "mode", a.mode, *(["--at", a.at] if a.at else [])]
        command = ["sandbox-ai", *words] if name == LOCAL else ["sandbox-ai", "hosts", "run", name, "--", *words]
        if FIXES().next_offered(f"make the update timer of {printable(name)}", command) == 0:
            return update_mode(name, a.mode, a.at)
    return result


def doctor_offered(name, result):
    """After `hosts test NAME` (or `hosts add` on a terminal) listed what the host's doctor warns of: when one of it
    has a fix, its doctor offered there - in this terminal, where it asks about each (dead-end round 9: the
    warnings were listed with nothing to do about them). Its exit status; None when nothing was asked."""
    if not FIXES().on_terminal() or not result.get("ssh") or not any(
            isinstance(check_, dict) and check_.get("status") in ("warn", "fail") and
            isinstance(check_.get("fix"), dict) and check_["fix"].get("verdict") == "offered"
            for check_ in result.get("doctor") or []):
        return None
    command = ["sandbox-ai", "doctor"] if name == LOCAL else ["sandbox-ai", "hosts", "run", name, "--", "doctor"]
    return FIXES().next_offered(f"fix what the doctor of {printable(name)} found", command)


def listed_fixed(found, out):
    """After `hosts list` on a terminal: each host that did not answer for a reason sandbox-ai can fix (a changed
    host key, a refused key, no sandbox-ai there: ssh_fix) tested right here - it asks once, then fixes it (dead-end
    round 9: the line named `hosts test NAME` to copy)."""
    if not FIXES().on_terminal():
        return
    for entry in found:
        info = entry.get("sandbox_ai") or {}
        if entry.get("kind") != "ssh" or info.get("version") or \
                ssh_fix(entry["name"], info.get("problem"), info.get("error") or "") is None:
            continue
        try:
            test_said(entry["name"], tested(entry["name"], out), out)
        except ValueError as exc:  # (declined, or the fix failed: said with its line)
            out(str(exc))


def textout():
    """textout.py beside this file (aligned tables, state colours only for a terminal): the one copy of this process."""
    loaded = sys.modules.get("sandbox_ai_textout")
    if loaded is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_textout", HERE / "textout.py")
        made = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(made)
        loaded = sys.modules.setdefault("sandbox_ai_textout", made)
    return loaded


def sibling(name):
    """sandbox-ai's NAME.py, loaded by path (a module of its own for the caller)."""
    spec = importlib.util.spec_from_file_location(f"sandbox_ai_{name}_for_hosts_run", HERE / f"{name}.py")
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


def missing_secrets(name, args, here=None, there=None, via=None):
    """[(secret, what names it, whether this machine keeps it)] of the secrets a start of ARGS names that host NAME has
    none of (credrefs.start_secrets, the records as NAME lists them; `secrets list` there, names only). HERE: the
    names this machine keeps (default: its secret store's); THERE: the names NAME keeps (default: asked). VIA: run()
    or what stands in for it (a session copy's own). An empty list for anything that cannot be read: what is said
    from it is a note, the launcher there has the last word."""
    credrefs = sibling("credrefs")
    via = via or run
    cache = {}

    def as_json(command):
        status, out, err = via(name, list(command), timeout=60)
        try:
            return json.loads(out)
        except (ValueError, RecursionError):
            raise ValueError(f"{name}: sandbox-ai {' '.join(command[:2])}: exit status {status}") from None

    def listing(*command):
        if command not in cache:
            cache[command] = as_json(command)
        return cache[command]

    def by(command, key):
        return lambda wanted: next((entry for entry in listing(*command) if isinstance(entry, dict)
                                    and entry.get(key) == wanted), None) if isinstance(listing(*command), list) else None
    named = credrefs.start_secrets(
        list(args), endpoint=by(("llm", "list", "--json"), "name"),
        profile=lambda wanted: as_json(["vpn", "show", wanted, "--json"]),
        identity=lambda wanted: (listing("identities", "list", "--json") or {}).get(wanted),
        publish=by(("publish-logins", "list", "--json"), "kind"), ssh_key=by(("ssh-keys", "list", "--json"), "name"))
    if not named:
        return []
    secret_store = sibling("secret_store")
    if there is None:
        there = secret_store.remote_names(type("Hosts", (), {"run": staticmethod(via)}), name)
    if here is None:
        here = secret_store.kept_names()
    return [(secret, what, secret in here) for secret, what in named if secret not in there]


# --- what another host lacks for a start, made ON that host (dead-end audit r2, C3/C13) ---------------------------
# A start, a session copy or a move to a host was refused with that host's own words ("not built on this host:
# sandbox-ai build claude") - typed here, they act on the wrong machine. The host's own plan (AGENT --fix-plan there)
# is listed as "on HOST", asked about once, and each fix runs there (sandbox-ai hosts run HOST -- ...).

THERE_KINDS = ("image", "variant", "service", "toolchain", "identity", "vpn", "llm", "mcp-image", "mcp", "mcp-update",
               "mcp-network", "kit", "host", "secret", "publish", "plugin", "login", "tool")
PLAN_SECONDS = 180


def there_fix(name, item):
    """ITEM (a fix of host NAME's own plan: untrusted words of that host) as a fix done from here: its sandbox-ai
    commands (fixes.COMMANDS only) run on NAME (hosts run NAME -- ...), what it lacks said as "on NAME"; anything
    else that host names - its package manager's line - is never a command for this machine: named for that host,
    yours to do there. None for what is not a fix of the host (a change of the start's options, a folder)."""
    fixes = FIXES()
    if not isinstance(item, dict) or item.get("options") or item.get("kind") not in THERE_KINDS:
        return None
    commands = item.get("commands") if isinstance(item.get("commands"), list) else []
    commands = [[str(word) for word in command] for command in commands if isinstance(command, list) and command]
    own = bool(commands) and all(command[0] == "sandbox-ai" and len(command) > 1 and command[1] in fixes.COMMANDS
                                 for command in commands)
    text = lambda key: printable(str(item.get(key) or ""))  # noqa: E731
    missing = f"on {printable(name)}: " + text("missing").replace(" on this host", "").replace(" this host", " it")
    common = dict(duration=text("duration"), unsigned=bool(item.get("unsigned")), security=text("security"),
                  network=bool(item.get("network")), needed=item.get("needed") is not False,
                  choice=text("choice"), ident=text("id") or None, terms=text("terms"))
    if item.get("verdict") == "offered" and own:
        return fixes.fix(item["kind"], text("name"), missing, text("title"),
                         [["sandbox-ai", "hosts", "run", name, "--", *command[1:]] for command in commands],
                         terminal=bool(item.get("terminal")), **common)
    said = " && ".join(printable(shlex.join(command)) for command in commands)
    title = f"on {printable(name)}: " + (said or text("title"))
    if item.get("verdict") == "refused":
        return fixes.fix(item["kind"], text("name"), missing, title, refused=text("why") or "refused there", **common)
    return fixes.fix(item["kind"], text("name"), missing, title,
                     manual=f"yours to do on {printable(name)}" + (f": {text('why')}" if text("why") else ""), **common)


def refusal_fixes(stdout):
    """The fixes a refused dry run printed on its standard output (the launcher's {"refused", "fixes"} line: the
    refusal's own fixes), [] when it printed none: a refusal nothing of sandbox-ai's lifts."""
    for line in reversed(str(stdout or "").strip().splitlines()[-3:]):
        try:
            found = json.loads(line)
        except (ValueError, RecursionError):
            continue
        if isinstance(found, dict) and isinstance(found.get("fixes"), list) and "refused" in found:
            return [item for item in found["fixes"] if isinstance(item, dict)]
    return []


def there_plan(name, start, via=None, dry_run=None):
    """(fixes, mode) of what the start START (the agent and its options) lacks on host NAME - only where its dry run
    there is refused (DRY_RUN: that dry run's standard output where the caller ran it; else it runs here): then the
    host's own --fix-plan over VIA (run's form), everything it lacks at once, each fix as there_fix makes it. ([],
    None) for a start that host refuses for another reason (its refusal names no fixes and its plan nothing the
    start needs), or when it gave no plan (an older sandbox-ai): its refusal is said as before."""
    via = via or run
    try:
        if dry_run is None:
            status, dry_run, _ = via(name, [start[0], "--dry-run", *start[1:]], timeout=PLAN_SECONDS)
            if status == 0:
                return [], None
        # (a refusal that names no fixes - "Unknown MCP server" is refused where the options are read, before the
        # launcher's refusal line - is asked for the plan too: it counts only when it names what the start needs)
        named = bool(refusal_fixes(dry_run))
        status, out, _ = via(name, [start[0], "--fix-plan", *start[1:]], timeout=PLAN_SECONDS)
        plan = json.loads(out) if status == 0 else None
    except (ValueError, RecursionError, OSError):
        plan = None
    if not isinstance(plan, dict) or not isinstance(plan.get("fixes"), list):
        return [], None
    found = [fix for fix in (there_fix(name, item) for item in plan["fixes"]) if fix is not None]
    if not named and not any(fix.get("needed") and fix.get("verdict") == "offered" for fix in found):
        return [], None
    mode = plan.get("mode")
    return found, mode if isinstance(mode, str) else None


def secret_fixes(name, missing, source=None):
    """The fixes for the secrets MISSING (missing_secrets) on host NAME: one this machine keeps is sent there - asked
    on its own, No first, never by --fix: its value is kept on that host from then on; one nobody keeps is typed in
    this terminal and kept there. SOURCE: the host that keeps them instead of this machine (a relayed session copy:
    MISSING's "kept" is that host's) - sent from there (secrets send --from: a pipe of this machine)."""
    fixes, found = FIXES(), []
    for secret, what, kept in missing:
        lacking = f"{printable(name)} keeps no secret {secret} ({what})"
        if kept:
            found.append(fixes.fix("secret", secret, lacking,
                                   f"send {printable(source)}'s there" if source else "send this machine's there",
                                   [["sandbox-ai", "secrets", "send", secret, name,
                                     *(["--from", source] if source else []), "--yes"]], duration="seconds",
                                   # (on the terminal: the send asks for and sets what it meets on the way - a
                                   # locked store where the secret is, no primary password where it goes)
                                   choice=f"secret:{secret}", terminal=True,
                                   security="its value goes over SSH into that host's secret store and is kept "
                                            "there: whoever controls that host can use it"))
        else:
            found.append(fixes.fix("secret", secret, lacking + "; neither does this machine",
                                   "keep it there now: its value is asked in this terminal, never shown",
                                   [["sandbox-ai", "hosts", "run", name, "--", "secrets", "set", secret]],
                                   terminal=True, duration="seconds"))
    return found


def fix_there(name, message, fixes, mode=None, fix=False, again="run it again", flag="--fix", terminal=None,
              read=None, run_command=None, about=None):
    """What host NAME lacks (FIXES: there_plan's, secret_fixes') asked about once on a terminal and done - there, or
    from here to there - as a start's own (fixes.resolve; FIX: without asking, never a choice). The ids done, [] when
    nothing of FIXES is sandbox-ai's to do (the caller says the host's refusal); ValueError: declined, no terminal,
    or a fix failed - MESSAGE with the commands, each one right for this machine."""
    if not any(item["verdict"] == "offered" and item["needed"] for item in fixes):
        if any(item["needed"] for item in fixes):
            raise ValueError(FIXES().refusal(message, FIXES().judge(fixes, mode or "medium"), flag=None, again=again))
        return []
    return FIXES().resolve(message, fixes, mode=mode or "medium", fix_all=fix, terminal=terminal, read=read,
                           printable=printable, about=about or f"the start on {printable(name)}", again=again,
                           flag=flag,
                           **({"run_command": run_command} if run_command else {}))


UPDATING = []  # the hosts whose update is being offered (update_offered): never offered inside itself


def update_offered(name, message, again="run it again", terminal=None, read=None, run_command=None, fix=None):
    """Host NAME's sandbox-ai is too old for a command (MESSAGE: its refusal, said first): its own signed update,
    `sandbox-ai hosts update NAME`, offered right there - asked once on a terminal, done without asking with the
    command's --fix (fixes.assumed) - as run_reached fixes a host that does not answer. True: updated, the caller
    runs its command again. False: this machine, nobody to ask, declined, or the update failed (said) - the
    caller's refusal with the command stands (dead-end audit r5, T7b: before, only the line to copy)."""
    if name == LOCAL or name in UPDATING:
        return False
    asked = FIXES().on_terminal() if terminal is None else terminal
    fix = FIXES().assumed() if fix is None else fix
    if not (asked or fix):
        return False
    there = printable(name)
    item = FIXES().fix("host", f"update-{name}", f"on {there}: its sandbox-ai is older than this command needs",
                       f"update sandbox-ai on {there} (its own signed update)",
                       [["sandbox-ai", "hosts", "update", name]], duration="a minute or two")
    UPDATING.append(name)
    try:
        return bool(fix_there(name, message, [item], fix=fix, again=again, terminal=asked, read=read,
                              run_command=run_command, about=there))
    except ValueError as exc:
        print(f"sandbox-ai hosts: {printable(str(exc).splitlines()[-1] if str(exc) else '')}", file=sys.stderr)
        return False
    finally:
        UPDATING.remove(name)


# What a sandbox-ai says of a command or an option it does not know (its exit status 2): argparse's, and main's for a
# command word ("sandbox-ai: unknown command 'toolchain'"). Only the words: whether the host is older is its version's
# to say (too_old_there).
TOO_OLD_SAID = ("invalid choice: ", "unrecognized arguments: ", "unknown command ")


def too_old_answer(status, out, err):
    """True when (STATUS, OUT, ERR), a host's answer, is in the words of a sandbox-ai's refusal of a command or option
    it lacks - not yet that the host is older (a typo is refused in the same words): too_old_there."""
    said = f"{err or ''}\n{out or ''}"
    return status == 2 and any(text in said for text in TOO_OLD_SAID)


def older_there(name, path=None, command=None):
    """Host NAME's sandbox-ai is older than this one: its version asked now (ask_version with refresh - one short SSH
    command; a host updated since its last status is no older one), else the one its last status kept; True when
    neither is known (an answer in an older sandbox-ai's words and nothing to compare it with: its update is what
    helps). This machine: False. COMMAND: ask_version's (tests)."""
    if name == LOCAL:
        return False
    _, key = ask_version(name, path, command or (lambda host, args, timeout: run_reached(host, args, timeout=timeout,
                                                                                         path=path)), refresh=True)
    here = version_key(module_version())
    return key is None or here is None or key < here


def too_old_there(name, status, out, err, path=None, command=None):
    """True when (STATUS, OUT, ERR), host NAME's answer, refuses a command or option in a sandbox-ai's words
    (too_old_answer) AND that sandbox-ai is older than this one (older_there: its version, never the wording - weekly
    review 2026-12-27, B2: a host of the same or a newer version that refused a typo was offered an update, and
    main's "unknown command" of an older one was never one). The one recogniser of every command that asks a host
    (tests/test_weekly_r1a_hosts.py scans for others)."""
    return name != LOCAL and too_old_answer(status, out, err) and older_there(name, path, command)


def too_old_error(name, text):
    """ValueError TEXT for host NAME's sandbox-ai that is too old (declined or nobody to ask): code host-too-old with
    the host (for --json and the web: its update, offered there), the line it names for a human."""
    error = ValueError(text)
    error.code, error.params = "host-too-old", {"host": name}
    return error


def run_updated(name, args, message=None, again="run it again", **kwargs):
    """run_reached(NAME, ARGS, ...); an answer of a sandbox-ai there too old for ARGS (too_old_answer) gets its update
    offered (update_offered: asked once on a terminal, --fix: done) and ARGS once more - the one helper of every
    command that asks a host (dead-end audit r8, C8-4: each said only "update it (sandbox-ai hosts update HOST)")."""
    result = run_reached(name, args, **kwargs)
    if name != LOCAL and not kwargs.get("runner") and too_old_there(name, *result[:3]) and update_offered(
            name, message or f"{printable(name)}: its sandbox-ai does not know `sandbox-ai "
                              f"{printable(' '.join(word for word in args[:2] if not word.startswith('-')))}` yet",
            again=again):
        result = run_reached(name, args, **kwargs)
    return result


def command_unknown_there(name, args, runner=None):
    """True when host NAME's sandbox-ai does not know the command of ARGS (its leading words) or one of its long
    options: its own --help of those words says so (argparse's invalid choice, or an option it does not list). For
    `hosts run`, whose answer went to the terminal unread."""
    words = []
    for word in args:
        if word.startswith("-"):
            break
        words.append(word)
    if not words:
        return False
    status, out, err = (runner or run)(name, [*words[:3], "--help"], timeout=30)
    if too_old_answer(status, out, err):  # (a command word it lacks: argparse's invalid choice, main's unknown command)
        return older_there(name)
    if status != 0:
        return False
    given = []
    for word in args[len(words):]:
        if word == "--":
            break
        if word.startswith("--"):
            given.append(word.split("=", 1)[0])
    return any(option not in out for option in given) and older_there(name)


def secrets_brought(name, args, terminal=None, read=None, run_command=None):
    """After a start of ARGS on host NAME that did not end well: the secrets it names that NAME keeps none of
    (missing_secrets). On a terminal they are offered (secret_fixes: sent after a yes of its own, or typed and kept
    there) - True when the host keeps them all now: the start is run again. Else the note with what brings each
    (secrets_note) and False."""
    try:
        missing = missing_secrets(name, args)
    except Exception as exc:  # noqa: BLE001 - only a note
        LOG.debug("hosts", f"{name}: the secrets of the start were not looked at: {printable(exc)}")
        return False
    if not missing:
        return False
    if not (FIXES().on_terminal() if terminal is None else terminal):
        secrets_note(name, args, missing=missing)
        return False
    try:
        fix_there(name, f"{printable(name)} keeps no secret this start names", secret_fixes(name, missing),
                  again="start it again", flag=None, terminal=True, read=read, run_command=run_command)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return False
    return True


def secrets_note(name, args, out=None, missing=None):
    """After a start of ARGS on host NAME that did not end well: what it names that NAME keeps no secret of, said with the
    line that sends this machine's (sandbox-ai secrets send SECRET NAME - asked there, its value over SSH, never shown).
    Names only. Nothing when it cannot be read or nothing is missing. Returns the lines."""
    try:
        missing = missing_secrets(name, args) if missing is None else missing
    except Exception as exc:  # noqa: BLE001 - only a note
        LOG.debug("hosts", f"{name}: the secrets of the start were not looked at: {printable(exc)}")
        return []
    lines = []
    for secret, what, kept in missing:
        lines.append(f"note: {name} keeps no secret {secret} ({what}); " + (
            f"this machine does: sandbox-ai secrets send {secret} {name}" if kept else
            f"neither does this machine: sandbox-ai secrets set {secret} (here) or on {name}: sandbox-ai hosts run "
            f"{name} -- secrets set {secret}"))
    for line in lines:
        (out or (lambda text: print(text, file=sys.stderr)))(line)
    return lines


def tunnel_option(words):
    """(mode, the rest) of the words after `hosts run NAME`: a leading --llm-tunnel yes|no|ask (or =VALUE) is the
    question about a tunnel to the start's --llm server, answered; "ask" without it. The rest is the start (after --)."""
    mode, words = "ask", list(words)
    while words and (words[0] == "--llm-tunnel" or words[0].startswith("--llm-tunnel=")):
        if words[0] == "--llm-tunnel":
            if len(words) < 2:
                raise ValueError("--llm-tunnel yes|no|ask")
            mode, words = words[1], words[2:]
        else:
            mode, words = words[0].partition("=")[2], words[1:]
        if mode not in ("yes", "no", "ask"):
            raise ValueError(f"--llm-tunnel is yes, no or ask: {printable(mode)!r}")
    return mode, words


def here_options(words):
    """((the PATH of --send-file or None, whether --web-tunnel was given), the rest) of the words after `hosts run
    NAME`: both among the leading options (before the command's own words), in any order with the tunnels' own."""
    words, send, web, index = list(words), None, False, 0
    while index < len(words):
        word = words[index]
        if word == "--web-tunnel":
            web = True
            del words[index]
        elif word == "--send-file":
            if index + 1 >= len(words):
                raise ValueError("--send-file PATH")
            send = words[index + 1]
            del words[index:index + 2]
        elif word.startswith("--send-file="):
            send = word.partition("=")[2]
            del words[index]
        elif word == "--llm-tunnel":
            index += 2
        elif word == "--artex-tunnel" or word.startswith("--llm-tunnel="):
            index += 1
        else:
            break
    return (send, web), words


def send_file_script(entry, args, source, token=None):
    """The POSIX sh script for host ENTRY that keeps its standard input as a file of SOURCE's name in a new private
    folder there (mktemp -d, removed when the command ended), then runs `sandbox-ai ARGS` with every word of ARGS that
    names SOURCE (PATH, --option=PATH) naming that file: a regular file, as the commands that read one ask for.
    ValueError when ARGS name SOURCE nowhere."""
    import secrets
    token = token or "SANDBOXAISENT" + secrets.token_hex(8)
    kept = re.sub(r"[^A-Za-z0-9._-]", "_", os.path.basename(source))[-100:].lstrip(".-") or "file"
    sent = [token if word == source else word[:-len(source)] + token
            if word.startswith("-") and word.endswith("=" + source) else word for word in args]
    if sent == list(args):
        raise ValueError(f"--send-file {printable(source)}: the command names it nowhere (name the same PATH in ARGS)")
    inner = neutral_script(remote_command(entry, sent))
    for word in set(sent):
        if word.endswith(token):
            lead = word[:-len(token)]
            inner = inner.replace(shlex.quote(word), (shlex.quote(lead) if lead else "") + '"$d"/' + kept)
    return ('d=$(mktemp -d) || exit 1\ntrap \'rm -rf "$d"\' EXIT\ntrap \'exit 129\' HUP INT TERM\n'
            f'(umask 077; cat > "$d"/{kept}) || exit 1\n( {inner} ) </dev/null\n')


def send_file_cli(name, args, source):
    """`sandbox-ai ARGS` on host NAME with this machine's file SOURCE (send_file_script): sent over the SSH connection
    as the script's standard input. Its output goes to this terminal; its exit status. No terminal there: a command
    that asks gets no answer (give its --yes)."""
    if name == LOCAL:
        raise ValueError("--send-file: this machine reads its own files; name the file itself")
    if not os.path.isfile(source):
        raise ValueError(f"--send-file {printable(source)}: no file here (a folder is not sent)")
    entry = load().get(name)
    if entry is None:
        raise ValueError(f"no host {printable(name)}; see: sandbox-ai hosts list")
    script = send_file_script(entry, args, source)
    command = [*ssh_base(entry, False), neutral_command(script)]
    begun = time.monotonic()
    with open(source, "rb") as stream:
        status = passed_on(command, stdin=stream) if json_words(args) else \
            subprocess.run(command, stdin=stream).returncode
    LOG.log("DEBUG" if status == 0 else "INFO", "hosts",
            f"{name}: sandbox-ai {LOG.command_line(args)} with {Path(source).name} sent (hosts run, "
            f"{time.monotonic() - begun:.1f} s): exit status {status}")
    return status


WEB_LISTEN = "127.0.0.1:8443"  # webui.DEFAULT_LISTEN


def web_tunnel_cli(name, args):
    """An SSH tunnel from this computer's 127.0.0.1 to the web interface on host NAME (`sandbox-ai web serve` there:
    its loopback, ARGS: [ADDRESS:PORT] as its --listen), in the foreground until Ctrl+C. Its exit status."""
    import ipaddress
    if name == LOCAL:
        raise ValueError("--web-tunnel: this machine's web interface is on its own address and needs no tunnel")
    if len(args) > 1:
        raise ValueError("sandbox-ai hosts run NAME --web-tunnel [-- ADDRESS:PORT]")
    host, sep, port = (args[0] if args else WEB_LISTEN).rpartition(":")
    try:
        if not sep or not port.isdecimal() or not 0 < int(port) <= 65535:
            raise ValueError
        address = ipaddress.ip_address(host[1:-1] if host.startswith("[") and host.endswith("]") else host)
    except ValueError:
        raise ValueError("--web-tunnel: ADDRESS:PORT as `web serve --listen` has it, e.g. 127.0.0.1:8443") from None
    entry = load().get(name)
    if entry is None:
        raise ValueError(f"no host {printable(name)}")
    target = "127.0.0.1" if address.is_unspecified else str(address)
    target = f"[{target}]" if ":" in target else target
    local = local_port_for(int(port))
    base = list(ssh_base(entry, tty=False))
    cut = base.index("--")
    command = [*base[:cut], "-N", "-o", "ExitOnForwardFailure=yes", "-L", f"127.0.0.1:{local}:{target}:{port}",
               *base[cut:]]
    print(f"{name}'s web interface from here: https://127.0.0.1:{local}/ (Ctrl+C ends the tunnel)", file=sys.stderr,
          flush=True)
    try:
        return subprocess.run(command).returncode
    except KeyboardInterrupt:
        return 0


def artex_ssh_hint(name, port, local=None):
    """`ssh -N -L LOCAL:127.0.0.1:PORT [-p P] [-i KEY] -o UserKnownHostsFile=... USER@ADDRESS` for host NAME (its
    entry), as the app says it: the host's key checked against sandbox-ai's own known_hosts too, as ssh_base does."""
    entry = load().get(name) or {}
    words = ["ssh", "-N", "-L", f"{local or port}:127.0.0.1:{port}"]
    if str(entry.get("port", 22)) != "22":
        words += ["-p", str(entry["port"])]
    if entry.get("identity"):
        words += ["-i", str(entry["identity"])]
    if entry.get("ssh") and '"' not in str(known_hosts_file()):
        words += ["-o", f'UserKnownHostsFile="{known_hosts_file()}" "~/.ssh/known_hosts"']
    return shlex.join(words + [str(entry.get("ssh") or "USER@ADDRESS")])


def artex_start_hint(name, args):
    """What `hosts run NAME -- ... --artex` says first: the console is on NAME's loopback, and how to reach it."""
    port = artex_port_of(args)
    return (f"note: ARTEX's console will be on {name}'s 127.0.0.1:{port or 8787}"
            + ("" if port else " (or the next free port)") + ", not this computer's. From here: "
            + artex_ssh_hint(name, port or 8787) + f" - then open http://127.0.0.1:{port or 8787}. Its port and "
            f"password: sandbox-ai hosts run {name} -- artex console NAME (--artex-tunnel opens the tunnel too)")


def artex_console_hint(name, port):
    """What `hosts run NAME -- artex console` says after the console's answer: how to reach it from here."""
    return (f"note: this console is on {name}'s 127.0.0.1:{port}, not this computer's. From here: "
            f"{artex_ssh_hint(name, port)} - then open http://127.0.0.1:{port} (or: sandbox-ai hosts run {name} "
            "--artex-tunnel -- artex console RUN)")


def artex_console_tunnel(name, port):
    """An SSH tunnel from this computer's 127.0.0.1 to ARTEX's console on host NAME's 127.0.0.1:PORT, in the
    foreground until Ctrl+C (the host's own SSH settings: its key, port and known hosts). Its exit status."""
    entry = load().get(name)
    if entry is None:
        raise ValueError(f"no host {printable(name)}")
    local = local_port_for(port)
    base = list(ssh_base(entry, tty=False))
    cut = base.index("--")
    command = [*base[:cut], "-N", "-o", "ExitOnForwardFailure=yes", "-L", f"127.0.0.1:{local}:127.0.0.1:{port}",
               *base[cut:]]
    print(f"ARTEX's console from here: http://127.0.0.1:{local} (user and password above; Ctrl+C ends the tunnel)",
          file=sys.stderr, flush=True)
    try:
        return subprocess.run(command).returncode
    except KeyboardInterrupt:
        return 0


def start_tunnel(name, args, mode):
    """(ARGS to start with, the tunnel or None) for a start of ARGS on host NAME (llm_tunnel.for_start): where its --llm
    server is one NAME cannot reach and this machine can, a tunnel is made after the question (MODE), and the start
    gets --llm-via PORT. Never fails the start: what cannot be done is said, and the start goes on as it was."""
    try:
        spec = importlib.util.spec_from_file_location("sandbox_ai_llm_for_hosts_run", HERE / "llm.py")
        llm_ = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(llm_)
        return llm_.tunnel_module().for_start(name, args, mode)
    except Exception as exc:  # noqa: BLE001 - the start goes on without a tunnel
        print(f"note: no tunnel for the LLM server: {printable(exc)}", file=sys.stderr)
        LOG.warning("hosts", f"{name}: no tunnel for the start's LLM server: {printable(exc)}")
        return list(args), None


# --- what keeps a host from answering, fixed from the command line (dead-end audit r2, C2) -------------------------
# The app offers these where it shows the failure (ssh_offer.py); `hosts test` (and `hosts add` on a terminal) does
# the same: one question, the fix (fixes.py: asked, --fix, or named), then the test again.

_fixes = None
SSH_FIX_ROUNDS = 3  # (a new host: its key trusted, then this machine's key put there, then sandbox-ai installed)


def FIXES():
    """fixes.py: the fix plan every refusal shares."""
    global _fixes
    if _fixes is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_fixes_for_hosts", HERE / "fixes.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        _fixes = loaded  # (published only once loaded: another thread never sees a half-made module)
    return _fixes


def ssh_fix(name, problem, error):
    """The fix (fixes.py) for what kept host NAME from answering (PROBLEM: ssh_failure's; ERROR: its text), or None:
    a changed host key looked at and trusted, this machine's key unlocked or put there, sandbox-ai installed there."""
    if problem == "host-key-changed":
        return FIXES().fix("host", name, error, "look at the key it shows now and trust it for this host",
                           [["sandbox-ai", "hosts", "trust-key", name]], terminal=True, duration="seconds",
                           security="a changed host key can be an attack: the known and the new fingerprint are "
                                    "shown, and nothing is trusted before you say so")
    if problem == "key-refused":
        return FIXES().fix("host", name, error, "make this machine's key work there (its passphrase, or the password "
                           "there, is asked once and never kept)", [["sandbox-ai", "hosts", "key", name]],
                           terminal=True, duration="seconds")
    if problem == "not-installed":
        return FIXES().fix("host", name, error, "install this machine's sandbox-ai there",
                           [["sandbox-ai", "hosts", "install", name]], duration="a minute")
    return None


def tested(name, out, fix=False, as_json=False, terminal=None, read=None):
    """test(NAME), with what keeps the host from answering fixed on the way (ssh_fix): on a terminal asked once and
    done, with FIX (--fix) without asking, then tested again - up to SSH_FIX_ROUNDS, for a new host that lacks more
    than one thing. Without a terminal and without FIX, or declined: ValueError that names the command and --fix.
    AS_JSON: nothing is asked; the result carries "fix" (fixes.plan_json's entry) for the app and the web."""
    result = test(name)
    attempted = []
    for _round in range(SSH_FIX_ROUNDS):
        item = None if result["ssh"] else ssh_fix(name, result.get("problem"), result["error"])
        if item is None:
            break
        if as_json and not fix:
            result["fix"] = FIXES().plan_json([item], "medium", "all")["fixes"][0]
            break
        if item["commands"][0] in attempted:
            break
        attempted.append(item["commands"][0])
        say = (lambda text: print(text, file=sys.stderr)) if as_json else out
        test_said(name, result, say)  # (what it found, as before; then what fixes it)
        # (a host without sandbox-ai answered over SSH: never "ssh failed" - audit r4, Q13)
        FIXES().resolve(f"{name}: sandbox-ai is not installed there" if result.get("problem") == "not-installed"
                        else f"{name}: ssh failed", [item], fix_all=fix, terminal=terminal,
                        read=read, about=f"the host {printable(name)}", again="test it again", flag="--fix",
                        printable=printable,
                        run_command=lambda command, _terminal: fix_ran(command, say))
        result = test(name)
    return result


def unreachable_line(entry):
    """For `hosts list`: why the SSH host ENTRY did not answer, with the command that fixes it from here (hosts test
    asks and does it; in brackets what it is: trust-key, key) - or None for a host that answered (audit r3, R14)."""
    info = entry.get("sandbox_ai") or {}
    if entry.get("kind") != "ssh" or info.get("version") or info.get("missing") or not info.get("error"):
        return None
    word = {"host-key-changed": "trust-key", "key-refused": "key"}.get(info.get("problem"))
    name = printable(entry["name"])
    return f"{printable(str(info['error']))[:300]} - sandbox-ai hosts test {name} " + (
        f"fixes it ({word})" if word else "checks it again")


DECLINED_NOW = []  # the hosts whose trust question was just answered with no (trust_key_cli; read once by fix_ran)


def fix_ran(command, say):
    """(status, []) of an SSH fix's COMMAND (sandbox-ai hosts ...) run in this process: fixes.DECLINED when its own
    question was answered with no - nothing failed then, and nothing is to be tried again."""
    DECLINED_NOW.clear()
    status = cli(command[2:], say) or 0
    declined = bool(DECLINED_NOW)
    DECLINED_NOW.clear()
    return (FIXES().DECLINED if status and declined else status), []


def end_agent(pid):
    """The ssh-agent this command started (its process id PID) ended: by its pid, nothing else."""
    if str(pid).isdigit() and int(pid) > 1:
        with contextlib.suppress(OSError):
            os.kill(int(pid), signal.SIGTERM)


def test_said(name, result, out):
    """A test's RESULT of host NAME in words (hosts test, and hosts add on a terminal)."""
    for change in result["fixed"]:
        out(f"  key: {fixed_text(change)}")
    for warning in result["warnings"]:
        out(f"  note: {warning}")
    reached = "this machine, no SSH" if name == LOCAL else "ssh ok"  # (local: sandbox-ai here, no SSH)
    # (a host that answers over SSH and has no sandbox-ai is no SSH failure - audit r3, R15)
    missing = "ssh ok, sandbox-ai missing" if result.get("problem") == "not-installed" else "ssh failed"
    out(f"{name}: " + (f"{reached}, {printable(result['version'])}" if result["ssh"] else missing)
        + (" (after making the key private, tried again)" if result["fixed"] else ""))
    if result["error"]:
        textout().prose(printable(result["error"]), out=out, indent=2)  # (within the width: cli review R3)
    found = [check_ for check_ in result["doctor"] or [] if check_.get("status") in ("warn", "fail")]
    if found:  # (its doctor's warnings and failures in doctor's words, a table: cli tables 2026-12-30)
        t = textout()
        t.grid(["DOCTOR", "CHECK", "DETAIL"],
                [[t.state("WARN" if check_["status"] == "warn" else "FAIL"), printable(check_.get("check")),
                  printable(check_.get("detail"))] for check_ in found], out=out)


def trust_key_cli(a, out):
    """hosts trust-key NAME: the keys known for the host and the one it shows now (review_host_key), then - after a
    yes on the terminal, or with --seen FINGERPRINT (what you checked elsewhere) - trusted for that host only."""
    review = review_host_key(a.name)
    if a.json and not a.seen:
        out(json.dumps(review, indent=2))
        return 0
    lines = [f"{printable(a.name)} ({review['host']}):"]
    lines += [f"  known:     {key['type']} {key['fingerprint']}" for key in review["old"]] or ["  known:     no key"]
    lines += [f"  shows now: {key['type']} {key['fingerprint']}" for key in review["new"]]
    if not a.json:
        for line in lines:
            out(line)
    if review["known"]:
        out(json.dumps({**review, "trusted": []}) if a.json else "what it shows is known already: nothing to trust")
        return 0
    seen = list(a.seen)
    if not seen:
        if not FIXES().on_terminal():
            raise ValueError("no terminal to ask on: check the fingerprint on the host itself, then give it: --seen "
                             + " --seen ".join(key["fingerprint"] for key in review["new"]))
        out("A changed host key can be an attack (someone between this machine and the host). Compare the "
            "fingerprint with the host's own (there: ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub).")
        if FIXES().answer(f"Trust what {printable(a.name)} shows now? [y/N]") not in FIXES().YES[1:]:
            out("nothing trusted")
            DECLINED_NOW.append(a.name)  # (for tested(): a no is no failed fix - audit r3, R16)
            return 1
        seen = [key["fingerprint"] for key in review["new"]]
    result = trust_host_key(a.name, seen)
    out(json.dumps(result, indent=2) if a.json else f"{printable(a.name)}: trusted {', '.join(result['trusted'])}")
    return 0


def key_cli(a, out, ask=None):
    """hosts key NAME: this machine's key made to work on the host (key_state says which way): a key with a
    passphrase goes into the ssh-agent (add_to_agent), else its public part is put on the host with the password
    there (install_key; a key is made when this machine has none). The passphrase or password is typed here, used
    once and kept nowhere - so it needs a terminal. ASK(prompt): the typed answer (tests)."""
    entry = load().get(a.name)
    if entry is None:
        raise ValueError(f"no host {printable(a.name)}; see: sandbox-ai hosts list")
    if ask is None:
        if not FIXES().on_terminal():
            raise ValueError("this needs a terminal: the key's passphrase or the password on the host is typed, "
                             "never given as an argument")
        import getpass
        ask = getpass.getpass
    state = key_state(a.name)
    if state["locked"]:
        had_agent = agent_keys() is not None
        add_to_agent(state["identity"], ask(f"Passphrase of {state['identity']} (not shown, not kept): "))
        if not had_agent:  # (ours: it ends with this command, which goes on over the host's shared connection)
            import atexit
            atexit.register(end_agent, os.environ.get("SSH_AGENT_PID", ""))
            out("  note: no ssh-agent runs in this shell: the key is unlocked for this command and the host's "
                "shared connection only")
        out(f"{printable(a.name)}: the key {printable(state['identity'])} is unlocked (ssh-agent)")
        return 0
    key = install_key(a.name, ask(f"Password of {printable(entry['ssh'])} (used once to put the key there, not "
                                  "shown, not kept): "), create=state["identity"] is None)
    out(f"{printable(a.name)}: the key {printable(str(key))} is in ~/.ssh/authorized_keys there")
    return 0


def installation_asked(name, out, read=None):
    """Host NAME's install.sh installation to remove when it has several and none was named: asked on this terminal
    (its number), the one chosen as --installation takes it ("user", "system", or its data folder when two are of one
    kind). None when it has one or none (uninstall_target says which), or nothing was chosen (dead-end round R04:
    "choose one: --installation user ..., or --installation system ..." to type again)."""
    try:
        found = installations(name)
    except (OSError, ValueError):
        return None
    items = [item for item in found.get("installations") or [] if isinstance(item, dict) and item.get("executable")]
    if len(items) < 2:
        return None
    out(f"{name} has {len(items)} installations of sandbox-ai:")
    for index, item in enumerate(items, 1):
        out(f"  {index}) {printable(item.get('kind'))} {printable(item.get('version') or '?')} in "
            f"{printable(item.get('path') or '?')}")
    typed = FIXES().answer(f"Which one to remove? [1-{len(items)}, Enter: none]", read)
    if not typed or not typed.isdigit() or not 1 <= int(typed) <= len(items):
        return None
    item = items[int(typed) - 1]
    kinds = [other.get("kind") for other in items]
    return item["kind"] if kinds.count(item.get("kind")) == 1 and item.get("kind") in ("user", "system") else \
        item.get("data") or item.get("kind")


def uninstall_cli(a, out):
    """hosts uninstall: the host's own table first and a question here (y/N; --yes answers it, and without a
    terminal nothing is removed unless --yes), then its uninstall; sudo that wants a password asks in this terminal."""
    uninstall_args(a.purge, a.secrets, a.mcp_data)  # (before any SSH: --secrets without --purge)
    if a.name == LOCAL and not a.json:
        # This machine: its own `sandbox-ai uninstall` with the same options, right here (its table, its question;
        # dead-end round 9: it said "remove it in a terminal here with sandbox-ai uninstall" in that terminal).
        main = HERE / "launcher" / "main.py" if (HERE / "launcher" / "main.py").is_file() else HERE / "main.py"
        return subprocess.call([sys.executable, "-I", str(main), "uninstall",
                                *(["--dry-run"] if a.dry_run else ["--yes"] if a.yes else []),
                                *(["--purge"] if a.purge else []), *(["--secrets"] if a.secrets else []),
                                *(["--mcp-data"] if a.mcp_data else []),
                                *(["--stop-running"] if a.stop_running else [])])
    try:
        return uninstall_ran(a, out)
    except ValueError as exc:
        # (a host whose only copy is a pip installation or a package: its own `sandbox-ai uninstall`, run there in
        # this terminal - it asks before it removes the program; before: "remove that one there as it was
        # installed, e.g. pip uninstall ..." to type on that machine - dead-end round R13)
        if not getattr(exc, "elsewhere", None) or a.json or a.dry_run:
            raise
        done = FIXES().next_offered(f"{printable(str(exc))}. Run that sandbox-ai's own uninstall there", [
            "sandbox-ai", "hosts", "run", a.name, "--", "uninstall", *(["--purge"] if a.purge else []),
            *(["--secrets"] if a.secrets else []), *(["--mcp-data"] if a.mcp_data else []),
            *(["--stop-running"] if a.stop_running else [])])
        if done is None:
            raise
        return done


def uninstall_ran(a, out):
    """uninstall_cli's own part for another host: its plan, the question, the uninstall."""
    asking = not (a.yes or a.dry_run)
    if asking and not sys.stdin.isatty():
        raise ValueError("no terminal to ask on: add --yes to remove it (--dry-run shows what would go)")
    if a.installation is None and not a.json and FIXES().on_terminal():
        a.installation = installation_asked(a.name, out)
    common = dict(installation_=a.installation, purge=a.purge, secrets=a.secrets, mcp_data=a.mcp_data,
                  stop_running=a.stop_running, sudo=a.sudo)
    if a.dry_run or asking:
        plan = uninstall(a.name, dry_run=True, **common)
        if a.dry_run or plan["error"]:
            out(json.dumps(plan, indent=2) if a.json else "\n".join(uninstall_lines(plan)))
            return 0 if not plan["error"] else 1
        for line in uninstall_lines(plan):
            out(line)
        try:
            answer = input(f"Remove it on {a.name}? [y/N] ")
        except EOFError:
            answer = ""
        if answer.strip().lower() not in ("y", "yes"):
            out("nothing removed")
            return 1
    result = uninstall(a.name, remove=a.remove_from_list, terminal=not a.json and sys.stdin.isatty(), **common)
    out(json.dumps(result, indent=2) if a.json else "\n".join(uninstall_lines(result)))
    return 0 if not result["error"] else 1


def hosts_entry_text(name):
    """How host NAME is reached (ssh USER@HOST:PORT), for a line of the log."""
    try:
        entry = load().get(name) or {}
    except (OSError, ValueError):
        return "its entry unreadable"
    return f"ssh {entry.get('ssh')}" + (f":{entry['port']}" if entry.get("port") else "")


def module_version():
    """This machine's sandbox-ai version (the launcher's __version__)."""
    for line in (Path(__file__).resolve().parent / "agent_sandbox.py").read_text().splitlines():
        if line.startswith("__version__ = "):
            return line.split('"')[1]
    return "unknown"
