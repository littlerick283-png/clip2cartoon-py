"""Render a multi-character scene (interview, skit, podcast).

    python scene.py clip.mp4 scenes/interview.json -o out.mp4

See pipeline/scene.py for the scene file format. Who-speaks-when lives in a plain
text file (e.g. speakers.txt) so it's easy to correct and re-render.
"""
import argparse
import json
import tempfile
import time
from pathlib import Path

from main import resolve_character
from pipeline.audio_prep import clean_audio, get_frame_volumes, normalize_audio
from pipeline.lipsync import generate_mouth_timeline
from pipeline.captions import CaptionRenderer, CaptionStyle, load_transcript, time_words
from pipeline.scene import render_closeups, render_scene


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("audio")
    ap.add_argument("scene", help="Scene .json")
    ap.add_argument("-o", "--output")
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("-t", "--transcript", help="Script .txt or .srt (else subtitles inside the video)")
    ap.add_argument("--no-captions", action="store_true")
    ap.add_argument("--translated", action="store_true",
                    help="the script is a translation: use it for captions only, not to guide the lip sync")
    ap.add_argument("--caption-pos", choices=["bottom", "middle", "top"], default="bottom")
    ap.add_argument("--clean-audio", choices=["restore", "clean", "light", "off"], default="clean",
                    help="Fix old/bad audio: restore (old tape, pops), clean (default), light (music), off")
    a = ap.parse_args()
    out = a.output or str(Path(a.audio).with_name(Path(a.audio).stem + "_scene.mp4"))
    t0 = time.time()
    with tempfile.TemporaryDirectory() as tmp:
        wav = str(Path(tmp) / "a.wav")
        print("1. Reading audio...")
        audio = a.audio
        if a.clean_audio != "off":
            audio = clean_audio(a.audio, str(Path(tmp) / "clean.wav"), a.clean_audio)
            if audio != a.audio:
                print(f"   audio cleaned ({a.clean_audio})")
        normalize_audio(audio, wav)
        volumes, duration = get_frame_volumes(wav, fps=a.fps)
        print(f"2. Lip sync ({duration:.1f}s)...")
        tr = load_transcript(a.transcript, media_path=a.audio)
        mouths, engine = generate_mouth_timeline(wav, len(volumes), fps=a.fps, volumes=volumes,
                                                 dialog_text=tr.plain_text() if tr and not a.translated else None)
        print(f"   engine: {engine}")
        cap = None
        if tr and not a.no_captions:
            time_words(tr, mouths, a.fps)
            if tr.words:
                W, H = (int(v) for v in json.loads(Path(a.scene).read_text(encoding="utf-8")).get("canvas", "1920x1080").lower().split("x"))
                fin = bool(json.loads(Path(a.scene).read_text(encoding="utf-8")).get("finish", True))
                cap = CaptionRenderer(tr.words, (W, H), a.fps, CaptionStyle(position=a.caption_pos, polish=fin))
                print(f"   captions: {len(cap.pages)} lines")
        print("3. Characters...")
        layout = json.loads(Path(a.scene).read_text(encoding="utf-8")).get("layout")
        render = render_closeups if layout == "closeups" else render_scene
        render(a.scene, audio, out, fps=a.fps, resolve_character=resolve_character,
               mouths_global=mouths, volumes=volumes, captions=cap)
    print(f"Done! Saved to {out}  ({time.time() - t0:.1f}s for {duration:.1f}s of audio)")


if __name__ == "__main__":
    main()
