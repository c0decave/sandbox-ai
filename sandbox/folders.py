#!/usr/bin/env python3
"""sandbox-ai folder: make a folder of this host that a start names and that is not there yet.

  sandbox-ai folder create [--] DIR...     make each DIR (with the folders above it), empty, yours alone (0700)

What a start offers for a --mount whose folder is not there (fixes.py: "the folder DIR of --mount DIR:/mnt/x:ro is
not there -> make it, empty"), and what the app and the web interface run for it on the start's host. A folder that
is there already is left as it is (its mode too). Checked as a start checks a folder it is given, before anything is
made: an absolute path (or ~/...); no dangling link and no link an agent may have planted in a tree a sandbox can
write on the way (the launcher's check_planted); nothing but folders above it; a folder you can write. What a start
would warn about for that folder (your HOME's settings, sandbox-ai's own folders, the kernel's trees, a folder of
sockets) is said here too and the folder is made all the same: which folders a sandbox gets is yours to decide.

Standard library only.
"""
import argparse
import importlib.util
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
_launcher = None


def launcher():
    """agent_sandbox.py, loaded once: its checks of a host path a sandbox is given."""
    global _launcher
    if _launcher is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_launcher_for_folders", HERE / "agent_sandbox.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        _launcher = loaded
    return _launcher


def create(value, warn=None, out=None):
    """Make the folder VALUE (with the folders above it, each 0700) and return it, resolved; one that is there is
    left as it is. ValueError says in words what is in the way. WARN(text): the risks a start would say of it as a
    --mount (default: the launcher's warner); OUT(line): that it was made."""
    l = launcher()
    given = os.path.expanduser(str(value))
    shown = l.printable(str(value))
    if not os.path.isabs(given):
        raise ValueError(f"{shown}: give an absolute folder of this host (or ~/...)")
    if any(c in given for c in (",", "\n", "\r", "\0")):
        raise ValueError(f"{shown}: a folder a start mounts has no comma or control character in its path")
    source = Path(os.path.normpath(given))
    if any(path.is_symlink() and not path.exists() for path in (source, *source.parents)):
        raise ValueError(f"{shown}: its path holds a symbolic link that leads nowhere; remove the link, or give the "
                         "folder it should be")
    l.check_planted(source, "folder create", l.exposed_before())
    folder = source.resolve(strict=False)
    if folder.exists():
        if not folder.is_dir():
            raise ValueError(f"{l.printable(str(folder))} is a file, not a folder")
        return folder
    parent = folder.parent
    while not parent.exists() and parent != parent.parent:
        parent = parent.parent
    if not parent.is_dir():
        raise ValueError(f"{l.printable(str(folder))} cannot be made: {l.printable(str(parent))} is a file, not a "
                         "folder")
    if not os.access(parent, os.W_OK | os.X_OK):
        raise ValueError(f"{l.printable(str(folder))} cannot be made: {l.printable(str(parent))} is not writable for "
                         "you")
    try:
        folder.mkdir(mode=0o700, parents=True)
        for made in (folder, *folder.parents):  # (0700 whatever the umask: yours alone, each one made here)
            if made == parent:
                break
            os.chmod(made, 0o700)
    except OSError as exc:
        raise ValueError(f"{l.printable(str(folder))} cannot be made: {exc.strerror or exc}") from None
    (out or print)(f"sandbox-ai folder: created {l.printable(str(folder))} (empty, yours alone)")
    l.check_given_path(folder, "--mount", True, warn=warn)  # (said, never refused: you decide what a sandbox gets)
    return folder


def help_style(prog):
    """The layout of this command's help, the one of every command with subcommands (helpstyle.py)."""
    loaded = sys.modules.get("sandbox_ai_helpstyle")
    if loaded is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_helpstyle", HERE / "helpstyle.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        sys.modules["sandbox_ai_helpstyle"] = loaded
    return loaded.CommandsFormatter(prog)


def main(argv, out=print):
    parser = argparse.ArgumentParser(prog="sandbox-ai folder", description="Make a folder of this host that a start "
                                     "names and that is not there yet.", formatter_class=help_style,
                                     epilog="\n\n".join(__doc__.split("\n\n")[1:3]))
    commands = parser.add_subparsers(dest="command", required=True)
    creator = commands.add_parser("create", help="make each folder, empty and yours alone (one that is there stays)",
                                  description="Make each DIR (with the folders above it), empty, yours alone (0700). "
                                              "One that is there is left as it is.")
    creator.add_argument("folders", nargs="+", metavar="DIR", help="an absolute folder of this host (or ~/...)")
    a = parser.parse_args(argv)
    status = 0
    for value in a.folders:
        try:
            create(value, out=out)
        except ValueError as exc:
            print(f"sandbox-ai folder: {exc}", file=sys.stderr)
            status = 1
    return status


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
