"""Audio-to-cartoon-avatar CLI.

    python main.py clip.mp4                              # default character
    python main.py voice.mp3 -c alien_cowboy             # a preset (built on first use)
    python main.py voice.mp3 -c my_rig_folder -t script.txt --caption-pos top
    python main.py voice.mp3 -c spec.json --no-captions

Script text (-t .txt or .srt, or subtitles embedded in a video) improves lip sync,
drives word-by-word captions, and can carry mood tags: "[angry] How dare you!"
Moods: neutral, happy, angry, surprised, sad.
"""
import argparse
import json
import tempfile
import time
from pathlib import Path

from pipeline.animator import generate_blink_timeline
from pipeline.audio_prep import clean_audio, get_frame_volumes, normalize_audio
from pipeline.captions import CaptionRenderer, CaptionStyle, load_transcript, mood_timeline, time_words
from pipeline.lipsync import generate_mouth_timeline
from pipeline.renderer import Rig, render_video

ROOT = Path(__file__).resolve().parent
DEFAULT_CHARACTER = "hero"


def resolve_character(name: str, canvas: str | None = None) -> Path:
    """Accept a rig folder, a spec .json, or a preset name. Builds rigs on demand."""
    from tools.build_character import DEFAULTS, build, load_spec

    p = Path(name)
    if p.is_dir() and (p / "body.png").exists():
        return p
    if p.suffix.lower() == ".json" or (ROOT / "characters" / f"{name}.json").exists():
        spec = load_spec(str(p) if p.suffix.lower() == ".json" else name)
        if canvas:
            spec["canvas"] = canvas
        out = ROOT / "assets" / "characters" / (spec.get("name", p.stem) + (f"_{canvas}" if canvas else ""))
        stamp = out / "character.json"
        # rebuild when the spec changed (or the rig was never built)
        builder = ROOT / "tools" / "build_character.py"
        stale = (not stamp.exists() or json.loads(stamp.read_text(encoding="utf-8")) != {**DEFAULTS, **spec}
                 or stamp.stat().st_mtime < builder.stat().st_mtime)  # drawing code changed
        if stale:
            out.mkdir(parents=True, exist_ok=True)
            with _build_lock(out):  # parallel renders: only one builds, the others wait
                stale = (not stamp.exists() or json.loads(stamp.read_text(encoding="utf-8")) != {**DEFAULTS, **spec}
                         or stamp.stat().st_mtime < builder.stat().st_mtime)
                if stale:
                    print(f"   Building character '{spec.get('name', p.stem)}'...")
                    build(spec, out)
        return out
    rig = ROOT / "assets" / "characters" / name
    if (rig / "body.png").exists():
        return rig
    raise FileNotFoundError(f"No character called '{name}'. Use a rig folder, a .json spec, or one of: "
                            + ", ".join(sorted(x.stem for x in (ROOT / "characters").glob("*.json"))))


class _build_lock:
    """Exclusive lock on a rig folder while it is (re)built. No-op where fcntl is missing."""

    def __init__(self, folder: Path):
        self.path = folder.parent / (folder.name + ".lock")

    def __enter__(self):
        self.fh = open(self.path, "w", encoding="utf-8")
        try:
            import fcntl
            fcntl.flock(self.fh, fcntl.LOCK_EX)
        except ImportError:
            pass
        return self

    def __exit__(self, *exc):
        self.fh.close()


def background_schedule(items: list[str], size: tuple[int, int]):
    """["0=classroom", "0:10=hotel_room", "20=path/to.png"] -> [(seconds, Image)]."""
    from PIL import Image
    from pipeline.scene import parse_time
    from tools.build_character import DEFAULTS, background
    out = []
    for item in items:
        t, what = item.split("=", 1)
        p = Path(what)
        img = Image.open(p) if p.exists() else background({**DEFAULTS, "background": what}, *size)
        out.append((parse_time(t), img))
    return out


def parse_gestures(items):
    """["0:12=punch", "21=point:2"] -> [(seconds, pose, hold)]"""
    from pipeline.scene import parse_time
    out = []
    for it in items or []:
        t, rest = it.split("=", 1)
        pose, _, hold = rest.partition(":")
        out.append((parse_time(t), pose, float(hold or 1.3)))
    return out


def build_avatar_video(audio_path: str, rig_dir: str, output_mp4: str, fps: int = 30,
                       transcript_path: str | None = None, dialog: str | None = None,
                       bg_image: str | None = None, recognizer: str = "pocketSphinx",
                       seed: int = 42, squash: bool = True, captions: bool = True,
                       caption_style: CaptionStyle | None = None, moods: str = "auto",
                       base_mood: str = "neutral", bg_at: list[str] | None = None,
                       camera: str = "auto", shake: bool = False,
                       gesture_at: list | None = None, gestures_auto: bool = True, gesture_rate: str = "calm",
                       idle_pose: str | None = None, beat_sync: bool = False, clean: str = "clean",
                       sets: str = "layered", grade: str = "auto",
                       life: bool = False, finish: bool = False) -> dict:
    t0 = time.time()
    rig = Rig(rig_dir)
    with tempfile.TemporaryDirectory() as tmp:
        wav_path = str(Path(tmp) / "normalized.wav")

        print("1. Reading audio...")
        media_path = audio_path            # subtitles are read from the original file
        if clean != "off":
            audio_path = clean_audio(audio_path, str(Path(tmp) / "clean.wav"), clean)
            if audio_path != media_path:
                print(f"   audio cleaned ({clean})")
        normalize_audio(audio_path, wav_path)
        volumes, duration = get_frame_volumes(wav_path, fps=fps)
        total_frames = len(volumes)

        tr = load_transcript(transcript_path, dialog, media_path=media_path)
        if tr:
            src = transcript_path or ("text" if dialog else "subtitles inside the video")
            print(f"   script: {src} ({len(tr.plain_text().split())} words)")

        print(f"2. Lip sync ({duration:.1f}s, {total_frames} frames)...")
        mouths, engine = generate_mouth_timeline(
            wav_path, total_frames, fps=fps, dialog_text=tr.plain_text() if tr else None,
            volumes=volumes, recognizer=recognizer)
        print(f"   engine: {engine}")

        print("3. Blinks, moods, captions...")
        blinks = generate_blink_timeline(total_frames, fps=fps, seed=seed)
        if tr:
            time_words(tr, mouths, fps)
        mood_tl = None
        if moods != "off":
            mood_tl = mood_timeline(tr, volumes, fps, auto=(moods == "auto"), available=rig.moods, base=base_mood)
            used = sorted(set(mood_tl) - {"neutral"})
            print(f"   moods: {', '.join(used) if used else 'neutral only'}")
        cap = None
        if captions and tr and tr.words:
            if finish:
                from dataclasses import replace as _dc_replace
                caption_style = _dc_replace(caption_style or CaptionStyle(), polish=True)
            cap = CaptionRenderer(tr.words, rig.size, fps, caption_style)
            print(f"   captions: {len(cap.pages)} lines")

        beats = None
        if beat_sync:
            from pipeline.expression import find_beats
            beats = find_beats(audio_path)
            print(f"   beat sync: {len(beats)} beats" if beats else "   beat sync: no steady beat found")
        print("4. Drawing and encoding video...")
        render_video(rig_dir, audio_path, output_mp4, mouths, blinks, volumes,
                     fps=fps, bg_image=bg_image, squash=squash, mood_timeline=mood_tl, captions=cap,
                     bg_schedule=background_schedule(bg_at, rig.size) if bg_at else None,
                     camera=camera, shake=shake, gesture_at=gesture_at, gestures_auto=gestures_auto, gesture_rate=gesture_rate,
                     idle_pose=idle_pose, beats=beats, sets=sets, grade=grade, life=life, finish=finish)

    elapsed = time.time() - t0
    print(f"Done! Saved to {output_mp4}  ({elapsed:.1f}s for {duration:.1f}s of audio)")
    return {"output": output_mp4, "duration": duration, "engine": engine,
            "captions": cap is not None, "moods": sorted(set(mood_tl or ["neutral"]))}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("audio", help="Audio or video file with the voice (.mp3, .wav, .m4a, .mp4, ...)")
    ap.add_argument("-c", "-r", "--character", default=DEFAULT_CHARACTER,
                    help="Preset name, character .json spec, or rig folder")
    ap.add_argument("-o", "--output", help="Output .mp4 (default: <audio>_cartoon.mp4)")
    ap.add_argument("-t", "--transcript", help="Script as .txt (may contain [mood] tags) or .srt")
    ap.add_argument("--canvas", help="Build preset at this size, e.g. 1080x1920 for vertical")
    ap.add_argument("--bg", help="Background image (overrides the character's background)")
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--bg-at", nargs="+", metavar="TIME=BACKGROUND",
                    help='Change background at times, e.g. --bg-at 0=classroom 10=hotel_room 20=riverbank')
    ap.add_argument("--no-captions", action="store_true")
    ap.add_argument("--caption-pos", choices=["bottom", "middle", "top"], default="bottom")
    ap.add_argument("--caption-words", type=int, default=4, help="Max words per caption line")
    ap.add_argument("--caption-case", choices=["upper", "normal"], default="upper")
    ap.add_argument("--moods", choices=["auto", "tags", "off"], default="auto",
                    help="auto: tags + automatic; tags: only [mood] tags; off: always neutral")
    ap.add_argument("--base-mood", default="neutral", choices=["neutral", "happy", "angry", "surprised", "sad", "smug", "scared", "confused", "disgusted", "sleepy", "laugh"],
                    help="Mood the character holds between tagged/automatic moods (e.g. angry for a shouty promo)")
    ap.add_argument("--camera", choices=["auto", "calm", "lively", "wild", "off"], default="auto",
                    help="Camera: auto = slow side-to-side drift with rare gentle push-ins; calm = drift only; lively = the old busier camera; wild; off")
    ap.add_argument("--gesture-at", nargs="+", metavar="TIME=POSE[:HOLD]",
                    help="Place gestures: 0:12=punch 21=point:2  (poses: point point_l fist open shrug wave punch cross)")
    ap.add_argument("--gestures", choices=["calm", "normal", "lively"], default="calm",
                    help="How often automatic hand gestures happen (calm = rarely, only big moments)")
    ap.add_argument("--clean-audio", choices=["restore", "clean", "light", "off"], default="clean",
                    help="Fix old/bad audio: restore (old tape: heavy de-click, pops, hiss), clean (default: denoise, de-click, even out levels), light (music), off")
    ap.add_argument("--beat-sync", action="store_true", help="Music: nod the head on every beat (needs librosa)")
    ap.add_argument("--idle-pose", help="Resting pose between gestures: cross, hips, steeple, chin...")
    ap.add_argument("--no-auto-gestures", action="store_true", help="Only the gestures you place")
    ap.add_argument("--shake", action="store_true", help="Screen shake on sudden impact sounds")
    ap.add_argument("--phonetic", action="store_true", help="Phonetic lip sync (non-English speech)")
    ap.add_argument("--seed", type=int, default=42, help="Blink pattern")
    ap.add_argument("--no-squash", action="store_true")
    ap.add_argument("--sets", choices=["layered", "flat"], default="layered",
                    help="layered (default): depth-layered set drawn for this canvas, with parallax and set lighting "
                         "(bedroom, studio, desert_base, night_street, classroom; others stay flat). "
                         "flat: the legacy single background image")
    ap.add_argument("--grade", choices=["auto", "none", "warm", "cool", "muted", "night", "neon"], default="auto",
                    help="Colour grade over the whole frame. auto (default) follows the story's mood, else the "
                         "set's look; none turns grading off")
    ap.add_argument("--life", choices=["off", "on"], default="off",
                    help="on: mood-aware breathing, swinging neck chains, and a camera that opens wide, then "
                         "makes one slow push per beat (a short hold before big reactions)")
    ap.add_argument("--finish", choices=["off", "on"], default="off",
                    help="on: soft vignette, fine film grain, bloom on set lights, caption shadow and word pop")
    a = ap.parse_args()

    audio = Path(a.audio)
    out = a.output or str(audio.with_name(audio.stem + "_cartoon.mp4"))
    rig = resolve_character(a.character, a.canvas)
    style = CaptionStyle(max_words=a.caption_words, position=a.caption_pos, uppercase=a.caption_case == "upper")
    build_avatar_video(str(audio), str(rig), out, fps=a.fps, transcript_path=a.transcript,
                       bg_image=a.bg, recognizer="phonetic" if a.phonetic else "pocketSphinx",
                       seed=a.seed, squash=not a.no_squash, captions=not a.no_captions,
                       caption_style=style, moods=a.moods, base_mood=a.base_mood, bg_at=a.bg_at,
                       camera=a.camera, shake=a.shake,
                       gesture_at=parse_gestures(a.gesture_at), gestures_auto=not a.no_auto_gestures, gesture_rate=a.gestures,
                       idle_pose=a.idle_pose, beat_sync=a.beat_sync, clean=a.clean_audio,
                       sets=a.sets, grade=a.grade, life=a.life == "on", finish=a.finish == "on")


if __name__ == "__main__":
    main()
