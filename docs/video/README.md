# The sandbox-ai learning video

[Deutsch](#deutsch) below.

A course of about nineteen minutes in fourteen chapters, from "what is it and why" to agent teams, rendered from
the storyboard in this folder: an English and a German video, each with WebVTT subtitles and a chapter track.
Beside it, a **series of twenty short videos, one per page of the desktop app** (about a minute or two each),
with a spoken German narration (see [The app series, spoken](#the-app-series-spoken)). The rendered files are not
kept in Git; render them as below, or take them from a release. The desktop app plays the series itself (Help >
Videos about the pages) and downloads it once from its release, `sandbox-ai-videos.tar`, checked against the signed
`SHA256SUMS` (`scripts/make_dist.py --videos DIR` makes that file; see RELEASING.md). When the release of the installed
version is not published (yet) or has no videos, the app says so and offers the newest published release's videos,
checked the same way.

| File | What it is |
|---|---|
| `storyboard.py` | Every chapter, scene and text of the course and of the app series, in English and German (data only, no rendering) |
| `make_video.py` | The generator: storyboard → frames (Pillow) → MP4 (ffmpeg), plus the `.vtt` files; with `--voice` also the spoken narration |
| `pointers.py` | Red boxes and arrows over the app's screenshots: the checks of a caption's `show`, the placement and the drawing (see [Pointing at things](#pointing-at-things-boxes-and-arrows)) |
| `narrate.py` | The narration's speech: Piper text to speech, the English IT terms spliced in as English phonemes |
| `pronunciation.py` | The lexicon of English IT terms (data only; easy to extend) and the words said the German way on purpose |
| `capture_app.py` | Optional: real screenshots of the desktop app's pages and of its dialogs, rendered offscreen, and the rectangles of the elements the captions point at (`NAME-LANG.json`) |
| `voice.py` | Experimental: reference clips from recordings, speech from Chatterbox, Zonos or Orpheus, a blind listening test (see [A voice of your own](#a-voice-of-your-own-experimental)) |
| `test_voice.py` | The tests of `voice.py` (no engine, no ffmpeg needed): `python3 -m pytest docs/video/test_voice.py` |
| `tests/test_video_storyboard.py` | Every text in both languages, every command exists in `sandbox-ai --help`, the chapters cover the course, every page has its video, every English term of the German narration is in the lexicon, the timing follows the speech |

## Render it

The tools are not dependencies of sandbox-ai: put them into a throwaway virtual environment outside the
checkout.

```bash
python3 -m venv /tmp/video-venv
/tmp/video-venv/bin/pip install pillow imageio-ffmpeg   # imageio-ffmpeg brings an ffmpeg binary
/tmp/video-venv/bin/python docs/video/make_video.py --out ~/video-out
```

This writes, into `~/video-out`:

- `sandbox-ai-course-en.mp4`, `sandbox-ai-course-de.mp4`: 1920x1080, 25 fps, H.264, no sound;
- `sandbox-ai-course-en.vtt`, `sandbox-ai-course-de.vtt`: the narration as subtitles;
- `sandbox-ai-course-chapters-en.vtt`, `sandbox-ai-course-chapters-de.vtt`: one cue per chapter, for players
  that show chapters.

Both languages share one timing (the longer text of the two decides how long a scene stays), so either
subtitle file fits either video.

| Option | Effect |
|---|---|
| `--lang en\|de\|both` | which video (default: both, rendered in parallel) |
| `--size 1280x720` | a smaller video; renders faster (any 16:9 size) |
| `--captions off` | do not burn the narration into the picture; leave it to the `.vtt` files (for players and platforms where viewers choose subtitles) |
| `--stills` | also save the scenes listed in `STILLS` as PNG files |
| `--plan` | print the chapters' timing and exit (needs neither Pillow nor ffmpeg; without live output, so a little shorter than the render) |
| `--no-live` | run no command; show the fallback text of the storyboard |
| `--app-shots DIR` | the app screenshots from `capture_app.py` (default: `OUT/app-shots`) |
| `--ffmpeg PATH`, `--font-dir DIR` | another ffmpeg; a folder with the DejaVu fonts |

The generator needs Python 3.9 or newer, Pillow, an ffmpeg (from `imageio-ffmpeg`, on `PATH` or `--ffmpeg`), the
DejaVu fonts (Linux packages `fonts-dejavu`/`ttf-dejavu`; on macOS it falls back to Arial and Menlo) and, for the
privacy-check demo, `git`. It runs on Linux and macOS. Frames go straight into ffmpeg through a pipe; nothing is
written to disk frame by frame, and a frame that does not change is not drawn again. Rendering both languages at
1920x1080 in parallel took about half an hour on a busy 20-core machine (ffmpeg is the slow part) and about 1 GB of
memory in all; `--size 1280x720` or `--lang en` is much quicker.

## What is real in it

- **Real output.** Terminal steps marked `"live": True` are run by `make_video.py` with this checkout's own
  `sandbox-ai`, in a throwaway HOME and runtime folder (shown as `/home/me`; nothing of yours is read or
  changed): `--dry-run` plans, the refusal of `--mode high --allow-github`, `privacy-check` on a staged
  repository, `git-logins`, `kits`, `llm`, `hosts`, `presets`, `defaults`, `mcp list`. They carry the badge
  *real output*.
- **Example output.** What cannot run without a configured host (an agent session, `doctor` with Podman, the
  wizard's questions, an open approval) is written in the storyboard with `"example": True`: the terminal shows
  *example output* and a comment line says so.
- **Commands only.** Steps without output show the command and its comment.
- **The app.** With screenshots from `capture_app.py` the app scenes show the real pages, with a staged demo
  project and a staged run that asks two questions (*real app screenshot, staged demo data*); without them the
  pages are drawn as schematics (*schematic of the app page*).
- **Diagrams** are drawn from the boxes and arrows in `DIAGRAMS`.
- **Sound.** The course has no narration audio by default: the narration is on screen (and in the `.vtt` files).
  With `--voice` it is spoken (the app series is made for that, below).

App screenshots, before the render (any Python with PySide6; the app is `projects/sandbox-ai-app` of this
checkout):

```bash
python3 docs/video/capture_app.py --app projects/sandbox-ai-app --out ~/video-out/app-shots
```

The README's screenshots in `docs/screenshots/` are these pages in English, staged under `/home/me`
(`--lang en --home /home/me`, then `PAGE-en.png` renamed to `PAGE.png`); `help.png`, `notifications.png` and
`web.png` are taken by hand. Refresh them before a release when a page they show has changed.

## Pointing at things: boxes and arrows

A caption of an app scene can say where something is on the screenshot: a red box around it, or an arrow towards it,
shown while that caption is spoken (a short fade in and out; the box grows a little once as it appears). The caption's
text should say where it is as well ("at the top right", "in the row above the list").

```python
T("At the top right, above the page, a switch chooses the view: Board or Expert.",
  "Oben rechts über der Seite wählt ein Schalter die Ansicht: Board oder Experte.",
  show=[P("launch.view-switch", "box+arrow", ("Board or Expert", "Board oder Experte"))])
```

`show` is a list of `P(what, how, label)` (a dictionary `{"what", "how", "label"}`):

| Field | Meaning |
|---|---|
| `what` | the key of an element, one of `ELEMENTS` in `capture_app.py` (`launch.host`, `sandboxes.allow`, `approvals.allow-buttons`, ...) |
| `how` | `"box"` (default), `"arrow"` or `"box+arrow"` |
| `label` | optional, `("English", "Deutsch")`: a short text in a pill beside the arrow (or above the box) |

Several entries in one `show` appear together. Only `"app"` scenes with a screenshot can point; the schematic of a
page that was not captured has nothing to point at. The box is `#e5484d`, 4 px at 1920 x 1080; the arrow comes from the
side where there is the most room, inside the frame and clear of the element and the burned-in caption; the label uses
the video's bold font.

**Where an element is.** `capture_app.py` records, next to each picture, `NAME-LANG.json` with the rectangle of every
element the storyboard's captions name for that picture: `{"launch.host": [x, y, w, h], ...}` in the picture's own
pixels (the window's pixels times the grab's scale, exactly like the PNG). An element is found by its `objectName`,
its accessible name or button text as the app's `tr()` key (so the same entry works in every language), an icon
button's key, a tab's text or data, a page attribute, or the box around a group (`union`, `extent`; the comment above
`ELEMENTS` lists them). Add a key to `ELEMENTS` for a new element; add an `objectName` in the app only where nothing
stable is there. An element that is not on the page, is hidden, is cut off by a scroll area, or matches several
widgets stops the capture with the scene and the element named. `make_video.py` reads the JSON, and stops where it is
missing, lacks a key, or the element lies outside the part a scene's `zoom` shows. Capture again after a change of
which elements the captions name (`capture_app.py --only PAGE` takes about forty seconds).

`tests/test_video_pointers.py` checks the geometry (a fake widget tree and real Qt widgets), the drawing (pixels), that
the arrow stays inside the frame for an element at every edge and corner, that a pointer shows only while its caption is
spoken, and that every `what` of the storyboard is a known element; with `SANDBOX_AI_VIDEO_SHOTS=DIR` (the folder of
`capture_app.py`'s pictures) also that every one is in its picture's JSON and inside its zoom.

## The app series, spoken

One video per page of the app (Board: Expert view, Board, Sessions, ... Help: `SERIES` in `storyboard.py`), each
with a title card, the real page and its dialogs (`capture_app.py`), what the page is for, what you do there and
its safety points, and a closing card that names the next page. The German narration is spoken by an offline voice:
German text, but every English IT term (Sandbox, Proxy, Workspace, Session, Board, Plugin, Hook, MCP server,
Token, Kill-Switch, Tor, VPN, Podman, ...) said in English, not Germanised.

The tools go into the same throwaway environment, outside the checkout (none of them is a dependency of
sandbox-ai). Use releases at least 14 days old; these were checked on 2026-11-12:

```bash
python3 -m venv /tmp/video-venv
/tmp/video-venv/bin/pip install pillow imageio-ffmpeg piper-tts==1.8.0
mkdir -p /tmp/piper-voices && cd /tmp/piper-voices
base=https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/de/de_DE/thorsten/high
curl -LO $base/de_DE-thorsten-high.onnx -LO $base/de_DE-thorsten-high.onnx.json -LO $base/MODEL_CARD
sha256sum de_DE-thorsten-high.onnx   # 9df1c43c61149ef9b39e618e2b861fbe41e1fcea9390b2dac62e8761573ea4f1
cd -
python3 docs/video/capture_app.py --app projects/sandbox-ai-app --out ~/video-out/app-shots --lang de
/tmp/video-venv/bin/python docs/video/make_video.py --out ~/video-out --series pages --lang de \
    --voice /tmp/piper-voices/de_DE-thorsten-high.onnx
```

Where `/tmp` is small or shared, set `TMPDIR` to a folder elsewhere (both scripts make their throwaway folders there)
and give `--narration-cache` a folder outside the output; `capture_app.py --home /tmp/me` shows the demo project as
`/tmp/me/src/shop` (a few kilobytes, removed afterwards) instead of a long temporary path.

This writes `sandbox-ai-app-01-launch-de.mp4` ... `sandbox-ai-app-20-help-de.mp4` (H.264 with AAC sound) and a
`.vtt` beside each, numbered in the order of the app's navigation. `--only files,board` renders some of them
(capture again first when a page changed: `capture_app.py --only files,files-remote`; the file manager's remote
pane is captured against the app's own test SFTP server, so no SSH connection is needed), `--jobs N` N at a time,
`--plan` prints each one's length (with `--voice` the spoken length; that speaks the narration once). Without `--voice` the series renders
silent, timed for reading, in either language (`--lang en`).

- **The voice.** `de_DE-thorsten-high` from rhasspy/piper-voices (the repository: MIT), trained on Thorsten
  Müller's voice dataset (licence CC0, see its `MODEL_CARD`); the voice model was fine-tuned from Piper's American
  English *lessac* voice, so the English phonemes are ones it was trained on. Piper itself (`piper-tts`,
  GPL-3.0-or-later) brings its own espeak-ng. Any Piper voice works: its `.onnx.json` says its language, and that
  language's videos are spoken.
- **English terms.** `narrate.py` cuts each sentence into the voice's language and the terms of
  `pronunciation.LEXICON`; the German parts go through espeak-ng's German voice, each term through its British
  English voice (the English that espeak-ng's German itself switches to), or the lexicon's own IPA, and the
  phonemes go to the voice model together. The same text gives the same phonemes every time; the audio of each
  cue is kept in `OUT/.narration-cache` by a hash of voice, settings and phonemes (`--narration-cache DIR`).
  `python3 docs/video/narrate.py --voice VOICE --lexicon` prints every term with its phonemes, `--phonemes TEXT`
  the phonemes of a sentence, `--say TEXT --out x.wav` speaks it.
- **Adding a term.** Write it as the text has it, with an English spelling for espeak-ng (`"Sandboxen":
  "sandboxes"`) or IPA between slashes (`"Podman": "/pˈɒdmən/"`). The test fails for every word of the German
  narration that the English texts share, every abbreviation in capitals and every word with an inner capital
  that is neither a term nor listed in `GERMAN` (words said the German way on purpose), and for a longer word
  that begins with a term ("Sandboxwelt": write "Sandbox-Welt"). Inflected forms are terms of their own. Nobody
  listens in the test: it checks that the mechanism is deterministic and that the lexicon covers the narration;
  listen to a video after a larger change of the lexicon.
- **Timing.** A spoken scene lasts as long as its speech plus a short pause after each cue (and at least as
  long as its pictures need); the subtitles follow the speech. `--speech-pace` (default 1.08) slows the voice
  down or speeds it up.
- **Writing for the voice.** The spoken narration holds no paths, options or symbols (the test checks it): what
  is typed belongs into the bullets on screen. Name a button or page as the German app shows it (`i18n.py`).

Rendering all twenty German videos at 1920x1080 took about ten minutes with `--jobs 4` on a busy machine
limited to ten CPUs, after about five minutes of speaking the narration once (`--tts-threads 4`); one at a time
(`--jobs 1`, where disk or memory is short) it takes about half an hour. Together they last about 30 minutes
(0.1.95: one to two and a half minutes each; capturing the pictures takes about three minutes more) and take
about 45 MB.

## A voice of your own (experimental)

`voice.py` is a test bench for replacing Piper by a cloned voice: it makes reference clips from recordings, speaks a
text with one of three engines and runs a blind listening test between them. Nothing of it is wired into
`make_video.py` yet (the videos are still spoken by `narrate.py`'s Piper voice); it writes WAV files. It is standard
library only; each engine is imported inside its own adapter, so it runs in any of the engines' environments. What was
checked against the engines' source, which versions are pinned and what could not be checked is in the docstring at the
top of `voice.py`.

| Engine | What | Licence | Clones a voice | Runs on the Mac |
|---|---|---|---|---|
| Chatterbox Multilingual (Resemble AI) | `chatterbox-tts` 0.1.7, German among 23 languages | MIT | yes, from a clip | PyTorch, MPS or CPU |
| Zonos (Zyphra) | the "transformer" model, from GitHub (pinned commit) | Apache-2.0 | yes, from a clip | PyTorch; upstream has MPS commented out, so the CPU may be needed; the "hybrid" model needs CUDA |
| Orpheus (Canopy Labs) | `mlx-audio` 0.6.8, the German research model | Llama 3.2 licence | no: fixed voices (a voice needs fine-tuning) | MLX (GPU) |

Safety. The recordings, the clips and the speech made from them are a person's voice: the tools refuse an output
folder inside any Git work tree (`--allow-in-repo` overrides it), and `.gitignore` ignores `docs/video/voice-*`.
Chatterbox puts an inaudible watermark (Resemble's Perth) into everything it says; it stays on. Clone only a voice you
have the right to use: the Thorsten dataset (CC0) first, then your own. Telemetry is switched off before any import
(`HF_HUB_DISABLE_TELEMETRY`, `DO_NOT_TRACK`). The models are downloaded from Hugging Face on first use (several GB).

### Set-up on the Mac (MAC)

No Homebrew, nothing system-wide: everything lives under `~/sandbox-ai-research/tts/`, and `uv` is installed into that
folder (the installer is told not to touch your shell files). One virtual environment per engine, because their pins
disagree (numpy 1 against 2, transformers 4 against 5). Every release is at least 14 days old on 2026-12-10
(`--exclude-newer`).

```bash
mkdir -p ~/sandbox-ai-research/tts && cd ~/sandbox-ai-research/tts
curl -LsSf https://astral.sh/uv/0.13.10/install.sh | UV_UNMANAGED_INSTALL="$HOME/sandbox-ai-research/tts/bin" sh
export PATH="$HOME/sandbox-ai-research/tts/bin:$PATH"            # this shell only
export UV_CACHE_DIR="$HOME/sandbox-ai-research/tts/uv-cache" UV_PYTHON_INSTALL_DIR="$HOME/sandbox-ai-research/tts/python"
CUT=2026-11-26T00:00:00Z

uv venv --python 3.11 chatterbox
uv pip install --python chatterbox/bin/python --exclude-newer $CUT chatterbox-tts==0.1.7 imageio-ffmpeg==0.7.0

uv venv --python 3.11 zonos
uv pip install --python zonos/bin/python --exclude-newer $CUT \
    "zonos @ https://github.com/Zyphra/Zonos/archive/bc40d98e1e1ab54fc65c483be127a90e3c7c0645.tar.gz" \
    torch==2.6.0 torchaudio==2.6.0 transformers==4.49.0 phonemizer==3.3.0 espeakng-loader==0.2.4 imageio-ffmpeg==0.7.0

uv venv --python 3.11 orpheus
uv pip install --python orpheus/bin/python --exclude-newer $CUT mlx-audio==0.6.8 imageio-ffmpeg==0.7.0

uv venv --python 3.11 prepare                                    # only for `prepare`: ffmpeg and a transcript
uv pip install --python prepare/bin/python --exclude-newer $CUT imageio-ffmpeg==0.7.0 faster-whisper==1.2.1
# for `prepare --separate` (vocals out of music): demucs==4.1.0 into that venv too (it brings torch)

for v in chatterbox zonos orpheus prepare; do uv pip freeze --python $v/bin/python > $v.lock; done   # the exact set
```

`voice.py` is one file with no dependencies: run it from the checkout with the Python of the venv the engine lives in.
Below, `P` is that Python (`~/sandbox-ai-research/tts/chatterbox/bin/python`, ...) and the outputs go to folders under
`~/sandbox-ai-research/tts/`, outside the checkout.

### 1. The Thorsten dataset as the first reference

The dataset (Thorsten-Voice, licence CC0, recorded by Thorsten Müller) is on Zenodo, record 7265581 (2022.10,
about 1.4 GB). The folder layout inside the archive was not checked here: look for the WAV files.

```bash
mkdir -p ~/sandbox-ai-research/tts/data && cd ~/sandbox-ai-research/tts/data
curl -L -o thorsten.zip https://zenodo.org/api/records/7265581/files/ThorstenVoice-Dataset_2022.10.zip/content
unzip -q thorsten.zip -d thorsten && find thorsten -name '*.wav' | sort | head -3
cd ~/path/to/your/checkout          # and back to the checkout
# the first 60 sentences, joined into clips of 5 to 15 seconds (each sentence alone is too short)
~/sandbox-ai-research/tts/prepare/bin/python docs/video/voice.py prepare \
    $(find ~/sandbox-ai-research/tts/data/thorsten -name '*.wav' | sort | head -60) \
    --out ~/sandbox-ai-research/tts/clips-thorsten --lang de --join-short
```

It prints the best clips (rank 1 first) and writes `manifest.json`: file, seconds, loudness, text, language, source and
the score (duration near 10 s, little silence, no clipping). Take one of the first few as `--ref`. Then speak one
sentence with each engine (the first run of each downloads its model):

```bash
REF=~/sandbox-ai-research/tts/clips-thorsten/clip-001.wav        # the best one of manifest.json
T="Die Sandbox startet den Workspace und prüft jede Verbindung über den Proxy."
~/sandbox-ai-research/tts/chatterbox/bin/python docs/video/voice.py say --engine chatterbox --lang de --ref $REF \
    --text "$T" --out ~/sandbox-ai-research/tts/out/chatterbox.wav --exaggeration 0.5 --cfg-weight 0.5
~/sandbox-ai-research/tts/zonos/bin/python docs/video/voice.py say --engine zonos --lang de --ref $REF \
    --text "$T" --out ~/sandbox-ai-research/tts/out/zonos.wav --speaking-rate 15 --pitch-std 30
~/sandbox-ai-research/tts/orpheus/bin/python docs/video/voice.py say --engine orpheus --lang de \
    --text "$T" --out ~/sandbox-ai-research/tts/out/orpheus.wav        # no --ref: it does not clone
```

`say` prints the length, the time it took and the real-time factor. Device: `mps` when PyTorch has it, else `cpu`
(`--device`); when a run on MPS fails the engine is loaded again on the CPU (`--no-fallback` to stop that). `--seed`
(1234) makes a render repeat. `--normalize` brings it to -16 LUFS.

### 2. Your own voice

The references may come from your public videos (wav, mp3, m4a, mp4, mkv, webm; folders work too). Cut them, with the
music taken out if there is any:

```bash
~/sandbox-ai-research/tts/prepare/bin/python docs/video/voice.py prepare ~/Movies/talk-1.mp4 ~/Movies/talk-2.mp4 \
    --out ~/sandbox-ai-research/tts/clips-me --lang en --separate
```

A reference clip is one voice, no music, no laughter, no second speaker, 5 to 15 seconds: listen to the top clips and
delete the ones that are not clean. **A German reference gives a better German accent.** With English clips the
engines clone the timbre, but the German is then said with more or less of a foreign accent: cross-lingual cloning
is a start, not the result. A few minutes of German, read aloud in the room the videos are made in, make a better
voice than hours of English.

### 3. The pronunciation of the English terms

These engines take text, not phonemes, so `pronunciation.LEXICON`'s IPA cannot be used. `voice.py` applies
**hints**: term to the spelling as it should sound, whole words only, longest term first (`Sandbox` -> `Sändbocks`).
For German text they are on by default, from the lexicon's plain English spellings plus a short table of German
respellings that is a first guess, not yet listened to:

```bash
~/sandbox-ai-research/tts/prepare/bin/python docs/video/voice.py hints --seed ~/sandbox-ai-research/tts/hints.json
# listen, edit the file, then give it to say and ab:  --hints ~/sandbox-ai-research/tts/hints.json   (--no-hints: none)
```

`narrate.spoken()` runs first (backticks, `&`), then the hints; long texts are cut into sentences (not inside `z. B.`
or `0.1.95`), each sentence is spoken alone and the pieces are joined with `narrate.SENTENCE_PAUSE`, the pause Piper's
path leaves.

### 4. The blind listening test

Write a file with the texts, one per line (`#` comments), for example three German sentences from the storyboard with
many English terms, one with numbers, one long one. Give `ab` the engines, the references and each engine's Python:

```bash
TTS=~/sandbox-ai-research/tts
~/sandbox-ai-research/tts/prepare/bin/python docs/video/voice.py ab --engines chatterbox,zonos,orpheus \
    --refs $TTS/clips-thorsten/clip-001.wav,$TTS/clips-thorsten/clip-002.wav --texts $TTS/texts.txt \
    --python chatterbox=$TTS/chatterbox/bin/python --python zonos=$TTS/zonos/bin/python \
    --python orpheus=$TTS/orpheus/bin/python --out $TTS/ab-1 --lang de
open $TTS/ab-1/sheet.html
```

Every engine x reference x text (x each option set of `--settings FILE`: a JSON list such as
`[{"temperature": 0.5}, {"temperature": 0.9}]`, or `{"zonos": [{"pitch_std": 60}], "chatterbox": [...]}`) becomes a
file `sample-07.wav`, all brought to -16 LUFS the same way, in an order the seed fixes. Orpheus does not clone, so it is
rendered once per text. `key.json` says what each sample is and holds the real-time factor of each engine; `sheet.html`
(no engine named) has a player, the text, a 1 to 5 rating and a note per sample. Listen, rate, press *Ratings as JSON*,
save the text as `ratings.json` in the folder, then:

```bash
~/sandbox-ai-research/tts/prepare/bin/python docs/video/voice.py reveal $TTS/ab-1
```

It prints the mean rating per engine, reference and settings, best first, and each engine's speed.

### What to try first on the Mac

1. Chatterbox with the Thorsten clip (above): does it start on MPS, how fast is it, how does the German sound, how do
   the English terms sound with and without the hints?
2. Orpheus German: does the model load through `mlx-audio` (its repository is the ungated MLX conversion
   `mlx-community/3b-de-ft-research_release-bf16`), are the voice names right (the default `jana` is a guess: try
   `--voice thomas`, `--voice max`), does the English tokenizer that `mlx-audio` uses for it work?
3. Zonos: whether the transformer model runs on MPS at all (otherwise `--device cpu`, slow), whether the espeak-ng of
   `espeakng-loader` is found (the script says what it misses), how German sounds (it is mostly an English model).
4. Then `ab` with two or three texts and one reference, before the long run.

## Update it when sandbox-ai changes

1. Change the texts in `storyboard.py`: a scene's `heading`, `bullets`, `captions` (the narration, one cue each)
   and terminal `steps`. Every text is `T("English", "Deutsch")`; text in `` `backticks` `` is drawn as code.
   Add a scene by appending a dictionary of one of the kinds described at the top of the file.
2. Run the test: `python3 -m pytest tests/test_video_storyboard.py`. It fails when a command or option shown in
   the video no longer exists in `sandbox-ai --help`, when a text lacks its German or English half, when the
   narration is not translated, or when the course leaves the twelve-to-twenty-minute frame.
3. Look at the timing with `--plan`, then render (`--size 1280x720 --lang en` is quick for a check).

Live output follows the code by itself: render again after a release and the plans, refusals and listings show
what that version prints.

## Publish it

Render with the release's checkout, then attach the MP4 and VTT files to the release (or upload them to a video
platform: there use `--captions off` and upload the `.vtt` files as the English and German subtitles, and the
chapter file where chapters are supported). Do not commit the videos to Git; they are rebuilt from the
storyboard.

## Deutsch

Ein Kurs von etwa neunzehn Minuten in vierzehn Kapiteln, von „was ist das und warum“ bis zu Agenten-Teams,
erzeugt aus dem Storyboard in diesem Ordner: ein englisches und ein deutsches Video, jeweils mit
WebVTT-Untertiteln und einer Kapitelspur. Dazu eine Serie von zwanzig kurzen Videos, eines je Seite der
Desktop-App, mit gesprochener deutscher Erzählung. Die fertigen Dateien liegen nicht in Git. Die Desktop-App spielt
die Reihe selbst ab (Hilfe > Videos zu den Seiten) und lädt sie einmal aus ihrem Release, `sandbox-ai-videos.tar`,
geprüft gegen die signierte `SHA256SUMS` (`scripts/make_dist.py --videos DIR` erzeugt die Datei; siehe RELEASING.md).
Ist das Release der installierten Version (noch) nicht veröffentlicht oder hat es keine Videos, sagt die App das und
bietet die Videos des neuesten veröffentlichten Release an, genauso geprüft.

**Erzeugen.** Die Werkzeuge sind keine Abhängigkeiten von sandbox-ai; legen Sie sie in eine Wegwerf-Umgebung
außerhalb des Checkouts:

```bash
python3 -m venv /tmp/video-venv
/tmp/video-venv/bin/pip install pillow imageio-ffmpeg   # imageio-ffmpeg bringt ein ffmpeg mit
/tmp/video-venv/bin/python docs/video/make_video.py --out ~/video-out
```

Das schreibt `sandbox-ai-course-en.mp4` und `sandbox-ai-course-de.mp4` (1920x1080, 25 fps, H.264, ohne Ton), die
Erzählung als `sandbox-ai-course-en.vtt` und `sandbox-ai-course-de.vtt` sowie die Kapitel als
`sandbox-ai-course-chapters-en.vtt` und `-de.vtt`. Beide Sprachen haben dieselbe Zeitleiste, jede Untertiteldatei
passt also zu jedem Video. `--lang de` erzeugt nur das deutsche Video, `--size 1280x720` ein kleineres und
schnelleres, `--captions off` brennt die Erzählung nicht ins Bild (für Plattformen, auf denen Zuschauer Untertitel
wählen), `--plan` zeigt nur die Zeitleiste, `--stills` speichert zusätzlich Standbilder.

**Die App-Serie, gesprochen.** Zwanzig kurze Videos, eines je Seite der Desktop-App (`SERIES` in
`storyboard.py`), mit echten Screenshots der Seite und ihrer Dialoge und einer gesprochenen deutschen Erzählung:
deutscher Text, aber jeder englische IT-Begriff (Sandbox, Proxy, Workspace, Session, Board, Plugin, Hook,
MCP-Server, Token, Kill-Switch, Tor, VPN, Podman, ...) englisch ausgesprochen, nicht eingedeutscht. Zusätzlich
`piper-tts==1.8.0` in dieselbe Wegwerf-Umgebung und die Stimme `de_DE-thorsten-high` (rhasspy/piper-voices,
Datensatz CC0, Repository MIT, Piper selbst GPL-3.0-or-later) laden, siehe oben; dann
`make_video.py --out ~/video-out --series pages --lang de --voice /tmp/piper-voices/de_DE-thorsten-high.onnx`.
`narrate.py` zerlegt jeden Satz in deutsche Teile (espeak-ng Deutsch) und die Begriffe aus
`pronunciation.LEXICON` (espeak-ng britisches Englisch, oder IPA zwischen Schrägstrichen) und gibt die Phoneme
zusammen an das Stimmmodell; gleicher Text, gleiche Phoneme. Einen Begriff ergänzen: so schreiben, wie er im Text
steht, mit englischer Schreibung (`"Sandboxen": "sandboxes"`) oder IPA (`"Podman": "/pˈɒdmən/"`); der Test meldet
jedes Wort der deutschen Erzählung, das auch in den englischen Texten vorkommt, jede Abkürzung und jedes Wort mit
Binnen-Großbuchstaben, das weder Begriff ist noch in `GERMAN` steht (bewusst deutsch gesprochen). Eine gesprochene
Szene dauert so lange wie ihre Sprache plus kurze Pausen; die Untertitel folgen ihr. Die gesprochene Erzählung
enthält keine Pfade, Optionen oder Zeichen; Knöpfe und Seiten heißen so, wie die deutsche App sie zeigt.

**Zeigen: Rahmen und Pfeile.** Eine Untertitelzeile (Caption) einer App-Szene kann auf dem Screenshot zeigen, wo etwas
ist: ein roter Rahmen darum oder ein Pfeil darauf, solange die Zeile gesprochen wird (kurz ein- und ausgeblendet, der
Rahmen wächst beim Erscheinen einmal etwas). Der Text sagt es auch („oben rechts“, „in der Zeile über der Liste“).
Syntax: `T("English", "Deutsch", show=[P("launch.view-switch", "box+arrow", ("Board or Expert", "Board oder Experte"))])`;
`P(what, how, label)` mit `what` einem Schlüssel aus `ELEMENTS` in `capture_app.py`, `how` `"box"`, `"arrow"` oder
`"box+arrow"`, `label` einem kurzen Text in einer Pille neben dem Pfeil (oder über dem Rahmen). `capture_app.py` findet
das Element in der App (objectName, Accessible Name oder Knopftext als `tr()`-Schlüssel, Icon-Schlüssel, Tab, ...) und
schreibt sein Rechteck `[x, y, w, h]` in Bildpixeln nach `NAME-LANG.json` neben das PNG; ein Element, das fehlt, nicht
sichtbar oder abgeschnitten ist, stoppt die Aufnahme mit Szene und Element. Der Pfeil kommt von der Seite mit dem
meisten Platz, innerhalb des Bildes und ohne das Element zu verdecken. Die Tests stehen in
`tests/test_video_pointers.py`.

**Was echt ist.** Terminal-Schritte mit `"live": True` führt `make_video.py` mit dem `sandbox-ai` dieses
Checkouts in einem Wegwerf-HOME aus (angezeigt als `/home/me`; nichts von Ihnen wird gelesen oder geändert); sie
tragen das Abzeichen *echte Ausgabe*. Was ohne eingerichteten Host nicht läuft (eine Agenten-Session, `doctor`
mit Podman, der Wizard, eine offene Rückfrage), steht als *Beispielausgabe* im Storyboard und ist im Bild so
markiert. Die App-Szenen zeigen echte Screenshots aus `capture_app.py` (mit gestellten Demodaten), sonst ein
Schema der Seite (`python3 docs/video/capture_app.py --app projects/sandbox-ai-app --out ~/video-out/app-shots`;
die Screenshots der README in `docs/screenshots/` sind dieselben Seiten auf Englisch, mit `--lang en --home
/home/me`, `PAGE-en.png` umbenannt in `PAGE.png`; `help.png`, `notifications.png` und `web.png` entstehen von
Hand). Der Kurs hat ohne `--voice` keinen Sprecher-Ton: Die Erzählung steht im Bild und in den `.vtt`-Dateien.

**Eine eigene Stimme (experimentell).** `docs/video/voice.py` ist ein Prüfstand, um Piper durch eine geklonte Stimme zu
ersetzen: Es schneidet aus Aufnahmen Referenz-Clips (`prepare`), spricht einen Text mit Chatterbox Multilingual,
Zonos oder Orpheus (`say`) und führt einen Blindhörtest durch (`ab`, danach `reveal`). `make_video.py` nutzt es noch
nicht; die Videos spricht weiter `narrate.py` mit Piper. Eine virtuelle Umgebung je Engine unter
`~/sandbox-ai-research/tts/` (mit einem benutzerlokalen `uv`, ohne Homebrew, nichts systemweit), die Befehle, die
gepinnten Versionen und was nur gegen den Quelltext geprüft, aber nicht ausgeführt wurde, stehen im englischen
Abschnitt „A voice of your own“ oben und im Kopf von `voice.py`.

- **Erst Thorsten, dann Sie.** Als erste Referenz der Datensatz Thorsten-Voice (CC0), danach Ihre eigene Stimme aus
  Ihren öffentlichen Videos (wav, mp3, m4a, mp4, mkv, webm). **Eine deutsche Referenz ergibt den besseren deutschen
  Akzent**: Aus englischen Aufnahmen klonen die Engines das Timbre, das Deutsche klingt dann mehr oder weniger fremd;
  das sogenannte Cross-lingual Cloning ist ein Anfang, nicht das Ergebnis. Für die endgültige Stimme einige Minuten
  Deutsch aufnehmen.
- **Sicherheit.** Aufnahmen, Clips und die damit erzeugte Sprache sind eine Stimme, also personenbezogen: `prepare`,
  `say` und `ab` verweigern eine Ausgabe in einem Git-Arbeitsverzeichnis (`--allow-in-repo` hebt das auf), und
  `.gitignore` ignoriert `docs/video/voice-*`. Chatterboxs unhörbares Wasserzeichen (Perth) bleibt immer an.
  Telemetrie ist aus. Nur eine Stimme klonen, für die Sie die Erlaubnis haben.
- **Englische Begriffe.** Diese Engines nehmen Text, keine Phoneme: `voice.py hints --seed DATEI` schreibt eine Liste
  Begriff -> Schreibweise, wie er klingen soll (`Sandbox` -> `Sändbocks`); zum Anhören, Ändern und mit `--hints DATEI`
  zurückgeben. Die eingebauten Umschreibungen sind ein erster Wurf, nicht abgehört.
- **Hörtest.** `ab` erzeugt jede Kombination aus Engine, Referenz und Text als `sample-07.wav` (alle auf -16 LUFS,
  Reihenfolge nach Seed), dazu `key.json` (was was ist, plus Echtzeitfaktor je Engine) und `sheet.html` (Player,
  Text, Bewertung 1 bis 5, ohne Engine-Namen). Bewerten, auf *Ratings as JSON* drücken, als `ratings.json` im Ordner
  speichern, `voice.py reveal ORDNER` zeigt die Mittelwerte je Engine.

**Aktualisieren.** Texte in `storyboard.py` ändern (jeder Text ist `T("English", "Deutsch")`), dann
`python3 -m pytest tests/test_video_storyboard.py`: Der Test schlägt fehl, wenn ein gezeigter Befehl oder eine
Option nicht mehr in `sandbox-ai --help` steht, eine Sprache fehlt oder der Kurs den Rahmen von zwölf bis zwanzig
Minuten verlässt. Echte Ausgaben folgen dem Code von selbst: nach einem Release neu erzeugen.

**Veröffentlichen.** Mit dem Checkout des Releases erzeugen und MP4 und VTT an das Release hängen (oder auf eine
Videoplattform laden, dort mit `--captions off` und den `.vtt`-Dateien als Untertitel). Die Videos nicht in Git
einchecken.
