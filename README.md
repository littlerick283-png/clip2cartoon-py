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

## Project layout
| Path | What |
|---|---|
| `main.py` | Single-character renderer (CLI) |
| `scene.py` | Multi-character scene renderer |
| `app.py` | Tkinter "Cartoon Maker" window |
| `pipeline/` | Lip sync, motion, camera, captions, compositor, audio cleanup, voices |
| `tools/build_character.py` | Procedural character and rig builder, with look rules |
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
