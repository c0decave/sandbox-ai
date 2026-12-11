# Install

Part of the [sandbox-ai-app README](../README.md). Every way to install and start the app.

With sandbox-ai (recommended): its `install.sh` installs the app too, as the `sandbox-ai-app` command and a
desktop menu entry, and puts PySide6 into an environment of the app's own when `python3` has none
(`--app-terminal` adds the terminal tabs, `--no-app-deps` never downloads, `--no-app` leaves the app out).
A start at login then runs the installation's stable `current/sandbox-ai-app`, so it survives updates.

```bash
cd sandbox-ai && ./install.sh --from .     # or a release: curl ... install.sh | bash
sandbox-ai-app
```

From a sandbox-ai checkout without installing: `./sandbox-ai-app` (needs PySide6 in `python3`).

Ready-made, with sandbox-ai, Python and PySide6 inside: the AppImage for Linux (`sandbox-ai-x86_64.AppImage`,
`sandbox-ai-aarch64.AppImage`) and `sandbox-ai.app` for macOS (`sandbox-ai-arm64.dmg`, `sandbox-ai-x86_64.dmg`)
from [sandbox-ai's releases](https://github.com/c0decave/sandbox-ai/releases); sandbox-ai's README ("Four ways to
install") has the commands, the first start of the unsigned macOS app and how to check the downloads. They come
without QtWebEngine: terminals open in a terminal window. A start at login runs the AppImage or the app
(`SANDBOX_AI_APP_PACKAGE_LAUNCHER`, set by their start).

`sandbox-ai-app --self-test` builds the main window against the sandbox-ai it finds, loads its launcher and quits:
exit 0 and one line `sandbox-ai-app self-test: ok (...)`, or 1 and the problem, without a dialog (with
`QT_QPA_PLATFORM=offscreen` also without a display; the packages' checks in sandbox-ai's release workflow run it).
`sandbox-ai-app --version` prints the app's version and the folder it runs from, and the sandbox-ai it loads.

One app per user: a second start shows the window of the app that runs. After an update that app is the older one -
a start asks it to quit as its own Quit does (its questions; the Board's changes not applied kept) and goes on as the
new version; if it stays, or is older than 0.1.99 (it cannot be asked), the start says which version runs, from where
and how to quit it (stderr and a message box). A start for the tray (`--hidden`) never takes over.

From PyPI, with the command line of the same release (the package `sandbox-ai-app`; the app finds the
`sandbox-ai` of its own installation, no `SANDBOX_AI_HOME` needed):

```bash
pipx install 'sandbox-ai-app[gui]'         # or: python3 -m pip install 'sandbox-ai-app[gui]' in a venv
sandbox-ai-app
```

Without `[gui]` the package has the command line and the web interface only; `sandbox-ai-app` then says how to add
PySide6.

On its own, from this folder (the app alone, without the command line):

```bash
pip install --user ./sandbox-ai-app        # or: pipx install ./sandbox-ai-app
pip install --user "PySide6-WebEngine"     # optional: terminal tabs (or the full "PySide6")
python3 sandbox-ai-app/scripts/vendor_xterm.py   # optional: terminal tabs, before installing
sandbox-ai-app
```

It finds sandbox-ai through `SANDBOX_AI_HOME` pointing at a checkout (then only there: `$PATH` is not
looked at), else the `sandbox_ai` installed beside it (the PyPI package), else through the `sandbox-ai` command
(install.sh or pip); a command or its Python that lies
in a folder a sandbox can write is refused, never run. Profiles and settings are kept in `~/.config/sandbox-ai/app/` (`profiles.json`,
`settings.json`, mode 0600). The language follows the locale unless chosen on the System page
(`SANDBOX_AI_APP_LANGUAGE=en|de` overrides it); a new language applies at the next start, a theme at once.
