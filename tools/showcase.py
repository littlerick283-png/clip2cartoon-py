"""Showcase layouts: put the original clip and its cartoon together in one video.

    python tools/showcase.py ORIGINAL.mp4 CARTOON.mp4 -o showcase.mp4 --layout stack
    python tools/showcase.py ORIGINAL.mp4 CARTOON.mp4 --layout pip --corner top-right

Layouts
  side  : side by side (original left, cartoon right). Good for vertical clips.
  stack : original on top, cartoon below, in one tall 1080x1920 video. Made for TikTok/Reels/Shorts.
  pip   : the cartoon fills the frame, the original sits in a small rounded box in a corner
          (--swap puts the original full-size and the cartoon in the box).
  wipe  : the original, then a sweep reveals the cartoon underneath at --at seconds.

Labels ("ORIGINAL" / "ANIMATED") are added unless --no-labels. Audio comes from the cartoon
(already cleaned). Both videos are lined up from their start; they should be the same clip.
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def probe(path):
    from pipeline.deps import ffmpeg_exe
    ffprobe = str(Path(ffmpeg_exe()).with_name("ffprobe"))
    try:
        out = subprocess.run([ffprobe, "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                              "-of", "json", str(path)], capture_output=True, text=True, check=True).stdout
        s = json.loads(out)["streams"][0]
        return int(s["width"]), int(s["height"])
    except Exception:  # bundled FFmpeg has no ffprobe: read the size from ffmpeg's banner
        import re
        err = subprocess.run([ffmpeg_exe(), "-i", str(path)], capture_output=True, text=True).stderr
        m = re.search(r"Video:.*?(\d{2,5})x(\d{2,5})", err)
        return int(m.group(1)), int(m.group(2))


def _font():
    from pipeline.captions import FONT_CANDIDATES
    for p in FONT_CANDIDATES:
        if Path(p).exists():
            return p
    return None


def label(text, x, y, size=42):
    font = _font()
    f = f"fontfile='{font}':" if font else ""
    f = f.replace("\\", "/").replace(":/", "\\:/")
    return (f"drawtext={f}text='{text}':x={x}:y={y}:fontsize={size}:fontcolor=white:"
            f"box=1:boxcolor=black@0.55:boxborderw=14")


def build(original, cartoon, out, layout="stack", corner="top-right", swap=False, labels=True, at=2.0):
    from pipeline.deps import ffmpeg_exe
    ow, oh = probe(original)
    cw, ch = probe(cartoon)
    L1, L2 = ("ANIMATED", "ORIGINAL") if swap else ("ORIGINAL", "ANIMATED")
    if layout == "stack":
        W, H = 1080, 1920
        half = H // 2
        # each half is filled edge to edge (centre-cropped), no black bars
        fc = (f"[0:v]scale={W}:{half}:force_original_aspect_ratio=increase,crop={W}:{half}[a];"
              f"[1:v]scale={W}:{half}:force_original_aspect_ratio=increase,crop={W}:{half}[b];"
              f"[a][b]vstack=inputs=2[v0]")
        lab = [label("ORIGINAL", 30, 30), label("ANIMATED", 30, half + 30)]
    elif layout == "side":
        H = 1080 if max(oh, ch) <= 1080 or ow > oh else 1280
        H -= H % 2
        fc = (f"[0:v]scale=-2:{H}[a];[1:v]scale=-2:{H}[b];[a][b]hstack=inputs=2[v0]")
        a_w = round(ow * H / oh / 2) * 2
        lab = [label("ORIGINAL", 30, 30), label("ANIMATED", a_w + 30, 30)]
    elif layout == "pip":
        big, small = (0, 1) if swap else (1, 0)
        bw, bh = (ow, oh) if swap else (cw, ch)
        W = 1920 if bw >= bh else 1080
        H = round(W * bh / bw / 2) * 2
        sw = round(W * (0.30 if W > H else 0.40) / 2) * 2
        m = 36
        pos = {"top-right": (f"W-w-{m}", f"{m}"), "top-left": (f"{m}", f"{m}"),
               "bottom-right": (f"W-w-{m}", f"H-h-{m}"), "bottom-left": (f"{m}", f"H-h-{m}")}[corner]
        fc = (f"[{big}:v]scale={W}:{H}[bg];"
              f"[{small}:v]scale={sw}:-2,pad=iw+12:ih+12:6:6:white[sm];"
              f"[bg][sm]overlay={pos[0]}:{pos[1]}[v0]")
        sx = f"W-{sw}-{m}" if "right" in corner else f"{m}"
        lab = [label("ANIMATED" if swap else "ORIGINAL", (W - sw - m + 14) if "right" in corner else m + 14,
                     (m + 14) if "top" in corner else f"H-{m}-60", 30)]
    elif layout == "wipe":
        W, H = cw, ch
        d = 0.8
        fc = (f"[0:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}[a];[1:v]scale={W}:{H}[b];"
              f"[a][b]overlay=x='if(lt(t\\,{at})\\,W\\,W-W*min(1\\,(t-{at})/{d}))':y=0[v0]")
        lab = []
    else:
        raise SystemExit(f"unknown layout {layout}")
    chain = "[v0]" + (",".join(lab) if labels and lab else "null") + "[v]"
    cmd = [ffmpeg_exe(), "-y", "-loglevel", "error", "-i", str(original), "-i", str(cartoon),
           "-filter_complex", fc + ";" + chain, "-map", "[v]", "-map", "1:a?", "-shortest",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(out)]
    subprocess.run(cmd, check=True)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("original")
    ap.add_argument("cartoon")
    ap.add_argument("-o", "--output")
    ap.add_argument("--layout", choices=["stack", "side", "pip", "wipe"], default="stack")
    ap.add_argument("--corner", choices=["top-right", "top-left", "bottom-right", "bottom-left"], default="top-right")
    ap.add_argument("--swap", action="store_true", help="pip: original full-size, cartoon in the box")
    ap.add_argument("--at", type=float, default=2.0, help="wipe: when the cartoon sweeps in (seconds)")
    ap.add_argument("--no-labels", action="store_true")
    a = ap.parse_args()
    out = a.output or str(Path(a.cartoon).with_name(Path(a.cartoon).stem + f"_{a.layout}.mp4"))
    build(a.original, a.cartoon, out, a.layout, a.corner, a.swap, not a.no_labels, a.at)
    print("Saved", out)


if __name__ == "__main__":
    main()
