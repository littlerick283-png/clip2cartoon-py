"""Beginner entry point used by 'Make Video.bat' / make_video.command.

- Audio/video files dropped on the launcher (or picked in a window) become cartoon videos,
  saved next to the original as <name>_cartoon.mp4, then opened.
- Script: <name>.srt or <name>.txt next to the audio, or subtitles inside a video.
  A .txt script may contain mood tags like [angry] or [happy].
- Character, in this order: my_character/ (your own PNG art), character.json
  (e.g. {"preset": "alien_cowboy"} plus any changes), otherwise the default.
- settings.json (optional): {"captions": true, "caption_pos": "bottom", "moods": "auto", "canvas": "1080x1920"}
"""
import json
import os
import subprocess
import sys
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from main import DEFAULT_CHARACTER, build_avatar_video, resolve_character  # noqa: E402
from pipeline.captions import CaptionStyle  # noqa: E402


def pick_files() -> list[str]:
    try:
        import tkinter as tk
        from tkinter import filedialog
    except ImportError:
        return []
    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    files = filedialog.askopenfilenames(
        title="Choose your voiceover (audio or video)",
        filetypes=[("Audio / video", "*.mp3 *.wav *.m4a *.aac *.ogg *.flac *.mp4 *.mov *.mkv *.webm"),
                   ("All files", "*.*")])
    root.destroy()
    return list(files)


def open_file(path: Path) -> None:
    try:
        if os.name == "nt":
            os.startfile(path)
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(path)])
        else:
            subprocess.Popen(["xdg-open", str(path)])
    except Exception:
        pass


def main() -> int:
    files = sys.argv[1:] or pick_files()
    if not files:
        print("No file chosen. Drag an audio or video file onto 'Make Video.bat', or double-click it to pick one.")
        return 1

    settings = {}
    if (HERE / "settings.json").exists():
        settings = json.loads((HERE / "settings.json").read_text(encoding="utf-8-sig"))
    canvas = settings.get("canvas")

    if (HERE / "my_character" / "body.png").exists():
        character = str(HERE / "my_character")
    elif (HERE / "character.json").exists():
        character = str(HERE / "character.json")
    else:
        character = DEFAULT_CHARACTER
    rig = resolve_character(character, canvas)
    bg = next((str(p) for p in (HERE / "background.png", HERE / "background.jpg") if p.exists()), None)
    style = CaptionStyle(position=settings.get("caption_pos", "bottom"),
                         max_words=int(settings.get("caption_words", 4)),
                         uppercase=settings.get("caption_case", "upper") == "upper")

    failed = 0
    for f in files:
        media = Path(f)
        out = media.with_name(media.stem + "_cartoon.mp4")
        script = next((p for p in (media.with_suffix(".srt"), media.with_suffix(".txt")) if p.exists()), None)
        print(f"\n=== {media.name} ===")
        print(f"Character: {Path(rig).name}" + (f" | Script: {script.name}" if script else ""))
        try:
            build_avatar_video(str(media), str(rig), str(out),
                               transcript_path=str(script) if script else None, bg_image=bg,
                               captions=settings.get("captions", True), caption_style=style,
                               moods=settings.get("moods", "auto"),
                               base_mood=settings.get("base_mood", "neutral"))
            open_file(out)
        except Exception:
            traceback.print_exc()
            print(f"\nSomething went wrong with {media.name}. Copy the text above and send it to Claude.")
            failed += 1
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
