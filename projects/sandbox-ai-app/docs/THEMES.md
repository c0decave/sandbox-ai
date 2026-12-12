# Themes, fonts and notifications

Part of the [sandbox-ai-app README](../README.md).

Twenty-two looks, chosen on the System page or in *All settings…* and applied at once - the window, the navigation
with its icons, the board's canvas and nodes, and the terminal tabs:

| Theme | Look |
|---|---|
| as the system | the desktop's own style and colours |
| light, dark | modern: soft greys, a blue accent, rounded cards, a dotted canvas |
| hacker | black and phosphor green, monospaced, square |
| cyberpunk | night purple, neon pink and cyan, yellow titles |
| amber | an amber monochrome terminal |
| unicorn | pastel gradient navigation, purple accent, round corners |
| Windows 3.11 | grey bevelled buttons, navy selections and node title bars, a teal canvas |
| Windows 3.11 dark | the same bevels on a dark grey face, royal-blue selections, a dark teal canvas |
| Windows 2000, Windows 2000 dark | the classic warm grey (dark: a warm dark grey), navy (dark: steel blue) selections, title bars fading from navy to steel blue, Tahoma where installed |
| Mac | macOS-like: system blue, light grey sidebar, rounded controls |
| Fallout | a green Pip-Boy-like screen with inverted selection bars |
| Solarized Dark, Solarized Light, Dracula, Nord, Gruvbox Dark, One Dark, Catppuccin Mocha, Catppuccin Latte, Tokyo Night | the editor themes in their upstream palettes; where an upstream colour is below 4.5:1 for status text (e.g. Solarized's red, Catppuccin Latte's green and yellow), the nearest shade of the same hue that reaches it, named in a comment in `theme.py` |

Every theme is a set of tokens in `sandbox_ai_app/theme.py` (colours, font, corner radius, bevel, canvas and
terminal colours); `tests/test_theme.py` checks that text in every theme has a contrast of at least 4.5:1
on every background it is drawn on and borders and the canvas grid at least 3:1 (WCAG 2.1), and that Qt
accepts each stylesheet. Fonts fall back to what is installed (e.g. JetBrains Mono, then DejaVu Sans Mono).

`tests/test_theme_contrast.py` checks every state of every theme:

- the navigation's hover (token `nav_hover`) and selection differ from its background by 1.3:1 or more, their text is 4.5:1
- the selection of lists, tables and menus likewise; the keyboard focus is 3:1; a bevelled button's hover is seen
- a grab of the real rows, the pointer over one, shows those colours (no white on white)

*All settings… > Appearance* also chooses the **interface font** (Inter, IBM Plex Sans, Noto Sans, Cantarell, …)
and the **monospace font** of the terminal tabs, code and logs (JetBrains Mono, Fira Code, Cascadia Code, Source
Code Pro, Hack, IBM Plex Mono, Iosevka, Ubuntu Mono, DejaVu Sans Mono, Noto Sans Mono, …), or the theme's own.
Only installed fonts are used: one that is not is listed as *not installed* with how to get it (the package of
Debian/Ubuntu, Fedora, Arch, Homebrew, and the project's site). The app downloads no fonts. A chosen font goes
first, the theme's after it, so a missing one falls back to the theme's. The web interface offers the same lists (in
`sandbox/web/themes.json`) for the browser it runs in.

The **reading font** (*Appearance > Reading font*, the setting `reading_font`) is one of the fonts that come with
the app (`sandbox_ai_app/typefaces`, `reading_fonts.py`): Atkinson Hyperlegible Next (Braille Institute; letters easy
to tell apart), OpenDyslexic (for dyslexia) or Lexend (wide spacing); it goes before the interface font on all of the
app's text and the Help, applied at once, while terminals, code and logs keep the monospace font. The Help uses
Atkinson Hyperlegible Next (and Atkinson Hyperlegible Mono for commands) unless another reading font is chosen. Each
file is unchanged from its family's repository at a pinned commit, with its SHA-256 and git blob id in
`typefaces/fonts.json` and its SIL Open Font License beside it, and is loaded only when its SHA-256 matches; a
missing or changed file leaves the theme's font (about 770 KB in all: regular and bold of each, the mono regular).
The web interface has the same fonts as woff2 in `sandbox/web/fonts` (about 380 KB) for its help and its own
*Reading font* in the header's Fonts panel.

What only says that something is done or how it is ("Written and trusted: …/.sandbox-ai.json", "Forgotten.",
"Nothing to remove.") is a short notice near the bottom of the window, not a box with OK
(`sandbox_ai_app/short_notices.py`): about a second, a little longer for a longer text (4 s at most), then it fades
out; the pointer over it keeps it, a click takes it away. It takes no focus, screen readers get it as an alert, and
the log (INFO, "notice") and the status bar get it too. *Settings > Window*, *Show short notices (toasts)*, on by
default: off, none is shown. Errors that need reading, warnings that need a decision and questions stay dialogs.

Notifications are off by default (*Settings > Window*, *Show notifications (popups)*): nothing pops up, the
questions wait on the Approvals page with their count in the navigation and the tray, and every notification goes
into the log. While the app runs the sandboxes show none of their own but a canary's alarm; *Desktop notifications
of the sandboxes* in the same place chooses what they show while it does not run (`desktop_notifications` in
sandbox-ai's defaults: all, only a canary's alarm, or none). Turned on, notifications follow the theme
(`sandbox_ai_app/notifications.py`): a popup at the bottom right corner of the
screen - also while the window is hidden in the tray - in the theme's base and text colours, its level shown by a
bar, a border and a sign in the theme's own colour: the accent for information, its warning colour for warnings
(a new question), its error colour for errors (a canary that went off). Errors stay until they are closed, the
others close after *Notifications stay (seconds)* (not while the pointer is over them); a question's popup has
*Allow once*, *Allow for this run*, *Allow always*, *Deny for this run* and *Block always* - the click is the answer
(once, for this run, always for the project, refused for this run, refused always for the project; a scope its caps
forbid is left out), nothing asks again; the Approvals page offers *Undo* for a few seconds - and *Open approvals*. One answer anywhere (the popup, the Approvals page, the Questions window, the command line, the web)
settles the question everywhere: its popup closes and the Questions window leaves it out. Title and text are always plain text. Where a window cannot place itself on the screen (Wayland),
and with *Notifications are shown: as the desktop's notifications* (Settings, *Window*), the desktop's own
notification is used, with the icon of the level.

PySide6 6.12.0 releases a reference to `None` once too often in every call without a result; below Python
3.12 that aborts the app after a while ("deallocating None"). The app refuses that combination at start
and its requirements exclude it there; use 6.11.x or a later release.
