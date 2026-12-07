# Portfolio video: sources and rendering

Builds `../procurement-analytics-olist-portfolio.mp4`, its subtitles (`.en.srt`, `.en.vtt`), the
1920x1080 thumbnail and `../procurement-analytics-olist-portfolio.render.json` (cue timings and
the narration source). The script, with the source of every figure, is
`../procurement-analytics-olist-portfolio-script.md`.

## Files

| File | Role |
|---|---|
| `narration.json` | Script: scenes and cues. One cue is one subtitle. `caption` overrides the subtitle text (for example "18%" for "Eighteen percent"). |
| `build_video.py` | Checks the spoken figures against the data, builds the timeline from the takes, draws every frame (Pillow) and encodes with ffmpeg. |
| `narration/scene_<id>.mp3` + `.json` | One ElevenLabs take per scene with its character timestamps (voice "Stephany's clone", `eleven_multilingual_v2`, speed 1.12). `voice.json` records the settings. |
| `assets/sa-monogram-1024.png` | SA monogram, rasterized and unmodified (same file as the FlowForge SLP and Brazil Resources Intelligence copies; the vector original is `dashboard/powerbi/assets/brand/sa-monogram-c2-forest.svg`). |
| `.cache/` | Decoded audio, review stills and logs (ignored by git). |

Visual inputs, all already in the repository:

- Power BI page screenshots in `dashboard/powerbi/screenshots/` (Spend & Concentration, Dispatch
  & Delivery, Supplier Scorecard, Score Weights, Action Matrix), used unchanged. They were taken
  in a pt-BR locale, so the report's numbers use decimal commas (77,1%); the video's own text uses
  US format. The Home page is not used.
- Committed exports: `data/processed/scorecard_sellers.csv`, `scorecard_parameters.csv`,
  `category_concentration.csv`, `dashboard/data/delay_matrix.csv` (the left-column figures and
  the weight bars are computed from them).
- `README.md` and `docs/findings.md` for the order count, the test counts and the Spearman range.

Words in the takes drive the timing of on-screen elements: each highlight appears when its figure
is spoken.

## Requirements

- Python 3.11 or later with Pillow, numpy, pandas and imageio-ffmpeg (ffmpeg comes with
  imageio-ffmpeg). DuckDB, Kaggle data and the notebooks are not needed: the video reads the
  exports already committed.
- Fonts installed: IBM Plex Sans, IBM Plex Mono and Newsreader.
- Windows, for the draft voice only (System.Speech). Recorded takes work anywhere.

## Narration with ElevenLabs

Set the key in your own shell (it is read from the environment and never written to disk), then
generate the missing takes and render in one step:

```powershell
$env:ELEVENLABS_API_KEY = [Environment]::GetEnvironmentVariable('ELEVENLABS_API_KEY','User')
python docs/media/video/source/build_video.py --elevenlabs-voice "Stephany's clone"
```

Each scene is read as one continuous take (endpoint `with-timestamps`, `mp3_44100_128`, with the
neighbouring scenes' text as context), so the voice keeps its rhythm across sentences; the
character timestamps place each subtitle. Options: `--elevenlabs-model` (default
`eleven_multilingual_v2`), `--stability` (0.55), `--similarity` (0.7), `--speed` (1.12); style
0, speaker boost off. Existing takes are kept; delete `narration/scene_<id>.mp3` and `.json` to
regenerate a scene. If a scene's text in `narration.json` changes, the build stops until its take
is regenerated.

## Rendering

```powershell
python docs/media/video/source/build_video.py               # video, subtitles, thumbnail
python docs/media/video/source/build_video.py --stills      # review frames in .cache/stills
python docs/media/video/source/build_video.py --no-captions # also a version without burned-in captions
```

The build first runs `check_narration`: 17 checks that recompute every spoken figure (and the key
on-screen ones) from the committed exports and docs, and stop the build if one no longer holds.
Rerun the project pipeline and notebooks (see the main README) before the video if the data
changes.

Timing follows the takes: each scene adds 0.4 s before its take and 0.45 s after it (plus `hold`
where set), with 0.4 s crossfades and 30 ms fades at every audio edge. Subtitles end before the
next one starts.

Audio clean-up: high-pass at 80 Hz, a light non-local-means denoiser that removes the voice
clone's microphone hiss in pauses, and loudness normalization to −16 LUFS (true peak −1.5 dB).
The denoiser is ffmpeg's `anlmdn` (s=0.0005, p=0.002, r=0.006, m=15) reimplemented in numpy
(`nlmeans`), because `anlmdn` in the bundled ffmpeg 9.0.2 crashes intermittently with heap
corruption on Windows; against `anlmdn`'s own output the numpy version gives a correlation of
0.99999 and the same pause noise.

The MP4 uses `+faststart` for web playback. The render writes `*.partial.mp4` and then replaces
the final file; close any player that has the MP4 open first.
