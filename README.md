# clip2cartoon-py

A Python pipeline that turns any clip with speech (a video, a podcast, a voice note, a song)
into a lip-synced 2D cartoon. It runs on a plain CPU. There's no AI video generation, no GPU and
no per-video fees: characters are procedurally drawn puppet rigs, and the animation is driven by
the audio.

```
clip.mp4 ──► audio cleanup ──► lip sync (Rhubarb) ──► moods, blinks, head motion, gestures ──► compositor ──► FFmpeg ──► cartoon.mp4
               (FFmpeg)          9 mouth shapes        living motion, beat sync, camera          layered PNG rig
```

## What it does
- **Lip sync.** Rhubarb Lip Sync picks one of 9 mouth shapes per frame, plus laughing mouths.
- **Procedural characters.** A character is a few lines of JSON:
  - face shapes, eyes, brows, teeth, lips
  - hair, beards, hats, masks, glasses
  - outfits, patterns, jackets, props
  - 40+ backdrops
- **Rendering.** Characters are drawn as layered rigs with cel shading, rim light and inked
  outlines.
- **Living motion.**
  - head tilt, nods and sway
  - breathing, mood-aware blinks and idle eye glances
  - hair that swings, resting arms and 21 gestures
  - 11 moods, including laugh
- **Multi-character scenes.** Characters take turns talking, and listeners look at the speaker
  and react. The camera can cut and push in.
- **Clip analyzer.** Optional, using PySceneDetect, MediaPipe and librosa. It finds the camera
  cuts, the people, who talks when (with a SURE / LIKELY / GUESS review sheet) and the music
  beat. Then it drafts the scene file for you.
- **Music.** Characters can nod and groove on the beat.
- **Audio cleanup.** On by default: de-click, denoise, level and loudness-normalize old
  recordings.
- **Captions.** Word by word, from subtitles or a script.
- **Before/after videos** (opt-in): stacked, side by side, picture-in-picture or a wipe reveal.

## Quick start
```bash
pip install -r requirements.txt
python main.py clip.mp4 -c alien_cowboy                  # one character
python scene.py clip.mp4 scenes/heist/c.json -o out.mp4  # several characters
python tools/build_character.py --list                   # all presets
```
On Windows, double-click **Cartoon Maker.bat** for a simple window: pick a clip, a character,
a shape and a mood. The first run installs what it needs. FFmpeg comes with `imageio-ffmpeg`,
and Rhubarb is downloaded into `bin/` on first use.

Optional extras for multi-person clips and music:
```bash
pip install -r requirements-extra.txt   # opencv, mediapipe, scenedetect, librosa
python tools/analyze_clip.py clip.mp4 -o drafts/clip
```

### Layered sets and colour grades (both on by default)
```bash
python main.py clip.mp4 -c long_hair_streamer --canvas 1080x1920
python main.py clip.mp4 -c long_hair_streamer --sets flat --grade none   # legacy look
```
Layered sets are the default (`--sets flat` brings back the legacy look). They redraw the character's background for the canvas it's rendered at (vertical
or wide) in depth layers: a soft back wall or sky, sharp props, and an out-of-focus object in
front of the character. The layers drift at different speeds as the camera moves (parallax),
a few lights twinkle, and the set's light falls on the character: a soft shadow on the side away
from the light and a coloured rim on the lit side. Layered so far: bedroom, studio, desert_base,
night_street, classroom; any other background stays flat.

`--grade` lays one colour look over the frame: `auto` (the default: mostly sad leans muted, mostly happy
leans warm, otherwise the set's own look), `warm`, `cool`, `muted`, `night`, `neon`, or `none` to turn it
off. Captions stay ungraded. In a scene file the same options are `"sets": "flat"` and `"grade": "none"`. Both add only a few
percent to render time. Preview a set on its own with `python tools/sets.py bedroom 1080x1920 -o set.png`.

### Life and finish (phase 2, both on by default)
```bash
python main.py clip.mp4 -c rent_rapper --life on --finish on
```
`--life on`: breathing that follows the mood (quicker when excited, slower and deeper when sad),
neck chains that swing a beat behind the head and settle, and a camera that opens slightly wide and
settles in 2 seconds, then makes one slow 7% push on the strongest moment roughly every 12 seconds
(with a short hold before a big laugh or shock). `--camera calm` still means no pushes.

`--finish on`: a soft vignette and fine film grain (both done inside the encoder, so they cost
almost nothing), a soft bloom around the set's brightest lights, and caption polish: a soft
shadow under the words and a small pop on each new word. In a scene file: `"life": true`,
`"finish": true`. Both are on by default: use `--life off` / `--finish off` (or `false` in a scene file) for the plain look. Measured cost: about 2% (one character) to 7% (two-person scene).

## Project layout
| Path | What |
|---|---|
| `main.py` | Single-character renderer (CLI) |
| `scene.py` | Multi-character scene renderer |
| `app.py` | Tkinter "Cartoon Maker" window |
| `pipeline/` | Lip sync, motion, camera, captions, compositor, audio cleanup, voices |
| `tools/build_character.py` | Procedural character and rig builder, with look rules |
| `pipeline/life.py`, `pipeline/finish.py` | Breathing, chain swing, camera beats; vignette, grain, bloom |
| `tools/sets.py` | Layered sets, drawn per canvas (`pipeline/backdrop.py` and `pipeline/grade.py` render them) |
| `tools/analyze_clip.py` | Cuts, faces, speakers, beat, and a draft scene |
| `tools/showcase.py` | Before/after layouts |
| `characters/` | Character specs (`README.md` lists every option) |
| `scenes/` | Example scenes |

## Make your own character
```json
{"name": "my_guy", "face": "square", "skin": "#e8b890", "hair": "buzz", "facial_hair": "boxed",
 "outfit": "hoodie", "outfit_color": "#2a64c8", "background": "night_street"}
```
```bash
python main.py clip.mp4 -c characters/my_guy.json
```

## Use with care
Make cartoons of people only in ways that are fair to them. Don't use this to impersonate,
mislead or harass anyone.

## Credits
- [Rhubarb Lip Sync](https://github.com/DanielSWolf/rhubarb-lip-sync) by Daniel S. Wolf (MIT), for the mouth-shape timing.
- [FFmpeg](https://ffmpeg.org), via `imageio-ffmpeg`, for encoding and audio filters.
- Pillow and NumPy for drawing. Optional: MediaPipe, PySceneDetect, librosa, OpenCV.

## License and support
MIT: use it, fork it, change it, sell what you make with it. If it helps you, or you take it
somewhere new, a tip or a shout-out to the original author is appreciated (see **Support**
below).

## Support
<!-- add your tip link here, e.g. Ko-fi / Buy Me a Coffee / GitHub Sponsors -->
If you build on this, a tip helps keep it going: **[tip link coming soon]**

## Cartoon Studio (point-and-click)

`python studio.py` (or double-click `Cartoon Studio.bat` / `Cartoon Studio.command`) opens a page in your
browser, served only on this computer (127.0.0.1). It has four steps:

1. Drop in a clip.
2. Pick one person or a conversation of 2 to 5 people. Each person gets a character card, a mood and a
   room. A conversation can be everyone in one room, or cut to whoever is talking.
3. Transcribe the clip with faster-whisper and fix any words. In a conversation, tap who says each line.
   There is a first guess from voice pitch.
4. Pick a shape, the camera and quick-preview mode, then make the video. It plays in the page.

Work files go to `studio_work/` (`clips/`, `videos/`, and `jobs/` with each render's scene.json, srt and
command line).

- `tools/make_thumbs.py` draws the picture cards in `ui/thumbs/`. Run it after adding characters.
- `tools/studio_catalog.py` lists the rooms the page offers.
- `tools/build_windows_package.py` builds `dist/CartoonStudio-Windows.zip`: the app, an embedded
  Python 3.12 with every package, and Rhubarb. Nothing needs installing on the PC.
