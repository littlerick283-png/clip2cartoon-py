"""Rhubarb Lip Sync wrapper, with an amplitude-based fallback when Rhubarb is missing."""
import json
import subprocess
from pathlib import Path

from pipeline.deps import rhubarb_exe

def cues_to_timeline(cues: list[dict], total_frames: int, fps: int) -> list[str]:
    timeline = ["X"] * total_frames
    for cue in cues:
        start_f = round(cue["start"] * fps)
        end_f = min(round(cue["end"] * fps), total_frames)
        # Very short cues can round to zero length; keep at least one frame
        if end_f <= start_f and start_f < total_frames:
            end_f = start_f + 1
        for f in range(start_f, end_f):
            timeline[f] = cue["value"]
    return timeline


def generate_mouth_timeline(
    wav_path: str,
    total_frames: int,
    fps: int = 30,
    dialog_text: str | None = None,
    volumes: list[float] | None = None,
    recognizer: str = "pocketSphinx",
) -> tuple[list[str], str]:
    """Map a mouth shape to every video frame. Returns (timeline, engine_used).

    dialog_text is the transcript as a string (it is written to a temp file,
    since Rhubarb's -d flag takes a file path). Use recognizer="phonetic" for
    non-English speech.
    """
    rhubarb = rhubarb_exe()
    if rhubarb is None:
        if volumes is None:
            raise RuntimeError("Rhubarb not found and no volume curve given for fallback.")
        return volume_fallback_timeline(volumes), "volume-fallback"

    wav_path = str(Path(wav_path).resolve())  # Rhubarb runs from its own folder
    dialog_file = None
    if dialog_text:
        dialog_file = Path(wav_path).with_suffix(".dialog.txt")
        dialog_file.write_text(dialog_text, encoding="utf-8")
    out_file = Path(wav_path).with_suffix(".cues.json")

    def run(rec):
        """Run Rhubarb writing its result to a file (more reliable than reading its
        console output, which can come back empty on Windows). Returns cues or None."""
        cmd = [rhubarb, "-q", "-f", "json", "--recognizer", rec, "-o", str(out_file)]
        if dialog_file is not None:
            cmd += ["-d", str(dialog_file)]
        cmd.append(str(wav_path))
        out_file.unlink(missing_ok=True)
        try:
            res = subprocess.run(cmd, capture_output=True, cwd=str(Path(rhubarb).parent),
                                 creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except OSError as e:
            print(f"   Rhubarb could not start ({e}).")
            return None
        raw = out_file.read_text(encoding="utf-8", errors="replace") if out_file.exists() else ""
        if not raw.strip():
            raw = res.stdout.decode("utf-8", errors="replace")
        try:
            return json.loads(raw)["mouthCues"]
        except (ValueError, KeyError):
            err = res.stderr.decode("utf-8", errors="replace").strip().splitlines()
            print(f"   Rhubarb ({rec}) gave no result" + (f": {err[-1]}" if err else "") + ".")
            return None

    cues = run(recognizer)
    engine = "rhubarb"
    if cues is None and recognizer != "phonetic":
        print("   Trying Rhubarb's phonetic mode instead...")
        cues, engine = run("phonetic"), "rhubarb-phonetic"
    if cues is None:
        if volumes is None:
            raise RuntimeError("Lip sync failed and no volume curve was given for the fallback.")
        print("   Using simpler volume-based lip sync for this video.")
        return volume_fallback_timeline(volumes), "volume-fallback"
    return cues_to_timeline(cues, total_frames, fps), engine


def volume_fallback_timeline(volumes: list[float]) -> list[str]:
    """Crude 'flapping jaw' lip sync from loudness alone. Better than nothing."""
    timeline = []
    for v in volumes:
        if v < 0.08:
            timeline.append("X")
        elif v < 0.25:
            timeline.append("B")
        elif v < 0.5:
            timeline.append("C")
        else:
            timeline.append("D")
    return timeline
