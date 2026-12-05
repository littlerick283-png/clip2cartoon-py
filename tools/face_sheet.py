"""Close-up sheet of a rig's face: python tools/face_sheet.py RIG [RIG...] -o out.png
Columns: neutral X, talking B/D, smirk-rest etc. are whatever the rig has; plus laugh K/L."""
import argparse
from pathlib import Path
from PIL import Image, ImageDraw

COLS = [("neutral", "X"), ("neutral", "C"), ("neutral", "D"), ("happy", "B"), ("angry", "B"),
        ("sleepy", "A"), ("laugh", "K"), ("laugh", "L")]


def face(rig, mood, shape):
    root = Path(rig)
    def ld(*p):
        q = root.joinpath(*p)
        return Image.open(q).convert("RGBA") if q.exists() else None
    img = Image.open(root / "background.png").convert("RGBA") if (root / "background.png").exists() else Image.new("RGBA", ld("body.png").size, (60, 60, 70, 255))
    for part in ["head_back.png", "body.png", "head.png"]:
        L = ld(part)
        if L: img.alpha_composite(L)
    ex = root / "expressions" / mood
    for name in ["eyes_open.png", "brows.png"]:
        L = ld("expressions", mood, name) if (ex / name).exists() else ld(name)
        if L: img.alpha_composite(L)
    m = ld("mouths", f"{shape}.png")
    if m: img.alpha_composite(m)
    W, H = img.size
    k = H / 1080
    return img.crop((int(W / 2 - 330 * k), int(180 * k), int(W / 2 + 330 * k), int(760 * k))).resize((330, 290))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("rigs", nargs="+")
    ap.add_argument("-o", "--out", default="faces.png")
    a = ap.parse_args()
    sheet = Image.new("RGB", (330 * len(COLS), 310 * len(a.rigs)), (20, 20, 24))
    d = ImageDraw.Draw(sheet)
    for r, rig in enumerate(a.rigs):
        for c, (mood, shape) in enumerate(COLS):
            sheet.paste(face(rig, mood, shape).convert("RGB"), (c * 330, r * 310 + 20))
            d.text((c * 330 + 6, r * 310 + 4), f"{Path(rig).name}: {mood} {shape}", fill=(240, 240, 240))
    sheet.save(a.out)


if __name__ == "__main__":
    main()
