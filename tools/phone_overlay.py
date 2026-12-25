"""Composite a hand-held landscape phone playing source footage over a rendered character video.

    python tools/phone_overlay.py cartoon.mp4 source.mp4 audio.wav out.mp4 --crop 1080:800:0:1110

Render the character with --caption-pos top so the phone does not cover the captions.
"""
import sys, subprocess, math, numpy as np, imageio_ffmpeg
from PIL import Image, ImageDraw, ImageFilter
ff = imageio_ffmpeg.get_ffmpeg_exe()
import argparse
ap = argparse.ArgumentParser(description="Hand-held phone playing source footage over a rendered character video.")
ap.add_argument("character_video"); ap.add_argument("source_video"); ap.add_argument("audio"); ap.add_argument("output")
ap.add_argument("--crop", default="1080:800:0:1110", help="ffmpeg crop w:h:x:y of the source footage shown on the screen")
ap.add_argument("--y", type=int, default=1230, help="top of the phone in the 1080x1920 frame")
a = ap.parse_args()
char_mp4, src_mp4, audio, out = a.character_video, a.source_video, a.audio, a.output
W, H, FPS = 1080, 1920, 30
SW, SH = 620, 460            # screen size
BZ = 26                      # bezel
PW, PH = SW + 2*BZ, SH + 2*BZ
PX, PY = (W - PW)//2, a.y   # phone top-left
SKIN, OUT = (185, 132, 88), (35, 38, 40)
pad = 120
# phone body with a transparent screen
ph = Image.new("RGBA", (PW + 2*pad, PH + 2*pad), (0, 0, 0, 0)); d = ImageDraw.Draw(ph)
d.rounded_rectangle([pad-6, pad-6, pad+PW+6, pad+PH+6], 52, fill=OUT)
d.rounded_rectangle([pad, pad, pad+PW, pad+PH], 46, fill=(28, 30, 36))
d.rounded_rectangle([pad+6, pad+6, pad+PW-6, pad+PH-6], 40, outline=(70, 74, 84), width=3)
d.ellipse([pad+PW-BZ+5, pad+PH//2-7, pad+PW-BZ+19, pad+PH//2+7], fill=(12, 12, 16))  # camera dot
mask = Image.new("L", ph.size, 0); ImageDraw.Draw(mask).rounded_rectangle([pad+BZ, pad+BZ, pad+BZ+SW, pad+BZ+SH], 18, fill=255)
ph.putalpha(Image.fromarray(np.minimum(np.asarray(ph.getchannel("A")), 255 - np.asarray(mask))))
# glare strip over the screen
glare = Image.new("RGBA", ph.size, (0, 0, 0, 0)); g = ImageDraw.Draw(glare)
g.polygon([(pad+BZ+40, pad+BZ), (pad+BZ+170, pad+BZ), (pad+BZ+60, pad+BZ+SH), (pad+BZ-70, pad+BZ+SH)], fill=(255, 255, 255, 26))
glare.putalpha(Image.fromarray(np.minimum(np.asarray(glare.getchannel("A")), np.asarray(mask))))
# hands gripping both short edges, thumbs over the front
hands = Image.new("RGBA", ph.size, (0, 0, 0, 0)); hd = ImageDraw.Draw(hands)
back = Image.new("RGBA", ph.size, (0, 0, 0, 0)); bd = ImageDraw.Draw(back)
for side in (-1, 1):
    ex = pad if side < 0 else pad + PW
    # palm + fingers behind the phone edge
    bx0 = ex - 95 if side < 0 else ex - 30; bx1 = bx0 + 125
    bd.rounded_rectangle([bx0-5, pad+PH*0.30-5, bx1+5, pad+PH+60], 50, fill=OUT)
    bd.rounded_rectangle([bx0, pad+PH*0.30, bx1, pad+PH+55], 46, fill=SKIN)
    # forearm going down out of frame
    ax0 = ex - 90 if side < 0 else ex - 40
    bd.rounded_rectangle([ax0-5, pad+PH+20, ax0+135, ph.size[1]], 40, fill=OUT)
    bd.rounded_rectangle([ax0, pad+PH+25, ax0+130, ph.size[1]], 36, fill=(169, 165, 157))
    # thumb on the front of the bezel
    tx = ex + (6 if side < 0 else -66)
    hd.rounded_rectangle([tx-5, pad+PH*0.50-5, tx+65, pad+PH*0.50+105], 34, fill=OUT)
    hd.rounded_rectangle([tx, pad+PH*0.50, tx+60, pad+PH*0.50+100], 30, fill=SKIN)
    hd.ellipse([tx+12, pad+PH*0.50+10, tx+48, pad+PH*0.50+36], fill=(214, 168, 128))  # nail
shadow = ph.getchannel("A").filter(ImageFilter.GaussianBlur(18))
def rd(path, vf, w, h):
    return subprocess.Popen([ff, "-loglevel", "error", "-i", path, "-vf", vf, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                            stdout=subprocess.PIPE, bufsize=10**8), w*h*3
cp, cn = rd(char_mp4, f"fps={FPS},scale={W}:{H}", W, H)
sp, sn = rd(src_mp4, f"fps={FPS},crop={a.crop},scale={SW}:{SH}", SW, SH)
wp = subprocess.Popen([ff, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                       "-i", audio, "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-crf", "20", "-pix_fmt", "yuv420p",
                       "-c:a", "aac", "-b:a", "192k", "-shortest", out], stdin=subprocess.PIPE)
last = None; i = 0
while True:
    b = cp.stdout.read(cn)
    if len(b) < cn: break
    s = sp.stdout.read(sn)
    if len(s) == sn: last = s
    frame = Image.frombytes("RGB", (W, H), b).convert("RGBA")
    t = i / FPS
    dx = int(6*math.sin(t*1.3)); dy = int(5*math.sin(t*1.9 + 1))   # handheld sway
    ox, oy = PX - pad + dx, PY - pad + dy
    sh = Image.new("RGBA", ph.size, (0, 0, 0, 0)); sh.putalpha(shadow.point(lambda v: v*0.35))
    frame.alpha_composite(sh, (ox + 10, oy + 16))
    frame.alpha_composite(back, (ox, oy))
    if last: frame.paste(Image.frombytes("RGB", (SW, SH), last), (ox + pad + BZ, oy + pad + BZ))
    frame.alpha_composite(ph, (ox, oy)); frame.alpha_composite(glare, (ox, oy)); frame.alpha_composite(hands, (ox, oy))
    wp.stdin.write(frame.convert("RGB").tobytes()); i += 1
wp.stdin.close(); wp.wait(); print("frames", i)
