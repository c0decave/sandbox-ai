# Measured pronunciation hints

`ENGINE-LANG.json`: how to spell an English term so that ENGINE says it the English way inside German narration.

- **How measured (2026-12-10, Mac M5 Max):** the 80 most frequent English terms of the narration, each in the
  carrier sentence "Jetzt öffnen Sie X und sehen weiter." in up to three spellings - as written, the old hint, one
  derived from the term's English phonemes (espeak-ng). A phoneme recognizer (`facebook/wav2vec2-lv-60-espeak-cv-ft`)
  heard each sample; the spelling closest to German carrier + English term phonemes won.
- **Used by:** `voice.py say` (seed hints, then these, then `--hints FILE`).
- **Limits:** a proxy measure, not a listener; ties keep the term as written. Listen and override with `--hints`.
