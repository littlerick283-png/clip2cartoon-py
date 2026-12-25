"""Put real footage behind a character rendered on a green screen.

1. Make a green backdrop and a keyed copy of the character spec:
       python tools/footage_backdrop.py --make-green green.png
   then set "background": "<path to green.png>" and "rim_light": "#ffe6b8" in the spec.
2. Render (main.py, or scene.py with "scale" < 1 to shrink the character), camera off,
   --caption-pos top.
3. Composite:
       python tools/footage_backdrop.py cartoon_green.mp4 source.mp4 audio.wav out.mp4 --crop 1080:800:0:1110 --x 450
"""
import argparse
import subprocess

from PIL import Image

import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from pipeline.deps import ffmpeg_exe

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("files", nargs="*", help="character_video source_video audio output")
ap.add_argument("--make-green", metavar="PNG", help="write a 1080x1920 green backdrop and exit")
ap.add_argument("--crop", default="1080:800:0:1110", help="ffmpeg crop w:h:x:y of the source footage")
ap.add_argument("--x", type=int, default=450, help="horizontal offset into the scaled-up footage")
ap.add_argument("--blur", type=float, default=2.0, help="soften the footage (it is upscaled)")
ap.add_argument("--key", default="0.38:0.04", help="colorkey similarity:blend")
a = ap.parse_args()

if a.make_green:
    Image.new("RGB", (1080, 1920), (0, 255, 0)).save(a.make_green)
    raise SystemExit(f"wrote {a.make_green}")
if len(a.files) != 4:
    ap.error("need character_video source_video audio output")
char, src, audio, out = a.files
# no despill: it turns yellows (caption highlights, hi-vis) orange
fc = (f"[0:v]fps=30,crop={a.crop},scale=-2:1920,crop=1080:1920:{a.x}:0,gblur=sigma={a.blur},"
      f"eq=brightness=-0.03:saturation=0.92,setsar=1[bg];"
      f"[1:v]fps=30,colorkey=0x00FF00:{a.key.replace(':', ':', 1)},setsar=1[fg];[bg][fg]overlay=0:0:shortest=1[v]")
subprocess.run([ffmpeg_exe(), "-y", "-loglevel", "error", "-i", src, "-i", char, "-i", audio, "-filter_complex", fc,
                "-map", "[v]", "-map", "2:a", "-c:v", "libx264", "-crf", "20", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "192k", "-shortest", out], check=True)
print("saved", out)
