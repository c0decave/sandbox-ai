#!/usr/bin/env python3
"""A synthesised voice for the videos: reference clips from recordings, speech from three engines, a blind A/B test.

    python3 docs/video/voice.py prepare REC.mp4 ... --out ~/voice-clips --lang en [--separate] [--join-short]
    python3 docs/video/voice.py say --engine chatterbox --lang de --ref ~/voice-clips/clip-003.wav \
        --text "Die Sandbox startet den Workspace." --out ~/voice-out/test.wav
    python3 docs/video/voice.py ab --engines chatterbox,zonos,orpheus --refs A.wav,B.wav --texts texts.txt \
        --out ~/voice-ab --python chatterbox=~/.../chatterbox/bin/python ...   # one Python per engine
    # then open ~/voice-ab/sheet.html, rate, press the button, save ratings.json there, `voice.py reveal ~/voice-ab`
    python3 docs/video/voice.py hints --seed ~/voice-hints.json     # the pronunciation hints, to edit

This file is standalone: the standard library only. Torch, MLX and the engines are imported inside each engine's
adapter, when that engine is used, so `prepare`, the hints and the tests need none of them. Each engine has its own
virtual environment (one per engine, because their pins disagree: numpy 1 against numpy 2, transformers 4 against 5,
Python 3.10+ against 3.11+); `README.md` of this folder has the Mac set-up.

Nothing of this is a dependency of sandbox-ai, and the narration path of the videos (`narrate.py`, Piper) is
unchanged: this is the test bench for replacing it by a cloned voice.

What it does with the text. `narrate.spoken()` first (backticks, "&" as "und", ...). These engines take text, not
phonemes, so the English IT terms of `pronunciation.LEXICON` cannot be spliced in as IPA as Piper's path does. The
mechanism here is a JSON of hints, term -> the spelling as it should sound ("Sandbox": "Sändbocks"), applied to whole
words, longest term first (`apply_hints`). `hints --seed FILE` writes the starting list: the lexicon's plain English
spellings (IPA entries are left out) plus a small table of German respellings (RESPELL) that is a GUESS, not tested
by listening: listen, edit the file, give it back with `--hints FILE` (its entries win over the built-in ones).
Then the text is cut into sentences and the sentences are joined again into passages of at most PASSAGE_CHARS: a
caption is said as one generation, so the engine reads it in context and its pauses and stress follow the meaning
(sentence by sentence, each was read alone and joined with the same pause - the user, 2026-12-10: the pauses and
the stress in context were missing). Passages are joined with `narrate.SENTENCE_PAUSE`; a sentence of more than 240
characters is cut at its commas.

Privacy and safety (by design):
- The recordings, the clips, the speaker embeddings and the speech made from them are the user's voice. `prepare`,
  `say` and `ab` refuse an output inside any git work tree (`git rev-parse --is-inside-work-tree` from that
  folder, and a `.git` above it), unless `--allow-in-repo`. `.gitignore` also ignores `docs/video/voice-*`.
- Chatterbox's built-in Perth watermark is never switched off here (the adapter does not touch `watermarker`):
  everything it says carries the imperceptible mark, and that stays. Say so when the videos use such speech.
- No telemetry: HF_HUB_DISABLE_TELEMETRY=1, DO_NOT_TRACK=1 and GRADIO_ANALYTICS_ENABLED=False are set before any
  import, and these tools download models from Hugging Face only on the first use of an engine.
- A voice is cloned only with its owner's consent. The first reference is the Thorsten dataset (CC0); the user's own
  voice follows. A German reference gives a better German accent than an English one: a reference from English
  videos clones the timbre, but the German is then said with a foreign accent more or less. Cross-lingual cloning is a
  start, not the end result; record a few minutes of German for the final voice.

What was verified against the source, 2026-12-10 (the packages were read as untrusted data, never run: no torch here,
8 GiB, CPU only). Nothing of the engines ran here; "unverified" below means the code was not run, on any machine.

chatterbox-tts 0.1.7 (PyPI, 2026-03-26; sdist read): `from chatterbox.mtl_tts import ChatterboxMultilingualTTS`
  (also exported by `chatterbox`). `ChatterboxMultilingualTTS.from_pretrained(device)` (a device string: "mps",
  "cpu", "cuda"; falls back to cpu itself when MPS is missing); `.sr` (24000); `.prepare_conditionals(wav_fpath,
  exaggeration=0.5)`; `.generate(text, language_id, audio_prompt_path=None, exaggeration=0.5, cfg_weight=0.5,
  temperature=0.8, repetition_penalty=2.0, min_p=0.05, top_p=1.0)` returns a torch tensor [1, N] at `.sr`;
  `language_id` is one of `SUPPORTED_LANGUAGES` (23 codes, "de" and "en" among them; checked, ValueError
  otherwise). `generate()` with `audio_prompt_path` redoes the reference's conditioning every call, so the adapter calls
  `prepare_conditionals` once per reference. Without a reference it uses the `conds.pt` of the model repository
  (from_local loads it when present: unverified that the repository has it). It pins torch==2.6.0, torchaudio==2.6.0,
  transformers==5.2.0, numpy<2 (Python <3.13), librosa==0.11.0, resemble-perth>=1.0.0 and gradio==6.8.0.
  Unverified: speed and quality on MPS, that torch 2.6.0 and transformers 5.2.0 work together (upstream's pins).

zonos (Zyphra/Zonos, GitHub; no release, no tag; PyPI's `zonos` 0.1.0.dev0 is NOT this repository's package, do
  not use it). Pinned to commit bc40d98e1e1ab54fc65c483be127a90e3c7c0645 (2025-03-05, the newest commit on 2026-12-10;
  raw files read). `from zonos.model import Zonos`; `Zonos.from_pretrained("Zyphra/Zonos-v0.1-transformer",
  device=...)`; `model.make_speaker_embedding(wav, sr)` (wav a tensor from `torchaudio.load`); `from zonos.conditioning
  import make_cond_dict` with `text, language, speaker, emotion (8 floats: Happiness, Sadness, Disgust, Fear,
  Surprise, Anger, Other, Neutral), fmax, pitch_std, speaking_rate, device` (the tensors go to `device`, whose default
  is the CPU: the adapter passes `model.device`); `model.prepare_conditioning(cond_dict)`; `model.generate(
  conditioning, max_new_tokens=86*30, cfg_scale=2.0, sampling_params=dict(min_p=0.1), progress_bar=True,
  disable_torch_compile=False, ...)` returns codes; `model.autoencoder.decode(codes).cpu()` [1, 1, N] at
  `model.autoencoder.sampling_rate` (44100). Language codes are espeak's ("de", "en-us", ...).
  Three traps found in the source: (1) `zonos.utils.get_device()` picks CUDA or the CPU and has MPS commented out
  ("MPS breaks for whatever reason"): the adapter passes `device` itself and, when the MPS run fails, retries on
  the CPU; (2) on macOS `zonos.conditioning` sets PHONEMIZER_ESPEAK_LIBRARY to /opt/homebrew/lib/libespeak-ng.dylib
  when it is imported: without Homebrew the adapter points phonemizer at the library of the `espeakng-loader` wheel
  (`EspeakWrapper.set_library`, which beats the variable; and ESPEAK_DATA_PATH), unverified on the Mac; (3) the
  hybrid model needs mamba-ssm (CUDA): only "Zyphra/Zonos-v0.1-transformer" is used.
  Measured on the Mac (2026-12-10): MPS aborts the process (LLVM: "mps.matmul" on bf16 tensors cannot infer its
  result type) - no exception, so no fallback: "auto" is the CPU for Zonos (real-time factor about 4.6 on an M5 Max);
  the commit's pyproject finds only the package `zonos` (`include = ["zonos"]`), not `zonos.backbone`, so an install
  from the tarball lacks it: put the unpacked source first on PYTHONPATH. Chatterbox's watermarker (resemble-perth)
  imports pkg_resources: its venv needs `setuptools<81`, or Perth is None and the model refuses to load. `torch.compile` is switched off
  (`disable_torch_compile=True`) unless `--compile`. Unverified: that the transformer model runs on MPS at all, bfloat16
  on MPS, and a missing speaker (the code accepts None; what it sounds like is unknown).

mlx-audio 0.6.8 (PyPI, 2026-11-23, MIT; sdist read; 0.6.9 of 2026-11-30 and 0.6.10 of 2026-12-07 are younger than 14
  days). Orpheus is its `llama` model (`mlx_audio/tts/models/llama/llama.py`), picked by the repository's config
  ("model_type": "llama"). `from mlx_audio.tts.utils import load_model`; `model = load_model(model_path=ID)`;
  `model.generate(text, voice=None ("tara"), temperature=0.6, top_p=0.8, split_pattern="\\n", max_tokens=None,
  verbose=False, ref_audio=None, ref_text=None, **kwargs (repetition_penalty=1.3, top_k))` is a generator of
  results with `.audio` (an mlx array), `.sample_rate` (24000) and `.real_time_factor`; the text is sent as
  "voice: text". Importing the model loads the SNAC codec `mlx-community/snac_24khz` from Hugging Face. mlx-audio has an
  experimental `ref_audio` + `ref_text` path for Orpheus that prints "Audio cloning doesn't work reliably on
  Orpheus": this tool does not use it (Orpheus has no zero-shot cloning; a voice needs fine-tuning). The German model:
  `canopylabs/3b-de-ft-research_release` (gated on Hugging Face: access must be asked for; the card says apache-2.0, based
  on Llama 3.2: the Llama 3.2 licence applies, and it is a research release); its ungated MLX conversion
  `mlx-community/3b-de-ft-research_release-bf16` (revision 11310081e1c1b1eaf0dcf99ca5a4fdace758a5d0, Apr 2025, its card
  says "pip install -U mlx-audio" and `python -m mlx_audio.tts.generate --model ...`) is the default here; `-8bit`,
  `-6bit`, `-4bit` also exist. UNVERIFIED: the German voice names (jana, thomas, max are what Canopy's release post
  lists as far as remembered; the post could not be fetched and the model card is gated): `--voice` takes any name;
  that mlx-audio's tokenizer (its default `mlx-community/orpheus-3b-0.1-ft-bf16`, the English model's) serves the German
  model; that the German model runs through the `llama` model of mlx-audio at all.

faster-whisper 1.2.1 (2025-10-31; wheel read): `WhisperModel(size, device="cpu", compute_type="int8")` and
  `.transcribe(path, language=None)` -> (segments with `.text`, info with `.language`). openai-whisper
  (20250625): `whisper.load_model(size).transcribe(path, language=None)` -> {"text", "language"}: from memory,
  unverified. Demucs 4.1.0 (2026-07-11): the `--two-stems=vocals -o DIR FILE` command line is from memory,
  unverified; it writes DIR/htdemucs/NAME/vocals.wav.

Requirements per venv, for the Mac (Apple silicon), `uv pip install --exclude-newer 2026-11-26T00:00:00Z` so that
every release, the dependencies' too, is at least 14 days old on 2026-12-10. The direct pins; after the first good
install freeze the exact set (`uv pip freeze > requirements.lock`):

    # ~/sandbox-ai-research/tts/chatterbox   (Python 3.11)
    chatterbox-tts==0.1.7
    setuptools<81            # resemble-perth (the watermark) imports pkg_resources
    imageio-ffmpeg==0.7.0    # an ffmpeg for prepare and ab, in each venv unless one is on PATH
    # ~/sandbox-ai-research/tts/zonos        (Python 3.11)
    zonos @ https://github.com/Zyphra/Zonos/archive/bc40d98e1e1ab54fc65c483be127a90e3c7c0645.tar.gz
    #   (and the same tarball unpacked, first on PYTHONPATH: the install lacks zonos.backbone)
    torch==2.6.0
    torchaudio==2.6.0
    transformers==4.49.0     # the era of that commit (2025-02-17); newer ones are untested with it
    phonemizer==3.3.0
    espeakng-loader==0.2.4   # espeak-ng without Homebrew
    imageio-ffmpeg==0.7.0
    # ~/sandbox-ai-research/tts/orpheus      (Python 3.11 or newer)
    mlx-audio==0.6.8
    imageio-ffmpeg==0.7.0
    # a fourth venv for `prepare` (no engine needed): imageio-ffmpeg==0.7.0 faster-whisper==1.2.1, and for --separate
    # demucs==4.1.0 (heavy: it brings torch)

Seeds: `--seed` (default 1234) seeds python's random, torch (and its MPS generator) or MLX before each text, so a render
repeats on the same machine and versions; across machines or devices the samples differ. The real-time factor
(compute seconds per audio second; under 1 is faster than real time) is printed and, in `ab`, written to key.json.
"""
import argparse
from array import array
import html
import importlib.util
import json
import math
import os
from pathlib import Path
import random
import re
import shutil
import subprocess
import sys
import time
import wave

# No telemetry, before any import of an engine (Hugging Face, Gradio): never switchable.
os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
os.environ["DO_NOT_TRACK"] = "1"
os.environ["GRADIO_ANALYTICS_ENABLED"] = "False"

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import narrate  # noqa: E402  (the standard library only at import: Piper is imported when a voice is used)
import pronunciation  # noqa: E402

TARGET_LUFS = -16.0
CLIP_RATE = 24000
DEFAULT_SEED = 1234
MAX_SENTENCE_CHARS = 240
SILENCE_FLOOR_DB = -40.0     # a 20 ms frame quieter than this counts as silence in the quality score
DROP_SILENCE = 0.5           # a clip with more silence than this is dropped
DROP_CLIPPING = 0.005        # ... and one with more of its samples at full scale
IDEAL_SECONDS = 10.0
LANGUAGES = {"de": "de", "en": "en"}


class VoiceError(Exception):
    """A problem to tell the user in a line (no traceback)."""


# ---------------------------------------------------------------------------------------------------------------
# Text: hints and sentences
# ---------------------------------------------------------------------------------------------------------------

# German respellings of the most frequent English terms, for engines that read text the German way. A first guess,
# NOT tested by listening: the list `hints --seed` writes is meant to be listened to and corrected.
RESPELL = {
    "Sandbox": "Sändbocks", "Sandboxen": "Sändbocksis", "Workspace": "Wörkspeis", "Workspaces": "Wörkspeisis",
    "Session": "Ssäschn", "Sessions": "Ssäschns", "Proxy": "Proksi", "Board": "Bord", "Plugin": "Plaginn",
    "Hook": "Huck", "Container": "Konteiner", "Image": "Immidsch", "Token": "Tohkn", "Shell": "Schell",
    "Tab": "Täb", "Push": "Pusch", "Commit": "Kommit", "Server": "Sörwer", "Browser": "Brauser",
    "Download": "Daunloud", "Update": "Apdeit", "Login": "Loggin", "Cloud": "Klaud", "Host": "Houst",
    "Setup": "Settapp", "Release": "Rilies", "Kit": "Kitt", "Agents": "Eidschents", "Desktop": "Desktopp",
    "Preset": "Priset", "Presets": "Prisets", "Key": "Kie", "live": "leif", "Prompt": "Prommt",
    "MCP": "Em Ssi Pi", "LLM": "El El Em", "VPN": "Fau Pe En", "API": "Ei Pi Ei", "CLI": "Ssi El Ei",
    "SSH": "Es Es Eitsch", "URL": "Ju Ar El", "JSON": "Dscheisn", "GitHub": "Gitthabb", "Python": "Peisen",
    "Claude": "Klohd", "macOS": "Mäck O Es", "Podman": "Podmän", "Kill-Switch": "Kill Switsch",
}


def seed_hints(lexicon=None, respell=None):
    """The starting hints {term: spelling}: every lexicon term whose value is a plain spelling (an /IPA/ value
    is left out: these engines take no phonemes) and differs from the term, then RESPELL over it."""
    lexicon = pronunciation.LEXICON if lexicon is None else lexicon
    hints = {}
    for term, value in lexicon.items():
        if value.startswith("/") and value.endswith("/"):
            continue
        if value != term:
            hints[term] = value
    hints.update(RESPELL if respell is None else respell)
    return dict(sorted(hints.items(), key=lambda kv: kv[0].lower()))


def load_hints(path=None, base=None):
    """BASE (default: the seed) with the entries of the JSON file PATH over it."""
    hints = dict(seed_hints() if base is None else base)
    if path:
        try:
            data = json.loads(Path(path).expanduser().read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            raise VoiceError(f"cannot read the hints {path}: {error}")
        if not isinstance(data, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in data.items()):
            raise VoiceError(f"{path}: a JSON object of term -> spelling (strings) is expected")
        hints.update(data)
    return hints


def measured_hints_path(engine, lang):
    """docs/video/hints/ENGINE-LANG.json: the spellings measured for ENGINE (each term in a carrier sentence in a few
    spellings, a phoneme recognizer against the term's English phonemes: the closest one) - see hints/README.md."""
    return Path(__file__).resolve().parent / "hints" / f"{engine}-{lang}.json"


def engine_hints(engine, lang, path=None):
    """The hints for ENGINE in LANG: the seed, the measured spellings of that engine over it (where measured), then
    the file PATH (--hints) over those."""
    measured = measured_hints_path(engine, lang)
    base = load_hints(measured) if measured.is_file() else seed_hints()
    return load_hints(path, base) if path else base


def apply_hints(text, hints):
    """TEXT with every whole word (or term of several words) of HINTS replaced by its spelling: the longest term
    first, case as written, in one pass (a spelling is never hinted again). A hyphen or a space is a boundary, so
    "MCP-Server" is the terms "MCP" and "Server"."""
    if not hints:
        return text
    keys = sorted((k for k in hints if k), key=len, reverse=True)
    pattern = re.compile(rf"(?<!{narrate.WORD})(?:" + "|".join(re.escape(k) for k in keys) + rf")(?!{narrate.WORD})")
    return pattern.sub(lambda m: hints[m.group(0)], text)


_ABBREVIATIONS = re.compile(
    r"(?<![A-Za-zÄÖÜäöüß])(?:z\.\s?B|d\.\s?h|u\.\s?a|u\.\s?U|o\.\s?ä|i\.\s?d\.\s?R|usw|bzw|ca|vgl|ggf|evtl|inkl|Nr|"
    r"etc|Dr|Prof|St|sog|bspw)\.")
_MARK = "\x00"


def _cut_long(sentence, limit):
    """SENTENCE as [pieces] of at most LIMIT characters where it has a comma, semicolon or colon near its middle."""
    if len(sentence) <= limit:
        return [sentence]
    middle = len(sentence) / 2
    cuts = [m.end() for m in re.finditer(r"[,;:]\s+", sentence) if 20 <= m.end() <= len(sentence) - 20]
    if not cuts:
        return [sentence]
    at = min(cuts, key=lambda c: abs(c - middle))
    return _cut_long(sentence[:at].strip(), limit) + _cut_long(sentence[at:].strip(), limit)


def split_sentences(text, limit=MAX_SENTENCE_CHARS):
    """TEXT as [sentence]: cut after . ! ? (not inside "z. B.", "d. h.", numbers like 0.1.95), a sentence longer
    than LIMIT also at its commas. An ordinal ("am 3. Dezember") is cut like a sentence's end: not told apart."""
    text = _ABBREVIATIONS.sub(lambda m: m.group(0).replace(".", _MARK), " ".join(text.split()))
    pieces = re.split(r"(?<=[.!?…])([\"')\]»“”]*)\s+(?=\S)", text)
    # re.split with a group returns [sentence, closer, sentence, closer, ...]: put the closers back
    sentences, current = [], ""
    for index, piece in enumerate(pieces):
        if index % 2 == 0:
            if current:
                sentences.append(current)
            current = piece
        else:
            current += piece
    if current:
        sentences.append(current)
    result = []
    for sentence in sentences:
        sentence = sentence.replace(_MARK, ".").strip()
        if sentence:
            result.extend(_cut_long(sentence, limit))
    return result


PASSAGE_CHARS = 300  # one generation of the engines: a caption up to this long is said as one, in its context


def group_passages(sentences, limit=PASSAGE_CHARS):
    """SENTENCES joined into the fewest passages of at most LIMIT characters, cut only between sentences."""
    passages, current = [], ""
    for sentence in sentences:
        joined = f"{current} {sentence}" if current else sentence
        if current and len(joined) > limit:
            passages.append(current)
            current = sentence
        else:
            current = joined
    if current:
        passages.append(current)
    return passages


def prepare_text(text, hints=None, limit=MAX_SENTENCE_CHARS, passage=True):
    """TEXT as the pieces to speak: narrate.spoken(), then the hints, then split_sentences(); with PASSAGE (the
    default) the sentences together as passages (group_passages): an engine given a whole caption reads it in
    context - its pauses and its stress follow the meaning - where sentence by sentence each was read alone."""
    sentences = split_sentences(apply_hints(narrate.spoken(text), hints), limit)
    return group_passages(sentences) if passage else sentences


# ---------------------------------------------------------------------------------------------------------------
# Audio on the standard library (samples as array('f') in -1 .. 1)
# ---------------------------------------------------------------------------------------------------------------

def to_samples(value):
    """Samples of an engine's output (a torch tensor, a numpy or MLX array, a list) as a flat array('f')."""
    if hasattr(value, "detach"):
        value = value.detach()
    if hasattr(value, "cpu"):
        value = value.cpu()
    if hasattr(value, "float") and hasattr(value, "reshape"):
        value = value.float()
    if hasattr(value, "reshape"):
        value = value.reshape(-1)
    if hasattr(value, "tolist"):
        value = value.tolist()
    flat = []
    stack = [value]
    while stack:  # a nested list (a channel list, ...) in order
        item = stack.pop()
        if isinstance(item, (list, tuple)):
            stack.extend(reversed(item))
        else:
            flat.append(item)
    return array("f", flat)


def join_audio(parts, rate, pause):
    """The samples PARTS one after the other with PAUSE seconds of silence between them."""
    silence = array("f", bytes(4 * int(rate * pause)))
    joined = array("f")
    for index, part in enumerate(parts):
        if index:
            joined.extend(silence)
        joined.extend(part)
    return joined


def write_wav(path, samples, rate):
    """SAMPLES (floats -1 .. 1) as a mono 16-bit WAV."""
    pcm = array("h", (max(-32768, min(32767, int(round(s * 32767)))) for s in samples))
    if sys.byteorder == "big":
        pcm.byteswap()
    tmp = Path(f"{path}.part")
    with wave.open(str(tmp), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes(pcm.tobytes())
    tmp.replace(path)


def read_wav(path):
    """(array('h') of the first channel, rate) of a 16-bit WAV."""
    with wave.open(str(path), "rb") as f:
        if f.getsampwidth() != 2:
            raise VoiceError(f"{path}: a 16-bit WAV is expected")
        channels, rate = f.getnchannels(), f.getframerate()
        pcm = array("h")
        pcm.frombytes(f.readframes(f.getnframes()))
    if sys.byteorder == "big":
        pcm.byteswap()
    return (pcm[::channels] if channels > 1 else pcm), rate


def analyse_pcm(pcm, rate):
    """{seconds, peak, rms_dbfs, silence_ratio, clip_ratio} of PCM (array('h'))."""
    count = len(pcm)
    if not count:
        return {"seconds": 0.0, "peak": 0.0, "rms_dbfs": -120.0, "silence_ratio": 1.0, "clip_ratio": 0.0}
    peak = max(max(pcm), -min(pcm))
    clipped = sum(1 for s in pcm if s >= 32700 or s <= -32700)
    squares = sum(s * s for s in pcm) / count
    rms_db = 10 * math.log10(squares / 32768 ** 2) if squares else -120.0
    frame = max(1, int(rate * 0.02))
    quiet = frames = 0
    floor = 32768 ** 2 * 10 ** (SILENCE_FLOOR_DB / 10)
    for start in range(0, count - frame + 1, frame):
        frames += 1
        if sum(s * s for s in pcm[start:start + frame]) / frame < floor:
            quiet += 1
    return {"seconds": count / rate, "peak": peak / 32768, "rms_dbfs": round(rms_db, 2),
            "silence_ratio": (quiet / frames) if frames else 1.0, "clip_ratio": clipped / count}


def quality_score(stats):
    """0 .. 100 for a reference clip: duration near 10 s (40), little silence (40), no clipping (20)."""
    duration = max(0.0, 1 - abs(stats["seconds"] - IDEAL_SECONDS) / IDEAL_SECONDS)
    silence = 1 - min(1.0, stats["silence_ratio"] / DROP_SILENCE)
    clipping = max(0.0, 1 - stats["clip_ratio"] / DROP_CLIPPING)
    return round(100 * (0.4 * duration + 0.4 * silence + 0.2 * clipping), 1)


def drop_reason(stats):
    """Why a clip is no reference ("mostly silence", "clipped", "too short"), else None."""
    if stats["seconds"] < 1.0:
        return "too short"
    if stats["silence_ratio"] > DROP_SILENCE:
        return "mostly silence"
    if stats["clip_ratio"] > DROP_CLIPPING:
        return "clipped"
    return None


def rank_clips(clips):
    """CLIPS ([dict with "score"]) best first, each with its "rank" (1 = best); ties keep their order."""
    ordered = sorted(clips, key=lambda c: -c["score"])
    for number, clip in enumerate(ordered, 1):
        clip["rank"] = number
    return ordered


# ---------------------------------------------------------------------------------------------------------------
# ffmpeg: silences, clip plan, loudness
# ---------------------------------------------------------------------------------------------------------------

def find_ffmpeg():
    """ffmpeg from PATH, else the binary of imageio-ffmpeg."""
    found = shutil.which("ffmpeg")
    if found:
        return found
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        raise VoiceError("no ffmpeg: put one on PATH or `pip install imageio-ffmpeg` into this Python")


def run_ffmpeg(ffmpeg, args):
    """Run ffmpeg with ARGS; its stderr text (silencedetect and ebur128 write there)."""
    done = subprocess.run([ffmpeg, "-hide_banner", "-nostdin", *args], capture_output=True, text=True,
                          errors="replace")
    if done.returncode:
        raise VoiceError(f"ffmpeg failed ({' '.join(args[:6])} ...): {done.stderr.strip()[-400:]}")
    return done.stderr


def run_cmd(command):
    """Run a whole ffmpeg command line (from clip_command, normalise_command)."""
    done = subprocess.run(command, capture_output=True, text=True, errors="replace")
    if done.returncode:
        raise VoiceError(f"ffmpeg failed: {done.stderr.strip()[-400:]}")


def parse_silencedetect(stderr, duration):
    """[(start, end)] of the silences in ffmpeg's silencedetect output; a silence still open at the end of the
    file ends at DURATION, a start before 0 is 0."""
    silences, start = [], None
    for line in stderr.splitlines():
        found = re.search(r"silence_start:\s*(-?[0-9.]+(?:e-?\d+)?)", line)
        if found:
            start = max(0.0, float(found.group(1)))
            continue
        found = re.search(r"silence_end:\s*(-?[0-9.]+(?:e-?\d+)?)", line)
        if found and start is not None:
            silences.append((start, min(duration, float(found.group(1)))))
            start = None
    if start is not None and start < duration:
        silences.append((start, duration))
    return silences


def parse_ebur128(stderr):
    """The integrated loudness (LUFS) from ffmpeg's ebur128 summary, or None."""
    found = re.findall(r"^\s*I:\s*(-?[0-9.]+)\s*LUFS", stderr, re.M)
    return float(found[-1]) if found else None


def speech_spans(silences, duration, min_span=0.15):
    """The stretches between SILENCES, [(start, end, gap_before, gap_after)] (a gap is the neighbouring silence's
    length, 0 at the file's ends)."""
    spans, at, gap = [], 0.0, 0.0
    for start, end in sorted(silences):
        if start - at >= min_span:
            spans.append([at, start, gap, end - start])
        gap = end - start if start - at >= min_span else gap + (end - at)
        at = max(at, end)
    if duration - at >= min_span:
        spans.append([at, duration, gap, 0.0])
    return [tuple(s) for s in spans]


def plan_clips(silences, duration, min_s=5.0, max_s=15.0, pad=0.12, long_pause=0.6):
    """[(start, end)] of the clips of one recording: the stretches of speech between SILENCES put together until the
    clip is at least MIN_S long and the next pause is LONG_PAUSE or more, or the next stretch would pass MAX_S; a
    stretch longer than MAX_S is cut into equal parts; a rest shorter than MIN_S joins the clip before it when
    that stays within MAX_S, else it is dropped. Each clip keeps up to PAD seconds of the silence around it."""
    spans = []
    for start, end, before, after in speech_spans(silences, duration):
        length = end - start
        if length > max_s:  # no silence to cut at: equal parts
            parts = math.ceil(length / max_s)
            step = length / parts
            for index in range(parts):
                spans.append((start + index * step, start + (index + 1) * step,
                              before if index == 0 else 0.0, after if index == parts - 1 else 0.0))
        else:
            spans.append((start, end, before, after))
    groups, current = [], []
    for span in spans:
        if current and (span[1] - current[0][0] > max_s or
                        (current[-1][1] - current[0][0] >= min_s and span[2] >= long_pause)):
            groups.append(current)
            current = []
        current.append(span)
    if current:
        groups.append(current)
    if len(groups) > 1 and groups[-1][-1][1] - groups[-1][0][0] < min_s:
        if groups[-1][-1][1] - groups[-2][0][0] <= max_s:
            groups[-2].extend(groups.pop())
    clips = []
    for group in groups:
        start, end = group[0][0], group[-1][1]
        if end - start < min_s:
            continue
        start = max(0.0, start - min(pad, group[0][2] / 2))
        end = min(duration, end + min(pad, group[-1][3] / 2))
        clips.append((round(start, 3), round(end, 3)))
    return clips


def group_pieces(pieces, min_s=5.0, max_s=15.0):
    """PIECES [(name, seconds)] in order as groups of whole pieces of MIN_S to MAX_S seconds, for recordings that are
    each shorter than MIN_S (a dataset of single sentences): [[index, ...]]; a rest under MIN_S is dropped."""
    groups, current, total = [], [], 0.0
    for index, (_name, seconds) in enumerate(pieces):
        if current and total + seconds > max_s:
            groups.append((current, total))
            current, total = [], 0.0
        current.append(index)
        total += seconds
    if current:
        groups.append((current, total))
    return [g for g, t in groups if t >= min_s]


def clip_command(ffmpeg, pieces, out, rate=CLIP_RATE, lufs=TARGET_LUFS):
    """The ffmpeg command line that cuts PIECES [(wav, start, end)], joins them, normalises the loudness to LUFS
    (loudnorm, I=LUFS) and writes a mono 16-bit WAV of RATE Hz to OUT."""
    command = [ffmpeg, "-hide_banner", "-nostdin", "-loglevel", "error", "-y"]
    for wav, start, end in pieces:
        command += ["-ss", f"{start:.3f}", "-t", f"{end - start:.3f}", "-i", str(wav)]
    inputs = "".join(f"[{i}:a]" for i in range(len(pieces)))
    graph = f"{inputs}concat=n={len(pieces)}:v=0:a=1,loudnorm=I={lufs:g}:TP=-1.5:LRA=11[a]"
    return command + ["-filter_complex", graph, "-map", "[a]", "-ac", "1", "-ar", str(rate),
                      "-c:a", "pcm_s16le", str(out)]


def normalise_command(ffmpeg, source, out, rate, lufs=TARGET_LUFS):
    """The ffmpeg command line that gives SOURCE the loudness LUFS (the same for every sample of a listening test),
    keeping its sample rate (loudnorm itself would write 192 kHz)."""
    return [ffmpeg, "-hide_banner", "-nostdin", "-loglevel", "error", "-y", "-i", str(source),
            "-af", f"loudnorm=I={lufs:g}:TP=-1.5:LRA=11", "-ac", "1", "-ar", str(rate), "-c:a", "pcm_s16le", str(out)]


def measure_lufs(ffmpeg, path):
    """The integrated loudness of PATH (LUFS), or None."""
    return parse_ebur128(run_ffmpeg(ffmpeg, ["-i", str(path), "-af", "ebur128", "-f", "null", "-"]))


# ---------------------------------------------------------------------------------------------------------------
# Privacy: no output in a git work tree
# ---------------------------------------------------------------------------------------------------------------

def inside_git_work_tree(path):
    """True when PATH (it need not exist yet) is inside a git work tree: `git rev-parse --is-inside-work-tree` from
    its nearest existing folder, and, where git cannot say (not installed, an unsafe-owner refusal), a `.git` in any
    folder above."""
    folder = Path(path).expanduser().resolve()
    while not folder.exists() and folder != folder.parent:
        folder = folder.parent
    if folder.is_file():
        folder = folder.parent
    try:
        done = subprocess.run(["git", "-C", str(folder), "rev-parse", "--is-inside-work-tree"],
                              capture_output=True, text=True, timeout=20)
        if done.returncode == 0 and done.stdout.strip() == "true":
            return True
    except (OSError, subprocess.SubprocessError):
        pass
    return any((parent / ".git").exists() for parent in [folder, *folder.parents])


def refuse_in_repo(path, allow=False):
    """Raise VoiceError when PATH is inside a git work tree and ALLOW is not set: a voice's clips and speech are
    personal data and must not be committed or pushed by accident."""
    if not allow and inside_git_work_tree(path):
        raise VoiceError(f"{path} is inside a git work tree: recordings, clips and speech of a voice must stay out of "
                         "a repository. Choose a folder outside it, or give --allow-in-repo (it is then on you to keep "
                         "it out of every commit).")


# ---------------------------------------------------------------------------------------------------------------
# Engines
# ---------------------------------------------------------------------------------------------------------------

def _opt_float(value):
    return float(value)


def parse_emotion(value):
    """Zonos' emotion vector from "0.1,0,0,0,0,0,0.2,0.7" (the eight weights in the order of EMOTIONS) or from
    names "happiness=0.6,neutral=0.4" (the others 0)."""
    if isinstance(value, (list, tuple)):
        weights = [float(v) for v in value]
    elif "=" in str(value):
        named = {}
        for part in str(value).split(","):
            name, _, number = part.partition("=")
            if name.strip().lower() not in EMOTIONS:
                raise VoiceError(f"emotion {name.strip()!r}: one of {', '.join(EMOTIONS)}")
            named[name.strip().lower()] = float(number)
        weights = [named.get(name, 0.0) for name in EMOTIONS]
    else:
        weights = [float(v) for v in str(value).split(",")]
    if len(weights) != len(EMOTIONS) or sum(weights) <= 0 or min(weights) < 0:
        raise VoiceError(f"emotion: eight weights of 0 or more ({', '.join(EMOTIONS)}), not all 0")
    return weights


EMOTIONS = ("happiness", "sadness", "disgust", "fear", "surprise", "anger", "other", "neutral")

# the options each engine takes (name -> converter); `say` takes them as --name-with-dashes, `ab` as JSON keys
ENGINE_OPTIONS = {
    "chatterbox": {"exaggeration": _opt_float, "cfg_weight": _opt_float, "temperature": _opt_float,
                   "repetition_penalty": _opt_float, "min_p": _opt_float, "top_p": _opt_float},
    "zonos": {"emotion": parse_emotion, "speaking_rate": _opt_float, "pitch_std": _opt_float, "fmax": _opt_float,
              "cfg_scale": _opt_float, "min_p": _opt_float, "temperature": _opt_float, "max_new_tokens": int,
              "model": str},
    "orpheus": {"model": str, "voice": str, "temperature": _opt_float, "top_p": _opt_float,
                "repetition_penalty": _opt_float, "max_tokens": int},
}
ENGINES = tuple(ENGINE_OPTIONS)


def clean_options(engine, given, strict=True):
    """GIVEN ({name: value}) converted for ENGINE. A name the engine does not have is an error, or with STRICT
    false it is skipped (a settings list for several engines)."""
    known, clean = ENGINE_OPTIONS[engine], {}
    for name, value in (given or {}).items():
        name = name.replace("-", "_")
        if name not in known:
            if strict:
                raise VoiceError(f"{engine} has no option {name!r} (it has: {', '.join(known)})")
            continue
        if value is None:
            continue
        try:
            clean[name] = known[name](value)
        except (TypeError, ValueError) as error:
            raise VoiceError(f"{engine}: option {name}={value!r}: {error}")
    return clean


def detect_device(requested="auto"):
    """"mps" when PyTorch has it, else "cpu" (REQUESTED "mps" or "cpu" is taken as it is). Imports torch."""
    if requested in ("mps", "cpu", "cuda"):
        return requested
    import torch
    mps = getattr(torch.backends, "mps", None)
    return "mps" if mps is not None and mps.is_available() else "cpu"


def seed_everything(seed, torch_module=None):
    """Seed python's random and, when they are loaded, torch (with its MPS generator) and numpy."""
    random.seed(seed)
    torch_module = torch_module or sys.modules.get("torch")
    if torch_module is not None:
        torch_module.manual_seed(seed)
        mps = getattr(torch_module, "mps", None)
        if mps is not None and hasattr(mps, "manual_seed"):
            try:
                mps.manual_seed(seed)
            except Exception:
                pass
    numpy = sys.modules.get("numpy")
    if numpy is not None:
        numpy.random.seed(seed % 2 ** 32)


class Engine:
    """An engine: load() once, then synth(text, lang, ref) -> (samples array('f'), rate) for one sentence."""
    name = ""
    clones = False

    def __init__(self, options=None, device="auto", seed=DEFAULT_SEED):
        self.options = clean_options(self.name, options)
        self.device = device
        self.seed_value = seed
        self.model = None

    def load(self):
        raise NotImplementedError

    def unload(self):
        self.model = None

    def seed(self, seed):
        seed_everything(seed)

    def synth(self, text, lang, ref=None):
        raise NotImplementedError


class ChatterboxEngine(Engine):
    """Chatterbox Multilingual (Resemble AI, MIT): zero-shot cloning from a reference clip. Perth's watermark stays."""
    name = "chatterbox"
    clones = True
    _ref = None

    def load(self):
        import torch  # noqa: F401  (chatterbox needs it; also the seed)
        from chatterbox.mtl_tts import ChatterboxMultilingualTTS
        self.device = detect_device(self.device)
        self.model = ChatterboxMultilingualTTS.from_pretrained(device=self.device)
        self._ref = None

    def unload(self):
        self.model = None
        self._ref = None

    def synth(self, text, lang, ref=None):
        if ref and ref != self._ref:  # generate(audio_prompt_path=...) would redo this for every sentence
            self.model.prepare_conditionals(str(ref), exaggeration=self.options.get("exaggeration", 0.5))
            self._ref = ref
        elif not ref and self._ref is None and getattr(self.model, "conds", None) is None:
            raise VoiceError("chatterbox: give --ref (a clip of the voice to clone)")
        arguments = dict(self.options)  # exaggeration, cfg_weight, temperature, ... as the user gave them
        wav = self.model.generate(text, language_id=lang, **arguments)
        return to_samples(wav), int(self.model.sr)


class ZonosEngine(Engine):
    """Zonos v0.1 transformer (Zyphra, Apache-2.0): cloning from a reference clip's speaker embedding."""
    name = "zonos"
    clones = True
    REPO = {"transformer": "Zyphra/Zonos-v0.1-transformer", "hybrid": "Zyphra/Zonos-v0.1-hybrid"}
    LANG = {"de": "de", "en": "en-us"}

    def __init__(self, options=None, device="auto", seed=DEFAULT_SEED, compile=False):
        super().__init__(options, device, seed)
        self.compile = compile
        self._speakers = {}

    def load(self):
        import torch  # noqa: F401
        from zonos.model import Zonos
        setup_espeak()  # after the import above: zonos.conditioning sets a Homebrew path on macOS
        # (MPS aborts the whole process in a bf16 matmul - an LLVM error, no exception to fall back from: measured on
        # an M5 Max, 2026-12-10; "auto" is the CPU for Zonos, --device mps still asks for it)
        self.device = "cpu" if self.device == "auto" else detect_device(self.device)
        name = self.options.get("model", "transformer")
        if name == "hybrid" and sys.platform == "darwin":
            raise VoiceError("zonos: the hybrid model needs mamba-ssm (CUDA); on a Mac only 'transformer' runs")
        self.model = Zonos.from_pretrained(self.REPO.get(name, name), device=self.device)
        self._speakers = {}

    def unload(self):
        self.model = None
        self._speakers = {}

    def _speaker(self, ref):
        if not ref:
            return None
        if ref not in self._speakers:
            import torchaudio
            wav, rate = torchaudio.load(str(ref))
            self._speakers[ref] = self.model.make_speaker_embedding(wav, rate)
        return self._speakers[ref]

    def synth(self, text, lang, ref=None):
        from zonos.conditioning import make_cond_dict
        options = self.options
        cond = {key: options[key] for key in ("emotion", "speaking_rate", "pitch_std", "fmax") if key in options}
        cond_dict = make_cond_dict(text=text, language=self.LANG.get(lang, lang), speaker=self._speaker(ref),
                                   device=self.model.device, **cond)
        conditioning = self.model.prepare_conditioning(cond_dict)
        generate = {"progress_bar": False, "disable_torch_compile": not self.compile}
        if "cfg_scale" in options:
            generate["cfg_scale"] = options["cfg_scale"]
        if "max_new_tokens" in options:
            generate["max_new_tokens"] = options["max_new_tokens"]
        sampling = {key: options[key] for key in ("min_p", "temperature") if key in options}
        if sampling:  # the upstream default is dict(min_p=0.1): keep it when only the temperature is given
            generate["sampling_params"] = {"min_p": 0.1, **sampling}
        codes = self.model.generate(conditioning, **generate)
        wavs = self.model.autoencoder.decode(codes).cpu()
        return to_samples(wavs[0]), int(self.model.autoencoder.sampling_rate)


def setup_espeak():
    """Point phonemizer at the espeak-ng of the `espeakng-loader` wheel when it is installed (no Homebrew)."""
    try:
        import espeakng_loader
        from phonemizer.backend.espeak.wrapper import EspeakWrapper
    except ImportError:
        return False
    os.environ.setdefault("ESPEAK_DATA_PATH", espeakng_loader.get_data_path())
    EspeakWrapper.set_library(espeakng_loader.get_library_path())
    return True


class OrpheusEngine(Engine):
    """Orpheus 3B on MLX through mlx-audio (Canopy Labs; Llama 3.2 licence): fixed voices, no zero-shot cloning."""
    name = "orpheus"
    clones = False
    MODELS = {"en": ("mlx-community/orpheus-3b-0.1-ft-bf16", "tara"),
              "de": ("mlx-community/3b-de-ft-research_release-bf16", "jana")}  # "jana": unverified

    def __init__(self, options=None, device="auto", seed=DEFAULT_SEED, lang="de"):
        super().__init__(options, device, seed)
        self.lang = lang
        self.device = "mlx"
        self._warned = False

    @property
    def model_id(self):
        return self.options.get("model") or self.MODELS.get(self.lang, self.MODELS["en"])[0]

    @property
    def voice(self):
        return self.options.get("voice") or self.MODELS.get(self.lang, self.MODELS["en"])[1]

    def load(self):
        from mlx_audio.tts.utils import load_model
        self.model = load_model(model_path=self.model_id)

    def seed(self, seed):
        random.seed(seed)
        import mlx.core as mx
        mx.random.seed(seed)

    def synth(self, text, lang, ref=None):
        if ref and not self._warned:
            print("voice: orpheus does not clone a voice (--ref is ignored): it speaks with its own voices; a voice "
                  "of the user needs fine-tuning", file=sys.stderr)
            self._warned = True
        arguments = {key: self.options[key] for key in ("temperature", "top_p", "repetition_penalty", "max_tokens")
                     if key in self.options}
        parts, rate = [], 24000
        for result in self.model.generate(text, voice=self.voice, verbose=False, **arguments):
            parts.append(to_samples(result.audio))
            rate = int(result.sample_rate)
        joined = array("f")
        for part in parts:
            joined.extend(part)
        return joined, rate


ENGINE_CLASSES = {"chatterbox": ChatterboxEngine, "zonos": ZonosEngine, "orpheus": OrpheusEngine}


def make_engine(name, options=None, device="auto", seed=DEFAULT_SEED, lang="de", compile=False):
    """The adapter of the engine NAME with its OPTIONS (not loaded yet)."""
    if name not in ENGINE_CLASSES:
        raise VoiceError(f"engine {name!r}: one of {', '.join(ENGINES)}")
    if name == "orpheus":
        return OrpheusEngine(options, device, seed, lang=lang)
    if name == "zonos":
        return ZonosEngine(options, device, seed, compile=compile)
    return ChatterboxEngine(options, device, seed)


def render(engine, sentences, lang, ref, seed, fallback=True):
    """(samples, rate, seconds of compute) of SENTENCES said by the loaded ENGINE, joined with narrate's pause. When a
    run on MPS fails and FALLBACK is set, the engine is loaded again on the CPU and the text said once more."""
    if not sentences:
        raise VoiceError("nothing to say: the text is empty")
    for attempt in (0, 1):
        started = time.perf_counter()
        try:
            engine.seed(seed)
            parts, rate = [], None
            for sentence in sentences:
                samples, rate = engine.synth(sentence, lang, ref)
                parts.append(samples)
            audio = join_audio(parts, rate, narrate.SENTENCE_PAUSE)
            return audio, rate, time.perf_counter() - started
        except VoiceError:
            raise
        except Exception as error:
            if attempt or not fallback or engine.device != "mps":
                raise VoiceError(f"{engine.name} failed ({type(error).__name__}: {error})")
            print(f"voice: {engine.name} failed on mps ({type(error).__name__}: {error}); trying the CPU",
                  file=sys.stderr)
            engine.unload()
            engine.device = "cpu"
            engine.load()


# ---------------------------------------------------------------------------------------------------------------
# prepare: recordings -> reference clips
# ---------------------------------------------------------------------------------------------------------------

AUDIO_SUFFIXES = {".wav", ".mp3", ".m4a", ".mp4", ".mkv", ".webm", ".flac", ".ogg", ".opus", ".mov", ".aac"}


def collect_sources(paths):
    """The files of PATHS (a folder gives its audio and video files, sorted) as [Path]."""
    files = []
    for item in paths:
        path = Path(item).expanduser()
        if path.is_dir():
            files += sorted(p for p in path.rglob("*") if p.is_file() and p.suffix.lower() in AUDIO_SUFFIXES)
        elif path.is_file():
            files.append(path)
        else:
            raise VoiceError(f"{item}: no such file")
    if not files:
        raise VoiceError("no recordings given")
    return files


def separate_vocals(wav, workdir):
    """The vocals of WAV without the music, through Demucs when it is installed (a WAV path), else None with a note."""
    if importlib.util.find_spec("demucs") is None:
        print("voice: --separate needs Demucs (`pip install demucs`, into this Python); going on without it",
              file=sys.stderr)
        return None
    out = Path(workdir) / "demucs"
    done = subprocess.run([sys.executable, "-m", "demucs", "--two-stems=vocals", "-o", str(out), str(wav)],
                          capture_output=True, text=True)
    found = sorted(out.glob("*/*/vocals.wav"))
    if done.returncode or not found:
        print(f"voice: Demucs failed ({done.stderr.strip()[-200:]}); going on without it", file=sys.stderr)
        return None
    return found[0]


_WHISPER = {}


def transcribe(path, lang, size="small"):
    """(text, language) of the clip PATH with faster-whisper, else openai-whisper, else None (neither installed)."""
    if importlib.util.find_spec("faster_whisper") is not None:
        if size not in _WHISPER:
            from faster_whisper import WhisperModel
            _WHISPER[size] = WhisperModel(size, device="cpu", compute_type="int8")
        segments, info = _WHISPER[size].transcribe(str(path), language=lang)
        return " ".join(s.text.strip() for s in segments).strip(), info.language
    if importlib.util.find_spec("whisper") is not None:
        if size not in _WHISPER:
            import whisper
            _WHISPER[size] = whisper.load_model(size)
        result = _WHISPER[size].transcribe(str(path), language=lang)
        return result["text"].strip(), result.get("language", lang)
    return None


def prepare(sources, out, lang=None, min_s=5.0, max_s=15.0, separate=False, join_short=False, noise_db=-35.0,
            min_silence=0.4, whisper_size="small", do_transcribe=True, ffmpeg=None):
    """Cut SOURCES into reference clips in OUT, write OUT/manifest.json and return the manifest (a dict)."""
    ffmpeg = ffmpeg or find_ffmpeg()
    out = Path(out).expanduser()
    out.mkdir(parents=True, exist_ok=True)
    work = out / ".work"
    work.mkdir(exist_ok=True)
    can_transcribe = do_transcribe and (importlib.util.find_spec("faster_whisper") is not None or
                                        importlib.util.find_spec("whisper") is not None)
    if do_transcribe and not can_transcribe:
        print("voice: no faster-whisper or openai-whisper in this Python: the clips get no text (`pip install "
              "faster-whisper` for it)", file=sys.stderr)
    plans = []  # [(source name, [(wav, start, end)] pieces, note)]
    shorts = []  # whole short recordings for --join-short: (name, wav, seconds)
    for number, source in enumerate(collect_sources(sources), 1):
        wav = work / f"{number:03d}.wav"
        if separate:
            full = work / f"{number:03d}.full.wav"
            run_ffmpeg(ffmpeg, ["-y", "-i", str(source), "-vn", "-ac", "2", "-ar", "44100", "-c:a", "pcm_s16le",
                                str(full)])
            vocals = separate_vocals(full, work)
            run_ffmpeg(ffmpeg, ["-y", "-i", str(vocals or full), "-vn", "-ac", "1", "-ar", str(CLIP_RATE),
                                "-c:a", "pcm_s16le", str(wav)])
        else:
            run_ffmpeg(ffmpeg, ["-y", "-i", str(source), "-vn", "-ac", "1", "-ar", str(CLIP_RATE),
                                "-c:a", "pcm_s16le", str(wav)])
        with wave.open(str(wav), "rb") as f:
            duration = f.getnframes() / f.getframerate()
        if join_short and duration < min_s:
            shorts.append((source.name, wav, duration))
            continue
        report = run_ffmpeg(ffmpeg, ["-i", str(wav), "-af", f"silencedetect=noise={noise_db:g}dB:d={min_silence:g}",
                                     "-f", "null", "-"])
        for start, end in plan_clips(parse_silencedetect(report, duration), duration, min_s, max_s):
            plans.append((source.name, [(wav, start, end)]))
    for group in group_pieces([(name, seconds) for name, _wav, seconds in shorts], min_s, max_s):
        plans.append((", ".join(shorts[i][0] for i in group), [(shorts[i][1], 0.0, shorts[i][2]) for i in group]))
    clips, dropped = [], []
    for index, (name, pieces) in enumerate(plans, 1):
        target = out / f"clip-{index:03d}.wav"
        run_cmd(clip_command(ffmpeg, pieces, target))
        pcm, rate = read_wav(target)
        stats = analyse_pcm(pcm, rate)
        why = drop_reason(stats)
        if why:
            target.unlink()
            dropped.append({"source": name, "why": why, "seconds": round(stats["seconds"], 2)})
            continue
        clip = {"file": target.name, "seconds": round(stats["seconds"], 2), "loudness_lufs": measure_lufs(ffmpeg, target),
                "peak": round(stats["peak"], 3), "silence_ratio": round(stats["silence_ratio"], 3),
                "clip_ratio": round(stats["clip_ratio"], 5), "score": quality_score(stats), "source": name,
                "text": None, "language": lang}
        if can_transcribe:
            heard = transcribe(target, lang, whisper_size)
            if heard:
                clip["text"], clip["language"] = heard
        clips.append(clip)
    shutil.rmtree(work, ignore_errors=True)
    manifest = {"version": 1, "rate": CLIP_RATE, "target_lufs": TARGET_LUFS, "min": min_s, "max": max_s,
                "separated": bool(separate), "clips": rank_clips(clips), "dropped": dropped}
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return manifest


# ---------------------------------------------------------------------------------------------------------------
# ab: the blind listening test
# ---------------------------------------------------------------------------------------------------------------

def read_texts(path):
    """The texts of a file: one per line, blank lines and lines starting with # skipped."""
    lines = Path(path).expanduser().read_text(encoding="utf-8").splitlines()
    return [line.strip() for line in lines if line.strip() and not line.lstrip().startswith("#")]


def settings_for(engine, settings):
    """The option sets to render for ENGINE from the settings JSON: a list (for every engine: a key an engine lacks
    is skipped) or an object {engine or "*": [sets]} (strict); [{}] without."""
    if not settings:
        return [{}]
    if isinstance(settings, list):
        return [clean_options(engine, s, strict=False) for s in settings] or [{}]
    if isinstance(settings, dict):
        sets = settings.get(engine, settings.get("*", [{}]))
        return [clean_options(engine, s) for s in sets] or [{}]
    raise VoiceError("the settings: a JSON list of option sets or an object {engine: [option sets]}")


def blind_names(count, seed):
    """COUNT names sample-01.wav ... in a shuffled order that SEED fixes: [index of the item for name 1, ...]."""
    order = list(range(count))
    random.Random(seed).shuffle(order)
    return order


def sample_name(position, count):
    return f"sample-{position:0{max(2, len(str(count)))}d}.wav"


def build_key(items, order, seed, engines_info):
    """key.json's dict: which sample is which item, and the speed of each engine. ITEMS are dicts with engine, ref,
    text, settings, seconds (audio), compute; ORDER from blind_names."""
    samples = {}
    for position, index in enumerate(order, 1):
        item = items[index]
        samples[sample_name(position, len(items))] = {k: item[k] for k in ("engine", "ref", "text_number", "text",
                                                                           "settings", "audio_seconds",
                                                                           "compute_seconds", "rtf")}
    return {"seed": seed, "target_lufs": TARGET_LUFS, "samples": samples, "engines": engines_info}


def engine_speed(items, loads):
    """{engine: {"audio_seconds", "compute_seconds", "rtf" (compute per audio second), "load_seconds", "samples"}}."""
    info = {}
    for item in items:
        entry = info.setdefault(item["engine"], {"audio_seconds": 0.0, "compute_seconds": 0.0, "samples": 0})
        entry["audio_seconds"] += item["audio_seconds"]
        entry["compute_seconds"] += item["compute_seconds"]
        entry["samples"] += 1
    for name, entry in info.items():
        entry["rtf"] = round(entry["compute_seconds"] / entry["audio_seconds"], 3) if entry["audio_seconds"] else None
        entry["audio_seconds"] = round(entry["audio_seconds"], 2)
        entry["compute_seconds"] = round(entry["compute_seconds"], 2)
        entry["load_seconds"] = round(loads.get(name, 0.0), 2)
    return info


def listening_sheet(key, texts):
    """The HTML listening sheet: players, the text, a rating (1 bad .. 5 good) and a note per sample, no engine named;
    the rows are ordered by text, then by name, which tells nothing of the engine."""
    rows = []
    for name, sample in sorted(key["samples"].items(), key=lambda kv: (kv[1]["text_number"], kv[0])):
        rows.append(
            f'<tr data-sample="{html.escape(name)}"><td>{html.escape(name)}</td>'
            f'<td><audio controls preload="none" src="{html.escape(name)}"></audio></td>'
            f'<td class="text">{html.escape(texts[sample["text_number"] - 1])}</td>'
            '<td><select><option value="">-</option>' + "".join(f"<option>{n}</option>" for n in range(1, 6)) +
            '</select></td><td><input type="text" size="28"></td></tr>')
    return ("<!doctype html><meta charset=\"utf-8\"><title>Listening sheet</title>"
            "<style>body{font:14px system-ui;margin:2em}td,th{padding:.4em .7em;border-bottom:1px solid #ccc;"
            "vertical-align:top}.text{max-width:34em}</style>"
            "<h1>Listening sheet</h1><p>Rate each sample 1 (bad) to 5 (good): voice likeness, the German, the English "
            "terms. The engines are not named. Then press the button, save the text as <code>ratings.json</code> in "
            "this folder and run <code>voice.py reveal DIR</code>.</p>"
            "<table><tr><th>Sample</th><th>Listen</th><th>Text</th><th>Rating</th><th>Note</th></tr>"
            + "".join(rows) +
            "</table><p><button id=\"b\">Ratings as JSON</button></p><textarea id=\"o\" rows=\"10\" cols=\"70\">"
            "</textarea><script>document.getElementById('b').onclick=function(){var r={};"
            "document.querySelectorAll('tr[data-sample]').forEach(function(tr){var v=tr.querySelector('select').value;"
            "if(v){r[tr.dataset.sample]={rating:Number(v),note:tr.querySelector('input').value}}});"
            "document.getElementById('o').value=JSON.stringify(r,null,2)}</script>")


def summarise_ratings(key, ratings):
    """[(label, mean rating, count)] best first: the ratings {sample: rating or {"rating": n}} grouped by engine, reference
    and settings from the key."""
    groups = {}
    for name, value in ratings.items():
        sample = key["samples"].get(name)
        number = value.get("rating") if isinstance(value, dict) else value
        if sample is None or number in (None, ""):
            continue
        label = f'{sample["engine"]} | ref {sample["ref"] or "-"} | {json.dumps(sample["settings"], sort_keys=True)}'
        groups.setdefault(label, []).append(float(number))
    return sorted(((label, sum(v) / len(v), len(v)) for label, v in groups.items()), key=lambda r: -r[1])


def set_options(engine, options):
    """Give the ENGINE the option set OPTIONS and load it (again when the model it names changes)."""
    if engine.model is not None and options.get("model") != engine.options.get("model"):
        engine.unload()
    engine.options = dict(options)
    if engine.model is None:
        engine.load()


def run_engine(name, refs, texts, sets, raw, start, lang, hints, seed, device, compile, make=None):
    """Load the engine NAME once and render REFS x TEXTS x option SETS into RAW/NNNN.wav (numbered from START):
    ([item dicts with "raw", ...], seconds to load). Engines that do not clone get one pass without a reference."""
    engine = (make or make_engine)(name, {}, device, seed, lang, compile)
    items, load = [], 0.0
    try:
        for options in sets:
            started = time.perf_counter()
            set_options(engine, options)
            load += time.perf_counter() - started
            for ref in (refs if engine.clones and refs else [None]):
                for number, text in enumerate(texts, 1):
                    audio, rate, compute = render(engine, prepare_text(text, hints), lang, ref, seed)
                    path = Path(raw) / f"{start + len(items):04d}.wav"
                    write_wav(path, audio, rate)
                    seconds = len(audio) / rate
                    items.append({"engine": name, "ref": Path(ref).name if ref else None, "text_number": number,
                                  "text": text, "settings": options, "audio_seconds": round(seconds, 2),
                                  "compute_seconds": round(compute, 2),
                                  "rtf": round(compute / seconds, 3) if seconds else None, "raw": path, "rate": rate})
    finally:
        engine.unload()
    return items, load


def run_in_venv(python, job, workdir):
    """run_engine in another Python (the engine's own virtual environment): this file's hidden `_render` command with
    a JSON job; the same (items, seconds to load)."""
    workdir = Path(workdir)
    jobfile = workdir / f"job-{job['engine']}.json"
    job = dict(job, result=str(workdir / f"result-{job['engine']}.json"))
    jobfile.write_text(json.dumps(job), encoding="utf-8")
    done = subprocess.run([str(Path(python).expanduser()), str(Path(__file__).resolve()), "_render", str(jobfile)])
    if done.returncode:
        raise VoiceError(f"{job['engine']} failed in {python} (exit {done.returncode}, see above)")
    data = json.loads(Path(job["result"]).read_text(encoding="utf-8"))
    for item in data["items"]:
        item["raw"] = Path(item["raw"])
    return data["items"], data["load_seconds"]


def ab(engines, refs, texts, out, settings=None, lang="de", hints=None, seed=DEFAULT_SEED, device="auto",
       compile=False, ffmpeg=None, make=None, pythons=None):
    """Render ENGINES x REFS x TEXTS x settings into OUT as sample-NN.wav (blind), loudness-normalised the same,
    with key.json and sheet.html. PYTHONS {engine: python} runs that engine in its own virtual environment; MAKE
    builds the others (the tests replace it). Returns the key."""
    ffmpeg = ffmpeg or find_ffmpeg()
    out = Path(out).expanduser()
    raw = out / ".raw"
    raw.mkdir(parents=True, exist_ok=True)
    items, loads = [], {}
    for name in engines:
        sets = settings_for(name, settings)
        if pythons and name in pythons:
            job = {"engine": name, "refs": refs, "texts": texts, "sets": sets, "raw": str(raw), "start": len(items),
                   "lang": lang, "hints": hints or {}, "seed": seed, "device": device, "compile": compile}
            got, loads[name] = run_in_venv(pythons[name], job, raw)
        else:
            got, loads[name] = run_engine(name, refs, texts, sets, raw, len(items), lang, hints, seed, device,
                                          compile, make)
        items.extend(got)
    order = blind_names(len(items), seed)
    for position, index in enumerate(order, 1):
        item = items[index]
        run_cmd(normalise_command(ffmpeg, item["raw"], out / sample_name(position, len(items)), item["rate"]))
    key = build_key(items, order, seed, engine_speed(items, loads))
    (out / "key.json").write_text(json.dumps(key, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (out / "sheet.html").write_text(listening_sheet(key, texts), encoding="utf-8")
    shutil.rmtree(raw, ignore_errors=True)
    return key


# ---------------------------------------------------------------------------------------------------------------
# Command line
# ---------------------------------------------------------------------------------------------------------------

def _add_option_flags(parser):
    group = parser.add_argument_group("engine options (each engine takes its own; see the module docstring)")
    for flag, help_text in (("exaggeration", "chatterbox: 0.25 flat .. 2 dramatic (0.5)"),
                            ("cfg-weight", "chatterbox: pace/adherence (0.5)"),
                            ("temperature", "chatterbox 0.8, orpheus 0.6, zonos: sampling"),
                            ("repetition-penalty", "chatterbox 2.0, orpheus 1.3"),
                            ("min-p", "chatterbox 0.05, zonos 0.1"), ("top-p", "chatterbox 1.0, orpheus 0.8"),
                            ("speaking-rate", "zonos: phonemes per minute-ish, 10 slow .. 30 fast (15)"),
                            ("pitch-std", "zonos: pitch variation, 20-45 normal, 60-150 expressive (20)"),
                            ("fmax", "zonos: 22050 for cloning (default)"),
                            ("cfg-scale", "zonos: guidance (2.0)"), ("max-new-tokens", "zonos: 86 per second (2580)"),
                            ("max-tokens", "orpheus: token limit per segment"),
                            ("emotion", "zonos: 8 weights (happiness,sadness,disgust,fear,surprise,anger,other,"
                                        "neutral) or names, e.g. happiness=0.5,neutral=0.5"),
                            ("voice", "orpheus: a voice name (en: tara, leah, jess, leo, dan, mia, zac, zoe)"),
                            ("model", "orpheus: a model id (default by --lang); zonos: transformer")):
        group.add_argument(f"--{flag}", dest=flag.replace("-", "_"), default=None, help=help_text)


def _options_from_args(args, engine):
    given = {name: getattr(args, name) for name in
             {n for known in ENGINE_OPTIONS.values() for n in known} if getattr(args, name, None) is not None}
    return clean_options(engine, given)


def _hints_from_args(args):
    if args.no_hints or (args.hints is None and args.lang != "de"):
        return {}
    return load_hints(args.hints)


def _read_text_arg(args):
    if args.text is not None:
        return args.text
    if args.file:
        try:
            return Path(args.file).expanduser().read_text(encoding="utf-8")
        except OSError as error:
            raise VoiceError(f"cannot read {args.file}: {error}")
    raise VoiceError("give --text or --file")


def cmd_prepare(args):
    refuse_in_repo(args.out, args.allow_in_repo)
    manifest = prepare(args.sources, args.out, args.lang, args.min, args.max, args.separate, args.join_short,
                       args.noise_db, args.min_silence, args.whisper_model, not args.no_transcribe)
    print(f"{len(manifest['clips'])} clips in {args.out} ({len(manifest['dropped'])} dropped); the best:")
    for clip in manifest["clips"][:5]:
        print(f"  #{clip['rank']} {clip['file']}  {clip['seconds']} s  score {clip['score']}  "
              f"{clip['loudness_lufs']} LUFS  {clip['text'] or ''}"[:140])
    if not manifest["clips"]:
        raise VoiceError("no usable clip: try --noise-db -40, a smaller --min, or --join-short")
    return 0


def cmd_say(args):
    out = Path(args.out).expanduser()
    refuse_in_repo(out.parent, args.allow_in_repo)
    hints = {} if args.no_hints or (args.hints is None and args.lang != "de") else \
        engine_hints(args.engine, args.lang, args.hints)
    sentences = prepare_text(_read_text_arg(args), hints)
    device = args.device
    engine = make_engine(args.engine, _options_from_args(args, args.engine), device, args.seed, args.lang,
                         args.compile)
    if args.ref and not engine.clones:
        print(f"voice: {args.engine} does not clone a voice: --ref is ignored", file=sys.stderr)
    if engine.clones and not args.ref and args.engine == "zonos":
        print("voice: zonos without --ref: a speaker the model picks (unverified how it sounds)", file=sys.stderr)
    started = time.perf_counter()
    engine.load()
    loaded = time.perf_counter() - started
    audio, rate, compute = render(engine, sentences, args.lang, args.ref, args.seed, fallback=not args.no_fallback)
    out.parent.mkdir(parents=True, exist_ok=True)
    write_wav(out, audio, rate)
    if args.normalize:
        ffmpeg = find_ffmpeg()
        tmp = out.with_name(out.stem + ".norm.wav")
        run_cmd(normalise_command(ffmpeg, out, tmp, rate))
        tmp.replace(out)
    seconds = len(audio) / rate
    print(f"{out}: {seconds:.1f} s of audio ({rate} Hz), {compute:.1f} s to make (real-time factor "
          f"{compute / seconds:.2f}; model loaded in {loaded:.1f} s, on {engine.device})")
    return 0


def cmd_ab(args):
    refuse_in_repo(args.out, args.allow_in_repo)
    engines = [e.strip() for e in args.engines.split(",") if e.strip()]
    for name in engines:
        if name not in ENGINE_CLASSES:
            raise VoiceError(f"engine {name!r}: one of {', '.join(ENGINES)}")
    refs = [r.strip() for r in (args.refs or "").split(",") if r.strip()]
    for ref in refs:
        if not Path(ref).expanduser().is_file():
            raise VoiceError(f"{ref}: no such reference clip")
    refs = [str(Path(r).expanduser()) for r in refs]
    texts = read_texts(args.texts)
    if not texts:
        raise VoiceError(f"{args.texts}: no text")
    settings = None
    if args.settings:
        try:
            settings = json.loads(Path(args.settings).expanduser().read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            raise VoiceError(f"cannot read the settings {args.settings}: {error}")
    pythons = {}
    for entry in args.python or []:
        name, _, python = entry.partition("=")
        if name not in ENGINE_CLASSES or not python:
            raise VoiceError(f"--python {entry!r}: ENGINE=PATH-OF-ITS-PYTHON, the engine one of {', '.join(ENGINES)}")
        pythons[name] = python
    key = ab(engines, refs, texts, args.out, settings, args.lang, _hints_from_args(args), args.seed, args.device,
             args.compile, pythons=pythons)
    print(f"{len(key['samples'])} samples in {args.out}; open {Path(args.out) / 'sheet.html'}, rate, then "
          f"`voice.py reveal {args.out}`")
    for name, info in key["engines"].items():
        print(f"  {name}: real-time factor {info['rtf']} ({info['compute_seconds']} s for {info['audio_seconds']} s of "
              f"audio, model loaded in {info['load_seconds']} s)")
    return 0


def cmd_render(args):
    job = json.loads(Path(args.job).read_text(encoding="utf-8"))
    items, load = run_engine(job["engine"], job["refs"], job["texts"], job["sets"], job["raw"], job["start"],
                             job["lang"], job["hints"], job["seed"], job["device"], job["compile"])
    Path(job["result"]).write_text(json.dumps({"items": [dict(i, raw=str(i["raw"])) for i in items],
                                               "load_seconds": load}), encoding="utf-8")
    return 0


def cmd_reveal(args):
    folder = Path(args.dir).expanduser()
    try:
        key = json.loads((folder / "key.json").read_text(encoding="utf-8"))
        ratings = json.loads(Path(args.ratings or folder / "ratings.json").expanduser().read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise VoiceError(f"cannot read the key or the ratings: {error}")
    rows = summarise_ratings(key, ratings)
    if not rows:
        raise VoiceError("no rating matches a sample of the key")
    for label, mean, count in rows:
        print(f"{mean:4.2f}  ({count} rated)  {label}")
    for name, info in key["engines"].items():
        print(f"speed {name}: real-time factor {info['rtf']}")
    return 0


def cmd_hints(args):
    hints = load_hints(args.merge) if args.merge else seed_hints()
    if args.seed:
        out = Path(args.seed).expanduser()
        out.write_text(json.dumps(hints, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"{len(hints)} hints in {out}: listen, edit, then --hints {out}")
    else:
        print(json.dumps(hints, indent=2, ensure_ascii=False))
    return 0


def build_parser():
    parser = argparse.ArgumentParser(prog="voice.py", description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)

    def common(p):
        p.add_argument("--allow-in-repo", action="store_true",
                       help="allow an output inside a git work tree (it is then on you to keep it out of commits)")

    p = sub.add_parser("prepare", help="recordings or videos -> reference clips with a manifest")
    p.add_argument("sources", nargs="+", help="wav/mp3/m4a/mp4/mkv/webm files, or folders of them")
    p.add_argument("--out", required=True, help="the folder for the clips and manifest.json (outside any repository)")
    p.add_argument("--lang", choices=sorted(LANGUAGES), help="the language of the recordings (default: detected)")
    p.add_argument("--min", type=float, default=5.0, help="shortest clip, seconds (5)")
    p.add_argument("--max", type=float, default=15.0, help="longest clip, seconds (15)")
    p.add_argument("--separate", action="store_true", help="take the vocals out of the music with Demucs, if installed")
    p.add_argument("--join-short", action="store_true",
                   help="join recordings shorter than --min one after the other (a dataset of single sentences)")
    p.add_argument("--noise-db", type=float, default=-35.0, help="silencedetect threshold (-35 dB)")
    p.add_argument("--min-silence", type=float, default=0.4, help="shortest silence to cut at, seconds (0.4)")
    p.add_argument("--no-transcribe", action="store_true", help="no text, even when whisper is installed")
    p.add_argument("--whisper-model", default="small", help="whisper model size (small)")
    common(p)
    p.set_defaults(run=cmd_prepare)

    p = sub.add_parser("say", help="speak a text with an engine")
    p.add_argument("--engine", required=True, choices=ENGINES)
    group = p.add_mutually_exclusive_group()
    group.add_argument("--text")
    group.add_argument("--file")
    p.add_argument("--lang", default="de", help="de (default) or en")
    p.add_argument("--ref", help="a reference clip of the voice (chatterbox, zonos)")
    p.add_argument("--out", required=True, help="the WAV to write (outside any repository)")
    p.add_argument("--seed", type=int, default=DEFAULT_SEED)
    p.add_argument("--device", default="auto", choices=["auto", "mps", "cpu"], help="auto: mps when available")
    p.add_argument("--compile", action="store_true", help="zonos: allow torch.compile (off by default)")
    p.add_argument("--no-fallback", action="store_true", help="do not retry on the CPU when mps fails")
    p.add_argument("--normalize", action="store_true", help="loudness -16 LUFS through ffmpeg")
    p.add_argument("--hints", help="a JSON of term -> spelling over the built-in hints")
    p.add_argument("--no-hints", action="store_true", help="say the text as it is")
    _add_option_flags(p)
    common(p)
    p.set_defaults(run=cmd_say)

    p = sub.add_parser("ab", help="a blind listening test: engines x references x texts")
    p.add_argument("--engines", required=True, help="e.g. chatterbox,zonos,orpheus")
    p.add_argument("--refs", help="reference clips, comma separated (for the engines that clone)")
    p.add_argument("--texts", required=True, help="a file: one text per line (# comments)")
    p.add_argument("--out", required=True, help="the folder for samples, key.json, sheet.html (outside any repository)")
    p.add_argument("--settings", help="JSON: a list of option sets, or {engine: [option sets]}")
    p.add_argument("--lang", default="de")
    p.add_argument("--seed", type=int, default=DEFAULT_SEED)
    p.add_argument("--device", default="auto", choices=["auto", "mps", "cpu"])
    p.add_argument("--compile", action="store_true")
    p.add_argument("--hints")
    p.add_argument("--no-hints", action="store_true")
    p.add_argument("--python", action="append", metavar="ENGINE=PYTHON",
                   help="run that engine with the Python of its own virtual environment (repeatable); the others "
                        "run in this Python")
    common(p)
    p.set_defaults(run=cmd_ab)

    p = sub.add_parser("_render", help=argparse.SUPPRESS)  # `ab`'s job in another Python
    p.add_argument("job")
    p.set_defaults(run=cmd_render)

    p = sub.add_parser("reveal", help="the ratings of a listening test by engine")
    p.add_argument("dir", help="the folder of the ab run")
    p.add_argument("--ratings", help="the JSON of the sheet (default: DIR/ratings.json)")
    p.set_defaults(run=cmd_reveal)

    p = sub.add_parser("hints", help="the pronunciation hints (term -> spelling) for editing")
    p.add_argument("--seed", metavar="FILE", help="write them to FILE")
    p.add_argument("--merge", metavar="FILE", help="the built-in hints with FILE over them")
    p.set_defaults(run=cmd_hints)
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        return args.run(args)
    except VoiceError as error:
        print(f"voice: {error}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main())
