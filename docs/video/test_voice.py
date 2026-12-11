"""docs/video/voice.py: the parts that need no engine and no ffmpeg (a stand-in ffmpeg and stand-in engine modules take
their place): silence parsing and the clip plan, the quality ranking, the blind names and the key, the refusal of an
output inside a git work tree, the hints, the sentences, no torch at import, and each adapter's call of its engine."""
import importlib.util
import json
import math
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import textwrap
import types
import wave

import pytest

VIDEO = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("video_voice", VIDEO / "voice.py")
voice = importlib.util.module_from_spec(spec)
spec.loader.exec_module(voice)


def write_pcm(path, seconds, rate=24000, tone=0.5, silence_after=0.0, clip=False):
    """A WAV of a 220 Hz tone (amplitude TONE, or a clipped square wave) and then silence."""
    frames = []
    for n in range(int(seconds * rate)):
        value = math.sin(2 * math.pi * 220 * n / rate)
        value = (1.0 if value >= 0 else -1.0) if clip else value * tone
        frames.append(int(value * 32767))
    frames += [0] * int(silence_after * rate)
    with wave.open(str(path), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(rate)
        f.writeframes(struct.pack(f"<{len(frames)}h", *frames))


# ----------------------------------------------------------------------------------------------------- import

def test_importing_voice_loads_no_engine_and_sets_no_telemetry():
    code = (f"import sys; sys.path.insert(0, {str(VIDEO)!r}); import voice, os; "
            "bad = [m for m in ('torch', 'torchaudio', 'mlx', 'mlx_audio', 'chatterbox', 'zonos', 'numpy', 'transformers') "
            "if m in sys.modules]; print(bad); "
            "print(os.environ['HF_HUB_DISABLE_TELEMETRY'], os.environ['DO_NOT_TRACK'])")
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    assert done.stdout.splitlines() == ["[]", "1 1"]


def test_every_adapter_imports_its_engine_only_inside_its_methods():
    source = (VIDEO / "voice.py").read_text()
    top = [line for line in source.splitlines() if re.match(r"(import|from) ", line)]
    assert not [line for line in top if re.search(r"torch|mlx|chatterbox|zonos|numpy|whisper", line)]



# ----------------------------------------------------------------------------------------------------- ffmpeg text

SILENCE_OUTPUT = textwrap.dedent("""\
    [silencedetect @ 0x6000] silence_start: -0.00133
    [silencedetect @ 0x6000] silence_end: 1.2 | silence_duration: 1.20133
    [silencedetect @ 0x6000] silence_start: 6.5
    [silencedetect @ 0x6000] silence_end: 7.25 | silence_duration: 0.75
    size=N/A time=00:00:20.00 bitrate=N/A speed= 500x
    [silencedetect @ 0x6000] silence_start: 18.5
    """)


def test_parse_silencedetect_clamps_the_start_and_closes_an_open_silence():
    assert voice.parse_silencedetect(SILENCE_OUTPUT, 20.0) == [(0.0, 1.2), (6.5, 7.25), (18.5, 20.0)]
    assert voice.parse_silencedetect("nothing here", 20.0) == []


def test_parse_ebur128_takes_the_summary_value():
    text = "  I:         -23.4 LUFS\n  Summary:\n\n  Integrated loudness:\n    I:         -16.1 LUFS\n    Threshold: -26.1 LUFS\n"
    assert voice.parse_ebur128(text) == -16.1
    assert voice.parse_ebur128("none") is None


def test_plan_clips_puts_speech_together_between_min_and_max():
    silences = voice.parse_silencedetect(SILENCE_OUTPUT, 20.0)
    clips = voice.plan_clips(silences, 20.0, 5.0, 15.0)
    # speech 1.2-6.5 (5.3 s) pause 0.75, speech 7.25-18.5 (11.25 s): together 17.3 s > 15 -> two clips
    assert clips == [(1.08, 6.62), (7.13, 18.62)]
    for start, end in clips:
        assert 5.0 <= end - start <= 15.0 + 0.3


def test_plan_clips_cuts_a_long_stretch_without_silence_into_equal_parts():
    clips = voice.plan_clips([], 40.0, 5.0, 15.0)
    assert len(clips) == 3
    assert all(end - start <= 15.0 + 1e-6 for start, end in clips)
    assert clips[0][0] == 0.0 and clips[-1][1] == 40.0


def test_plan_clips_joins_a_short_rest_to_the_clip_before_or_drops_it():
    # 6 s speech, 0.8 s pause, 3 s speech: the rest is short but fits -> one clip
    assert voice.plan_clips([(6.0, 6.8)], 9.8, 5.0, 15.0) == [(0.0, 9.8)]
    # the rest would not fit within the maximum -> dropped
    assert voice.plan_clips([(10.0, 10.8)], 13.8, 5.0, 12.0) == [(0.0, 10.12)]


def test_plan_clips_cuts_at_long_pauses_once_the_minimum_is_reached():
    silences = [(5.0, 5.2), (8.0, 9.0)]  # a short pause inside, a long one later
    clips = voice.plan_clips(silences, 14.0, 5.0, 15.0)
    assert len(clips) == 2 and clips[0][1] < 9.0 < clips[1][0] + 1


def test_group_pieces_joins_short_recordings_whole():
    pieces = [(f"a{n}", 3.0) for n in range(7)]
    assert voice.group_pieces(pieces, 5.0, 10.0) == [[0, 1, 2], [3, 4, 5]]  # the rest of 3 s is dropped


def test_clip_command_cuts_joins_and_normalises_to_minus_16_lufs():
    command = voice.clip_command("ffmpeg", [("a.wav", 1.0, 4.5), ("b.wav", 0.0, 2.0)], "out.wav")
    assert command.count("-i") == 2 and command[command.index("-ss") + 1] == "1.000"
    graph = command[command.index("-filter_complex") + 1]
    assert "concat=n=2" in graph and "loudnorm=I=-16:" in graph
    assert command[command.index("-ar") + 1] == "24000" and command[command.index("-ac") + 1] == "1"
    normalise = voice.normalise_command("ffmpeg", "in.wav", "out.wav", 44100)
    assert "loudnorm=I=-16:" in normalise[normalise.index("-af") + 1] and normalise[normalise.index("-ar") + 1] == "44100"


# ----------------------------------------------------------------------------------------------------- quality

def test_quality_score_prefers_ten_seconds_little_silence_no_clipping(tmp_path):
    def stats_of(name, **kwargs):
        write_pcm(tmp_path / name, **kwargs)
        return voice.analyse_pcm(*voice.read_wav(tmp_path / name))

    good = stats_of("good.wav", seconds=10.0, tone=0.4)
    short = stats_of("short.wav", seconds=5.5, tone=0.4)
    quiet = stats_of("quiet.wav", seconds=3.0, tone=0.4, silence_after=7.0)
    loud = stats_of("loud.wav", seconds=10.0, clip=True)
    assert voice.drop_reason(good) is None and voice.drop_reason(short) is None
    assert voice.drop_reason(quiet) == "mostly silence"
    assert voice.drop_reason(loud) == "clipped"
    assert voice.quality_score(good) > voice.quality_score(short) > 0
    assert voice.quality_score(good) > 95
    assert voice.drop_reason({"seconds": 0.4, "silence_ratio": 0, "clip_ratio": 0}) == "too short"


def test_rank_clips_orders_best_first_and_numbers_them():
    clips = [{"file": "a", "score": 50.0}, {"file": "b", "score": 90.0}, {"file": "c", "score": 70.0}]
    ranked = voice.rank_clips(clips)
    assert [c["file"] for c in ranked] == ["b", "c", "a"]
    assert [c["rank"] for c in ranked] == [1, 2, 3]


# ----------------------------------------------------------------------------------------------------- prepare, with a stand-in ffmpeg

FAKE_FFMPEG = '''#!{python}
import re, struct, sys, wave
args = sys.argv[1:]
def read(path):
    with wave.open(path, "rb") as f:
        return f.readframes(f.getnframes()), f.getframerate()
if "-af" in args and "silencedetect" in args[args.index("-af") + 1]:
    sys.stderr.write("[silencedetect @ 0x1] silence_start: 6.0\\n[silencedetect @ 0x1] silence_end: 7.0 | silence_duration: 1.0\\n")
elif "-af" in args and "ebur128" in args[args.index("-af") + 1]:
    sys.stderr.write("  Integrated loudness:\\n    I:         -16.0 LUFS\\n")
elif "-filter_complex" in args:
    pieces, i = [], 0
    while i < len(args):
        if args[i] == "-ss":
            pieces.append((float(args[i + 1]), float(args[i + 3]), args[i + 5])); i += 6
        else:
            i += 1
    data = b""
    for start, length, path in pieces:
        raw, rate = read(path)
        data += raw[int(start * rate) * 2:int((start + length) * rate) * 2]
    with wave.open(args[-1], "wb") as f:
        f.setnchannels(1); f.setsampwidth(2); f.setframerate(24000); f.writeframes(data)
elif "-vn" in args or "-af" in args:
    raw, rate = read(args[args.index("-i") + 1])
    with wave.open(args[-1], "wb") as f:
        f.setnchannels(1); f.setsampwidth(2); f.setframerate(rate); f.writeframes(raw)
'''


@pytest.fixture
def fake_ffmpeg(tmp_path_factory):
    path = tmp_path_factory.mktemp("fakebin") / "ffmpeg"
    path.write_text(FAKE_FFMPEG.format(python=sys.executable))
    path.chmod(0o755)
    return str(path)


def test_prepare_writes_ranked_clips_and_a_manifest(tmp_path, fake_ffmpeg):
    source = tmp_path / "rec.wav"
    write_pcm(source, 6.0, tone=0.4, silence_after=1.0)  # the stand-in reports a silence 6.0 - 7.0
    # then 10 more seconds of speech after the silence: append by writing a longer file
    with wave.open(str(source), "rb") as f:
        head = f.readframes(f.getnframes())
    write_pcm(tmp_path / "tail.wav", 10.0, tone=0.4)
    with wave.open(str(tmp_path / "tail.wav"), "rb") as f:
        tail = f.readframes(f.getnframes())
    with wave.open(str(source), "wb") as f:
        f.setnchannels(1); f.setsampwidth(2); f.setframerate(24000); f.writeframes(head + tail)
    out = tmp_path / "clips"
    manifest = voice.prepare([str(source)], out, lang="en", min_s=5.0, max_s=15.0, do_transcribe=False,
                             ffmpeg=fake_ffmpeg)
    assert (out / "manifest.json").exists() and json.loads((out / "manifest.json").read_text()) == manifest
    assert [c["rank"] for c in manifest["clips"]] == [1, 2]
    best = manifest["clips"][0]
    assert best["seconds"] == pytest.approx(10.1, abs=0.3) and best["loudness_lufs"] == -16.0
    assert best["source"] == "rec.wav" and best["language"] == "en" and best["text"] is None
    assert {"file", "seconds", "loudness_lufs", "text", "language", "source", "score"} <= set(best)
    assert (out / best["file"]).exists() and not (out / ".work").exists()


def test_prepare_drops_a_clip_that_is_mostly_silence(tmp_path, fake_ffmpeg):
    source = tmp_path / "rec.wav"
    write_pcm(source, 5.2, tone=0.4, silence_after=8.0)  # speech 0 - 5.2, silence to 13.2: a clip 0 - 6.1 is 15 % silence
    out = tmp_path / "clips"
    manifest = voice.prepare([str(source)], out, do_transcribe=False, ffmpeg=fake_ffmpeg)
    assert len(manifest["clips"]) == 1
    quiet = tmp_path / "quiet.wav"
    write_pcm(quiet, 1.2, tone=0.4, silence_after=12.0)
    # one stretch of 13.2 s with 1.2 s of tone: kept by the plan (the stand-in's silence is fixed), dropped by the check
    manifest = voice.prepare([str(quiet)], tmp_path / "clips2", do_transcribe=False, ffmpeg=fake_ffmpeg)
    assert manifest["clips"] == [] and manifest["dropped"][0]["why"] == "mostly silence"


# ----------------------------------------------------------------------------------------------------- privacy

@pytest.mark.skipif(shutil.which("git") is None, reason="needs git")
def test_an_output_inside_a_git_work_tree_is_refused(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    for inside in (repo, repo / "clips", repo / "a" / "b" / "c"):
        with pytest.raises(voice.VoiceError, match="inside a git work tree"):
            voice.refuse_in_repo(inside)
    voice.refuse_in_repo(repo / "clips", allow=True)
    assert not (repo / "a").exists()  # the check creates nothing
    outside = tmp_path / "elsewhere" / "clips"
    voice.refuse_in_repo(outside)


@pytest.mark.skipif(shutil.which("git") is None, reason="needs git")
def test_the_commands_refuse_before_they_write(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    texts = tmp_path / "texts.txt"
    texts.write_text("Hallo.\n")
    for argv in (["prepare", str(texts), "--out", str(repo / "c")],
                 ["ab", "--engines", "orpheus", "--texts", str(texts), "--out", str(repo / "ab")],
                 ["say", "--engine", "orpheus", "--text", "Hallo.", "--out", str(repo / "x" / "a.wav")]):
        assert voice.main(argv) == 2
    assert list(repo.iterdir()) == [repo / ".git"]


def test_gitignore_covers_the_voice_output_names():
    root = VIDEO.parents[1]
    lines = (root / ".gitignore").read_text().splitlines()
    assert "docs/video/voice-*" in lines
    done = subprocess.run(["git", "check-ignore", "-q", "docs/video/voice-clips/clip-001.wav"], cwd=root)
    assert done.returncode == 0
    assert subprocess.run(["git", "check-ignore", "-q", "docs/video/voice.py"], cwd=root).returncode == 1


# ----------------------------------------------------------------------------------------------------- hints, sentences

def test_apply_hints_longest_match_first_and_whole_words_only():
    hints = {"Sandbox": "Sändbocks", "Sandbox-Welt": "Sändbocks-Welt", "Claude Code": "Klohd Kohd", "Claude": "Klohd",
             "MCP": "Em Ssi Pi"}
    assert voice.apply_hints("Claude Code und Claude", hints) == "Klohd Kohd und Klohd"
    assert voice.apply_hints("Die Sandbox-Welt", hints) == "Die Sändbocks-Welt"
    assert voice.apply_hints("Sandboxen und Mysandbox und Sandbox.", hints) == "Sandboxen und Mysandbox und Sändbocks."
    assert voice.apply_hints("der MCP-Server", hints) == "der Em Ssi Pi-Server"
    assert voice.apply_hints("MCPs", hints) == "MCPs"
    assert voice.apply_hints("sandbox", hints) == "sandbox"  # case as written
    assert voice.apply_hints("a b", {}) == "a b"


def test_apply_hints_does_not_hint_a_spelling_again():
    assert voice.apply_hints("Host Server", {"Host": "Server", "Server": "Sörwer"}) == "Server Sörwer"


def test_seed_hints_take_plain_spellings_and_leave_ipa_out():
    lexicon = {"Sandbox": "sandbox", "API": "/ˌeɪpiːˈaɪ/", "Claude": "Claude", "VPN": "V P N"}
    seeded = voice.seed_hints(lexicon, respell={})
    assert seeded == {"Sandbox": "sandbox", "VPN": "V P N"}
    assert voice.seed_hints(lexicon, respell={"Sandbox": "Sändbocks"})["Sandbox"] == "Sändbocks"
    real = voice.seed_hints()
    assert real["Sandbox"] == "Sändbocks" and "API" in real
    assert not [v for v in real.values() if v.startswith("/")]  # no IPA anywhere
    assert all(term in voice.pronunciation.LEXICON for term in real if term not in voice.RESPELL)


def test_load_hints_lets_the_file_win_and_reports_a_bad_one(tmp_path):
    path = tmp_path / "h.json"
    path.write_text(json.dumps({"Sandbox": "Sandbocks", "Neu": "Noi"}))
    hints = voice.load_hints(path, base={"Sandbox": "x", "Rest": "y"})
    assert hints == {"Sandbox": "Sandbocks", "Rest": "y", "Neu": "Noi"}
    path.write_text("[1]")
    with pytest.raises(voice.VoiceError):
        voice.load_hints(path)
    with pytest.raises(voice.VoiceError):
        voice.load_hints(tmp_path / "missing.json")


def test_split_sentences_keeps_abbreviations_and_numbers_together():
    text = "Die Sandbox startet z. B. den Workspace in Version 0.1.95. Dann geht es los! Ist das klar? Ja."
    assert voice.split_sentences(text) == ["Die Sandbox startet z. B. den Workspace in Version 0.1.95.",
                                           "Dann geht es los!", "Ist das klar?", "Ja."]
    assert voice.split_sentences('Er sagte "Los." Dann ging er.') == ['Er sagte "Los."', "Dann ging er."]
    assert voice.split_sentences("  ") == []
    assert voice.split_sentences("Ein Satz ohne Punkt") == ["Ein Satz ohne Punkt"]


def test_split_sentences_cuts_a_long_sentence_at_a_comma_near_the_middle():
    long_one = ("Das ist ein sehr langer Satz mit vielen Teilen, der an einem Komma getrennt werden soll, "
                "weil die Stimme sonst zu lange am Stück sprechen müsste, und das klingt nicht gut.")
    parts = voice.split_sentences(long_one, limit=100)
    assert len(parts) >= 2 and all(len(p) <= 100 for p in parts)
    assert " ".join(parts) == long_one
    assert voice.split_sentences(long_one, limit=1000) == [long_one]
    no_comma = "Wort " * 60
    assert len(voice.split_sentences(no_comma, limit=50)) == 1


def test_prepare_text_uses_narrates_spoken_then_the_hints():
    sentences = voice.prepare_text("Die `Sandbox` & der Proxy. Ende.", {"Sandbox": "Sändbocks", "Proxy": "Proksi"},
                                   passage=False)
    assert sentences == ["Die Sändbocks und der Proksi.", "Ende."]


# ----------------------------------------------------------------------------------------------------- options

def test_clean_options_converts_and_refuses_foreign_options():
    assert voice.clean_options("chatterbox", {"exaggeration": "0.7", "cfg-weight": 0.3}) == {
        "exaggeration": 0.7, "cfg_weight": 0.3}
    with pytest.raises(voice.VoiceError, match="no option 'voice'"):
        voice.clean_options("chatterbox", {"voice": "tara"})
    assert voice.clean_options("chatterbox", {"voice": "tara", "temperature": 1}, strict=False) == {"temperature": 1.0}
    with pytest.raises(voice.VoiceError):
        voice.clean_options("zonos", {"speaking_rate": "fast"})


def test_parse_emotion_takes_eight_weights_or_names():
    assert voice.parse_emotion("0.1,0,0,0,0,0,0.2,0.7") == [0.1, 0, 0, 0, 0, 0, 0.2, 0.7]
    assert voice.parse_emotion("happiness=0.5,neutral=0.5") == [0.5, 0, 0, 0, 0, 0, 0, 0.5]
    for bad in ("0.5,0.5", "joy=1", "0,0,0,0,0,0,0,0"):
        with pytest.raises(voice.VoiceError):
            voice.parse_emotion(bad)


def test_settings_lists_skip_foreign_keys_but_objects_are_strict():
    settings = [{"temperature": 0.5, "voice": "tara"}, {"temperature": 0.9}]
    assert voice.settings_for("chatterbox", settings) == [{"temperature": 0.5}, {"temperature": 0.9}]
    assert voice.settings_for("orpheus", settings) == [{"temperature": 0.5, "voice": "tara"}, {"temperature": 0.9}]
    assert voice.settings_for("zonos", None) == [{}]
    assert voice.settings_for("zonos", {"zonos": [{"pitch_std": 60}], "*": [{}]}) == [{"pitch_std": 60.0}]
    assert voice.settings_for("orpheus", {"zonos": [{}], "*": [{"voice": "x"}]}) == [{"voice": "x"}]
    with pytest.raises(voice.VoiceError):
        voice.settings_for("zonos", {"zonos": [{"voice": "x"}]})


# ----------------------------------------------------------------------------------------------------- audio helpers

def test_to_samples_flattens_tensors_arrays_and_lists():
    class Tensor:
        def __init__(self, data):
            self.data = data

        def detach(self):
            return self

        def cpu(self):
            return self

        def float(self):
            return self

        def reshape(self, *shape):
            return Tensor([x for row in self.data for x in row])

        def tolist(self):
            return self.data

    assert list(voice.to_samples(Tensor([[0.5, -0.5, 0.25]]))) == [0.5, -0.5, 0.25]
    assert list(voice.to_samples([[0.5], [0.25]])) == [0.5, 0.25]


def test_join_audio_leaves_narrates_pause_between_parts():
    a, b = voice.to_samples([0.1] * 100), voice.to_samples([0.2] * 50)
    joined = voice.join_audio([a, b], 1000, voice.narrate.SENTENCE_PAUSE)
    assert len(joined) == 100 + int(1000 * 0.28) + 50
    assert voice.narrate.SENTENCE_PAUSE == 0.28


def test_write_wav_roundtrip_and_clipping(tmp_path):
    path = tmp_path / "x.wav"
    voice.write_wav(path, voice.to_samples([0.0, 0.5, -0.5, 2.0, -2.0]), 8000)
    pcm, rate = voice.read_wav(path)
    assert rate == 8000 and list(pcm) == [0, 16384, -16384, 32767, -32768]


# ----------------------------------------------------------------------------------------------------- blind names, key, sheet

def make_items():
    items = []
    for engine in ("chatterbox", "zonos", "orpheus"):
        for number in (1, 2):
            items.append({"engine": engine, "ref": None if engine == "orpheus" else "ref.wav", "text_number": number,
                          "text": f"Text {number}", "settings": {"temperature": 0.5}, "audio_seconds": 4.0,
                          "compute_seconds": 8.0 if engine == "zonos" else 2.0,
                          "rtf": 0.5})
    return items


def test_blind_names_are_a_repeatable_permutation():
    order = voice.blind_names(6, 1234)
    assert sorted(order) == list(range(6)) and order == voice.blind_names(6, 1234)
    assert order != voice.blind_names(6, 99) or order != list(range(6))
    assert voice.sample_name(7, 12) == "sample-07.wav" and voice.sample_name(7, 120) == "sample-007.wav"


def test_the_key_maps_every_blind_name_to_its_item_and_records_the_speed():
    items = make_items()
    order = voice.blind_names(len(items), 5)
    key = voice.build_key(items, order, 5, voice.engine_speed(items, {"zonos": 1.5}))
    assert sorted(key["samples"]) == [f"sample-0{n}.wav" for n in range(1, 7)]
    assert [key["samples"][f"sample-0{n + 1}.wav"]["engine"] for n in range(6)] == [items[i]["engine"] for i in order]
    assert key["engines"]["zonos"]["rtf"] == 2.0 and key["engines"]["chatterbox"]["rtf"] == 0.5
    assert key["engines"]["zonos"]["load_seconds"] == 1.5 and key["engines"]["zonos"]["samples"] == 2
    assert key["seed"] == 5 and key["target_lufs"] == -16.0


def test_the_sheet_names_no_engine_and_has_a_rating_column():
    items = make_items()
    key = voice.build_key(items, voice.blind_names(6, 5), 5, voice.engine_speed(items, {}))
    sheet = voice.listening_sheet(key, ["Text <eins>", "Text zwei"])
    for word in ("chatterbox", "zonos", "orpheus", "ref.wav"):
        assert word not in sheet
    assert sheet.count("<audio ") == 6 and "Rating" in sheet and "Text &lt;eins&gt;" in sheet
    assert sheet.count("<option>5</option>") == 6


def test_summarise_ratings_groups_by_engine_best_first():
    items = make_items()
    key = voice.build_key(items, list(range(6)), 5, voice.engine_speed(items, {}))
    ratings = {"sample-01.wav": 3, "sample-02.wav": {"rating": 5, "note": "x"},
               "sample-03.wav": 2, "sample-04.wav": "", "sample-99.wav": 5}
    rows = voice.summarise_ratings(key, ratings)
    assert [(label.split(" |")[0], mean, count) for label, mean, count in rows] == [("chatterbox", 4.0, 2),
                                                                                       ("zonos", 2.0, 1)]


# ----------------------------------------------------------------------------------------------------- engine stand-ins

class FakeTensor:
    def __init__(self, values):
        self.values = values

    def detach(self):
        return self

    def cpu(self):
        return self

    def float(self):
        return self

    def reshape(self, *shape):
        return FakeTensor([x for row in self.values for x in row] if self.values and isinstance(self.values[0], list)
                          else self.values)

    def tolist(self):
        return self.values

    def __getitem__(self, index):
        return FakeTensor(self.values[index])


@pytest.fixture
def calls():
    return []


@pytest.fixture
def fake_torch(monkeypatch, calls):
    torch = types.ModuleType("torch")
    torch.backends = types.SimpleNamespace(mps=types.SimpleNamespace(is_available=lambda: True))
    torch.manual_seed = lambda n: calls.append(("torch.manual_seed", n))
    torch.mps = types.SimpleNamespace(manual_seed=lambda n: calls.append(("mps.manual_seed", n)))
    monkeypatch.setitem(sys.modules, "torch", torch)
    return torch


def test_detect_device_prefers_mps_then_cpu(fake_torch):
    assert voice.detect_device("auto") == "mps"
    fake_torch.backends.mps.is_available = lambda: False
    assert voice.detect_device("auto") == "cpu"
    assert voice.detect_device("cpu") == "cpu"


def test_chatterbox_adapter_maps_options_prepares_the_reference_once(monkeypatch, calls, fake_torch):
    class Model:
        sr = 24000
        conds = None

        @classmethod
        def from_pretrained(cls, device):
            calls.append(("from_pretrained", device))
            return cls()

        def prepare_conditionals(self, path, exaggeration=0.5):
            calls.append(("prepare_conditionals", path, exaggeration))

        def generate(self, text, language_id, **kwargs):
            calls.append(("generate", text, language_id, kwargs))
            return FakeTensor([[0.1, 0.2, 0.3]])

    package = types.ModuleType("chatterbox")
    module = types.ModuleType("chatterbox.mtl_tts")
    module.ChatterboxMultilingualTTS = Model
    monkeypatch.setitem(sys.modules, "chatterbox", package)
    monkeypatch.setitem(sys.modules, "chatterbox.mtl_tts", module)
    engine = voice.make_engine("chatterbox", {"exaggeration": 0.7, "cfg_weight": "0.3", "temperature": 0.6})
    engine.load()
    audio, rate, _ = voice.render(engine, ["Eins.", "Zwei."], "de", "ref.wav", 42)
    assert rate == 24000 and len(audio) == 3 + int(24000 * 0.28) + 3
    assert calls[0] == ("from_pretrained", "mps")
    assert ("torch.manual_seed", 42) in calls and ("mps.manual_seed", 42) in calls
    prepared = [c for c in calls if c[0] == "prepare_conditionals"]
    assert prepared == [("prepare_conditionals", "ref.wav", 0.7)]  # once for two sentences
    generated = [c for c in calls if c[0] == "generate"]
    assert generated[0] == ("generate", "Eins.", "de", {"exaggeration": 0.7, "cfg_weight": 0.3, "temperature": 0.6})
    assert [g[1] for g in generated] == ["Eins.", "Zwei."]


def test_chatterbox_without_a_reference_and_without_a_built_in_voice_is_an_error(monkeypatch, fake_torch):
    class Model:
        sr = 24000
        conds = None

        @classmethod
        def from_pretrained(cls, device):
            return cls()

    module = types.ModuleType("chatterbox.mtl_tts")
    module.ChatterboxMultilingualTTS = Model
    monkeypatch.setitem(sys.modules, "chatterbox", types.ModuleType("chatterbox"))
    monkeypatch.setitem(sys.modules, "chatterbox.mtl_tts", module)
    engine = voice.make_engine("chatterbox")
    engine.load()
    with pytest.raises(voice.VoiceError, match="--ref"):
        voice.render(engine, ["Eins."], "de", None, 1)


def test_the_chatterbox_adapter_never_touches_the_watermark():
    source = (VIDEO / "voice.py").read_text()
    assert "watermark" not in source.split("class ChatterboxEngine")[1].split("class ZonosEngine")[0].lower().replace(
        "perth's watermark stays", "")


def test_zonos_adapter_builds_the_conditioning_and_decodes(monkeypatch, calls, fake_torch):
    class Autoencoder:
        sampling_rate = 44100

        def decode(self, codes):
            calls.append(("decode", codes))
            return FakeTensor([[[0.1, 0.2]]])

    class Model:
        device = "DEVICE"
        autoencoder = Autoencoder()

        @classmethod
        def from_pretrained(cls, repo, device):
            calls.append(("from_pretrained", repo, device))
            return cls()

        def make_speaker_embedding(self, wav, rate):
            calls.append(("speaker", wav, rate))
            return "SPEAKER"

        def prepare_conditioning(self, cond_dict):
            calls.append(("prepare_conditioning", cond_dict))
            return "COND"

        def generate(self, conditioning, **kwargs):
            calls.append(("generate", conditioning, kwargs))
            return "CODES"

    def make_cond_dict(**kwargs):
        calls.append(("make_cond_dict", kwargs))
        return {"made": kwargs}

    for name, attributes in (("zonos", {}), ("zonos.model", {"Zonos": Model}),
                             ("zonos.conditioning", {"make_cond_dict": make_cond_dict}),
                             ("torchaudio", {"load": lambda path: ("WAV", 48000)})):
        module = types.ModuleType(name)
        module.__dict__.update(attributes)
        monkeypatch.setitem(sys.modules, name, module)
    engine = voice.make_engine("zonos", {"emotion": "happiness=0.6,neutral=0.4", "speaking_rate": 12,
                                         "pitch_std": 50, "cfg_scale": 3, "temperature": 0.7})
    engine.load()
    # (auto is the CPU for Zonos: MPS aborts the process in a bf16 matmul on the Mac, 2026-12-10)
    assert calls[0] == ("from_pretrained", "Zyphra/Zonos-v0.1-transformer", "cpu")
    audio, rate = engine.synth("Hallo Welt.", "de", "ref.wav")
    assert rate == 44100 and list(audio) == pytest.approx([0.1, 0.2])
    engine.synth("Noch eins.", "en", "ref.wav")
    assert [c for c in calls if c[0] == "speaker"] == [("speaker", "WAV", 48000)]  # embedded once
    made = [c[1] for c in calls if c[0] == "make_cond_dict"]
    assert made[0] == {"text": "Hallo Welt.", "language": "de", "speaker": "SPEAKER", "device": "DEVICE",
                       "emotion": [0.6, 0, 0, 0, 0, 0, 0, 0.4], "speaking_rate": 12.0, "pitch_std": 50.0}
    assert made[1]["language"] == "en-us"
    generate = [c for c in calls if c[0] == "generate"][0]
    assert generate[1] == "COND"
    assert generate[2] == {"progress_bar": False, "disable_torch_compile": True, "cfg_scale": 3.0,
                           "sampling_params": {"min_p": 0.1, "temperature": 0.7}}
    assert ("decode", "CODES") in calls


def test_zonos_hybrid_is_refused_on_a_mac(monkeypatch, fake_torch):
    monkeypatch.setattr(sys, "platform", "darwin")
    for name, attributes in (("zonos", {}), ("zonos.model", {"Zonos": object})):
        module = types.ModuleType(name)
        module.__dict__.update(attributes)
        monkeypatch.setitem(sys.modules, name, module)
    with pytest.raises(voice.VoiceError, match="mamba-ssm"):
        voice.make_engine("zonos", {"model": "hybrid"}).load()


@pytest.fixture
def fake_orpheus(monkeypatch, calls):
    class Result:
        def __init__(self, values):
            self.audio, self.sample_rate = FakeTensor(values), 24000

    class Model:
        def generate(self, text, **kwargs):
            calls.append(("generate", text, kwargs))
            yield Result([0.1, 0.2])
            yield Result([0.3])

    def load_model(model_path):
        calls.append(("load_model", model_path))
        return Model()

    mx = types.ModuleType("mlx.core")
    mx.random = types.SimpleNamespace(seed=lambda n: calls.append(("mx.seed", n)))
    for name, attributes in (("mlx", {"core": mx}), ("mlx.core", mx.__dict__), ("mlx_audio", {}),
                             ("mlx_audio.tts", {}), ("mlx_audio.tts.utils", {"load_model": load_model})):
        module = types.ModuleType(name)
        module.__dict__.update(attributes)
        monkeypatch.setitem(sys.modules, name, module)


def test_orpheus_adapter_picks_the_model_and_voice_by_language(fake_orpheus, calls):
    german = voice.make_engine("orpheus", {"temperature": 0.5, "top_p": 0.9}, lang="de")
    german.load()
    audio, rate, _ = voice.render(german, ["Hallo."], "de", None, 7)
    assert calls[0] == ("load_model", "mlx-community/3b-de-ft-research_release-bf16")
    assert ("mx.seed", 7) in calls and rate == 24000 and list(audio) == pytest.approx([0.1, 0.2, 0.3])
    generated = [c for c in calls if c[0] == "generate"][0]
    assert generated == ("generate", "Hallo.", {"voice": "jana", "verbose": False, "temperature": 0.5, "top_p": 0.9})
    calls.clear()
    english = voice.make_engine("orpheus", {"model": "mlx-community/orpheus-3b-0.1-ft-4bit", "voice": "leo"}, lang="en")
    english.load()
    english.synth("Hello.", "en")
    assert calls[0] == ("load_model", "mlx-community/orpheus-3b-0.1-ft-4bit")
    assert calls[1][2]["voice"] == "leo"


def test_orpheus_says_it_does_not_clone_when_a_reference_is_given(fake_orpheus, capsys):
    engine = voice.make_engine("orpheus", lang="de")
    engine.load()
    engine.synth("Hallo.", "de", "ref.wav")
    engine.synth("Nochmal.", "de", "ref.wav")
    err = capsys.readouterr().err
    assert err.count("does not clone") == 1 and not voice.OrpheusEngine.clones


def test_say_through_the_command_line_with_orpheus(fake_orpheus, calls, tmp_path, capsys):
    out = tmp_path / "out" / "a.wav"
    code = voice.main(["say", "--engine", "orpheus", "--lang", "de", "--text", "Die Sandbox startet. Dann geht es los.",
                       "--ref", "x.wav", "--voice", "max", "--out", str(out)])
    assert code == 0
    pcm, rate = voice.read_wav(out)
    assert rate == 24000 and len(pcm) == 3  # one passage: no pause of ours between its sentences
    spoken = [c[1] for c in calls if c[0] == "generate"]
    assert spoken == ["Die Sändbocks startet. Dann geht es los."]  # hints, then the caption as one passage
    assert [c[2]["voice"] for c in calls if c[0] == "generate"] == ["max"]
    assert "does not clone" in capsys.readouterr().err


def test_an_option_of_another_engine_is_an_error_on_the_command_line(tmp_path, capsys):
    code = voice.main(["say", "--engine", "chatterbox", "--text", "Hallo.", "--voice", "tara", "--out",
                       str(tmp_path / "a.wav")])
    assert code == 2 and "no option 'voice'" in capsys.readouterr().err


def test_a_failed_mps_run_is_retried_on_the_cpu():
    class Flaky(voice.Engine):
        name = "orpheus"
        loads = []

        def load(self):
            self.loads.append(self.device)
            self.model = object()

        def synth(self, text, lang, ref=None):
            if self.device == "mps":
                raise RuntimeError("op not implemented for MPS")
            return voice.to_samples([0.1, 0.1]), 1000

    engine = Flaky(device="mps")
    engine.load()
    audio, rate, _ = voice.render(engine, ["Eins."], "de", None, 1)
    assert engine.device == "cpu" and Flaky.loads == ["mps", "cpu"] and len(audio) == 2
    strict = Flaky(device="mps")
    strict.load()
    with pytest.raises(voice.VoiceError, match="failed"):
        voice.render(strict, ["Eins."], "de", None, 1, fallback=False)


# ----------------------------------------------------------------------------------------------------- ab end to end

class StubEngine(voice.Engine):
    """An engine that 'says' a tone as long as the text, at a rate of its own."""

    def __init__(self, name, clones, rate):
        self.name, self.clones, self.rate = name, clones, rate
        self.options, self.device, self.model, self.seen = {}, "cpu", None, []

    def load(self):
        self.model = object()

    def seed(self, seed):
        pass

    def synth(self, text, lang, ref=None):
        self.seen.append((text, ref, dict(self.options)))
        return voice.to_samples([0.2] * (self.rate * len(text) // 100)), self.rate


def test_ab_renders_blind_samples_with_a_key_a_sheet_and_the_speed(tmp_path, fake_ffmpeg):
    refs = [str(tmp_path / "r1.wav"), str(tmp_path / "r2.wav")]
    stubs = {"chatterbox": StubEngine("chatterbox", True, 24000), "zonos": StubEngine("zonos", True, 44100),
             "orpheus": StubEngine("orpheus", False, 24000)}

    def make(name, options, device, seed, lang, compile):
        return stubs[name]

    texts = ["Die Sandbox startet den Workspace.", "Der Proxy prüft jede Verbindung."]
    out = tmp_path / "ab"
    key = voice.ab(["chatterbox", "zonos", "orpheus"], refs, texts, out,
                   settings=[{"temperature": 0.5}, {"temperature": 0.9}], lang="de", hints=voice.seed_hints(), seed=3,
                   ffmpeg=fake_ffmpeg, make=make)
    # chatterbox and zonos: 2 refs x 2 texts x 2 settings = 8 each; orpheus does not clone: 2 texts x 2 settings = 4
    assert len(key["samples"]) == 20
    per_engine = {}
    for sample in key["samples"].values():
        per_engine[sample["engine"]] = per_engine.get(sample["engine"], 0) + 1
    assert per_engine == {"chatterbox": 8, "zonos": 8, "orpheus": 4}
    assert sorted(p.name for p in out.glob("*.wav")) == sorted(key["samples"])
    assert (out / "sample-01.wav").exists() and not (out / ".raw").exists()
    assert [s["ref"] for s in key["samples"].values() if s["engine"] == "orpheus"] == [None] * 4
    assert set(key["engines"]) == {"chatterbox", "zonos", "orpheus"}
    assert all(info["rtf"] is not None for info in key["engines"].values())
    written = json.loads((out / "key.json").read_text())
    assert written["samples"] == key["samples"] and written["seed"] == 3
    sheet = (out / "sheet.html").read_text()
    assert "zonos" not in sheet and "sample-20.wav" in sheet
    # the hints reached the engine, sentence by sentence, with the option set of the run
    assert stubs["chatterbox"].seen[0] == ("Die Sändbocks startet den Wörkspeis.", refs[0], {"temperature": 0.5})
    # the order is the seed's, not the engines'
    engines_in_order = [key["samples"][f"sample-{n:02d}.wav"]["engine"] for n in range(1, 21)]
    assert engines_in_order != sorted(engines_in_order, key=["chatterbox", "zonos", "orpheus"].index)
    assert voice.main(["reveal", str(out), "--ratings", str(out / "none.json")]) == 2


def test_ab_through_the_command_line_checks_its_inputs(tmp_path, capsys):
    texts = tmp_path / "t.txt"
    texts.write_text("# comment\n\nEin Text.\n")
    assert voice.read_texts(texts) == ["Ein Text."]
    assert voice.main(["ab", "--engines", "nope", "--texts", str(texts), "--out", str(tmp_path / "o")]) == 2
    assert voice.main(["ab", "--engines", "zonos", "--refs", str(tmp_path / "missing.wav"), "--texts", str(texts),
                       "--out", str(tmp_path / "o")]) == 2
    assert "no such reference clip" in capsys.readouterr().err


def test_reveal_prints_the_ratings_by_engine(tmp_path, capsys):
    items = make_items()
    key = voice.build_key(items, list(range(6)), 5, voice.engine_speed(items, {}))
    (tmp_path / "key.json").write_text(json.dumps(key))
    (tmp_path / "ratings.json").write_text(json.dumps({"sample-01.wav": {"rating": 4}, "sample-03.wav": 2}))
    assert voice.main(["reveal", str(tmp_path)]) == 0
    printed = capsys.readouterr().out
    assert printed.index("chatterbox") < printed.index("zonos") and "speed zonos: real-time factor 2.0" in printed


def test_hints_command_writes_the_seed(tmp_path):
    target = tmp_path / "hints.json"
    assert voice.main(["hints", "--seed", str(target)]) == 0
    written = json.loads(target.read_text())
    assert written["Sandbox"] == "Sändbocks" and written == voice.seed_hints()


def test_an_engine_in_its_own_venv_is_run_through_a_job_file(tmp_path, fake_ffmpeg, monkeypatch):
    """ab hands the engine's work to `voice.py _render JOB` in that engine's Python; here the call is made in process."""
    stub = StubEngine("zonos", True, 44100)
    monkeypatch.setattr(voice, "make_engine", lambda *a, **k: stub)
    seen = []

    real_run = subprocess.run

    def run(command, **kwargs):
        if "_render" not in command:  # the stand-in ffmpeg
            return real_run(command, **kwargs)
        seen.append(command)
        return types.SimpleNamespace(returncode=voice.main([command[2], command[3]]))

    monkeypatch.setattr(voice.subprocess, "run", run)
    out = tmp_path / "ab"
    key = voice.ab(["zonos"], ["/refs/a.wav"], ["Ein Text."], out, settings=[{"pitch_std": 40}], lang="de", seed=9,
                   ffmpeg=fake_ffmpeg, pythons={"zonos": "/venvs/zonos/bin/python"})
    assert seen[0][0] == "/venvs/zonos/bin/python" and seen[0][2] == "_render"
    assert not (out / ".raw").exists()  # the raw folder, job files included, is removed at the end
    assert list(key["samples"]) == ["sample-01.wav"] and key["samples"]["sample-01.wav"]["ref"] == "a.wav"
    assert key["samples"]["sample-01.wav"]["settings"] == {"pitch_std": 40.0}
    assert stub.seen == [("Ein Text.", "/refs/a.wav", {"pitch_std": 40.0})]
    assert (out / "sample-01.wav").exists()


def test_a_failed_job_in_another_python_is_reported(tmp_path, fake_ffmpeg, monkeypatch):
    monkeypatch.setattr(voice.subprocess, "run", lambda command, **kw: types.SimpleNamespace(returncode=3))
    with pytest.raises(voice.VoiceError, match="zonos failed in"):
        voice.ab(["zonos"], [], ["Text."], tmp_path / "ab", ffmpeg=fake_ffmpeg, pythons={"zonos": "/x/python"})


def test_python_option_is_checked(tmp_path, capsys):
    texts = tmp_path / "t.txt"
    texts.write_text("Text.\n")
    assert voice.main(["ab", "--engines", "zonos", "--texts", str(texts), "--out", str(tmp_path / "o"),
                       "--python", "zonos"]) == 2
    assert "ENGINE=PATH" in capsys.readouterr().err


def test_prepare_text_keeps_a_passage_whole_up_to_its_limit():
    """The voices read in context (user 2026-12-10: "die abstände und das betonte lesen im zusammenhang fehlt"): a
    caption is said as one passage, its sentences together, as long as it fits PASSAGE_CHARS; a longer one is cut
    at sentence ends into the fewest pieces, never inside a sentence that fits."""
    text = "Erster Satz. Zweiter Satz, mit Komma. Dritter Satz!"
    assert voice.prepare_text(text) == [text]
    assert voice.prepare_text(text, passage=False) == ["Erster Satz.", "Zweiter Satz, mit Komma.", "Dritter Satz!"]
    long_text = " ".join(f"Satz Nummer {n} sagt etwas." for n in range(30))
    pieces = voice.prepare_text(long_text)
    assert len(pieces) > 1 and all(len(p) <= voice.PASSAGE_CHARS for p in pieces)
    assert " ".join(pieces) == long_text and all(p.endswith(".") for p in pieces)


def test_the_measured_hints_of_an_engine_come_before_the_ones_given(tmp_path):
    """docs/video/hints/ENGINE-LANG.json: the spellings measured on the engine (a phoneme recognizer against the
    English pronunciation, 2026-12-10) over the seed; a --hints file over those."""
    measured = voice.measured_hints_path("chatterbox", "de")
    assert measured.name == "chatterbox-de.json" and measured.parent.name == "hints"
    data = json.loads(measured.read_text(encoding="utf-8"))
    hints = voice.engine_hints("chatterbox", "de")
    assert all(hints[k] == v for k, v in data.items())
    own = tmp_path / "mine.json"
    term = next(iter(data))
    own.write_text(json.dumps({term: "MINE"}), encoding="utf-8")
    assert voice.engine_hints("chatterbox", "de", own)[term] == "MINE"
    assert voice.engine_hints("nosuch", "de") == voice.seed_hints()
