# ClipSeeker

**Local-first video clipper CLI with Shorts presets — no ffmpeg required, no GPU, offline.**

ClipSeeker scores the shots of a long video for "clip-worthiness", suggests
ready-to-post vertical (9:16) Shorts candidates, generates SRT captions in
English, Hindi and Roman Urdu, and either cuts the clips with ffmpeg (when
installed) or writes an edit-decision-list (EDL) JSON instead.

## Credit — original inspiration

ClipSeeker is an original implementation built from the *concept* of
[AutoClip](https://github.com/zhouxiaoka/autoclip) by
[zhouxiaoka](https://github.com/zhouxiaoka) — the open-source OpusClip
alternative: a local-first AI clipping tool that turns long videos, links or
live-stream replays into ready-to-post vertical clips (finds best moments,
tracks the speaker, burns in captions). AutoClip is MIT-licensed; ClipSeeker
is also MIT-licensed. **No code was copied from AutoClip** — ClipSeeker is a
small, stdlib-only Python CLI written from scratch, and it deliberately does
less: it works from shot/transcript data you supply instead of running AI
models over video. If you want full AI moment detection, speaker tracking and
burned-in captions, use the original AutoClip.

## Honest limits — read this first

- **No AI moment detection without a model.** Scoring is feature-based on
  the shot/transcript data you supply (`speech_density`, `energy`, `faces`,
  keywords, text). ClipSeeker cannot watch a video and "find the best
  moment" by itself — it ranks the moments your shot list describes.
- **No video decoding without ffmpeg/OpenCV.** Without ffmpeg, ClipSeeker
  never touches video bytes: it outputs an EDL JSON with start/end times,
  crop guidance and the exact ffmpeg commands to run later.
- **No transcription.** Captions come from a transcript JSON *you* supply
  (e.g. from Whisper or a manual transcript). ClipSeeker times and wraps
  that text into SRT; it does not listen to audio.
- **No downloads.** ClipSeeker never fetches a video from a link. Give it a
  local frames JSON and, for cutting, a local video file.

## Install

Python 3.10+ only. No third-party dependencies — standard library only.

```bash
git clone https://github.com/CyberBoy50/ClipSeeker.git
cd ClipSeeker
pip install -e .          # gives you the `clipseeker` command
# or run without installing:
python -m clipseeker --help
```

Optional: install [ffmpeg](https://ffmpeg.org/) if you want real cuts
instead of an EDL. On Ubuntu/Debian: `sudo apt install ffmpeg`.
On Windows: `winget install ffmpeg`. Check with `ffmpeg -version`.

## Input formats

### Frames JSON (`--frames-json`)

A shot list describing the source video — the same pattern as
ShotSeeker's `--frames-json`. Only `start` and `end` (or `duration`) are
required per shot:

```json
{
  "source": "podcast-ep12.mp4",
  "source_width": 1920,
  "source_height": 1080,
  "duration": 600.0,
  "shots": [
    {
      "id": "shot-002",
      "start": 20.0,
      "end": 55.0,
      "speech_density": 0.95,
      "energy": 0.8,
      "faces": 1,
      "face_x": 0.48,
      "keywords": ["ai", "tools"],
      "text": "The secret nobody tells you about AI tools..."
    }
  ]
}
```

| Field | Meaning |
|---|---|
| `start` / `end` | Shot boundaries in seconds (`duration` may replace `end`) |
| `speech_density` | 0–1, fraction of the shot containing speech |
| `energy` | 0–1, motion / audio energy |
| `faces` | Face count (0 = no face on screen) |
| `face_x` | 0–1, horizontal face centre — centres the 9:16 crop on the speaker |
| `keywords` / `text` | Topic tags / transcript snippet, used for keyword scoring and hooks |

See [`examples/frames-sample.json`](examples/frames-sample.json).

### Transcript JSON (`--transcript`)

```json
{
  "language": "en",
  "segments": [
    {"start": 20.0, "end": 24.5, "text": "The secret nobody tells you about AI tools"}
  ]
}
```

`language` is `en`, `hi`, `ur` or `roman-urdu`. Hindi (Devanagari) and
Roman Urdu text are passed through unchanged — you supply the text,
ClipSeeker only times and wraps it. See
[`examples/transcript-sample.json`](examples/transcript-sample.json),
[`examples/transcript-roman-urdu.json`](examples/transcript-roman-urdu.json)
and [`examples/transcript-hindi.json`](examples/transcript-hindi.json).

## Usage

### Score every shot

```bash
clipseeker score --frames-json examples/frames-sample.json \
  --keywords ai,tools,security
```

Outputs JSON: each shot with a 0–1 `score`, its component breakdown
(`speech`, `energy`, `faces`, `keywords`, `duration_fit`), keyword hits
and whether it opens with a hook.

### Suggest Shorts candidates

```bash
clipseeker suggest --frames-json examples/frames-sample.json \
  --preset fleetzone-shorts --top 3 --keywords ai,tools
```

Each candidate is a non-overlapping 15–60 s window (preset band) with
start/end times, score, shot IDs, a title hint and 9:16 safe-crop guidance
(crop rectangle in source pixels + an `ffmpeg_crop_filter` string, centred
on the speaker when `face_x` is known).

### Generate SRT captions

```bash
clipseeker captions --transcript examples/transcript-sample.json \
  --output clip-01.srt

# Roman Urdu transcript, FleetZone caption style:
clipseeker captions --transcript examples/transcript-roman-urdu.json \
  --preset fleetzone-shorts --output clip-01-ur.srt
```

Long segments are split into timed sub-cues so no line exceeds the
preset's character limit and no cue has more than 2 lines.

### Presets

```bash
clipseeker presets                  # list all presets
clipseeker presets fleetzone-shorts # show one preset as JSON
clipseeker presets --json           # all presets as JSON
```

| Preset | Band | Target | Notes |
|---|---|---|---|
| `fleetzone-shorts` | 30–60 s | 54 s | FleetZone house Short: 1080×1920, hook-first, Hindi voiceover + English captions |
| `fleetzone-hook-first` | 15–60 s | 45 s | Strongest opening line leads, even if a later shot scores higher |
| `podcast-vertical` | 30–60 s | 50 s | Speech-led interview / podcast |
| `gaming-highlight` | 15–45 s | 30 s | Energy-led, short and punchy |
| `interview-vertical` | 30–60 s | 55 s | Faces + speech |
| `tiktok-60` | 15–60 s | 58 s | Generic 60 s vertical |
| `reels-30` | 15–30 s | 28 s | Tight Instagram Reels cut |

### Cut clips (ffmpeg) or write an EDL

```bash
# With ffmpeg installed: really cuts vertical 9:16 clips.
clipseeker cut --frames-json examples/frames-sample.json \
  --video podcast-ep12.mp4 --preset fleetzone-shorts --top 3 \
  --out-dir clips/

# Without ffmpeg (or with --dry-run): writes clips/edl.json instead —
# start/end times, crop guidance and the exact ffmpeg command per clip.
clipseeker cut --frames-json examples/frames-sample.json --dry-run
```

## How scoring works

Each shot gets a weighted sum (default weights: speech 0.35, energy 0.25,
faces 0.15, keywords 0.15, duration-fit 0.10; presets override these).
Duration-fit is 1.0 inside the preset band and tapers to 0 outside it.
A shot whose text opens with a hook word (`secret`, `stop`, `mistake`,
`how`, …) earns a +0.05 bonus. Candidates are contiguous runs of shots
grown around the best-scoring seeds until they fill the preset band;
with a hook-first preset, hook-led clips rank ahead of equal-scoring ones.

## Tests

```bash
python -m pytest tests/ -q
```

`pytest` is a dev-only dependency (the tool itself needs nothing beyond
the standard library). If your system Python refuses `pip install pytest`,
use a virtual environment:

```bash
python -m venv .venv && .venv/bin/pip install pytest
.venv/bin/python -m pytest tests/ -q
```

## Project layout

```
clipseeker/
  clipseeker/
    __init__.py    version
    __main__.py    `python -m clipseeker`
    cli.py         subcommands: score / suggest / captions / presets / cut
    frames.py      frames JSON loading + validation
    scoring.py     feature-based clip-worthiness scoring
    suggest.py     merging scored shots into Shorts candidates
    captions.py    transcript JSON -> SRT (en / hi / ur / roman-urdu)
    presets.py     FleetZone + generic Shorts presets, 9:16 crop guidance
    edl.py         EDL JSON output + ffmpeg cutting
  tests/           pytest suite (frames, scoring, suggest, captions,
                   presets/edl, CLI)
  examples/        sample frames + transcript fixtures (en / hi / roman-urdu)
```

## License

MIT — see [LICENSE](LICENSE).
