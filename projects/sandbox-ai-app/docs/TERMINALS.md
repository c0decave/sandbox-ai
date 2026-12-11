# Terminal tabs

Part of the [sandbox-ai-app README](../README.md). xterm.js in QtWebEngine on a pseudo-terminal; vendoring xterm.js.

The terminal tabs use [xterm.js](https://xtermjs.org/) in QtWebEngine, connected to a pseudo-terminal
on the host (`sandbox_ai_app/pty_bridge.py`: `os.openpty`, the command as session leader of the new
terminal, a `QSocketNotifier` on the master side, bytes as base64 over QWebChannel, resizing with
`TIOCSWINSZ`, SIGHUP on close and SIGKILL if the command stays). No Node.js is needed, neither to
build nor to run.

- The page (`sandbox_ai_app/web/terminal.html`) loads only local files. A request interceptor blocks
  every URL except the files below `sandbox_ai_app/web` and Qt's `qwebchannel.js`, the page's Content
  Security Policy allows nothing else, navigation away is refused, local content may not reach remote
  URLs, and the browser profile keeps nothing on disk.
- xterm.js is not part of the repository. Vendor it with the standard library only:

  ```bash
  python3 scripts/vendor_xterm.py
  ```

  It downloads the versions pinned in `vendor/xterm.json` (`@xterm/xterm`, `@xterm/addon-fit`) from
  registry.npmjs.org, verifies each tarball against the pinned `integrity` (sha512, as in npm's
  `dist.integrity`) and refuses it on a mismatch, then takes only `lib/xterm.js`, `css/xterm.css`,
  `lib/addon-fit.js` and the licences (regular files only, never links or anything outside the package)
  into `sandbox_ai_app/web/vendor/`, with a `manifest.json` of their SHA-256 sums. While a pin is empty
  it verifies against the registry's own value instead and prints a `::warning::` with the value to
  pin; `--require-pins` refuses that. Check the value and put it into `vendor/xterm.json`.
- QtWebEngine is a separate wheel since PySide6 6.12 (`PySide6-WebEngine`, part of `pip install PySide6`).
  Without it or without the vendored files the app runs commands in a terminal window instead (the first
  of `$SANDBOX_AI_TERMINAL`, x-terminal-emulator, gnome-terminal, konsole, kitty, alacritty, wezterm,
  foot, xfce4-terminal, tilix, xterm), which stays open after the end.
- QtWebEngine runs without the GPU (`--disable-gpu --disable-vulkan`): xterm.js needs none, and on a
  machine without usable acceleration Chromium filled the log with Vulkan, GLX and command-buffer errors.
  `SANDBOX_AI_APP_GPU=1` keeps the GPU; your own `QTWEBENGINE_CHROMIUM_FLAGS` always wins.
