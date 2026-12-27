"""The app's start folder, before anything else is imported: standard library only, Python 3.9 too (launch.py runs it
before anything of Qt is known to be there)."""
import os
import sys


def prepare():
    """Never import from the current directory: the app is often started from a workspace, which the agent writes (a
    planted PySide6.py or sandbox_ai_app/ there would run with your rights). A current folder that is gone (deleted or
    moved meanwhile: a removed worktree, a cleaned /tmp dir) is no error: every relative import path is dropped and the
    app goes on in HOME (else /), so that its later relative lookups and child processes have a folder. The CLI's
    main.cwd_gone the same."""
    try:
        here = os.getcwd()
    except OSError:
        here = None
    sys.path[:] = [entry for entry in sys.path if entry not in ("", ".")
                   and (os.path.isabs(entry) if here is None else os.path.abspath(entry) != here)]
    if here is not None:
        return
    for place in (os.path.expanduser("~"), "/"):
        try:
            os.chdir(place)
        except OSError:
            continue
        print(f"sandbox-ai-app: the folder it was started in is gone; it runs in {place}", file=sys.stderr)
        return
